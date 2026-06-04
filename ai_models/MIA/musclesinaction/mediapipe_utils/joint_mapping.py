"""
SMPL/VIBE 관절과 MediaPipe 관절 간의 매핑 정의

SMPL 25개 관절 (MIA 모델에서 사용):
0: Pelvis, 1: L_Hip, 2: R_Hip, 3: Spine1, 4: L_Knee, 5: R_Knee,
6: Spine2, 7: L_Ankle, 8: R_Ankle, 9: Spine3, 10: L_Foot, 11: R_Foot,
12: Neck, 13: L_Collar, 14: R_Collar, 15: Head, 16: L_Shoulder,
17: R_Shoulder, 18: L_Elbow, 19: R_Elbow, 20: L_Wrist, 21: R_Wrist,
22: L_Hand, 23: R_Hand, 24: Nose

MediaPipe Pose 33개 관절:
0: nose, 1: left_eye_inner, 2: left_eye, 3: left_eye_outer,
4: right_eye_inner, 5: right_eye, 6: right_eye_outer,
7: left_ear, 8: right_ear, 9: mouth_left, 10: mouth_right,
11: left_shoulder, 12: right_shoulder, 13: left_elbow, 14: right_elbow,
15: left_wrist, 16: right_wrist, 17: left_pinky, 18: right_pinky,
19: left_index, 20: right_index, 21: left_thumb, 22: right_thumb,
23: left_hip, 24: right_hip, 25: left_knee, 26: right_knee,
27: left_ankle, 28: right_ankle, 29: left_heel, 30: right_heel,
31: left_foot_index, 32: right_foot_index
"""

import numpy as np

# MediaPipe 관절 인덱스
class MediaPipeJoints:
    NOSE = 0
    LEFT_EYE_INNER = 1
    LEFT_EYE = 2
    LEFT_EYE_OUTER = 3
    RIGHT_EYE_INNER = 4
    RIGHT_EYE = 5
    RIGHT_EYE_OUTER = 6
    LEFT_EAR = 7
    RIGHT_EAR = 8
    MOUTH_LEFT = 9
    MOUTH_RIGHT = 10
    LEFT_SHOULDER = 11
    RIGHT_SHOULDER = 12
    LEFT_ELBOW = 13
    RIGHT_ELBOW = 14
    LEFT_WRIST = 15
    RIGHT_WRIST = 16
    LEFT_PINKY = 17
    RIGHT_PINKY = 18
    LEFT_INDEX = 19
    RIGHT_INDEX = 20
    LEFT_THUMB = 21
    RIGHT_THUMB = 22
    LEFT_HIP = 23
    RIGHT_HIP = 24
    LEFT_KNEE = 25
    RIGHT_KNEE = 26
    LEFT_ANKLE = 27
    RIGHT_ANKLE = 28
    LEFT_HEEL = 29
    RIGHT_HEEL = 30
    LEFT_FOOT_INDEX = 31
    RIGHT_FOOT_INDEX = 32


# SMPL 관절 인덱스 (MIA에서 사용하는 25개)
class SMPLJoints:
    PELVIS = 0
    L_HIP = 1
    R_HIP = 2
    SPINE1 = 3
    L_KNEE = 4
    R_KNEE = 5
    SPINE2 = 6
    L_ANKLE = 7
    R_ANKLE = 8
    SPINE3 = 9
    L_FOOT = 10
    R_FOOT = 11
    NECK = 12
    L_COLLAR = 13
    R_COLLAR = 14
    HEAD = 15
    L_SHOULDER = 16
    R_SHOULDER = 17
    L_ELBOW = 18
    R_ELBOW = 19
    L_WRIST = 20
    R_WRIST = 21
    L_HAND = 22
    R_HAND = 23
    NOSE = 24


