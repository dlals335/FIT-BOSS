"""
개인화 캘리브레이션 세션

사용자 처음 시작 시 '개인화 모드' 실행
- 덤벨 컬 10회 수행
- MediaPipe 3D 관절 → 45차원 피처 추출
- EMG 센서 데이터 동기화 수집
- (features, emg) 쌍으로 저장

실행: python calibration_session.py --user_id 1 --port COM3
"""
import os
import sys
import cv2
import time
import json
import serial
import argparse
import threading
import numpy as np
import mediapipe as mp
from collections import deque
from datetime import datetime
from queue import Queue

DATA_DIR = os.path.dirname(os.path.abspath(__file__))
CALIBRATION_DIR = os.getenv('CALIBRATION_DIR', os.path.join(DATA_DIR, 'calibration_data'))

# ========== 설정 ==========
TARGET_REPS = 10            # 캘리브레이션 횟수 (고정)
SEQ_LEN = 30                # 시퀀스 길이
VIDEO_FPS = 30
SYNC_INTERVAL = 5.0         # EMG 재동기화 간격

# 덤벨컬 감지 설정
CURL_UP_THRESHOLD = 100     # 팔 굽힘 각도 (이하면 up)
CURL_DOWN_THRESHOLD = 150   # 팔 펴짐 각도 (이상이면 down)

# MediaPipe Pose 인덱스
MP_L_SHOULDER, MP_R_SHOULDER = 11, 12
MP_L_ELBOW, MP_R_ELBOW = 13, 14
MP_L_WRIST, MP_R_WRIST = 15, 16
MP_L_HIP, MP_R_HIP = 23, 24


# ========== 피처 추출 함수 (realtime_bicep_3d.py와 동일) ==========
def compute_angle(p1, p2, p3):
    """세 점 사이의 각도 코사인값"""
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


def extract_features(joints: dict, angles_history: list) -> tuple:
    """
    45차원 피처 추출 (기존 모델과 동일)

    Returns:
        (features, angles) - 45차원 피처와 각도 정보
    """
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


