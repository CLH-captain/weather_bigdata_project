<template>
  <div class="screen">
    <canvas ref="canvas" class="particles"></canvas>
    <header class="top-bar">
      <div class="top-left">
        <span class="logo-icon">⛅</span>
        <div>
          <h1 class="sys-title">智域天图 · 气象智能分析与灾害预警平台</h1>
          <p class="sys-sub">Zhiyu Tiantu · Meteo Analysis & Disaster Early Warning</p>
        </div>
      </div>
      <div class="top-center">
        <div class="center-time">{{ currentTime }}</div>
        <div class="center-date">{{ currentDate }}</div>
      </div>
      <div class="top-right">
        <div class="sys-stats">
          <div class="sstat" v-for="s in sysStats" :key="s.label">
            <span class="sstat-val">{{ s.value }}</span>
            <span class="sstat-lbl">{{ s.label }}</span>
          </div>
        </div>
        <div class="user-tag">
          <div class="user-dot">{{ userStore.user?.username?.charAt(0).toUpperCase() }}</div>
          <span class="uname">{{ userStore.user?.username }}</span>
          <span v-if="lastUpdate" class="last-update">🕐 {{ lastUpdate }}</span>
          <button @click="fetchData" class="btn-refresh" title="手动刷新实况">⟳</button>
          <button @click="logout" class="btn-exit">退出</button>
        </div>
      </div>
    </header>

    <main class="main-grid">
      <aside class="col-left">
        <div class="panel">
          <div class="panel-hd"><span class="dot c"></span>数据总览</div>
          <div class="ov-grid">
            <div class="ov-item" v-for="o in overview" :key="o.label">
              <div class="ov-val" :style="{color:o.color}">{{ o.value }}</div>
              <div class="ov-lbl">{{ o.label }}</div>
            </div>
          </div>
        </div>
        <div class="panel">
          <div class="panel-hd city-panel-hd">
            <span style="display: flex; align-items: center; gap: 0.5em;">
              <span class="dot g"></span>城市实况
            </span>
    
            <span class="city-hd-aqi">AQI</span>
          </div>
          <div class="city-list">
            <div class="city-row" v-for="c in realtimeWeather" :key="c.city" @click="openPanelCityDetail(c)" style="cursor:pointer">
              <span class="c-name">{{ c.city }}</span>
              <span class="c-wx">{{ c.weather }}</span>
              <span class="c-temp">{{ c.temp }}°</span>
              <span class="c-aqi" :class="aqiCls(c.aqi)" :title="c.aqi ? `空气质量 ${c.air_quality || ''}` : '当日暂无空气质量数据'">{{ c.aqi ?? '-' }}</span>
            </div>
          </div>
        </div>
        <!-- 城市详情弹窗 -->
        <transition name="fade">
          <div v-if="panelCityDetail" class="city-detail-modal">
            <div class="city-detail-overlay" @click="closePanelCityDetail"></div>
            <div class="city-detail-card">
              <CityDetailCard
                :city="panelCityDetail.city"
                :date-label="panelCityDetail.latest?.date || snapshotDateRef || ''"
                :latest="panelCityDetail.latest"
                :live="panelCityDetail.live"
                :loading="panelCityLoading"
                @close="closePanelCityDetail"
                @query="goPanelQuery"
                @analyze="goPanelWeather"
              />
            </div>
          </div>
        </transition>
        <div class="panel rank-panel">
          <div class="panel-hd panel-hd-split">
            <span>
              <span class="dot p"></span>
              <span style="margin-left:0.5em;">历史月度城市排名</span>
            </span>
   
            <router-link to="/city-rank" class="rank-link">全页查看</router-link>
          </div>
          <div class="rank-toolbar">
            <MonthSelect
              v-model="rankMonth"
              compact
              :max-year="maxPickerYear"
              @change="fetchCustomRank"
            />
            <select
              v-model="rankCategory"
              @change="onRankCategoryChange"
              class="rank-select rank-cat"
              :style="rankCategoryStyle"
            >
              <option v-for="g in rankMetricGroups" :key="g.label" :value="g.label">{{ g.label }}</option>
            </select>
            <select v-model="rankMetric" @change="fetchCustomRank" class="rank-select rank-metric" :title="rankMetricLabel">
              <option v-for="m in rankCategoryMetrics" :key="m.value" :value="m.value">{{ m.label }}</option>
            </select>
          </div>
          <div class="rank-meta">
            <span>{{ rankMeta.month || rankMonth }}</span>
            <span>{{ rankMeta.metricLabel }}</span>
          </div>
          <div v-if="rankLoading" class="rank-empty">正在加载排名...</div>
          <div v-else-if="!customRank.length" class="rank-empty">该月份暂无排名数据</div>
          <div v-else class="rank-list">
            <div class="rank-row" v-for="(item, idx) in customRank" :key="`${item.city}-${idx}`">
              <div class="rank-order" :class="{top3: idx < 3}">{{ idx + 1 }}</div>
              <div class="rank-main">
                <div class="rank-topline">
                  <span class="rank-city">{{ item.city }}</span>
                  <span class="rank-value">{{ formatRankValue(item.metric_value) }}{{ rankMeta.unit }}</span>
                </div>
                <div class="rank-bar-wrap">
                  <div class="rank-bar" :style="{ width: `${rankBarWidth(item.metric_value)}%`, background: getRankBarStyle(rankMetric, item.metric_value).bg, boxShadow: `0 0 14px ${getRankBarStyle(rankMetric, item.metric_value).shadow}` }"></div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </aside>

      <section class="col-center">
        <div class="center-inner">
          <!-- 左侧功能按键 -->
          <div class="side-nav">
            <router-link v-for="m in modules.slice(0,4)" :key="m.name" :to="m.path" class="side-card" :style="{'--cc':m.color}">
              <div class="sc-glow"></div>
              <div class="sc-icon">{{ m.icon }}</div>
              <div class="sc-name">{{ m.name }}</div>
              <div class="sc-desc">{{ m.desc }}</div>
              <div class="sc-count">{{ m.count }}</div>
            </router-link>
          </div>

          <!-- 中间大地图 -->
          <div class="map-panel">
            <div class="panel-hd">
              <span class="dot c"></span>全国实时热力地图
              <router-link to="/realtime" class="map-link" style="color:#10b981">🟢 实时大屏</router-link>
        
            </div>
            <!-- 图层切换按钮 -->
            <div class="map-layers">
              <button v-for="l in mapLayers" :key="l.key" 
                :class="{active:activeMapLayer===l.key}"
                @click="switchMapLayer(l.key)"
                :style="activeMapLayer===l.key?{borderColor:l.color,color:l.color,background:'rgba(0,0,0,0.4)'}:{}"
              >{{ l.label }}</button>
            </div>
            <div ref="inlineMapEl" class="inline-map"></div>
            <!-- 图例 -->
            <div class="map-legend">
              <div class="legend-title">{{ activeMapLayerInfo.label }}</div>
              <div class="legend-bar">
                <span>{{ activeMapLayerInfo.min }}</span>
                <div class="legend-gradient" :style="{background:activeMapLayerInfo.gradient}"></div>
                <span>{{ activeMapLayerInfo.max }}</span>
              </div>
            </div>
            <div v-if="mapCityLoading || mapCityDetail" class="map-popup">
              <CityDetailCard
                :city="mapCityDetail?.city || ''"
                :date-label="mapCityDetail?.latest?.date || snapshotDateRef || ''"
                :latest="mapCityDetail?.latest"
                :live="mapCityDetail?.live"
                :loading="mapCityLoading"
                @close="closeMapDetail"
                @query="goMapQuery"
                @analyze="goMapWeather"
              />
            </div>
          </div>

          <!-- 右侧功能按键 -->
          <div class="side-nav">
            <router-link v-for="m in modules.slice(4,9)" :key="m.name" :to="m.path" class="side-card" :style="{'--cc':m.color}">
              <div class="sc-glow"></div>
              <div class="sc-icon">{{ m.icon }}</div>
              <div class="sc-name">{{ m.name }}</div>
              <div class="sc-desc">{{ m.desc }}</div>
              <div class="sc-count">{{ m.count }}</div>
            </router-link>
          </div>
        </div>
      </section>

      <aside class="col-right">
        <div class="panel">
          <div class="panel-hd"><span class="dot y"></span>系统状态</div>
          <div class="st-list">
            <div class="st-row" v-for="s in sysStatus" :key="s.name">
              <span class="st-dot" :class="s.ok?'on':'off'"></span>
              <span>{{ s.name }}</span>
              <span :class="s.ok?'ok':'ng'">{{ s.ok?'正常':'离线' }}</span>
            </div>
          </div>
        </div>
        <!-- 快速历史查询 -->
        <div class="panel qh-panel">
          <div class="panel-hd"><span class="dot c"></span>快速历史查询</div>
          <select v-model="qhCity" class="qh-sel">
            <option v-for="c in qhCities" :key="c" :value="c">{{ c }}</option>
          </select>
          <div class="qh-type-row">
            <button :class="{active:qhType==='weather'}" @click="qhType='weather'">🌤 天气</button>
            <button :class="{active:qhType==='air'}" @click="qhType='air'">💨 空气</button>
          </div>
          <div class="qh-month-block">
            <div class="qh-month-line">
              <span class="qh-date-lbl">起</span>
              <MonthSelect
                v-model="qhStartMonth"
                compact
                :max-year="maxPickerYear"
                @change="syncQhDatesFromMonth"
              />
            </div>
            <div class="qh-month-line">
              <span class="qh-date-lbl">止</span>
              <MonthSelect
                v-model="qhEndMonth"
                compact
                :max-year="maxPickerYear"
                @change="syncQhDatesFromMonth"
              />
            </div>
          </div>
          <button @click="goQhQuery" class="qh-go">🔍 前往查询</button>
        </div>
        <!-- 7天预报面板 -->
        <div class="panel">
          <div class="panel-hd">
            <span class="dot p"></span>7天天气预报
          </div>
          <div class="fc-panel-city-row">
            <select v-model="fcCity" @change="loadForecastPanel" class="fc-city-sel">
              <option v-for="c in fcCities" :key="c" :value="c">{{ c }}</option>
            </select>
            <router-link to="/prediction" class="fc-full-link">完整 →</router-link>
          </div>
          <div v-if="fcLoading" class="fc-loading">加载中...</div>
          <div v-else-if="!fcDays.length" class="fc-empty">暂无数据</div>
          <div v-else class="fc-list">
            <div v-for="(d, idx) in fcDays" :key="idx" class="fc-row" :class="{ 'fc-today': idx === 0 }">
              <span class="fc-idx">{{ idx === 0 ? '今' : idx === 1 ? '明' : '+' + idx }}</span>
              <span class="fc-icon-sm">{{ fcIcon(d) }}</span>
              <span class="fc-label-sm">{{ fcLabel(d) }}</span>
              <div class="fc-bar-sm">
                <div class="fc-bar-fill-sm" :style="fcBarStyle(d)"></div>
              </div>
              <span class="fc-max">{{ d.max }}°</span>
              <span class="fc-min">{{ d.min }}°</span>
            </div>
          </div>
        </div>
        <div class="panel">
          <div class="panel-hd"><span class="dot c"></span>天气分布</div>
          <div class="qs-list">
            <div class="qs-row" v-for="q in quickStats" :key="q.key || q.label">
              <span class="qs-icon">{{ q.icon }}</span>
              <span class="qs-lbl">{{ q.label }}</span>
              <div class="qs-bar-wrap"><div class="qs-bar" :style="{width:q.pct+'%',background:q.color}"></div></div>
              <span class="qs-val">{{ q.value }}</span>
            </div>
            <div v-if="!quickStats.length" class="qs-empty">暂无分布数据</div>
          </div>
        </div>
      </aside>
    </main>

    <footer class="bottom-bar">
      <div class="ticker-wrap">
        <div class="ticker">
          <span v-for="t in tickerItems" :key="t">{{ t }}&nbsp;&nbsp;｜&nbsp;&nbsp;</span>
        </div>
      </div>
    </footer>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { useUserStore } from '../stores/user'
