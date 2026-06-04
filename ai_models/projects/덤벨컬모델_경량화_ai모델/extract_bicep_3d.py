"""
덤벨컬 EMG 데이터 추출 (3D 월드 좌표 기반)

좌표계: 실제 3D 월드 좌표 (미터 단위)
- joints_all.npy 사용 (RealSense 3D 좌표)
- MediaPipe pose_world_landmarks와 호환

피처 구성 (총 45차원):
- Base (25): 관절각도(4) + 뼈단위벡터(15) + 보조(6)
- Bicep (8): 컬비율(2) + 손목높이(2) + 전완수직성(2) + 팔펼침거리(2)
- Motion (12): 속도(4) + 가속도(4) + 크기(1) + 팔꿈치속도(2) + 팔꿈치가속도(1)

출력: [Left_Bicep, Right_Bicep] (2채널)

실행: python extract_bicep_3d.py
"""
import os
import json
import numpy as np
from pathlib import Path
from typing import List, Tuple
from scipy.interpolate import interp1d

# ========== 설정 ==========
DATA_DIR = Path(__file__).parent.parent / "덤벨컬_이두박근_데이터셋" / "raw"
OUTPUT_DIR = Path(__file__).parent
SEQ_LEN = 30
STRIDE = 8
VAL_RATIO = 0.2

# 관절 인덱스 (22관절 데이터셋 기준)
L_SHOULDER, R_SHOULDER = 0, 1
L_ELBOW, R_ELBOW = 2, 3
L_WRIST, R_WRIST = 4, 5
L_HIP, R_HIP = 12, 13

# 증강 설정
TIME_STRETCH_FACTORS = [0.85, 1.0, 1.15]
JITTER_STD = 0.002  # 3D 좌표는 미터 단위이므로 노이즈도 조정
PEAK_THRESHOLD = 0.3
PEAK_OVERSAMPLE = 2

# 출력 차원
OUTPUT_DIM = 2  # [left_bicep, right_bicep]

# ========== 비활성 상태 설정 ==========
# 팔꿈치 각도가 이 값(cos) 이상이면 팔이 펴진 상태 (약 150도 이상)
INACTIVE_ANGLE_THRESHOLD = 0.866  # cos(30deg)

# 비활성 상태의 타겟 EMG
INACTIVE_EMG_MIN = 0.0
INACTIVE_EMG_MAX = 0.02


def compute_angle(p1, p2, p3):
    """세 점 사이의 각도 코사인값 (p2가 vertex) - 스케일 불변"""
    v1, v2 = p1 - p2, p3 - p2
    n1, n2 = np.linalg.norm(v1), np.linalg.norm(v2)
    if n1 < 1e-8 or n2 < 1e-8:
        return 1.0
    return np.clip(np.dot(v1, v2) / (n1 * n2), -1.0, 1.0)


def compute_unit_vector(p1, p2):
    """두 점 사이의 단위 벡터 (스케일 불변)"""
    v = p2 - p1
    n = np.linalg.norm(v)
    return v / n if n > 1e-8 else np.zeros(3)


def compute_distance(p1, p2):
    """두 점 사이의 거리 (미터)"""
    return np.linalg.norm(p2 - p1)


