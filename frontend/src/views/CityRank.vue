<template>
  <div class="rank-page">
    <nav class="rank-nav">
      <router-link to="/dashboard" class="back-link">← 返回大屏</router-link>
      <div class="nav-title-wrap">
        <h2>🏙️ 历史月度城市排名</h2>
        <p>按月份对比 42 城在空气质量、天气要素与行业指数上的历史排名</p>
      </div>
      <div class="nav-actions">
        <MonthPicker
          v-model="rankMonth"
          :marked-months="markedMonths"
          :all-months="allMonths"
          @change="fetchRank"
        />
        <select
          v-model="rankCategory"
          @change="onCategoryChange"
          class="ctrl ctrl-select ctrl-cat"
          :style="categoryStyle"
        >
          <option v-for="g in rankMetricGroups" :key="g.label" :value="g.label">{{ g.label }}</option>
        </select>
        <select v-model="rankMetric" @change="fetchRank" class="ctrl ctrl-select ctrl-metric" :title="activeMetricLabel">
          <option v-for="m in categoryMetrics" :key="m.value" :value="m.value">{{ m.label }}</option>
        </select>
        <div class="range-inline" title="筛选排名名次区间">
          <span class="range-word">第</span>
          <div class="range-num-wrap">
            <input v-model.number="rankStart" @change="onRangeChange" type="text" inputmode="numeric" class="range-num-input">
            <div class="range-steppers">
              <button type="button" class="range-step-btn" @click="bumpRange('start', 1)" aria-label="增大起始名次">
                <svg viewBox="0 0 24 24"><path d="M6 14l6-6 6 6" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>
              </button>
              <button type="button" class="range-step-btn" @click="bumpRange('start', -1)" aria-label="减小起始名次">
                <svg viewBox="0 0 24 24"><path d="M6 10l6 6 6-6" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>
              </button>
            </div>
          </div>
          <span class="range-word">至</span>
          <span class="range-word">第</span>
          <div class="range-num-wrap">
            <input v-model.number="rankEnd" @change="onRangeChange" type="text" inputmode="numeric" class="range-num-input">
            <div class="range-steppers">
              <button type="button" class="range-step-btn" @click="bumpRange('end', 1)" aria-label="增大截止名次">
                <svg viewBox="0 0 24 24"><path d="M6 14l6-6 6 6" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>
              </button>
              <button type="button" class="range-step-btn" @click="bumpRange('end', -1)" aria-label="减小截止名次">
                <svg viewBox="0 0 24 24"><path d="M6 10l6 6 6-6" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>
              </button>
            </div>
          </div>
          <span class="range-word">名</span>
        </div>
      </div>
    </nav>

    <main class="rank-main">
      <section class="hero-card">
        <div>
          <div class="eyebrow">MONTHLY CITY RANK</div>
          <h1>{{ rankMeta.metricLabel }}</h1>
          <p>
            统计月份：<strong>{{ rankMeta.month || rankMonth }}</strong>
            <span class="sep">•</span>
            排名范围：<strong>第 {{ rankStart }}–{{ rankEnd }} 名</strong>
            <span class="sep">•</span>
            排序方式：<strong>{{ rankMeta.order === 'DESC' ? '数值越高越靠前' : '数值越低越靠前' }}</strong>
          </p>
        </div>
        <div class="hero-badge">
          <span class="badge-label">当前指标</span>
          <span class="badge-value">{{ rankMeta.metricLabel }}</span>
        </div>
      </section>

      <section class="content-grid">
        <div class="summary-strip">
          <div class="summary-item">
            <span>月份</span>
            <strong>{{ rankMeta.month || rankMonth }}</strong>
          </div>
          <div class="summary-item">
            <span>指标</span>
            <strong>{{ rankMeta.metricLabel }}</strong>
          </div>
          <div class="summary-item">
            <span>单位</span>
            <strong>{{ rankMeta.unit || '无' }}</strong>
          </div>
          <div class="summary-item">
            <span>排名范围</span>
            <strong>第 {{ rankStart }}–{{ rankEnd }} 名</strong>
          </div>
          <div class="summary-item" v-if="rankStats.best">
            <span>{{ rankMeta.order === 'ASC' ? '最优' : '最高' }}</span>
            <strong>{{ rankStats.best.city }}</strong>
          </div>
          <div class="summary-item" v-if="rankStats.avg != null">
            <span>上榜均值</span>
            <strong>{{ rankStats.avg }}{{ rankMeta.unit }}</strong>
          </div>
        </div>

        <div class="side-card tips-card">
          <div class="card-head">指标小贴士</div>
          <div class="panel-scroll">
            <div class="tips-block">
              <div class="tips-head">
                <span class="tips-kicker">LIFESTYLE NOTES</span>
                <h3>{{ activeTips.title }}</h3>
                <p>{{ activeTips.subtitle }}</p>
              </div>
              <div class="tips-list">
                <div class="tip-card" v-for="tip in activeTips.items" :key="tip.title">
                  <div class="tip-icon">{{ tip.icon }}</div>
                  <div class="tip-content">
                    <div class="tip-title">{{ tip.title }}</div>
                    <div class="tip-text">{{ tip.text }}</div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <div class="main-card ranking-card">
          <div class="card-head card-head-split">
            <span>城市排名列表</span>
            <button class="refresh-btn" @click="fetchRank">刷新</button>
          </div>
          <div class="panel-scroll">
            <div v-if="rankLoading" class="ranking-state">正在加载排名数据...</div>
            <div v-else-if="!customRank.length" class="ranking-state">该月份暂无排名数据</div>
            <template v-else>
              <div class="full-rank-list">
                <div class="full-rank-row" v-for="(item, idx) in customRank" :key="`${item.city}-${idx}`">
                  <div class="full-rank-order" :class="{ top3: rankStart + idx <= 3 }">{{ rankStart + idx }}</div>
                  <div class="full-rank-main">
                    <div class="full-rank-topline">
                      <div class="full-rank-city-wrap">
                        <span class="full-rank-city">{{ item.city }}</span>
                        <span class="full-rank-count">{{ item.record_count }} 条记录</span>
                      </div>
                      <span class="full-rank-value">{{ formatRankValue(item.metric_value) }}{{ rankMeta.unit }}</span>
                    </div>
                    <div class="full-rank-bar-wrap">
                      <div class="full-rank-bar" :style="{ width: `${rankBarWidth(item.metric_value)}%` }"></div>
                    </div>
                  </div>
                </div>
              </div>
              <div v-if="showExclusionNotice" class="excluded-block">
                <div class="excluded-hd">未纳入参评城市说明</div>
                <p class="excluded-desc">
                  以下城市气象日级有效样本量低于 {{ sparseThreshold }} 天，统计数据可靠性不足，
                  本次「{{ rankCategory }}」排名<strong>不予参评</strong>：
                </p>
                <div class="excluded-list">
                  <div v-for="c in excludedCities" :key="c.city" class="excluded-row">
                    <span class="excluded-city">{{ c.city }}</span>
                    <span class="excluded-badge">样本不足，不予参评</span>
                    <span class="excluded-days">有效样本 {{ c.weather_days }} 天</span>
                  </div>
                </div>
              </div>
            </template>
          </div>
        </div>
      </section>
    </main>
  </div>