import axios from 'axios'
import * as echarts from 'echarts'
import { CITY_COORDS } from '../constants/cityCoords'
import { registerChinaMap } from '../utils/chinaGeo'
import MonthSelect from '../components/MonthSelect.vue'
import CityDetailCard from '../components/CityDetailCard.vue'
import { useMonthCatalog } from '../composables/useMonthCatalog'
import { RANK_METRIC_GROUPS, RANK_CATEGORY_THEME } from '../constants/rankMetrics'

const { catalog, load: loadMonthCatalog } = useMonthCatalog()

const router = useRouter()
const userStore = useUserStore()
const canvas = ref(null)
const inlineMapEl = ref(null)
const mapCityDetail = ref(null)
const mapCityLoading = ref(false)
const panelCityDetail = ref(null)
const panelCityLoading = ref(false)
const lastUpdate = ref('')
let inlineMapInstance = null
let refreshTimer = null
let resizeObserver = null
let resizeListener = null
const currentTime = ref('')
const currentDate = ref('')
const realtimeWeather = ref([])
const realtimeAllCities = ref([])
const overview = ref([
  { label: '气象数据记录', value: '加载中...', color: '#06b6d4' },
  { label: '空气质量记录', value: '加载中...', color: '#10b981' },
  { label: '覆盖城市', value: '加载中...', color: '#f59e0b' },
  { label: '数据跨度', value: '加载中...', color: '#8b5cf6' }
])
const sysStats = ref([
  { label: '覆盖城市', value: '...' },
  { label: '数据总量', value: '...' },
  { label: '分析样本', value: '...' }
])
const sysStatus = ref([
  { name: '后端服务', ok: false },
  { name: 'MySQL数据库', ok: false },
  { name: '和风天气 API', ok: false },
  { name: 'Ollama AI', ok: false },
  { name: 'Fed_STGNN 预报', ok: false },
])
const quickStats = ref([])
const modules = [
  { name: '全国实时气象地图', path: '/realtime', icon: '🗺️', desc: '点击城市查看实况与历史', count: '实时', color: '#10b981' },
  { name: '气象要素分析', path: '/weather', icon: '🌤️', desc: '八项气象要素分析', count: '6张图表', color: '#06b6d4' },
  { name: '空气质量分析', path: '/air-quality', icon: '💨', desc: '七项空气质量要素分析', count: '5张图表', color: '#10b981' },
  { name: '行业指数分析', path: '/industry', icon: '📊', desc: '农业·航空·灾害风险指数', count: '4张图表', color: '#f59e0b' },
  { name: '天气预报', path: '/prediction', icon: '🤖', desc: '气象要素·多维预测', count: '精准预测', color: '#8b5cf6' },
  { name: '预警中心', path: '/warnings', icon: '⚠️', desc: '多源融合·预警分析', count: '实时', color: '#ef4444' },
  { name: 'AI智能问答', path: '/ai-chat', icon: '💬', desc: '【智域天图】智能助手', count: '智能', color: '#ec4899' },
  { name: '历史数据查询', path: '/query', icon: '🔍', desc: '全国城市·海量查询', count: '10年数据', color: '#06b6d4' },
]

const findLiveCity = (city) =>
  realtimeAllCities.value.find(c => c.city === city) ||
  realtimeWeather.value.find(c => c.city === city)

const closeMapDetail = () => {
  mapCityDetail.value = null
  mapCityLoading.value = false
}

const closePanelCityDetail = () => {
  panelCityDetail.value = null
  panelCityLoading.value = false
}

const openPanelCityDetail = async (c) => {
  panelCityDetail.value = { city: c.city, latest: null, live: c }
  panelCityLoading.value = true
  try {
    const res = await axios.get(`/api/data/city/detail?city=${encodeURIComponent(c.city)}`)
    if (res.data.status === 'success') {
      panelCityDetail.value = { city: c.city, ...res.data.data, live: c }
    }
  } catch (e) {
    console.error(e)
  } finally {
    panelCityLoading.value = false
  }
}

const goPanelQuery = (type) => {
  if (!panelCityDetail.value?.city) return
  router.push({ path: '/query', query: { city: panelCityDetail.value.city, type } })
}

const goPanelWeather = () => {
  if (!panelCityDetail.value?.city) return
  router.push({ path: '/weather', query: { city: panelCityDetail.value.city } })
}

