# routers/sensor_router.py

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from utils.connection_manager import manager
import services.sensor_service as sensor_service
import json

router = APIRouter(prefix="/ws", tags=["Sensor"])

@router.websocket("/sensor")
async def websocket_sensor_endpoint(websocket: WebSocket):
    """
    [웹소켓] 센서 데이터 중계소
    ESP32(송신) -> Server -> Vue.js(수신) & AI 모델
    """
    # 1. 연결 수락 (ESP32 및 프론트엔드 모두 접속)
    await manager.connect(websocket)
    print(f"[WS DEBUG] Client Connected: {websocket.client}") # 접속자 IP 확인
    
    try:
        while True:
            # [수정 1] receive_json() 대신 receive_text() 사용
            # 이유: JSON 형식이 깨져서 오면 receive_json은 에러를 뱉지만, receive_text는 일단 받아서 보여줍니다.
            raw_data = await websocket.receive_text()
            
            # [수정 2] 들어온 원시 데이터 로그 찍기 (여기가 핵심)
            print(f"[WS RECEIVE] Raw Data: {raw_data}") 

            # 2. 수동 파싱 (여기서 에러나면 ESP32가 보내는 문자열 포맷 문제임)
            try:
                data = json.loads(raw_data)
            except json.JSONDecodeError:
                print(f"[WS ERROR] JSON 파싱 실패! 받은 데이터: {raw_data}")
                continue # 다음 루프로 넘어감

            # 3. 서비스 로직 (일단 주석 처리 추천)
            # 데이터가 잘 들어오는 게 확인될 때까지 서비스 로직은 잠시 꺼두세요.
            response = await sensor_service.process_sensor_data(data)
            
            # 4. 에코 (테스트용)
            # await websocket.send_json({"echo": data})
            
            # -----------------------------------------------------------
            # [중요] 여기서부터 데이터 흐름이 갈라집니다.
            # -----------------------------------------------------------

            # 3-A. [데이터 전파] 프론트엔드 시각화용 (가장 중요)
            # 수신한 데이터를 그대로 연결된 모든 클라이언트(웹)에 뿌립니다.
            # (프론트엔드는 이 데이터를 받아서 그래프를 그립니다)
            await manager.broadcast(raw_data)

            # 3-B. [AI 학습/처리] 데이터 가공 및 저장 (비동기 권장)
            # JSON 파싱 후 서비스 로직 태우기
            try:
                data_json = json.loads(raw_data)
                
                # ★ AI 모델 연동 포인트
                # 여기서 AI 모델로 데이터를 전송하거나, Redis Pub/Sub을 통해 AI 서비스가 구독하게 합니다.
                # await sensor_service.save_and_train_model(data_json)
                pass
                
            except json.JSONDecodeError:
                print(f"[WS Error] JSON 파싱 실패: {raw_data}")

            # (참고) ESP32는 자신이 보낸 데이터를 다시 받을 필요가 없으므로 echo는 생략 가능


    except WebSocketDisconnect:
        print("[WS DEBUG] Client Disconnected")
        manager.disconnect(websocket)
        
    except Exception as e:
        print(f"[WS CRITICAL ERROR] {e}")
        manager.disconnect(websocket)