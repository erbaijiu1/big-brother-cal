<template>
  <navigator class="admin-home-link" url="/pages/admin/index" open-type="reLaunch">
    <uni-icons type="home" size="17" color="#1764a8" />
    <text>管理首页</text>
  </navigator>
</template>

<style scoped>
.admin-home-link {
  position: fixed;
  top: env(safe-area-inset-top, 0px);
  right: 4px;
  z-index: 999;
  display: flex;
  align-items: center;
  gap: 4px;
  height: 44px;
  padding: 0 8px;
  font-size: 14px;
  color: #1764a8;
}
@media (max-width: 360px) {
  .admin-home-link { padding: 0 4px; font-size: 12px; }
}
</style>