// 热力地图配置
const activeMapLayer = ref('temp')
const mapLayers = [
  {key:'temp',label:'实时温度',color:'#f97316',gradient:'linear-gradient(90deg,#1e3a8a,#3b82f6,#06b6d4,#10b981,#f59e0b,#ef4444)',min:'-10°C',max:'40°C'},
  {key:'humidity',label:'相对湿度',color:'#06b6d4',gradient:'linear-gradient(90deg,#fef3c7,#34d399,#06b6d4,#1e3a5f)',min:'0%',max:'100%'},
  {key:'wind',label:'风速',color:'#10b981',gradient:'linear-gradient(90deg,#d1fae5,#10b981,#065f46)',min:'0',max:'60km/h'},
  {key:'pressure',label:'气压',color:'#8b5cf6',gradient:'linear-gradient(90deg,#ede9fe,#8b5cf6,#2e1065)',min:'980hPa',max:'1025hPa'},
]
const activeMapLayerInfo = computed(() => mapLayers.find(l => l.key===activeMapLayer.value))

const tempColor = t => t>=35?'#ef4444':t>=28?'#f97316':t>=20?'#f59e0b':t>=10?'#10b981':t>=0?'#06b6d4':'#3b82f6'

const switchMapLayer = (key) => {
  activeMapLayer.value = key
  if(inlineMapInstance && inlineMapInstance.updateHeatMap) {
    inlineMapInstance.updateHeatMap()
  }
}

const overviewData = ref(null)
const snapshotDateRef = ref('')
const tickerItems = ref(['🛰️ 智域天图 · 气象智能分析与灾害预警平台 · 数据加载中...'])

const buildTickerItems = () => {
  const d = overviewData.value || {}

  return [
    '🛰️ 智域天图 · 全国气象智能分析与灾害预警',
    '📅 城市实况：和风天气 API 实时数据',
    '🌡️ 覆盖全国 42 城气象+空气质量数据',
    '📊 10 年历史数据（2016–2026）深度分析',
    '🗺️ 全国热力地图 · 点击城市查看详情与历史',
    '🔍 历史查询：任意城市 · 任意时段',
    d.weather_count
      ? `💾 可视化库 ${Number(d.weather_count).toLocaleString()} 条气象记录`
      : null,
    d.air_count
      ? `💨 空气质量 ${Number(d.air_count).toLocaleString()} 条记录`
      : null,
    '🤖 智域天图 AI 助手 · Ollama 本地大模型',
    '⚡ 多维度气象分析 · 专业图表+行业指数',
  ].filter(Boolean)
}

const updateTicker = () => {
  tickerItems.value = buildTickerItems()
}

const aqiCls = (aqi) => {
  if (!aqi) return 'aqi-na'
  if (aqi <= 50) return 'aqi-good'
  if (aqi <= 100) return 'aqi-mod'
  if (aqi <= 150) return 'aqi-sens'
  return 'aqi-bad'
}

const updateTime = () => {
  const now = new Date()
  currentTime.value = now.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
  currentDate.value = now.toLocaleDateString('zh-CN', { year: 'numeric', month: 'long', day: 'numeric', weekday: 'long' })
}

const formatWan = (n) => {
  const num = Number(n) || 0
  if (num >= 10000) return Math.ceil(num / 10000) + '万+'
  return num.toLocaleString()
}

const fetchData = async () => {
  try {
    const [rtRes, ovRes, typeRes] = await Promise.all([
      axios.get('/api/realtime/now'),
      axios.get('/api/data/overview'),
      axios.get('/api/data/weather/type-summary').catch(() => ({ data: { status: 'error' } }))
    ])
    if (rtRes.data.status === 'success') {
      snapshotDateRef.value = rtRes.data.snapshot_date || ''
      applyRealtimeData(rtRes.data.data, rtRes.data.snapshot_date, rtRes.data.server_time)
      updateTicker()
    }
    if (ovRes.data.status === 'success') {
      const d = ovRes.data.data
      overviewData.value = d
      overview.value[0].value = Number(d.weather_count).toLocaleString()
      overview.value[1].value = Number(d.air_count).toLocaleString()
      overview.value[2].value = d.city_count + '个'
      overview.value[3].value = (d.data_years || 0) + '年'
      overview.value[3].label = '数据跨度'
      sysStats.value[0].value = d.city_count + '城'
      sysStats.value[1].value = d.data_volume_label || '3165万+'
      sysStats.value[2].value = formatWan(d.mysql_total || 0)
      if (d.date_to) rankMonth.value = String(d.date_to).slice(0, 7)
      if (d.date_from) dateBounds.value.min = String(d.date_from).slice(0, 10)
      if (d.date_to) dateBounds.value.max = String(d.date_to).slice(0, 10)
      updateTicker()
    }
    if (typeRes.data.status === 'success') {
      quickStats.value = (typeRes.data.data || [])
        .filter(t => (t.count ?? 0) > 0 && (t.pct ?? 0) > 0)
        .map(t => ({
          key: t.key,
          icon: t.icon,
          label: t.label,
          pct: t.pct,
          value: t.value,
          color: t.color,
        }))
    }
  } catch (e) { console.error(e) }
}

const checkSystemStatus = async () => {
  try {
    const res = await axios.get('/api/health')
    const d = res.data || {}
    sysStatus.value[0].ok = d.backend !== false
    sysStatus.value[1].ok = !!d.mysql
    sysStatus.value[2].ok = !!d.qweather?.ok
    sysStatus.value[4].ok = !!d.fed_stgnn || !!d.weather_forecast
  } catch {
    sysStatus.value[0].ok = false
    sysStatus.value[1].ok = false
  }
  try {
    const res = await axios.get('/api/ai/status')
    sysStatus.value[3].ok = !!(res.data?.ollama_running && res.data?.model_ready)
  } catch {
    sysStatus.value[3].ok = false
  }
}

const drawMiniChart = async () => {
  try {
    const res = await axios.get('/api/data/air/trend?city=上海')
    if (res.data.status !== 'success') return
    const raw = res.data.data.slice(-12)
    const c = miniChart.value
    if (!c) return
    const ctx = c.getContext('2d')
    const vals = raw.map(d => parseFloat(d.avg_aqi) || 0)
    const mn = Math.min(...vals), mx = Math.max(...vals) || 1
    const w = c.width, h = c.height, pad = 8
    ctx.clearRect(0, 0, w, h)
    const grad = ctx.createLinearGradient(0, 0, 0, h)
    grad.addColorStop(0, 'rgba(139,92,246,0.5)')
    grad.addColorStop(1, 'rgba(139,92,246,0)')
    ctx.beginPath()
    vals.forEach((v, i) => {
      const x = pad + (i / (vals.length - 1)) * (w - 2 * pad)
      const y = h - pad - ((v - mn) / (mx - mn)) * (h - 2 * pad)
      i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y)
    })
    ctx.lineTo(w - pad, h); ctx.lineTo(pad, h); ctx.closePath()
    ctx.fillStyle = grad; ctx.fill()
    ctx.beginPath()
    vals.forEach((v, i) => {
      const x = pad + (i / (vals.length - 1)) * (w - 2 * pad)
      const y = h - pad - ((v - mn) / (mx - mn)) * (h - 2 * pad)
      i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y)
    })
    ctx.strokeStyle = '#8b5cf6'; ctx.lineWidth = 2; ctx.stroke()
  } catch (e) {}
}

let animFrame
const initParticles = () => {
  const c = canvas.value
  if (!c) return
  const ctx = c.getContext('2d')
  c.width = window.innerWidth; c.height = window.innerHeight
  const pts = Array.from({ length: 60 }, () => ({
    x: Math.random() * c.width, y: Math.random() * c.height,
    r: Math.random() * 1.5 + 0.3,
    dx: (Math.random() - 0.5) * 0.4, dy: (Math.random() - 0.5) * 0.4,
    a: Math.random() * 0.4 + 0.1
  }))
  const draw = () => {
    ctx.clearRect(0, 0, c.width, c.height)
    pts.forEach(p => {
      ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2)
      ctx.fillStyle = `rgba(99,179,237,${p.a})`; ctx.fill()
      p.x += p.dx; p.y += p.dy
      if (p.x < 0 || p.x > c.width) p.dx *= -1
      if (p.y < 0 || p.y > c.height) p.dy *= -1
    })
    animFrame = requestAnimationFrame(draw)
  }
  draw()
}

const applyRealtimeData = (rows, snapshotDate, serverTime) => {
  const rt = (rows || []).map(d => ({
    ...d,
    weather: d.weather_text || d.weather || '-',
    aqi: d.aqi ?? null,
  }))
  realtimeAllCities.value = rt
  realtimeWeather.value = rt
  if (snapshotDate) {
    snapshotDateRef.value = snapshotDate
    lastUpdate.value = `${snapshotDate} 快照`
  } else if (serverTime) {
    lastUpdate.value = serverTime
  }
  updateTicker()
}

