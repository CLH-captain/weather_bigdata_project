import { createRouter, createWebHistory } from 'vue-router'
import { useUserStore } from '../stores/user'

const routes = [
  { path: '/', redirect: '/dashboard' },
  { path: '/login', name: 'Login', component: () => import('../views/Login.vue'), meta: { requiresAuth: false } },
  { path: '/dashboard', name: 'Dashboard', component: () => import('../views/Dashboard.vue'), meta: { requiresAuth: true } },
  { path: '/weather', name: 'Weather', component: () => import('../views/Weather.vue'), meta: { requiresAuth: true } },
  { path: '/air-quality', name: 'AirQuality', component: () => import('../views/AirQuality.vue'), meta: { requiresAuth: true } },
  { path: '/industry', name: 'Industry', component: () => import('../views/Industry.vue'), meta: { requiresAuth: true } },
  { path: '/prediction', name: 'Prediction', component: () => import('../views/Prediction.vue'), meta: { requiresAuth: true } },
  { path: '/ai-chat', name: 'AIChat', component: () => import('../views/AIChat.vue'), meta: { requiresAuth: true } },
  { path: '/warnings', name: 'Warnings', component: () => import('../views/Warnings.vue'), meta: { requiresAuth: true } },
  { path: '/query', name: 'Query', component: () => import('../views/Query.vue'), meta: { requiresAuth: true } },
  { path: '/city-rank', name: 'CityRank', component: () => import('../views/CityRank.vue'), meta: { requiresAuth: true } },
  { path: '/map', redirect: '/dashboard' },
  { path: '/realtime', name: 'RealTime', component: () => import('../views/RealTime.vue'), meta: { requiresAuth: true } },
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

router.beforeEach((to, from) => {
  const userStore = useUserStore()
  userStore.initUser()
  const requiresAuth = to.meta.requiresAuth
  const isLoggedIn = userStore.isLoggedIn()
  if (requiresAuth && !isLoggedIn) {
    return '/login'
  } else if (to.path === '/login' && isLoggedIn) {
    return '/dashboard'
  }
  return true
})

export default router