</template>

<script setup>
import { ref, onMounted, computed } from 'vue'
import axios from 'axios'
import MonthPicker from '../components/MonthPicker.vue'
import { useMonthCatalog } from '../composables/useMonthCatalog'
import { RANK_METRIC_GROUPS, RANK_CATEGORY_THEME, getCategoryDataSource } from '../constants/rankMetrics'
import { RANK_TIPS_BY_METRIC, DEFAULT_RANK_TIPS } from '../constants/rankTips'

const { catalog, load: loadMonthCatalog, monthsFor } = useMonthCatalog()
const rankMonth = ref('2025-02')
const rankCategory = ref(RANK_METRIC_GROUPS[0].label)
const rankMetric = ref('aqi')
const rankStart = ref(1)
const rankEnd = ref(42)
const rankLoading = ref(false)
const customRank = ref([])
const excludedCities = ref([])
const sparseThreshold = ref(100)
const rankMetricGroups = RANK_METRIC_GROUPS
const rankMeta = ref({ metricLabel: 'AQI月均值', unit: '', month: '2025-02', order: 'ASC' })

const allMonths = computed(() => catalog.value?.all || [])
const markedMonths = computed(() => monthsFor(getCategoryDataSource(rankCategory.value)))

const showExclusionNotice = computed(() =>
  (rankCategory.value === '天气要素' || rankCategory.value === '行业指数') && excludedCities.value.length > 0
)