const initInlineMap = async () => {
  try {
    await registerChinaMap()
  } catch(e) {
    console.error('地图加载失败', e)
  }
  try {
    const res = await axios.get('/api/realtime/now')
    if(res.data.status !== 'success') return
    const data = res.data.data
    applyRealtimeData(data, res.data.snapshot_date, res.data.server_time)
    if(!inlineMapEl.value) return
    inlineMapInstance = echarts.init(inlineMapEl.value)
    
    // 热力地图数据处理
    const updateHeatMap = () => {
      const lbl = activeMapLayer.value
      const scatter = data.map(d => {
        const coord = CITY_COORDS[d.city]
        if(!coord) return null
        let val = 0
        if(lbl === 'temp') val = d.temp
        else if(lbl === 'humidity') val = d.humidity
        else if(lbl === 'wind') val = d.wind_speed
        else val = (d.pressure||1000) - 980
        
        let color = '#94a3b8'
        if(lbl === 'temp'){
          const t = d.temp
          color = t>=38?'#7f1d1d':t>=35?'#ef4444':t>=30?'#f97316':t>=25?'#f59e0b':t>=20?'#10b981':t>=10?'#06b6d4':t>=0?'#3b82f6':'#1e3a8a'
        } else if(lbl === 'humidity'){
          const h = d.humidity
          color = h>=90?'#1e3a5f':h>=70?'#06b6d4':h>=50?'#34d399':h>=30?'#fcd34d':'#fef3c7'
        } else if(lbl === 'wind'){
          const w = d.wind_speed
          color = w>=40?'#065f46':w>=25?'#10b981':w>=15?'#34d399':w>=8?'#a7f3d0':'#d1fae5'
        } else {
          const p = d.pressure||1000
          color = p>=1020?'#2e1065':p>=1010?'#8b5cf6':p>=1000?'#c4b5fd':'#ede9fe'
        }
        
        return {name:d.city, value:[...coord, val], itemStyle:{color}, cityData:d}
      }).filter(Boolean)
      
      const seriesOpt = {
        type:'effectScatter', coordinateSystem:'geo', data:scatter,
        symbolSize:(val)=>Math.max(12,Math.min(28,(val[2]||50)/2)),
        rippleEffect:{brushType:'fill',scale:3,period:3},
        label:{show:true,formatter:'{b}',position:'right',color:'#64748b',fontSize:8},
        emphasis:{label:{color:'#06b6d4',fontWeight:700,fontSize:9}}
      }
      if (!inlineMapInstance._geoReady) {
        inlineMapInstance.setOption({
          backgroundColor:'transparent',
          geo:{
            map:'china', roam:true, zoom:1.2, center:[104,35],
            scaleLimit:{min:0.6, max:5},
            label:{show:false},
            itemStyle:{areaColor:'rgba(6,182,212,0.05)',borderColor:'rgba(6,182,212,0.2)',borderWidth:0.6},
            emphasis:{itemStyle:{areaColor:'rgba(6,182,212,0.1)'},label:{show:false}}
          },
          series:[seriesOpt]
        })
        inlineMapInstance._geoReady = true
      } else {
        inlineMapInstance.setOption({ series:[seriesOpt] })
      }
    }
    
    updateHeatMap()
    inlineMapInstance.on('click', async (p) => {
      if (p.seriesType !== 'effectScatter') return
      const cityName = p.data.cityData?.city || p.data.name
      if (!cityName) return
      mapCityDetail.value = { city: cityName, latest: null, live: findLiveCity(cityName) }
      mapCityLoading.value = true
      try {
        const res = await axios.get(`/api/data/city/detail?city=${encodeURIComponent(cityName)}`)
        if (res.data.status === 'success') {
          mapCityDetail.value = { city: cityName, ...res.data.data, live: findLiveCity(cityName) }
        }
      } catch (e) {
        console.error(e)
      } finally {
        mapCityLoading.value = false
      }
    })
    
    // 保存更新函数供图层切换使用
    inlineMapInstance.updateHeatMap = updateHeatMap
    
    resizeObserver = new ResizeObserver(() => { if(inlineMapInstance && !inlineMapInstance.isDisposed()) inlineMapInstance.resize() })
    resizeObserver.observe(inlineMapEl.value)
    resizeListener = ()=>{ if(inlineMapInstance && !inlineMapInstance.isDisposed()) inlineMapInstance.resize() }
    window.addEventListener('resize', resizeListener)
    setTimeout(()=>{ if(inlineMapInstance && !inlineMapInstance.isDisposed()) inlineMapInstance.resize() }, 300)
    setTimeout(()=>{ if(inlineMapInstance && !inlineMapInstance.isDisposed()) inlineMapInstance.resize() }, 800)
  } catch(e) { console.error(e) }
}

const goMapQuery = (type) => {
  if (!mapCityDetail.value?.city) return
  router.push({ path: '/query', query: { city: mapCityDetail.value.city, type } })
}

const goMapWeather = () => {
  if (!mapCityDetail.value?.city) return
  router.push({ path: '/weather', query: { city: mapCityDetail.value.city } })
}

// 快速历史查询
const qhCity = ref('上海')
const qhType = ref('weather')
const qhStart = ref('2024-01-01')
const qhEnd = ref('2024-12-31')
const qhCities = ref([])
const rankMonth = ref('2026-03')
const availableMonths = computed(() => catalog.value?.all || [])
const maxPickerYear = computed(() => {
  const dataMax = availableMonths.value.length
    ? Math.max(...availableMonths.value.map(m => parseInt(m.slice(0, 4), 10)))
    : 0
  return Math.max(new Date().getFullYear() + 2, dataMax)
})
const dateBounds = ref({ min: '', max: '' })
const qhStartMonth = ref('')
const qhEndMonth = ref('')
const rankCategory = ref(RANK_METRIC_GROUPS[0].label)
const rankMetric = ref('aqi')
const rankLoading = ref(false)
const customRank = ref([])
const fcCity = ref('上海')
const fcCities = ref([])
const fcDays = ref([])
const fcLoading = ref(false)
const rankMetricGroups = RANK_METRIC_GROUPS
const rankCategoryMetrics = computed(() => {
  const g = rankMetricGroups.find(item => item.label === rankCategory.value)
  return g?.metrics ?? []
})
const rankCategoryStyle = computed(() => {
  const theme = RANK_CATEGORY_THEME[rankCategory.value] || {}
  return {
    borderColor: theme.border || 'rgba(125,211,252,0.22)',
    backgroundColor: theme.bg || 'rgba(30,50,78,0.82)',
    color: theme.accent || '#e2e8f0',
  }
})
const rankMetricLabel = computed(() => {
  for (const g of rankMetricGroups) {
    const hit = g.metrics.find(m => m.value === rankMetric.value)
    if (hit) return `${g.label} · ${hit.label}`
  }
  return ''
})
const syncRankCategoryByMetric = () => {
  for (const g of rankMetricGroups) {
    if (g.metrics.some(m => m.value === rankMetric.value)) {
      rankCategory.value = g.label
      return
    }
  }
}
const onRankCategoryChange = () => {
  const first = rankCategoryMetrics.value[0]
  if (first) rankMetric.value = first.value
  fetchCustomRank()
}

