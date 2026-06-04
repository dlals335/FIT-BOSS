<template>
  <div class="modal-overlay" @click.self="$emit('close')">
    <div class="modal-panel animate-scale-up" role="dialog" aria-modal="true">
      <div class="modal-header">
        <div class="header-left">
          <div class="header-icon">⚙️</div>
          <div>
            <div class="header-title">스펙 수정</div>
            <div class="header-sub">저장 후 즉시 반영됩니다.</div>
          </div>
        </div>

        <button class="btn-close" @click="$emit('close')" aria-label="close">
          ✕
        </button>
      </div>

      <div class="modal-body scrollable-y">
        <form @submit.prevent="saveChanges">
          <div class="section">
            <div class="section-title">기본 정보</div>
            <div class="row">
              <div class="field">
                <label>신장 (cm)</label>
                <input 
                  type="number" 
                  step="0.1" 
                  v-model.number="form.height" 
                  placeholder="예: 175.0"
                  inputmode="decimal"
                  @keydown="blockInvalidNumberKey"
                  @input="clampNumber('height', 300)"
                />
                <div class="hint">최대 300cm</div>
              </div>
              <div class="field">
                <label>체중 (kg)</label>
                <input 
                  type="number" 
                  step="0.1" 
                  v-model.number="form.weight" 
                  placeholder="예: 70.0"
                  inputmode="decimal"
                  @keydown="blockInvalidNumberKey"
                  @input="clampNumber('weight', 500)"
                />
                <div class="hint">최대 500kg</div>
              </div>
            </div>
          </div>

          <div class="section">
            <div class="section-title">상세 체성분 <span class="muted">(AI 정확도 향상)</span></div>
            <div class="row">
              <div class="field">
                <label>골격근량 (kg)</label>
                <input 
                  type="number" 
                  step="0.1" 
                  v-model.number="form.skeletal_muscle" 
                  placeholder="예: 30.0"
                  inputmode="decimal"
                  @keydown="blockInvalidNumberKey"
                  @input="clampNumber('skeletal_muscle', 200)"
                />
              </div>
              <div class="field">
                <label>체지방률 (%)</label>
                <input 
                  type="number" 
                  step="0.1" 
                  v-model.number="form.body_fat" 
                  placeholder="예: 18.5"
                  inputmode="decimal"
                  @keydown="blockInvalidNumberKey"
                  @input="clampNumber('body_fat', 100)"
                />
              </div>
            </div>
          </div>

          <div class="section">
            <div class="section-title">신체 치수 (cm)</div>
            <div class="row row-3">
              <div class="field">
                <label>인심</label>
                <input 
                  type="number" 
                  step="0.1" 
                  v-model.number="form.inseam" 
                  placeholder="예: 80.0"
                  inputmode="decimal"
                  @keydown="blockInvalidNumberKey"
                  @input="clampNumber('inseam', 200)"
                />
              </div>
              <div class="field">
                <label>팔(상박)</label>
                <input 
                  type="number" 
                  step="0.1" 
                  v-model.number="form.arm_length_u" 
                  placeholder="예: 32.0"
                  inputmode="decimal"
                  @keydown="blockInvalidNumberKey"
                  @input="clampNumber('arm_length_u', 200)"
                />
              </div>
              <div class="field">
                <label>팔(하박)</label>
                <input 
                  type="number" 
                  step="0.1" 
                  v-model.number="form.arm_length_l" 
                  placeholder="예: 28.0"
                  inputmode="decimal"
                  @keydown="blockInvalidNumberKey"
                  @input="clampNumber('arm_length_l', 200)"
                />
              </div>
            </div>
          </div>

          <div class="section">
            <div class="section-title">목표 설정</div>

            <div class="field full">
              <label>나의 각오 (목표)</label>
              <input type="text" v-model="form.exercise_goal" placeholder="예: 주 3회 운동 습관 만들기" />
            </div>

            <div class="row">
              <div class="field">
                <label>목표 운동 시간</label>
                <div class="time-row">
                  <div class="time-field">
                    <input 
                      type="number" 
                      min="0" 
                      max="23" 
                      v-model="duration.hours" 
                      inputmode="numeric"
                      @keydown="blockInvalidNumberKey"
                      @input="clampTime('hours', 23)"
                    />
                    <span class="time-unit">시간</span>
                  </div>
                  <div class="time-field">
                    <input 
                      type="number" 
                      min="0" 
                      max="59" 
                      v-model="duration.minutes" 
                      inputmode="numeric"
                      @keydown="blockInvalidNumberKey"
                      @input="clampTime('minutes', 59)"
                    />
                    <span class="time-unit">분</span>
                  </div>
                </div>
              </div>

              <div class="field">
                <label>주의 질환 여부</label>
                <div class="switch-row">
                  <input class="switch" type="checkbox" id="diseaseCheck" v-model="form.has_disease" />
                  <label class="switch-label" for="diseaseCheck">
                    운동에 주의가 필요한 질환이 있습니다.
                  </label>
                </div>
              </div>
            </div>
          </div>

          <button class="btn-save" type="submit">
            저장하고 적용하기
          </button>
        </form>
      </div>
    </div>
  </div>
