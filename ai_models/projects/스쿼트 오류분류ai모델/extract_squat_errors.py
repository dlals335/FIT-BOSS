"""
스쿼트 오류 분류를 위한 특성 추출 + 자동 라벨링.

오류 3종:
  0: knee_valgus     (무릎 안쪽 모임)
  1: depth_shallow   (깊이 부족)
  2: weight_shift    (좌우 불균형)

입력:  file_csv/all_frames_squat.csv (batch_extract_squat.py에서 생성)
출력:  squat_error_dataset.npz

사용법:
  python extract_squat_errors.py 
"""

import os
import csv
import math
import numpy as np
from collections import defaultdict


# =============================
# 설정
# =============================
SEQ_LEN = 16      # 시퀀스 길이
STRIDE = 2        # 슬라이딩 윈도우 간격
NUM_FEATURES = 10  # 프레임당 특성 수


# =============================
# CSV → 프레임별 특성 추출
# =============================
def load_csv_data(csv_path: str):
    """
    CSV 로드 → subject별 연속 프레임 데이터로 정리.

    returns: {subject: [(frame_id, features_10d), ...]}
    """
    subject_data = defaultdict(list)

    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            subj = row["subject"]
            frame_id = int(row["frame_id"])

            # 특성 추출 (10개)
            def safe_float(key):
                v = row.get(key, "")
                if v == "" or v is None:
                    return 0.0
                return float(v)

            features = np.array([
                # 오류 1: Knee Valgus 관련 (3개)
                safe_float("knee_valgus"),           # 0: 무릎/힙 너비 비율 (< 1.0 이면 valgus)
                safe_float("knee_over_toe_right"),   # 1: 우측 무릎 돌출
                safe_float("knee_over_toe_left"),    # 2: 좌측 무릎 돌출

                # 오류 2: Depth Shallow 관련 (2개)
                safe_float("knee_angle_avg") / 180.0,  # 3: 평균 무릎 각도 (정규화)
                safe_float("forward_lean"),             # 4: 상체 기울기

                # 오류 3: Weight Shift 관련 (3개)
                safe_float("asymmetry") / 180.0,        # 5: 좌우 무릎각도 차이 (정규화)
                safe_float("heel_lift_right"),           # 6: 우측 발뒤꿈치 들림
                safe_float("heel_lift_left"),            # 7: 좌측 발뒤꿈치 들림

                # 상태 정보 (2개)
                safe_float("knee_angle_avg") / 180.0,    # 8: 무릎 각도 (중복이지만 phase용)
                0.0,  # 9: phase (아래에서 설정)
            ], dtype=np.float64)

            # Phase 설정
            phase_str = row.get("phase", "UNKNOWN")
            phase_map = {"READY": 1.0, "DOWN": 0.66, "BOTTOM": 0.33, "UP": 0.66,
                         "FINISH": 1.0, "MID": 0.5, "UNKNOWN": 0.5}
            features[9] = phase_map.get(phase_str, 0.5)

            subject_data[subj].append((frame_id, features))

    # frame_id 기준 정렬
    for subj in subject_data:
        subject_data[subj].sort(key=lambda x: x[0])

    return dict(subject_data)


# =============================
# 슬라이딩 윈도우로 시퀀스 생성
# =============================
def create_sequences(subject_data: dict, seq_len: int, stride: int):
    """
    subject별 연속 프레임 → 슬라이딩 윈도우 시퀀스.

    returns: (N, seq_len, num_features) numpy array
    """
    all_sequences = []

    for subj, frames in subject_data.items():
        n = len(frames)
        if n < seq_len:
            # 프레임이 부족하면 패딩 (첫 프레임 반복)
            feat_array = np.array([f[1] for f in frames])
            padded = np.zeros((seq_len, feat_array.shape[1]))
            padded[:n] = feat_array
            padded[n:] = feat_array[-1]  # 마지막 프레임 반복
            all_sequences.append(padded)
        else:
            feat_array = np.array([f[1] for f in frames])
            for start in range(0, n - seq_len + 1, stride):
                seq = feat_array[start:start + seq_len]
                all_sequences.append(seq)

    return np.array(all_sequences)


# =============================
# 자동 라벨링 (시퀀스 단위)
# =============================
def auto_label(sequences: np.ndarray, thresholds: dict) -> np.ndarray:
    """
    시퀀스별 오류 라벨 생성.

    returns: (N, 3) [knee_valgus, depth_shallow, weight_shift]
    """
    N = len(sequences)
    labels = np.zeros((N, 3), dtype=np.float32)

    for i, seq in enumerate(sequences):
        # --- 1. Knee Valgus ---
        # BOTTOM/DOWN 구간 (phase < 0.5) 에서 knee_valgus < 임계값인 비율
        active_mask = seq[:, 9] < 0.5  # BOTTOM 근처
        if active_mask.sum() > 0:
            valgus_vals = seq[active_mask, 0]
            valgus_ratio = (valgus_vals < thresholds["knee_valgus"]).mean()
            labels[i, 0] = 1.0 if valgus_ratio > 0.3 else 0.0

        # --- 2. Depth Shallow ---
        # 시퀀스 내 최소 무릎 각도가 임계값보다 크면 깊이 부족
        min_angle = seq[:, 3].min() * 180.0  # 정규화 복원
        labels[i, 1] = 1.0 if min_angle > thresholds["depth_shallow"] else 0.0

        # --- 3. Weight Shift ---
        # BOTTOM/DOWN 구간에서 좌우 비대칭이 큰 비율
        if active_mask.sum() > 0:
            asym_vals = seq[active_mask, 5] * 180.0  # 정규화 복원
            shift_ratio = (asym_vals > thresholds["weight_shift"]).mean()
            labels[i, 2] = 1.0 if shift_ratio > 0.3 else 0.0

    return labels


