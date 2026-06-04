# Fit-Boss 실시간 운동 추론 모듈

## 📋 개요

실시간 카메라 영상에서 **자세 정확도**와 **근활성도**를 동시에 추론하여 게임에 반영하는 통합 모듈입니다.

## 🗂 폴더 구조

```
S14P11E102/
├── ai_models/
│   ├── realtime/                    ← 🆕 통합 실시간 모듈
│   │   ├── __init__.py
│   │   ├── config.py               # 시연용 설정 (데미지, 세트 등)
│   │   ├── accuracy_scorer.py      # 자세 정확도 수치화
│   │   ├── realtime_exercise_runner.py  # 메인 실행 스크립트
│   │   └── README.md               # 이 파일
│   │
│   ├── camera/                      # 카메라 & MediaPipe 유틸
│   │   └── pose_extractor.py
│   │
│   ├── Feedback_Squat/              # 스쿼트 피드백 모델
│   │   ├── realtime_squat_feedback.py
│   │   ├── label_squat_3d.py
│   │   └── mediapipe_to_vibe.py
│   │
│   ├── Feedback_Dumbbell/           # 덤벨컬 피드백 모델
│   │   └── inference_curl_3d.py
│   │
│   ├── Feedback_SideLunge/          # 사이드런지 피드백 모델
│   │   └── inference_side_lunge_3d.py
│   │
│   └── projects/                    # 근활성도 경량화 모델
│       ├── 스쿼트모델_경량화_ai모델/
│       │   └── best_lower_motion.pth
│       ├── 덤벨컬모델_경량화_ai모델/
│       │   └── best_bicep_3d.pth
│       └── 사이드런지모델_경량화_ai모델/
│           └── best_sidelunge_motion.pth
│
├── backend/
│   ├── routers/
│   │   └── realtime_router.py       # 🔄 수정됨 (frontend-data, set-complete)
│   ├── services/
│   │   └── realtime_service.py      # 🔄 수정됨 (accumulate_frontend_data)
│   └── utils/
│       └── connection_manager.py    # 🔄 수정됨 (broadcast_to_user)
│
└── frontend/
    └── src/views/modes/
        └── GeneralModeView.vue      # 게임 화면 (막대그래프 표시)
```

## 🚀 사용법

### 기본 실행

```bash
cd S14P11E102/ai_models/realtime

# 스쿼트 (기본)
python realtime_exercise_runner.py --exercise squat --user_id 1

# 덤벨컬
python realtime_exercise_runner.py --exercise dumbbell_curl --user_id 1

# 사이드런지
python realtime_exercise_runner.py --exercise side_lunge --user_id 1
```

### 시연용 데미지 조정

```bash
# 기본 데미지 50으로 설정 (보스 빠르게 잡기)
python realtime_exercise_runner.py -e squat -u 1 --base_damage 50

# 기본 데미지 30으로 설정 (천천히 잡기)
python realtime_exercise_runner.py -e squat -u 1 --base_damage 30
```

## ⚙️ 설정 파라미터

`config.py`에서 수정 가능:

| 파라미터 | 기본값 | 설명 |
|---------|-------|------|
| `BASE_DAMAGE` | 40 | 기본 데미지 (보스 HP 100 기준) |
| `REPS_PER_SET` | 3 | 1세트당 횟수 |
| `BACKEND_URL` | localhost:8000 | 백엔드 서버 주소 |
| `REDIS_HOST` | localhost | Redis 서버 주소 |

## 📡 통신 구조

