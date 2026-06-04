"""
근활성도(EMG) 예측 모듈

운동별 경량화 모델을 로드하여 실시간 근활성도를 추론합니다.

지원 운동:
- 스쿼트: 햄스트링 (L_Ham, R_Ham) → 평균 EMG
- 덤벨컬: 이두박근 (L_Bicep, R_Bicep) → 평균 EMG
- 사이드런지: 대퇴사두근 (L_Quad, R_Quad) → 평균 EMG
"""

import os
import sys
import json
import numpy as np
import torch
import torch.nn as nn
from typing import Dict, Optional, Tuple
from collections import deque
from abc import ABC, abstractmethod

# 경로 설정
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
AI_MODELS_DIR = os.path.dirname(SCRIPT_DIR)
PROJECTS_DIR = os.path.join(AI_MODELS_DIR, "projects")

DEVICE = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
SEQ_LEN = 30


# ============================================================
# 모델 정의 (각 운동별 모델 구조)
# ============================================================

class SelfAttention(nn.Module):
    """덤벨컬용 Self-Attention"""
    def __init__(self, hidden_dim, num_heads=4, dropout=0.1):
        super().__init__()
        self.attention = nn.MultiheadAttention(hidden_dim, num_heads, dropout=dropout, batch_first=True)
        self.norm = nn.LayerNorm(hidden_dim)
        self.dropout = nn.Dropout(dropout)

    def forward(self, x):
        attn_out, _ = self.attention(x, x, x)
        return self.norm(x + self.dropout(attn_out))


