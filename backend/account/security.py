# backend/jwt_module.py
from datetime import datetime, timedelta
from jose import jwt
from db.config import settings  # 설정 파일에서 SECRET_KEY 가져오기

# 설정값 가져오기
SECRET_KEY = settings.SECRET_KEY
ALGORITHM = settings.ALGORITHM
ACCESS_TOKEN_EXPIRE_MINUTES = settings.ACCESS_TOKEN_EXPIRE_MINUTES

def create_access_token(user_id: int):
    """
    [Access Token 생성]
    유효기간이 짧은 인증용 토큰입니다.
    """
    # 1. 만료 시간 설정 (현재 시간 + 설정된 분)
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    
    # 2. 토큰에 담을 정보 (Payload)
    to_encode = {
        "sub": str(user_id),  # subject (누구의 토큰인가)
        "exp": expire         # expiration (언제 만료되는가)
    }
    
    # 3. 암호화하여 토큰 문자열 생성
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

def create_refresh_token(user_id: int):
    """
    [Refresh Token 생성]
    유효기간이 긴(예: 7일) 재발급용 토큰입니다.
    """
    # Refresh 토큰은 보통 Access 토큰보다 훨씬 길게 잡습니다 (예: 7일 = 10080분)
    expire = datetime.utcnow() + timedelta(days=7)
    
    to_encode = {
        "sub": str(user_id),
        "exp": expire,
        "type": "refresh"  # 이건 리프레시 토큰이라고 명시
    }
    
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt