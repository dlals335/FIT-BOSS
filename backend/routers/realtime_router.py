# routers/realtime_router.py
"""
실시간 운동 데이터 스트리밍 라우터

WebSocket 엔드포인트:
- /ws/exercise/{user_id} : Unity가 구독하여 실시간 보스 HP 업데이트

REST 엔드포인트:
- POST /api/v1/realtime/session/start : 세션 시작
- POST /api/v1/realtime/session/end : 세션 종료 및 요약 반환
- POST /api/v1/realtime/data : AI에서 실시간 데이터 전송
"""
import asyncio
import json
import base64
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from datetime import datetime
import uuid

from db.database import get_db
from db.models import HealthLog, GameLog, User, Sport
from services.realtime_service import (
    realtime_service,
    RealtimeExerciseData,
)
from utils.connection_manager import manager

router = APIRouter(tags=["Realtime Exercise"])


# ========== Schemas ==========
class SessionStartReq(BaseModel):
    user_id: int
    sports_id: int
    boss_id: Optional[int] = None
    log_id: Optional[int] = None  # 게임 시작 시 받은 GameLog ID


class SessionStartRes(BaseModel):
    success: bool
    session_id: str
    message: str


class SessionEndReq(BaseModel):
    user_id: int
    session_id: str


class SessionEndRes(BaseModel):
    success: bool
    message: str
    avg_emg: Optional[float] = None
    avg_accuracy: Optional[float] = None
    total_reps: Optional[int] = None
    total_sets: Optional[int] = None  # [Fix] 세트 수 추가
    total_damage: Optional[int] = None
    duration_seconds: Optional[int] = None
    health_log_id: Optional[int] = None
    burned_calories: Optional[float] = None


class RealtimeDataReq(BaseModel):
    """AI에서 전송하는 실시간 데이터"""
    user_id: int
    session_id: str
    sports_id: int

    left_emg: int = 0
    right_emg: int = 0
    accuracy: int = 100

    rep_count: int = 0
    set_count: int = 1
    is_valid_rep: bool = False


class RealtimeDataRes(BaseModel):
    success: bool
    message: str


class FrontendDataReq(BaseModel):
    """프론트엔드용 실시간 데이터 (매 프레임)"""
    user_id: int
    session_id: str
    sports_id: int
    left_emg: int = 0
    right_emg: int = 0
    accuracy: int = 100
    rep_count: int = 0
    set_count: int = 1
    phase: str = "UNKNOWN"
    timestamp: str = ""
    frame: Optional[str] = None  # Base64 인코딩된 이미지 프레임


class SetCompleteReq(BaseModel):
    """세트 완료 시 Unity로 전송할 데이터"""
    user_id: int
    session_id: str
    set_count: int
    total_damage: int  # 정수형 데미지


