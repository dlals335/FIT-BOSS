# services/realtime_service.py
"""
실시간 운동 데이터 스트리밍 서비스 (Redis Pub/Sub)

데이터 흐름:
- AI 모델 → Redis Publish → Unity Subscribe (0.5초 주기)
- 실시간 보스 HP 감소용 휘발성 데이터

채널 형식: exercise:session:{user_id}
"""
import json
import asyncio
import traceback
from datetime import datetime
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, asdict
from db.database import redis_client


# ========== 데이터 구조 정의 ==========
@dataclass
class RealtimeExerciseData:
    """실시간 운동 데이터 (0.5초마다 전송)"""
    user_id: int
    session_id: str
    sports_id: int
    timestamp: str

    # 근활성도 (EMG)
    left_emg: int          # 왼쪽 근활성도 (0-100)
    right_emg: int         # 오른쪽 근활성도 (0-100)
    avg_emg: int           # 평균 근활성도

    # 자세 정확도
    accuracy: int          # 자세 정확도 (0-100)

    # 운동 통계
    rep_count: int         # 현재까지 수행한 횟수
    set_count: int         # 현재 세트 수

    # 게임용 데이터
    damage: int            # 이번 틱에서 입힌 데미지
    is_valid_rep: bool     # 유효한 반복인지


@dataclass
class SessionSummary:
    """세션 종료 시 요약 데이터"""
    user_id: int
    session_id: str
    sports_id: int

    total_reps: int
    total_sets: int
    avg_emg: float
    avg_accuracy: float
    total_damage: int
    duration_seconds: int
    burned_calories: float


