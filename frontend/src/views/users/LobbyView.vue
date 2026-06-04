<template>
  <div class="lobby-wrap">
    <div class="floating-particles">
      <span
        v-for="n in 14"
        :key="n"
        class="particle"
        :style="getParticleStyle(n)"
      ></span>
    </div>
    <div class="bright-background">
      <div class="mesh-gradient"></div>
    </div>

    <header class="topbar">
      <div class="brand">
        <img :src="brandLogo" alt="FIT-BOSS" class="brand-logo" />
      </div>

      <div class="topbar-right">
        <div class="user-pill">
          <span class="user-icon">👤</span>
          <span class="user-name">{{ userName }}</span>
          <span class="user-suffix">님</span>
        </div>

        <button class="btn-outline" @click="handleLogout">로그아웃</button>
      </div>
    </header>

    <main class="content">
      <section class="hero glass">
        <div class="hero-left">
          <div class="system-status">
            <span class="status-icon">✨</span>
            <span class="typing-text">{{ typingText }}</span>
          </div>

          <h1 class="hero-title">
            <span class="shimmer" data-text="READY TO PLAY?"
              >READY TO PLAY?</span
            >
          </h1>

          <p class="hero-sub">
            오늘도 현실 운동으로 보스를 무너뜨릴 준비가 되셨나요?
          </p>

          <div class="hero-meta">
            <div class="meta-card">
              <small>누적 칼로리</small>
              <strong>{{ totalKcal }}Kcal</strong>
            </div>
            <div class="meta-card">
              <small>누적 운동 시간</small>
              <strong>{{ formattedPlayTime }}</strong>
            </div>
          </div>
        </div>

        <div class="hero-right">
          <div class="hero-tip">
            <div class="tip-icon">🧭</div>
            <div class="tip-text">
              <div class="tip-title">빠른 시작 안내</div>
              <div class="tip-desc">
                <b>게임모드</b>는 PC 클라이언트로 실행됩니다.<br />
                <b>Muscle Sync</b>로 정확도를 먼저 올려보세요.
              </div>
            </div>
          </div>

          <div class="hero-actions">
            <button
              class="btn-primary w-100"
              @click="router.push('/muscle-sync')"
            >
              <span class="btn-ico">🧠</span>
              <span>Muscle Sync (신호 동기화)</span>
            </button>
          </div>
        </div>
      </section>

      <section class="grid">
        <article class="mode-card glass card-danger" @click="startGame">
          <div class="card-head">
            <span class="badge badge-danger">GAME MODE</span>
            <span class="card-icon">
              <span
                v-if="isLoading"
                class="spinner"
                aria-label="loading"
              ></span>
              <span v-else>⚔️</span>
            </span>
          </div>
          <h2 class="card-title">게임모드</h2>
          <p class="card-desc">
            {{
              isLoading
                ? "게임 실행 준비 중..."
                : "클릭하여 게임 시작 (PC 클라이언트)"
            }}
          </p>

          <div class="card-foot mt-3">
            <button class="btn-download-sm" @click.stop="downloadLauncher">
              📥 런처 다운로드 (미설치 시)
            </button>
            <span class="arrow">→</span>
          </div>
        </article>

        <article
          class="mode-card glass card-mint"
          @click="startPersonalFitness"
        >
          <div class="card-head">
            <span class="badge badge-mint">SOLO TRAINING</span>
            <span class="card-icon">🏋️</span>
          </div>
          <h2 class="card-title">개인 피트니스 모드</h2>
          <p class="card-desc">혼자 운동 루틴을 수행하고 기록을 쌓아보세요.</p>
          <!-- <div class="card-foot">
            <span class="pill">Coming soon</span>
            <span class="arrow">→</span>
          </div> -->
        </article>

        <article
          class="mode-card glass card-gold"
          @click="router.push('/rank')"
        >
          <div class="card-head">
            <span class="badge badge-gold">RANKING</span>
            <span class="card-icon">🏆</span>
          </div>
          <h2 class="card-title">Ranking</h2>
          <p class="card-desc">전체 랭킹을 확인하고 상위권에 도전해 보세요.</p>
        </article>

        <article class="mode-card glass card-green" @click="goToMyPage">
          <div class="card-head">
            <span class="badge badge-green">MY PAGE</span>
            <span class="card-icon">📈</span>
          </div>
          <h2 class="card-title">My Log / Status</h2>
          <p class="card-desc">
            내 기록 및 상태를 확인하고 변화 추이를 살펴보세요.
          </p>
        </article>
      </section>

      <footer class="footer">
        <span class="footer-dot"></span>
        <span class="footer-text">SYSTEM ONLINE · READY</span>
      </footer>
    </main>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from "vue";
