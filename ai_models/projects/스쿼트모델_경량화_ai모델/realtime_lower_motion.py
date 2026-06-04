"""
하체 EMG 실시간 추론 (49차원 모션+스쿼트 피처)

피처 구성:
- Base+Squat (36): 관절각도(6) + 뼈단위벡터(21) + 보조(2) + 스쿼트특화(7)
- Motion (13): 속도(6) + 가속도(6) + 크기(1)

타겟 근육: 햄스트링 (L_Ham, R_Ham)
출력: 좌/우 평균 EMG 값 (0-100 INT)

실행: python realtime_lower_motion.py
종료: 'q' 키
"""
import os
import cv2
import numpy as np
import torch
import torch.nn as nn
import mediapipe as mp
import requests
from collections import deque

DATA_DIR = os.path.dirname(os.path.abspath(__file__))
DEVICE = torch.device('cuda' if torch.cuda.is_available() else 'cpu')

SEQ_LEN = 30
INPUT_DIM = 49
OUTPUT_DIM = 6  # 모델 출력 (재훈련 전까지 유지)

# ========== 스쿼트 타겟 근육 설정 ==========
# 모델 출력 인덱스: [L_Quad(0), R_Quad(1), L_Ham(2), R_Ham(3), L_Glutt(4), R_Glutt(5)]
TARGET_MUSCLE_INDICES = [2, 3]  # L_Ham, R_Ham (햄스트링)
TARGET_MUSCLE_NAME = "햄스트링"
SPORTS_ID = 1  # 스쿼트

MUSCLE_NAMES = ['L_Quad', 'R_Quad', 'L_Ham', 'R_Ham', 'L_Glutt', 'R_Glutt']

# ========== 백엔드 API 설정 ==========
BACKEND_URL = "http://127.0.0.1:8000/api/v1/llm/exercise/muscle-activity"
MUSCLE_COLORS = [
    (255, 100, 100), (100, 100, 255),  # Quad
    (100, 255, 100), (255, 255, 100),  # Ham
    (255, 100, 255), (100, 255, 255),  # Glutt
]

# MediaPipe 관절 인덱스 (공식 인덱스)
# MediaPipe는 신체 구조로 좌우를 판단하므로 미러링과 무관하게 정확함
MP_JOINTS = {
    'L_Hip': 23, 'R_Hip': 24,
    'L_Knee': 25, 'R_Knee': 26,
    'L_Ankle': 27, 'R_Ankle': 28,
    'L_Foot': 31, 'R_Foot': 32,
    'L_Shoulder': 11, 'R_Shoulder': 12,
}

SKELETON_CONNECTIONS = [
    ('L_Hip', 'R_Hip'),
    ('L_Hip', 'L_Knee'), ('R_Hip', 'R_Knee'),
    ('L_Knee', 'L_Ankle'), ('R_Knee', 'R_Ankle'),
    ('L_Ankle', 'L_Foot'), ('R_Ankle', 'R_Foot'),
]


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


# ========== 피처 함수들 ==========
def compute_angle(p1, p2, p3):
    """세 점 사이의 각도 코사인값 (p2가 vertex)"""
    v1 = p1 - p2
    v2 = p3 - p2
    norm1 = np.linalg.norm(v1)
    norm2 = np.linalg.norm(v2)
    if norm1 < 1e-8 or norm2 < 1e-8:
        return 1.0
    cos_angle = np.dot(v1, v2) / (norm1 * norm2)
    return np.clip(cos_angle, -1.0, 1.0)


def compute_unit_vector(p1, p2):
    """두 점 사이의 단위 벡터"""
    v = p2 - p1
    norm = np.linalg.norm(v)
    if norm < 1e-8:
        return np.zeros(3)
    return v / norm


