"""
LSTM 기반 스쿼트 오류 분류 모델 학습.

오류 3종 분류:
  0: knee_valgus     (무릎 안쪽 모임)
  1: depth_shallow   (깊이 부족)
  2: weight_shift    (좌우 불균형)

입력:  squat_error_dataset.npz (extract_squat_errors.py에서 생성)
출력:  squat_error_lstm.pth (학습된 모델)

사용법:
  python train_squat_error_lstm.py 
"""

import os
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import Dataset, DataLoader
from sklearn.model_selection import train_test_split


# =============================
# 설정
# =============================
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")
RANDOM_SEED = 42

# 하이퍼파라미터
HIDDEN_DIM = 64
NUM_LAYERS = 2
DROPOUT = 0.3
BATCH_SIZE = 32
EPOCHS = 150
LEARNING_RATE = 1e-3
WEIGHT_DECAY = 1e-4


# =============================
# 데이터셋
# =============================
class SquatErrorDataset(Dataset):
    def __init__(self, X, y):
        self.X = torch.FloatTensor(X)
        self.y = torch.FloatTensor(y)

    def __len__(self):
        return len(self.X)

    def __getitem__(self, idx):
        return self.X[idx], self.y[idx]


# =============================
# 데이터 증강
# =============================
def augment_data(X, y, noise_scale=0.02, n_aug=2):
    """
    소수 클래스(오류) 데이터를 증강.
    - 노이즈 추가
    - 시간축 약간 변형
    """
    aug_X, aug_y = [X], [y]

    for error_idx in range(y.shape[1]):
        # 오류가 있는 시퀀스만 증강
        error_mask = y[:, error_idx] == 1
        if error_mask.sum() == 0:
            continue

        X_error = X[error_mask]
        y_error = y[error_mask]

        for _ in range(n_aug):
            # 가우시안 노이즈 추가
            noise = np.random.randn(*X_error.shape) * noise_scale
            X_noisy = X_error + noise

            # 시간축 약간 뒤집기 (50% 확률)
            if np.random.rand() > 0.5:
                X_noisy = X_noisy[:, ::-1, :].copy()

            aug_X.append(X_noisy)
            aug_y.append(y_error)

    return np.concatenate(aug_X, axis=0), np.concatenate(aug_y, axis=0)


# =============================
# LSTM 모델
# =============================
class SquatErrorLSTM(nn.Module):
    """
    Bidirectional LSTM + Attention → 오류 3종 확률.

    입력: (batch, seq_len, 10)  - 16프레임 × 10특성
    출력: (batch, 3)            - [knee_valgus, depth_shallow, weight_shift]
    """

    def __init__(self, input_dim=10, hidden_dim=64, num_layers=2,
                 num_classes=3, dropout=0.3):
        super().__init__()

        # 입력 정규화
        self.input_norm = nn.LayerNorm(input_dim)

        # Bidirectional LSTM
        self.lstm = nn.LSTM(
            input_size=input_dim,
            hidden_size=hidden_dim,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0,
            bidirectional=True,
        )

        # Attention (어떤 프레임이 중요한지 학습)
        self.attention = nn.Sequential(
            nn.Linear(hidden_dim * 2, 1),
            nn.Tanh(),
        )

        # 분류기
        self.classifier = nn.Sequential(
            nn.Linear(hidden_dim * 2, 32),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(32, num_classes),
        )

    def forward(self, x):
        # (batch, seq_len, input_dim)
        x = self.input_norm(x)

        # LSTM
        lstm_out, _ = self.lstm(x)  # (batch, seq_len, hidden*2)

        # Attention 가중합
        attn_weights = self.attention(lstm_out)       # (batch, seq_len, 1)
        attn_weights = torch.softmax(attn_weights, dim=1)
        context = (lstm_out * attn_weights).sum(dim=1)  # (batch, hidden*2)

        # 분류
        logits = self.classifier(context)  # (batch, 3)
        return logits


