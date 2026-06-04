from sqlalchemy.orm import Session
from sqlalchemy import func, desc
from datetime import datetime, timedelta, time
from typing import List

# [필수] 우리가 만든 모델과 스키마 가져오기
# (models 패키지 경로는 프로젝트 상황에 맞게 확인해주세요)
from db.models import GameLog  
from db.models import User
from schemas.rank_schemas import RankResponse

class RankService:
    
    # ---------------------------------------------------------
    # [Helper] 주간 기간 계산 함수 (내부적으로 사용)
    # ---------------------------------------------------------
    def _get_week_range(self):
        today = datetime.now()
        # 오늘 요일(0=월, 6=일)을 빼서 이번 주 월요일을 구함
        start_of_week = today - timedelta(days=today.weekday()) 
        start_of_week = datetime.combine(start_of_week, time.min) # 월요일 00:00:00
        
        # 월요일 + 6일 = 일요일
        end_of_week = start_of_week + timedelta(days=6) 
        end_of_week = datetime.combine(end_of_week, time.max) # 일요일 23:59:59
        
        return start_of_week, end_of_week

    # ---------------------------------------------------------
    # [Main] 주간 랭킹 조회 로직
    # ---------------------------------------------------------
    def get_weekly_ranking(self, db: Session, current_user_id) -> dict:
        start_date, end_date = self._get_week_range()

        # 1. [Subquery] 이번 주, 유저별 '최고 점수' 그룹핑
        # SELECT user_id, MAX(score) as max_score FROM game_logs ... GROUP BY user_id
        subquery = (
            db.query(
                GameLog.user_id,
                func.max(GameLog.score).label("max_score")
            )
            .filter(GameLog.played_at >= start_date, GameLog.played_at <= end_date)
            .group_by(GameLog.user_id)
            .subquery()
        )

        # 2. [Main Query] 점수 높은 순으로 정렬 + 유저 이름 조인 (TOP 100)
        top_ranks = (
            db.query(User.name, subquery.c.user_id, subquery.c.max_score)
            .join(User, User.user_id == subquery.c.user_id)
            .order_by(desc(subquery.c.max_score))
            .limit(100)
            .all()
        )

        # 3. 데이터 가공 (리스트 만들기)
        leaderboard_list = []
        my_rank_data = None
        
        for index, row in enumerate(top_ranks):
            rank_num = index + 1
            user_name = row.name
            score = row.max_score
            
            # 리스트 추가
            leaderboard_list.append({
                "rank": rank_num,
                "user_name": user_name,
                "score": score
            })

            # 만약 TOP 100 안에 '나'가 있다면 정보 확보
            if current_user_id and row.user_id == current_user_id:
                my_rank_data = {"rank": rank_num, "user_name": user_name, "score": score}

        # 4. [예외 처리] 내가 TOP 100에 없거나 랭킹권 밖인 경우
        if current_user_id and my_rank_data is None:
            # 내 최고 점수 따로 조회
            my_best = (
                db.query(func.max(GameLog.score))
                .filter(
                    GameLog.user_id == current_user_id,
                    GameLog.played_at >= start_date
                ).scalar()
            )
            
            if my_best:
                # 나보다 점수 높은 사람 수 세기 + 1 = 내 등수
                better_than_me = (
                    db.query(func.count(subquery.c.user_id))
                    .filter(subquery.c.max_score > my_best)
                    .scalar()
                )
                # 내 이름 조회
                me = db.query(User).filter(User.user_id == current_user_id).first()
                my_rank_data = {
                    "rank": better_than_me + 1,
                    "user_name": me.name if me else "Unknown",
                    "score": my_best
                }
            else:
                # 기록이 아예 없음
                my_rank_data = None 

        # 5. 최종 반환 (RankResponse 스키마 형태와 일치시킴)
        return {
            "period": {
                "start_date": start_date,
                "end_date": end_date,
                "remaining_seconds": (end_date - datetime.now()).total_seconds()
            },
            "my_ranking": my_rank_data,
            "leaderboard": leaderboard_list
        }

# 싱글톤 인스턴스 생성 (다른 곳에서 import rank_service 해서 씀)
rank_service = RankService()