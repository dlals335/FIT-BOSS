# auth_service.py
import requests
from db.config import settings  # 설정 파일에서 환경변수 로드

def get_google_access_token(code: str):
    url = "https://oauth2.googleapis.com/token"
    data = {
        "code": code,
        "client_id": settings.GOOGLE_CLIENT_ID,
        "client_secret": settings.GOOGLE_CLIENT_SECRET,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "grant_type": "authorization_code",
    }
    
    # 구글 서버로 POST 요청
    response = requests.post(url, data=data)
    
    # 실패 시 예외 처리 (매우 중요)
    if response.status_code != 200:
        raise Exception(f"구글 토큰 발급 실패: {response.text}")
        
    return response.json().get("access_token")

def get_google_user_info(access_token: str):
    url = "https://www.googleapis.com/oauth2/v2/userinfo"
    headers = {"Authorization": f"Bearer {access_token}"}
    
    response = requests.get(url, headers=headers)
    
    if response.status_code != 200:
        raise Exception("구글 유저 정보 조회 실패")
        
    return response.json() 
    # 반환 예시: {'id': '12345', 'email': 'ssafy@gmail.com', 'name': '김싸피', ...}