
# 🏋️‍♂️ FIT-BOSS : Marker-less AI Fitness Gamification Platform

![Intro](/readme_img/Intro.gif)

<div align="center">

**"운동의 고통을 게임의 쾌감으로 승화하다"** 별도의 웨어러블 장비 없이, 웹캠 하나로 즐기는 **초개인화 AI 홈트레이닝 & 보스 레이드** 서비스

[![Vue.js](https://img.shields.io/badge/Vue.js-3.5-4FC08D?style=for-the-badge&logo=vue.js&logoColor=white)](https://vuejs.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.95-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Unity](https://img.shields.io/badge/Unity-2022.3-000000?style=for-the-badge&logo=unity&logoColor=white)](https://unity.com/)
[![MediaPipe](https://img.shields.io/badge/MediaPipe-0.10-005571?style=for-the-badge&logo=google&logoColor=white)](https://developers.google.com/mediapipe)
[![Redis](https://img.shields.io/badge/Redis-7.0-DC382D?style=for-the-badge&logo=redis&logoColor=white)](https://redis.io/)
[![Jenkins](https://img.shields.io/badge/Jenkins-CI%2FCD-D24939?style=for-the-badge&logo=jenkins&logoColor=white)](https://www.jenkins.io/)

[🎥 시연 영상 보러가기](https://youtu.be/yZyt_5UgfM4) | [📄 상세 기술 문서(Team Notion)](https://evening-music-b1f.notion.site/FIT-BOSS-2e9e7d24dc8481998a18e48e77eddb3b?source=copy_link) | [🚀 배포 사이트 **2월 13일 폐쇄**](https://i14e102.p.ssafy.io)

</div>

---



## 📅 프로젝트 개요

- **진행 기간**: 2026.01.06 ~ 2026.02.14 (6주)
- **팀 구성**: SSAFY 14기 E102팀 (Backend 3, Frontend 2, Unity 1)
- **주요 목표**: 기존 홈트레이닝의 지루함을 **실시간 상호작용(Interaction)** 과 **게이미피케이션(Gamification)** 으로 해결하고, **AI 기반 개인화**를 통해 전문적인 피드백을 제공합니다.

--- 

## 🖌️Service Architecture

![](/readme_img/image.png)

## 🛢️ ERD


![](/readme_img/erd.png)

---

## 🧩 Tech Stack

- **AI / CV** : MediaPipe, PyTorch, TensorFlow  
- **BE** : FastAPI  
- **FE** : Vue.js 3  
- **Infra** : AWS EC2, Docker, Nginx, Jenkins  
- **H/W** : ESP32  
- **Game** : Unity 2022.3  

---

## 👨‍💻 Contributors (Team E102)

| Role       | Name                                                                                                                                                               | Position & Stack                                                                                                     |
| ---------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------- |
| **Leader** | **이민수** [![Portfolio](https://img.shields.io/badge/View_Portfolio-181717?style=flat-square\&logo=github\&logoColor=white)](https://github.com/dlals335-dev)        | **HW / PM**<br><br>- 프로젝트 총괄 및 일정 관리<br>- 근전도(EMG) 센서 하우징 및 웨어러블 케이스 설계·제작                                           |
| **Member** | **김미성** [![Portfolio](https://img.shields.io/badge/View_Portfolio-181717?style=flat-square\&logo=github\&logoColor=white)](https://migong0311.github.io/#projects) | **Infra / Backend/ Frontend**<br><br>- AWS 인프라 구축 및 CI/CD 파이프라인(Jenkins)<br>- REST API&FastAPI 기반 설계 및 Redis 아키텍처 구현 |
| **Member** | **김태우** [![Portfolio](https://img.shields.io/badge/View_Portfolio-181717?style=flat-square\&logo=github\&logoColor=white)](https://github.com/bambinya)           | **Unity / Game Client**<br><br>- 유니티 보스 레이드 시스템 및 타격 이펙트 구현<br>- WebSocket/Redis 클라이언트 연동                            |
| **Member** | **황인후** [![Portfolio](https://img.shields.io/badge/View_Portfolio-181717?style=flat-square\&logo=github\&logoColor=white)](https://github.com/SPh0052)             | **AI / Documentaion**<br><br>- MediaPipe 모션 인식 모델 튜닝<br>- 개인화 어댑터 학습 파이프라인 구축 및 서기                                   |
| **Member** | **조지호** [![Portfolio](https://img.shields.io/badge/View_Portfolio-181717?style=flat-square\&logo=github\&logoColor=white)](https://github.com/roussanne)           | **Sensor / Embedded**<br><br>- EMG 생체 신호 데이터 처리 및 필터링<br>- 센서 데이터 통신 최적화<br>- ESP32 하드웨어 설계 및 센서 연동                  |


---
---
## ✨ Key Features (핵심 기능)

### 1. ⚡ Real-time AI Motion Analysis Engine
> **"0.1초의 지연도 허용하지 않는 초저지연 분석"**
- **Marker-less Tracking**: MediaPipe를 활용해 별도 장비 없이 33개 관절 좌표를 3D로 실시간 추출 (60fps 유지)
- **Dual-Model Inference**:
    - **Transformer (EMG Prediction)**: 영상 데이터만으로 근육 활성도(좌/우 독립)를 정밀 예측
    - **LSTM (Error Detection)**: "팔꿈치 전방 이동", "반동 사용" 등 미세한 자세 오류를 실시간 분류
- **Visual Feedback**: 사용자의 웹캠 위에 AI 스켈레톤과 운동 가이드를 오버레이하여 직관적인 코칭 제공

![](/readme_img/personal_fitness.gif)

### 2. 🎮 Immersive Unity Boss Raid
> **"나의 땀방울이 강력한 마법 공격으로"**
- **Cross-Platform Sync**: 웹(Vue.js)에서의 운동 데이터가 Redis Pub/Sub을 통해 유니티(Unity) 게임 서버로 **ms 단위 동기화**
- **Dynamic Combat System**:
    - 운동 정확도(Accuracy)와 근활성도(EMG)에 따라 `Low` / `Medium` / `High` / `Finisher` 등급의 차별화된 타격 이펙트 발동
- **Seamless UX**: 웹에서 버튼 클릭 시 `Deep Link`를 통해 설치된 게임 클라이언트를 자동으로 실행하고 세션을 연결

![](/readme_img/PF-to-game.gif)

### 3. 🧬 Hyper-Personalized AI (MuscleSync)

![Hyper-Personailzed Ai](/readme_img/Hyper-Personalized-AI-2.gif)


> **"나보다 내 몸을 더 잘 아는 AI"**
- **Calibration Pipeline**: ESP32 EMG 센서를 활용한 초기 10회 학습으로 사용자별 고유 근육 신호 패턴 추출
- **Adaptive AI (LoRA Style)**: 사용자별 가중치 어댑터(Adapter)를 생성하여, 범용 모델 위에 **개인별 맞춤 보정 레이어** 적용
- **Hot-Reloading**: 서비스 중단 없이 Redis 이벤트를 통해 개인화 모델을 실시간으로 교체/적용

### 4. 🤖 GenAI-Powered Workout Recommendation
> **"AI 트레이너가 설계하는 나만의 루틴"**
- **Google Gemini LLM Integration**: 사용자의 운동 이력, 신체 정보, 약점 근육을 종합 분석하여 **맞춤형 운동 루틴**을 자동 생성
- **Weak Muscle Detection**: 과거 운동 데이터에서 상대적으로 활성도가 낮은 근육군을 자동 탐지하고, 해당 부위를 강화하는 종목을 우선 추천
- **Dual Mode**: LLM 기반 정밀 추천과 규칙 기반 빠른 추천을 상황에 따라 선택 가능

![GenAI 운동 추천](/readme_img/GENAI_추천.gif)

### 5. 📊 Interactive Workout Analytics Dashboard
> **"숫자로 증명하는 나의 성장"**
- **Multi-Metric Visualization**: Chart.js 기반으로 일별 근활성도(EMG), 자세 정확도(Accuracy), 소모 칼로리를 한눈에 시각화
- **Trend Analysis**: 운동 기록의 시계열 추이를 통해 근력 향상 추세와 운동 패턴을 직관적으로 파악
- **Per-Session Detail**: 세트별 횟수, 평균 EMG, 정확도 점수를 세션 단위로 상세 확인 가능

![운동 현황 그래프](/readme_img/운동그래프.gif)

### 6. 👤 Smart Profile Management
> **"변하는 내 몸, 실시간으로 반영"**
- **Body Log Tracking**: 체중, 골격근량, 체지방률 등 신체 측정값을 기록하면 이력이 자동 누적되어 체성분 변화 추이를 관리
- **AI Model Sync**: 프로필 변경 시 캘리브레이션 데이터와 연동하여 개인화 AI 모델의 기준값이 자동 보정
- **One-Click Update**: 직관적인 모달 UI에서 신체 정보를 간편하게 수정하고 즉시 반영

![신체 정보 수정](/readme_img/나의신체정보_수정.gif)

---


### 🔄 Data Flow Pipeline

1. **Input**: 프론트엔드 `requestAnimationFrame`으로 캡처한 프레임 → WebSocket 전송
2. **Buffering**: Redis `List` 구조를 활용한 비동기 버퍼링으로 트래픽 스파이크 대응
3. **Processing**: AI Runner가 백그라운드에서 GPU 가속을 통해 추론 수행 (Transformer + LSTM)
4. **Action**: 추론 결과(데미지)를 Redis Pub/Sub 채널로 발행 → Unity 클라이언트가 구독하여 보스 타격


---

## 🚀 Technical Challenges & Solutions (트러블슈팅)

### 1. 실시간 영상 처리 지연 (Latency) 해결

* **문제**: HTTP 요청으로 프레임을 전송 시 오버헤드로 인해 FPS가 15 이하로 떨어지는 현상 발생
* **해결**:
* **WebSocket + Redis Pub/Sub 도입**: 지속적인 연결을 유지하며, 이미지 처리를 비동기 큐(Queue) 방식으로 전환.
* **이미지 압축 최적화**: JPEG 품질 조절 및 Base64 인코딩 최적화로 페이로드 크기 40% 감소.


* **결과**: 평균 지연 시간 **200ms → 50ms 미만** 단축, 안정적인 **60fps** 확보.

### 2. 웹(Web)과 유니티(Unity) 간의 통신 장벽

* **문제**: 브라우저 기반의 웹과 로컬 설치형 게임 간의 실시간 데이터 동기화 어려움.
* **해결**:
* **Redis를 브리지(Bridge)로 활용**: 웹과 유니티가 동일한 Redis 채널을 구독하게 하여 데이터 파이프라인 구축.
* **Deep Link 커스텀 프로토콜**: `fitboss://` 스키마를 정의하여 웹에서 토큰과 세션 정보를 게임으로 안전하게 전달.



### 3. AI 모델의 개인화와 배포 효율성

* **문제**: 사용자마다 체형이 달라 범용 모델의 정확도가 떨어짐.
* **해결**:
* **Adapter Pattern 적용**: 거대한 Base 모델을 재학습하는 대신, 경량화된 Adapter 레이어만 사용자별로 학습(`train_adapter.py`).
* **Hot-Reloading Architecture**: 학습된 `.pth` 파일이 생성되면, 서버 재배포 없이 메모리 상에서 모델 인스턴스만 교체하는 로직 구현.



---

## 📂 Project Structure

```bash
FIT-BOSS/
├── 📂 ai_models           # AI Core (Transformer, LSTM, Runner)
│   ├── 📂 projects        # 운동 종목별 학습 모델 (.pth)
│   └── 📂 realtime        # 실시간 추론 파이프라인 코드
├── 📂 backend             # FastAPI Server
│   ├── 📂 routers         # REST API & WebSocket Endpoints
│   ├── 📂 services        # 비즈니스 로직
│   └── 📂 adapters        # 사용자별 개인화 모델 저장소
├── 📂 frontend            # Vue.js Client
│   ├── 📂 src/views       # UI Pages (Game, Modes, MyPage)
├── └── 📂 src/components  # Reusable Components

```

---

## 💿 Installation & Run

### Prerequisites

* Docker & Docker Compose
* Node.js 18+ (Frontend Local)
* Python 3.11+ (Backend Local)


---

## ✅ 로컬 실행 가이드 (MySQL + Redis 로컬 구동)

> 전제: 이미 아래는 동일하게 진행합니다.

```bash
# 1. Clone the repository
git clone https://github.com/SSAFY-14th/FIT-BOSS.git
cd FIT-BOSS

# 2. Setup Environment Variables
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
```

---

# A) MySQL / Redis를 “로컬 설치”로 직접 실행 (추천: 완전 로컬)

## 1) MySQL 실행

### (Windows)

* MySQL Installer로 MySQL Server 설치 후, **MySQL80 서비스 실행**
* 또는 Workbench에서 서버 실행 확인


## 2) MySQL DB / 계정 생성

아래 예시는 `fitboss` DB와 계정을 만드는 표준 예시입니다.

```bash
mysql -u root -p
```

```sql
CREATE DATABASE fitboss DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE USER 'fitboss'@'localhost' IDENTIFIED BY 'fitboss_password';
GRANT ALL PRIVILEGES ON fitboss.* TO 'fitboss'@'localhost';
FLUSH PRIVILEGES;
```

> 만약 백엔드가 Docker 기준으로 `DB_HOST=mysql` 같은 값을 쓰고 있었다면, 로컬에서는 `localhost` 또는 `127.0.0.1`로 바꿔야 합니다.

---

## 3) Redis 실행

### (Windows)

* Redis는 Windows 네이티브 설치가 번거로운 편이라 **WSL** 또는 **Docker 단독 실행(B안)**을 많이 씁니다.
* WSL 사용 시:

```bash
sudo apt-get update
sudo apt-get install -y redis-server
sudo service redis-server start
```

### (macOS: Homebrew)

```bash
brew install redis
brew services start redis
```

### (Ubuntu/Debian)

```bash
sudo apt-get install -y redis-server
sudo systemctl enable --now redis
```

Redis 동작 확인:

```bash
redis-cli ping
# PONG
```

---

## 4) backend/.env 로컬값으로 수정 (핵심)

`backend/.env`에서 아래처럼 **호스트를 로컬로** 바꿔주시면 됩니다.

> ⚠️ 실제 키 이름은 프로젝트마다 다를 수 있습니다.
> `.env.example`에 있는 키를 유지한 채로 **값만** 아래처럼 맞추시면 됩니다.

예시(대표 패턴):

```env
# MySQL
DB_HOST=127.0.0.1
DB_PORT=3306
DB_NAME=fitboss
DB_USER=fitboss
DB_PASSWORD=fitboss_password

# Redis
REDIS_HOST=127.0.0.1
REDIS_PORT=6379

# Backend
BACKEND_HOST=0.0.0.0
BACKEND_PORT=8000

# CORS (프론트 dev 서버 허용)
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

---

## 5) Frontend 환경변수도 로컬로

`frontend/.env`에서 API 주소를 로컬 백엔드로 맞춥니다.

```env
VITE_API_BASE_URL=http://localhost:8000
```

---

## 6) 백엔드 실행 (FastAPI)

```bash
cd backend

# (권장) 가상환경
python -m venv venv
# Windows: venv\Scripts\activate
source venv/bin/activate

pip install -r requirements.txt
```

### DB 마이그레이션(프로젝트에 따라 1개만 해당)

* Alembic이 있다면:

```bash
alembic upgrade head
```

* 별도 init 스크립트가 있다면(예: `init_db.py`):

```bash
python init_db.py
```

### 서버 실행(엔트리포인트에 맞게 둘 중 하나)

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
# 또는
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

---

## 7) 프론트 실행 (Vue 3)

```bash
cd ../frontend
npm install
npm run dev
```

* Front: `http://localhost:5173`
* Back: `http://localhost:8000`

---

# B) (대안) Docker로 MySQL/Redis만 “단독” 실행 (Compose는 사용 안 함)

> “직접 켜서”를 엄격히 로컬 설치로 보시면 A안을 추천드립니다.
> 다만 Windows에서 Redis 때문에 고생하면 B안이 현실적으로 가장 편합니다.

## 1) MySQL 컨테이너 단독 실행

```bash
docker run -d --name fitboss-mysql \
  -e MYSQL_ROOT_PASSWORD=rootpw \
  -e MYSQL_DATABASE=fitboss \
  -e MYSQL_USER=fitboss \
  -e MYSQL_PASSWORD=fitboss_password \
  -p 3306:3306 \
  mysql:8.0
```

## 2) Redis 컨테이너 단독 실행

```bash
docker run -d --name fitboss-redis \
  -p 6379:6379 \
  redis:7
```

## 3) backend/.env는 그대로 localhost로

```env
DB_HOST=127.0.0.1
DB_PORT=3306
REDIS_HOST=127.0.0.1
REDIS_PORT=6379
```

이후 BE/FE 실행은 A안의 6)~7)과 동일합니다.

---

## 🔧 자주 터지는 포인트(빠른 체크)

* **포트 충돌**: 3306, 6379, 8000, 5173 사용 중인지 확인
* **MySQL 접속 실패**: `DB_HOST`를 `mysql`(compose 서비스명)로 쓰고 있으면 로컬에서 반드시 `127.0.0.1`로 변경
* **CORS 에러**: 백엔드 CORS에 `http://localhost:5173` 허용 필요
* **마이그레이션**: DB 테이블이 없다고 뜨면 `alembic upgrade head` 또는 init 스크립트 실행 필요



<div align="center">

Copyright © 2026 FIT-BOSS Team. All Rights Reserved.

</div>

```

```