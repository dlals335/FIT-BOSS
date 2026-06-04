<template>
  <div class="select-wrap">
    <!-- Background -->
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

    <!-- Header -->
    <header class="topbar">
      <div class="brand">
        <img :src="brandLogo" alt="FIT-BOSS" class="brand-logo" />
      </div>
      <button class="btn-outline" @click="goBack">
        <span>← 뒤로가기</span>
      </button>
    </header>

    <!-- Main Content -->
    <main class="content">
      <section class="hero glass">
        <div class="hero-content">
          <div class="system-status">
            <span class="status-icon">🏋️</span>
            <span class="typing-text">SELECT YOUR EXERCISE</span>
          </div>

          <h1 class="hero-title">
            <span class="shimmer" data-text="운동 종목 선택">운동 종목 선택</span>
          </h1>

          <p class="hero-sub">
            수행할 운동을 선택하세요. AI가 실시간으로 자세를 분석하고 피드백을 제공합니다.
          </p>
        </div>
      </section>

      <!-- Exercise Cards -->
      <section class="exercise-grid">
        <article
          v-for="exercise in exercises"
          :key="exercise.type"
          class="exercise-card glass"
          :class="exercise.cardClass"
          @click="selectExercise(exercise.type)"
        >
          <div class="card-glow" :style="{ background: exercise.glowColor }"></div>

          <div class="card-head">
            <span class="badge" :class="exercise.badgeClass">{{ exercise.badge }}</span>
            <span class="card-icon">{{ exercise.icon }}</span>
          </div>

          <h2 class="card-title">{{ exercise.name }}</h2>
          <p class="card-desc">{{ exercise.description }}</p>

          <div class="card-info">
            <div class="info-item">
              <span class="info-label">타겟 근육</span>
              <span class="info-value">{{ exercise.targetMuscle }}</span>
            </div>
            <div class="info-item">
              <span class="info-label">난이도</span>
              <span class="info-value">{{ exercise.difficulty }}</span>
            </div>
          </div>

          <div class="card-foot">
            <span class="start-text">클릭하여 시작</span>
            <span class="arrow">→</span>
          </div>
        </article>
      </section>

      <footer class="footer">
        <span class="footer-dot"></span>
        <span class="footer-text">AI COACH READY</span>
      </footer>
    </main>

    <!-- 세트/횟수 입력 모달 -->
    <Teleport to="body">
      <Transition name="modal-fade">
        <div v-if="showSetupModal" class="modal-overlay" @click.self="showSetupModal = false">
          <div class="setup-modal">
            <!-- 배경 글로우 -->
            <div class="modal-glow"></div>

            <!-- 상단 아이콘 + 제목 -->
            <div class="modal-header">
              <div class="icon-ring">
                <span class="modal-icon">{{ selectedExercise?.icon }}</span>
              </div>
              <div class="header-text">
                <h2 class="modal-title">{{ selectedExercise?.name }}</h2>
                <p class="modal-sub">운동 목표를 설정하세요</p>
              </div>
            </div>

            <!-- 세트 / 횟수 입력 (좌우 대칭) -->
            <div class="stepper-row">
              <div class="stepper-card">
                <span class="stepper-label">세트</span>
                <div class="stepper-controls">
                  <button class="stepper-btn" @click="inputSets = Math.max(1, inputSets - 1)">
                    <span class="btn-icon">−</span>
                  </button>
                  <span class="stepper-value">{{ inputSets }}</span>
                  <button class="stepper-btn" @click="inputSets = Math.min(10, inputSets + 1)">
                    <span class="btn-icon">+</span>
                  </button>
                </div>
                <span class="stepper-unit">SETS</span>
              </div>

              <div class="stepper-divider"></div>

              <div class="stepper-card">
                <span class="stepper-label">횟수</span>
                <div class="stepper-controls">
                  <button class="stepper-btn" @click="inputReps = Math.max(1, inputReps - 1)">
                    <span class="btn-icon">−</span>
                  </button>
                  <span class="stepper-value">{{ inputReps }}</span>
                  <button class="stepper-btn" @click="inputReps = Math.min(30, inputReps + 1)">
                    <span class="btn-icon">+</span>
                  </button>
                </div>
                <span class="stepper-unit">REPS</span>
              </div>
            </div>

            <!-- 하단 버튼 -->
            <div class="modal-actions">
              <button class="btn-cancel" @click="showSetupModal = false">취소</button>
              <button class="btn-start" @click="confirmAndStart">
                <span>운동 시작</span>
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M5 12h14M12 5l7 7-7 7"/></svg>
              </button>
            </div>
          </div>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>

