<template>
  <div class="chart-container">
    <!-- Header -->
    <div class="chart-header">
      <div class="header-left">
        <div class="header-icon-wrap">
          <span class="header-icon">📊</span>
        </div>
        <div>
          <h3 class="chart-title">운동 로그 분석</h3>
          <p class="chart-subtitle-text">근활성도 기반 퍼포먼스 트래킹</p>
        </div>
      </div>
      <div class="period-selector">
        <button
          :class="['period-btn', { active: selectedPeriod === 7 }]"
          @click="changePeriod(7)"
        >7일</button>
        <button
          :class="['period-btn', { active: selectedPeriod === 14 }]"
          @click="changePeriod(14)"
        >14일</button>
      </div>
    </div>

    <!-- Loading State -->
    <div v-if="loading" class="loading-state">
      <div class="loader"></div>
      <p>데이터를 불러오는 중...</p>
    </div>

    <!-- No Data State -->
    <div v-else-if="!hasData" class="no-data-state">
      <div class="no-data-icon">📊</div>
      <p>아직 운동 기록이 없습니다</p>
      <span class="no-data-sub">운동을 시작하면 여기에 그래프가 나타납니다!</span>
    </div>

    <!-- Charts -->
    <div v-else class="charts-wrapper">
      <!-- Stats Summary (Top) -->
      <div class="stats-summary">
        <div class="stat-item">
          <div class="stat-icon-wrap fire">
            <span>🔥</span>
          </div>
          <div class="stat-content">
            <span class="stat-value">{{ todayCalories }}<small>kcal</small></span>
            <span class="stat-label">오늘 소모 칼로리</span>
          </div>
        </div>
        <div class="stat-item">
          <div class="stat-icon-wrap muscle">
            <span>💪</span>
          </div>
          <div class="stat-content">
            <span class="stat-value">{{ avgActivity }}</span>
            <span class="stat-label">평균 근활성도</span>
          </div>
        </div>
        <div class="stat-item">
          <div class="stat-icon-wrap calendar">
            <span>📅</span>
          </div>
          <div class="stat-content">
            <span class="stat-value">{{ totalCalories }}<small>kcal</small></span>
            <span class="stat-label">{{ selectedPeriod }}일 총 소모</span>
          </div>
        </div>
      </div>

      <!-- Line Chart: 일일 근활성도 추이 -->
      <div class="chart-card line-chart-card">
        <div class="card-header">
          <h4 class="chart-subtitle">📈 일일 근활성도 추이</h4>
          <span class="trend-badge" :class="trendClass">{{ trendText }}</span>
        </div>
        <div class="chart-wrapper">
          <Line :data="lineChartData" :options="lineChartOptions" />
        </div>
      </div>

      <!-- Bar Chart: 일일 소모 칼로리 -->
      <div class="chart-card bar-chart-card calorie-card">
        <div class="card-header">
          <h4 class="chart-subtitle">🔥 일일 소모 칼로리 (kcal)</h4>
          <span class="calorie-formula">MET × 3.5 × 체중 × 분 ÷ 200</span>
        </div>
        <div class="chart-wrapper">
          <Bar :data="barChartData" :options="barChartOptions" />
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch } from 'vue';
import { Line, Bar } from 'vue-chartjs';
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  BarElement,
  Title,
  Tooltip,
  Legend,
  Filler
} from 'chart.js';
import axios from 'axios';

// Chart.js 등록
ChartJS.register(
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  BarElement,
  Title,
  Tooltip,
  Legend,
  Filler
);

const props = defineProps({
  userId: {
    type: [Number, String],
    required: true
  }
});

const loading = ref(true);
const selectedPeriod = ref(7);
const chartData = ref(null);

// 데이터 존재 여부
const hasData = computed(() => {
  return chartData.value?.daily_data?.length > 0;
});

// 통계 요약
const totalCalories = computed(() => Math.round(chartData.value?.total_calories || 0));
const todayCalories = computed(() => {
  if (!chartData.value?.daily_data?.length) return 0;
  const today = new Date().toISOString().slice(0, 10);
  const todayData = chartData.value.daily_data.find(d => d.date === today);
  return todayData ? Math.round(todayData.calories) : 0;
});
const activeDays = computed(() => chartData.value?.daily_data?.length || 0);
const avgActivity = computed(() => {
  if (!chartData.value?.daily_data?.length) return 0;
  const sum = chartData.value.daily_data.reduce((acc, d) => acc + d.avg_muscle_activity, 0);
  return Math.round(sum / chartData.value.daily_data.length);
});

