<template>
  <div class="page">
    <nav class="nav">
      <router-link to="/dashboard" class="back">← 返回大屏</router-link>
      <h2>⚠️ 预警中心</h2>
      <div class="nav-badge">
        <span v-if="tab === 'history'" class="spark-tag">⚡ Spark 极端事件检测</span>
        <span v-if="tab === 'history'" class="mysql-tag">MySQL 实况融合</span>
        <span v-if="tab === 'forecast'" class="fed-tag">🧠 Fed_STGNN 预测</span>
        <span v-if="tab === 'forecast'" class="rule-tag">规则引擎后处理</span>
      </div>
    </nav>

    <div class="tabs">
      <button :class="{ active: tab === 'history' }" @click="switchTab('history')">
        📜 历史实况预警
      </button>
      <button :class="{ active: tab === 'forecast' }" @click="switchTab('forecast')">
        🔮 未来预测预警
      </button>
    </div>

    <!-- 历史预警 -->
    <div v-if="tab === 'history'" class="content">
      <p v-if="techNote" class="tech-note">{{ techNote }}</p>

      <div class="stats-row" v-if="stats.total">
        <div class="stat-chip total">共 {{ stats.total }} 条</div>
        <div class="stat-chip red" v-if="stats.by_level?.red">🔴 {{ stats.by_level.red }}</div>
        <div class="stat-chip orange" v-if="stats.by_level?.orange">🟠 {{ stats.by_level.orange }}</div>
        <div class="stat-chip yellow" v-if="stats.by_level?.yellow">🟡 {{ stats.by_level.yellow }}</div>
        <div class="stat-chip blue" v-if="stats.by_level?.blue">🔵 {{ stats.by_level.blue }}</div>
      </div>

      <div class="filter-bar">
        <select v-model="filters.city" @change="onFilterChange" class="sel">
          <option value="">全部城市</option>
          <option v-for="c in cities" :key="c" :value="c">{{ c }}</option>
        </select>
        <select v-model="filters.type" @change="onFilterChange" class="sel">
          <option value="">全部类型</option>
          <option v-for="t in typeOptions" :key="t.value" :value="t.value">{{ t.label }}</option>
        </select>
        <select v-model="filters.level" @change="onFilterChange" class="sel">
          <option value="">全部等级</option>
          <option v-for="l in levelOptions" :key="l.value" :value="l.value">{{ l.label }}</option>
        </select>
        <input v-model="filters.start" type="date" class="sel date-inp" @change="onFilterChange" />
        <span class="date-sep">至</span>
        <input v-model="filters.end" type="date" class="sel date-inp" @change="onFilterChange" />
        <button class="btn-reset" @click="resetFilters">重置</button>
      </div>

      <div class="warn-grid">
        <div
          v-for="w in warnings"
          :key="w.uid || w.id"
          class="warn-card"
          :class="w.level_css"
        >
          <div class="wc-head">
            <span class="wc-icon">{{ w.icon }}</span>
            <span class="wc-city">{{ w.city }}</span>
            <span class="wc-date">{{ w.date }}</span>
          </div>
          <div class="wc-title">{{ w.title }}</div>
          <div class="wc-msg">{{ w.message }}</div>
          <div class="wc-stats">
            <span v-if="w.metrics?.max_temp != null">🌡 {{ w.metrics.max_temp }}° / {{ w.metrics.min_temp }}°</span>
            <span v-if="w.metrics?.precipitation">🌧 {{ w.metrics.precipitation }}mm</span>
            <span v-if="w.metrics?.humidity">💧 {{ w.metrics.humidity }}%</span>
            <span v-if="w.metrics?.wind_speed_ms">💨 {{ w.metrics.wind_speed_ms }}m/s</span>
            <span v-if="w.metrics?.aqi">😷 AQI {{ w.metrics.aqi }}</span>
            <span v-if="w.metrics?.pm25">PM2.5 {{ w.metrics.pm25 }}</span>
            <span v-if="w.metrics?.temp_drop_24h">📉 24h↓{{ w.metrics.temp_drop_24h }}°</span>
          </div>
          <p class="wc-detail">{{ w.detail }}</p>
          <div class="wc-foot">
            <span class="wc-badge" :class="'badge-' + w.level">{{ w.level_label }} · {{ w.warning_type_label }}</span>
          </div>
        </div>
      </div>

      <div v-if="loading" class="loading">加载中...</div>
      <div v-if="!loading && warnings.length === 0" class="empty">✅ 当前筛选条件下暂无预警</div>

      <div v-if="!loading && pagination.total > 0" class="pager">
        <button class="pager-btn" :disabled="pagination.page <= 1" @click="goPage(pagination.page - 1)">上一页</button>
        <div class="pager-jump-wrap">
          <span class="pager-label">第</span>
          <input
            v-model="jumpPage"
            type="text"
            inputmode="numeric"
            class="pager-inp"
            :aria-label="'跳转到页码，共' + pagination.total_pages + '页'"
            @keyup.enter="jumpToPage"
          />
          <span class="pager-label">/ {{ pagination.total_pages }} 页</span>
          <button type="button" class="pager-jump-btn" @click="jumpToPage">跳转</button>
        </div>
        <button class="pager-btn" :disabled="pagination.page >= pagination.total_pages" @click="goPage(pagination.page + 1)">下一页</button>
      </div>
    </div>

    <!-- 未来预测预警（Fed_STGNN） -->
    <div v-else class="content">
      <p v-if="techNote" class="tech-note">{{ techNote }}</p>
      <p v-if="predRange.max" class="tech-note forecast-range">
        预测数据范围 {{ predRange.min }} ~ {{ predRange.max }} · {{ predRange.horizon }}
      </p>

      <div class="stats-row" v-if="stats.total">
        <div class="stat-chip total">共 {{ stats.total }} 条</div>
        <div class="stat-chip red" v-if="stats.by_level?.red">🔴 {{ stats.by_level.red }}</div>
        <div class="stat-chip orange" v-if="stats.by_level?.orange">🟠 {{ stats.by_level.orange }}</div>
        <div class="stat-chip yellow" v-if="stats.by_level?.yellow">🟡 {{ stats.by_level.yellow }}</div>
        <div class="stat-chip blue" v-if="stats.by_level?.blue">🔵 {{ stats.by_level.blue }}</div>
      </div>

      <div class="filter-bar">
        <select v-model="filters.city" @change="onFilterChange" class="sel">
          <option value="">全部城市</option>
          <option v-for="c in cities" :key="c" :value="c">{{ c }}</option>
        </select>
        <select v-model="filters.type" @change="onFilterChange" class="sel">
          <option value="">全部类型</option>
          <option v-for="t in typeOptions" :key="t.value" :value="t.value">{{ t.label }}</option>
        </select>
        <select v-model="filters.level" @change="onFilterChange" class="sel">
          <option value="">全部等级</option>
          <option v-for="l in levelOptions" :key="l.value" :value="l.value">{{ l.label }}</option>
        </select>
        <input v-model="filters.start" type="date" class="sel date-inp" @change="onFilterChange" />
        <span class="date-sep">至</span>
        <input v-model="filters.end" type="date" class="sel date-inp" @change="onFilterChange" />
        <button class="btn-reset" @click="resetFilters">重置</button>
      </div>

      <div class="warn-grid">
        <div
          v-for="w in warnings"
          :key="w.uid || w.id"
          class="warn-card"
          :class="w.level_css"
        >
          <div class="wc-head">
            <span class="wc-icon">{{ w.icon }}</span>
            <span class="wc-city">{{ w.city }}</span>
            <span class="wc-date">{{ w.date }}</span>
          </div>
          <div class="wc-title">{{ w.title }}</div>
          <div class="wc-msg">{{ w.message }}</div>
          <div class="wc-stats">
            <span v-if="w.metrics?.max_temp != null">🌡 {{ w.metrics.max_temp }}° / {{ w.metrics.min_temp }}°</span>
            <span v-if="w.metrics?.precipitation">🌧 {{ w.metrics.precipitation }}mm</span>
            <span v-if="w.metrics?.humidity">💧 {{ w.metrics.humidity }}%</span>
            <span v-if="w.metrics?.wind_speed_ms">💨 {{ w.metrics.wind_speed_ms }}m/s</span>
            <span v-if="w.metrics?.aqi">😷 AQI {{ w.metrics.aqi }}</span>
            <span v-if="w.metrics?.pm25">PM2.5 {{ w.metrics.pm25 }}</span>
          </div>
          <p class="wc-detail">{{ w.detail }}</p>
          <div class="wc-foot">
            <span class="wc-badge" :class="'badge-' + w.level">{{ w.level_label }} · {{ w.warning_type_label }}</span>
            <span class="wc-source">{{ w.source_tag || 'Fed_STGNN·预测' }}</span>
          </div>
        </div>
      </div>

      <div v-if="loading" class="loading">加载中...</div>
      <div v-if="!loading && warnings.length === 0" class="empty">✅ 当前筛选条件下暂无预测预警</div>

      <div v-if="!loading && pagination.total > 0" class="pager">
        <button class="pager-btn" :disabled="pagination.page <= 1" @click="goPage(pagination.page - 1)">上一页</button>
        <div class="pager-jump-wrap">
          <span class="pager-label">第</span>
          <input v-model="jumpPage" type="text" inputmode="numeric" class="pager-inp" @keyup.enter="jumpToPage" />
          <span class="pager-label">/ {{ pagination.total_pages }} 页</span>
          <button type="button" class="pager-jump-btn" @click="jumpToPage">跳转</button>
        </div>
        <button class="pager-btn" :disabled="pagination.page >= pagination.total_pages" @click="goPage(pagination.page + 1)">下一页</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import axios from 'axios'