def extract_frame_features(joints):
    """
    단일 프레임에서 33차원 피처 추출 (base 25 + bicep 8)

    3D 월드 좌표 (미터 단위) 기반
    - 각도: 스케일 불변
    - 단위 벡터: 방향만
    - 거리: 어깨 너비로 정규화
    """
    ls, rs = joints[L_SHOULDER], joints[R_SHOULDER]
    le, re = joints[L_ELBOW], joints[R_ELBOW]
    lw, rw = joints[L_WRIST], joints[R_WRIST]

    try:
        lh, rh = joints[L_HIP], joints[R_HIP]
        has_hip = not (np.allclose(lh, 0) and np.allclose(rh, 0))
    except:
        lh = rh = np.zeros(3)
        has_hip = False

    features = []

    # ========== 1. 관절 각도 (4차원) - 핵심 피처, 스케일 불변 ==========
    l_elbow_angle = compute_angle(ls, le, lw)
    r_elbow_angle = compute_angle(rs, re, rw)
    features.extend([l_elbow_angle, r_elbow_angle])

    shoulder_center = (ls + rs) / 2
    l_shoulder_angle = compute_angle(shoulder_center, ls, le)
    r_shoulder_angle = compute_angle(shoulder_center, rs, re)
    features.extend([l_shoulder_angle, r_shoulder_angle])

    # ========== 2. 뼈 단위벡터 (15차원) - 방향만, 스케일 불변 ==========
    bones = [
        (ls, le), (rs, re),      # 상완
        (le, lw), (re, rw),      # 전완
        (ls, rs),                 # 어깨 축
    ]
    for p1, p2 in bones:
        uv = compute_unit_vector(p1, p2)
        features.extend(uv.tolist())

    # ========== 3. 보조 피처 (6차원) ==========
    # 어깨 너비 (정규화 기준, 미터 단위)
    shoulder_width = np.linalg.norm(rs - ls)
    features.append(shoulder_width)

    # 손목-어깨 높이차 (정규화)
    # 3D에서 Y축이 상하 방향
    l_wrist_rel_y = (lw[1] - ls[1]) / (shoulder_width + 1e-8)
    r_wrist_rel_y = (rw[1] - rs[1]) / (shoulder_width + 1e-8)
    features.extend([l_wrist_rel_y, r_wrist_rel_y])

    # 팔꿈치-어깨 높이차
    l_elbow_rel_y = (le[1] - ls[1]) / (shoulder_width + 1e-8)
    r_elbow_rel_y = (re[1] - rs[1]) / (shoulder_width + 1e-8)
    features.extend([l_elbow_rel_y, r_elbow_rel_y])

    # 좌우 대칭성
    features.append(l_elbow_angle - r_elbow_angle)

    # ========== 4. Bicep 특화 피처 (8차원) ==========
    # 컬 비율 (각도 기반)
    l_curl_ratio = (1.0 - l_elbow_angle) / 2.0
    r_curl_ratio = (1.0 - r_elbow_angle) / 2.0
    features.extend([l_curl_ratio, r_curl_ratio])

    # 손목-어깨 높이차 (정규화)
    l_wrist_height = (ls[1] - lw[1]) / (shoulder_width + 1e-8)
    r_wrist_height = (rs[1] - rw[1]) / (shoulder_width + 1e-8)
    features.extend([l_wrist_height, r_wrist_height])

    # 전완 수직성 (Y축 = 상하)
    vertical = np.array([0, 1, 0])
    l_forearm_vert = np.dot(compute_unit_vector(le, lw), vertical)
    r_forearm_vert = np.dot(compute_unit_vector(re, rw), vertical)
    features.extend([l_forearm_vert, r_forearm_vert])

    # 팔 펼침 거리 (정규화)
    l_arm_extend = compute_distance(ls, lw) / (shoulder_width + 1e-8)
    r_arm_extend = compute_distance(rs, rw) / (shoulder_width + 1e-8)
    features.extend([l_arm_extend, r_arm_extend])

    return np.array(features, dtype=np.float32)


def extract_angles_only(joints):
    """4개 관절 각도만 추출 (모션 피처 계산용)"""
    ls, rs = joints[L_SHOULDER], joints[R_SHOULDER]
    le, re = joints[L_ELBOW], joints[R_ELBOW]
    lw, rw = joints[L_WRIST], joints[R_WRIST]
    sc = (ls + rs) / 2

    return np.array([
        compute_angle(ls, le, lw),
        compute_angle(rs, re, rw),
        compute_angle(sc, ls, le),
        compute_angle(sc, rs, re),
    ], dtype=np.float32)


def compute_motion_features(angles_seq):
    """시퀀스에서 모션 피처 계산"""
    T = angles_seq.shape[0]

    velocity = np.zeros_like(angles_seq)
    velocity[1:] = angles_seq[1:] - angles_seq[:-1]

    acceleration = np.zeros_like(velocity)
    acceleration[1:] = velocity[1:] - velocity[:-1]

    magnitude = np.abs(velocity).sum(axis=-1, keepdims=True)

    return velocity, acceleration, magnitude


