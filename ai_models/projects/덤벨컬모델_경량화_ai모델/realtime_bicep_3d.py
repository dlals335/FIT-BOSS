"""
덤벨컬 이두박근 EMG 실시간 추론 (3D 월드 좌표 기반)

좌표계: MediaPipe pose_world_landmarks (미터 단위)
- 학습 데이터(joints_all.npy)와 동일한 3D 월드 좌표 사용
- 보정(Calibration) 불필요
- 데드존 적용: 팔이 펴진 상태에서 자동으로 0

출력:
- output[0] = 왼쪽 이두박근 EMG
- output[1] = 오른쪽 이두박근 EMG

실행: python realtime_bicep_3d.py [--user_id USER_ID]
종료: 'q' 키
"""
import os
import sys
import cv2
import numpy as np
import torch
import torch.nn as nn
import mediapipe as mp
import requests
import time
import argparse
from collections import deque

# AI 모델 utils 경로 추가
sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..'))
try:
    from utils.realtime_publisher import RealtimePublisher
    REALTIME_PUBLISHER_AVAILABLE = True
except ImportError:
    REALTIME_PUBLISHER_AVAILABLE = False
    print("[경고] realtime_publisher 모듈을 찾을 수 없습니다. 실시간 전송 비활성화.")

# 개인화 어댑터 모델
try:
    from adapter_model import PersonalizedBicepModel, get_all_user_adapters
    PERSONALIZED_MODEL_AVAILABLE = True
except ImportError:
    PERSONALIZED_MODEL_AVAILABLE = False
    print("[경고] adapter_model 모듈을 찾을 수 없습니다. 개인화 추론 비활성화.")

# 이벤트 기반 어댑터 리로더 (Redis Pub/Sub)
try:
    from adapter_event_reload import EventBasedReloader, get_event_reloader
    EVENT_RELOAD_AVAILABLE = True
except ImportError:
    EVENT_RELOAD_AVAILABLE = False
    print("[경고] adapter_event_reload 모듈을 찾을 수 없습니다. 이벤트 기반 리로드 비활성화.")

# 레거시: 핫 리로드 매니저 (fallback용)
try:
    from adapter_hot_reload import AdapterHotReloadManager, get_hot_reload_manager
    HOT_RELOAD_AVAILABLE = True
except ImportError:
    HOT_RELOAD_AVAILABLE = False

# 자세 정확도 계산
try:
    from utils.pose_accuracy import DumbbellCurlAccuracyCalculator
    POSE_ACCURACY_AVAILABLE = True
except ImportError:
    POSE_ACCURACY_AVAILABLE = False
    print("[경고] pose_accuracy 모듈을 찾을 수 없습니다. 기본 정확도 사용.")

DATA_DIR = os.path.dirname(os.path.abspath(__file__))
DEVICE = torch.device('cuda' if torch.cuda.is_available() else 'cpu')

SEQ_LEN = 30
TARGET_MUSCLE_NAME = "이두박근"
SPORTS_ID = 3  # 덤벨컬 (1: 스쿼트, 2: 사이드런지, 3: 덤벨컬)
BACKEND_URL = "http://127.0.0.1:8000/api/v1/llm/exercise/muscle-activity"

# ========== 데드존 설정 ==========
DEADZONE_ANGLE_DEG = 150
DEADZONE_ANGLE_COS = np.cos(np.radians(180 - DEADZONE_ANGLE_DEG))
ACTIVE_START_ANGLE_DEG = 140

# ========== 출력 스케일 설정 ==========
OUTPUT_SCALE = 3.0  # 모델 출력에 곱해서 적정 범위로 조정

# ========== 좌우 독립성 보장 설정 ==========
# 노이즈 게이트: 이 값 이하는 0으로 처리 (가만히 있을 때 노이즈 제거)
NOISE_THRESHOLD = 5  # 5% 이하는 노이즈로 간주

# 각도 기반 활성화: 모델 출력 대신 팔꿈치 각도로 직접 계산
# True = 각도 기반 (좌우 완전 독립), False = 모델 기반 (기존 방식)
USE_ANGLE_BASED_ACTIVATION = True

# 각도 기반 활성화 파라미터
ANGLE_MAX_ACTIVATION = 60   # 이 각도에서 최대 활성도 (60도 = 팔 완전히 굽힘)
ANGLE_MIN_ACTIVATION = 150  # 이 각도에서 0% (150도 = 팔 펴짐)

# 좌우 스왑 설정 (미러링 문제 해결용)
# True = 현재 L/R 매핑 유지, False = L/R 반전
SWAP_LEFT_RIGHT = True  # 문제 시 False로 변경해보세요

# 좌우 보정 계수 (비대칭 보정)
# 오른쪽이 80, 왼쪽이 50으로 나올 때 → 오른쪽에 5/8 곱해서 맞춤
LEFT_SCALE = 1.0
RIGHT_SCALE = 5 / 8  # 0.625

# ========== 실시간 스트리밍 설정 ==========
ENABLE_REALTIME_STREAMING = True  # 실시간 데이터 전송 활성화
STREAMING_INTERVAL = 0.5  # 전송 간격 (초)
BACKEND_REALTIME_URL = "http://127.0.0.1:8000"  # 백엔드 URL

# ========== 개인화 모델 설정 ==========
USE_PERSONALIZED_MODEL = True  # True: 사용자 어댑터 사용, False: 범용 모델만 사용

# ========== 자세 정확도 설정 ==========
# 정확도 감점 가중치 (100점 만점)
ACCURACY_PENALTIES = {
    "spine_tilt": 35,      # 상체 반동
    "elbow_drift": 25,     # 팔꿈치 흔들림
    "shoulder_hike": 20,   # 어깨 올라감
    "wrist_angle": 12,     # 손목 꺾임
    "rom": 8,              # 가동 범위 부족
}

