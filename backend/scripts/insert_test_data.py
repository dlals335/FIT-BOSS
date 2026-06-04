"""
FIT-BOSS LLM 추천 로직 테스트용 더미 데이터 삽입 스크립트
시나리오: 상체 과훈련 + 하체 부족 + 운동 부족 체형
기대 결과: AI가 하체 운동(스쿼트, 사이드런지)을 추천해야 함
"""
import sys
import os
import logging

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)

from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from db.database import SessionLocal
from db.models import User, BodyLog, HealthLog

# 테스트용 가상 이메일 (실제 이메일로 교체하여 사용)
TEST_USER_EMAIL = "testuser@example.com"

def insert_test_data():
    db: Session = SessionLocal()

    try:
        # 1. 사용자 조회
        user = db.query(User).filter(User.email == TEST_USER_EMAIL).first()

        if not user:
            logger.error(f"User not found: {TEST_USER_EMAIL}")
            logger.info("Please login first to create user.")
            return

        logger.info(f"[OK] User found: {user.name} (user_id: {user.user_id})")

        # 2. 기존 테스트 데이터 정리 (최근 7일 이내 데이터)
        week_ago = datetime.now() - timedelta(days=7)

        deleted_health = db.query(HealthLog).filter(
            HealthLog.user_id == user.user_id,
            HealthLog.recorded_at >= week_ago
        ).delete()

        deleted_body = db.query(BodyLog).filter(
            BodyLog.user_id == user.user_id,
            BodyLog.recorded_at >= week_ago
        ).delete()

        logger.info(f"[CLEANUP] Deleted: health_logs {deleted_health}, body_logs {deleted_body}")

        # 3. body_logs: 운동 부족 체형 데이터 삽입
        body_log = BodyLog(
            user_id=user.user_id,
            recorded_at=datetime.now(),
            height=175.0,
            weight=78.0,
            skeletal_muscle=25.0,
            body_fat=26.5,
            has_disease=False
        )
        db.add(body_log)
        logger.info("[OK] body_logs inserted: skeletal_muscle=25kg, body_fat=26.5%")

        # 4. health_logs: 최근 3일간 상체(이두) 과훈련 데이터
        test_data = [
            {"days_ago": 3, "sets": [(1, 15, 82), (2, 12, 85), (3, 10, 88), (4, 8, 90)]},
            {"days_ago": 2, "sets": [(1, 15, 84), (2, 12, 87), (3, 10, 89), (4, 8, 91)]},
            {"days_ago": 1, "sets": [(1, 15, 85), (2, 12, 88), (3, 10, 90), (4, 8, 92)]},
        ]

        inserted_count = 0
        for day_data in test_data:
            recorded_at = datetime.now() - timedelta(days=day_data["days_ago"])

            for set_num, count, muscle_activity in day_data["sets"]:
                health_log = HealthLog(
                    user_id=user.user_id,
                    sports_id=2,  # DumbbellCurl
                    recorded_at=recorded_at,
                    set_count=set_num,
                    count=count,
                    plan_achieved=100.0,
                    muscle_activity=muscle_activity
                )
                db.add(health_log)
                inserted_count += 1

        logger.info(f"[OK] health_logs inserted: {inserted_count} records (dumbbell curl, muscle_activity 82~92)")

        db.commit()
        logger.info("\n" + "="*50)
        logger.info("TEST DATA INSERTION COMPLETE!")
        logger.info("="*50)

    except Exception as e:
        db.rollback()
        logger.error(f"Error: {e}")
        raise
    finally:
        db.close()

if __name__ == "__main__":
    insert_test_data()
