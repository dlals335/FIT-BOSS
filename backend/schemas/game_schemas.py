from pydantic import BaseModel, ConfigDict
from typing import Optional

# [Request] 게임 시작 요청
class GameStartReq(BaseModel):
    user_id: int
    boss_id: int
    sports_id: int

# [Sub-Schema] 보스 정보 (C# 확장을 대비해 유지)
class BossInfoDTO(BaseModel):
    boss_id: int
    name: str
    max_hp: int
    limit_time: int
    asset_path: str

# [Sub-Schema] 유저 신체 보정 데이터
class UserCalibrationData(BaseModel):
    height: Optional[float] = None
    weight: Optional[float] = None
    inseam: Optional[float] = None
    arm_length_u: Optional[float] = None
    arm_length_l: Optional[float] = None

# [Response] 게임 시작 응답
class GameStartRes(BaseModel):
    log_id: int
    session_id: Optional[int] = None
    message: str
    
    # 유니티 GameStartResponse에는 없지만, 보내줘도 유니티가 무시하므로 에러 안 남
    boss_info: Optional[BossInfoDTO] = None
    user_calibration: Optional[UserCalibrationData] = None

    model_config = ConfigDict(from_attributes=True)

# ----------------------------------------------------

# [Sub-Schema] 게임 통계 (유니티 GameStats와 매칭)
class GameStatsDTO(BaseModel):
    score: int
    total_damage: int

# [Sub-Schema] 운동 통계 (유니티 ExerciseStats와 매칭)
class ExerciseStatsDTO(BaseModel):
    count: int
    burned_calories: float

# [Request] 게임 종료 요청 (C# GameEndRequest와 매칭)
class GameEndReq(BaseModel):
    log_id: int
    
    # 🚨 [핵심 수정] 유니티가 session_id를 보내므로 여기도 있어야 함 (Optional 처리)
    session_id: Optional[int] = None 
    
    user_id: int
    boss_id: int
    sports_id: int
    is_clear: bool
    play_time: int
    
    # 중첩 객체 매칭
    game_stats: GameStatsDTO
    # [삭제] exercise_stats 필드 제거 (AI가 처리)

# [Response] 게임 종료 응답
class GameEndRes(BaseModel):
    log_id: int
    is_clear: bool
    final_score: int
    message: str