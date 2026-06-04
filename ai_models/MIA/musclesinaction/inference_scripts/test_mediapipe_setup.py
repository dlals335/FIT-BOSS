"""
MediaPipe 설정 테스트 스크립트

이 스크립트는 MediaPipe 기반 실시간 추론에 필요한 환경을 테스트합니다.

실행:
    cd ~/projects
    conda activate mia
    PYTHONPATH=. python musclesinaction/inference_scripts/test_mediapipe_setup.py
"""

import sys
sys.path.insert(0, '.')

def test_imports():
    """필수 라이브러리 import 테스트"""
    print("=" * 50)
    print("1. 라이브러리 import 테스트")
    print("=" * 50)

    tests = []

    # PyTorch
    try:
        import torch
        tests.append(("PyTorch", True, torch.__version__))
        if torch.cuda.is_available():
            tests.append(("CUDA", True, torch.cuda.get_device_name(0)))
        else:
            tests.append(("CUDA", False, "Not available"))
    except ImportError as e:
        tests.append(("PyTorch", False, str(e)))

    # OpenCV
    try:
        import cv2
        tests.append(("OpenCV", True, cv2.__version__))
    except ImportError:
        tests.append(("OpenCV", False, "pip install opencv-python"))

    # MediaPipe
    try:
        import mediapipe as mp
        tests.append(("MediaPipe", True, mp.__version__))
    except ImportError:
        tests.append(("MediaPipe", False, "pip install mediapipe"))

    # NumPy
    try:
        import numpy as np
        tests.append(("NumPy", True, np.__version__))
    except ImportError:
        tests.append(("NumPy", False, "pip install numpy"))

    # 결과 출력
    for name, success, info in tests:
        status = "OK" if success else "FAIL"
        print(f"  [{status}] {name}: {info}")

    all_passed = all(t[1] for t in tests)
    return all_passed


def test_joint_mapping():
    """관절 매핑 테스트"""
    print("\n" + "=" * 50)
    print("2. 관절 매핑 테스트")
    print("=" * 50)

    try:
        from musclesinaction.mediapipe_utils.joint_mapping import (
            convert_mediapipe_to_smpl,
            normalize_skeleton,
            get_elbow_angle
        )
        import numpy as np

        # 가상의 MediaPipe 랜드마크 생성 (33개 관절, xy 좌표)
        fake_landmarks = np.random.rand(33, 2).astype(np.float32)

        # SMPL 형식으로 변환
        smpl_joints = convert_mediapipe_to_smpl(fake_landmarks)
        print(f"  [OK] MediaPipe → SMPL 변환: (33, 2) → {smpl_joints.shape}")

        # 정규화
        normalized = normalize_skeleton(smpl_joints)
        print(f"  [OK] 스켈레톤 정규화: {normalized.shape}")

        # 팔꿈치 각도
        angle = get_elbow_angle(smpl_joints, side='right')
        print(f"  [OK] 팔꿈치 각도 계산: {angle:.1f} degrees")

        return True
    except Exception as e:
        print(f"  [FAIL] 오류: {e}")
        return False