```
┌─────────────────────────────────────────────────────────────┐
│  [AI 추론 스크립트]                                          │
│  realtime_exercise_runner.py                                │
└────────┬──────────────────────────────┬─────────────────────┘
         │                              │
         │ 매 프레임                     │ 3회 완료 시
         │ (EMG, Accuracy)              │ (Total Damage)
         ▼                              ▼
┌─────────────────────┐    ┌─────────────────────────────────┐
│ [프론트엔드]         │    │ [Unity]                         │
│ /api/v1/realtime/   │    │ Redis Subscribe                 │
│ frontend-data       │    │ exercise:session:{user_id}      │
│                     │    │                                 │
│ → 막대그래프 표시    │    │ → 보스 HP 감소                  │
└─────────────────────┘    └─────────────────────────────────┘
         │
         │ 게임 종료 시
         │ (평균 EMG, 평균 Accuracy)
         ▼
┌─────────────────────────────────────────────────────────────┐
│ [백엔드 DB]                                                  │
│ /api/v1/realtime/session/end                                │
│                                                             │
│ → health_logs 테이블에 저장                                  │
└─────────────────────────────────────────────────────────────┘
```

## 🎯 데미지 계산 공식

```python
# 각 Rep의 데미지
rep_damage = int(BASE_DAMAGE * (max_emg / 100) * (max_accuracy / 100))

# 세트 총 데미지 (3회 합산)
total_damage = sum(rep_damage for rep in reps)

# 예시: BASE_DAMAGE=40, 3회 수행
# Rep 1: 40 * 0.85 * 0.90 = 30
# Rep 2: 40 * 0.80 * 0.95 = 30
# Rep 3: 40 * 0.90 * 0.85 = 30
# Total: 90 데미지 → Unity로 전송
```

## 📊 자세 정확도 수치화

### 스쿼트 오류 및 감점

| 오류 항목 | 감점 | 피드백 메시지 |
|----------|------|--------------|
| `torso_upright` | -20 | 상체를 너무 앞으로 숙이지 마세요 |
| `back_not_rounded` | -15 | 허리가 꺾이지 않도록 가슴을 펴세요 |
| `knee_tracking` | -15 | 무릎이 안으로 모이지 않도록 하세요 |
| `feet_grounded` | -15 | 발이 지면에서 떨어지지 않도록 하세요 |
| `back_not_hyperextended` | -10 | 허리를 과도하게 꺾지 마세요 |
| `hip_not_too_back` | -10 | 엉덩이를 너무 뒤로 빼지 마세요 |

### 덤벨컬 오류 및 감점

| 오류 항목 | 감점 | 피드백 메시지 |
|----------|------|--------------|
| `spine_neutral` | -35 | 상체가 뒤로 젖혀지며 반동을 사용합니다 |
| `elbow_fixed` | -25 | 팔꿈치가 고정되지 않고 움직입니다 |
| `no_shrug` | -20 | 어깨가 올라갑니다 |
| `wrist_neutral` | -12 | 손목이 꺾여 있습니다 |
| `rom_ok` | -8 | 팔을 끝까지 접거나 펴지 않습니다 |

## 🔧 트러블슈팅

### Redis 연결 실패
```bash
# Redis 서버 실행 확인
redis-cli ping

# Windows에서 Redis 설치
# WSL2 사용 또는 Docker 권장
```

### 카메라 인식 안됨
```bash
# 다른 카메라 인덱스 시도
python realtime_exercise_runner.py -e squat -c 1
```

### 백엔드 연결 실패
```bash
# 백엔드 서버 실행 확인
curl http://localhost:8000/health

# 다른 포트 사용 시 config.py 수정
```

## 📝 API 엔드포인트

### 프론트엔드용 (매 프레임)
```
POST /api/v1/realtime/frontend-data
{
    "user_id": 1,
    "session_id": "log_123",
    "sports_id": 1,
    "left_emg": 75,
    "right_emg": 80,
    "accuracy": 85,
    "rep_count": 2,
    "set_count": 1
}
```

### Unity용 (세트 완료)
```
POST /api/v1/realtime/set-complete
{
    "user_id": 1,
    "session_id": "log_123",
    "set_count": 1,
    "total_damage": 90
}
```

### 세션 종료
```
POST /api/v1/realtime/session/end
{
    "user_id": 1,
    "session_id": "log_123"
}
```
