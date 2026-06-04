<template>
  <div class="modal-overlay" @click.self="$emit('close')">
    <div class="modal-container">
      <!-- Header -->
      <div class="modal-header">
        <div class="header-icon">🤖</div>
        <div class="header-text">
          <h2>AI 운동 루틴 추천</h2>
          <p>Gemini AI가 분석한 맞춤 운동입니다</p>
        </div>
        <button class="btn-close" @click="$emit('close')">✕</button>
      </div>

      <!-- Loading State -->
      <div v-if="loading" class="loading-state">
        <div class="loader"></div>
        <p class="loading-text">AI가 운동 루틴을 분석중입니다...</p>
        <p class="loading-sub">신체 정보와 운동 기록을 종합하고 있어요</p>
      </div>

      <!-- Error State -->
      <div v-else-if="error" class="error-state">
        <div class="error-icon">⚠️</div>
        <p class="error-text">{{ error }}</p>
        <button class="btn-retry" @click="fetchRecommendation">다시 시도</button>
      </div>

      <!-- Result State -->
      <div v-else-if="recommendation" class="result-state">
        <!-- Focus Area -->
        <div class="focus-section">
          <div class="focus-badge">{{ recommendation.focus_area }}</div>
          <p class="focus-reason">{{ recommendation.reasoning }}</p>
        </div>

        <!-- Exercise List -->
        <div class="exercise-list">
          <h3>추천 운동</h3>
          <div
            v-for="(exercise, idx) in recommendation.recommended_exercises"
            :key="idx"
            class="exercise-card"
          >
            <div class="exercise-header">
              <span class="exercise-number">{{ idx + 1 }}</span>
              <span class="exercise-name">{{ exercise.exercise_name }}</span>
              <span class="exercise-target">{{ exercise.target_muscle }}</span>
            </div>
            <div class="exercise-detail">
              <span class="detail-item">
                <strong>{{ exercise.sets }}</strong> 세트
              </span>
              <span class="detail-item">
                <strong>{{ exercise.reps }}</strong> 회
              </span>
            </div>
            <p class="exercise-reason">{{ exercise.reason }}</p>
          </div>
        </div>

        <!-- Next Suggestion -->
        <div class="suggestion-box">
          <div class="suggestion-icon">💡</div>
          <p>{{ recommendation.next_workout_suggestion }}</p>
        </div>
      </div>

      <!-- Footer -->
      <div class="modal-footer">
        <button class="btn-secondary" @click="$emit('close')">닫기</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue';
import axios from 'axios';

const props = defineProps({
  userId: {
    type: [Number, String],
    required: false,
    default: null
  },
  goal: {
    type: String,
    default: null
  }
});

const emit = defineEmits(['close']);

const loading = ref(true);
const error = ref(null);
const recommendation = ref(null);

const fetchRecommendation = async () => {
  loading.value = true;
  error.value = null;

  const token = localStorage.getItem('accessToken');
  if (!token) {
    error.value = '로그인이 필요합니다.';
    loading.value = false;
    return;
  }

  // user_id 검증
  const userId = Number(props.userId);
  if (!userId || isNaN(userId)) {
    error.value = '사용자 정보를 불러오는 중입니다. 잠시 후 다시 시도해주세요.';
    loading.value = false;
    return;
  }

  try {
    const res = await axios.post(
      `${import.meta.env.VITE_API_BASE_URL}/llm/recommend`,
      {
        user_id: userId,
        goal: props.goal
      },
      {
        headers: { Authorization: `Bearer ${token}` }
      }
    );
    recommendation.value = res.data;
  } catch (err) {
    console.error('AI 추천 실패:', err);
    error.value = err.response?.data?.detail || 'AI 추천을 가져오는데 실패했습니다.';
  } finally {
    loading.value = false;
  }
};

onMounted(() => {
  fetchRecommendation();
});
</script>

<style scoped>
.modal-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.6);
  backdrop-filter: blur(8px);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
  padding: 20px;
}

