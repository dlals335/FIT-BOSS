import os
import sys
sys.path.append('..')

from config import settings


class GeminiConfig:
    """GMS Gemini API 설정"""

    # GMS API 엔드포인트
    BASE_URL = "https://gms.ssafy.io/gmsapi/generativelanguage.googleapis.com/v1beta"
    MODEL = "gemini-2.5-pro"

    # API 키 (메인 config에서 로드)
    API_KEY = settings.GMS_KEY or ""

    # 생성 설정
    GENERATION_CONFIG = {
        "temperature": 0.7,
        "topP": 0.9,
        "topK": 40,
        "maxOutputTokens": 2048,
    }

    @classmethod
    def get_endpoint(cls) -> str:
        """API 엔드포인트 URL 반환"""
        return f"{cls.BASE_URL}/models/{cls.MODEL}:generateContent"

    @classmethod
    def get_headers(cls) -> dict:
        """API 요청 헤더 반환"""
        return {
            "Content-Type": "application/json",
            "x-goog-api-key": cls.API_KEY,
        }


# 운동 종목별 타겟 근육 매핑 (좌/우 근육 키 리스트)
# MIA 모델 출력 키: r_ham, l_ham, r_quad, l_quad, r_bicep, l_bicep, r_glut, l_glut
SPORT_MUSCLE_MAPPING = {
    "squat": ["r_ham", "l_ham"],           # 스쿼트 → 좌/우 햄스트링
    "스쿼트": ["r_ham", "l_ham"],
    "side_lunge": ["r_quad", "l_quad"],    # 사이드런지 → 좌/우 대퇴사두근
    "사이드런지": ["r_quad", "l_quad"],
    "dumbbell_curl": ["r_bicep", "l_bicep"],  # 덤벨컬 → 좌/우 이두박근
    "덤벨컬": ["r_bicep", "l_bicep"],
}

# sports_id별 타겟 근육 매핑 (프론트엔드 exerciseConfigs 기준)
SPORT_ID_MUSCLE_MAPPING = {
    1: ["r_ham", "l_ham"],       # Squat (스쿼트) → 좌/우 햄스트링
    2: ["r_bicep", "l_bicep"],   # DumbbellCurl (덤벨컬) → 좌/우 이두박근
    3: ["r_quad", "l_quad"],     # SideLunge (사이드런지) → 좌/우 대퇴사두근
}

# 근육 한글명 매핑
MUSCLE_NAME_KR = {
    "r_ham": "우측 햄스트링",
    "l_ham": "좌측 햄스트링",
    "r_quad": "우측 대퇴사두근",
    "l_quad": "좌측 대퇴사두근",
    "r_bicep": "우측 이두박근",
    "l_bicep": "좌측 이두박근",
    "r_glut": "우측 둔근",
    "l_glut": "좌측 둔근",
    # 통합 명칭
    "hamstring": "햄스트링",
    "quadriceps": "대퇴사두근",
    "bicep": "이두박근",
}
