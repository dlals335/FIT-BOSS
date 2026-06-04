# services/sensor_service.py

import logging
from sqlalchemy.orm import Session
from schemas.sensor_schemas import SensorDataReq, SensorDataRes
from schemas.llm_schemas import MuscleActivityRequest, MuscleActivityResponse
from db.models import HealthLog
from fastapi import HTTPException

logger = logging.getLogger(__name__)

# [설정] 근육 활성화로 판단할 임계값
EMG_THRESHOLD = 500 

async def process_sensor_data(data: dict) -> SensorDataRes:
    """
    센서 데이터를 파싱하고 유효성을 검사한 뒤 비즈니스 로직을 수행합니다.
    """
    try:
        # 1. [파싱 & 유효성 검사]
        sensor_data = SensorDataReq(**data)
        
        # 2. [비즈니스 로직] 데이터 가공
        raw_emg = sensor_data.emg
        
        # # 배열인 경우 평균값 계산 (단순 활성화 체크용)
        # # AI 저장을 위해서는 raw_emg 자체를 넘겨야 함
        # avg_emg_val = raw_emg
        # if isinstance(raw_emg, list):
        #     if len(raw_emg) > 0:
        #         avg_emg_val = sum(raw_emg) / len(raw_emg)
        #     else:
        #         avg_emg_val = 0
        
        # 3. [활성화 판단]
        is_muscle_active = raw_emg > EMG_THRESHOLD
        
        status_msg = "Muscle Activated!" if is_muscle_active else "Idle"


        # 5. 결과 반환
        return SensorDataRes(
            status="success",
            message="Data processed",
            processed_emg=raw_emg,
            is_activated=is_muscle_active
        )

    except Exception as e:
        logger.error(f"Sensor data parsing failed: {e}")
        return SensorDataRes(
            status="error",
            message=str(e),
            processed_emg=0,
            is_activated=False
        )


def create_muscle_activity_log(
    db: Session,
    data: MuscleActivityRequest,
    user_id: int = None
) -> MuscleActivityResponse:
    """
    AI 모델(RunPod)에서 세션 종료 후 전송한 근활성도 데이터를 HealthLog에 저장합니다.

    Args:
        db: SQLAlchemy 세션
        data: MuscleActivityRequest (sports_id, muscle_activity, accuracy_score, set_count, count)
        user_id: JWT에서 추출한 사용자 ID (우선 사용)

    Returns:
        MuscleActivityResponse: 저장 결과 (success, message, health_log_id)
    """
    try:
        # user_id 결정: JWT에서 추출한 값 우선, 없으면 body에서
        final_user_id = user_id if user_id else data.user_id

        if not final_user_id:
            raise HTTPException(status_code=400, detail="user_id가 필요합니다.")

        # HealthLog 생성
        new_log = HealthLog(
            user_id=final_user_id,
            sports_id=data.sports_id,
            muscle_activity=data.muscle_activity,
            accuracy_score=data.accuracy_score,  # 자세 정확도 추가
            set_count=data.set_count if data.set_count else 1,
            count=data.count if data.count else 1,
            plan_achieved=0.0  # 기본값
        )

        db.add(new_log)
        db.commit()
        db.refresh(new_log)

        return MuscleActivityResponse(
            success=True,
            message="근활성도 데이터가 성공적으로 저장되었습니다.",
            health_log_id=new_log.health_log_id
        )

    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Muscle activity save failed: {e}")
        raise HTTPException(status_code=500, detail=f"근활성도 저장 실패: {str(e)}")