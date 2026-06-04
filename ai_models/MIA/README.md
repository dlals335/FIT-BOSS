# MusclesInAction (MIA) - Pose-to-EMG Prediction

영상에서 3D 인체 포즈를 추출하고, EMG(근전도) 신호를 예측하는 딥러닝 모델입니다.
실시간 웹캠 카메라 연동을 통해 관절 각도 및 근육 활성도를 실시간으로 시각화할 수 있습니다.

## 현재 상태

**추론 및 실시간 카메라 연동 동작 확인됨** (2025.01.27)

- Pose -> EMG 배치 추론 테스트 완료
- EMG -> Pose 배치 추론 테스트 완료
- 결과 시각화 및 저장 기능 추가됨
- 실시간 카메라 연동 (Windows <-> WSL2 UDP 통신) 구현 완료

## 환경 정보

| 항목 | 버전 |
|------|------|
| OS | Windows 11 + WSL2 (Ubuntu 22.04) |
| GPU | NVIDIA RTX 4060/4070 |
| CUDA | 11.8 |
| Python | 3.10 (필수) |
| PyTorch | 2.x (CUDA 11.8) |
| numpy | < 1.24 (chumpy 호환) |
| MediaPipe | 0.10.9 |
| OpenCV | 4.x |

## 프로젝트 구조

```
projects/
├── camera/                             # [공용] 카메라 + MediaPipe 포즈 추출 모듈
│   ├── __init__.py
│   └── pose_extractor.py              # PoseExtractor 클래스 (웹캠 + 33관절 추출)
├── 근육활성도측정/                       # [EMG] 근육활성도 측정 모듈
│   ├── __init__.py
│   ├── emg_server.py                  # [WSL2] MIA 모델 추론 서버 (UDP)
│   └── emg_monitor.py                 # [Windows] 카메라 연동 + EMG 실시간 시각화
├── musclesinaction/                    # MIA 모델 핵심 코드
│   ├── configs/                        # 설정 파일 (args.py, train.yaml, inference.yaml)
│   ├── dataloader/                     # 데이터 로딩 (data.py)
│   ├── inference_scripts/              # 추론 스크립트
│   │   ├── inference_id_transf_cond_exercises_posetoemg.py   # Pose->EMG 배치 추론
│   │   ├── inference_id_transf_cond_exercises_emgtopose.py   # EMG->Pose 배치 추론
│   │   └── realtime_mediapipe_inference.py                   # 단독 실시간 추론
│   ├── mediapipe_utils/                # MediaPipe <-> SMPL 관절 매핑
│   ├── models/                         # Transformer 모델 정의
│   │   ├── modelposetoemg.py           # Pose->EMG 모델
│   │   └── modelemgtopose.py           # EMG->Pose 모델
│   ├── losses/                         # 손실 함수
│   ├── vis/                            # 시각화 모듈
│   ├── vibe_data/                      # SMPL 모델 (SMPL_NEUTRAL.pkl)
│   └── train.py                        # 학습 스크립트
├── pretrained-checkpoints/             # 사전학습 가중치
│   ├── generalization_new_cond_clean_posetoemg/model_100.pth
│   └── generalization_new_cond_clean_emgtopose_threed/model_100.pth
├── MIADatasetOfficial/                 # 데이터셋 (Subject0~9, train/val)
├── checkpoints/                        # 실험 결과 저장
├── logs/                               # 학습 로그
├── requirements.txt                    # Python 의존성
├── test_pipeline_dummy.py              # 카메라 없이 파이프라인 테스트
├── SETUP_GUIDE.md                      # 상세 설치 가이드
└── README.md                           # 이 문서
```

---

## 모듈 구조

본 프로젝트는 **카메라(공용)**와 **근육활성도 측정(EMG)**을 분리하여,
나중에 자세 피드백 등 다른 모델도 같은 카메라 모듈을 재사용할 수 있도록 설계되어 있습니다.

### camera/ - 공용 카메라 모듈

`PoseExtractor` 클래스로 웹캠 캡처 + MediaPipe 33개 관절 추출을 제공합니다.
근육활성도 측정, 자세 피드백 등 여러 모델에서 공통으로 import하여 사용합니다.

```python
from camera import PoseExtractor
extractor = PoseExtractor(camera_index=0)
extractor.start()
result = extractor.get_frame()  # {'frame': ..., 'landmarks': [[x,y], ...], ...}
```

### 근육활성도측정/ - EMG 실시간 측정

| 파일 | 실행 환경 | 역할 |
|------|-----------|------|
| `emg_monitor.py` | **Windows 11** (PowerShell/CMD) | 카메라 모듈로 포즈 추출, UDP 전송, EMG 실시간 그래프 표시 |
| `emg_server.py` | **WSL2 (Ubuntu 22.04)** | MIA 모델 로드, GPU 추론, EMG 예측값 반환 |

### 실행 방법

```bash
# 1단계: WSL2 터미널에서 EMG 서버 먼저 실행
conda activate mia
cd ~/projects
PYTHONPATH=. python 근육활성도측정/emg_server.py

# 2단계: Windows 터미널(PowerShell)에서 EMG 모니터 실행
conda activate mia
cd projects
python 근육활성도측정/emg_monitor.py
```