const PAGE_SIZE = 15

const tab = ref('history')
const warnings = ref([])
const cities = ref([])
const loading = ref(false)
const stats = ref({ total: 0, by_level: {}, by_type: {} })
const typeOptions = ref([])
const levelOptions = ref([])
const techNote = ref('')
const sparkCount = ref(0)
const predRange = ref({ min: '', max: '', horizon: '' })
const currentPage = ref(1)
const jumpPage = ref('1')
const pagination = ref({ page: 1, page_size: PAGE_SIZE, total: 0, total_pages: 1 })

const filters = reactive({
  city: '',
  type: '',
  level: '',
  start: '',
  end: '',
})

const fetchWarnings = async () => {
  loading.value = true
  try {
    const params = { mode: 'history', page: currentPage.value, page_size: PAGE_SIZE }
    if (filters.city) params.city = filters.city
    if (filters.type) params.type = filters.type
    if (filters.level) params.level = filters.level
    if (filters.start) params.start = filters.start
    if (filters.end) params.end = filters.end
    const res = await axios.get('/api/data/warnings', { params })
    if (res.data.status === 'success') {
      warnings.value = res.data.data || []
      stats.value = res.data.stats || { total: 0, by_level: {}, by_type: {} }
      pagination.value = res.data.pagination || {
        page: currentPage.value,
        page_size: PAGE_SIZE,
        total: res.data.total || warnings.value.length,
        total_pages: 1,
      }
      currentPage.value = pagination.value.page
      jumpPage.value = String(pagination.value.page)
      typeOptions.value = res.data.type_options || []
      levelOptions.value = res.data.level_options || []
      techNote.value = res.data.tech_note || ''
      sparkCount.value = res.data.spark_event_count || 0
    }
  } catch (e) {
    console.error(e)
  }
  loading.value = false
}

