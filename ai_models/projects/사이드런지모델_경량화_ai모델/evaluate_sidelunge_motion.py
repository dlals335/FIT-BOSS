"""
사이드런지 EMG 모션 모델 평가 (49차원)

평가 내용:
- 근육별 MAE, RMSE, R²
- 고활성 vs 저활성 구간 분석
- 측면 이동 방향별 분석 (왼쪽/오른쪽)
- 모션 반응성 분석

실행: python evaluate_sidelunge_motion.py
"""
import os
import numpy as np
import torch
import torch.nn as nn
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

DATA_DIR = os.path.dirname(os.path.abspath(__file__))
DEVICE = torch.device('cuda' if torch.cuda.is_available() else 'cpu')

MUSCLE_NAMES = ['L_Quad', 'R_Quad', 'L_Ham', 'R_Ham', 'L_Glutt', 'R_Glutt']


# ========== 근육 협응 레이어 ==========
class MuscleSynergyLayer(nn.Module):
    def __init__(self, n_muscles=6, hidden_dim=32):
        super().__init__()
        self.muscle_embed = nn.Linear(1, hidden_dim)
        self.cross_attn = nn.MultiheadAttention(
            embed_dim=hidden_dim, num_heads=2, batch_first=True, dropout=0.1
        )
        self.norm = nn.LayerNorm(hidden_dim)
        self.output_proj = nn.Linear(hidden_dim, 1)

    def forward(self, x):
        B, T, M = x.shape
        x_flat = x.reshape(B * T, M, 1)
        embedded = self.muscle_embed(x_flat)
        attn_out, _ = self.cross_attn(embedded, embedded, embedded)
        embedded = self.norm(embedded + attn_out)
        out = self.output_proj(embedded).squeeze(-1)
        return out.reshape(B, T, M)


# ========== 모델 정의 ==========
class LowerBodyEMGModel(nn.Module):
    def __init__(self, input_dim, output_dim, hidden_dim, num_heads, num_layers,
                 dropout=0.1, seq_len=30):
        super().__init__()
        self.input_proj = nn.Linear(input_dim, hidden_dim)
        self.pos_embed = nn.Parameter(torch.randn(1, seq_len, hidden_dim) * 0.02)
        encoder_layer = nn.TransformerEncoderLayer(
            d_model=hidden_dim, nhead=num_heads,
            dim_feedforward=hidden_dim * 4, dropout=dropout, batch_first=True
        )
        self.encoder = nn.TransformerEncoder(encoder_layer, num_layers=num_layers)
        self.pre_output = nn.Linear(hidden_dim, output_dim)
        self.sigmoid_pre = nn.Sigmoid()
        self.synergy = MuscleSynergyLayer(n_muscles=output_dim, hidden_dim=32)
        self.sigmoid_final = nn.Sigmoid()

    def forward(self, x):
        x = self.input_proj(x) + self.pos_embed
        x = self.encoder(x)
        pre_emg = self.sigmoid_pre(self.pre_output(x))
        synergy_out = self.synergy(pre_emg)
        return self.sigmoid_final(synergy_out)


# ========== 데이터 로딩 ==========
print(f"Device: {DEVICE}")
print("데이터 로딩...")

X_val = torch.tensor(np.load(os.path.join(DATA_DIR, 'X_val_motion.npy')), dtype=torch.float32)
y_val = torch.tensor(np.load(os.path.join(DATA_DIR, 'y_val_motion.npy')), dtype=torch.float32)

print(f"  Val: X={X_val.shape}, y={y_val.shape}")

# 모델 로딩
ckpt_path = os.path.join(DATA_DIR, 'best_sidelunge_motion.pth')
if not os.path.exists(ckpt_path):
    ckpt_path = os.path.join(DATA_DIR, 'final_sidelunge_motion.pth')

ckpt = torch.load(ckpt_path, map_location=DEVICE, weights_only=False)
print(f"체크포인트: {os.path.basename(ckpt_path)}")
print(f"  저장된 Val Loss: {ckpt['val_loss']:.6f}")
print(f"  Feature Type: {ckpt.get('feature_type', 'unknown')}")

