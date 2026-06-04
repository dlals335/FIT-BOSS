"""
EMG 센서 + 영상 + 관절 데이터 동시 녹화 모듈

- 영상: .mp4 파일로 저장
- 데이터: .csv 파일로 저장 (타임스탬프, EMG 3채널, 관절 33개)
- 동기화: 녹화 시작 시점 기준 타임스탬프

Usage:
    python emg_video_recorder.py
    - 's' 키: 녹화 시작/중지
    - 'q' 키: 종료
"""

import cv2
import csv
import json
import time
import serial
import threading
from datetime import datetime
from pathlib import Path

from pose_extractor import PoseExtractor


class EMGVideoRecorder:
    """EMG 센서값 + 영상 + 관절 데이터를 동시에 녹화합니다."""

    def __init__(
        self,
        serial_port='COM1',
        baud_rate=115200,
        camera_index=0,
        output_dir='recordings',
        fps=30,
    ):
        self.serial_port = serial_port
        self.baud_rate = baud_rate
        self.camera_index = camera_index
        self.output_dir = Path(output_dir)
        self.fps = fps

        # 상태 변수
        self.is_recording = False
        self.is_running = False

        # EMG 데이터 (스레드 간 공유)
        self.latest_emg = [0.0, 0.0, 0.0]  # 3채널
        self.emg_lock = threading.Lock()

        # 리소스
        self.serial_conn = None
        self.pose_extractor = None
        self.video_writer = None
        self.csv_writer = None
        self.csv_file = None
        self.record_start_time = None

    def _serial_reader_thread(self):
        """시리얼 포트에서 EMG 데이터를 지속적으로 읽는 스레드."""
        while self.is_running:
            try:
                if self.serial_conn and self.serial_conn.in_waiting > 0:
                    line = self.serial_conn.readline().decode('utf-8').strip()
                    data = json.loads(line)

                    # EMG 데이터 추출 (JSON 구조에 맞게 수정 필요)
                    # 예상 형식: {"emg": [val1, val2, val3]} 또는 {"emg1": val1, "emg2": val2, "emg3": val3}
                    with self.emg_lock:
                        if 'emg' in data and isinstance(data['emg'], list):
                            self.latest_emg = data['emg'][:3]
                        elif 'emg1' in data:
                            self.latest_emg = [
                                data.get('emg1', 0),
                                data.get('emg2', 0),
                                data.get('emg3', 0),
                            ]
            except (json.JSONDecodeError, UnicodeDecodeError):
                pass
            except Exception as e:
                if self.is_running:
                    print(f"시리얼 읽기 오류: {e}")
            time.sleep(0.001)  # CPU 부하 방지

    def _get_csv_header(self):
        """CSV 헤더 생성 (타임스탬프 + EMG 3채널 + 관절 33개 * 3좌표)."""
        header = ['timestamp', 'emg_1', 'emg_2', 'emg_3']
        for i in range(33):
            header.extend([f'joint_{i}_x', f'joint_{i}_y', f'joint_{i}_z'])
        return header

    def _flatten_landmarks(self, landmarks):
        """33개 관절 좌표를 1차원 리스트로 변환."""
        if landmarks is None:
            return [None] * (33 * 3)
        flat = []
        for joint in landmarks:
            flat.extend(joint)
        return flat

    def start(self):
        """카메라, 시리얼 연결을 초기화하고 메인 루프를 시작합니다."""
        # 출력 디렉토리 생성
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # 포즈 추출기 시작
        self.pose_extractor = PoseExtractor(camera_index=self.camera_index)
        self.pose_extractor.start()
        print(f"카메라 연결됨 (index={self.camera_index})")

        # 시리얼 연결
        try:
            self.serial_conn = serial.Serial(
                self.serial_port, self.baud_rate, timeout=1
            )
            print(f"시리얼 연결됨 ({self.serial_port}, {self.baud_rate})")
        except serial.SerialException as e:
            print(f"시리얼 연결 실패: {e}")
            print("EMG 데이터 없이 영상만 녹화합니다.")
            self.serial_conn = None

        # 시리얼 읽기 스레드 시작
        self.is_running = True
        if self.serial_conn:
            self.serial_thread = threading.Thread(
                target=self._serial_reader_thread, daemon=True
            )
            self.serial_thread.start()

        self._main_loop()

    def _start_recording(self):
        """녹화 시작 - 영상 파일과 CSV 파일 생성."""
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        video_path = self.output_dir / f'recording_{timestamp}.mp4'
        csv_path = self.output_dir / f'recording_{timestamp}.csv'

        # 카메라 해상도 가져오기
        frame_width = int(self.pose_extractor.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        frame_height = int(self.pose_extractor.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

        # VideoWriter 설정
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        self.video_writer = cv2.VideoWriter(
            str(video_path), fourcc, self.fps, (frame_width, frame_height)
        )

        # CSV 파일 설정
        self.csv_file = open(csv_path, 'w', newline='', encoding='utf-8')
        self.csv_writer = csv.writer(self.csv_file)
        self.csv_writer.writerow(self._get_csv_header())

        self.record_start_time = time.time()
        self.is_recording = True

        print(f"\n녹화 시작!")
        print(f"  영상: {video_path}")
        print(f"  데이터: {csv_path}")

    def _stop_recording(self):
        """녹화 중지 - 파일 저장."""
        self.is_recording = False

        if self.video_writer:
            self.video_writer.release()
            self.video_writer = None

        if self.csv_file:
            self.csv_file.close()
            self.csv_file = None
            self.csv_writer = None

        print("\n녹화 중지 - 파일 저장 완료")

    def _main_loop(self):
        """메인 루프 - 프레임 표시 및 녹화."""
        import mediapipe as mp
        mp_drawing = mp.solutions.drawing_utils
        mp_pose = mp.solutions.pose

        print("\n조작법:")
        print("  's' - 녹화 시작/중지")
        print("  'q' - 종료\n")

        while self.is_running:
            result = self.pose_extractor.get_frame()
            if result is None:
                break

            frame = result['frame']
            landmarks = result['landmarks']

            # 현재 EMG 값 가져오기
            with self.emg_lock:
                current_emg = self.latest_emg.copy()

            # 녹화 중이면 데이터 저장
            if self.is_recording:
                elapsed = time.time() - self.record_start_time

                # 영상 프레임 저장
                self.video_writer.write(frame)

                # CSV 행 저장
                row = [elapsed] + current_emg + self._flatten_landmarks(landmarks)
                self.csv_writer.writerow(row)

            # 화면에 정보 표시
            display_frame = frame.copy()

            # 포즈 그리기
            if result['pose_landmarks']:
                mp_drawing.draw_landmarks(
                    display_frame, result['pose_landmarks'], mp_pose.POSE_CONNECTIONS
                )

            # EMG 값 표시
            emg_text = f"EMG: [{current_emg[0]:.1f}, {current_emg[1]:.1f}, {current_emg[2]:.1f}]"
            cv2.putText(
                display_frame, emg_text, (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2
            )

            # 녹화 상태 표시
            if self.is_recording:
                elapsed = time.time() - self.record_start_time
                rec_text = f"REC {elapsed:.1f}s"
                cv2.putText(
                    display_frame, rec_text, (10, 60),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2
                )
                # 빨간 원 (녹화 표시)
                cv2.circle(display_frame, (display_frame.shape[1] - 30, 30), 10, (0, 0, 255), -1)

            cv2.imshow("EMG Video Recorder", display_frame)

            key = cv2.waitKey(1) & 0xFF
            if key == ord('q'):
                break
            elif key == ord('s'):
                if self.is_recording:
                    self._stop_recording()
                else:
                    self._start_recording()

        self._cleanup()

    def _cleanup(self):
        """리소스 정리."""
        self.is_running = False

        if self.is_recording:
            self._stop_recording()

        if self.pose_extractor:
            self.pose_extractor.release()

        if self.serial_conn:
            self.serial_conn.close()

        cv2.destroyAllWindows()
        print("종료")


if __name__ == "__main__":
    # 설정값 (필요에 따라 수정)
    recorder = EMGVideoRecorder(
        serial_port='COM1',      # EMG 센서 시리얼 포트
        baud_rate=115200,        # 통신 속도
        camera_index=0,          # 웹캠 인덱스
        output_dir='recordings', # 저장 경로
        fps=30,                  # 녹화 FPS
    )
    recorder.start()