<script setup>
import { ref } from "vue";
import { useRouter } from "vue-router";
import brandLogo from "/src/assets/logo.png";

const router = useRouter();

// 운동 종목 데이터
const exercises = ref([
  {
    type: "squat",
    name: "스쿼트",
    badge: "SQUAT",
    icon: "🦵",
    description: "하체 전체를 강화하는 기본 운동입니다. 허벅지, 엉덩이, 코어를 동시에 단련합니다.",
    targetMuscle: "햄스트링, 대퇴사두근",
    difficulty: "초급",
    cardClass: "card-squat",
    badgeClass: "badge-squat",
    glowColor: "radial-gradient(circle, rgba(255, 99, 132, 0.4), transparent 70%)",
    sportsId: 1,
  },
  {
    type: "dumbbell_curl",
    name: "덤벨 컬",
    badge: "DUMBBELL CURL",
    icon: "💪",
    description: "이두박근을 집중적으로 단련하는 상체 운동입니다. 팔 근력을 효과적으로 강화합니다.",
    targetMuscle: "이두박근",
    difficulty: "초급",
    cardClass: "card-curl",
    badgeClass: "badge-curl",
    glowColor: "radial-gradient(circle, rgba(54, 162, 235, 0.4), transparent 70%)",
    sportsId: 2,
  },

]);

// 파티클 스타일 생성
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

// 세트/횟수 입력 모달
const showSetupModal = ref(false);
const selectedExercise = ref(null);
const inputSets = ref(3);
const inputReps = ref(5);

// 운동 선택 → 모달 열기
const selectExercise = (exerciseType) => {
  selectedExercise.value = exercises.value.find((e) => e.type === exerciseType);
  inputSets.value = 3;
  inputReps.value = 5;
  showSetupModal.value = true;
};

// 모달에서 확인 → 이동
const confirmAndStart = () => {
  if (!selectedExercise.value) return;
  showSetupModal.value = false;
  router.push({
    path: "/general-mode",
    query: {
      type: selectedExercise.value.type,
      sportsId: selectedExercise.value.sportsId || 1,
      sets: inputSets.value,
      reps: inputReps.value,
    },
  });
};

// 뒤로가기
const goBack = () => {
  router.push("/lobby");
};
</script>

<style scoped>
@import url("https://fonts.googleapis.com/css2?family=Orbitron:wght@400;700;900&family=Pretendard:wght@300;400;600;700;800&display=swap");

:root {
  --primary-color: #6a11cb;
  --secondary-color: #2575fc;
  --accent-color: #ff0080;
  --text-color-dark: #151526;
  --text-color-light: #ffffff;
  --glass-bg: rgba(255, 255, 255, 0.22);
  --glass-border: rgba(255, 255, 255, 0.42);
}

.select-wrap {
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
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
}

