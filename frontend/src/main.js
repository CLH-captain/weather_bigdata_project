import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import router from './router'
import axios from 'axios'
import './style.css'

const app = createApp(App)

// axios 不需要 baseURL，vite proxy 会自动转发 /api 请求
axios.interceptors.request.use(config => {
  const token = localStorage.getItem('token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

app.use(createPinia())
app.use(router)
app.mount('#app')
