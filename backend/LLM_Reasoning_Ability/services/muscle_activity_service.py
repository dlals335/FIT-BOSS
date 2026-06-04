from sqlalchemy.orm import Session
from sqlalchemy import desc
from typing import Optional, Dict, List, Any, Union
from datetime import datetime

import sys
sys.path.append('..')

from db.models import HealthLog, Sport, User
from ..config import SPORT_MUSCLE_MAPPING, SPORT_ID_MUSCLE_MAPPING, MUSCLE_NAME_KR
from ..schemas import MuscleActivityReq, MuscleActivityRes


class MuscleActivityService:
    """근활성도 저장 및 조회 서비스"""

    def __init__(self, db: Session):
        self.db = db

    def save_muscle_activity(self, req: MuscleActivityReq) -> MuscleActivityRes:
        """
        근활성도 데이터 저장

        Args:
            req: 근활성도 저장 요청

        Returns:
            저장 결과
        """
        try:
            # 기존 health_log_id가 있으면 업데이트, 없으면 새로 생성
            if req.health_log_id:
                health_log = self.db.query(HealthLog).filter(
                    HealthLog.health_log_id == req.health_log_id
                ).first()

                if health_log:
                    health_log.muscle_activity = req.muscle_activity
                    self.db.commit()
                    return MuscleActivityRes(
                        success=True,
                        message="근활성도 데이터가 업데이트되었습니다.",
                        health_log_id=health_log.health_log_id
                    )

            # 새 HealthLog 생성
            health_log = HealthLog(
                user_id=req.user_id,
                sports_id=req.sports_id,
                set_count=0,
                count=0,
                plan_achieved=0.0,
                muscle_activity=req.muscle_activity
            )
            self.db.add(health_log)
            self.db.commit()
            self.db.refresh(health_log)

            return MuscleActivityRes(
                success=True,
                message="근활성도 데이터가 저장되었습니다.",
                health_log_id=health_log.health_log_id
            )

        except Exception as e:
            self.db.rollback()
            return MuscleActivityRes(
                success=False,
                message=f"저장 실패: {str(e)}",
                health_log_id=None
            )

    def get_muscle_activities_by_user(
        self,
        user_id: int,
        days: int = 7,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """
        사용자의 근활성도 기록 조회

        Args:
            user_id: 사용자 ID
            days: 조회 기간 (일)
            limit: 최대 조회 건수

        Returns:
            근활성도 기록 리스트
        """
        from datetime import timedelta

        start_date = datetime.now() - timedelta(days=days)

        health_logs = (
            self.db.query(HealthLog)
            .join(Sport, HealthLog.sports_id == Sport.sports_id)
            .filter(
                HealthLog.user_id == user_id,
                HealthLog.recorded_at >= start_date,
                HealthLog.muscle_activity.isnot(None)
            )
            .order_by(desc(HealthLog.recorded_at))
            .limit(limit)
            .all()
        )

        results = []
        for log in health_logs:
            # sports_id로 타겟 근육 조회
            target_muscles = SPORT_ID_MUSCLE_MAPPING.get(log.sports_id, [])
            target_muscle_kr = ", ".join([MUSCLE_NAME_KR.get(m, m) for m in target_muscles]) if target_muscles else None

            results.append({
                "health_log_id": log.health_log_id,
                "date": log.recorded_at.strftime("%Y-%m-%d") if log.recorded_at else None,
                "sports_id": log.sports_id,
                "sport_name": log.sport.name if log.sport else None,
                "sports_part_name": log.sport.sports_part_name if log.sport else None,
                "target_muscles": target_muscles,
                "target_muscle_kr": target_muscle_kr,
                "muscle_activity": log.muscle_activity,
                "sets": log.set_count,
                "reps": log.count
            })

        return results

    def get_target_muscle_for_sport(self, sport_name: str) -> Optional[str]:
        """
        운동 종목에 해당하는 타겟 근육 반환

        Args:
            sport_name: 운동 종목명

        Returns:
            타겟 근육명 (없으면 None)
        """
        sport_name_lower = sport_name.lower()
        return SPORT_MUSCLE_MAPPING.get(sport_name_lower)

    def get_muscle_name_kr(self, muscle_name: str) -> str:
        """
        근육명의 한글명 반환

        Args:
            muscle_name: 영문 근육명

        Returns:
            한글 근육명
        """
        return MUSCLE_NAME_KR.get(muscle_name, muscle_name)

    def calculate_muscle_stats(
        self,
        user_id: int,
        days: int = 7
    ) -> Dict[str, Any]:
        """
        사용자의 근활성도 통계 계산

        Args:
            user_id: 사용자 ID
            days: 분석 기간 (일)

        Returns:
            운동 종목별/근육별 통계 데이터
        """
        activities = self.get_muscle_activities_by_user(user_id, days)

        if not activities:
            return {"message": "데이터 없음", "stats": {}, "muscle_stats": {}}

        # 운동 종목별 데이터 집계
        sport_stats = {}
        # 근육별 데이터 집계
        muscle_stats = {}

        for activity in activities:
            sport_name = activity.get("sport_name", "Unknown")
            muscle_value = activity.get("muscle_activity")
            target_muscles = activity.get("target_muscles", [])

            if muscle_value is None:
                continue

            # 운동 종목별 통계
            if sport_name not in sport_stats:
                sport_stats[sport_name] = {
                    "values": [],
                    "count": 0,
                    "total": 0,
                    "target_muscles": target_muscles
                }

            sport_stats[sport_name]["values"].append(muscle_value)
            sport_stats[sport_name]["count"] += 1
            sport_stats[sport_name]["total"] += muscle_value

            # 근육별 통계 (좌/우 분리)
            for muscle in target_muscles:
                if muscle not in muscle_stats:
                    muscle_stats[muscle] = {
                        "values": [],
                        "count": 0,
                        "total": 0,
                        "muscle_name_kr": MUSCLE_NAME_KR.get(muscle, muscle)
                    }
                muscle_stats[muscle]["values"].append(muscle_value)
                muscle_stats[muscle]["count"] += 1
                muscle_stats[muscle]["total"] += muscle_value

        # 운동 종목별 평균 및 트렌드 계산
        sport_result = {}
        for sport, stats in sport_stats.items():
            values = stats["values"]
            avg = stats["total"] / stats["count"] if stats["count"] > 0 else 0
            trend = self._calculate_trend(values)

            sport_result[sport] = {
                "avg_activity": round(avg, 2),
                "count": stats["count"],
                "trend": trend,
                "target_muscles": stats["target_muscles"]
            }

        # 근육별 평균 및 트렌드 계산
        muscle_result = {}
        for muscle, stats in muscle_stats.items():
            values = stats["values"]
            avg = stats["total"] / stats["count"] if stats["count"] > 0 else 0
            trend = self._calculate_trend(values)

            muscle_result[muscle] = {
                "muscle_name_kr": stats["muscle_name_kr"],
                "avg_activity": round(avg, 2),
                "count": stats["count"],
                "trend": trend
            }

        return {
            "stats": sport_result,
            "muscle_stats": muscle_result,
            "total_records": len(activities)
        }

    def _calculate_trend(self, values: List) -> str:
        """트렌드 계산 (최근 값 vs 이전 값)"""
        if len(values) < 2:
            return "stable"

        half = len(values) // 2
        recent = sum(values[:half]) / half if half > 0 else 0
        older = sum(values[half:]) / (len(values) - half) if (len(values) - half) > 0 else 0

        if recent > older * 1.1:
            return "improving"
        elif recent < older * 0.9:
            return "declining"
        return "stable"
