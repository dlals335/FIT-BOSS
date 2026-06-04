from sqlalchemy.orm import Session
from schemas.game_schemas import GameEndReq
from db.models import Boss, HealthLog, GameLog, User
import datetime
# db/game_repository.py
class GameRepository:
    # 1. 보스 ID로 보스 정보 조회
    def get_boss_by_id(self, db: Session, boss_id: int) -> Boss:
        return db.query(Boss).filter(Boss.boss_id == boss_id).first()

    # 2. 유저 ID로 유저 정보 조회
    def get_user_by_id(self, db: Session, user_id: int) -> User:
        return db.query(User).filter(User.user_id == user_id).first()

    # 3. 게임 세션(로그) 생성
    def create_game_log(self, db: Session, user_id: int, boss_id: int):
        new_log = GameLog(
            user_id=user_id,
            boss_id=boss_id,
            played_at=datetime.datetime.now(),
            is_clear=False,
            score=0,
            health_log_id=None 
        )
        db.add(new_log)
        # [수정] db.commit() 삭제 -> Service에서 할 것임
        db.flush()  # DB에 임시 반영해서 log_id를 미리 따옴
        db.refresh(new_log)
        return new_log

    # 4. 로그 ID로 게임 세션 조회
    def get_game_log_by_id(self, db: Session, log_id: int) -> GameLog:
        return db.query(GameLog).filter(GameLog.log_id == log_id).first() # type: ignore

    # 5. 운동 기록(HealthLog) 생성
    def create_health_log(self, db: Session, user_id: int, sports_id: int, count: int) -> HealthLog:
        new_health = HealthLog(
            user_id=user_id,
            sports_id=sports_id,
            count=count,
            set_count=1,
            recorded_at=datetime.datetime.now(),
            plan_achieved=0.0,
            exercise_goal=None,
            exercise_goal_time=None,
        
            # [수정 전] muscle_activity=0 
            # [수정 후] 빈 딕셔너리 {} 또는 None (NULL 허용 시)
            muscle_activity=0
        )
        db.add(new_health)
        db.commit()
        db.refresh(new_health)
        return new_health

    # 6. 게임 기록 업데이트 (결과 저장)
    # [수정] body_log_id -> health_log_id 로 이름 변경 완료
    def update_game_result(self, db: Session, game_log: GameLog, health_log_id: int, req_data: GameEndReq) -> GameLog:
        
        # 외래키 연결
        game_log.health_log_id = health_log_id

        # 게임 결과 데이터 업데이트
        game_log.is_clear = req_data.is_clear
        game_log.play_time = req_data.play_time
        
        # GameStats
        if hasattr(req_data, "game_stats"):
            game_log.score = req_data.game_stats.score
            game_log.total_damage = req_data.game_stats.total_damage
        
        # ExerciseStats
        if hasattr(req_data, "exercise_stats"):
            game_log.burned_calories = req_data.exercise_stats.burned_calories

        db.commit()
        db.refresh(game_log)
        return game_log

# [중요] 싱글톤 인스턴스 생성 (이게 있어야 service에서 import 가능)
game_repo = GameRepository()