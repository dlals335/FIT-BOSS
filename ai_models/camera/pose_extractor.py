"""
공용 카메라 모듈 - 웹캠 캡처 + MediaPipe 포즈 추출

다른 모델(근육활성도 측정, 자세 피드백 등)에서 공통으로 사용하는 카메라 모듈입니다.
카메라에서 프레임을 읽고, MediaPipe로 33개 관절 좌표를 추출합니다.
SMPL 25관절 변환은 MIA 쪽 joint_mapping.py에서 담당합니다.
"""

import cv2
import mediapipe as mp
import numpy as np


def calculate_angle(a, b, c):
    """세 점(a, b, c)으로 관절 각도를 계산합니다. b가 꼭짓점입니다."""
    a, b, c = np.array(a), np.array(b), np.array(c)
    ba = a - b
    bc = c - b
    cosine = np.dot(ba, bc) / (np.linalg.norm(ba) * np.linalg.norm(bc) + 1e-6)
    angle = np.arccos(np.clip(cosine, -1.0, 1.0))
    return np.degrees(angle)


class PoseExtractor:
    """웹캠에서 MediaPipe Pose를 추출하는 공용 클래스.

    Usage:
        extractor = PoseExtractor(camera_index=0)
        extractor.start()

        while True:
            result = extractor.get_frame()
            if result is None:
                break
            frame = result['frame']
            landmarks = result['landmarks']  # 33개 관절 [x, y, z] (None 가능)

        extractor.release()
    """

    def __init__(self, camera_index=0, model_complexity=1, min_detection_confidence=0.5):
        self.camera_index = camera_index
        self.model_complexity = model_complexity
        self.min_detection_confidence = min_detection_confidence
        self.cap = None
        self.pose = None

    def start(self):
        """카메라와 MediaPipe Pose를 초기화합니다."""
        mp_pose = mp.solutions.pose
        self.pose = mp_pose.Pose(
            static_image_mode=False,
            model_complexity=self.model_complexity,
            min_detection_confidence=self.min_detection_confidence,
        )
        self.cap = cv2.VideoCapture(self.camera_index)
        if not self.cap.isOpened():
            raise RuntimeError(f"카메라를 열 수 없습니다 (index={self.camera_index})")

    def is_opened(self):
        return self.cap is not None and self.cap.isOpened()

    def get_frame(self):
        """한 프레임을 읽고 MediaPipe 포즈를 추출합니다.

        Returns:
            dict 또는 None (카메라 읽기 실패 시):
                - 'frame': BGR 이미지 (numpy array)
                - 'landmarks': 33개 관절 [x, y, z] 리스트 (포즈 미감지 시 None)
                - 'pose_landmarks': MediaPipe 원본 pose_landmarks 객체 (None 가능)
        """
        if not self.is_opened():
            return None

        ret, frame = self.cap.read()
        if not ret:
            return None

        img_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self.pose.process(img_rgb)

        landmarks = None
        if results.pose_landmarks:
            landmarks = []
            for lmk in results.pose_landmarks.landmark:
                landmarks.append([lmk.x, lmk.y, lmk.z])

        return {
            'frame': frame,
            'landmarks': landmarks,
            'pose_landmarks': results.pose_landmarks,
        }

    def release(self):
        """카메라 및 리소스를 해제합니다."""
        if self.cap is not None:
            self.cap.release()
        cv2.destroyAllWindows()

    def __del__(self):
        self.release()


if __name__ == "__main__":
    mp_drawing = mp.solutions.drawing_utils
    mp_pose = mp.solutions.pose

    extractor = PoseExtractor()
    extractor.start()
    print("카메라 테스트 - MediaPipe 33관절 (종료: q)")

    while True:
        result = extractor.get_frame()
        if result is None:
            break

        frame = result['frame']
        if result['pose_landmarks']:
            mp_drawing.draw_landmarks(
                frame, result['pose_landmarks'], mp_pose.POSE_CONNECTIONS)

        cv2.imshow("Pose Test", frame)
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

    extractor.release()
