# Pydantic의 핵심 클래스인 BaseModel을 임포트합니다. 
# 모든 스키마(DTO) 클래스는 이 BaseModel을 상속받아 데이터 검증 기능을 사용합니다.
from pydantic import BaseModel, Field

# 타입 힌팅을 위한 모듈을 임포트합니다.
# Optional: 해당 필드가 필수값이 아님(None 가능)을 명시할 때 사용합니다.
from typing import Optional

class SensorDataReq(BaseModel):
    """
    하드웨어(ESP32/Unity)로부터 수신되는 센서 데이터 스키마
    """
    ts: int = Field(..., description="타임스탬프", examples=[11670])
    emg: int = Field(..., description="근전도 센서값 (0~4095)", ge=0, le=4095)
    
    # [확장성] 나중에 IMU나 Vision 데이터가 들어올 것을 대비해 Optional로 선언
    imu: Optional[dict] = Field(None, description="IMU 센서 데이터 (가속도/자이로)")
    vision: Optional[dict] = Field(None, description="비전 AI 좌표 데이터")

class SensorDataRes(BaseModel):
    """
    분석 후 클라이언트(게임/프론트)에게 돌려줄 응답 스키마
    """
    status: str
    message: str
    processed_emg: int # 필터링되거나 가공된 EMG 값
    is_activated: bool # 근육 활성화 여부 (임계값 넘었는지)
