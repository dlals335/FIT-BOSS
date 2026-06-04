<template>
  <div class="result-container">
    <div class="glass-panel result-card">
      <h1 class="result-title">{{ exerciseName }}</h1>
      <p class="result-subtitle">운동 완료!</p>

      <!-- 점수 표시 -->
      <!-- Score Removed -->

      <!-- 핵심 지표 3개 -->
      <div class="stats-row">
        <div class="stat-card">
          <div class="stat-icon">💪</div>
          <div class="stat-value">{{ resultData.muscleActivity }}%</div>
          <div class="stat-label">평균 근활성도</div>
        </div>
        <div class="stat-card">
          <div class="stat-icon">🎯</div>
          <div class="stat-value">{{ resultData.accuracyScore }}%</div>
          <div class="stat-label">평균 정확도</div>
        </div>
        <div class="stat-card">
          <div class="stat-icon">🔥</div>
          <div class="stat-value">{{ Number(resultData.burnedCalories).toFixed(1) }} kcal</div>
          <div class="stat-label">소모 칼로리</div>
        </div>
      </div>

      <!-- 상세 정보 -->
      <div class="info-grid">
        <div class="info-item">
          <span class="label">운동 시간</span>
          <span class="value">{{ formattedDuration }}</span>
        </div>
        <div class="info-item">
          <span class="label">총 세트</span>
          <span class="value">{{ resultData.setCount }} 세트</span>
        </div>
        <div class="info-item">
          <span class="label">총 횟수</span>
          <span class="value">{{ resultData.repCount }} 회</span>
        </div>
      </div>

      <!-- 버튼 -->
      <div class="action-buttons">
        <button class="btn-primary" @click="goToLobby">로비로 돌아가기</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import axios from 'axios';

const route = useRoute();
const router = useRouter();
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL;

const exerciseNames = {
  squat: '스쿼트',
  dumbbell_curl: '덤벨 컬',
  side_lunge: '사이드 런지',
};

const resultData = ref({
  burnedCalories: 0,
  durationSeconds: 0,
  setCount: 0,
  repCount: 0,
  sportName: '운동',
  muscleActivity: 0,
  accuracyScore: 0,
});

const exerciseName = computed(() => {
  const type = route.query.exerciseType;
  return exerciseNames[type] || resultData.value.sportName || '운동';
});

const formattedDuration = computed(() => {
  const total = resultData.value.durationSeconds;
  const m = Math.floor(total / 60).toString().padStart(2, '0');
  const s = (total % 60).toString().padStart(2, '0');
  return `${m}:${s}`;
});

const fetchResult = async (logId) => {
  try {
    const res = await axios.get(`${API_BASE_URL}/realtime/result/${logId}`);
    const d = res.data;
    // [Fix] API 응답이 0이거나 없으면 query param 값(prev) 유지
    // duration/calories는 GameLog 연결 실패 시 0이 될 수 있으므로 || 사용
    const prev = resultData.value;
    resultData.value = {
      muscleActivity: d.muscle_activity ?? prev.muscleActivity,
      accuracyScore: d.accuracy_score ?? prev.accuracyScore,
      burnedCalories: d.burned_calories || prev.burnedCalories,  // 0이면 prev 사용
      durationSeconds: d.duration_seconds || prev.durationSeconds,  // 0이면 prev 사용
      setCount: prev.setCount,  // [Fix] API가 +1된 값을 반환하므로 query param(목표 세트) 유지
      repCount: d.rep_count ?? prev.repCount,
      sportName: d.sport_name ?? prev.sportName,
    };
  } catch (e) {
    console.error('[Result] API fetch failed, using query params:', e);
  }
};