# ========== WebSocket Endpoints ==========
@router.websocket("/ws/exercise/{user_id}")
async def websocket_exercise_endpoint(websocket: WebSocket, user_id: int):
    """
    [WebSocket] 실시간 운동 데이터 스트리밍 (Redis Direct Read 아키텍처)

    분리된 비동기 태스크:
    1. frame_poller: Redis에서 최신 프레임 폴링 (GETDEL) → 영상 전송
    2. data_poller: Redis에서 최신 데이터 폴링 → 수치 데이터 전송
    3. pubsub_listener: Redis Pub/Sub 구독 → Unity SET_COMPLETE 등
    4. keepalive: WebSocket 연결 유지

    AI가 Redis에 직접 쓴 데이터를 백엔드가 폴링하여 브로드캐스트
    """
    # 사용자 연결 등록
    await manager.connect_user(websocket, user_id)
    print(f"[WebSocket] Connected: user_id={user_id}")

    # 폴링 간격 설정 (ms → seconds)
    FRAME_POLL_INTERVAL = 0.033  # ~30fps (프레임 폴링)
    DATA_POLL_INTERVAL = 0.1     # 10Hz (데이터 폴링)

    # 마지막 데이터 인덱스 추적 (중복 전송 방지)
    last_data_index = 0

    try:
        # ============================================================
        # Task 1: 프레임 폴링 (Redis GET+DEL → WebSocket)
        # ============================================================
        async def frame_poller():
            nonlocal last_data_index
            frame_count = 0
            poll_count = 0
            consecutive_errors = 0  # 지수 백오프용 연속 에러 카운터
            try:
                while True:
                    try:
                        # Redis에서 최신 프레임 가져오기 (가져온 후 삭제)
                        frame_data = await realtime_service.get_and_delete_latest_frame(user_id)
                        poll_count += 1
                        consecutive_errors = 0  # 성공 시 에러 카운터 리셋

                        if frame_data:
                            frame_count += 1
                            frame_str = frame_data.get("frame")
                            frame_len = len(frame_str) if frame_str else 0

                            # 프레임만 별도 전송 (데이터와 분리)
                            await websocket.send_json({
                                "type": "FRAME",
                                "frame": frame_str,
                                "timestamp": frame_data.get("timestamp")
                            })

                            if frame_count == 1:
                                print(f"[WebSocket] First frame sent to user {user_id} (base64 len={frame_len})")
                            if frame_count % 100 == 0:
                                print(f"[WebSocket] Sent {frame_count} frames to user {user_id}")
                        else:
                            # 10초마다 프레임 없음 진단 로그
                            if poll_count % 300 == 0:
                                # Redis에 프레임 키가 존재하는지 직접 확인
                                key = f"exercise:frame:{user_id}"
                                exists = await realtime_service.redis.exists(key)
                                print(f"[DEBUG frame_poller] Polling Redis Key: '{key}' exists={exists}")
                                print(f"[WebSocket] Frame poller: {frame_count} frames sent in {poll_count} polls. "
                                      f"Redis key '{key}' exists={exists}")

                    except (ConnectionError, TimeoutError, OSError) as redis_err:
                        # Redis 연결 에러 시 지수 백오프 재시도
                        consecutive_errors += 1
                        backoff = min(2 ** consecutive_errors * 0.1, 5.0)  # 0.2s → 0.4s → 0.8s → ... → max 5s
                        if consecutive_errors <= 5 or consecutive_errors % 10 == 0:
                            print(f"[frame_poller] Redis error #{consecutive_errors}: {redis_err}. "
                                  f"Retrying in {backoff:.1f}s")
                        await asyncio.sleep(backoff)
                        continue

                    await asyncio.sleep(FRAME_POLL_INTERVAL)

            except asyncio.CancelledError:
                print(f"[WebSocket] Frame poller cancelled for user {user_id} (sent {frame_count} frames)")
            except Exception as e:
                print(f"[WebSocket] Frame poller error: {e}")
                import traceback
                traceback.print_exc()

        # ============================================================
        # Task 2: 데이터 폴링 (Redis LRANGE → WebSocket)
        # ============================================================
        async def data_poller():
            nonlocal last_data_index
            data_count = 0
            cached_session_id = None  # 세션 ID 캐시 (Redis active_session 없어도 동작)
            poll_loop_count = 0  # [DEBUG] 폴링 루프 카운터
            no_data_streak = 0  # 데이터 없는 연속 폴링 횟수
            consecutive_redis_errors = 0  # 지수 백오프용

            # [상태 추적] Rep/Set 변화 감지용 (초기값 -1로 설정하여 0부터 감지)
            last_rep_count = -1
            last_set_count = -1

            while True:
                try:
                    poll_loop_count += 1
                    session_id = cached_session_id

                    # [Fix] 캐시된 세션이 데이터 없이 30회(3초) 이상 지속되면 세션 재탐색
                    if cached_session_id and no_data_streak >= 30:
                        # Step 1: active_session에서 세션 변경 확인
                        session = await realtime_service.get_active_session(user_id)
                        resolved = False
                        if session:
                            new_sid = session.get("session_id")
                            if new_sid and new_sid != cached_session_id:
                                print(f"[data_poller] Session changed: {cached_session_id[:8]}... → {new_sid[:8]}...")
                                cached_session_id = new_sid
                                session_id = new_sid
                                last_data_index = 0
                                no_data_streak = 0
                                resolved = True

                        # Step 2: active_session이 같은데 데이터가 없으면 → 실제 data 키 직접 탐색
                        # (세션 ID 불일치: 고아 AI 프로세스가 다른 세션 ID로 데이터를 쓰고 있을 수 있음)
                        if not resolved and no_data_streak >= 50:
                            try:
                                data_keys = await realtime_service.redis.keys(f"exercise:data:{user_id}:*")
                                for dk in data_keys:
                                    dk_count = await realtime_service.redis.llen(dk)
                                    if dk_count > 0:
                                        found_sid = dk.split(":")[-1]
                                        if found_sid != cached_session_id:
                                            print(f"[data_poller] Session ID mismatch! active_session={cached_session_id[:8]}... "
                                                  f"but data exists at {found_sid[:8]}... ({dk_count} items). Switching.")
                                            cached_session_id = found_sid
                                            session_id = found_sid
                                            last_data_index = 0
                                            no_data_streak = 0
                                            break
                            except Exception as scan_err:
                                print(f"[data_poller] Data key scan error: {scan_err}")

                    # 활성 세션 확인 (캐시 없을 때만)
                    if not session_id:
                        session = await realtime_service.get_active_session(user_id)
                        if session:
                            session_id = session.get("session_id")
                            cached_session_id = session_id
                        else:
                            # 폴백: Redis에서 exercise:data:{user_id}:* 키 직접 탐색
                            try:
                                keys = await realtime_service.redis.keys(f"exercise:data:{user_id}:*")
                                if keys:
                                    # 가장 최근 키에서 session_id 추출
                                    key = keys[-1]
                                    session_id = key.split(":")[-1]
                                    cached_session_id = session_id
                                    print(f"[WebSocket] Discovered session_id from data key: {session_id}")
                            except Exception:
                                pass

                    # [DEBUG] session_id 탐색 실패 시 로그
                    if not session_id and poll_loop_count % 100 == 1:
                        print(f"[DEBUG data_poller] user={user_id}: session_id NOT FOUND (poll #{poll_loop_count})")

                    if session_id:
                        # [DEBUG] 폴링하는 키 명시적 출력 (User 요청사항)
                        if poll_loop_count % 100 == 1:
                            target_key = f"exercise:data:{user_id}:{session_id}"
                            print(f"[DEBUG data_poller] Polling Redis Key: '{target_key}' for user={user_id}")
                            
                        # 새로운 데이터만 가져오기 (last_data_index 이후)
                        current_count = await realtime_service.get_metrics_count(user_id, session_id)

                        # [DEBUG] 10초마다 데이터 폴링 상태 로그
                        if poll_loop_count % 100 == 1:
                            print(f"[DEBUG data_poller] user={user_id}, session={session_id[:8]}..., "
                                  f"current_count={current_count}, last_idx={last_data_index}, "
                                  f"sent={data_count}")

                        if current_count > last_data_index:
                            no_data_streak = 0  # 데이터 수신 → 리셋
                            # 새로운 데이터만 가져오기
                            new_data_raw = await realtime_service.redis.lrange(
                                f"exercise:data:{user_id}:{session_id}",
                                last_data_index,
                                current_count - 1
                            )

                            last_ws_msg = None  # [Fix] NameError 방지용 초기화
                            for data_str in new_data_raw:
                                try:
                                    data = json.loads(data_str)
                                    avg_emg = (data.get("left_emg", 0) + data.get("right_emg", 0)) // 2

                                    current_rep = data.get("rep_count", 0)
                                    current_set = data.get("set_count", 1)

                                    # Rep 증가 감지 -> Rep 완료 처리
                                    if last_rep_count != -1 and current_rep > last_rep_count:
                                        try:
                                            await realtime_service.process_rep_completion(user_id, session_id, current_rep)
                                        except Exception as rep_err:
                                            print(f"[data_poller] process_rep_completion error (non-fatal): {rep_err}")

                                    # Set 증가 감지 -> Set 완료 처리
                                    if last_set_count != -1 and current_set > last_set_count:
                                        try:
                                            await realtime_service.process_set_completion(user_id, session_id, last_set_count)
                                        except Exception as set_err:
                                            print(f"[data_poller] process_set_completion error (non-fatal): {set_err}")

                                    last_rep_count = current_rep
                                    last_set_count = current_set

                                    ws_msg = {
                                        "type": "REALTIME_DATA",
                                        "left_emg": data.get("left_emg", 0),
                                        "right_emg": data.get("right_emg", 0),
                                        "avg_emg": avg_emg,
                                        "accuracy": data.get("accuracy", 0),
                                        "rep_count": current_rep,
                                        "set_count": current_set,
                                        "phase": data.get("phase", "UNKNOWN"),
                                        "timestamp": data.get("timestamp"),
                                    }
                                    # 오류 정보 전달 (있으면)
                                    if "errors" in data:
                                        ws_msg["errors"] = data["errors"]
                                        ws_msg["error_detected"] = data.get("error_detected", False)
                                    # 스켈레톤 좌표 전달 (프론트엔드 오버레이용)
                                    if "skeleton" in data:
                                        ws_msg["skeleton"] = data["skeleton"]
                                    await websocket.send_json(ws_msg)
                                    last_ws_msg = ws_msg
                                    data_count += 1
                                except json.JSONDecodeError:
                                    continue
                                except Exception as item_err:
                                    print(f"[data_poller] Error processing data item (non-fatal): {item_err}")
                                    import traceback
                                    traceback.print_exc()
                                    continue

                            last_data_index = current_count

                            if data_count <= 3 and last_ws_msg:
                                print(f"[DEBUG data_poller] Data #{data_count} sent to user {user_id}: "
                                      f"L_EMG={last_ws_msg.get('left_emg')}, R_EMG={last_ws_msg.get('right_emg')}, "
                                      f"avg_emg={last_ws_msg.get('avg_emg')}, acc={last_ws_msg.get('accuracy')}, "
                                      f"phase={last_ws_msg.get('phase')}")
                            if data_count == 1:
                                # 초기값 설정 (첫 데이터 수신 시)
                                if last_rep_count == -1: last_rep_count = 0
                                if last_set_count == -1: last_set_count = 1
                        else:
                            no_data_streak += 1  # 데이터 없음 → 카운터 증가

                    consecutive_errors = 0  # 성공 → 에러 카운터 리셋

                    await asyncio.sleep(DATA_POLL_INTERVAL)

                except asyncio.CancelledError:
                    print(f"[WebSocket] Data poller cancelled for user {user_id}")
                    break
                except (ConnectionError, TimeoutError, OSError) as redis_err:
                    # Redis 연결 에러 시 지수 백오프 재시도
                    consecutive_redis_errors += 1
                    backoff = min(2 ** consecutive_redis_errors * 0.1, 5.0)
                    if consecutive_redis_errors <= 5 or consecutive_redis_errors % 10 == 0:
                        print(f"[data_poller] Redis error #{consecutive_redis_errors}: {redis_err}. "
                              f"Retrying in {backoff:.1f}s")
                    await asyncio.sleep(backoff)
                    continue
                except Exception as e:
                    # [Fix] 지수 백오프: 연속 에러 시 대기 시간 증가 (최대 5초)
                    consecutive_errors += 1
                    backoff = min(DATA_POLL_INTERVAL * (2 ** consecutive_errors), 5.0)
                    if consecutive_errors <= 5:
                        print(f"[data_poller] Error #{consecutive_errors}: "
                              f"{type(e).__name__}: {e} (backoff={backoff:.2f}s)")
                    import traceback
                    traceback.print_exc()
                    await asyncio.sleep(backoff)
                    continue

        # ============================================================
        # Task 3: Redis Pub/Sub 구독 (Unity SET_COMPLETE 등)
        # ============================================================
        async def pubsub_listener():
            try:
                async for data in realtime_service.subscribe_exercise_data(user_id):
                    print(f"[WebSocket] Pub/Sub data to client: {data}")
                    await websocket.send_json(data)
            except asyncio.CancelledError:
                print(f"[WebSocket] Pub/Sub listener cancelled for user {user_id}")
            except Exception as e:
                print(f"[WebSocket] Pub/Sub listener error: {e}")

        # ============================================================
        # [수정] Task 5: 프론트엔드로부터 영상 프레임 수신 및 Redis 저장
        # ============================================================
        async def receiver():
            recv_frame_count = 0
            recv_error_count = 0
            try:
                while True:
                    try:
                        # 1. 프론트엔드에서 보낸 JSON 데이터 수신
                        data = await websocket.receive_json()

                        # 2. 데이터 타입 확인 (영상 프레임인 경우)
                        if data.get("type") == "FRAME":
                            image_data = data.get("image")
                            if image_data:
                                # [Fix] Base64 → raw bytes 변환 후 Redis 저장
                                # AI 프로세스가 cv2.imdecode()로 바로 읽을 수 있도록
                                raw_bytes = base64.b64decode(image_data)
                                await realtime_service.redis.set(
                                    f"exercise:stream:{user_id}",
                                    raw_bytes,
                                    ex=5
                                )
                                recv_frame_count += 1
                                # 디버그: 첫 3개 프레임 로그
                                if recv_frame_count <= 3:
                                    print(f"[Receiver] Frame #{recv_frame_count} stored in Redis "
                                          f"(exercise:stream:{user_id}, {len(raw_bytes)} bytes)")
                                if recv_frame_count % 100 == 0:
                                    print(f"[Receiver] {recv_frame_count} frames received from user {user_id}")

                    except WebSocketDisconnect:
                        print(f"[WebSocket] Receiver: User {user_id} disconnected")
                        break
                    except json.JSONDecodeError as je:
                        recv_error_count += 1
                        if recv_error_count <= 5:
                            print(f"[Receiver] JSON decode error #{recv_error_count}: {je}")
                        continue  # 개별 메시지 에러 → 연결 유지
                    except Exception as e:
                        recv_error_count += 1
                        if recv_error_count <= 5:
                            print(f"[Receiver] Message error #{recv_error_count}: {type(e).__name__}: {e}")
                        continue  # 개별 메시지 에러 → 연결 유지

            except WebSocketDisconnect:
                print(f"[WebSocket] Receiver: User {user_id} disconnected (outer)")
            except Exception as e:
                print(f"[WebSocket] Receiver fatal error: {e}")
                import traceback
                traceback.print_exc()
        # 모든 태스크 시작
        frame_task = asyncio.create_task(frame_poller())
        data_task = asyncio.create_task(data_poller())
        pubsub_task = asyncio.create_task(pubsub_listener())
       # [수정] keepalive 대신 receiver를 메인 루프로 사용
        receiver_task = asyncio.create_task(receiver())

        print(f"[WebSocket] Started all polling & receiving tasks for user {user_id}")

        # receiver_task가 종료될 때까지 대기
        await receiver_task

        # 모든 태스크 정리
        frame_task.cancel()
        data_task.cancel()
        pubsub_task.cancel()
        receiver_task.cancel() # 추가

    except WebSocketDisconnect:
        print(f"[WebSocket] Disconnected: user_id={user_id}")
    except Exception as e:
        print(f"[WebSocket] Error: {e}")
        import traceback
        traceback.print_exc()
    finally:
        manager.disconnect_user(websocket, user_id)
        print(f"[WebSocket] Connection closed for user {user_id}")


