import json
from sqlalchemy.orm import Session
from sqlalchemy import desc
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta

from db.models import User, HealthLog, GameLog, Sport, BodyLog
from services.llm_service import GeminiService, SPORT_ID_MUSCLE_MAPPING, MUSCLE_NAME_KR
from schemas.llm_schemas import (
    RecommendationReq,
    RoutineRecommendationRes,
    ExerciseRecommendation,
    QuickRecommendationRes
)


class RecommendationService:
    """운동 루틴 추천 서비스"""

    def __init__(self, db: Session):
        self.db = db
        self.gemini = GeminiService()

    async def recommend_routine(self, req: RecommendationReq) -> RoutineRecommendationRes:
        """맞춤 운동 루틴 추천 (LLM 기반)"""

        # 1. 사용자 정보 조회
        user = self.db.query(User).filter(User.user_id == req.user_id).first()
        if not user:
            raise ValueError(f"사용자를 찾을 수 없습니다: {req.user_id}")

        # 2. 신체 정보 조회 (BodyLog에서 - 구조 변경 반영)
        latest_body_log = (
            self.db.query(BodyLog)
            .filter(BodyLog.user_id == req.user_id)
            .order_by(desc(BodyLog.recorded_at))
            .first()
        )

        # 3. 최근 운동 기록 조회
        workout_history = self._get_recent_workouts(req.user_id, days=14)

        # 4. 근활성도 통계
        muscle_stats = self._calculate_muscle_stats(req.user_id, days=14)

        # 5. LLM 추천 데이터 구성
        user_data = {
            "height": user.height,
            "weight": user.weight,
            "gender": user.gender,
            "skeletal_muscle": latest_body_log.skeletal_muscle if latest_body_log else None,
            "body_fat": latest_body_log.body_fat if latest_body_log else None,
            "goal": req.goal or user.exercise_goal,
            "workout_history": workout_history,
            "muscle_stats": muscle_stats
        }

        # 6. LLM 추천 호출
        llm_response = await self.gemini.recommend_routine(user_data)

        # 7. 응답 파싱
        recommendation_result = self._parse_recommendation_response(llm_response)

        return RoutineRecommendationRes(
            user_id=req.user_id,
            recommended_exercises=recommendation_result.get("recommended_exercises", []),
            focus_area=recommendation_result.get("focus_area", "전신"),
            reasoning=recommendation_result.get("reasoning", ""),
            next_workout_suggestion=recommendation_result.get("next_workout_suggestion", ""),
            generated_at=datetime.now()
        )

    def get_quick_recommendation(self, user_id: int) -> QuickRecommendationRes:
        """빠른 추천 (LLM 호출 없이 규칙 기반)"""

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
        muscle_stats = self._calculate_muscle_stats(user_id, days=7)

        # 약한 근육 찾기
        weak_muscles = []
        stats = muscle_stats.get("muscle_stats", {})
        for muscle, data in stats.items():
            if data.get("trend") == "declining" or data.get("avg_activity", 0) < 30:
                weak_muscles.append(data.get("muscle_name_kr", muscle))

        return QuickRecommendationRes(
            user_id=user_id,
            recommended_focus=min_part,
            reason=f"최근 {min_part} 운동이 부족합니다.",
            weak_muscles=weak_muscles,
            body_part_stats=body_part_count,
            suggestion=f"{min_part} 운동을 추천드립니다."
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
            # muscle_activity 추출
            muscle_value = self._extract_muscle_value(health_log.muscle_activity)

            record = {
                "date": health_log.recorded_at.strftime("%Y-%m-%d") if health_log.recorded_at else None,
                "sport_name": sport.name if sport else None,
                "sports_part_name": sport.sports_part_name if sport else None,
                "sets": health_log.set_count,
                "reps": health_log.count,
                "muscle_activity": muscle_value,  # 근활성도 추가
                "accuracy": 0,  # avg_accuracy 컬럼 제거됨
                "calories": game_log.burned_calories if game_log else 0
            }
            history.append(record)

        return history

    def _calculate_muscle_stats(self, user_id: int, days: int) -> Dict[str, Any]:
        """근활성도 통계 계산"""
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
            .all()
        )

        if not health_logs:
            return {"message": "데이터 없음", "stats": {}, "muscle_stats": {}}

        muscle_stats = {}
        for log in health_logs:
            target_muscles = SPORT_ID_MUSCLE_MAPPING.get(log.sports_id, [])
            raw_activity = log.muscle_activity

            if raw_activity is None:
                continue

            # muscle_activity가 dict/JSON인 경우 int 값 추출
            muscle_value = self._extract_muscle_value(raw_activity)
            if muscle_value is None:
                continue

            for muscle in target_muscles:
                if muscle not in muscle_stats:
                    muscle_stats[muscle] = {
                        "values": [],
                        "muscle_name_kr": MUSCLE_NAME_KR.get(muscle, muscle)
                    }
                muscle_stats[muscle]["values"].append(muscle_value)

        # 평균 및 트렌드 계산
        result = {}
        for muscle, stats in muscle_stats.items():
            values = stats["values"]
            avg = sum(values) / len(values) if values else 0
            trend = self._calculate_trend(values)

            result[muscle] = {
                "muscle_name_kr": stats["muscle_name_kr"],
                "avg_activity": round(avg, 2),
                "count": len(values),
                "trend": trend
            }

        return {"muscle_stats": result, "total_records": len(health_logs)}

    def _extract_muscle_value(self, raw_activity) -> Optional[int]:
        """muscle_activity에서 int 값 추출 (dict/int 모두 처리)"""
        # 이미 int인 경우
        if isinstance(raw_activity, (int, float)):
            return int(raw_activity)

        # dict/JSON인 경우 - 여러 키 패턴 시도
        if isinstance(raw_activity, dict):
            # 가능한 키들: value, avg, emg, muscle_activity 등
            for key in ['value', 'avg', 'emg', 'avg_emg', 'muscle_activity', 'activity']:
                if key in raw_activity:
                    val = raw_activity[key]
                    if isinstance(val, (int, float)):
                        return int(val)

            # dict에 숫자 값이 하나만 있으면 그걸 사용
            numeric_values = [v for v in raw_activity.values() if isinstance(v, (int, float))]
            if len(numeric_values) == 1:
                return int(numeric_values[0])

            # 여러 값이 있으면 평균
            if numeric_values:
                return int(sum(numeric_values) / len(numeric_values))

        return None

    def _calculate_trend(self, values: List) -> str:
        """트렌드 계산"""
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

    def _parse_recommendation_response(self, response: Optional[str]) -> Dict[str, Any]:
        """LLM 응답 파싱"""
        if not response:
            return self._get_default_recommendation()

        try:
            json_start = response.find("{")
            json_end = response.rfind("}") + 1

            if json_start != -1 and json_end > json_start:
                json_str = response[json_start:json_end]
                data = json.loads(json_str)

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

    def get_workout_stats_for_chart(self, user_id: int, days: int = 14) -> Dict[str, Any]:
        """차트용 운동 통계 데이터 조회 (칼로리 포함)"""
        from collections import defaultdict

        # MET 계수 (운동 종목별)
        MET_COEFFICIENTS = {
            1: 5.0,  # SideLunge - 중강도
            2: 3.0,  # DumbbellCurl - 저강도
            3: 5.0,  # Squat - 중강도
        }
        DEFAULT_MET = 4.0

        start_date = datetime.now() - timedelta(days=days)

        # 사용자 체중 조회 (최신 body_log)
        latest_body = (
            self.db.query(BodyLog)
            .filter(BodyLog.user_id == user_id)
            .order_by(desc(BodyLog.recorded_at))
            .first()
        )
        user_weight = latest_body.weight if latest_body and latest_body.weight else 65.0

        # 운동 기록 조회
        records = (
            self.db.query(HealthLog, Sport)
            .join(Sport, HealthLog.sports_id == Sport.sports_id)
            .filter(
                HealthLog.user_id == user_id,
                HealthLog.recorded_at >= start_date
            )
            .order_by(HealthLog.recorded_at)
            .all()
        )

        # 날짜별 집계
        daily_stats = defaultdict(lambda: {
            "total_sets": 0,
            "total_reps": 0,
            "muscle_activities": [],
            "sports": set(),
            "calories": 0.0
        })

        for health_log, sport in records:
            date_key = health_log.recorded_at.strftime("%Y-%m-%d")
            daily_stats[date_key]["total_sets"] += health_log.set_count or 0
            daily_stats[date_key]["total_reps"] += health_log.count or 0
            if health_log.muscle_activity:
                daily_stats[date_key]["muscle_activities"].append(health_log.muscle_activity)
            daily_stats[date_key]["sports"].add(sport.name if sport else "Unknown")

            # 칼로리 계산: MET * 3.5 * weight * minutes / 200
            met = MET_COEFFICIENTS.get(health_log.sports_id, DEFAULT_MET)
            reps = health_log.count or 0
            # 운동 시간 추정: 1rep = 약 4초, 세트당 휴식 30초
            exercise_minutes = (reps * 4) / 60 + 0.5
            base_calories = (met * 3.5 * user_weight * exercise_minutes) / 200

            # 근활성도 반영 (활성도가 높을수록 칼로리 증가)
            activity = health_log.muscle_activity or 50
            activity_multiplier = activity / 70  # 70을 기준으로 보정
            calories = base_calories * activity_multiplier

            daily_stats[date_key]["calories"] += calories

        # 부위별 집계 (레이더 차트용)
        part_stats = defaultdict(lambda: {"count": 0, "total_activity": 0})
        for health_log, sport in records:
            part = sport.sports_part_name if sport and sport.sports_part_name else "전신"
            part_stats[part]["count"] += 1
            if health_log.muscle_activity:
                part_stats[part]["total_activity"] += health_log.muscle_activity

        # 응답 데이터 구성
        chart_data = []
        total_calories = 0.0
        for date_key in sorted(daily_stats.keys()):
            stats = daily_stats[date_key]
            avg_activity = (
                sum(stats["muscle_activities"]) / len(stats["muscle_activities"])
                if stats["muscle_activities"] else 0
            )
            daily_calories = stats["calories"]
            total_calories += daily_calories

            chart_data.append({
                "date": date_key,
                "avg_muscle_activity": round(avg_activity, 1),
                "total_sets": stats["total_sets"],
                "total_reps": stats["total_reps"],
                "calories": round(daily_calories, 1),
                "sports": list(stats["sports"])
            })

        # 부위별 데이터 (레이더 차트용)
        radar_data = []
        for part, stats in part_stats.items():
            avg = stats["total_activity"] / stats["count"] if stats["count"] else 0
            radar_data.append({
                "part": part,
                "count": stats["count"],
                "avg_activity": round(avg, 1)
            })

        return {
            "user_id": user_id,
            "period_days": days,
            "total_workouts": len(records),
            "total_calories": round(total_calories, 1),
            "user_weight": user_weight,
            "daily_data": chart_data,
            "part_data": radar_data
        }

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
