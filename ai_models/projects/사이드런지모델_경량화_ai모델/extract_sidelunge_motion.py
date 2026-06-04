"""
사이드런지 EMG 데이터 추출 (49차원 모션+사이드런지 특화 피처)
+ 좌우반전 데이터 증강 (원본 + 반전 = 2배)

피처 구성 (총 49차원):
- Base (29): 관절각도(6) + 뼈단위벡터(21) + 보조(2)
- SideLunge (7): 측면이동(1) + 무릎비대칭(1) + 뻗은다리직진성(1) + 골반기울기(1) + 스탠스폭(1) + 상체측면기울기(1) + 체중측지표(1)
- Motion (13): 속도(6) + 가속도(6) + 크기(1)

실행: python extract_sidelunge_motion.py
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
# MIA 8채널: [0:R_Quad, 1:L_Quad, 2:R_Ham, 3:L_Ham, 4:R_Glutt, 5:L_Glutt, 6:L_Bicep, 7:R_Bicep]
# ★ MIA의 L/R 레이블이 해부학적 반대로 되어있음 (분석 결과)
#   - MIA의 "R_Quad" = 실제 해부학적 L_Quad
#   - MIA의 "L_Quad" = 실제 해부학적 R_Quad
# 출력 순서: [해부학L_Quad, 해부학R_Quad, 해부학L_Ham, 해부학R_Ham, 해부학L_Glutt, 해부학R_Glutt]
LOWER_EMG_INDICES_8CH = [0, 1, 2, 3, 4, 5]

# 좌우반전용 L/R 스왑 인덱스
# OpenPose Body25 (49관절 데이터의 앞 25개)
OPENPOSE_LR_SWAP_PAIRS = [
    (12, 9),   # L_Hip <-> R_Hip
    (13, 10),  # L_Knee <-> R_Knee
    (14, 11),  # L_Ankle <-> R_Ankle
    (19, 22),  # L_BigToe <-> R_BigToe
    (20, 23),  # L_SmallToe <-> R_SmallToe
    (21, 24),  # L_Heel <-> R_Heel
    (5, 2),    # L_Shoulder <-> R_Shoulder
    (6, 3),    # L_Elbow <-> R_Elbow
    (7, 4),    # L_Wrist <-> R_Wrist
    (16, 15),  # L_Eye <-> R_Eye
    (18, 17),  # L_Ear <-> R_Ear
]

# SMPL 25관절 (혹시 25관절 데이터 사용 시)
SMPL_LR_SWAP_PAIRS = [
    (1, 2),    # L_Hip <-> R_Hip
    (4, 5),    # L_Knee <-> R_Knee
    (7, 8),    # L_Ankle <-> R_Ankle
    (10, 11),  # L_Foot <-> R_Foot
    (16, 17),  # L_Shoulder <-> R_Shoulder
]


def flip_joints3d_lr(joints3d):
    """
    joints3d 좌우반전: X좌표 반전 + L/R 관절 스왑
    joints3d: (T, N_joints, 3)

    MIA 데이터셋은 49관절 (OpenPose Body25 + 손) 형식 사용
    """
    flipped = joints3d.copy()
    n_joints = joints3d.shape[1]

    # 1. X좌표 반전 (부호 반전)
    flipped[:, :, 0] = -flipped[:, :, 0]

    # 2. L/R 관절 스왑 (관절 수에 따라 인덱스 선택)
    if n_joints >= 49:
        # OpenPose Body25 형식 (MIA 데이터셋)
        swap_pairs = OPENPOSE_LR_SWAP_PAIRS
    else:
        # SMPL 25관절 형식
        swap_pairs = SMPL_LR_SWAP_PAIRS

    for l_idx, r_idx in swap_pairs:
        if l_idx < n_joints and r_idx < n_joints:
            temp = flipped[:, l_idx, :].copy()
            flipped[:, l_idx, :] = flipped[:, r_idx, :]
            flipped[:, r_idx, :] = temp

    return flipped


def flip_emg_lr(emg):
    """
    EMG 좌우반전: L/R 채널 스왑
    emg: (T, 8) - MIA 원본 순서
    원본: [R_Quad, L_Quad, R_Ham, L_Ham, R_Glutt, L_Glutt, L_Bicep, R_Bicep]
    반전: [L_Quad, R_Quad, L_Ham, R_Ham, L_Glutt, R_Glutt, R_Bicep, L_Bicep]
    """
    flipped = emg.copy()
    # (0,1), (2,3), (4,5), (6,7) 스왑
    for i in range(0, 8, 2):
        flipped[:, i], flipped[:, i+1] = emg[:, i+1].copy(), emg[:, i].copy()
    return flipped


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
    단일 프레임에서 36차원 피처 추출 (base 29 + sidelunge 7)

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
    l_knee_angle = compute_angle(l_hip, l_knee, l_ankle)
    r_knee_angle = compute_angle(r_hip, r_knee, r_ankle)
    features.append(l_knee_angle)
    features.append(r_knee_angle)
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
    features.append(l_hip[1] - r_hip[1])    # 골반 기울기 (Y)
    features.append(l_knee[1] - r_knee[1])  # 무릎 높이 차이

    # ========== 4. 사이드런지 특화 피처 (7차원) ==========
    # 사이드런지: 한쪽 다리는 굽히고, 반대쪽은 펴서 측면으로 이동

    # 4-1. 측면 이동량 (Lateral Hip Shift)
    # 골반 중심의 X좌표 - 발 중심의 X좌표 (좌우 체중 이동 지표)
    feet_center_x = (l_ankle[0] + r_ankle[0]) / 2
    hip_center_x = hip_center[0]
    lateral_shift = hip_center_x - feet_center_x
    features.append(lateral_shift)

    # 4-2. 무릎 굽힘 비대칭 (Knee Bend Asymmetry)
    # L_knee_angle - R_knee_angle (양수: 왼쪽이 더 펴짐/오른쪽이 더 굽힘)
    knee_asymmetry = l_knee_angle - r_knee_angle
    features.append(knee_asymmetry)

    # 4-3. 뻗은 다리 직진성 (Extended Leg Straightness)
    # 더 펴진 다리의 각도 (1에 가까울수록 다리가 펴짐)
    extended_leg_angle = max(l_knee_angle, r_knee_angle)
    features.append(extended_leg_angle)

    # 4-4. 골반 측면 기울기 (Hip Lateral Tilt)
    # L_hip_y - R_hip_y (양수: 왼쪽 골반이 높음)
    hip_lateral_tilt = l_hip[1] - r_hip[1]
    features.append(hip_lateral_tilt)

    # 4-5. 측면 스탠스 폭 (Lateral Stance Width) - 비율로 정규화
    # 양 발목 사이의 X축 거리를 골반 폭으로 나눔
    ankle_x_dist = abs(l_ankle[0] - r_ankle[0])
    hip_width = abs(l_hip[0] - r_hip[0])
    if hip_width > 1e-8:
        stance_width_ratio = ankle_x_dist / hip_width
    else:
        stance_width_ratio = 1.0
    features.append(stance_width_ratio)

    # 4-6. 상체 측면 기울기 (Trunk Lateral Lean)
    # 어깨 중심 X - 골반 중심 X (양수: 상체가 오른쪽으로 기울어짐)
    shoulder_center = (l_shoulder + r_shoulder) / 2
    trunk_lateral_lean = shoulder_center[0] - hip_center[0]
    features.append(trunk_lateral_lean)

    # 4-7. 체중 이동 방향 지표 (Weight Side Indicator)
    # 측면이동과 무릎비대칭을 결합한 복합 지표
    # 굽힌 쪽으로 체중이 실림
    bent_knee_side = np.sign(knee_asymmetry)  # 양수: 오른쪽이 굽힘, 음수: 왼쪽이 굽힘
    weight_indicator = lateral_shift * bent_knee_side
    features.append(weight_indicator)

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
    joint_idx: 관절 인덱스 딕셔너리
    """
    T = len(joints3d_seq)

    # 1. 각 프레임에서 base+sidelunge 피처 추출 (36차원)
    base_sidelunge_features = []
    angles_seq = []

    for t in range(T):
        feat = extract_frame_features(joints3d_seq[t], joint_idx)
        base_sidelunge_features.append(feat)

        angles = extract_angles_only(joints3d_seq[t], joint_idx)
        angles_seq.append(angles)

    base_sidelunge_features = np.array(base_sidelunge_features)  # (T, 36)
    angles_seq = np.array(angles_seq)  # (T, 6)

    # 2. 모션 피처 계산 (13차원)
    velocity, acceleration, magnitude = compute_motion_features(angles_seq)

    # 3. 전체 피처 결합 (49차원)
    full_features = np.concatenate([
        base_sidelunge_features,  # 36
        velocity,                  # 6
        acceleration,              # 6
        magnitude,                 # 1
    ], axis=-1)

    # 4. 하체 EMG 추출 (6채널)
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
    print("사이드런지 EMG 데이터 추출 (49차원 + 좌우반전 증강)")
    print("=" * 60)

    X_train, y_train = [], []
    X_val, y_val = [], []

    stats = {
        'train_sequences': 0,
        'val_sequences': 0,
        'train_frames': 0,
        'val_frames': 0,
        'original_count': 0,
        'flipped_count': 0,
    }

    for split in ['train', 'val']:
        print(f"\n[{split.upper()}] 처리 중...")
        split_dir = os.path.join(MIA_ROOT, split)

        if not os.path.exists(split_dir):
            print(f"  경로 없음: {split_dir}")
            continue

        # SideLunges 폴더만 처리
        pattern = os.path.join(split_dir, '*', 'SideLunges', '*', 'joints3d.npy')
        seq_paths = glob(pattern)
        print(f"  발견된 시퀀스: {len(seq_paths)}개 (x2 = {len(seq_paths)*2}개)")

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
                joint_idx = OPENPOSE_JOINT_INDICES
            else:
                joint_idx = SMPL_JOINT_INDICES

            # ========== 원본 데이터 처리 ==========
            features, emg_lower = process_sequence(joints3d, emg, joint_idx)
            X_seqs, y_seqs = create_sequences(features, emg_lower, SEQ_LEN, STRIDE)

            if split == 'train':
                X_train.extend(X_seqs)
                y_train.extend(y_seqs)
                stats['train_frames'] += min_len
                stats['original_count'] += len(X_seqs)
            else:
                X_val.extend(X_seqs)
                y_val.extend(y_seqs)
                stats['val_frames'] += min_len

            # ========== 좌우반전 데이터 처리 ==========
            joints3d_flip = flip_joints3d_lr(joints3d)
            emg_flip = flip_emg_lr(emg)

            features_flip, emg_lower_flip = process_sequence(joints3d_flip, emg_flip, joint_idx)
            X_seqs_flip, y_seqs_flip = create_sequences(features_flip, emg_lower_flip, SEQ_LEN, STRIDE)

            if split == 'train':
                X_train.extend(X_seqs_flip)
                y_train.extend(y_seqs_flip)
                stats['train_frames'] += min_len
                stats['flipped_count'] += len(X_seqs_flip)
            else:
                X_val.extend(X_seqs_flip)
                y_val.extend(y_seqs_flip)
                stats['val_frames'] += min_len

    # numpy 배열로 변환
    X_train = np.array(X_train, dtype=np.float32)
    y_train = np.array(y_train, dtype=np.float32)
    X_val = np.array(X_val, dtype=np.float32)
    y_val = np.array(y_val, dtype=np.float32)

    stats['train_sequences'] = len(X_train)
    stats['val_sequences'] = len(X_val)

    # ========== EMG 정규화 (0~1) - 대칭 정규화 ==========
    print("\nEMG 정규화 중 (대칭 정규화 적용)...")
    print(f"  정규화 전 Train 범위: [{y_train.min():.4f}, {y_train.max():.4f}]")
    print(f"  정규화 전 Val 범위: [{y_val.min():.4f}, {y_val.max():.4f}]")

    # 채널별 최대값 계산 (Train 기준)
    emg_max_per_channel = y_train.max(axis=(0, 1))  # (6,)
    emg_max_per_channel = np.maximum(emg_max_per_channel, 1e-8)  # 0 방지

    print(f"  원본 채널별 최대값: {emg_max_per_channel}")

    # ★ 대칭 정규화: L/R 쌍에 동일한 max 값 사용
    # 출력 순서: [L_Quad, R_Quad, L_Ham, R_Ham, L_Glutt, R_Glutt]
    # 쌍: (0,1), (2,3), (4,5)
    symmetric_max = emg_max_per_channel.copy()
    for i in range(0, 6, 2):
        pair_max = max(emg_max_per_channel[i], emg_max_per_channel[i+1])
        symmetric_max[i] = pair_max
        symmetric_max[i+1] = pair_max

    print(f"  대칭 최대값 (L/R 동일): {symmetric_max}")

    # 정규화 적용 (대칭 최대값 사용)
    y_train = y_train / symmetric_max
    y_val = y_val / symmetric_max

    # 클리핑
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
    print(f"  - Base (29): angles 6 + bones 21 + aux 2")
    print(f"  - SideLunge (7): lateral_shift + knee_asymmetry + extended_leg + hip_tilt + stance_ratio + trunk_lean + weight_indicator")
    print(f"  - Motion (13): velocity 6 + accel 6 + mag 1")
    print(f"\n[데이터 증강]")
    print(f"  원본 시퀀스: {stats['original_count']}")
    print(f"  좌우반전 시퀀스: {stats['flipped_count']}")
    print(f"  총합: {stats['original_count'] + stats['flipped_count']} (2배 증강)")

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
        'exercise_type': 'sidelunge',
        'feature_dim': int(X_train.shape[-1]),
        'seq_len': SEQ_LEN,
        'feature_names': {
            'base_angles': ['L_Hip', 'R_Hip', 'L_Knee', 'R_Knee', 'L_Ankle', 'R_Ankle'],
            'bones': ['L_Femur', 'R_Femur', 'L_Tibia', 'R_Tibia', 'L_Foot', 'R_Foot', 'Pelvis'],
            'aux': ['pelvis_tilt', 'knee_height_diff'],
            'sidelunge': ['lateral_shift', 'knee_asymmetry', 'extended_leg_angle',
                          'hip_lateral_tilt', 'stance_width_ratio', 'trunk_lateral_lean', 'weight_indicator'],
            'motion': ['velocity_6', 'acceleration_6', 'magnitude_1'],
        },
        'feature_means': X_train.mean(axis=(0, 1)).tolist(),
        'feature_stds': X_train.std(axis=(0, 1)).tolist(),
        'emg_max_per_channel': symmetric_max.tolist(),
        'emg_max_original': emg_max_per_channel.tolist(),
        'emg_normalized': True,
        'stats': stats,
    }

    with open(os.path.join(DATA_DIR, 'scale_params_motion.json'), 'w', encoding='utf-8') as f:
        json.dump(scale_params, f, indent=2, ensure_ascii=False)

    print(f"\n저장 완료:")
    print(f"  X_train_motion.npy, y_train_motion.npy")
    print(f"  X_val_motion.npy, y_val_motion.npy")
    print(f"  scale_params_motion.json")


if __name__ == '__main__':
    main()