const categoryMetrics = computed(() => {
  const g = rankMetricGroups.find(item => item.label === rankCategory.value)
  return g?.metrics ?? []
})

const categoryStyle = computed(() => {
  const theme = RANK_CATEGORY_THEME[rankCategory.value] || {}
  return {
    borderColor: theme.border || 'rgba(191,219,254,0.22)',
    backgroundColor: theme.bg || 'rgba(30,50,78,0.82)',
    color: theme.accent || '#e6f0fb',
  }
})

const syncCategoryByMetric = () => {
  for (const g of rankMetricGroups) {
    if (g.metrics.some(m => m.value === rankMetric.value)) {
      rankCategory.value = g.label
      return
    }
  }
}

const onCategoryChange = () => {
  const first = categoryMetrics.value[0]
  if (first) rankMetric.value = first.value
  fetchRank()
}

const normalizeRange = () => {
  rankStart.value = Math.max(1, Math.min(50, Math.round(rankStart.value) || 1))
  rankEnd.value = Math.max(1, Math.min(50, Math.round(rankEnd.value) || 42))
  if (rankEnd.value < rankStart.value) rankEnd.value = rankStart.value
}

const onRangeChange = () => {
  normalizeRange()
  fetchRank()
}

const bumpRange = (field, delta) => {
  if (field === 'start') {
    rankStart.value = Math.max(1, Math.min(50, (Number(rankStart.value) || 1) + delta))
  } else {
    rankEnd.value = Math.max(1, Math.min(50, (Number(rankEnd.value) || 42) + delta))
  }
  onRangeChange()
}

const activeMetricLabel = computed(() => {
  for (const g of rankMetricGroups) {
    const hit = g.metrics.find(m => m.value === rankMetric.value)
    if (hit) return `${g.label} · ${hit.label}`
  }
  return ''
})

const activeTips = computed(() => RANK_TIPS_BY_METRIC[rankMetric.value] || DEFAULT_RANK_TIPS)

const rankStats = computed(() => {
  if (!customRank.value.length) return { best: null, avg: null }
  const nums = customRank.value.map(i => Number(i.metric_value || 0))
  const avg = nums.reduce((a, b) => a + b, 0) / nums.length
  const decimals = rankMetric.value === 'aqi' ? 0 : rankMetric.value === 'co' ? 2 : 1
  return {
    best: customRank.value[0],
    avg: avg.toFixed(decimals),
  }
})

const valueDecimals = (metric) => {
  if (metric === 'aqi') return 0
  if (metric === 'co') return 2
  return 1
}

const formatRankValue = (value) => Number(value || 0).toFixed(valueDecimals(rankMetric.value))

const rankBarWidth = (value) => {
  if (!customRank.value.length) return 0
  const nums = customRank.value.map(item => Number(item.metric_value || 0))
  const max = Math.max(...nums, 1)
  return Math.max(8, (Number(value || 0) / max) * 100)
}

