import { createRouter, createWebHistory } from 'vue-router'
import LoginView from '../views/users/LoginView.vue'
import AuthCallbackView from '../views/users/AuthCallbackView.vue'
import OnboardingView from '../views/users/OnboardingView.vue'
import LobbyView from '../views/users/LobbyView.vue'
import MyPageView from '../views/users/MyPageView.vue'
import RankingView from '../views/game/RankingView.vue'
import MuscleSyncView from '../views/health/MuscleSyncView.vue'


const router = createRouter({
    history: createWebHistory(import.meta.env.BASE_URL),
    routes: [
        {
            path: '/',
            name: 'login',
            component: LoginView,
        },
        {
            path: '/auth/callback',
            name: 'callback',
            component: AuthCallbackView
        },
        {
            path: '/onboarding',
            name: 'onboarding',
            component: OnboardingView
            // 여기에 나중에 '로그인 안 했으면 접근 불가' 가드(Navigation Guard)를 추가하면 좋습니다.
        },
        {
            path: '/lobby',
            name: 'lobby',
            component: LobbyView
        },
        {
            path: '/mypage',
            name: 'mypage',
            component: MyPageView
        },

        {
            path: '/rank',
            name: 'rank',
            component: RankingView
        },
        {
            path: '/muscle-sync',
            name: 'MuscleSync',
            component: MuscleSyncView
        },
        {
            path: '/exercise-select',
            name: 'exercise-select',
            component: () => import('../views/modes/ExerciseSelectView.vue')
        },
        {
            path: '/general-mode',
            name: 'general-mode',
            component: () => import('../views/modes/GeneralModeView.vue')
        },
        {
            path: '/result',
            name: 'result',
            component: () => import('../views/ResultView.vue')
        },
        {
            path: '/error/500',
            name: 'ServerError',
            component: () => import('../views/errors/ServerErrorView.vue')
        },
        {
            path: '/:pathMatch(.*)*',
            name: 'NotFound',
            component: () => import('../views/errors/NotFoundView.vue')
        }
    ]
})

export default router