<template>
  <div class="error-container">
    <div class="floating-particles">
      <span v-for="n in 12" :key="n" class="particle" :style="getParticleStyle(n)"></span>
    </div>

    <div class="bright-background">
      <div class="mesh-gradient"></div>
    </div>

    <div class="error-content">
      <div class="error-code animate-bounce-up">500</div>
      <div class="error-icon animate-float">&#x26A0;&#xFE0F;</div>
      <h2 class="error-title animate-fade-up">SERVER ERROR</h2>
      <p class="error-desc animate-fade-up animate-delay-1">
        서버에 일시적인 문제가 발생했습니다.<br>
        잠시 후 다시 시도하거나, 아래 버튼을 눌러주세요.
      </p>
      <div class="btn-group animate-fade-up animate-delay-2">
        <button class="btn-home" @click="retry">
          <span>&#x1F504;</span> 다시 시도
        </button>
        <button class="btn-home btn-secondary" @click="goHome">
          <span>&#x1F3E0;</span> 홈으로
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { useRouter } from 'vue-router'

const router = useRouter()

const retry = () => {
  window.location.reload()
}

const goHome = () => {
  router.push('/')
}

const getParticleStyle = (n) => {
  const size = Math.random() * 5 + 2
  return {
    left: `${Math.random() * 100}%`,
    top: `${Math.random() * 100}%`,
    width: `${size}px`,
    height: `${size}px`,
    animationDelay: `${Math.random() * 5}s`,
    animationDuration: `${Math.random() * 10 + 10}s`,
    opacity: Math.random() * 0.5 + 0.2
  }
}
</script>

<style scoped>
@import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@400;700;900&display=swap');

.error-container {
  height: 100vh;
  width: 100%;
  display: flex;
  justify-content: center;
  align-items: center;
  position: relative;
  overflow: hidden;
  font-family: 'Pretendard', 'Noto Sans KR', sans-serif;
}

.bright-background {
  position: fixed;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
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
  animation: meshMove 20s ease infinite alternate;
  opacity: 0.8;
  filter: blur(80px);
}

@keyframes meshMove {
  0% { background-position: 0% 0%; }
  100% { background-position: 100% 100%; }
}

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
  from { transform: translateY(0) rotate(0deg); }
  to { transform: translateY(-100vh) rotate(360deg); }
}

.error-content {
  position: relative;
  z-index: 10;
  text-align: center;
  background: rgba(255, 255, 255, 0.25);
  border: 2px solid rgba(255, 255, 255, 0.4);
  backdrop-filter: blur(30px);
  -webkit-backdrop-filter: blur(30px);
  padding: 3.5rem 4rem;
  border-radius: 35px;
  max-width: 520px;
  width: 90%;
  box-shadow: 0 25px 60px rgba(0, 0, 0, 0.08);
}

.error-code {
  font-family: 'Orbitron', sans-serif;
  font-size: 7rem;
  font-weight: 900;
  background: linear-gradient(to right, #ff0080, #ff6b35);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
  line-height: 1;
  margin-bottom: 0.5rem;
}

.error-icon {
  font-size: 3.5rem;
  margin-bottom: 1rem;
}

.error-title {
  font-family: 'Orbitron', sans-serif;
  font-size: 1.5rem;
  font-weight: 800;
  color: #1a1a2e;
  letter-spacing: 2px;
  margin-bottom: 1rem;
}

.error-desc {
  color: #555;
  font-size: 1.05rem;
  line-height: 1.7;
  margin-bottom: 2rem;
  font-weight: 500;
}

.btn-group {
  display: flex;
  gap: 12px;
  justify-content: center;
  flex-wrap: wrap;
}

.btn-home {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  background: white;
  border: 2px solid transparent;
  padding: 14px 28px;
  border-radius: 50px;
  cursor: pointer;
  font-weight: 700;
  color: #1a1a2e;
  font-size: 1.05rem;
  box-shadow: 0 5px 15px rgba(0, 0, 0, 0.08);
  background-image: linear-gradient(white, white), linear-gradient(to right, #ff0080, #ff6b35);
  background-origin: border-box;
  background-clip: padding-box, border-box;
  transition: 0.3s all ease;
}

.btn-secondary {
  background-image: linear-gradient(white, white), linear-gradient(to right, #6a11cb, #2575fc);
}

.btn-home:hover {
  transform: translateY(-3px) scale(1.02);
  box-shadow: 0 10px 25px rgba(106, 17, 203, 0.2);
}

/* Animations */
.animate-bounce-up {
  animation: bounceUp 1s cubic-bezier(0.68, -0.55, 0.265, 1.55) forwards;
}
@keyframes bounceUp {
  from { opacity: 0; transform: translateY(50px) scale(0.8); }
  to { opacity: 1; transform: translateY(0) scale(1); }
}

.animate-float {
  animation: float 3s infinite ease-in-out;
}
@keyframes float {
  0%, 100% { transform: translateY(0); }
  50% { transform: translateY(-15px); }
}

.animate-fade-up {
  animation: fadeUp 0.8s ease-out forwards;
  opacity: 0;
  transform: translateY(30px);
}
@keyframes fadeUp {
  to { opacity: 1; transform: translateY(0); }
}

.animate-delay-1 { animation-delay: 0.2s; }
.animate-delay-2 { animation-delay: 0.4s; }

@media (max-width: 768px) {
  .error-code { font-size: 5rem; }
  .error-title { font-size: 1.2rem; }
  .error-content { padding: 2.5rem 2rem; }
  .btn-group { flex-direction: column; align-items: center; }
}
</style>