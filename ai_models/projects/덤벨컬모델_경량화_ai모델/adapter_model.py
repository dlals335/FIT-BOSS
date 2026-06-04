"""
개인화 어댑터 모델

구조:
- Base Model (frozen): 기존 BicepEMGModel - 학습된 가중치 고정
- Personal Adapter: Linear(2→16) → ReLU → Linear(16→2)

사용법:
    from adapter_model import PersonalizedBicepModel

    # 개인화 모델 생성 (베이스 모델 자동 로드 + 고정)
    model = PersonalizedBicepModel(user_id=1)

    # 어댑터만 학습
    model.train_adapter(X_train, y_train, epochs=50)

    # 개인화 추론
    output = model.forward(features)
"""
import os
import torch
import torch.nn as nn
import numpy as np
from typing import Optional, Tuple

DATA_DIR = os.path.dirname(os.path.abspath(__file__))
ADAPTERS_DIR = os.path.join(DATA_DIR, 'adapters')
# 백엔드 어댑터 디렉토리 (서버 동기화용)
BACKEND_ADAPTERS_DIR = os.path.join(DATA_DIR, '..', '..', '..', 'backend', 'adapters')
DEVICE = torch.device('cuda' if torch.cuda.is_available() else 'cpu')

# 하이퍼파라미터 (베이스 모델과 동일)
SEQ_LEN = 30
HIDDEN_DIM = 128
NUM_HEADS = 4
NUM_LAYERS = 3


# ========== 베이스 모델 (기존과 동일) ==========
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
    """베이스 모델 (좌우 독립 출력)"""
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


# ========== 개인화 어댑터 레이어 ==========
class PersonalAdapter(nn.Module):
    """
    개인화 어댑터 레이어

    베이스 모델 출력(2) → 16 → ReLU → 2
    - 사용자별 EMG 특성 보정
    - 근육량/체지방 차이 학습
    """
    def __init__(self, input_dim=2, hidden_dim=16, output_dim=2):
        super().__init__()
        self.adapter = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, output_dim)
        )

        # 가중치 초기화 (항등 변환에 가깝게)
        self._init_identity()

    def _init_identity(self):
        """초기에는 거의 항등 변환이 되도록 초기화"""
        with torch.no_grad():
            # 첫 번째 레이어: 입력을 확장
            nn.init.xavier_uniform_(self.adapter[0].weight)
            nn.init.zeros_(self.adapter[0].bias)

            # 마지막 레이어: 작은 가중치로 초기화
            nn.init.xavier_uniform_(self.adapter[2].weight, gain=0.1)
            nn.init.zeros_(self.adapter[2].bias)

    def forward(self, x):
        # 잔차 연결: base_output + adapter_adjustment
        return x + self.adapter(x)