# 오류 감지 임계값
SPINE_TILT_MAX = 15.0          # 상체 기울기 최대 허용 (도)
ELBOW_DRIFT_MAX = 0.08         # 팔꿈치 이동 최대 허용 (정규화)
SHOULDER_HIKE_MAX = 0.05       # 어깨 상승 최대 허용 (정규화)
WRIST_ANGLE_MIN = 155.0        # 손목 각도 최소 허용 (도)
ROM_MAX_FLEX = 50.0            # 수축 시 최대 각도 (이상이면 감점)
ROM_MAX_EXT = 150.0            # 이완 시 최소 각도 (이하면 감점)

# MediaPipe Pose 인덱스 (pose_world_landmarks)
MP_L_SHOULDER, MP_R_SHOULDER = 11, 12
MP_L_ELBOW, MP_R_ELBOW = 13, 14
MP_L_WRIST, MP_R_WRIST = 15, 16
MP_L_HIP, MP_R_HIP = 23, 24

SKELETON = [
    ('L_Shoulder', 'R_Shoulder'),
    ('L_Shoulder', 'L_Elbow'), ('R_Shoulder', 'R_Elbow'),
    ('L_Elbow', 'L_Wrist'), ('R_Elbow', 'R_Wrist'),
    ('L_Shoulder', 'L_Hip'), ('R_Shoulder', 'R_Hip')
]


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
    """좌우 독립 출력 모델"""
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


def compute_angle(p1, p2, p3):
    """세 점 사이의 각도 코사인값 - 스케일 불변"""
    v1, v2 = p1 - p2, p3 - p2
    n1, n2 = np.linalg.norm(v1), np.linalg.norm(v2)
    if n1 < 1e-8 or n2 < 1e-8:
        return 1.0
    return np.clip(np.dot(v1, v2) / (n1 * n2), -1.0, 1.0)


def compute_unit_vector(p1, p2):
    v = p2 - p1
    n = np.linalg.norm(v)
    return v / n if n > 1e-8 else np.zeros(3)


def compute_distance(p1, p2):
    return np.linalg.norm(p2 - p1)


def extract_features(joints, angles_history):
    """
    45차원 피처 추출 (3D 월드 좌표 기반)

    extract_bicep_3d.py와 동일한 구조
    """
    ls, rs = joints['L_Shoulder'], joints['R_Shoulder']
    le, re = joints['L_Elbow'], joints['R_Elbow']
    lw, rw = joints['L_Wrist'], joints['R_Wrist']
    lh = joints.get('L_Hip', np.zeros(3))
    rh = joints.get('R_Hip', np.zeros(3))

    features = []

    # ========== 1. 관절 각도 (4) ==========
    l_elbow_angle = compute_angle(ls, le, lw)
    r_elbow_angle = compute_angle(rs, re, rw)
    features.extend([l_elbow_angle, r_elbow_angle])

    shoulder_center = (ls + rs) / 2
    l_shoulder_angle = compute_angle(shoulder_center, ls, le)
    r_shoulder_angle = compute_angle(shoulder_center, rs, re)
    features.extend([l_shoulder_angle, r_shoulder_angle])

    # ========== 2. 뼈 단위벡터 (15) ==========
    for p1, p2 in [(ls, le), (rs, re), (le, lw), (re, rw), (ls, rs)]:
        features.extend(compute_unit_vector(p1, p2).tolist())

    # ========== 3. 보조 피처 (6) ==========
    shoulder_width = np.linalg.norm(rs - ls)
    features.append(shoulder_width)

    # 3D에서 Y축이 상하 방향
    l_wrist_rel_y = (lw[1] - ls[1]) / (shoulder_width + 1e-8)
    r_wrist_rel_y = (rw[1] - rs[1]) / (shoulder_width + 1e-8)
    features.extend([l_wrist_rel_y, r_wrist_rel_y])

    l_elbow_rel_y = (le[1] - ls[1]) / (shoulder_width + 1e-8)
    r_elbow_rel_y = (re[1] - rs[1]) / (shoulder_width + 1e-8)
    features.extend([l_elbow_rel_y, r_elbow_rel_y])

    features.append(l_elbow_angle - r_elbow_angle)

    # ========== 4. Bicep 특화 (8) ==========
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

    # ========== 5. 모션 피처 (12) ==========
    angles = np.array([l_elbow_angle, r_elbow_angle, l_shoulder_angle, r_shoulder_angle])

    if len(angles_history) >= 1:
        vel = angles - angles_history[-1]
    else:
        vel = np.zeros(4)

    if len(angles_history) >= 2:
        prev_vel = angles_history[-1] - angles_history[-2]
        acc = vel - prev_vel
    else:
        acc = np.zeros(4)

    magnitude = np.abs(vel).sum()
    elbow_vel = vel[:2]
    elbow_acc_mag = np.abs(acc[:2]).sum()

    features.extend(vel.tolist())
    features.extend(acc.tolist())
    features.append(magnitude)
    features.extend(elbow_vel.tolist())
    features.append(elbow_acc_mag)

    return np.array(features, dtype=np.float32), angles


def apply_deadzone(emg_raw, angle_cos):
    """데드존 적용"""
    angle_deg = np.degrees(np.arccos(np.clip(angle_cos, -1, 1)))

    if angle_deg > DEADZONE_ANGLE_DEG:
        return 0

    if angle_deg > ACTIVE_START_ANGLE_DEG:
        ratio = (DEADZONE_ANGLE_DEG - angle_deg) / (DEADZONE_ANGLE_DEG - ACTIVE_START_ANGLE_DEG)
        return int(emg_raw * ratio)

    return int(emg_raw)


