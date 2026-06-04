# FIT-BOSS 전체 시스템 아키텍처

## 1. 시스템 전체 구조도

```
┌──────────────┐                ┌──────────────┐                ┌──────────────┐
│   Frontend   │◄──WebSocket───►│   Backend    │───Subprocess──►│  AI Service  │
│   (Vue 3)    │    REST API    │  (FastAPI)   │                │  (PyTorch)   │
│   :5173      │───────────────►│   :8000      │◄──HTTP POST────│              │
└──────┬───────┘                └──────┬───────┘                └──────┬───────┘
       │                               │                               │
       │ Deep Link                     │ SQLAlchemy                    │ MediaPipe
       │ fitboss://                    │                               │ + PyTorch
       ▼                               ▼                               │
┌──────────────┐                ┌──────────────┐                       │
│  Unity Game  │                │    MySQL     │                       │
│  (C# .exe)   │                │   Database   │                       │
│  Standalone  │                └──────────────┘                       │
└──────┬───────┘                                                       │
       │                        ┌──────────────┐                       │
       │ Redis PUB/SUB          │    Redis     │◄────SET/RPUSH────────┘
       └───────────────────────►│    :6379     │
                                └──────┬───────┘
                                       │
                                ┌──────┴───────┐
                                │  Gemini LLM  │
                                │  (2.5 Pro)   │
                                └──────────────┘

┌──────────────┐    Serial      ┌──────────────┐
│    ESP32     │───────────────►│   Backend    │  (Calibration)
│  + MyoWare   │   WebSocket    │  /ws/sensor  │
│  (EMG)       │                └──────────────┘
└──────────────┘
```

---

## 2. 기술 스택 상세

### 2-1. Frontend (Vue 3)

| 항목 | 기술 |
|------|------|
| **프레임워크** | Vue 3 (v3.5.24) + Composition API (`<script setup>`) |
| **빌드 도구** | Vite 7.2.4 |
| **언어** | JavaScript (TypeScript 미사용) |
| **라우팅** | Vue Router 4.6.4 (history mode) |
| **HTTP 클라이언트** | Axios 1.13.2 |
| **UI** | Bootstrap 5.3.8 + Custom CSS (Glassmorphism) |
| **차트** | Chart.js 4.5.1 + vue-chartjs 5.3.3 |
| **알림** | SweetAlert2 11.26 |
| **상태 관리** | 없음 (localStorage + 컴포넌트 ref) |
| **인증** | Google OAuth2 → JWT (localStorage 저장) |

### 2-2. Backend (FastAPI)

| 항목 | 기술 |
|------|------|
| **프레임워크** | FastAPI 0.128.0 |
| **서버** | Uvicorn 0.40.0 (ASGI) |
| **ORM** | SQLAlchemy 2.0.45 |
| **DB 드라이버** | PyMySQL |
| **마이그레이션** | Alembic 1.18.1 |
| **인증** | python-jose (JWT HS256) |
| **스케줄러** | APScheduler 3.11.2 (주간 랭킹 리셋) |
| **검증** | Pydantic 2.11 + pydantic-settings |
| **비동기 Redis** | redis.asyncio 7.1.0 |
| **LLM 클라이언트** | httpx (비동기 HTTP) |

### 2-3. AI Service (PyTorch)

| 항목 | 기술 |
|------|------|
| **딥러닝** | PyTorch (CUDA GPU 가속) |
| **포즈 추정** | MediaPipe Pose |
| **EMG 모델** | Transformer Encoder + MuscleSynergy / SelfAttention |
| **에러 모델** | Bidirectional LSTM + Attention |
| **개인화** | PEFT (Parameter-Efficient Fine-Tuning) 어댑터 |
| **실시간 처리** | OpenCV (카메라 캡처) |
| **통신** | Redis (redis-py), requests (HTTP) |

### 2-4. Unity Game (C# Standalone)

| 항목 | 기술 |
|------|------|
| **엔진** | Unity (Standalone Windows .exe) |
| **언어** | C# |
| **Redis 클라이언트** | StackExchange.Redis |
| **HTTP** | UnityWebRequest |
| **런칭** | Custom URI Scheme (`fitboss://`) |
| **배포** | `FitBoss_SetUp_2.0.exe` (다운로드) |

### 2-5. Database (MySQL)