def extract_frame_features(joints):
    """
    단일 프레임에서 36차원 피처 추출 (base 29 + squat 7)
    joints: dict {joint_name: np.array([x, y, z])}
    """
    l_hip = joints['L_Hip']
    r_hip = joints['R_Hip']
    l_knee = joints['L_Knee']
    r_knee = joints['R_Knee']
    l_ankle = joints['L_Ankle']
    r_ankle = joints['R_Ankle']
    l_foot = joints['L_Foot']
    r_foot = joints['R_Foot']
    l_shoulder = joints['L_Shoulder']
    r_shoulder = joints['R_Shoulder']

    features = []

    # ========== 1. 관절 각도 (6) ==========
    hip_center = (l_hip + r_hip) / 2
    features.append(compute_angle(hip_center, l_hip, l_knee))
    features.append(compute_angle(hip_center, r_hip, r_knee))
    features.append(compute_angle(l_hip, l_knee, l_ankle))
    features.append(compute_angle(r_hip, r_knee, r_ankle))
    features.append(compute_angle(l_knee, l_ankle, l_foot))
    features.append(compute_angle(r_knee, r_ankle, r_foot))

    # ========== 2. 뼈 단위벡터 (21) ==========
    bones = [
        (l_hip, l_knee), (r_hip, r_knee),
        (l_knee, l_ankle), (r_knee, r_ankle),
        (l_ankle, l_foot), (r_ankle, r_foot),
        (l_hip, r_hip),
    ]
    for p1, p2 in bones:
        uv = compute_unit_vector(p1, p2)
        features.extend(uv.tolist())

    # ========== 3. 보조 피처 (2) ==========
    features.append(l_hip[1] - r_hip[1])
    features.append(l_knee[1] - r_knee[1])

    # ========== 4. 스쿼트 특화 피처 (7) ==========

    # 4-1. 스쿼트 깊이
    ankle_y_avg = (l_ankle[1] + r_ankle[1]) / 2
    hip_y_avg = (l_hip[1] + r_hip[1]) / 2
    if abs(ankle_y_avg) > 1e-8:
        squat_depth = hip_y_avg / ankle_y_avg
    else:
        squat_depth = 1.0
    features.append(squat_depth)

    # 4-2. 토르소 기울기
    shoulder_center = (l_shoulder + r_shoulder) / 2
    torso_vec = shoulder_center - hip_center
    vertical = np.array([0, 1, 0])
    torso_norm = np.linalg.norm(torso_vec)
    if torso_norm > 1e-8:
        torso_lean = np.dot(torso_vec, vertical) / torso_norm
    else:
        torso_lean = 1.0
    features.append(torso_lean)

    # 4-3. 무릎 추적 L/R
    features.append(l_knee[0] - l_ankle[0])
    features.append(r_knee[0] - r_ankle[0])

    # 4-4. 스탠스 너비
    stance_width = abs(l_ankle[0] - r_ankle[0])
    features.append(stance_width)

    # 4-5. 무릎 너비
    knee_width = abs(l_knee[0] - r_knee[0])
    features.append(knee_width)

    # 4-6. Hip-Knee 비율
    knee_y_avg = (l_knee[1] + r_knee[1]) / 2
    numerator = hip_y_avg - knee_y_avg
    denominator = knee_y_avg - ankle_y_avg
    if abs(denominator) > 1e-8:
        hip_knee_ratio = numerator / denominator
    else:
        hip_knee_ratio = 0.0
    features.append(hip_knee_ratio)

    return np.array(features, dtype=np.float32)


def extract_angles_only(joints):
    """6개 관절 각도만 추출 (모션 피처 계산용)"""
    l_hip = joints['L_Hip']
    r_hip = joints['R_Hip']
    l_knee = joints['L_Knee']
    r_knee = joints['R_Knee']
    l_ankle = joints['L_Ankle']
    r_ankle = joints['R_Ankle']
    l_foot = joints['L_Foot']
    r_foot = joints['R_Foot']

    hip_center = (l_hip + r_hip) / 2

    angles = [
        compute_angle(hip_center, l_hip, l_knee),
        compute_angle(hip_center, r_hip, r_knee),
        compute_angle(l_hip, l_knee, l_ankle),
        compute_angle(r_hip, r_knee, r_ankle),
        compute_angle(l_knee, l_ankle, l_foot),
        compute_angle(r_knee, r_ankle, r_foot),
    ]
    return np.array(angles, dtype=np.float32)