# MediaPipe → SMPL 매핑 (직접 매핑 가능한 관절)
# key: SMPL index, value: MediaPipe index 또는 보간 정보
MEDIAPIPE_TO_SMPL_MAPPING = {
    # 하체
    SMPLJoints.L_HIP: MediaPipeJoints.LEFT_HIP,
    SMPLJoints.R_HIP: MediaPipeJoints.RIGHT_HIP,
    SMPLJoints.L_KNEE: MediaPipeJoints.LEFT_KNEE,
    SMPLJoints.R_KNEE: MediaPipeJoints.RIGHT_KNEE,
    SMPLJoints.L_ANKLE: MediaPipeJoints.LEFT_ANKLE,
    SMPLJoints.R_ANKLE: MediaPipeJoints.RIGHT_ANKLE,
    SMPLJoints.L_FOOT: MediaPipeJoints.LEFT_FOOT_INDEX,
    SMPLJoints.R_FOOT: MediaPipeJoints.RIGHT_FOOT_INDEX,

    # 상체
    SMPLJoints.L_SHOULDER: MediaPipeJoints.LEFT_SHOULDER,
    SMPLJoints.R_SHOULDER: MediaPipeJoints.RIGHT_SHOULDER,
    SMPLJoints.L_ELBOW: MediaPipeJoints.LEFT_ELBOW,
    SMPLJoints.R_ELBOW: MediaPipeJoints.RIGHT_ELBOW,
    SMPLJoints.L_WRIST: MediaPipeJoints.LEFT_WRIST,
    SMPLJoints.R_WRIST: MediaPipeJoints.RIGHT_WRIST,
    SMPLJoints.L_HAND: MediaPipeJoints.LEFT_INDEX,  # 검지를 손으로 대체
    SMPLJoints.R_HAND: MediaPipeJoints.RIGHT_INDEX,

    # 머리
    SMPLJoints.NOSE: MediaPipeJoints.NOSE,
}

# 보간이 필요한 관절 (두 관절의 중간점)
INTERPOLATED_JOINTS = {
    # Pelvis: 양쪽 엉덩이의 중간
    SMPLJoints.PELVIS: (MediaPipeJoints.LEFT_HIP, MediaPipeJoints.RIGHT_HIP),
    # Neck: 양쪽 어깨의 중간 위
    SMPLJoints.NECK: (MediaPipeJoints.LEFT_SHOULDER, MediaPipeJoints.RIGHT_SHOULDER),
    # Collar: 어깨와 목 사이
    SMPLJoints.L_COLLAR: (MediaPipeJoints.LEFT_SHOULDER, MediaPipeJoints.LEFT_SHOULDER),  # 어깨 위치 사용
    SMPLJoints.R_COLLAR: (MediaPipeJoints.RIGHT_SHOULDER, MediaPipeJoints.RIGHT_SHOULDER),
    # Head: 코와 귀 사이 (대략적)
    SMPLJoints.HEAD: (MediaPipeJoints.NOSE, MediaPipeJoints.NOSE),  # 코 위치 사용
}

# Spine 관절은 pelvis와 neck 사이를 보간
SPINE_JOINTS = [SMPLJoints.SPINE1, SMPLJoints.SPINE2, SMPLJoints.SPINE3]


def convert_mediapipe_to_smpl(mp_landmarks, image_width=None, image_height=None):
    """
    MediaPipe 관절 좌표를 SMPL 25관절 형식으로 변환

    Args:
        mp_landmarks: MediaPipe pose landmarks (33개 관절)
                     - landmark.x, landmark.y (0~1 정규화)
                     - 또는 numpy array (33, 2) 또는 (33, 3)
        image_width: 이미지 너비 (픽셀 좌표로 변환 시)
        image_height: 이미지 높이

    Returns:
        numpy array (25, 2) 또는 (25, 3): SMPL 형식의 관절 좌표
    """
    # MediaPipe landmarks를 numpy array로 변환
    if hasattr(mp_landmarks, 'landmark'):
        # MediaPipe의 NormalizedLandmarkList인 경우
        landmarks = mp_landmarks.landmark
        coords = np.array([[lm.x, lm.y] for lm in landmarks])
    else:
        # 이미 numpy array인 경우
        coords = np.array(mp_landmarks)

    # 2D만 사용 (z좌표는 depth 추정치로 정확도 낮음)
    if coords.shape[1] > 2:
        coords = coords[:, :2]

    # 픽셀 좌표로 변환 (선택적)
    if image_width and image_height:
        coords[:, 0] *= image_width
        coords[:, 1] *= image_height

    # SMPL 25관절 배열 초기화
    smpl_joints = np.zeros((25, 2), dtype=np.float32)

    # 1. 직접 매핑 가능한 관절
    for smpl_idx, mp_idx in MEDIAPIPE_TO_SMPL_MAPPING.items():
        smpl_joints[smpl_idx] = coords[mp_idx]

    # 2. 보간이 필요한 관절
    for smpl_idx, (mp_idx1, mp_idx2) in INTERPOLATED_JOINTS.items():
        smpl_joints[smpl_idx] = (coords[mp_idx1] + coords[mp_idx2]) / 2

    # 3. Spine 관절 (pelvis와 neck 사이를 균등 분할)
    pelvis = smpl_joints[SMPLJoints.PELVIS]
    neck = smpl_joints[SMPLJoints.NECK]

    # SPINE1: pelvis에서 1/4 지점
    smpl_joints[SMPLJoints.SPINE1] = pelvis + (neck - pelvis) * 0.25
    # SPINE2: pelvis에서 2/4 지점
    smpl_joints[SMPLJoints.SPINE2] = pelvis + (neck - pelvis) * 0.5
    # SPINE3: pelvis에서 3/4 지점
    smpl_joints[SMPLJoints.SPINE3] = pelvis + (neck - pelvis) * 0.75

    return smpl_joints