def flip_joints_lr(joints):
    """
    좌우 반전 (3D 월드 좌표)

    Step 1: L/R 관절 스왑
    Step 2: X좌표 부호 반전 (좌우 대칭)
    """
    flipped = joints.copy()

    # Step 1: L/R 스왑
    for l, r in [(L_SHOULDER, R_SHOULDER), (L_ELBOW, R_ELBOW), (L_WRIST, R_WRIST), (L_HIP, R_HIP)]:
        if l < len(flipped) and r < len(flipped):
            flipped[l], flipped[r] = flipped[r].copy(), flipped[l].copy()

    # Step 2: X좌표 부호 반전 (3D 월드 좌표에서는 부호 반전)
    flipped[:, 0] = -flipped[:, 0]

    return flipped


def add_jitter(joints, std=0.002):
    """좌표에 노이즈 추가 (미터 단위)"""
    return joints + np.random.normal(0, std, joints.shape)


def time_stretch(joints, emg, factor):
    """시간축 스트레칭"""
    N = len(joints)
    new_N = int(N * factor)
    if new_N < SEQ_LEN:
        return joints, emg

    old_idx = np.arange(N)
    new_idx = np.linspace(0, N - 1, new_N)

    new_joints = np.zeros((new_N, joints.shape[1], joints.shape[2]))
    for j in range(joints.shape[1]):
        for c in range(joints.shape[2]):
            new_joints[:, j, c] = interp1d(old_idx, joints[:, j, c])(new_idx)

    new_emg = interp1d(old_idx, emg)(new_idx)
    return new_joints, new_emg


def normalize_emg(emg):
    """EMG 정규화 (0-1)"""
    max_val = np.percentile(emg, 99)
    if max_val < 1e-8:
        return np.zeros_like(emg)
    return np.clip(emg / max_val, 0, 1)


def has_peak(emg_seq, threshold=PEAK_THRESHOLD):
    return np.max(emg_seq) > threshold


def process_features(joints_data, emg_2ch):
    """피처 추출"""
    N = len(joints_data)
    all_features = []
    angles_history = []

    for i in range(N):
        base_bicep = extract_frame_features(joints_data[i])
        angles = extract_angles_only(joints_data[i])
        angles_history.append(angles)
        all_features.append(base_bicep)

    base_bicep_features = np.array(all_features)
    angles_seq = np.array(angles_history)

    velocity, acceleration, magnitude = compute_motion_features(angles_seq)
    elbow_vel = velocity[:, :2]
    elbow_acc_mag = np.abs(acceleration[:, :2]).sum(axis=-1, keepdims=True)

    full_features = np.concatenate([
        base_bicep_features,
        velocity,
        acceleration,
        magnitude,
        elbow_vel,
        elbow_acc_mag,
    ], axis=-1)

    return full_features


def create_target_emg(emg_norm, angles_seq, is_right_arm_active):
    """타겟 EMG 생성 (각도 기반 비활성 처리)"""
    T = len(emg_norm)
    target = np.zeros((T, 2), dtype=np.float32)

    for t in range(T):
        l_angle = angles_seq[t, 0]
        r_angle = angles_seq[t, 1]
        emg_val = emg_norm[t]

        if is_right_arm_active:
            if r_angle > INACTIVE_ANGLE_THRESHOLD:
                target[t, 1] = np.random.uniform(INACTIVE_EMG_MIN, INACTIVE_EMG_MAX)
            else:
                target[t, 1] = emg_val
            target[t, 0] = np.random.uniform(INACTIVE_EMG_MIN, INACTIVE_EMG_MAX)
        else:
            if l_angle > INACTIVE_ANGLE_THRESHOLD:
                target[t, 0] = np.random.uniform(INACTIVE_EMG_MIN, INACTIVE_EMG_MAX)
            else:
                target[t, 0] = emg_val
            target[t, 1] = np.random.uniform(INACTIVE_EMG_MIN, INACTIVE_EMG_MAX)

    return target


