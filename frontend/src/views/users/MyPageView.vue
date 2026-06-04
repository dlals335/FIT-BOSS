<template>
  <div class="mypage-shell">
    <!-- Background -->
    <div class="bright-background">
      <div class="mesh-gradient"></div>
    </div>

    <!-- Particles -->
    <div class="floating-particles" aria-hidden="true">
      <span
        v-for="(p, idx) in particles"
        :key="idx"
        class="particle"
        :style="p"
      ></span>
    </div>

    <div class="page-wrap">
      <div class="container">
        <header class="page-header">
          <button class="btn-back" @click="router.push('/lobby')">
            ← Lobby
          </button>
          <div class="header-title">
            <div class="title-main">My Status</div>
            <div class="title-sub">나의 신체 정보와 목표를 관리합니다.</div>
          </div>
        </header>

        <div class="grid">
          <!-- Left: Profile summary (NO avatar / NO level) -->
          <section class="glass-card profile-card">
            <div class="profile-top">
              <div class="profile-icon">📌</div>
              <div class="profile-meta">
                <div class="profile-name">{{ profile.user_name || 'Player' }}</div>
                <div class="profile-email">{{ profile.email || '-' }}</div>
              </div>
            </div>

            <div class="profile-hint">
              <span class="hint-emoji">✨</span>
              <span class="hint-text">체성분 입력은 AI 보정 정확도에 도움이 됩니다.</span>
            </div>

            <button class="btn-primary w-100" @click="showEditModal = true">
              ⚙️ 스펙 수정하기
            </button>

            <div class="last-update" v-if="profile.recorded_at">
              Last Update: {{ formatDate(profile.recorded_at) }}
            </div>
          </section>

          <!-- Right: Stats -->
          <section class="glass-card stats-card">
            <div class="section-head">
              <div class="head-icon">🧬</div>
              <div>
                <div class="head-title">Physical Stats</div>
                <div class="head-sub">기본 정보 및 체성분</div>
              </div>
            </div>

            <div class="stats-grid">
              <div class="stat-box">
                <div class="stat-label">Height</div>
                <div class="stat-value">
                  {{ profile.height || '-' }} <span class="unit">cm</span>
                </div>
              </div>

              <div class="stat-box">
                <div class="stat-label">Weight</div>
                <div class="stat-value">
                  {{ profile.weight || '-' }} <span class="unit">kg</span>
                </div>
              </div>
            </div>

            <div class="subsection">
              <div class="sub-title">Body Composition (AI 보정용)</div>
              <div class="mini-grid">
                <div class="mini-box">
                  <div class="mini-label">골격근량</div>
                  <div class="mini-value">{{ profile.skeletal_muscle || '-' }} kg</div>
                </div>
                <div class="mini-box">
                  <div class="mini-label">체지방률</div>
                  <div class="mini-value">{{ profile.body_fat || '-' }} %</div>
                </div>
                <div class="mini-box">
                  <div class="mini-label">인심(다리)</div>
                  <div class="mini-value">{{ profile.inseam || '-' }} cm</div>
                </div>
                <div class="mini-box">
                  <div class="mini-label">팔 길이(상박)</div>
                  <div class="mini-value">{{ profile.arm_length_u || '-' }} cm</div>
                </div>
              </div>
            </div>

            <div class="goal-box">
              <div class="goal-head">
                <div class="goal-title">Current Goal</div>
                <div class="goal-time">
                  ⏱️ {{ formatDuration(profile.exercise_goal_time) }}
                </div>
              </div>
              <div class="goal-text">
                " {{ profile.exercise_goal || '목표를 설정해주세요!' }} "
              </div>
            </div>

            <!-- AI 추천 버튼 -->
            <button
              class="btn-ai-recommend"
              @click="openAIRecommend"
              :disabled="isAILoading"
            >
              <span v-if="isAILoading" class="spinner"></span>
              <span v-else class="ai-icon">🤖</span>
              <span class="ai-text">
                {{ isAILoading ? 'AI 분석 중...' : 'AI에게 운동 루틴 추천받기' }}
              </span>
              <span v-if="!isAILoading" class="ai-arrow">→</span>
            </button>
          </section>
        </div>

        <!-- 운동 로그 차트 섹션 -->
        <WorkoutChart
          v-if="profile.user_id"
          :userId="profile.user_id"
        />
      </div>
    </div>

    <ProfileEditModal
      v-if="showEditModal"
      :currentProfile="profile"
      @close="showEditModal = false"
      @updated="fetchProfile"
    />

    <AIRecommendModal
      v-if="showAIModal"
      :userId="profile.user_id"
      :goal="profile.exercise_goal"
      @close="showAIModal = false"
    />
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from 'vue';
import axios from 'axios';
import { useRouter } from 'vue-router';
import ProfileEditModal from '../../components/ProfileEditModal.vue';
import AIRecommendModal from '../../components/AIRecommendModal.vue';
import WorkoutChart from '../../components/WorkoutChart.vue';
import Swal from 'sweetalert2';