# ========== REST Endpoints ==========
@router.post(
    "/api/v1/realtime/session/start",
    response_model=SessionStartRes,
    status_code=status.HTTP_201_CREATED
)
async def start_exercise_session(req: SessionStartReq):
    """
    운동 세션 시작

    - 게임 시작 시 호출 (Unity가 game/start 후 log_id를 받아서 호출)
    - session_id = log_id (문자열 변환), 없으면 UUID 생성
    - Redis 저장 실패해도 session_id는 반환 (AI/WebSocket 흐름 유지)
    """
    # log_id가 있으면 사용, 없으면 UUID 생성
    if req.log_id:
        session_id = str(req.log_id)
    else:
        session_id = str(uuid.uuid4())

    success = await realtime_service.start_session(
        user_id=req.user_id,
        session_id=session_id,
        sports_id=req.sports_id
    )

    if not success:
        print(f"[Session Start] WARNING: Redis 세션 저장 실패 (user={req.user_id}), session_id는 반환")

    return SessionStartRes(
        success=True,
        session_id=session_id,
        message="세션이 시작되었습니다."
    )


@router.post("/api/v1/realtime/session/end", response_model=SessionEndRes)
async def end_exercise_session(req: SessionEndReq, db: Session = Depends(get_db)):
    """
    운동 세션 종료

    - 평균값 계산
    - health_logs 테이블에 저장
    - 게임 종료 시 호출
    """
    summary = await realtime_service.end_session(req.user_id, req.session_id)

    if not summary:
        return SessionEndRes(
            success=False,
            message="세션 데이터가 없습니다."
        )

    # 칼로리 계산 (ACSM 공식: MET × 3.5 × 체중(kg) × 분 ÷ 200)
    MET_VALUES = {1: 5.0, 2: 3.5, 3: 5.0}  # squat, dumbbell_curl, side_lunge
    met = MET_VALUES.get(summary.sports_id, 5.0)

    user = db.query(User).filter(User.user_id == summary.user_id).first()
    weight_kg = user.weight if user and user.weight else 70.0
    duration_minutes = summary.duration_seconds / 60.0
    burned_calories = round(met * 3.5 * weight_kg * duration_minutes / 200, 1)

    # health_logs에 저장
    try:
        health_log = HealthLog(
            user_id=summary.user_id,
            sports_id=summary.sports_id,
            set_count=summary.total_sets,
            count=summary.total_reps,
            plan_achieved=0.0,
            muscle_activity=int(summary.avg_emg),
            accuracy_score=int(summary.avg_accuracy)
        )
        db.add(health_log)
        db.flush()  # ID 생성을 위해 flush

        # GameLog와 연결 (AI가 데이터를 저장하면 GameLog가 이를 참조)
        game_log = None
        try:
            log_id = int(req.session_id)
            game_log = db.query(GameLog).filter(GameLog.log_id == log_id).first()
            if game_log:
                game_log.health_log_id = health_log.health_log_id
                game_log.burned_calories = burned_calories
                game_log.play_time = summary.duration_seconds
                print(f"[Session End] GameLog({log_id}) linked to HealthLog({health_log.health_log_id})")
        except ValueError:
            pass  # session_id가 int가 아니면 무시 (테스트 등)

        db.commit()
        db.refresh(health_log)

        return SessionEndRes(
            success=True,
            message="세션이 종료되고 데이터가 저장되었습니다.",
            avg_emg=summary.avg_emg,
            avg_accuracy=summary.avg_accuracy,
            total_reps=summary.total_reps,
            total_sets=summary.total_sets,  # [Fix] 세트 수도 반환
            total_damage=summary.total_damage,
            duration_seconds=summary.duration_seconds,
            health_log_id=health_log.health_log_id,
            burned_calories=burned_calories,
        )

    except Exception as e:
        db.rollback()
        print(f"[Session End] DB 저장 실패: {e}")
        return SessionEndRes(
            success=False,
            message=f"DB 저장 실패: {str(e)}"
        )


