"""
공통 점수 엔진.

종목에 관계없이:
  1. 프레임별 feature → 슬롯별 severity(0~1) 계산
  2. severity × weight 로 가중 감점
  3. 100점 - 감점 (최저 30점 보장)

종목별 차이는 profile JSON이 결정.
"""
import json
import os
from typing import Dict, List, Optional, Any

MIN_SCORE = 30.0
MAX_SCORE = 100.0


# =============================
# Profile 로드
# =============================
def load_profile(profile_path: str) -> Dict:
    with open(profile_path, "r", encoding="utf-8") as f:
        return json.load(f)


# =============================
# Severity 계산
# =============================
def compute_severity(
    value: Optional[float],
    threshold: Optional[float],
    direction: Optional[str],
    max_severity: float = 1.0,
) -> float:
    """
    0.0 = 완벽 (임계값 이내)
    1.0 = 최대 오류

    direction:
      "above" → value > threshold 일 때 오류 (예: drift > 10)
      "below" → value < threshold 일 때 오류 (예: wrist_angle < 155)
    """
    if value is None or threshold is None or direction is None:
        return 0.0

    if direction == "above":
        if value <= threshold:
            return 0.0
        excess = (value - threshold) / threshold
    elif direction == "below":
        if value >= threshold:
            return 0.0
        excess = (threshold - value) / threshold
    else:
        return 0.0

    severity = min(excess, max_severity)
    return severity


def compute_rom_severity(
    min_angle: Optional[float],
    max_angle: Optional[float],
    flex_bad: float = 80.0,
    ext_bad: float = 150.0,
) -> float:
    """ROM(가동범위) 전용 severity"""
    sev = 0.0
    if min_angle is not None and min_angle > flex_bad:
        sev += min((min_angle - flex_bad) / flex_bad, 0.5)
    if max_angle is not None and max_angle < ext_bad:
        sev += min((ext_bad - max_angle) / ext_bad, 0.5)
    return min(sev, 1.0)


# =============================
# Rep 점수 계산
# =============================
def score_rep(
    frames_features: List[Dict[str, Any]],
    frames_phases: List[str],
    profile: Dict,
    min_angle: Optional[float] = None,
    max_angle: Optional[float] = None,
) -> Dict:
    """
    한 rep의 프레임들로부터 점수를 계산.

    Returns:
        {
            "score": float,           # 최종 점수 (30~100)
            "slot_details": [         # 슬롯별 상세
                {"slot": 1, "label": "...", "severity": 0.3, "penalty": 10.5, ...},
                ...
            ],
            "feedback": [str, ...],   # 한국어 피드백
        }
    """
    slots = profile["slots"]
    slot_details = []
    total_penalty = 0.0

    for slot_cfg in slots:
        error_key = slot_cfg["error_key"]
        weight = slot_cfg["weight"]
        threshold = slot_cfg.get("threshold")
        direction = slot_cfg.get("direction")
        max_sev = slot_cfg.get("max_severity", 1.0)
        phase_filter = slot_cfg.get("phase_filter")

        # ROM은 별도 처리
        if error_key == "rom":
            rom_cfg = slot_cfg.get("rom_config", {})
            flex_bad = rom_cfg.get("flex_bad", 80.0)
            ext_bad = rom_cfg.get("ext_bad", 150.0)
            sev = compute_rom_severity(min_angle, max_angle, flex_bad, ext_bad)
        else:
            # phase_filter에 해당하는 프레임만 선택
            severities = []
            for feat, phase in zip(frames_features, frames_phases):
                if phase_filter and phase not in phase_filter:
                    continue
                val = feat.get(error_key)
                s = compute_severity(val, threshold, direction, max_sev)
                severities.append(s)

            sev = max(severities) if severities else 0.0

        penalty = sev * weight * (MAX_SCORE - MIN_SCORE)
        total_penalty += penalty

        slot_details.append({
            "slot": slot_cfg["slot"],
            "label": slot_cfg["label"],
            "error_key": error_key,
            "severity": round(sev, 4),
            "weight": weight,
            "penalty": round(penalty, 2),
        })

    score = max(MIN_SCORE, MAX_SCORE - total_penalty)

    # 피드백 생성
    feedback = []
    for sd in slot_details:
        if sd["severity"] > 0.01:
            slot_cfg = next(s for s in slots if s["slot"] == sd["slot"])
            feedback.append(
                f"[슬롯{sd['slot']}] {sd['label']}: "
                f"심각도 {sd['severity']:.0%}, 감점 {sd['penalty']:.1f}점 "
                f"- {slot_cfg['description']}"
            )

    return {
        "score": round(score, 1),
        "total_penalty": round(total_penalty, 2),
        "slot_details": slot_details,
        "feedback": feedback,
    }


# =============================
# 전체 세트 점수 (rep 평균)
# =============================
def calc_calories(profile: Dict, rep_count: int, body_weight_kg: float) -> Dict:
    """
    rep 수 기반 칼로리 계산.

    공식: kcal = MET × 체중(kg) × 시간(h)
    시간 = rep_count × seconds_per_rep / 3600
    """
    cal_cfg = profile.get("calorie", {})
    met = cal_cfg.get("met", 3.0)
    sec_per_rep = cal_cfg.get("seconds_per_rep", 3.0)

    duration_h = (rep_count * sec_per_rep) / 3600.0
    kcal = met * body_weight_kg * duration_h
    kcal_per_rep = met * body_weight_kg * (sec_per_rep / 3600.0)

    return {
        "total_kcal": round(kcal, 2),
        "kcal_per_rep": round(kcal_per_rep, 3),
        "met": met,
        "seconds_per_rep": sec_per_rep,
        "duration_sec": round(rep_count * sec_per_rep, 1),
    }


def score_set(rep_scores: List[Dict]) -> Dict:
    """
    rep별 점수를 종합.

    Returns:
        {
            "set_score": float,       # 세트 평균 점수
            "rep_count": int,
            "rep_scores": [float, ...],
            "worst_rep": int,         # 가장 낮은 rep 번호
            "best_rep": int,
            "set_feedback": [str, ...]
        }
    """
    if not rep_scores:
        return {"set_score": MAX_SCORE, "rep_count": 0, "rep_scores": [],
                "worst_rep": 0, "best_rep": 0, "set_feedback": ["감지된 rep이 없습니다."]}

    scores = [r["score"] for r in rep_scores]
    avg = sum(scores) / len(scores)

    worst_idx = scores.index(min(scores))
    best_idx = scores.index(max(scores))

    # 세트 전체에서 가장 많이 감점된 슬롯 찾기
    slot_penalties = {}
    for r in rep_scores:
        for sd in r["slot_details"]:
            key = sd["label"]
            slot_penalties[key] = slot_penalties.get(key, 0) + sd["penalty"]

    set_feedback = []
    set_feedback.append(f"세트 점수: {avg:.1f}점 ({len(scores)}회 평균)")
    set_feedback.append(f"최고 Rep {best_idx+1}: {scores[best_idx]:.1f}점 / 최저 Rep {worst_idx+1}: {scores[worst_idx]:.1f}점")

    if slot_penalties:
        worst_slot = max(slot_penalties, key=slot_penalties.get)
        set_feedback.append(f"가장 주의할 점: {worst_slot} (총 감점 {slot_penalties[worst_slot]:.1f})")

    return {
        "set_score": round(avg, 1),
        "rep_count": len(scores),
        "rep_scores": [round(s, 1) for s in scores],
        "worst_rep": worst_idx + 1,
        "best_rep": best_idx + 1,
        "set_feedback": set_feedback,
    }