# ========== 모델 로딩 ==========
print(f"Device: {DEVICE}")
print("모델 로딩...")

ckpt_path = os.path.join(DATA_DIR, 'best_lower_motion.pth')
if not os.path.exists(ckpt_path):
    ckpt_path = os.path.join(DATA_DIR, 'final_lower_motion.pth')

ckpt = torch.load(ckpt_path, map_location=DEVICE, weights_only=False)
print(f"체크포인트: {os.path.basename(ckpt_path)}")
print(f"입력 차원: {ckpt['input_dim']}")

model = LowerBodyEMGModel(
    input_dim=ckpt['input_dim'],
    output_dim=ckpt['output_dim'],
    hidden_dim=ckpt['hidden_dim'],
    num_heads=ckpt['num_heads'],
    num_layers=ckpt['num_layers'],
    seq_len=SEQ_LEN
).to(DEVICE)

model.load_state_dict(ckpt['model_state_dict'])
model.eval()
print("모델 로드 완료!")

# ========== MediaPipe 초기화 ==========
mp_pose = mp.solutions.pose
pose = mp_pose.Pose(
    static_image_mode=False,
    model_complexity=1,
    smooth_landmarks=True,
    min_detection_confidence=0.5,
    min_tracking_confidence=0.5
)

# ========== 버퍼 ==========
feature_buffer = deque(maxlen=SEQ_LEN)
angles_history = deque(maxlen=3)
emg_history = deque(maxlen=100)
knee_angle_history = deque(maxlen=100)  # 무릎 각도 히스토리 (그래프용)


# ========== 표시할 근육 (타겟: 햄스트링) ==========
# L_Ham: R² = 0.7853 (index 2)
# R_Ham: R² = 0.8053 (index 3)
DISPLAY_MUSCLES = [
    (2, 'L_Ham', (100, 255, 100), 0.7853),    # BGR: 초록
    (3, 'R_Ham', (100, 200, 100), 0.8053),    # BGR: 진한 초록
]


def get_target_emg_average(emg_output: np.ndarray) -> int:
    """
    타겟 근육(햄스트링)의 좌/우 평균 EMG 값 반환 (0-100 INT)

    Args:
        emg_output: 모델 출력 (6개 근육, 0.0-1.0 범위)

    Returns:
        평균 EMG 값 (0-100 정수)
    """
    target_values = [emg_output[idx] for idx in TARGET_MUSCLE_INDICES]
    avg_value = sum(target_values) / len(target_values)
    # 0.0-1.0 → 0-100 변환
    return int(round(avg_value * 100))


def send_to_backend(user_id: int, emg_value: int, health_log_id: int = None) -> dict:
    """
    근활성도 데이터를 백엔드로 전송

    Args:
        user_id: 사용자 ID
        emg_value: EMG 평균값 (0-100)
        health_log_id: 기존 health_log ID (업데이트 시)

    Returns:
        API 응답
    """
    payload = {
        "user_id": user_id,
        "sports_id": SPORTS_ID,
        "muscle_activity": emg_value
    }
    if health_log_id:
        payload["health_log_id"] = health_log_id

    try:
        response = requests.post(BACKEND_URL, json=payload, timeout=5)
        return response.json()
    except Exception as e:
        return {"success": False, "message": str(e)}


def compute_knee_angle_degrees(joints):
    """무릎 각도 계산 (도 단위) - 양쪽 평균"""
    l_hip = joints['L_Hip']
    r_hip = joints['R_Hip']
    l_knee = joints['L_Knee']
    r_knee = joints['R_Knee']
    l_ankle = joints['L_Ankle']
    r_ankle = joints['R_Ankle']

    # 왼쪽 무릎 각도
    cos_l = compute_angle(l_hip, l_knee, l_ankle)
    angle_l = np.degrees(np.arccos(cos_l))

    # 오른쪽 무릎 각도
    cos_r = compute_angle(r_hip, r_knee, r_ankle)
    angle_r = np.degrees(np.arccos(cos_r))

    return angle_l, angle_r, (angle_l + angle_r) / 2


