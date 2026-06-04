"""
MediaPipe 기반 실시간 EMG 추론 스크립트

웹캠에서 영상을 받아 MediaPipe로 관절을 추출하고,
MIA 모델로 EMG를 실시간 예측합니다.

사용법:
    cd ~/projects
    conda activate mia
    pip install mediapipe opencv-python
    PYTHONPATH=. python musclesinaction/inference_scripts/realtime_mediapipe_inference.py \
        --resume pretrained-checkpoints/generalization_new_cond_clean_posetoemg/model_100.pth
"""

import numpy as np
import cv2
import torch
import argparse
import time
import os
from collections import deque

# ============================================================
# MediaPipe Import (버전 호환성 처리)
# ============================================================
mp_pose = None
mp_drawing = None
mp_drawing_styles = None

try:
    # 방법 1: 최신 버전 또는 일부 환경에서 필요한 명시적 import
    from mediapipe.python.solutions import pose as mp_pose_module
    from mediapipe.python.solutions import drawing_utils as mp_drawing_module
    try:
        from mediapipe.python.solutions import drawing_styles as mp_drawing_styles_module
        mp_drawing_styles = mp_drawing_styles_module
    except ImportError:
        mp_drawing_styles = None

    mp_pose = mp_pose_module
    mp_drawing = mp_drawing_module
    print("[MediaPipe] 명시적 import 성공 (mediapipe.python.solutions)")

except ImportError:
    try:
        # 방법 2: 기존 방식 (mp.solutions)
        import mediapipe as mp
        mp_pose = mp.solutions.pose
        mp_drawing = mp.solutions.drawing_utils
        try:
            mp_drawing_styles = mp.solutions.drawing_styles
        except AttributeError:
            mp_drawing_styles = None
        print("[MediaPipe] 기본 import 성공 (mp.solutions)")

    except (ImportError, AttributeError) as e:
        print("=" * 50)
        print("[ERROR] MediaPipe를 로드할 수 없습니다.")
        print(f"오류: {e}")
        print()
        print("해결 방법:")
        print("  1. pip uninstall mediapipe")
        print("  2. pip install mediapipe==0.10.9")
        print("  또는")
        print("  pip install mediapipe --upgrade")
        print("=" * 50)
        exit(1)

import sys
sys.path.insert(0, '.')

import musclesinaction.models.modelposetoemg as transmodelposetoemg
from musclesinaction.mediapipe_utils.joint_mapping import (
    convert_mediapipe_to_smpl,
    normalize_skeleton,
    get_elbow_angle,
)


