"""
점수 환산 실행 스크립트.

사용법:
  python score_runner.py <input_3d.json> [--exercise dumbbell_curl]

Feedback 모듈에서 feature를 추출하고, engine.py로 점수를 환산한다.
"""
import sys
import os
import json

# 상위 경로 추가 (Feedback 모듈 import 용)
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PARENT_DIR = os.path.dirname(SCRIPT_DIR)
sys.path.insert(0, os.path.join(PARENT_DIR, "Feedback"))

try:
    from label_curl_3d import (
        normalize_pts, angle_3d,
        classify_phase, count_reps, compute_features,
        SIDE,
    )
    from engine import load_profile, score_rep, score_set, calc_calories
except ImportError as e:
    print(f"[score_runner] WARNING: Feedback 모듈 로드 실패: {e}")
    print(f"[score_runner] Feedback/ 디렉토리에 label_curl_3d.py, engine.py가 필요합니다.")
    sys.exit(1)

PREFIX = "R" if SIDE == "Right" else "L"


def extract_features(input_json: str):
    """3D JSON에서 프레임별 feature, phase, rep_id 추출"""
    with open(input_json, "r", encoding="utf-8") as f:
        data = json.load(f)

    frames = data.get("frames", [])
    pts_seq = [normalize_pts(fr.get("pts", {})) for fr in frames]

    S, E, W = PREFIX + "Shoulder", PREFIX + "Elbow", PREFIX + "Wrist"
    angles = []
    for pts in pts_seq:
        if S in pts and E in pts and W in pts:
            angles.append(angle_3d(pts[S], pts[E], pts[W]))
        else:
            angles.append(None)

    phases = [classify_phase(a) for a in angles]
    rep_ids = count_reps(phases)

    # ref 자세 = 첫 EXT
    ref_idx = 0
    for i, ph in enumerate(phases):
        if ph == "EXT":
            ref_idx = i
            break
    ref_pts = pts_seq[ref_idx]

    all_feats = []
    for i in range(len(frames)):
        feats = compute_features(pts_seq[i], ref_pts, side=PREFIX)
        feats["elbow_angle"] = angles[i]
        all_feats.append(feats)

    return all_feats, phases, rep_ids, angles


def group_by_rep(all_feats, phases, rep_ids, angles):
    """rep_id별로 프레임을 그룹핑"""
    reps = {}
    for i in range(len(all_feats)):
        rid = rep_ids[i]
        if rid == 0:
            continue
        if rid not in reps:
            reps[rid] = {"feats": [], "phases": [], "angles": []}
        reps[rid]["feats"].append(all_feats[i])
        reps[rid]["phases"].append(phases[i])
        reps[rid]["angles"].append(angles[i])
    return reps


def main():
    if len(sys.argv) < 2:
        print("Usage: python score_runner.py <input_3d.json> [--exercise dumbbell_curl]")
        sys.exit(1)

    input_json = sys.argv[1]

    exercise = "dumbbell_curl"
    if "--exercise" in sys.argv:
        idx = sys.argv.index("--exercise")
        exercise = sys.argv[idx + 1]

    body_weight = 70.0  # 기본값
    if "--weight" in sys.argv:
        idx = sys.argv.index("--weight")
        body_weight = float(sys.argv[idx + 1])

    # 프로파일 로드
    profile_path = os.path.join(SCRIPT_DIR, "profiles", f"{exercise}.json")
    if not os.path.exists(profile_path):
        print(f"[ERROR] Profile not found: {profile_path}")
        sys.exit(1)
    profile = load_profile(profile_path)

    # Feature 추출
    all_feats, phases, rep_ids, angles = extract_features(input_json)

    # Rep별 그룹핑
    rep_groups = group_by_rep(all_feats, phases, rep_ids, angles)

    if not rep_groups:
        print("[WARN] Rep이 감지되지 않았습니다.")
        sys.exit(0)

    # Rep별 점수 계산
    rep_results = []
    for rid in sorted(rep_groups.keys()):
        rg = rep_groups[rid]
        valid_angles = [a for a in rg["angles"] if a is not None]
        mn = min(valid_angles) if valid_angles else None
        mx = max(valid_angles) if valid_angles else None

        result = score_rep(rg["feats"], rg["phases"], profile, min_angle=mn, max_angle=mx)
        result["rep_id"] = rid
        rep_results.append(result)

    # 세트 종합
    set_result = score_set(rep_results)

    # 칼로리 계산
    calorie_result = calc_calories(profile, set_result["rep_count"], body_weight)

    # 출력
    print("=" * 55)
    print(f"  {profile['display_name']} 점수 리포트")
    print("=" * 55)
    print()

    for i, r in enumerate(rep_results):
        cumul_kcal = calorie_result["kcal_per_rep"] * (i + 1)
        print(f"[Rep {r['rep_id']}] {r['score']}점  (누적 {cumul_kcal:.2f} kcal)")
        if r["feedback"]:
            for fb in r["feedback"]:
                print(f"  {fb}")
        else:
            print("  완벽한 자세!")
        print()

    print("-" * 55)
    for line in set_result["set_feedback"]:
        print(line)
    print(f"소모 칼로리: {calorie_result['total_kcal']:.2f} kcal "
          f"(체중 {body_weight}kg, MET {calorie_result['met']}, "
          f"약 {calorie_result['duration_sec']:.0f}초)")
    print()

    # JSON 결과도 저장
    out_dir = os.path.join(SCRIPT_DIR, "results")
    os.makedirs(out_dir, exist_ok=True)
    base = os.path.splitext(os.path.basename(input_json))[0]
    out_path = os.path.join(out_dir, f"{base}_score.json")

    output = {
        "exercise": exercise,
        "body_weight_kg": body_weight,
        "set_result": set_result,
        "calorie": calorie_result,
        "rep_results": rep_results,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"[OK] 결과 저장: {out_path}")


if __name__ == "__main__":
    main()
