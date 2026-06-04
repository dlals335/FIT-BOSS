# MusclesInAction 프로젝트 환경 설정 가이드

## 📋 테스트 환경
- **OS**: Windows 11 + WSL2 (Ubuntu 22.04)
- **GPU**: NVIDIA RTX 4060/4070 (CUDA 11.8)
- **Python**: 3.10 (필수)

---

## 🚀 전체 설정 순서

### 1. Conda 환경 생성

```bash
conda create -n mia python=3.10 -y
conda activate mia
```

### 2. PyTorch CUDA 11.8 설치 (먼저!)

```bash
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu118
```

### 3. 나머지 패키지 설치

```bash
cd ~/projects
pip install -r requirements.txt
```

### 4. SMPL 모델 다운로드

```bash
cd ~/projects/musclesinaction
mkdir -p vibe_data
cd vibe_data
gdown --id 1untXhYOLQtpNEy4GTY_0fL_H-k6cTf_r -O vibe_data.zip
unzip vibe_data.zip
mv vibe_data/* .
rm -rf vibe_data vibe_data.zip
cd ~/projects
```

### 5. 데이터셋 확인

데이터셋 폴더 `MIADatasetOfficial/`이 `~/projects/` 아래에 있어야 합니다.

```bash
ls ~/projects/MIADatasetOfficial/
# 출력: train  val
```

---

## 🔧 코드 수정 사항

### 수정된 파일 목록

| 파일 | 수정 내용 |
|------|-----------|
| `musclesinaction/dataloader/data.py` | `num_workers`를 `int()`로 변환 |
| `musclesinaction/inference_scripts/inference_id_transf_cond_exercises_posetoemg.py` | `torch.load`에 `weights_only=False` 추가, 결과 저장 코드 추가 |

### 1. data.py 수정

**파일**: `musclesinaction/dataloader/data.py`

```python
# 변경 전
num_workers=args.num_workers

# 변경 후
num_workers=int(args.num_workers)
```

### 2. inference_id_transf_cond_exercises_posetoemg.py 수정

**파일**: `musclesinaction/inference_scripts/inference_id_transf_cond_exercises_posetoemg.py`

#### 2-1. torch.load 수정 (127번째 줄 근처)

```python
# 변경 전
checkpoint = torch.load(args.resume, map_location='cpu')

# 변경 후
checkpoint = torch.load(args.resume, map_location='cpu', weights_only=False)
```

#### 2-2. matplotlib import 추가 (파일 상단)

```python
import matplotlib.pyplot as plt
```

#### 2-3. 결과 저장 코드 추가 (main 함수 내)

상세 코드는 현재 `inference_id_transf_cond_exercises_posetoemg.py` 파일 참조

---

## ▶️ 추론 실행 명령어

### Pose → EMG 추론

```bash
cd ~/projects && PYTHONPATH=. CUDA_VISIBLE_DEVICES=0 python musclesinaction/inference_scripts/inference_id_transf_cond_exercises_posetoemg.py \
  --name test_posetoemg \
  --std False \
  --threed True \
  --predemg True \
  --cond True \
  --device cuda \
  --num_workers 0 \
  --resume pretrained-checkpoints/generalization_new_cond_clean_posetoemg/model_100.pth \
  --data_path_train musclesinaction/ablation/datasetsplits/train.txt \
  --data_path_val musclesinaction/ablation/datasetsplits/val.txt
```

### EMG → Pose 추론

```bash
cd ~/projects && PYTHONPATH=. CUDA_VISIBLE_DEVICES=0 python musclesinaction/inference_scripts/inference_id_transf_cond_exercises_emgtopose.py \
  --name test_emgtopose \
  --std False \
  --threed True \
  --predemg False \
  --cond True \
  --device cuda \
  --num_workers 0 \
  --resume pretrained-checkpoints/generalization_new_cond_clean_emgtopose_threed/model_100.pth \
  --data_path_train musclesinaction/ablation/datasetsplits/train.txt \
  --data_path_val musclesinaction/ablation/datasetsplits/val.txt
```

---

## 📁 결과 저장 위치

```
~/projects/checkpoints/<name>/results/
```

### 저장되는 파일

| 파일명 | 설명 |
|--------|------|
| `predicted_emg.npy` | 모델 예측 EMG 신호 |
| `groundtruth_emg.npy` | 실제 EMG 신호 (Ground Truth) |
| `skeleton_3d.npy` | 입력 3D 스켈레톤 |
| `skeleton_2d.npy` | 입력 2D 스켈레톤 |
| `conditions.npy` | 운동 조건값 |
| `results_summary.txt` | 결과 요약 (RMSE 등) |
| `emg_comparison_all_muscles.png` | 8개 근육 EMG 비교 그래프 |
| `emg_single_sample.png` | 단일 샘플 상세 비교 |
| `error_distribution.png` | 오차 분포 히스토그램 |
| `rmse_by_muscle.png` | 근육별 RMSE 막대 그래프 |