| 항목 | 기술 |
|------|------|
| **RDBMS** | MySQL |
| **캐시/Pub-Sub** | Redis 7+ |
| **LLM** | Google Gemini 2.5 Pro (GMS SSAFY 프록시) |

---

## 3. 데이터 통신 상세

### 3-1. 실시간 운동 데이터 흐름 (핵심)

```
[User Webcam]
     |
     | WebSocket /ws/exercise/{user_id}
     | { type: "FRAME", image: base64 }
     v
[Frontend] ----------------------------------> [Backend]
                                                  |
                                          subprocess.Popen()
                                                  |
                                                  v
                                             [AI Service]
                                                  |
                                          +-------+-------+
                                          |       |       |
                                          v       v       v
                                      MediaPipe  EMG    Error
                                       Pose    Predict  Classify
                                          |       |       |
                                          +-------+-------+
                                                  |
                              +-------------------+-------------------+
                              |                   |                   |
                              v                   v                   v
                     Redis SET/RPUSH        Redis PUB/SUB       HTTP POST
                     (Frame+Metrics)       (Set Done Damage)   (Session End)
                              |                   |                   |
                              v                   v                   v
                     [Backend Poll]         [Unity Recv]        [Backend]
                              |                   |                   |
                              v                   v                   v
                     WS Broadcast           Boss DMG Process     DB Save
                              |                   |              health_logs
                              v                   v              game_logs
                     [Frontend UI]          [Boss Battle UI]
```

### 3-2. Redis 키/채널 구조

| Redis 키/채널 | 타입 | 발신 | 수신 | 데이터 | TTL |
|--------------|------|------|------|--------|-----|
| `exercise:frame:{user_id}` | SET (String) | AI | Backend→FE | 최신 카메라 프레임 (base64 JPEG) | 60초 |
| `exercise:data:{user_id}:{session_id}` | LIST (RPUSH) | AI | Backend→FE | 프레임별 메트릭 JSON | 1시간 |
| `exercise:session:{user_id}` | PUB/SUB | AI | **Unity** | SET_COMPLETE / REP_COMPLETE | N/A |
| `exercise:active_session:{user_id}` | SET (String) | Backend | Backend | 세션 메타데이터 | 2시간 |
| `adapter:reload` | PUB/SUB | Backend | AI | 어댑터 리로드 신호 | N/A |

### 3-3. AI → Frontend 전송 데이터 (프레임당, ~15 FPS)

```json
{
  "user_id": 1,
  "session_id": "session_123",
  "sports_id": 1,
  "left_emg": 45,
  "right_emg": 52,
  "avg_emg": 48,
  "accuracy": 85,
  "rep_count": 2,
  "set_count": 1,
  "phase": "BOTTOM",
  "timestamp": "2026-02-12T10:00:00.123456",
  "errors": {
    "knee_valgus": 0.72,
    "depth_shallow": 0.31,
    "weight_shift": 0.15
  },
  "error_detected": true
}
```

### 3-4. AI → Unity 전송 데이터 (세트 완료 시)

```json
{
  "type": "SET_COMPLETE",
  "user_id": 1,
  "session_id": "session_123",
  "set_count": 1,
  "total_damage": 35,
  "timestamp": "2026-02-12T10:00:00"
}
```

**데미지 계산:**

```
rep_damage = BASE_DAMAGE(40) × (max_emg/100) × (max_accuracy/100)
set_total_damage = rep1 + rep2 + rep3
```

### 3-5. Unity → Backend 전송 데이터

**게임 시작** (`POST /api/v1/game/start`):

```json
{ "user_id": 3, "boss_id": 1, "sports_id": 1 }
```

**게임 종료** (`POST /api/v1/game/end`):

```json
{
  "log_id": 42,
  "user_id": 3,
  "boss_id": 1,
  "sports_id": 1,
  "is_clear": true,
  "play_time": 120,
  "game_stats": { "score": 3500, "total_damage": 105 },
  "exercise_stats": { "count": 9, "burned_calories": 4.5 }
}
```

### 3-6. Frontend → Backend REST API

