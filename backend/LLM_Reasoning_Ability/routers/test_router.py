from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy.orm import Session
from pathlib import Path
from datetime import datetime, timedelta
import random

import sys
sys.path.append('../..')

from db.database import get_db
from db.models import User, HealthLog, Sport

router = APIRouter(prefix="/test", tags=["Test - 테스트 페이지"])


@router.get("/", response_class=HTMLResponse)
async def get_test_page():
    """테스트 페이지 반환"""
    html_path = Path(__file__).parent.parent / "test_page.html"
    with open(html_path, "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@router.post("/dummy-data/{user_id}")
async def create_dummy_data(user_id: int, db: Session = Depends(get_db)):
    """
    테스트용 더미 데이터 생성

    - 사용자가 없으면 생성
    - 운동 종목이 없으면 생성
    - 근활성도 데이터 생성
    """
    created = []

    # 1. 사용자 확인/생성
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        user = User(
            user_id=user_id,
            email=f"test{user_id}@test.com",
            name=f"테스트유저{user_id}",
            gender="M",
            height=175.0,
            weight=70.0,
            provider="test",
            social_id=f"test_{user_id}"
        )
        db.add(user)
        db.commit()
        created.append(f"User {user_id} 생성됨")

    # 2. 운동 종목 확인/생성
    sports_data = [
        {"sports_id": 1, "name": "스쿼트", "sports_part_name": "하체"},
        {"sports_id": 2, "name": "사이드런지", "sports_part_name": "하체"},
        {"sports_id": 3, "name": "덤벨컬", "sports_part_name": "상체"},
    ]

    for sport_data in sports_data:
        sport = db.query(Sport).filter(Sport.sports_id == sport_data["sports_id"]).first()
        if not sport:
            sport = Sport(**sport_data)
            db.add(sport)
            created.append(f"Sport '{sport_data['name']}' 생성됨")

    db.commit()

    # 3. 근활성도 더미 데이터 생성 (최근 7일간)
    # muscle_activity는 INT 타입 (EMG 평균값 0-100)
    muscle_data_templates = [
        {"sports_id": 1, "muscle_activity": 42},  # 스쿼트
        {"sports_id": 2, "muscle_activity": 55},  # 사이드런지
        {"sports_id": 1, "muscle_activity": 48},  # 스쿼트
        {"sports_id": 3, "muscle_activity": 52},  # 덤벨컬
    ]

    for i, template in enumerate(muscle_data_templates):
        # 랜덤 변동 추가
        muscle_activity = template["muscle_activity"] + random.randint(-5, 5)

        health_log = HealthLog(
            user_id=user_id,
            sports_id=template["sports_id"],
            set_count=3,
            count=15,
            plan_achieved=85.0 + random.uniform(-10, 10),
            muscle_activity=muscle_activity,
            recorded_at=datetime.now() - timedelta(days=i)
        )
        db.add(health_log)
        created.append(f"HealthLog (sports_id={template['sports_id']}, emg={muscle_activity}) 생성됨")

    db.commit()

    return JSONResponse({
        "success": True,
        "message": "더미 데이터 생성 완료",
        "created": created,
        "user_id": user_id
    })


@router.delete("/dummy-data/{user_id}")
async def delete_dummy_data(user_id: int, db: Session = Depends(get_db)):
    """테스트 데이터 삭제"""
    deleted_count = db.query(HealthLog).filter(HealthLog.user_id == user_id).delete()
    db.commit()

    return JSONResponse({
        "success": True,
        "message": f"User {user_id}의 HealthLog {deleted_count}개 삭제됨"
    })


@router.get("/health")
async def health_check():
    """LLM 모듈 헬스 체크"""
    from ..config import GeminiConfig

    return {
        "status": "ok",
        "module": "LLM_Reasoning_Ability",
        "gemini_endpoint": GeminiConfig.get_endpoint(),
        "api_key_configured": bool(GeminiConfig.API_KEY),
        "timestamp": datetime.now().isoformat()
    }


@router.get("/llm-test")
async def test_llm_direct():
    """
    LLM 직접 테스트 (DB 불필요)

    Gemini API가 정상 작동하는지 간단한 프롬프트로 테스트합니다.
    """
    from ..services.llm_service import GeminiService

    gemini = GeminiService()

    test_prompt = "안녕하세요! 간단히 '테스트 성공'이라고 답해주세요."

    try:
        result = await gemini.generate(test_prompt)
        return {
            "success": True,
            "prompt": test_prompt,
            "response": result,
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "error_type": type(e).__name__,
            "timestamp": datetime.now().isoformat()
        }