// 트렌드 계산
const trendClass = computed(() => {
  if (!chartData.value?.daily_data?.length || chartData.value.daily_data.length < 2) return 'neutral';
  const data = chartData.value.daily_data;
  const recent = data[data.length - 1]?.avg_muscle_activity || 0;
  const older = data[0]?.avg_muscle_activity || 0;
  if (recent > older * 1.1) return 'up';
  if (recent < older * 0.9) return 'down';
  return 'neutral';
});

const trendText = computed(() => {
  const cls = trendClass.value;
  if (cls === 'up') return '↑ 상승 중';
  if (cls === 'down') return '↓ 하락 중';
  return '→ 유지 중';
});

// Line Chart 데이터 (Area Chart 스타일)
const lineChartData = computed(() => ({
  labels: chartData.value?.daily_data?.map(d => d.date.slice(5)) || [],
  datasets: [
    {
      label: '근활성도',
      data: chartData.value?.daily_data?.map(d => d.avg_muscle_activity) || [],
      borderColor: '#a855f7',
      backgroundColor: (context) => {
        const ctx = context.chart.ctx;
        const gradient = ctx.createLinearGradient(0, 0, 0, 250);
        gradient.addColorStop(0, 'rgba(168, 85, 247, 0.4)');
        gradient.addColorStop(0.5, 'rgba(168, 85, 247, 0.15)');
        gradient.addColorStop(1, 'rgba(168, 85, 247, 0)');
        return gradient;
      },
      borderWidth: 3,
      tension: 0.4,
      fill: true,
      pointBackgroundColor: '#a855f7',
      pointBorderColor: '#fff',
      pointBorderWidth: 2,
      pointRadius: 6,
      pointHoverRadius: 10,
      pointHoverBackgroundColor: '#ff0080',
      pointHoverBorderColor: '#fff',
      pointHoverBorderWidth: 3
    },
    {
      label: '목표선 (70)',
      data: chartData.value?.daily_data?.map(() => 70) || [],
      borderColor: 'rgba(255, 0, 128, 0.6)',
      borderWidth: 2,
      borderDash: [8, 4],
      pointRadius: 0,
      fill: false
    }
  ]
}));

// Line Chart 옵션
const lineChartOptions = {
  responsive: true,
  maintainAspectRatio: false,
  interaction: {
    intersect: false,
    mode: 'index'
  },
  plugins: {
    legend: {
      display: true,
      position: 'top',
      align: 'end',
      labels: {
        color: 'rgba(255, 255, 255, 0.7)',
        font: { size: 11, weight: '500' },
        usePointStyle: true,
        pointStyle: 'circle',
        padding: 16
      }
    },
    tooltip: {
      backgroundColor: 'rgba(0, 0, 0, 0.85)',
      titleColor: '#fff',
      bodyColor: '#fff',
      padding: 14,
      cornerRadius: 12,
      titleFont: { size: 13, weight: '600' },
      bodyFont: { size: 12 },
      displayColors: true,
      boxPadding: 6
    }
  },
  scales: {
    x: {
      grid: {
        color: 'rgba(255, 255, 255, 0.05)',
        drawBorder: false
      },
      ticks: {
        color: 'rgba(255, 255, 255, 0.6)',
        font: { size: 11 }
      }
    },
    y: {
      min: 0,
      max: 100,
      grid: {
        color: 'rgba(255, 255, 255, 0.05)',
        drawBorder: false
      },
      ticks: {
        color: 'rgba(255, 255, 255, 0.6)',
        font: { size: 11 },
        stepSize: 20
      }
    }
  }
};

// Bar Chart 데이터 (칼로리 - 오렌지/레드 그라데이션)
const barChartData = computed(() => {
  const data = chartData.value?.daily_data || [];
  const maxCalories = Math.max(...data.map(d => d.calories || 0), 1);

  return {
    labels: data.map(d => d.date.slice(5)),
    datasets: [
      {
        label: '소모 칼로리 (kcal)',
        data: data.map(d => Math.round(d.calories || 0)),
        backgroundColor: (context) => {
          const ctx = context.chart.ctx;
          const gradient = ctx.createLinearGradient(0, 0, 0, 300);
          gradient.addColorStop(0, 'rgba(255, 120, 50, 0.9)');
          gradient.addColorStop(0.5, 'rgba(255, 80, 80, 0.7)');
          gradient.addColorStop(1, 'rgba(255, 50, 100, 0.5)');
          return gradient;
        },
        borderColor: data.map((d) => {
          const intensity = (d.calories || 0) / maxCalories;
          return intensity > 0.7 ? '#ff4444' : '#ff8844';
        }),
        borderWidth: 2,
        borderRadius: 8,
        hoverBackgroundColor: '#ff4444',
        hoverBorderColor: '#fff'
      }
    ]
  };
});

