<template>
  <div class="login-container">

    <div class="floating-particles">
      <span v-for="n in 15" :key="n" class="particle" :style="getParticleStyle(n)"></span>
    </div>

    <div class="bright-background">
      <div class="mesh-gradient"></div>
    </div>

    <div class="scroll-sections">

      <section class="section intro-section">
        <div class="intro-content">
          <div class="system-status animate-pop-in">
            <span class="status-icon">✨</span>
            <span class="typing-text">{{ typingText }}</span>
          </div>
          <div class="logo-wrapper animate-bounce-up">
            <img class="fitboss-logo animate-pulse" src="/src/assets/logo.png" alt="FIT-BOSS" />
          </div>
          <p class="sub-title animate-fade-up animate-delay-1">
            <span class="highlight">LEVEL UP</span> YOUR REAL LIFE
          </p>
          <div class="scroll-indicator animate-fade-up animate-delay-2">
            <p>SCROLL TO START ADVENTURE</p>
            <div class="arrow-down">↓</div>
          </div>
        </div>
      </section>

      <section class="section feature-section">
        <div class="feature-container">
          <h2 class="section-title animate-fade-up">GAME FEATURES</h2>

          <div class="cards-wrapper">
            <div class="feature-card card-1 animate-pop-in animate-delay-1">
              <div class="card-inner">
                <div class="icon-wrapper">
                  <span class="icon">📊</span>
                </div>
                <h3>Data Sync</h3>
                <p>현실의 운동 데이터를<br>실시간으로 동기화하세요.</p>
              </div>
            </div>
            <div class="feature-card card-2 animate-pop-in animate-delay-2">
              <div class="card-inner">
                <div class="icon-wrapper">
                  <span class="icon">⚔️</span>
                </div>
                <h3>Boss Raid</h3>
                <p>동료들과 함께<br>거대 보스를 공략하세요.</p>
              </div>
            </div>
            <div class="feature-card card-3 animate-pop-in animate-delay-3">
              <div class="card-inner">
                <div class="icon-wrapper">
                  <span class="icon">🏆</span>
                </div>
                <h3>Ranking</h3>
                <p>최고의 플레이어가 되어<br>명예의 전당에 오르세요.</p>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section class="section login-section">
        <div class="glass-card animate-scale-up">
          <div class="card-header">
            <div class="login-icon-box animate-float">🎮</div>
            <h2>PLAYER LOGIN</h2>
            <p>모험을 시작할 준비가 되셨나요?<br>지금 바로 접속하여 여정을 시작하세요!</p>
          </div>

          <button @click="handleGoogleLogin" class="btn-google-premium animate-pulse-soft">
            <div class="icon-wrapper">
              <img
                src="data:image/jpeg;base64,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"
                alt="G" width="24" />
            </div>
            <span class="btn-text">Google 계정으로 시작하기</span>
          </button>


        </div>
      </section>

    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from 'vue';

const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID;
const REDIRECT_URI = import.meta.env.VITE_GOOGLE_REDIRECT_URI;

const handleGoogleLogin = () => {
  const googleAuthUrl = `https://accounts.google.com/o/oauth2/v2/auth?client_id=${GOOGLE_CLIENT_ID}&redirect_uri=${REDIRECT_URI}&response_type=code&scope=email profile`;
  window.location.href = googleAuthUrl;
};

const typingText = ref('');
const fullText = "SYSTEM READY! WELCOME, NEW CHALLENGER!";
let i = 0;
let typingTimerId = null;

const typeWriter = () => {
  if (i < fullText.length) {
    typingText.value += fullText.charAt(i);
    i++;
    typingTimerId = setTimeout(typeWriter, 40);
  }
};

// 파티클 스타일 랜덤 생성 함수
const getParticleStyle = (n) => {
  const size = Math.random() * 5 + 2;
  return {
    left: `${Math.random() * 100}%`,
    top: `${Math.random() * 100}%`,
    width: `${size}px`,
    height: `${size}px`,
    animationDelay: `${Math.random() * 5}s`,
    animationDuration: `${Math.random() * 10 + 10}s`,
    opacity: Math.random() * 0.5 + 0.2
  };
};

onMounted(() => {
  typeWriter();
});

onUnmounted(() => {
  if (typingTimerId) clearTimeout(typingTimerId);
});
</script>

<style scoped>
/* 구글 폰트 */
@import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@400;700;900&family=Pretendard:wght@300;400;600;700;800&display=swap');

