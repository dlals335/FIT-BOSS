<template>
  <div class="auth-callback-container">
    <div class="bright-background">
      <div class="mesh-gradient"></div>
    </div>

    <div class="floating-particles">
      <span v-for="n in 10" :key="n" class="particle" :style="getParticleStyle()"></span>
    </div>

    <div class="loading-content animate-fade-in">
      <div class="loader-wrapper mb-4">
        <div class="spinner-ring"></div>
        <div class="spinner-ring-inner"></div>
        <div class="brand-logo">⚡</div>
      </div>

      <h2 class="loading-title mb-2">SYSTEM CONNECTING</h2>
      
      <p class="loading-status">
        <span class="status-text">{{ statusMessage }}</span>
        <span class="dots">
          <span>.</span><span>.</span><span>.</span>
        </span>
      </p>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import axios from 'axios';
import Swal from 'sweetalert2';

const route = useRoute();
const router = useRouter();

const statusMessage = ref('인증 코드를 확인하고 있습니다');

onMounted(async () => {
  const authCode = route.query.code;

  if (!authCode) {
    await Swal.fire({
      icon: 'error',
      title: '잘못된 접근',
      text: '인증 코드가 없습니다. 다시 로그인해주세요.',
      background: '#f8f9fa',
      confirmButtonColor: '#2575fc'
    });
    router.replace('/'); 
    return;
  }

  try {
    statusMessage.value = '서버와 보안 연결을 시도 중입니다';

    const [response] = await Promise.all([
      axios.post(`${import.meta.env.VITE_API_BASE_URL}/auth/google`, { code: authCode }),
      new Promise(resolve => setTimeout(resolve, 800)) 
    ]);

    statusMessage.value = '접속 승인 완료. 프로필을 로드합니다';

    const { access_token, refresh_token, needs_profile_setup } = response.data;
    
    localStorage.setItem('accessToken', access_token);
    localStorage.setItem('refreshToken', refresh_token);

    if (needs_profile_setup) {
      router.replace('/onboarding');
    } else {
      router.replace('/lobby');
    }

  } catch (error) {
    console.error("소셜 로그인 실패:", error);
    await Swal.fire({
      icon: 'error',
      title: '로그인 실패',
      text: '서버 연결에 실패했습니다. 다시 시도해주세요.',
      background: '#f8f9fa',
      confirmButtonColor: '#ff0080'
    });
    router.replace('/'); 
  }
});

const getParticleStyle = () => {
  const size = Math.random() * 6 + 2;
  return {
    left: `${Math.random() * 100}%`,
    top: `${Math.random() * 100}%`,
    width: `${size}px`,
    height: `${size}px`,
    animationDelay: `${Math.random() * 2}s`,
    animationDuration: `${Math.random() * 10 + 10}s`,
    background: `rgba(37, 117, 252, ${Math.random() * 0.3 + 0.2})`
  };
};
</script>

<style scoped>
@import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@400;700;900&family=Pretendard:wght@300;400;600;700;800&display=swap');

/* [수정됨] 공백 제거를 위한 고정 위치 설정 */
.auth-callback-container {
  position: fixed; /* 브라우저 창에 고정 */
  top: 0;
  left: 0;
  width: 100vw;
  height: 100vh;
  margin: 0;
  padding: 0;
  display: flex;
  justify-content: center;
  align-items: center;
  overflow: hidden; /* 스크롤바 제거 */
  background: #f8f9fa;
  font-family: 'Pretendard', sans-serif;
  z-index: 9999; /* 다른 모든 요소보다 위에 표시 */
}

