"""
덤벨컬 오류 분류를 위한 특성 추출 + 자동 라벨링.

오류 2종:
  1. elbow_forward  : 팔꿈치가 앞으로 빠지는 오류
  2. body_swing     : 몸으로 반동 쓰기 (치팅)

입력:  only_3d_441_472/ 폴더의 3D JSON 1,439개
출력:  curl_error_dataset.npz
       - X: (N, 16, 12) 시퀀스 특성
       - y: (N, 2)       시퀀스별 오류 라벨

사용법:
  python extract_curl_errors.py 
"""

import os
import json
import math
import glob
import numpy as np


# =============================
# 관절 이름 표준화
# =============================
NAME_MAP = {
    "Left Shoulder": "LShoulder", "Right Shoulder": "RShoulder",
    "Left Elbow": "LElbow", "Right Elbow": "RElbow",
    "Left Wrist": "LWrist", "Right Wrist": "RWrist",
    "Left Hip": "LHip", "Right Hip": "RHip",
    "Neck": "Neck", "Back": "Back", "Waist": "Waist",
    "Nose": "Nose",
    "Left Palm": "LPalm", "Right Palm": "RPalm",
}


def parse_pts(raw_pts: dict) -> dict:
    """JSON pts → {name: np.array([x, y, z])} 변환"""
    pts = {}
    for k, v in raw_pts.items():
        nk = NAME_MAP.get(k)
        if nk and isinstance(v, dict) and "x" in v:
            pts[nk] = np.array([v["x"], v["y"], v["z"]], dtype=np.float64)

    # MidHip, ShoulderCenter
    if "LHip" in pts and "RHip" in pts:
        pts["MidHip"] = (pts["LHip"] + pts["RHip"]) / 2.0
    if "LShoulder" in pts and "RShoulder" in pts:
        pts["ShoulderCenter"] = (pts["LShoulder"] + pts["RShoulder"]) / 2.0

    return pts


# =============================
# 기하 유틸
# =============================
def angle_3d(a, b, c):
    """∠ABC (b=꼭지점), degrees"""
    ba = a - b
    bc = c - b
    na, nc = np.linalg.norm(ba), np.linalg.norm(bc)
    if na < 1e-6 or nc < 1e-6:
        return 0.0
    cos_v = np.clip(np.dot(ba, bc) / (na * nc), -1.0, 1.0)
    return math.degrees(math.acos(cos_v))


def angle_with_vertical(vec):
    """벡터와 수직(Y축) 사이의 각도 (degrees)"""
    norm = np.linalg.norm(vec)
    if norm < 1e-6:
        return 0.0
    cos_v = np.clip(vec[1] / norm, -1.0, 1.0)
    return math.degrees(math.acos(cos_v))


