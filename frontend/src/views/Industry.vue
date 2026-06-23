<template>
  <div class="page">
    <nav class="nav">
      <router-link to="/dashboard" class="back">← 返回大屏</router-link>
      <h2>📊 行业指数分析</h2>
      <div class="nav-right">
        <select v-model="city" @change="onCityChange" class="sel">
          <option v-for="c in cities" :key="c" :value="c">{{ c }}</option>
        </select>
        <input v-model="rangeStart" type="date" class="sel" :min="dataFrom" :max="rangeEnd || dataTo" @change="onRangeChange">
        <span class="sep">~</span>
        <input v-model="rangeEnd" type="date" class="sel" :min="rangeStart || dataFrom" :max="dataTo" @change="onRangeChange">
      </div>
    </nav>

    <div v-if="sparseBlocked" class="sparse-banner">
      <p>
        ⚠️ <strong>{{ city }}</strong> 为少样本城市（库内仅 {{ sparseWeatherDays }} 天气象日级记录，阈值 {{ sparseThreshold }} 天）。
        气象日级有效样本量不足，<strong>无法生成可靠的行业指数</strong>，本页图表暂不展示。
      </p>
      <div v-if="sparseCityList.length" class="sparse-list">
        <span class="sparse-list-lbl">以下城市暂无行业指数分析：</span>
        <span v-for="c in sparseCityList" :key="c.city" class="sparse-chip" :class="{ current: c.city === city }">
          {{ c.city }}（{{ c.weather_days }}天）
        </span>
      </div>
    </div>

    <template v-else>
      <section class="index-guide">
        <div class="guide-item agri">
          <div class="guide-head">🌾 农业指数 <span class="guide-range">0–100 · 越高越适宜</span></div>
          <p>综合评估<strong>温度、湿度、降水量</strong>对农作物生长的适宜程度。温度接近 22°C、湿度适中、降水在 2–18 mm 区间时得分较高；极端高温/低温、过干过湿或暴雨会拉低指数。</p>
        </div>
        <div class="guide-item avi">
          <div class="guide-head">✈️ 航空指数 <span class="guide-range">0–100 · 越高越适宜</span></div>
          <p>反映<strong>风速与空气质量</strong>对航班起降与运行的友好程度。风速在 4–14 m/s 适宜区间、AQI 较低时得分较高；静风、大风或重度污染会显著降低指数。</p>
        </div>
        <div class="guide-item dis">
          <div class="guide-head">⚠️ 灾害风险 <span class="guide-range">15–95 · 越高风险越大</span></div>
          <p>基于<strong>极端天气类型与降水强度</strong>评估气象灾害威胁。暴雨、冰雹、雷电、大雾等恶劣天气及强降水会抬高风险值；晴好少雨天气风险较低。</p>
        </div>
      </section>

      <div class="charts-grid">
        <div class="chart-card span2">
          <div class="card-title-row">
            <div class="card-title">📈 三大行业指数趋势</div>
            <div class="title-badges">
              <span v-if="granLabel" class="gran-badge">{{ granLabel }}</span>
              <span v-if="rangeLabel" class="range-badge">{{ rangeLabel }}</span>
            </div>
          </div>
          <div v-if="trendHint" class="hint">{{ trendHint }}</div>
          <div ref="chartTrend" class="chart-box h320"></div>
        </div>
        <div class="chart-card">
          <div class="card-title">🌾 农业指数分布（区间统计）</div>
          <div ref="chartAgri" class="chart-box"></div>
        </div>
        <div class="chart-card">
          <div class="card-title">✈️ 航空指数分布（区间统计）</div>
          <div ref="chartAviation" class="chart-box"></div>
        </div>
        <div class="chart-card span2 radar-card">
          <div class="card-title-row">
            <div class="card-title">🕸️ 城市行业指数综合雷达图</div>
            <span v-if="rangeLabel" class="range-badge">{{ rangeLabel }} 均值 · {{ radarLegend.cities.length }} 城</span>
          </div>
          <div v-if="radarLegend.cities.length" class="city-legend">
            <button
              v-for="(ct, i) in radarLegend.cities"
              :key="ct"
              type="button"
              class="city-legend-item"
              :class="{ off: !radarLegend.selected[ct] }"
              @click="toggleRadarCity(ct)"
            >
              <span class="city-legend-dot" :style="{ background: radarLegend.colors[ct] || COLORS[i % COLORS.length] }"></span>
              {{ ct }}
            </button>
          </div>
          <div class="radar-zoom">
            <span class="radar-zoom-label">刻度缩放</span>
            <input v-model.number="radarZoom" type="range" min="1" max="4" step="0.25" class="radar-zoom-range" @input="renderRadarChart">
            <button type="button" class="radar-zoom-reset" @click="resetRadarZoom">重置</button>
          </div>
          <div ref="chartRadar" class="chart-box h-radar"></div>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import axios from 'axios'
