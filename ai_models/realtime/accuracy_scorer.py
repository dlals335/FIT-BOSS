"""
자세 정확도 수치화 모듈

오류 유형(flags)을 0~100점 사이의 정수 점수로 변환합니다.
- 정상 자세: 100점
- 오류 발생 시: 해당 오류의 가중치만큼 감점
- 최소 점수: 0점
"""

from typing import Dict, Optional
from config import EXERCISE_CONFIG


class AccuracyScorer:
    """
    자세 정확도 점수 계산기

    사용법:
        scorer = AccuracyScorer("squat")
        score = scorer.calculate_score(flags)
    """

    def __init__(self, exercise_type: str):
        """
        Args:
            exercise_type: "squat", "dumbbell_curl", "side_lunge" 중 하나
        """
        if exercise_type not in EXERCISE_CONFIG:
            raise ValueError(f"Unknown exercise type: {exercise_type}")

        self.exercise_type = exercise_type
        self.config = EXERCISE_CONFIG[exercise_type]
        self.error_weights = self.config["error_weights"]

    def calculate_score(self, flags: Dict[str, Optional[bool]]) -> int:
        """
        오류 플래그를 기반으로 정확도 점수 계산

        Args:
            flags: 오류 플래그 딕셔너리
                   - True: 정상 (해당 항목 통과)
                   - False: 오류 발생 (감점)
                   - None: 판단 불가 (감점 없음)

        Returns:
            0~100 사이의 정수 점수

        예시 (스쿼트):
            flags = {
                "torso_upright": True,      # 정상 → 감점 없음
                "back_not_rounded": False,  # 오류 → -15점
                "knee_tracking": False,     # 오류 → -15점
                ...
            }
            결과: 100 - 15 - 15 = 70점
        """
        score = 100

        for flag_name, is_ok in flags.items():
            # 오류 발생 시 (False일 때) 감점
            if is_ok is False:
                weight = self.error_weights.get(flag_name, 0)
                score -= weight

        # 최소 0점, 최대 100점
        return max(0, min(100, score))

    def get_error_details(self, flags: Dict[str, Optional[bool]]) -> Dict[str, int]:
        """
        감점된 항목과 감점 점수 반환 (디버깅용)

        Returns:
            {오류_항목: 감점_점수} 딕셔너리
        """
        deductions = {}

        for flag_name, is_ok in flags.items():
            if is_ok is False:
                weight = self.error_weights.get(flag_name, 0)
                if weight > 0:
                    deductions[flag_name] = weight

        return deductions


# ============================================================
# 운동별 특화 스코어러
# ============================================================

class SquatAccuracyScorer(AccuracyScorer):
    """스쿼트 전용 정확도 스코어러"""

    def __init__(self):
        super().__init__("squat")

    def calculate_from_features(self, feats: dict, flags: dict, phase: str) -> int:
        """
        스쿼트 피처와 플래그에서 점수 계산

        Args:
            feats: compute_features() 결과
            flags: compute_flags() 결과
            phase: 현재 Phase (READY, DOWN, BOTTOM, UP)

        Returns:
            정확도 점수 (0-100)
        """
        # Phase에 따른 플래그 필터링
        active_flags = {}

        if phase in ("DOWN", "BOTTOM", "UP"):
            # 이 Phase에서만 체크하는 항목들
            active_flags["torso_upright"] = flags.get("torso_upright")
            active_flags["back_not_rounded"] = flags.get("back_not_rounded")
            active_flags["back_not_hyperextended"] = flags.get("back_not_hyperextended")
            active_flags["hip_not_too_back"] = flags.get("hip_not_too_back")
            active_flags["feet_grounded"] = flags.get("feet_grounded")

        if phase in ("UP", "BOTTOM"):
            active_flags["knee_tracking"] = flags.get("knee_tracking")

        if phase == "READY":
            # READY 상태에서는 기본 자세만 체크 (감점 없음)
            return 100

        return self.calculate_score(active_flags)


