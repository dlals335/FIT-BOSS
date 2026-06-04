import os
from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    """
    [환경 변수 관리 클래스]
    os.getcwd()를 사용하여 프로젝트 실행 루트에서 .env 파일을 찾습니다.
    """

    # 1. 데이터베이스
    MYSQL_USER: str
    MYSQL_PASSWORD: str
    MYSQL_HOST: str
    MYSQL_PORT: int
    MYSQL_DB: str

    # 2. 보안
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # 3. 구글 로그인
    GOOGLE_CLIENT_ID: str      
    GOOGLE_CLIENT_SECRET: str  
    GOOGLE_REDIRECT_URI: str   
    
    MM_WEBHOOK_URL: Optional[str] = None

    # 4. GMS Gemini API
    GMS_KEY: Optional[str] = None

    # 5. Redis 설정 (실시간 데이터 및 큐)
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0

    class Config:
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        env_file = os.path.join(base_dir, ".env")
        env_file_encoding = "utf-8"
        extra = "ignore"

settings = Settings() #type:ignore