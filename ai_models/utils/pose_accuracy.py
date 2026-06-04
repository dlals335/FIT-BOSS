"""
자세 정확도 계산 모듈

5가지 오류 유형을 기반으로 0~100점 사이의 정확도 점수를 계산합니다.

오류 유형 및 감점:
- spine_tilt (상체 반동): -35점
- elbow_drift (팔꿈치 흔들림): -25점
- shoulder_hike (어깨 올라감): -20점
- wrist_angle (손목 꺾임): -12점
- rom (가동 범위 부족): -8점

사용법:
    from utils.pose_accuracy import PoseAccuracyCalculator

    calculator = PoseAccuracyCalculator()
    accuracy = calculator.calculate(features, phase='CURL')
"""
from dataclasses import dataclass
from typing import Dict, Optional, List, Tuple

# ========== 오류 감점 가중치 ==========
ERROR_PENALTIES = {
    "spine_tilt": 35,      # 상체 반동
    "elbow_drift": 25,     # 팔꿈치 흔들림
    "shoulder_hike": 20,   # 어깨 올라감
    "wrist_angle": 12,     # 손목 꺾임
    "rom": 8,              # 가동 범위 부족
}

# ========== 오류 임계값 (덤벨컬 기준) ==========
THRESHOLDS = {
    "spine_tilt_max": 15.0,        # 상체 기울기 최대 허용 (도)
    "elbow_drift_max": 0.08,       # 팔꿈치 이동 최대 허용 (정규화)
    "shoulder_hike_max": 0.05,     # 어깨 상승 최대 허용 (정규화)
    "wrist_angle_min": 155.0,      # 손목 각도 최소 허용 (도)
    "rom_max_flex": 50.0,          # 수축 시 최대 각도 (이상이면 감점)
    "rom_max_ext": 150.0,          # 이완 시 최소 각도 (이하면 감점)
}


@dataclass
class AccuracyResult:
    """정확도 계산 결과"""
    score: int                          # 최종 점수 (0-100)
    penalties: Dict[str, int]           # 각 오류별 감점
    errors: List[str]                   # 감지된 오류 목록
    feedback: List[str]                 # 한국어 피드백 메시지


