"""
LSTM 기반 실시간 오류 검출 모듈

운동별 오류 분류:
- 덤벨컬: elbow_forward (팔꿈치 전방 이동), body_swing (몸 반동)
- 스쿼트: knee_valgus (무릎 안쪽 모임), depth_shallow (깊이 부족), weight_shift (좌우 불균형)

특성 정의:
- 덤벨컬: 12개 특성 (extract_curl_errors.py compute_frame_features 동일)
- 스쿼트: 10개 특성 (extract_squat_errors.py CSV 컬럼 동일)
"""

import os
import math
import numpy as np
import torch
import torch.nn as nn
from typing import Dict, Optional, Tuple
from collections import deque
from abc import ABC, abstractmethod

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
AI_MODELS_DIR = os.path.dirname(SCRIPT_DIR)
PROJECTS_DIR = os.path.join(AI_MODELS_DIR, "projects")
DEVICE = torch.device('cuda' if torch.cuda.is_available() else 'cpu')

SEQ_LEN = 16


# ============================================================
# LSTM 모델 정의 (train_*_error_lstm.py 와 동일 구조)
# ============================================================

class ErrorLSTM(nn.Module):
    """Bidirectional LSTM + Attention → 오류 확률"""

    def __init__(self, input_dim, hidden_dim=64, num_layers=2,
                 num_classes=2, dropout=0.3):
        super().__init__()
        self.input_norm = nn.LayerNorm(input_dim)
        self.lstm = nn.LSTM(
            input_size=input_dim, hidden_size=hidden_dim,
            num_layers=num_layers, batch_first=True,
            dropout=dropout if num_layers > 1 else 0,
            bidirectional=True,
        )
        self.attention = nn.Sequential(
            nn.Linear(hidden_dim * 2, 1),
            nn.Tanh(),
        )
        self.classifier = nn.Sequential(
            nn.Linear(hidden_dim * 2, 32),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(32, num_classes),
        )

    def forward(self, x):
        x = self.input_norm(x)
        lstm_out, _ = self.lstm(x)
        attn_weights = torch.softmax(self.attention(lstm_out), dim=1)
        context = (lstm_out * attn_weights).sum(dim=1)
        return self.classifier(context)


# ============================================================
# 기하 유틸리티
# ============================================================