import * as echarts from 'echarts'

const city = ref('上海')
const cities = ref([])
const rangeStart = ref('')
const rangeEnd = ref('')
const dataFrom = ref('')
const dataTo = ref('')
const granLabel = ref('')
const trendHint = ref('')
const sparseCities = ref({})
const sparseCityList = ref([])
const sparseThreshold = ref(100)
const radarCompareData = ref([])
const radarLegend = ref({ cities: [], selected: {}, colors: {} })
const radarZoom = ref(1)
const chartTrend = ref(null)
const chartAgri = ref(null)
const chartAviation = ref(null)
const chartRadar = ref(null)
let instances = []
let radarChartInstance = null
let trendCtrl = null

const RANGE_INIT_DAYS = 365
const DEFAULT_RADAR_CITIES = ['北京', '上海', '广州', '深圳', '徐州']
const GRAN_RANK = { month: 0, day: 1 }

const BG = '#0f172a'
const TC = '#94a3b8'
const GC = 'rgba(148,163,184,0.08)'
const COLORS = ['#06b6d4', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#ec4899', '#f97316', '#a3e635', '#22d3ee', '#eab308', '#64748b', '#84cc16']
const TT = { backgroundColor: 'rgba(15,23,42,0.95)', borderColor: 'rgba(6,182,212,0.3)', textStyle: { color: '#e2e8f0' } }
const GRID_ZOOM = { left: '3%', right: '4%', bottom: '22%', top: '16%', containLabel: true }

const dataZoomFor = (prefix) => [
  { id: `${prefix}In`, type: 'inside', xAxisIndex: 0, filterMode: 'filter', zoomOnMouseWheel: true, moveOnMouseMove: true, moveOnMouseWheel: false },
  {
    id: `${prefix}Sl`, type: 'slider', xAxisIndex: 0, height: 20, bottom: 6,
    borderColor: 'rgba(6,182,212,0.35)', fillerColor: 'rgba(6,182,212,0.12)',
    handleStyle: { color: '#06b6d4', borderColor: '#06b6d4' },
    moveHandleStyle: { color: '#22d3ee' },
    textStyle: { color: '#64748b', fontSize: 10 },
    dataBackground: { lineStyle: { color: 'rgba(148,163,184,0.35)' }, areaStyle: { color: 'rgba(148,163,184,0.08)' } },
    selectedDataBackground: { lineStyle: { color: '#06b6d4' }, areaStyle: { color: 'rgba(6,182,212,0.15)' } },
  },
]

const sparseWeatherDays = computed(() => sparseCities.value[city.value] ?? 0)
const sparseBlocked = computed(() => city.value in sparseCities.value)


const parseYmd = (s) => {
  const [y, m, d] = String(s).slice(0, 10).split('-').map(Number)
  return new Date(y, m - 1, d)
}

const fmtDate = (d) => {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

const addDays = (ymd, n) => {
  const d = parseYmd(ymd)
  d.setDate(d.getDate() + n)
  return fmtDate(d)
}

const spanDaysInclusive = (start, end) => {
  const s = parseYmd(start)
  const e = parseYmd(end)
  return Math.max(1, Math.round((e - s) / 86400000) + 1)
}

const pickGranularity = (days) => (days > 180 ? 'month' : 'day')

const granLabelText = (gran) => (gran === 'day' ? '日粒度' : '月粒度')

const smoothForGran = (gran) => (gran === 'month' ? 0.45 : 0.25)

const labelDayPart = (label) => {
  const m = String(label).match(/^(\d{4}-\d{2}-\d{2})/)
  return m ? m[1] : null
}

const labelToRangeEnd = (label) => {
  if (/^\d{4}-\d{2}$/.test(label)) {
    const [y, m] = label.split('-').map(Number)
    const last = new Date(y, m, 0).getDate()
    return `${y}-${String(m).padStart(2, '0')}-${String(last).padStart(2, '0')}`
  }
  const day = labelDayPart(label)
  if (day) return day
  return label
}

const labelToRangeStart = (label) => {
  if (/^\d{4}-\d{2}$/.test(label)) return `${label}-01`
  const day = labelDayPart(label)
  if (day) return day
  return label
}

const clampDateRange = (start, end) => {
  let s = start
  let e = end
  if (rangeStart.value && parseYmd(s) < parseYmd(rangeStart.value)) s = rangeStart.value
  if (rangeEnd.value && parseYmd(e) > parseYmd(rangeEnd.value)) e = rangeEnd.value
  if (parseYmd(s) > parseYmd(e) && rangeStart.value && rangeEnd.value) {
    return { start: rangeStart.value, end: rangeEnd.value }
  }
  return { start: s, end: e }
}

const visibleWindowFromLabelZoom = (startPct, endPct, labelList, gran, fallbackStart, fallbackEnd) => {
  if (labelList?.length && ['month', 'day'].includes(gran)) {
    const i0 = Math.max(0, Math.floor(labelList.length * startPct / 100))
    const i1 = Math.min(
      labelList.length - 1,
      Math.max(i0, Math.ceil(labelList.length * endPct / 100) - 1),
    )
    const viewStart = labelToRangeStart(labelList[i0])
    const viewEnd = labelToRangeEnd(labelList[i1])
    return {
      viewStart,
      viewEnd,
      span: spanDaysInclusive(viewStart, viewEnd),
      visiblePoints: i1 - i0 + 1,
    }
  }
  const loadedStart = parseYmd(fallbackStart)
  const loadedEnd = parseYmd(fallbackEnd)
  const totalMs = loadedEnd - loadedStart
  const viewStart = fmtDate(new Date(loadedStart.getTime() + totalMs * startPct / 100))
  const viewEnd = fmtDate(new Date(loadedStart.getTime() + totalMs * endPct / 100))
  return { viewStart, viewEnd, span: spanDaysInclusive(viewStart, viewEnd), visiblePoints: 0 }
}

const resolveSeriesTargetGran = (span, visiblePoints, currentGran) => {
  let targetGran = pickGranularity(span)
  if (currentGran === 'month' && (visiblePoints <= 8 || span <= 180)) {
    targetGran = 'day'
  }
  return targetGran
}

const initChart = (el) => {
  if (!el) return null
  const c = echarts.init(el)
  instances.push(c)
  return c
}

const getOrInitChart = (elRef) => {
  if (!elRef.value) return null
  let c = echarts.getInstanceByDom(elRef.value)
  if (!c) c = initChart(elRef.value)
  return c
}

const getDataZoomRange = (chart) => {
  const opt = chart.getOption()
  const dz = opt.dataZoom || []
  let start = 0
  let end = 100
  dz.forEach((z) => {
    if (z.start != null) start = z.start
    if (z.end != null) end = z.end
  })
  return { start, end }
}

const xAx = (data, rotate = 30) => ({
  type: 'category', data,
  axisLabel: { color: TC, rotate, fontSize: 11 },
  axisLine: { lineStyle: { color: GC } },
  splitLine: { show: false },
})

const yAx = (name) => ({
  type: 'value', name, nameTextStyle: { color: TC },
  splitLine: { lineStyle: { color: GC } },
  axisLabel: { color: TC },
})

function createSeriesController({ chartRef, hintRef, granLabelRef, prefix, render, fetchPayload }) {
  const state = {
    loadedStart: '',
    loadedEnd: '',
    granularity: '',
    labelList: [],
    zoomTimer: null,
    fetching: false,
    suppressZoom: false,
  }

  const getChart = () => getOrInitChart(chartRef)

  const visibleWindowFromZoom = (startPct, endPct) => visibleWindowFromLabelZoom(
    startPct, endPct, state.labelList, state.granularity, state.loadedStart, state.loadedEnd,
  )

  const bindZoomHandler = (chart) => {
    chart.off('datazoom')
    chart.on('datazoom', () => {
      if (state.suppressZoom || state.fetching) return
      clearTimeout(state.zoomTimer)
      state.zoomTimer = setTimeout(() => handleZoom(chart), 300)
    })
  }

  const handleZoom = async (chart) => {
    if (!state.loadedStart || !state.loadedEnd || !state.granularity) return
    const { start, end } = getDataZoomRange(chart)
    const zoomSpan = end - start

    if (zoomSpan >= 98) {
      const loadedSpan = spanDaysInclusive(state.loadedStart, state.loadedEnd)
      const anchorSpan = spanDaysInclusive(rangeStart.value, rangeEnd.value)
      const spanForGran = loadedSpan < anchorSpan ? anchorSpan : loadedSpan
      const targetGran = pickGranularity(spanForGran)
      if (loadedSpan < anchorSpan && rangeStart.value && rangeEnd.value) {
        const { start: s, end: e } = clampDateRange(rangeStart.value, rangeEnd.value)
        await fetchWindow(s, e, targetGran)
        return
      }
      if (GRAN_RANK[targetGran] < GRAN_RANK[state.granularity]) {
        const { start: s, end: e } = clampDateRange(state.loadedStart, state.loadedEnd)
        await fetchWindow(s, e, targetGran)
      }
      return
    }

    const { viewStart, viewEnd, span, visiblePoints } = visibleWindowFromZoom(start, end)
    const { start: reqStart, end: reqEnd } = clampDateRange(viewStart, viewEnd)
    const reqSpan = spanDaysInclusive(reqStart, reqEnd)
    const targetGran = resolveSeriesTargetGran(reqSpan, visiblePoints, state.granularity)
    if (targetGran === state.granularity) return
    await fetchWindow(reqStart, reqEnd, targetGran)
  }

  const renderPayload = (c, payload) => {
    state.granularity = payload.granularity || ''
    state.loadedStart = payload.start
    state.loadedEnd = payload.end
    state.labelList = (payload.data || []).map(r => r.label).filter(Boolean)
    if (granLabelRef) granLabelRef.value = granLabelText(state.granularity)
    state.suppressZoom = true
    render(c, payload, dataZoomFor(prefix))
    bindZoomHandler(c)
    setTimeout(() => { state.suppressZoom = false }, 80)
  }

  const fetchWindow = async (start, end, forceGran = '') => {
    if (!start || !end) {
      if (hintRef) hintRef.value = '请选择起止日期'
      return
    }
    if (state.fetching) return
    state.fetching = true
    try {
      const params = { city: city.value, start, end }
      if (forceGran) params.gran = forceGran
      const raw = await fetchPayload(params)
      const c = getChart()
      if (!c) return
      if (raw.status !== 'success') {
        if (hintRef) hintRef.value = raw.message || '加载失败'
        if (granLabelRef) granLabelRef.value = ''
        c.clear()
        return
      }
      if (hintRef) hintRef.value = ''
      if (!raw.data?.length) {
        if (hintRef) hintRef.value = '该时间范围内暂无数据'
        if (granLabelRef) granLabelRef.value = ''
        c.clear()
        return
      }
      renderPayload(c, raw)
    } catch (e) {
      if (hintRef) hintRef.value = '数据加载失败'
      if (granLabelRef) granLabelRef.value = ''
      getChart()?.clear()
    } finally {
      state.fetching = false
    }
  }

  return { fetchWindow, getChart }
}

const getRadarChart = () => {
  if (!chartRadar.value) return null
  if (radarChartInstance && !radarChartInstance.isDisposed()) return radarChartInstance
  radarChartInstance = echarts.init(chartRadar.value)
  if (!instances.includes(radarChartInstance)) instances.push(radarChartInstance)
  return radarChartInstance
}

const disposeCharts = () => {
  instances.forEach(c => c.dispose())
  instances = []
  radarChartInstance = null
}

const buildTrendController = () => {
  trendCtrl = createSeriesController({
    chartRef: chartTrend,
    hintRef: trendHint,
    granLabelRef: granLabel,
    prefix: 'ind',
    fetchPayload: async (params) => {
      const res = await axios.get('/api/data/industry/trend', { params })
      const body = res.data
      if (body.status !== 'success') return body
      const gran = params.gran || body.granularity || 'month'
      return {
        ...body,
        granularity: gran,
        start: params.start,
        end: params.end,
        data: (body.data || []).map(r => ({
          ...r,
          label: r.date || r.month,
          agriculture: r.agriculture,
          aviation: r.aviation,
          disaster: r.disaster,
        })),
      }
    },
    render: (c, payload, dataZoom) => {
      const { data, granularity: gran } = payload
      const labels = data.map(r => r.label)
      const smooth = smoothForGran(gran)
      c.setOption({
        backgroundColor: BG,
        tooltip: { ...TT, trigger: 'axis' },
        legend: { textStyle: { color: TC }, top: 5 },
        grid: GRID_ZOOM,
        dataZoom: dataZoom.map(z => ({ ...z, start: 0, end: 100 })),
        xAxis: xAx(labels, gran === 'day' ? 35 : 30),
        yAxis: { ...yAx('指数(0-100)'), min: 0, max: 100 },
        series: [
          { name: '农业指数', type: 'line', smooth, data: data.map(r => r.agriculture), lineStyle: { color: '#10b981', width: 2 }, itemStyle: { color: '#10b981' }, areaStyle: { color: 'rgba(16,185,129,0.08)' }, showSymbol: labels.length <= 31 },
          { name: '航空指数', type: 'line', smooth, data: data.map(r => r.aviation), lineStyle: { color: '#06b6d4', width: 2 }, itemStyle: { color: '#06b6d4' }, areaStyle: { color: 'rgba(6,182,212,0.08)' }, showSymbol: false },
          { name: '灾害风险', type: 'line', smooth, data: data.map(r => r.disaster), lineStyle: { color: '#ef4444', width: 2 }, itemStyle: { color: '#ef4444' }, areaStyle: { color: 'rgba(239,68,68,0.08)' }, showSymbol: false },
        ],
      }, true)
    },
  })
}

const loadTrend = () => {
  if (!rangeStart.value || !rangeEnd.value || !trendCtrl) return
  const gran = pickGranularity(spanDaysInclusive(rangeStart.value, rangeEnd.value))
  trendCtrl.fetchWindow(rangeStart.value, rangeEnd.value, gran)
}

const makeDistChart = (el, data, name, color) => {
  const bins = [0, 20, 40, 60, 80, 100]
  const labels = ['0-20', '20-40', '40-60', '60-80', '80-100']
  const counts = labels.map((_, i) => data.filter(v => v > bins[i] && v <= bins[i + 1]).length)
  const c = initChart(el)
  if (!c) return
  c.setOption({
    backgroundColor: BG,
    tooltip: {
      ...TT, trigger: 'axis', axisPointer: { type: 'shadow' },
      formatter: (params) => {
        const p = params[0]
        return `${p.name}<br/>${p.marker}${name}: ${p.value} 天`
      },
    },
    grid: { left: '3%', right: '4%', bottom: '10%', top: '15%', containLabel: true },
    xAxis: xAx(labels, 0),
    yAxis: yAx('天数'),
    series: [{
      name, type: 'bar', data: counts, barMaxWidth: 40,
      itemStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color }, { offset: 1, color: `${color}30` }]) },
      label: { show: true, position: 'top', color: TC, fontSize: 11 },
    }],
  }, true)
}

