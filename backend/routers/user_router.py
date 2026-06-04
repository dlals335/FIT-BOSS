import logging
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from db.database import get_db
from schemas.account_schemas import ProfileUpdateReq, ProfileRes
import services.user_service as user_service
from sqlalchemy.exc import DataError, IntegrityError
# [필수 수정] 프로젝트 구조에 맞춰 get_current_user와 User 모델을 임포트하세요.
# 만약 get_current_user가 router.py에 있다면: from router import get_current_user
# 만약 auth.py에 따로 뺐다면: from auth import get_current_user
from routers.account_router import get_current_user  
from db.models import User 

router = APIRouter(prefix="/api/v1/users", tags=["User"])
logger = logging.getLogger(__name__)
# =================================================================
# 1. 마이페이지 조회 (GET)
# =================================================================
@router.get("/me/profile", response_model=ProfileRes)
def read_my_profile(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user) # [핵심] 토큰을 검증해 유저 객체를 가져옴
):
    """
    [마이페이지 조회]
    로그인한 사용자의 기본 정보(User)와 최신 신체 기록(HealthLog)을 합쳐서 반환합니다.
    """
    
    # 1. current_user는 'get_current_user' 의존성 함수가 
    #    헤더의 토큰을 해석(Decode)하여 DB에서 찾아낸 실제 사용자 객체입니다.
    #    따라서 current_user.user_id에는 로그인한 사람의 고유 ID가 들어있습니다.
    
    # 2. 서비스 로직 호출 (하드코딩 '1' -> 실제 ID 'current_user.user_id'로 변경)
    profile = user_service.get_user_profile(db, current_user.user_id) #type:ignore
    
    # 3. 예외 처리: 유저 정보는 있는데 프로필 데이터 구성에 실패한 경우
    if not profile:
        raise HTTPException(status_code=404, detail="User profile not found")
    
    return profile


# =================================================================
# 2. 마이페이지 수정 (POST)
# =================================================================
@router.post("/me/profile")
def update_my_profile(
    req: ProfileUpdateReq,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user) # [핵심] 본인 확인
):
    """
    [마이페이지 정보 수정]
    - User 테이블: 키(height), 몸무게(weight) 정보를 UPDATE 합니다.
    - HealthLog 테이블: 골격근량, 체지방률 등 상세 정보를 새로 INSERT 합니다.
    - 데이터 계승: 입력하지 않은 값은 가장 최근 기록을 자동으로 유지합니다.
    """
    
    try:
        # 1. 서비스 로직 호출
        #    req: 프론트엔드에서 보낸 수정할 데이터 (JSON)
        #    current_user.user_id: 로그인한 유저의 ID (남의 거 수정 불가)
        user_service.update_user_profile_logic(db, current_user.user_id, req) #type:ignore
        
        # 2. 성공 응답 반환
        return {"message": "Profile updated successfully (User updated + New log created)"}
        
    except (DataError, IntegrityError) as e:
        # 서버 로그로는 남기되(디버깅용), 클라이언트에 원문 노출은 금지
        logger.warning("Invalid profile update: user_id=%s payload=%s", current_user.user_id, req.model_dump(), exc_info=e)
        raise HTTPException(status_code=400, detail="입력 값이 허용 범위를 벗어났습니다.")

    except Exception as e:
        logger.exception("Profile update failed: user_id=%s", current_user.user_id)
        raise HTTPException(status_code=500, detail="서버 오류가 발생했습니다.")