# =============================
# 프레임별 특성 추출 (12개)
# =============================
def compute_frame_features(pts: dict, ref_pts: dict) -> np.ndarray:
    """
    1프레임에서 12개 특성 추출.

    [팔꿈치 전방 이동 관련] (4개)
      0: elbow_forward_L  - 좌 팔꿈치 전방 비율 (수평거리/수직거리)
      1: elbow_forward_R  - 우 팔꿈치 전방 비율
      2: upper_arm_angle_L - 좌 상완 들림 각도 (MidHip→LShoulder→LElbow)
      3: upper_arm_angle_R - 우 상완 들림 각도

    [몸 반동 관련] (4개)
      4: spine_tilt       - 척추 수평 기울기 비율
      5: torso_angle      - 몸통 수직 대비 각도
      6: torso_sway       - 몸통 중심 이동량 (정규화)
      7: shoulder_y_delta - 어깨 높이 변화 (기준 대비, 정규화)

    [상태 정보] (4개)
      8:  elbow_angle_L   - 좌 팔꿈치 각도
      9:  elbow_angle_R   - 우 팔꿈치 각도
      10: elbow_angle_avg - 평균 팔꿈치 각도
      11: phase_numeric   - Phase (EXT=1, MID=0.5, CURL=0)
    """
    feat = np.zeros(12, dtype=np.float64)

    # 필수 관절 확인
    required = ["LShoulder", "RShoulder", "LElbow", "RElbow",
                "LWrist", "RWrist", "LHip", "RHip", "MidHip", "ShoulderCenter"]
    for r in required:
        if r not in pts:
            return feat  # 결측 시 0벡터

    # --- 정규화 기준 ---
    torso_len = np.linalg.norm(pts["ShoulderCenter"] - pts["MidHip"])
    if torso_len < 1e-6:
        torso_len = 1.0

    # ===== 팔꿈치 전방 이동 =====
    for i, side in enumerate(["L", "R"]):
        s = pts[side + "Shoulder"]
        e = pts[side + "Elbow"]

        # 수평 거리 (x-z 평면)
        horiz = math.sqrt((e[0] - s[0]) ** 2 + (e[2] - s[2]) ** 2)
        # 수직 거리 (y축)
        vert = abs(e[1] - s[1])

        # 전방 비율 = 수평/수직 (클수록 팔꿈치가 앞으로 나감)
        # 몸통 길이로 정규화
        feat[i] = horiz / (vert + 1e-6)

    # 상완 들림 각도 (MidHip → Shoulder → Elbow)
    feat[2] = angle_3d(pts["MidHip"], pts["LShoulder"], pts["LElbow"]) / 180.0
    feat[3] = angle_3d(pts["MidHip"], pts["RShoulder"], pts["RElbow"]) / 180.0

    # ===== 몸 반동 =====
    # 척추 기울기 (수평/전체 비율)
    spine_vec = pts["ShoulderCenter"] - pts["MidHip"]
    spine_norm = np.linalg.norm(spine_vec)
    if spine_norm > 1e-6:
        horiz_comp = math.sqrt(spine_vec[0] ** 2 + spine_vec[2] ** 2)
        feat[4] = horiz_comp / spine_norm

    # 몸통 각도 (수직 대비, 0~1로 정규화)
    feat[5] = angle_with_vertical(spine_vec) / 180.0

    # 몸통 중심 이동량 (기준 대비, 몸통 길이로 정규화)
    if "MidHip" in ref_pts:
        feat[6] = np.linalg.norm(pts["MidHip"] - ref_pts["MidHip"]) / torso_len

    # 어깨 높이 변화 (기준 대비, 몸통 길이로 정규화)
    if "ShoulderCenter" in ref_pts:
        feat[7] = (pts["ShoulderCenter"][1] - ref_pts["ShoulderCenter"][1]) / torso_len

    # ===== 상태 정보 =====
    # 팔꿈치 각도 (0~1로 정규화)
    feat[8] = angle_3d(pts["LShoulder"], pts["LElbow"], pts["LWrist"]) / 180.0
    feat[9] = angle_3d(pts["RShoulder"], pts["RElbow"], pts["RWrist"]) / 180.0
    feat[10] = (feat[8] + feat[9]) / 2.0

    # Phase (각도 기반)
    avg_angle = feat[10] * 180.0
    if avg_angle >= 140:
        feat[11] = 1.0   # EXT
    elif avg_angle <= 100:
        feat[11] = 0.0   # CURL
    else:
        feat[11] = 0.5   # MID

    return feat


# =============================
# 1 JSON 파일 → 시퀀스 특성
# =============================
def process_one_file(json_path: str) -> np.ndarray:
    """
    JSON 1개 → (16, 12) 특성 배열 반환.
    delta 특성은 별도로 후처리.
    """
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    frames = data.get("frames", [])
    n = len(frames)
    if n == 0:
        return None

    # 관절 파싱
    pts_seq = [parse_pts(fr.get("pts", {})) for fr in frames]

    # 기준 자세: 첫 프레임 (또는 첫 EXT 프레임)
    ref_pts = pts_seq[0]

    # 프레임별 특성 추출
    features = np.zeros((n, 12), dtype=np.float64)
    for i in range(n):
        features[i] = compute_frame_features(pts_seq[i], ref_pts)

    return features


# =============================
# 자동 라벨링 (시퀀스 단위)
# =============================
def auto_label(features: np.ndarray, thresholds: dict) -> np.ndarray:
    """
    시퀀스 특성으로부터 오류 라벨 생성.
    returns: (2,) [elbow_forward, body_swing]

    판단 기준:
    - elbow_forward: CURL 구간에서 팔꿈치 전방 비율이 높은 프레임 비율
    - body_swing:    프레임 간 몸통 각도 변화량이 큰 프레임 비율
    """
    n = len(features)
    labels = np.zeros(2, dtype=np.float32)

    # --- 1. 팔꿈치 전방 이동 ---
    # CURL 구간 (phase < 0.7) 에서 elbow_forward_ratio 체크
    curl_mask = features[:, 11] < 0.7  # MID + CURL
    if curl_mask.sum() > 0:
        # 좌/우 중 큰 값
        elbow_fwd = np.maximum(features[curl_mask, 0], features[curl_mask, 1])
        # 임계값 초과 비율
        error_ratio = (elbow_fwd > thresholds["elbow_forward"]).mean()
        labels[0] = 1.0 if error_ratio > 0.3 else 0.0

    # --- 2. 몸 반동 ---
    # 프레임 간 몸통 각도 변화량 (delta)
    if n >= 2:
        delta_torso = np.abs(np.diff(features[:, 5]))  # torso_angle 변화
        delta_spine = np.abs(np.diff(features[:, 4]))  # spine_tilt 변화
        delta_combined = delta_torso + delta_spine

        error_ratio = (delta_combined > thresholds["body_swing"]).mean()
        labels[1] = 1.0 if error_ratio > 0.2 else 0.0

    return labels