const router = useRouter();
const profile = ref({});
const showEditModal = ref(false);
const showAIModal = ref(false);
const isAILoading = ref(false);

const particles = ref([]);

let aiLoadingTimerId = null;

// AI 추천 버튼 클릭 핸들러
const openAIRecommend = async () => {
  if (!profile.value.user_id) {
    await Swal.fire({
      icon: 'warning',
      title: '프로필 로드 필요',
      text: '잠시 후 다시 시도해주세요.'
    });
    return;
  }

  isAILoading.value = true;

  // 잠시 로딩 표시 후 모달 열기 (모달에서 실제 API 호출)
  aiLoadingTimerId = setTimeout(() => {
    isAILoading.value = false;
    showAIModal.value = true;
  }, 500);
};

const makeParticle = () => {
  const size = Math.random() * 5 + 2;
  return {
    left: `${Math.random() * 100}%`,
    top: `${Math.random() * 100}%`,
    width: `${size}px`,
    height: `${size}px`,
    animationDelay: `${Math.random() * 5}s`,
    animationDuration: `${Math.random() * 10 + 10}s`,
    opacity: Math.random() * 0.45 + 0.15
  };
};

const fetchProfile = async () => {
  const token = localStorage.getItem('accessToken');
  if (!token) {
    await Swal.fire({
      icon: 'warning',
      title: '로그인 필요',
      text: '로그인 후 이용해주세요!'
    });
    return router.replace('/');
  }

  try {
    const res = await axios.get(`${import.meta.env.VITE_API_BASE_URL}/users/me/profile`, {
      headers: { Authorization: `Bearer ${token}` }
    });
    profile.value = res.data;
  } catch (err) {
    console.error("프로필 로드 실패", err);
  }
};

const formatDate = (dateString) => {
  if (!dateString) return '기록 없음';
  return new Date(dateString).toLocaleDateString();
};

const formatDuration = (timeString) => {
  if (!timeString) return '미설정';
  const str = String(timeString);
  if (!str.includes(':')) return str;

  const parts = str.split(':');
  const hours = parseInt(parts[0]) || 0;
  const minutes = parseInt(parts[1]) || 0;

  if (hours > 0 && minutes > 0) return `${hours}시간 ${minutes}분`;
  if (hours > 0) return `${hours}시간`;
  if (minutes > 0) return `${minutes}분`;
  return '0분';
};

onMounted(() => {
  particles.value = Array.from({ length: 14 }, () => makeParticle());
  fetchProfile();
});

onUnmounted(() => {
  if (aiLoadingTimerId) clearTimeout(aiLoadingTimerId);
});
</script>

<style scoped>
@import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@400;700;900&family=Pretendard:wght@300;400;600;700;800&display=swap');

