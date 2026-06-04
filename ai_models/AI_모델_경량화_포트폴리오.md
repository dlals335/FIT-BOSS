# FIT-BOSS · AI 모델 71% 경량화 — 포트폴리오 정리

> 영상(MediaPipe 포즈)으로 근전도(EMG) 근활성도 + 자세 오류를 실시간 추론해
> 게임(보스 레이드) 데미지로 연결하는 Vision AI 시스템.
> 논문 기반 대형 Transformer를 **운동별 초경량 모델 4종**으로 재설계한 작업 정리.
>
> 코드 분석 + 체크포인트 직접 측정 + 평가 스크립트 직접 실행으로 수치를 검증함.
> (관련 기존 문서: `FIT-BOSS_포트폴리오_이민수(리더·하드웨어·AI).md`,
> `FIT-BOSS/자소서용 소스/AI 모델 경량화의 결정적 순간들.docx`)

---

## 0. 한 줄 요약 (헤드라인)

- **AI 모델 파라미터 71% 감축 — 원본 단일 MIA 4.85M → 배포 4개 모델 합계 1.39M**
- 양자화/프루닝 같은 자동 압축이 **아니라**, **도메인 지식 기반 재설계**로 달성
  (피처 엔지니어링 + 아키텍처 축소 + 태스크 분해 + 커스텀 레이어)
- 정확도는 유지/향상: 타깃 근육 R² 0.78~0.85, 자세 오류분류 F1 0.78~0.95
- SMPL 인체모델 의존 제거 → **실시간 15 FPS** 추론 확보
- **PEFT 개인화 어댑터**(수십 개 파라미터)로 사용자별 보정 — 50만 파라미터 재학습 불필요

### "71%"의 정확한 산출 근거 (검증값)
| 모델 | 역할 | 파라미터(측정) | 4.85M 대비 |
|------|------|---------------|-----------|
| 원본 MIA (단일 Pose→EMG) | EMG 예측 | 4,850,000 *(포폴 기준 baseline)* | — |
| 스쿼트 EMG (Transformer) | 근활성도 회귀 | **610,215** | -87.4% |
| 덤벨컬 EMG (Transformer) | 근활성도 회귀 | **494,466** | -89.8% |
| 스쿼트 오류 (BiLSTM) | 자세 오류 분류 | **142,616** | -97.1% |
| 덤벨컬 오류 (BiLSTM) | 자세 오류 분류 | **143,611** | -97.0% |
| **배포 4개 합계** | | **1,390,908 (≈1.39M)** | **-71.3%** |

> 핵심 메시지: 단일 거대 모델 1개가 하던 일을, **그 운동/그 태스크에 꼭 필요한
> 작은 전문 모델 4개**로 분해. 합쳐도 원본의 29% 규모인데 기능은 오히려 늘었다(오류분류 추가).
>
> ※ baseline 수치 메모: 포트폴리오는 원본을 **4.85M**으로 표기. 본인이 사전학습
> 체크포인트(`generalization_new_cond_clean_posetoemg/model_100.pth`)를 직접 카운트하면
> **5.43M**. 같은 급(≈5M)이며 71% 헤드라인은 4.85M 기준. 발표 시 둘 중 하나로 일관되게 인용할 것.

---

## 1. 문제 정의 — 왜 경량화가 필요했나

원본은 ICCV 2023 논문 **Muscles in Action (MIA)** 기반 Pose→EMG 모델.

| 항목 | 원본 MIA 모델 |
|------|--------------|
| 구조 | Transformer Encoder + Conv2d 프런트엔드 |
| 입력 | 30프레임 × **Raw 3D 좌표 75차원(25 SMPL 관절 × 3)** |
| 출력 | 프레임당 8근육 × 20클래스 EMG (분류) |
| dim / heads / layers | 128 / 16 / enc 8 |
| 파라미터 | **약 4.85M (측정 5.43M)** |
| 체크포인트 | 60MB (옵티마이저 포함) |
| 실행 전제 | **SMPL_NEUTRAL.pkl + WSL2(Ubuntu) + CUDA GPU**, 53GB 데이터셋, Windows↔WSL2 UDP |