.mesh-gradient {
  position: absolute;
  top: -50%;
  left: -50%;
  width: 200%;
  height: 200%;
  background-image:
    radial-gradient(at 40% 20%, hsla(280, 100%, 74%, 1) 0px, transparent 50%),
    radial-gradient(at 80% 0%, hsla(189, 100%, 56%, 1) 0px, transparent 50%),
    radial-gradient(at 0% 50%, hsla(355, 85%, 80%, 1) 0px, transparent 50%),
    radial-gradient(at 80% 50%, hsla(240, 100%, 76%, 1) 0px, transparent 50%),
    radial-gradient(at 0% 100%, hsla(22, 100%, 77%, 1) 0px, transparent 50%),
    radial-gradient(at 80% 100%, hsla(242, 100%, 70%, 1) 0px, transparent 50%);
  background-size: 150% 150%;
  animation: meshMove 18s ease infinite alternate;
  opacity: 0.75;
  filter: blur(90px);
}

@keyframes meshMove {
  0% { background-position: 0% 0%; }
  100% { background-position: 100% 100%; }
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
  from { transform: translateY(0) rotate(0deg); }
  to { transform: translateY(-110vh) rotate(360deg); }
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

.brand-logo {
  height: 50px;
  width: auto;
  display: block;
  object-fit: contain;
  filter: drop-shadow(0 2px 10px rgba(106, 17, 203, 0.35));
}

.btn-outline {
  padding: 9px 18px;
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
  max-width: 1400px;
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
  padding: 24px 30px;
  margin-top: 10px;
  text-align: center;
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

.hero-title {
  margin: 14px 0 6px;
  font-family: "Orbitron", sans-serif;
  font-size: 2.4rem;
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
  background: linear-gradient(90deg, transparent 0%, rgba(255, 255, 255, 0.85) 50%, transparent 100%);
  background-size: 200% auto;
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
  animation: shimmer 2.6s linear infinite;
}

@keyframes shimmer {
  to { background-position: 200% center; }
}

.hero-sub {
  margin: 0;
  color: rgba(255, 255, 255, 0.85);
  font-weight: 600;
  font-size: 1.05rem;
}

/* Exercise Grid */
.exercise-grid {
  margin-top: 40px;
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 30px;
  max-width: 1000px;
  margin-left: auto;
  margin-right: auto;
}

.exercise-card {
  position: relative;
  padding: 24px;
  border-radius: 26px;
  cursor: pointer;
  transition: 0.35s cubic-bezier(0.175, 0.885, 0.32, 1.275);
  overflow: hidden;
}

.exercise-card:hover {
  transform: translateY(-8px) scale(1.02);
  box-shadow: 0 30px 80px rgba(0, 0, 0, 0.15);
  border-color: rgba(255, 255, 255, 0.7);
}

.card-glow {
  position: absolute;
  inset: -40%;
  opacity: 0.3;
  filter: blur(40px);
  transform: rotate(12deg);
  pointer-events: none;
}

.card-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
  position: relative;
  z-index: 2;
}

.card-icon {
  font-size: 2.5rem;
  filter: drop-shadow(0 6px 14px rgba(0, 0, 0, 0.15));
}

.card-title {
  margin: 0;
  font-family: "Orbitron", sans-serif;
  font-weight: 900;
  letter-spacing: 0.5px;
  font-size: 1.6rem;
  color: #111126;
  position: relative;
  z-index: 2;
}

.card-desc {
  margin: 10px 0 16px;
  color: rgba(21, 21, 38, 0.75);
  font-weight: 600;
  line-height: 1.45;
  font-size: 0.95rem;
  position: relative;
  z-index: 2;
}

.card-info {
  display: flex;
  gap: 16px;
  margin-bottom: 16px;
  position: relative;
  z-index: 2;
}

.info-item {
  flex: 1;
  background: rgba(255, 255, 255, 0.35);
  border-radius: 12px;
  padding: 10px 12px;
  text-align: center;
}

.info-label {
  display: block;
  font-size: 0.7rem;
  font-weight: 700;
  color: rgba(21, 21, 38, 0.6);
  letter-spacing: 0.5px;
  text-transform: uppercase;
}

.info-value {
  display: block;
  font-size: 0.9rem;
  font-weight: 800;
  color: #111126;
  margin-top: 2px;
}

.card-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: 12px;
  border-top: 1px solid rgba(255, 255, 255, 0.3);
  position: relative;
  z-index: 2;
}

