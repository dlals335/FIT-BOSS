from sqlalchemy import (
    JSON,
    Column,
    Integer,
    String,
    Float,
    Boolean,
    DateTime,
    Time,
    ForeignKey,
    BigInteger,
    Enum,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from .database import Base


# ==========================================
# 1. 사용자 (Users)
# - 서비스의 핵심 회원 정보를 저장하는 테이블
# - 기본 신체 정보(키, 몸무게)를 포함하여 운동량 계산의 기초 데이터로 활용됨
# ==========================================
class User(Base):
    __tablename__ = "users"

    # 기본키 (PK): 자동 증가하는 고유 ID
    user_id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)

    # 이메일: 로그인 ID로 사용되며 중복될 수 없음 (Unique)
    email = Column(String(100), unique=True, nullable=False)

    name = Column(String(50), nullable=True)  # 구글 닉네임 저장용
    # 성별: 'M'(남성) 또는 'F'(여성)만 저장 가능 (Enum 타입)
    gender = Column(Enum("M", "F", name="gender_enum"), nullable=True)

    # 신장(cm): BMI 및 운동 소모 칼로리 계산용
    height = Column(Float, nullable=True)

    # 체중(kg): BMI 및 운동 소모 칼로리 계산용
    weight = Column(Float, nullable=True)

    # 회원가입 일시: 데이터 생성 시 현재 시간 자동 입력
    created_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # 정보 수정 일시: 데이터 수정 시 현재 시간으로 자동 갱신 (onupdate 옵션)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=True,
    )

    # [관계 설정]
    # User(1) : HealthLog(N) -> 한 명의 유저는 여러 개의 운동 기록을 가짐
    health_logs = relationship("HealthLog", back_populates="user")
    # User(1) : GameLog(N) -> 한 명의 유저는 여러 판의 게임 기록을 가짐
    game_logs = relationship("GameLog", back_populates="user")
# [추가된 관계] 신체 기록 (1:N)
    body_logs = relationship("BodyLog", back_populates="user")
    # [추가할 컬럼]
    # 1. 소셜 제공자 (kakao, google, naver)
    provider = Column(String(20), nullable=False)

    # 2. 소셜 고유 ID (카카오는 숫자, 구글은 긴 문자열이라 String 추천)
    social_id = Column(String(255), nullable=False)

    exercise_goal = Column(String(255), nullable=True) 
    exercise_goal_time = Column(String(50), nullable=True)
# ==========================================
# 2. 운동 종목 (Sports)
# - 수행 가능한 운동 종류(스쿼트, 푸쉬업 등)를 관리하는 기준 정보 테이블
# ==========================================
class Sport(Base):
    __tablename__ = "sports"

    # 기본키 (PK)
    sports_id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)

    # 운동 명칭: 예) "Squat", "PushUp", "Plank" 등
    name = Column(String(20), nullable=False)

    # 운동 부위: 운동 종목별 타겟 근육 부위
    # 예) "하체", "상체", "전신", "코어" 등
    sports_part_name = Column(String(50), nullable=True)

    # [관계 설정]
    # Sport(1) : HealthLog(N) -> 하나의 운동 종목은 여러 기록에 참조됨
    health_logs = relationship("HealthLog", back_populates="sport")


# ==========================================
# 3. 보스 (Bosses)
# - 게임 내 등장하는 몬스터(보스)의 정보를 담은 메타 데이터 테이블
# ==========================================
class Boss(Base):
    __tablename__ = "bosses"

    # 기본키 (PK)
    boss_id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)

    # 보스 이름: 예) "Fire Dragon", "Golem"
    name = Column(String(50), nullable=False)

    # 최대 체력: 유저가 입혀야 할 총 데미지 양
    max_hp = Column(Integer, nullable=False)

    # 에셋 경로: 유니티(FE)에서 로드할 보스 3D 모델/이미지 파일 경로
    asset_path = Column(String(100), nullable=False)

    # 제한 시간(초): 해당 보스를 잡기 위해 주어진 시간 (Time Attack)
    limit_time = Column(Integer, nullable=False)

    # [관계 설정]
    # Boss(1) : GameLog(N) -> 하나의 보스는 여러 게임 판에 등장함
    game_logs = relationship("GameLog", back_populates="boss")
    # [추가] 이 보스를 잡으려면 무슨 운동을 해야 하는가?
    sports_id = Column(BigInteger, ForeignKey("sports.sports_id"), nullable=False)

    # (선택) 관계 설정: 보스 정보를 조회할 때 운동 정보도 알 수 있게 함
    sport = relationship("Sport")

