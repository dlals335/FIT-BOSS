"""Check sports table - Development utility script"""
import sys
import os
import logging

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)

from db.database import SessionLocal
from db.models import Sport

def check_sports():
    db = SessionLocal()
    try:
        sports = db.query(Sport).all()
        logger.info("[SPORTS TABLE]")
        logger.info("-" * 50)
        for s in sports:
            logger.info(f"  sports_id={s.sports_id}: {s.name} [{s.sports_part_name}]")
        logger.info("-" * 50)
    finally:
        db.close()

if __name__ == "__main__":
    check_sports()