/* CSS 변수 - 밝고 화사한 컬러 팔레트 */
:root {
  --primary-color: #6a11cb;
  --secondary-color: #2575fc;
  --accent-color: #ff0080;
  --text-color-dark: #1a1a2e;
  --text-color-light: #ffffff;
  --bg-gradient-1: #ff9a9e;
  --bg-gradient-2: #fad0c4;
  --bg-gradient-3: #fad0c4;
  --glass-bg: rgba(255, 255, 255, 0.25);
  --glass-border: rgba(255, 255, 255, 0.4);
}

/* 전체 컨테이너 */
.login-container {
  height: 100vh;
  width: 100%;
  overflow-y: scroll;
  scroll-snap-type: y mandatory;
  position: relative;
  background: var(--bg-gradient-1);
  /* 폴백 배경색 */
  color: var(--text-color-dark);
  font-family: 'Pretendard', sans-serif;
  overflow-x: hidden;
}

/* 🌈 밝고 화사한 메쉬 그라디언트 배경 */
.bright-background {
  position: fixed;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  z-index: 0;
  background: linear-gradient(135deg, #f6d365 0%, #fda085 100%);
  /* 폴백 */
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
  animation: meshMove 20s ease infinite alternate;
  opacity: 0.8;
  filter: blur(80px);
}

@keyframes meshMove {
  0% {
    background-position: 0% 0%;
  }

  100% {
    background-position: 100% 100%;
  }
}

/* ✨ 부유 입자 효과 */
.floating-particles {
  position: fixed;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  z-index: 1;
  pointer-events: none;
}

.particle {
  position: absolute;
  background: white;
  border-radius: 50%;
  box-shadow: 0 0 10px 2px rgba(255, 255, 255, 0.4);
  animation: floatParticle linear infinite;
}

@keyframes floatParticle {
  from {
    transform: translateY(0) rotate(0deg);
  }

  to {
    transform: translateY(-100vh) rotate(360deg);
  }
}

/* ✨ 섹션 공통 */
.section {
  height: 100vh;
  width: 100%;
  scroll-snap-align: start;
  display: flex;
  justify-content: center;
  align-items: center;
  position: relative;
  z-index: 10;
  padding: 0 20px;
  box-sizing: border-box;
}

/* [SECTION 1] 인트로 */
.intro-content {
  text-align: center;
}

.system-status {
  font-family: 'Orbitron', sans-serif;
  color: var(--primary-color);
  font-size: 1rem;
  margin-bottom: 25px;
  display: inline-flex;
  align-items: center;
  gap: 10px;
  background: rgba(255, 255, 255, 0.3);
  padding: 8px 20px;
  border-radius: 50px;
  border: 2px solid rgba(255, 255, 255, 0.5);
  box-shadow: 0 5px 15px rgba(0, 0, 0, 0.05);
  font-weight: 700;
}

.status-icon {
  animation: spin 3s linear infinite;
  display: inline-block;
}

@keyframes spin {
  100% {
    transform: rotate(360deg);
  }
}

/* 로고 및 애니메이션 */
.logo-wrapper {
  margin-bottom: 1rem;
}

.shimmer-logo {
  font-family: 'Orbitron', sans-serif;
  font-size: 7rem;
  font-weight: 900;
  position: relative;
  /* ✅ 수정됨: 텍스트를 투명에서 흰색으로 변경하여 무조건 보이게 함 */
  color: var(--text-color-light);
  /* 기존에 있던 background-clip 관련 속성은 삭제합니다. */
  letter-spacing: -3px;
  margin: 0;
  /* 가독성을 높이기 위한 그림자 추가 */
  text-shadow: 0 2px 10px rgba(106, 17, 203, 0.4);
  filter: drop-shadow(0 5px 15px rgba(106, 17, 203, 0.3));
}

/* ✅ 추가됨: 로고 위로 빛이 지나가는 애니메이션을 위한 가상 요소 */
.shimmer-logo::after {
  content: attr(data-text);
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  /* 흰색 빛이 지나가는 그라데이션 */
  background: linear-gradient(90deg,
      transparent 0%,
      rgba(255, 255, 255, 0.8) 50%,
      transparent 100%);
  background-size: 200% auto;
  /* 텍스트 모양대로 잘라냄 */
  -webkit-background-clip: text;
  background-clip: text;
  /* 빛 효과만 남기고 텍스트 색상은 투명하게 */
  color: transparent;
  /* 애니메이션 적용 */
  animation: shimmer 3s linear infinite;
}

@keyframes shimmer {
  to {
    background-position: 200% center;
  }
}

.animate-bounce-up {
  animation: bounceUp 1s cubic-bezier(0.68, -0.55, 0.265, 1.55) forwards;
}

@keyframes bounceUp {
  from {
    opacity: 0;
    transform: translateY(50px) scale(0.8);
  }

  to {
    opacity: 1;
    transform: translateY(0) scale(1);
  }
}

.animate-pulse {
  animation: pulse 2s infinite;
}

@keyframes pulse {

  0%,
  100% {
    transform: scale(1);
  }

  50% {
    transform: scale(1.02);
  }
}

.sub-title {
  font-size: 1.8rem;
  letter-spacing: 4px;
  color: var(--text-color-dark);
  margin-top: 15px;
  font-weight: 600;
  opacity: 0.8;
}

.highlight {
  color: var(--accent-color);
  font-weight: 800;
  position: relative;
  display: inline-block;
}

.highlight::after {
  content: '';
  position: absolute;
  bottom: 5px;
  left: 0;
  width: 100%;
  height: 8px;
  background: rgba(255, 0, 128, 0.2);
  z-index: -1;
  border-radius: 4px;
}

.scroll-indicator {
  margin-top: 80px;
  animation: bounce 2s infinite;
  color: var(--text-color-dark);
  font-weight: 600;
  font-family: 'Orbitron', sans-serif;
  letter-spacing: 2px;
  font-size: 0.9rem;
}

.arrow-down {
  font-size: 1.5rem;
  margin-top: 10px;
  color: var(--primary-color);
}

/* [SECTION 2] 게임 특징 */
.feature-container {
  width: 90%;
  max-width: 1400px;
  height: 80vh;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
}

.section-title {
  font-family: 'Orbitron', sans-serif;
  font-size: 3rem;
  text-shadow: 0 5px 15px rgba(0, 0, 0, 0.1);
  margin-bottom: 3.5rem;
  letter-spacing: 3px;
  text-align: center;
  color: var(--text-color-dark);
  background: linear-gradient(to right, var(--primary-color), var(--accent-color));
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
  font-weight: 900;
}

.cards-wrapper {
  display: flex;
  gap: 30px;
  width: 100%;
  height: 100%;
  justify-content: center;
  align-items: stretch;
}

.feature-card {
  flex: 1;
  background: var(--glass-bg);
  border: 2px solid var(--glass-border);
  border-radius: 30px;
  backdrop-filter: blur(25px);
  -webkit-backdrop-filter: blur(25px);
  transition: all 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275);
  display: flex;
  justify-content: center;
  align-items: center;
  position: relative;
  overflow: hidden;
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.05);
}