@router.post("/api/v1/realtime/data", response_model=RealtimeDataRes)
async def receive_realtime_data(req: RealtimeDataReq):
    """
    [기존 호환용] AI에서 실시간 데이터 수신

    주의: 새로운 구조에서는 frontend-data와 set-complete를 사용합니다.
    """
    avg_emg = (req.left_emg + req.right_emg) // 2

    # 데미지 계산 (근활성도 + 정확도 기반)
    damage = calculate_damage(avg_emg, req.accuracy)

    data = RealtimeExerciseData(
        user_id=req.user_id,
        session_id=req.session_id,
        sports_id=req.sports_id,
        timestamp=datetime.now().isoformat(),
        left_emg=req.left_emg,
        right_emg=req.right_emg,
        avg_emg=avg_emg,
        accuracy=req.accuracy,
        rep_count=req.rep_count,
        set_count=req.set_count,
        damage=damage,
        is_valid_rep=req.is_valid_rep
    )

    success = await realtime_service.publish_exercise_data(data)

    if success:
        return RealtimeDataRes(success=True, message="OK")
    else:
        return RealtimeDataRes(success=False, message="Publish failed")


@router.post("/api/v1/realtime/frontend-data", response_model=RealtimeDataRes)
async def receive_frontend_data(req: FrontendDataReq):
    """
    [DEPRECATED] AI → Redis Direct Write로 전환됨

    새로운 아키텍처:
    - AI가 Redis에 직접 쓰기 (SET exercise:frame:{user_id}, RPUSH exercise:data:...)
    - 백엔드는 Redis 폴링 후 WebSocket 브로드캐스트

    이 엔드포인트는 하위 호환성을 위해 유지되지만,
    신규 AI 프로세스는 Redis Direct Write를 사용합니다.
    """
    avg_emg = (req.left_emg + req.right_emg) // 2
    timestamp = req.timestamp or datetime.now().isoformat()

    # ============================================================
    # 트랙 2 (데이터): 모든 지표 누적 저장 (RPUSH)
    # - 세션 종료 시 평균 계산에 사용
    # - 절대 유실되지 않음
    # ============================================================
    await realtime_service.accumulate_frontend_data(
        user_id=req.user_id,
        session_id=req.session_id,
        emg=avg_emg,
        accuracy=req.accuracy,
        rep_count=req.rep_count
    )

    # ============================================================
    # 트랙 1 (영상): 최신 프레임만 유지 (SET)
    # - 지연 방지를 위해 이전 프레임 덮어쓰기
    # ============================================================
    if req.frame:
        await realtime_service.set_latest_frame(
            user_id=req.user_id,
            frame_data=req.frame,
            timestamp=timestamp
        )

    # ============================================================
    # WebSocket 브로드캐스트 (프론트엔드 실시간 업데이트)
    # ============================================================
    broadcast_data = {
        "type": "REALTIME_DATA",
        "left_emg": req.left_emg,
        "right_emg": req.right_emg,
        "avg_emg": avg_emg,
        "accuracy": req.accuracy,
        "rep_count": req.rep_count,
        "set_count": req.set_count,
        "phase": req.phase,
        "timestamp": timestamp
    }

    # 프레임이 있으면 포함 (WebSocket으로 직접 전송)
    if req.frame:
        broadcast_data["frame"] = req.frame

    await manager.broadcast_to_user(req.user_id, broadcast_data)

    return RealtimeDataRes(success=True, message="OK")


