"""
하체 EMG 데이터 추출 (49차원 모션+스쿼트 특화 피처)

피처 구성 (총 49차원):
- Base (29): 관절각도(6) + 뼈단위벡터(21) + 보조(2)
- Squat (7): 깊이(1) + 토르소(1) + 무릎추적(2) + 스탠스(2) + 비율(1)
- Motion (13): 속도(6) + 가속도(6) + 크기(1)

실행: python extract_lower_motion.py
"""
import os
import json
import numpy as np
from glob import glob
from tqdm import tqdm

DATA_DIR = os.path.dirname(os.path.abspath(__file__))
MIA_ROOT = os.path.join(DATA_DIR, '..', 'MIADatasetOfficial')

SEQ_LEN = 30
STRIDE = 15

# OpenPose Body25 인덱스 (49관절 데이터의 처음 24개)
# 49관절 = OpenPose 24 + SMPL 25 (SMPL 부분은 매핑이 깨져있음)
OPENPOSE_JOINT_INDICES = {
    'Pelvis': 8,   # MidHip
    'L_Hip': 12, 'R_Hip': 9,
    'L_Knee': 13, 'R_Knee': 10,
    'L_Ankle': 14, 'R_Ankle': 11,
    'L_Foot': 19, 'R_Foot': 22,  # LBigToe, RBigToe
    'L_Shoulder': 5, 'R_Shoulder': 2,
}

# SMPL 25관절 인덱스 (25관절 데이터용)
SMPL_JOINT_INDICES = {
    'Pelvis': 0,
    'L_Hip': 1, 'R_Hip': 2,
    'L_Knee': 4, 'R_Knee': 5,
    'L_Ankle': 7, 'R_Ankle': 8,
    'L_Foot': 10, 'R_Foot': 11,
    'L_Shoulder': 16, 'R_Shoulder': 17,
}

# 하체 EMG 인덱스 (MIA 공식 순서 기준)
# 8채널: [0:R_Quad, 1:L_Quad, 2:R_Ham, 3:L_Ham, 4:R_Glutt, 5:L_Glutt, 6:L_Bicep, 7:R_Bicep]
# 출력 순서: [L_Quad, R_Quad, L_Ham, R_Ham, L_Glutt, R_Glutt]
LOWER_EMG_INDICES_8CH = [1, 0, 3, 2, 5, 4]  # L_Quad, R_Quad, L_Ham, R_Ham, L_Glutt, R_Glutt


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


