from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from typing import Optional

from db.database import get_db
from db.models import User
from dependencies import get_current_user
from schemas.llm_schemas import (
    RecommendationReq,
    RoutineRecommendationRes,
    QuickRecommendationRes,
    MuscleActivityRequest,
    MuscleActivityResponse
)
from services.recommendation_service import RecommendationService
from services.sensor_service import create_muscle_activity_log

# Optional JWT 인증 (토큰이 있으면 검증, 없으면 None)
oauth2_scheme_optional = OAuth2PasswordBearer(tokenUrl="api/v1/auth/google", auto_error=False)

router = APIRouter(
    prefix="/api/v1/llm",
    tags=["LLM - AI 운동 추천"]
)


@router.post("/recommend", response_model=RoutineRecommendationRes)
async def recommend_routine(
    req: RecommendationReq,
    db: Session = Depends(get_db)
):
    """
    AI 맞춤 운동 루틴 추천 (Gemini LLM 기반)

    사용자의 신체정보, 운동기록을 종합하여
    Gemini AI가 맞춤 운동 루틴을 추천합니다.

    - **user_id**: 사용자 ID
    - **goal**: 운동 목표 (선택, 예: "하체 강화", "체지방 감량")
    """
    try:
        service = RecommendationService(db)
        result = await service.recommend_routine(req)
        return result
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"추천 생성 실패: {str(e)}")


@router.get("/recommend/{user_id}", response_model=RoutineRecommendationRes)
async def recommend_routine_get(
    user_id: int,
    goal: str = None,
    db: Session = Depends(get_db)
):
    """
    AI 맞춤 운동 루틴 추천 (GET 방식)

    - **user_id**: 사용자 ID
    - **goal**: 운동 목표 (선택)
    """
    try:
        req = RecommendationReq(user_id=user_id, goal=goal)
        service = RecommendationService(db)
        result = await service.recommend_routine(req)
        return result
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"추천 생성 실패: {str(e)}")


@router.get("/quick/{user_id}", response_model=QuickRecommendationRes)
async def quick_recommendation(
    user_id: int,
    db: Session = Depends(get_db)
):
    """
    빠른 운동 추천 (LLM 호출 없이 규칙 기반)

    최근 운동 기록을 분석하여 부족한 부위를 즉시 추천합니다.
    LLM 호출이 없어 응답이 빠릅니다.

    - **user_id**: 사용자 ID
    """
    try:
        service = RecommendationService(db)
        result = service.get_quick_recommendation(user_id)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"추천 조회 실패: {str(e)}")


@router.get("/stats/{user_id}")
async def get_workout_stats(
    user_id: int,
    days: int = 14,
    db: Session = Depends(get_db)
):
    """
    운동 통계 데이터 조회 (차트용)

    최근 N일간의 운동 기록을 날짜별로 집계하여 반환합니다.
    프론트엔드 차트 렌더링에 사용됩니다.

    - **user_id**: 사용자 ID
    - **days**: 조회 기간 (기본 14일)
    """
    try:
        service = RecommendationService(db)
        result = service.get_workout_stats_for_chart(user_id, days)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"통계 조회 실패: {str(e)}")


# ==========================================
# AI 모델 -> 백엔드 근활성도 저장 API (JWT 인증 버전)
# NOTE: 비인증 POST /exercise/muscle-activity 는 LLM_Reasoning_Ability/routers/exercise_router.py 에서 처리
# ==========================================
@router.post(
    "/exercise/muscle-activity/auth",
    response_model=MuscleActivityResponse,
    status_code=status.HTTP_201_CREATED,
    summary="근활성도 데이터 저장 (JWT 인증)",
    tags=["AI Model Integration"]
)
def save_muscle_activity_with_auth(
    request: MuscleActivityRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    JWT 토큰 인증 기반 근활성도 데이터 저장 (보안 강화 버전)

    **Authorization**: Bearer Token 필수

    **Request Body**:
    - **sports_id**: 운동 종목 ID (필수) - 1=SideLunge, 2=DumbbellCurl, 3=Squat
    - **muscle_activity**: 근활성도 (0-100, 필수)
    - **accuracy_score**: 자세 정확도 (0-100, 선택)
    - **set_count**: 세트 번호 (선택, 기본값 1)
    - **count**: 반복 횟수 (선택, 기본값 1)

    **Note**: user_id는 JWT 토큰에서 자동 추출됩니다.

    **Returns**:
    - **success**: 저장 성공 여부
    - **message**: 결과 메시지
    - **health_log_id**: 생성된 HealthLog ID
    """
    return create_muscle_activity_log(db, request, user_id=current_user.user_id)
