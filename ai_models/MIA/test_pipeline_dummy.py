"""
카메라 없이 MIA MediaPipe 파이프라인 전체를 테스트하는 스크립트
더미 관절 데이터로 모델 추론까지 검증
"""
import sys
sys.path.insert(0, '.')

import numpy as np
import torch
import time

import musclesinaction.models.modelposetoemg as transmodelposetoemg
from musclesinaction.mediapipe_utils.joint_mapping import (
    convert_mediapipe_to_smpl,
    normalize_skeleton,
    get_elbow_angle,
)

def main():
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    print(f"Device: {device}")
    if device.type == 'cuda':
        print(f"GPU: {torch.cuda.get_device_name(0)}")

    # 1. 모델 로드
    print("\n[1] 모델 로드 중...")
    model_args = {
        'threed': 'False',
        'num_tokens': 50, 'dim_model': 128, 'num_classes': 20,
        'num_heads': 16, 'classif': False, 'num_encoder_layers': 8,
        'num_decoder_layers': 3, 'dropout_p': 0.1,
        'device': str(device), 'embedding': True, 'step': 30
    }
    model = transmodelposetoemg.TransformerEnc(**model_args)

    checkpoint = torch.load(
        'pretrained-checkpoints/generalization_new_cond_clean_posetoemg/model_100.pth',
        map_location='cpu', weights_only=False)
    state_dict = checkpoint['my_model']

    # 3D→2D 가중치 변환
    if state_dict['conv1.weight'].shape[2] == 75:
        print("  3D → 2D 가중치 변환 중...")
        old_w = state_dict['conv1.weight']
        new_w = torch.zeros(126, 1, 50, 9)
        for j in range(25):
            new_w[:, :, j*2, :] = old_w[:, :, j*3, :]
            new_w[:, :, j*2+1, :] = old_w[:, :, j*3+1, :]
        state_dict['conv1.weight'] = new_w

    model.load_state_dict(state_dict, strict=False)
    model.to(device)
    model.eval()
    print("  모델 로드 완료")

    # 2. 관절 매핑 테스트
    print("\n[2] 관절 매핑 테스트...")
    fake_mp_landmarks = np.random.rand(33, 2).astype(np.float32)
    smpl_joints = convert_mediapipe_to_smpl(fake_mp_landmarks)
    smpl_joints = normalize_skeleton(smpl_joints)
    angle = get_elbow_angle(smpl_joints, side='right')
    print(f"  변환 결과: MediaPipe(33,2) → SMPL(25,2): {smpl_joints.shape}")
    print(f"  팔꿈치 각도: {angle:.1f} degrees")

    # 3. 덤벨컬 시뮬레이션 (30프레임)
    print("\n[3] 덤벨컬 시뮬레이션 (30프레임)...")
    frames = []
    angles = []
    for f in range(30):
        # 팔꿈치 각도 사이클: 170° → 40° → 170° (1회 반복)
        t = f / 29.0
        target_angle = 170 - 130 * np.sin(np.pi * t)

        # 간단한 팔 관절 시뮬레이션 (2D 측면뷰)
        mp_landmarks = np.random.rand(33, 2).astype(np.float32) * 0.1

        # 어깨 (고정)
        mp_landmarks[12] = [0.5, 0.3]  # right_shoulder
        mp_landmarks[11] = [0.5, 0.3]  # left_shoulder

        # 팔꿈치 (어깨 아래로)
        mp_landmarks[14] = [0.5, 0.5]  # right_elbow

        # 손목 (각도에 따라 변화)
        rad = np.radians(target_angle)
        wrist_x = 0.5 + 0.15 * np.sin(rad - np.pi)
        wrist_y = 0.5 + 0.15 * np.cos(rad - np.pi)
        mp_landmarks[16] = [wrist_x, wrist_y]  # right_wrist

        # 엉덩이
        mp_landmarks[23] = [0.45, 0.7]
        mp_landmarks[24] = [0.55, 0.7]

        smpl = convert_mediapipe_to_smpl(mp_landmarks)
        smpl = normalize_skeleton(smpl)
        frames.append(smpl)
        angles.append(get_elbow_angle(smpl, side='right'))

    print(f"  프레임 수: {len(frames)}")
    print(f"  팔꿈치 각도 범위: {min(angles):.1f}° ~ {max(angles):.1f}°")

    # 4. 모델 추론
    print("\n[4] EMG 추론...")
    sequence = np.array(frames)  # (30, 25, 2)
    sequence = sequence.reshape(30, -1)  # (30, 50)

    input_tensor = torch.tensor(sequence, dtype=torch.float32).unsqueeze(0).to(device)
    cond_tensor = torch.tensor([[0.5]]).to(device)

    with torch.no_grad():
        emg_output = model(input_tensor, cond_tensor)

    emg = emg_output.squeeze(0).cpu().numpy()  # (8, 30)
    print(f"  EMG 출력 shape: {emg.shape}")

    muscle_names = ['R.Quad', 'L.Quad', 'R.Ham', 'L.Ham',
                    'R.Glut', 'L.Glut', 'L.Bicep', 'R.Bicep']

    print("\n  근육별 EMG 예측 (마지막 프레임):")
    print("  " + "-" * 40)
    for i, name in enumerate(muscle_names):
        values = emg[i]
        print(f"  {name:>8}: mean={np.mean(values):>7.2f}, "
              f"min={np.min(values):>7.2f}, max={np.max(values):>7.2f}")

    # 5. 추론 속도 벤치마크
    print("\n[5] 추론 속도 벤치마크...")

    if device.type == 'cuda':
        torch.cuda.synchronize()

    iterations = 200
    start = time.time()
    for _ in range(iterations):
        with torch.no_grad():
            _ = model(input_tensor, cond_tensor)
    if device.type == 'cuda':
        torch.cuda.synchronize()

    elapsed = (time.time() - start) / iterations
    print(f"  단일 추론: {elapsed*1000:.2f}ms")
    print(f"  초당 추론: {1/elapsed:.1f} FPS")
    print(f"  실시간 가능: {'YES' if elapsed < 0.1 else 'NO'}")

    # 6. 결과 요약
    print("\n" + "=" * 50)
    print("  파이프라인 테스트 결과: ALL PASS")
    print("=" * 50)
    print(f"  MediaPipe 관절 변환: OK")
    print(f"  2D 모델 추론: OK")
    print(f"  추론 속도: {elapsed*1000:.2f}ms ({1/elapsed:.0f} FPS)")
    print(f"  EMG 출력: {emg.shape} (8채널 × 30프레임)")
    print("=" * 50)


if __name__ == '__main__':
    main()