const loadDistCharts = async () => {
  if (!rangeStart.value || !rangeEnd.value) return
  try {
    const res = await axios.get('/api/data/industry/trend', {
      params: { city: city.value, start: rangeStart.value, end: rangeEnd.value, gran: 'day' },
    })
    if (res.data.status !== 'success') return
    const d = res.data.data || []
    makeDistChart(chartAgri.value, d.map(r => Number(r.agriculture)), '农业指数', '#10b981')
    makeDistChart(chartAviation.value, d.map(r => Number(r.aviation)), '航空指数', '#06b6d4')
  } catch (e) { /* ignore */ }
}

const initRadarLegend = (rows) => {
  const cityList = rows.map(r => r.city)
  const selected = {}
  cityList.forEach((ct) => {
    selected[ct] = DEFAULT_RADAR_CITIES.includes(ct)
  })
  if (!cityList.some(ct => selected[ct])) {
    DEFAULT_RADAR_CITIES.filter(ct => cityList.includes(ct)).forEach(ct => { selected[ct] = true })
  }
  if (!cityList.some(ct => selected[ct])) {
    cityList.slice(0, 5).forEach(ct => { selected[ct] = true })
  }
  radarLegend.value = {
    cities: cityList,
    selected: { ...selected },
    colors: Object.fromEntries(cityList.map((ct, i) => [ct, COLORS[i % COLORS.length]])),
  }
}