def create_angle_graph(angle_history, width=400, height=100):
    """무릎 각도 실시간 그래프 생성"""
    canvas = np.zeros((height, width, 3), dtype=np.uint8)
    canvas[:] = (30, 30, 30)

    # 제목
    cv2.putText(canvas, 'Knee Angle (deg)', (10, 15),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)

    if len(angle_history) < 2:
        return canvas

    # 그래프 영역
    margin_left = 40
    margin_right = 10
    margin_top = 25
    margin_bottom = 20
    graph_w = width - margin_left - margin_right
    graph_h = height - margin_top - margin_bottom

    # Y축 범위: 60도 ~ 180도
    y_min, y_max = 60, 180

    # 눈금선
    for angle in [90, 120, 150, 180]:
        y = margin_top + graph_h - int((angle - y_min) / (y_max - y_min) * graph_h)
        cv2.line(canvas, (margin_left, y), (width - margin_right, y), (60, 60, 60), 1)
        cv2.putText(canvas, f'{angle}', (5, y + 4),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.3, (120, 120, 120), 1)

    # 그래프 그리기
    angles = list(angle_history)
    n = len(angles)
    points = []

    for i, angle in enumerate(angles):
        x = margin_left + int(i / (len(angle_history) - 1 if len(angle_history) > 1 else 1) * graph_w)
        y = margin_top + graph_h - int((angle - y_min) / (y_max - y_min) * graph_h)
        y = np.clip(y, margin_top, margin_top + graph_h)
        points.append((x, y))

    # 선 그리기
    for i in range(len(points) - 1):
        cv2.line(canvas, points[i], points[i + 1], (0, 255, 255), 2)

    # 현재 값 표시
    if angles:
        current = angles[-1]
        cv2.putText(canvas, f'{current:.0f}', (width - 50, 15),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 2)

    return canvas