def angle_3d(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> float:
    """∠ABC (b=꼭지점), degrees 반환"""
    ba = a - b
    bc = c - b
    na, nc = np.linalg.norm(ba), np.linalg.norm(bc)
    if na < 1e-6 or nc < 1e-6:
        return 0.0
    cos_v = np.clip(np.dot(ba, bc) / (na * nc), -1.0, 1.0)
    return math.degrees(math.acos(cos_v))


def angle_with_vertical_yup(vec: np.ndarray) -> float:
    """
    벡터와 수직(Y-up) 축 사이의 각도 (degrees).
    MediaPipe는 Y-down이므로 호출 전에 Y를 반전해야 함.
    """
    norm = np.linalg.norm(vec)
    if norm < 1e-6:
        return 0.0
    cos_v = np.clip(vec[1] / norm, -1.0, 1.0)
    return math.degrees(math.acos(cos_v))


# ============================================================
# 추상 베이스 클래스
# ============================================================

class BaseErrorClassifier(ABC):
    """오류 분류기 베이스 클래스"""

    def __init__(self, model_path: str, input_dim: int, num_classes: int):
        self.seq_len = SEQ_LEN
        self.device = DEVICE
        self.feature_queue = deque(maxlen=SEQ_LEN)
        self.model = None
        self.error_names: list = []
        self._load_model(model_path, input_dim, num_classes)

    def _load_model(self, model_path: str, input_dim: int, num_classes: int):
        if not os.path.exists(model_path):
            print(f"[ErrorClassifier] Model not found: {model_path}")
            return

        ckpt = torch.load(model_path, map_location=self.device, weights_only=False)
        self.model = ErrorLSTM(
            input_dim=ckpt.get('input_dim', input_dim),
            hidden_dim=ckpt.get('hidden_dim', 64),
            num_layers=ckpt.get('num_layers', 2),
            num_classes=ckpt.get('num_classes', num_classes),
            dropout=ckpt.get('dropout', 0.3),
        ).to(self.device)
        self.model.load_state_dict(ckpt['model_state_dict'])
        self.model.eval()

        if 'error_names' in ckpt:
            self.error_names = ckpt['error_names']

        val_f1 = ckpt.get('val_f1', 0)
        print(f"[ErrorClassifier] Loaded: {os.path.basename(model_path)} "
              f"(epoch={ckpt.get('epoch', '?')}, F1={val_f1:.3f})")

    @abstractmethod
    def extract_features(self, joints: Dict[str, np.ndarray]) -> np.ndarray:
        """MediaPipe joints → 특성 벡터"""
        pass

    def predict(self, joints: Dict[str, np.ndarray]) -> Optional[Dict[str, float]]:
        """
        16프레임 윈도우가 차면 오류 확률 반환.

        Returns:
            {"error_name": probability, ...} 또는 None (큐 미충족 / 모델 없음)
        """
        features = self.extract_features(joints)
        self.feature_queue.append(features)

        if len(self.feature_queue) < self.seq_len:
            return None

        if self.model is None:
            return None

        seq = np.array(list(self.feature_queue))
        seq_tensor = torch.tensor(seq, dtype=torch.float32).unsqueeze(0).to(self.device)

        with torch.no_grad():
            logits = self.model(seq_tensor)
            probs = torch.sigmoid(logits).cpu().numpy()[0]

        return {name: float(prob) for name, prob in zip(self.error_names, probs)}

    def reset(self):
        """버퍼 초기화"""
        self.feature_queue.clear()


# ============================================================
# 덤벨컬 오류 분류기 (12 features → 2 errors)
# ============================================================

class CurlErrorClassifier(BaseErrorClassifier):
    """
    덤벨컬 오류 2종 분류.

    특성 12개 (extract_curl_errors.py compute_frame_features 동일):
      [0-1]  elbow_forward_L/R   : 팔꿈치 전방 비율
      [2-3]  upper_arm_angle_L/R : 상완 들림 각도 /180
      [4]    spine_tilt          : 척추 수평 기울기 비율
      [5]    torso_angle         : 몸통 수직 대비 각도 /180
      [6]    torso_sway          : 몸통 중심 이동량 (기준 대비)
      [7]    shoulder_y_delta    : 어깨 높이 변화 (기준 대비)
      [8-10] elbow_angle_L/R/avg: 팔꿈치 각도 /180
      [11]   phase_numeric       : EXT=1, MID=0.5, CURL=0
    """

    def __init__(self):
        self.error_names = ["elbow_forward", "body_swing"]
        self.ref_joints = None  # 기준 프레임 (첫 프레임)

        model_dir = os.path.join(PROJECTS_DIR, "덤벨컬 오류분류ai모델")
        model_path = os.path.join(model_dir, "curl_error_lstm.pth")
        super().__init__(model_path, input_dim=12, num_classes=2)

    def extract_features(self, joints: Dict[str, np.ndarray]) -> np.ndarray:
        feat = np.zeros(12, dtype=np.float64)

        ls = joints.get('L_Shoulder')
        rs = joints.get('R_Shoulder')
        le = joints.get('L_Elbow')
        re = joints.get('R_Elbow')
        lw = joints.get('L_Wrist')
        rw = joints.get('R_Wrist')
        lh = joints.get('L_Hip')
        rh = joints.get('R_Hip')

        if any(v is None for v in [ls, rs, le, re, lw, rw, lh, rh]):
            return feat

        mid_hip = (lh + rh) / 2.0
        shoulder_center = (ls + rs) / 2.0

        # 기준 프레임 저장 (첫 프레임)
        if self.ref_joints is None:
            self.ref_joints = {
                'MidHip': mid_hip.copy(),
                'ShoulderCenter': shoulder_center.copy(),
            }

        # 정규화 기준: 몸통 길이
        torso_len = np.linalg.norm(shoulder_center - mid_hip)
        if torso_len < 1e-6:
            torso_len = 1.0

        # [0-1] 팔꿈치 전방 비율 (수평/수직)
        for i, (s, e) in enumerate([(ls, le), (rs, re)]):
            horiz = math.sqrt((e[0] - s[0]) ** 2 + (e[2] - s[2]) ** 2)
            vert = abs(e[1] - s[1])
            feat[i] = horiz / (vert + 1e-6)

        # [2-3] 상완 들림 각도 (MidHip → Shoulder → Elbow)
        feat[2] = angle_3d(mid_hip, ls, le) / 180.0
        feat[3] = angle_3d(mid_hip, rs, re) / 180.0

        # [4] 척추 기울기 (수평/전체 비율)
        spine_vec = shoulder_center - mid_hip
        spine_norm = np.linalg.norm(spine_vec)
        if spine_norm > 1e-6:
            horiz_comp = math.sqrt(spine_vec[0] ** 2 + spine_vec[2] ** 2)
            feat[4] = horiz_comp / spine_norm

        # [5] 몸통 각도 (수직 대비, Y-up 변환 후 계산)
        spine_vec_yup = np.array([spine_vec[0], -spine_vec[1], spine_vec[2]])
        feat[5] = angle_with_vertical_yup(spine_vec_yup) / 180.0

        # [6] 몸통 중심 이동량 (기준 대비)
        feat[6] = np.linalg.norm(mid_hip - self.ref_joints['MidHip']) / torso_len

        # [7] 어깨 높이 변화 (기준 대비, Y-up 부호 보정)
        # MediaPipe Y-down → Y-up: 높이 증가 = Y 감소 → 부호 반전
        feat[7] = -(shoulder_center[1] - self.ref_joints['ShoulderCenter'][1]) / torso_len

        # [8-10] 팔꿈치 각도
        feat[8] = angle_3d(ls, le, lw) / 180.0
        feat[9] = angle_3d(rs, re, rw) / 180.0
        feat[10] = (feat[8] + feat[9]) / 2.0

        # [11] Phase (각도 기반)
        avg_angle = feat[10] * 180.0
        if avg_angle >= 140:
            feat[11] = 1.0    # EXT
        elif avg_angle <= 100:
            feat[11] = 0.0    # CURL
        else:
            feat[11] = 0.5    # MID

        return feat

    def reset(self):
        super().reset()
        self.ref_joints = None


# ============================================================
# 스쿼트 오류 분류기 (10 features → 3 errors)
# ============================================================

class SquatErrorClassifier(BaseErrorClassifier):
    """
    스쿼트 오류 3종 분류.

    특성 10개 (extract_squat_errors.py CSV 컬럼 동일):
      [0]   knee_valgus      : 무릎/힙 너비 비율 (< 1.0 = valgus)
      [1]   knee_over_toe_R  : 우측 무릎 돌출 (정규화)
      [2]   knee_over_toe_L  : 좌측 무릎 돌출 (정규화)
      [3]   knee_angle_avg   : 평균 무릎 각도 /180
      [4]   forward_lean     : 상체 기울기 /180
      [5]   asymmetry        : 좌우 무릎각도 차이 /180
      [6]   heel_lift_R      : 우측 발뒤꿈치 들림 (정규화)
      [7]   heel_lift_L      : 좌측 발뒤꿈치 들림 (정규화)
      [8]   knee_angle_dup   : 무릎 각도 (phase용 duplicate)
      [9]   phase            : Phase 수치
    """

    def __init__(self):
        self.error_names = ["knee_valgus", "depth_shallow", "weight_shift"]

        model_dir = os.path.join(PROJECTS_DIR, "스쿼트 오류분류ai모델")
        model_path = os.path.join(model_dir, "squat_error_lstm.pth")
        super().__init__(model_path, input_dim=10, num_classes=3)

    def extract_features(self, joints: Dict[str, np.ndarray]) -> np.ndarray:
        feat = np.zeros(10, dtype=np.float64)

        lh = joints.get('L_Hip')
        rh = joints.get('R_Hip')
        lk = joints.get('L_Knee')
        rk = joints.get('R_Knee')
        la = joints.get('L_Ankle')
        ra = joints.get('R_Ankle')
        lf = joints.get('L_Foot', la)
        rf = joints.get('R_Foot', ra)
        ls = joints.get('L_Shoulder')
        rs = joints.get('R_Shoulder')

        if any(v is None for v in [lh, rh, lk, rk, la, ra]):
            return feat

        if lf is None:
            lf = la
        if rf is None:
            rf = ra
        if ls is None:
            ls = lh + np.array([0, -0.5, 0])
        if rs is None:
            rs = rh + np.array([0, -0.5, 0])

        # 정규화 기준
        hip_center = (lh + rh) / 2.0
        shoulder_center = (ls + rs) / 2.0
        torso_len = np.linalg.norm(shoulder_center - hip_center)
        if torso_len < 1e-6:
            torso_len = 1.0

        # [0] knee_valgus: 무릎 너비 / 힙 너비
        hip_width = abs(lh[0] - rh[0])
        knee_width = abs(lk[0] - rk[0])
        feat[0] = knee_width / (hip_width + 1e-6)

        # [1-2] knee_over_toe: 무릎이 발목보다 앞으로 나간 정도 (z축, 정규화)
        feat[1] = (ra[2] - rk[2]) / (torso_len + 1e-6)
        feat[2] = (la[2] - lk[2]) / (torso_len + 1e-6)

        # [3] knee_angle_avg: 평균 무릎 각도 / 180
        l_knee_angle = angle_3d(lh, lk, la)
        r_knee_angle = angle_3d(rh, rk, ra)
        feat[3] = ((l_knee_angle + r_knee_angle) / 2.0) / 180.0

        # [4] forward_lean: 상체 기울기 (Y-up 변환 후) / 180
        spine_vec = shoulder_center - hip_center
        spine_vec_yup = np.array([spine_vec[0], -spine_vec[1], spine_vec[2]])
        feat[4] = angle_with_vertical_yup(spine_vec_yup) / 180.0

        # [5] asymmetry: |좌-우 무릎 각도 차이| / 180
        feat[5] = abs(l_knee_angle - r_knee_angle) / 180.0

        # [6-7] heel_lift: 발뒤꿈치 들림 (정규화)
        # MediaPipe Y-down: foot(toe)는 ankle보다 아래(y 큼)가 정상
        # 정상 gap = (foot.y - ankle.y) > 0, 들림 시 gap 감소
        r_heel_gap = (rf[1] - ra[1]) / (torso_len + 1e-6)
        l_heel_gap = (lf[1] - la[1]) / (torso_len + 1e-6)
        feat[6] = max(0.0, -r_heel_gap)  # 들림이면 양수
        feat[7] = max(0.0, -l_heel_gap)

        # [8] knee_angle (duplicate for phase)
        feat[8] = feat[3]

        # [9] phase (각도 기반)
        avg_knee_deg = feat[3] * 180.0
        if avg_knee_deg >= 160:
            feat[9] = 1.0     # READY / FINISH
        elif avg_knee_deg >= 130:
            feat[9] = 0.66    # DOWN / UP
        else:
            feat[9] = 0.33    # BOTTOM

        return feat


# ============================================================
# 팩토리 함수
# ============================================================

def get_error_classifier(exercise_type: str) -> Optional[BaseErrorClassifier]:
    """운동 유형에 맞는 오류 분류기 반환"""
    classifiers = {
        "dumbbell_curl": CurlErrorClassifier,
        "squat": SquatErrorClassifier,
    }

    cls = classifiers.get(exercise_type)
    if cls is None:
        print(f"[ErrorClassifier] No classifier for: {exercise_type}")
        return None

    try:
        return cls()
    except Exception as e:
        print(f"[ErrorClassifier] Failed to init {exercise_type}: {e}")
        return None


# ============================================================
# 테스트
# ============================================================

if __name__ == "__main__":
    print("=" * 50)
    print("Error Classifier 모듈 테스트")
    print("=" * 50)

    for ex_type in ["dumbbell_curl", "squat"]:
        print(f"\n--- {ex_type} ---")
        clf = get_error_classifier(ex_type)
        if clf is None:
            print(f"  SKIP (model not found)")
            continue

        print(f"  Error names: {clf.error_names}")
        print(f"  Model loaded: {clf.model is not None}")
        print(f"  Seq len: {clf.seq_len}")

        # 더미 joints로 predict 테스트
        dummy_joints = {
            'L_Shoulder': np.array([300, 200, 0], dtype=np.float32),
            'R_Shoulder': np.array([340, 200, 0], dtype=np.float32),
            'L_Elbow': np.array([290, 280, 0], dtype=np.float32),
            'R_Elbow': np.array([350, 280, 0], dtype=np.float32),
            'L_Wrist': np.array([285, 350, 0], dtype=np.float32),
            'R_Wrist': np.array([355, 350, 0], dtype=np.float32),
            'L_Hip': np.array([310, 380, 0], dtype=np.float32),
            'R_Hip': np.array([330, 380, 0], dtype=np.float32),
            'L_Knee': np.array([305, 480, 0], dtype=np.float32),
            'R_Knee': np.array([335, 480, 0], dtype=np.float32),
            'L_Ankle': np.array([300, 570, 0], dtype=np.float32),
            'R_Ankle': np.array([340, 570, 0], dtype=np.float32),
            'L_Foot': np.array([295, 580, 0], dtype=np.float32),
            'R_Foot': np.array([345, 580, 0], dtype=np.float32),
        }

        # 16프레임 채우기
        for i in range(16):
            result = clf.predict(dummy_joints)

        if result:
            print(f"  Prediction: {result}")
            for name, prob in result.items():
                status = "ERROR" if prob > 0.5 else "OK"
                print(f"    {name}: {prob:.3f} ({status})")
        else:
            print(f"  No prediction (queue or model issue)")