# ==========================================
# 신체 기록 (Body Logs)
# - 키, 몸무게, 인바디(골격근, 체지방), 신체 사이즈 등
# - 게임 횟수와 무관하게 유저가 측정한 이력(History)을 관리
# ==========================================
class BodyLog(Base):
    __tablename__ = "body_logs"

    # [핵심] primary_key=True가 반드시 있어야 합니다.
    body_log_id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)
    
    user_id = Column(BigInteger, ForeignKey("users.user_id"), nullable=False)
    recorded_at = Column(DateTime(timezone=True), server_default=func.now())

    height = Column(Float, nullable=True)
    weight = Column(Float, nullable=True)
    skeletal_muscle = Column(Float, nullable=True)
    body_fat = Column(Float, nullable=True)
    inseam = Column(Float, nullable=True)
    arm_length_u = Column(Float, nullable=True)
    arm_length_l = Column(Float, nullable=True)
    has_disease = Column(Boolean, nullable=True)

    user = relationship("User", back_populates="body_logs")


# ==========================================
# [수정] 운동 기록 (Health Logs -> 사실상 Workout Logs)
# - 게임 한 판(혹은 운동 1세트)의 수행 결과만 저장
# - 신체 정보 컬럼을 제거하여 데이터 관리 효율화
# ==========================================
class HealthLog(Base):
    __tablename__ = "health_logs"

    # [에러 원인 추정] 이 부분이 누락되었거나 primary_key=True가 없어서 에러가 난 것입니다.
    # 기존 body_log_id 대신 health_log_id를 PK로 사용합니다.
    health_log_id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)

    user_id = Column(BigInteger, ForeignKey("users.user_id"), nullable=False)
    sports_id = Column(BigInteger, ForeignKey("sports.sports_id"), nullable=False)
    
    recorded_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # 'set'은 예약어이므로 컬럼명만 "set"으로 지정하고 변수명은 set_count로 씁니다.
    set_count = Column("set", Integer, nullable=False, default=1)
    
    count = Column(Integer, nullable=False)
    plan_achieved = Column(Float, nullable=False, default=0.0)
    exercise_goal = Column(String(255), nullable=True)
    exercise_goal_time = Column(Time, nullable=True)
    muscle_activity = Column(Integer, nullable=True)  # EMG 평균값 (0-100)
    accuracy_score = Column(Integer, nullable=True)  # 자세 정확도 (0-100)

    # 관계 설정
    user = relationship("User", back_populates="health_logs")
    sport = relationship("Sport", back_populates="health_logs")
    game_log = relationship("GameLog", back_populates="health_log", uselist=False)

# ==========================================
# 5. 게임 로그 (Game Logs)
# - 운동을 통해 진행된 '게이미피케이션' 결과 데이터
# - 센서 데이터 통계(정확도, 근전도)와 게임 점수 정보를 포함
# ==========================================
class GameLog(Base):
    __tablename__ = "game_logs"

    # 1. 기본키 (PK)
    log_id = Column(BigInteger, primary_key=True, index=True, autoincrement=True) # type: ignore

    # 2. 외래키 (FK) - 유저 및 보스
    user_id = Column(BigInteger, ForeignKey("users.user_id"), nullable=False) # type: ignore
    boss_id = Column(BigInteger, ForeignKey("bosses.boss_id"), nullable=False) # type: ignore

    # 3. [핵심 수정] 운동 기록 연결 (FK)
    # 기존 body_log_id는 삭제하고, health_logs 테이블의 새 PK인 health_log_id를 바라봅니다.
    health_log_id = Column(BigInteger, ForeignKey("health_logs.health_log_id"), nullable=True) # type: ignore

    # 4. 게임 데이터 컬럼 (Type Hinting + ignore 적용)
    # avg_accuracy = Column(Float, default=0.0) # type: ignore
    # avg_emg_value = Column(Integer, default=0, nullable=False) # type: ignore
    burned_calories = Column(Float, default=0.0) # type: ignore
    
    # nullable=True인 필드는 Optional[int]로 봐도 되지만, 편의상 int로 힌팅
    total_damage = Column(Integer, nullable=True) # type: ignore

    is_clear = Column(Boolean, default=False) # type: ignore
    play_time = Column(Integer, default=0) # type: ignore
    score = Column(Integer, default=0) # type: ignore

    # 5. 시간 기록
    played_at = Column(DateTime(timezone=True), server_default=func.now())

    # 6. 관계 설정 (Relationships)
    user = relationship("User", back_populates="game_logs")
    boss = relationship("Boss", back_populates="game_logs")
    
    # HealthLog와 1:1 관계 (uselist=False)
    health_log = relationship("HealthLog", back_populates="game_log", uselist=False)