# ========== 개인화 모델 (베이스 + 어댑터) ==========
class PersonalizedBicepModel(nn.Module):
    """
    개인화 덤벨컬 EMG 모델

    구조: Base Model (frozen) → Personal Adapter (trainable)
    """
    def __init__(self, user_id: int, base_model_path: Optional[str] = None):
        super().__init__()
        self.user_id = user_id
        self.device = DEVICE

        # 베이스 모델 경로
        if base_model_path is None:
            base_model_path = os.path.join(DATA_DIR, 'best_bicep_3d.pth')

        # 베이스 모델 로드
        self.base_model = self._load_base_model(base_model_path)

        # 베이스 모델 고정 (Freezing)
        self._freeze_base_model()

        # 개인화 어댑터 추가
        self.adapter = PersonalAdapter(input_dim=2, hidden_dim=16, output_dim=2)

        # 어댑터 가중치 로드 시도
        self.adapter_loaded = self._try_load_adapter()

        self.to(self.device)

    def _load_base_model(self, path: str) -> BicepEMGModel:
        """베이스 모델 로드"""
        if not os.path.exists(path):
            raise FileNotFoundError(f"베이스 모델을 찾을 수 없습니다: {path}")

        ckpt = torch.load(path, map_location=self.device, weights_only=False)

        model = BicepEMGModel(
            input_dim=ckpt['input_dim'],
            output_dim=ckpt['output_dim'],
            hidden_dim=ckpt['hidden_dim'],
            num_heads=ckpt['num_heads'],
            num_layers=ckpt['num_layers'],
            seq_len=ckpt.get('seq_len', SEQ_LEN)
        )
        model.load_state_dict(ckpt['model_state_dict'])

        print(f"[Base Model] 로드 완료: {os.path.basename(path)}")
        print(f"  - Input: {ckpt['input_dim']}, Output: {ckpt['output_dim']}")

        return model

    def _freeze_base_model(self):
        """베이스 모델 가중치 고정"""
        for param in self.base_model.parameters():
            param.requires_grad = False

        self.base_model.eval()
        print("[Base Model] 가중치 고정됨 (requires_grad=False)")

    def _try_load_adapter(self) -> bool:
        """
        사용자 어댑터 가중치 로드 시도

        로드 우선순위:
        1. 로컬 어댑터 (ai_models/.../adapters/)
        2. 백엔드 어댑터 (backend/adapters/)
        """
        # 1. 로컬 어댑터 확인
        local_path = self.get_adapter_path(local=True)
        if os.path.exists(local_path):
            ckpt = torch.load(local_path, map_location=self.device, weights_only=False)
            self.adapter.load_state_dict(ckpt['adapter_state_dict'])
            print(f"[Adapter] 사용자 {self.user_id} 어댑터 로드 완료 (로컬)")
            return True

        # 2. 백엔드 어댑터 확인
        backend_path = self.get_adapter_path(local=False)
        if os.path.exists(backend_path):
            ckpt = torch.load(backend_path, map_location=self.device, weights_only=False)
            self.adapter.load_state_dict(ckpt['adapter_state_dict'])
            print(f"[Adapter] 사용자 {self.user_id} 어댑터 로드 완료 (백엔드)")
            return True

        print(f"[Adapter] 사용자 {self.user_id} 어댑터 없음 (기본값 사용)")
        return False

    def get_adapter_path(self, local: bool = True) -> str:
        """
        사용자별 어댑터 경로

        Args:
            local: True면 로컬 경로, False면 백엔드 경로
        """
        if local:
            os.makedirs(ADAPTERS_DIR, exist_ok=True)
            return os.path.join(ADAPTERS_DIR, f'user_{self.user_id}_adapter.pth')
        else:
            backend_user_dir = os.path.join(BACKEND_ADAPTERS_DIR, f'user_{self.user_id}')
            os.makedirs(backend_user_dir, exist_ok=True)
            return os.path.join(backend_user_dir, 'adapter.pth')

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """
        순전파

        Args:
            x: 입력 시퀀스 (batch, seq_len, features) 또는 (seq_len, features)

        Returns:
            개인화된 EMG 예측 (batch, seq_len, 2) 또는 (seq_len, 2)
        """
        # 배치 차원 추가
        squeeze_output = False
        if x.dim() == 2:
            x = x.unsqueeze(0)
            squeeze_output = True

        # 베이스 모델 추론 (고정)
        with torch.no_grad():
            base_output = self.base_model(x)

        # 어댑터 적용 (학습 가능)
        adapted_output = self.adapter(base_output)

        # 출력 범위 제한 (0~1)
        adapted_output = torch.clamp(adapted_output, 0, 1)

        if squeeze_output:
            adapted_output = adapted_output.squeeze(0)

        return adapted_output

    def save_adapter(self, metrics: Optional[dict] = None, sync_to_backend: bool = False):
        """
        어댑터 가중치 저장

        Args:
            metrics: 학습 메트릭스 (에폭, 손실 등)
            sync_to_backend: True면 백엔드 디렉토리에도 저장
        """
        save_data = {
            'user_id': self.user_id,
            'adapter_state_dict': self.adapter.state_dict(),
            'metrics': metrics or {}
        }

        # 로컬 저장
        local_path = self.get_adapter_path(local=True)
        torch.save(save_data, local_path)
        print(f"[Adapter] 저장 완료 (로컬): {local_path}")

        # 백엔드 동기화 (옵션)
        if sync_to_backend:
            backend_path = self.get_adapter_path(local=False)
            torch.save(save_data, backend_path)
            print(f"[Adapter] 저장 완료 (백엔드): {backend_path}")

            # 메트릭스 JSON도 저장
            if metrics:
                import json
                metrics_path = os.path.join(os.path.dirname(backend_path), 'metrics.json')
                with open(metrics_path, 'w') as f:
                    json.dump(metrics, f, indent=2)

    def sync_to_backend(self) -> bool:
        """로컬 어댑터를 백엔드로 동기화"""
        local_path = self.get_adapter_path(local=True)
        if not os.path.exists(local_path):
            print(f"[Adapter] 로컬 어댑터 없음 - 동기화 불가")
            return False

        import shutil
        backend_path = self.get_adapter_path(local=False)
        shutil.copy2(local_path, backend_path)
        print(f"[Adapter] 백엔드 동기화 완료: {backend_path}")
        return True

    def sync_from_backend(self) -> bool:
        """백엔드 어댑터를 로컬로 동기화"""
        backend_path = self.get_adapter_path(local=False)
        if not os.path.exists(backend_path):
            print(f"[Adapter] 백엔드 어댑터 없음 - 동기화 불가")
            return False

        import shutil
        local_path = self.get_adapter_path(local=True)
        shutil.copy2(backend_path, local_path)
        print(f"[Adapter] 로컬 동기화 완료: {local_path}")

        # 다시 로드
        self._try_load_adapter()
        return True

    def get_trainable_params(self):
        """학습 가능한 파라미터만 반환 (어댑터)"""
        return self.adapter.parameters()

    def train_mode(self):
        """학습 모드 (어댑터만)"""
        self.base_model.eval()  # 베이스는 항상 eval
        self.adapter.train()

    def eval_mode(self):
        """평가 모드"""
        self.base_model.eval()
        self.adapter.eval()