# =============================
# 학습 루프
# =============================
ERROR_NAMES = ["knee_valgus", "depth_shallow", "weight_shift"]


def train_one_epoch(model, loader, criterion, optimizer):
    model.train()
    total_loss = 0
    correct = 0
    total = 0

    for X_batch, y_batch in loader:
        X_batch, y_batch = X_batch.to(DEVICE), y_batch.to(DEVICE)

        optimizer.zero_grad()
        logits = model(X_batch)
        loss = criterion(logits, y_batch)
        loss.backward()
        nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
        optimizer.step()

        total_loss += loss.item() * len(X_batch)

        # 정확도 (threshold 0.5)
        preds = (torch.sigmoid(logits) > 0.5).float()
        correct += (preds == y_batch).all(dim=1).sum().item()
        total += len(y_batch)

    return total_loss / total, correct / total


def evaluate(model, loader, criterion):
    model.eval()
    total_loss = 0
    correct = 0
    total = 0
    all_preds = []
    all_labels = []

    with torch.no_grad():
        for X_batch, y_batch in loader:
            X_batch, y_batch = X_batch.to(DEVICE), y_batch.to(DEVICE)

            logits = model(X_batch)
            loss = criterion(logits, y_batch)

            total_loss += loss.item() * len(X_batch)

            preds = (torch.sigmoid(logits) > 0.5).float()
            correct += (preds == y_batch).all(dim=1).sum().item()
            total += len(y_batch)

            all_preds.append(preds.cpu().numpy())
            all_labels.append(y_batch.cpu().numpy())

    all_preds = np.concatenate(all_preds, axis=0)
    all_labels = np.concatenate(all_labels, axis=0)

    # 오류별 정확도
    per_class = {}
    for i, name in enumerate(ERROR_NAMES):
        tp = ((all_preds[:, i] == 1) & (all_labels[:, i] == 1)).sum()
        fp = ((all_preds[:, i] == 1) & (all_labels[:, i] == 0)).sum()
        fn = ((all_preds[:, i] == 0) & (all_labels[:, i] == 1)).sum()
        tn = ((all_preds[:, i] == 0) & (all_labels[:, i] == 0)).sum()

        precision = tp / (tp + fp + 1e-8)
        recall = tp / (tp + fn + 1e-8)
        f1 = 2 * precision * recall / (precision + recall + 1e-8)

        per_class[name] = {
            "precision": precision, "recall": recall, "f1": f1,
            "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        }

    return total_loss / total, correct / total, per_class


# =============================
# 메인
# =============================
def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    data_path = os.path.join(script_dir, "squat_error_dataset.npz")
    model_save_path = os.path.join(script_dir, "squat_error_lstm.pth")

    # 데이터 로드
    if not os.path.exists(data_path):
        print(f"[ERROR] {data_path} not found!")
        print("Run extract_squat_errors.py first.")
        return

    data = np.load(data_path)
    X = data["X"]  # (N, 16, 10)
    y = data["y"]  # (N, 3)

    print(f"[DATA] X: {X.shape}, y: {y.shape}")
    for i, name in enumerate(ERROR_NAMES):
        count = y[:, i].sum()
        pct = y[:, i].mean() * 100
        print(f"  {name:15s}=1: {count:.0f}/{len(y)} ({pct:.1f}%)")
    print(f"  Device: {DEVICE}")

    # Train/Val 분할
    # 다중 라벨이므로 첫 번째 라벨 기준 stratify
    X_train, X_val, y_train, y_val = train_test_split(
        X, y, test_size=0.2, random_state=RANDOM_SEED, stratify=y[:, 0]
    )

    # 데이터 증강 (학습 데이터만)
    X_train_aug, y_train_aug = augment_data(X_train, y_train, noise_scale=0.02, n_aug=3)
    print(f"\n[AUGMENTED]")
    print(f"  Train: {X_train.shape[0]} -> {X_train_aug.shape[0]}")
    print(f"  Val:   {X_val.shape[0]}")

    # 클래스 가중치 계산 (불균형 대응)
    pos_counts = y_train_aug.sum(axis=0)
    neg_counts = len(y_train_aug) - pos_counts
    pos_weight = torch.FloatTensor(neg_counts / (pos_counts + 1e-8)).to(DEVICE)
    print(f"  pos_weight: {pos_weight.cpu().numpy()}")

    # DataLoader
    train_dataset = SquatErrorDataset(X_train_aug, y_train_aug)
    val_dataset = SquatErrorDataset(X_val, y_val)

    train_loader = DataLoader(train_dataset, batch_size=BATCH_SIZE, shuffle=True)
    val_loader = DataLoader(val_dataset, batch_size=BATCH_SIZE, shuffle=False)

    # 모델
    model = SquatErrorLSTM(
        input_dim=10,
        hidden_dim=HIDDEN_DIM,
        num_layers=NUM_LAYERS,
        num_classes=3,
        dropout=DROPOUT,
    ).to(DEVICE)

    param_count = sum(p.numel() for p in model.parameters())
    print(f"\n[MODEL] SquatErrorLSTM")
    print(f"  Parameters: {param_count:,}")
    print(f"  Hidden: {HIDDEN_DIM}, Layers: {NUM_LAYERS}, Bidirectional: True")

    # Loss, Optimizer
    criterion = nn.BCEWithLogitsLoss(pos_weight=pos_weight)
    optimizer = torch.optim.Adam(
        model.parameters(), lr=LEARNING_RATE, weight_decay=WEIGHT_DECAY
    )
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=EPOCHS)

    # 학습
    best_val_f1 = 0
    best_epoch = 0

    print(f"\n{'='*70}")
    print(f"  Training Start (Epochs: {EPOCHS})")
    print(f"{'='*70}")

    for epoch in range(1, EPOCHS + 1):
        train_loss, train_acc = train_one_epoch(model, train_loader, criterion, optimizer)
        val_loss, val_acc, per_class = evaluate(model, val_loader, criterion)
        scheduler.step()

        # 평균 F1
        avg_f1 = np.mean([v["f1"] for v in per_class.values()])

        if avg_f1 > best_val_f1:
            best_val_f1 = avg_f1
            best_epoch = epoch
            torch.save({
                "model_state_dict": model.state_dict(),
                "epoch": epoch,
                "val_f1": avg_f1,
                "val_acc": val_acc,
                "input_dim": 10,
                "hidden_dim": HIDDEN_DIM,
                "num_layers": NUM_LAYERS,
                "num_classes": 3,
                "dropout": DROPOUT,
                "error_names": ERROR_NAMES,
            }, model_save_path)

        if epoch % 10 == 0 or epoch == 1:
            print(f"\n  Epoch {epoch:3d}/{EPOCHS}")
            print(f"    Train Loss: {train_loss:.4f}, Acc: {train_acc:.4f}")
            print(f"    Val   Loss: {val_loss:.4f}, Acc: {val_acc:.4f}")
            for name, metrics in per_class.items():
                print(f"    {name:15s}: P={metrics['precision']:.3f} "
                      f"R={metrics['recall']:.3f} F1={metrics['f1']:.3f} "
                      f"(TP={metrics['tp']}, FP={metrics['fp']}, "
                      f"FN={metrics['fn']}, TN={metrics['tn']})")
            print(f"    Avg F1: {avg_f1:.4f} {'<- BEST' if epoch == best_epoch else ''}")

    print(f"\n{'='*70}")
    print(f"  Training Done!")
    print(f"  Best Epoch: {best_epoch}, Best Val F1: {best_val_f1:.4f}")
    print(f"  Model saved: {model_save_path}")
    print(f"{'='*70}")


if __name__ == "__main__":
    main()
