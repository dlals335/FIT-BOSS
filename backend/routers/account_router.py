# backend/router.py
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from db.database import get_db
from db.models import User
import schemas.account_schemas as schemas
import services.auth_service as auth_service
import account.security as security
from dependencies import get_current_user
router = APIRouter()

@router.post("/auth/google", response_model=schemas.TokenResponse)
def google_login(req: schemas.GoogleLoginRequest, db: Session = Depends(get_db)):
    try:
        # 1. 구글 토큰 및 유저 정보 획득
        access_token = auth_service.get_google_access_token(req.code)
        user_info = auth_service.get_google_user_info(access_token)
        
        google_email = user_info.get('email')
        google_name = user_info.get('name')
        google_social_id = user_info.get('id') # 구글의 고유 ID (sub)

        if not google_email:
            raise HTTPException(status_code=400, detail="이메일 정보를 찾을 수 없습니다.")

        # 2. DB 확인 (이메일 기준)
        target_user = db.query(User).filter(User.email == google_email).first()
        
        # 3. 신규 유저 생성 또는 로그인 처리
        if not target_user:
            # [신규 가입]
            # gender, height, weight는 일단 비워둠 (None)
            new_user = User(
                email=google_email,
                name=google_name,
                provider="google",
                social_id=google_social_id,
                # gender=None, height=None, weight=None (자동으로 Null 들어감)
            )
            db.add(new_user)
            db.commit()
            db.refresh(new_user)
            target_user = new_user
        
        # 4. 토큰 발급
        access_token_jwt = security.create_access_token(user_id=target_user.user_id) # type: ignore
        refresh_token_jwt = security.create_refresh_token(user_id=target_user.user_id)# type: ignore
        
        # 5. [중요] 신체 정보 입력 필요 여부 판단
        # 키나 몸무게가 없으면 -> True (프론트에서 온보딩 페이지로 이동시켜야 함)
        needs_setup = (target_user.height is None) or (target_user.weight is None)

        return {
            "access_token": access_token_jwt,
            "refresh_token": refresh_token_jwt,
            "user_name": target_user.name if target_user.name else "Unknown",# type: ignore
            "needs_profile_setup": needs_setup 
        }

    except Exception as e:
        print(f"Login Error: {e}")
        raise HTTPException(status_code=400, detail="로그인 처리 중 오류 발생")
@router.put("/user/profile", response_model=schemas.TokenResponse)
def update_profile(
    req: schemas.UserProfileUpdate,    # 프론트에서 보낸 키/몸무게 데이터
    db: Session = Depends(get_db),     # DB 연결 세션
    current_user: User = Depends(get_current_user) # 토큰으로 찾은 현재 유저
):
    """
    [온보딩 API]
    유저의 추가 정보(성별, 키, 몸무게)를 업데이트합니다.
    """
    try:
        # 1. 정보 수정
        current_user.gender = req.gender #type:ignore
        current_user.height = req.height#type:ignore
        current_user.weight = req.weight#type:ignore
        
        # 2. DB 저장
        db.commit()
        db.refresh(current_user)
        
        # 3. 업데이트된 상태로 응답 (needs_profile_setup을 False로 바꿔서 보냄!)
        # 이제 JWT도 다시 발급할 필요는 없지만, 편의상 기존 응답 형식을 유지하거나
        # 간단히 성공 메시지만 보내도 됩니다. 여기선 토큰 갱신 없이 정보만 리턴해볼게요.
        
        # (주의) TokenResponse 형식을 맞추려면 토큰을 다시 만들어줘야 하므로,
        # 편의상 아래처럼 새로 발급해주는 게 프론트 입장에서 편할 수 있습니다.
        access_token = security.create_access_token(current_user.user_id) #type:ignore
        refresh_token = security.create_refresh_token(current_user.user_id) #type:ignore

        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "user_name": current_user.name,
            "needs_profile_setup": False  # 이제 설정 끝났으니 False!
        }

    except Exception as e:
        print(f"프로필 업데이트 에러: {e}")
        raise HTTPException(status_code=400, detail="정보 업데이트 실패")