import { useRouter } from "vue-router";
import axios from "axios";
import brandLogo from "/src/assets/logo.png";
import Swal from "sweetalert2";
import { computed } from "vue";

const router = useRouter();

const userName = ref("Player");
const myUserId = ref(null);
const isLoading = ref(false);
const selectedBossId = ref(1);
const selectedSportsId = ref(1);

// 통계 데이터
const totalKcal = ref(0);
const totalPlayTime = ref(0);

// 플레이 시간 포맷팅 (Computed)
// 60분 미만 -> 분 단위 표시 (예: 45m)
// 60분 이상 -> 1시간 단위 표시 + 10분 단위 절삭 (예: 1h 10m, 1h 20m)
const formattedPlayTime = computed(() => {
    const totalSeconds = totalPlayTime.value;
    const totalMinutes = Math.floor(totalSeconds / 60);

    if (totalMinutes < 60) {
        return `${totalMinutes}분`;
    } else {
        const hours = Math.floor(totalMinutes / 60);
        const remainingMinutes = totalMinutes % 60;
        const roundedMinutes = Math.floor(remainingMinutes / 10) * 10;
        
        if (roundedMinutes === 0) {
            return `${hours}시간`;
        } else {
            return `${hours}시간 ${roundedMinutes}분`;
        }
    }
});

// 로컬/배포 환경변수
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL;

// 타이핑 텍스트
const typingText = ref("");
const fullText = "SYSTEM READY! WELCOME BACK, CHALLENGER!";
let i = 0;
let typingTimerId = null;

const typeWriter = () => {
  if (i < fullText.length) {
    typingText.value += fullText.charAt(i);
    i++;
    typingTimerId = setTimeout(typeWriter, 35);
  }
};

// 파티클 스타일
const getParticleStyle = () => {
  const size = Math.random() * 5 + 2;
  return {
    left: `${Math.random() * 100}%`,
    top: `${Math.random() * 100}%`,
    width: `${size}px`,
    height: `${size}px`,
    animationDelay: `${Math.random() * 5}s`,
    animationDuration: `${Math.random() * 10 + 10}s`,
    opacity: Math.random() * 0.5 + 0.15,
  };
};

let gameTimerId = null;

// 로그아웃 처리
const handleLogout = () => {
  localStorage.removeItem("accessToken");
  localStorage.removeItem("refreshToken");
  router.replace("/");
};