const RADAR_KEYS = ['agriculture', 'aviation', 'disaster']
const RADAR_LABELS = ['农业指数', '航空指数', '灾害风险']

const computeRadarAutoMax = (active) => {
  let mx = 0
  active.forEach((r) => {
    RADAR_KEYS.forEach((k) => {
      const v = Number(r[k])
      if (!Number.isNaN(v) && v > mx) mx = v
    })
  })
  return Math.min(100, Math.max(12, Math.ceil(mx * 1.25) || 12))
}

const getRadarIndicatorMax = (active) => {
  const auto = computeRadarAutoMax(active)
  return Math.max(8, auto / radarZoom.value)
}

const renderRadarChart = () => {
  const all = radarCompareData.value
  if (!all.length) return
  const active = all.filter(r => radarLegend.value.selected[r.city])
  if (!active.length) return
  const indicatorMax = getRadarIndicatorMax(active)
  const c = getRadarChart()
  if (!c) return
  c.setOption({
    backgroundColor: BG,
    legend: { show: false },
    tooltip: {
      ...TT,
      formatter: (p) => {
        const row = active.find(r => r.city === p.name)
        if (!row) return p.name
        return `${p.name}<br/>农业: ${row.agriculture}<br/>航空: ${row.aviation}<br/>灾害风险: ${row.disaster}`
      },
    },
    radar: {
      center: ['50%', '54%'],
      radius: '62%',
      indicator: RADAR_LABELS.map(name => ({ name, max: indicatorMax })),
      axisName: { color: '#cbd5e1', fontSize: 11 },
      splitLine: {
        lineStyle: { color: 'rgba(6,182,212,0.42)', width: 1.2 },
      },
      axisLine: {
        lineStyle: { color: 'rgba(34,211,238,0.65)', width: 1.5 },
      },
      splitArea: {
        areaStyle: {
          color: ['rgba(6,182,212,0.05)', 'rgba(6,182,212,0.12)'],
        },
      },
    },
    series: [{
      type: 'radar',
      data: active.map((r) => {
        const color = radarLegend.value.colors[r.city] || COLORS[0]
        return {
          name: r.city,
          value: [r.agriculture, r.aviation, r.disaster],
          lineStyle: { color, width: 2 },
          areaStyle: { color: `${color}33` },
          itemStyle: { color },
          symbolSize: 5,
        }
      }),
    }],
  }, true)
}

