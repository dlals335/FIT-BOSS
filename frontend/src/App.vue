<script setup>
import { RouterView } from "vue-router";
</script>

<template>
  <RouterView />
</template>

<style>
/* [전역 스타일 설정]
  각 페이지(LoginView, LobbyView)가 화면을 꽉 채우도록(100vh) 하기 위해
  기본 여백을 없애고 높이를 100%로 잡습니다.
*/
html,
body,
#app {
  margin: 0;
  padding: 0;
  width: 100%;
  height: 100%;
  font-family:
    "Pretendard", "Noto Sans KR", sans-serif; /* 폰트는 취향껏 변경 */
}

/* Vite 기본 스타일 리셋 (중앙 정렬 해제) */
#app {
  max-width: none;
  margin: 0;
  padding: 0;
  text-align: left;
}
</style>