.modal-container {
  background: linear-gradient(145deg, #ffffff 0%, #f8f9ff 100%);
  border-radius: 24px;
  width: 100%;
  max-width: 520px;
  max-height: 85vh;
  overflow-y: auto;
  box-shadow: 0 25px 80px rgba(106, 17, 203, 0.25);
}

.modal-header {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 20px 24px;
  border-bottom: 1px solid rgba(106, 17, 203, 0.1);
  position: sticky;
  top: 0;
  background: inherit;
  z-index: 10;
}

.header-icon {
  font-size: 2rem;
}

.header-text h2 {
  margin: 0;
  font-size: 1.25rem;
  font-weight: 800;
  color: #1a1a2e;
}

.header-text p {
  margin: 2px 0 0;
  font-size: 0.85rem;
  color: #666;
}

.btn-close {
  margin-left: auto;
  width: 36px;
  height: 36px;
  border-radius: 50%;
  border: none;
  background: rgba(0, 0, 0, 0.05);
  font-size: 1.1rem;
  cursor: pointer;
  transition: 0.2s;
}

.btn-close:hover {
  background: rgba(0, 0, 0, 0.1);
}

/* Loading */
.loading-state {
  padding: 60px 24px;
  text-align: center;
}

.loader {
  width: 48px;
  height: 48px;
  border: 4px solid #f3f3f3;
  border-top: 4px solid #6a11cb;
  border-radius: 50%;
  animation: spin 1s linear infinite;
  margin: 0 auto 20px;
}

@keyframes spin {
  0% { transform: rotate(0deg); }
  100% { transform: rotate(360deg); }
}

.loading-text {
  font-size: 1.1rem;
  font-weight: 700;
  color: #1a1a2e;
  margin: 0;
}

.loading-sub {
  font-size: 0.9rem;
  color: #888;
  margin-top: 8px;
}

/* Error */
.error-state {
  padding: 40px 24px;
  text-align: center;
}

.error-icon {
  font-size: 3rem;
  margin-bottom: 12px;
}

.error-text {
  color: #e74c3c;
  font-weight: 600;
  margin-bottom: 16px;
}

.btn-retry {
  padding: 10px 24px;
  border-radius: 999px;
  border: none;
  background: linear-gradient(to right, #6a11cb, #ff0080);
  color: white;
  font-weight: 700;
  cursor: pointer;
}

/* Result */
.result-state {
  padding: 20px 24px;
}

.focus-section {
  text-align: center;
  margin-bottom: 24px;
}

.focus-badge {
  display: inline-block;
  padding: 8px 20px;
  border-radius: 999px;
  background: linear-gradient(to right, #6a11cb, #ff0080);
  color: white;
  font-weight: 800;
  font-size: 1rem;
  margin-bottom: 12px;
}

.focus-reason {
  color: #555;
  font-size: 0.95rem;
  line-height: 1.5;
}

.exercise-list h3 {
  font-size: 1rem;
  font-weight: 800;
  color: #1a1a2e;
  margin-bottom: 12px;
}

.exercise-card {
  background: rgba(106, 17, 203, 0.05);
  border: 1px solid rgba(106, 17, 203, 0.1);
  border-radius: 16px;
  padding: 16px;
  margin-bottom: 12px;
}

.exercise-header {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
}

.exercise-number {
  width: 26px;
  height: 26px;
  border-radius: 50%;
  background: linear-gradient(to right, #6a11cb, #ff0080);
  color: white;
  font-weight: 800;
  font-size: 0.85rem;
  display: flex;
  align-items: center;
  justify-content: center;
}

.exercise-name {
  font-weight: 800;
  color: #1a1a2e;
  font-size: 1.05rem;
}

.exercise-target {
  margin-left: auto;
  font-size: 0.8rem;
  padding: 4px 10px;
  border-radius: 999px;
  background: rgba(106, 17, 203, 0.1);
  color: #6a11cb;
  font-weight: 700;
}

.exercise-detail {
  display: flex;
  gap: 16px;
  margin-bottom: 8px;
}

.detail-item {
  font-size: 0.9rem;
  color: #666;
}

.detail-item strong {
  color: #1a1a2e;
  font-weight: 800;
}

.exercise-reason {
  font-size: 0.85rem;
  color: #888;
  margin: 0;
}

.suggestion-box {
  display: flex;
  gap: 12px;
  align-items: flex-start;
  padding: 16px;
  background: rgba(255, 193, 7, 0.1);
  border: 1px solid rgba(255, 193, 7, 0.3);
  border-radius: 16px;
  margin-top: 20px;
}

.suggestion-icon {
  font-size: 1.5rem;
}

.suggestion-box p {
  margin: 0;
  font-size: 0.9rem;
  color: #555;
  line-height: 1.5;
}

.modal-footer {
  padding: 16px 24px;
  border-top: 1px solid rgba(106, 17, 203, 0.1);
  display: flex;
  justify-content: flex-end;
}

.btn-secondary {
  padding: 10px 24px;
  border-radius: 999px;
  border: 1px solid rgba(106, 17, 203, 0.3);
  background: white;
  color: #6a11cb;
  font-weight: 700;
  cursor: pointer;
  transition: 0.2s;
}

.btn-secondary:hover {
  background: rgba(106, 17, 203, 0.05);
}
</style>