def calculate_angle_based_emg(angle_deg):
    """
    각도 기반 EMG 계산 (좌우 완전 독립)

    - 팔 펴짐 (150도 이상) → 0%
    - 팔 굽힘 (60도 이하) → 100%
    - 중간 → 선형 보간
    """
    if angle_deg >= ANGLE_MIN_ACTIVATION:
        return 0
    if angle_deg <= ANGLE_MAX_ACTIVATION:
        return 100

    # 선형 보간: 150도→0%, 60도→100%
    ratio = (ANGLE_MIN_ACTIVATION - angle_deg) / (ANGLE_MIN_ACTIVATION - ANGLE_MAX_ACTIVATION)
    return int(ratio * 100)


def apply_noise_gate(emg_value):
    """노이즈 게이트: 임계값 이하는 0으로"""
    return emg_value if emg_value > NOISE_THRESHOLD else 0


def calculate_pose_accuracy(joints, elbow_angle, ref_joints=None, phase="CURL"):
    """
    실시간 자세 정확도 계산 (0-100점)

    Args:
        joints: 현재 관절 좌표 딕셔너리
        elbow_angle: 현재 팔꿈치 각도
        ref_joints: 기준 자세 (팔 편 상태)
        phase: 운동 단계 ("EXT", "CURL", "MID")

    Returns:
        (accuracy_score, errors_list)
    """
    score = 100
    errors = []

    # 필요한 관절 추출
    shoulder = joints.get('R_Shoulder')
    elbow = joints.get('R_Elbow')
    wrist = joints.get('R_Wrist')
    hip = joints.get('R_Hip')
    l_shoulder = joints.get('L_Shoulder')
    r_shoulder = joints.get('R_Shoulder')

    if shoulder is None or elbow is None or wrist is None:
        return score, errors

    # 어깨 너비 (정규화용)
    shoulder_width = 1.0
    if l_shoulder is not None and r_shoulder is not None:
        shoulder_width = np.linalg.norm(r_shoulder - l_shoulder) + 1e-8

    # 1. 상체 기울기 (spine_tilt) - CURL 단계에서만 체크
    if hip is not None and phase == "CURL":
        spine_vec = shoulder - hip
        vertical = np.array([0, -1, 0])  # Y축 위쪽
        cos_angle = np.dot(spine_vec, vertical) / (np.linalg.norm(spine_vec) + 1e-8)
        spine_tilt = np.degrees(np.arccos(np.clip(abs(cos_angle), 0, 1)))
        if spine_tilt > SPINE_TILT_MAX:
            score -= ACCURACY_PENALTIES["spine_tilt"]
            errors.append("spine_tilt")

    # 2. 팔꿈치 이동 (elbow_drift) - 기준 자세 대비
    if ref_joints and 'R_Elbow' in ref_joints:
        ref_elbow = ref_joints['R_Elbow']
        elbow_drift = np.linalg.norm(elbow - ref_elbow) / shoulder_width
        if elbow_drift > ELBOW_DRIFT_MAX:
            score -= ACCURACY_PENALTIES["elbow_drift"]
            errors.append("elbow_drift")

    # 3. 어깨 상승 (shoulder_hike) - 기준 자세 대비
    if ref_joints and 'R_Shoulder' in ref_joints:
        ref_shoulder = ref_joints['R_Shoulder']
        # Y축 상승량만 체크
        shoulder_hike = (ref_shoulder[1] - shoulder[1]) / shoulder_width
        if shoulder_hike > SHOULDER_HIKE_MAX:
            score -= ACCURACY_PENALTIES["shoulder_hike"]
            errors.append("shoulder_hike")

    # 4. 손목 각도 (간단히 전완 각도로 대체)
    forearm_vec = wrist - elbow
    vertical = np.array([0, -1, 0])
    wrist_angle = np.degrees(np.arccos(
        np.clip(np.dot(forearm_vec, vertical) / (np.linalg.norm(forearm_vec) + 1e-8), -1, 1)
    ))
    if wrist_angle < WRIST_ANGLE_MIN:
        score -= ACCURACY_PENALTIES["wrist_angle"]
        errors.append("wrist_angle")

    # 5. 가동 범위 (ROM)
    if phase == "CURL" and elbow_angle > ROM_MAX_FLEX:
        score -= ACCURACY_PENALTIES["rom"]
        errors.append("rom")
    elif phase == "EXT" and elbow_angle < ROM_MAX_EXT:
        score -= ACCURACY_PENALTIES["rom"]
        errors.append("rom")

    # 최소 0점
    score = max(0, score)

    return score, errors