// 根据指标类型和数值返回渐变颜色
function getRankBarStyle(metric, value) {
  const v = Number(value) || 0

  if (metric === 'aqi') {
    if (v <= 50) return { bg: 'linear-gradient(90deg,#10b981,#34d399)', shadow: 'rgba(16,185,129,0.3)' }
    if (v <= 100) return { bg: 'linear-gradient(90deg,#f59e0b,#fbbf24)', shadow: 'rgba(245,158,11,0.3)' }
    if (v <= 150) return { bg: 'linear-gradient(90deg,#f97316,#fb923c)', shadow: 'rgba(249,115,22,0.3)' }
    if (v <= 200) return { bg: 'linear-gradient(90deg,#ef4444,#f87171)', shadow: 'rgba(239,68,68,0.3)' }
    if (v <= 300) return { bg: 'linear-gradient(90deg,#8b5cf6,#a78bfa)', shadow: 'rgba(139,92,246,0.3)' }
    return { bg: 'linear-gradient(90deg,#7f1d1d,#dc2626)', shadow: 'rgba(220,38,38,0.4)' }
  }

  if (metric === 'pm25') {
    if (v <= 35) return { bg: 'linear-gradient(90deg,#10b981,#34d399)', shadow: 'rgba(16,185,129,0.3)' }
    if (v <= 75) return { bg: 'linear-gradient(90deg,#f59e0b,#fbbf24)', shadow: 'rgba(245,158,11,0.3)' }
    if (v <= 115) return { bg: 'linear-gradient(90deg,#f97316,#fb923c)', shadow: 'rgba(249,115,22,0.3)' }
    if (v <= 150) return { bg: 'linear-gradient(90deg,#ef4444,#f87171)', shadow: 'rgba(239,68,68,0.3)' }
    if (v <= 250) return { bg: 'linear-gradient(90deg,#8b5cf6,#a78bfa)', shadow: 'rgba(139,92,246,0.3)' }
    return { bg: 'linear-gradient(90deg,#7f1d1d,#dc2626)', shadow: 'rgba(220,38,38,0.4)' }
  }

  if (metric === 'pm10') {
    if (v <= 50) return { bg: 'linear-gradient(90deg,#10b981,#34d399)', shadow: 'rgba(16,185,129,0.3)' }
    if (v <= 150) return { bg: 'linear-gradient(90deg,#f59e0b,#fbbf24)', shadow: 'rgba(245,158,11,0.3)' }
    if (v <= 250) return { bg: 'linear-gradient(90deg,#f97316,#fb923c)', shadow: 'rgba(249,115,22,0.3)' }
    if (v <= 350) return { bg: 'linear-gradient(90deg,#ef4444,#f87171)', shadow: 'rgba(239,68,68,0.3)' }
    return { bg: 'linear-gradient(90deg,#8b5cf6,#a78bfa)', shadow: 'rgba(139,92,246,0.3)' }
  }

  if (metric === 'precipitation') {
    if (v <= 10) return { bg: 'linear-gradient(90deg,#06b6d4,#22d3ee)', shadow: 'rgba(6,182,212,0.3)' }
    if (v <= 50) return { bg: 'linear-gradient(90deg,#0284c7,#38bdf8)', shadow: 'rgba(2,132,199,0.3)' }
    if (v <= 100) return { bg: 'linear-gradient(90deg,#2563eb,#60a5fa)', shadow: 'rgba(37,99,235,0.3)' }
    return { bg: 'linear-gradient(90deg,#1e3a8a,#3b82f6)', shadow: 'rgba(30,58,138,0.4)' }
  }

  if (metric === 'humidity') {
    if (v < 30) return { bg: 'linear-gradient(90deg,#f59e0b,#fbbf24)', shadow: 'rgba(245,158,11,0.3)' }
    if (v <= 60) return { bg: 'linear-gradient(90deg,#10b981,#34d399)', shadow: 'rgba(16,185,129,0.3)' }
    if (v <= 80) return { bg: 'linear-gradient(90deg,#06b6d4,#22d3ee)', shadow: 'rgba(6,182,212,0.3)' }
    return { bg: 'linear-gradient(90deg,#1e3a8a,#3b82f6)', shadow: 'rgba(30,58,138,0.4)' }
  }

  if (metric === 'max_temp') {
    if (v < 10) return { bg: 'linear-gradient(90deg,#3b82f6,#60a5fa)', shadow: 'rgba(59,130,246,0.3)' }
    if (v < 20) return { bg: 'linear-gradient(90deg,#06b6d4,#22d3ee)', shadow: 'rgba(6,182,212,0.3)' }
    if (v < 28) return { bg: 'linear-gradient(90deg,#10b981,#34d399)', shadow: 'rgba(16,185,129,0.3)' }
    if (v < 33) return { bg: 'linear-gradient(90deg,#f59e0b,#fbbf24)', shadow: 'rgba(245,158,11,0.3)' }
    if (v < 38) return { bg: 'linear-gradient(90deg,#f97316,#fb923c)', shadow: 'rgba(249,115,22,0.3)' }
    return { bg: 'linear-gradient(90deg,#ef4444,#f87171)', shadow: 'rgba(239,68,68,0.3)' }
  }

  return { bg: 'linear-gradient(90deg,#8b5cf6,#a78bfa)', shadow: 'rgba(139,92,246,0.3)' }
}

const rankMeta = ref({ metricLabel: 'AQI月均值', unit: '', month: '2026-03' })
const formatRankValue = (value) => {
  const d = rankMetric.value === 'aqi' ? 0 : rankMetric.value === 'co' ? 2 : 1
  return Number(value || 0).toFixed(d)
}
const rankBarWidth = (value) => {
  if (!customRank.value.length) return 0
  const nums = customRank.value.map(item => Number(item.metric_value || 0))
  const max = Math.max(...nums, 1)
  return Math.max(10, (Number(value || 0) / max) * 100)
}
const fetchCustomRank = async () => {
  rankLoading.value = true
  try {
    const res = await axios.get('/api/data/custom-rank', {
      params: { month: rankMonth.value, metric: rankMetric.value, limit: 8 }
    })
    if (res.data.status === 'success') {
      customRank.value = res.data.data
      rankMeta.value = {
        metricLabel: res.data.metric_label,
        unit: res.data.unit || '',
        month: res.data.month
      }
      if (res.data.month) rankMonth.value = res.data.month
    }
  } catch (e) {
    console.error(e)
    customRank.value = []
  } finally {
    rankLoading.value = false
  }
}
const monthLastDay = (ym) => {
  const [y, m] = ym.split('-').map(Number)
  return new Date(y, m, 0).getDate()
}

const syncQhDatesFromMonth = () => {
  if (qhStartMonth.value) qhStart.value = `${qhStartMonth.value}-01`
  if (qhEndMonth.value) {
    const last = monthLastDay(qhEndMonth.value)
    qhEnd.value = `${qhEndMonth.value}-${String(last).padStart(2, '0')}`
  }
}

const loadAvailableMonths = async () => {
  await loadMonthCatalog()
  const months = availableMonths.value
  if (!months.length) return
  if (!months.includes(rankMonth.value)) rankMonth.value = months[0]
  qhEndMonth.value = months[0]
  qhStartMonth.value = months[Math.min(11, months.length - 1)] || months[0]
  syncQhDatesFromMonth()
}

const goQhQuery = () => {
  router.push({path:'/query', query:{city:qhCity.value, type:qhType.value, start:qhStart.value, end:qhEnd.value}})
}

// ===== 7天预报面板 =====
function fcResolveWx(day) {
  const { avg = 20, rainProb = 0, rainMm = 0, rainLevel = '无雨' } = day
  if (rainMm > 0 || rainLevel === '较大') {
    if (rainMm >= 5 || rainLevel === '较大') return { icon: '🌧️', label: '中到大雨' }
    if (rainMm >= 2 || rainLevel === '中雨') return { icon: '🌦️', label: '中雨' }
    return { icon: '🌦️', label: '小雨' }
  }
  if (rainProb >= 35) return { icon: '🌥️', label: '阴有阵雨' }
  if (rainProb >= 22) return { icon: '☁️', label: '多云转阴' }
  if (avg >= 30) return { icon: '☀️', label: '晴' }
  if (avg >= 25) return { icon: '🌤️', label: '晴间多云' }
  if (avg >= 20) return { icon: '⛅', label: '多云' }
  if (avg >= 15) return { icon: '☁️', label: '阴' }
  if (avg >= 8) return { icon: '🌥️', label: '阴' }
  return { icon: '❄️', label: '寒冷' }
}
function fcIcon(day) {
  return fcResolveWx(day).icon
}
function fcLabel(day) {
  return fcResolveWx(day).label
}
function fcBarStyle(d) {
  const allMins = fcDays.value.map(x => x.min)
  const allMaxs = fcDays.value.map(x => x.max)
  const gMin = Math.min(...allMins)
  const gMax = Math.max(...allMaxs)
  const range = gMax - gMin || 1
  const top = Math.max(0, ((gMax - d.max) / range) * 100)
  const bot = Math.max(0, ((gMax - d.min) / range) * 100)
  return { top: top + '%', bottom: (100 - bot) + '%' }
}
const loadForecastPanel = async () => {
  fcLoading.value = true
  try {
    const res = await axios.get(`/api/forecast/7d?city=${encodeURIComponent(fcCity.value)}&model=fed_stgnn`)
    if (res.data.status !== 'success' || !res.data.data?.length) {
      fcDays.value = []
      return
    }
    const raw = res.data.data
    const WEEKDAYS = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']
    fcDays.value = raw.map(r => {
      const d = new Date(r.target_date)
      const max = parseFloat(r.pred_max_temp)
      const min = parseFloat(r.pred_min_temp)
      return {
        date: r.target_date,
        weekday: WEEKDAYS[d.getDay()],
        dateStr: `${d.getMonth() + 1}/${d.getDate()}`,
        max: Math.round(max),
        min: Math.round(min),
        avg: Math.round((max + min) / 2),
        rainProb: Math.round(parseFloat(r.rain_probability ?? 0)),
        rainMm: parseFloat(r.pred_precipitation_mm ?? 0),
        rainLevel: r.rain_level || '无雨',
      }
    })
  } catch (e) {
    fcDays.value = []
  } finally {
    fcLoading.value = false
  }
}

