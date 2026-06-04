import { createApp } from 'vue'
import App from './App.vue'
import router from './router'

// 부트스트랩 CSS 임포트 (이 줄 추가!)
import 'bootstrap/dist/css/bootstrap.min.css'
import 'bootstrap/dist/js/bootstrap.bundle.min.js'

import './style.css' // (선택) 커스텀 CSS

createApp(App).use(router).mount('#app')