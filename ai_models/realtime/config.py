"""
Fit-Boss 실시간 운동 추론 설정
시연용 파라미터 조정 가능
"""

# ============================================================
# 시연용 설정 (조정 가능)
# ============================================================

# 기본 데미지 (보스 HP 100 기준, 3회 세트로 잡으려면 약 40 권장)
BASE_DAMAGE = 40

# 1세트당 횟수 (시연용 3회 고정)
REPS_PER_SET = 3

# ============================================================
# API 엔드포인트
# ============================================================
BACKEND_URL = "http://localhost:8000"
API_FRONTEND_DATA = "/api/v1/realtime/frontend-data"
API_SESSION_START = "/api/v1/realtime/session/start"
API_SESSION_END = "/api/v1/realtime/session/end"

# ============================================================
# Redis 설정
# ============================================================
REDIS_HOST = "localhost"
REDIS_PORT = 6379
REDIS_CHANNEL_PREFIX = "exercise:session"

# ============================================================
# 카메라 설정
# ============================================================
CAMERA_INDEX = 0
FRAME_WIDTH = 640
FRAME_HEIGHT = 480

# ============================================================
# 운동별 설정
# ============================================================
EXERCISE_CONFIG = {
    "squat": {
        "sports_id": 1,
        "name": "스쿼트",
        "error_weights": {
            "torso_upright": 20,        # 상체 숙임
            "back_not_rounded": 15,     # 허리 꺾임
            "back_not_hyperextended": 10,  # 허리 과신전
            "hip_not_too_back": 10,     # 엉덩이 뒤로
            "feet_grounded": 15,        # 발 들림
            "knee_tracking": 15,        # 무릎 안쪽 모임
            "depth_too_shallow": 15,    # LSTM: 스쿼트 깊이 부족
            "weight_imbalance": 10,     # LSTM: 좌우 불균형
        }
    },
    "dumbbell_curl": {
        "sports_id": 2,
        "name": "덤벨컬",
        "error_weights": {
            "spine_neutral": 35,        # 상체 반동
            "elbow_fixed": 25,          # 팔꿈치 흔들림
            "no_shrug": 20,             # 어깨 으쓱
            "wrist_neutral": 12,        # 손목 꺾임
            "rom_ok": 8,                # 가동범위 부족
        }
    },
    "side_lunge": {
        "sports_id": 3,
        "name": "사이드런지",
        "error_weights": {
            "torso_upright": 20,        # 상체 기울어짐
            "knee_safe": 20,            # 무릎이 발끝 넘김
            "pelvis_stable": 15,        # 골반 기울어짐
            "opposite_leg_straight": 15,  # 반대쪽 다리
            "heel_grounded": 15,        # 뒤꿈치 들림
            "rom_ok": 15,               # 런지 깊이 부족
        }
    }
}

# ============================================================
# 근활성도 모델 설정
# ============================================================
EMG_MODEL_CONFIG = {
    "squat": {
        "model_path": "projects/스쿼트모델_경량화_ai모델/best_lower_motion.pth",
        "scale_params": "projects/스쿼트모델_경량화_ai모델/scale_params_motion.json",
        "target_muscles": ["quadriceps", "hamstrings", "glutes"]
    },
    "dumbbell_curl": {
        "model_path": "projects/덤벨컬모델_경량화_ai모델/best_bicep_3d.pth",
        "scale_params": "projects/덤벨컬모델_경량화_ai모델/scale_params_3d.json",
        "target_muscles": ["biceps"]
    },
    "side_lunge": {
        "model_path": "projects/사이드런지모델_경량화_ai모델/best_sidelunge_motion.pth",
        "scale_params": "projects/사이드런지모델_경량화_ai모델/scale_params_motion.json",
        "target_muscles": ["quadriceps", "adductors", "glutes"]
    }
}
