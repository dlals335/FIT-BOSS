# Pydantic의 핵심 클래스인 BaseModel을 임포트합니다. 
# 모든 스키마(DTO) 클래스는 이 BaseModel을 상속받아 데이터 검증 기능을 사용합니다.
from pydantic import BaseModel

# 타입 힌팅을 위한 모듈을 임포트합니다.
# Literal: 변수가 가질 수 있는 특정 값들을 제한할 때 사용합니다. (예: 성별은 'M' 또는 'F'만 가능)
# Optional: 해당 필드가 필수값이 아님(None 가능)을 명시할 때 사용합니다.
from typing import Literal, Optional

# 날짜와 시간 데이터를 다루기 위한 표준 라이브러리입니다.
# time: 시간 정보 (예: 01:30:00)
# datetime: 날짜와 시간 정보 (예: 2026-01-26 14:00:00)
from datetime import time, datetime


# ==========================================
# 1. 인증 (Authentication) 관련 스키마
# ==========================================

# [Input] 프론트엔드가 구글 로그인 완료 후 백엔드로 보낼 데이터 모델
class GoogleLoginRequest(BaseModel):
    # 구글 인증 서버로부터 받은 '인가 코드(Authorization Code)'입니다.
    # 백엔드는 이 코드를 사용해 구글로부터 실제 액세스 토큰과 유저 정보를 요청합니다.
    code: str


# [Output] 백엔드가 처리 후 프론트엔드에게 응답할 토큰 데이터 모델
class TokenResponse(BaseModel):
    # API 요청 시 헤더에 담아 보낼 JWT(JSON Web Token) 액세스 토큰입니다.
    access_token: str
    
    # 액세스 토큰 만료 시 재발급을 받기 위한 리프레시 토큰입니다.
    refresh_token: str
    
    # 토큰의 타입을 명시합니다. OAuth2 표준에 따라 기본값은 "bearer"로 고정합니다.
    token_type: str = "bearer"
    
    # 프론트엔드 상단에 표시할 사용자 이름(닉네임)입니다.
    user_name: str
    
    # 추가 정보 입력(온보딩) 필요 여부입니다.
    # True일 경우 프론트엔드는 사용자를 정보 입력 페이지로 이동시켜야 합니다.
    needs_profile_setup: bool


# ==========================================
# 2. 사용자 정보 및 신체 기록 관련 스키마
# ==========================================

# [Input] 회원가입 직후 초기 필수 정보를 입력받을 때 사용하는 모델
class UserProfileUpdate(BaseModel):
    # 성별 정보입니다. "M"(남성) 또는 "F"(여성) 값만 허용하도록 제한합니다.
    gender: Literal["M", "F"]
    
    # 사용자의 키(cm) 정보입니다. (실수형)
    height: float
    
    # 사용자의 몸무게(kg) 정보입니다. (실수형)
    weight: float





# [요청] 신체 정보 수정 시 받을 데이터
# [수정] 프론트에서 보내지 않아도 에러가 나지 않도록 Optional 처리
class ProfileUpdateReq(BaseModel):
    # 필수 혹은 선택 (프론트 로직에 따라 다름, 여기선 선택으로 둠)
    gender: Optional[Literal["M", "F"]] = None
    height: Optional[float] = None
    weight: Optional[float] = None
    
    # [추가] 서비스 로직에서 참조하는 필드들 (반드시 있어야 함!)
    skeletal_muscle: Optional[float] = None
    body_fat: Optional[float] = None
    inseam: Optional[float] = None
    arm_length_u: Optional[float] = None
    arm_length_l: Optional[float] = None
    has_disease: Optional[bool] = None
    
    # 운동 목표 등
    exercise_goal: Optional[str] = None
    exercise_goal_time: Optional[str] = None
# [응답] 마이페이지 진입 시 보여줄 데이터
class ProfileRes(ProfileUpdateReq):
    user_id: int
    user_name: str # User 테이블의 이름
    email: str     # User 테이블의 이메일
    
    # 최근 측정일 (HealthLog 기준)
    recorded_at: Optional[datetime] = None

    # [추가] 로비 표시용 누적 데이터
    total_calories: float = 0.0
    total_play_time: int = 0

    class Config:
        from_attributes = True # ORM 객체를 Pydantic으로 변환 허용
