<template>
  <div class="onboarding-wrap">
    <!-- Background (Lobby 톤) -->
    <div class="floating-particles" aria-hidden="true">
      <span
        v-for="n in 14"
        :key="n"
        class="particle"
        :style="getParticleStyle(n)"
      />
    </div>

    <div class="bright-background" aria-hidden="true">
      <div class="mesh-gradient"></div>
    </div>

    <!-- Card -->
    <div class="page-center">
      <div class="glass-card">
        <div class="card-head">
          <div class="emoji-icon">🤩</div>

          <div class="system-status">
            <span class="status-icon">✨</span>
            <span class="typing-text">SYSTEM READY · ONBOARDING</span>
          </div>

          <h2 class="card-title">환영합니다, 미래의 챔피언!</h2>
          <p class="card-sub">당신의 피트니스 모험을 시작해볼까요?</p>
        </div>

        <div class="form-area">
          <div class="field">
            <label class="label">성별</label>
            <select
              class="select"
              v-model="profile.gender"
              :class="{ placeholder: !profile.gender }"
            >
              <option :value="null" disabled>성별을 선택해주세요</option>
              <option value="M">남성</option>
              <option value="F">여성</option>
            </select>
          </div>

          <div class="row-2">
            <div class="field">
              <label class="label">신장 (cm)</label>
              <input
                type="number"
                class="input"
                placeholder="0 ~ 300"
                v-model="profile.height"
                min="0"
                max="300"
                step="0.1"
                inputmode="decimal"
                @keydown="blockInvalidNumberKey"
                @input="clampNumber('height')"
              />
              <div class="hint">0 ~ 300 범위만 입력 가능합니다.</div>
            </div>

            <div class="field">
              <label class="label">체중 (kg)</label>
              <input
                type="number"
                class="input"
                placeholder="0 ~ 500"
                v-model="profile.weight"
                min="0"
                max="500"
                step="0.1"
                inputmode="decimal"
                @keydown="blockInvalidNumberKey"
                @input="clampNumber('weight')"
              />
              <div class="hint">0 ~ 500 범위만 입력 가능합니다.</div>
            </div>
          </div>

          <button class="btn-primary" @click="submitProfile">
            ✨ 모험 시작하기! ✨
          </button>

          <div class="foot-note">
            * 비정상 수치 입력 시 서버 오류를 방지하기 위해 프론트에서 제한합니다.
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { reactive } from 'vue';
import { useRouter } from 'vue-router';
import axios from 'axios';
import Swal from 'sweetalert2';

const router = useRouter();

const profile = reactive({
  gender: null,
  height: null,
  weight: null
});

// ✅ 파티클 스타일 (결정론적: index 기반)
const getParticleStyle = (n) => {
  const left = (n * 7) % 100;
  const top = (n * 11) % 100;
  const size = 6 + (n % 6) * 3;           // 6~21
  const dur = 14 + (n % 7) * 3;           // 14~32
  const delay = (n % 8) * 0.6;            // 0~4.2
  const blur = 6 + (n % 5) * 2;           // 6~14
  const opacity = 0.08 + (n % 6) * 0.02;  // 0.08~0.18

  return {
    left: `${left}%`,
    top: `${top}%`,
    width: `${size}px`,
    height: `${size}px`,
    animationDuration: `${dur}s`,
    animationDelay: `${delay}s`,
    filter: `blur(${blur}px)`,
    opacity
  };
};

// ✅ e/E/+/- 입력 차단 (지수표기/음수 방지)
const blockInvalidNumberKey = (e) => {
  if (e.key === 'e' || e.key === 'E' || e.key === '+' || e.key === '-') {
    e.preventDefault();
  }
};

// ✅ 입력 중 0~1000으로 자동 clamp
const clampNumber = (key) => {
  const raw = profile[key];

  // 빈 값은 그대로 둠
  if (raw === '' || raw === null || raw === undefined) return;

  const num = Number(raw);

  // 숫자 아닌 경우 초기화
  if (!Number.isFinite(num)) {
    profile[key] = null;
    return;
  }

  let clamped = num;
  if (clamped < 0) clamped = 0;
  if (clamped > 1000) clamped = 1000;

  profile[key] = clamped;
};