class PoseAccuracyCalculator:
    """
    자세 정확도 계산기

    실시간으로 자세 피처를 받아 정확도를 계산합니다.
    """

    # 오류별 한국어 피드백 메시지
    ERROR_MESSAGES = {
        "spine_tilt": "상체가 뒤로 젖혀지며 반동을 사용합니다.",
        "elbow_drift": "팔꿈치가 고정되지 않고 앞뒤로 움직입니다.",
        "shoulder_hike": "무게를 들 때 어깨가 올라갑니다.",
        "wrist_angle": "손목이 중립을 벗어나 꺾여 있습니다.",
        "rom": "팔을 끝까지 접거나 펴지 않습니다.",
    }

    def __init__(self, thresholds: Optional[Dict] = None):
        """
        Args:
            thresholds: 커스텀 임계값 (None이면 기본값 사용)
        """
        self.thresholds = thresholds or THRESHOLDS.copy()

    def calculate(
        self,
        features: Dict,
        phase: str = "CURL",
        elbow_angle: Optional[float] = None
    ) -> AccuracyResult:
        """
        자세 정확도 계산

        Args:
            features: 자세 피처 딕셔너리
                - spine_tilt: 상체 기울기 (도)
                - elbow_drift: 팔꿈치 이동량 (정규화)
                - shoulder_hike: 어깨 상승량 (정규화)
                - wrist_angle: 손목 각도 (도)
            phase: 운동 단계 ("EXT", "CURL", "MID")
            elbow_angle: 팔꿈치 각도 (ROM 체크용)

        Returns:
            AccuracyResult: 정확도 결과
        """
        score = 100
        penalties = {}
        errors = []
        feedback = []

        # 1. 상체 반동 (spine_tilt) - CURL 단계에서만 체크
        spine_tilt = features.get("spine_tilt")
        if spine_tilt is not None and phase == "CURL":
            if spine_tilt > self.thresholds["spine_tilt_max"]:
                penalties["spine_tilt"] = ERROR_PENALTIES["spine_tilt"]
                errors.append("spine_tilt")
                feedback.append(self.ERROR_MESSAGES["spine_tilt"])

        # 2. 팔꿈치 흔들림 (elbow_drift)
        elbow_drift = features.get("elbow_drift")
        if elbow_drift is not None:
            if elbow_drift > self.thresholds["elbow_drift_max"]:
                penalties["elbow_drift"] = ERROR_PENALTIES["elbow_drift"]
                errors.append("elbow_drift")
                feedback.append(self.ERROR_MESSAGES["elbow_drift"])

        # 3. 어깨 올라감 (shoulder_hike)
        shoulder_hike = features.get("shoulder_hike")
        if shoulder_hike is not None:
            if shoulder_hike > self.thresholds["shoulder_hike_max"]:
                penalties["shoulder_hike"] = ERROR_PENALTIES["shoulder_hike"]
                errors.append("shoulder_hike")
                feedback.append(self.ERROR_MESSAGES["shoulder_hike"])

        # 4. 손목 꺾임 (wrist_angle)
        wrist_angle = features.get("wrist_angle")
        if wrist_angle is not None:
            if wrist_angle < self.thresholds["wrist_angle_min"]:
                penalties["wrist_angle"] = ERROR_PENALTIES["wrist_angle"]
                errors.append("wrist_angle")
                feedback.append(self.ERROR_MESSAGES["wrist_angle"])

        # 5. 가동 범위 부족 (ROM) - elbow_angle로 체크
        if elbow_angle is not None:
            rom_error = False
            if phase == "CURL" and elbow_angle > self.thresholds["rom_max_flex"]:
                rom_error = True
            if phase == "EXT" and elbow_angle < self.thresholds["rom_max_ext"]:
                rom_error = True

            if rom_error:
                penalties["rom"] = ERROR_PENALTIES["rom"]
                errors.append("rom")
                feedback.append(self.ERROR_MESSAGES["rom"])

        # 최종 점수 계산 (감점 적용)
        total_penalty = sum(penalties.values())
        score = max(0, 100 - total_penalty)

        return AccuracyResult(
            score=score,
            penalties=penalties,
            errors=errors,
            feedback=feedback
        )

    def calculate_rep_accuracy(
        self,
        frame_accuracies: List[int]
    ) -> Tuple[int, int, int]:
        """
        Rep(반복) 단위 정확도 계산

        Args:
            frame_accuracies: 프레임별 정확도 리스트

        Returns:
            (평균 정확도, 최고 정확도, 최저 정확도)
        """
        if not frame_accuracies:
            return (100, 100, 100)

        avg = sum(frame_accuracies) // len(frame_accuracies)
        max_acc = max(frame_accuracies)
        min_acc = min(frame_accuracies)

        return (avg, max_acc, min_acc)

    def calculate_set_accuracy(
        self,
        rep_accuracies: List[int],
        use_max: bool = True
    ) -> int:
        """
        세트 단위 정확도 계산

        Args:
            rep_accuracies: Rep별 정확도 리스트
            use_max: True면 각 Rep의 최고 정확도 사용, False면 평균 사용

        Returns:
            세트 평균 정확도
        """
        if not rep_accuracies:
            return 100

        return sum(rep_accuracies) // len(rep_accuracies)


