# Scores 모듈

종목별 운동 자세를 점수로 환산하는 공통 엔진.

---

## 폴더 구조

```
scores/
├── engine.py            # 공통 점수 계산 엔진 (수정 불필요)
├── score_runner.py      # 실행 진입점
├── profiles/            # 종목별 설정 파일
│   └── dumbbell_curl.json
└── results/             # 실행 결과 (자동 생성)
    └── *_score.json
```

---

## 실행 방법

```bash
# 덤벨 컬 (기본)
python score_runner.py <input_3d.json>

# 종목 지정
python score_runner.py <input_3d.json> --exercise squat
```

**주의:** `mia2` conda 환경에서 실행해야 합니다.

---

## 점수 구조

### 기본 원리

```
최종 점수 = 100 - 총 감점    (최저 30점 보장)
총 감점   = Σ (severity × weight × 70)
```

- **severity**: 오류 심각도 (0.0 = 정상, 1.0 = 최대 오류)
- **weight**: 슬롯 가중치 (합계 = 1.0)
- **70**: 감점 가능 범위 (100 - 최저 30 = 70)

### 슬롯 시스템

모든 종목은 **5개 슬롯**을 공유합니다. 슬롯 번호가 작을수록 위험한 오류입니다.

| 슬롯 | 가중치 | 역할 |
|------|--------|------|
| 1 | 0.35 | 가장 위험한 오류 |
| 2 | 0.25 | 두번째 위험한 오류 |
| 3 | 0.20 | 세번째 |
| 4 | 0.12 | 네번째 |
| 5 | 0.08 | 다섯번째 |

종목마다 각 슬롯에 **어떤 오류를 넣을지**만 달라집니다.

### 예시: 덤벨 컬

| 슬롯 | 오류 | 감점 예시 (severity=1.0일 때) |
|------|------|------|
| 1 (0.35) | 상체 반동 (spine_tilt) | -24.5점 |
| 2 (0.25) | 팔꿈치 흔들림 (elbow_drift) | -17.5점 |
| 3 (0.20) | 어깨 으쓱 (shoulder_hike) | -14.0점 |
| 4 (0.12) | 손목 꺾임 (wrist_angle) | -8.4점 |
| 5 (0.08) | 가동범위 부족 (rom) | -5.6점 |

### Severity 계산 방식

```
direction: "above" (값이 임계값을 초과하면 오류)
  severity = (value - threshold) / threshold
  예: elbow_drift = 15, threshold = 10
      severity = (15 - 10) / 10 = 0.5

direction: "below" (값이 임계값 미만이면 오류)
  severity = (threshold - value) / threshold
  예: wrist_angle = 140, threshold = 155
      severity = (155 - 140) / 155 = 0.097

severity는 0.0 ~ 1.0 으로 클램핑됩니다.
```

### 세트 점수

```
세트 점수 = 전체 rep 점수의 평균
```

---

## 새 종목 추가 방법

### 1단계: 프로파일 JSON 생성

`profiles/` 폴더에 `{종목명}.json`을 만듭니다.

```json
{
    "exercise": "squat",
    "display_name": "스쿼트",
    "side": "Both",

    "slots": [
        {
            "slot": 1,
            "weight": 0.35,
            "error_key": "spine_tilt",
            "label": "허리 굽힘",
            "description": "허리가 과도하게 굽어져 부상 위험이 있습니다.",
            "threshold": 0.25,
            "direction": "above",
            "max_severity": 1.0,
            "phase_filter": ["CURL"]
        },
        ...5개 슬롯 모두 채우기...
    ]
}
```

### 2단계: 각 슬롯 설정값

| 필드 | 타입 | 설명 |
|------|------|------|
| `slot` | int | 1~5 (우선순위) |
| `weight` | float | 가중치 (5개 합 = 1.0) |
| `error_key` | string | feature 이름 (아래 목록 참고) |
| `label` | string | 한국어 오류 이름 |
| `description` | string | 사용자에게 보여줄 피드백 문장 |
| `threshold` | float/null | 임계값 (rom은 null) |
| `direction` | string/null | `"above"` 또는 `"below"` (rom은 null) |
| `max_severity` | float | 최대 severity (기본 1.0) |
| `phase_filter` | list/null | 특정 phase에서만 체크. null이면 전체 |

### 3단계: 사용 가능한 error_key 목록

현재 `label_curl_3d.py`에서 추출하는 feature:

| error_key | 설명 | 단위 |
|-----------|------|------|
| `elbow_angle` | 팔꿈치 각도 | 도(°) |
| `elbow_drift` | 팔꿈치 위치 이동량 | 3D 거리 |
| `shoulder_hike` | 어깨 y축 상승량 | 3D 거리 |
| `upper_arm_swing_angle` | 상완 들림 각도 | 도(°) |
| `wrist_angle` | 손목 각도 | 도(°) |
| `spine_tilt` | 척추 기울기 | 비율 (0~1) |
| `torso_sway` | 몸통 흔들림 | 3D 거리 |
| `rom` | 가동범위 (특수 처리) | - |

> **종목별 새 feature가 필요하면** `Feedback/label_curl_3d.py`의 `compute_features()`에 추가하고, 여기 목록에도 추가하세요.

### 4단계: 실행

```bash
python score_runner.py input.json --exercise squat
```

프로파일 파일명과 `--exercise` 인자가 일치해야 합니다.

---

## 출력 형식

### 콘솔 출력

```
=======================================================
  덤벨 컬 점수 리포트
=======================================================

[Rep 1] 100.0점
  완벽한 자세!

[Rep 2] 98.1점
  [슬롯4] 손목 꺾임: 심각도 10%, 감점 0.9점 - 손목이 중립을 벗어나 꺾여 있습니다.

-------------------------------------------------------
세트 점수: 99.2점 (6회 평균)
최고 Rep 1: 100.0점 / 최저 Rep 6: 97.2점
가장 주의할 점: 가동범위 부족 (총 감점 3.8)
```

### JSON 출력 (`results/*_score.json`)

```json
{
  "exercise": "dumbbell_curl",
  "set_result": {
    "set_score": 99.2,
    "rep_count": 6,
    "rep_scores": [100.0, 98.1, 100.0, 100.0, 100.0, 97.2],
    "worst_rep": 6,
    "best_rep": 1,
    "set_feedback": ["세트 점수: 99.2점 (6회 평균)", ...]
  },
  "rep_results": [
    {
      "rep_id": 1,
      "score": 100.0,
      "total_penalty": 0.0,
      "slot_details": [
        {"slot": 1, "label": "상체 반동", "severity": 0.0, "weight": 0.35, "penalty": 0.0},
        ...
      ],
      "feedback": []
    },
    ...
  ]
}
```

---

## 가중치 커스텀

기본 가중치(0.35/0.25/0.20/0.12/0.08)를 종목별로 바꿀 수 있습니다.
프로파일 JSON의 `weight` 값만 수정하면 됩니다.

**규칙:** 5개 weight의 합이 반드시 1.0이어야 합니다.

```json
// 예: 슬롯1을 더 무겁게
{"slot": 1, "weight": 0.40, ...},
{"slot": 2, "weight": 0.25, ...},
{"slot": 3, "weight": 0.18, ...},
{"slot": 4, "weight": 0.10, ...},
{"slot": 5, "weight": 0.07, ...}
// 합계: 1.00
```

---

## 의존성

- Python 3.10+ (mia2 conda 환경)
- `Feedback/label_curl_3d.py` (feature 추출)
- `Feedback/models/` (이상 탐지 모델, inference 사용 시)