const toggleRadarCity = (ct) => {
  radarLegend.value.selected[ct] = !radarLegend.value.selected[ct]
  renderRadarChart()
}

const resetRadarZoom = () => {
  radarZoom.value = 1
  renderRadarChart()
}

const loadRadar = async () => {
  try {
    const params = {}
    if (rangeStart.value) params.start = rangeStart.value
    if (rangeEnd.value) params.end = rangeEnd.value
    const res = await axios.get('/api/data/industry/radar', { params })
    if (res.data.status !== 'success') return
    radarCompareData.value = res.data.data || []
    initRadarLegend(radarCompareData.value)
    renderRadarChart()
  } catch (e) { /* ignore */ }
}

const loadAll = () => {
  disposeCharts()
  buildTrendController()
  if (sparseBlocked.value) return
  loadTrend()
  loadDistCharts()
  loadRadar()
}

const onCityChange = async () => {
  await initDateRange()
  loadAll()
}

const onRangeChange = () => {
  if (rangeStart.value && rangeEnd.value && parseYmd(rangeStart.value) > parseYmd(rangeEnd.value)) {
    rangeEnd.value = rangeStart.value
  }
  loadAll()
}

const loadSparseCities = async () => {
  try {
    const res = await axios.get('/api/data/weather/sparse-cities')
    if (res.data.status === 'success') {
      sparseThreshold.value = res.data.threshold ?? 100
      sparseCityList.value = res.data.data || []
      sparseCities.value = Object.fromEntries(sparseCityList.value.map(r => [r.city, r.weather_days]))
    }
  } catch (e) { /* ignore */ }
}

