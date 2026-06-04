# backend/config.py
import os
from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    """
    [환경 변수 관리 클래스]
    .env 파일의 내용을 읽어와 Python 객체로 매핑합니다.
    Pydantic을 사용하여 데이터 타입(str, int 등)을 자동으로 검증합니다.
    """

    # ----------------------------------------------------------------
    # 1. 데이터베이스(MySQL) 연결 정보
    # .env 파일에 해당 변수들이 없으면 에러가 발생하여 서버가 켜지지 않습니다 (안전장치).
    # ----------------------------------------------------------------
    MYSQL_USER: str
    MYSQL_PASSWORD: str
    MYSQL_HOST: str
    MYSQL_PORT: int
    MYSQL_DB: str

    # ----------------------------------------------------------------
    # 2. 보안 및 인증(JWT) 관련 설정
    # ----------------------------------------------------------------
    SECRET_KEY: str  # JWT 서명에 사용되는 비밀키 (절대 노출 금지)

    # 기본값(default)이 있는 설정들
    ALGORITHM: str = "HS256"  # JWT 암호화 알고리즘
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30  # 토큰 만료 시간 (분 단위)

    # ----------------------------------------------------------------
    # 3. 구글 소셜 로그인 (OAuth2) 설정
    # 구글 클라우드 콘솔(Google Cloud Console)에서 발급받은 정보를 입력합니다.
    # ----------------------------------------------------------------
    GOOGLE_CLIENT_ID: str  # 구글 API 콘솔에서 발급받은 클라이언트 ID
    GOOGLE_CLIENT_SECRET: (
        str  # 구글 API 콘솔에서 발급받은 클라이언트 보안 비밀 (노출 금지)
    )

    # 구글 콘솔에 등록한 '승인된 리디렉션 URI'와 토씨 하나 틀리지 않고 똑같아야 합니다.
    # 예: http://localhost:5173/auth/callback (프론트엔드 주소)
    GOOGLE_REDIRECT_URI: str
    MM_WEBHOOK_URL: Optional[str] = None

    # ----------------------------------------------------------------
    # 4. LLM (Gemini) API 설정
    # ----------------------------------------------------------------
    GMS_KEY: Optional[str] = None  # GMS Gemini API 키

    # ----------------------------------------------------------------
    # 5. Redis 설정 (실시간 데이터 및 큐)
    # ----------------------------------------------------------------
    REDIS_HOST: str = "localhost"  # Docker 배포 시 'redis'로 변경 가능
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0

    # ----------------------------------------------------------------
    # 6. AI 모델 경로 설정
    # ----------------------------------------------------------------
    AI_MODELS_DIR: Optional[str] = None

    class Config:
        """
        [Pydantic 설정 내부 클래스]
        .env 파일을 찾는 경로와 인코딩 방식을 정의합니다.
        """

        # 현재 파일(config.py)의 절대 경로를 기준으로 디렉토리 위치를 찾습니다.
        base_dir = os.path.dirname(os.path.abspath(__file__))

        # 해당 디렉토리 내의 '.env' 파일을 로드 대상으로 지정합니다.
        env_file = os.path.join(base_dir, ".env")
        env_file_encoding = "utf-8"
        extra = "ignore"


# ----------------------------------------------------------------
# 전역 설정 인스턴스 생성
# 다른 파일에서는 이 'settings' 변수를 import 해서 사용합니다.
# 예: settings.GOOGLE_CLIENT_ID
# ----------------------------------------------------------------
settings = Settings()  # type:ignore