@router.post("/api/v1/realtime/set-complete", response_model=RealtimeDataRes)
async def receive_set_complete(req: SetCompleteReq):
    """
    [Unity용] 세트 완료 시 데미지 전송

    - 1세트(3회) 완료 시점에만 호출
    - Total Damage를 Redis로 Unity에 전송
    - 데미지 공식: Σ(기본데미지 × Max근활성도 × Max정확도) 정수화
    """
    channel = f"exercise:session:{req.user_id}"

    message = {
        "type": "SET_COMPLETE",
        "user_id": req.user_id,
        "session_id": req.session_id,
        "set_count": req.set_count,
        "total_damage": req.total_damage,  # 정수!
        "timestamp": datetime.now().isoformat()
    }

    try:
        # Redis Publish (Unity가 Subscribe)
        await realtime_service.redis.publish(channel, json.dumps(message))
        print(f"[SetComplete] Published to {channel}: damage={req.total_damage}")
        return RealtimeDataRes(success=True, message=f"Damage {req.total_damage} sent to Unity")
    except Exception as e:
        print(f"[SetComplete] Redis publish failed: {e}")
        return RealtimeDataRes(success=False, message=str(e))


def calculate_damage(avg_emg: int, accuracy: int) -> int:
    """
    데미지 계산 공식

    데미지 = (근활성도 * 0.6 + 정확도 * 0.4) * 가중치

    - 근활성도 100, 정확도 100 → 최대 데미지 20
    - 근활성도 50, 정확도 80 → 중간 데미지 12
    """
    base_damage = (avg_emg * 0.6 + accuracy * 0.4) / 100
    weighted_damage = int(base_damage * 20)  # 최대 20 데미지
    return max(0, min(20, weighted_damage))


