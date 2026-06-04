<template>
  <div class="ranking-page">
    <!-- Background (Login UI 톤에 맞춤) -->
    <div class="bright-background" aria-hidden="true">
      <div class="mesh-gradient"></div>
    </div>
    <div class="floating-particles" aria-hidden="true">
      <span
        v-for="n in 14"
        :key="n"
        class="particle"
        :style="getParticleStyle(n)"
      />
    </div>

    <!-- Top Nav -->
    <nav class="navbar px-3 px-sm-4 py-3">
      <div
        class="nav-inner d-flex align-items-center justify-content-between w-100"
      >
        <button @click="router.back()" class="btn-back">
          <span class="icon">🏡</span>
          <span class="text">Home</span>
        </button>

        <div class="header-group text-center">
          <div class="header-title">
            <span class="emoji">🏆</span>
            <span class="title-text">Weekly Ranking</span>
          </div>

          <div class="timer-badge">
            <small class="me-2">다음 시즌까지</small>
            <span class="fw-bold">{{ timeString }}</span>
          </div>
        </div>

        <!-- right placeholder (균형) -->
        <div class="nav-spacer"></div>
      </div>
    </nav>

    <div class="container py-2 main-content">
      <div v-if="isLoading" class="loading-wrap text-center py-5">
        <div class="spinner-border" role="status"></div>
        <p class="mt-3 text-muted fw-bold">랭킹 불러오는 중...</p>
      </div>

      <div v-else class="content-wrapper">
        <!-- TOP 3 -->
        <div
          class="top-rank-container row g-3 mb-4 justify-content-center align-items-end"
        >
          <div class="col-4 col-md-3 order-1" v-if="rankings.length > 1">
            <div class="rank-card glass silver">
              <div class="rank-badge">🥈</div>
              <div class="rank-name text-truncate">
                {{ rankings[1].user_name }}
              </div>
              <div class="rank-score">
                {{ formatScore(rankings[1].score) }} pts
              </div>
            </div>
          </div>

          <div class="col-4 col-md-4 order-2" v-if="rankings.length > 0">
            <div class="rank-card glass gold">
              <div class="rank-badge crown">👑</div>
              <div class="rank-name fw-bold text-truncate">
                {{ rankings[0].user_name }}
              </div>
              <div class="rank-score highlight">
                {{ formatScore(rankings[0].score) }} pts
              </div>
            </div>
          </div>

          <div class="col-4 col-md-3 order-3" v-if="rankings.length > 2">
            <div class="rank-card glass bronze">
              <div class="rank-badge">🥉</div>
              <div class="rank-name text-truncate">
                {{ rankings[2].user_name }}
              </div>
              <div class="rank-score">
                {{ formatScore(rankings[2].score) }} pts
              </div>
            </div>
          </div>
        </div>

        <!-- LIST -->
        <div class="ranking-list-card glass p-4">
          <div
            class="d-flex justify-content-between align-items-center mb-3 flex-wrap gap-2"
          >
            <h5 class="fw-bold m-0 section-title">Runner-ups</h5>
            <small class="text-muted" style="font-size: 0.85rem"
              >매주 월요일 09:00 KST 초기화</small
            >
          </div>

          <div class="list-scroll-area">
            <div
              v-for="(ranker, index) in rankings.slice(3)"
              :key="ranker.user_id"
              class="rank-row d-flex align-items-center justify-content-between px-4 py-3 mb-2"
              :class="{ 'my-rank-row': ranker.user_id === myUserId }"
            >
              <div class="d-flex align-items-center gap-3">
                <div class="rank-circle">{{ index + 4 }}</div>
                <span class="name fw-bold text-truncate">{{
                  ranker.user_name
                }}</span>
              </div>

              <div class="score-pill">{{ formatScore(ranker.score) }} pts</div>
            </div>

            <div
              v-if="rankings.length <= 3 && rankings.length > 0"
              class="text-center text-muted py-3"
            >
              4위 이하 기록이 없습니다.
            </div>
          </div>
        </div>
      </div>

      <!-- Empty -->
      <div
        v-if="!isLoading && rankings.length === 0"
        class="empty-state glass text-center mt-5"
      >
        <h3 class="text-muted mb-2">아직 랭킹 기록이 없어요 😢</h3>
        <p class="mb-0">게임을 플레이하고 첫 번째 랭커가 되어보세요!</p>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from "vue";
import { useRouter } from "vue-router";
import axios from "axios";
import Swal from "sweetalert2";