# =============================
# 메인
# =============================
def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    csv_path = os.path.join(script_dir, "file_csv", "all_frames_squat.csv")
    output_path = os.path.join(script_dir, "squat_error_dataset.npz")

    if not os.path.exists(csv_path):
        print(f"[ERROR] {csv_path} not found!")
        print("Run batch_extract_squat.py first.")
        return

    # 1단계: CSV 로드
    print("[1/5] Loading CSV data...")
    subject_data = load_csv_data(csv_path)
    total_frames = sum(len(v) for v in subject_data.values())
    print(f"  Subjects: {len(subject_data)}, Total frames: {total_frames}")
    for subj, frames in sorted(subject_data.items()):
        print(f"    {subj}: {len(frames)} frames")

    # 2단계: 시퀀스 생성
    print(f"\n[2/5] Creating sequences (window={SEQ_LEN}, stride={STRIDE})...")
    sequences = create_sequences(subject_data, SEQ_LEN, STRIDE)
    print(f"  Sequences: {sequences.shape}")

    # 3단계: 특성 통계
    print("\n[3/5] Feature statistics:")
    feat_names = [
        "knee_valgus", "knee_over_toe_R", "knee_over_toe_L",
        "knee_angle_norm", "forward_lean",
        "asymmetry_norm", "heel_lift_R", "heel_lift_L",
        "knee_angle_dup", "phase"
    ]
    flat = sequences.reshape(-1, NUM_FEATURES)
    for j, name in enumerate(feat_names):
        vals = flat[:, j]
        print(f"  {name:18s}: mean={vals.mean():.4f}, std={vals.std():.4f}, "
              f"p20={np.percentile(vals, 20):.4f}, p80={np.percentile(vals, 80):.4f}")

    # 4단계: 임계값 설정
    print("\n[4/5] Setting thresholds...")

    # Knee Valgus: knee_valgus < 1.0 이면 무릎이 힙보다 좁음
    # 하위 20% 기준
    active_flat = flat[flat[:, 9] < 0.5]  # BOTTOM 구간
    if len(active_flat) > 0:
        valgus_p20 = np.percentile(active_flat[:, 0], 20)
    else:
        valgus_p20 = 0.9
    # 최소 0.85 이상은 되어야 의미 있음
    valgus_thresh = max(valgus_p20, 0.85)

    # Depth: 무릎 각도 120도 이상이면 얕음
    depth_thresh = 120.0

    # Weight Shift: 좌우 무릎각도 차이 8도 이상
    if len(active_flat) > 0:
        asym_p80 = np.percentile(active_flat[:, 5] * 180.0, 80)
    else:
        asym_p80 = 8.0
    shift_thresh = max(asym_p80, 5.0)

    thresholds = {
        "knee_valgus": valgus_thresh,
        "depth_shallow": depth_thresh,
        "weight_shift": shift_thresh,
    }
    print(f"  knee_valgus:   < {thresholds['knee_valgus']:.4f} (무릎/힙 비율)")
    print(f"  depth_shallow: > {thresholds['depth_shallow']:.1f}° (최소 무릎각도)")
    print(f"  weight_shift:  > {thresholds['weight_shift']:.1f}° (좌우 비대칭)")

    # 5단계: 라벨 생성
    print("\n[5/5] Auto-labeling...")
    labels = auto_label(sequences, thresholds)

    print(f"\n[Label Distribution]")
    error_names = ["knee_valgus", "depth_shallow", "weight_shift"]
    for i, name in enumerate(error_names):
        count = labels[:, i].sum()
        pct = labels[:, i].mean() * 100
        print(f"  {name:15s} = 1: {count:.0f} / {len(labels)} ({pct:.1f}%)")

    # 저장
    np.savez(
        output_path,
        X=sequences.astype(np.float32),
        y=labels.astype(np.float32),
        thresholds=np.array([thresholds["knee_valgus"],
                             thresholds["depth_shallow"],
                             thresholds["weight_shift"]]),
        feature_names=feat_names,
        error_names=error_names,
    )
    print(f"\n[DONE] Saved: {output_path}")
    print(f"  X shape: {sequences.shape}")
    print(f"  y shape: {labels.shape}")


if __name__ == "__main__":
    main()
