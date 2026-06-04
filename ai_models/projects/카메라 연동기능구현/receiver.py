import socket
import json
import torch
import numpy as np
from collections import deque
import sys
import os

# MIA 모델 라이브러리 경로 추가 (현재 projects 폴더 기준)
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import musclesinaction.models.modelposetoemg as transmodelposetoemg

# 1. 설정 및 장치 확인
device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
UDP_IP = "0.0.0.0"
UDP_PORT = 5005

# MIA 모델은 30프레임의 연속된 동작을 보고 근육을 예측합니다.
frame_buffer = deque(maxlen=30) 

# 2. MIA 모델 로드 함수
def load_mia_model():
    print("MIA 모델 로딩 중...")
    model_args = {
        'threed': 'True', 'num_tokens': 50, 'dim_model': 128, 'num_classes': 20,
        'num_heads': 16, 'classif': False, 'num_encoder_layers': 8,
        'num_decoder_layers': 3, 'dropout_p': 0.1, 'device': str(device),
        'embedding': True, 'step': 30
    }
    model = transmodelposetoemg.TransformerEnc(**model_args)
    
    # 이전에 클로드가 변환해준 가중치 파일 경로 (본인 경로에 맞게 수정 가능)
    ckpt_path = os.path.join(os.path.dirname(__file__), '../pretrained-checkpoints/generalization_new_cond_clean_posetoemg/model_100.pth')
    # weights_only=False 옵션을 추가하여 보안 필터를 해제합니다.
    checkpoint = torch.load(ckpt_path, map_location=device, weights_only=False)

    # 3D 가중치를 그대로 사용 (threed='True')
    state_dict = checkpoint['my_model']
    model.load_state_dict(state_dict, strict=False)
    model.to(device)
    model.eval()
    print("모델 로드 완료!")
    return model

model = load_mia_model()
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind((UDP_IP, UDP_PORT))

print(f"WSL 추론 서버 가동 중... (GPU: {device})")

# MediaPipe의 33개 관절 중 MIA(SMPL)의 25개 관절에 대응하는 인덱스 맵입니다.
MP_TO_SMPL = [
    23, 11, 12, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32,  # 0번: 코→왼엉덩이(골반 근사)
    11, 12, 13, 14, 15, 16, 15, 16, 15, 16, 15, 16        # 손가락(17~22)→손목(15,16) 대체
]

try:
    while True:
        # 데이터 수신 (전신 좌표는 패킷이 크므로 8192 이상 권장)
        data, addr = sock.recvfrom(8192)
        msg = json.loads(data.decode())
        
        # 윈도우에서 보낸 33개 전체 관절 리스트 가져오기
        all_landmarks = msg.get('all_landmarks')
        
        current_pose = np.zeros(75)

        # [2] 전신 좌표(33개)를 모델 입력용(25개/75차원)으로 재조립 (x,y,z)
        if all_landmarks and len(all_landmarks) >= 33:
            for i in range(25):
                if i == 0:  # 0번: 양쪽 엉덩이 중간값 (골반)
                    current_pose[0] = (all_landmarks[23][0] + all_landmarks[24][0]) / 2
                    current_pose[1] = (all_landmarks[23][1] + all_landmarks[24][1]) / 2
                    current_pose[2] = (all_landmarks[23][2] + all_landmarks[24][2]) / 2
                else:
                    mp_idx = MP_TO_SMPL[i]
                    current_pose[i*3] = all_landmarks[mp_idx][0]       # x
                    current_pose[i*3+1] = all_landmarks[mp_idx][1]     # y
                    current_pose[i*3+2] = all_landmarks[mp_idx][2]     # z
        else:
            # 예외 처리: 만약 데이터가 없으면 기존처럼 3개만이라도 채움
            current_pose[36:39] = msg.get('r_shoulder', [0,0,0])[:3]
            current_pose[42:45] = msg.get('r_elbow', [0,0,0])[:3]
            current_pose[48:51] = msg.get('r_wrist', [0,0,0])[:3]

        frame_buffer.append(current_pose)
        
        # [3] 추론 수행 (슬라이딩 윈도우: 30프레임 이상이면 매 프레임마다 추론)
        if len(frame_buffer) >= 30:
            input_seq = np.array(list(frame_buffer)[-30:])
            input_tensor = torch.tensor(input_seq, dtype=torch.float32).unsqueeze(0).to(device)
            cond = torch.tensor([[0.5]]).to(device)
            
            with torch.no_grad():
                emg_output = model(input_tensor, cond)
            
            # 근육 인덱스: 0=rightquad, 2=rightham, 4=rightglutt, 7=rightbicep
            muscle_vals = {
                "right_bicep": emg_output[0, 7, -1].item(),
                "right_glutt": emg_output[0, 4, -1].item(),
                "right_quad": emg_output[0, 0, -1].item(),
                "right_ham": emg_output[0, 2, -1].item(),
            }

            # 결과 출력 및 윈도우 역전송
            print(f"Bicep: {muscle_vals['right_bicep']:.2f} | Glutt: {muscle_vals['right_glutt']:.2f} | Quad: {muscle_vals['right_quad']:.2f} | Ham: {muscle_vals['right_ham']:.2f}")
            result_data = json.dumps(muscle_vals).encode()
            sock.sendto(result_data, addr)

except KeyboardInterrupt:
    print("\n수신 중단")
finally:
    sock.close()