const router = useRouter();
const rankings = ref([]);
const isLoading = ref(true);
const myUserId = ref(null);
const timeString = ref("계산 중...");
let timerInterval = null;

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL;

const formatScore = (val) => {
  if (val === undefined || val === null) return 0;
  if (typeof val === "number") {
    return val.toLocaleString();
  }
  return Number(val).toLocaleString();
};

// ✅ 파티클 스타일 (결정론적: index 기반)
const getParticleStyle = (n) => {
  const left = (n * 7) % 100;
  const top = (n * 11) % 100;
  const size = 6 + (n % 6) * 3; // 6~21
  const dur = 14 + (n % 7) * 3; // 14~32
  const delay = (n % 8) * 0.6; // 0~4.2
  const blur = 6 + (n % 5) * 2; // 6~14
  const opacity = 0.08 + (n % 6) * 0.02; // 0.08~0.18

  return {
    left: `${left}%`,
    top: `${top}%`,
    width: `${size}px`,
    height: `${size}px`,
    animationDuration: `${dur}s`,
    animationDelay: `${delay}s`,
    filter: `blur(${blur}px)`,
    opacity,
  };
};

// ♻️ 랭킹 로드
const fetchRankings = async () => {
  const token = localStorage.getItem("accessToken");
  if (!token) return;

  try {
    isLoading.value = true;

    const rankRes = await axios.get(`${API_BASE_URL}/game/weekly`, {
      headers: { Authorization: `Bearer ${token}` },
    });

    let rankData = [];
    if (rankRes.data.leaderboard && Array.isArray(rankRes.data.leaderboard)) {
      rankData = rankRes.data.leaderboard;
    } else if (Array.isArray(rankRes.data)) {
      rankData = rankRes.data;
    } else if (rankRes.data.ranks && Array.isArray(rankRes.data.ranks)) {
      rankData = rankRes.data.ranks;
    } else {
      console.error("❌ 랭킹 데이터 형식을 찾을 수 없습니다.", rankRes.data);
    }
    rankings.value = rankData;
  } catch (error) {
    console.error("🚨 랭킹 로드 에러:", error);
    rankings.value = [];
  } finally {
    isLoading.value = false;
  }
};

// 한국 시간(KST) 기준 월요일 오전 9시 타이머
const updateTimer = () => {
  const now = new Date();
  const utc = now.getTime() + now.getTimezoneOffset() * 60000;
  const kstNow = new Date(utc + 9 * 60 * 60 * 1000);

  let target = new Date(kstNow);
  target.setHours(9, 0, 0, 0);

  const currentDay = kstNow.getDay();
  let daysToAdd = 0;

  if (currentDay === 1 && kstNow.getHours() < 9) {
    daysToAdd = 0;
  } else {
    let dist = (1 + 7 - currentDay) % 7;
    if (dist === 0) dist = 7;
    daysToAdd = dist;
  }

  target.setDate(kstNow.getDate() + daysToAdd);
  const diff = target - kstNow;

  if (diff <= 0) {
    timeString.value = "초기화 중...";
    return;
  }

  const d = Math.floor(diff / (1000 * 60 * 60 * 24));
  const h = Math.floor((diff / (1000 * 60 * 60)) % 24);
  const m = Math.floor((diff / (1000 * 60)) % 60);
  const s = Math.floor((diff / 1000) % 60);

  timeString.value = `${d}일 ${h}시간 ${m}분 ${s}초`;
};

onMounted(async () => {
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
    const meRes = await axios.get(`${API_BASE_URL}/users/me/profile`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    myUserId.value = meRes.data.user_id;
  } catch (e) {}

  await fetchRankings();

  updateTimer();
  timerInterval = setInterval(updateTimer, 1000);
});

onUnmounted(() => {
  if (timerInterval) clearInterval(timerInterval);
});
</script>

<style scoped>
/* ✅ (추가) 흰 여백 원인(부모 container/wrapper) 무시하고 "뷰 전체"를 화면 끝까지 꽉 채움 */
:global(html, body) {
  width: 100%;
  height: 100%;
  margin: 0;
}
:global(body) {
  overflow-x: hidden;
}