const fetchRank = async () => {
  normalizeRange()
  rankLoading.value = true
  const offset = rankStart.value - 1
  const limit = rankEnd.value - rankStart.value + 1
  try {
    const res = await axios.get('/api/data/custom-rank', {
      params: {
        month: rankMonth.value,
        metric: rankMetric.value,
        limit,
        offset,
      }
    })
    if (res.data.status === 'success') {
      customRank.value = res.data.data || []
      excludedCities.value = res.data.excluded_cities || []
      if (res.data.sparse_threshold) sparseThreshold.value = res.data.sparse_threshold
      rankMeta.value = {
        metricLabel: res.data.metric_label,
        unit: res.data.unit || '',
        month: res.data.month || rankMonth.value,
        order: res.data.order || 'ASC'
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

onMounted(async () => {
  syncCategoryByMetric()
  await loadMonthCatalog()
  try {
    const res = await axios.get('/api/data/overview')
    if (res.data.status === 'success' && res.data.data?.date_to) {
      rankMonth.value = String(res.data.data.date_to).slice(0, 7)
    } else if (allMonths.value.length) {
      rankMonth.value = allMonths.value[0]
    }
  } catch {
    if (allMonths.value.length) rankMonth.value = allMonths.value[0]
  }
  fetchRank()
})
</script>

<style scoped>
*{margin:0;padding:0;box-sizing:border-box}
.rank-page{
  height:100vh;
  display:flex;
  flex-direction:column;
  overflow:hidden;
  color:#d9e7f7;
  background:
    radial-gradient(circle at top left, rgba(125,211,252,0.14), transparent 24%),
    radial-gradient(circle at top right, rgba(196,181,253,0.14), transparent 22%),
    linear-gradient(180deg,#0b1320 0%,#101a2b 100%);
  font-family:'Segoe UI',system-ui,sans-serif;
}
.rank-nav{
  flex-shrink:0;
  position:sticky;top:0;z-index:10;
  display:grid;grid-template-columns:auto 1fr auto;align-items:center;gap:1rem;
  padding:1rem 1.4rem;
  background:rgba(13,21,34,0.72);
  border-bottom:1px solid rgba(186,230,253,0.12);
  backdrop-filter:blur(14px);
}
.back-link{color:#9bd1ff;text-decoration:none;font-weight:600;font-size:.92rem}
.back-link:hover{color:#d8efff}
.nav-title-wrap h2{font-size:1.18rem;font-weight:700;color:#edf6ff;margin-bottom:.2rem}
.nav-title-wrap p{font-size:.78rem;color:#9fb3c8}
.nav-actions{display:flex;gap:.65rem;flex-wrap:wrap;justify-content:flex-end;align-items:center}
.ctrl{
  height:40px;min-width:0;border-radius:.7rem;outline:none;
  border:1px solid rgba(191,219,254,0.22);
  background-color:var(--form-bg, rgba(30,50,78,0.82));color:#e6f0fb;font-size:.86rem;font-weight:600;
  color-scheme:dark;
}
.ctrl-select{
  padding:0 2rem 0 .75rem;min-width:128px;max-width:200px;
  appearance:none;-webkit-appearance:none;cursor:pointer;
  background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 24 24' fill='none' stroke='%2393c5fd' stroke-width='2.5' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpolyline points='6 9 12 15 18 9'/%3E%3C/svg%3E");
  background-repeat:no-repeat;background-position:right .7rem center;background-size:.75rem;
  text-overflow:ellipsis;overflow:hidden;white-space:nowrap;
}
.ctrl-cat{min-width:108px;max-width:128px;font-weight:700}
.ctrl-metric{min-width:148px;max-width:200px}
.ctrl-select:hover{filter:brightness(1.06)}
.ctrl-select:focus{box-shadow:0 0 0 2px rgba(56,189,248,0.12)}
.ctrl-select:hover{background:var(--form-bg-hover, rgba(38,60,90,0.9))}
.ctrl-select option{background:#1e3a5f;color:#e2e8f0}
.range-inline{
  display:flex;align-items:center;gap:.3rem;height:40px;padding:0 .7rem;
  border-radius:.7rem;border:1px solid rgba(191,219,254,0.22);
  background-color:var(--form-bg, rgba(30,50,78,0.82));flex-shrink:0;
}
.range-word{font-size:.78rem;color:#9fb3c8;white-space:nowrap}
.range-num-wrap{
  display:flex;align-items:center;height:28px;border-radius:.45rem;
  border:1px solid rgba(191,219,254,0.18);background:rgba(26,44,68,0.85);overflow:hidden;
}
.range-num-input{
  width:34px;height:100%;padding:0 .15rem;text-align:center;border:none;outline:none;
  background:transparent;color:#eef6ff;font-size:.82rem;font-weight:700;
}
.range-steppers{display:flex;flex-direction:column;border-left:1px solid rgba(191,219,254,0.12)}
.range-step-btn{
  width:18px;height:14px;display:flex;align-items:center;justify-content:center;
  border:none;padding:0;background:rgba(147,197,253,0.06);color:#7dd3fc;cursor:pointer;
}
.range-step-btn svg{width:10px;height:10px}
.range-step-btn:hover{background:rgba(125,211,252,0.2);color:#bae6fd}
.range-step-btn + .range-step-btn{border-top:1px solid rgba(191,219,254,0.1)}
.excluded-block{
  flex-shrink:0;padding:.85rem;border-radius:.85rem;
  border:1px dashed rgba(251,191,36,0.28);background:rgba(251,191,36,0.06);
}
.excluded-hd{font-size:.88rem;font-weight:700;color:#fcd34d;margin-bottom:.45rem}
.excluded-desc{font-size:.78rem;line-height:1.65;color:#b6c8dc;margin-bottom:.75rem}
.excluded-desc strong{color:#fde68a}
.excluded-list{display:flex;flex-direction:column;gap:.45rem}
.excluded-row{
  display:flex;align-items:center;gap:.55rem;flex-wrap:wrap;
  padding:.55rem .7rem;border-radius:.6rem;background:rgba(15,23,42,0.55);
  border:1px solid rgba(148,163,184,0.14);
}
.excluded-city{font-weight:700;color:#94a3b8}
.excluded-badge{
  font-size:.68rem;font-weight:700;padding:.12rem .45rem;border-radius:.35rem;
  background:rgba(100,116,139,0.25);color:#cbd5e1;
}
.excluded-days{font-size:.72rem;color:#64748b;margin-left:auto}
.rank-main{
  flex:1;min-height:0;display:flex;flex-direction:column;
  padding:.85rem 1.2rem 1rem;overflow:hidden;
}
.hero-card{
  flex-shrink:0;
  display:flex;justify-content:space-between;align-items:center;gap:1rem;
  padding:1rem 1.2rem;margin-bottom:.75rem;border-radius:1rem;
  background:linear-gradient(135deg, rgba(147,197,253,0.10), rgba(196,181,253,0.08));
  border:1px solid rgba(191,219,254,0.14);
  box-shadow:0 16px 40px rgba(0,0,0,0.12);
}
.eyebrow{font-size:.72rem;letter-spacing:.18em;color:#9fc4ea;margin-bottom:.45rem}
.hero-card h1{font-size:1.32rem;color:#f3f8ff;margin-bottom:.3rem}
.hero-card p{font-size:.86rem;color:#afc2d8}
.sep{margin:0 .55rem;color:#6782a1}
.hero-badge{
  min-width:220px;padding:1rem 1.1rem;border-radius:1rem;
  background:rgba(234,244,255,0.06);border:1px solid rgba(219,234,254,0.12);
  display:flex;flex-direction:column;gap:.4rem;
}
.badge-label{font-size:.72rem;color:#9bb1ca}
.badge-value{font-size:1.04rem;font-weight:700;color:#eef6ff}
.content-grid{
  flex:1;min-height:0;
  display:grid;
  grid-template-columns:300px 1fr;
  grid-template-rows:auto 1fr;
  gap:.65rem 1rem;
  align-items:stretch;
}
.summary-strip{
  grid-column:1 / -1;
  display:flex;flex-wrap:wrap;gap:.45rem;
  padding:.55rem .65rem;border-radius:.85rem;
  background:rgba(18,28,43,0.55);
  border:1px solid rgba(191,219,254,0.10);
}
.side-card,.main-card{
  border-radius:1rem;
  background:rgba(18,28,43,0.72);
  border:1px solid rgba(191,219,254,0.12);
  box-shadow:0 14px 34px rgba(0,0,0,0.10);
  min-height:0;
  display:flex;flex-direction:column;
  padding:1rem;
  overflow:hidden;
}
.card-head{
  font-size:.9rem;font-weight:700;color:#dcecff;
  padding-bottom:.7rem;margin-bottom:.7rem;
  border-bottom:1px solid rgba(191,219,254,0.10);
  flex-shrink:0;
}
.card-head-split{display:flex;align-items:center;justify-content:space-between}
.panel-scroll{
  flex:1;min-height:0;overflow-y:auto;
  padding-right:.2rem;
}
.summary-item{
  display:flex;align-items:center;gap:.45rem;
  padding:.4rem .65rem;border-radius:.6rem;
  background:rgba(228,240,255,0.04);
  border:1px solid rgba(191,219,254,0.08);
  color:#aac0d7;font-size:.78rem;
}
.summary-item strong{color:#f2f7fd;font-size:.82rem}
.tips-block{
  padding:.85rem;border-radius:.85rem;
  background:linear-gradient(180deg, rgba(219,234,254,0.06), rgba(196,181,253,0.05));
  border:1px solid rgba(191,219,254,0.10);
}
.tips-head{margin-bottom:.75rem}
.tips-kicker{display:inline-block;font-size:.66rem;letter-spacing:.18em;color:#9fc4ea;margin-bottom:.45rem}
.tips-head h3{font-size:1rem;color:#eef6ff;margin-bottom:.35rem}
.tips-head p{font-size:.76rem;line-height:1.55;color:#9db1c9}
.tips-list{display:flex;flex-direction:column;gap:.65rem}
.tip-card{
  display:flex;gap:.7rem;align-items:flex-start;padding:.85rem .8rem;border-radius:.9rem;
  background:rgba(236,245,255,0.05);border:1px solid rgba(191,219,254,0.08);
}
.tip-icon{
  width:2rem;height:2rem;flex-shrink:0;border-radius:.7rem;
  display:flex;align-items:center;justify-content:center;font-size:1rem;
  background:linear-gradient(135deg, rgba(125,211,252,0.26), rgba(196,181,253,0.22));
  box-shadow:inset 0 1px 0 rgba(255,255,255,0.08);
}
.tip-content{min-width:0}
.tip-title{font-size:.82rem;font-weight:700;color:#eef6ff;margin-bottom:.22rem}
.tip-text{font-size:.76rem;line-height:1.65;color:#b6c8dc}
.refresh-btn{
  padding:.42rem .85rem;border:none;border-radius:.7rem;cursor:pointer;
  background:rgba(147,197,253,0.14);color:#dfeeff;font-weight:600;
}
.refresh-btn:hover{background:rgba(147,197,253,0.22)}
.ranking-state{
  min-height:160px;display:flex;align-items:center;justify-content:center;
  color:#9ab1c8;font-size:.95rem;
  border-radius:.85rem;background:rgba(234,244,255,0.02);
  border:1px dashed rgba(191,219,254,0.10);
}
.full-rank-list{
  display:flex;flex-direction:column;gap:.65rem;
}
.full-rank-row{
  display:flex;align-items:center;gap:.8rem;padding:.82rem .95rem;border-radius:.85rem;
  background:rgba(234,244,255,0.04);
  border:1px solid rgba(191,219,254,0.08);flex-shrink:0;
}
.full-rank-order{
  width:2.2rem;height:2.2rem;flex-shrink:0;border-radius:50%;
  display:flex;align-items:center;justify-content:center;
  background:rgba(148,163,184,0.16);color:#dce7f4;font-weight:800;
}
.full-rank-order.top3{
  background:linear-gradient(135deg, rgba(125,211,252,0.30), rgba(196,181,253,0.30));
  color:#fff;
}
.full-rank-main{flex:1;min-width:0}
.full-rank-topline{display:flex;justify-content:space-between;gap:1rem;margin-bottom:.45rem}
.full-rank-city-wrap{display:flex;align-items:center;gap:.65rem;min-width:0}
.full-rank-city{font-size:1rem;font-weight:800;color:#eef6ff}
.full-rank-count{font-size:.74rem;color:#90a7c0;white-space:nowrap}
.full-rank-value{font-size:1.02rem;font-weight:800;color:#a9d7ff;white-space:nowrap}
.full-rank-bar-wrap{height:.52rem;border-radius:999px;overflow:hidden;background:rgba(255,255,255,0.05)}
.full-rank-bar{
  height:100%;border-radius:999px;
  background:linear-gradient(90deg, rgba(96,165,250,0.95), rgba(168,85,247,0.85));
  box-shadow:0 0 14px rgba(125,211,252,0.14);
}
@media (max-width: 960px){
  .rank-page{height:auto;min-height:100vh;overflow:auto}
  .rank-main{overflow:visible}
  .rank-nav{grid-template-columns:1fr;align-items:flex-start}
  .nav-actions{justify-content:flex-start}
  .hero-card{flex-direction:column;align-items:flex-start}
  .hero-badge{min-width:unset;width:100%}
  .content-grid{
    grid-template-columns:1fr;
    grid-template-rows:auto auto auto;
  }
  .tips-card,.ranking-card{min-height:280px}
}
</style>