const submitProfile = async () => {
  if (!profile.gender) {
    await Swal.fire({
      icon: 'warning',
      title: '필수 입력',
      text: '성별을 선택해주세요!'
    });
    return;
  }

  if (!profile.height || !profile.weight) {
    await Swal.fire({
      icon: 'warning',
      title: '필수 입력',
      text: '신장과 체중을 모두 입력해주세요!'
    });
    return;
  }

  const h = Number(profile.height);
  const w = Number(profile.weight);

  if (!Number.isFinite(h) || h < 0 || h > 300) {
    await Swal.fire({
      icon: 'warning',
      title: '입력 범위 오류',
      text: '신장은 0 ~ 300 사이로 입력해주세요!'
    });
    return;
  }

  if (!Number.isFinite(w) || w < 0 || w > 500) {
    await Swal.fire({
      icon: 'warning',
      title: '입력 범위 오류',
      text: '체중은 0 ~ 500 사이로 입력해주세요!'
    });
    return;
  }

  try {
    const token = localStorage.getItem('accessToken');

    if (!token) {
      await Swal.fire({
        icon: 'error',
        title: '로그인 필요',
        text: '로그인이 필요합니다.'
      });
      router.replace('/');
      return;
    }

    await axios.post(`${import.meta.env.VITE_API_BASE_URL}/users/me/profile`, profile, {
      headers: { Authorization: `Bearer ${token}` }
    });

    await Swal.fire({
      icon: 'success',
      title: '설정 완료!',
      text: '로비로 이동합니다.',
      timer: 1200,
      showConfirmButton: false
    });

    router.push('/lobby');
  } catch (error) {
    console.error(error);
    await Swal.fire({
      icon: 'error',
      title: '저장 실패',
      text: '정보 저장 중 오류가 발생했습니다. 다시 시도해주세요.'
    });
  }
};

</script>

<style scoped>
@import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@400;700;900&family=Pretendard:wght@300;400;600;700;800&display=swap');

:global(:root) {
  --primary-color: #6a11cb;
  --secondary-color: #2575fc;
  --accent-color: #ff0080;
  --text-color-dark: #151526;
  --glass-bg: rgba(255, 255, 255, 0.22);
  --glass-border: rgba(255, 255, 255, 0.42);
}

.onboarding-wrap {
  min-height: 100vh;
  width: 100%;
  position: relative;
  overflow-x: hidden;
  font-family: 'Pretendard', sans-serif;
  color: var(--text-color-dark);
}

/* Background (Lobby 톤 동일) */
.bright-background {
  position: fixed;
  inset: 0;
  z-index: 0;
  background: linear-gradient(135deg, #f6d365 0%, #fda085 100%);
}

.mesh-gradient {
  position: absolute;
  top: -50%;
  left: -50%;
  width: 200%;
  height: 200%;
  background-image:
    radial-gradient(at 40% 20%, hsla(28, 100%, 74%, 1) 0px, transparent 50%),
    radial-gradient(at 80% 0%, hsla(189, 100%, 56%, 1) 0px, transparent 50%),
    radial-gradient(at 0% 50%, hsla(355, 100%, 93%, 1) 0px, transparent 50%),
    radial-gradient(at 80% 50%, hsla(340, 100%, 76%, 1) 0px, transparent 50%),
    radial-gradient(at 0% 100%, hsla(22, 100%, 77%, 1) 0px, transparent 50%),
    radial-gradient(at 80% 100%, hsla(242, 100%, 70%, 1) 0px, transparent 50%),
    radial-gradient(at 0% 0%, hsla(343, 100%, 76%, 1) 0px, transparent 50%);
  background-size: 150% 150%;
  animation: meshMove 18s ease infinite alternate;
  opacity: 0.85;
  filter: blur(90px);
}
@keyframes meshMove {
  0% { background-position: 0% 0%; }
  100% { background-position: 100% 100%; }
}

/* Particles */
.floating-particles {
  position: fixed;
  inset: 0;
  z-index: 1;
  pointer-events: none;
}
.particle {
  position: absolute;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.9);
  animation-name: floaty;
  animation-timing-function: ease-in-out;
  animation-iteration-count: infinite;
}
@keyframes floaty {
  0%   { transform: translate3d(0, 0, 0) scale(1); }
  50%  { transform: translate3d(0, -18px, 0) scale(1.15); }
  100% { transform: translate3d(0, 0, 0) scale(1); }
}