**한계 (실서비스 관점)**
- 고사양 서버에선 동작하나 실서비스 환경에서 **2초 이상 지연**.
- SMPL 피팅/매핑 전처리가 무겁고 배포 구조(WSL2+UDP)가 복잡.
- 모든 운동·8근육을 한 모델이 담당 → 불필요한 용량/연산.
- 20클래스 분류 출력이라 게임 데미지용 연속값으로 부적합.

→ "모델을 무작정 압축"하지 않고 **"왜 모델이 무거워야만 하는가"** 를 역공학적으로 접근.

근거: `ai_models/MIA/README.md`, `ai_models/MIA/musclesinaction/models/modelposetoemg.py`

---

## 2. 경량화 핵심 기법 (가장 중요한 부분)

> 영향력 순서: **① 피처 엔지니어링(★최대) → ② 아키텍처 축소 → ③ 태스크 분해 → ④ 커스텀 레이어 → ⑤ 추론 최적화**

### 기법 ①. 피처 엔지니어링 — Raw 좌표 대신 "의미"를 입력 (★ 가장 큰 영향)
원본은 raw 랜드마크 시퀀스를 Conv2d로 임베딩하고 SMPL 인체모델 피팅이 필요했음.
재설계 모델은 **생체역학적 피처를 직접 계산**해 SMPL 의존성을 완전히 제거.

| 항목 | Raw 좌표 | 엔지니어링 피처 |
|------|---------|----------------|
| 입력 차원 | 75 (25관절×3) | **49 (스쿼트/런지) / 45 (덤벨컬)** |
| 스케일 불변성 | ✗ (키 170/185cm 좌표 다름) | ✓ (cos 각도·단위벡터·비율) |
| 정보 밀도 | 낮음(좌표 자체는 무의미) | 높음(각 차원이 생체역학적 의미) |
| 필요 레이어 | 8 | **3** |

- **관절 각도**(세 점 코사인, 스케일 불변), **뼈 단위벡터**(방향만), **모션 피처**(각도 1·2차 차분 = 속도/가속도)
- **운동 특화 피처**: `squat_depth = hip_y/ankle_y`, `torso_lean = cos(상체,수직)`,
  런지 측면이동/스탠스비율, 컬비율/전완수직성 등
- "무릎 각도" 같은 개념을 모델이 raw 좌표에서 처음부터 배울 필요가 없어짐 → 얕은 네트워크로 충분.

근거: `projects/*/extract_*.py`, `ai_models/realtime/emg_predictor.py`의 `extract_features()`

### 기법 ②. 아키텍처 축소
- Transformer Encoder: **8 → 3 layers**, **16 → 8 heads**, **FFN 2048 → 512** (PyTorch 기본값이 과도)
- 무거운 입력 Conv2d 제거 → `Linear(49→128)` 한 번으로 임베딩, Decoder 제거(Encoder-only)
근거: `train_lower_motion.py`, `train_bicep_3d.py` (NUM_LAYERS=3)

### 기법 ③. 태스크 분해 — 단일 멀티태스크 → 운동별·태스크별 전문 모델
하나의 범용 모델 대신, (운동 × 태스크)로 나눠 **꼭 필요한 것만** 하는 소형 모델로 분리.

| | EMG 모델 | 오류분류 모델 |
|---|---|---|
| 아키텍처 | **Transformer + MuscleSynergy** (전역 패턴) | **BiLSTM + Attention** (순차 패턴) |
| 입력 | 49/45차원 × 30프레임 | 10~12차원 × 16프레임 |
| 출력 | 근육 활성도 회귀(0~1) | 자세 오류 다중 이진/다중 분류 |
| 손실 | Weighted MSE / Asymmetric Loss | BCEWithLogits(pos_weight) |
| 학습 라벨 | EMG 센서 실측 | 규칙 기반 자동 라벨 |