// [수정됨] 게임 시작 (자동 감지 로직 제거)
const startGame = async () => {
  console.log("%c[GameStart] 함수 시작", "color: lime; font-weight: bold;");

  if (isLoading.value) return;
  isLoading.value = true;

  // 1. 토큰 확인
  const token = localStorage.getItem("accessToken");
  if (!token) {
    Swal.fire({
      icon: "warning",
      title: "로그인 필요",
      text: "로그인 후 이용해주세요!",
    });
    handleLogout(); // 세션 없음 -> 홈으로
    return;
  }

  // 2. 유저 ID 확인
  if (!myUserId.value) {
    Swal.fire({
      icon: "error",
      title: "오류",
      text: "유저 정보를 불러오는 중입니다. 잠시 후 다시 시도해주세요.",
    });
    isLoading.value = false;
    return;
  }

  try {
    // 3. 게임 세션 생성 요청
    const requestBody = {
      user_id: myUserId.value,
      boss_id: selectedBossId.value,
      sports_id: selectedSportsId.value,
    };
    console.log('[GameStart] 요청 바디:', requestBody);

    await axios.post(`${API_BASE_URL}/game/start`, requestBody, {
      headers: { Authorization: `Bearer ${token}` },
    });

    // 4. 딥링크 생성 (Redis 연결 정보 포함 → Unity가 Pub/Sub 구독)
    const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || '';
    // 배포: API URL에서 호스트 추출 (예: https://i14e102.p.ssafy.io → i14e102.p.ssafy.io)
    // 로컬: localhost
    let redisHost = '127.0.0.1';
    try {
      const urlObj = new URL(apiBaseUrl);
      if (urlObj.hostname !== 'localhost' && urlObj.hostname !== '127.0.0.1') {
        redisHost = urlObj.hostname;
      }
    } catch (e) { /* 기본값 유지 */ }
    const redisAddr = `${redisHost}:6379`;
    const channel = `exercise:session:${myUserId.value}`;
    const deepLink = `fitboss://start?token=${token}&userId=${myUserId.value}&redisAddr=${encodeURIComponent(redisAddr)}&channel=${encodeURIComponent(channel)}`;
    console.log(`[DeepLink] 실행 시도: ${deepLink}`);

    // 5. PC 프로그램 실행 (설치되어 있다면 실행됨)
    window.location.href = deepLink;

    // 실행 시도 후 로딩 상태 해제 (자동 감지 로직 제거됨)
    gameTimerId = setTimeout(() => {
      isLoading.value = false;
    }, 1000);
  } catch (error) {
    console.error("[GameStart] 실행 중 오류:", error);
    isLoading.value = false;
  }
};

// [추가됨] 런처 다운로드 함수
const downloadLauncher = () => {
  // 실제 파일 경로로 수정 필요
  window.location.href = "https://i14e102.p.ssafy.io/download/FitBoss_SetUp_2.0.exe";
  // window.location.href = "http://localhost:5173/download/FitBoss.exe";
};

// 개인 피트니스 모드 시작 - 운동 선택 페이지로 이동
const startPersonalFitness = () => {
  router.push("/exercise-select");
};

// 마이페이지 이동
const goToMyPage = () => {
  router.push("/mypage");
};

// 초기 로드 및 세션 체크
onMounted(async () => {
  typeWriter();

  const token = localStorage.getItem("accessToken");
  if (!token) {
    await Swal.fire({
      icon: "warning",
      title: "로그인 필요",
      text: "로그인 후 이용해주세요!",
    });
    router.replace("/");
    return;
  }

  try {
    // 프로필 요청으로 토큰 유효성 검사
    const res = await axios.get(`${API_BASE_URL}/users/me/profile`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    userName.value = res.data.user_name || "Player";
    myUserId.value = res.data.user_id;

    // 통계 데이터 적용 (없으면 0)
    totalKcal.value = res.data.total_calories || 0;
    totalPlayTime.value = res.data.total_play_time || 0;

  } catch (e) {
    console.error("유저 정보 로드 실패", e);

    // [수정됨] 401 Unauthorized (세션 만료) 발생 시 강제 로그아웃
    if (e.response && e.response.status === 401) {
      await Swal.fire({
        icon: "warning",
        title: "세션 만료",
        text: "로그인 시간이 만료되었습니다. 다시 로그인해주세요.",
        timer: 3000,
        showConfirmButton: false,
      });
      handleLogout(); // 로그아웃 및 홈으로 이동
    }
  }
});

onUnmounted(() => {
  if (typingTimerId) clearTimeout(typingTimerId);
  if (gameTimerId) clearTimeout(gameTimerId);
});
</script>

<style scoped>
@import url("https://fonts.googleapis.com/css2?family=Orbitron:wght@400;700;900&family=Pretendard:wght@300;400;600;700;800&display=swap");

:global(:root) {
  --primary-color: #6a11cb;
  --secondary-color: #2575fc;
  --accent-color: #ff0080;
  --text-color-dark: #151526;
  --text-color-light: #ffffff;
  --glass-bg: rgba(255, 255, 255, 0.22);
  --glass-border: rgba(255, 255, 255, 0.42);
}

.lobby-wrap {
  min-height: 100vh;
  width: 100%;
  position: relative;
  overflow-x: hidden;
  font-family: "Pretendard", sans-serif;
  color: var(--text-color-dark);
}

/* Background */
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
  0% {
    background-position: 0% 0%;
  }
  100% {
    background-position: 100% 100%;
  }
}