.card-inner {
  padding: 40px;
  text-align: center;
}

.feature-card:hover {
  transform: translateY(-15px) scale(1.03);
  background: rgba(255, 255, 255, 0.4);
  border-color: var(--accent-color);
  box-shadow: 0 20px 50px rgba(106, 17, 203, 0.2), 0 0 30px rgba(255, 0, 128, 0.1);
}


.feature-card .icon {
  font-size: 4rem;
  filter: drop-shadow(0 5px 10px rgba(0, 0, 0, 0.1));
}

.feature-card h3 {
  font-family: 'Orbitron';
  font-size: 2rem;
  margin-bottom: 15px;
  color: var(--text-color-dark);
  font-weight: 800;
}

.feature-card p {
  font-size: 1.2rem;
  color: #555;
  line-height: 1.7;
  font-weight: 500;
}

/* [SECTION 3] 로그인 */
.glass-card {
  background: var(--glass-bg);
  border: 2px solid var(--glass-border);
  backdrop-filter: blur(30px);
  -webkit-backdrop-filter: blur(30px);
  padding: 4rem;
  border-radius: 35px;
  text-align: center;
  max-width: 500px;
  width: 90%;
  box-shadow: 0 25px 60px rgba(0, 0, 0, 0.08);
}

.login-icon-box {
  font-size: 4rem;
  margin-bottom: 20px;
  animation: float 3s infinite ease-in-out;
  filter: drop-shadow(0 5px 10px rgba(0, 0, 0, 0.1));
}

