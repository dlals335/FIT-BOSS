"""
개인화 어댑터 가중치 관리 API

사용자별 어댑터 가중치 업로드/다운로드
- POST /api/v1/adapter/upload: 어댑터 가중치 업로드
- GET /api/v1/adapter/download: 어댑터 가중치 다운로드
- GET /api/v1/adapter/status: 어댑터 상태 조회
- DELETE /api/v1/adapter/delete: 어댑터 삭제

개인화 파이프라인 (NEW):
- POST /api/v1/adapter/calibration: 캘리브레이션 데이터 수신
- POST /api/v1/adapter/train: 학습 트리거 (비동기)
- GET /api/v1/adapter/train/status/{user_id}: 학습 상태 조회
"""
import os
import sys
import json
import logging
import subprocess
import threading
import time
import numpy as np
from datetime import datetime
from typing import Optional, List, Dict, Any
from enum import Enum

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, BackgroundTasks
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel

from db.database import get_db, redis_client
from routers.account_router import get_current_user
from db.models import User
from config import settings

# Redis 채널 (어댑터 리로드 신호용)
ADAPTER_RELOAD_CHANNEL = "adapter:reload"

router = APIRouter(prefix="/api/v1/adapter", tags=["Adapter"])
logger = logging.getLogger(__name__)

# 어댑터 저장 디렉토리 (backend/adapters/)
ADAPTERS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'adapters')

# 캘리브레이션 데이터 저장 디렉토리
CALIBRATION_DIR = os.getenv('CALIBRATION_DIR', os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    'ai_models', 'projects', '덤벨컬모델_경량화_ai모델', 'calibration_data'
))

# AI 모델 디렉토리 (train_adapter.py 경로)
def get_ai_models_dir():
    if settings.AI_MODELS_DIR and os.path.exists(settings.AI_MODELS_DIR):
        print(f"[AdapterRouter] Using configured AI_MODELS_DIR: {settings.AI_MODELS_DIR}")
        return settings.AI_MODELS_DIR
        
    # 기본값: 상대 경로
    default_dir = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
        'ai_models', 'projects', '덤벨컬모델_경량화_ai모델'
    )
    return default_dir

AI_MODELS_DIR = get_ai_models_dir()

# 학습 상태 관리 (메모리 기반 - 실제 서비스에서는 Redis 사용 권장)
class TrainingStatus(str, Enum):
    IDLE = "idle"
    SAVING_DATA = "saving_data"
    TRAINING = "training"
    COMPLETED = "completed"
    FAILED = "failed"

# 사용자별 학습 상태 저장
training_status_store: Dict[int, Dict[str, Any]] = {}


class AdapterStatusResponse(BaseModel):
    """어댑터 상태 응답"""
    user_id: int
    has_adapter: bool
    adapter_path: Optional[str] = None
    created_at: Optional[str] = None
    metrics: Optional[dict] = None


class AdapterUploadResponse(BaseModel):
    """어댑터 업로드 응답"""
    success: bool
    message: str
    adapter_path: Optional[str] = None


class AdapterDeleteResponse(BaseModel):
    """어댑터 삭제 응답"""
    success: bool
    message: str


def get_user_adapter_dir(user_id: int) -> str:
    """사용자별 어댑터 디렉토리 경로"""
    return os.path.join(ADAPTERS_DIR, f'user_{user_id}')


def get_adapter_path(user_id: int) -> str:
    """어댑터 파일 경로"""
    return os.path.join(get_user_adapter_dir(user_id), 'adapter.pth')


def get_metrics_path(user_id: int) -> str:
    """메트릭스 파일 경로"""
    return os.path.join(get_user_adapter_dir(user_id), 'metrics.json')