.floating-particles {
  position: fixed;
  inset: 0;
  z-index: 1;
  pointer-events: none;
}

.particle {
  position: absolute;
  background: white;
  border-radius: 50%;
  box-shadow: 0 0 10px 2px rgba(255, 255, 255, 0.35);
  animation: floatParticle linear infinite;
}

@keyframes floatParticle {
  from {
    transform: translateY(0) rotate(0deg);
  }
  to {
    transform: translateY(-110vh) rotate(360deg);
  }
}

/* Topbar */
.topbar {
  position: sticky;
  top: 0;
  z-index: 20;
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 18px 22px;
  backdrop-filter: blur(16px);
  -webkit-backdrop-filter: blur(16px);
  background: rgba(255, 255, 255, 0.18);
  border-bottom: 1px solid rgba(255, 255, 255, 0.35);
}

.brand {
  display: flex;
  align-items: center;
  gap: 20px;
  cursor: pointer;
  user-select: none;
}

.brand-logo {
  height: 50px;
  width: auto;
  display: block;
  object-fit: contain;
  filter: drop-shadow(0 2px 10px rgba(106, 17, 203, 0.35));
}

.topbar-right {
  display: flex;
  gap: 10px;
  align-items: center;
}

.user-pill {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 8px 14px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.22);
  border: 1px solid rgba(255, 255, 255, 0.35);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  color: #1b1b2e;
  font-weight: 700;
}

.user-name {
  font-weight: 900;
}
.user-suffix {
  opacity: 0.8;
  font-weight: 700;
}

.btn-outline {
  padding: 9px 14px;
  border-radius: 999px;
  border: 2px solid rgba(255, 255, 255, 0.55);
  background: rgba(255, 255, 255, 0.12);
  color: #ffffff;
  font-weight: 800;
  cursor: pointer;
  transition: 0.25s ease;
}

.btn-outline:hover {
  transform: translateY(-2px);
  background: rgba(255, 255, 255, 0.2);
}

/* Content */
.content {
  position: relative;
  z-index: 10;
  padding: 18px 18px 28px;
  max-width: 1200px;
  margin: 0 auto;
}

.glass {
  background: var(--glass-bg);
  border: 2px solid var(--glass-border);
  border-radius: 28px;
  backdrop-filter: blur(28px);
  -webkit-backdrop-filter: blur(28px);
  box-shadow: 0 22px 60px rgba(0, 0, 0, 0.08);
}

/* Hero */
.hero {
  display: grid;
  grid-template-columns: 1.25fr 0.75fr;
  gap: 18px;
  padding: 22px;
  margin-top: 10px;
}