.card-header h2 {
  font-family: 'Orbitron';
  letter-spacing: 1px;
  color: var(--text-color-dark);
  font-size: 2.2rem;
  font-weight: 800;
}

.card-header p {
  color: #666;
  margin-bottom: 40px;
  font-size: 1.1rem;
  line-height: 1.6;
}

.btn-google-premium {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  width: 100%;
  background: white;
  border: 2px solid transparent;
  padding: 12px;
  border-radius: 50px;
  cursor: pointer;
  transition: 0.3s all ease;
  font-weight: 700;
  color: var(--text-color-dark);
  font-size: 1.2rem;
  box-shadow: 0 5px 15px rgba(0, 0, 0, 0.08);
  background-image: linear-gradient(white, white), linear-gradient(to right, var(--primary-color), var(--accent-color));
  background-origin: border-box;
  background-clip: padding-box, border-box;
}

.btn-google-premium:hover {
  transform: translateY(-3px) scale(1.02);
  box-shadow: 0 10px 25px rgba(106, 17, 203, 0.2);
}

.animate-pulse-soft {
  animation: pulseSoft 2s infinite;
}

@keyframes pulseSoft {

  0%,
  100% {
    box-shadow: 0 5px 15px rgba(0, 0, 0, 0.08);
  }

  50% {
    box-shadow: 0 5px 25px rgba(106, 17, 203, 0.15);
  }
}

.icon-wrapper {
  display: flex;
  /* ✅ 내부 이미지 수직 정렬을 위해 flex 추가 */
  align-items: center;
  /* ✅ 이미지 수직 중앙 정렬 */
  justify-content: center;
}

.card-footer {
  margin-top: 35px;
  font-size: 0.95rem;
  color: var(--primary-color);
  font-weight: 600;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  background: rgba(255, 255, 255, 0.4);
  padding: 10px 20px;
  border-radius: 20px;
}

.pulse-dot {
  width: 10px;
  height: 10px;
  background: #28a745;
  border-radius: 50%;
  animation: blink 1.5s infinite;
  box-shadow: 0 0 10px #28a745;
}

/* 공통 애니메이션 */
@keyframes blink {

  0%,
  100% {
    opacity: 1;
    transform: scale(1);
  }

  50% {
    opacity: 0.5;
    transform: scale(0.8);
  }
}

@keyframes float {

  0%,
  100% {
    transform: translateY(0);
  }

  50% {
    transform: translateY(-15px);
  }
}

@keyframes bounce {

  0%,
  100% {
    transform: translateY(0);
  }

  50% {
    transform: translateY(15px);
  }
}

.animate-pop-in {
  animation: popIn 0.8s cubic-bezier(0.34, 1.56, 0.64, 1) forwards;
  opacity: 0;
  transform: scale(0.8);
}

@keyframes popIn {
  to {
    opacity: 1;
    transform: scale(1);
  }
}

.animate-fade-up {
  animation: fadeUp 0.8s ease-out forwards;
  opacity: 0;
  transform: translateY(30px);
}

@keyframes fadeUp {
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.animate-scale-up {
  animation: scaleUp 0.8s ease-out forwards;
  opacity: 0;
  transform: scale(0.9);
}

@keyframes scaleUp {
  to {
    opacity: 1;
    transform: scale(1);
  }
}

.animate-delay-1 {
  animation-delay: 0.2s;
}

.animate-delay-2 {
  animation-delay: 0.4s;
}

.animate-delay-3 {
  animation-delay: 0.6s;
}

/* 반응형 */
@media (max-width: 1024px) {
  .cards-wrapper {
    flex-direction: column;
    height: auto;
    gap: 20px;
  }

  .feature-card {
    width: 100%;
    height: auto;
    flex: none;
    padding: 40px 20px;
  }

  .card-inner {
    padding: 0;
  }

  .feature-container {
    height: auto;
    padding: 60px 0;
  }
}

@media (max-width: 768px) {
  .shimmer-logo {
    font-size: 4.5rem;
  }

  .section-title {
    font-size: 2.5rem;
  }

  .sub-title {
    font-size: 1.3rem;
  }

  .intro-content {
    padding: 0 20px;
  }
}
.fitboss-logo {
  display: block;
  width: min(560px, 92vw);
  height: auto;
  margin: 0 auto;
  filter: drop-shadow(0 2px 10px rgba(106, 17, 203, 0.25));
}
@media (max-width: 768px) {
  .fitboss-logo {
    width: min(380px, 92vw);
  }
}

</style>