# ========== 유틸리티 함수 ==========
def get_all_user_adapters() -> list:
    """모든 사용자 어댑터 목록"""
    if not os.path.exists(ADAPTERS_DIR):
        return []

    adapters = []
    for f in os.listdir(ADAPTERS_DIR):
        if f.startswith('user_') and f.endswith('_adapter.pth'):
            user_id = int(f.split('_')[1])
            adapters.append(user_id)

    return sorted(adapters)


def delete_user_adapter(user_id: int) -> bool:
    """사용자 어댑터 삭제"""
    path = os.path.join(ADAPTERS_DIR, f'user_{user_id}_adapter.pth')
    if os.path.exists(path):
        os.remove(path)
        print(f"[Adapter] 사용자 {user_id} 어댑터 삭제됨")
        return True
    return False


# ========== 테스트 ==========
if __name__ == "__main__":
    print("=" * 60)
    print("개인화 어댑터 모델 테스트")
    print("=" * 60)

    # 모델 생성
    model = PersonalizedBicepModel(user_id=1)

    # 파라미터 수 확인
    base_params = sum(p.numel() for p in model.base_model.parameters())
    adapter_params = sum(p.numel() for p in model.adapter.parameters())
    trainable_params = sum(p.numel() for p in model.get_trainable_params())

    print(f"\n파라미터 수:")
    print(f"  - Base Model: {base_params:,} (고정)")
    print(f"  - Adapter: {adapter_params:,} (학습 가능)")
    print(f"  - 학습 가능 총: {trainable_params:,}")

    # 테스트 입력
    dummy_input = torch.randn(1, SEQ_LEN, 45).to(DEVICE)  # 45차원 피처

    model.eval_mode()
    with torch.no_grad():
        output = model(dummy_input)

    print(f"\n입력: {dummy_input.shape}")
    print(f"출력: {output.shape}")
    print(f"출력 값 (마지막 프레임): L={output[0, -1, 0]:.4f}, R={output[0, -1, 1]:.4f}")