class BicepEMGModel(nn.Module):
    """덤벨컬 이두박근 EMG 모델 (좌우 독립 출력)"""
    def __init__(self, input_dim, output_dim, hidden_dim, num_heads, num_layers, dropout=0.2, seq_len=30):
        super().__init__()
        self.input_proj = nn.Sequential(
            nn.Linear(input_dim, hidden_dim), nn.LayerNorm(hidden_dim), nn.GELU(), nn.Dropout(dropout)
        )
        self.pos_embed = nn.Parameter(torch.randn(1, seq_len, hidden_dim) * 0.02)
        encoder_layer = nn.TransformerEncoderLayer(
            d_model=hidden_dim, nhead=num_heads, dim_feedforward=hidden_dim * 2,
            dropout=dropout, batch_first=True, activation='gelu'
        )
        self.encoder = nn.TransformerEncoder(encoder_layer, num_layers=num_layers)
        self.self_attention = SelfAttention(hidden_dim, num_heads, dropout)

        self.left_head = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2), nn.GELU(), nn.Dropout(dropout),
            nn.Linear(hidden_dim // 2, hidden_dim // 4), nn.GELU(), nn.Dropout(dropout / 2),
            nn.Linear(hidden_dim // 4, 1)
        )
        self.right_head = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2), nn.GELU(), nn.Dropout(dropout),
            nn.Linear(hidden_dim // 2, hidden_dim // 4), nn.GELU(), nn.Dropout(dropout / 2),
            nn.Linear(hidden_dim // 4, 1)
        )

    def forward(self, x):
        x = self.input_proj(x) + self.pos_embed
        x = self.encoder(x)
        x = self.self_attention(x)
        left_out = self.left_head(x)
        right_out = self.right_head(x)
        return torch.cat([left_out, right_out], dim=-1)


class MuscleSynergyLayer(nn.Module):
    """근육 협응 레이어 (스쿼트/사이드런지용)"""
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


class LowerBodyEMGModel(nn.Module):
    """스쿼트/사이드런지 하체 EMG 모델"""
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


# ============================================================
# 피처 추출 함수
# ============================================================

def compute_angle(p1: np.ndarray, p2: np.ndarray, p3: np.ndarray) -> float:
    """세 점 사이의 각도 코사인값 (p2가 vertex)"""
    v1, v2 = p1 - p2, p3 - p2
    n1, n2 = np.linalg.norm(v1), np.linalg.norm(v2)
    if n1 < 1e-8 or n2 < 1e-8:
        return 1.0
    return np.clip(np.dot(v1, v2) / (n1 * n2), -1.0, 1.0)


def compute_unit_vector(p1: np.ndarray, p2: np.ndarray) -> np.ndarray:
    """두 점 사이의 단위 벡터"""
    v = p2 - p1
    n = np.linalg.norm(v)
    return v / n if n > 1e-8 else np.zeros(3)


def compute_distance(p1: np.ndarray, p2: np.ndarray) -> float:
    """두 점 사이의 거리"""
    return np.linalg.norm(p2 - p1)


# ============================================================
# 추상 베이스 클래스
# ============================================================

class BaseEMGPredictor(ABC):
    """EMG 예측기 베이스 클래스"""

    def __init__(self, model_path: str, scale_params_path: str = None, seq_len: int = SEQ_LEN):
        self.seq_len = seq_len
        self.device = DEVICE
        self.model = None
        self.feature_buffer = deque(maxlen=seq_len)
        self.angles_history = deque(maxlen=3)

        # scale_params (Z-score 정규화 파라미터)
        self.feature_mean = None
        self.feature_std = None
        self._load_scale_params(scale_params_path)

        self._load_model(model_path)

    def _load_scale_params(self, scale_params_path: str):
        """학습 시 사용된 피처 정규화 파라미터 로드"""
        if scale_params_path is None or not os.path.exists(scale_params_path):
            if scale_params_path:
                print(f"[EMG] Scale params not found: {scale_params_path}")
            return

        try:
            with open(scale_params_path, 'r') as f:
                params = json.load(f)

            # 키 이름이 파일마다 다를 수 있음 (feature_means vs feature_mean)
            means = params.get('feature_means') or params.get('feature_mean')
            stds = params.get('feature_stds') or params.get('feature_std')

            if means and stds:
                self.feature_mean = np.array(means, dtype=np.float32)
                self.feature_std = np.array(stds, dtype=np.float32)
                # std가 0인 경우 방지
                self.feature_std = np.maximum(self.feature_std, 1e-8)
                print(f"[EMG] Scale params loaded: {os.path.basename(scale_params_path)} "
                      f"(dim={len(means)})")
            else:
                print(f"[EMG] Scale params missing mean/std keys in {scale_params_path}")
        except Exception as e:
            print(f"[EMG] Failed to load scale params: {e}")

    @abstractmethod
    def _load_model(self, model_path: str):
        """모델 로드 (서브클래스에서 구현)"""
        pass

    @abstractmethod
    def extract_features(self, joints: Dict[str, np.ndarray]) -> np.ndarray:
        """피처 추출 (서브클래스에서 구현)"""
        pass

    @abstractmethod
    def get_target_emg(self, model_output: np.ndarray) -> int:
        """타겟 근육 EMG 추출 (서브클래스에서 구현)"""
        pass

    def _normalize_features(self, features: np.ndarray) -> np.ndarray:
        """Z-score 정규화 적용"""
        if self.feature_mean is not None and self.feature_std is not None:
            return (features - self.feature_mean) / self.feature_std
        return features

    # 디버그 카운터
    _debug_count = 0

    def predict(self, joints: Dict[str, np.ndarray]) -> Tuple[int, int]:
        """
        근활성도 예측

        Args:
            joints: 관절 좌표 딕셔너리

        Returns:
            (left_emg, right_emg) 튜플 (0-100)
        """
        features = self.extract_features(joints)

        # scale_params 정규화 적용
        features = self._normalize_features(features)

        self.feature_buffer.append(features)

        if len(self.feature_buffer) < self.seq_len:
            return 0, 0

        if self.model is None:
            return 0, 0

        seq = np.array(list(self.feature_buffer))[-self.seq_len:]
        seq_tensor = torch.tensor(seq, dtype=torch.float32).unsqueeze(0).to(self.device)

        with torch.no_grad():
            pred = self.model(seq_tensor)
            output = pred[0, -1, :].cpu().numpy()

        left_emg, right_emg = self.get_target_emg(output)

        # [DEBUG] 첫 5회 및 이후 50회마다 출력
        BaseEMGPredictor._debug_count += 1
        if BaseEMGPredictor._debug_count <= 5 or BaseEMGPredictor._debug_count % 50 == 0:
            print(f"[EMG DEBUG #{BaseEMGPredictor._debug_count}] "
                  f"raw_output={output[:4] if len(output) >= 4 else output}, "
                  f"L={left_emg}, R={right_emg}")

        return left_emg, right_emg

    def reset(self):
        """버퍼 초기화"""
        self.feature_buffer.clear()
        self.angles_history.clear()


# ============================================================
# 덤벨컬 EMG 예측기
# ============================================================

class DumbbellCurlEMGPredictor(BaseEMGPredictor):
    """덤벨컬 이두박근 EMG 예측기"""

    # MediaPipe 인덱스
    MP_L_SHOULDER, MP_R_SHOULDER = 11, 12
    MP_L_ELBOW, MP_R_ELBOW = 13, 14
    MP_L_WRIST, MP_R_WRIST = 15, 16
    MP_L_HIP, MP_R_HIP = 23, 24

    # 각도 기반 활성화 파라미터
    ANGLE_MAX_ACTIVATION = 60   # 60도에서 100%
    ANGLE_MIN_ACTIVATION = 150  # 150도에서 0%

    def __init__(self):
        model_dir = os.path.join(PROJECTS_DIR, "덤벨컬모델_경량화_ai모델")
        model_path = os.path.join(model_dir, "best_bicep_3d.pth")
        if not os.path.exists(model_path):
            model_path = os.path.join(model_dir, "final_bicep_3d.pth")
        scale_path = os.path.join(model_dir, "scale_params_3d.json")
        super().__init__(model_path, scale_params_path=scale_path)

    def _load_model(self, model_path: str):
        if not os.path.exists(model_path):
            print(f"[WARN] Bicep model not found: {model_path}")
            self.model = None
            return

        ckpt = torch.load(model_path, map_location=self.device, weights_only=False)
        self.model = BicepEMGModel(
            input_dim=ckpt['input_dim'],
            output_dim=ckpt['output_dim'],
            hidden_dim=ckpt['hidden_dim'],
            num_heads=ckpt['num_heads'],
            num_layers=ckpt['num_layers'],
            seq_len=self.seq_len
        ).to(self.device)
        self.model.load_state_dict(ckpt['model_state_dict'])
        self.model.eval()
        print(f"[EMG] Dumbbell curl model loaded: {os.path.basename(model_path)}")

    def extract_features(self, joints: Dict[str, np.ndarray]) -> np.ndarray:
        """45차원 덤벨컬 피처 추출"""
        ls, rs = joints['L_Shoulder'], joints['R_Shoulder']
        le, re = joints['L_Elbow'], joints['R_Elbow']
        lw, rw = joints['L_Wrist'], joints['R_Wrist']
        lh = joints.get('L_Hip', np.zeros(3))
        rh = joints.get('R_Hip', np.zeros(3))

        features = []

        # 1. 관절 각도 (4)
        l_elbow_angle = compute_angle(ls, le, lw)
        r_elbow_angle = compute_angle(rs, re, rw)
        features.extend([l_elbow_angle, r_elbow_angle])

        shoulder_center = (ls + rs) / 2
        l_shoulder_angle = compute_angle(shoulder_center, ls, le)
        r_shoulder_angle = compute_angle(shoulder_center, rs, re)
        features.extend([l_shoulder_angle, r_shoulder_angle])

        # 2. 뼈 단위벡터 (15)
        for p1, p2 in [(ls, le), (rs, re), (le, lw), (re, rw), (ls, rs)]:
            features.extend(compute_unit_vector(p1, p2).tolist())

        # 3. 보조 피처 (6)
        shoulder_width = np.linalg.norm(rs - ls)
        features.append(shoulder_width)

        l_wrist_rel_y = (lw[1] - ls[1]) / (shoulder_width + 1e-8)
        r_wrist_rel_y = (rw[1] - rs[1]) / (shoulder_width + 1e-8)
        features.extend([l_wrist_rel_y, r_wrist_rel_y])

        l_elbow_rel_y = (le[1] - ls[1]) / (shoulder_width + 1e-8)
        r_elbow_rel_y = (re[1] - rs[1]) / (shoulder_width + 1e-8)
        features.extend([l_elbow_rel_y, r_elbow_rel_y])

        features.append(l_elbow_angle - r_elbow_angle)

        # 4. Bicep 특화 (8)
        l_curl_ratio = (1.0 - l_elbow_angle) / 2.0
        r_curl_ratio = (1.0 - r_elbow_angle) / 2.0
        features.extend([l_curl_ratio, r_curl_ratio])

        l_wrist_height = (ls[1] - lw[1]) / (shoulder_width + 1e-8)
        r_wrist_height = (rs[1] - rw[1]) / (shoulder_width + 1e-8)
        features.extend([l_wrist_height, r_wrist_height])

        vertical = np.array([0, 1, 0])
        l_forearm_vert = np.dot(compute_unit_vector(le, lw), vertical)
        r_forearm_vert = np.dot(compute_unit_vector(re, rw), vertical)
        features.extend([l_forearm_vert, r_forearm_vert])

        l_arm_extend = compute_distance(ls, lw) / (shoulder_width + 1e-8)
        r_arm_extend = compute_distance(rs, rw) / (shoulder_width + 1e-8)
        features.extend([l_arm_extend, r_arm_extend])

        # 5. 모션 피처 (12)
        angles = np.array([l_elbow_angle, r_elbow_angle, l_shoulder_angle, r_shoulder_angle])

        if len(self.angles_history) >= 1:
            vel = angles - self.angles_history[-1]
        else:
            vel = np.zeros(4)

        if len(self.angles_history) >= 2:
            prev_vel = self.angles_history[-1] - self.angles_history[-2]
            acc = vel - prev_vel
        else:
            acc = np.zeros(4)

        self.angles_history.append(angles)

        magnitude = np.abs(vel).sum()
        elbow_vel = vel[:2]
        elbow_acc_mag = np.abs(acc[:2]).sum()

        features.extend(vel.tolist())
        features.extend(acc.tolist())
        features.append(magnitude)
        features.extend(elbow_vel.tolist())
        features.append(elbow_acc_mag)

        return np.array(features, dtype=np.float32)

    def get_target_emg(self, model_output: np.ndarray) -> Tuple[int, int]:
        """좌/우 이두박근 EMG 반환"""
        if self.model is None:
            return 50, 50

        # 모델 출력: [left, right]
        left_raw = float(model_output[0]) * 100
        right_raw = float(model_output[1]) * 100

        left_emg = int(np.clip(left_raw, 0, 100))
        right_emg = int(np.clip(right_raw, 0, 100))

        return left_emg, right_emg


# ============================================================
# 스쿼트 EMG 예측기
# ============================================================

class SquatEMGPredictor(BaseEMGPredictor):
    """스쿼트 햄스트링 EMG 예측기"""

    # 타겟 근육 인덱스: [L_Quad(0), R_Quad(1), L_Ham(2), R_Ham(3), L_Glutt(4), R_Glutt(5)]
    TARGET_INDICES = [2, 3]  # L_Ham, R_Ham

    def __init__(self):
        model_dir = os.path.join(PROJECTS_DIR, "스쿼트모델_경량화_ai모델")
        model_path = os.path.join(model_dir, "best_lower_motion.pth")
        if not os.path.exists(model_path):
            model_path = os.path.join(model_dir, "final_lower_motion.pth")
        scale_path = os.path.join(model_dir, "scale_params_motion.json")
        super().__init__(model_path, scale_params_path=scale_path)

    def _load_model(self, model_path: str):
        if not os.path.exists(model_path):
            print(f"[WARN] Squat model not found: {model_path}")
            self.model = None
            return

        ckpt = torch.load(model_path, map_location=self.device, weights_only=False)
        self.model = LowerBodyEMGModel(
            input_dim=ckpt['input_dim'],
            output_dim=ckpt['output_dim'],
            hidden_dim=ckpt['hidden_dim'],
            num_heads=ckpt['num_heads'],
            num_layers=ckpt['num_layers'],
            seq_len=self.seq_len
        ).to(self.device)
        self.model.load_state_dict(ckpt['model_state_dict'])
        self.model.eval()
        print(f"[EMG] Squat model loaded: {os.path.basename(model_path)}")

    def extract_features(self, joints: Dict[str, np.ndarray]) -> np.ndarray:
        """49차원 스쿼트 피처 추출"""
        l_hip = joints['L_Hip']
        r_hip = joints['R_Hip']
        l_knee = joints['L_Knee']
        r_knee = joints['R_Knee']
        l_ankle = joints['L_Ankle']
        r_ankle = joints['R_Ankle']
        l_foot = joints.get('L_Foot', l_ankle)
        r_foot = joints.get('R_Foot', r_ankle)
        l_shoulder = joints.get('L_Shoulder', l_hip + np.array([0, -0.5, 0]))
        r_shoulder = joints.get('R_Shoulder', r_hip + np.array([0, -0.5, 0]))

        features = []

        # 1. 관절 각도 (6)
        hip_center = (l_hip + r_hip) / 2
        features.append(compute_angle(hip_center, l_hip, l_knee))
        features.append(compute_angle(hip_center, r_hip, r_knee))
        features.append(compute_angle(l_hip, l_knee, l_ankle))
        features.append(compute_angle(r_hip, r_knee, r_ankle))
        features.append(compute_angle(l_knee, l_ankle, l_foot))
        features.append(compute_angle(r_knee, r_ankle, r_foot))

        # 2. 뼈 단위벡터 (21)
        bones = [
            (l_hip, l_knee), (r_hip, r_knee),
            (l_knee, l_ankle), (r_knee, r_ankle),
            (l_ankle, l_foot), (r_ankle, r_foot),
            (l_hip, r_hip),
        ]
        for p1, p2 in bones:
            features.extend(compute_unit_vector(p1, p2).tolist())

        # 3. 보조 피처 (2)
        features.append(l_hip[1] - r_hip[1])
        features.append(l_knee[1] - r_knee[1])

        # 4. 스쿼트 특화 피처 (7)
        ankle_y_avg = (l_ankle[1] + r_ankle[1]) / 2
        hip_y_avg = (l_hip[1] + r_hip[1]) / 2
        squat_depth = hip_y_avg / ankle_y_avg if abs(ankle_y_avg) > 1e-8 else 1.0
        features.append(squat_depth)

        shoulder_center = (l_shoulder + r_shoulder) / 2
        torso_vec = shoulder_center - hip_center
        vertical = np.array([0, 1, 0])
        torso_norm = np.linalg.norm(torso_vec)
        torso_lean = np.dot(torso_vec, vertical) / torso_norm if torso_norm > 1e-8 else 1.0
        features.append(torso_lean)

        features.append(l_knee[0] - l_ankle[0])
        features.append(r_knee[0] - r_ankle[0])

        stance_width = abs(l_ankle[0] - r_ankle[0])
        features.append(stance_width)

        knee_width = abs(l_knee[0] - r_knee[0])
        features.append(knee_width)

        knee_y_avg = (l_knee[1] + r_knee[1]) / 2
        numerator = hip_y_avg - knee_y_avg
        denominator = knee_y_avg - ankle_y_avg
        hip_knee_ratio = numerator / denominator if abs(denominator) > 1e-8 else 0.0
        features.append(hip_knee_ratio)

        # 5. 모션 피처 (13)
        angles = np.array(features[:6], dtype=np.float32)

        if len(self.angles_history) >= 1:
            velocity = angles - self.angles_history[-1]
        else:
            velocity = np.zeros(6, dtype=np.float32)

        if len(self.angles_history) >= 2:
            prev_velocity = self.angles_history[-1] - self.angles_history[-2]
            acceleration = velocity - prev_velocity
        else:
            acceleration = np.zeros(6, dtype=np.float32)

        self.angles_history.append(angles)

        motion_mag = np.abs(velocity).sum()

        features.extend(velocity.tolist())
        features.extend(acceleration.tolist())
        features.append(motion_mag)

        return np.array(features, dtype=np.float32)

    def get_target_emg(self, model_output: np.ndarray) -> Tuple[int, int]:
        """좌/우 햄스트링 EMG 반환"""
        if self.model is None:
            return 50, 50

        # 모델 출력: [L_Quad, R_Quad, L_Ham, R_Ham, L_Glutt, R_Glutt]
        left_raw = float(model_output[2]) * 100  # L_Ham
        right_raw = float(model_output[3]) * 100  # R_Ham

        left_emg = int(np.clip(left_raw, 0, 100))
        right_emg = int(np.clip(right_raw, 0, 100))

        return left_emg, right_emg


# ============================================================
# 사이드런지 EMG 예측기
# ============================================================

class SideLungeEMGPredictor(BaseEMGPredictor):
    """사이드런지 대퇴사두근 EMG 예측기"""

    # 타겟 근육 인덱스
    TARGET_INDICES = [0, 1]  # L_Quad, R_Quad

    def __init__(self):
        model_dir = os.path.join(PROJECTS_DIR, "사이드런지모델_경량화_ai모델")
        model_path = os.path.join(model_dir, "best_sidelunge_motion.pth")
        if not os.path.exists(model_path):
            model_path = os.path.join(model_dir, "final_sidelunge_motion.pth")
        scale_path = os.path.join(model_dir, "scale_params_motion.json")
        super().__init__(model_path, scale_params_path=scale_path)

    def _load_model(self, model_path: str):
        if not os.path.exists(model_path):
            print(f"[WARN] Side lunge model not found: {model_path}")
            self.model = None
            return

        ckpt = torch.load(model_path, map_location=self.device, weights_only=False)
        self.model = LowerBodyEMGModel(
            input_dim=ckpt['input_dim'],
            output_dim=ckpt['output_dim'],
            hidden_dim=ckpt['hidden_dim'],
            num_heads=ckpt['num_heads'],
            num_layers=ckpt['num_layers'],
            seq_len=self.seq_len
        ).to(self.device)
        self.model.load_state_dict(ckpt['model_state_dict'])
        self.model.eval()
        print(f"[EMG] Side lunge model loaded: {os.path.basename(model_path)}")

    def extract_features(self, joints: Dict[str, np.ndarray]) -> np.ndarray:
        """49차원 사이드런지 피처 추출"""
        l_hip = joints['L_Hip']
        r_hip = joints['R_Hip']
        l_knee = joints['L_Knee']
        r_knee = joints['R_Knee']
        l_ankle = joints['L_Ankle']
        r_ankle = joints['R_Ankle']
        l_foot = joints.get('L_Foot', l_ankle)
        r_foot = joints.get('R_Foot', r_ankle)
        l_shoulder = joints.get('L_Shoulder', l_hip + np.array([0, -0.5, 0]))
        r_shoulder = joints.get('R_Shoulder', r_hip + np.array([0, -0.5, 0]))

        features = []

        # 1. 관절 각도 (6)
        hip_center = (l_hip + r_hip) / 2
        features.append(compute_angle(hip_center, l_hip, l_knee))
        features.append(compute_angle(hip_center, r_hip, r_knee))
        l_knee_angle = compute_angle(l_hip, l_knee, l_ankle)
        r_knee_angle = compute_angle(r_hip, r_knee, r_ankle)
        features.append(l_knee_angle)
        features.append(r_knee_angle)
        features.append(compute_angle(l_knee, l_ankle, l_foot))
        features.append(compute_angle(r_knee, r_ankle, r_foot))

        # 2. 뼈 단위벡터 (21)
        bones = [
            (l_hip, l_knee), (r_hip, r_knee),
            (l_knee, l_ankle), (r_knee, r_ankle),
            (l_ankle, l_foot), (r_ankle, r_foot),
            (l_hip, r_hip),
        ]
        for p1, p2 in bones:
            features.extend(compute_unit_vector(p1, p2).tolist())

        # 3. 보조 피처 (2)
        features.append(l_hip[1] - r_hip[1])
        features.append(l_knee[1] - r_knee[1])

        # 4. 사이드런지 특화 피처 (7)
        feet_center_x = (l_ankle[0] + r_ankle[0]) / 2
        hip_center_x = hip_center[0]
        lateral_shift = hip_center_x - feet_center_x
        features.append(lateral_shift)

        knee_asymmetry = l_knee_angle - r_knee_angle
        features.append(knee_asymmetry)

        extended_leg_angle = max(l_knee_angle, r_knee_angle)
        features.append(extended_leg_angle)

        hip_lateral_tilt = l_hip[1] - r_hip[1]
        features.append(hip_lateral_tilt)

        ankle_x_dist = abs(l_ankle[0] - r_ankle[0])
        hip_width = abs(l_hip[0] - r_hip[0])
        stance_width_ratio = ankle_x_dist / hip_width if hip_width > 1e-8 else 1.0
        features.append(stance_width_ratio)

        shoulder_center = (l_shoulder + r_shoulder) / 2
        trunk_lateral_lean = shoulder_center[0] - hip_center[0]
        features.append(trunk_lateral_lean)

        bent_knee_side = np.sign(knee_asymmetry)
        weight_indicator = lateral_shift * bent_knee_side
        features.append(weight_indicator)

        # 5. 모션 피처 (13)
        angles = np.array(features[:6], dtype=np.float32)

        if len(self.angles_history) >= 1:
            velocity = angles - self.angles_history[-1]
        else:
            velocity = np.zeros(6, dtype=np.float32)

        if len(self.angles_history) >= 2:
            prev_velocity = self.angles_history[-1] - self.angles_history[-2]
            acceleration = velocity - prev_velocity
        else:
            acceleration = np.zeros(6, dtype=np.float32)

        self.angles_history.append(angles)

        motion_mag = np.abs(velocity).sum()

        features.extend(velocity.tolist())
        features.extend(acceleration.tolist())
        features.append(motion_mag)

        return np.array(features, dtype=np.float32)

    def get_target_emg(self, model_output: np.ndarray) -> Tuple[int, int]:
        """좌/우 대퇴사두근 EMG 반환"""
        if self.model is None:
            return 50, 50

        # 모델 출력: [L_Quad, R_Quad, L_Ham, R_Ham, L_Glutt, R_Glutt]
        left_raw = float(model_output[0]) * 100  # L_Quad
        right_raw = float(model_output[1]) * 100  # R_Quad

        left_emg = int(np.clip(left_raw, 0, 100))
        right_emg = int(np.clip(right_raw, 0, 100))

        return left_emg, right_emg


# ============================================================
# 팩토리 함수
# ============================================================

def get_emg_predictor(exercise_type: str) -> BaseEMGPredictor:
    """
    운동 유형에 맞는 EMG 예측기 반환

    Args:
        exercise_type: "squat", "dumbbell_curl", "side_lunge"

    Returns:
        해당 운동 전용 EMGPredictor
    """
    predictors = {
        "squat": SquatEMGPredictor,
        "dumbbell_curl": DumbbellCurlEMGPredictor,
        "side_lunge": SideLungeEMGPredictor,
    }

    if exercise_type not in predictors:
        raise ValueError(f"Unknown exercise type: {exercise_type}")

    return predictors[exercise_type]()


# ============================================================
# 테스트 코드
# ============================================================

if __name__ == "__main__":
    print("=" * 50)
    print("EMG Predictor 테스트")
    print("=" * 50)

    # 테스트 관절 데이터 (가상)
    test_joints_bicep = {
        'L_Shoulder': np.array([0.3, 0.3, 0.0]),
        'R_Shoulder': np.array([0.7, 0.3, 0.0]),
        'L_Elbow': np.array([0.3, 0.5, 0.0]),
        'R_Elbow': np.array([0.7, 0.5, 0.0]),
        'L_Wrist': np.array([0.3, 0.7, 0.0]),
        'R_Wrist': np.array([0.7, 0.7, 0.0]),
        'L_Hip': np.array([0.4, 0.6, 0.0]),
        'R_Hip': np.array([0.6, 0.6, 0.0]),
    }

    test_joints_squat = {
        'L_Hip': np.array([0.4, 0.5, 0.0]),
        'R_Hip': np.array([0.6, 0.5, 0.0]),
        'L_Knee': np.array([0.4, 0.7, 0.0]),
        'R_Knee': np.array([0.6, 0.7, 0.0]),
        'L_Ankle': np.array([0.4, 0.9, 0.0]),
        'R_Ankle': np.array([0.6, 0.9, 0.0]),
        'L_Foot': np.array([0.4, 0.95, 0.0]),
        'R_Foot': np.array([0.6, 0.95, 0.0]),
        'L_Shoulder': np.array([0.4, 0.3, 0.0]),
        'R_Shoulder': np.array([0.6, 0.3, 0.0]),
    }

    # 덤벨컬 테스트
    print("\n[덤벨컬 테스트]")
    try:
        bicep_predictor = get_emg_predictor("dumbbell_curl")
        for i in range(35):
            left, right = bicep_predictor.predict(test_joints_bicep)
        print(f"  Left Bicep: {left}, Right Bicep: {right}")
    except Exception as e:
        print(f"  Error: {e}")

    # 스쿼트 테스트
    print("\n[스쿼트 테스트]")
    try:
        squat_predictor = get_emg_predictor("squat")
        for i in range(35):
            left, right = squat_predictor.predict(test_joints_squat)
        print(f"  Left Ham: {left}, Right Ham: {right}")
    except Exception as e:
        print(f"  Error: {e}")

    # 사이드런지 테스트
    print("\n[사이드런지 테스트]")
    try:
        lunge_predictor = get_emg_predictor("side_lunge")
        for i in range(35):
            left, right = lunge_predictor.predict(test_joints_squat)
        print(f"  Left Quad: {left}, Right Quad: {right}")
    except Exception as e:
        print(f"  Error: {e}")