def create_dual_bar_graph(l_emg, r_emg, l_angle, r_angle, accuracy=100, width=280, height=380):
    """좌/우 이두박근 EMG 막대 그래프 (Y축: 0-100%)"""
    canvas = np.zeros((height, width, 3), dtype=np.uint8)
    canvas[:] = (40, 40, 40)

    bar_h = height - 160
    bar_w = 60
    margin = 30
    gap = 40

    # 좌측 바 (0-100% 기준)
    l_bar_x = 50
    l_fill_h = int(min(l_emg / 100, 1.0) * bar_h)
    l_bar_top = margin + bar_h - l_fill_h

    cv2.rectangle(canvas, (l_bar_x, margin), (l_bar_x + bar_w, margin + bar_h), (80, 80, 80), 2)
    if l_fill_h > 0:
        cv2.rectangle(canvas, (l_bar_x, l_bar_top), (l_bar_x + bar_w, margin + bar_h), (255, 100, 100), -1)

    # 우측 바
    r_bar_x = l_bar_x + bar_w + gap
    r_fill_h = int(min(r_emg / 100, 1.0) * bar_h)
    r_bar_top = margin + bar_h - r_fill_h

    cv2.rectangle(canvas, (r_bar_x, margin), (r_bar_x + bar_w, margin + bar_h), (80, 80, 80), 2)
    if r_fill_h > 0:
        cv2.rectangle(canvas, (r_bar_x, r_bar_top), (r_bar_x + bar_w, margin + bar_h), (100, 100, 255), -1)

    # 눈금 (0-100%)
    for pct in [25, 50, 75, 100]:
        y = margin + bar_h - int(pct / 100 * bar_h)
        cv2.line(canvas, (l_bar_x - 5, y), (l_bar_x, y), (120, 120, 120), 1)
        cv2.putText(canvas, str(pct), (l_bar_x - 30, y + 5), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (150, 150, 150), 1)

    # 레이블
    cv2.putText(canvas, 'L', (l_bar_x + 22, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 100, 100), 2)
    cv2.putText(canvas, 'R', (r_bar_x + 22, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (100, 100, 255), 2)

    # EMG 값
    cv2.putText(canvas, str(l_emg), (l_bar_x + 15, max(l_bar_top - 10, margin + 15)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
    cv2.putText(canvas, str(r_emg), (r_bar_x + 15, max(r_bar_top - 10, margin + 15)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

    # 각도
    y_angle = margin + bar_h + 25
    cv2.putText(canvas, f'{l_angle:.0f}deg', (l_bar_x + 5, y_angle),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 200, 200), 1)
    cv2.putText(canvas, f'{r_angle:.0f}deg', (r_bar_x + 5, y_angle),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 200, 200), 1)

    # 평균 EMG
    avg_emg = (l_emg + r_emg) // 2
    cv2.putText(canvas, f'EMG: {avg_emg}', (width // 2 - 35, y_angle + 30),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (100, 255, 100), 2)

    # 정확도 표시
    acc_color = (100, 255, 100) if accuracy >= 70 else (100, 255, 255) if accuracy >= 40 else (100, 100, 255)
    cv2.putText(canvas, f'ACC: {accuracy}', (width // 2 - 35, y_angle + 55),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55, acc_color, 2)

    # 좌표계 표시
    cv2.putText(canvas, '3D World Coords', (50, height - 50),
                cv2.FONT_HERSHEY_SIMPLEX, 0.4, (100, 200, 255), 1)

    # 상태
    l_status = "IDLE" if l_angle > DEADZONE_ANGLE_DEG else "ACTIVE"
    r_status = "IDLE" if r_angle > DEADZONE_ANGLE_DEG else "ACTIVE"
    cv2.putText(canvas, l_status, (l_bar_x + 10, height - 20),
                cv2.FONT_HERSHEY_SIMPLEX, 0.4, (100, 255, 100) if l_status == "IDLE" else (255, 255, 100), 1)
    cv2.putText(canvas, r_status, (r_bar_x + 10, height - 20),
                cv2.FONT_HERSHEY_SIMPLEX, 0.4, (100, 255, 100) if r_status == "IDLE" else (255, 255, 100), 1)

    return canvas


def send_to_backend(user_id, emg_value):
    try:
        r = requests.post(BACKEND_URL, json={
            "user_id": user_id,
            "sports_id": SPORTS_ID,
            "muscle_activity": emg_value
        }, timeout=5)
        return r.json()
    except Exception as e:
        return {"success": False, "message": str(e)}


# ========== 커맨드라인 인자 파싱 ==========
parser = argparse.ArgumentParser(description='덤벨컬 EMG 실시간 추론')
parser.add_argument('--user_id', type=int, default=1, help='사용자 ID (개인화 어댑터 로드용)')
parser.add_argument('--no_personalized', action='store_true', help='개인화 모델 비활성화')
args = parser.parse_args()

CURRENT_USER_ID = args.user_id  # 사용자 ID 설정

# ========== 메인 ==========
print(f"Device: {DEVICE}")
print(f"사용자 ID: {CURRENT_USER_ID}")
print("모델 로딩...")

# 3D 모델 우선
ckpt_path = os.path.join(DATA_DIR, 'best_bicep_3d.pth')
if not os.path.exists(ckpt_path):
    ckpt_path = os.path.join(DATA_DIR, 'final_bicep_3d.pth')
if not os.path.exists(ckpt_path):
    # fallback to v2 or original
    ckpt_path = os.path.join(DATA_DIR, 'best_bicep_motion_v2.pth')
if not os.path.exists(ckpt_path):
    ckpt_path = os.path.join(DATA_DIR, 'best_bicep_motion.pth')
if not os.path.exists(ckpt_path):
    print("모델 없음! 먼저 학습하세요:")
    print("  1. python extract_bicep_3d.py")
    print("  2. python train_bicep_3d.py")
    exit(1)

ckpt = torch.load(ckpt_path, map_location=DEVICE, weights_only=False)
uses_logits = ckpt.get('uses_logits', False)
output_dim = ckpt.get('output_dim', 2)
print(f"체크포인트: {os.path.basename(ckpt_path)}")
print(f"입력: {ckpt['input_dim']}, 출력: {output_dim}")
print(f"좌표계: 3D World (pose_world_landmarks)")

model = BicepEMGModel(
    ckpt['input_dim'], ckpt['output_dim'], ckpt['hidden_dim'],
    ckpt['num_heads'], ckpt['num_layers'], seq_len=SEQ_LEN
).to(DEVICE)
model.load_state_dict(ckpt['model_state_dict'])
model.eval()

# ========== 개인화 모델 로드 (이벤트 기반 리로더 사용) ==========
personalized_model = None
event_reloader = None  # 이벤트 기반 리로더 (Redis Pub/Sub)
hot_reload_manager = None  # 레거시 fallback (Polling)
USE_PERSONALIZED = USE_PERSONALIZED_MODEL and not args.no_personalized

def on_adapter_reload(new_model):
    """어댑터 리로드 시 콜백"""
    global personalized_model, PERSONALIZED_ENABLED
    personalized_model = new_model
    PERSONALIZED_ENABLED = new_model is not None and new_model.adapter_loaded
    print(f"[이벤트 리로드] 어댑터 리로드 완료 - adapter_loaded={new_model.adapter_loaded}")

if USE_PERSONALIZED and PERSONALIZED_MODEL_AVAILABLE:
    try:
        # 1순위: 이벤트 기반 리로더 (Redis Pub/Sub) - 리소스 효율적
        if EVENT_RELOAD_AVAILABLE:
            event_reloader = get_event_reloader(
                user_id=CURRENT_USER_ID,
                on_reload_callback=on_adapter_reload
            )
            event_reloader.start()
            personalized_model = event_reloader.get_model()
            print(f"[개인화 모델] 이벤트 기반 리로더 활성화 (Redis) - user_id={CURRENT_USER_ID}")

        # 2순위: 핫 리로드 매니저 (Polling) - fallback
        elif HOT_RELOAD_AVAILABLE:
            hot_reload_manager = get_hot_reload_manager(
                user_id=CURRENT_USER_ID,
                check_interval=5.0,  # 5초 간격 (리소스 절약)
                on_reload_callback=on_adapter_reload
            )
            hot_reload_manager.start()
            personalized_model = hot_reload_manager.get_model()
            print(f"[개인화 모델] Polling 리로더 활성화 (fallback) - user_id={CURRENT_USER_ID}")

        # 3순위: 직접 로드 (리로드 없음)
        else:
            personalized_model = PersonalizedBicepModel(user_id=CURRENT_USER_ID)
            personalized_model.eval_mode()
            print(f"[개인화 모델] 직접 로드 (리로드 비활성화) - user_id={CURRENT_USER_ID}")

        if personalized_model and personalized_model.adapter_loaded:
            print(f"[개인화 모델] 사용자 {CURRENT_USER_ID} 어댑터 로드됨")
        else:
            print(f"[개인화 모델] 사용자 {CURRENT_USER_ID} 어댑터 없음 - 기본값 사용")
    except Exception as e:
        print(f"[개인화 모델] 로드 실패: {e}")
        personalized_model = None
elif args.no_personalized:
    print(f"[개인화 모델] 비활성화됨 (--no_personalized)")

# 개인화 모델 사용 여부 플래그 (런타임에 토글 가능)
PERSONALIZED_ENABLED = personalized_model is not None

# MediaPipe 초기화
mp_pose = mp.solutions.pose
pose = mp_pose.Pose(
    static_image_mode=False,
    model_complexity=1,
    smooth_landmarks=True,
    min_detection_confidence=0.5,
    min_tracking_confidence=0.5
)

feature_buffer = deque(maxlen=SEQ_LEN)
angles_history = deque(maxlen=3)

cap = cv2.VideoCapture(0)
if not cap.isOpened():
    print("웹캠 열기 실패")
    exit(1)

cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

left_emg = 0
right_emg = 0
elbow_l_deg = 180.0
elbow_r_deg = 180.0
USER_ID = CURRENT_USER_ID  # 커맨드라인에서 설정된 사용자 ID 사용
DEBUG_MODE = False
frame_count = 0
rep_count = 0  # 운동 횟수
last_stream_time = time.time()
accuracy = 100  # 자세 정확도 (5가지 오류 기반 실시간 계산)
ref_joints = None  # 기준 자세 (팔 편 상태에서 자동 캡처)
accuracy_errors = []  # 현재 감지된 오류들

# ========== 실시간 스트리밍 초기화 ==========
publisher = None
if ENABLE_REALTIME_STREAMING and REALTIME_PUBLISHER_AVAILABLE:
    publisher = RealtimePublisher(
        user_id=USER_ID,
        sports_id=SPORTS_ID,
        backend_url=BACKEND_REALTIME_URL,
        publish_interval=STREAMING_INTERVAL
    )
    if publisher.start_session():
        print(f"[실시간 스트리밍] 세션 시작됨 (간격: {STREAMING_INTERVAL}초)")
    else:
        print("[실시간 스트리밍] 세션 시작 실패 - 백엔드 연결 확인 필요")
        publisher = None

print(f"\n타겟: {TARGET_MUSCLE_NAME}, sports_id: {SPORTS_ID}")
print(f"활성화 모드: {'각도 기반 (좌우 독립)' if USE_ANGLE_BASED_ACTIVATION else '모델 기반'}")
print(f"개인화 모델: {'ON (어댑터 적용)' if personalized_model and personalized_model.adapter_loaded else 'OFF'}")
print(f"좌우 스왑: {'ON (L↔R 스왑)' if SWAP_LEFT_RIGHT else 'OFF (원본 매핑)'}")
print(f"보정 계수: L={LEFT_SCALE:.3f}, R={RIGHT_SCALE:.3f}")
print(f"노이즈 게이트: {NOISE_THRESHOLD}% 이하 = 0")
print(f"실시간 스트리밍: {'ON' if publisher else 'OFF'}")
if USE_ANGLE_BASED_ACTIVATION:
    print(f"각도 범위: {ANGLE_MAX_ACTIVATION}도(100%) ~ {ANGLE_MIN_ACTIVATION}도(0%)")
else:
    print(f"출력 스케일: {OUTPUT_SCALE}x")
print("실행 중...")
print("  'q':종료, 's':저장, 'r':리셋, 'd':디버그")
print("  'm':모드전환, 'p':개인화토글, 'l':좌우스왑, 't':스트리밍")
print("\n[!] 좌우 독립 - 한쪽이 다른쪽에 영향 없음")

while True:
    ret, frame = cap.read()
    if not ret:
        break

    frame = cv2.flip(frame, 1)
    rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    results = pose.process(rgb_frame)

    # pose_world_landmarks 사용 (3D 월드 좌표)
    if results.pose_world_landmarks:
        wlm = results.pose_world_landmarks.landmark

        # 3D 월드 좌표 추출 (미터 단위)
        # SWAP_LEFT_RIGHT에 따라 L/R 매핑 결정
        if SWAP_LEFT_RIGHT:
            # 화면 flip 후 L/R 스왑 (기본값)
            l_shoulder_idx, r_shoulder_idx = MP_R_SHOULDER, MP_L_SHOULDER
            l_elbow_idx, r_elbow_idx = MP_R_ELBOW, MP_L_ELBOW
            l_wrist_idx, r_wrist_idx = MP_R_WRIST, MP_L_WRIST
            l_hip_idx, r_hip_idx = MP_R_HIP, MP_L_HIP
        else:
            # 스왑 없이 그대로 사용
            l_shoulder_idx, r_shoulder_idx = MP_L_SHOULDER, MP_R_SHOULDER
            l_elbow_idx, r_elbow_idx = MP_L_ELBOW, MP_R_ELBOW
            l_wrist_idx, r_wrist_idx = MP_L_WRIST, MP_R_WRIST
            l_hip_idx, r_hip_idx = MP_L_HIP, MP_R_HIP

        joints = {
            'L_Shoulder': np.array([wlm[l_shoulder_idx].x, wlm[l_shoulder_idx].y, wlm[l_shoulder_idx].z]),
            'R_Shoulder': np.array([wlm[r_shoulder_idx].x, wlm[r_shoulder_idx].y, wlm[r_shoulder_idx].z]),
            'L_Elbow': np.array([wlm[l_elbow_idx].x, wlm[l_elbow_idx].y, wlm[l_elbow_idx].z]),
            'R_Elbow': np.array([wlm[r_elbow_idx].x, wlm[r_elbow_idx].y, wlm[r_elbow_idx].z]),
            'L_Wrist': np.array([wlm[l_wrist_idx].x, wlm[l_wrist_idx].y, wlm[l_wrist_idx].z]),
            'R_Wrist': np.array([wlm[r_wrist_idx].x, wlm[r_wrist_idx].y, wlm[r_wrist_idx].z]),
            'L_Hip': np.array([wlm[l_hip_idx].x, wlm[l_hip_idx].y, wlm[l_hip_idx].z]),
            'R_Hip': np.array([wlm[r_hip_idx].x, wlm[r_hip_idx].y, wlm[r_hip_idx].z]),
        }

        # 팔꿈치 각도
        l_elbow_cos = compute_angle(joints['L_Shoulder'], joints['L_Elbow'], joints['L_Wrist'])
        r_elbow_cos = compute_angle(joints['R_Shoulder'], joints['R_Elbow'], joints['R_Wrist'])
        elbow_l_deg = np.degrees(np.arccos(np.clip(l_elbow_cos, -1, 1)))
        elbow_r_deg = np.degrees(np.arccos(np.clip(r_elbow_cos, -1, 1)))

        # ========== 자세 정확도 계산 ==========
        # 운동 단계 결정 (팔 각도 기준)
        avg_elbow = (elbow_l_deg + elbow_r_deg) / 2
        if avg_elbow > 140:
            current_phase = "EXT"
        elif avg_elbow < 80:
            current_phase = "CURL"
        else:
            current_phase = "MID"

        # 기준 자세 캡처 (팔 편 상태에서 자동)
        if ref_joints is None and current_phase == "EXT":
            ref_joints = {k: v.copy() for k, v in joints.items()}
            print("[기준 자세] 캡처 완료 (팔 편 상태)")

        # 정확도 계산 (오른팔 기준, 양팔 평균도 가능)
        accuracy, accuracy_errors = calculate_pose_accuracy(
            joints, elbow_r_deg, ref_joints, current_phase
        )

        if DEBUG_MODE and frame_count % 30 == 0 and accuracy_errors:
            print(f"[정확도] {accuracy}점 | 오류: {accuracy_errors}")

        # 피처 추출
        features, angles = extract_features(joints, list(angles_history))
        angles_history.append(angles)
        feature_buffer.append(features)

        if len(feature_buffer) >= SEQ_LEN:
            seq = np.array(list(feature_buffer))[-SEQ_LEN:]

            if USE_ANGLE_BASED_ACTIVATION:
                # ========== 각도 기반 활성화 (좌우 완전 독립) ==========
                # 각 팔의 각도만으로 독립적으로 계산 - 시소 효과 제거
                left_emg = calculate_angle_based_emg(elbow_l_deg)
                right_emg = calculate_angle_based_emg(elbow_r_deg)

                # 좌우 보정 계수 적용
                left_emg = int(left_emg * LEFT_SCALE)
                right_emg = int(right_emg * RIGHT_SCALE)

                # 노이즈 게이트 적용
                left_emg = apply_noise_gate(left_emg)
                right_emg = apply_noise_gate(right_emg)

                if DEBUG_MODE and frame_count % 15 == 0:
                    print(f"[{frame_count}] L: {elbow_l_deg:.1f}deg → {left_emg}% | R: {elbow_r_deg:.1f}deg → {right_emg}%")
                    if abs(elbow_l_deg - elbow_r_deg) > 20:
                        print(f"         ⚠️ 좌우 각도 차이: {abs(elbow_l_deg - elbow_r_deg):.1f}도")

            else:
                # ========== 모델 기반 활성화 (기존 방식 또는 개인화 모델) ==========
                with torch.no_grad():
                    input_tensor = torch.tensor(seq, dtype=torch.float32).unsqueeze(0).to(DEVICE)

                    # 개인화 모델 사용 여부에 따라 추론
                    if PERSONALIZED_ENABLED and personalized_model is not None:
                        # 개인화 모델 사용 (어댑터 적용)
                        pred = personalized_model(input_tensor)
                        model_type = "Personal"
                    else:
                        # 기본 모델 사용
                        pred = model(input_tensor)
                        pred = torch.clamp(pred, 0, 1)
                        model_type = "Base"

                    if output_dim == 2:
                        left_raw = float(pred[0, -1, 0].cpu()) * 100 * OUTPUT_SCALE
                        right_raw = float(pred[0, -1, 1].cpu()) * 100 * OUTPUT_SCALE

                        left_emg = min(100, apply_deadzone(left_raw, l_elbow_cos))
                        right_emg = min(100, apply_deadzone(right_raw, r_elbow_cos))

                        # 좌우 보정 계수 적용
                        left_emg = int(left_emg * LEFT_SCALE)
                        right_emg = int(right_emg * RIGHT_SCALE)

                        # 노이즈 게이트 적용
                        left_emg = apply_noise_gate(left_emg)
                        right_emg = apply_noise_gate(right_emg)

                        if DEBUG_MODE and frame_count % 15 == 0:
                            raw_l = float(pred[0, -1, 0].cpu())
                            raw_r = float(pred[0, -1, 1].cpu())
                            print(f"[{frame_count}] {model_type}: L={raw_l:.3f} R={raw_r:.3f}")
                            print(f"[{frame_count}] EMG: L={left_emg}% R={right_emg}%")
                    else:
                        total_emg = float(pred[0, -1, 0].cpu()) * 100 * OUTPUT_SCALE
                        l_curl = max(0, (180 - elbow_l_deg) / 180)
                        r_curl = max(0, (180 - elbow_r_deg) / 180)
                        total_curl = l_curl + r_curl + 0.001
                        left_emg = min(100, apply_deadzone(total_emg * (l_curl / total_curl), l_elbow_cos))
                        right_emg = min(100, apply_deadzone(total_emg * (r_curl / total_curl), r_elbow_cos))
                        # 좌우 보정 계수 적용
                        left_emg = int(left_emg * LEFT_SCALE)
                        right_emg = int(right_emg * RIGHT_SCALE)
                        left_emg = apply_noise_gate(left_emg)
                        right_emg = apply_noise_gate(right_emg)

            # ========== 실시간 스트리밍 (0.5초 간격) ==========
            current_time = time.time()
            if publisher and (current_time - last_stream_time) >= STREAMING_INTERVAL:
                publisher.publish(
                    left_emg=left_emg,
                    right_emg=right_emg,
                    accuracy=accuracy,
                    rep_count=rep_count,
                    set_count=1,
                    is_valid_rep=False
                )
                last_stream_time = current_time

        # 스켈레톤 그리기 (2D landmarks 사용 - 화면 표시용)
        if results.pose_landmarks:
            lm = results.pose_landmarks.landmark
            h, w = frame.shape[:2]

            # 2D 화면 좌표로 스켈레톤 표시 (미러링 적용)
            joints_2d = {
                'L_Shoulder': (int(lm[MP_R_SHOULDER].x * w), int(lm[MP_R_SHOULDER].y * h)),
                'R_Shoulder': (int(lm[MP_L_SHOULDER].x * w), int(lm[MP_L_SHOULDER].y * h)),
                'L_Elbow': (int(lm[MP_R_ELBOW].x * w), int(lm[MP_R_ELBOW].y * h)),
                'R_Elbow': (int(lm[MP_L_ELBOW].x * w), int(lm[MP_L_ELBOW].y * h)),
                'L_Wrist': (int(lm[MP_R_WRIST].x * w), int(lm[MP_R_WRIST].y * h)),
                'R_Wrist': (int(lm[MP_L_WRIST].x * w), int(lm[MP_L_WRIST].y * h)),
                'L_Hip': (int(lm[MP_R_HIP].x * w), int(lm[MP_R_HIP].y * h)),
                'R_Hip': (int(lm[MP_L_HIP].x * w), int(lm[MP_L_HIP].y * h)),
            }

            for j1, j2 in SKELETON:
                if j1 in joints_2d and j2 in joints_2d:
                    cv2.line(frame, joints_2d[j1], joints_2d[j2], (255, 255, 0), 2)

            for name, pos in joints_2d.items():
                cv2.circle(frame, pos, 5, (0, 255, 0), -1)

            # 각도 표시
            cv2.putText(frame, f'{elbow_l_deg:.0f}', (joints_2d['L_Elbow'][0] - 30, joints_2d['L_Elbow'][1] - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 100, 100), 2)
            cv2.putText(frame, f'{elbow_r_deg:.0f}', (joints_2d['R_Elbow'][0] + 10, joints_2d['R_Elbow'][1] - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (100, 100, 255), 2)

    # 레이아웃
    cam_small = cv2.resize(frame, (400, 380))
    graph = create_dual_bar_graph(left_emg, right_emg, elbow_l_deg, elbow_r_deg, accuracy)

    title = np.zeros((50, 280, 3), dtype=np.uint8)
    title[:] = (30, 30, 30)
    cv2.putText(title, 'Dumbbell Curl 3D', (60, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)
    cv2.putText(title, 'World Coordinates', (70, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (100, 200, 255), 1)

    graph_full = np.vstack([title, graph])
    gh, gw = graph_full.shape[:2]
    ch, cw = cam_small.shape[:2]

    canvas = np.zeros((max(gh, ch), cw + gw, 3), dtype=np.uint8)
    canvas[:ch, :cw] = cam_small
    canvas[:gh, cw:] = graph_full

    mode_text = "ANGLE" if USE_ANGLE_BASED_ACTIVATION else ("PERSONAL" if PERSONALIZED_ENABLED else "BASE")
    stream_text = "STREAM" if publisher else "OFF"
    cv2.putText(canvas, f'Buffer: {len(feature_buffer)}/{SEQ_LEN} | Mode: {mode_text} | {stream_text}', (10, 25),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

    # EMG + 정확도 표시
    acc_color = (0, 255, 0) if accuracy >= 70 else (0, 255, 255) if accuracy >= 40 else (0, 100, 255)
    cv2.putText(canvas, f'L:{left_emg} R:{right_emg} ACC:{accuracy} Rep:{rep_count}', (10, 50),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, acc_color, 2)

    # 오류 표시 (있으면)
    if accuracy_errors:
        error_text = ' '.join([e[:5] for e in accuracy_errors])  # 축약
        cv2.putText(canvas, f'Err: {error_text}', (300, 50),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.4, (100, 100, 255), 1)

    swap_indicator = "SWAP" if SWAP_LEFT_RIGHT else "ORIG"
    personal_indicator = "P:ON" if PERSONALIZED_ENABLED else "P:OFF"
    cv2.putText(canvas, f"'m':mode 'p':{personal_indicator} 's':save 'r':reset 'd':debug 'l':{swap_indicator} 't':stream 'q':quit", (10, 75),
                cv2.FONT_HERSHEY_SIMPLEX, 0.4, (200, 200, 200), 1)

    cv2.imshow('Dumbbell Curl EMG - 3D World', canvas)
    frame_count += 1

    key = cv2.waitKey(1) & 0xFF
    if key == ord('q'):
        break
    elif key == ord('s'):
        avg_emg = (left_emg + right_emg) // 2
        result = send_to_backend(USER_ID, avg_emg)
        print(f"[저장] L:{left_emg} R:{right_emg} Avg:{avg_emg} → {result}")
    elif key == ord('r'):
        feature_buffer.clear()
        angles_history.clear()
        ref_joints = None  # 기준 자세도 리셋
        print("[리셋] 버퍼 및 기준 자세 초기화")
    elif key == ord('d'):
        DEBUG_MODE = not DEBUG_MODE
        print(f"[디버그] {'ON' if DEBUG_MODE else 'OFF'}")
    elif key == ord('m'):
        USE_ANGLE_BASED_ACTIVATION = not USE_ANGLE_BASED_ACTIVATION
        mode_name = "각도 기반 (좌우 독립)" if USE_ANGLE_BASED_ACTIVATION else "모델 기반"
        print(f"[모드 전환] {mode_name}")
    elif key == ord('l'):
        SWAP_LEFT_RIGHT = not SWAP_LEFT_RIGHT
        swap_status = "ON (L↔R 스왑)" if SWAP_LEFT_RIGHT else "OFF (원본 매핑)"
        print(f"[좌우 스왑] {swap_status}")
        print("  → 화면의 왼쪽/오른쪽과 실제 팔이 맞지 않으면 이 설정을 토글하세요")
    elif key == ord('t'):
        # 실시간 스트리밍 토글
        if publisher:
            summary = publisher.end_session()
            if summary:
                print(f"[스트리밍 종료] 평균 EMG: {summary.get('avg_emg')}, 총 횟수: {summary.get('total_reps')}")
            publisher = None
        elif REALTIME_PUBLISHER_AVAILABLE:
            publisher = RealtimePublisher(
                user_id=USER_ID,
                sports_id=SPORTS_ID,
                backend_url=BACKEND_REALTIME_URL,
                publish_interval=STREAMING_INTERVAL
            )
            if publisher.start_session():
                print("[스트리밍 시작] 세션 활성화")
            else:
                print("[스트리밍 실패] 백엔드 연결 확인")
                publisher = None
        else:
            print("[스트리밍 불가] realtime_publisher 모듈 없음")
    elif key == ord('p'):
        # 개인화 모델 토글
        if personalized_model is not None:
            PERSONALIZED_ENABLED = not PERSONALIZED_ENABLED
            status = "ON (어댑터 적용)" if PERSONALIZED_ENABLED else "OFF (기본 모델)"
            print(f"[개인화 모델] {status}")
        else:
            print(f"[개인화 모델] 사용 불가 - 어댑터가 로드되지 않았습니다")
            print(f"  → calibration_session.py로 데이터 수집 후 train_adapter.py로 학습하세요")
    elif key == ord('r'):
        # 어댑터 강제 리로드
        if event_reloader:
            print("[강제 리로드] 이벤트 리로더로 어댑터 리로드 중...")
            if event_reloader.force_reload():
                personalized_model = event_reloader.get_model()
                PERSONALIZED_ENABLED = personalized_model is not None and personalized_model.adapter_loaded
                print(f"[강제 리로드] 완료 - adapter_loaded={personalized_model.adapter_loaded if personalized_model else False}")
            else:
                print(f"[강제 리로드] 실패")
        elif hot_reload_manager:
            print("[강제 리로드] Polling 리로더로 어댑터 리로드 중...")
            if hot_reload_manager.force_reload():
                personalized_model = hot_reload_manager.get_model()
                PERSONALIZED_ENABLED = personalized_model is not None and personalized_model.adapter_loaded
                print(f"[강제 리로드] 완료 - adapter_loaded={personalized_model.adapter_loaded if personalized_model else False}")
            else:
                print(f"[강제 리로드] 실패")
        elif personalized_model:
            print("[강제 리로드] 리로더 없음 - 수동 리로드 불가")
        else:
            print("[강제 리로드] 개인화 모델 비활성화 상태")
    elif key == ord('+') or key == ord('='):
        rep_count += 1
        print(f"[횟수 증가] {rep_count}")
    elif key == ord('-'):
        rep_count = max(0, rep_count - 1)
        print(f"[횟수 감소] {rep_count}")

# ========== 세션 정리 ==========
if publisher:
    print("\n[종료] 세션 데이터 저장 중...")
    summary = publisher.end_session()
    if summary and summary.get("success"):
        print(f"[저장 완료] 평균 EMG: {summary.get('avg_emg')}, 평균 정확도: {summary.get('avg_accuracy')}")
        print(f"[저장 완료] 총 횟수: {summary.get('total_reps')}, 총 데미지: {summary.get('total_damage')}")

# 리로더 정리
if event_reloader:
    print("[종료] 이벤트 리로더 중지...")
    event_reloader.stop()
if hot_reload_manager:
    print("[종료] Polling 리로더 중지...")
    hot_reload_manager.stop()

cap.release()
cv2.destroyAllWindows()
pose.close()
print("종료")