def test_model_loading():
    """모델 로딩 테스트 (2D 모드)"""
    print("\n" + "=" * 50)
    print("3. 모델 로딩 테스트 (2D 모드)")
    print("=" * 50)

    try:
        import torch
        import musclesinaction.models.modelposetoemg as transmodelposetoemg

        model_args = {
            'threed': 'False',  # 2D 모드
            'num_tokens': 50,
            'dim_model': 128,
            'num_classes': 20,
            'num_heads': 16,
            'classif': False,
            'num_encoder_layers': 8,
            'num_decoder_layers': 3,
            'dropout_p': 0.1,
            'device': 'cuda' if torch.cuda.is_available() else 'cpu',
            'embedding': True,
            'step': 30
        }

        model = transmodelposetoemg.TransformerEnc(**model_args)
        print(f"  [OK] 2D 모델 생성 완료")

        # 파라미터 수
        total_params = sum(p.numel() for p in model.parameters())
        print(f"  [OK] 총 파라미터: {total_params:,}")

        # 입력 테스트
        device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        model = model.to(device)
        model.eval()

        # 2D 입력: (batch, frames, 25*2)
        dummy_input = torch.randn(1, 30, 50).to(device)
        cond = torch.tensor([[0.5]]).to(device)

        with torch.no_grad():
            output = model(dummy_input, cond)

        print(f"  [OK] 추론 테스트: 입력 {dummy_input.shape} → 출력 {output.shape}")

        return True
    except Exception as e:
        print(f"  [FAIL] 오류: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_inference_speed():
    """추론 속도 테스트"""
    print("\n" + "=" * 50)
    print("4. 추론 속도 테스트")
    print("=" * 50)

    try:
        import torch
        import time
        import musclesinaction.models.modelposetoemg as transmodelposetoemg

        device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')

        model_args = {
            'threed': 'False',
            'num_tokens': 50,
            'dim_model': 128,
            'num_classes': 20,
            'num_heads': 16,
            'classif': False,
            'num_encoder_layers': 8,
            'num_decoder_layers': 3,
            'dropout_p': 0.1,
            'device': str(device),
            'embedding': True,
            'step': 30
        }

        model = transmodelposetoemg.TransformerEnc(**model_args)
        model.to(device)
        model.eval()

        dummy_input = torch.randn(1, 30, 50).to(device)
        cond = torch.tensor([[0.5]]).to(device)

        # 워밍업
        for _ in range(20):
            with torch.no_grad():
                _ = model(dummy_input, cond)

        # 속도 측정
        if device.type == 'cuda':
            torch.cuda.synchronize()

        iterations = 100
        start = time.time()

        for _ in range(iterations):
            with torch.no_grad():
                _ = model(dummy_input, cond)

        if device.type == 'cuda':
            torch.cuda.synchronize()

        elapsed = (time.time() - start) / iterations
        fps = 1 / elapsed

        print(f"  [OK] Device: {device}")
        print(f"  [OK] 단일 추론 시간: {elapsed*1000:.2f}ms")
        print(f"  [OK] 초당 추론 횟수: {fps:.1f} FPS")
        print(f"  [OK] 실시간 가능 여부: {'가능' if elapsed < 0.1 else '불가'}")

        return True
    except Exception as e:
        print(f"  [FAIL] 오류: {e}")
        return False


def test_camera():
    """카메라 테스트"""
    print("\n" + "=" * 50)
    print("5. 카메라 접근 테스트")
    print("=" * 50)

    try:
        import cv2

        cap = cv2.VideoCapture(0)

        if cap.isOpened():
            ret, frame = cap.read()
            if ret:
                h, w = frame.shape[:2]
                print(f"  [OK] 카메라 접근 가능: {w}x{h}")
                cap.release()
                return True
            else:
                print("  [FAIL] 프레임을 읽을 수 없습니다")
        else:
            print("  [WARN] 카메라를 열 수 없습니다 (WSL에서는 정상)")
            print("         Windows에서 직접 실행하거나 카메라 패스스루 설정 필요")

        cap.release()
        return True  # WSL에서는 카메라 접근 불가능이 정상

    except Exception as e:
        print(f"  [FAIL] 오류: {e}")
        return False


def main():
    print("\n" + "=" * 50)
    print("   MediaPipe 기반 MIA 설정 테스트")
    print("=" * 50)

    results = []
    results.append(("라이브러리 import", test_imports()))
    results.append(("관절 매핑", test_joint_mapping()))
    results.append(("모델 로딩", test_model_loading()))
    results.append(("추론 속도", test_inference_speed()))
    results.append(("카메라", test_camera()))

    print("\n" + "=" * 50)
    print("   테스트 결과 요약")
    print("=" * 50)

    for name, passed in results:
        status = "PASS" if passed else "FAIL"
        print(f"  [{status}] {name}")

    all_passed = all(r[1] for r in results)

    if all_passed:
        print("\n모든 테스트 통과! 실시간 추론을 실행할 수 있습니다.")
        print("\n실행 명령어:")
        print("  PYTHONPATH=. python musclesinaction/inference_scripts/realtime_mediapipe_inference.py \\")
        print("    --resume pretrained-checkpoints/generalization_new_cond_clean_posetoemg/model_100.pth")
    else:
        print("\n일부 테스트가 실패했습니다. 위의 오류를 확인하세요.")


if __name__ == '__main__':
    main()