.system-status {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  font-family: "Orbitron", sans-serif;
  font-weight: 800;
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

@keyframes spin {
  100% {
    transform: rotate(360deg);
  }
}

.hero-title {
  margin: 14px 0 6px;
  font-family: "Orbitron", sans-serif;
  font-size: 2.6rem;
  line-height: 1.08;
  color: #fff;
  text-shadow: 0 6px 18px rgba(106, 17, 203, 0.25);
}

.shimmer {
  position: relative;
  display: inline-block;
  color: #ffffff;
  letter-spacing: -1px;
}

.shimmer::after {
  content: attr(data-text);
  position: absolute;
  inset: 0;
  background: linear-gradient(
    90deg,
    transparent 0%,
    rgba(255, 255, 255, 0.85) 50%,
    transparent 100%
  );
  background-size: 200% auto;
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
  animation: shimmer 2.6s linear infinite;
}

@keyframes shimmer {
  to {
    background-position: 200% center;
  }
}

.hero-sub {
  margin: 0;
  color: rgba(21, 21, 38, 0.72);
  font-weight: 700;
  font-size: 1.05rem;
}

.hero-meta {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
  margin-top: 14px;
}

.meta-card {
  background: rgba(255, 255, 255, 0.28);
  border: 1px solid rgba(255, 255, 255, 0.35);
  border-radius: 18px;
  padding: 12px 14px;
}

.meta-card small {
  display: block;
  font-family: "Orbitron", sans-serif;
  letter-spacing: 1px;
  opacity: 0.7;
  font-weight: 800;
}

.meta-card strong {
  display: block;
  margin-top: 2px;
  font-size: 1.6rem;
  font-weight: 900;
  color: #1b1b2e;
}

.hero-right {
  display: flex;
  flex-direction: column;
  gap: 12px;
  justify-content: space-between;
}

.hero-tip {
  display: flex;
  gap: 12px;
  padding: 14px 14px;
  border-radius: 22px;
  background: rgba(255, 255, 255, 0.26);
  border: 1px solid rgba(255, 255, 255, 0.35);
}

.tip-icon {
  width: 44px;
  height: 44px;
  border-radius: 14px;
  display: grid;
  place-items: center;
  background: rgba(255, 255, 255, 0.35);
  font-size: 1.2rem;
}

.tip-title {
  font-family: "Orbitron", sans-serif;
  font-weight: 900;
  letter-spacing: 0.5px;
}

.tip-desc {
  margin-top: 4px;
  color: rgba(21, 21, 38, 0.75);
  font-weight: 650;
  line-height: 1.35;
}

.hero-actions {
  /* [수정] 단일 버튼 중앙 정렬 */
  display: flex;
  justify-content: center;
}

.btn-primary {
  border-radius: 18px;
  padding: 12px 12px;
  border: 2px solid rgba(255, 255, 255, 0.35);
  cursor: pointer;
  font-weight: 900;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  transition: 0.25s ease;
  background: linear-gradient(
    45deg,
    var(--secondary-color),
    var(--primary-color)
  );
  color: #fff;
  width: 100%; /* 버튼 꽉 차게 */
}

.btn-primary:hover {
  transform: translateY(-2px) scale(1.01);
}

.btn-ico {
  font-size: 1.1rem;
}

/* Grid cards */
.grid {
  margin-top: 16px;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}

.mode-card {
  padding: 18px 18px 16px;
  border-radius: 26px;
  cursor: pointer;
  transition: 0.28s cubic-bezier(0.175, 0.885, 0.32, 1.275);
  overflow: hidden;
  position: relative;
}

.mode-card:hover {
  transform: translateY(-6px) scale(1.01);
  box-shadow: 0 26px 70px rgba(0, 0, 0, 0.12);
  border-color: rgba(255, 255, 255, 0.6);
}

.card-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
}

.card-icon {
  font-size: 1.8rem;
  filter: drop-shadow(0 6px 14px rgba(0, 0, 0, 0.12));
}

.card-title {
  margin: 0;
  font-family: "Orbitron", sans-serif;
  font-weight: 900;
  letter-spacing: 0.5px;
  font-size: 1.5rem;
  color: #111126;
}

.card-desc {
  margin: 6px 0 12px;
  color: rgba(21, 21, 38, 0.72);
  font-weight: 650;
  line-height: 1.35;
}

.card-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  opacity: 0.9;
}

