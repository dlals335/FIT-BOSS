from pydantic import BaseModel, Field
from typing import Optional, Dict, List, Any
from datetime import datetime


# ==========================================
# 근활성도 관련 스키마
# ==========================================
class MuscleActivityReq(BaseModel):
    """근활성도 저장 요청"""
    user_id: int
    sports_id: int
    health_log_id: Optional[int] = None
    muscle_activity: int = Field(
        ...,
        description="EMG 평균값 (0-100)",
        example=45
    )


class MuscleActivityRes(BaseModel):
    """근활성도 저장 응답"""
    success: bool
    message: str
    health_log_id: Optional[int] = None


# ==========================================
# 운동 분석 관련 스키마
# ==========================================
class WorkoutAnalysisReq(BaseModel):
    """운동 분석 요청"""
    user_id: int
    days: int = Field(default=7, description="분석 기간 (일)")


class MuscleAnalysis(BaseModel):
    """근육별 분석 결과"""
    muscle_name: str
    avg_activity: float
    trend: str  # "improving", "stable", "declining"
    recommendation: str


class WorkoutAnalysisRes(BaseModel):
    """운동 분석 응답"""
    user_id: int
    analysis_period: str
    total_workouts: int
    total_calories: float
    muscle_analysis: List[MuscleAnalysis]
    strengths: List[str]
    weaknesses: List[str]
    overall_assessment: str
    generated_at: datetime


# ==========================================
# 루틴 추천 관련 스키마
# ==========================================
class RecommendationReq(BaseModel):
    """루틴 추천 요청"""
    user_id: int
    goal: Optional[str] = Field(
        default=None,
        description="운동 목표",
        example="하체 강화"
    )


class ExerciseRecommendation(BaseModel):
    """운동 추천 항목"""
    exercise_name: str
    target_muscle: str
    sets: int
    reps: int
    reason: str


class RoutineRecommendationRes(BaseModel):
    """루틴 추천 응답"""
    user_id: int
    recommended_exercises: List[ExerciseRecommendation]
    focus_area: str
    reasoning: str
    next_workout_suggestion: str
    generated_at: datetime


# ==========================================
# LLM 내부 요청/응답 스키마
# ==========================================
class GeminiRequest(BaseModel):
    """Gemini API 요청 형식"""
    contents: List[Dict[str, Any]]
    generationConfig: Optional[Dict[str, Any]] = None


class GeminiResponse(BaseModel):
    """Gemini API 응답 형식"""
    candidates: List[Dict[str, Any]]
    usageMetadata: Optional[Dict[str, Any]] = None