class RealtimeEMGPredictor:
    """실시간 EMG 예측 클래스"""

    def __init__(self, model_path, device='cuda', window_size=30, condval=0.5):
        """
        Args:
            model_path: 학습된 모델 체크포인트 경로
            device: 'cuda' 또는 'cpu'
            window_size: 시퀀스 길이 (기본 30프레임 = 3초)
            condval: 피험자 조건값 (0.1 ~ 1.0)
        """
        self.device = torch.device(device if torch.cuda.is_available() else 'cpu')
        self.window_size = window_size
        self.condval = condval

        # 프레임 버퍼 (최근 30프레임 저장)
        self.frame_buffer = deque(maxlen=window_size)

        # MediaPipe Pose 초기화
        self.pose = mp_pose.Pose(
            static_image_mode=False,
            model_complexity=1,  # 0, 1, 2 중 선택 (높을수록 정확, 느림)
            smooth_landmarks=True,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5
        )

        # 모델 로드
        self.model = self._load_model(model_path)

        # 근육 이름
        self.muscle_names = [
            'R.Quad', 'L.Quad', 'R.Ham', 'L.Ham',
            'R.Glut', 'L.Glut', 'L.Bicep', 'R.Bicep'
        ]

        # EMG 출력 버퍼 (시각화용)
        self.emg_history = deque(maxlen=100)

        # 프레임 저장용 (WSL에서 imshow 실패 시)
        self.frame_save_dir = "realtime_frames"
        self.display_available = True

        print(f"모델 로드 완료: {model_path}")
        print(f"Device: {self.device}")
        print(f"Window size: {window_size} frames")

    def _load_model(self, model_path):
        """모델 로드"""
        model_args = {
            'threed': 'False',  # 2D 모드
            'num_tokens': 50,
            'dim_model': 128,
            'num_classes': 20,
            'num_heads': 16,
            'classif': False,
            'num_encoder_layers': 8,
            'num_decoder_layers': 3,
            'dropout_p': 0.1,
            'device': str(self.device),
            'embedding': True,
            'step': 30
        }

        model = transmodelposetoemg.TransformerEnc(**model_args)

        # 체크포인트 로드
        checkpoint = torch.load(model_path, map_location='cpu', weights_only=False)

        # 3D 모델 가중치를 2D로 변환 시도
        state_dict = checkpoint['my_model']

        # conv1 레이어 크기가 다른 경우 처리
        if 'conv1.weight' in state_dict:
            old_weight = state_dict['conv1.weight']
            if old_weight.shape[2] == 75:  # 3D 모델 (25*3=75)
                print("3D 모델 가중치를 2D로 변환 중...")
                # 3D→2D 변환: 75차원에서 50차원으로 (x,y만 사용)
                new_weight = torch.zeros(126, 1, 50, 9)
                # x, y 좌표에 해당하는 가중치만 추출 (z 제외)
                for joint in range(25):
                    # x 좌표
                    new_weight[:, :, joint*2, :] = old_weight[:, :, joint*3, :]
                    # y 좌표
                    new_weight[:, :, joint*2+1, :] = old_weight[:, :, joint*3+1, :]
                state_dict['conv1.weight'] = new_weight

        model.load_state_dict(state_dict, strict=False)
        model.to(self.device)
        model.eval()

        return model

    def process_frame(self, frame):
        """
        단일 프레임 처리

        Args:
            frame: BGR 이미지 (numpy array)

        Returns:
            landmarks: MediaPipe 관절 좌표 (또는 None)
            smpl_joints: SMPL 형식 관절 좌표 (25, 2)
        """
        # BGR → RGB
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        # MediaPipe 처리
        results = self.pose.process(rgb_frame)

        if results.pose_landmarks is None:
            return None, None

        # MediaPipe 랜드마크 추출
        landmarks = results.pose_landmarks

        # SMPL 형식으로 변환
        h, w = frame.shape[:2]
        smpl_joints = convert_mediapipe_to_smpl(landmarks, w, h)

        # 정규화
        smpl_joints = normalize_skeleton(smpl_joints)

        return landmarks, smpl_joints

    def predict_emg(self):
        """
        버퍼에 저장된 프레임들로 EMG 예측

        Returns:
            emg_prediction: (8, 30) EMG 예측값 또는 None
        """
        if len(self.frame_buffer) < self.window_size:
            return None

        # 버퍼를 numpy 배열로 변환
        sequence = np.array(list(self.frame_buffer))  # (30, 25, 2)

        # flatten: (30, 25, 2) → (30, 50)
        sequence = sequence.reshape(self.window_size, -1)

        # 텐서로 변환
        input_tensor = torch.tensor(sequence, dtype=torch.float32).unsqueeze(0)  # (1, 30, 50)
        cond_tensor = torch.tensor([[self.condval]], dtype=torch.float32)

        input_tensor = input_tensor.to(self.device)
        cond_tensor = cond_tensor.to(self.device)

        # 추론
        with torch.no_grad():
            emg_output = self.model(input_tensor, cond_tensor)

        # (1, 8, 30) → (8, 30)
        emg_prediction = emg_output.squeeze(0).cpu().numpy()

        return emg_prediction

    def draw_skeleton(self, frame, landmarks):
        """스켈레톤 시각화"""
        if landmarks is None:
            return frame

        # drawing_styles가 있으면 사용, 없으면 기본 스타일
        if mp_drawing_styles is not None:
            mp_drawing.draw_landmarks(
                frame,
                landmarks,
                mp_pose.POSE_CONNECTIONS,
                landmark_drawing_spec=mp_drawing_styles.get_default_pose_landmarks_style()
            )
        else:
            mp_drawing.draw_landmarks(
                frame,
                landmarks,
                mp_pose.POSE_CONNECTIONS,
                mp_drawing.DrawingSpec(color=(0, 255, 0), thickness=2, circle_radius=2),
                mp_drawing.DrawingSpec(color=(0, 0, 255), thickness=2)
            )

        return frame

    def draw_emg_bars(self, frame, emg_values):
        """EMG 막대 그래프 시각화"""
        if emg_values is None:
            return frame

        h, w = frame.shape[:2]
        bar_width = 30
        bar_height = 150
        start_x = w - 280
        start_y = 50

        # 배경
        cv2.rectangle(frame, (start_x - 10, start_y - 30),
                      (start_x + 260, start_y + bar_height + 40),
                      (40, 40, 40), -1)
        cv2.putText(frame, "EMG Prediction", (start_x, start_y - 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)

        # 현재 시점의 EMG (마지막 프레임)
        current_emg = emg_values[:, -1]

        # 정규화 (0~1)
        emg_normalized = np.clip(current_emg, 0, 100) / 100

        colors = [
            (255, 100, 100),  # R.Quad
            (100, 100, 255),  # L.Quad
            (255, 150, 100),  # R.Ham
            (100, 150, 255),  # L.Ham
            (255, 200, 100),  # R.Glut
            (100, 200, 255),  # L.Glut
            (100, 255, 150),  # L.Bicep
            (255, 255, 100),  # R.Bicep
        ]

        for i, (name, value, color) in enumerate(zip(self.muscle_names, emg_normalized, colors)):
            x = start_x + i * (bar_width + 2)
            bar_h = int(value * bar_height)

            # 막대
            cv2.rectangle(frame, (x, start_y + bar_height - bar_h),
                          (x + bar_width, start_y + bar_height), color, -1)
            # 테두리
            cv2.rectangle(frame, (x, start_y),
                          (x + bar_width, start_y + bar_height), (200, 200, 200), 1)
            # 라벨
            cv2.putText(frame, name[:4], (x, start_y + bar_height + 15),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.3, (255, 255, 255), 1)
            # 값
            cv2.putText(frame, f"{value*100:.0f}", (x, start_y + bar_height + 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.3, (255, 255, 255), 1)

        return frame

    def draw_info(self, frame, fps, elbow_angle=None):
        """정보 표시"""
        h, w = frame.shape[:2]

        # FPS
        cv2.putText(frame, f"FPS: {fps:.1f}", (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

        # 버퍼 상태
        buffer_status = len(self.frame_buffer) / self.window_size * 100
        cv2.putText(frame, f"Buffer: {buffer_status:.0f}%", (10, 60),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

        # 팔꿈치 각도 (덤벨컬용)
        if elbow_angle is not None:
            cv2.putText(frame, f"Elbow: {elbow_angle:.1f} deg", (10, 90),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 0), 2)

        # 안내 메시지
        if len(self.frame_buffer) < self.window_size:
            cv2.putText(frame, "Collecting frames...", (w//2 - 100, h - 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)

        return frame

    def _try_imshow(self, window_name, frame):
        """
        cv2.imshow 시도, 실패 시 프레임 저장

        WSL2 환경에서는 GUI가 없어서 imshow가 실패할 수 있음
        """
        if not self.display_available:
            return False

        try:
            cv2.imshow(window_name, frame)
            return True
        except cv2.error as e:
            if self.display_available:  # 첫 번째 실패 시에만 메시지 출력
                print()
                print("=" * 50)
                print("[WARNING] cv2.imshow 실패 - GUI 디스플레이를 사용할 수 없습니다.")
                print(f"오류: {e}")
                print()
                print("WSL2 환경에서는 다음 옵션을 고려하세요:")
                print("  1. X11 포워딩 설정 (export DISPLAY=:0)")
                print("  2. --save-frames 옵션으로 프레임 저장 모드 사용")
                print("  3. Windows에서 직접 실행")
                print()
                print(f"프레임을 '{self.frame_save_dir}/' 폴더에 저장합니다...")
                print("=" * 50)

                os.makedirs(self.frame_save_dir, exist_ok=True)
                self.display_available = False

            return False

    def _save_frame(self, frame, frame_count):
        """프레임을 파일로 저장"""
        if not os.path.exists(self.frame_save_dir):
            os.makedirs(self.frame_save_dir)

        filename = os.path.join(self.frame_save_dir, f"frame_{frame_count:06d}.jpg")
        cv2.imwrite(filename, frame)

        # 최근 100개만 유지 (디스크 공간 절약)
        if frame_count > 100:
            old_file = os.path.join(self.frame_save_dir, f"frame_{frame_count-100:06d}.jpg")
            if os.path.exists(old_file):
                os.remove(old_file)

    def run(self, camera_id=0, mirror=True, save_frames=False):
        """
        실시간 추론 실행

        Args:
            camera_id: 카메라 ID (기본 0)
            mirror: 좌우 반전 여부
            save_frames: 프레임을 파일로 저장할지 여부
        """
        cap = cv2.VideoCapture(camera_id)

        if not cap.isOpened():
            print(f"[ERROR] 카메라 {camera_id}를 열 수 없습니다.")
            print()
            print("WSL2 환경이라면:")
            print("  1. USB 카메라 패스스루 설정이 필요합니다")
            print("  2. 또는 Windows에서 직접 실행하세요")
            print()
            print("비디오 파일로 테스트하려면:")
            print("  --camera /path/to/video.mp4")
            return

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        cap.set(cv2.CAP_PROP_FPS, 30)

        print()
        print("=" * 50)
        print("실시간 추론 시작")
        print("=" * 50)
        print("  'q' 키: 종료")
        print("  's' 키: 스크린샷 저장")
        print("=" * 50)
        print()

        fps_counter = deque(maxlen=30)
        prev_time = time.time()
        frame_count = 0

        while True:
            ret, frame = cap.read()
            if not ret:
                print("[INFO] 비디오 종료 또는 프레임 읽기 실패")
                break

            frame_count += 1

            # 좌우 반전
            if mirror:
                frame = cv2.flip(frame, 1)

            # 프레임 처리
            landmarks, smpl_joints = self.process_frame(frame)

            # 버퍼에 추가
            if smpl_joints is not None:
                self.frame_buffer.append(smpl_joints)

            # EMG 예측
            emg_prediction = self.predict_emg()

            # 팔꿈치 각도 계산
            elbow_angle = None
            if smpl_joints is not None:
                try:
                    elbow_angle = get_elbow_angle(smpl_joints, side='right')
                except:
                    pass

            # FPS 계산
            current_time = time.time()
            fps_counter.append(1 / (current_time - prev_time + 1e-6))
            prev_time = current_time
            fps = np.mean(fps_counter)

            # 시각화
            frame = self.draw_skeleton(frame, landmarks)
            frame = self.draw_emg_bars(frame, emg_prediction)
            frame = self.draw_info(frame, fps, elbow_angle)

            # 화면 출력 시도
            display_ok = self._try_imshow('MIA Realtime EMG Prediction', frame)

            # 디스플레이 실패 시 또는 save_frames 옵션일 때 프레임 저장
            if save_frames or not display_ok:
                self._save_frame(frame, frame_count)

                # 콘솔에 진행 상황 출력 (10프레임마다)
                if frame_count % 10 == 0:
                    emg_str = ""
                    if emg_prediction is not None:
                        current_emg = emg_prediction[:, -1]
                        emg_str = " | EMG: " + ", ".join([f"{v:.1f}" for v in current_emg[:4]])
                    print(f"\r[Frame {frame_count}] FPS: {fps:.1f} | Buffer: {len(self.frame_buffer)}/{self.window_size}{emg_str}    ", end="")

            # 키 입력 처리
            key = cv2.waitKey(1) & 0xFF
            if key == ord('q'):
                print("\n[INFO] 'q' 키 입력 - 종료")
                break
            elif key == ord('s'):
                filename = f"screenshot_{time.strftime('%Y%m%d_%H%M%S')}.png"
                cv2.imwrite(filename, frame)
                print(f"\n[INFO] 스크린샷 저장: {filename}")

        print()
        cap.release()
        cv2.destroyAllWindows()
        self.pose.close()
        print("[INFO] 정리 완료")


def main():
    parser = argparse.ArgumentParser(description='MediaPipe 기반 실시간 EMG 추론')
    parser.add_argument('--resume', type=str, required=True,
                        help='학습된 모델 체크포인트 경로')
    parser.add_argument('--device', type=str, default='cuda',
                        help='cuda 또는 cpu')
    parser.add_argument('--camera', type=str, default='0',
                        help='카메라 ID (숫자) 또는 비디오 파일 경로')
    parser.add_argument('--condval', type=float, default=0.5,
                        help='피험자 조건값 (0.1 ~ 1.0)')
    parser.add_argument('--no-mirror', action='store_true',
                        help='좌우 반전 비활성화')
    parser.add_argument('--save-frames', action='store_true',
                        help='프레임을 파일로 저장 (GUI 없는 환경용)')

    args = parser.parse_args()

    # 카메라 ID 또는 비디오 파일 경로 처리
    try:
        camera_id = int(args.camera)
    except ValueError:
        camera_id = args.camera  # 파일 경로인 경우

    predictor = RealtimeEMGPredictor(
        model_path=args.resume,
        device=args.device,
        condval=args.condval
    )

    predictor.run(
        camera_id=camera_id,
        mirror=not args.no_mirror,
        save_frames=args.save_frames
    )


if __name__ == '__main__':
    main()