# ========== 캘리브레이션 세션 ==========
class CalibrationSession:
    """개인화 데이터 수집 세션"""

    def __init__(self, user_id: int, port: str = None, camera_id: int = 0):
        self.user_id = user_id
        self.port = port
        self.camera_id = camera_id

        # 저장 경로
        self.save_dir = os.path.join(CALIBRATION_DIR, f'user_{user_id}')
        os.makedirs(self.save_dir, exist_ok=True)

        # MediaPipe
        self.mp_pose = mp.solutions.pose
        self.pose = self.mp_pose.Pose(
            static_image_mode=False,
            model_complexity=1,
            smooth_landmarks=True,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5
        )

        # 데이터 버퍼
        self.feature_buffer = deque(maxlen=SEQ_LEN)
        self.angles_history = deque(maxlen=3)

        # 수집된 시퀀스
        self.sequences = []     # (seq_len, 45) 시퀀스들
        self.emg_targets = []   # (seq_len, 2) EMG 타겟들

        # EMG
        self.serial_port = None
        self.emg_connected = False
        self.emg_queue = Queue()
        self.current_emg = [0, 0]  # [left, right]

        # 운동 감지
        self.rep_count = 0
        self.is_up = False
        self.last_rep_time = 0

        # 세션 상태
        self.is_running = False
        self.is_collecting = False
        self.base_time = None

    def get_pc_time_ms(self):
        return int(time.time() * 1000)

    def connect_emg(self) -> bool:
        """EMG 센서 연결"""
        if not self.port:
            print("[EMG] 포트 미지정 - 시뮬레이션 모드")
            return False

        try:
            self.serial_port = serial.Serial(self.port, 115200, timeout=0.1)
            time.sleep(2)
            self.serial_port.reset_input_buffer()

            # 시간 동기화
            pc_time = self.get_pc_time_ms()
            self.serial_port.write(f"SYNC:{pc_time}\n".encode())
            time.sleep(0.1)

            self.emg_connected = True
            print(f"[EMG] 연결됨: {self.port}")
            return True

        except Exception as e:
            print(f"[EMG] 연결 실패: {e}")
            return False

    def emg_reader_thread(self):
        """EMG 데이터 수신 스레드"""
        last_sync = time.time()

        while self.is_running:
            # 주기적 재동기화
            if time.time() - last_sync > SYNC_INTERVAL:
                pc_time = self.get_pc_time_ms()
                self.serial_port.write(f"SYNC:{pc_time}\n".encode())
                last_sync = time.time()

            # 데이터 읽기
            if self.serial_port and self.serial_port.in_waiting > 0:
                try:
                    line = self.serial_port.readline().decode('utf-8').strip()

                    if line.startswith("EMG:"):
                        # "EMG:timestamp,left,right" 또는 "EMG:timestamp,value"
                        parts = line[4:].split(',')
                        if len(parts) >= 3:
                            self.current_emg = [int(parts[1]), int(parts[2])]
                        elif len(parts) >= 2:
                            value = int(parts[1])
                            self.current_emg = [value, value]  # 단일 센서면 양쪽 동일

                except Exception:
                    pass

            time.sleep(0.001)

    def simulate_emg(self, l_angle_deg: float, r_angle_deg: float) -> tuple:
        """
        EMG 시뮬레이션 (센서 없을 때)

        팔꿈치 각도 기반 EMG 추정
        """
        def angle_to_emg(angle):
            if angle >= 150:
                return 0
            elif angle <= 60:
                return 100
            else:
                ratio = (150 - angle) / 90
                return int(ratio * 100)

        return angle_to_emg(l_angle_deg), angle_to_emg(r_angle_deg)

    def detect_rep(self, l_angle_deg: float, r_angle_deg: float) -> bool:
        """
        덤벨컬 반복 감지

        Returns:
            True if rep completed
        """
        avg_angle = (l_angle_deg + r_angle_deg) / 2

        if not self.is_up and avg_angle < CURL_UP_THRESHOLD:
            self.is_up = True

        if self.is_up and avg_angle > CURL_DOWN_THRESHOLD:
            self.is_up = False

            # 너무 빠른 반복 방지 (최소 1초)
            current_time = time.time()
            if current_time - self.last_rep_time > 1.0:
                self.last_rep_time = current_time
                return True

        return False

    def collect_sequence(self, features: np.ndarray, emg_left: int, emg_right: int):
        """시퀀스 및 EMG 데이터 수집"""
        self.feature_buffer.append(features)

        if len(self.feature_buffer) >= SEQ_LEN:
            # 시퀀스 저장
            seq = np.array(list(self.feature_buffer))
            self.sequences.append(seq)

            # EMG 타겟 (0-100 → 0-1 정규화)
            emg_normalized = np.array([
                [emg_left / 100.0, emg_right / 100.0]
            ] * SEQ_LEN)
            self.emg_targets.append(emg_normalized)

    def start(self):
        """캘리브레이션 세션 시작"""
        print("\n" + "=" * 60)
        print(f"개인화 캘리브레이션 세션 - User {self.user_id}")
        print("=" * 60)
        print(f"\n목표: 덤벨 컬 {TARGET_REPS}회 수행")
        print("정확한 자세로 천천히 수행해주세요.\n")

        # EMG 연결
        if self.port:
            self.connect_emg()

        # EMG 스레드
        self.is_running = True
        if self.emg_connected:
            emg_thread = threading.Thread(target=self.emg_reader_thread, daemon=True)
            emg_thread.start()

        # 카메라
        cap = cv2.VideoCapture(self.camera_id)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

        if not cap.isOpened():
            print("[ERROR] 카메라 열기 실패")
            return False

        print("[조작법]")
        print("  스페이스바: 수집 시작")
        print("  'q': 종료")
        print("\n대기 중... 스페이스바를 눌러 시작하세요.")

        self.main_loop(cap)

        cap.release()
        cv2.destroyAllWindows()
        self.pose.close()

        if self.serial_port:
            self.serial_port.close()

        return True

    def main_loop(self, cap):
        """메인 루프"""
        while self.is_running:
            ret, frame = cap.read()
            if not ret:
                break

            frame = cv2.flip(frame, 1)
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            results = self.pose.process(rgb_frame)

            l_angle_deg = 180.0
            r_angle_deg = 180.0
            emg_left, emg_right = 0, 0

            if results.pose_world_landmarks:
                wlm = results.pose_world_landmarks.landmark

                # 3D 좌표 추출 (미러링 적용)
                joints = {
                    'L_Shoulder': np.array([wlm[MP_R_SHOULDER].x, wlm[MP_R_SHOULDER].y, wlm[MP_R_SHOULDER].z]),
                    'R_Shoulder': np.array([wlm[MP_L_SHOULDER].x, wlm[MP_L_SHOULDER].y, wlm[MP_L_SHOULDER].z]),
                    'L_Elbow': np.array([wlm[MP_R_ELBOW].x, wlm[MP_R_ELBOW].y, wlm[MP_R_ELBOW].z]),
                    'R_Elbow': np.array([wlm[MP_L_ELBOW].x, wlm[MP_L_ELBOW].y, wlm[MP_L_ELBOW].z]),
                    'L_Wrist': np.array([wlm[MP_R_WRIST].x, wlm[MP_R_WRIST].y, wlm[MP_R_WRIST].z]),
                    'R_Wrist': np.array([wlm[MP_L_WRIST].x, wlm[MP_L_WRIST].y, wlm[MP_L_WRIST].z]),
                    'L_Hip': np.array([wlm[MP_R_HIP].x, wlm[MP_R_HIP].y, wlm[MP_R_HIP].z]),
                    'R_Hip': np.array([wlm[MP_L_HIP].x, wlm[MP_L_HIP].y, wlm[MP_L_HIP].z]),
                }

                # 팔꿈치 각도
                l_elbow_cos = compute_angle(joints['L_Shoulder'], joints['L_Elbow'], joints['L_Wrist'])
                r_elbow_cos = compute_angle(joints['R_Shoulder'], joints['R_Elbow'], joints['R_Wrist'])
                l_angle_deg = np.degrees(np.arccos(np.clip(l_elbow_cos, -1, 1)))
                r_angle_deg = np.degrees(np.arccos(np.clip(r_elbow_cos, -1, 1)))

                # 피처 추출
                features, angles = extract_features(joints, list(self.angles_history))
                self.angles_history.append(angles)

                # EMG 값
                if self.emg_connected:
                    emg_left, emg_right = self.current_emg
                else:
                    emg_left, emg_right = self.simulate_emg(l_angle_deg, r_angle_deg)

                # 수집 중이면 데이터 저장
                if self.is_collecting:
                    self.collect_sequence(features, emg_left, emg_right)

                    # 반복 감지
                    if self.detect_rep(l_angle_deg, r_angle_deg):
                        self.rep_count += 1
                        print(f"[REP] {self.rep_count}/{TARGET_REPS} 완료!")

                        if self.rep_count >= TARGET_REPS:
                            print("\n캘리브레이션 완료!")
                            self.is_collecting = False
                            self.save_data()
                            self.is_running = False

            # 화면 표시
            self.draw_ui(frame, l_angle_deg, r_angle_deg, emg_left, emg_right)
            cv2.imshow('Calibration Session', frame)

            key = cv2.waitKey(1) & 0xFF
            if key == ord('q'):
                self.is_running = False
            elif key == ord(' '):
                if not self.is_collecting:
                    self.is_collecting = True
                    self.rep_count = 0
                    self.feature_buffer.clear()
                    self.angles_history.clear()
                    self.sequences = []
                    self.emg_targets = []
                    print("\n[START] 수집 시작! 덤벨 컬을 시작하세요.")

    def draw_ui(self, frame, l_angle, r_angle, emg_l, emg_r):
        """UI 그리기"""
        h, w = frame.shape[:2]

        # 상태
        if self.is_collecting:
            status = f"COLLECTING - {self.rep_count}/{TARGET_REPS}"
            color = (0, 0, 255)
        else:
            status = "READY - Press SPACE"
            color = (128, 128, 128)

        cv2.putText(frame, status, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)

        # 각도
        cv2.putText(frame, f"L Angle: {l_angle:.0f}", (10, 60),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 100, 100), 2)
        cv2.putText(frame, f"R Angle: {r_angle:.0f}", (10, 85),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (100, 100, 255), 2)

        # EMG
        emg_status = "EMG: SENSOR" if self.emg_connected else "EMG: SIM"
        cv2.putText(frame, emg_status, (10, 115),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0) if self.emg_connected else (255, 255, 0), 1)
        cv2.putText(frame, f"L: {emg_l}  R: {emg_r}", (10, 140),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

        # 진행 바
        if self.is_collecting:
            bar_width = int((self.rep_count / TARGET_REPS) * (w - 40))
            cv2.rectangle(frame, (20, h - 40), (w - 20, h - 20), (50, 50, 50), -1)
            cv2.rectangle(frame, (20, h - 40), (20 + bar_width, h - 20), (0, 255, 0), -1)

        # 안내
        cv2.putText(frame, f"User {self.user_id} Calibration", (w - 200, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)

    def save_data(self):
        """수집 데이터 저장"""
        if len(self.sequences) == 0:
            print("[WARNING] 저장할 데이터 없음")
            return

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        # X: 피처 시퀀스
        X = np.array(self.sequences)
        np.save(os.path.join(self.save_dir, f'X_calibration_{timestamp}.npy'), X)

        # y: EMG 타겟
        y = np.array(self.emg_targets)
        np.save(os.path.join(self.save_dir, f'y_calibration_{timestamp}.npy'), y)

        # 메타데이터
        metadata = {
            'user_id': self.user_id,
            'timestamp': timestamp,
            'target_reps': TARGET_REPS,
            'actual_reps': self.rep_count,
            'sequences': len(self.sequences),
            'seq_len': SEQ_LEN,
            'feature_dim': 45,
            'emg_sensor': self.emg_connected
        }
        with open(os.path.join(self.save_dir, f'metadata_{timestamp}.json'), 'w') as f:
            json.dump(metadata, f, indent=2)

        print(f"\n[SAVED] {self.save_dir}")
        print(f"  - X: {X.shape}")
        print(f"  - y: {y.shape}")
        print(f"  - 시퀀스 수: {len(self.sequences)}")


def main():
    parser = argparse.ArgumentParser(description='개인화 캘리브레이션')
    parser.add_argument('--user_id', type=int, required=True, help='사용자 ID')
    parser.add_argument('--port', type=str, default=None, help='EMG 시리얼 포트 (없으면 시뮬레이션)')
    parser.add_argument('--camera', type=int, default=0, help='카메라 ID')
    args = parser.parse_args()

    session = CalibrationSession(
        user_id=args.user_id,
        port=args.port,
        camera_id=args.camera
    )
    session.start()


if __name__ == '__main__':
    main()
