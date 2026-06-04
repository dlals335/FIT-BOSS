import json
from sqlalchemy.orm import Session
from sqlalchemy import desc
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta

import sys
sys.path.append('..')

from db.models import User, HealthLog, GameLog, Sport
from .llm_service import GeminiService
from .muscle_activity_service import MuscleActivityService
from ..schemas import (
    RecommendationReq,
    RoutineRecommendationRes,
    ExerciseRecommendation
)


class RecommendationService:
    """운동 루틴 추천 서비스"""

    def __init__(self, db: Session):
        self.db = db
        self.gemini = GeminiService()
        self.muscle_service = MuscleActivityService(db)

    async def recommend_routine(self, req: RecommendationReq) -> RoutineRecommendationRes:
        """
        맞춤 운동 루틴 추천

        Args:
            req: 추천 요청

        Returns:
            추천 결과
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

        # 3. 최근 운동 기록 조회
        workout_history = self._get_recent_workouts(req.user_id, days=14)

        # 4. 근활성도 데이터 조회
        muscle_activities = self.muscle_service.get_muscle_activities_by_user(
            req.user_id, days=14
        )

        # 5. 근활성도 통계
        muscle_stats = self.muscle_service.calculate_muscle_stats(req.user_id, days=14)

        # 6. LLM 추천 데이터 구성
        user_data = {
            "height": user.height,
            "weight": user.weight,
            "gender": user.gender,
            "skeletal_muscle": None,
            "body_fat": None,
            "has_disease": False,
            "goal": req.goal,
            "workout_history": workout_history,
            "muscle_activities": muscle_activities,
            "muscle_stats": muscle_stats
        }

        # 7. LLM 추천 호출
        llm_response = await self.gemini.recommend_routine(user_data)

        # 8. 응답 파싱
        recommendation_result = self._parse_recommendation_response(llm_response)

        return RoutineRecommendationRes(
            user_id=req.user_id,
            recommended_exercises=recommendation_result.get("recommended_exercises", []),
            focus_area=recommendation_result.get("focus_area", "전신"),
            reasoning=recommendation_result.get("reasoning", ""),
            next_workout_suggestion=recommendation_result.get("next_workout_suggestion", ""),
            generated_at=datetime.now()
        )

    def _get_recent_workouts(self, user_id: int, days: int) -> List[Dict[str, Any]]:
        """최근 운동 기록 조회"""
        start_date = datetime.now() - timedelta(days=days)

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
                "calories": game_log.burned_calories if game_log else 0
            }
            history.append(record)

        return history

    def _parse_recommendation_response(self, response: Optional[str]) -> Dict[str, Any]:
        """LLM 응답 파싱"""
        if not response:
            return self._get_default_recommendation()

        try:
            # JSON 부분 추출
            json_start = response.find("{")
            json_end = response.rfind("}") + 1

            if json_start != -1 and json_end > json_start:
                json_str = response[json_start:json_end]
                data = json.loads(json_str)

                # recommended_exercises를 ExerciseRecommendation 객체로 변환
                exercises = []
                for item in data.get("recommended_exercises", []):
                    exercises.append(ExerciseRecommendation(
                        exercise_name=item.get("exercise_name", ""),
                        target_muscle=item.get("target_muscle", ""),
                        sets=item.get("sets", 3),
                        reps=item.get("reps", 10),
                        reason=item.get("reason", "")
                    ))

                return {
                    "focus_area": data.get("focus_area", "전신"),
                    "recommended_exercises": exercises,
                    "reasoning": data.get("reasoning", ""),
                    "next_workout_suggestion": data.get("next_workout_suggestion", "")
                }

        except json.JSONDecodeError:
            pass

        return self._get_default_recommendation()

    def _get_default_recommendation(self) -> Dict[str, Any]:
        """기본 추천 반환 (LLM 실패 시)"""
        return {
            "focus_area": "전신",
            "recommended_exercises": [
                ExerciseRecommendation(
                    exercise_name="스쿼트",
                    target_muscle="하체",
                    sets=3,
                    reps=15,
                    reason="하체 근력 강화를 위한 기본 운동"
                ),
                ExerciseRecommendation(
                    exercise_name="사이드런지",
                    target_muscle="하체",
                    sets=3,
                    reps=12,
                    reason="하체 측면 근육 강화"
                ),
                ExerciseRecommendation(
                    exercise_name="덤벨컬",
                    target_muscle="상체",
                    sets=3,
                    reps=12,
                    reason="이두근 강화"
                )
            ],
            "reasoning": "균형 잡힌 전신 운동을 위한 기본 루틴입니다.",
            "next_workout_suggestion": "오늘은 하체 위주로 운동하시고, 다음에는 상체 운동을 권장합니다."
        }

    def get_quick_recommendation(self, user_id: int) -> Dict[str, Any]:
        """
        빠른 추천 (LLM 호출 없이 규칙 기반)

        Args:
            user_id: 사용자 ID

        Returns:
            간단한 추천 결과
        """
        # 최근 운동 기록 확인
        recent_workouts = self._get_recent_workouts(user_id, days=7)

        # 운동 부위별 횟수 집계
        body_part_count = {"하체": 0, "상체": 0, "전신": 0, "코어": 0}
        for workout in recent_workouts:
            part = workout.get("sports_part_name", "전신")
            if part in body_part_count:
                body_part_count[part] += 1

        # 가장 적게 한 부위 찾기
        min_part = min(body_part_count, key=body_part_count.get)

        # 근활성도 통계
        muscle_stats = self.muscle_service.calculate_muscle_stats(user_id, days=7)

        # 약한 근육 찾기
        weak_muscles = []
        stats = muscle_stats.get("stats", {})
        for muscle, data in stats.items():
            if data.get("trend") == "declining" or data.get("avg_activity", 0) < 30:
                weak_muscles.append(data.get("muscle_name_kr", muscle))

        return {
            "user_id": user_id,
            "recommended_focus": min_part,
            "reason": f"최근 {min_part} 운동이 부족합니다.",
            "weak_muscles": weak_muscles,
            "body_part_stats": body_part_count,
            "suggestion": f"{min_part} 운동을 추천드립니다."
        }
