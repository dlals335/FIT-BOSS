"""
ESP32 + 카메라 동기화 녹화 (PC 시스템 시간 기준)

=== 동기화 원리 ===
1. PC 시스템 시간을 공통 기준으로 사용
2. ESP32에 PC 시간 전송 → ESP32가 자체 millis()와 offset 계산
3. 카메라 프레임에 PC 시간 기록
4. 모든 데이터가 동일한 시간 기준 사용

=== 시간 흐름 ===
PC time (ms):     0      100     200     300     400
                  │       │       │       │       │
ESP32 offset:   ──┼──계산──────────────────────────
                  │       │       │       │       │
Camera frame:     ●───────●───────●───────●───────●
                  t=0    t=100   t=200   t=300   t=400

EMG sample:    |||||||||||||||||||||||||||||||||||
               t=0,1,2,3...  (동일 시간 기준)

실행: python record_synced.py --subject S01 --session 001 --weight 4kg --port COM3
"""
import os
import cv2
import time
import json
import serial
import argparse
import threading
import numpy as np
import mediapipe as mp
from datetime import datetime
from queue import Queue
from collections import deque

# ========== 설정 ==========
VIDEO_FPS = 30
EMG_SAMPLE_RATE = 1000  # Hz
SYNC_INTERVAL = 5.0     # 재동기화 간격 (초)
SAVE_VIDEO = False      # True: 비디오 저장, False: 관절+EMG만 저장

# ========== 상반신 관절 (MediaPipe 인덱스) ==========
UPPER_BODY_JOINTS = [
    11, 12,  # 어깨 (L, R)
    13, 14,  # 팔꿈치 (L, R)
    15, 16,  # 손목 (L, R)
    23, 24,  # 엉덩이 (L, R)
]

# 상반신 연결선 (MediaPipe 인덱스 쌍)
UPPER_BODY_CONNECTIONS = [
    (11, 12),  # 어깨 - 어깨
    (11, 13),  # 왼어깨 - 왼팔꿈치
    (13, 15),  # 왼팔꿈치 - 왼손목
    (12, 14),  # 오른어깨 - 오른팔꿈치
    (14, 16),  # 오른팔꿈치 - 오른손목
    (11, 23),  # 왼어깨 - 왼엉덩이
    (12, 24),  # 오른어깨 - 오른엉덩이
    (23, 24),  # 엉덩이 - 엉덩이
]


