from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime

# ---------------------------------------------------------
# 1. 기간 정보 (타이머용)
# ---------------------------------------------------------
class PeriodInfo(BaseModel):
    start_date: datetime        # 이번 주 시작일 (월요일)
    end_date: datetime          # 이번 주 종료일 (일요일)
    remaining_seconds: float    # 남은 시간 (초 단위)

# ---------------------------------------------------------
# 2. 유저 랭킹 정보 (리더보드 한 줄)
# ---------------------------------------------------------
class RankingUser(BaseModel):
    rank: int           # 등수 (1, 2, 3...)
    user_name: str      # 유저 이름 (닉네임)
    score: int          # 최고 점수
    
    # [확장성] 나중에 배지나 프사가 필요하면 아래 주석을 풀고 사용하세요
    # badge: Optional[str] = None  
    # profile_img: Optional[str] = None

# ---------------------------------------------------------
# 3. [최종] 랭킹 API 응답 스키마
# ---------------------------------------------------------
class RankResponse(BaseModel):
    period: PeriodInfo                  # 기간 정보 객체
    my_ranking: Optional[RankingUser]   # 내 랭킹 (게임 기록 없으면 null 가능)
    leaderboard: List[RankingUser]      # TOP 100 리스트