from typing import Optional
from fastapi import APIRouter, Depends, Header, Request, status
from sqlalchemy.orm import Session
from db.database import get_db
from schemas.game_schemas import GameEndReq, GameEndRes, GameStartReq, GameStartRes
from services.game_service import game_service
import json
# db/game_router.py

router = APIRouter(
    prefix="/api/v1/game",
    tags=["Game Session"]
)

@router.post("/start", response_model=GameStartRes, status_code=status.HTTP_201_CREATED)
def start_game_session(
    req: GameStartReq,
    db: Session = Depends(get_db)
):
    """
    게임 시작 (세션 생성) API
    - 유니티에서 보스 레이드 진입 시 호출
    - 게임 로그 ID(Session ID) 발급 및 보스/유저 정보 반환
    """
    print("🚀 [START 요청 도착] 유니티가 게임을 켰습니다!")
    return game_service.start_game(db, req)


@router.post("/end", response_model=GameEndRes)
def end_game_session(
    req: GameEndReq,
    db: Session = Depends(get_db),
    accept_language: Optional[str] = Header(default="ko", alias="Accept-Language")
):
    """
    게임 종료 API
    - 게임 결과(점수, 데미지)와 운동 기록(횟수, 칼로리)을 저장합니다.
    """
    lang_code = accept_language.split("-")[0] if accept_language else "ko"
    return game_service.end_game(db, req, lang=lang_code)

@router.post("/end/debug")
async def end_game_session_debug(
    request: Request,
    db: Session = Depends(get_db)
):
    print("\n🏁 [DEBUG] 게임 종료(/end/debug) 요청 도착!")
    raw_body = await request.json()
    print(json.dumps(raw_body, indent=4, ensure_ascii=False))
    return {"status": "SUCCESS", "message": "데이터 확인 완료. 로그를 보세요."}
# # 👇 [디버깅 모드] 유니티가 보내는 데이터 확인용 (검증 없음)
# @router.post("/end")
# async def end_game_session_debug(
#     request: Request,
#     db: Session = Depends(get_db)
# ):
#     print("\n🏁 [DEBUG] 게임 종료(/end) 요청이 서버에 도착했습니다!")

#     try:
#         # 1. 유니티가 보낸 날것의 JSON 데이터를 받습니다.
#         raw_body = await request.json()

#         # 2. 콘솔에 예쁘게 출력합니다.
#         print("📦 [Raw Data from Unity]:")
#         print(json.dumps(raw_body, indent=4, ensure_ascii=False))

#         # 3. 데이터 구조 눈으로 확인하기
#         # - game_stats 라는 키가 있는가?
#         # - exercise_stats 라는 키가 있는가?
#         # - 아니면 그냥 score, count가 바깥에 나와있는가?

#         return {"status": "SUCCESS", "message": "데이터 확인 완료. 로그를 보세요."}

#     except Exception as e:
#         print(f"❌ [ERROR] 데이터 수신 중 에러 발생: {e}")
#         return {"status": "ERROR", "message": str(e)}