# =============================
# 메인: 전체 데이터 추출
# =============================
def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    input_dir = os.path.join(script_dir, "only_3d_441_472")
    output_path = os.path.join(script_dir, "curl_error_dataset.npz")

    files = sorted(glob.glob(os.path.join(input_dir, "*-3d.json")))
    print(f"[INFO] Found {len(files)} JSON files")

    if not files:
        print("[ERROR] No JSON files found!")
        return

    # 1단계: 모든 파일의 특성 추출
    all_features = []
    valid_files = []

    for i, fp in enumerate(files):
        try:
            feat = process_one_file(fp)
            if feat is not None and feat.shape[0] == 16:
                all_features.append(feat)
                valid_files.append(os.path.basename(fp))
        except Exception as e:
            pass

        if (i + 1) % 300 == 0:
            print(f"  [{i+1}/{len(files)}] processed")

    all_features = np.array(all_features)  # (N, 16, 12)
    print(f"[INFO] Valid sequences: {all_features.shape[0]}")

    # 2단계: 특성 통계 확인 (임계값 설정용)
    print("\n[Feature Statistics]")
    feat_names = [
        "elbow_fwd_L", "elbow_fwd_R", "upper_arm_L", "upper_arm_R",
        "spine_tilt", "torso_angle", "torso_sway", "shoulder_y",
        "elbow_ang_L", "elbow_ang_R", "elbow_ang_avg", "phase"
    ]
    flat = all_features.reshape(-1, 12)  # (N*16, 12)
    for j, name in enumerate(feat_names):
        vals = flat[:, j]
        print(f"  {name:15s}: mean={vals.mean():.4f}, std={vals.std():.4f}, "
              f"min={vals.min():.4f}, max={vals.max():.4f}, "
              f"p75={np.percentile(vals, 75):.4f}, p90={np.percentile(vals, 90):.4f}")

    # 3단계: 임계값 설정 (상위 15~20%를 오류로)
    # CURL 구간의 elbow_forward 분포
    curl_mask = flat[:, 11] < 0.7
    if curl_mask.sum() > 0:
        curl_elbow_fwd = np.maximum(flat[curl_mask, 0], flat[curl_mask, 1])
        elbow_p80 = np.percentile(curl_elbow_fwd, 80)
    else:
        elbow_p80 = 1.0

    # 프레임간 delta 분포
    all_deltas = []
    for seq in all_features:
        delta_torso = np.abs(np.diff(seq[:, 5]))
        delta_spine = np.abs(np.diff(seq[:, 4]))
        all_deltas.extend((delta_torso + delta_spine).tolist())
    all_deltas = np.array(all_deltas)
    swing_p80 = np.percentile(all_deltas, 80)

    thresholds = {
        "elbow_forward": elbow_p80,
        "body_swing": swing_p80,
    }
    print(f"\n[Thresholds]")
    print(f"  elbow_forward: {thresholds['elbow_forward']:.4f} (p80 of CURL frames)")
    print(f"  body_swing:    {thresholds['body_swing']:.4f} (p80 of frame deltas)")

    # 4단계: 라벨 생성
    all_labels = []
    for seq in all_features:
        label = auto_label(seq, thresholds)
        all_labels.append(label)
    all_labels = np.array(all_labels)  # (N, 2)

    print(f"\n[Label Distribution]")
    print(f"  elbow_forward=1: {all_labels[:, 0].sum():.0f} / {len(all_labels)} "
          f"({all_labels[:, 0].mean() * 100:.1f}%)")
    print(f"  body_swing=1:    {all_labels[:, 1].sum():.0f} / {len(all_labels)} "
          f"({all_labels[:, 1].mean() * 100:.1f}%)")

    # 5단계: 저장
    np.savez(
        output_path,
        X=all_features.astype(np.float32),     # (N, 16, 12)
        y=all_labels.astype(np.float32),         # (N, 2)
        thresholds=np.array([thresholds["elbow_forward"], thresholds["body_swing"]]),
        feature_names=feat_names,
    )
    print(f"\n[DONE] Saved: {output_path}")
    print(f"  X shape: {all_features.shape}")
    print(f"  y shape: {all_labels.shape}")


if __name__ == "__main__":
    main()