def generate_neutral_data(joints, num_sequences=5):
    """중립 상태 데이터 생성"""
    neutral_X = []
    neutral_y = []

    N = len(joints)
    if N < SEQ_LEN:
        return [], []

    angles_all = np.array([extract_angles_only(j) for j in joints])
    both_extended = (angles_all[:, 0] > INACTIVE_ANGLE_THRESHOLD) & \
                    (angles_all[:, 1] > INACTIVE_ANGLE_THRESHOLD)

    extended_indices = np.where(both_extended)[0]

    for _ in range(num_sequences):
        if len(extended_indices) >= SEQ_LEN:
            valid_starts = extended_indices[extended_indices <= N - SEQ_LEN]
            if len(valid_starts) > 0:
                start = np.random.choice(valid_starts)
            else:
                start = np.random.randint(0, N - SEQ_LEN)
        else:
            start = np.random.randint(0, N - SEQ_LEN)

        seq_joints = joints[start:start + SEQ_LEN]
        features = process_features(seq_joints, np.zeros((SEQ_LEN, 2)))
        target = np.random.uniform(INACTIVE_EMG_MIN, INACTIVE_EMG_MAX, (SEQ_LEN, 2))

        neutral_X.append(features)
        neutral_y.append(target)

    return neutral_X, neutral_y


def process_session(joints, emg, augment=True) -> Tuple[List, List]:
    """세션 처리"""
    N = len(joints)
    if N < SEQ_LEN:
        return [], []

    emg_norm = normalize_emg(emg)
    angles_all = np.array([extract_angles_only(j) for j in joints])

    X_list, y_list = [], []
    X_peak, y_peak = [], []

    variants = []

    # Case A: 오른팔 운동 (원본)
    target_right = create_target_emg(emg_norm, angles_all, is_right_arm_active=True)
    variants.append(("original_right", joints, target_right))

    if augment:
        # Case B: 왼팔 운동 (LR Flip)
        flipped_joints = np.array([flip_joints_lr(j) for j in joints])
        flipped_angles = np.array([extract_angles_only(j) for j in flipped_joints])
        target_left = create_target_emg(emg_norm, flipped_angles, is_right_arm_active=False)
        variants.append(("flipped_left", flipped_joints, target_left))

        # 중립 데이터
        neutral_X, neutral_y = generate_neutral_data(joints, num_sequences=3)
        for nx, ny in zip(neutral_X, neutral_y):
            X_list.append(nx)
            y_list.append(ny)

        # Time stretch
        for f in TIME_STRETCH_FACTORS:
            if f != 1.0:
                sj, se = time_stretch(joints, emg_norm, f)
                sa = np.array([extract_angles_only(j) for j in sj])
                st = create_target_emg(se, sa, is_right_arm_active=True)
                variants.append((f"time_{f}_right", sj, st))

                sfj = np.array([flip_joints_lr(j) for j in sj])
                sfa = np.array([extract_angles_only(j) for j in sfj])
                sft = create_target_emg(se, sfa, is_right_arm_active=False)
                variants.append((f"time_{f}_left", sfj, sft))

    for name, jv, ev in variants:
        Nv = len(jv)
        if Nv < SEQ_LEN:
            continue

        features = process_features(jv, ev)

        for start in range(0, Nv - SEQ_LEN + 1, STRIDE):
            end = start + SEQ_LEN
            X_seq = features[start:end]
            y_seq = ev[start:end]

            if has_peak(y_seq):
                X_peak.append(X_seq)
                y_peak.append(y_seq)
            else:
                X_list.append(X_seq)
                y_list.append(y_seq)

        if augment and "time" not in name:
            jv_jit = add_jitter(jv, JITTER_STD)
            features_jit = process_features(jv_jit, ev)

            for start in range(0, Nv - SEQ_LEN + 1, STRIDE):
                end = start + SEQ_LEN
                X_seq = features_jit[start:end]
                y_seq = ev[start:end]

                if has_peak(y_seq):
                    X_peak.append(X_seq)
                    y_peak.append(y_seq)
                else:
                    X_list.append(X_seq)
                    y_list.append(y_seq)

    for _ in range(PEAK_OVERSAMPLE - 1):
        X_list.extend(X_peak)
        y_list.extend(y_peak)

    X_list.extend(X_peak)
    y_list.extend(y_peak)

    return X_list, y_list