model = LowerBodyEMGModel(
    input_dim=ckpt['input_dim'],
    output_dim=ckpt['output_dim'],
    hidden_dim=ckpt['hidden_dim'],
    num_heads=ckpt['num_heads'],
    num_layers=ckpt['num_layers'],
    seq_len=30
).to(DEVICE)

model.load_state_dict(ckpt['model_state_dict'])
model.eval()

# ========== 예측 ==========
print("\n예측 수행 중...")
with torch.no_grad():
    X_val_dev = X_val.to(DEVICE)
    y_pred = model(X_val_dev).cpu().numpy()

y_true = y_val.numpy()

N, T, M = y_true.shape
y_true_flat = y_true.reshape(-1, M)
y_pred_flat = y_pred.reshape(-1, M)

# ========== 전체 메트릭 ==========
print("\n" + "=" * 60)
print("【전체 평가 결과】")
print("=" * 60)
print(f"{'근육':<12} {'MAE':>10} {'RMSE':>10} {'R²':>10} {'Err%':>10}")
print("-" * 60)

mae_list, rmse_list, r2_list = [], [], []

for i, name in enumerate(MUSCLE_NAMES):
    true_i = y_true_flat[:, i]
    pred_i = y_pred_flat[:, i]

    mae = mean_absolute_error(true_i, pred_i)
    rmse = np.sqrt(mean_squared_error(true_i, pred_i))
    r2 = r2_score(true_i, pred_i)
    err_pct = (mae / (true_i.mean() + 1e-8)) * 100

    mae_list.append(mae)
    rmse_list.append(rmse)
    r2_list.append(r2)

    print(f"{name:<12} {mae:>10.4f} {rmse:>10.4f} {r2:>10.4f} {err_pct:>9.1f}%")

print("-" * 60)
print(f"{'평균':<12} {np.mean(mae_list):>10.4f} {np.mean(rmse_list):>10.4f} {np.mean(r2_list):>10.4f}")

# ========== 고활성 vs 저활성 ==========
print("\n" + "=" * 60)
print("【고활성 vs 저활성 구간 분석】")
print("=" * 60)

frame_mean = y_true_flat.mean(axis=1)
high_mask = frame_mean > 0.15
low_mask = ~high_mask

print(f"고활성 프레임 (EMG > 0.15): {high_mask.sum():,} ({high_mask.mean()*100:.1f}%)")
print(f"저활성 프레임 (EMG ≤ 0.15): {low_mask.sum():,} ({low_mask.mean()*100:.1f}%)")

if high_mask.sum() > 0:
    print(f"\n[고활성 구간]")
    print(f"{'근육':<12} {'MAE':>10} {'Err%':>10}")
    print("-" * 40)
    for i, name in enumerate(MUSCLE_NAMES):
        true_high = y_true_flat[high_mask, i]
        pred_high = y_pred_flat[high_mask, i]
        mae_high = mean_absolute_error(true_high, pred_high)
        err_pct = (mae_high / (true_high.mean() + 1e-8)) * 100
        print(f"{name:<12} {mae_high:>10.4f} {err_pct:>9.1f}%")

if low_mask.sum() > 0:
    print(f"\n[저활성 구간]")
    print(f"{'근육':<12} {'MAE':>10} {'Err%':>10}")
    print("-" * 40)
    for i, name in enumerate(MUSCLE_NAMES):
        true_low = y_true_flat[low_mask, i]
        pred_low = y_pred_flat[low_mask, i]
        mae_low = mean_absolute_error(true_low, pred_low)
        err_pct = (mae_low / (true_low.mean() + 1e-8)) * 100
        print(f"{name:<12} {mae_low:>10.4f} {err_pct:>9.1f}%")

# ========== 측면 이동 방향별 분석 ==========
print("\n" + "=" * 60)
print("【측면 이동 방향별 분석】")
print("=" * 60)

# 측면이동량은 피처 29번 인덱스 (base 29 다음 첫번째 sidelunge 피처)
lateral_shift = X_val.numpy()[:, :, 29].flatten()