def extract_frame_features(joints3d, joint_idx):
    """
    단일 프레임에서 36차원 피처 추출 (base 29 + squat 7)

    joints3d: (25, 3) 또는 (49, 3)
    joint_idx: 관절 인덱스 딕셔너리
    """
    # 하체 관절 추출
    pelvis = joints3d[joint_idx['Pelvis']]
    l_hip = joints3d[joint_idx['L_Hip']]
    r_hip = joints3d[joint_idx['R_Hip']]
    l_knee = joints3d[joint_idx['L_Knee']]
    r_knee = joints3d[joint_idx['R_Knee']]
    l_ankle = joints3d[joint_idx['L_Ankle']]
    r_ankle = joints3d[joint_idx['R_Ankle']]
    l_foot = joints3d[joint_idx['L_Foot']]
    r_foot = joints3d[joint_idx['R_Foot']]

    # 상체 관절 (토르소용)
    l_shoulder = joints3d[joint_idx['L_Shoulder']]
    r_shoulder = joints3d[joint_idx['R_Shoulder']]

    features = []

    # ========== 1. 관절 각도 (6차원) ==========
    hip_center = (l_hip + r_hip) / 2
    # Hip angles
    features.append(compute_angle(hip_center, l_hip, l_knee))
    features.append(compute_angle(hip_center, r_hip, r_knee))
    # Knee angles
    features.append(compute_angle(l_hip, l_knee, l_ankle))
    features.append(compute_angle(r_hip, r_knee, r_ankle))
    # Ankle angles
    features.append(compute_angle(l_knee, l_ankle, l_foot))
    features.append(compute_angle(r_knee, r_ankle, r_foot))

    # ========== 2. 뼈 단위벡터 (21차원) ==========
    bones = [
        (l_hip, l_knee), (r_hip, r_knee),      # 대퇴골
        (l_knee, l_ankle), (r_knee, r_ankle),  # 정강이
        (l_ankle, l_foot), (r_ankle, r_foot),  # 발
        (l_hip, r_hip),                         # 골반 축
    ]
    for p1, p2 in bones:
        uv = compute_unit_vector(p1, p2)
        features.extend(uv.tolist())

    # ========== 3. 보조 피처 (2차원) ==========
    features.append(l_hip[1] - r_hip[1])    # 골반 기울기
    features.append(l_knee[1] - r_knee[1])  # 무릎 높이 차이

    # ========== 4. 스쿼트 특화 피처 (7차원) ==========

    # 4-1. 스쿼트 깊이: hip_y / ankle_y (정규화된 깊이)
    ankle_y_avg = (l_ankle[1] + r_ankle[1]) / 2
    hip_y_avg = (l_hip[1] + r_hip[1]) / 2
    if abs(ankle_y_avg) > 1e-8:
        squat_depth = hip_y_avg / ankle_y_avg
    else:
        squat_depth = 1.0
    features.append(squat_depth)

    # 4-2. 토르소 기울기: 어깨중심-골반중심 vs 수직 (cos)
    shoulder_center = (l_shoulder + r_shoulder) / 2
    torso_vec = shoulder_center - hip_center
    vertical = np.array([0, 1, 0])  # y-up
    torso_norm = np.linalg.norm(torso_vec)
    if torso_norm > 1e-8:
        torso_lean = np.dot(torso_vec, vertical) / torso_norm
    else:
        torso_lean = 1.0
    features.append(torso_lean)

    # 4-3. 무릎 추적 L/R: knee_x - ankle_x (무릎이 발끝 넘어가는 정도)
    features.append(l_knee[0] - l_ankle[0])  # L
    features.append(r_knee[0] - r_ankle[0])  # R

    # 4-4. 스탠스 너비: 양 발목 x 거리
    stance_width = abs(l_ankle[0] - r_ankle[0])
    features.append(stance_width)

    # 4-5. 무릎 너비: 양 무릎 x 거리
    knee_width = abs(l_knee[0] - r_knee[0])
    features.append(knee_width)

    # 4-6. Hip-Knee 비율: (hip_y - knee_y) / (knee_y - ankle_y)
    knee_y_avg = (l_knee[1] + r_knee[1]) / 2
    numerator = hip_y_avg - knee_y_avg
    denominator = knee_y_avg - ankle_y_avg
    if abs(denominator) > 1e-8:
        hip_knee_ratio = numerator / denominator
    else:
        hip_knee_ratio = 0.0
    features.append(hip_knee_ratio)

    return np.array(features, dtype=np.float32)


def extract_angles_only(joints3d, joint_idx):
    """6개 관절 각도만 추출 (모션 피처 계산용)"""
    l_hip = joints3d[joint_idx['L_Hip']]
    r_hip = joints3d[joint_idx['R_Hip']]
    l_knee = joints3d[joint_idx['L_Knee']]
    r_knee = joints3d[joint_idx['R_Knee']]
    l_ankle = joints3d[joint_idx['L_Ankle']]
    r_ankle = joints3d[joint_idx['R_Ankle']]
    l_foot = joints3d[joint_idx['L_Foot']]
    r_foot = joints3d[joint_idx['R_Foot']]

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


def compute_motion_features(angles_seq):
    """
    시퀀스에서 모션 피처 계산
    angles_seq: (T, 6)
    Returns: velocity (T, 6), acceleration (T, 6), magnitude (T, 1)
    """
    T = angles_seq.shape[0]

    # 속도: 현재 - 이전
    velocity = np.zeros_like(angles_seq)
    velocity[1:] = angles_seq[1:] - angles_seq[:-1]

    # 가속도: 속도 변화량
    acceleration = np.zeros_like(velocity)
    acceleration[1:] = velocity[1:] - velocity[:-1]

    # 모션 크기: 속도 절댓값 합
    magnitude = np.abs(velocity).sum(axis=-1, keepdims=True)

    return velocity, acceleration, magnitude