### Windows에서 결과 확인

탐색기 주소창에 입력:
```
\\wsl$\Ubuntu\home\<사용자명>\projects\checkpoints\<name>\results\
```

---

## 📊 8개 EMG 채널 (근육)

| 인덱스 | 근육명 |
|--------|--------|
| 0 | Right Quadriceps (우측 대퇴사두근) |
| 1 | Left Quadriceps (좌측 대퇴사두근) |
| 2 | Right Hamstring (우측 햄스트링) |
| 3 | Left Hamstring (좌측 햄스트링) |
| 4 | Right Gluteus (우측 둔근) |
| 5 | Left Gluteus (좌측 둔근) |
| 6 | Left Bicep (좌측 이두근) |
| 7 | Right Bicep (우측 이두근) |

---

## ⚠️ 트러블슈팅

### 1. `ModuleNotFoundError: No module named 'musclesinaction'`
```bash
# PYTHONPATH 설정 필요
PYTHONPATH=. python ...

# 또는 영구 설정
echo 'export PYTHONPATH=~/projects:$PYTHONPATH' >> ~/.bashrc
source ~/.bashrc
```

### 2. `numpy.int` 관련 오류
```bash
# numpy 버전이 1.24 이상이면 발생
pip install "numpy<1.24"
```

### 3. `torch.load` weights_only 오류
```python
# PyTorch 2.x에서 발생
# torch.load에 weights_only=False 추가 필요
checkpoint = torch.load(path, map_location='cpu', weights_only=False)
```

### 4. `SMPL_NEUTRAL.pkl does not exist`
```bash
# vibe_data 폴더에 SMPL 모델 다운로드 필요
cd ~/projects/musclesinaction/vibe_data
gdown --id 1untXhYOLQtpNEy4GTY_0fL_H-k6cTf_r -O vibe_data.zip
unzip vibe_data.zip
mv vibe_data/* .
```

### 5. `num_workers` TypeError
```python
# data.py에서 int() 변환 필요
num_workers=int(args.num_workers)
```

---

## 📂 프로젝트 구조

```
~/projects/
├── musclesinaction/
│   ├── configs/
│   │   ├── inference.yaml
│   │   └── train.yaml
│   ├── dataloader/
│   │   └── data.py (수정됨)
│   ├── inference_scripts/
│   │   ├── inference_id_transf_cond_exercises_emgtopose.py
│   │   └── inference_id_transf_cond_exercises_posetoemg.py (수정됨)
│   ├── models/
│   ├── vis/
│   ├── vibe_data/          ← SMPL 모델 위치
│   │   └── SMPL_NEUTRAL.pkl
│   └── ablation/
│       └── datasetsplits/
│           ├── train.txt
│           └── val.txt
├── pretrained-checkpoints/
│   ├── generalization_new_cond_clean_emgtopose_threed/
│   │   └── model_100.pth
│   └── generalization_new_cond_clean_posetoemg/
│       └── model_100.pth
├── MIADatasetOfficial/     ← 데이터셋
│   ├── train/
│   └── val/
├── checkpoints/            ← 결과 저장 위치
└── requirements.txt
```

---

## ✅ 빠른 시작 (복사-붙여넣기)

```bash
# 1. 환경 생성 및 활성화
conda create -n mia python=3.10 -y && conda activate mia

# 2. PyTorch 설치
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu118

# 3. 패키지 설치
cd ~/projects && pip install -r requirements.txt

# 4. SMPL 모델 다운로드
cd ~/projects/musclesinaction && mkdir -p vibe_data && cd vibe_data && gdown --id 1untXhYOLQtpNEy4GTY_0fL_H-k6cTf_r -O vibe_data.zip && unzip vibe_data.zip && mv vibe_data/* . && rm -rf vibe_data vibe_data.zip

# 5. 추론 실행
cd ~/projects && PYTHONPATH=. CUDA_VISIBLE_DEVICES=0 python musclesinaction/inference_scripts/inference_id_transf_cond_exercises_posetoemg.py --name test_posetoemg --std False --threed True --predemg True --cond True --device cuda --num_workers 0 --resume pretrained-checkpoints/generalization_new_cond_clean_posetoemg/model_100.pth --data_path_train musclesinaction/ablation/datasetsplits/train.txt --data_path_val musclesinaction/ablation/datasetsplits/val.txt
```

---

## 📝 참고사항

- **Python 3.10 필수** (3.8은 최신 패키지 호환 문제, 3.11+ 는 chumpy 호환 문제)
- **numpy < 1.24 필수** (chumpy가 `numpy.int` 사용)
- **PYTHONPATH 설정 필수** (musclesinaction 모듈 인식)
- 추론 시 `--num_workers 0` 권장 (WSL 환경에서 안정성)