# ========== 상태 확인 ==========
@router.get("/api/v1/realtime/session/{user_id}")
async def get_active_session(user_id: int):
    """현재 활성 세션 조회"""
    session = await realtime_service.get_active_session(user_id)
    if session:
        return {"active": True, "session": session}
    return {"active": False, "session": None}


@router.get("/api/v1/realtime/debug/frame/{user_id}")
async def debug_frame_status(user_id: int):
    """[진단] Redis 프레임 데이터 존재 여부 확인"""
    frame_key = f"exercise:frame:{user_id}"
    try:
        exists = await realtime_service.redis.exists(frame_key)
        data_len = 0
        frame_preview = None
        if exists:
            raw = await realtime_service.redis.get(frame_key)
            data_len = len(raw) if raw else 0
            if raw:
                parsed = json.loads(raw)
                frame_b64 = parsed.get("frame", "")
                frame_preview = f"base64 len={len(frame_b64)}" if frame_b64 else "frame=null"

        # 데이터 키도 확인
        data_keys = await realtime_service.redis.keys(f"exercise:data:{user_id}:*")
        data_counts = {}
        for dk in data_keys:
            cnt = await realtime_service.redis.llen(dk)
            data_counts[dk] = cnt

        return {
            "frame_key": frame_key,
            "frame_exists": bool(exists),
            "frame_raw_len": data_len,
            "frame_preview": frame_preview,
            "data_keys": data_counts,
        }
    except Exception as e:
        return {"error": str(e)}