.mypage-shell {
  min-height: 100vh;
  position: relative;
  overflow-x: hidden;
  font-family: 'Pretendard', sans-serif;

  --primary: #6a11cb;
  --accent: #ff0080;
  --text-dark: #1a1a2e;
  --glass: rgba(255, 255, 255, 0.22);
  --glass-border: rgba(255, 255, 255, 0.40);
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
  animation: meshMove 20s ease infinite alternate;
  opacity: 0.85;
  filter: blur(80px);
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
  background: white;
  border-radius: 50%;
  box-shadow: 0 0 10px 2px rgba(255, 255, 255, 0.35);
  animation: floatParticle linear infinite;
}

@keyframes floatParticle {
  from { transform: translateY(0) rotate(0deg); }
  to { transform: translateY(-100vh) rotate(360deg); }
}

.page-wrap {
  position: relative;
  z-index: 10;
  padding: 26px 0 46px;
}

.container {
  max-width: 1240px;
  padding: 0 18px;
}

.page-header {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 16px;
}

.btn-back {
  border-radius: 999px;
  padding: 10px 14px;
  font-weight: 900;
  border: 1px solid rgba(255,255,255,0.35);
  background: rgba(255,255,255,0.22);
  color: var(--text-dark);
  transition: 0.25s ease;
}

.btn-back:hover {
  transform: translateY(-2px);
  background: rgba(255,255,255,0.32);
}

.header-title .title-main {
  font-family: 'Orbitron', sans-serif;
  font-weight: 900;
  letter-spacing: 1px;
  color: var(--text-dark);
  font-size: 1.6rem;
}

.header-title .title-sub {
  color: rgba(26,26,46,0.7);
  font-weight: 700;
  margin-top: 2px;
}

/* Glass cards */
.glass-card {
  background: var(--glass);
  border: 1px solid var(--glass-border);
  border-radius: 26px;
  backdrop-filter: blur(24px);
  -webkit-backdrop-filter: blur(24px);
  box-shadow: 0 20px 55px rgba(0, 0, 0, 0.08);
}

.grid {
  display: grid;
  grid-template-columns: 0.9fr 1.6fr;
  gap: 14px;
  align-items: stretch;
}

.profile-card {
  padding: 18px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.profile-top {
  display: flex;
  gap: 12px;
  align-items: center;
}

.profile-icon {
  width: 46px;
  height: 46px;
  border-radius: 16px;
  display: grid;
  place-items: center;
  background: rgba(255,255,255,0.28);
  border: 1px solid rgba(255,255,255,0.38);
}

.profile-name {
  font-weight: 900;
  color: var(--text-dark);
  font-size: 1.2rem;
}

.profile-email {
  font-weight: 700;
  color: rgba(26,26,46,0.65);
  font-size: 0.95rem;
}

.profile-hint {
  display: flex;
  gap: 8px;
  align-items: center;
  padding: 12px 12px;
  border-radius: 18px;
  background: rgba(255,255,255,0.20);
  border: 1px solid rgba(255,255,255,0.30);
  color: rgba(26,26,46,0.75);
  font-weight: 700;
}

.btn-primary {
  border-radius: 999px;
  padding: 12px 16px;
  font-weight: 900;
  border: none;
  color: white;
  background: linear-gradient(to right, var(--primary), var(--accent));
  box-shadow: 0 10px 25px rgba(106, 17, 203, 0.22);
  transition: 0.25s ease;
}

.btn-primary:hover {
  transform: translateY(-2px);
  box-shadow: 0 14px 30px rgba(106, 17, 203, 0.28);
}

.last-update {
  margin-top: auto;
  font-weight: 800;
  color: rgba(26,26,46,0.6);
  font-size: 0.92rem;
  text-align: right;
}

.stats-card {
  padding: 18px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.section-head {
  display: flex;
  gap: 12px;
  align-items: center;
}

.head-icon {
  width: 46px;
  height: 46px;
  border-radius: 16px;
  display: grid;
  place-items: center;
  background: rgba(255,255,255,0.28);
  border: 1px solid rgba(255,255,255,0.38);
}

.head-title {
  font-family: 'Orbitron', sans-serif;
  font-weight: 900;
  letter-spacing: 1px;
  color: var(--text-dark);
  font-size: 1.2rem;
}

.head-sub {
  font-weight: 700;
  color: rgba(26,26,46,0.65);
  font-size: 0.95rem;
}

.stats-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}

.stat-box {
  background: rgba(255,255,255,0.20);
  border: 1px solid rgba(255,255,255,0.30);
  border-radius: 20px;
  padding: 14px;
}

.stat-label {
  font-family: 'Orbitron', sans-serif;
  font-size: 0.75rem;
  letter-spacing: 1px;
  color: rgba(26,26,46,0.65);
  margin-bottom: 6px;
}

.stat-value {
  font-weight: 900;
  color: var(--text-dark);
  font-size: 1.6rem;
}

.unit {
  font-size: 0.9rem;
  font-weight: 800;
  color: rgba(26,26,46,0.65);
}

.subsection .sub-title {
  font-weight: 900;
  color: rgba(26,26,46,0.75);
  margin-bottom: 10px;
}

.mini-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 10px;
}