### 통신 구조

```
[Windows] emg_monitor.py               [WSL2] emg_server.py
  camera/ 모듈로 웹캠 캡처                 UDP 수신 (port 5005)
  MediaPipe 포즈 추출 (33 joints)         MediaPipe -> SMPL 관절 매핑 (33->25)
  UDP 전송 ──────────────────────────►   30프레임 버퍼 축적
    {all_landmarks, elbow_angle}          Transformer 모델 추론 (GPU)
  UDP 수신 ◄──────────────────────────   UDP 응답
    {bicep_emg}                           예측된 이두근 EMG 값 반환
  실시간 그래프 업데이트
```

### 향후 확장 예시 (자세 피드백 모델 추가 시)

```
자세피드백/
├── pose_feedback_server.py    # [WSL2] 자세 피드백 모델 추론
└── pose_feedback_monitor.py   # [Windows] camera/ 모듈 재사용 + 자세 피드백 시각화
```

### 표시되는 수치 및 그래프

camera.py 실행 시 Windows 화면에 다음이 표시됩니다:

#### 1. 실시간 비디오 (OpenCV 창)
- 웹캠 영상 위에 MediaPipe 스켈레톤 오버레이
- 어깨-팔꿈치-손목 관절을 색상별로 표시
- 현재 팔꿈치 각도 텍스트 오버레이

#### 2. 실시간 그래프 (Matplotlib, 2개 서브플롯)

| 그래프 | Y축 | X축 | 색상 | 설명 |
|--------|-----|-----|------|------|
| **Elbow Joint Angle** | 0~180도 | 최근 100프레임 | 파란색 | 팔꿈치 굴곡/신전 각도. 팔을 펴면 180도에 가깝고, 구부리면 0도에 가까워짐 |
| **Predicted Bicep EMG** | 0~100+ (자동 스케일) | 최근 100프레임 | 빨간색 | MIA 모델이 예측한 이두근 근활성도. 값이 높을수록 근육 수축이 강함 |

#### 3. WSL2 콘솔 출력 (receiver.py)
```
Full-Body -> Angle: 45.2° | Bicep: 32.15
```
- 수신된 팔꿈치 각도와 예측된 이두근 EMG 값을 실시간 출력

### 예측되는 8개 EMG 채널 (근육)

| 채널 | 근육 | 설명 |
|------|------|------|
| 0 | Right Quadriceps | 우측 대퇴사두근 |
| 1 | Left Quadriceps | 좌측 대퇴사두근 |
| 2 | Right Hamstring | 우측 햄스트링 |
| 3 | Left Hamstring | 좌측 햄스트링 |
| 4 | Right Gluteus | 우측 둔근 |
| 5 | Left Gluteus | 좌측 둔근 |
| 6 | Left Bicep | 좌측 이두근 |
| 7 | Right Bicep | 우측 이두근 |

> 현재 camera.py에서는 채널 7 (우측 이두근)의 예측값만 실시간 그래프로 표시합니다.

---

## 배치 추론 실행

```bash
# Conda 환경 활성화 (WSL2)
conda activate mia

# Pose -> EMG 추론
cd ~/projects && PYTHONPATH=. CUDA_VISIBLE_DEVICES=0 python \
  musclesinaction/inference_scripts/inference_id_transf_cond_exercises_posetoemg.py \
  --name test_posetoemg \
  --std False --threed True --predemg True --cond True \
  --device cuda --num_workers 0 \
  --resume pretrained-checkpoints/generalization_new_cond_clean_posetoemg/model_100.pth \
  --data_path_train musclesinaction/ablation/datasetsplits/train.txt \
  --data_path_val musclesinaction/ablation/datasetsplits/val.txt
```

## 배치 추론 결과 저장 위치

```
checkpoints/<experiment_name>/results/
├── predicted_emg.npy                  # 모델 예측 EMG
├── groundtruth_emg.npy                # 정답 EMG
├── emg_comparison_all_muscles.png     # 8개 근육 비교 그래프
├── emg_single_sample.png              # 개별 샘플 상세
├── error_distribution.png             # 예측 오차 히스토그램
├── rmse_by_muscle.png                 # 근육별 RMSE 막대 그래프
├── skeleton_3d.npy                    # 3D 포즈 데이터
├── skeleton_2d.npy                    # 2D 포즈 데이터
├── conditions.npy                     # 조건 파라미터
└── results_summary.txt                # RMSE 및 요약 메트릭
```

## 모델 아키텍처

**Transformer Encoder-Decoder** 기반

| 파라미터 | 값 |
|----------|-----|
| 입력 | 30프레임 x 50차원 (25 SMPL 관절 x 2D 좌표) |
| 출력 | 프레임당 20클래스 EMG 예측 |
| Embedding dim | 128 |
| Attention heads | 16 |
| Encoder layers | 8 |
| Decoder layers | 3 |
| Dropout | 0.1 |
| Sequence length | 30 |

## 주요 수정 사항