def convert_mediapipe_sequence_to_smpl(mp_sequence, image_width=None, image_height=None):
    """
    여러 프레임의 MediaPipe 좌표를 SMPL 형식으로 변환

    Args:
        mp_sequence: list of MediaPipe landmarks 또는 numpy array (frames, 33, 2/3)

    Returns:
        numpy array (frames, 25, 2): SMPL 형식의 시퀀스
    """
    frames = []
    for frame_landmarks in mp_sequence:
        smpl_frame = convert_mediapipe_to_smpl(frame_landmarks, image_width, image_height)
        frames.append(smpl_frame)

    return np.array(frames)


def normalize_skeleton(skeleton, center_joint=0):
    """
    스켈레톤 좌표 정규화 (중심 이동 + 스케일 정규화)

    Args:
        skeleton: numpy array (frames, 25, 2) 또는 (25, 2)
        center_joint: 중심으로 사용할 관절 인덱스 (0=pelvis)

    Returns:
        정규화된 스켈레톤
    """
    skeleton = skeleton.copy()

    if skeleton.ndim == 2:
        # 단일 프레임
        center = skeleton[center_joint]
        skeleton = skeleton - center

        # 스케일 정규화 (최대 거리를 1로)
        max_dist = np.max(np.linalg.norm(skeleton, axis=1))
        if max_dist > 0:
            skeleton = skeleton / max_dist
    else:
        # 시퀀스
        for i in range(len(skeleton)):
            center = skeleton[i, center_joint]
            skeleton[i] = skeleton[i] - center

            max_dist = np.max(np.linalg.norm(skeleton[i], axis=1))
            if max_dist > 0:
                skeleton[i] = skeleton[i] / max_dist

    return skeleton


def calculate_angle(p1, p2, p3):
    """
    세 점으로 각도 계산 (p2가 꼭지점)

    Args:
        p1, p2, p3: 각각 (x, y) 좌표

    Returns:
        각도 (degrees)
    """
    v1 = np.array(p1) - np.array(p2)
    v2 = np.array(p3) - np.array(p2)

    cos_angle = np.dot(v1, v2) / (np.linalg.norm(v1) * np.linalg.norm(v2) + 1e-8)
    angle = np.arccos(np.clip(cos_angle, -1, 1))

    return np.degrees(angle)


def get_elbow_angle(skeleton, side='right'):
    """
    팔꿈치 각도 계산 (덤벨컬 동기화용)

    Args:
        skeleton: (25, 2) SMPL 형식 관절 좌표
        side: 'left' 또는 'right'

    Returns:
        팔꿈치 각도 (degrees)
    """
    if side == 'left':
        shoulder = skeleton[SMPLJoints.L_SHOULDER]
        elbow = skeleton[SMPLJoints.L_ELBOW]
        wrist = skeleton[SMPLJoints.L_WRIST]
    else:
        shoulder = skeleton[SMPLJoints.R_SHOULDER]
        elbow = skeleton[SMPLJoints.R_ELBOW]
        wrist = skeleton[SMPLJoints.R_WRIST]

    return calculate_angle(shoulder, elbow, wrist)