def process_sequence(joints3d_seq, emg_seq, joint_idx):
    """
    하나의 시퀀스에서 피처와 레이블 추출
    joints3d_seq: (T, 25, 3) 또는 (T, 49, 3)
    emg_seq: (T, 8)
    joint_idx: 관절 인덱스 딕셔너리 (OpenPose 또는 SMPL)
    """
    T = len(joints3d_seq)

    # 1. 각 프레임에서 base+squat 피처 추출 (36차원)
    base_squat_features = []
    angles_seq = []

    for t in range(T):
        feat = extract_frame_features(joints3d_seq[t], joint_idx)
        base_squat_features.append(feat)

        angles = extract_angles_only(joints3d_seq[t], joint_idx)
        angles_seq.append(angles)

    base_squat_features = np.array(base_squat_features)  # (T, 36)
    angles_seq = np.array(angles_seq)  # (T, 6)

    # 2. 모션 피처 계산 (13차원)
    velocity, acceleration, magnitude = compute_motion_features(angles_seq)

    # 3. 전체 피처 결합 (49차원)
    full_features = np.concatenate([
        base_squat_features,  # 36
        velocity,             # 6
        acceleration,         # 6
        magnitude,            # 1
    ], axis=-1)

    # 4. 하체 EMG 추출 (6채널)
    # MIA 데이터셋은 8채널: [R_Quad, L_Quad, R_Ham, L_Ham, R_Glutt, L_Glutt, L_Bicep, R_Bicep]
    emg_lower = emg_seq[:, LOWER_EMG_INDICES_8CH]

    return full_features, emg_lower


def create_sequences(features, emg, seq_len, stride):
    """슬라이딩 윈도우로 시퀀스 생성"""
    X, y = [], []
    T = len(features)

    for start in range(0, T - seq_len + 1, stride):
        end = start + seq_len
        X.append(features[start:end])
        y.append(emg[start:end])

    return X, y