const onFilterChange = () => {
  currentPage.value = 1
  fetchActive()
}

const goPage = (p) => {
  if (p < 1 || p > pagination.value.total_pages || p === currentPage.value) return
  currentPage.value = p
  jumpPage.value = String(p)
  fetchActive()
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

const jumpToPage = () => {
  const max = pagination.value.total_pages
  let p = parseInt(String(jumpPage.value).trim(), 10)
  if (Number.isNaN(p) || p < 1) p = 1
  if (p > max) p = max
  jumpPage.value = String(p)
  if (p !== currentPage.value) {
    currentPage.value = p
    fetchActive()
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }
}

const fetchForecastWarnings = async () => {
  loading.value = true
  try {
    const params = { mode: 'forecast', page: currentPage.value, page_size: PAGE_SIZE }
    if (filters.city) params.city = filters.city
    if (filters.type) params.type = filters.type
    if (filters.level) params.level = filters.level
    if (filters.start) params.start = filters.start
    if (filters.end) params.end = filters.end
    const res = await axios.get('/api/data/warnings', { params })
    if (res.data.status === 'success') {
      warnings.value = res.data.data || []
      stats.value = res.data.stats || { total: 0, by_level: {}, by_type: {} }
      pagination.value = res.data.pagination || { page: 1, page_size: PAGE_SIZE, total: 0, total_pages: 1 }
      currentPage.value = pagination.value.page
      jumpPage.value = String(pagination.value.page)
      typeOptions.value = res.data.type_options || []
      levelOptions.value = res.data.level_options || []
      techNote.value = res.data.tech_note || ''
      predRange.value = res.data.pred_date_range || { min: '', max: '', horizon: '' }
    }
  } catch (e) {
    console.error(e)
    warnings.value = []
  }
  loading.value = false
}

const fetchActive = () => (tab.value === 'history' ? fetchWarnings() : fetchForecastWarnings())

const fetchCities = async () => {
  try {
    const res = await axios.get('/api/data/cities')
    if (res.data.status === 'success') cities.value = res.data.data
  } catch (e) {}
}

const switchTab = (t) => {
  tab.value = t
  currentPage.value = 1
  jumpPage.value = '1'
  if (t === 'history') fetchWarnings()
  else fetchForecastWarnings()
}

const resetFilters = () => {
  filters.city = ''
  filters.type = ''
  filters.level = ''
  filters.start = ''
  filters.end = ''
  currentPage.value = 1
  fetchActive()
}

onMounted(() => {
  fetchCities()
  fetchWarnings()
})
</script>

<style scoped>
*{margin:0;padding:0;box-sizing:border-box}
.page{min-height:100vh;background:#020917;color:#e2e8f0;font-family:'Segoe UI',system-ui,sans-serif}
.nav{display:flex;align-items:center;justify-content:space-between;padding:1rem 1.5rem;background:rgba(15,23,42,0.9);border-bottom:1px solid rgba(6,182,212,0.2);flex-wrap:wrap;gap:.75rem}
.back{color:#06b6d4;text-decoration:none;font-weight:600;transition:color .2s}
.back:hover{color:#a5f3fc}
.nav h2{font-size:1.2rem;font-weight:700}
.nav-badge{display:flex;gap:.5rem;flex-wrap:wrap}
.spark-tag,.mysql-tag,.fed-tag,.rule-tag{font-size:.65rem;padding:.25rem .55rem;border-radius:.35rem;font-weight:600}
.spark-tag{background:rgba(139,92,246,0.15);color:#c4b5fd;border:1px solid rgba(139,92,246,0.35)}
.mysql-tag{background:rgba(6,182,212,0.12);color:#67e8f9;border:1px solid rgba(6,182,212,0.3)}
.fed-tag{background:rgba(16,185,129,0.12);color:#6ee7b7;border:1px solid rgba(16,185,129,0.35)}
.rule-tag{background:rgba(245,158,11,0.12);color:#fcd34d;border:1px solid rgba(245,158,11,0.3)}
.forecast-range{border-left-color:rgba(16,185,129,0.5)!important;background:rgba(16,185,129,0.06)!important}
.wc-source{font-size:.62rem;color:#64748b;margin-left:auto}

.tabs{display:flex;gap:.5rem;padding:.75rem 1.5rem 0}
.tabs button{padding:.55rem 1.1rem;background:rgba(15,23,42,0.7);border:1px solid rgba(255,255,255,0.08);border-radius:.5rem .5rem 0 0;color:#64748b;font-size:.85rem;cursor:pointer;transition:all .2s;display:flex;align-items:center;gap:.4rem}
.tabs button.active{background:rgba(6,182,212,0.1);border-color:rgba(6,182,212,0.35);color:#06b6d4;font-weight:700}
.soon{font-size:.6rem;padding:.1rem .35rem;background:rgba(245,158,11,0.2);color:#fcd34d;border-radius:.25rem}

.content{padding:1rem 1.5rem 2rem}
.tech-note{font-size:.75rem;color:#64748b;margin-bottom:.75rem;padding:.5rem .75rem;background:rgba(139,92,246,0.06);border-left:2px solid rgba(139,92,246,0.4);border-radius:0 .35rem .35rem 0}

.stats-row{display:flex;flex-wrap:wrap;gap:.45rem;margin-bottom:1rem}
.stat-chip{font-size:.72rem;font-weight:700;padding:.3rem .65rem;border-radius:999px;border:1px solid transparent}
.stat-chip.total{background:rgba(148,163,184,0.12);color:#cbd5e1;border-color:rgba(148,163,184,0.25)}
.stat-chip.red{background:rgba(239,68,68,0.12);color:#fca5a5;border-color:rgba(239,68,68,0.3)}
.stat-chip.orange{background:rgba(249,115,22,0.12);color:#fdba74;border-color:rgba(249,115,22,0.3)}
.stat-chip.yellow{background:rgba(234,179,8,0.12);color:#fde047;border-color:rgba(234,179,8,0.3)}
.stat-chip.blue{background:rgba(6,182,212,0.12);color:#67e8f9;border-color:rgba(6,182,212,0.3)}

.filter-bar{display:flex;align-items:center;gap:.55rem;margin-bottom:.75rem;flex-wrap:wrap}
.sel{padding:.45rem .75rem;background:var(--form-bg, rgba(30,50,78,0.82));border:1px solid rgba(6,182,212,0.28);border-radius:.5rem;color:#e2e8f0;font-size:.82rem;cursor:pointer}
.date-inp{min-width:9rem}
.date-sep{font-size:.75rem;color:#64748b}
.btn-reset{padding:.45rem .75rem;background:rgba(148,163,184,0.1);border:1px solid rgba(148,163,184,0.25);border-radius:.5rem;color:#94a3b8;font-size:.78rem;cursor:pointer}
.btn-reset:hover{color:#e2e8f0}

.result-meta{display:flex;gap:1rem;font-size:.75rem;color:#64748b;margin-bottom:1rem}

.warn-grid{display:grid;grid-template-columns:repeat(5,1fr);gap:1rem;min-height:0}
@media (max-width:1400px){.warn-grid{grid-template-columns:repeat(4,1fr)}}
@media (max-width:1100px){.warn-grid{grid-template-columns:repeat(3,1fr)}}
@media (max-width:768px){.warn-grid{grid-template-columns:repeat(2,1fr)}}
@media (max-width:480px){.warn-grid{grid-template-columns:1fr}}
.warn-card{padding:1rem;border-radius:.75rem;border:1px solid rgba(255,255,255,0.08);background:rgba(15,23,42,0.8);transition:all .3s}
.warn-card:hover{transform:translateY(-3px);box-shadow:0 8px 24px rgba(0,0,0,0.4)}
.warn-red{border-left:3px solid #ef4444}
.warn-orange{border-left:3px solid #f97316}
.warn-yellow{border-left:3px solid #eab308}
.warn-blue{border-left:3px solid #06b6d4}
.warn-red:hover{background:rgba(239,68,68,0.08)}
.warn-orange:hover{background:rgba(249,115,22,0.08)}
.warn-yellow:hover{background:rgba(234,179,8,0.08)}
.warn-blue:hover{background:rgba(6,182,212,0.08)}

.wc-head{display:flex;align-items:center;gap:.5rem;margin-bottom:.45rem}
.wc-icon{font-size:1.3rem}
.wc-city{font-weight:700;font-size:.92rem;flex:1}
.wc-date{font-size:.7rem;color:#64748b}
.wc-title{font-size:.95rem;font-weight:700;margin-bottom:.35rem;color:#f8fafc}
.wc-msg{font-size:.82rem;color:#f59e0b;margin-bottom:.5rem;line-height:1.4}
.wc-stats{display:flex;gap:.55rem;font-size:.72rem;color:#94a3b8;flex-wrap:wrap;margin-bottom:.45rem}
.wc-detail{font-size:.72rem;color:#64748b;line-height:1.5;margin-bottom:.55rem}
.wc-foot{display:flex;align-items:center;gap:.5rem;flex-wrap:wrap}
.wc-badge{font-size:.65rem;font-weight:700;padding:.2rem .55rem;border-radius:.3rem}
.badge-red{background:rgba(239,68,68,0.2);color:#fca5a5;border:1px solid rgba(239,68,68,0.35)}
.badge-orange{background:rgba(249,115,22,0.2);color:#fdba74;border:1px solid rgba(249,115,22,0.35)}
.badge-yellow{background:rgba(234,179,8,0.2);color:#fde047;border:1px solid rgba(234,179,8,0.35)}
.badge-blue{background:rgba(6,182,212,0.2);color:#67e8f9;border:1px solid rgba(6,182,212,0.35)}

.loading,.empty{text-align:center;padding:3rem;color:#64748b;font-size:1rem}

.pager{display:flex;align-items:center;justify-content:center;gap:1rem;margin-top:1.5rem;padding-top:1rem;border-top:1px solid rgba(6,182,212,0.12);flex-wrap:wrap}
.pager-btn{padding:.45rem .85rem;background:rgba(15,23,42,0.9);border:1px solid rgba(6,182,212,0.25);border-radius:.45rem;color:#94a3b8;font-size:.82rem;cursor:pointer;transition:all .2s;min-width:4.5rem}
.pager-btn:hover:not(:disabled){color:#06b6d4;border-color:rgba(6,182,212,0.45)}
.pager-btn:disabled{opacity:.35;cursor:not-allowed}
.pager-jump-wrap{display:flex;align-items:center;gap:.45rem}
.pager-label{font-size:.82rem;color:#94a3b8;font-variant-numeric:tabular-nums}
.pager-inp{width:3.2rem;padding:.4rem .35rem;background:rgba(15,23,42,0.95);border:1px solid rgba(6,182,212,0.35);border-radius:.4rem;color:#06b6d4;font-size:.85rem;text-align:center;font-variant-numeric:tabular-nums;outline:none}
.pager-inp:focus{border-color:rgba(6,182,212,0.65);box-shadow:0 0 0 2px rgba(6,182,212,0.15)}
.pager-inp::-webkit-outer-spin-button,.pager-inp::-webkit-inner-spin-button{-webkit-appearance:none;margin:0}
.pager-jump-btn{padding:.4rem .75rem;background:rgba(6,182,212,0.12);border:1px solid rgba(6,182,212,0.35);border-radius:.4rem;color:#06b6d4;font-size:.78rem;font-weight:600;cursor:pointer;transition:all .2s}
.pager-jump-btn:hover{background:rgba(6,182,212,0.22);color:#a5f3fc}

.forecast-placeholder{display:flex;justify-content:center;padding-top:2rem}
.fp-card{max-width:480px;text-align:center;padding:2.5rem 2rem;background:rgba(15,23,42,0.85);border:1px solid rgba(139,92,246,0.25);border-radius:1rem}
.fp-icon{font-size:3rem;margin-bottom:.75rem}
.fp-card h3{font-size:1.15rem;margin-bottom:.5rem;color:#c4b5fd}
.fp-card p{color:#94a3b8;font-size:.88rem;line-height:1.6;margin-bottom:1rem}
.fp-list{text-align:left;font-size:.8rem;color:#64748b;line-height:1.8;margin-bottom:1.25rem;padding-left:1.2rem}
.fp-list code{font-size:.75rem;color:#06b6d4}
.fp-tags{display:flex;justify-content:center;gap:.5rem;margin-bottom:1.25rem;flex-wrap:wrap}
.fp-tags span{font-size:.68rem;padding:.25rem .55rem;background:rgba(255,255,255,0.05);border-radius:.3rem;color:#94a3b8}
.fp-link{color:#06b6d4;text-decoration:none;font-weight:600;font-size:.85rem}
.fp-link:hover{color:#a5f3fc}
</style>
