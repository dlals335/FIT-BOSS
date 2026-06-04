import cv2
import mediapipe as mp
import socket
import json
import numpy as np
import matplotlib.pyplot as plt
from collections import deque
import time
import os

# 1. 미디어파이프 및 카메라 초기화
mp_pose = mp.solutions.pose
pose = mp_pose.Pose(static_image_mode=False, model_complexity=1, min_detection_confidence=0.5, enable_segmentation=True)
cap = cv2.VideoCapture(0)

# 배경 이미지 로드
bg_image_path = os.path.join(os.path.dirname(__file__), '..', 'backplain.png')
bg_image_raw = cv2.imread(bg_image_path)
if bg_image_raw is None:
    print(f"[경고] 배경 이미지를 찾을 수 없습니다: {bg_image_path}")
bg_resized = None  # 카메라 해상도에 맞춰 리사이즈 (루프에서 1회 수행)

# 2. UDP 소켓 설정
UDP_IP = "192.168.167.181" # WSL2 IP
UDP_PORT = 5005
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(('0.0.0.0', 0))  # 로컬 포트 바인딩 (recvfrom 사용을 위해 필요)
sock.setblocking(False)

# 3. MIA 모델에 입력되는 25개 관절 (MediaPipe 인덱스 기준)
MP_TO_SMPL = [
    23, 11, 12, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32,  # 0번: 코→왼엉덩이(골반 근사)
    11, 12, 13, 14, 15, 16, 15, 16, 15, 16, 15, 16        # 손가락(17~22)→손목(15,16) 대체
]

# 25개 SMPL 관절 간 연결 (스켈레톤 라인)
SMPL_CONNECTIONS = [
    (0, 1), (0, 2),       # 코 → 왼어깨, 오른어깨
    (1, 3), (2, 4),       # 어깨 → 엉덩이
    (3, 5), (4, 6),       # 엉덩이 → 무릎
    (5, 7), (6, 8),       # 무릎 → 발목
    (7, 9), (8, 10),      # 발목 → 발뒤꿈치(또는 하단)
    (9, 11), (10, 12),    # 하단 연결
    (1, 15), (2, 16),     # 어깨 → 팔꿈치 (팔 파트, 인덱스 13~24)
    (13, 15), (14, 16),   # 어깨 보조 연결
    (15, 17), (16, 18),   # 팔꿈치 → 손목
    (17, 19), (18, 20),   # 손목 → 손끝
    (19, 21), (20, 22),   # 손끝 하위
    (21, 23), (22, 24),   # 추가 연결
]

# 4. 그래프 설정 (4개 근육 활성도)
plt.ion()
fig, axes = plt.subplots(4, 1, figsize=(8, 10))
fig.suptitle('Predicted Muscle Activity (MIA)', fontsize=14)

muscle_config = [
    {"key": "right_bicep",  "label": "Right Bicep",     "color": "r"},
    {"key": "right_glutt",  "label": "Right Gluteus",   "color": "g"},
    {"key": "right_quad",   "label": "Right Quadriceps", "color": "b"},
    {"key": "right_ham",    "label": "Right Hamstring",  "color": "m"},
]

emg_histories = {}
lines = {}
for i, mc in enumerate(muscle_config):
    emg_histories[mc["key"]] = deque(maxlen=100)
    lines[mc["key"]], = axes[i].plot([], [], mc["color"] + '-', label=mc["label"])
    axes[i].set_ylim(0, 40)
    axes[i].set_ylabel('EMG')
    axes[i].legend(loc='upper right')
axes[-1].set_xlabel('Frame')
fig.tight_layout(rect=[0, 0, 1, 0.95])

fps_counter = 0
fps_start = time.time()
fps_display = 0.0
frame_count = 0

while cap.isOpened():
    ret, frame = cap.read()
    if not ret: break

    # FPS 계산
    frame_count += 1
    fps_counter += 1
    elapsed = time.time() - fps_start
    if elapsed >= 1.0:
        fps_display = fps_counter / elapsed
        fps_counter = 0
        fps_start = time.time()

    h, w, _ = frame.shape

    # 배경 이미지 리사이즈 (최초 1회)
    if bg_resized is None and bg_image_raw is not None:
        bg_resized = cv2.resize(bg_image_raw, (w, h))

    img_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    results = pose.process(img_rgb)

    # 배경 교체 (segmentation mask 활용)
    if results.segmentation_mask is not None and bg_resized is not None:
        mask = results.segmentation_mask  # 0~1 float, 사람=1
        mask_3ch = np.stack([mask] * 3, axis=-1)
        frame = (frame * mask_3ch + bg_resized * (1 - mask_3ch)).astype(np.uint8)

    if results.pose_landmarks:
        # 33개 전체 관절 좌표
        all_landmarks = []
        for lmk in results.pose_landmarks.landmark:
            all_landmarks.append([lmk.x, lmk.y, lmk.z])

        # 25개 관절을 카메라 화면에 스켈레톤으로 시각화
        smpl_pts = []
        for i, mp_idx in enumerate(MP_TO_SMPL):
            if i == 0:  # 0번: 양쪽 엉덩이 중간값 (골반)
                px = int((all_landmarks[23][0] + all_landmarks[24][0]) / 2 * w)
                py = int((all_landmarks[23][1] + all_landmarks[24][1]) / 2 * h)
            else:
                px = int(all_landmarks[mp_idx][0] * w)
                py = int(all_landmarks[mp_idx][1] * h)
            smpl_pts.append((px, py))
            cv2.circle(frame, (px, py), 4, (0, 255, 0), -1)

        for (a, b) in SMPL_CONNECTIONS:
            if a < len(smpl_pts) and b < len(smpl_pts):
                cv2.line(frame, smpl_pts[a], smpl_pts[b], (255, 255, 0), 2)

        # 데이터 전송
        data = {"all_landmarks": all_landmarks}
        sock.sendto(json.dumps(data).encode(), (UDP_IP, UDP_PORT))

    # 5. WSL2로부터 4개 근육 EMG 수신
    try:
        data_recv, _ = sock.recvfrom(4096)
        msg_recv = json.loads(data_recv.decode())
        for mc in muscle_config:
            val = msg_recv.get(mc["key"], 0)
            emg_histories[mc["key"]].append(val)
    except BlockingIOError:
        pass

    # 6. 그래프 실시간 업데이트 (5프레임마다 갱신하여 FPS 확보)
    if frame_count % 5 == 0:
        for i, mc in enumerate(muscle_config):
            hist = emg_histories[mc["key"]]
            if len(hist) > 0:
                lines[mc["key"]].set_data(range(len(hist)), list(hist))
                axes[i].set_xlim(0, max(100, len(hist)))
                current_max = max(hist)
                if current_max > axes[i].get_ylim()[1]:
                    axes[i].set_ylim(0, current_max * 1.2)

        fig.canvas.draw()
        fig.canvas.flush_events()

    cv2.putText(frame, f"FPS: {fps_display:.1f}", (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 255, 0), 2)
    cv2.imshow('MediaPipe + MIA Monitor', frame)
    if cv2.waitKey(1) & 0xFF == ord('q'): break

cap.release()
cv2.destroyAllWindows()
plt.close()