/* Animation Keyframes */
@keyframes fadeInUp {
  from {
    opacity: 0;
    transform: translateY(30px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

/* Apply Animation */
.top-rank-container > div {
  animation: fadeInUp 0.8s cubic-bezier(0.2, 0.8, 0.2, 1) backwards;
}
.top-rank-container .order-1 {
  animation-delay: 0.2s;
} /* Silver */
.top-rank-container .order-2 {
  animation-delay: 0s;
} /* Gold (First) */
.top-rank-container .order-3 {
  animation-delay: 0.3s;
} /* Bronze */

.rank-row {
  animation: fadeInUp 0.6s cubic-bezier(0.2, 0.8, 0.2, 1) backwards;
  /* Staggering done via :nth-child in loop if supported, or generic delay */
}
.rank-row:nth-child(1) {
  animation-delay: 0.4s;
}
.rank-row:nth-child(2) {
  animation-delay: 0.5s;
}
.rank-row:nth-child(3) {
  animation-delay: 0.6s;
}
.rank-row:nth-child(4) {
  animation-delay: 0.7s;
}
.rank-row:nth-child(5) {
  animation-delay: 0.8s;
}
.rank-row:nth-child(n + 6) {
  animation-delay: 0.9s;
}

/* ===== Base ===== */
.ranking-page {
  /* 🔥 핵심: 부모가 max-width여도 이 뷰는 100vw로 풀블리드 */
  width: 100vw;
  min-height: 100vh;
  position: relative;
  left: 50%;
  right: 50%;
  margin-left: -50vw;
  margin-right: -50vw;

  font-family:
    Pretendard,
    system-ui,
    -apple-system,
    "Segoe UI",
    Roboto,
    "Noto Sans KR",
    sans-serif;
  color: #0f172a;

  overflow-x: clip; /* 100vw + 스크롤바 이슈 방지 */
  overflow-y: visible;
}

/* ===== Background (Login UI 톤) ===== */
.bright-background {
  position: absolute;
  inset: 0;
  z-index: 0;
  background: radial-gradient(
    circle at 20% 20%,
    rgba(255, 255, 255, 0.95) 0%,
    rgba(245, 247, 255, 0.7) 45%,
    rgba(255, 255, 255, 0.85) 100%
  );
}

.mesh-gradient {
  position: absolute;
  inset: -20%;
  background:
    radial-gradient(
      circle at 20% 30%,
      rgba(255, 122, 182, 0.45) 0%,
      transparent 50%
    ),
    radial-gradient(
      circle at 75% 25%,
      rgba(129, 236, 236, 0.4) 0%,
      transparent 50%
    ),
    radial-gradient(
      circle at 70% 80%,
      rgba(166, 255, 131, 0.3) 0%,
      transparent 60%
    ),
    radial-gradient(
      circle at 25% 80%,
      rgba(108, 99, 255, 0.3) 0%,
      transparent 60%
    );
  filter: blur(45px);
  opacity: 1; /* Increased opacity for more vibrancy */
}

/* Particles */
.floating-particles {
  position: absolute;
  inset: 0;
  z-index: 1;
  pointer-events: none;
}
.particle {
  position: absolute;
  border-radius: 999px;
  background: linear-gradient(
    135deg,
    rgba(108, 99, 255, 0.3),
    rgba(255, 122, 182, 0.3)
  ); /* Colored particles */
  animation-name: floaty;
  animation-timing-function: ease-in-out;
  animation-iteration-count: infinite;
}
@keyframes floaty {
  0% {
    transform: translate3d(0, 0, 0) scale(1);
  }
  50% {
    transform: translate3d(0, -25px, 0) scale(1.2);
  }
  100% {
    transform: translate3d(0, 0, 0) scale(1);
  }
}

/* ===== Nav ===== */
.navbar {
  position: relative;
  z-index: 5;
}
.nav-inner {
  background: rgba(255, 255, 255, 0.55);
  border: 1px solid rgba(15, 23, 42, 0.1);
  backdrop-filter: blur(16px);
  border-radius: 22px;
  padding: 12px 14px; /* 🔎 살짝 키움 */
  box-shadow: 0 14px 40px rgba(15, 23, 42, 0.08);

  /* ✅ 너무 넓게 퍼지지 않게(가운데 집중) */
  max-width: 1180px;
  margin: 0 auto;
}
.nav-spacer {
  width: 88px;
}

/* Back button */
.btn-back {
  border: 1px solid rgba(15, 23, 42, 0.12);
  background: rgba(255, 255, 255, 0.7);
  border-radius: 999px;
  padding: 11px 16px; /* 🔎 살짝 키움 */
  font-weight: 800;
  color: rgba(15, 23, 42, 0.82);
  display: inline-flex;
  align-items: center;
  gap: 10px;
  transition:
    transform 0.15s ease,
    box-shadow 0.15s ease,
    background 0.15s ease;
}
.btn-back:hover {
  transform: translateY(-1px);
  box-shadow: 0 10px 22px rgba(15, 23, 42, 0.1);
  background: rgba(255, 255, 255, 0.85);
}
.btn-back .icon {
  font-size: 1.1rem;
  line-height: 1;
}
.btn-back .text {
  font-size: 1rem;
}

/* Header */
.header-group {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px; /* 🔎 살짝 키움 */
}
.header-title {
  display: inline-flex;
  align-items: center;
  gap: 12px;
  padding: 10px 24px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.75);
  border: 1px solid rgba(15, 23, 42, 0.1);
  backdrop-filter: blur(12px);
  box-shadow: 0 8px 20px rgba(108, 99, 255, 0.15); /* Title shadow */
}
.header-title .emoji {
  font-size: 1.4rem;
}
.title-text {
  font-family: Orbitron, Pretendard, sans-serif;
  font-weight: 900;
  letter-spacing: 0.6px;
  background: linear-gradient(
    90deg,
    #4f46e5,
    #ec4899,
    #8b5cf6
  ); /* More vibrant gradient */
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
  font-size: 1.4rem; /* Enlarged title */
}

/* Timer badge */
.timer-badge {
  display: inline-flex;
  align-items: center;
  padding: 8px 18px;
  border-radius: 999px;
  background: rgba(15, 23, 42, 0.85);
  color: #fff;
  border: 1px solid rgba(255, 255, 255, 0.2);
  box-shadow: 0 12px 30px rgba(15, 23, 42, 0.25);
  font-size: 0.95rem;
}

/* ===== Main content ===== */
.main-content {
  position: relative;
  z-index: 4;

  /* ✅ 가운데 요소 "확대" 핵심: max-width 증가 */
  max-width: 980px;

  /* ✅ 상단/하단 여백 조금 더 */
  padding-bottom: 26px;
}

/* Loading */
.loading-wrap .spinner-border {
  color: #6366f1; /* Indigo */
}

/* ===== Glass base ===== */
.glass {
  background: rgba(255, 255, 255, 0.65);
  border: 1px solid rgba(255, 255, 255, 0.5);
  backdrop-filter: blur(20px);
  box-shadow: 0 20px 50px rgba(15, 23, 42, 0.12);
}

/* ===== TOP 3 cards ===== */
.rank-card {
  border-radius: 34px;
  padding: 30px 18px;
  text-align: center;
  position: relative;
  overflow: hidden;
  transition: all 0.3s cubic-bezier(0.34, 1.56, 0.64, 1); /* Bouncy spring */
}
.rank-card:hover {
  transform: translateY(-8px) scale(1.02);
  box-shadow: 0 25px 70px rgba(15, 23, 42, 0.2);
}

.rank-card::before {
  content: "";
  position: absolute;
  inset: -2px;
  border-radius: 36px;
  padding: 3px; /* Thicker border gradient */
  background: linear-gradient(
    135deg,
    rgba(255, 122, 182, 0.65),
    rgba(108, 99, 255, 0.55),
    rgba(129, 236, 236, 0.55)
  );
  -webkit-mask:
    linear-gradient(#000 0 0) content-box,
    linear-gradient(#000 0 0);
  -webkit-mask-composite: xor;
  mask-composite: exclude;
  opacity: 0.8;
  pointer-events: none;
}

.rank-badge {
  font-size: 2.6rem;
  margin-bottom: 12px;
  filter: drop-shadow(0 8px 18px rgba(15, 23, 42, 0.15));
  transition: transform 0.3s;
}
.rank-card:hover .rank-badge {
  transform: scale(1.1) rotate(5deg);
}
.rank-badge.crown {
  font-size: 3.5rem;
  margin-bottom: 10px;
  filter: drop-shadow(0 0 15px rgba(255, 215, 0, 0.6)); /* Gold glow */
}

.rank-name {
  font-size: 1.2rem;
  font-weight: 700;
  color: #1e293b;
  margin-bottom: 8px;
}
.rank-score {
  font-weight: 800;
  color: #64748b;
  font-size: 1.05rem;
}
.rank-score.highlight {
  color: #4f46e5;
  font-size: 1.3rem;
  text-shadow: 0 2px 10px rgba(79, 70, 229, 0.2);
}

/* rank accents */
.rank-card.gold {
  transform: scale(1.12); /* Bigger pop */
  z-index: 3;
  background: radial-gradient(
    circle at 50% 0%,
    rgba(255, 215, 0, 0.1),
    rgba(255, 255, 255, 0.9)
  );
  box-shadow: 0 25px 60px rgba(255, 215, 0, 0.25);
  border: 1px solid rgba(255, 215, 0, 0.3);
}
.rank-card.gold::before {
  opacity: 1;
  background: linear-gradient(
    135deg,
    #ffd700,
    #facc15,
    #fbbf24
  ); /* Pure Gold Gradient */
}

.rank-card.silver {
  background: radial-gradient(
    circle at 50% 0%,
    rgba(226, 232, 240, 0.2),
    rgba(255, 255, 255, 0.9)
  );
  box-shadow: 0 15px 40px rgba(148, 163, 184, 0.2);
}
.rank-card.silver::before {
  background: linear-gradient(135deg, #e2e8f0, #cbd5e1, #94a3b8);
}

.rank-card.bronze {
  background: radial-gradient(
    circle at 50% 0%,
    rgba(251, 146, 60, 0.1),
    rgba(255, 255, 255, 0.9)
  );
  box-shadow: 0 15px 40px rgba(251, 146, 60, 0.2);
}
.rank-card.bronze::before {
  background: linear-gradient(135deg, #fdba74, #ea580c);
}

/* ===== List card ===== */
.ranking-list-card {
  border-radius: 36px;
  background: rgba(255, 255, 255, 0.6);
  border: 1px solid rgba(255, 255, 255, 0.8);
}
.section-title {
  font-family: Orbitron, Pretendard, sans-serif;
  letter-spacing: 0.4px;
  color: #334155;
  font-size: 1.25rem;
  font-weight: 800;
}

/* Scroll area */
.list-scroll-area {
  max-height: 520px;
  overflow-y: auto;
  padding-right: 6px;
}
.list-scroll-area::-webkit-scrollbar {
  width: 6px;
}
.list-scroll-area::-webkit-scrollbar-thumb {
  background: rgba(99, 102, 241, 0.3);
  border-radius: 999px;
}
.list-scroll-area::-webkit-scrollbar-track {
  background: rgba(0, 0, 0, 0.02);
}

/* Rows */
.rank-row {
  background: rgba(255, 255, 255, 0.85); /* Whiter */
  border-radius: 20px;
  border: 1px solid rgba(0, 0, 0, 0.04);
  box-shadow: 0 4px 15px rgba(0, 0, 0, 0.03);
  transition: all 0.2s cubic-bezier(0.2, 0.8, 0.2, 1);
  margin-bottom: 10px; /* More spacing */
}
.rank-row:hover {
  transform: scale(1.02) translateX(4px);
  box-shadow: 0 10px 25px rgba(99, 102, 241, 0.15);
  border-color: rgba(99, 102, 241, 0.3);
  background: #fff;
  z-index: 2;
}
.rank-row .name {
  color: #334155;
  max-width: 320px;
  font-size: 1.05rem;
}

/* My row highlight */
.rank-row.my-rank-row {
  border: 2px solid #818cf8;
  box-shadow: 0 10px 30px rgba(79, 70, 229, 0.2);
  background: linear-gradient(
    90deg,
    rgba(238, 242, 255, 0.9),
    rgba(255, 255, 255, 0.9)
  );
}

.rank-circle {
  width: 42px;
  height: 42px;
  border-radius: 14px; /* Soft square */
  display: grid;
  place-items: center;
  font-weight: 900;
  color: #4f46e5;
  background: #e0e7ff;
  font-size: 1rem;
}

.score-pill {
  background: #f1f5f9;
  border: 1px solid #e2e8f0;
  color: #475569;
  padding: 8px 16px;
  border-radius: 999px;
  font-size: 0.95rem;
  font-weight: 800;
  letter-spacing: 0.5px;
}
.my-rank-row .score-pill {
  background: #4f46e5;
  color: #fff;
  border: none;
}

/* Empty state */
.empty-state {
  border-radius: 28px;
  padding: 38px 22px;
}

/* Responsive small tweaks */
@media (max-width: 576px) {
  .nav-spacer {
    width: 56px;
  }
  .btn-back {
    padding: 10px 12px;
  }
  .title-text {
    font-size: 1.1rem;
  }
  .rank-row .name {
    max-width: 150px;
  }
  .main-content {
    max-width: 94vw;
  }
}
</style>