class SyncedRecorder:
    def __init__(self, subject, session, weight, port, camera_id=0):
        self.subject = subject
        self.session = session
        self.weight = weight

        # 저장 경로
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.save_dir = os.path.join(base_dir, 'raw', subject,
                                      f'session_{session}_{weight}')
        os.makedirs(self.save_dir, exist_ok=True)

        # 시리얼 연결
        self.serial_port = None
        self.port = port
        self.emg_connected = False

        # 카메라
        self.camera_id = camera_id
        self.cap = None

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
        self.emg_data = []      # [(timestamp_ms, value), ...]
        self.video_data = []    # [(timestamp_ms, frame), ...]
        self.joint_data = []    # [(timestamp_ms, landmarks), ...]

        # 동기화
        self.base_time = None   # 녹화 시작 시점 (PC time ms)
        self.is_recording = False
        self.is_running = False

        # 스레드
        self.emg_thread = None
        self.emg_queue = Queue()

    def get_pc_time_ms(self):
        """현재 PC 시간을 밀리초로 반환"""
        return int(time.time() * 1000)

    def get_relative_time_ms(self):
        """녹화 시작 기준 상대 시간 (ms)"""
        if self.base_time is None:
            return 0
        return self.get_pc_time_ms() - self.base_time

    def connect_esp32(self):
        """ESP32 연결 및 시간 동기화"""
        try:
            self.serial_port = serial.Serial(self.port, 115200, timeout=0.1)
            time.sleep(2)  # ESP32 리셋 대기

            # 버퍼 클리어
            self.serial_port.reset_input_buffer()

            # 시간 동기화
            self.sync_time()
            self.emg_connected = True
            print(f"[ESP32] 연결됨: {self.port}")
            return True

        except Exception as e:
            print(f"[ESP32] 연결 실패: {e}")
            self.emg_connected = False
            return False

    def sync_time(self):
        """ESP32와 시간 동기화"""
        if self.serial_port is None:
            return False

        pc_time = self.get_pc_time_ms()
        sync_cmd = f"SYNC:{pc_time}\n"
        self.serial_port.write(sync_cmd.encode())

        # 응답 대기
        time.sleep(0.1)
        while self.serial_port.in_waiting > 0:
            response = self.serial_port.readline().decode('utf-8').strip()
            if response.startswith("SYNCED:"):
                print(f"[SYNC] PC time: {pc_time}, ESP32 confirmed")
                return True

        return False

    def emg_reader_thread(self):
        """EMG 데이터 수신 스레드"""
        last_sync = time.time()

        while self.is_running:
            # 주기적 재동기화
            if time.time() - last_sync > SYNC_INTERVAL:
                self.sync_time()
                last_sync = time.time()

            # 데이터 읽기
            if self.serial_port and self.serial_port.in_waiting > 0:
                try:
                    line = self.serial_port.readline().decode('utf-8').strip()

                    if line.startswith("EMG:"):
                        # "EMG:timestamp,value" 파싱
                        parts = line[4:].split(',')
                        if len(parts) >= 2:
                            esp_timestamp = int(parts[0])
                            value = int(parts[1])

                            # 상대 시간으로 변환
                            if self.base_time:
                                relative_time = esp_timestamp - self.base_time
                                if self.is_recording:
                                    self.emg_queue.put((relative_time, value))

                except Exception as e:
                    pass

            time.sleep(0.0005)  # 0.5ms

    def connect_camera(self):
        """카메라 연결"""
        self.cap = cv2.VideoCapture(self.camera_id)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        self.cap.set(cv2.CAP_PROP_FPS, VIDEO_FPS)

        if self.cap.isOpened():
            actual_fps = self.cap.get(cv2.CAP_PROP_FPS)
            print(f"[카메라] 연결됨: {actual_fps} FPS")
            return True
        else:
            print("[카메라] 연결 실패")
            return False

    def start(self):
        """녹화 시작"""
        print("\n" + "=" * 60)
        print("동기화 녹화 시스템")
        print("=" * 60)

        # 연결
        if self.port:
            self.connect_esp32()

        if not self.connect_camera():
            return

        # EMG 스레드 시작
        self.is_running = True
        if self.emg_connected:
            self.emg_thread = threading.Thread(target=self.emg_reader_thread)
            self.emg_thread.start()

        print("\n[조작법]")
        print("  스페이스바: 녹화 시작/중지")
        print("  'q': 종료")
        print("\n대기 중...")

        # 메인 루프
        self.main_loop()

    def main_loop(self):
        """메인 녹화 루프"""
        mp_drawing = mp.solutions.drawing_utils

        while self.is_running:
            ret, frame = self.cap.read()
            if not ret:
                break

            # 현재 시간
            current_time = self.get_relative_time_ms()

            # MediaPipe 처리
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            results = self.pose.process(frame_rgb)

            # 디스플레이 프레임
            display_frame = frame.copy()

            if results.pose_landmarks:
                # 상반신만 그리기
                pose_lms = results.pose_landmarks.landmark
                h, w = display_frame.shape[:2]

                # 관절점 그리기 (상반신만)
                for idx in UPPER_BODY_JOINTS:
                    lm = pose_lms[idx]
                    cx, cy = int(lm.x * w), int(lm.y * h)
                    cv2.circle(display_frame, (cx, cy), 5, (0, 255, 0), -1)

                # 연결선 그리기 (상반신만)
                for start_idx, end_idx in UPPER_BODY_CONNECTIONS:
                    start = pose_lms[start_idx]
                    end = pose_lms[end_idx]
                    x1, y1 = int(start.x * w), int(start.y * h)
                    x2, y2 = int(end.x * w), int(end.y * h)
                    cv2.line(display_frame, (x1, y1), (x2, y2), (0, 255, 0), 2)

                # 녹화 중이면 데이터 저장
                if self.is_recording:
                    # 얼굴 제외 (0-10), 몸통만 저장 (11-32: 22개 관절)
                    all_landmarks = results.pose_landmarks.landmark
                    landmarks = np.array([
                        [all_landmarks[i].x, all_landmarks[i].y, all_landmarks[i].z]
                        for i in range(11, 33)  # 11~32 (어깨~발)
                    ])
                    self.joint_data.append((current_time, landmarks))
                    if SAVE_VIDEO:
                        self.video_data.append((current_time, frame.copy()))

            # EMG 큐에서 데이터 수집
            while not self.emg_queue.empty():
                self.emg_data.append(self.emg_queue.get())

            # 상태 표시
            status_color = (0, 0, 255) if self.is_recording else (128, 128, 128)
            status_text = "REC" if self.is_recording else "STANDBY"

            cv2.putText(display_frame, status_text, (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 1, status_color, 2)
            cv2.putText(display_frame, f'Time: {current_time/1000:.1f}s', (10, 60),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
            cv2.putText(display_frame, f'Joints: {len(self.joint_data)}', (10, 90),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 1)
            cv2.putText(display_frame, f'EMG: {len(self.emg_data)}', (10, 120),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 1)

            if self.emg_connected:
                cv2.putText(display_frame, "ESP32: OK", (10, 150),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)
            else:
                cv2.putText(display_frame, "ESP32: --", (10, 150),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (128, 128, 128), 1)

            cv2.imshow('Synced Recording', display_frame)

            key = cv2.waitKey(1) & 0xFF
            if key == ord('q'):
                break
            elif key == ord(' '):
                if not self.is_recording:
                    # 녹화 시작
                    self.base_time = self.get_pc_time_ms()
                    self.sync_time()  # 재동기화
                    self.is_recording = True
                    self.emg_data = []
                    self.video_data = []
                    self.joint_data = []
                    print(f"\n[REC] 녹화 시작 - Base time: {self.base_time}")
                else:
                    # 녹화 중지
                    self.is_recording = False
                    print(f"\n[STOP] 녹화 중지")
                    print(f"  Joint frames: {len(self.joint_data)}")
                    print(f"  EMG samples: {len(self.emg_data)}")

        self.cleanup()

    def cleanup(self):
        """정리 및 저장"""
        self.is_running = False
        self.is_recording = False

        if self.emg_thread:
            self.emg_thread.join(timeout=1)

        if self.cap:
            self.cap.release()

        if self.serial_port:
            self.serial_port.close()

        cv2.destroyAllWindows()
        self.pose.close()

        # 데이터 저장
        self.save_data()

    def save_data(self):
        """데이터 저장"""
        if len(self.joint_data) == 0:
            print("\n저장할 데이터 없음")
            return

        print("\n" + "=" * 60)
        print("데이터 저장 중...")

        # 1. 관절 데이터
        joint_timestamps = np.array([t for t, _ in self.joint_data])
        joint_values = np.array([j for _, j in self.joint_data])
        np.save(os.path.join(self.save_dir, 'joints_all.npy'), joint_values)
        np.save(os.path.join(self.save_dir, 'joints_timestamps.npy'), joint_timestamps)
        print(f"  관절: {joint_values.shape}")

        # 2. EMG 데이터 (동기화)
        if len(self.emg_data) > 0:
            emg_timestamps = np.array([t for t, _ in self.emg_data])
            emg_values = np.array([v for _, v in self.emg_data])

            # 각 관절 프레임에 대응하는 EMG 값 찾기
            synced_emg = self.sync_emg_to_joints(joint_timestamps, emg_timestamps, emg_values)
            np.save(os.path.join(self.save_dir, 'emg_synced.npy'), synced_emg)
            np.save(os.path.join(self.save_dir, 'emg_raw.npy'),
                    np.column_stack([emg_timestamps, emg_values]))
            print(f"  EMG (동기화): {synced_emg.shape}")
            print(f"  EMG (원본): {len(emg_values)} samples")

        # 3. 비디오 (SAVE_VIDEO=True일 때만)
        if SAVE_VIDEO and len(self.video_data) > 0:
            video_path = os.path.join(self.save_dir, 'video.mp4')
            fourcc = cv2.VideoWriter_fourcc(*'mp4v')
            out = cv2.VideoWriter(video_path, fourcc, VIDEO_FPS, (640, 480))
            for _, frame in self.video_data:
                out.write(frame)
            out.release()
            print(f"  비디오: {len(self.video_data)} frames")
        else:
            print(f"  비디오: 저장 안함 (SAVE_VIDEO=False)")

        # 4. 메타데이터 (numpy 타입을 Python 타입으로 변환)
        duration = int(joint_timestamps[-1]) if len(joint_timestamps) > 0 else 0
        metadata = {
            'subject': self.subject,
            'session': self.session,
            'weight': self.weight,
            'video_fps': int(VIDEO_FPS),
            'emg_sample_rate': int(EMG_SAMPLE_RATE),
            'total_joint_frames': int(len(self.joint_data)),
            'total_emg_samples': int(len(self.emg_data)),
            'duration_ms': duration,
            'base_time': int(self.base_time) if self.base_time else 0,
            'recorded_at': datetime.now().isoformat(),
            'sync_method': 'pc_system_time'
        }
        with open(os.path.join(self.save_dir, 'metadata.json'), 'w') as f:
            json.dump(metadata, f, indent=2)

        print("=" * 60)
        print(f"저장 완료: {self.save_dir}")
        print("=" * 60)

    def sync_emg_to_joints(self, joint_ts, emg_ts, emg_values, window_ms=16):
        """
        EMG를 관절 프레임에 동기화

        각 관절 프레임 시점에서 ±window_ms 범위의 EMG RMS 계산
        """
        synced = []

        for jt in joint_ts:
            # 해당 시점 주변 EMG 찾기
            mask = np.abs(emg_ts - jt) <= window_ms

            if np.any(mask):
                # RMS 계산
                window_values = emg_values[mask]
                rms = np.sqrt(np.mean(window_values ** 2))
                synced.append(rms)
            else:
                # 가장 가까운 값
                if len(emg_ts) > 0:
                    idx = np.argmin(np.abs(emg_ts - jt))
                    synced.append(emg_values[idx])
                else:
                    synced.append(0)

        return np.array(synced)


def main():
    parser = argparse.ArgumentParser(description='동기화 녹화')
    parser.add_argument('--subject', type=str, required=True)
    parser.add_argument('--session', type=str, required=True)
    parser.add_argument('--weight', type=str, required=True)
    parser.add_argument('--port', type=str, default=None,
                        help='ESP32 시리얼 포트 (없으면 영상만 녹화)')
    parser.add_argument('--camera', type=int, default=0)
    args = parser.parse_args()

    recorder = SyncedRecorder(
        subject=args.subject,
        session=args.session,
        weight=args.weight,
        port=args.port,
        camera_id=args.camera
    )
    recorder.start()


if __name__ == '__main__':
    main()
