"""
덤벨컬 EMG 모델 학습 (3D 월드 좌표 기반)

학습 전 실행 필요: python extract_bicep_3d.py

실행: python train_bicep_3d.py
"""
import os
import json
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset
from tqdm import tqdm

DATA_DIR = os.path.dirname(os.path.abspath(__file__))
DEVICE = torch.device('cuda' if torch.cuda.is_available() else 'cpu')

# 하이퍼파라미터
EPOCHS = 150
BATCH_SIZE = 64
LR = 0.0005
HIDDEN_DIM = 128
NUM_HEADS = 4
NUM_LAYERS = 3
DROPOUT = 0.2
SEQ_LEN = 30


class SelfAttention(nn.Module):
    def __init__(self, hidden_dim, num_heads=4, dropout=0.1):
        super().__init__()
        self.attention = nn.MultiheadAttention(hidden_dim, num_heads, dropout=dropout, batch_first=True)
        self.norm = nn.LayerNorm(hidden_dim)
        self.dropout = nn.Dropout(dropout)

    def forward(self, x):
        attn_out, _ = self.attention(x, x, x)
        return self.norm(x + self.dropout(attn_out))


class BicepEMGModel(nn.Module):
    """좌우 독립 출력 모델 (3D)"""
    def __init__(self, input_dim, output_dim, hidden_dim, num_heads, num_layers, dropout=0.2, seq_len=30):
        super().__init__()
        self.input_proj = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.LayerNorm(hidden_dim),
            nn.GELU(),
            nn.Dropout(dropout)
        )
        self.pos_embed = nn.Parameter(torch.randn(1, seq_len, hidden_dim) * 0.02)

        encoder_layer = nn.TransformerEncoderLayer(
            d_model=hidden_dim,
            nhead=num_heads,
            dim_feedforward=hidden_dim * 2,
            dropout=dropout,
            batch_first=True,
            activation='gelu'
        )
        self.encoder = nn.TransformerEncoder(encoder_layer, num_layers=num_layers)
        self.self_attention = SelfAttention(hidden_dim, num_heads, dropout)

        self.left_head = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim // 2, hidden_dim // 4),
            nn.GELU(),
            nn.Dropout(dropout / 2),
            nn.Linear(hidden_dim // 4, 1)
        )
        self.right_head = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim // 2, hidden_dim // 4),
            nn.GELU(),
            nn.Dropout(dropout / 2),
            nn.Linear(hidden_dim // 4, 1)
        )

    def forward(self, x):
        x = self.input_proj(x) + self.pos_embed
        x = self.encoder(x)
        x = self.self_attention(x)

        left_out = self.left_head(x)
        right_out = self.right_head(x)

        return torch.cat([left_out, right_out], dim=-1)


class AsymmetricLoss(nn.Module):
    """비대칭 손실 함수 - 비활성 상태를 더 엄격하게 학습"""
    def __init__(self, inactive_weight=2.0, active_weight=1.0, threshold=0.1):
        super().__init__()
        self.inactive_weight = inactive_weight
        self.active_weight = active_weight
        self.threshold = threshold
        self.mse = nn.MSELoss(reduction='none')

    def forward(self, pred, target):
        mse_loss = self.mse(pred, target)

        inactive_mask = (target < self.threshold).float()
        active_mask = 1.0 - inactive_mask

        weighted_loss = (
            mse_loss * inactive_mask * self.inactive_weight +
            mse_loss * active_mask * self.active_weight
        )

        return weighted_loss.mean()