기존 코드는 오래된 모듈 버전 기준으로 작성되어 최신 환경에서 호환성 문제가 발생했습니다.

| 파일 | 수정 내용 |
|------|-----------|
| `musclesinaction/dataloader/data.py` | `num_workers` int 변환 |
| `musclesinaction/inference_scripts/inference_id_transf_cond_exercises_posetoemg.py` | `torch.load` weights_only 옵션, 결과 저장 코드 추가 |

## 클론 후 준비 가이드

이 저장소를 클론하면 코드만 포함되어 있습니다. 추론 및 카메라 연동을 실행하려면 아래 파일들을 별도로 준비해야 합니다.

### 1. Git 클론

```bash
git clone <repository-url>
cd projects
```

### 2. 별도 준비가 필요한 파일 목록

`.gitignore`에 의해 다음 파일/폴더는 저장소에 포함되지 않습니다:

| 파일/폴더 | 용도 | 크기 | 준비 방법 |
|-----------|------|------|-----------|
| `pretrained-checkpoints/` | 사전학습 모델 가중치 (`.pth`) | ~수백MB | 원본 저장소 또는 Google Drive에서 다운로드 |
| `MIADatasetOfficial/` | 학습/검증 데이터셋 | 53GB+ | `MIADataset.tar` 다운로드 후 압축 해제 |
| `musclesinaction/vibe_data/SMPL_NEUTRAL.pkl` | SMPL 인체 모델 | ~10MB | [SMPL 공식 사이트](https://smpl.is.tue.mpg.de/)에서 다운로드 |
| `musclesinaction/ablation/datasetsplits/*.txt` | 학습/검증 데이터 분할 목록 | ~수KB | 데이터셋과 함께 제공되거나 직접 생성 |

### 3. 폴더 구조 생성 및 파일 배치

```bash
# 필수 디렉토리 생성
mkdir -p pretrained-checkpoints/generalization_new_cond_clean_posetoemg
mkdir -p pretrained-checkpoints/generalization_new_cond_clean_emgtopose_threed
mkdir -p musclesinaction/vibe_data
mkdir -p checkpoints
mkdir -p logs

# 모델 가중치 배치
# model_100.pth 파일을 각 폴더에 넣기
cp <다운로드경로>/posetoemg_model_100.pth \
   pretrained-checkpoints/generalization_new_cond_clean_posetoemg/model_100.pth
cp <다운로드경로>/emgtopose_model_100.pth \
   pretrained-checkpoints/generalization_new_cond_clean_emgtopose_threed/model_100.pth

# SMPL 모델 배치
cp <다운로드경로>/SMPL_NEUTRAL.pkl musclesinaction/vibe_data/

# 데이터셋 압축 해제 (배치 추론 시에만 필요)
tar -xf MIADataset.tar
```

### 4. Python 환경 설정

```bash
# Conda 환경 생성
conda create -n mia python=3.10 -y
conda activate mia

# PyTorch (CUDA 11.8)
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118

# 의존성 설치
pip install -r requirements.txt
```

### 5. 기능별 필요 파일 정리

#### 배치 추론 (Pose -> EMG / EMG -> Pose)

실행 환경: **WSL2 (Ubuntu 22.04)**

필요 파일:
- `pretrained-checkpoints/` 내 `.pth` 모델 가중치
- `MIADatasetOfficial/` 데이터셋 전체
- `musclesinaction/ablation/datasetsplits/train.txt`, `val.txt`
- `musclesinaction/vibe_data/SMPL_NEUTRAL.pkl`

```bash
conda activate mia
cd ~/projects && PYTHONPATH=. CUDA_VISIBLE_DEVICES=0 python \
  musclesinaction/inference_scripts/inference_id_transf_cond_exercises_posetoemg.py \
  --name test_posetoemg \
  --std False --threed True --predemg True --cond True \
  --device cuda --num_workers 0 \
  --resume pretrained-checkpoints/generalization_new_cond_clean_posetoemg/model_100.pth \
  --data_path_train musclesinaction/ablation/datasetsplits/train.txt \
  --data_path_val musclesinaction/ablation/datasetsplits/val.txt
```

#### 실시간 카메라 연동 (근활성도 실시간 시각화)

필요 파일:
- `pretrained-checkpoints/generalization_new_cond_clean_posetoemg/model_100.pth`
- `musclesinaction/vibe_data/SMPL_NEUTRAL.pkl` (emg_server.py에서 참조 시)

> 데이터셋(`MIADatasetOfficial/`)은 실시간 카메라 모드에서는 필요 없습니다.

```bash
# WSL2 터미널
conda activate mia
cd ~/projects && PYTHONPATH=. python 근육활성도측정/emg_server.py

# Windows 터미널 (별도)
conda activate mia
cd projects
python 근육활성도측정/emg_monitor.py
```

## 상세 가이드

자세한 설정 방법은 [SETUP_GUIDE.md](SETUP_GUIDE.md) 참조

## 참고

- 원본 논문: [Muscles in Action](https://arxiv.org/abs/2212.10775) (ICCV 2023)
- 원본 저장소: https://github.com/mia-project/musclesinaction