const initDateRange = async () => {
  if (sparseBlocked.value) return
  try {
    const res = await axios.get('/api/data/industry/trend', { params: { city: city.value, gran: 'month' } })
    if (res.data.status === 'success' && res.data.meta) {
      dataFrom.value = res.data.meta.date_from || ''
      dataTo.value = res.data.meta.date_to || ''
    }
  } catch (e) { /* ignore */ }

  if (!dataTo.value) {
    try {
      const ov = await axios.get('/api/data/overview')
      if (ov.data.status === 'success') {
        dataFrom.value = String(ov.data.data.date_from || '').slice(0, 10)
        dataTo.value = String(ov.data.data.date_to || '').slice(0, 10)
      }
    } catch (e) { /* ignore */ }
  }

  if (dataTo.value) {
    rangeEnd.value = dataTo.value
    rangeStart.value = addDays(dataTo.value, -(RANGE_INIT_DAYS - 1))
    if (dataFrom.value && parseYmd(rangeStart.value) < parseYmd(dataFrom.value)) {
      rangeStart.value = dataFrom.value
    }
  }
}

onMounted(async () => {
  await loadSparseCities()
  try {
    const res = await axios.get('/api/data/cities')
    if (res.data.status === 'success') cities.value = res.data.data
  } catch (e) { /* ignore */ }
  await initDateRange()
  loadAll()
})