def main():
    print("=" * 60)
    print("덤벨컬 EMG 모델 학습 (3D 월드 좌표 기반)")
    print("=" * 60)
    print(f"Device: {DEVICE}")

    # 데이터 로드 (3D)
    X_train_path = os.path.join(DATA_DIR, 'X_train_3d.npy')
    y_train_path = os.path.join(DATA_DIR, 'y_train_3d.npy')
    X_val_path = os.path.join(DATA_DIR, 'X_val_3d.npy')
    y_val_path = os.path.join(DATA_DIR, 'y_val_3d.npy')

    if not os.path.exists(X_train_path):
        print("\n[ERROR] 학습 데이터가 없습니다!")
        print("먼저 데이터 추출을 실행하세요:")
        print("  python extract_bicep_3d.py")
        return

    X_train = np.load(X_train_path)
    y_train = np.load(y_train_path)
    X_val = np.load(X_val_path)
    y_val = np.load(y_val_path)

    print(f"\n데이터 로드:")
    print(f"  Train: X={X_train.shape}, y={y_train.shape}")
    print(f"  Val:   X={X_val.shape}, y={y_val.shape}")

    input_dim = X_train.shape[-1]
    output_dim = y_train.shape[-1]

    print(f"\n모델 설정:")
    print(f"  Input: {input_dim}, Output: {output_dim}")
    print(f"  Hidden: {HIDDEN_DIM}, Heads: {NUM_HEADS}, Layers: {NUM_LAYERS}")

    # 데이터로더
    train_ds = TensorDataset(
        torch.tensor(X_train, dtype=torch.float32),
        torch.tensor(y_train, dtype=torch.float32)
    )
    val_ds = TensorDataset(
        torch.tensor(X_val, dtype=torch.float32),
        torch.tensor(y_val, dtype=torch.float32)
    )

    train_loader = DataLoader(train_ds, batch_size=BATCH_SIZE, shuffle=True)
    val_loader = DataLoader(val_ds, batch_size=BATCH_SIZE, shuffle=False)

    # 모델
    model = BicepEMGModel(
        input_dim, output_dim, HIDDEN_DIM, NUM_HEADS, NUM_LAYERS,
        dropout=DROPOUT, seq_len=SEQ_LEN
    ).to(DEVICE)

    # 손실 함수 및 옵티마이저
    criterion = AsymmetricLoss(inactive_weight=2.0, active_weight=1.0, threshold=0.1)
    optimizer = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=0.01)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=EPOCHS, eta_min=1e-6)

    best_val_loss = float('inf')
    patience = 20
    patience_counter = 0

    print(f"\n학습 시작 (Epochs: {EPOCHS}, Batch: {BATCH_SIZE})")
    print("-" * 60)

    for epoch in range(EPOCHS):
        # Train
        model.train()
        train_loss = 0
        for X_batch, y_batch in train_loader:
            X_batch, y_batch = X_batch.to(DEVICE), y_batch.to(DEVICE)

            optimizer.zero_grad()
            pred = model(X_batch)
            loss = criterion(pred, y_batch)
            loss.backward()

            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()

            train_loss += loss.item()

        train_loss /= len(train_loader)

        # Validation
        model.eval()
        val_loss = 0
        with torch.no_grad():
            for X_batch, y_batch in val_loader:
                X_batch, y_batch = X_batch.to(DEVICE), y_batch.to(DEVICE)
                pred = model(X_batch)
                loss = criterion(pred, y_batch)
                val_loss += loss.item()

        val_loss /= len(val_loader)
        scheduler.step()

        # 로깅
        if (epoch + 1) % 10 == 0 or epoch == 0:
            print(f"Epoch {epoch+1:3d}/{EPOCHS} | Train: {train_loss:.6f} | Val: {val_loss:.6f} | LR: {scheduler.get_last_lr()[0]:.6f}")

        # 최적 모델 저장
        if val_loss < best_val_loss:
            best_val_loss = val_loss
            patience_counter = 0

            torch.save({
                'model_state_dict': model.state_dict(),
                'input_dim': input_dim,
                'output_dim': output_dim,
                'hidden_dim': HIDDEN_DIM,
                'num_heads': NUM_HEADS,
                'num_layers': NUM_LAYERS,
                'seq_len': SEQ_LEN,
                'uses_logits': False,
                'version': '3d',
                'coordinate_system': '3D_world_meters',
            }, os.path.join(DATA_DIR, 'best_bicep_3d.pth'))
        else:
            patience_counter += 1
            if patience_counter >= patience:
                print(f"\nEarly stopping at epoch {epoch + 1}")
                break

    # 최종 모델 저장
    torch.save({
        'model_state_dict': model.state_dict(),
        'input_dim': input_dim,
        'output_dim': output_dim,
        'hidden_dim': HIDDEN_DIM,
        'num_heads': NUM_HEADS,
        'num_layers': NUM_LAYERS,
        'seq_len': SEQ_LEN,
        'uses_logits': False,
        'version': '3d',
        'coordinate_system': '3D_world_meters',
    }, os.path.join(DATA_DIR, 'final_bicep_3d.pth'))

    print("\n" + "=" * 60)
    print("학습 완료!")
    print(f"Best Val Loss: {best_val_loss:.6f}")
    print(f"저장된 파일:")
    print(f"  - best_bicep_3d.pth")
    print(f"  - final_bicep_3d.pth")
    print("=" * 60)


if __name__ == "__main__":
    main()
