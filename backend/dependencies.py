# backend/dependencies.py
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import jwt, JWTError
from sqlalchemy.orm import Session

from db.database import get_db
from db.config import settings
from db.models import User

# 토큰을 헤더에서 꺼내오는 도구 (Url은 형식적인 것)
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/v1/auth/google")

def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    """
    [보안 의존성]
    헤더에 있는 토큰(Bearer Token)을 검사해서
    현재 요청을 보낸 '유저 객체(User)'를 찾아 반환합니다.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="자격 증명을 확인할 수 없습니다.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        # 1. 토큰 복호화 (암호 풀기)
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id: str = payload.get("sub") # type:ignore
        
        if user_id is None:
            raise credentials_exception
            
    except JWTError:
        raise credentials_exception

    # 2. DB에서 유저 찾기
    user = db.query(User).filter(User.user_id == user_id).first()
    
    if user is None:
        raise credentials_exception
        
    return user