def create_single_muscle_graph(muscle_name, muscle_value, color, r2_score, width=200, height=300):
    """
    단일 근육 막대 그래프 생성 (OpenCV)
    Y축 최대: 15% (EMG 값 범위에 맞춤)
    """
    canvas = np.zeros((height, width, 3), dtype=np.uint8)
    canvas[:] = (40, 40, 40)  # 어두운 배경

    # Y축 최대값 설정 (15%)
    Y_MAX = 0.15

    # 그래프 영역
    margin = 30
    bar_x = 50
    bar_width = 100
    bar_max_height = height - 80

    # 막대 높이 계산 (Y_MAX 기준)
    normalized_value = min(muscle_value / Y_MAX, 1.0)  # 15% 초과 시 클리핑
    bar_height = int(normalized_value * bar_max_height)
    bar_top = margin + (bar_max_height - bar_height)

    # 배경 막대 (테두리)
    cv2.rectangle(canvas,
                  (bar_x, margin),
                  (bar_x + bar_width, margin + bar_max_height),
                  (80, 80, 80), 2)

    # 활성화 막대
    if bar_height > 0:
        cv2.rectangle(canvas,
                      (bar_x, bar_top),
                      (bar_x + bar_width, margin + bar_max_height),
                      color, -1)

    # 눈금선 (5%, 10%, 15%)
    for pct in [5, 10, 15]:
        y = margin + bar_max_height - int((pct / (Y_MAX * 100)) * bar_max_height)
        cv2.line(canvas, (bar_x - 5, y), (bar_x, y), (120, 120, 120), 1)
        cv2.putText(canvas, f'{pct}%', (bar_x - 35, y + 5),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.35, (150, 150, 150), 1)

    # 근육 이름 (상단)
    cv2.putText(canvas, muscle_name, (bar_x + 10, 20),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

    # 현재 값 (막대 위)
    value_text = f'{muscle_value * 100:.1f}%'
    text_y = max(bar_top - 10, margin + 15)  # 막대가 너무 높으면 위치 조정
    cv2.putText(canvas, value_text, (bar_x + 20, text_y),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

    # R² 점수 (하단)
    cv2.putText(canvas, f'R2={r2_score:.2f}', (bar_x + 20, height - 10),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (180, 180, 180), 1)

    return canvas


def create_emg_display(current_emg, squat_depth, motion_mag, angle_history):
    """
    2개 근육 각각의 그래프 + 상태 정보 + 각도 그래프
    """
    # 개별 그래프 생성
    graphs = []
    for idx, name, color, r2 in DISPLAY_MUSCLES:
        graph = create_single_muscle_graph(name, current_emg[idx], color, r2)
        graphs.append(graph)

    # 그래프 가로 배치
    combined = np.hstack(graphs)

    # 상단에 제목 영역 추가
    title_height = 50
    h, w = combined.shape[:2]

    # 하단에 각도 그래프 추가
    angle_graph = create_angle_graph(angle_history, width=w, height=100)
    angle_h = angle_graph.shape[0]

    canvas = np.zeros((h + title_height + angle_h, w, 3), dtype=np.uint8)
    canvas[:] = (30, 30, 30)

    # 제목
    cv2.putText(canvas, 'Squat EMG - Hamstring (Best R2)', (w//2 - 130, 25),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)

    # 상태 정보
    cv2.putText(canvas, f'Depth:{squat_depth:.2f}', (10, 40),
                cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 255), 1)
    cv2.putText(canvas, f'Motion:{motion_mag:.2f}', (w - 100, 40),
                cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 0), 1)

    # EMG 그래프 배치
    canvas[title_height:title_height + h, :] = combined

    # 각도 그래프 배치 (하단)
    canvas[title_height + h:, :] = angle_graph

    return canvas


# ========== 메인 루프 ==========
print("웹캠 시작...")
cap = cv2.VideoCapture(0)

if not cap.isOpened():
    print("웹캠을 열 수 없습니다!")
    exit(1)

cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

current_emg = np.zeros(OUTPUT_DIM)
current_depth = 0.0
current_motion = 0.0
current_target_emg = 0  # 타겟 근육 평균 EMG (0-100)

# 사용자 ID (테스트용, 실제로는 로그인 정보에서 가져와야 함)
USER_ID = 1

print(f"타겟 근육: {TARGET_MUSCLE_NAME} (indices: {TARGET_MUSCLE_INDICES})")
print(f"운동 종목: 스쿼트 (sports_id: {SPORTS_ID})")
print("실행 중... 'q'를 눌러 종료, 's'를 눌러 현재 EMG 저장")

while True:
    ret, frame = cap.read()
    if not ret:
        break

    frame = cv2.flip(frame, 1)
    rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    results = pose.process(rgb_frame)

    if results.pose_landmarks:
        landmarks = results.pose_landmarks.landmark

        # 관절 추출
        joints = {}
        for name, idx in MP_JOINTS.items():
            lmk = landmarks[idx]
            joints[name] = np.array([lmk.x, lmk.y, lmk.z])

        # base+squat 피처 (36)
        base_squat_features = extract_frame_features(joints)
        current_depth = base_squat_features[29]  # squat_depth

        # 무릎 각도 계산 (도 단위)
        angle_l, angle_r, angle_avg = compute_knee_angle_degrees(joints)
        knee_angle_history.append(angle_avg)

        # 각도 (6)
        current_angles = extract_angles_only(joints)
        angles_history.append(current_angles)

        # 속도 (6)
        if len(angles_history) >= 2:
            velocity = angles_history[-1] - angles_history[-2]
        else:
            velocity = np.zeros(6, dtype=np.float32)

        # 가속도 (6)
        if len(angles_history) >= 3:
            prev_velocity = angles_history[-2] - angles_history[-3]
            acceleration = velocity - prev_velocity
        else:
            acceleration = np.zeros(6, dtype=np.float32)

        # 모션 크기 (1)
        motion_mag = np.array([np.abs(velocity).sum()], dtype=np.float32)
        current_motion = motion_mag[0]

        # 전체 피처 (49)
        full_feature = np.concatenate([base_squat_features, velocity, acceleration, motion_mag])
        feature_buffer.append(full_feature)

        # 추론
        if len(feature_buffer) >= SEQ_LEN:
            seq = np.array(list(feature_buffer))[-SEQ_LEN:]
            seq_tensor = torch.tensor(seq, dtype=torch.float32).unsqueeze(0).to(DEVICE)

            with torch.no_grad():
                pred = model(seq_tensor)
                current_emg = pred[0, -1, :].cpu().numpy()
                # 타겟 근육(햄스트링) 평균 계산
                current_target_emg = get_target_emg_average(current_emg)

        emg_history.append(current_emg.copy())

        # 스켈레톤 그리기
        h, w = frame.shape[:2]
        for j1, j2 in SKELETON_CONNECTIONS:
            if j1 in joints and j2 in joints:
                pt1 = (int(joints[j1][0] * w), int(joints[j1][1] * h))
                pt2 = (int(joints[j2][0] * w), int(joints[j2][1] * h))
                cv2.line(frame, pt1, pt2, (255, 255, 0), 2)

        for name, pos in joints.items():
            if name in ['L_Shoulder', 'R_Shoulder']:
                continue
            pt = (int(pos[0] * w), int(pos[1] * h))
            cv2.circle(frame, pt, 5, (0, 255, 0), -1)

        # 무릎 각도 화면에 표시
        l_knee_pt = (int(joints['L_Knee'][0] * w), int(joints['L_Knee'][1] * h))
        r_knee_pt = (int(joints['R_Knee'][0] * w), int(joints['R_Knee'][1] * h))

        # 왼쪽 무릎 각도
        cv2.putText(frame, f'{angle_l:.0f}', (l_knee_pt[0] - 30, l_knee_pt[1] - 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
        # 오른쪽 무릎 각도
        cv2.putText(frame, f'{angle_r:.0f}', (r_knee_pt[0] + 10, r_knee_pt[1] - 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)

        # 평균 각도 (화면 상단)
        cv2.putText(frame, f'Knee: {angle_avg:.0f} deg', (w//2 - 70, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)

    else:
        emg_history.append(current_emg.copy())

    # 레이아웃 (OpenCV 고속 렌더링)
    cam_small = cv2.resize(frame, (400, 450))
    graph_img = create_emg_display(current_emg, current_depth, current_motion, knee_angle_history)

    graph_h, graph_w = graph_img.shape[:2]
    cam_h, cam_w = cam_small.shape[:2]

    canvas = np.zeros((max(graph_h, cam_h), cam_w + graph_w, 3), dtype=np.uint8)
    canvas[:cam_h, :cam_w] = cam_small
    canvas[:graph_h, cam_w:] = graph_img

    # 상태 표시 (카메라 영역)
    cv2.putText(canvas, f'Buffer: {len(feature_buffer)}/{SEQ_LEN}',
                (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

    # 타겟 EMG 값 표시 (백엔드 저장용)
    cv2.putText(canvas, f'{TARGET_MUSCLE_NAME} EMG: {current_target_emg}',
                (10, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
    cv2.putText(canvas, "Press 's' to save",
                (10, 75), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (200, 200, 200), 1)

    cv2.imshow('Squat EMG - Hamstring L/R', canvas)

    key = cv2.waitKey(1) & 0xFF
    if key == ord('q'):
        break
    elif key == ord('s'):
        # 현재 EMG 값을 백엔드에 저장
        result = send_to_backend(USER_ID, current_target_emg)
        if result.get("success"):
            print(f"[저장 완료] {TARGET_MUSCLE_NAME} EMG: {current_target_emg} → health_log_id: {result.get('health_log_id')}")
        else:
            print(f"[저장 실패] {result.get('message')}")

cap.release()
cv2.destroyAllWindows()
pose.close()
print("종료됨")