@router.get("/status", response_model=AdapterStatusResponse)
async def get_adapter_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    현재 사용자의 어댑터 상태 조회

    Returns:
        - has_adapter: 어댑터 존재 여부
        - created_at: 생성 시간
        - metrics: 학습 메트릭스 (에폭, 손실 등)
    """
    user_id = current_user.user_id  # type: ignore
    adapter_path = get_adapter_path(user_id)
    metrics_path = get_metrics_path(user_id)

    has_adapter = os.path.exists(adapter_path)
    created_at = None
    metrics = None

    if has_adapter:
        # 파일 생성 시간
        created_at = datetime.fromtimestamp(
            os.path.getctime(adapter_path)
        ).isoformat()

        # 메트릭스 로드
        if os.path.exists(metrics_path):
            try:
                with open(metrics_path, 'r') as f:
                    metrics = json.load(f)
            except Exception as e:
                logger.warning(f"메트릭스 로드 실패: {e}")

    return AdapterStatusResponse(
        user_id=user_id,
        has_adapter=has_adapter,
        adapter_path=adapter_path if has_adapter else None,
        created_at=created_at,
        metrics=metrics
    )


@router.post("/upload", response_model=AdapterUploadResponse)
async def upload_adapter(
    adapter_file: UploadFile = File(..., description="어댑터 가중치 파일 (.pth)"),
    metrics_file: Optional[UploadFile] = File(None, description="학습 메트릭스 파일 (.json)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    어댑터 가중치 업로드

    - adapter_file: PyTorch 어댑터 가중치 파일 (.pth)
    - metrics_file: (선택) 학습 메트릭스 JSON 파일

    기존 어댑터가 있으면 덮어씁니다.
    """
    user_id = current_user.user_id  # type: ignore

    # 파일 확장자 검증
    if not adapter_file.filename or not adapter_file.filename.endswith('.pth'):
        raise HTTPException(
            status_code=400,
            detail="어댑터 파일은 .pth 확장자여야 합니다"
        )

    # 사용자 디렉토리 생성
    user_dir = get_user_adapter_dir(user_id)
    os.makedirs(user_dir, exist_ok=True)

    # 어댑터 파일 저장
    adapter_path = get_adapter_path(user_id)
    try:
        contents = await adapter_file.read()
        with open(adapter_path, 'wb') as f:
            f.write(contents)
        logger.info(f"어댑터 업로드 완료: user_id={user_id}, size={len(contents)} bytes")
    except Exception as e:
        logger.error(f"어댑터 저장 실패: {e}")
        raise HTTPException(status_code=500, detail=f"어댑터 저장 실패: {str(e)}")

    # 메트릭스 파일 저장 (있는 경우)
    if metrics_file and metrics_file.filename:
        metrics_path = get_metrics_path(user_id)
        try:
            metrics_contents = await metrics_file.read()
            with open(metrics_path, 'wb') as f:
                f.write(metrics_contents)
        except Exception as e:
            logger.warning(f"메트릭스 저장 실패 (무시됨): {e}")

    return AdapterUploadResponse(
        success=True,
        message=f"어댑터 업로드 완료 (user_id={user_id})",
        adapter_path=adapter_path
    )