onMounted(async () => {
  // 1. query params에서 즉시 표시 (빠른 렌더링)
  const q = route.query;
  resultData.value = {
    muscleActivity: Math.round(Number(q.avgEmg) || 0),
    accuracyScore: Math.round(Number(q.avgAccuracy) || 0),
    burnedCalories: Number(q.burnedCalories) || 0,
    durationSeconds: Number(q.duration) || 0,
    setCount: Number(q.totalSets) || 1,  // [Fix] query param에서 세트 수도 받음
    repCount: Number(q.totalReps) || 0,
    sportName: exerciseNames[q.exerciseType] || '운동',
  };

  // 2. logId가 있으면 백엔드에서 정확한 데이터 가져오기
  const logId = q.logId;
  if (logId && logId !== '0') {
    await fetchResult(logId);
  }
});

const goToLobby = () => {
  router.push('/lobby');
};
</script>

<style scoped>
@import url("https://fonts.googleapis.com/css2?family=Orbitron:wght@400;700;900&family=Pretendard:wght@300;400;700&display=swap");

.result-container {
  width: 100vw;
  height: 100vh;
  display: flex;
  justify-content: center;
  align-items: center;
  background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
  color: white;
  font-family: "Pretendard", sans-serif;
}

.glass-panel {
  background: rgba(255, 255, 255, 0.08);
  backdrop-filter: blur(12px);
  border-radius: 24px;
  padding: 40px 36px;
  width: 480px;
  max-width: 90vw;
  text-align: center;
  border: 1px solid rgba(255, 255, 255, 0.15);
  box-shadow: 0 8px 40px rgba(0, 0, 0, 0.4);
}

.result-title {
  font-family: "Orbitron", sans-serif;
  font-size: 1.8rem;
  margin-bottom: 4px;
  background: linear-gradient(45deg, #00f260, #0575e6);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  font-weight: 900;
  letter-spacing: 1px;
}

.result-subtitle {
  font-size: 1rem;
  color: rgba(255, 255, 255, 0.5);
  margin-bottom: 24px;
}

.score-display {
  margin: 20px 0 28px;
}

.score-label {
  font-size: 0.95rem;
  color: #a0a0a0;
  margin-bottom: 6px;
}

.score-value {
  font-family: "Orbitron", sans-serif;
  font-size: 3.5rem;
  font-weight: 900;
  color: #fff;
  text-shadow: 0 0 30px rgba(0, 242, 96, 0.4);
}

/* 핵심 지표 3개 */
.stats-row {
  display: flex;
  gap: 12px;
  margin-bottom: 24px;
}

.stat-card {
  flex: 1;
  background: rgba(255, 255, 255, 0.06);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 16px;
  padding: 16px 8px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
}

.stat-icon {
  font-size: 1.6rem;
}

.stat-value {
  font-family: "Orbitron", sans-serif;
  font-size: 1.15rem;
  font-weight: 700;
  color: #fff;
}

.stat-label {
  font-size: 0.72rem;
  color: rgba(255, 255, 255, 0.5);
  font-weight: 600;
}

/* 상세 정보 */
.info-grid {
  margin-bottom: 28px;
  padding: 16px 20px;
  background: rgba(0, 0, 0, 0.2);
  border-radius: 14px;
}

.info-item {
  display: flex;
  justify-content: space-between;
  padding: 8px 0;
}

.info-item + .info-item {
  border-top: 1px solid rgba(255, 255, 255, 0.08);
}

.info-item .label {
  font-size: 0.9rem;
  color: rgba(255, 255, 255, 0.5);
}

.info-item .value {
  font-size: 0.9rem;
  font-weight: 700;
  color: #fff;
}

/* 버튼 */
.btn-primary {
  width: 100%;
  padding: 16px;
  border: none;
  border-radius: 14px;
  background: linear-gradient(45deg, #00f260, #0575e6);
  color: white;
  font-size: 1.05rem;
  font-weight: 700;
  cursor: pointer;
  transition: transform 0.2s, box-shadow 0.2s;
}

.btn-primary:hover {
  transform: translateY(-2px);
  box-shadow: 0 6px 20px rgba(0, 242, 96, 0.35);
}

.btn-primary:active {
  transform: translateY(0);
}
</style>