# ========== 덤벨컬 전용 계산기 ==========
class DumbbellCurlAccuracyCalculator(PoseAccuracyCalculator):
    """
    덤벨컬 전용 자세 정확도 계산기

    3D 관절 좌표에서 직접 피처를 추출하여 정확도를 계산합니다.
    """

    def __init__(self):
        super().__init__()
        self.ref_pts = None  # 기준 자세 (EXT 상태)

    def set_reference(self, pts: Dict):
        """기준 자세 설정 (팔을 편 상태)"""
        self.ref_pts = pts.copy()

    def calculate_from_joints(
        self,
        joints: Dict,
        elbow_angle: float,
        phase: str = "CURL",
        side: str = "R"
    ) -> AccuracyResult:
        """
        관절 좌표에서 직접 정확도 계산

        Args:
            joints: 관절 좌표 딕셔너리 (L_Shoulder, R_Shoulder, etc.)
            elbow_angle: 현재 팔꿈치 각도
            phase: 운동 단계
            side: 측정 팔 ("L" 또는 "R")
        """
        import numpy as np

        # 필요한 관절 추출
        shoulder = joints.get(f'{side}_Shoulder')
        elbow = joints.get(f'{side}_Elbow')
        wrist = joints.get(f'{side}_Wrist')
        hip = joints.get(f'{side}_Hip')

        if shoulder is None or elbow is None or wrist is None:
            return AccuracyResult(score=100, penalties={}, errors=[], feedback=[])

        features = {}

        # 1. 상체 기울기 (spine_tilt)
        if hip is not None:
            spine_vec = shoulder - hip
            vertical = np.array([0, -1, 0])  # Y축 위쪽
            cos_angle = np.dot(spine_vec, vertical) / (np.linalg.norm(spine_vec) + 1e-8)
            spine_tilt = np.degrees(np.arccos(np.clip(cos_angle, -1, 1)))
            features["spine_tilt"] = abs(spine_tilt - 180) if spine_tilt > 90 else spine_tilt

        # 2. 팔꿈치 이동 (elbow_drift) - 기준 자세 대비
        if self.ref_pts and f'{side}_Elbow' in self.ref_pts:
            ref_elbow = self.ref_pts[f'{side}_Elbow']
            shoulder_width = np.linalg.norm(
                joints.get('R_Shoulder', np.zeros(3)) - joints.get('L_Shoulder', np.zeros(3))
            )
            elbow_drift = np.linalg.norm(elbow - ref_elbow) / (shoulder_width + 1e-8)
            features["elbow_drift"] = elbow_drift

        # 3. 어깨 상승 (shoulder_hike) - 기준 자세 대비
        if self.ref_pts and f'{side}_Shoulder' in self.ref_pts:
            ref_shoulder = self.ref_pts[f'{side}_Shoulder']
            shoulder_width = np.linalg.norm(
                joints.get('R_Shoulder', np.zeros(3)) - joints.get('L_Shoulder', np.zeros(3))
            )
            # Y축 상승량만 체크 (3D 좌표계에서 Y가 상하)
            shoulder_hike = (ref_shoulder[1] - shoulder[1]) / (shoulder_width + 1e-8)
            features["shoulder_hike"] = max(0, shoulder_hike)

        # 4. 손목 각도 (wrist_angle)
        forearm_vec = wrist - elbow
        # 손목 중립 체크 (간단히 전완 방향과 수직 비교)
        vertical = np.array([0, -1, 0])
        wrist_angle = np.degrees(np.arccos(
            np.clip(np.dot(forearm_vec, vertical) / (np.linalg.norm(forearm_vec) + 1e-8), -1, 1)
        ))
        features["wrist_angle"] = wrist_angle

        return self.calculate(features, phase, elbow_angle)


# ========== 간단한 테스트 ==========
if __name__ == "__main__":
    print("=" * 50)
    print("자세 정확도 계산 테스트")
    print("=" * 50)

    calculator = PoseAccuracyCalculator()

    # 테스트 1: 완벽한 자세
    result = calculator.calculate({
        "spine_tilt": 5.0,
        "elbow_drift": 0.02,
        "shoulder_hike": 0.01,
        "wrist_angle": 170.0,
    }, phase="CURL", elbow_angle=45.0)

    print(f"\n[테스트 1] 완벽한 자세")
    print(f"  점수: {result.score}")
    print(f"  오류: {result.errors}")

    # 테스트 2: 상체 반동 + 팔꿈치 흔들림
    result = calculator.calculate({
        "spine_tilt": 20.0,    # 임계값 초과
        "elbow_drift": 0.15,   # 임계값 초과
        "shoulder_hike": 0.01,
        "wrist_angle": 170.0,
    }, phase="CURL", elbow_angle=45.0)

    print(f"\n[테스트 2] 상체 반동 + 팔꿈치 흔들림")
    print(f"  점수: {result.score}")
    print(f"  감점: {result.penalties}")
    print(f"  피드백: {result.feedback}")

    # 테스트 3: 모든 오류
    result = calculator.calculate({
        "spine_tilt": 25.0,
        "elbow_drift": 0.15,
        "shoulder_hike": 0.10,
        "wrist_angle": 140.0,
    }, phase="CURL", elbow_angle=80.0)  # ROM 부족

    print(f"\n[테스트 3] 모든 오류")
    print(f"  점수: {result.score}")
    print(f"  감점 합계: {sum(result.penalties.values())}")
    print(f"  오류 개수: {len(result.errors)}")
