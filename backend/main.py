# ==========================================
# FIT-BOSS Backend - main.py
# ==========================================
# 라우터 임포트 정리 완료 (2026-02-02)
# - 중복 임포트 제거
# - 경로 충돌 해결
# - LLM 추론 기능 통합 준비
# ==========================================

from contextlib import asynccontextmanager
import os
import requests
import traceback

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from sqlalchemy.orm import Session

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

# ==========================================
# DB & Models
# ==========================================
from db.database import SessionLocal
from db.models import GameLog

# ==========================================
# Routers (기존 기능)
# ==========================================
# 1. 인증 (Google OAuth)
from routers.account_router import router as auth_router

# 2. 사용자/마이페이지
from routers import user_router

# 3. 게임 세션
from routers import game_router

# 4. 랭킹
from routers import rank_router

# 5. 센서 (WebSocket)
from routers import sensor_router

# 6. LLM 추천 API (Gemini 기반)
from routers import llm_router

# 7. 실시간 운동 데이터 스트리밍 (Redis Pub/Sub)
from routers import realtime_router

# 8. 개인화 어댑터 관리
from routers import adapter_router

# ==========================================
# Routers (LLM 추론 기능)
# ==========================================
from LLM_Reasoning_Ability.routers import (
    exercise_router,      # 운동 인식
    analysis_router,      # 분석
    recommendation_router,# 추천
    test_router           # 테스트용
)

# .env 파일 로드
load_dotenv()


# ==========================================
# 스케줄러 함수 - 주간 랭킹 초기화
# ==========================================
def reset_weekly_ranking_job():
    """매주 월요일 오전 9시에 실행: 지난 주 점수/클리어 기록 초기화"""
    from datetime import datetime, timedelta

    db: Session = SessionLocal()
    try:
        # 지난 주 범위 계산 (오늘이 월요일이므로 7일 전 ~ 오늘 00:00)
        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        last_week_start = today - timedelta(days=7)

        db.query(GameLog).filter(
            GameLog.played_at >= last_week_start,
            GameLog.played_at < today
        ).update({
            GameLog.score: 0,
            GameLog.is_clear: False
        })
        db.commit()
        print("[Scheduler] Weekly ranking reset completed (last week only)")
    except Exception as e:
        print(f"[Scheduler Error] {e}")
        db.rollback()
    finally:
        db.close()


# ==========================================
# Lifespan - 서버 시작/종료 시 실행
# ==========================================
@asynccontextmanager
async def lifespan(app: FastAPI):
    # 서버 시작 시: 스케줄러 시작
    scheduler = BackgroundScheduler()
    scheduler.add_job(
        reset_weekly_ranking_job,
        CronTrigger(day_of_week="mon", hour=9, minute=0, timezone="Asia/Seoul"),
    )
    scheduler.start()
    print("[Server] Scheduler started")

    # Redis 설정 (BGSAVE 에러 무시)
    try:
        from db.database import redis_client
        await redis_client.config_set("stop-writes-on-bgsave-error", "no")
        print("[Redis] Config set: stop-writes-on-bgsave-error = no")
    except Exception as e:
        print(f"[Redis] Config set failed: {e}")

    yield  # 서버 실행 중

    # 서버 종료 시: 스케줄러 종료
    scheduler.shutdown()
    print("[Server] Scheduler stopped")


# ==========================================
# FastAPI 앱 생성
# ==========================================
app = FastAPI(
    title="SSAFY FIT-BOSS Backend",
    description="운동 추천 및 게이미피케이션 플랫폼 API",
    version="1.0.0",
    docs_url="/api/v1/docs",
    openapi_url="/api/v1/openapi.json",
    lifespan=lifespan,
)


# ==========================================
# CORS 미들웨어
# ==========================================
# ==========================================
# CORS 미들웨어
# ==========================================
# 개발/테스트를 위해 다양한 오리진 허용
origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "https://i14e102.p.ssafy.io",
    "https://i14e102.p.ssafy.io:443",
]

    # 로컬호스트 및 사설 IP 대역 허용 (포트 무관)
    # origin_regex = r"https?://(localhost|127\.0\.0\.1|192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3})(:\d{1,5})?"
    # origin_regex = r"https?://.*"
    
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # [Fix] 모든 오리진 허용 (WebSocket 403 해결)
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==========================================
# 라우터 등록
# ==========================================
# [기존 기능 라우터]
app.include_router(auth_router, prefix="/api/v1", tags=["Auth"])          # /api/v1/auth/*
app.include_router(user_router.router)                                     # /api/v1/users/*
app.include_router(game_router.router)                                     # /api/v1/game/*
app.include_router(rank_router.router, tags=["Ranking"])                   # /api/v1/game/ranking/*
app.include_router(sensor_router.router)                                   # /ws/sensor
app.include_router(llm_router.router)                                      # /api/v1/llm/*
# [Fix] realtime_router는 WebSocket(/ws/*)과 REST API(/api/v1/realtime/*)를 모두 포함
# prefix 없이 등록하여 WebSocket 경로가 /ws/exercise/{user_id}가 되도록 함
app.include_router(realtime_router.router)                                 # /ws/exercise/* & /api/v1/realtime/*
app.include_router(adapter_router.router)                                  # /api/v1/adapter/*

# ==========================================
# [NEW] LLM 추론 기능 라우터 등록 -> /api/v1/llm/...
# ==========================================
app.include_router(exercise_router, prefix="/api/v1/llm")
app.include_router(analysis_router, prefix="/api/v1/llm")
app.include_router(recommendation_router, prefix="/api/v1/llm")
app.include_router(test_router, prefix="/api/v1/llm")  # 테스트 페이지


# ==========================================
# 에러 알림 (Mattermost)
# ==========================================
MM_WEBHOOK_URL = os.getenv("MM_WEBHOOK_URL")


def send_mattermost_alert(error_msg: str):
    """Mattermost로 에러 알림 전송"""
    if not MM_WEBHOOK_URL:
        return

    payload = {
        "text": f"# :alert_siren: **[Server Error]** :alert_siren: \n```log\n{error_msg}\n```",
        "username": "Backend Error Bot",
        "icon_url": "https://mattermost.com/wp-content/uploads/2022/02/icon_WS.png",
    }

    try:
        requests.post(MM_WEBHOOK_URL, json=payload, timeout=2)
    except Exception as e:
        print(f"[Mattermost] Alert failed: {e}")


@app.middleware("http")
async def catch_exceptions_middleware(request: Request, call_next):
    """전역 예외 처리 미들웨어"""
    try:
        return await call_next(request)
    except Exception as exc:
        error_trace = traceback.format_exc()
        print(f"[SERVER ERROR] {error_trace}")
        send_mattermost_alert(error_trace)
        return JSONResponse(
            status_code=500,
            content={"message": "Internal Server Error. 관리자에게 알림이 전송되었습니다."}
        )


# ==========================================
# Health Check
# ==========================================
@app.get("/", tags=["Health"])
def health_check():
    """서버 상태 확인"""
    return {"status": "ok", "message": "FIT-BOSS Backend is running!"}


@app.get("/api/v1/health", tags=["Health"])
def api_health_check():
    """API 상태 확인"""
    return {"status": "ok", "version": "1.0.0"}