onUnmounted(() => disposeCharts())
</script>

<style scoped>
*{margin:0;padding:0;box-sizing:border-box}
.page{min-height:100vh;background:#020917;color:#e2e8f0;font-family:'Segoe UI',system-ui,sans-serif}
.nav{
  display:grid;grid-template-columns:1fr auto 1fr;align-items:center;
  padding:1rem 1.5rem;background:rgba(15,23,42,0.95);
  border-bottom:1px solid rgba(6,182,212,0.2);position:sticky;top:0;z-index:10
}
.back{justify-self:start;color:#06b6d4;text-decoration:none;font-weight:600;font-size:.9rem}
.back:hover{color:#a5f3fc}
.nav h2{justify-self:center;font-size:1.1rem;font-weight:700;margin:0}
.nav-right{justify-self:end;display:flex;align-items:center;gap:.5rem;flex-wrap:wrap}
.sep{color:#64748b;font-size:.85rem}
.sel{
  padding:.4rem .65rem;background:var(--form-bg, rgba(30,50,78,0.82));
  border:1px solid rgba(6,182,212,0.28);border-radius:.4rem;
  color:#e2e8f0;font-size:.82rem;cursor:pointer;outline:none;color-scheme:dark
}
.index-guide{
  display:grid;grid-template-columns:repeat(3,1fr);gap:.75rem;
  margin:1rem 1rem 0;padding:0
}
.guide-item{
  padding:.75rem .85rem;border-radius:.6rem;border:1px solid rgba(148,163,184,0.15);
  background:rgba(15,23,42,0.65);line-height:1.55;font-size:.78rem;color:#94a3b8
}
.guide-item strong{color:#cbd5e1;font-weight:600}
.guide-head{font-size:.82rem;font-weight:700;color:#e2e8f0;margin-bottom:.35rem;display:flex;align-items:center;gap:.4rem;flex-wrap:wrap}
.guide-range{font-size:.68rem;font-weight:500;color:#64748b}
.guide-item.agri{border-color:rgba(16,185,129,0.25);background:rgba(16,185,129,0.06)}
.guide-item.avi{border-color:rgba(6,182,212,0.25);background:rgba(6,182,212,0.06)}
.guide-item.dis{border-color:rgba(239,68,68,0.25);background:rgba(239,68,68,0.06)}
.sparse-banner{
  margin:1rem 1.5rem 0;padding:.75rem 1rem;
  background:rgba(245,158,11,0.12);border:1px solid rgba(245,158,11,0.35);
  border-radius:.5rem;color:#fbbf24;font-size:.85rem;line-height:1.55
}
.sparse-banner p{margin:0}
.sparse-list{display:flex;flex-wrap:wrap;align-items:center;gap:.35rem .5rem;margin-top:.55rem}
.sparse-list-lbl{font-size:.75rem;color:#d97706}
.sparse-chip{
  font-size:.72rem;padding:.15rem .45rem;border-radius:.3rem;
  background:rgba(245,158,11,0.15);color:#fde68a;border:1px solid rgba(245,158,11,0.25)
}
.sparse-chip.current{background:rgba(245,158,11,0.35);border-color:rgba(251,191,36,0.6);font-weight:700}
.charts-grid{display:grid;grid-template-columns:1fr 1fr;gap:1rem;padding:1rem}
.chart-card{background:rgba(15,23,42,0.8);border:1px solid rgba(6,182,212,0.12);border-radius:.75rem;padding:1rem;transition:border-color .3s}
.chart-card:hover{border-color:rgba(6,182,212,0.35)}
.span2{grid-column:span 2}
.radar-card{padding-bottom:1.25rem}
.card-title{font-size:.85rem;font-weight:600;color:#94a3b8;margin-bottom:.75rem;padding-bottom:.5rem;border-bottom:1px solid rgba(6,182,212,0.1)}
.card-title-row{
  display:flex;align-items:center;justify-content:space-between;gap:.75rem;
  margin-bottom:.75rem;padding-bottom:.5rem;border-bottom:1px solid rgba(6,182,212,0.1)
}
.card-title-row .card-title{margin:0;padding:0;border:none}
.title-badges{display:flex;align-items:center;gap:.4rem;flex-wrap:wrap}
.gran-badge{
  font-size:.68rem;padding:.15rem .45rem;border-radius:.25rem;
  background:rgba(139,92,246,0.15);color:#c4b5fd;border:1px solid rgba(139,92,246,0.35);white-space:nowrap
}
.range-badge{
  font-size:.68rem;padding:.15rem .45rem;border-radius:.25rem;
  background:rgba(6,182,212,0.12);color:#67e8f9;border:1px solid rgba(6,182,212,0.25);white-space:nowrap
}
.hint{font-size:.78rem;color:#fbbf24;margin:-.35rem 0 .5rem}
.city-legend{display:flex;flex-wrap:wrap;align-items:center;gap:.4rem .75rem;margin-bottom:.55rem;padding:0 .1rem;max-height:72px;overflow-y:auto}
.city-legend-item{
  display:inline-flex;align-items:center;gap:.35rem;padding:.12rem 0;border:none;
  background:transparent;color:#cbd5e1;font-size:.78rem;cursor:pointer;white-space:nowrap;transition:opacity .2s,color .2s
}
.city-legend-item.off{opacity:.35;color:#64748b}
.city-legend-item:hover{color:#e2e8f0}
.city-legend-dot{width:11px;height:11px;border-radius:50%;flex-shrink:0}
.radar-zoom{display:flex;align-items:center;gap:.55rem;margin-bottom:.55rem;font-size:.75rem;color:#94a3b8}
.radar-zoom-range{flex:1;min-width:80px;max-width:200px;accent-color:#06b6d4}
.radar-zoom-reset{
  padding:.15rem .45rem;border:1px solid rgba(6,182,212,0.35);border-radius:.35rem;
  background:transparent;color:#06b6d4;font-size:.72rem;cursor:pointer
}
.radar-zoom-reset:hover{background:rgba(6,182,212,0.12)}
.chart-box{height:240px;width:100%}
.h320{height:320px}
.h-radar{height:460px;min-height:360px}
@media(max-width:1100px){
  .index-guide{grid-template-columns:1fr}
}
@media(max-width:900px){
  .nav{grid-template-columns:1fr;gap:.75rem}
  .nav h2{justify-self:start}
  .nav-right{justify-self:stretch}
  .charts-grid{grid-template-columns:1fr}
  .span2{grid-column:span 1}
  .h-radar{height:360px}
}
</style>