const logout = () => { userStore.logout(); router.push('/login') }

let timer
onMounted(async () => {
  updateTime()
  timer = setInterval(updateTime, 1000)
  initParticles()
  fetchData()
  checkSystemStatus()
  setTimeout(drawMiniChart, 800)
  await nextTick()
  setTimeout(initInlineMap, 300)
  axios.get('/api/data/cities').then(r => {
    if(r.data.status==='success') {
      qhCities.value = r.data.data
      fcCities.value = r.data.data
      fcCity.value = r.data.data[0] || '上海'
      loadForecastPanel()
    }
  }).catch(()=>{})
  await loadAvailableMonths()
  syncRankCategoryByMetric()
  fetchCustomRank()
  // 每60秒自动刷新实况数据
  refreshTimer = setInterval(fetchData, 60000)
})
onUnmounted(() => {
  clearInterval(timer)
  clearInterval(refreshTimer)
  cancelAnimationFrame(animFrame)
  if(resizeObserver) resizeObserver.disconnect()
  if(resizeListener) window.removeEventListener('resize', resizeListener)
  inlineMapInstance?.dispose()
})
</script>

<style scoped>
*{margin:0;padding:0;box-sizing:border-box}
.screen{width:100vw;height:100vh;background:radial-gradient(circle at top,#11243b 0%,#091423 45%,#06101d 100%);color:#e2e8f0;display:flex;flex-direction:column;overflow:hidden;font-family:'Segoe UI',system-ui,sans-serif}
.particles{position:fixed;top:0;left:0;width:100%;height:100%;pointer-events:none;z-index:0}

/* 顶部 */
.top-bar{position:relative;z-index:10;display:flex;align-items:center;justify-content:space-between;padding:0 1.5rem;height:70px;background:linear-gradient(180deg,rgba(9,20,35,0.88),rgba(9,20,35,0.56));border-bottom:1px solid rgba(125,211,252,0.16);box-shadow:0 0 24px rgba(56,189,248,0.08)}
.top-left{display:flex;align-items:center;gap:.75rem}
.logo-icon{font-size:2rem}
.sys-title{font-size:1.15rem;font-weight:700;background:linear-gradient(135deg,#06b6d4,#8b5cf6);-webkit-background-clip:text;-webkit-text-fill-color:transparent;background-clip:text;letter-spacing:.03em;white-space:nowrap}
.sys-sub{font-size:.65rem;color:#475569;letter-spacing:.1em}
.top-center{text-align:center}
.center-time{font-size:1.6rem;font-weight:700;color:#06b6d4;font-variant-numeric:tabular-nums;text-shadow:0 0 20px rgba(6,182,212,0.5)}
.center-date{font-size:.7rem;color:#64748b;margin-top:.15rem}
.top-right{display:flex;align-items:center;gap:1.5rem}
.sys-stats{display:flex;gap:1.5rem}
.sstat{display:flex;flex-direction:column;align-items:center;gap:.1rem}
.sstat-val{font-size:1rem;font-weight:700;color:#06b6d4}
.sstat-lbl{font-size:.6rem;color:#64748b}
.user-tag{display:flex;align-items:center;gap:.5rem;padding:.4rem .75rem;background:rgba(6,182,212,0.05);border:1px solid rgba(6,182,212,0.2);border-radius:.5rem}
.user-dot{width:1.8rem;height:1.8rem;border-radius:50%;background:linear-gradient(135deg,#8b5cf6,#06b6d4);display:flex;align-items:center;justify-content:center;font-weight:700;font-size:.8rem}
.uname{font-size:.8rem;color:#94a3b8}
.btn-exit{padding:.3rem .6rem;background:rgba(239,68,68,0.15);border:1px solid rgba(239,68,68,0.3);border-radius:.35rem;color:#f87171;font-size:.75rem;cursor:pointer;transition:all .2s}
.btn-exit:hover{background:rgba(239,68,68,0.3)}
.btn-refresh{padding:.3rem .5rem;background:rgba(6,182,212,0.1);border:1px solid rgba(6,182,212,0.25);border-radius:.35rem;color:#06b6d4;font-size:1rem;cursor:pointer;transition:all .2s;line-height:1}
.btn-refresh:hover{background:rgba(6,182,212,0.25);transform:rotate(180deg)}
.last-update{font-size:.62rem;color:#475569;white-space:nowrap}

/* 主体 */
.main-grid{flex:1;display:grid;grid-template-columns:260px 1fr 280px;gap:0;overflow:hidden;position:relative;z-index:5;min-height:0}
.col-left,.col-right{display:flex;flex-direction:column;gap:.75rem;padding:.75rem;min-height:0;overflow-y:auto;overflow-x:hidden;background:rgba(10,22,36,0.34);scrollbar-width:thin;scrollbar-color:rgba(6,182,212,0.4) rgba(255,255,255,0.04)}
.col-left::-webkit-scrollbar,.col-right::-webkit-scrollbar{width:5px}
.col-left::-webkit-scrollbar-thumb,.col-right::-webkit-scrollbar-thumb{background:rgba(6,182,212,0.35);border-radius:3px}
.col-left::-webkit-scrollbar-thumb:hover,.col-right::-webkit-scrollbar-thumb:hover{background:rgba(6,182,212,0.5)}
.col-left::-webkit-scrollbar-track,.col-right::-webkit-scrollbar-track{background:rgba(255,255,255,0.04);border-radius:3px}
.col-left .panel,.col-right .panel{flex-shrink:0}
/* 面板 */
.panel{background:linear-gradient(180deg,rgba(19,33,53,0.74),rgba(10,18,31,0.64));border:1px solid rgba(125,211,252,0.12);border-radius:.75rem;padding:.75rem;backdrop-filter:blur(12px);box-shadow:inset 0 1px 0 rgba(255,255,255,0.03)}
.map-panel{display:flex;flex-direction:column;min-height:0;position:relative;padding:.75rem;background:linear-gradient(180deg,rgba(19,33,53,0.74),rgba(10,18,31,0.64));border:1px solid rgba(125,211,252,0.12);border-radius:.75rem;backdrop-filter:blur(12px);box-shadow:inset 0 1px 0 rgba(255,255,255,0.03)}
.map-panel .panel-hd{flex-shrink:0}
.map-hint{font-size:.65rem;color:#475569;margin-left:.5rem;font-weight:400;text-transform:none;letter-spacing:0}
.map-link{margin-left:auto;font-size:.7rem;color:#06b6d4;text-decoration:none;font-weight:600;text-transform:none;letter-spacing:0}
.map-link:hover{color:#a5f3fc}
.inline-map{flex:1;min-height:320px;width:100%;border-radius:.4rem;overflow:hidden}
.map-layers{display:flex;gap:.4rem;margin-bottom:.6rem;flex-shrink:0}
.map-layers button{padding:.3rem .65rem;background:rgba(15,23,42,0.8);border:1px solid rgba(255,255,255,0.08);border-radius:.4rem;color:#64748b;font-size:.75rem;cursor:pointer;transition:all .25s}
.map-layers button:hover{color:#94a3b8}
.map-layers button.active{font-weight:700}
.map-legend{position:absolute;bottom:.75rem;left:50%;transform:translateX(-50%);background:rgba(2,9,23,0.85);border:1px solid rgba(6,182,212,0.2);border-radius:.5rem;padding:.4rem .75rem;display:flex;align-items:center;gap:.6rem;z-index:5}
.legend-title{font-size:.7rem;color:#94a3b8;white-space:nowrap}
.legend-bar{display:flex;align-items:center;gap:.4rem;font-size:.65rem;color:#64748b}
.legend-gradient{width:100px;height:.4rem;border-radius:.2rem}

/* 城市详情弹窗 */
.city-detail-modal{position:fixed;top:0;left:0;right:0;bottom:0;z-index:100;display:flex;align-items:center;justify-content:center}
.city-detail-overlay{position:absolute;inset:0;background:rgba(0,0,0,0.7);backdrop-filter:blur(4px)}
.city-detail-card{position:relative;z-index:101;width:90%;max-width:320px;background:rgba(2,9,23,0.95);border:1px solid rgba(6,182,212,0.3);border-radius:.8rem;padding:1rem;box-shadow:0 20px 60px rgba(0,0,0,0.8);max-height:85vh;overflow-y:auto}

.fade-enter-active,.fade-leave-active{transition:opacity .3s}.fade-enter-from,.fade-leave-to{opacity:0}
.panel-hd{font-size:.75rem;font-weight:600;color:#94a3b8;margin-bottom:.6rem;display:flex;align-items:center;gap:.4rem;text-transform:uppercase;letter-spacing:.08em}
.dot{width:.45rem;height:.45rem;border-radius:50%;display:inline-block}
.dot.c{background:#06b6d4;box-shadow:0 0 6px #06b6d4}
.dot.g{background:#10b981;box-shadow:0 0 6px #10b981}
.dot.y{background:#f59e0b;box-shadow:0 0 6px #f59e0b}
.dot.r{background:#ef4444;box-shadow:0 0 6px #ef4444}
.dot.p{background:#8b5cf6;box-shadow:0 0 6px #8b5cf6}
.dot.pulse{animation:pulse 1.5s infinite}
@keyframes pulse{0%,100%{opacity:1;transform:scale(1)}50%{opacity:.5;transform:scale(1.3)}}

/* 数据总览 */
.ov-grid{display:grid;grid-template-columns:1fr 1fr;gap:.5rem}
.ov-item{text-align:center;padding:.5rem;background:rgba(6,182,212,0.05);border-radius:.5rem;border:1px solid rgba(6,182,212,0.1)}
.ov-val{font-size:1.1rem;font-weight:700;margin-bottom:.2rem}
.ov-lbl{font-size:.65rem;color:#64748b}

/* 城市列表 */
.city-panel-hd{display:flex;align-items:center;justify-content:space-between}
.city-hd-aqi{font-size:.6rem;color:#475569;letter-spacing:.06em;padding-right:.15rem}
.city-list{display:flex;flex-direction:column;gap:.3rem;max-height:320px;overflow-y:auto;padding-right:.15rem}
.city-row{display:flex;align-items:center;gap:.35rem;padding:.35rem .5rem;border-radius:.4rem;transition:background .2s;cursor:default}
.city-row:hover{background:rgba(6,182,212,0.08)}
.c-name{font-size:.78rem;font-weight:600;flex:0 0 3.6rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.c-wx{font-size:.7rem;color:#94a3b8;flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.c-temp{font-size:.8rem;font-weight:600;color:#06b6d4;flex:0 0 2.8rem;text-align:right}
.c-aqi{font-size:.65rem;font-weight:700;min-width:1.6rem;text-align:center;padding:.12rem .3rem;border-radius:.25rem;flex-shrink:0}
.aqi-good{background:rgba(16,185,129,0.2);color:#10b981}
.aqi-mod{background:rgba(245,158,11,0.2);color:#f59e0b}
.aqi-sens{background:rgba(239,68,68,0.2);color:#ef4444}
.aqi-bad{background:rgba(139,0,0,0.3);color:#fca5a5}
.aqi-na{background:rgba(100,116,139,0.2);color:#94a3b8}

/* 系统状态 */
.st-list{display:flex;flex-direction:column;gap:.4rem}
.st-row{display:flex;align-items:center;gap:.5rem;font-size:.8rem}
.st-dot{width:.4rem;height:.4rem;border-radius:50%;flex-shrink:0}
.st-dot.on{background:#10b981;box-shadow:0 0 6px #10b981}
.st-dot.off{background:#ef4444}
.ok{margin-left:auto;color:#10b981;font-size:.75rem}
.ng{margin-left:auto;color:#ef4444;font-size:.75rem}

/* 中列 */
.col-center{padding:.75rem;overflow:hidden;display:flex;flex-direction:column}
.center-inner{flex:1;display:grid;grid-template-columns:170px 1fr 170px;gap:.7rem;min-height:0}
.side-nav{display:flex;flex-direction:column;gap:.55rem;min-height:0}
.side-card{
  position:relative;display:flex;flex-direction:column;
  padding:1.1rem 1rem 1rem;
  border-radius:.8rem;
  border:1px solid rgba(255,255,255,0.07);
  background:linear-gradient(145deg,rgba(23,37,58,0.84),rgba(10,18,31,0.78));
  text-decoration:none;color:#e2e8f0;
  overflow:hidden;transition:all .35s cubic-bezier(.4,0,.2,1);
  cursor:pointer;flex:1;
  box-shadow:inset 0 1px 0 rgba(255,255,255,0.05)
}
.side-card::before{
  content:'';position:absolute;top:0;left:0;right:0;height:2px;
  background:linear-gradient(90deg,transparent,var(--cc),transparent);
  opacity:.5;transition:opacity .3s
}
.side-card::after{
  content:'';position:absolute;inset:0;
  background:radial-gradient(ellipse at top left,color-mix(in srgb,var(--cc) 8%,transparent) 0%,transparent 60%);
  opacity:0;transition:opacity .35s
}
.side-card:hover{border-color:color-mix(in srgb,var(--cc) 50%,transparent);transform:translateX(0) scale(1.03);box-shadow:0 8px 30px rgba(0,0,0,0.5),0 0 20px color-mix(in srgb,var(--cc) 18%,transparent),inset 0 1px 0 rgba(255,255,255,0.1)}
.side-card:hover::before{opacity:1}
.side-card:hover::after{opacity:1}
.sc-glow{position:absolute;top:0;left:0;bottom:0;width:3px;background:linear-gradient(180deg,transparent,var(--cc),transparent);opacity:0;transition:opacity .35s}
.side-card:hover .sc-glow{opacity:1}
.sc-icon{font-size:2.2rem;line-height:1;margin-bottom:.5rem;filter:drop-shadow(0 0 8px color-mix(in srgb,var(--cc) 60%,transparent));transition:transform .3s}
.side-card:hover .sc-icon{transform:scale(1.15)}
.sc-name{font-size:.95rem;font-weight:800;color:#f1f5f9;margin-bottom:.3rem;letter-spacing:.02em}
.sc-desc{font-size:.68rem;color:#475569;line-height:1.45;flex:1}
.sc-count{
  font-size:.66rem;padding:.2rem .5rem;
  border-radius:.3rem;
  background:color-mix(in srgb,var(--cc) 12%,transparent);
  color:var(--cc);border:1px solid color-mix(in srgb,var(--cc) 25%,transparent);
  margin-top:.45rem;align-self:flex-start;
  font-weight:700;letter-spacing:.03em
}

/* 迷你图 */
.mini-chart{width:100%;display:block;border-radius:.4rem}

/* 快速统计 */
.qs-list{display:flex;flex-direction:column;gap:.5rem}
.qs-row{display:flex;align-items:center;gap:.4rem;font-size:.75rem}
.qs-icon{width:1.2rem;text-align:center}
.qs-lbl{min-width:3.6rem;color:#94a3b8;font-size:.72rem;white-space:nowrap}
.qs-bar-wrap{flex:1;height:.35rem;background:rgba(255,255,255,0.05);border-radius:.2rem;overflow:hidden}
.qs-bar{height:100%;border-radius:.2rem;transition:width .8s ease}
.qs-val{width:2.5rem;text-align:right;color:#06b6d4;font-weight:600}
.qs-empty{text-align:center;color:#64748b;font-size:.78rem;padding:.75rem .5rem}

/* 快速查询 */
.qh-panel{display:flex;flex-direction:column;gap:.5rem}
.qh-sel{width:100%;padding:.4rem .6rem;background:var(--form-bg, rgba(30,50,78,0.82));border:1px solid rgba(6,182,212,0.28);border-radius:.4rem;color:#e2e8f0;font-size:.8rem;outline:none;cursor:pointer}
.qh-type-row{display:flex;gap:.4rem}
.qh-type-row button{flex:1;padding:.35rem;background:rgba(6,182,212,0.06);border:1px solid rgba(6,182,212,0.15);border-radius:.4rem;color:#94a3b8;font-size:.75rem;cursor:pointer;transition:all .2s}
.qh-type-row button.active{background:rgba(6,182,212,0.2);border-color:rgba(6,182,212,0.5);color:#06b6d4;font-weight:700}
.qh-date-row{display:flex;align-items:center;gap:.35rem}
.qh-date-fine{margin-top:.35rem;opacity:.85}
.qh-sel-month{flex:1;padding:.35rem .4rem;background:rgba(2,9,23,0.8);border:1px solid rgba(6,182,212,0.25);border-radius:.35rem;color:#e2e8f0;font-size:.72rem;outline:none;min-width:0;cursor:pointer}
.qh-inp{flex:1;padding:.35rem .4rem;background:var(--form-bg, rgba(30,50,78,0.82));border:1px solid rgba(6,182,212,0.28);border-radius:.35rem;color:#e2e8f0;font-size:.72rem;outline:none;min-width:0;color-scheme:dark}
.qh-inp::-webkit-calendar-picker-indicator,.rank-month::-webkit-calendar-picker-indicator{filter:invert(0.85);cursor:pointer;opacity:1}
.qh-to{font-size:.72rem;color:#64748b;flex-shrink:0}
.qh-go{width:100%;padding:.45rem;background:linear-gradient(135deg,#0284c7,#7c3aed);border:none;border-radius:.4rem;color:#fff;font-weight:700;font-size:.82rem;cursor:pointer;transition:all .2s}
.qh-go:hover{opacity:.85;transform:translateY(-1px)}

/* 底部跑马灯 */
.bottom-bar{height:42px;border-top:1px solid rgba(6,182,212,0.15);background:rgba(2,9,23,0.92);overflow:hidden;display:flex;align-items:center;position:relative;z-index:10}

/* 内嵌地图 */
.map-panel .panel-hd{flex-shrink:0}
.map-hint{font-size:.65rem;color:#475569;margin-left:.5rem;font-weight:400;text-transform:none;letter-spacing:0}
.map-link{margin-left:auto;font-size:.7rem;color:#06b6d4;text-decoration:none;font-weight:600;text-transform:none;letter-spacing:0}
.map-link:hover{color:#a5f3fc}
.inline-map{flex:1;min-height:300px;width:100%;border-radius:.4rem;overflow:hidden}
.map-popup{position:absolute;top:2.5rem;left:.5rem;width:280px;max-height:calc(100% - 3rem);overflow-y:auto;background:rgba(15,23,42,0.97);border:1px solid rgba(6,182,212,0.3);border-radius:.6rem;padding:.75rem;z-index:20;box-shadow:0 8px 24px rgba(0,0,0,0.5)}
.ticker-wrap{flex:1;overflow:hidden}
.ticker{display:inline-flex;white-space:nowrap;animation:ticker 40s linear infinite;font-size:.9rem;color:#94a3b8;font-weight:500;letter-spacing:.02em}
.ticker:hover{animation-play-state:paused}
@keyframes ticker{from{transform:translateX(100vw)}to{transform:translateX(-100%)}}

.rank-panel{min-height:220px}
.panel-hd-split{justify-content:space-between}
.rank-link{font-size:.68rem;color:#93c5fd;text-decoration:none;font-weight:600;text-transform:none;letter-spacing:0}
.rank-link:hover{color:#dbeafe}
.rank-toolbar{display:flex;flex-direction:column;gap:.4rem;margin-bottom:.55rem}
.rank-cat{font-weight:700}
.qh-month-block{display:flex;flex-direction:column;gap:.4rem}
.qh-month-line{display:flex;align-items:center;gap:.35rem}
.qh-date-lbl{font-size:.72rem;color:#64748b;flex-shrink:0;width:1.1rem}
.qh-month-line :deep(.month-select){flex:1}
.rank-select{
  width:100%;min-width:0;
  padding:.48rem 2rem .48rem .65rem;
  background-color:var(--form-bg, rgba(30,50,78,0.82));
  border:1px solid rgba(125,211,252,0.22);
  border-radius:.45rem;
  color:#e2e8f0;
  font-size:.8rem;font-weight:600;
  outline:none;cursor:pointer;
  color-scheme:dark;
  appearance:none;-webkit-appearance:none;
  background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 24 24' fill='none' stroke='%2393c5fd' stroke-width='2.5' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpolyline points='6 9 12 15 18 9'/%3E%3C/svg%3E");
  background-repeat:no-repeat;
  background-position:right .6rem center;
  background-size:.75rem;
  text-overflow:ellipsis;overflow:hidden;white-space:nowrap;
}
.rank-select:hover{border-color:rgba(125,211,252,0.38);background-color:var(--form-bg-hover, rgba(38,60,90,0.9))}
.rank-select:focus{border-color:rgba(56,189,248,0.55);box-shadow:0 0 0 2px rgba(56,189,248,0.12)}
.rank-select option,.rank-select optgroup{background:#1e3a5f;color:#e2e8f0}
.rank-meta{display:flex;justify-content:space-between;gap:.5rem;margin-bottom:.55rem;font-size:.68rem;color:#7dd3fc}
.rank-list{display:flex;flex-direction:column;gap:.45rem;max-height:200px;overflow-y:auto;padding-right:.15rem}
.rank-row{display:flex;align-items:center;gap:.55rem;padding:.42rem .5rem;border-radius:.55rem;background:rgba(125,211,252,0.05);border:1px solid rgba(125,211,252,0.08)}
.rank-order{width:1.5rem;height:1.5rem;border-radius:50%;display:flex;align-items:center;justify-content:center;background:rgba(148,163,184,0.15);color:#cbd5e1;font-size:.72rem;font-weight:700;flex-shrink:0}
.rank-order.top3{background:linear-gradient(135deg,rgba(56,189,248,0.3),rgba(167,139,250,0.26));color:#f8fafc;box-shadow:0 0 16px rgba(56,189,248,0.14)}
.rank-main{flex:1;min-width:0}
.rank-topline{display:flex;justify-content:space-between;gap:.5rem;font-size:.77rem;margin-bottom:.28rem}
.rank-city{font-weight:700;color:#e2e8f0}
.rank-value{color:#7dd3fc;font-weight:700;white-space:nowrap}
.rank-bar-wrap{height:.36rem;background:rgba(255,255,255,0.05);border-radius:999px;overflow:hidden}
.rank-bar{height:100%;border-radius:999px}
.rank-empty{padding:1.2rem .4rem;text-align:center;color:#94a3b8;font-size:.8rem}

/* 7天预报面板 */
.fc-panel-city-row{display:flex;align-items:center;justify-content:space-between;margin-bottom:.6rem;gap:.4rem}
.fc-city-sel{flex:1;padding:.35rem .5rem;background:var(--form-bg, rgba(30,50,78,0.82));border:1px solid rgba(6,182,212,0.28);border-radius:.4rem;color:#e2e8f0;font-size:.78rem;outline:none;cursor:pointer}
.fc-full-link{font-size:.7rem;color:#8b5cf6;text-decoration:none;font-weight:600;white-space:nowrap}
.fc-full-link:hover{color:#a78bfa}
.fc-loading,.fc-empty{text-align:center;color:#64748b;font-size:.78rem;padding:.5rem}
.fc-list{display:flex;flex-direction:column;gap:.2rem}
.fc-row{display:grid;grid-template-columns:20px 26px 42px 1fr 28px 28px;align-items:center;gap:.4rem;padding:.35rem .4rem;border-radius:.4rem;transition:background .2s}
.fc-row:hover{background:rgba(139,92,246,0.07)}
.fc-today{background:rgba(139,92,246,0.08);border:1px solid rgba(139,92,246,0.15)}
.fc-idx{font-size:.65rem;color:#64748b;font-weight:600;text-align:center}
.fc-icon-sm{font-size:1.1rem;text-align:center;text-shadow:0 0 6px currentColor}
.fc-label-sm{font-size:.65rem;color:#94a3b8;text-align:center;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fc-bar-sm{flex:1;height:6px;background:rgba(148,163,184,0.06);border-radius:3px;position:relative;min-width:40px}
.fc-bar-fill-sm{position:absolute;left:0;right:0;background:linear-gradient(90deg,#06b6d4,#8b5cf6);border-radius:3px}
.fc-max{font-size:.72rem;font-weight:700;color:#fca5a5;text-align:right}
.fc-min{font-size:.72rem;color:#67e8f9;text-align:right}
</style>
