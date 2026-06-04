"""Test data verification script - Development utility"""
import sys
import os
import logging

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)

from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from db.database import SessionLocal
from db.models import User, BodyLog, HealthLog, Sport

# 테스트용 가상 이메일 (실제 이메일로 교체하여 사용)
TEST_USER_EMAIL = "testuser@example.com"

def check_test_data():
    db: Session = SessionLocal()

    try:
        # 1. User check
        user = db.query(User).filter(User.email == TEST_USER_EMAIL).first()
        if not user:
            logger.error(f"User not found: {TEST_USER_EMAIL}")
            return

        logger.info(f"[USER] user_id={user.user_id}, name={user.name}")
        logger.info(f"       height={user.height}, weight={user.weight}, gender={user.gender}")
        logger.info("")

        # 2. BodyLog check
        body_log = db.query(BodyLog).filter(BodyLog.user_id == user.user_id).order_by(BodyLog.recorded_at.desc()).first()
        if body_log:
            logger.info(f"[BODY_LOG] skeletal_muscle={body_log.skeletal_muscle}kg, body_fat={body_log.body_fat}%")
            logger.info(f"           recorded_at={body_log.recorded_at}")
        else:
            logger.info("[BODY_LOG] No data")
        logger.info("")

        # 3. HealthLog check (recent 14 days)
        start_date = datetime.now() - timedelta(days=14)
        health_logs = (
            db.query(HealthLog, Sport)
            .join(Sport, HealthLog.sports_id == Sport.sports_id)
            .filter(
                HealthLog.user_id == user.user_id,
                HealthLog.recorded_at >= start_date
            )
            .order_by(HealthLog.recorded_at.desc())
            .all()
        )

        logger.info(f"[HEALTH_LOGS] Total: {len(health_logs)} records in last 14 days")
        logger.info("-" * 70)

        if health_logs:
            for hl, sport in health_logs:
                logger.info(f"  {hl.recorded_at.strftime('%Y-%m-%d %H:%M')} | {sport.name:10} | "
                      f"set={hl.set_count}, reps={hl.count}, muscle_activity={hl.muscle_activity}")
        else:
            logger.info("  No health logs found!")

        logger.info("-" * 70)

        # 4. Summary by sport
        logger.info("\n[SUMMARY BY SPORT]")
        sport_summary = {}
        for hl, sport in health_logs:
            if sport.name not in sport_summary:
                sport_summary[sport.name] = {"count": 0, "total_activity": 0, "activities": []}
            sport_summary[sport.name]["count"] += 1
            if hl.muscle_activity:
                sport_summary[sport.name]["total_activity"] += hl.muscle_activity
                sport_summary[sport.name]["activities"].append(hl.muscle_activity)

        for sport_name, data in sport_summary.items():
            avg_activity = data["total_activity"] / len(data["activities"]) if data["activities"] else 0
            logger.info(f"  {sport_name}: {data['count']} records, avg_muscle_activity={avg_activity:.1f}")

    except Exception as e:
        logger.error(f"Error: {e}")
        raise
    finally:
        db.close()

if __name__ == "__main__":
    check_test_data()
