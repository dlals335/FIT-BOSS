"""
FIT-BOSS 7-Day Growth Scenario Dummy Data
- muscle_activity: 50 -> 90 (progressive increase)
- Various sports: DumbbellCurl, Squat, SideLunge
- Daily sets/reps gradually increase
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

def insert_growth_data():
    db: Session = SessionLocal()

    try:
        # 1. User lookup
        user = db.query(User).filter(User.email == TEST_USER_EMAIL).first()
        if not user:
            logger.error(f"User not found: {TEST_USER_EMAIL}")
            return

        logger.info(f"[OK] User found: {user.name} (user_id: {user.user_id})")

        # 2. Clean up existing data (last 14 days)
        two_weeks_ago = datetime.now() - timedelta(days=14)
        deleted_health = db.query(HealthLog).filter(
            HealthLog.user_id == user.user_id,
            HealthLog.recorded_at >= two_weeks_ago
        ).delete()
        deleted_body = db.query(BodyLog).filter(
            BodyLog.user_id == user.user_id,
            BodyLog.recorded_at >= two_weeks_ago
        ).delete()
        logger.info(f"[CLEANUP] Deleted: health_logs {deleted_health}, body_logs {deleted_body}")

        # 3. Insert body_log (improving body composition)
        body_log = BodyLog(
            user_id=user.user_id,
            recorded_at=datetime.now(),
            height=175.0,
            weight=76.0,
            skeletal_muscle=27.0,
            body_fat=24.0,
            has_disease=False
        )
        db.add(body_log)
        logger.info("[OK] body_logs inserted: skeletal_muscle=27kg, body_fat=24%")

        # 4. 7-Day Progressive Growth Data
        growth_data = [
            {"days_ago": 7, "workouts": [{"sport_id": 2, "sets": [(1, 10, 50), (2, 8, 52)]}]},
            {"days_ago": 6, "workouts": [
                {"sport_id": 2, "sets": [(1, 10, 55), (2, 10, 58)]},
                {"sport_id": 3, "sets": [(1, 12, 52), (2, 10, 55)]}
            ]},
            {"days_ago": 5, "workouts": [
                {"sport_id": 3, "sets": [(1, 12, 60), (2, 12, 62), (3, 10, 65)]},
                {"sport_id": 1, "sets": [(1, 10, 58), (2, 10, 60)]}
            ]},
            {"days_ago": 4, "workouts": [
                {"sport_id": 2, "sets": [(1, 12, 65), (2, 12, 68), (3, 10, 70)]},
                {"sport_id": 1, "sets": [(1, 12, 62), (2, 12, 65)]}
            ]},
            {"days_ago": 3, "workouts": [
                {"sport_id": 3, "sets": [(1, 15, 72), (2, 12, 75), (3, 10, 78)]},
                {"sport_id": 2, "sets": [(1, 12, 70), (2, 12, 73), (3, 10, 75)]}
            ]},
            {"days_ago": 2, "workouts": [
                {"sport_id": 1, "sets": [(1, 15, 78), (2, 15, 80), (3, 12, 82)]},
                {"sport_id": 3, "sets": [(1, 15, 80), (2, 12, 82), (3, 10, 85)]}
            ]},
            {"days_ago": 1, "workouts": [
                {"sport_id": 2, "sets": [(1, 15, 85), (2, 15, 88), (3, 12, 90), (4, 10, 92)]},
                {"sport_id": 3, "sets": [(1, 15, 85), (2, 15, 88), (3, 12, 90)]},
                {"sport_id": 1, "sets": [(1, 12, 82), (2, 12, 85)]}
            ]},
        ]

        inserted_count = 0
        for day_data in growth_data:
            recorded_at = datetime.now() - timedelta(days=day_data["days_ago"])
            for workout in day_data["workouts"]:
                for set_num, reps, activity in workout["sets"]:
                    health_log = HealthLog(
                        user_id=user.user_id,
                        sports_id=workout["sport_id"],
                        recorded_at=recorded_at,
                        set_count=set_num,
                        count=reps,
                        plan_achieved=100.0,
                        muscle_activity=activity
                    )
                    db.add(health_log)
                    inserted_count += 1

        logger.info(f"[OK] health_logs inserted: {inserted_count} records")

        db.commit()
        logger.info("\n" + "="*60)
        logger.info("7-DAY GROWTH SCENARIO DATA INSERTED!")
        logger.info("="*60)

    except Exception as e:
        db.rollback()
        logger.error(f"Error: {e}")
        raise
    finally:
        db.close()

if __name__ == "__main__":
    insert_growth_data()