.bright-background {
  position: absolute; top: 0; left: 0; width: 100%; height: 100%; z-index: 0;
  background: linear-gradient(135deg, #a8edea 0%, #fed6e3 100%);
}

.mesh-gradient {
  position: absolute; top: -50%; left: -50%; width: 200%; height: 200%;
  background-image: radial-gradient(at 20% 30%, hsla(210, 100%, 80%, 0.7) 0px, transparent 50%),
                    radial-gradient(at 80% 10%, hsla(280, 100%, 85%, 0.7) 0px, transparent 50%),
                    radial-gradient(at 40% 70%, hsla(340, 100%, 85%, 0.7) 0px, transparent 50%);
  filter: blur(80px);
  animation: meshMove 20s ease infinite alternate;
}

@keyframes meshMove {
  0% { transform: translate(0, 0); }
  100% { transform: translate(-20px, -20px); }
}

.loading-content {
  position: relative;
  z-index: 10;
  text-align: center;
  padding: 3rem;
  background: rgba(255, 255, 255, 0.6);
  backdrop-filter: blur(20px);
  border-radius: 30px;
  box-shadow: 0 10px 40px rgba(0, 0, 0, 0.1);
  border: 1px solid rgba(255, 255, 255, 0.8);
  min-width: 320px;
}

.loader-wrapper {
  position: relative;
  width: 100px;
  height: 100px;
  margin: 0 auto;
  display: flex;
  justify-content: center;
  align-items: center;
}

.spinner-ring {
  position: absolute;
  width: 100%;
  height: 100%;
  border-radius: 50%;
  border: 4px solid transparent;
  border-top-color: #2575fc;
  border-right-color: #6a11cb;
  animation: spin 1.5s linear infinite;
}

.spinner-ring-inner {
  position: absolute;
  width: 70%;
  height: 70%;
  border-radius: 50%;
  border: 4px solid transparent;
  border-bottom-color: #ff0080;
  border-left-color: #ff416c;
  animation: spin-reverse 1.2s linear infinite;
}

.brand-logo {
  font-size: 2rem;
  animation: pulse 1s ease-in-out infinite alternate;
  filter: drop-shadow(0 0 10px rgba(255, 200, 0, 0.6));
}

.loading-title {
  font-family: 'Orbitron', sans-serif;
  font-weight: 700;
  font-size: 1.5rem;
  background: linear-gradient(45deg, #1a1a2e, #2575fc);
  -webkit-background-clip: text;
  background-clip: text;
  -webkit-text-fill-color: transparent;
  letter-spacing: 2px;
}

.loading-status {
  font-size: 0.95rem;
  color: #666;
  font-weight: 500;
}

.status-text {
  font-weight: 600;
  color: #2575fc;
}

.dots span {
  animation: blink 1.4s infinite both;
  font-weight: 900;
  color: #2575fc;
}
.dots span:nth-child(2) { animation-delay: 0.2s; }
.dots span:nth-child(3) { animation-delay: 0.4s; }

@keyframes spin { 0% { transform: rotate(0deg); } 100% { transform: rotate(360deg); } }
@keyframes spin-reverse { 0% { transform: rotate(0deg); } 100% { transform: rotate(-360deg); } }
@keyframes pulse { 0% { transform: scale(1); opacity: 0.8; } 100% { transform: scale(1.1); opacity: 1; } }
@keyframes blink { 0% { opacity: 0.2; } 20% { opacity: 1; } 100% { opacity: 0.2; } }
@keyframes fadeIn { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: translateY(0); } }

.animate-fade-in {
  animation: fadeIn 0.8s cubic-bezier(0.2, 0.8, 0.2, 1);
}

.floating-particles {
  position: absolute; top: 0; left: 0; width: 100%; height: 100%; pointer-events: none; z-index: 1;
}
.particle {
  position: absolute; border-radius: 50%; opacity: 0.6;
  animation: floatUp linear infinite;
}
@keyframes floatUp {
  0% { transform: translateY(0) rotate(0deg); opacity: 0; }
  20% { opacity: 0.6; }
  80% { opacity: 0.6; }
  100% { transform: translateY(-100vh) rotate(360deg); opacity: 0; }
}
</style>