.start-text {
  font-weight: 700;
  color: rgba(21, 21, 38, 0.7);
  font-size: 0.9rem;
}

.arrow {
  font-weight: 900;
  font-size: 1.4rem;
  color: rgba(21, 21, 38, 0.7);
  transition: transform 0.3s;
}

.exercise-card:hover .arrow {
  transform: translateX(5px);
}

/* Badges */
.badge {
  font-family: "Orbitron", sans-serif;
  font-weight: 900;
  letter-spacing: 1px;
  font-size: 0.7rem;
  padding: 6px 12px;
  border-radius: 999px;
  color: #fff;
  border: 1px solid rgba(255, 255, 255, 0.35);
}

.badge-squat {
  background: linear-gradient(45deg, #ff6384, #ff416c);
}

.badge-curl {
  background: linear-gradient(45deg, #36a2eb, #4facfe);
}



/* Footer */
.footer {
  margin-top: 24px;
  display: flex;
  gap: 10px;
  align-items: center;
  justify-content: center;
  padding: 10px 0 0;
  color: rgba(255, 255, 255, 0.8);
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
  0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: 0.55; transform: scale(0.85); }
}

/* ============================================================
   Setup Modal — Dark Trendy Theme
   ============================================================ */

/* Transition */
.modal-fade-enter-active,
.modal-fade-leave-active {
  transition: opacity 0.3s ease;
}
.modal-fade-enter-active .setup-modal,
.modal-fade-leave-active .setup-modal {
  transition: transform 0.3s cubic-bezier(0.34, 1.56, 0.64, 1), opacity 0.3s ease;
}
.modal-fade-enter-from,
.modal-fade-leave-to {
  opacity: 0;
}
.modal-fade-enter-from .setup-modal {
  transform: scale(0.9) translateY(20px);
  opacity: 0;
}
.modal-fade-leave-to .setup-modal {
  transform: scale(0.95);
  opacity: 0;
}

/* Overlay */
.modal-overlay {
  position: fixed;
  inset: 0;
  z-index: 100;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(10, 10, 20, 0.65);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
}

/* Modal Card */
.setup-modal {
  position: relative;
  width: 460px;
  padding: 40px 40px 32px;
  border-radius: 24px;
  background: #1e1e2e;
  border: 1px solid rgba(255, 255, 255, 0.08);
  text-align: center;
  overflow: visible;
  box-shadow:
    0 24px 80px rgba(0, 0, 0, 0.5),
    0 0 0 1px rgba(255, 255, 255, 0.05) inset;
}

.modal-glow {
  position: absolute;
  top: -40%;
  left: 50%;
  transform: translateX(-50%);
  width: 300px;
  height: 300px;
  background: radial-gradient(circle, rgba(99, 102, 241, 0.25) 0%, transparent 70%);
  pointer-events: none;
  filter: blur(40px);
  z-index: -1;
}

/* Header — flex row: icon left, text right */
.modal-header {
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 18px;
  margin-bottom: 32px;
}

.icon-ring {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 64px;
  height: 64px;
  min-width: 64px;
  border-radius: 50%;
  background: rgba(99, 102, 241, 0.12);
  border: 2px solid rgba(99, 102, 241, 0.25);
}

.modal-icon {
  font-size: 2.2rem;
  filter: drop-shadow(0 0 12px rgba(99, 102, 241, 0.5));
}

.header-text {
  display: flex;
  flex-direction: column;
  text-align: left;
}

.modal-title {
  display: block;
  margin: 0 0 8px 0;
  padding: 0;
  font-family: "Pretendard", sans-serif;
  font-size: 1.5rem;
  font-weight: 800;
  color: #f0f0ff;
  letter-spacing: -0.5px;
  line-height: 1.2;
}

.modal-sub {
  display: block;
  margin: 0;
  padding: 0;
  color: rgba(255, 255, 255, 0.5);
  font-weight: 500;
  font-size: 0.9rem;
  line-height: 1.3;
}

/* Stepper Row — 좌우 대칭 */
.stepper-row {
  display: flex;
  align-items: stretch;
  gap: 0;
  margin-bottom: 32px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid rgba(255, 255, 255, 0.06);
  border-radius: 18px;
  overflow: visible;
}

.stepper-card {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 24px 12px 20px;
  gap: 8px;
}

.stepper-divider {
  width: 1px;
  background: rgba(255, 255, 255, 0.08);
  align-self: stretch;
}

.stepper-label {
  font-weight: 700;
  font-size: 0.8rem;
  color: rgba(255, 255, 255, 0.4);
  text-transform: uppercase;
  letter-spacing: 1.5px;
}

.stepper-controls {
  display: flex;
  align-items: center;
  gap: 12px;
}

.stepper-btn {
  width: 36px;
  height: 36px;
  min-width: 36px;
  flex-shrink: 0;
  border-radius: 10px;
  border: 1px solid rgba(255, 255, 255, 0.2);
  background: rgba(255, 255, 255, 0.12);
  color: #ffffff;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.2s ease;
  padding: 0;
}

.btn-icon {
  font-size: 1.3rem;
  font-weight: 700;
  color: #ffffff;
  line-height: 1;
  user-select: none;
}

.stepper-btn:hover {
  background: rgba(99, 102, 241, 0.3);
  border-color: rgba(99, 102, 241, 0.5);
  transform: scale(1.08);
}

.stepper-btn:hover .btn-icon {
  color: #c7d2fe;
}

.stepper-btn:active {
  transform: scale(0.95);
}

.stepper-value {
  font-family: "Orbitron", sans-serif;
  font-size: 2.6rem;
  font-weight: 900;
  color: #ffffff;
  min-width: 48px;
  text-align: center;
  text-shadow: 0 0 30px rgba(99, 102, 241, 0.5), 0 0 60px rgba(99, 102, 241, 0.2);
  line-height: 1;
}

.stepper-unit {
  font-family: "Orbitron", sans-serif;
  font-size: 0.65rem;
  font-weight: 700;
  color: rgba(99, 102, 241, 0.6);
  letter-spacing: 2px;
}

/* Buttons */
.modal-actions {
  display: flex;
  gap: 12px;
}

.btn-cancel {
  flex: 1;
  padding: 15px 20px;
  border-radius: 14px;
  border: 1px solid rgba(255, 255, 255, 0.1);
  background: rgba(255, 255, 255, 0.04);
  font-weight: 700;
  font-size: 0.95rem;
  color: rgba(255, 255, 255, 0.45);
  cursor: pointer;
  transition: all 0.2s ease;
}

.btn-cancel:hover {
  background: rgba(255, 255, 255, 0.08);
  color: rgba(255, 255, 255, 0.7);
  border-color: rgba(255, 255, 255, 0.18);
}

.btn-start {
  flex: 2;
  padding: 15px 24px;
  border-radius: 14px;
  border: none;
  background: linear-gradient(135deg, #6366f1, #8b5cf6);
  font-weight: 800;
  font-size: 1rem;
  color: #fff;
  cursor: pointer;
  transition: all 0.25s ease;
  box-shadow: 0 8px 32px rgba(99, 102, 241, 0.35);
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
}

.btn-start:hover {
  transform: translateY(-2px);
  box-shadow: 0 12px 40px rgba(99, 102, 241, 0.5);
  background: linear-gradient(135deg, #7c7ff7, #9d78fa);
}

.btn-start:active {
  transform: translateY(0);
}

/* Responsive */
@media (max-width: 1100px) {
  .exercise-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

@media (max-width: 720px) {
  .exercise-grid {
    grid-template-columns: 1fr;
  }
  .hero-title {
    font-size: 1.8rem;
  }
}
</style>
