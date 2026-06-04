"""
Fit-Boss 실시간 운동 추론 모듈

Components:
- config.py: 시연용 설정 (BASE_DAMAGE, REPS_PER_SET 등)
- accuracy_scorer.py: 자세 정확도 수치화 (오류 플래그 → 0-100점)
- realtime_exercise_runner.py: 통합 실행 스크립트

Usage:
    python realtime_exercise_runner.py --exercise squat --user_id 1
"""

from .config import (
    BASE_DAMAGE,
    REPS_PER_SET,
    EXERCISE_CONFIG,
)
from .accuracy_scorer import (
    AccuracyScorer,
    get_accuracy_scorer,
)
