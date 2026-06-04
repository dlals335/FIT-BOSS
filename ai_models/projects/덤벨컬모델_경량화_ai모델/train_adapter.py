"""
개인화 어댑터 로컬 학습

캘리브레이션 데이터를 사용하여 어댑터만 학습
- CPU로 수 초 내 완료
- MSE 손실 함수
- 사용자 전용 가중치 저장

실행: python train_adapter.py --user_id 1
"""
import os
import glob
import json
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset
from tqdm import tqdm

from adapter_model import PersonalizedBicepModel, ADAPTERS_DIR

DATA_DIR = os.path.dirname(os.path.abspath(__file__))
CALIBRATION_DIR = os.getenv('CALIBRATION_DIR', os.path.join(DATA_DIR, 'calibration_data'))
DEVICE = torch.device('cuda' if torch.cuda.is_available() else 'cpu')

# 하이퍼파라미터
EPOCHS = 100
BATCH_SIZE = 16
LR = 0.01
EARLY_STOP_PATIENCE = 15


def load_calibration_data(user_id: int):
    """
    사용자 캘리브레이션 데이터 로드

    Returns:
        (X_train, y_train) or None
    """
    user_dir = os.path.join(CALIBRATION_DIR, f'user_{user_id}')

    if not os.path.exists(user_dir):
        print(f"[ERROR] 캘리브레이션 데이터 없음: {user_dir}")
        return None, None

    # 최신 데이터 찾기
    x_files = sorted(glob.glob(os.path.join(user_dir, 'X_calibration_*.npy')))
    y_files = sorted(glob.glob(os.path.join(user_dir, 'y_calibration_*.npy')))

    if not x_files or not y_files:
        print(f"[ERROR] 캘리브레이션 데이터 파일 없음")
        return None, None

    # 가장 최근 파일 사용
    X = np.load(x_files[-1])
    y = np.load(y_files[-1])

    print(f"[DATA] 로드 완료: {os.path.basename(x_files[-1])}")
    print(f"  - X: {X.shape}")
    print(f"  - y: {y.shape}")

    return X, y


def train_adapter(user_id: int, epochs: int = EPOCHS, verbose: bool = True):
    """
    어댑터 학습

    Args:
        user_id: 사용자 ID
        epochs: 학습 에폭 수
        verbose: 상세 출력 여부

    Returns:
        학습된 모델 또는 None
    """
    print("=" * 60)
    print(f"개인화 어댑터 학습 - User {user_id}")
    print("=" * 60)

    # 데이터 로드
    X, y = load_calibration_data(user_id)
    if X is None:
        return None

    # 데이터 분할 (80% train, 20% val)
    n_samples = len(X)
    n_train = int(n_samples * 0.8)

    indices = np.random.permutation(n_samples)
    train_idx, val_idx = indices[:n_train], indices[n_train:]

    X_train, y_train = X[train_idx], y[train_idx]
    X_val, y_val = X[val_idx], y[val_idx]

    print(f"\n데이터 분할:")
    print(f"  - Train: {len(X_train)}")
    print(f"  - Val: {len(X_val)}")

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

    # 모델 생성
    model = PersonalizedBicepModel(user_id=user_id)
    model.to(DEVICE)

    # 손실 함수 및 옵티마이저 (어댑터 파라미터만)
    criterion = nn.MSELoss()
    optimizer = torch.optim.Adam(model.get_trainable_params(), lr=LR)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
        optimizer, mode='min', factor=0.5, patience=5
    )

    # 학습
    best_val_loss = float('inf')
    patience_counter = 0
    train_losses = []
    val_losses = []

    print(f"\n학습 시작 (Epochs: {epochs})")
    print("-" * 40)

    for epoch in range(epochs):
        # Train
        model.train_mode()
        train_loss = 0

        for X_batch, y_batch in train_loader:
            X_batch = X_batch.to(DEVICE)
            y_batch = y_batch.to(DEVICE)

            optimizer.zero_grad()
            pred = model(X_batch)
            loss = criterion(pred, y_batch)
            loss.backward()
            optimizer.step()

            train_loss += loss.item()

        train_loss /= len(train_loader)
        train_losses.append(train_loss)

        # Validation
        model.eval_mode()
        val_loss = 0

        with torch.no_grad():
            for X_batch, y_batch in val_loader:
                X_batch = X_batch.to(DEVICE)
                y_batch = y_batch.to(DEVICE)

                pred = model(X_batch)
                loss = criterion(pred, y_batch)
                val_loss += loss.item()

        val_loss /= len(val_loader)
        val_losses.append(val_loss)

        scheduler.step(val_loss)

        # 로깅
        if verbose and ((epoch + 1) % 10 == 0 or epoch == 0):
            print(f"Epoch {epoch+1:3d}/{epochs} | "
                  f"Train: {train_loss:.6f} | Val: {val_loss:.6f} | "
                  f"LR: {optimizer.param_groups[0]['lr']:.6f}")

        # 최적 모델 저장
        if val_loss < best_val_loss:
            best_val_loss = val_loss
            patience_counter = 0

            # 어댑터 저장
            metrics = {
                'epoch': epoch + 1,
                'train_loss': train_loss,
                'val_loss': val_loss,
                'train_samples': len(X_train),
                'val_samples': len(X_val)
            }
            model.save_adapter(metrics)
        else:
            patience_counter += 1
            if patience_counter >= EARLY_STOP_PATIENCE:
                print(f"\nEarly stopping at epoch {epoch + 1}")
                break

    # 결과
    print("\n" + "=" * 60)
    print("학습 완료!")
    print(f"Best Val Loss: {best_val_loss:.6f}")
    print(f"어댑터 저장됨: {model.get_adapter_path()}")
    print("=" * 60)

    return model