/* Center layout */
.page-center {
  position: relative;
  z-index: 10;
  min-height: 100vh;
  display: grid;
  place-items: center;
  padding: 18px;
}

/* Glass Card */
.glass-card {
  width: 100%;
  max-width: 520px;
  border-radius: 28px;
  background: var(--glass-bg);
  border: 2px solid var(--glass-border);
  backdrop-filter: blur(28px);
  -webkit-backdrop-filter: blur(28px);
  box-shadow: 0 22px 60px rgba(0, 0, 0, 0.08);
  overflow: hidden;
}

.card-head {
  padding: 22px 22px 10px;
  text-align: center;
}

.emoji-icon {
  font-size: 3.3rem;
  margin-bottom: 10px;
  filter: drop-shadow(0 8px 16px rgba(0,0,0,0.08));
}

/* System pill */
.system-status {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  font-family: 'Orbitron', sans-serif;
  font-weight: 900;
  padding: 8px 16px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.28);
  border: 1px solid rgba(255, 255, 255, 0.4);
  color: var(--primary-color);
}
.status-icon {
  display: inline-block;
  animation: spin 3s linear infinite;
}
@keyframes spin { 100% { transform: rotate(360deg); } }

.card-title {
  margin: 14px 0 6px;
  font-family: 'Orbitron', sans-serif;
  font-weight: 900;
  letter-spacing: 0.4px;
  font-size: 1.55rem;
  color: #111126;
}

.card-sub {
  margin: 0;
  color: rgba(21, 21, 38, 0.72);
  font-weight: 700;
}

/* Form */
.form-area {
  padding: 14px 22px 20px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 14px;
}

.label {
  font-size: 0.82rem;
  letter-spacing: 1px;
  text-transform: uppercase;
  font-weight: 900;
  font-family: 'Orbitron', sans-serif;
  color: rgba(21, 21, 38, 0.7);
}

.row-2 {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

.select,
.input {
  border-radius: 16px;
  padding: 12px 12px;
  border: 1px solid rgba(255, 255, 255, 0.45);
  background: rgba(255, 255, 255, 0.28);
  color: #1b1b2e;
  font-weight: 800;
  outline: none;
  transition: 0.2s ease;
}

.select.placeholder {
  color: rgba(21, 21, 38, 0.45);
  font-weight: 800;
}

.select:focus,
.input:focus {
  border-color: rgba(106, 17, 203, 0.35);
  box-shadow: 0 0 0 4px rgba(106, 17, 203, 0.12);
}

.hint {
  font-size: 0.78rem;
  color: rgba(21, 21, 38, 0.55);
  font-weight: 700;
}

/* Button */
.btn-primary {
  margin-top: 18px;
  width: 100%;
  border-radius: 18px;
  padding: 13px 14px;
  border: 2px solid rgba(255, 255, 255, 0.35);
  cursor: pointer;
  font-weight: 900;
  font-size: 1.02rem;
  color: #fff;
  background: linear-gradient(45deg, var(--secondary-color), var(--primary-color));
  transition: 0.25s ease;
  box-shadow: 0 16px 36px rgba(0,0,0,0.10);
}
.btn-primary:hover {
  transform: translateY(-2px) scale(1.01);
  box-shadow: 0 22px 50px rgba(0,0,0,0.14);
}

.foot-note {
  margin-top: 12px;
  font-size: 0.78rem;
  color: rgba(21, 21, 38, 0.55);
  font-weight: 700;
  text-align: center;
}

/* Responsive */
@media (max-width: 560px) {
  .row-2 { grid-template-columns: 1fr; }
  .glass-card { border-radius: 22px; }
}
</style>