.mini-box {
  background: rgba(255,255,255,0.18);
  border: 1px solid rgba(255,255,255,0.28);
  border-radius: 18px;
  padding: 12px;
}

.mini-label {
  font-size: 0.82rem;
  font-weight: 800;
  color: rgba(26,26,46,0.62);
  margin-bottom: 6px;
}

.mini-value {
  font-weight: 900;
  color: var(--text-dark);
}

.goal-box {
  margin-top: 6px;
  border-radius: 22px;
  padding: 14px;
  background: rgba(255,255,255,0.22);
  border: 1px solid rgba(255,255,255,0.32);
}

.goal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

.goal-title {
  font-family: 'Orbitron', sans-serif;
  font-weight: 900;
  letter-spacing: 1px;
  color: rgba(26,26,46,0.82);
}

.goal-time {
  font-weight: 900;
  color: rgba(26,26,46,0.72);
  background: rgba(255,255,255,0.22);
  border: 1px solid rgba(255,255,255,0.32);
  padding: 6px 10px;
  border-radius: 999px;
}

.goal-text {
  font-weight: 900;
  color: var(--text-dark);
  font-size: 1.05rem;
}

/* AI 추천 버튼 */
.btn-ai-recommend {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 16px 20px;
  margin-top: 14px;
  border-radius: 18px;
  border: none;
  background: linear-gradient(135deg, #667eea 0%, #764ba2 50%, #f093fb 100%);
  background-size: 200% 200%;
  animation: gradientShift 3s ease infinite;
  color: white;
  font-weight: 800;
  cursor: pointer;
  transition: all 0.3s ease;
  box-shadow: 0 8px 25px rgba(102, 126, 234, 0.35);
}

.btn-ai-recommend:hover {
  transform: translateY(-3px);
  box-shadow: 0 12px 35px rgba(102, 126, 234, 0.45);
}

@keyframes gradientShift {
  0% { background-position: 0% 50%; }
  50% { background-position: 100% 50%; }
  100% { background-position: 0% 50%; }
}

.ai-icon {
  font-size: 1.4rem;
}

.ai-text {
  flex: 1;
  text-align: left;
}

.ai-arrow {
  font-size: 1.2rem;
  transition: transform 0.2s;
}

.btn-ai-recommend:hover .ai-arrow {
  transform: translateX(4px);
}

.btn-ai-recommend:disabled {
  opacity: 0.8;
  cursor: not-allowed;
  transform: none;
}

/* 로딩 스피너 */
.spinner {
  width: 22px;
  height: 22px;
  border: 3px solid rgba(255, 255, 255, 0.3);
  border-top-color: white;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

@media (max-width: 992px) {
  .grid {
    grid-template-columns: 1fr;
  }
  .mini-grid {
    grid-template-columns: 1fr 1fr;
  }
}
</style>