def main():
    print("=" * 60)
    print("하체 EMG 데이터 추출 (49차원 모션+스쿼트 피처)")
    print("=" * 60)

    X_train, y_train = [], []
    X_val, y_val = [], []

    stats = {
        'train_sequences': 0,
        'val_sequences': 0,
        'train_frames': 0,
        'val_frames': 0,
    }

    for split in ['train', 'val']:
        print(f"\n[{split.upper()}] 처리 중...")
        split_dir = os.path.join(MIA_ROOT, split)

        if not os.path.exists(split_dir):
            print(f"  경로 없음: {split_dir}")
            continue

        # Squat 폴더만 처리
        pattern = os.path.join(split_dir, '*', 'Squat', '*', 'joints3d.npy')
        seq_paths = glob(pattern)
        print(f"  발견된 시퀀스: {len(seq_paths)}개")

        for seq_path in tqdm(seq_paths, desc=f"  {split}"):
            seq_dir = os.path.dirname(seq_path)

            # 데이터 로드
            joints3d = np.load(seq_path)
            emg_path = os.path.join(seq_dir, 'emgvalues.npy')

            if not os.path.exists(emg_path):
                continue

            emg = np.load(emg_path)

            # 길이 맞추기
            min_len = min(len(joints3d), len(emg))
            if min_len < SEQ_LEN:
                continue

            joints3d = joints3d[:min_len]
            emg = emg[:min_len]

            # 관절 인덱스 결정 (25 또는 49)
            n_joints = joints3d.shape[1]
            if n_joints == 49:
                # 49관절: OpenPose 24 + SMPL 25 (OpenPose 사용)
                joint_idx = OPENPOSE_JOINT_INDICES
            else:
                # 25관절: 순수 SMPL
                joint_idx = SMPL_JOINT_INDICES

            # 피처 추출
            features, emg_lower = process_sequence(joints3d, emg, joint_idx)

            # 시퀀스 생성
            X_seqs, y_seqs = create_sequences(features, emg_lower, SEQ_LEN, STRIDE)

            if split == 'train':
                X_train.extend(X_seqs)
                y_train.extend(y_seqs)
                stats['train_frames'] += min_len
            else:
                X_val.extend(X_seqs)
                y_val.extend(y_seqs)
                stats['val_frames'] += min_len

    # numpy 배열로 변환
    X_train = np.array(X_train, dtype=np.float32)
    y_train = np.array(y_train, dtype=np.float32)
    X_val = np.array(X_val, dtype=np.float32)
    y_val = np.array(y_val, dtype=np.float32)

    stats['train_sequences'] = len(X_train)
    stats['val_sequences'] = len(X_val)

    # ========== EMG 정규화 (0~1) ==========
    print("\nEMG 정규화 중...")
    print(f"  정규화 전 Train 범위: [{y_train.min():.4f}, {y_train.max():.4f}]")
    print(f"  정규화 전 Val 범위: [{y_val.min():.4f}, {y_val.max():.4f}]")

    # 채널별 최대값 계산 (Train 기준)
    emg_max_per_channel = y_train.max(axis=(0, 1))  # (6,)
    emg_max_per_channel = np.maximum(emg_max_per_channel, 1e-8)  # 0 방지

    print(f"  채널별 최대값: {emg_max_per_channel}")

    # 정규화 적용
    y_train = y_train / emg_max_per_channel
    y_val = y_val / emg_max_per_channel

    # 클리핑 (Val이 Train 범위를 초과할 수 있음)
    y_train = np.clip(y_train, 0, 1)
    y_val = np.clip(y_val, 0, 1)

    print(f"  정규화 후 Train 범위: [{y_train.min():.4f}, {y_train.max():.4f}]")
    print(f"  정규화 후 Val 범위: [{y_val.min():.4f}, {y_val.max():.4f}]")

    print("\n" + "=" * 60)
    print("【결과】")
    print("=" * 60)
    print(f"Train: {X_train.shape} -> {y_train.shape}")
    print(f"Val:   {X_val.shape} -> {y_val.shape}")
    print(f"피처 차원: {X_train.shape[-1]}")
    print(f"  - Base+Squat: 36 (angles 6 + bones 21 + aux 2 + squat 7)")
    print(f"  - Motion: 13 (velocity 6 + accel 6 + mag 1)")

    # EMG 통계
    print(f"\nEMG 통계 (정규화 후):")
    print(f"  Train 범위: [{y_train.min():.4f}, {y_train.max():.4f}]")
    print(f"  Train 평균: {y_train.mean():.4f}")
    print(f"  Val 범위: [{y_val.min():.4f}, {y_val.max():.4f}]")

    # 저장
    np.save(os.path.join(DATA_DIR, 'X_train_motion.npy'), X_train)
    np.save(os.path.join(DATA_DIR, 'y_train_motion.npy'), y_train)
    np.save(os.path.join(DATA_DIR, 'X_val_motion.npy'), X_val)
    np.save(os.path.join(DATA_DIR, 'y_val_motion.npy'), y_val)

    # 스케일 파라미터 저장
    scale_params = {
        'feature_dim': int(X_train.shape[-1]),
        'seq_len': SEQ_LEN,
        'feature_means': X_train.mean(axis=(0, 1)).tolist(),
        'feature_stds': X_train.std(axis=(0, 1)).tolist(),
        'emg_max_per_channel': emg_max_per_channel.tolist(),
        'emg_normalized': True,
        'stats': stats,
    }

    with open(os.path.join(DATA_DIR, 'scale_params_motion.json'), 'w') as f:
        json.dump(scale_params, f, indent=2)

    print(f"\n저장 완료:")
    print(f"  X_train_motion.npy, y_train_motion.npy")
    print(f"  X_val_motion.npy, y_val_motion.npy")
    print(f"  scale_params_motion.json")


if __name__ == '__main__':
    main()