left_mask = lateral_shift < 0   # 체중이 왼쪽으로 이동
right_mask = lateral_shift > 0  # 체중이 오른쪽으로 이동
center_mask = np.abs(lateral_shift) < 0.01  # 중앙

print(f"왼쪽 이동 프레임: {left_mask.sum():,} ({left_mask.mean()*100:.1f}%)")
print(f"오른쪽 이동 프레임: {right_mask.sum():,} ({right_mask.mean()*100:.1f}%)")
print(f"중앙 프레임: {center_mask.sum():,} ({center_mask.mean()*100:.1f}%)")

print(f"\n[왼쪽 이동 (체중 왼쪽)]")
print(f"{'근육':<12} {'MAE':>10} {'True Mean':>12} {'Pred Mean':>12}")
print("-" * 50)
for i, name in enumerate(MUSCLE_NAMES):
    if left_mask.sum() > 0:
        true_l = y_true_flat[left_mask, i]
        pred_l = y_pred_flat[left_mask, i]
        mae_l = mean_absolute_error(true_l, pred_l)
        print(f"{name:<12} {mae_l:>10.4f} {true_l.mean():>12.4f} {pred_l.mean():>12.4f}")

print(f"\n[오른쪽 이동 (체중 오른쪽)]")
print(f"{'근육':<12} {'MAE':>10} {'True Mean':>12} {'Pred Mean':>12}")
print("-" * 50)
for i, name in enumerate(MUSCLE_NAMES):
    if right_mask.sum() > 0:
        true_r = y_true_flat[right_mask, i]
        pred_r = y_pred_flat[right_mask, i]
        mae_r = mean_absolute_error(true_r, pred_r)
        print(f"{name:<12} {mae_r:>10.4f} {true_r.mean():>12.4f} {pred_r.mean():>12.4f}")

# ========== 무릎 비대칭별 분석 ==========
print("\n" + "=" * 60)
print("【무릎 비대칭별 분석】")
print("=" * 60)

# 무릎 비대칭은 피처 30번 인덱스
knee_asymmetry = X_val.numpy()[:, :, 30].flatten()
asym_median = np.median(np.abs(knee_asymmetry))

high_asym_mask = np.abs(knee_asymmetry) > asym_median
low_asym_mask = ~high_asym_mask

print(f"비대칭 중앙값: {asym_median:.4f}")
print(f"고비대칭 프레임: {high_asym_mask.sum():,} ({high_asym_mask.mean()*100:.1f}%)")
print(f"저비대칭 프레임: {low_asym_mask.sum():,} ({low_asym_mask.mean()*100:.1f}%)")

print(f"\n[고비대칭 구간 - 한쪽이 더 많이 굽힘]")
print(f"{'근육':<12} {'MAE':>10} {'True Mean':>12} {'Pred Mean':>12}")
print("-" * 50)
for i, name in enumerate(MUSCLE_NAMES):
    true_hi = y_true_flat[high_asym_mask, i]
    pred_hi = y_pred_flat[high_asym_mask, i]
    mae_hi = mean_absolute_error(true_hi, pred_hi)
    print(f"{name:<12} {mae_hi:>10.4f} {true_hi.mean():>12.4f} {pred_hi.mean():>12.4f}")

# ========== 모션 반응성 분석 ==========
print("\n" + "=" * 60)
print("【모션 반응성 분석】")
print("=" * 60)

# 속도는 피처 36:42 인덱스
velocity_features = X_val.numpy()[:, :, 36:42]
motion_mag = np.abs(velocity_features).sum(axis=-1).flatten()

motion_median = np.median(motion_mag)
high_motion_mask = motion_mag > motion_median
low_motion_mask = ~high_motion_mask

print(f"움직임 중앙값: {motion_median:.4f}")

print(f"\n[고움직임 구간 - 동적 움직임]")
print(f"{'근육':<12} {'MAE':>10} {'True Mean':>12} {'Pred Mean':>12}")
print("-" * 50)
for i, name in enumerate(MUSCLE_NAMES):
    true_hi = y_true_flat[high_motion_mask, i]
    pred_hi = y_pred_flat[high_motion_mask, i]
    mae_hi = mean_absolute_error(true_hi, pred_hi)
    print(f"{name:<12} {mae_hi:>10.4f} {true_hi.mean():>12.4f} {pred_hi.mean():>12.4f}")