운동별로 추론 시 해당 모델만 로드 → 메모리·연산 추가 절감.
근거: `realtime/config.py`, `realtime/emg_predictor.py`, `realtime/error_classifier.py`,
`스쿼트 오류분류ai모델/train_squat_error_lstm.py`, `덤벨컬 오류분류ai모델/train_curl_error_lstm.py`

### 기법 ④. MuscleSynergyLayer — 도메인 특화 커스텀 레이어
- **선택지**: Transformer 레이어 1개 추가(≈198K params) vs 커스텀 레이어
- **채택**: `MuscleSynergyLayer` — 매우 작은 파라미터로 동일 효과 (포폴 표기 ≈4.4K)
- 6개 근육 각각 `Linear(1→32)` 임베딩 → `MultiheadAttention(32, 2heads)` →
  "대퇴사두 활성 시 둔근 연동" 같은 **근육 협응(synergy)** 학습 → `Linear(32→1)` + Residual
- **생리학적 사실을 모델 구조에 직접 반영** → 적은 파라미터로 복잡한 관계 포착
근거: `train_lower_motion.py`(MuscleSynergyLayer), `emg_predictor.py`

### 기법 ⑤. 손실함수 설계 + 데이터 증강 (소형 모델 정확도 보상)
- **Weighted MSE + High-value Multiplier**(스쿼트): 주동근 가중 + 고활성 프레임(EMG>0.15) 3배
- **Asymmetric Loss**(덤벨컬): 비활성(팔 편 상태) 오차 2배 → 헛 활성화 억제
- 증강: 시간 스트레치(0.85/1.0/1.15×), 좌표 지터, 피크 오버샘플, **좌우 반전**
근거: `train_lower_motion.py`, `train_bicep_3d.py`, `extract_bicep_3d.py`

### 기법 ⑥. 추론 최적화 & 배포 단순화
- `eval()` + `torch.no_grad()`, MediaPipe model_complexity 조정, 30프레임 버퍼 슬라이딩
- 학습 정규화 파라미터를 `scale_params*.json`에 동봉 → 추론 전처리 일치
- SMPL/WSL2/UDP 제거 → MediaPipe + 2MB `.pth` 단일 프로세스 실행

---

## 3. PEFT 개인화 어댑터 (사용자별 근전도 맞춤)

**문제**: 범용 모델은 "수백 명 평균"을 학습 → 개인 근전도 패턴에서 예측이 튐.

**해결**: Base 모델 **완전 동결**, 그 위에 **수십 개 파라미터짜리 PersonalAdapter**만 학습
(LoRA 스타일 PEFT). `Linear(2→16) → ReLU → Linear(16→2)` 잔차 구조.

```
Base 출력(동결) ──┐
                  ├─► output = base + adapter(base)   (Residual)
PersonalAdapter ──┘     Linear(2→16) → ReLU → Linear(16→2)
```
- **항등 초기화**: 마지막 레이어 `gain=0.1` Xavier → 학습 전 보정량≈0 → 개인화 전에도 Base 성능 유지
- **파이프라인**: 캘리브레이션 10reps 수집 → 백엔드 `subprocess`로 `train_adapter.py`(Adam, EarlyStopping)
  → **Redis PUB/SUB `adapter:reload`** → AI 서비스 `RLock` 기반 **원자적 Hot-Reload**
- **이중 안전장치**: Redis 실패 시 파일 mtime 폴링(5s) Fallback
- 학습 파라미터: **코드 기준 82개**(Linear 2→16→2), *포폴 표기 66개* — 어댑터 구성 버전 차이.
  어느 쪽이든 **전체의 ~0.03%**.

> 정직 메모: 개인화 **아키텍처/학습/핫리로드 인프라는 완성·검증**(`verify_workflow.py`),
> 프론트 실데이터 결선·프로덕션 추론 엔진 연결은 종료 시점 잔여 과제.
> 포폴 서술 권장: "**E2E 동작하는 개인화 파이프라인을 설계·구현·검증**".

근거: `덤벨컬모델_경량화_ai모델/adapter_model.py`, `train_adapter.py`,
`adapter_hot_reload.py`, `adapter_event_reload.py`, `backend/routers/adapter_router.py`