class RealtimeExerciseService:
    """
    실시간 운동 데이터 Redis Pub/Sub 서비스

    듀얼 트랙 아키텍처:
    - 트랙 1 (영상): SET - 최신 프레임 1개만 유지 (지연 최소화)
    - 트랙 2 (데이터): LIST - 모든 지표 누적 저장 (분석용)
    """

    CHANNEL_PREFIX = "exercise:session"
    SESSION_DATA_KEY = "exercise:session_data"

    # 듀얼 트랙 키 prefix
    FRAME_KEY_PREFIX = "exercise:frame"      # 영상 트랙 (SET)
    METRICS_KEY_PREFIX = "exercise:data"     # 데이터 트랙 (LIST)
    REP_METRICS_KEY = "exercise:rep_data"    # Rep별 데이터 (분석용)
    SET_METRICS_KEY = "exercise:set_data"    # Set별 데이터 (분석용)

    def __init__(self):
        self.redis = redis_client

    def _get_channel(self, user_id: int) -> str:
        """사용자별 Redis 채널명 생성"""
        return f"{self.CHANNEL_PREFIX}:{user_id}"

    def _get_session_key(self, user_id: int, session_id: str) -> str:
        """세션 데이터 저장용 키"""
        return f"{self.SESSION_DATA_KEY}:{user_id}:{session_id}"

    def _get_frame_key(self, user_id: int) -> str:
        """영상 트랙 키 (최신 프레임만 유지)"""
        return f"{self.FRAME_KEY_PREFIX}:{user_id}"

    def _get_metrics_key(self, user_id: int, session_id: str) -> str:
        """데이터 트랙 키 (모든 지표 누적)"""
        return f"{self.METRICS_KEY_PREFIX}:{user_id}:{session_id}"

    # ========== Publish (AI → Redis) ==========
    async def publish_exercise_data(self, data: RealtimeExerciseData) -> bool:
        """
        실시간 운동 데이터를 Redis로 Publish

        Args:
            data: 실시간 운동 데이터

        Returns:
            성공 여부
        """
        try:
            channel = self._get_channel(data.user_id)
            message = json.dumps(asdict(data), ensure_ascii=False)

            # Pub/Sub으로 전송
            await self.redis.publish(channel, message)

            # 세션 데이터 누적 (나중에 평균 계산용)
            await self._accumulate_session_data(data)

            return True
        except Exception as e:
            print(f"[RealtimeService] Publish 실패: {e}")
            return False

    async def _accumulate_session_data(self, data: RealtimeExerciseData):
        """세션 데이터 누적 (Redis List에 저장)"""
        key = self._get_session_key(data.user_id, data.session_id)
        record = {
            "timestamp": data.timestamp,
            "left_emg": data.left_emg,
            "right_emg": data.right_emg,
            "avg_emg": data.avg_emg,
            "accuracy": data.accuracy,
            "damage": data.damage,
            "rep_count": data.rep_count
        }
        await self.redis.rpush(key, json.dumps(record))
        # 2시간 TTL (세션 동안 유지)
        await self.redis.expire(key, 7200)

    # ========== Subscribe (Redis → Unity) ==========
    async def subscribe_exercise_data(self, user_id: int):
        """
        실시간 운동 데이터 Subscribe (Generator)

        Unity WebSocket에서 사용:
        async for data in service.subscribe_exercise_data(user_id):
            await websocket.send_json(data)
        """
        channel = self._get_channel(user_id)
        pubsub = self.redis.pubsub()

        try:
            await pubsub.subscribe(channel)
            print(f"[RealtimeService] Subscribed to {channel}")

            async for message in pubsub.listen():
                if message["type"] == "message":
                    data = json.loads(message["data"])
                    yield data

        except asyncio.CancelledError:
            print(f"[RealtimeService] Subscription cancelled for {channel}")
        finally:
            await pubsub.unsubscribe(channel)
            await pubsub.close()

    # ========== Session Management ==========
    async def start_session(self, user_id: int, session_id: str, sports_id: int) -> bool:
        """운동 세션 시작 (이전 세션의 잔여 키 정리 포함)"""
        try:
            # [Fix] 새 세션 시작 전, 이전 세션의 잔여 Redis 키 모두 정리
            await self._cleanup_stale_keys(user_id, session_id)

            session_info = {
                "user_id": user_id,
                "session_id": session_id,
                "sports_id": sports_id,
                "started_at": datetime.now().isoformat(),
                "status": "active"
            }
            key = f"exercise:active_session:{user_id}"
            await self.redis.set(key, json.dumps(session_info), ex=7200)  # 2시간 TTL
            print(f"[RealtimeService] Session started: {session_id}")
            return True
        except Exception as e:
            print(f"[RealtimeService] Session start failed: {type(e).__name__}: {e}")
            traceback.print_exc()
            return False

    async def _cleanup_stale_keys(self, user_id: int, current_session_id: str):
        """이전 세션의 잔여 Redis 키 정리 (새 세션 시작 시 호출)"""
        try:
            # 1. 이전 세션의 data 키 삭제 (현재 세션 제외)
            old_data_keys = await self.redis.keys(f"exercise:data:{user_id}:*")
            current_data_key = f"exercise:data:{user_id}:{current_session_id}"
            stale_keys = [k for k in old_data_keys if k != current_data_key]
            if stale_keys:
                await self.redis.delete(*stale_keys)
                print(f"[RealtimeService] Cleaned {len(stale_keys)} stale data keys for user {user_id}")

            # 2. 이전 세션의 session_data 키 삭제
            old_session_keys = await self.redis.keys(f"exercise:session_data:{user_id}:*")
            current_session_key = f"exercise:session_data:{user_id}:{current_session_id}"
            stale_session_keys = [k for k in old_session_keys if k != current_session_key]
            if stale_session_keys:
                await self.redis.delete(*stale_session_keys)

            # 3. reps/sets 키 초기화 (이전 세션 잔여 데이터)
            reps_key = self._get_reps_key(user_id)
            sets_key = self._get_sets_key(user_id)
            await self.redis.delete(reps_key, sets_key)

            # 4. 프레임 키 삭제 (이전 세션 잔여)
            frame_key = self._get_frame_key(user_id)
            await self.redis.delete(frame_key)

        except Exception as e:
            print(f"[RealtimeService] Stale key cleanup warning: {e}")

    async def end_session(self, user_id: int, session_id: str) -> Optional[SessionSummary]:
        """
        운동 세션 종료 및 요약 데이터 계산

        Returns:
            세션 요약 데이터 (DB 저장용)
        """
        try:
            # [DEBUG] Redis 키 상태 전수 조사
            reps_key = self._get_reps_key(user_id)
            sets_key = self._get_sets_key(user_id)
            metrics_key = self._get_metrics_key(user_id, session_id)
            
            reps_len = await self.redis.llen(reps_key)
            sets_len = await self.redis.llen(sets_key)
            metrics_len = await self.redis.llen(metrics_key)
            
            print(f"[DEBUG end_session] Start Check - User: {user_id}, Session: {session_id}")
            print(f"[DEBUG end_session] Key '{reps_key}' LEN: {reps_len}")
            print(f"[DEBUG end_session] Key '{sets_key}' LEN: {sets_len}")
            print(f"[DEBUG end_session] Key '{metrics_key}' LEN: {metrics_len}")

            # 0. [Fix] 종료 전, 아직 처리되지 않은 마지막 세트 데이터(Rep들)가 'exercise:reps'에 남아있다면 강제 처리
            if reps_len > 0:
                print(f"[RealtimeService] Flushing pending reps ({reps_len}) for user {user_id} before session end")
                # 현재 세트 번호 추정 (기존 세트 수 + 1)
                current_sets_count = sets_len
                # 강제 플러시
                await self.process_set_completion(user_id, session_id, current_sets_count + 1)
                
                # 플러시 후 상태 재확인
                new_sets_len = await self.redis.llen(sets_key)
                print(f"[DEBUG end_session] Post-Flush Sets Key LEN: {new_sets_len}")

            # 1. [수정] 세트 단위 집계 데이터(exercise:sets)를 기반으로 최종 평균 계산
            print(f"[DEBUG end_session] Calling process_all_sets_completion for user {user_id}")
            final_stats = await self.process_all_sets_completion(user_id)
            
            # 만약 세트 데이터가 없으면 raw metrics 데이터(exercise:data)로 폴백
            if not final_stats:
                print(f"[RealtimeService] No set data found for final aggregation. Using raw metrics fallback.")
                # [Fix] exercise:data (metrics key) 사용 — AI Runner가 직접 쓰는 키
                # (이전 코드는 exercise:session_data를 읽었으나 이 키는 Redis Direct Write에서 사용 안 함)
                fallback_key = self._get_metrics_key(user_id, session_id)
                records_raw = await self.redis.lrange(fallback_key, 0, -1)

                print(f"[DEBUG end_session] Fallback key='{fallback_key}', records count: {len(records_raw)}")

                if records_raw:
                    records = [json.loads(r) for r in records_raw]
                    # [Fix] AI Runner는 left_emg/right_emg를 저장 (avg_emg 아님)
                    total_emg = 0
                    total_accuracy = 0
                    count = 0
                    last_rep = 0
                    for r in records:
                        left = r.get("left_emg", 0)
                        right = r.get("right_emg", 0)
                        avg = (left + right) / 2
                        total_emg += avg
                        total_accuracy += r.get("accuracy", 0)
                        last_rep = max(last_rep, r.get("rep_count", 0))
                        count += 1
                    final_stats = {
                        "avg_emg": round(total_emg / count, 2) if count > 0 else 0,
                        "avg_accuracy": round(total_accuracy / count, 2) if count > 0 else 0,
                        "total_sets": 1,
                        "total_reps": last_rep
                    }
                    print(f"[DEBUG end_session] Fallback result: avg_emg={final_stats['avg_emg']}, "
                          f"avg_acc={final_stats['avg_accuracy']}, reps={last_rep}, frames={count}")
                else:
                    final_stats = {"avg_emg": 0, "avg_accuracy": 0, "total_sets": 0, "total_reps": 0}

            # 2. 총 Rep 수 및 기타 통계 확인 (Rep Metrics Key 조회)
            current_count = await self.get_metrics_count(user_id, session_id)
            
            # 3. 세션 정보 확인 (운동 시간 계산용)
            session_key = f"exercise:active_session:{user_id}"
            session_info_raw = await self.redis.get(session_key)
            session_info = json.loads(session_info_raw) if session_info_raw else {}

            print(f"[DEBUG end_session] session_key='{session_key}' exists={bool(session_info_raw)}")
            print(f"[DEBUG end_session] session_info={session_info}")

            if session_info.get("started_at"):
                started_at = datetime.fromisoformat(session_info["started_at"])
                duration = int((datetime.now() - started_at).total_seconds())
                print(f"[DEBUG end_session] started_at={started_at}, duration={duration}s")
            else:
                # [Fix] active_session 키가 없으면 최소 운동 시간 추정 (데이터 개수 기반)
                # AI Runner의 DATA_PUSH_INTERVAL=3 (3프레임마다 1회 저장), FPS≈15
                # → 약 0.2초 간격으로 데이터 수집 → current_count * 0.2초
                duration = max(int(current_count * 0.2), 30)  # 최소 30초
                print(f"[DEBUG end_session] No started_at! Estimating duration from {current_count} frames → {duration}s")

            # 4. Total Reps 보정 (마지막 Metric 데이터 기준)
            total_reps = current_count
            metrics_key = self._get_metrics_key(user_id, session_id)
            try:
                # 마지막 데이터 하나만 가져와서 rep_count 확인
                last_items = await self.redis.lrange(metrics_key, -1, -1)
                if last_items:
                    d = json.loads(last_items[0])
                    total_reps = d.get("rep_count", 0)
            except Exception:
                pass

            summary = SessionSummary(
                user_id=user_id,
                session_id=session_id,
                sports_id=session_info.get("sports_id", 0),
                total_reps=final_stats.get("total_reps", 0),
                total_sets=final_stats.get("total_sets", 0),
                avg_emg=final_stats.get("avg_emg", 0),
                avg_accuracy=final_stats.get("avg_accuracy", 0),
                total_damage=0,
                duration_seconds=duration,
                burned_calories=0.0
            )

            # 5. 세션 데이터 정리 (Redis 키 삭제)
            await self.cleanup_session_data(user_id, session_id)
            await self.redis.delete(session_key)

            print(f"[RealtimeService] Session ended: {session_id}, Final Avg: {summary.avg_emg}")
            return summary

        except Exception as e:
            print(f"[RealtimeService] Session end failed: {e}")
            import traceback
            traceback.print_exc()
            return None

    async def get_active_session(self, user_id: int) -> Optional[Dict[str, Any]]:
        """현재 활성화된 세션 조회"""
        key = f"exercise:active_session:{user_id}"
        data = await self.redis.get(key)
        return json.loads(data) if data else None

    # ========== 프론트엔드 실시간 데이터 (듀얼 트랙) ==========
    async def accumulate_frontend_data(
        self,
        user_id: int,
        session_id: str,
        emg: int,
        accuracy: int,
        rep_count: int
    ):
        """
        [데이터 트랙] 프론트엔드용 실시간 데이터 누적 (매 프레임)

        - RPUSH로 모든 데이터 누적 저장
        - 세션 종료 시 평균 계산에 사용
        - 절대 유실되지 않음
        """
        key = self._get_metrics_key(user_id, session_id)
        record = {
            "timestamp": datetime.now().isoformat(),
            "avg_emg": emg,
            "accuracy": accuracy,
            "rep_count": rep_count
        }
        await self.redis.rpush(key, json.dumps(record))
        await self.redis.expire(key, 7200)  # 2시간 TTL (세션 동안 유지)

    async def set_latest_frame(self, user_id: int, frame_data: str, timestamp: str):
        """
        [영상 트랙] 최신 프레임만 유지 (SET - 덮어쓰기)

        - 지연 방지를 위해 최신 프레임 1개만 유지
        - 이전 프레임은 자동으로 덮어씌워짐
        """
        key = self._get_frame_key(user_id)
        data = {
            "frame": frame_data,
            "timestamp": timestamp
        }
        await self.redis.set(key, json.dumps(data), ex=5)  # 5초 TTL (실시간 버퍼)

    async def get_latest_frame(self, user_id: int) -> Optional[Dict[str, Any]]:
        """[영상 트랙] 최신 프레임 조회"""
        key = self._get_frame_key(user_id)
        data = await self.redis.get(key)
        return json.loads(data) if data else None

    async def get_and_delete_latest_frame(self, user_id: int) -> Optional[Dict[str, Any]]:
        """
        [영상 트랙] 최신 프레임 조회 후 즉시 삭제 (큐 쌓임 방지)

        - GETDEL 원자적 연산으로 레이스 컨디션 방지
        - Redis 6.2+ GETDEL 사용, 미지원 시 GET+DEL 폴백
        """
        key = self._get_frame_key(user_id)
        try:
            # GETDEL: 원자적 읽기+삭제 (Redis 6.2+)
            try:
                data = await self.redis.getdel(key)
            except (AttributeError, Exception):
                # Redis 6.2 미만 폴백: pipeline으로 원자성 확보
                pipe = self.redis.pipeline()
                pipe.get(key)
                pipe.delete(key)
                results = await pipe.execute()
                data = results[0]

            if data:
                return json.loads(data)
            return None
        except AttributeError:
            # Redis 6.2 미만: getdel 미지원 → 폴백
            try:
                data = await self.redis.get(key)
                if data:
                    await self.redis.delete(key)
                    return json.loads(data)
                return None
            except Exception as e:
                print(f"[RealtimeService] get_and_delete_latest_frame fallback error: {e}")
                return None
        except Exception as e:
            print(f"[RealtimeService] get_and_delete_latest_frame error: {e}")
            return None

    # ========== 구간별 평균 계산 (Rep/Set 완료 시) ==========
    async def calculate_session_averages(
        self,
        user_id: int,
        session_id: str,
        start_index: int = 0,
        end_index: int = -1
    ) -> Dict[str, Any]:
        """
        [데이터 트랙] 특정 구간의 평균값 계산
        
        Args:
            start_index: 시작 인덱스 (0 = 처음부터)
            end_index: 종료 인덱스 (-1 = 끝까지)

        Returns:
            {"avg_emg": float, "avg_accuracy": float, "total_frames": int}
        """
        try:
            # [Revert] AI uses exercise:data (metrics key)
            key = self._get_metrics_key(user_id, session_id)
            records_raw = await self.redis.lrange(key, start_index, end_index)

            if not records_raw:
                return {"avg_emg": 0, "avg_accuracy": 0, "total_frames": 0}

            total_emg = 0
            total_accuracy = 0
            count = 0

            for record in records_raw:
                try:
                    data = json.loads(record)
                    total_emg += data.get("avg_emg", 0)
                    total_accuracy += data.get("accuracy", 0)
                    count += 1
                except json.JSONDecodeError:
                    continue

            if count == 0:
                return {"avg_emg": 0, "avg_accuracy": 0, "total_frames": 0}

            return {
                "avg_emg": round(total_emg / count, 2),
                "avg_accuracy": round(total_accuracy / count, 2),
                "total_frames": count
            }

        except Exception as e:
            print(f"[RealtimeService] Average calculation failed: {e}")
            return {"avg_emg": 0, "avg_accuracy": 0, "total_frames": 0}

    async def get_metrics_count(self, user_id: int, session_id: str) -> int:
        """[데이터 트랙] 현재까지 누적된 데이터 개수 조회"""
        # [Revert] AI uses exercise:data (metrics key)
        key = self._get_metrics_key(user_id, session_id)
        return await self.redis.llen(key) or 0

    async def cleanup_session_data(self, user_id: int, session_id: str):
        """
        [정리] 세션 종료 후 Redis 데이터 삭제

        - 영상 트랙 키 삭제
        - 데이터 트랙 키 삭제
        - Rep/Set 집계 키 삭제
        - 메모리 관리용
        """
        try:
            frame_key = self._get_frame_key(user_id)
            metrics_key = self._get_metrics_key(user_id, session_id)
            session_key = self._get_session_key(user_id, session_id)
            reps_key = self._get_reps_key(user_id)
            sets_key = self._get_sets_key(user_id)

            await self.redis.delete(frame_key, metrics_key, session_key, reps_key, sets_key)

            print(f"[RealtimeService] Cleaned up data for user {user_id}, session {session_id}")

        except Exception as e:
            print(f"[RealtimeService] Cleanup failed: {e}")


    def _get_reps_key(self, user_id: int) -> str:
        """Rep 단위 데이터 임시 저장 키 (List)"""
        return f"exercise:reps:{user_id}"

    def _get_sets_key(self, user_id: int) -> str:
        """Set 단위 데이터 저장 키 (List)"""
        return f"exercise:sets:{user_id}"

    async def process_rep_completion(self, user_id: int, session_id: str, rep_count: int):
        """
        [단계 1] 동작(Rep) 완료 처리
        - 해당 Rep 동안의 Max 근활성도, Max 정확도 추출
        - exercise:reps:{user_id}에 저장

        핵심: rep_count는 '완료된 횟수'이므로, 해당 Rep의 활성(운동 중) 데이터는
              rep_count - 1 시점에 저장되어 있음.
              예) 1회 완료 → 운동 중 데이터의 rep_count=0

        AI Runner 데이터 필드: left_emg, right_emg (avg_emg 없음)
        """
        try:
            metrics_key = self._get_metrics_key(user_id, session_id)
            all_data = await self.redis.lrange(metrics_key, 0, -1)

            max_emg = 0
            max_accuracy = 0
            matched_count = 0

            # [Fix] Rep 동작 중의 데이터는 rep_count == (rep_count - 1) 에 저장됨
            # 예: 1회 완료 시 process_rep_completion(rep_count=1) 호출
            #     → 운동 중 데이터의 rep_count=0
            target_rep = rep_count - 1

            for raw in all_data:
                try:
                    d = json.loads(raw)
                    if d.get("rep_count") == target_rep:
                        # [Fix] AI Runner는 left_emg/right_emg를 저장 (avg_emg 없음)
                        left = d.get("left_emg", 0)
                        right = d.get("right_emg", 0)
                        emg = (left + right) // 2
                        max_emg = max(max_emg, emg)
                        max_accuracy = max(max_accuracy, d.get("accuracy", 0))
                        matched_count += 1
                except Exception:
                    continue

            print(f"[DEBUG process_rep] Rep {rep_count}: target_rep={target_rep}, "
                  f"matched={matched_count}/{len(all_data)}, max_emg={max_emg}, max_acc={max_accuracy}")

            rep_data = {
                "rep_count": rep_count,
                "max_emg": max_emg,
                "max_accuracy": max_accuracy,
                "timestamp": datetime.now().isoformat()
            }

            reps_key = self._get_reps_key(user_id)
            await self.redis.rpush(reps_key, json.dumps(rep_data))
            print(f"[RealtimeService] Rep {rep_count} saved: MaxEMG={max_emg}, MaxAcc={max_accuracy}")

        except Exception as e:
            print(f"[RealtimeService] Rep completion failed: {e}")
            traceback.print_exc()

    async def process_set_completion(self, user_id: int, session_id: str, set_count: int) -> bool:
        """
        [단계 2] 세트(Set) 완료 처리
        - exercise:reps:{user_id}에서 데이터 조회
        - 세트 내 Rep들의 Max값 중 '최댓값(Max)' 추출 (요청사항 반영)
        - exercise:sets:{user_id}에 저장
        - exercise:reps:{user_id} 초기화
        """
        try:
            reps_key = self._get_reps_key(user_id)
            reps_data_raw = await self.redis.lrange(reps_key, 0, -1)
            
            if not reps_data_raw:
                print(f"[RealtimeService] No reps data for set {set_count}")
                return False

            set_max_emg = 0
            set_max_accuracy = 0
            
            for raw in reps_data_raw:
                d = json.loads(raw)
                set_max_emg = max(set_max_emg, d.get("max_emg", 0))
                set_max_accuracy = max(set_max_accuracy, d.get("max_accuracy", 0))
            
            set_data = {
                "set_count": set_count,
                "max_emg": set_max_emg,
                "max_accuracy": set_max_accuracy,
                "rep_count": len(reps_data_raw),  # [Fix] 세트 내 수행한 Rep 수 저장
                "timestamp": datetime.now().isoformat()
            }
            
            # Sets Key에 저장
            sets_key = self._get_sets_key(user_id)
            await self.redis.rpush(sets_key, json.dumps(set_data))
            
            # Reps Key 초기화 (삭제)
            await self.redis.delete(reps_key)
            
            print(f"[RealtimeService] Set {set_count} saved: MaxEMG={set_max_emg}, MaxAcc={set_max_accuracy}")
            return True
            
        except Exception as e:
            print(f"[RealtimeService] Set completion failed: {e}")
            return False

    async def process_all_sets_completion(self, user_id: int) -> Optional[Dict[str, float]]:
        """
        [단계 3] 전체 종료 처리
        - exercise:sets:{user_id}에서 데이터 조회
        - 세트별 최고치들의 '전체 평균(Average)' 계산
        - exercise:sets:{user_id} 초기화
        - 최종 결과 반환
        """
        try:
            sets_key = self._get_sets_key(user_id)
            sets_data_raw = await self.redis.lrange(sets_key, 0, -1)
            
            if not sets_data_raw:
                return None
                
            total_emg = 0
            total_accuracy = 0
            total_reps = 0
            count = 0
            
            for raw in sets_data_raw:
                try:
                    d = json.loads(raw)
                    # [DEBUG] 데이터 키/값 확인
                    val_emg = d.get("max_emg", 0)
                    val_acc = d.get("max_accuracy", 0)
                    val_rep = d.get("rep_count", 0)
                    
                    print(f"[DEBUG aggregation] Set Data: keys={list(d.keys())}, max_emg={val_emg}, max_acc={val_acc}")
                    
                    # [Fix] 강제 형변환 및 누적
                    total_emg += float(val_emg)
                    total_accuracy += float(val_acc)
                    total_reps += int(val_rep)
                    count += 1
                except Exception as e:
                    print(f"[RealtimeService] Error processing set data: {e}")
                    continue
                
            if count == 0:
                final_avg_emg = 0
                final_avg_acc = 0
            else:
                final_avg_emg = round(total_emg / count, 2)
                final_avg_acc = round(total_accuracy / count, 2)
            
            # Sets Key 초기화 (여기서 삭제하지 않고, end_session의 cleanup에서 삭제할 수도 있으나,
            # 현재 로직상 집계 후 즉시 삭제하는 것으로 되어 있음. 
            # 데이터를 보존하려면 end_session의 5단계 cleanup으로 이관해야 함.
            # 하지만 user request에 따라 계산 성공 후 삭제 보장을 위해 여기서는 일단 유지하되,
            # 에러 발생 시에는 삭제되지 않도록 주의.)
            await self.redis.delete(sets_key)
            
            print(f"[RealtimeService] All sets completed. Count={count}, TotalEMG={total_emg}, Final Avg: EMG={final_avg_emg}, Acc={final_avg_acc}")
            
            return {
                "avg_emg": final_avg_emg,
                "avg_accuracy": final_avg_acc,
                "total_sets": count,
                "total_reps": total_reps
            }
            
        except Exception as e:
            print(f"[RealtimeService] All sets completion failed: {e}")
            return None

# 전역 서비스 인스턴스
realtime_service = RealtimeExerciseService()
