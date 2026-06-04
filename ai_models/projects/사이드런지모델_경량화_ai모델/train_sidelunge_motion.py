"""
사이드런지 EMG 예측 모델 학습 (49차원 모션+사이드런지 피처)

피처 구성:
- Base (29): 관절각도(6) + 뼈단위벡터(21) + 보조(2)
- SideLunge (7): 측면이동 + 무릎비대칭 + 뻗은다리 + 골반기울기 + 스탠스비율 + 상체기울기 + 체중지표
- Motion (13): 속도(6) + 가속도(6) + 크기(1)

실행: python train_sidelunge_motion.py
"""
import os
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import TensorDataset, DataLoader
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

DATA_DIR = os.path.dirname(os.path.abspath(__file__))
DEVICE = torch.device('cuda' if torch.cuda.is_available() else 'cpu')

# 하이퍼파라미터
INPUT_DIM = 49   # base(29) + sidelunge(7) + velocity(6) + accel(6) + mag(1)
OUTPUT_DIM = 6
HIDDEN_DIM = 128
NUM_LAYERS = 3
NUM_HEADS = 8
DROPOUT = 0.1
SEQ_LEN = 30
BATCH_SIZE = 128
EPOCHS = 300
LR = 1e-3

# 채널별 가중치 (사이드런지: 좌우 비대칭 움직임이므로 각 근육 균등 가중)
MUSCLE_WEIGHTS = torch.tensor([2.0, 2.0, 1.0, 1.0, 2.5, 2.5], dtype=torch.float32).to(DEVICE)

# High-value 가중치
HIGH_VALUE_THRESHOLD = 0.15
HIGH_VALUE_MULTIPLIER = 3.0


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


# ========== 손실 함수 ==========
def weighted_mse_loss_with_high_value(pred, target, muscle_weights, threshold, multiplier):
    mse = (pred - target) ** 2
    weighted = mse * muscle_weights.unsqueeze(0).unsqueeze(0)
    frame_mean = target.mean(dim=-1)
    high_mask = (frame_mean > threshold).float()
    frame_weight = 1.0 + high_mask * (multiplier - 1.0)
    weighted = weighted * frame_weight.unsqueeze(-1)
    return weighted.mean()


# ========== 데이터 로딩 ==========
print(f"Device: {DEVICE}")
print("데이터 로딩...")

X_train = torch.tensor(np.load(os.path.join(DATA_DIR, 'X_train_motion.npy')), dtype=torch.float32)
y_train = torch.tensor(np.load(os.path.join(DATA_DIR, 'y_train_motion.npy')), dtype=torch.float32)
X_val = torch.tensor(np.load(os.path.join(DATA_DIR, 'X_val_motion.npy')), dtype=torch.float32)
y_val = torch.tensor(np.load(os.path.join(DATA_DIR, 'y_val_motion.npy')), dtype=torch.float32)

print(f"  Train: X={X_train.shape}, y={y_train.shape}")
print(f"  Val:   X={X_val.shape}, y={y_val.shape}")

# 실제 입력 차원 확인
actual_input_dim = X_train.shape[-1]
if actual_input_dim != INPUT_DIM:
    print(f"  [주의] 입력 차원 조정: {INPUT_DIM} -> {actual_input_dim}")
    INPUT_DIM = actual_input_dim

high_ratio = (y_train.mean(dim=-1) > HIGH_VALUE_THRESHOLD).float().mean().item() * 100
print(f"  고활성 프레임 비율 (>{HIGH_VALUE_THRESHOLD}): {high_ratio:.1f}%")

train_loader = DataLoader(TensorDataset(X_train, y_train), batch_size=BATCH_SIZE, shuffle=True)
val_loader = DataLoader(TensorDataset(X_val, y_val), batch_size=BATCH_SIZE * 2)

# 모델 생성
model = LowerBodyEMGModel(
    INPUT_DIM, OUTPUT_DIM, HIDDEN_DIM, NUM_HEADS, NUM_LAYERS,
    DROPOUT, SEQ_LEN
).to(DEVICE)

