from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import Optional

# [필수] 프로젝트 구조에 맞는 의존성 가져오기
from db.database import get_db          # DB 세션 의존성 (경로 확인 필요)
from dependencies import get_current_user  # 현재 로그인 유저 가져오기 (경로 확인 필요)
from db.models import GameLog, User           # User 모델

# [우리가 만든 것들]
from schemas.rank_schemas import RankResponse
from services.rank_service import rank_service

router = APIRouter(prefix="/api/v1/game")

@router.get("/weekly", response_model=RankResponse)
def get_weekly_ranking(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    # 주간 랭킹 조회 API
    - 이번 주(월~일) 데이터 기준
    - 1~100위 리더보드 + 내 랭킹 정보 반환
    """
    # 서비스 로직 호출 (로그인한 유저의 ID를 넘겨서 '내 등수'도 계산)
    return rank_service.get_weekly_ranking(db, current_user.user_id)

@router.post("/reset-weekly")
def reset_weekly_ranking(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    [관리자용] 이번 주 게임 로그의 점수를 0으로 초기화합니다.
    인증 필수 - 로그인된 사용자만 호출 가능
    """
    from datetime import datetime, timedelta

    try:
        # 이번 주 월요일 00:00 계산
        today = datetime.now()
        start_of_week = today - timedelta(days=today.weekday())
        start_of_week = start_of_week.replace(hour=0, minute=0, second=0, microsecond=0)

        # 이번 주 데이터만 초기화 (전체 기록 보존)
        db.query(GameLog).filter(
            GameLog.played_at >= start_of_week
        ).update({
            GameLog.score: 0,
            GameLog.is_clear: False
        })
        db.commit()
        return {"status": "success", "message": "이번 주 랭킹이 초기화되었습니다."}

    except Exception as e:
        db.rollback()
        return {"status": "error", "message": str(e)}