# ========== AI 추론 프로세스 관리 ==========
from services.ai_inference_service import ai_inference_service


class AIStartReq(BaseModel):
    """AI 추론 시작 요청"""
    user_id: int
    exercise_type: str  # squat, dumbbell_curl, side_lunge
    session_id: Optional[str] = None
    camera_index: int = 0
    target_reps: int = 3  # 1세트당 목표 횟수


class AIStopReq(BaseModel):
    """AI 추론 종료 요청"""
    user_id: int


@router.post("/api/v1/realtime/ai/start")
async def start_ai_inference(req: AIStartReq):
    """
    [AI 추론] 시작

    - 운동 화면 진입 시 프론트엔드에서 호출
    - 해당 사용자의 AI 추론 프로세스 시작
    - 근활성도 + 자세 정확도 모델 자동 로드
    """
    # 세션 ID가 없으면 자동 생성
    session_id = req.session_id or f"auto_{req.user_id}_{int(datetime.now().timestamp())}"

    result = await ai_inference_service.start_inference(
        user_id=req.user_id,
        exercise_type=req.exercise_type,
        session_id=session_id,
        camera_index=req.camera_index,
        target_reps=req.target_reps,
    )

    return result


@router.post("/api/v1/realtime/ai/stop")
async def stop_ai_inference(req: AIStopReq):
    """
    [AI 추론] 종료

    - 운동 화면 퇴장 시 프론트엔드에서 호출
    - 해당 사용자의 AI 추론 프로세스 종료
    """
    result = await ai_inference_service.stop_inference(req.user_id)
    return result