param_count = sum(p.numel() for p in model.parameters() if p.requires_grad)
print(f"파라미터: {param_count:,}")
print(f"입력 차원: {INPUT_DIM}")
print(f"  - Base (29): angles 6 + bones 21 + aux 2")
print(f"  - SideLunge (7): lateral_shift + knee_asymmetry + extended_leg + hip_tilt + stance_ratio + trunk_lean + weight_indicator")
print(f"  - Motion (13): velocity 6 + accel 6 + mag 1")
print(f"근육 가중치: Quad={MUSCLE_WEIGHTS[0].item()}, Ham={MUSCLE_WEIGHTS[2].item()}, Glutt={MUSCLE_WEIGHTS[4].item()}")
print(f"고활성 가중치: >{HIGH_VALUE_THRESHOLD} -> {HIGH_VALUE_MULTIPLIER}x")

optimizer = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=1e-4)
scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=EPOCHS, eta_min=1e-6)

# ========== 학습 루프 ==========
best_val = float('inf')
train_losses = []
val_losses = []

for epoch in range(1, EPOCHS + 1):
    model.train()
    epoch_loss = 0.0
    for xb, yb in train_loader:
        xb, yb = xb.to(DEVICE), yb.to(DEVICE)
        pred = model(xb)
        loss = weighted_mse_loss_with_high_value(
            pred, yb, MUSCLE_WEIGHTS, HIGH_VALUE_THRESHOLD, HIGH_VALUE_MULTIPLIER
        )
        optimizer.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        epoch_loss += loss.item() * xb.size(0)

    train_loss = epoch_loss / len(X_train)
    train_losses.append(train_loss)

    model.eval()
    val_loss = 0.0
    with torch.no_grad():
        for xb, yb in val_loader:
            xb, yb = xb.to(DEVICE), yb.to(DEVICE)
            pred = model(xb)
            val_loss += nn.functional.mse_loss(pred, yb, reduction='sum').item()
    val_loss /= len(X_val) * SEQ_LEN * OUTPUT_DIM
    val_losses.append(val_loss)

    scheduler.step()

    if val_loss < best_val:
        best_val = val_loss
        torch.save({
            'epoch': epoch,
            'model_state_dict': model.state_dict(),
            'val_loss': best_val,
            'input_dim': INPUT_DIM,
            'output_dim': OUTPUT_DIM,
            'hidden_dim': HIDDEN_DIM,
            'num_heads': NUM_HEADS,
            'num_layers': NUM_LAYERS,
            'feature_type': 'motion_sidelunge_49',
        }, os.path.join(DATA_DIR, 'best_sidelunge_motion.pth'))

    if epoch == 1 or epoch % 10 == 0:
        lr = optimizer.param_groups[0]['lr']
        print(f"[Epoch {epoch:3d}/{EPOCHS}] Train: {train_loss:.6f} | Val MSE: {val_loss:.6f} | LR: {lr:.6f}")

# 최종 저장
torch.save({
    'epoch': EPOCHS,
    'model_state_dict': model.state_dict(),
    'val_loss': val_losses[-1],
    'input_dim': INPUT_DIM,
    'output_dim': OUTPUT_DIM,
    'hidden_dim': HIDDEN_DIM,
    'num_heads': NUM_HEADS,
    'num_layers': NUM_LAYERS,
    'feature_type': 'motion_sidelunge_49',
}, os.path.join(DATA_DIR, 'final_sidelunge_motion.pth'))

# Loss 그래프
fig, ax = plt.subplots(figsize=(10, 5))
ax.semilogy(train_losses, label='Train (Weighted+HighValue MSE)')
ax.semilogy(val_losses, label='Val (MSE)')
ax.set_xlabel('Epoch')
ax.set_ylabel('Loss (log scale)')
ax.set_title('Side Lunge Motion Model Training (49-dim)')
ax.legend()
ax.grid(True, alpha=0.3)
fig.tight_layout()
fig.savefig(os.path.join(DATA_DIR, 'training_loss_motion.png'), dpi=150)
print(f"\n학습 완료! Best Val MSE: {best_val:.6f}")
print(f"저장: best_sidelunge_motion.pth, training_loss_motion.png")
