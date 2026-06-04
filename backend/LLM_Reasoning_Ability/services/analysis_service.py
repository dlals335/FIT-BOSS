import json
from sqlalchemy.orm import Session
from sqlalchemy import desc, func
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta

import sys
sys.path.append('..')

from db.models import User, HealthLog, GameLog, Sport
from .llm_service import GeminiService
from .muscle_activity_service import MuscleActivityService
from ..schemas import WorkoutAnalysisReq, WorkoutAnalysisRes, MuscleAnalysis


class AnalysisService:
    """운동 분석 서비스"""

    def __init__(self, db: Session):
        self.db = db
        self.gemini = GeminiService()
        self.muscle_service = MuscleActivityService(db)

    async def analyze_workout(self, req: WorkoutAnalysisReq) -> WorkoutAnalysisRes:
        """
        사용자의 운동 데이터 분석

        Args:
            req: 분석 요청

        Returns:
            분석 결과
        """
        # 1. 사용자 정보 조회
        user = self.db.query(User).filter(User.user_id == req.user_id).first()
        if not user:
            raise ValueError(f"사용자를 찾을 수 없습니다: {req.user_id}")

        # 2. 신체 정보 조회 (최신 HealthLog에서)
        latest_health_log = (
            self.db.query(HealthLog)
            .filter(HealthLog.user_id == req.user_id)
            .order_by(desc(HealthLog.recorded_at))
            .first()
        )

        # 3. 운동 기록 조회
        workout_history = self._get_workout_history(req.user_id, req.days)

        # 4. 근활성도 데이터 조회
        muscle_activities = self.muscle_service.get_muscle_activities_by_user(
            req.user_id, req.days
        )

        # 5. 통계 계산
        total_workouts = len(workout_history)
        total_calories = sum(w.get('calories', 0) for w in workout_history)

        # 6. LLM 분석 데이터 구성
        user_data = {
            "height": user.height,
            "weight": user.weight,
            "gender": user.gender,
            "skeletal_muscle": None,
            "body_fat": None,
            "analysis_days": req.days,
            "workout_history": workout_history,
            "muscle_activities": muscle_activities
        }

        # 7. LLM 분석 호출
        llm_response = await self.gemini.analyze_workout(user_data)

        # 8. 응답 파싱
        analysis_result = self._parse_analysis_response(llm_response)

        return WorkoutAnalysisRes(
            user_id=req.user_id,
            analysis_period=f"최근 {req.days}일",
            total_workouts=total_workouts,
            total_calories=total_calories,
            muscle_analysis=analysis_result.get("muscle_analysis", []),
            strengths=analysis_result.get("strengths", []),
            weaknesses=analysis_result.get("weaknesses", []),
            overall_assessment=analysis_result.get("overall_assessment", "분석 결과를 생성할 수 없습니다."),
            generated_at=datetime.now()
        )

    def _get_workout_history(self, user_id: int, days: int) -> List[Dict[str, Any]]:
        """운동 기록 조회"""
        start_date = datetime.now() - timedelta(days=days)

        # HealthLog와 GameLog 조인하여 조회
        records = (
            self.db.query(HealthLog, GameLog, Sport)
            .outerjoin(GameLog, HealthLog.health_log_id == GameLog.health_log_id)
            .join(Sport, HealthLog.sports_id == Sport.sports_id)
            .filter(
                HealthLog.user_id == user_id,
                HealthLog.recorded_at >= start_date
            )
            .order_by(desc(HealthLog.recorded_at))
            .all()
        )

        history = []
        for health_log, game_log, sport in records:
            record = {
                "date": health_log.recorded_at.strftime("%Y-%m-%d") if health_log.recorded_at else None,
                "sport_name": sport.name if sport else None,
                "sports_part_name": sport.sports_part_name if sport else None,
                "sets": health_log.set_count,
                "reps": health_log.count,
                "accuracy": 0,
                "calories": game_log.burned_calories if game_log else 0,
                "play_time": game_log.play_time if game_log else 0
            }
            history.append(record)

        return history

    def _parse_analysis_response(self, response: Optional[str]) -> Dict[str, Any]:
        """LLM 응답 파싱"""
        if not response:
            return {
                "strengths": [],
                "weaknesses": [],
                "muscle_analysis": [],
                "overall_assessment": "분석 결과를 생성할 수 없습니다."
            }

        try:
            # JSON 부분 추출
            json_start = response.find("{")
            json_end = response.rfind("}") + 1

            if json_start != -1 and json_end > json_start:
                json_str = response[json_start:json_end]
                data = json.loads(json_str)

                # muscle_analysis를 MuscleAnalysis 객체로 변환
                muscle_analysis = []
                for item in data.get("muscle_analysis", []):
                    muscle_analysis.append(MuscleAnalysis(
                        muscle_name=item.get("muscle_name", ""),
                        avg_activity=item.get("avg_activity", 0),
                        trend=item.get("trend", "stable"),
                        recommendation=item.get("recommendation", "")
                    ))

                return {
                    "strengths": data.get("strengths", []),
                    "weaknesses": data.get("weaknesses", []),
                    "muscle_analysis": muscle_analysis,
                    "overall_assessment": data.get("overall_assessment", "")
                }

        except json.JSONDecodeError:
            pass

        # JSON 파싱 실패 시 텍스트 그대로 반환
        return {
            "strengths": [],
            "weaknesses": [],
            "muscle_analysis": [],
            "overall_assessment": response
        }

    def get_workout_summary(self, user_id: int, days: int = 7) -> Dict[str, Any]:
        """
        간단한 운동 요약 (LLM 호출 없이)

        Args:
            user_id: 사용자 ID
            days: 분석 기간

        Returns:
            운동 요약 데이터
        """
        workout_history = self._get_workout_history(user_id, days)
        muscle_stats = self.muscle_service.calculate_muscle_stats(user_id, days)

        # 운동 종목별 통계
        sport_stats = {}
        for record in workout_history:
            sport_name = record.get("sport_name", "Unknown")
            if sport_name not in sport_stats:
                sport_stats[sport_name] = {
                    "count": 0,
                    "total_reps": 0,
                    "total_calories": 0,
                    "avg_accuracy": []
                }
            sport_stats[sport_name]["count"] += 1
            sport_stats[sport_name]["total_reps"] += record.get("reps", 0)
            sport_stats[sport_name]["total_calories"] += record.get("calories", 0)
            if record.get("accuracy"):
                sport_stats[sport_name]["avg_accuracy"].append(record["accuracy"])

        # 평균 정확도 계산
        for sport in sport_stats:
            acc_list = sport_stats[sport]["avg_accuracy"]
            sport_stats[sport]["avg_accuracy"] = (
                sum(acc_list) / len(acc_list) if acc_list else 0
            )

        return {
            "user_id": user_id,
            "period_days": days,
            "total_workouts": len(workout_history),
            "total_calories": sum(r.get("calories", 0) for r in workout_history),
            "sport_stats": sport_stats,
            "muscle_stats": muscle_stats
        }