@router.get("/api/v1/realtime/ai/status/{user_id}")
async def get_ai_status(user_id: int):
    """
    [AI 추론] 상태 조회

    - 사용자의 AI 프로세스 실행 상태 확인
    """
    return ai_inference_service.get_status(user_id)


@router.get("/api/v1/realtime/ai/all")
async def get_all_ai_processes():
    """
    [AI 추론] 전체 활성 프로세스 조회 (관리용)
    """
    return ai_inference_service.get_all_active()


@router.get("/api/v1/realtime/ai/logs/{user_id}")
async def get_ai_logs(user_id: int, lines: int = 50):
    """
    [AI 추론] 로그 조회 (디버깅용)

    - AI 프로세스의 최근 로그 확인
    """
    import os

    # 영문 경로 사용 (한글 경로 문제 방지)
    if os.name == 'nt':
        log_dir = r"C:\temp\fitboss_ai_logs"
    else:
        log_dir = "/tmp/fitboss_ai_logs"

    log_file = os.path.join(log_dir, f"ai_user_{user_id}.log")

    if not os.path.exists(log_file):
        return {"success": False, "message": f"로그 파일이 없습니다: {log_file}", "logs": ""}

    try:
        with open(log_file, "r", encoding="utf-8") as f:
            all_lines = f.readlines()
            recent_lines = all_lines[-lines:] if len(all_lines) > lines else all_lines
            return {
                "success": True,
                "log_file": log_file,
                "total_lines": len(all_lines),
                "logs": "".join(recent_lines)
            }
    except Exception as e:
        return {"success": False, "message": str(e), "logs": ""}


# ========== 결과 페이지 API ==========
@router.get("/api/v1/realtime/result/{health_log_id}")
async def get_exercise_result(health_log_id: int, db: Session = Depends(get_db)):
    """
    운동 결과 조회 (결과 페이지용)

    - health_log_id로 운동 기록 조회
    - 칼로리를 MET 기반으로 계산
    - 운동 종목 이름 포함
    """
    health_log = db.query(HealthLog).filter(
        HealthLog.health_log_id == health_log_id
    ).first()

    if not health_log:
        raise HTTPException(status_code=404, detail="운동 기록을 찾을 수 없습니다.")

    # 운동 종목 이름
    sport = db.query(Sport).filter(Sport.sports_id == health_log.sports_id).first()
    sport_name = sport.name if sport else "운동"

    # 사용자 체중 (칼로리 계산용)
    user = db.query(User).filter(User.user_id == health_log.user_id).first()
    weight_kg = user.weight if user and user.weight else 70.0

    # GameLog에서 추가 정보 가져오기 (duration, calories, score)
    game_log = db.query(GameLog).filter(
        GameLog.health_log_id == health_log_id
    ).first()

    duration_seconds = game_log.play_time if game_log and game_log.play_time else 0
    score = game_log.score if game_log and game_log.score else 0

    # 칼로리 계산 (ACSM 공식: MET × 3.5 × 체중(kg) × 분 ÷ 200)
    MET_VALUES = {1: 5.0, 2: 3.5, 3: 5.0}
    met = MET_VALUES.get(health_log.sports_id, 5.0)
    burned_calories = game_log.burned_calories if game_log and game_log.burned_calories else round(
        met * 3.5 * weight_kg * (duration_seconds / 60.0) / 200, 1
    )

    return {
        "health_log_id": health_log.health_log_id,
        "sports_id": health_log.sports_id,
        "sport_name": sport_name,
        "muscle_activity": health_log.muscle_activity or 0,
        "accuracy_score": health_log.accuracy_score or 0,
        "set_count": health_log.set_count or 0,
        "rep_count": health_log.count or 0,
        "burned_calories": burned_calories,
        "duration_seconds": duration_seconds,
        "score": score,
        "recorded_at": health_log.recorded_at.isoformat() if health_log.recorded_at else None,
    }