| 엔드포인트 | Method | 용도 |
|-----------|--------|------|
| `/api/v1/auth/google` | POST | Google OAuth 로그인 |
| `/api/v1/users/me/profile` | GET/POST | 프로필 조회/수정 |
| `/api/v1/game/start` | POST | 게임 세션 시작 |
| `/api/v1/game/end` | POST | 게임 세션 종료 |
| `/api/v1/game/weekly` | GET | 주간 랭킹 |
| `/api/v1/realtime/session/start` | POST | 운동 세션 시작 |
| `/api/v1/realtime/session/end` | POST | 운동 세션 종료 |
| `/api/v1/realtime/ai/start` | POST | AI 추론 프로세스 시작 |
| `/api/v1/realtime/ai/stop` | POST | AI 추론 프로세스 중지 |
| `/api/v1/llm/recommend` | POST | Gemini AI 운동 추천 |
| `/api/v1/llm/stats/{user_id}` | GET | 운동 통계 (차트용) |
| `/api/v1/adapter/calibration` | POST | 개인화 캘리브레이션 |
| `/api/v1/adapter/train` | POST | 어댑터 학습 트리거 |

### 3-7. Backend → LLM (Gemini 2.5 Pro)

```
Backend ──── httpx (비동기) ───► GMS SSAFY 프록시
                                 https://gms.ssafy.io/gmsapi/...
                                        │
                                        ▼
                                 Google Gemini 2.5 Pro
```

**LLM 분석 입력:**

- 사용자 신체 정보 (키, 몸무게, 체지방, 골격근)
- 최근 7~14일 운동 기록 (세트, 횟수, 정확도, 칼로리)
- 근육 활성도 데이터 (EMG 기록)
- 사용자 운동 목표

**LLM 출력:**

- 강점/약점 분석
- 근육별 활성도 트렌드
- 개인화된 운동 루틴 추천
- 다음 운동 제안

---

## 4. 데이터베이스 스키마 (6 테이블)

```
┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│    users     │     │    sports    │     │    bosses    │
├──────────────┤     ├──────────────┤     ├──────────────┤
│ user_id  PK  │◄──┐ │ sports_id PK │◄──┐ │ boss_id  PK  │
│ email        │   │ │ name         │   │ │ name         │
│ exercise_goal│   │ │ sports_part  │   │ │ max_hp (100) │
└──────┬───────┘   │ └──────────────┘   │ └──────┬───────┘
       │           │                    │        │
       │ 1:N       │ 1:N                │        │ 1:N
       ▼           │                    │        ▼
┌──────────────┐   │  ┌─────────────────┴┐  ┌──────────────┐
│  body_logs   │   │  │  health_logs    │  │  game_logs   │
├──────────────┤   │  ├─────────────────┤  ├──────────────┤
│ body_log_id  │   │  │ health_log_id PK│  │ log_id    PK │
│ user_id   FK─┘   │  │ user_id      FK─┘  │ user_id   FK─┘
│ skeletal_mus │   └──┤ sports_id    FK─┘  │ boss_id   FK─┘
│ body_fat     │      │ muscle_activity │◄─┘ is_clear     │
└──────────────┘      └─────────────────┘  └──────────────┘
```

---

## 5. 이벤트 시퀀스 (전체 플로우)

### 5-1. 게임 모드 플로우

```
① 사용자 로그인 (Google OAuth → JWT 발급)
        │
② 로비에서 "게임 모드" 선택
        │
③ 운동 선택 (스쿼트/덤벨컬/사이드런지)
        │
④ Frontend: Deep Link 실행 → fitboss://start?token=X&userId=Y
        │
⑤ Unity 실행 → /api/v1/game/start → log_id + 보스 정보 수신
        │
⑥ Frontend: /api/v1/realtime/ai/start → AI 프로세스 시작
        │
⑦ Frontend: WebSocket /ws/exercise/{userId} 연결
        │
   ┌────┴───────────────────────────────────────────────┐
   │              Realtime Exercise Loop                │
   │                                                    │
   │  AI: Camera -> MediaPipe -> EMG + Error Inference  │
   │       │                                            │
   │       ├-> Redis SET/RPUSH -> Backend -> WS -> FE   │
   │       │   (per-frame EMG, accuracy, phase)         │
   │       │                                            │
   │       └-> Redis PUB/SUB -> Unity                   │
   │           (3rep = 1set complete -> damage)          │
   │                  │                                  │
   │           Boss HP decrease -> attack animation      │
   └────────────────────────────────────────────────────┘
        │
⑧ 보스 HP = 0 또는 사용자 종료
        │
⑨ Unity: /api/v1/game/end → 스코어/데미지/클리어 저장
        │
⑩ AI: /api/v1/realtime/session/end → 평균 메트릭 저장
        │
⑪ 결과 화면 → LLM이 운동 분석 + 다음 루틴 추천
```