@router.get("/download")
async def download_adapter(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    현재 사용자의 어댑터 가중치 다운로드

    Returns:
        어댑터 가중치 파일 (.pth)
    """
    user_id = current_user.user_id  # type: ignore
    adapter_path = get_adapter_path(user_id)

    if not os.path.exists(adapter_path):
        raise HTTPException(
            status_code=404,
            detail=f"어댑터가 존재하지 않습니다 (user_id={user_id})"
        )

    return FileResponse(
        adapter_path,
        media_type='application/octet-stream',
        filename=f'adapter_user_{user_id}.pth'
    )


@router.get("/download/metrics")
async def download_metrics(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    현재 사용자의 어댑터 학습 메트릭스 다운로드

    Returns:
        학습 메트릭스 JSON 파일
    """
    user_id = current_user.user_id  # type: ignore
    metrics_path = get_metrics_path(user_id)

    if not os.path.exists(metrics_path):
        raise HTTPException(
            status_code=404,
            detail=f"메트릭스 파일이 존재하지 않습니다 (user_id={user_id})"
        )

    return FileResponse(
        metrics_path,
        media_type='application/json',
        filename=f'metrics_user_{user_id}.json'
    )


@router.delete("/delete", response_model=AdapterDeleteResponse)
async def delete_adapter(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    현재 사용자의 어댑터 삭제

    어댑터 가중치와 메트릭스 파일을 모두 삭제합니다.
    """
    user_id = current_user.user_id  # type: ignore
    user_dir = get_user_adapter_dir(user_id)

    if not os.path.exists(user_dir):
        raise HTTPException(
            status_code=404,
            detail=f"어댑터가 존재하지 않습니다 (user_id={user_id})"
        )

    # 파일 삭제
    deleted_files = []
    for filename in ['adapter.pth', 'metrics.json']:
        filepath = os.path.join(user_dir, filename)
        if os.path.exists(filepath):
            os.remove(filepath)
            deleted_files.append(filename)

    # 빈 디렉토리 삭제
    try:
        os.rmdir(user_dir)
    except OSError:
        pass  # 디렉토리가 비어있지 않으면 무시

    logger.info(f"어댑터 삭제 완료: user_id={user_id}, files={deleted_files}")

    return AdapterDeleteResponse(
        success=True,
        message=f"어댑터 삭제 완료: {', '.join(deleted_files)}"
    )


# ==================== 개인화 파이프라인 API ====================

class CalibrationDataRequest(BaseModel):
    """캘리브레이션 데이터 요청"""
    features: List[List[List[float]]]  # (samples, seq_len, feature_dim)
    targets: List[List[List[float]]]   # (samples, seq_len, 2) - left/right EMG


class CalibrationDataResponse(BaseModel):
    """캘리브레이션 데이터 응답"""
    success: bool
    message: str
    samples_saved: int
    data_path: Optional[str] = None


class TrainTriggerResponse(BaseModel):
    """학습 트리거 응답"""
    success: bool
    message: str
    status: str


class TrainStatusResponse(BaseModel):
    """학습 상태 응답"""
    user_id: int
    status: str
    progress: Optional[int] = None
    message: Optional[str] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    metrics: Optional[dict] = None


def run_training_subprocess(user_id: int):
    """
    백그라운드에서 학습 서브프로세스 실행
    """
    try:
        training_status_store[user_id] = {
            'status': TrainingStatus.TRAINING,
            'progress': 0,
            'message': '학습 시작 중...',
            'started_at': datetime.now().isoformat(),
            'completed_at': None,
            'metrics': None
        }

        # train_adapter.py 실행
        train_script = os.path.join(AI_MODELS_DIR, 'train_adapter.py')

        # Python 실행 경로 (현재 인터프리터 사용)
        python_exe = sys.executable

        logger.info(f"학습 시작: user_id={user_id}, script={train_script}")

        # 환경 변수 전달 (CALIBRATION_DIR 등)
        env = os.environ.copy()

        result = subprocess.run(
            [python_exe, train_script, '--user_id', str(user_id)],
            cwd=AI_MODELS_DIR,
            env=env,
            capture_output=True,
            text=True,
            timeout=300  # 5분 타임아웃
        )

        if result.returncode == 0:
            # 학습 성공 - 어댑터 파일 백엔드로 복사
            local_adapter = os.path.join(AI_MODELS_DIR, 'adapters', f'user_{user_id}_adapter.pth')
            backend_adapter_dir = get_user_adapter_dir(user_id)
            os.makedirs(backend_adapter_dir, exist_ok=True)

            if os.path.exists(local_adapter):
                import shutil
                shutil.copy2(local_adapter, os.path.join(backend_adapter_dir, 'adapter.pth'))
                logger.info(f"어댑터 백엔드로 복사 완료: user_id={user_id}")

            # 메트릭스 파일도 복사
            local_metrics = os.path.join(AI_MODELS_DIR, 'adapters', f'user_{user_id}_metrics.json')
            if os.path.exists(local_metrics):
                shutil.copy2(local_metrics, os.path.join(backend_adapter_dir, 'metrics.json'))

            training_status_store[user_id] = {
                'status': TrainingStatus.COMPLETED,
                'progress': 100,
                'message': '학습 완료! 개인화 모델이 적용되었습니다.',
                'started_at': training_status_store[user_id]['started_at'],
                'completed_at': datetime.now().isoformat(),
                'metrics': None
            }
            logger.info(f"학습 완료: user_id={user_id}")

            # Redis Pub/Sub로 리로드 신호 발행 (sync 함수이므로 sync redis 사용)
            try:
                import redis as sync_redis
                from db.config import settings
                sync_r = sync_redis.Redis(
                    host=settings.REDIS_HOST, port=settings.REDIS_PORT,
                    db=settings.REDIS_DB, decode_responses=True
                )
                reload_message = json.dumps({
                    'user_id': user_id,
                    'action': 'reload',
                    'adapter_path': os.path.join(backend_adapter_dir, 'adapter.pth'),
                    'timestamp': datetime.now().isoformat()
                })
                sync_r.publish(ADAPTER_RELOAD_CHANNEL, reload_message)
                sync_r.close()
                logger.info(f"Redis 리로드 신호 발행: user_id={user_id}, channel={ADAPTER_RELOAD_CHANNEL}")
            except Exception as redis_err:
                logger.warning(f"Redis 발행 실패 (무시됨): {redis_err}")
        else:
            training_status_store[user_id] = {
                'status': TrainingStatus.FAILED,
                'progress': 0,
                'message': f'학습 실패: {result.stderr[:200] if result.stderr else "Unknown error"}',
                'started_at': training_status_store[user_id]['started_at'],
                'completed_at': datetime.now().isoformat(),
                'metrics': None
            }
            logger.error(f"학습 실패: user_id={user_id}, stderr={result.stderr}")

    except subprocess.TimeoutExpired:
        training_status_store[user_id] = {
            'status': TrainingStatus.FAILED,
            'progress': 0,
            'message': '학습 시간 초과 (5분)',
            'started_at': training_status_store[user_id].get('started_at'),
            'completed_at': datetime.now().isoformat(),
            'metrics': None
        }
        logger.error(f"학습 타임아웃: user_id={user_id}")
    except Exception as e:
        training_status_store[user_id] = {
            'status': TrainingStatus.FAILED,
            'progress': 0,
            'message': f'학습 오류: {str(e)}',
            'started_at': training_status_store[user_id].get('started_at'),
            'completed_at': datetime.now().isoformat(),
            'metrics': None
        }
        logger.error(f"학습 예외: user_id={user_id}, error={e}")


@router.post("/calibration", response_model=CalibrationDataResponse)
async def receive_calibration_data(
    data: CalibrationDataRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    캘리브레이션 데이터 수신 및 저장

    프론트엔드에서 10회 반복 완료 후 수집된 데이터를 전송
    - features: (samples, seq_len=30, feature_dim=45) 3D 포즈 특징
    - targets: (samples, seq_len=30, 2) EMG 타겟 (좌/우)
    """
    user_id = current_user.user_id  # type: ignore

    try:
        # numpy 배열로 변환
        X = np.array(data.features, dtype=np.float32)
        y = np.array(data.targets, dtype=np.float32)

        logger.info(f"캘리브레이션 데이터 수신: user_id={user_id}, X={X.shape}, y={y.shape}")

        # 데이터 검증
        if len(X) == 0 or len(y) == 0:
            raise HTTPException(status_code=400, detail="데이터가 비어있습니다")

        if X.shape[0] != y.shape[0]:
            raise HTTPException(status_code=400, detail="features와 targets의 샘플 수가 일치하지 않습니다")

        # 사용자 캘리브레이션 디렉토리 생성
        user_calib_dir = os.path.join(CALIBRATION_DIR, f'user_{user_id}')
        os.makedirs(user_calib_dir, exist_ok=True)

        # 타임스탬프로 파일명 생성
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        x_path = os.path.join(user_calib_dir, f'X_calibration_{timestamp}.npy')
        y_path = os.path.join(user_calib_dir, f'y_calibration_{timestamp}.npy')

        # 상태 업데이트
        training_status_store[user_id] = {
            'status': TrainingStatus.SAVING_DATA,
            'progress': 0,
            'message': '데이터 저장 중...',
            'started_at': datetime.now().isoformat(),
            'completed_at': None,
            'metrics': None
        }

        # 파일 저장
        np.save(x_path, X)
        np.save(y_path, y)

        logger.info(f"캘리브레이션 데이터 저장 완료: {x_path}")

        return CalibrationDataResponse(
            success=True,
            message=f"캘리브레이션 데이터 저장 완료 ({X.shape[0]} 샘플)",
            samples_saved=X.shape[0],
            data_path=user_calib_dir
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"캘리브레이션 데이터 저장 실패: {e}")
        raise HTTPException(status_code=500, detail=f"데이터 저장 실패: {str(e)}")


@router.post("/train", response_model=TrainTriggerResponse)
async def trigger_training(
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    어댑터 학습 트리거 (비동기)

    캘리브레이션 데이터가 저장된 후 호출
    백그라운드에서 train_adapter.py 실행
    """
    user_id = current_user.user_id  # type: ignore

    # 캘리브레이션 데이터 존재 확인
    user_calib_dir = os.path.join(CALIBRATION_DIR, f'user_{user_id}')
    if not os.path.exists(user_calib_dir):
        raise HTTPException(
            status_code=400,
            detail="캘리브레이션 데이터가 없습니다. 먼저 /calibration API를 호출하세요."
        )

    # 이미 학습 중인지 확인
    if user_id in training_status_store:
        current_status = training_status_store[user_id].get('status')
        if current_status == TrainingStatus.TRAINING:
            return TrainTriggerResponse(
                success=False,
                message="이미 학습이 진행 중입니다.",
                status=TrainingStatus.TRAINING
            )

    # 백그라운드 태스크로 학습 실행
    background_tasks.add_task(run_training_subprocess, user_id)

    logger.info(f"학습 트리거 완료: user_id={user_id}")

    return TrainTriggerResponse(
        success=True,
        message="학습이 시작되었습니다. /train/status/{user_id}로 진행 상황을 확인하세요.",
        status=TrainingStatus.TRAINING
    )


@router.get("/train/status/{user_id}", response_model=TrainStatusResponse)
async def get_training_status(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    학습 상태 조회

    polling 방식으로 학습 진행 상황 확인
    """
    # 본인 확인 (관리자가 아니면 본인만 조회 가능)
    if current_user.user_id != user_id:  # type: ignore
        raise HTTPException(status_code=403, detail="본인의 학습 상태만 조회할 수 있습니다")

    if user_id not in training_status_store:
        return TrainStatusResponse(
            user_id=user_id,
            status=TrainingStatus.IDLE,
            progress=None,
            message="학습 기록이 없습니다"
        )

    status_data = training_status_store[user_id]

    return TrainStatusResponse(
        user_id=user_id,
        status=status_data.get('status', TrainingStatus.IDLE),
        progress=status_data.get('progress'),
        message=status_data.get('message'),
        started_at=status_data.get('started_at'),
        completed_at=status_data.get('completed_at'),
        metrics=status_data.get('metrics')
    )
