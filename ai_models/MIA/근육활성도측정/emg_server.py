"""
[WSL2] 근육활성도 측정 추론 서버

Windows의 카메라 모듈(emg_monitor.py)로부터 MediaPipe 33개 관절 좌표를 UDP로 수신하고,
MIA Transformer 모델을 통해 8개 근육의 EMG(근전도) 값을 예측하여 반환합니다.

실행:
    conda activate mia
    cd ~/projects
    PYTHONPATH=. python 근육활성도측정/emg_server.py
"""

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

# ── 설정 ──
device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
UDP_IP = "0.0.0.0"
UDP_PORT = 5005

# MIA 모델은 30프레임의 연속된 동작을 보고 근육을 예측합니다.
frame_buffer = deque(maxlen=30)

# MediaPipe 33개 관절 → MIA(SMPL) 25개 관절 매핑
MP_TO_SMPL = [
    0, 11, 12, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32,  # 주요 몸통/하체
    11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22       # 팔/어깨 등
]


def load_mia_model():
    """MIA Pose→EMG 모델을 로드합니다."""
    print("MIA 모델 로딩 중...")
    model_args = {
        'threed': 'False', 'num_tokens': 50, 'dim_model': 128, 'num_classes': 20,
        'num_heads': 16, 'classif': False, 'num_encoder_layers': 8,
        'num_decoder_layers': 3, 'dropout_p': 0.1, 'device': str(device),
        'embedding': True, 'step': 30
    }
    model = transmodelposetoemg.TransformerEnc(**model_args)

    ckpt_path = os.path.join(
        os.path.dirname(__file__),
        '../pretrained-checkpoints/generalization_new_cond_clean_posetoemg/model_100.pth'
    )
    checkpoint = torch.load(ckpt_path, map_location=device, weights_only=False)

    # 3D 가중치를 2D로 변환 (필요시)
    state_dict = checkpoint['my_model']
    if state_dict['conv1.weight'].shape[2] == 75:
        old_w = state_dict['conv1.weight']
        new_w = torch.zeros(126, 1, 50, 9)
        for j in range(25):
            new_w[:, :, j * 2, :] = old_w[:, :, j * 3, :]
            new_w[:, :, j * 2 + 1, :] = old_w[:, :, j * 3 + 1, :]
        state_dict['conv1.weight'] = new_w

    model.load_state_dict(state_dict, strict=False)
    model.to(device)
    model.eval()
    print("모델 로드 완료!")
    return model


def convert_landmarks_to_smpl(all_landmarks):
    """MediaPipe 33개 관절을 MIA 모델 입력용 50차원(25관절×2D)으로 변환합니다."""
    pose = np.zeros(50)
    if all_landmarks and len(all_landmarks) >= 33:
        for i in range(25):
            mp_idx = MP_TO_SMPL[i]
            pose[i * 2] = all_landmarks[mp_idx][0]      # x
            pose[i * 2 + 1] = all_landmarks[mp_idx][1]  # y
    return pose


def main():
    model = load_mia_model()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((UDP_IP, UDP_PORT))
    print(f"근육활성도 측정 서버 가동 중... (GPU: {device}, port: {UDP_PORT})")

    try:
        while True:
            data, addr = sock.recvfrom(8192)
            msg = json.loads(data.decode())

            all_landmarks = msg.get('all_landmarks')
            current_pose = convert_landmarks_to_smpl(all_landmarks)

            if not (all_landmarks and len(all_landmarks) >= 33):
                # 예외: 전신 좌표 없으면 부분만 채움
                current_pose[24:26] = msg.get('r_shoulder', [0, 0])[:2]
                current_pose[28:30] = msg.get('r_elbow', [0, 0])[:2]
                current_pose[32:34] = msg.get('r_wrist', [0, 0])[:2]

            frame_buffer.append(current_pose)

            # 30프레임 쌓이면 추론 수행
            if len(frame_buffer) == 30:
                input_seq = np.array(frame_buffer)
                input_tensor = torch.tensor(input_seq, dtype=torch.float32).unsqueeze(0).to(device)
                cond = torch.tensor([[0.5]]).to(device)

                with torch.no_grad():
                    emg_output = model(input_tensor, cond)

                bicep_val = emg_output[0, 7, -1].item()

                print(f"Full-Body -> Angle: {msg.get('elbow_angle', 0):.1f}° | Bicep: {bicep_val:.2f}")
                result_data = json.dumps({"bicep_emg": bicep_val}).encode()
                sock.sendto(result_data, addr)

    except KeyboardInterrupt:
        print("\n서버 중단")
    finally:
        sock.close()


if __name__ == '__main__':
    main()