// Bar Chart 옵션 (칼로리용)
const barChartOptions = {
  responsive: true,
  maintainAspectRatio: false,
  plugins: {
    legend: {
      display: false
    },
    tooltip: {
      backgroundColor: 'rgba(0, 0, 0, 0.85)',
      titleColor: '#fff',
      bodyColor: '#fff',
      padding: 14,
      cornerRadius: 12,
      callbacks: {
        label: (ctx) => `소모 칼로리: ${ctx.raw} kcal`
      }
    }
  },
  scales: {
    x: {
      grid: { display: false },
      ticks: {
        color: 'rgba(255, 255, 255, 0.6)',
        font: { size: 11 }
      }
    },
    y: {
      grid: {
        color: 'rgba(255, 255, 255, 0.05)',
        drawBorder: false
      },
      ticks: {
        color: 'rgba(255, 255, 255, 0.6)',
        font: { size: 11 },
        callback: (value) => `${value}`
      }
    }
  }
};

// 데이터 로드
const fetchData = async () => {
  loading.value = true;
  try {
    const token = localStorage.getItem('accessToken');
    const res = await axios.get(
      `${import.meta.env.VITE_API_BASE_URL}/llm/stats/${props.userId}`,
      {
        params: { days: selectedPeriod.value },
        headers: { Authorization: `Bearer ${token}` }
      }
    );
    chartData.value = res.data;
  } catch (err) {
    console.error('차트 데이터 로드 실패:', err);
    chartData.value = null;
  } finally {
    loading.value = false;
  }
};

// 기간 변경
const changePeriod = (days) => {
  selectedPeriod.value = days;
  fetchData();
};

onMounted(() => {
  if (props.userId) {
    fetchData();
  }
});

watch(() => props.userId, (newVal) => {
  if (newVal) fetchData();
});
</script>

<style scoped>
.chart-container {
  background: linear-gradient(135deg, rgba(30, 20, 50, 0.9), rgba(20, 10, 40, 0.95));
  backdrop-filter: blur(20px);
  border: 1px solid rgba(168, 85, 247, 0.2);
  border-radius: 24px;
  padding: 28px;
  margin-top: 28px;
  box-shadow:
    0 8px 32px rgba(106, 17, 203, 0.2),
    0 0 60px rgba(168, 85, 247, 0.1),
    inset 0 1px 0 rgba(255, 255, 255, 0.1);
  position: relative;
  overflow: hidden;
}

.chart-container::before {
  content: '';
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(168, 85, 247, 0.5), transparent);
}

.chart-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 24px;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 14px;
}

.header-icon-wrap {
  width: 48px;
  height: 48px;
  border-radius: 14px;
  background: linear-gradient(135deg, rgba(168, 85, 247, 0.3), rgba(255, 0, 128, 0.2));
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 1.5rem;
  box-shadow: 0 4px 15px rgba(168, 85, 247, 0.3);
}

.chart-title {
  font-size: 1.3rem;
  font-weight: 700;
  color: #fff;
  margin: 0;
  text-shadow: 0 2px 10px rgba(168, 85, 247, 0.3);
}

.chart-subtitle-text {
  font-size: 0.85rem;
  color: rgba(255, 255, 255, 0.5);
  margin: 4px 0 0;
}

.period-selector {
  display: flex;
  gap: 8px;
  background: rgba(0, 0, 0, 0.3);
  padding: 4px;
  border-radius: 12px;
}

.period-btn {
  padding: 8px 20px;
  border-radius: 10px;
  border: none;
  background: transparent;
  color: rgba(255, 255, 255, 0.6);
  font-size: 0.85rem;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.3s ease;
}

.period-btn:hover {
  color: #fff;
  background: rgba(168, 85, 247, 0.2);
}

.period-btn.active {
  background: linear-gradient(135deg, #6a11cb, #a855f7);
  color: #fff;
  box-shadow: 0 4px 15px rgba(106, 17, 203, 0.4);
}

/* Loading & No Data */
.loading-state,
.no-data-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 80px 20px;
  color: rgba(255, 255, 255, 0.6);
}

.loader {
  width: 48px;
  height: 48px;
  border: 3px solid rgba(168, 85, 247, 0.2);
  border-top-color: #a855f7;
  border-radius: 50%;
  animation: spin 1s linear infinite;
  margin-bottom: 20px;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.no-data-icon {
  font-size: 4rem;
  margin-bottom: 16px;
  opacity: 0.5;
}

.no-data-sub {
  font-size: 0.85rem;
  opacity: 0.5;
}

/* Stats Summary */
.stats-summary {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
  margin-bottom: 24px;
}

.stat-item {
  background: linear-gradient(135deg, rgba(40, 30, 60, 0.8), rgba(30, 20, 50, 0.9));
  border: 1px solid rgba(168, 85, 247, 0.15);
  border-radius: 16px;
  padding: 20px;
  display: flex;
  align-items: center;
  gap: 16px;
  transition: all 0.3s ease;
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.2);
}