</template>

<script setup>
import { reactive, onMounted } from 'vue';
import axios from 'axios';
import Swal from 'sweetalert2';

const props = defineProps(['currentProfile']);
const emit = defineEmits(['close', 'updated']);

const duration = reactive({
  hours: 0,
  minutes: 0
});

const form = reactive({
  height: null,
  weight: null,
  skeletal_muscle: null,
  body_fat: null,
  inseam: null,
  arm_length_u: null,
  arm_length_l: null,
  exercise_goal: '',
  exercise_goal_time: null,
  has_disease: false
});

// ✅ e/E/+/- 입력 차단 (지수표기/음수 방지)
const blockInvalidNumberKey = (e) => {
  if (e.key === 'e' || e.key === 'E' || e.key === '+' || e.key === '-') {
    e.preventDefault();
  }
};

// ✅ 입력 중 범위 자동 보정 (기본값 1000)
const clampNumber = (key, max = 1000) => {
  const raw = form[key];

  // 빈 값은 허용
  if (raw === '' || raw === null || raw === undefined) return;

  const num = Number(raw);

  // 숫자가 아니면 초기화
  if (!Number.isFinite(num)) {
    form[key] = null;
    return;
  }

  // 0 미만이면 0, max 초과면 max로 고정
  let clamped = num;
  if (clamped < 0) clamped = 0;
  if (clamped > max) clamped = max;

  form[key] = clamped;
};

// ✅ 시간 입력 보정
const clampTime = (key, max) => {
  const raw = duration[key];
  if (raw === '' || raw === null) return;
  
  let val = parseInt(raw);
  if (isNaN(val)) val = 0;
  
  if (val < 0) val = 0;
  if (val > max) val = max;
  
  duration[key] = val;
};

onMounted(() => {
  if (props.currentProfile) {
    Object.assign(form, props.currentProfile);

    if (props.currentProfile.exercise_goal_time) {
      const [h, m] = props.currentProfile.exercise_goal_time.split(':');
      duration.hours = parseInt(h) || 0;
      duration.minutes = parseInt(m) || 0;
    }
  }
});

const saveChanges = async () => {
  // ✅ 유효성 검사 (Submit 시점)
  const h = Number(form.height);
  const w = Number(form.weight);

  // 필수값 체크는 아니더라도, 값이 있다면 범위 체크
  if (form.height && (h < 0 || h > 300)) {
    await Swal.fire({
      icon: 'warning',
      title: '입력 범위 오류',
      text: '신장은 0 ~ 300cm 사이로 입력해주세요!'
    });
    return;
  }

  if (form.weight && (w < 0 || w > 500)) {
    await Swal.fire({
      icon: 'warning',
      title: '입력 범위 오류',
      text: '체중은 0 ~ 500kg 사이로 입력해주세요!'
    });
    return;
  }

  // 체지방률 등 추가 검증 (선택사항)
  if (form.body_fat && form.body_fat > 100) {
    await Swal.fire({
      icon: 'warning',
      title: '입력 범위 오류',
      text: '체지방률은 100%를 넘을 수 없습니다.'
    });
    return;
  }

  const token = localStorage.getItem('accessToken');

  // 시간 포맷팅
  const hh = String(duration.hours || 0).padStart(2, '0');
  const mm = String(duration.minutes || 0).padStart(2, '0');
  form.exercise_goal_time = `${hh}:${mm}:00`;

  try {
    await axios.post(`${import.meta.env.VITE_API_BASE_URL}/users/me/profile`, form, {
      headers: { Authorization: `Bearer ${token}` }
    });

    await Swal.fire({
      icon: 'success',
      title: '프로필 수정 완료!',
      text: '프로필이 성공적으로 수정되었습니다.',
      timer: 1500,
      showConfirmButton: false
    });
    
    emit('updated');
    emit('close');
  } catch (error) {
    console.error(error);
    await Swal.fire({
      icon: 'error',
      title: '프로필 수정 실패',
      text: '서버 저장 중 오류가 발생했습니다. 다시 시도해주세요.'
    });
  }
};
</script>

<style scoped>
@import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@400;700;900&family=Pretendard:wght@300;400;600;700;800&display=swap');

.modal-overlay {
  position: fixed;
  inset: 0;
  background: rgba(15, 15, 25, 0.55);
  backdrop-filter: blur(6px);
  -webkit-backdrop-filter: blur(6px);
  display: grid;
  place-items: center;
  z-index: 1000;
  padding: 16px;

  --primary: #6a11cb;
  --accent: #ff0080;
  --text-dark: #1a1a2e;
}