def main():
    print("=" * 60)
    print("덤벨컬 EMG 데이터 추출 (3D 월드 좌표 기반)")
    print("=" * 60)
    print(f"좌표계: 3D 월드 좌표 (미터 단위)")
    print(f"데이터: joints_all.npy 사용")
    print(f"출력 차원: {OUTPUT_DIM} (left_bicep, right_bicep)")

    all_X, all_y = [], []
    peak_count, non_peak_count, neutral_count = 0, 0, 0
    skipped_sessions = []

    subjects = sorted([d for d in DATA_DIR.iterdir() if d.is_dir()])
    print(f"\n총 {len(subjects)}명의 피험자")

    for subj_dir in subjects:
        for sess_dir in sorted([d for d in subj_dir.iterdir() if d.is_dir()]):
            # joints_all.npy 사용 (3D 월드 좌표)
            jp = sess_dir / "joints_all.npy"
            ep = sess_dir / "emg_synced.npy"

            if not jp.exists() or not ep.exists():
                continue

            joints = np.load(jp)
            emg = np.load(ep)

            # 상체 관절만 유효한지 확인 (하체는 0일 수 있음)
            upper_body_valid = not np.allclose(joints[:, :6], 0)
            if not upper_body_valid:
                skipped_sessions.append(f"{subj_dir.name}/{sess_dir.name}")
                continue

            print(f"  {subj_dir.name}/{sess_dir.name}: {len(joints)} frames", end="")

            X_list, y_list = process_session(joints, emg, augment=True)

            if X_list:
                for y in y_list:
                    max_emg = np.max(y)
                    if max_emg > PEAK_THRESHOLD:
                        peak_count += 1
                    elif max_emg < 0.05:
                        neutral_count += 1
                    else:
                        non_peak_count += 1

                all_X.extend(X_list)
                all_y.extend(y_list)
                print(f" → {len(X_list)} sequences")
            else:
                print(" → skipped")

    if skipped_sessions:
        print(f"\n[WARN] 건너뛴 세션 (상체 데이터 없음): {len(skipped_sessions)}")

    X = np.array(all_X, dtype=np.float32)
    y = np.array(all_y, dtype=np.float32)

    print(f"\n총 시퀀스: {len(X)}")
    print(f"피크 시퀀스: {peak_count} ({100*peak_count/len(X):.1f}%)")
    print(f"중립 시퀀스: {neutral_count} ({100*neutral_count/len(X):.1f}%)")
    print(f"기타 시퀀스: {non_peak_count} ({100*non_peak_count/len(X):.1f}%)")
    print(f"X shape: {X.shape}")
    print(f"y shape: {y.shape}")

    # 분할
    n = len(X)
    idx = np.random.permutation(n)
    val_n = int(n * VAL_RATIO)

    X_train, y_train = X[idx[val_n:]], y[idx[val_n:]]
    X_val, y_val = X[idx[:val_n]], y[idx[:val_n]]

    print(f"\n학습: {len(X_train)}, 검증: {len(X_val)}")

    # 저장 (파일명에 3d 표시)
    np.save(OUTPUT_DIR / "X_train_3d.npy", X_train)
    np.save(OUTPUT_DIR / "y_train_3d.npy", y_train)
    np.save(OUTPUT_DIR / "X_val_3d.npy", X_val)
    np.save(OUTPUT_DIR / "y_val_3d.npy", y_val)

    with open(OUTPUT_DIR / "scale_params_3d.json", "w") as f:
        json.dump({
            "version": "3d",
            "coordinate_system": "3D_world_meters",
            "input_dim": int(X.shape[-1]),
            "output_dim": OUTPUT_DIM,
            "seq_len": SEQ_LEN,
            "inactive_angle_threshold": INACTIVE_ANGLE_THRESHOLD,
            "peak_threshold": PEAK_THRESHOLD,
            "feature_breakdown": {
                "base_angles": 4,
                "bone_vectors": 15,
                "auxiliary": 6,
                "bicep_specific": 8,
                "motion": 12,
                "total": int(X.shape[-1])
            },
            "feature_mean": X.mean(axis=(0, 1)).tolist(),
            "feature_std": X.std(axis=(0, 1)).tolist(),
        }, f, indent=2)

    print("\n저장 완료!")
    print(f"  X_train_3d.npy: {X_train.shape}")
    print(f"  y_train_3d.npy: {y_train.shape}")
    print(f"  scale_params_3d.json")


if __name__ == "__main__":
    main()
