"""
Fit-Boss 실시간 운동 추론 통합 스크립트

기능:
1. 매 프레임: 자세 정확도 + 근활성도 추론 → 프론트엔드로 전송
2. Rep 완료: 피크치(Max EMG, Max Accuracy) 저장
3. 세트 완료 (3회): Redis로 Total Damage 전송 → Unity
4. 게임 종료: 세션 평균값 → 백엔드 DB 저장

사용법:
    python realtime_exercise_runner.py --exercise squat --user_id 1 --session_id log_123
"""

import os
import sys

# ============================================================
# GPU 가속 설정 (다른 import 전에 설정 필요)
# ============================================================
# TensorFlow GPU 메모리 증가 허용 (OOM 방지)
os.environ["TF_FORCE_GPU_ALLOW_GROWTH"] = "true"
# TensorFlow 로그 레벨 (0=all, 1=no INFO, 2=no WARNING, 3=no ERROR)
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "2"
# CUDA 가시 장치 설정 (첫 번째 GPU 사용)
os.environ["CUDA_VISIBLE_DEVICES"] = "0"
# OpenCV CUDA 가속 활성화
os.environ["OPENCV_CUDA_DEVICE"] = "0"
os.environ["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"
import cv2
import time
import json
import asyncio
import argparse
import threading
import base64
import numpy as np
from typing import Optional, Dict, List, Tuple, Any
from dataclasses import dataclass, field
from datetime import datetime
from collections import deque

import requests
import redis


# ============================================================
# 프레임 전송 설정 (Redis Direct Write - 화질 복구)
# ============================================================
FRAME_SEND_FPS = 24  # [최적화] FPS 24 (부드러운 영상)
FRAME_SEND_INTERVAL = 1.0 / FRAME_SEND_FPS
FRAME_QUALITY = 50  # [최적화] JPEG 품질 50 (인코딩/전송 속도 향상, 영상 충분히 선명)
FRAME_MAX_WIDTH = 640  # 해상도 640x480
FRAME_MAX_HEIGHT = 480

# Redis 듀얼 트랙 키 prefix
REDIS_FRAME_KEY = "exercise:frame"  # 영상 트랙 (최신 1개만 유지)
REDIS_DATA_KEY = "exercise:data"  # 데이터 트랙 (누적 저장)
DATA_PUSH_INTERVAL = 1  # 매 프레임 RPUSH (스켈레톤 좌표 포함, 프론트엔드 오버레이용)
DATA_LIST_MAX_LEN = 5000  # 리스트 최대 길이 (초과 시 LTRIM)

# 경로 설정
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
AI_MODELS_DIR = os.path.dirname(SCRIPT_DIR)
sys.path.insert(0, AI_MODELS_DIR)
sys.path.insert(0, os.path.join(AI_MODELS_DIR, "camera"))

from config import (
    BASE_DAMAGE,
    REPS_PER_SET,
    BACKEND_URL,
    API_FRONTEND_DATA,
    API_SESSION_START,
    API_SESSION_END,
    REDIS_HOST,
    REDIS_PORT,
    REDIS_CHANNEL_PREFIX,
    CAMERA_INDEX,
    EXERCISE_CONFIG,
)
from accuracy_scorer import get_accuracy_scorer
from emg_predictor import get_emg_predictor
from error_classifier import get_error_classifier, angle_3d


# ============================================================
# 데이터 구조
# ============================================================


@dataclass
class RepData:
    """1회(Rep) 동안의 피크 데이터"""

    max_emg: int = 0
    max_accuracy: int = 0

    def get_damage(self) -> int:
        """이 Rep의 데미지 계산 (정수)"""
        return int(BASE_DAMAGE * (self.max_emg / 100) * (self.max_accuracy / 100))


@dataclass
class SetData:
    """1세트 동안의 데이터"""

    reps: List[RepData] = field(default_factory=list)
    current_rep: Optional[RepData] = None

    def start_rep(self):
        """새로운 Rep 시작"""
        self.current_rep = RepData()

    def complete_rep(self):
        """Rep 완료 - 피크 데이터 저장"""
        if self.current_rep:
            self.reps.append(self.current_rep)
            self.current_rep = None

    def update_peak(self, emg: int, accuracy: int):
        """현재 Rep의 피크값 업데이트"""
        if self.current_rep:
            self.current_rep.max_emg = max(self.current_rep.max_emg, emg)
            self.current_rep.max_accuracy = max(self.current_rep.max_accuracy, accuracy)

    def get_total_damage(self) -> int:
        """세트 전체 데미지 합산 (정수)"""
        return sum(rep.get_damage() for rep in self.reps)

    def is_complete(self, target_reps: int = REPS_PER_SET) -> bool:
        """세트 완료 여부"""
        return len(self.reps) >= target_reps

    def reset(self):
        """세트 데이터 초기화"""
        self.reps = []
        self.current_rep = None


@dataclass
class SessionData:
    """전체 세션 데이터 (평균 계산용)"""

    all_emg: List[int] = field(default_factory=list)
    all_accuracy: List[int] = field(default_factory=list)
    total_reps: int = 0
    total_sets: int = 0
    total_damage: int = 0

    def add_frame_data(self, emg: int, accuracy: int):
        """프레임 데이터 누적"""
        self.all_emg.append(emg)
        self.all_accuracy.append(accuracy)

    def add_set_damage(self, damage: int):
        """세트 데미지 누적"""
        self.total_damage += damage
        self.total_sets += 1

    def get_avg_emg(self) -> float:
        """평균 근활성도"""
        return sum(self.all_emg) / len(self.all_emg) if self.all_emg else 0

    def get_avg_accuracy(self) -> float:
        """평균 정확도"""
        return (
            sum(self.all_accuracy) / len(self.all_accuracy) if self.all_accuracy else 0
        )


# ============================================================
# MediaPipe 관절 인덱스 → Joint Dict 변환
# ============================================================

# MediaPipe landmark 인덱스
MP_LANDMARKS = {
    "L_Shoulder": 11,
    "R_Shoulder": 12,
    "L_Elbow": 13,
    "R_Elbow": 14,
    "L_Wrist": 15,
    "R_Wrist": 16,
    "L_Hip": 23,
    "R_Hip": 24,
    "L_Knee": 25,
    "R_Knee": 26,
    "L_Ankle": 27,
    "R_Ankle": 28,
    "L_Foot": 31,
    "R_Foot": 32,
}


def landmarks_to_joints(landmarks: List) -> Dict[str, np.ndarray]:
    """MediaPipe landmarks를 EMG predictor용 joints dict로 변환"""
    joints = {}
    for name, idx in MP_LANDMARKS.items():
        if idx < len(landmarks):
            joints[name] = np.array(landmarks[idx], dtype=np.float32)
    return joints


# ============================================================
# 메인 실행 클래스
# ============================================================


class RealtimeExerciseRunner:
    """
    실시간 운동 추론 통합 실행기

    통신 분기 (Redis Direct Write 아키텍처):
    1. 프론트엔드: Redis Direct Write (HTTP 제거)
       - 영상: SET exercise:frame:{user_id} (최신 1개만)
       - 데이터: RPUSH exercise:data:{user_id}:{session_id} (누적)
    2. Unity: 세트 완료 시 Redis Publish (Total Damage)
    3. 백엔드: 게임 종료 시 HTTP POST (평균값)
    """

    def __init__(
        self,
        exercise_type: str,
        user_id: int,
        session_id: str,
        camera_source: str = "0",  # [변경] int -> str ( '0' 또는 'redis' )
        target_reps: int = REPS_PER_SET,
    ):
        self.exercise_type = exercise_type
        self.user_id = user_id
        self.session_id = session_id
        self.camera_source = camera_source
        self.target_reps = target_reps

        # 운동 설정 로드
        self.config = EXERCISE_CONFIG.get(exercise_type)
        if not self.config:
            raise ValueError(f"Unknown exercise: {exercise_type}")

        self.sports_id = self.config["sports_id"]

        # AI 모델 초기화 (Scorer, Predictor, Classifier)
        self.accuracy_scorer = get_accuracy_scorer(exercise_type)
        self.emg_predictor = get_emg_predictor(exercise_type)

        # 데이터 컨테이너 초기화
        self.set_data = SetData()
        self.session_data = SessionData()

        # Redis 클라이언트 (커넥션 풀 + 재시도 설정)
        # 다수 데몬 스레드가 동시에 Redis에 접근하므로 풀 필수
        redis_pool = redis.ConnectionPool(
            host=REDIS_HOST,
            port=REDIS_PORT,
            decode_responses=True,
            max_connections=10,           # 메인 루프 + 데몬 스레드 동시 접근 대응
            socket_timeout=3,             # 소켓 읽기 타임아웃 (초)
            socket_connect_timeout=2,     # 연결 타임아웃 (초)
            retry_on_timeout=True,        # 타임아웃 시 자동 재시도
            health_check_interval=30,     # 30초마다 연결 상태 체크
        )
        self.redis_client = redis.Redis(connection_pool=redis_pool)

        # 바이너리 전용 Redis 클라이언트 (프레임 읽기용 - JPEG 바이너리는 UTF-8 디코딩 불가)
        redis_binary_pool = redis.ConnectionPool(
            host=REDIS_HOST,
            port=REDIS_PORT,
            decode_responses=False,
            max_connections=3,
            socket_timeout=3,
            socket_connect_timeout=2,
            retry_on_timeout=True,
        )
        self.redis_binary = redis.Redis(connection_pool=redis_binary_pool)

        # 상태 추적
        self.prev_phase = "UNKNOWN"
        self._data_push_counter = 0  # 데이터 RPUSH 간격 카운터
        self._send_lock = threading.Lock()  # 스레드 안전 카운터 보호
        self.seen_bottom = False
        self.is_running = False
        self.rep_in_progress = False
        self._pending_set_complete = False  # 세트 완료 지연 처리 플래그
        self._last_rep_complete_time = 0  # 마지막 횟수 완료 시간 (쿨다운용)

        # 오류 분류기 (LSTM 기반)
        self.error_classifier = get_error_classifier(exercise_type)

        # 최근 오류 결과 캐시 (프론트엔드 전송용)
        self.last_error_result = None

    # ========================================================
    # 통신 메서드
    # ========================================================

    _send_success_count = 0
    _send_fail_count = 0
    _class_lock = threading.Lock()  # 클래스 레벨 카운터 보호

    def send_to_frontend(
        self,
        left_emg: int,
        right_emg: int,
        accuracy: int,
        rep_count: int,
        set_count: int,
        frame: np.ndarray = None,
        phase: str = "UNKNOWN",
        skeleton: Optional[Dict] = None,
    ):
        """
        [프론트엔드] Redis Direct Write (HTTP 완전 제거)

        아키텍처:
        - 트랙 1 (영상): SET exercise:frame:{user_id} - 최신 프레임만 유지
        - 트랙 2 (데이터): RPUSH exercise:data:{user_id}:{session_id} - 누적 저장
        - 백엔드가 Redis를 폴링하여 WebSocket으로 브로드캐스트
        """
        try:
            timestamp = datetime.now().isoformat()

            # ============================================================
            # 트랙 1: 영상 프레임 → Redis SET (최신 1개만 유지)
            # ============================================================
            if frame is not None:
                # 해상도 조정 (640x480)
                h, w = frame.shape[:2]
                if w > FRAME_MAX_WIDTH or h > FRAME_MAX_HEIGHT:
                    scale = min(FRAME_MAX_WIDTH / w, FRAME_MAX_HEIGHT / h)
                    new_w, new_h = int(w * scale), int(h * scale)
                    frame = cv2.resize(
                        frame, (new_w, new_h), interpolation=cv2.INTER_AREA
                    )

                # JPEG 인코딩 (품질 70)
                encode_param = [int(cv2.IMWRITE_JPEG_QUALITY), FRAME_QUALITY]
                _, buffer = cv2.imencode(".jpg", frame, encode_param)
                base64_frame = base64.b64encode(buffer).decode("utf-8")

                # Redis SET: 최신 프레임만 유지 (덮어쓰기)
                frame_key = f"{REDIS_FRAME_KEY}:{self.user_id}"
                frame_data = json.dumps(
                    {
                        "frame": base64_frame,
                        "timestamp": timestamp,
                        "user_id": self.user_id,
                        "session_id": self.session_id,
                    }
                )
                self.redis_client.set(
                    frame_key, frame_data, ex=5
                )  # 5초 TTL (실시간 버퍼)

            # ============================================================
            # 트랙 2: 운동 데이터 → Redis RPUSH (N프레임마다, 쓰기 부하 감소)
            # ============================================================
            with self._send_lock:
                self._data_push_counter += 1
                should_push = self._data_push_counter >= DATA_PUSH_INTERVAL
                if should_push:
                    self._data_push_counter = 0

            if should_push:
                data_key = f"{REDIS_DATA_KEY}:{self.user_id}:{self.session_id}"

                try:
                    # 오류 정보 포함 (스레드 안전: 로컬 복사본 사용)
                    error_data = {}
                    error_snapshot = self.last_error_result
                    if error_snapshot:
                        error_data = {
                            "errors": {k: float(round(v, 3)) for k, v in error_snapshot.items()},
                            "error_detected": bool(any(v > 0.5 for v in error_snapshot.values())),
                        }

                    metric_dict = {
                            "user_id": int(self.user_id),
                            "session_id": str(self.session_id),
                            "sports_id": int(self.sports_id),
                            "left_emg": int(left_emg),
                            "right_emg": int(right_emg),
                            "accuracy": int(accuracy),
                            "rep_count": int(rep_count),
                            "set_count": int(set_count),
                            "phase": str(phase),
                            "timestamp": timestamp,
                            **error_data,
                    }
                    # 스켈레톤 좌표 포함 (프론트엔드 오버레이용, ~300bytes)
                    if skeleton:
                        metric_dict["skeleton"] = skeleton
                    metric_data = json.dumps(metric_dict)
                    self.redis_client.rpush(data_key, metric_data)
                    # 리스트 크기 제한 (오래된 데이터 제거)
                    self.redis_client.ltrim(data_key, -DATA_LIST_MAX_LEN, -1)
                    self.redis_client.expire(
                        data_key, 7200
                    )  # 2시간 TTL (세션 동안 유지)

                    # [DEBUG] 첫 3회 데이터 RPUSH 로그
                    if not hasattr(self, "_data_push_success"):
                        self._data_push_success = 0
                    self._data_push_success += 1
                    if self._data_push_success <= 3:
                        print(
                            f"[DEBUG RPUSH] #{self._data_push_success} key={data_key}, "
                            f"L={left_emg}, R={right_emg}, acc={accuracy}, phase={phase}"
                        )
                        sys.stdout.flush()

                except Exception as data_err:
                    if not hasattr(self, "_data_push_fail"):
                        self._data_push_fail = 0
                    self._data_push_fail += 1
                    if self._data_push_fail <= 5:
                        print(
                            f"[ERROR DATA RPUSH] #{self._data_push_fail}: {type(data_err).__name__}: {data_err}"
                        )
                        print(
                            f"  key={data_key}, left_emg type={type(left_emg)}, "
                            f"accuracy type={type(accuracy)}, error_data={error_data}"
                        )
                        sys.stdout.flush()

            # 성공 카운트 (스레드 안전)
            with RealtimeExerciseRunner._class_lock:
                RealtimeExerciseRunner._send_success_count += 1
                count = RealtimeExerciseRunner._send_success_count
            if count == 1:
                print(f"[Redis Direct] First successful write: frame={frame_key if frame is not None else 'N/A'}")
            if count % 100 == 0:
                print(f"[Redis Direct] Wrote {count} frames successfully")

        except redis.RedisError as e:
            with RealtimeExerciseRunner._class_lock:
                RealtimeExerciseRunner._send_fail_count += 1
                fail_count = RealtimeExerciseRunner._send_fail_count
            if fail_count <= 5:
                print(f"[ERROR] Redis write failed: {e}")
        except Exception as e:
            with RealtimeExerciseRunner._class_lock:
                RealtimeExerciseRunner._send_fail_count += 1
                fail_count = RealtimeExerciseRunner._send_fail_count
            if fail_count <= 5:
                print(f"[ERROR] Send failed: {e}")

    def publish_rep_to_unity(self, rep_count: int, rep_damage: int, max_emg: int, max_accuracy: int):
        """
        [Unity] 1회(Rep) 완료 시 Redis Publish → 자동 공격 트리거

        데이터: 해당 Rep의 데미지 + 근활성도 → 보스 HP 감소 + 공격 애니메이션
        """
        try:
            channel = f"{REDIS_CHANNEL_PREFIX}:{self.user_id}"

            message = {
                "type": "REP_COMPLETE",
                "user_id": int(self.user_id),
                "session_id": str(self.session_id),
                "rep_count": int(rep_count),
                "set_count": int(self.session_data.total_sets + 1),
                "rep_damage": int(rep_damage),
                "max_emg": int(max_emg),
                "max_accuracy": int(max_accuracy),
                "timestamp": datetime.now().isoformat()
            }

            self.redis_client.publish(channel, json.dumps(message))
            print(f"[Redis] REP_COMPLETE → {channel}: rep={rep_count}, dmg={rep_damage}, emg={max_emg}, acc={max_accuracy}")

        except redis.RedisError as e:
            print(f"[ERROR] Redis REP_COMPLETE publish failed: {e}")

    def publish_to_unity(self, total_damage: int, set_count: int):
        """
        [Unity] 세트 완료 시 Redis Publish

        데이터: Total Damage (정수) → 보스 HP 감소
        """
        try:
            channel = f"{REDIS_CHANNEL_PREFIX}:{self.user_id}"

            message = {
                "type": "SET_COMPLETE",
                "user_id": int(self.user_id),
                "session_id": str(self.session_id),
                "set_count": int(set_count),
                "total_damage": int(total_damage),
                "timestamp": datetime.now().isoformat()
            }

            self.redis_client.publish(channel, json.dumps(message))
            print(f"[Redis] SET_COMPLETE → {channel}: damage={total_damage}")

        except redis.RedisError as e:
            print(f"[ERROR] Redis publish failed: {e}")

    def calculate_redis_averages(self) -> Dict[str, float]:
        """
        [Redis 데이터 트랙] 누적된 모든 지표에서 평균 계산

        Returns:
            {"avg_emg": float, "avg_accuracy": float, "total_frames": int}
        """
        try:
            data_key = f"{REDIS_DATA_KEY}:{self.user_id}:{self.session_id}"
            all_data = self.redis_client.lrange(data_key, 0, -1)

            if not all_data:
                return {"avg_emg": 0, "avg_accuracy": 0, "total_frames": 0}

            total_emg = 0
            total_accuracy = 0
            count = 0

            for item in all_data:
                try:
                    metric = json.loads(item)
                    avg_emg = (
                        metric.get("left_emg", 0) + metric.get("right_emg", 0)
                    ) // 2
                    total_emg += avg_emg
                    total_accuracy += metric.get("accuracy", 0)
                    count += 1
                except json.JSONDecodeError:
                    continue

            if count == 0:
                return {"avg_emg": 0, "avg_accuracy": 0, "total_frames": 0}

            return {
                "avg_emg": round(total_emg / count, 2),
                "avg_accuracy": round(total_accuracy / count, 2),
                "total_frames": count,
            }

        except redis.RedisError as e:
            print(f"[ERROR] Redis average calculation failed: {e}")
            return {"avg_emg": 0, "avg_accuracy": 0, "total_frames": 0}

    def cleanup_redis_data(self):
        """
        [Redis 정리] 세션 종료 후 데이터 삭제 (메모리 관리)
        """
        try:
            # 영상 프레임 키 삭제
            frame_key = f"{REDIS_FRAME_KEY}:{self.user_id}"
            self.redis_client.delete(frame_key)

            # 데이터 트랙 키 삭제
            data_key = f"{REDIS_DATA_KEY}:{self.user_id}:{self.session_id}"
            self.redis_client.delete(data_key)

            print(f"[Redis] Cleaned up session data for user {self.user_id}")

        except redis.RedisError as e:
            print(f"[WARN] Redis cleanup failed: {e}")

    def send_session_end(self):
        """
        [백엔드] 게임 종료 시 세션 평균값 전송

        1. Redis 누적 데이터에서 정확한 평균 계산
        2. 백엔드 DB로 전송
        3. Redis 데이터 정리 (메모리 관리)
        """
        try:
            # Redis에서 전체 세션 평균 계산
            redis_avg = self.calculate_redis_averages()
            print(
                f"[Session] Redis data - Frames: {redis_avg['total_frames']}, "
                f"Avg EMG: {redis_avg['avg_emg']}, Avg Acc: {redis_avg['avg_accuracy']}"
            )

            # 메모리 기반 데이터와 Redis 데이터 중 더 정확한 것 사용
            # (Redis 데이터가 더 완전할 수 있음 - 유실 없이 누적)
            avg_emg = (
                redis_avg["avg_emg"]
                if redis_avg["total_frames"] > 0
                else self.session_data.get_avg_emg()
            )
            avg_accuracy = (
                redis_avg["avg_accuracy"]
                if redis_avg["total_frames"] > 0
                else self.session_data.get_avg_accuracy()
            )

            data = {
                "user_id": self.user_id,
                "session_id": self.session_id,
                "avg_emg": round(avg_emg, 2),
                "avg_accuracy": round(avg_accuracy, 2),
                "total_reps": self.session_data.total_reps,
                "total_sets": self.session_data.total_sets,
                "total_damage": self.session_data.total_damage,
                "total_frames": redis_avg["total_frames"],
            }

            url = f"{BACKEND_URL}{API_SESSION_END}"
            response = requests.post(url, json=data, timeout=5)

            if response.status_code == 200:
                print(f"[Backend] Session end sent successfully")
                print(f"  - Avg EMG: {data['avg_emg']}")
                print(f"  - Avg Accuracy: {data['avg_accuracy']}")
                print(f"  - Total Damage: {data['total_damage']}")
                print(f"  - Total Frames: {data['total_frames']}")
            else:
                print(f"[ERROR] Session end failed: {response.status_code}")

        except requests.exceptions.RequestException as e:
            print(f"[ERROR] Session end request failed: {e}")

        finally:
            # Redis 데이터 정리 (메모리 관리)
            self.cleanup_redis_data()

    # ========================================================
    # Rep/Set 관리
    # ========================================================

    def on_rep_start(self):
        """Rep 시작 시 호출"""
        self.set_data.start_rep()
        self.rep_in_progress = True
        print(f"[Rep] Started (Set {self.session_data.total_sets + 1})")

    def on_rep_complete(self):
        """Rep 완료 시 호출 → Unity에 REP_COMPLETE 신호 발송"""
        # complete_rep() 전에 피크값을 가져옴 (complete 후 current_rep이 None이 됨)
        rep_max_emg = self.set_data.current_rep.max_emg if self.set_data.current_rep else 0
        rep_max_accuracy = self.set_data.current_rep.max_accuracy if self.set_data.current_rep else 0
        rep_damage = self.set_data.current_rep.get_damage() if self.set_data.current_rep else 0

        self.set_data.complete_rep()
        self.session_data.total_reps += 1
        self.rep_in_progress = False

        current_reps = len(self.set_data.reps)
        print(f"[Rep] Completed: {current_reps}/{self.target_reps} "
              f"(EMG={rep_max_emg}, Acc={rep_max_accuracy}, Dmg={rep_damage})")

        # Unity에 REP_COMPLETE 발송 (백그라운드 스레드 — 메인 루프 블로킹 방지)
        threading.Thread(
            target=self.publish_rep_to_unity,
            args=(current_reps, rep_damage, rep_max_emg, rep_max_accuracy),
            daemon=True
        ).start()

        # 세트 완료 체크 — 즉시 리셋하지 않고 플래그만 설정
        # (send_to_frontend에서 "target_reps/target_reps" 상태를 보낸 후 리셋)
        if self.set_data.is_complete(self.target_reps):
            self._pending_set_complete = True

    def on_set_complete(self):
        """세트 완료 시 호출 (3회 완료)"""
        total_damage = self.set_data.get_total_damage()
        set_count = self.session_data.total_sets + 1

        print(f"\n{'='*50}")
        print(f"[SET {set_count} COMPLETE]")
        print(f"  - Reps: {len(self.set_data.reps)}")

        for i, rep in enumerate(self.set_data.reps):
            print(
                f"  - Rep {i+1}: EMG={rep.max_emg}, Acc={rep.max_accuracy}, Dmg={rep.get_damage()}"
            )

        print(f"  - Total Damage: {total_damage}")
        print(f"{'='*50}\n")

        # Unity로 데미지 전송 (Redis)
        self.publish_to_unity(total_damage, set_count)

        # 세션 데이터 업데이트
        self.session_data.add_set_damage(total_damage)

        # 세트 데이터 초기화
        self.set_data.reset()

    # ========================================================
    # 메인 실행 루프
    # ========================================================

    def process_frame(
        self, landmarks, landmarks_norm, img_width, img_height
    ) -> Tuple[int, int, int, str]:
        """
        한 프레임 처리

        Args:
            landmarks: 픽셀 좌표 [[x*w, y*h, z*w], ...] (오류 검출, Phase용)
            landmarks_norm: 정규화 좌표 [[x, y, z], ...] (EMG 예측용)

        Returns:
            (left_emg, right_emg, accuracy, phase)
        """
        joints = landmarks_to_joints(landmarks)
        joints_norm = landmarks_to_joints(landmarks_norm)

        # 근활성도 예측 (정규화 좌표 사용 - 학습 데이터와 스케일 일치)
        left_emg, right_emg = self.emg_predictor.predict(joints_norm)

        # LSTM 오류 분류 (16프레임 윈도우, 픽셀 좌표 - 비율/각도 기반으로 스케일 독립)
        if self.error_classifier is not None:
            error_result = self.error_classifier.predict(joints)
            if error_result is not None:
                self.last_error_result = error_result

        # Phase 추론 (각도 기반 - 스케일 독립)
        phase = self._infer_phase(joints)

        # 오류 결과 기반 정확도 계산 (Phase 기반 필터링 포함)
        accuracy = self._calculate_accuracy_from_errors(phase)

        # Rep 상태 관리 (EMG 기반 카운팅)
        avg_emg = (left_emg + right_emg) / 2.0
        self._update_rep_state(phase, avg_emg)

        return left_emg, right_emg, accuracy, phase

    def _calculate_accuracy_from_errors(self, phase: str = "UNKNOWN") -> int:
        """
        오류 확률 기반 정확도 계산 (100 - 감점)

        Phase 기반 필터링:
        - READY/UNKNOWN: 오류 판정 안함 (100점)
        - DOWN/UP: 일부 오류만 체크
        - BOTTOM: 모든 오류 체크
        """
        if self.last_error_result is None:
            return 80  # 기본값 (LSTM 큐 충전 전)

        # READY 상태에서는 오류 판정 안 함
        if phase in ("READY", "UNKNOWN"):
            return 95

        error_weights = EXERCISE_CONFIG.get(self.exercise_type, {}).get(
            "error_weights", {}
        )
        score = 100

        # 오류 이름 → config error_weights 매핑
        error_to_config = {
            # 덤벨컬
            "elbow_forward": "elbow_fixed",
            "body_swing": "spine_neutral",
            # 스쿼트
            "knee_valgus": "knee_tracking",
            "depth_shallow": "depth_too_shallow",
            "weight_shift": "weight_imbalance",
        }

        # Phase 기반 활성 오류 필터
        active_errors = set()
        if self.exercise_type == "squat":
            if phase in ("DOWN", "UP"):
                active_errors = {"depth_shallow", "weight_shift"}
            elif phase == "BOTTOM":
                active_errors = {"knee_valgus", "depth_shallow", "weight_shift"}
        elif self.exercise_type == "dumbbell_curl":
            if phase in ("DOWN", "UP", "BOTTOM"):
                active_errors = {"elbow_forward", "body_swing"}

        # 오류 임계값 (0.5 → 0.65로 상향, 거짓양성 방지)
        ERROR_THRESHOLD = 0.65

        for error_name, prob in self.last_error_result.items():
            # Phase에서 활성화된 오류만 감점
            if error_name not in active_errors:
                continue
            if prob > ERROR_THRESHOLD:
                config_key = error_to_config.get(error_name, "")
                weight = error_weights.get(config_key, 15)
                score -= int(weight * prob)

        return max(0, min(100, score))

    def _infer_phase(self, joints: Dict[str, np.ndarray]) -> str:
        """관절 좌표에서 Phase 추론"""
        if self.exercise_type == "squat":
            lh = joints.get("L_Hip")
            rh = joints.get("R_Hip")
            lk = joints.get("L_Knee")
            rk = joints.get("R_Knee")
            la = joints.get("L_Ankle")
            ra = joints.get("R_Ankle")

            if all(v is not None for v in [lh, rh, lk, rk, la, ra]):
                from error_classifier import angle_3d

                l_angle = angle_3d(lh, lk, la)
                r_angle = angle_3d(rh, rk, ra)
                avg = (l_angle + r_angle) / 2.0

                if avg >= 160:
                    return "READY"
                elif avg >= 130:
                    if self.prev_phase in ("READY", "DOWN"):
                        return "DOWN"
                    else:
                        return "UP"
                else:
                    return "BOTTOM"

        elif self.exercise_type == "dumbbell_curl":
            ls = joints.get("L_Shoulder")
            rs = joints.get("R_Shoulder")
            le = joints.get("L_Elbow")
            re = joints.get("R_Elbow")
            lw = joints.get("L_Wrist")
            rw = joints.get("R_Wrist")

            if all(v is not None for v in [ls, rs, le, re, lw, rw]):
                from error_classifier import angle_3d

                l_angle = angle_3d(ls, le, lw)
                r_angle = angle_3d(rs, re, rw)
                avg = (l_angle + r_angle) / 2.0

                if avg >= 140:
                    return "READY"
                elif avg <= 100:
                    return "BOTTOM"
                else:
                    if self.prev_phase in ("READY", "DOWN"):
                        return "DOWN"
                    else:
                        return "UP"

        elif self.exercise_type == "side_lunge":
            lh = joints.get("L_Hip")
            rh = joints.get("R_Hip")
            lk = joints.get("L_Knee")
            rk = joints.get("R_Knee")
            la = joints.get("L_Ankle")
            ra = joints.get("R_Ankle")

            if all(v is not None for v in [lh, rh, lk, rk, la, ra]):
                from error_classifier import angle_3d

                l_angle = angle_3d(lh, lk, la)
                r_angle = angle_3d(rh, rk, ra)
                # 사이드런지: 한쪽 다리만 굽히므로 최소 각도로 판단
                min_angle = min(l_angle, r_angle)

                if min_angle >= 160:
                    return "READY"
                elif min_angle >= 120:
                    if self.prev_phase in ("READY", "DOWN"):
                        return "DOWN"
                    else:
                        return "UP"
                else:
                    return "BOTTOM"

        return "UNKNOWN"

    # EMG 기반 횟수 카운팅 임계값 (프론트엔드 표시 기준)
    # 운동별 스케일: dumbbell_curl=5, squat/side_lunge=3 (프론트엔드와 동일)
    EMG_DISPLAY_SCALE_MAP = {
        "dumbbell_curl": 5,
        "squat": 3,
        "side_lunge": 3,
    }
    # 운동별 임계값: (HIGH, LOW) - 표시 EMG 기준
    EMG_THRESHOLD_MAP = {
        "dumbbell_curl": (40, 20),  # 40% 이상 → 활성, 20% 이하 → 1회 완료
        "squat": (40, 20),          # 40% 이상 → 활성, 20% 이하 → 1회 완료
        "side_lunge": (40, 20),     # 40% 이상 → 활성, 20% 이하 → 1회 완료
    }

    # 디버그 카운터
    _rep_debug_count = 0

    # 횟수 인식 쿨다운 (초)
    REP_COOLDOWN_SEC = 1.5

    def _update_rep_state(self, phase: str, avg_emg: float = 0):
        """Rep 상태 업데이트 (EMG 기반)

        표시 근활성도가 40% 이상 올라간 후 20% 이하로 떨어지면 1회 카운트.
        DB 저장값(raw EMG)은 변경 없음, 횟수 인식용 스케일만 적용.
        쿨다운: 1회 완료 후 1.5초간 다음 횟수 시작 방지 (노이즈 필터링)
        """
        scale = self.EMG_DISPLAY_SCALE_MAP.get(self.exercise_type, 3)
        high_thresh, low_thresh = self.EMG_THRESHOLD_MAP.get(self.exercise_type, (40, 20))
        displayed_emg = avg_emg * scale

        # [DEBUG] 횟수 인식 상태 로깅
        RealtimeExerciseRunner._rep_debug_count += 1
        if (
            RealtimeExerciseRunner._rep_debug_count <= 10
            or RealtimeExerciseRunner._rep_debug_count % 30 == 0
        ):
            print(
                f"[REP DEBUG #{RealtimeExerciseRunner._rep_debug_count}] "
                f"raw_avg={avg_emg:.1f}, scale={scale}, displayed={displayed_emg:.1f}, "
                f"thresh=({high_thresh},{low_thresh}), seen_bottom={self.seen_bottom}, in_progress={self.rep_in_progress}"
            )

        # 쿨다운 체크: 마지막 횟수 완료 후 1.5초 이내면 새 횟수 시작 안 함
        current_time = time.time()
        in_cooldown = (
            current_time - self._last_rep_complete_time
        ) < self.REP_COOLDOWN_SEC

        if displayed_emg >= high_thresh:
            if not self.seen_bottom and not in_cooldown:
                self.seen_bottom = True
                if not self.rep_in_progress:
                    self.on_rep_start()

        elif displayed_emg <= low_thresh:
            if self.seen_bottom:
                self.seen_bottom = False
                if self.rep_in_progress:
                    self._last_rep_complete_time = current_time  # 쿨다운 시작
                    self.on_rep_complete()

        self.prev_phase = phase

    def run(self):
        """메인 실행"""
        import sys

        sys.stdout.flush()  # 버퍼 즉시 출력

        print("\n" + "=" * 60)
        print(f"  Fit-Boss 실시간 운동 추론")
        print(f"  운동: {self.config['name']}")
        print(f"  User: {self.user_id} | Session: {self.session_id}")
        print("=" * 60)
        print(f"  - 1세트 = {self.target_reps}회")
        print(f"  - 기본 데미지 = {BASE_DAMAGE}")
        print(f"  - Backend URL: {BACKEND_URL}")
        print("=" * 60 + "\n")
        sys.stdout.flush()

        # --------------------------------------------------------
        # A. 입력 소스 모드 결정 및 초기화
        # --------------------------------------------------------
        is_redis_mode = str(self.camera_source).lower() == "redis"
        cap = None

        if is_redis_mode:
            print(f"[Input] Redis Streaming Mode Activated.")
            # Redis 키: exercise:stream:{user_id} (유니티가 여기로 쏴야 함)
            self.stream_key = f"exercise:stream:{self.user_id}"
            print(f"[Input] Listening for images on key: {self.stream_key}")
        else:
            # 로컬 웹캠 모드 초기화
            # 카메라 초기화 (인덱스 폴백)
            try:
                target_idx = int(self.camera_source)
            except ValueError:
                print(f"[ERROR] Invalid camera index: {self.camera_source}")
                target_idx = 0

            camera_indices = [target_idx] + [i for i in range(3) if i != target_idx]

            for cam_idx in camera_indices:
                print(f"[Camera] Attempting to open camera index {cam_idx}...")
                sys.stdout.flush()

                cap = cv2.VideoCapture(cam_idx)

                # 카메라 열기 재시도 (인덱스당 최대 2번)
                retry_count = 0
                while not cap.isOpened() and retry_count < 2:
                    print(
                        f"[Camera] Index {cam_idx} open failed, retry {retry_count + 1}/2..."
                    )
                    sys.stdout.flush()
                    time.sleep(0.3)
                    cap.release()
                    cap = cv2.VideoCapture(cam_idx)
                    retry_count += 1

                if cap.isOpened():
                    # 카메라 열림 확인 후 실제 프레임 읽기 테스트
                    test_ret, _ = cap.read()
                    if test_ret:
                        print(f"[Camera] Index {cam_idx} opened and read test passed!")
                        self.camera_source = str(cam_idx)  # 성공한 인덱스 저장
                        break
                    else:
                        print(
                            f"[Camera] Index {cam_idx} opened but read test FAILED, trying next..."
                        )
                        cap.release()
                        cap = None
                else:
                    cap.release()
                    cap = None

            if cap is None or not cap.isOpened():
                print(f"[ERROR] All camera indices {camera_indices} failed to open!")
                print("[ERROR] Possible causes:")
                print(
                    "  - Camera is in use by another application (browser getUserMedia?)"
                )
                print("  - Camera not connected or driver issue")
                print("  - Try closing all apps that use the camera")
                sys.stdout.flush()
                return

            # 카메라 정보 출력
            cam_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            cam_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            cam_fps = cap.get(cv2.CAP_PROP_FPS)
            print(f"[Camera] Opened successfully!")
            print(f"[Camera] Resolution: {cam_width}x{cam_height}, FPS: {cam_fps}")
            sys.stdout.flush()

        # GPU 상태 확인
        print("[GPU] Checking GPU availability...")
        sys.stdout.flush()
        try:
            import tensorflow as tf

            gpus = tf.config.list_physical_devices("GPU")
            if gpus:
                print(f"[GPU] Found {len(gpus)} GPU(s): {[g.name for g in gpus]}")
                # GPU 메모리 동적 할당 설정
                for gpu in gpus:
                    tf.config.experimental.set_memory_growth(gpu, True)
                print("[GPU] Memory growth enabled for all GPUs")
            else:
                print("[GPU] No GPU found, using CPU")
        except Exception as e:
            print(f"[GPU] TensorFlow GPU check failed: {e}")
        sys.stdout.flush()

        # MediaPipe 초기화 (GPU 최적화 설정)
        print("[MediaPipe] Initializing pose model with GPU optimization...")
        sys.stdout.flush()

        import mediapipe as mp

        try:
            mp_pose = mp.solutions.pose
        except AttributeError:
            print("[ERROR] 'mediapipe' has no attribute 'solutions'.")
            print(
                "[ERROR] This usually means your mediapipe installation is broken or incompatible with installed protobuf."
            )
            print(
                "[ERROR] For Python 3.12, try: pip install --force-reinstall mediapipe==0.10.14 protobuf==4.25.3"
            )
            print(
                "[ERROR] Note: protobuf 3.20.3 does NOT support Python 3.12, protobuf 5.x breaks MediaPipe"
            )
            sys.stdout.flush()
            return

        pose = mp_pose.Pose(
            static_image_mode=False,
            model_complexity=0,  # [최적화] 0=Lite(빠름) — 서버 스트리밍에서 속도 우선
            smooth_landmarks=True,  # 랜드마크 스무딩 (떨림 방지)
            enable_segmentation=False,  # 세그멘테이션 비활성화 (속도 향상)
            smooth_segmentation=False,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        print("[MediaPipe] Pose model initialized with GPU support (if available)")
        sys.stdout.flush()

        self.is_running = True
        frame_count = 0
        consecutive_read_failures = 0
        MAX_READ_FAILURES = 30  # 연속 30회 실패 시 카메라 재초기화
        last_send_time = time.time()
        last_log_time = time.time()

        print(f"[Runner] Starting main loop at {FRAME_SEND_FPS}fps transmission rate")
        print(f"[Runner] Redis Direct Write mode: {REDIS_HOST}:{REDIS_PORT}")
        print(f"[Runner] Frame key: {REDIS_FRAME_KEY}:{self.user_id}")
        print(f"[Runner] Data key: {REDIS_DATA_KEY}:{self.user_id}:{self.session_id}")
        sys.stdout.flush()

        try:
            while self.is_running:
              try:
                frame = None

                # [Step 1] 프레임 획득 (Redis 또는 Webcam)
                if is_redis_mode:
                    # Redis에서 최신 이미지 바이너리 가져오기 (decode_responses=False 클라이언트 사용)
                    frame_data = self.redis_binary.get(self.stream_key)

                    if frame_data:
                        try:
                            # [DEBUG] 첫 3회 프레임 수신 로그
                            if not hasattr(self, '_redis_frame_recv_count'):
                                self._redis_frame_recv_count = 0
                            self._redis_frame_recv_count += 1
                            raw_len = len(frame_data) if isinstance(frame_data, (bytes, bytearray)) else 0
                            if self._redis_frame_recv_count <= 3:
                                preview = bytes(frame_data[:20]) if isinstance(frame_data, (bytes, bytearray)) else b''
                                print(f"[Redis Read] Frame #{self._redis_frame_recv_count}: "
                                      f"{raw_len} bytes, first 20 bytes: {preview}")
                                sys.stdout.flush()

                            # 바이트 데이터를 numpy 배열로 변환 후 디코딩
                            # Note: redis_binary.get()은 동기 클라이언트로 bytes 반환 (타입체커 경고 무시)
                            np_arr = np.frombuffer(frame_data, np.uint8)  # type: ignore[arg-type]
                            frame = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)

                            if frame is None:
                                if self._redis_frame_recv_count <= 5:
                                    is_jpeg = isinstance(frame_data, (bytes, bytearray)) and len(frame_data) >= 2 and frame_data[0] == 0xFF and frame_data[1] == 0xD8
                                    print(f"[WARN] cv2.imdecode returned None! "
                                          f"Data length={raw_len}, is_jpeg_header={is_jpeg}")
                                    sys.stdout.flush()
                                continue
                            elif self._redis_frame_recv_count <= 3:
                                print(f"[Redis Read] Frame decoded OK: {frame.shape}")
                                sys.stdout.flush()
                        except Exception as e:
                            print(f"[WARN] Frame decode failed: {e}")
                            continue
                    else:
                        # 이미지가 아직 안 들어오면 CPU 과부하 방지를 위해 짧게 대기
                        if not hasattr(self, '_no_frame_log_count'):
                            self._no_frame_log_count = 0
                        self._no_frame_log_count += 1
                        if self._no_frame_log_count == 1 or self._no_frame_log_count % 500 == 0:
                            print(f"[Redis Read] No frame at key '{self.stream_key}' (poll #{self._no_frame_log_count})")
                            sys.stdout.flush()
                        time.sleep(0.01)
                        continue
                else:
                    ret, frame = cap.read()
                    if not ret:
                        consecutive_read_failures += 1
                        if (
                            consecutive_read_failures == 1
                            or consecutive_read_failures % 10 == 0
                        ):
                            print(
                                f"[Runner] Camera read failed (consecutive: {consecutive_read_failures}/{MAX_READ_FAILURES})"
                            )
                            sys.stdout.flush()

                        if consecutive_read_failures >= MAX_READ_FAILURES:
                            # 카메라 재초기화 시도
                            print(
                                f"[Runner] {MAX_READ_FAILURES}회 연속 실패! 카메라 재초기화 시도..."
                            )
                            sys.stdout.flush()
                            cap.release()
                            time.sleep(0.5)  # 하드웨어 해제 대기

                            reinit_success = False

                            # 현재 인덱스부터 다시 시도
                            try:
                                current_idx = int(self.camera_source)
                                target_indices = [current_idx] + [
                                    i for i in range(3) if i != current_idx
                                ]
                            except:
                                target_indices = [0, 1, 2]

                            for cam_idx in target_indices:
                                print(
                                    f"[Runner] Re-init: trying camera index {cam_idx}..."
                                )
                                sys.stdout.flush()
                                cap = cv2.VideoCapture(cam_idx)
                                if cap.isOpened():
                                    test_ret, _ = cap.read()
                                    if test_ret:
                                        print(
                                            f"[Runner] Re-init SUCCESS with index {cam_idx}!"
                                        )
                                        self.camera_source = str(cam_idx)
                                        reinit_success = True
                                        break
                                    else:
                                        cap.release()
                                else:
                                    cap.release()

                            if not reinit_success:
                                print("[Runner] 카메라 재초기화 실패! 루프 종료.")
                                sys.stdout.flush()
                                break

                            consecutive_read_failures = 0

                        time.sleep(0.1)
                        continue

                    consecutive_read_failures = 0  # 성공 시 카운터 리셋

                if frame is None:
                    continue

                h, w = frame.shape[:2]

                # MediaPipe 처리 (원본 프레임 사용 - 좌우 정확도 보장)
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                results = pose.process(rgb)

                left_emg, right_emg, accuracy = 0, 0, 80  # 기본값
                phase = "UNKNOWN"

                if results.pose_landmarks:
                    try:
                        # 픽셀 좌표 (오류 검출, Phase 추론용)
                        landmarks = [
                            [lm.x * w, lm.y * h, lm.z * w]
                            for lm in results.pose_landmarks.landmark
                        ]
                        # 정규화 좌표 (EMG 예측용 - 학습 데이터 스케일과 일치)
                        landmarks_norm = [
                            [lm.x, lm.y, lm.z]
                            for lm in results.pose_landmarks.landmark
                        ]

                        left_emg, right_emg, accuracy, phase = self.process_frame(landmarks, landmarks_norm, w, h)

                        # 평균 EMG (피크 계산용)
                        avg_emg = (left_emg + right_emg) // 2

                        # 피크값 업데이트
                        if self.rep_in_progress:
                            self.set_data.update_peak(avg_emg, accuracy)

                        # 세션 데이터 누적
                        self.session_data.add_frame_data(avg_emg, accuracy)
                    except Exception as frame_err:
                        # [Fix] 개별 프레임 처리 실패 시 루프 계속 진행 (추론 중단 방지)
                        if frame_count % 100 == 0:
                            print(f"[WARN] Frame processing error (non-fatal): {type(frame_err).__name__}: {frame_err}")
                            sys.stdout.flush()

                # 스켈레톤 좌표 추출 (프론트엔드 오버레이용)
                # JPEG 인코딩 없이 좌표만 전송 → 영상은 프론트엔드 Video 직접 표시
                skeleton_data = None
                if results.pose_landmarks:
                    skeleton_data = {}
                    for name, idx in MP_LANDMARKS.items():
                        if idx < len(results.pose_landmarks.landmark):
                            lm = results.pose_landmarks.landmark[idx]
                            skeleton_data[name] = [round(lm.x, 4), round(lm.y, 4)]

                # 시간 기반 FPS 제어로 프론트엔드 전송
                current_time = time.time()
                if current_time - last_send_time >= FRAME_SEND_INTERVAL:
                    # per-set rep_count 전송 (세트 내 완료된 횟수)
                    per_set_reps = len(self.set_data.reps)
                    current_set = self.session_data.total_sets + 1

                    # 거울 모드 보정: 화면이 좌우 반전되므로 사용자 시점에서
                    # 화면 왼쪽=실제 오른쪽, 화면 오른쪽=실제 왼쪽 → L/R EMG 교환
                    # [최적화] frame=None → JPEG 인코딩 제거 (skeleton 좌표만 전송)
                    # 영상은 프론트엔드 Video 엘리먼트가 직접 표시 (60fps 하드웨어 가속)
                    threading.Thread(
                        target=self.send_to_frontend,
                        args=(right_emg, left_emg, accuracy, per_set_reps,
                              current_set, None, phase, skeleton_data),
                        daemon=True
                    ).start()
                    last_send_time = current_time

                    # 전송 후 pending 세트 완료 처리 (프론트가 target/target 상태를 볼 수 있도록)
                    # [Fix] 메인 루프 블로킹 방지: 세트 완료 처리를 백그라운드 스레드에서 실행
                    if self._pending_set_complete:
                        self._pending_set_complete = False
                        threading.Thread(
                            target=self.on_set_complete,
                            daemon=True
                        ).start()

                frame_count += 1

                # 5초마다 상태 로그 출력
                if current_time - last_log_time >= 5.0:
                    pose_detected = "YES" if results.pose_landmarks else "NO"
                    error_str = ""
                    if self.last_error_result:
                        error_str = " | Errors: " + ", ".join(
                            f"{k}={v:.2f}" for k, v in self.last_error_result.items()
                        )
                    print(
                        f"[Loop] Frame #{frame_count} | Pose: {pose_detected} | "
                        f"EMG: L={left_emg} R={right_emg} | Acc: {accuracy} | "
                        f"Phase: {phase}{error_str}"
                    )
                    sys.stdout.flush()
                    last_log_time = current_time

                # CPU 과부하 방지 (로컬 웹캠 모드에서만 슬립)
                # Redis 모드는 프레임 없을 때 이미 sleep(0.01) 호출함 (line ~1074)
                if not is_redis_mode:
                    time.sleep(0.01)

              except Exception as frame_err:
                # [Fix] 개별 프레임 에러 → 해당 프레임만 스킵, 루프 계속
                if not hasattr(self, '_frame_error_count'):
                    self._frame_error_count = 0
                self._frame_error_count += 1
                if self._frame_error_count <= 5:
                    print(f"[WARN] Frame processing error #{self._frame_error_count}: "
                          f"{type(frame_err).__name__}: {frame_err}")
                    sys.stdout.flush()
                continue

        except Exception as e:
            print(f"[ERROR] Main loop exception: {e}")
            import traceback

            traceback.print_exc()
            sys.stdout.flush()

        finally:
            self.is_running = False
            if cap is not None:
                cap.release()
            pose.close()

            # 게임 종료 처리
            print("\n[Session End] Sending summary to backend...")
            sys.stdout.flush()
            self.send_session_end()

    def _draw_overlay(
        self, frame, left_emg: int, right_emg: int, accuracy: int, phase: str
    ):
        """화면 오버레이 (시연용: 클린 영상 - 텍스트/바 제거)"""
        pass

    def _draw_body_skeleton(
        self, frame, pose_landmarks, img_w: int, img_h: int, mirrored: bool = False
    ):
        """
        운동 유형에 따라 다른 스켈레톤 표시:
        - squat, side_lunge: 하체 중심 (엉덩이, 무릎, 발목, 발)
        - dumbbell_curl: 상체 중심 (어깨, 팔꿈치, 손목, 엉덩이 연결)

        Args:
            mirrored: True면 프레임이 좌우 반전된 상태이므로 x좌표를 반전하여 표시
        """
        if pose_landmarks is None:
            return

        landmarks = pose_landmarks.landmark

        # 운동 유형에 따른 관절 및 연결선 정의
        if self.exercise_type == "dumbbell_curl":
            # 상체 중심 스켈레톤 (덤벨컬)
            MP_JOINTS = {
                "L_Shoulder": 11,
                "R_Shoulder": 12,
                "L_Elbow": 13,
                "R_Elbow": 14,
                "L_Wrist": 15,
                "R_Wrist": 16,
                "L_Hip": 23,
                "R_Hip": 24,
            }
            SKELETON_CONNECTIONS = [
                ("L_Shoulder", "R_Shoulder"),
                ("L_Shoulder", "L_Elbow"),
                ("R_Shoulder", "R_Elbow"),
                ("L_Elbow", "L_Wrist"),
                ("R_Elbow", "R_Wrist"),
                ("L_Shoulder", "L_Hip"),
                ("R_Shoulder", "R_Hip"),
            ]
            EXCLUDED_JOINTS = []  # 모든 관절 표시
        else:
            # 하체 중심 스켈레톤 (스쿼트, 사이드런지)
            MP_JOINTS = {
                "L_Hip": 23,
                "R_Hip": 24,
                "L_Knee": 25,
                "R_Knee": 26,
                "L_Ankle": 27,
                "R_Ankle": 28,
                "L_Foot": 31,
                "R_Foot": 32,
                "L_Shoulder": 11,
                "R_Shoulder": 12,
            }
            SKELETON_CONNECTIONS = [
                ("L_Hip", "R_Hip"),
                ("L_Hip", "L_Knee"),
                ("R_Hip", "R_Knee"),
                ("L_Knee", "L_Ankle"),
                ("R_Knee", "R_Ankle"),
                ("L_Ankle", "L_Foot"),
                ("R_Ankle", "R_Foot"),
            ]
            EXCLUDED_JOINTS = ["L_Shoulder", "R_Shoulder"]  # 어깨 점 제외

        # 관절 좌표 추출 (mirrored면 x좌표 반전)
        joints = {}
        for name, idx in MP_JOINTS.items():
            if idx < len(landmarks):
                lm = landmarks[idx]
                x = 1.0 - lm.x if mirrored else lm.x
                joints[name] = (x, lm.y)

        # 연결선 그리기 (cyan/yellow 색상)
        for j1, j2 in SKELETON_CONNECTIONS:
            if j1 in joints and j2 in joints:
                pt1 = (int(joints[j1][0] * img_w), int(joints[j1][1] * img_h))
                pt2 = (int(joints[j2][0] * img_w), int(joints[j2][1] * img_h))
                cv2.line(frame, pt1, pt2, (255, 255, 0), 2)

        # 관절점 그리기 (녹색)
        for name, pos in joints.items():
            if name in EXCLUDED_JOINTS:
                continue
            pt = (int(pos[0] * img_w), int(pos[1] * img_h))
            cv2.circle(frame, pt, 5, (0, 255, 0), -1)


# ============================================================
# 엔트리 포인트
# ============================================================


def main():
    parser = argparse.ArgumentParser(description="Fit-Boss Realtime Exercise Runner")
    parser.add_argument(
        "--exercise",
        "-e",
        type=str,
        default="squat",
        choices=["squat", "dumbbell_curl", "side_lunge"],
        help="운동 종류 (default: squat)",
    )
    parser.add_argument(
        "--user_id", "-u", type=int, default=1, help="사용자 ID (default: 1)"
    )
    parser.add_argument(
        "--session_id",
        "-s",
        type=str,
        default=None,
        help="세션 ID (default: auto-generate)",
    )
    # [수정됨] 카메라 소스 (문자열 허용: '0', '1' 또는 'redis')
    parser.add_argument(
        "--camera",
        "-c",
        type=str,
        default="0",
        help="카메라 소스: '0'(로컬웹캠) 또는 'redis'(서버스트림)",
    )

    # 기본 데미지 (옵션)
    parser.add_argument(
        "--base_damage",
        "-d",
        type=int,
        default=None,
        help=f"기본 데미지 (default: {BASE_DAMAGE})",
    )
    parser.add_argument(
        "--target_reps",
        "-r",
        type=int,
        default=REPS_PER_SET,
        help=f"1세트당 목표 횟수 (default: {REPS_PER_SET})",
    )

    args = parser.parse_args()

    # 기본 데미지 오버라이드
    if args.base_damage:
        import config

        config.BASE_DAMAGE = args.base_damage
        print(f"[Config] BASE_DAMAGE set to {args.base_damage}")

    # 세션 ID 자동 생성
    session_id = args.session_id or f"session_{int(time.time())}"

    # 실행
    runner = RealtimeExerciseRunner(
        exercise_type=args.exercise,
        user_id=args.user_id,
        session_id=session_id,
        camera_source=args.camera,  # 문자열 그대로 전달
        target_reps=args.target_reps,
    )

    runner.run()


if __name__ == "__main__":
    main()
