import httpx
from typing import Optional, Dict, Any
from db.config import settings


class GeminiConfig:
    """GMS Gemini API 설정"""
    BASE_URL = "https://gms.ssafy.io/gmsapi/generativelanguage.googleapis.com/v1beta"
    MODEL = "gemini-2.5-pro"
    API_KEY = settings.GMS_KEY or ""

    GENERATION_CONFIG = {
        "temperature": 0.5,  # 더 일관된 응답
        "topP": 0.9,
        "topK": 40,
        "maxOutputTokens": 4096,  # 토큰 상향
    }

    @classmethod
    def get_endpoint(cls) -> str:
        return f"{cls.BASE_URL}/models/{cls.MODEL}:generateContent"

    @classmethod
    def get_headers(cls) -> dict:
        return {
            "Content-Type": "application/json",
            "x-goog-api-key": cls.API_KEY,
        }


# 운동 종목별 타겟 근육 매핑 (DB sports 테이블 기준)
SPORT_ID_MUSCLE_MAPPING = {
    1: ["r_ham", "l_ham"],       # Squat (스쿼트) - 햄스트링
    2: ["r_bicep", "l_bicep"],   # DumbbellCurl (덤벨컬) - 이두박근
    3: ["r_quad", "l_quad"],     # SideLunge (사이드런지) - 대퇴사두근
}

MUSCLE_NAME_KR = {
    "r_ham": "우측 햄스트링",
    "l_ham": "좌측 햄스트링",
    "r_quad": "우측 대퇴사두근",
    "l_quad": "좌측 대퇴사두근",
    "r_bicep": "우측 이두박근",
    "l_bicep": "좌측 이두박근",
    "hamstring": "햄스트링",
    "quadriceps": "대퇴사두근",
    "bicep": "이두박근",
}


class GeminiService:
    """GMS Gemini API 서비스"""

    def __init__(self):
        self.endpoint = GeminiConfig.get_endpoint()
        self.headers = GeminiConfig.get_headers()
        self.generation_config = GeminiConfig.GENERATION_CONFIG

    async def generate(self, prompt: str) -> Optional[str]:
        """Gemini API를 통해 텍스트 생성"""
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": self.generation_config
        }

        print(f"[GeminiService] Calling API: {self.endpoint}")
        print(f"[GeminiService] API Key present: {bool(self.headers.get('x-goog-api-key'))}")

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    self.endpoint,
                    headers=self.headers,
                    json=payload
                )
                print(f"[GeminiService] Response status: {response.status_code}")
                response.raise_for_status()
                result = response.json()
                print(f"[GeminiService] Response keys: {result.keys()}")

                if "candidates" in result and len(result["candidates"]) > 0:
                    candidate = result["candidates"][0]
                    if "content" in candidate and "parts" in candidate["content"]:
                        parts = candidate["content"]["parts"]
                        if len(parts) > 0 and "text" in parts[0]:
                            return parts[0]["text"]
                print(f"[GeminiService] No valid response in result: {result}")
                return None

        except httpx.HTTPStatusError as e:
            print(f"[GeminiService] HTTP error: {e.response.status_code} - {e.response.text}")
            return None
        except Exception as e:
            print(f"[GeminiService] Request failed: {str(e)}")
            return None

    async def recommend_routine(self, user_data: Dict[str, Any]) -> Optional[str]:
        """루틴 추천 프롬프트 생성 및 호출"""
        prompt = self._build_recommendation_prompt(user_data)
        print(f"[DEBUG] Generated prompt:\n{prompt}")
        return await self.generate(prompt)

    def _build_recommendation_prompt(self, user_data: Dict[str, Any]) -> str:
        """루틴 추천 프롬프트 생성"""
        goal = user_data.get('goal', '전체적인 체력 향상')

        return f"""당신은 퍼스널 트레이너입니다. 아래 데이터를 분석하고 JSON만 출력하세요.

[사용자 정보]
- 키/몸무게: {user_data.get('height', '?')}cm / {user_data.get('weight', '?')}kg
- 성별: {user_data.get('gender', '?')}
- 골격근량: {user_data.get('skeletal_muscle', '?')}kg, 체지방률: {user_data.get('body_fat', '?')}%
- 목표: {goal}

[최근 운동 기록]
{self._format_workout_history(user_data.get('workout_history', []))}

[분석 지침]
1. 근활성도 80 이상인 부위는 오버트레이닝 → 해당 부위 제외
2. 최근에 안 한 운동 부위를 우선 추천
3. 체지방률 높으면 유산소/하체 위주 추천

중요:
- 설명 없이 JSON만 출력하세요.
- sets와 reps는 반드시 순수 숫자(int)만 입력. 시간이 필요하면 exercise_name에 포함.

{{
  "focus_area": "하체",
  "recommended_exercises": [
    {{"exercise_name": "스쿼트", "target_muscle": "대퇴사두근", "sets": 4, "reps": 15, "reason": "하체 운동 부족"}},
    {{"exercise_name": "사이드런지", "target_muscle": "내전근", "sets": 3, "reps": 12, "reason": "측면 근력 강화"}}
  ],
  "reasoning": "최근 상체 위주 운동으로 하체가 부족합니다. 체지방률 감소를 위해 하체 운동을 권장합니다.",
  "next_workout_suggestion": "내일은 상체 휴식, 유산소 30분 추천"
}}"""

    def _format_workout_history(self, history: list) -> str:
        """운동 기록 포맷팅"""
        if not history:
            return "운동 기록 없음"

        lines = []
        for record in history[:10]:  # 최근 10개만
            muscle_activity = record.get('muscle_activity')
            muscle_str = f", 근활성도: {muscle_activity}" if muscle_activity else ""

            lines.append(
                f"- {record.get('date', '')}: {record.get('sport_name', '')} "
                f"[{record.get('sports_part_name', '전신')}] "
                f"({record.get('sets', 0)}세트 x {record.get('reps', 0)}회)"
                f"{muscle_str}"
            )
        return "\n".join(lines)
