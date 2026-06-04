from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import sys
sys.path.append('../..')

from db.database import get_db
from ..schemas import WorkoutAnalysisReq, WorkoutAnalysisRes
from ..services.analysis_service import AnalysisService

router = APIRouter(prefix="/analysis", tags=["Analysis - 운동 분석"])


@router.post("/workout", response_model=WorkoutAnalysisRes)
async def analyze_workout(
    req: WorkoutAnalysisReq,
    db: Session = Depends(get_db)
):
    """
    운동 데이터 분석 (LLM 기반)

    사용자의 신체정보, 운동기록, 근활성도 데이터를 종합하여
    Gemini AI가 분석 리포트를 생성합니다.

    - **user_id**: 사용자 ID
    - **days**: 분석 기간 (기본 7일)
    """
    try:
        service = AnalysisService(db)
        result = await service.analyze_workout(req)
        return result
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"분석 실패: {str(e)}")


@router.get("/workout/{user_id}")
async def analyze_workout_get(
    user_id: int,
    days: int = 7,
    db: Session = Depends(get_db)
):
    """
    운동 데이터 분석 (GET 방식)

    - **user_id**: 사용자 ID
    - **days**: 분석 기간 (기본 7일)
    """
    try:
        req = WorkoutAnalysisReq(user_id=user_id, days=days)
        service = AnalysisService(db)
        result = await service.analyze_workout(req)
        return result
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"분석 실패: {str(e)}")


@router.get("/summary/{user_id}")
async def get_workout_summary(
    user_id: int,
    days: int = 7,
    db: Session = Depends(get_db)
):
    """
    운동 요약 (LLM 호출 없이 빠른 조회)

    - **user_id**: 사용자 ID
    - **days**: 분석 기간 (기본 7일)
    """
    try:
        service = AnalysisService(db)
        result = service.get_workout_summary(user_id, days)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"요약 조회 실패: {str(e)}")
