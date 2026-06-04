"""
[Windows] 근육활성도 실시간 모니터

공용 카메라 모듈(camera/)을 사용하여 웹캠에서 포즈를 추출하고,
WSL2의 EMG 서버(emg_server.py)에 UDP로 전송한 뒤,
예측된 근육활성도(EMG) 값을 실시간 그래프로 시각화합니다.

실행:
    conda activate mia
    cd projects
    python 근육활성도측정/emg_monitor.py
"""

import cv2
import socket
import json
import numpy as np
import matplotlib.pyplot as plt
from collections import deque
import sys
import os

# camera 모듈 경로 추가
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from camera.pose_extractor import PoseExtractor, calculate_angle

# ── UDP 설정 ──
UDP_IP = "192.168.167.181"  # WSL2 IP (환경에 맞게 수정)
UDP_PORT = 5005


def setup_graphs():
    """실시간 그래프 (2행 1열) 초기화"""
    plt.ion()
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8, 8))

    angle_history = deque(maxlen=100)
    line1, = ax1.plot([], [], 'b-', label='Elbow Angle')
    ax1.set_ylim(0, 180)
    ax1.set_title('Real-time Joint Angle')
    ax1.legend(loc='upper right')

    emg_history = deque(maxlen=100)
    line2, = ax2.plot([], [], 'r-', label='Bicep EMG')
    ax2.set_ylim(0, 100)
    ax2.set_title('Predicted Muscle Activity (MIA)')
    ax2.legend(loc='upper right')

    return fig, ax1, ax2, line1, line2, angle_history, emg_history


def draw_skeleton_overlay(frame, landmarks_2d):
    """프레임에 어깨-팔꿈치-손목 스켈레톤 오버레이를 그립니다."""
    if landmarks_2d is None:
        return frame, None

    h, w, _ = frame.shape

    r_shoulder = landmarks_2d[12]
    r_elbow = landmarks_2d[14]
    r_wrist = landmarks_2d[16]
    angle = calculate_angle(r_shoulder, r_elbow, r_wrist)

    shoulder_px = (int(r_shoulder[0] * w), int(r_shoulder[1] * h))
    elbow_px = (int(r_elbow[0] * w), int(r_elbow[1] * h))
    wrist_px = (int(r_wrist[0] * w), int(r_wrist[1] * h))

    cv2.line(frame, shoulder_px, elbow_px, (255, 0, 0), 4)
    cv2.line(frame, elbow_px, wrist_px, (0, 255, 0), 4)
    cv2.putText(frame, f"Angle: {angle:.1f}",
                (elbow_px[0] - 50, elbow_px[1] - 30),
                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)

    return frame, angle


def main():
    # 1. 공용 카메라 모듈 초기화
    extractor = PoseExtractor(camera_index=0)
    extractor.start()

    # 2. UDP 소켓 설정
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setblocking(False)

    # 3. 그래프 초기화
    fig, ax1, ax2, line1, line2, angle_history, emg_history = setup_graphs()

    print("근육활성도 모니터 시작... (종료: q키)")

    try:
        while extractor.is_opened():
            result = extractor.get_frame()
            if result is None:
                break

            frame = result['frame']
            landmarks = result['landmarks']

            angle = 0
            if landmarks is not None:
                # 스켈레톤 오버레이 그리기
                frame, angle_val = draw_skeleton_overlay(frame, landmarks)
                if angle_val is not None:
                    angle = angle_val

                # EMG 서버로 데이터 전송
                data = {
                    "all_landmarks": landmarks,
                    "elbow_angle": angle,
                }
                sock.sendto(json.dumps(data).encode(), (UDP_IP, UDP_PORT))

            # WSL2로부터 EMG 수치 수신
            try:
                data_recv, _ = sock.recvfrom(1024)
                msg_recv = json.loads(data_recv.decode())
                emg_val = msg_recv.get("bicep_emg", 0)
                emg_history.append(emg_val)
            except BlockingIOError:
                pass

            # 그래프 업데이트
            angle_history.append(angle)
            line1.set_data(range(len(angle_history)), list(angle_history))
            ax1.set_xlim(0, max(100, len(angle_history)))

            if len(emg_history) > 0:
                line2.set_data(range(len(emg_history)), list(emg_history))
                ax2.set_xlim(0, max(100, len(emg_history)))
                if max(emg_history) > ax2.get_ylim()[1]:
                    ax2.set_ylim(0, max(emg_history) * 1.2)

            fig.canvas.draw()
            fig.canvas.flush_events()

            cv2.imshow('EMG Monitor', frame)
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break

    except KeyboardInterrupt:
        print("\n모니터 중단")
    finally:
        extractor.release()
        sock.close()
        plt.close()


if __name__ == '__main__':
    main()