---

## 4. 정량적 결과 (검증값)

### 4-1. 경량화 지표
| 지표 | 원본 | 경량 | 결과 |
|------|------|------|------|
| 파라미터 합계 | 4.85M | 1.39M | **-71%** |
| EMG 모델 단일 | 4.85M | 0.49~0.61M | -87~90% |
| 오류분류 모델 | — | 0.14M | -97% (신규 기능) |
| 체크포인트 | 60MB | 2.0~2.5MB(EMG)/0.58MB(오류) | 약 -96% |
| SMPL 인체모델 | 필수 | **불필요** | — |
| 실시간 추론 | 2초+ 지연 | **15 FPS** | — |

### 4-2. EMG 정확도 (검증셋, 0~1 정규화 · 평가 직접 실행)
**스쿼트** (`evaluate_lower_motion.py`) — 평균 R² 0.759 / 타깃 햄스트링 R² 0.79~0.81
| 근육 | MAE | RMSE | R² |
|------|-----|------|-----|
| R_Ham(타깃) | 0.0297 | 0.0487 | **0.805** |
| L_Ham(타깃) | 0.0308 | 0.0465 | 0.785 |
| L_Quad | 0.0330 | 0.0539 | 0.762 |
| R_Quad | 0.0344 | 0.0533 | 0.788 |
| 평균(6근육) | 0.0347 | 0.0550 | 0.759 |

**사이드런지** (`evaluate_sidelunge_motion.py`) — 타깃 대퇴사두근 R² 0.85
| 근육 | MAE | RMSE | R² |
|------|-----|------|-----|
| L_Quad(타깃) | 0.0171 | 0.0295 | **0.848** |
| R_Quad(타깃) | 0.0174 | 0.0296 | **0.847** |
| 평균(6근육) | 0.0160 | 0.0300 | 0.739 |

### 4-3. 자세 오류분류 정확도 (체크포인트 저장값)
| 모델 | 입력 | 구조 | 클래스 | val F1 | val Acc |
|------|------|------|--------|--------|---------|
| 스쿼트 오류 | 10d×seq | BiLSTM(hidden64,2L) | 3 (knee_valgus, depth_shallow, weight_shift) | **0.953** | 0.957 |
| 덤벨컬 오류 | 12d×seq | BiLSTM(hidden64,2L) | 2 | 0.781 | 0.743 |

---

## 5. 데이터 파이프라인 (직접 구축)
- **하드웨어 동기화 수집**: ESP32 + MyoWare EMG(1000Hz) ↔ 웹캠(30FPS),
  PC 시스템 시간 기준 **SYNC/RESYNC 프로토콜**(드리프트 보정), 프레임별 ±16ms RMS 정렬 → **동기화 ~50ms 이내**
- 스레딩: EMG 수신 별도 스레드+Queue로 1000Hz가 카메라 루프 블로킹 방지
- 다양화(체형/성별/무게 2~10kg) + 30프레임 슬라이딩 윈도우 + 좌우반전 증강
- 저장: `joints_all.npy(N,33,3)`, `emg_synced.npy(N,)`, `metadata.json`
근거: `덤벨컬_이두박근_데이터셋/README.md`, `SYNC_GUIDE.md`, `scripts/record_synced.py`, `esp32_emg_sync.ino`

---

## 6. 실시간 추론 오케스트레이션 & 게임 연동
- **페이즈 상태머신**(READY→DOWN→BOTTOM→UP) 기반 Rep/Set 카운팅
- **정확도 산출**: 오류 확률(임계 0.65) → 페이즈별 가중 감점 → 0~100점
- **게임 데미지 공식**: `damage = BASE(40) × (max_emg/100) × (max_accuracy/100)`
  → **근활성도와 정확도 모두 높아야 데미지** (꼼수 차단 = 서비스 정체성)