### 5-2. 개인 운동 모드 플로우

```
① 운동 선택 → /general-mode?type=squat
        │
② POST /api/v1/realtime/ai/start (AI 서브프로세스 시작)
        │
③ WebSocket /ws/exercise/{userId} 연결
        │
   ┌────┴──────────────────────────────────┐
   │  Realtime Exercise (without Unity)    │
   │                                        │
   │  AI -> Redis -> Backend -> WS -> FE    │
   │  (EMG bar, accuracy, phase, coaching)  │
   └────────────────────────────────────────┘
        │
④ POST /api/v1/realtime/ai/stop
        │
⑤ 결과 저장 → health_logs
```

---

## 6. Frontend 화면별 데이터 표시

| 화면 | 경로 | 표시 데이터 | 데이터 소스 |
|------|------|-----------|-----------|
| 로그인 | `/` | Google OAuth | Google API |
| 로비 | `/lobby` | 게임 시작 버튼, 유니티 다운로드 | - |
| 운동 선택 | `/exercise-select` | 스쿼트/덤벨컬/사이드런지 | - |
| **운동 모드** | `/general-mode` | EMG(L/R) 바차트, 정확도 바차트, 평균 EMG 라인차트, 정확도 라인차트, Rep/Set 카운터, 페이즈(READY/DOWN/BOTTOM/UP), AI 코칭 텍스트, 에러 경고, 타이머, AI 카메라 프레임 | **WebSocket** (실시간) |
| EMG 캘리브레이션 | `/muscle-sync` | 실시간 EMG 파형 그래프 | WebSocket `/ws/sensor` |
| 마이페이지 | `/mypage` | 프로필, 운동 기록 차트 | REST API |
| 랭킹 | `/rank` | 주간 TOP 100 + 내 순위 | REST API |
| AI 추천 | 모달 | 운동 루틴 추천 | REST API (Gemini LLM) |

---

## 7. 운동별 AI 모델 구성

| 운동 | EMG 모델 | 에러 모델 | 출력 EMG | 출력 에러 |
|------|---------|---------|---------|---------|
| **스쿼트** | Transformer + MuscleSynergy (49dim, 30f) | BiLSTM + Attention (10dim, 16f) | 햄스트링 L+R 평균 | knee_valgus, depth_shallow, weight_shift |
| **덤벨컬** | Transformer + SelfAttention (45dim, 30f) | BiLSTM + Attention (12dim, 16f) | 이두근 L/R 독립 | elbow_forward, body_swing |
| **사이드런지** | Transformer + MuscleSynergy (49dim, 30f) | (스쿼트와 동일 구조) | 하체 6근육 | - |

---

## 8. 인프라 배포 구조

```
+-----------------------------------------------------------+
|  SSAFY Server (i14e102.p.ssafy.io)                        |
|                                                           |
|  +---------+  +---------+  +---------+  +---------+      |
|  | Frontend|  | Backend |  |  Redis  |  |  MySQL  |      |
|  | (Vite)  |  |(FastAPI)|  |  :6379  |  |         |      |
|  | :5173   |  | :8000   |  |         |  |         |      |
|  +---------+  +----+----+  +---------+  +---------+      |
|                     |                                     |
|               subprocess                                  |
|                     |                                     |
|              +------+------+                              |
|              |  AI Service  |  (GPU: CUDA)                |
|              |  (PyTorch)   |                              |
|              +-------------+                              |
+-----------------------------------------------------------+

+------------------+          +------------------+
|  User PC         |          |  GMS SSAFY       |
|                  |          |  Gemini Proxy    |
|  +------------+  |          |                  |
|  | Unity .exe |  |  HTTPS   |  Gemini 2.5 Pro  |
|  | (Game)     |<-+----------+                  |
|  +------------+  |  Redis   |                  |
|                  |  PUB/SUB |                  |
|  +------------+  |          +------------------+
|  |Web Browser |  |
|  | (Vue.js)   |  |
|  +------------+  |
+------------------+
```