.stat-item:hover {
  transform: translateY(-4px);
  border-color: rgba(168, 85, 247, 0.4);
  box-shadow: 0 8px 30px rgba(106, 17, 203, 0.3);
}

.stat-icon-wrap {
  width: 52px;
  height: 52px;
  border-radius: 14px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 1.6rem;
}

.stat-icon-wrap.fire {
  background: linear-gradient(135deg, rgba(255, 100, 50, 0.3), rgba(255, 50, 50, 0.2));
  box-shadow: 0 4px 15px rgba(255, 100, 50, 0.2);
}

.stat-icon-wrap.muscle {
  background: linear-gradient(135deg, rgba(168, 85, 247, 0.3), rgba(106, 17, 203, 0.2));
  box-shadow: 0 4px 15px rgba(168, 85, 247, 0.2);
}

.stat-icon-wrap.calendar {
  background: linear-gradient(135deg, rgba(50, 200, 150, 0.3), rgba(50, 150, 200, 0.2));
  box-shadow: 0 4px 15px rgba(50, 200, 150, 0.2);
}

.stat-content {
  display: flex;
  flex-direction: column;
}

.stat-value {
  font-size: 1.8rem;
  font-weight: 800;
  background: linear-gradient(135deg, #fff, rgba(255, 255, 255, 0.8));
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
  line-height: 1.1;
}

.stat-value small {
  font-size: 0.7rem;
  font-weight: 500;
  opacity: 0.7;
}

.stat-label {
  font-size: 0.85rem;
  color: rgba(255, 255, 255, 0.5);
  margin-top: 4px;
}

/* Chart Cards */
.charts-wrapper {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.chart-card {
  background: linear-gradient(135deg, rgba(40, 30, 60, 0.6), rgba(30, 20, 50, 0.8));
  border: 1px solid rgba(168, 85, 247, 0.15);
  border-radius: 20px;
  padding: 24px;
  box-shadow:
    0 8px 32px rgba(0, 0, 0, 0.2),
    inset 0 1px 0 rgba(255, 255, 255, 0.05);
  transition: all 0.3s ease;
}

.chart-card:hover {
  border-color: rgba(168, 85, 247, 0.3);
  box-shadow:
    0 12px 40px rgba(106, 17, 203, 0.2),
    inset 0 1px 0 rgba(255, 255, 255, 0.05);
}

/* Calorie card special styling */
.chart-card.calorie-card {
  border-color: rgba(255, 100, 50, 0.2);
}

.chart-card.calorie-card:hover {
  border-color: rgba(255, 100, 50, 0.4);
  box-shadow:
    0 12px 40px rgba(255, 80, 50, 0.15),
    inset 0 1px 0 rgba(255, 255, 255, 0.05);
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
}

.chart-subtitle {
  font-size: 1rem;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.9);
  margin: 0;
}

.trend-badge {
  padding: 6px 14px;
  border-radius: 20px;
  font-size: 0.8rem;
  font-weight: 600;
}

.trend-badge.up {
  background: rgba(50, 200, 100, 0.2);
  color: #50e88a;
  border: 1px solid rgba(50, 200, 100, 0.3);
}

.trend-badge.down {
  background: rgba(255, 80, 80, 0.2);
  color: #ff6b6b;
  border: 1px solid rgba(255, 80, 80, 0.3);
}

.trend-badge.neutral {
  background: rgba(255, 200, 50, 0.2);
  color: #ffc832;
  border: 1px solid rgba(255, 200, 50, 0.3);
}

.calorie-formula {
  font-size: 0.75rem;
  color: rgba(255, 150, 100, 0.7);
  background: rgba(255, 100, 50, 0.15);
  padding: 6px 12px;
  border-radius: 8px;
  border: 1px solid rgba(255, 100, 50, 0.2);
}

.chart-wrapper {
  height: 260px;
}

@media (max-width: 768px) {
  .chart-header {
    flex-direction: column;
    gap: 16px;
    align-items: flex-start;
  }

  .stats-summary {
    grid-template-columns: 1fr;
  }

  .chart-wrapper {
    height: 200px;
  }

  .stat-item {
    padding: 16px;
  }

  .stat-value {
    font-size: 1.6rem;
  }
}
</style>
