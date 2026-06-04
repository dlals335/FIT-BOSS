import httpx
import json
from typing import Optional, Dict, Any
from ..config import GeminiConfig


class GeminiService:
    """GMS Gemini API 서비스"""

    def __init__(self):
        self.endpoint = GeminiConfig.get_endpoint()
        self.headers = GeminiConfig.get_headers()
        self.generation_config = GeminiConfig.GENERATION_CONFIG
        print(f"[GeminiService] API Key 로드됨: {bool(GeminiConfig.API_KEY)}")
        print(f"[GeminiService] Endpoint: {self.endpoint}")

    async def generate(self, prompt: str) -> Optional[str]:
        """
        Gemini API를 통해 텍스트 생성

        Args:
            prompt: 생성할 텍스트의 프롬프트

        Returns:
            생성된 텍스트 또는 None (실패 시)
        """
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": prompt}
                    ]
                }
            ],
            "generationConfig": self.generation_config
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    self.endpoint,
                    headers=self.headers,
                    json=payload
                )
                response.raise_for_status()
                result = response.json()

                # 응답에서 텍스트 추출
                if "candidates" in result and len(result["candidates"]) > 0:
                    candidate = result["candidates"][0]
                    if "content" in candidate and "parts" in candidate["content"]:
                        parts = candidate["content"]["parts"]
                        if len(parts) > 0 and "text" in parts[0]:
                            return parts[0]["text"]

                return None

        except httpx.HTTPStatusError as e:
            print(f"[GeminiService] HTTP 에러: {e.response.status_code} - {e.response.text}")
            return None
        except Exception as e:
            print(f"[GeminiService] 요청 실패: {type(e).__name__} - {str(e)}")
            import traceback
            traceback.print_exc()
            return None

    async def analyze_workout(self, user_data: Dict[str, Any]) -> Optional[str]:
        """
        운동 데이터 분석 프롬프트 생성 및 호출

        Args:
            user_data: 사용자 신체정보 + 운동기록 + 근활성도 데이터

        Returns:
            분석 결과 텍스트
        """
        prompt = self._build_analysis_prompt(user_data)
        return await self.generate(prompt)

    async def recommend_routine(self, user_data: Dict[str, Any]) -> Optional[str]:
        """
        루틴 추천 프롬프트 생성 및 호출

        Args:
            user_data: 사용자 신체정보 + 운동기록 + 근활성도 데이터

        Returns:
            추천 결과 텍스트
        """
        prompt = self._build_recommendation_prompt(user_data)
        return await self.generate(prompt)

    def _build_analysis_prompt(self, user_data: Dict[str, Any]) -> str:
        """운동 분석 프롬프트 생성"""
        return f"""당신은 전문 피트니스 트레이너입니다. 다음 사용자의 운동 데이터를 분석해주세요.

## 사용자 신체 정보
- 키: {user_data.get('height', '정보없음')} cm
- 체중: {user_data.get('weight', '정보없음')} kg
- 성별: {user_data.get('gender', '정보없음')}
- 골격근량: {user_data.get('skeletal_muscle', '정보없음')} kg
- 체지방률: {user_data.get('body_fat', '정보없음')} %

## 운동 기록 (최근 {user_data.get('analysis_days', 7)}일)
{self._format_workout_history(user_data.get('workout_history', []))}

## 근활성도 데이터
{self._format_muscle_activity(user_data.get('muscle_activities', []))}

다음 형식으로 분석 결과를 JSON으로 제공해주세요:
{{
    "strengths": ["강점1", "강점2"],
    "weaknesses": ["약점1", "약점2"],
    "muscle_analysis": [
        {{"muscle_name": "근육명", "avg_activity": 수치, "trend": "improving/stable/declining", "recommendation": "권장사항"}}
    ],
    "overall_assessment": "전체 평가 요약"
}}
"""

    def _build_recommendation_prompt(self, user_data: Dict[str, Any]) -> str:
        """루틴 추천 프롬프트 생성"""
        goal = user_data.get('goal', '전체적인 체력 향상')

        return f"""당신은 전문 피트니스 트레이너입니다. 다음 사용자에게 맞춤 운동 루틴을 추천해주세요.

## 사용자 신체 정보
- 키: {user_data.get('height', '정보없음')} cm
- 체중: {user_data.get('weight', '정보없음')} kg
- 성별: {user_data.get('gender', '정보없음')}
- 골격근량: {user_data.get('skeletal_muscle', '정보없음')} kg
- 체지방률: {user_data.get('body_fat', '정보없음')} %
- 기저질환 여부: {user_data.get('has_disease', False)}

## 운동 목표
{goal}

## 최근 운동 기록
{self._format_workout_history(user_data.get('workout_history', []))}

## 근활성도 분석 결과
{self._format_muscle_activity(user_data.get('muscle_activities', []))}

다음 형식으로 추천 루틴을 JSON으로 제공해주세요:
{{
    "focus_area": "집중 부위",
    "recommended_exercises": [
        {{"exercise_name": "운동명", "target_muscle": "타겟근육", "sets": 세트수, "reps": 횟수, "reason": "추천 이유"}}
    ],
    "reasoning": "전체 추천 이유",
    "next_workout_suggestion": "다음 운동 제안"
}}
"""

    def _format_workout_history(self, history: list) -> str:
        """운동 기록 포맷팅"""
        if not history:
            return "운동 기록 없음"

        lines = []
        for record in history:
            lines.append(
                f"- {record.get('date', '')}: {record.get('sport_name', '')} "
                f"({record.get('sets', 0)}세트 x {record.get('reps', 0)}회), "
                f"정확도: {record.get('accuracy', 0):.1f}%, "
                f"칼로리: {record.get('calories', 0):.1f}kcal"
            )
        return "\n".join(lines)

    def _format_muscle_activity(self, activities: list) -> str:
        """근활성도 데이터 포맷팅 (int 값 기반)"""
        if not activities:
            return "근활성도 데이터 없음"

        lines = []
        for activity in activities:
            muscle_value = activity.get('muscle_activity')
            if muscle_value is not None:
                # 타겟 근육 정보 포함
                target_muscle_kr = activity.get('target_muscle_kr', '')
                muscle_info = f" [타겟: {target_muscle_kr}]" if target_muscle_kr else ""
                lines.append(
                    f"- {activity.get('date', '')}: {activity.get('sport_name', '')}{muscle_info} - EMG: {muscle_value}/100"
                )
        return "\n".join(lines) if lines else "근활성도 데이터 없음"