class DumbbellCurlAccuracyScorer(AccuracyScorer):
    """덤벨컬 전용 정확도 스코어러"""

    def __init__(self):
        super().__init__("dumbbell_curl")

    def calculate_from_features(self, feats: dict, flags: dict, phase: str) -> int:
        """
        덤벨컬 피처와 플래그에서 점수 계산

        Args:
            feats: compute_features() 결과
            flags: compute_flags() 결과
            phase: 현재 Phase (EXT, CURL, MID)

        Returns:
            정확도 점수 (0-100)
        """
        active_flags = {}

        if phase in ("CURL", "MID"):
            # 컬 동작 중에만 체크
            active_flags["spine_neutral"] = flags.get("spine_neutral")
            active_flags["elbow_fixed"] = flags.get("elbow_fixed")
            active_flags["no_shrug"] = flags.get("no_shrug")

        active_flags["wrist_neutral"] = flags.get("wrist_neutral")

        if phase == "EXT":
            # 이완 상태에서는 ROM만 체크
            active_flags["rom_ok"] = flags.get("rom_ok")
            return self.calculate_score(active_flags)

        return self.calculate_score(active_flags)


class SideLungeAccuracyScorer(AccuracyScorer):
    """사이드런지 전용 정확도 스코어러"""

    def __init__(self):
        super().__init__("side_lunge")

    def calculate_from_features(self, feats: dict, flags: dict, phase: str) -> int:
        """
        사이드런지 피처와 플래그에서 점수 계산

        Args:
            feats: compute_features() 결과
            flags: compute_flags() 결과
            phase: 현재 Phase (START, BOTTOM, MID)

        Returns:
            정확도 점수 (0-100)
        """
        active_flags = {}

        if phase in ("BOTTOM", "MID"):
            active_flags["torso_upright"] = flags.get("torso_upright")
            active_flags["knee_safe"] = flags.get("knee_safe")

        active_flags["pelvis_stable"] = flags.get("pelvis_stable")

        if phase == "BOTTOM":
            active_flags["opposite_leg_straight"] = flags.get("opposite_leg_straight")
            active_flags["heel_grounded"] = flags.get("heel_grounded")
            active_flags["rom_ok"] = flags.get("rom_ok")

        if phase == "START":
            return 100

        return self.calculate_score(active_flags)


# ============================================================
# 팩토리 함수
# ============================================================

def get_accuracy_scorer(exercise_type: str) -> AccuracyScorer:
    """
    운동 유형에 맞는 스코어러 반환

    Args:
        exercise_type: "squat", "dumbbell_curl", "side_lunge"

    Returns:
        해당 운동 전용 AccuracyScorer
    """
    scorers = {
        "squat": SquatAccuracyScorer,
        "dumbbell_curl": DumbbellCurlAccuracyScorer,
        "side_lunge": SideLungeAccuracyScorer,
    }

    if exercise_type not in scorers:
        raise ValueError(f"Unknown exercise type: {exercise_type}")

    return scorers[exercise_type]()


# ============================================================
# 테스트 코드
# ============================================================

if __name__ == "__main__":
    # 스쿼트 테스트
    print("=" * 50)
    print("스쿼트 정확도 테스트")
    print("=" * 50)

    scorer = get_accuracy_scorer("squat")

    # 테스트 케이스 1: 완벽한 자세
    flags_perfect = {
        "torso_upright": True,
        "back_not_rounded": True,
        "back_not_hyperextended": True,
        "hip_not_too_back": True,
        "feet_grounded": True,
        "knee_tracking": True,
    }
    score = scorer.calculate_from_features({}, flags_perfect, "BOTTOM")
    print(f"완벽한 자세: {score}점")

    # 테스트 케이스 2: 허리 꺾임 + 무릎 모임
    flags_errors = {
        "torso_upright": True,
        "back_not_rounded": False,  # 오류! -15점
        "back_not_hyperextended": True,
        "hip_not_too_back": True,
        "feet_grounded": True,
        "knee_tracking": False,     # 오류! -15점
    }
    score = scorer.calculate_from_features({}, flags_errors, "BOTTOM")
    details = scorer.get_error_details(flags_errors)
    print(f"오류 있는 자세: {score}점")
    print(f"감점 내역: {details}")

    # 테스트 케이스 3: 모든 오류
    flags_all_errors = {k: False for k in flags_perfect.keys()}
    score = scorer.calculate_from_features({}, flags_all_errors, "BOTTOM")
    print(f"모든 오류: {score}점")