.modal-panel {
  width: 100%;
  max-width: 560px;
  max-height: 90vh;
  overflow: hidden;

  border-radius: 26px;
  background: rgba(255, 255, 255, 0.22);
  border: 1px solid rgba(255, 255, 255, 0.35);
  box-shadow: 0 30px 90px rgba(0, 0, 0, 0.22);

  position: relative;
}

.modal-panel::before {
  content: "";
  position: absolute;
  inset: -2px;
  border-radius: 28px;
  background: linear-gradient(90deg, rgba(106,17,203,0.55), rgba(255,0,128,0.45));
  z-index: -1;
  filter: blur(14px);
  opacity: 0.55;
}

.modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 16px 14px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.25);
  backdrop-filter: blur(18px);
  -webkit-backdrop-filter: blur(18px);
}

.header-left {
  display: flex;
  gap: 12px;
  align-items: center;
}

.header-icon {
  width: 46px;
  height: 46px;
  border-radius: 16px;
  display: grid;
  place-items: center;
  background: rgba(255,255,255,0.26);
  border: 1px solid rgba(255,255,255,0.34);
}

.header-title {
  font-family: 'Orbitron', sans-serif;
  font-weight: 900;
  letter-spacing: 1px;
  color: var(--text-dark);
}

.header-sub {
  font-weight: 800;
  color: rgba(26,26,46,0.65);
  font-size: 0.92rem;
}

.btn-close {
  border: 1px solid rgba(255,255,255,0.28);
  background: rgba(255,255,255,0.18);
  border-radius: 999px;
  width: 40px;
  height: 40px;
  display: grid;
  place-items: center;
  font-weight: 900;
  color: rgba(26,26,46,0.75);
  transition: 0.2s ease;
}

.btn-close:hover {
  transform: translateY(-2px);
  background: rgba(255,255,255,0.30);
}

.modal-body {
  padding: 16px;
}

.scrollable-y {
  overflow-y: auto;
  max-height: calc(90vh - 76px);
}

/* scroll */
.scrollable-y::-webkit-scrollbar {
  width: 6px;
}
.scrollable-y::-webkit-scrollbar-thumb {
  background: rgba(26,26,46,0.35);
  border-radius: 999px;
}

/* Sections */
.section {
  background: rgba(255,255,255,0.18);
  border: 1px solid rgba(255,255,255,0.28);
  border-radius: 20px;
  padding: 14px;
  margin-bottom: 12px;
}

.section-title {
  font-weight: 900;
  color: rgba(26,26,46,0.85);
  margin-bottom: 10px;
}

.muted {
  font-weight: 800;
  color: rgba(26,26,46,0.55);
  margin-left: 6px;
}

.row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}

.row-3 {
  grid-template-columns: 1fr 1fr 1fr;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.field.full {
  grid-column: 1 / -1;
}

.hint {
  font-size: 0.75rem;
  color: rgba(26,26,46,0.55);
  font-weight: 700;
  margin-left: 4px;
}

label {
  font-size: 0.9rem;
  font-weight: 900;
  color: rgba(26,26,46,0.68);
}

input {
  width: 100%;
  border-radius: 16px;
  padding: 12px 12px;
  border: 1px solid rgba(255,255,255,0.30);
  background: rgba(255,255,255,0.22);
  color: rgba(26,26,46,0.85);
  font-weight: 800;
  outline: none;
  transition: 0.2s ease;
}

input:focus {
  border-color: rgba(106,17,203,0.45);
  box-shadow: 0 0 0 4px rgba(106,17,203,0.12);
  background: rgba(255,255,255,0.30);
}

/* time */
.time-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}

.time-field {
  display: flex;
  align-items: center;
  gap: 8px;
}

.time-unit {
  font-weight: 900;
  color: rgba(26,26,46,0.6);
  white-space: nowrap;
}

/* switch */
.switch-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border-radius: 16px;
  border: 1px solid rgba(255,255,255,0.28);
  background: rgba(255,255,255,0.18);
}

.switch {
  width: 42px;
  height: 22px;
  accent-color: #ff0080;
}

.switch-label {
  font-weight: 900;
  color: rgba(26,26,46,0.70);
}

/* save button */
.btn-save {
  width: 100%;
  border: none;
  border-radius: 999px;
  padding: 14px 16px;
  font-weight: 900;
  color: white;
  background: linear-gradient(to right, var(--primary), var(--accent));
  box-shadow: 0 14px 30px rgba(106, 17, 203, 0.22);
  transition: 0.22s ease;
}

.btn-save:hover {
  transform: translateY(-2px);
  box-shadow: 0 18px 36px rgba(106, 17, 203, 0.28);
}

/* animation */
.animate-scale-up {
  animation: scaleUp 0.24s ease-out;
}

@keyframes scaleUp {
  from { transform: scale(0.96); opacity: 0; }
  to { transform: scale(1); opacity: 1; }
}

@media (max-width: 640px) {
  .row { grid-template-columns: 1fr; }
  .row-3 { grid-template-columns: 1fr; }
}
</style>