/* [추가] 다운로드 버튼 스타일 */
.btn-download-sm {
  background: rgba(255, 255, 255, 0.5);
  border: 1px solid #fff;
  padding: 6px 12px;
  border-radius: 99px;
  font-size: 0.8rem;
  font-weight: 800;
  cursor: pointer;
  transition: 0.2s;
  color: #1b1b2e;
}

.btn-download-sm:hover {
  background: #fff;
  transform: translateY(-2px);
}

.pill {
  font-family: "Orbitron", sans-serif;
  font-size: 0.78rem;
  letter-spacing: 0.8px;
  padding: 6px 10px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.28);
  border: 1px solid rgba(255, 255, 255, 0.35);
  color: rgba(21, 21, 38, 0.8);
}

.arrow {
  font-weight: 900;
  font-size: 1.2rem;
  color: rgba(21, 21, 38, 0.7);
}

/* Badges */
.badge {
  font-family: "Orbitron", sans-serif;
  font-weight: 900;
  letter-spacing: 1px;
  font-size: 0.75rem;
  padding: 6px 10px;
  border-radius: 999px;
  color: #fff;
  border: 1px solid rgba(255, 255, 255, 0.35);
}

.badge-danger {
  background: linear-gradient(45deg, #ff416c, #ff4b2b);
}
.badge-mint {
  background: linear-gradient(45deg, #00b09b, #96c93d);
}
.badge-gold {
  background: linear-gradient(45deg, #f7971e, #ffd200);
  color: #1b1b2e;
}
.badge-green {
  background: linear-gradient(45deg, #4facfe, #00f2fe);
  color: #1b1b2e;
}

.card-danger::before,
.card-mint::before,
.card-gold::before,
.card-green::before {
  content: "";
  position: absolute;
  inset: -40%;
  opacity: 0.25;
  filter: blur(40px);
  transform: rotate(12deg);
}

.card-danger::before {
  background: radial-gradient(circle, rgba(255, 65, 108, 0.8), transparent 60%);
}
.card-mint::before {
  background: radial-gradient(circle, rgba(0, 176, 155, 0.75), transparent 60%);
}
.card-gold::before {
  background: radial-gradient(circle, rgba(255, 210, 0, 0.65), transparent 60%);
}
.card-green::before {
  background: radial-gradient(
    circle,
    rgba(79, 172, 254, 0.75),
    transparent 60%
  );
}

/* Spinner */
.spinner {
  width: 18px;
  height: 18px;
  border-radius: 50%;
  border: 3px solid rgba(255, 255, 255, 0.55);
  border-top-color: rgba(255, 255, 255, 0.15);
  display: inline-block;
  animation: spin2 0.9s linear infinite;
}

@keyframes spin2 {
  to {
    transform: rotate(360deg);
  }
}

/* Footer */
.footer {
  margin-top: 16px;
  display: flex;
  gap: 10px;
  align-items: center;
  justify-content: center;
  padding: 10px 0 0;
  color: rgba(21, 21, 38, 0.62);
  font-family: "Orbitron", sans-serif;
  font-weight: 800;
  letter-spacing: 1px;
  font-size: 0.85rem;
}

.footer-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: #28a745;
  box-shadow: 0 0 12px rgba(40, 167, 69, 0.7);
  animation: blink 1.5s infinite;
}

@keyframes blink {
  0%,
  100% {
    opacity: 1;
    transform: scale(1);
  }
  50% {
    opacity: 0.55;
    transform: scale(0.85);
  }
}

/* Responsive */
@media (max-width: 980px) {
  .hero {
    grid-template-columns: 1fr;
  }
  .hero-actions {
    grid-template-columns: 1fr;
  }
  .grid {
    grid-template-columns: 1fr;
  }
  .hero-title {
    font-size: 2.2rem;
  }
}

@media (max-width: 520px) {
  .topbar {
    padding: 14px 14px;
  }
  .brand-logo {
    height: 22px;
  }
  .user-pill {
    display: none;
  }
}
</style>