print(f"\n[저움직임 구간 - 정적 자세]")
print(f"{'근육':<12} {'MAE':>10} {'True Mean':>12} {'Pred Mean':>12}")
print("-" * 50)
for i, name in enumerate(MUSCLE_NAMES):
    true_lo = y_true_flat[low_motion_mask, i]
    pred_lo = y_pred_flat[low_motion_mask, i]
    mae_lo = mean_absolute_error(true_lo, pred_lo)
    print(f"{name:<12} {mae_lo:>10.4f} {true_lo.mean():>12.4f} {pred_lo.mean():>12.4f}")

# ========== 시각화 ==========
print("\n시각화 생성 중...")

# 1. 산점도
fig, axes = plt.subplots(2, 3, figsize=(14, 9))
axes = axes.flatten()

for i, (ax, name) in enumerate(zip(axes, MUSCLE_NAMES)):
    true_i = y_true_flat[:, i]
    pred_i = y_pred_flat[:, i]

    if len(true_i) > 5000:
        idx = np.random.choice(len(true_i), 5000, replace=False)
        true_i = true_i[idx]
        pred_i = pred_i[idx]

    ax.scatter(true_i, pred_i, alpha=0.3, s=5)
    ax.plot([0, 1], [0, 1], 'r--', lw=2)
    ax.set_xlabel('True EMG')
    ax.set_ylabel('Predicted EMG')
    ax.set_title(f'{name}\nR²={r2_list[i]:.3f}')
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.grid(True, alpha=0.3)

fig.suptitle('Side Lunge Model (49-dim): Predicted vs True', fontsize=14)
fig.tight_layout()
fig.savefig(os.path.join(DATA_DIR, 'eval_scatter_motion.png'), dpi=150)
print(f"  저장: eval_scatter_motion.png")

# 2. 시계열
fig, axes = plt.subplots(5, 1, figsize=(14, 12))
np.random.seed(42)
sample_indices = np.random.choice(len(y_true), 5, replace=False)

for ax, idx in zip(axes, sample_indices):
    for i, name in enumerate(MUSCLE_NAMES):
        ax.plot(y_true[idx, :, i], '--', alpha=0.7, label=f'{name} True' if ax == axes[0] else '')
        ax.plot(y_pred[idx, :, i], '-', alpha=0.7, label=f'{name} Pred' if ax == axes[0] else '')
    ax.set_ylabel('EMG')
    ax.set_xlim(0, 30)
    ax.set_ylim(0, 1)
    ax.grid(True, alpha=0.3)
    ax.set_title(f'Sequence #{idx}')

axes[0].legend(bbox_to_anchor=(1.02, 1), loc='upper left', fontsize=8)
axes[-1].set_xlabel('Frame')
fig.suptitle('Side Lunge Model: Time Series', fontsize=14)
fig.tight_layout()
fig.savefig(os.path.join(DATA_DIR, 'eval_timeseries_motion.png'), dpi=150)
print(f"  저장: eval_timeseries_motion.png")

# 3. 에러 분포
fig, axes = plt.subplots(2, 3, figsize=(14, 8))
axes = axes.flatten()

for i, (ax, name) in enumerate(zip(axes, MUSCLE_NAMES)):
    errors = y_pred_flat[:, i] - y_true_flat[:, i]
    ax.hist(errors, bins=50, alpha=0.7, edgecolor='black')
    ax.axvline(0, color='r', linestyle='--', lw=2)
    ax.set_xlabel('Prediction Error')
    ax.set_ylabel('Count')
    ax.set_title(f'{name}\nMean: {errors.mean():.4f}')
    ax.grid(True, alpha=0.3)

fig.suptitle('Side Lunge Model: Error Distribution', fontsize=14)
fig.tight_layout()
fig.savefig(os.path.join(DATA_DIR, 'eval_error_dist_motion.png'), dpi=150)
print(f"  저장: eval_error_dist_motion.png")

print("\n평가 완료!")