- **이종 시스템 통합**: AI 결과를 Redis로 분기 → Frontend(차트), Unity(보스 데미지 PUB/SUB), Backend(세션 기록)
- **LLM 코칭**: 운동기록 + EMG 트렌드 + 신체정보 → Gemini 2.5 Pro 루틴 추천
근거: `realtime/realtime_exercise_runner.py`, `accuracy_scorer.py`, `realtime/README.md`

---

## 7. 데이터 기반 의사결정 사례 (면접 어필)
- **Isolation Forest → BiLSTM 전환**: 비지도 이상탐지(`contamination=0.05`)가 정상 자세 대부분이라
  "모두 정상"만 출력 → actionable 피드백 불가. 개발 로그 근거로 지도학습 BiLSTM(오류 유형 다중 라벨)
  전환을 주도 → "자세가 이상합니다" → "무릎이 안쪽으로 모입니다".
- **2D → 3D 좌표계 통일(덤벨컬)**: 학습 2D / 프로덕션 MediaPipe 3D 불일치로 성능 저하 →
  학습=추론 좌표계 3D 통일 + 불필요 피처 18개 제거(63→45차원) + 손실 단일화 → 오히려 성능 향상.

---

## 8. 면접 질문 & 답변 포인트
- "어떻게 71% 경량화?" → ① 피처 엔지니어링(75→49, SMPL 제거) ② 8→3 layer ③ EMG·오류 태스크 분해
  ④ 198K 일반 레이어 대신 커스텀 MuscleSynergyLayer. **양자화 아님.**
- "정확도 유지?" → 협응 구조 prior + 가중/비대칭 손실 + 운동특화 피처. R² 0.79~0.85, 오류 F1 0.95.
- "왜 모델을 4개로?" → 운동/태스크별 필요한 것만 → 합쳐도 원본 29%, 기능은 +오류분류.
- "개인화는?" → Base 동결 + 잔차 어댑터(수십 params) PEFT, 항등 초기화, Redis 핫리로드.
- **한 문장 통찰**: "경량화는 모델을 작게 만든 게 아니라 **모델이 할 일을 줄여준 것**.
  생체역학 지식을 피처로 미리 계산해 주니 더 적은 파라미터로 더 정확해졌다."

---

## 9. 핵심 파일 색인
| 목적 | 파일 |
|------|------|
| 원본(heavy) 모델 | `ai_models/MIA/musclesinaction/models/modelposetoemg.py` |
| 스쿼트 EMG 학습/평가 | `projects/스쿼트모델_경량화_ai모델/train_lower_motion.py`, `evaluate_lower_motion.py` |
| 덤벨컬 EMG 학습 | `projects/덤벨컬모델_경량화_ai모델/train_bicep_3d.py` |
| 사이드런지 EMG | `projects/사이드런지모델_경량화_ai모델/train_sidelunge_motion.py`, `evaluate_sidelunge_motion.py` |
| 오류분류 BiLSTM | `projects/스쿼트 오류분류ai모델/train_squat_error_lstm.py`, `덤벨컬 오류분류ai모델/train_curl_error_lstm.py` |
| 피처 추출 | `projects/*/extract_*.py` |
| 개인화 어댑터 | `projects/덤벨컬모델_경량화_ai모델/adapter_model.py`, `train_adapter.py`, `adapter_hot_reload.py` |
| 실시간 추론기 | `ai_models/realtime/emg_predictor.py`, `error_classifier.py`, `realtime_exercise_runner.py`, `config.py` |
| 데이터 수집 | `projects/덤벨컬_이두박근_데이터셋/`(README, SYNC_GUIDE, scripts) |
| 기존 포폴/자소서 | `FIT-BOSS_포트폴리오_이민수(리더·하드웨어·AI).md`, `자소서용 소스/AI 모델 경량화의 결정적 순간들.docx` |

---
*작성: FIT-BOSS(S14P11E102) 코드/체크포인트 직접 분석 기반. 파라미터는 체크포인트 카운트,
정확도는 검증셋 평가 직접 실행값, 71% 산출은 배포 4개 모델 합계(1.39M) ÷ 원본(4.85M) 기준.*
