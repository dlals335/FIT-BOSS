from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import Optional

import sys
sys.path.append('../..')

from db.database import get_db
from ..schemas import RecommendationReq, RoutineRecommendationRes
from ..services.recommendation_service import RecommendationService

router = APIRouter(prefix="/recommendation", tags=["Recommendation - 루틴 추천"])


@router.post("/routine", response_model=RoutineRecommendationRes)
async def recommend_routine(
    req: RecommendationReq,
    db: Session = Depends(get_db)
):
    """
    맞춤 운동 루틴 추천 (LLM 기반)

    사용자의 신체정보, 운동기록, 근활성도 데이터를 분석하여
    Gemini AI가 개인화된 운동 루틴을 추천합니다.

    - **user_id**: 사용자 ID
    - **goal**: 운동 목표 (선택, 예: "하체 강화", "체중 감량")
    """
    try:
        service = RecommendationService(db)
        result = await service.recommend_routine(req)
        return result
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"추천 생성 실패: {str(e)}")


@router.get("/routine/{user_id}")
async def recommend_routine_get(
    user_id: int,
    goal: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    맞춤 운동 루틴 추천 (GET 방식)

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


@router.get("/quick/{user_id}")
async def get_quick_recommendation(
    user_id: int,
    db: Session = Depends(get_db)
):
    """
    빠른 추천 (LLM 호출 없이 규칙 기반)

    최근 운동 기록과 근활성도 데이터를 기반으로
    부족한 부위와 약한 근육을 빠르게 분석합니다.

    - **user_id**: 사용자 ID
    """
    try:
        service = RecommendationService(db)
        result = service.get_quick_recommendation(user_id)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"빠른 추천 실패: {str(e)}")


@router.get("/next-exercise/{user_id}")
async def get_next_exercise(
    user_id: int,
    db: Session = Depends(get_db)
):
    """
    다음 운동 제안

    최근 운동 패턴을 분석하여 다음에 해야 할 운동을 제안합니다.

    - **user_id**: 사용자 ID
    """
    try:
        service = RecommendationService(db)
        quick = service.get_quick_recommendation(user_id)

        return {
            "user_id": user_id,
            "suggested_focus": quick.get("recommended_focus"),
            "reason": quick.get("reason"),
            "weak_muscles": quick.get("weak_muscles", []),
            "message": quick.get("suggestion")
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"제안 생성 실패: {str(e)}")
