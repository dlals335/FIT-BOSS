from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import sys
sys.path.append('../..')

from db.database import get_db
from ..schemas import MuscleActivityReq, MuscleActivityRes
from ..services.muscle_activity_service import MuscleActivityService

router = APIRouter(prefix="/exercise", tags=["Exercise - 근활성도"])


@router.post("/muscle-activity", response_model=MuscleActivityRes)
async def save_muscle_activity(
    req: MuscleActivityReq,
    db: Session = Depends(get_db)
):
    """
    근활성도 데이터 저장

    AI 모델에서 추론한 근활성도(EMG) 데이터를 저장합니다.

    - **user_id**: 사용자 ID
    - **sports_id**: 운동 종목 ID (1: 스쿼트, 2: 사이드런지, 3: 덤벨컬)
    - **health_log_id**: 기존 건강 로그 ID (선택, 없으면 새로 생성)
    - **muscle_activity**: EMG 평균값 (0-100 정수)
    """
    service = MuscleActivityService(db)
    result = service.save_muscle_activity(req)

    if not result.success:
        raise HTTPException(status_code=400, detail=result.message)

    return result


@router.get("/muscle-activity/{user_id}")
async def get_muscle_activities(
    user_id: int,
    days: int = 7,
    db: Session = Depends(get_db)
):
    """
    사용자의 근활성도 기록 조회

    - **user_id**: 사용자 ID
    - **days**: 조회 기간 (기본 7일)
    """
    service = MuscleActivityService(db)
    activities = service.get_muscle_activities_by_user(user_id, days)

    return {
        "user_id": user_id,
        "period_days": days,
        "count": len(activities),
        "activities": activities
    }


@router.get("/muscle-stats/{user_id}")
async def get_muscle_stats(
    user_id: int,
    days: int = 7,
    db: Session = Depends(get_db)
):
    """
    사용자의 근활성도 통계 조회

    - **user_id**: 사용자 ID
    - **days**: 분석 기간 (기본 7일)
    """
    service = MuscleActivityService(db)
    stats = service.calculate_muscle_stats(user_id, days)

    return {
        "user_id": user_id,
        "period_days": days,
        **stats
    }