def evaluate_adapter(user_id: int):
    """어댑터 성능 평가"""
    print("=" * 60)
    print(f"어댑터 평가 - User {user_id}")
    print("=" * 60)

    # 데이터 로드
    X, y = load_calibration_data(user_id)
    if X is None:
        return

    X_tensor = torch.tensor(X, dtype=torch.float32).to(DEVICE)
    y_tensor = torch.tensor(y, dtype=torch.float32).to(DEVICE)

    # 베이스 모델만
    from adapter_model import BicepEMGModel
    base_path = os.path.join(DATA_DIR, 'best_bicep_3d.pth')
    ckpt = torch.load(base_path, map_location=DEVICE, weights_only=False)

    base_model = BicepEMGModel(
        input_dim=ckpt['input_dim'],
        output_dim=ckpt['output_dim'],
        hidden_dim=ckpt['hidden_dim'],
        num_heads=ckpt['num_heads'],
        num_layers=ckpt['num_layers'],
        seq_len=ckpt.get('seq_len', 30)
    ).to(DEVICE)
    base_model.load_state_dict(ckpt['model_state_dict'])
    base_model.eval()

    # 개인화 모델
    personal_model = PersonalizedBicepModel(user_id=user_id)
    personal_model.eval_mode()

    # 평가
    criterion = nn.MSELoss()

    with torch.no_grad():
        # 베이스 모델 예측
        base_pred = torch.clamp(base_model(X_tensor), 0, 1)
        base_loss = criterion(base_pred, y_tensor)

        # 개인화 모델 예측
        personal_pred = personal_model(X_tensor)
        personal_loss = criterion(personal_pred, y_tensor)

    print(f"\n성능 비교:")
    print(f"  - Base Model MSE:     {base_loss.item():.6f}")
    print(f"  - Personal Model MSE: {personal_loss.item():.6f}")
    print(f"  - 개선율: {((base_loss - personal_loss) / base_loss * 100).item():.1f}%")

    # 샘플 비교
    print(f"\n샘플 출력 비교 (마지막 프레임):")
    for i in range(min(3, len(X))):
        print(f"  Sample {i+1}:")
        print(f"    실제:   L={y_tensor[i, -1, 0]:.3f}, R={y_tensor[i, -1, 1]:.3f}")
        print(f"    베이스: L={base_pred[i, -1, 0]:.3f}, R={base_pred[i, -1, 1]:.3f}")
        print(f"    개인화: L={personal_pred[i, -1, 0]:.3f}, R={personal_pred[i, -1, 1]:.3f}")


def main():
    import argparse
    parser = argparse.ArgumentParser(description='어댑터 학습')
    parser.add_argument('--user_id', type=int, required=True, help='사용자 ID')
    parser.add_argument('--epochs', type=int, default=EPOCHS, help='학습 에폭')
    parser.add_argument('--eval', action='store_true', help='평가 모드')
    args = parser.parse_args()

    if args.eval:
        evaluate_adapter(args.user_id)
    else:
        model = train_adapter(args.user_id, epochs=args.epochs)
        if model:
            evaluate_adapter(args.user_id)


if __name__ == '__main__':
    main()
