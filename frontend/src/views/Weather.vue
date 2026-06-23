<template>
  <div class="page">
    <nav class="nav">
      <router-link to="/dashboard" class="back">← 返回大屏</router-link>
      <h2>🌤️ 天气分析</h2>
      <div class="nav-right">
        <select v-model="city" @change="loadAll" class="sel">
          <option v-for="c in cities" :key="c" :value="c">{{ c }}</option>
        </select>
        <input v-model="rangeStart" type="date" class="sel" @change="loadRangeSeries">
        <span class="sep">~</span>
        <input v-model="rangeEnd" type="date" class="sel" @change="loadRangeSeries">
      </div>
    </nav>
    <div v-if="sparseWarning" class="sparse-banner">
      ⚠️ 该城市原始气象数据不足（仅 {{ sparseWeatherDays }} 天记录），图表仅供参考
    </div>
    <div class="charts-grid">
      <div class="chart-card span2">
        <div class="card-title-row">
          <div class="card-title">📈 气温序列分析</div>
        </div>
        <div v-if="tempSeriesHint" class="hint">{{ tempSeriesHint }}</div>
        <div ref="chartTempSeries" class="chart-box h360"></div>
      </div>
      <div class="chart-card span2">
        <div class="card-title">🌧️ 月降水量统计</div>
        <div ref="chartPrecip" class="chart-box h360"></div>
      </div>
      <div class="chart-card span2">
        <div class="card-title-row">
          <div class="card-title">💧 湿度变化趋势</div>
        </div>
        <div v-if="humiditySeriesHint" class="hint">{{ humiditySeriesHint }}</div>
        <div ref="chartHumidity" class="chart-box h360"></div>
      </div>
      <div class="chart-card">
        <div class="card-title">🌀 天气类型分布</div>
        <div ref="chartType" class="chart-box h360"></div>
      </div>
      <div class="chart-card">
        <div class="card-title">🌪️ 风向分布玫瑰图</div>
        <div ref="chartWind" class="chart-box h360"></div>
      </div>
      <div class="chart-card span2">
        <div class="card-title">🏙️ 多城市均温对比</div>
        <div v-if="cityCompLegend.cities.length" class="city-legend">
          <button
            v-for="(ct, i) in cityCompLegend.cities"
            :key="ct"
            type="button"
            class="city-legend-item"
            :class="{ off: !cityCompLegend.selected[ct] }"
            @click="toggleCityCompLegend(ct)"
          >
            <span class="city-legend-dot" :style="{ background: cityCompLegend.colors[ct] || COLORS[i % COLORS.length] }"></span>
            {{ ct }}
          </button>
        </div>
        <div ref="chartCity" class="chart-box h480"></div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import axios from 'axios'
import * as echarts from 'echarts'

const city = ref('上海')
const cities = ref([])
const chartTempSeries = ref(null)
const chartPrecip = ref(null)
const chartHumidity = ref(null)
const chartType = ref(null)
const chartWind = ref(null)
const chartCity = ref(null)
const rangeStart = ref('')
const rangeEnd = ref('')
const tempSeriesHint = ref('')
const humiditySeriesHint = ref('')
const sparseCities = ref({})
const cityCompLegend = ref({ cities: [], selected: {}, colors: {} })

const DEFAULT_CITY_COMP = ['上海', '北京', '广州', '深圳', '徐州']

const RANGE_INIT_DAYS = 90
const GRAN_RANK = { month: 0, day: 1, hour: 2 }
let instances = []

const sparseWeatherDays = computed(() => sparseCities.value[city.value] ?? 0)
const sparseWarning = computed(() => city.value in sparseCities.value)

const BG = '#0f172a'
const TC = '#94a3b8'
const GC = 'rgba(148,163,184,0.08)'
const COLORS = ['#06b6d4','#10b981','#f59e0b','#8b5cf6','#ef4444','#ec4899','#f97316','#a3e635']
const TT = { backgroundColor:'rgba(15,23,42,0.95)', borderColor:'rgba(6,182,212,0.3)', textStyle:{ color:'#e2e8f0' } }
const GRID = { left:'3%', right:'4%', bottom:'10%', top:'15%', containLabel:true }
const GRID_ZOOM = { left:'3%', right:'4%', bottom:'22%', top:'16%', containLabel:true }

const dataZoomFor = (prefix) => [
  { id: `${prefix}Inside`, type: 'inside', xAxisIndex: 0, filterMode: 'filter', zoomOnMouseWheel: true, moveOnMouseMove: true, moveOnMouseWheel: false },
  {
    id: `${prefix}Slider`, type: 'slider', xAxisIndex: 0, height: 20, bottom: 6,
    borderColor: 'rgba(6,182,212,0.35)', fillerColor: 'rgba(6,182,212,0.12)',
    handleStyle: { color: '#06b6d4', borderColor: '#06b6d4' },
    moveHandleStyle: { color: '#22d3ee' },
    textStyle: { color: '#64748b', fontSize: 10 },
    dataBackground: { lineStyle: { color: 'rgba(148,163,184,0.35)' }, areaStyle: { color: 'rgba(148,163,184,0.08)' } },
    selectedDataBackground: { lineStyle: { color: '#06b6d4' }, areaStyle: { color: 'rgba(6,182,212,0.15)' } },
  },
]

const fmtDate = (d) => {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

const parseYmd = (s) => {
  const [y, m, d] = String(s).slice(0, 10).split('-').map(Number)
  return new Date(y, m - 1, d)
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

const pickGranularity = (days) => {
  if (days > 180) return 'month'
  if (days > 30) return 'day'
  return 'hour'
}

const smoothForGran = (gran) => (gran === 'month' ? 0.45 : gran === 'day' ? 0.25 : 0)

const WIND_ORDER = ['北', '东北', '东', '东南', '南', '西南', '西', '西北']

const colorForWeatherType = (name) => {
  const w = String(name || '')
  if (w.includes('暴雨')) return '#6366f1'
  if (w.includes('雷')) return '#8b5cf6'
  if (w.includes('大雨')) return '#0284c7'
  if (w.includes('中雨')) return '#06b6d4'
  if (w.includes('雨')) return '#22d3ee'
  if (w.includes('雪')) return '#a5f3fc'
  if (w.includes('雾') || w.includes('霾')) return '#64748b'
  if (w.includes('多云')) return '#fbbf24'
  if (w.includes('晴')) return '#f59e0b'
  if (w.includes('阴')) return '#94a3b8'
  return '#06b6d4'
}

const normalizeWindRows = (rows) => {
  const map = Object.fromEntries(rows.map(r => [r.wind_direction, Number(r.count) || 0]))
  return WIND_ORDER.map(dir => ({ direction: dir, count: map[dir] || 0 }))
}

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
  const anchorStart = rangeStart.value
  const anchorEnd = rangeEnd.value
  if (anchorStart && parseYmd(s) < parseYmd(anchorStart)) s = anchorStart
  if (anchorEnd && parseYmd(e) > parseYmd(anchorEnd)) e = anchorEnd
  if (parseYmd(s) > parseYmd(e) && anchorStart && anchorEnd) {
    return { start: anchorStart, end: anchorEnd }
  }
  return { start: s, end: e }
}

const visibleWindowFromLabelZoom = (startPct, endPct, labelList, gran, fallbackStart, fallbackEnd) => {
  if (labelList?.length && ['month', 'day', 'hour'].includes(gran)) {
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

const pickNiceInterval = (range, targetSplits = 6) => {
  const rough = range / targetSplits
  const steps = [1, 2, 3, 5, 8, 10, 15, 20, 25]
  return steps.find(s => rough <= s) || Math.ceil(rough / 5) * 5
}

const calcCityCompYBounds = (temps, selectedCount = 8) => {
  const vals = temps.filter(v => v != null && !Number.isNaN(v))
  if (!vals.length) return { min: 0, max: 35, interval: 5 }
  let lo = Math.min(...vals)
  let hi = Math.max(...vals)
  const span = hi - lo || 6
  const padRatio = selectedCount > 12 ? 0.05 : selectedCount > 8 ? 0.07 : 0.1
  const pad = Math.max(1.5, span * padRatio)
  lo -= pad
  hi += pad
  const interval = pickNiceInterval(hi - lo)
  lo = Math.floor(lo / interval) * interval
  hi = Math.ceil(hi / interval) * interval
  if (hi - lo < interval * 3) {
    hi = lo + interval * 3
  }
  return { min: lo, max: hi, interval }
}

const init = (el) => {
  const c = echarts.init(el)
  instances.push(c)
  return c
}

const getOrInitChart = (elRef) => {
  if (!elRef.value) return null
  let c = echarts.getInstanceByDom(elRef.value)
  if (!c) c = init(elRef.value)
  return c
}

const xAxis = (data) => ({ type:'category', data, axisLabel:{ color:TC, rotate:30, fontSize:11 }, axisLine:{ lineStyle:{ color:GC } }, splitLine:{ show:false } })
const yAxis = (name, extra = {}) => ({ type:'value', name, nameTextStyle:{ color:TC }, splitLine:{ lineStyle:{ color:GC } }, axisLabel:{ color:TC }, ...extra })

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

function createSeriesController({ chartRef, hintRef, apiPath, prefix, render }) {
  const state = {
    loadedStart: '',
    loadedEnd: '',
    granularity: '',
    labelList: [],
    zoomTimer: null,
    fetching: false,
    suppressZoom: false,
  }

  const getChart = () => {
    if (!chartRef.value) return null
    let c = echarts.getInstanceByDom(chartRef.value)
    if (!c) c = init(chartRef.value)
    return c
  }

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
        const { start, end } = clampDateRange(rangeStart.value, rangeEnd.value)
        await fetchWindow(start, end, targetGran)
        return
      }
      if (GRAN_RANK[targetGran] < GRAN_RANK[state.granularity]) {
        const { start, end } = clampDateRange(state.loadedStart, state.loadedEnd)
        await fetchWindow(start, end, targetGran)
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
    const seen = new Set()
    state.labelList = []
    ;(payload.data || []).forEach((r) => {
      if (r.label && !seen.has(r.label)) {
        seen.add(r.label)
        state.labelList.push(r.label)
      }
    })
    state.suppressZoom = true
    render(c, payload, dataZoomFor(prefix))
    bindZoomHandler(c)
    setTimeout(() => { state.suppressZoom = false }, 80)
  }

  const fetchWindow = async (start, end, forceGran = '') => {
    if (!start || !end) {
      hintRef.value = '请选择起止日期'
      return
    }
    if (state.fetching) return
    state.fetching = true
    try {
      const params = { city: city.value, start, end }
      if (forceGran) params.gran = forceGran
      const res = await axios.get(apiPath, { params })
      const c = getChart()
      if (!c) return
      if (res.data.status !== 'success') {
        hintRef.value = res.data.message || '加载失败'
        c.clear()
        return
      }
      hintRef.value = ''
      if (!res.data.data?.length) {
        hintRef.value = '该时间范围内暂无数据'
        c.clear()
        return
      }
      renderPayload(c, res.data)
    } catch (e) {
      hintRef.value = '数据加载失败'
      getChart()?.clear()
    } finally {
      state.fetching = false
    }
  }

  return { fetchWindow, getChart }
}

const tempCtrl = createSeriesController({
  chartRef: chartTempSeries,
  hintRef: tempSeriesHint,
  apiPath: '/api/data/weather/temp-series',
  prefix: 'temp',
  render: (c, payload, dataZoom) => {
    const { data, series_mode: mode, granularity: gran } = payload
    const labels = data.map(r => r.label)
    const smooth = smoothForGran(gran)
    const baseOpt = {
      backgroundColor: BG,
      tooltip: { ...TT, trigger: 'axis' },
      grid: GRID_ZOOM,
      dataZoom: dataZoom.map(z => ({ ...z, start: 0, end: 100 })),
      xAxis: xAxis(labels),
      yAxis: yAxis('温度(°C)'),
    }
    if (mode === 'single') {
      c.setOption({
        ...baseOpt,
        legend: { show: false },
        series: [{
          name: '气温', type: 'line', smooth, showSymbol: false,
          data: data.map(r => r.temp),
          lineStyle: { color: '#f97316', width: 2 },
          areaStyle: { color: 'rgba(249,115,22,0.12)' },
        }],
      }, true)
    } else {
      c.setOption({
        ...baseOpt,
        legend: { textStyle: { color: TC }, top: 4 },
        series: [
          { name: '最高温', type: 'line', smooth, showSymbol: false, data: data.map(r => r.max_temp), lineStyle: { color: '#ef4444', width: 2 }, itemStyle: { color: '#ef4444' }, areaStyle: { color: 'rgba(239,68,68,0.07)' } },
          { name: '平均温', type: 'line', smooth, showSymbol: false, data: data.map(r => r.avg_temp), lineStyle: { color: '#06b6d4', width: 2 }, itemStyle: { color: '#06b6d4' }, areaStyle: { color: 'rgba(6,182,212,0.07)' } },
          { name: '最低温', type: 'line', smooth, showSymbol: false, data: data.map(r => r.min_temp), lineStyle: { color: '#8b5cf6', width: 2 }, itemStyle: { color: '#8b5cf6' }, areaStyle: { color: 'rgba(139,92,246,0.07)' } },
        ],
      }, true)
    }
  },
})

const humidityCtrl = createSeriesController({
  chartRef: chartHumidity,
  hintRef: humiditySeriesHint,
  apiPath: '/api/data/weather/humidity-series',
  prefix: 'humid',
  render: (c, payload, dataZoom) => {
    const { data, granularity: gran } = payload
    const labels = data.map(r => r.label)
    const smooth = smoothForGran(gran)
    c.setOption({
      backgroundColor: BG,
      tooltip: { ...TT, trigger: 'axis', valueFormatter: v => `${v ?? '-'}%` },
      legend: { show: false },
      grid: GRID_ZOOM,
      dataZoom: dataZoom.map(z => ({ ...z, start: 0, end: 100 })),
      xAxis: xAxis(labels),
      yAxis: yAxis('湿度(%)', { min: 0, max: 100 }),
      series: [{
        name: '相对湿度', type: 'line', smooth, showSymbol: false,
        data: data.map(r => r.value),
        lineStyle: { color: '#10b981', width: 2 },
        itemStyle: { color: '#10b981' },
        areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: 'rgba(16,185,129,0.4)' }, { offset: 1, color: 'rgba(16,185,129,0.02)' }]) },
      }],
    }, true)
  },
})

const loadRangeSeries = () => {
  if (!rangeStart.value || !rangeEnd.value) return
  cityCompState.legendSelected = {}
  tempCtrl.fetchWindow(rangeStart.value, rangeEnd.value)
  humidityCtrl.fetchWindow(rangeStart.value, rangeEnd.value)
  loadType()
  loadWind()
  loadCityComp()
}

const rangeQueryParams = () => ({
  city: city.value,
  start: rangeStart.value,
  end: rangeEnd.value,
})

const loadPrecip = async () => {
  try {
    const res = await axios.get(`/api/data/weather/precipitation?city=${city.value}`)
    if (res.data.status !== 'success') return
    const d = res.data.data
    const c = getOrInitChart(chartPrecip)
    if (!c) return
    c.setOption({
      backgroundColor: BG,
      tooltip: { ...TT, trigger: 'axis' },
      legend: { textStyle: { color: TC }, top: 5 },
      grid: GRID,
      xAxis: xAxis(d.map(r => r.month)),
      yAxis: [
        yAxis('降水量(mm)'),
        { type: 'value', name: '雨天数', nameTextStyle: { color: TC }, axisLabel: { color: TC }, splitLine: { show: false } },
      ],
      series: [
        {
          name: '月降水量', type: 'bar', data: d.map(r => r.total), barMaxWidth: 25,
          itemStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: '#06b6d4' }, { offset: 1, color: 'rgba(6,182,212,0.15)' }]) },
        },
        {
          name: '雨天数', type: 'line', yAxisIndex: 1, smooth: true, data: d.map(r => r.rainy_days),
          lineStyle: { color: '#8b5cf6', width: 2 }, itemStyle: { color: '#8b5cf6' },
        },
      ],
    })
  } catch (e) {}
}

const loadAll = () => {
  instances.forEach(c => c.dispose())
  instances = []
  cityCompState.legendSelected = {}
  loadRangeSeries()
  loadPrecip()
}

const loadType = async () => {
  if (!rangeStart.value || !rangeEnd.value) return
  try {
    const res = await axios.get('/api/data/weather/type-distribution', { params: rangeQueryParams() })
    if (res.data.status !== 'success') return
    const d = res.data.data
    const c = getOrInitChart(chartType)
    if (!c) return
    c.setOption({
      backgroundColor: BG,
      tooltip: { ...TT, trigger: 'item', formatter: p => `${p.name}<br/>${p.value} 天 · ${p.percent}%` },
      legend: { orient: 'vertical', right: 8, top: 'middle', textStyle: { color: TC, fontSize: 11 } },
      series: [{
        type: 'pie',
        radius: ['40%', '72%'],
        center: ['40%', '50%'],
        data: d.map(r => ({
          name: r.weather_type,
          value: r.count,
          itemStyle: { color: colorForWeatherType(r.weather_type) },
        })),
        label: { color: TC, fontSize: 11 },
        labelLine: { lineStyle: { color: 'rgba(148,163,184,0.35)' } },
        emphasis: {
          scale: true,
          scaleSize: 8,
          itemStyle: { shadowBlur: 18, shadowColor: 'rgba(6,182,212,0.55)' },
        },
      }],
    })
  } catch (e) {}
}

const loadWind = async () => {
  if (!rangeStart.value || !rangeEnd.value) return
  try {
    const res = await axios.get('/api/data/weather/wind-distribution', { params: rangeQueryParams() })
    if (res.data.status !== 'success') return
    const rows = normalizeWindRows(res.data.data)
    const counts = rows.map(r => r.count)
    const total = counts.reduce((s, n) => s + n, 0)
    const maxCount = Math.max(...counts, 1)
    const maxIdx = counts.indexOf(maxCount)
    const dominant = rows[maxIdx]
    const domPct = total ? ((dominant.count / total) * 100).toFixed(1) : '0'
    const c = getOrInitChart(chartWind)
    if (!c) return
    c.setOption({
      backgroundColor: BG,
      title: {
        subtext: total ? `主导风向：${dominant.direction} · ${domPct}%` : '',
        left: 'center',
        bottom: 2,
        subtextStyle: { color: '#06b6d4', fontSize: 11 },
      },
      tooltip: {
        ...TT,
        formatter: (p) => {
          const pct = total ? ((p.value / total) * 100).toFixed(1) : '0'
          return `${p.name}：${p.value} 天（${pct}%）`
        },
      },
      angleAxis: {
        type: 'category',
        data: rows.map(r => r.direction),
        axisLabel: { color: TC, fontSize: 12, margin: 10 },
        axisLine: { lineStyle: { color: GC } },
      },
      radiusAxis: {
        max: Math.ceil(maxCount * 1.1),
        axisLabel: { color: TC, fontSize: 10 },
        splitLine: { lineStyle: { color: GC } },
        axisLine: { lineStyle: { color: GC } },
      },
      polar: { center: ['50%', '46%'], radius: '76%' },
      series: [{
        type: 'bar',
        coordinateSystem: 'polar',
        roseType: 'area',
        data: counts,
        name: '风向频次',
        barCategoryGap: '8%',
        itemStyle: {
          borderRadius: 2,
          color: (p) => (p.dataIndex === maxIdx
            ? new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: '#22d3ee' }, { offset: 1, color: '#0891b2' }])
            : 'rgba(6,182,212,0.42)'),
        },
        emphasis: {
          itemStyle: {
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: '#67e8f9' }, { offset: 1, color: '#06b6d4' }]),
            shadowBlur: 14,
            shadowColor: 'rgba(6,182,212,0.55)',
          },
        },
      }],
    })
  } catch (e) {}
}

const loadCityComp = async () => fetchCityCompWindow(rangeStart.value, rangeEnd.value)

const cityCompState = {
  loadedStart: '',
  loadedEnd: '',
  granularity: '',
  labelList: [],
  zoomTimer: null,
  fetching: false,
  suppressZoom: false,
  legendSelected: {},
  lastPayload: null,
}

const visibleCityWindowFromZoom = (startPct, endPct) => visibleWindowFromLabelZoom(
  startPct, endPct, cityCompState.labelList, cityCompState.granularity,
  cityCompState.loadedStart, cityCompState.loadedEnd,
)

const resolveCityCompTargetGran = (span, visiblePoints) => resolveSeriesTargetGran(
  span, visiblePoints, cityCompState.granularity,
)

const syncCityCompLegend = (cityList, selectedMap) => {
  cityCompLegend.value = {
    cities: cityList,
    selected: { ...selectedMap },
    colors: Object.fromEntries(cityList.map((ct, i) => [ct, COLORS[i % COLORS.length]])),
  }
}

const toggleCityCompLegend = (ct) => {
  cityCompLegend.value.selected[ct] = !cityCompLegend.value.selected[ct]
  cityCompState.legendSelected[ct] = cityCompLegend.value.selected[ct]
  const c = getOrInitChart(chartCity)
  const payload = cityCompState.lastPayload
  if (!c || !payload) return
  const cityList = cityCompLegend.value.cities
  c.setOption({
    series: cityList.map(name => ({
      name,
      lineStyle: { opacity: cityCompLegend.value.selected[name] ? 1 : 0 },
      itemStyle: { opacity: cityCompLegend.value.selected[name] ? 1 : 0 },
    })),
  })
  const d = payload.data
  const active = cityList.filter(name => cityCompLegend.value.selected[name])
  const temps = d.filter(r => active.includes(r.city)).map(r => r.avg_temp)
  const next = calcCityCompYBounds(temps, active.length)
  c.setOption({ yAxis: { min: next.min, max: next.max, interval: next.interval } })
}

const cityCompTooltipFormatter = (params) => {
  if (!params?.length) return ''
  const selected = cityCompState.legendSelected
  const lines = params.filter(
    p => selected[p.seriesName] !== false && p.value != null && p.value !== '',
  )
  if (!lines.length) return ''
  const header = params[0].axisValueLabel ?? params[0].axisValue
  const body = lines.map(p => `${p.marker}${p.seriesName}: ${p.value}°C`).join('<br/>')
  return `${header}<br/>${body}`
}

const renderCityCompChart = (c, payload) => {
  const d = payload.data
  const cityList = payload.qualified_cities?.length
    ? payload.qualified_cities
    : [...new Set(d.map(r => r.city))].sort()
  const labelList = []
  const seenLabels = new Set()
  d.forEach(r => {
    if (!seenLabels.has(r.label)) {
      seenLabels.add(r.label)
      labelList.push(r.label)
    }
  })
  const gran = payload.granularity || 'month'

  if (!Object.keys(cityCompState.legendSelected).length) {
    cityCompState.legendSelected = Object.fromEntries(
      cityList.map(ct => [ct, DEFAULT_CITY_COMP.includes(ct)]),
    )
    if (!cityList.some(ct => DEFAULT_CITY_COMP.includes(ct))) {
      cityList.slice(0, 5).forEach(ct => { cityCompState.legendSelected[ct] = true })
    }
  } else {
    cityList.forEach(ct => {
      if (cityCompState.legendSelected[ct] === undefined) {
        cityCompState.legendSelected[ct] = DEFAULT_CITY_COMP.includes(ct)
      }
    })
  }

  const activeCities = cityList.filter(ct => cityCompState.legendSelected[ct])
  const activeTemps = d.filter(r => activeCities.includes(r.city)).map(r => r.avg_temp)
  const yBounds = calcCityCompYBounds(activeTemps, activeCities.length)
  syncCityCompLegend(cityList, cityCompState.legendSelected)

  cityCompState.loadedStart = payload.start
  cityCompState.loadedEnd = payload.end
  cityCompState.granularity = gran
  cityCompState.labelList = labelList
  cityCompState.lastPayload = payload

  cityCompState.suppressZoom = true
  c.setOption({
    backgroundColor: BG,
    tooltip: {
      ...TT,
      trigger: 'axis',
      axisPointer: { type: 'cross', lineStyle: { color: 'rgba(6,182,212,0.35)' } },
      formatter: cityCompTooltipFormatter,
    },
    legend: { show: false },
    grid: { left: '3%', right: '3%', bottom: '18%', top: '8%', containLabel: true },
    dataZoom: dataZoomFor('city').map(z => ({ ...z, start: 0, end: 100 })),
    xAxis: xAxis(labelList),
    yAxis: {
      ...yAxis('均温(°C)'),
      min: yBounds.min,
      max: yBounds.max,
      interval: yBounds.interval,
      splitLine: { lineStyle: { color: GC, type: 'dashed' } },
    },
    series: cityList.map((ct, i) => {
      const on = cityCompState.legendSelected[ct] !== false
      const color = COLORS[i % COLORS.length]
      return {
        name: ct,
        type: 'line',
        smooth: gran === 'hour' ? 0 : gran === 'day' ? 0.2 : 0.35,
        showSymbol: labelList.length <= 24,
        symbolSize: 6,
        data: labelList.map(lb => {
          const row = d.find(r => r.city === ct && r.label === lb)
          return row ? row.avg_temp : null
        }),
        lineStyle: { color, width: on ? 2.5 : 1.5, opacity: on ? 1 : 0 },
        itemStyle: { color, opacity: on ? 1 : 0 },
        emphasis: { focus: 'series', lineStyle: { width: 3.5 }, disabled: !on },
      }
    }),
  }, true)

  c.off('datazoom')
  c.on('datazoom', () => {
    if (cityCompState.suppressZoom || cityCompState.fetching) return
    clearTimeout(cityCompState.zoomTimer)
    cityCompState.zoomTimer = setTimeout(() => handleCityCompZoom(c), 300)
  })

  setTimeout(() => { cityCompState.suppressZoom = false }, 80)
}

const handleCityCompZoom = async (chart) => {
  if (!cityCompState.loadedStart || !cityCompState.loadedEnd || !cityCompState.granularity) return
  const { start, end } = getDataZoomRange(chart)
  const zoomSpan = end - start

  if (zoomSpan >= 98) {
    const loadedSpan = spanDaysInclusive(cityCompState.loadedStart, cityCompState.loadedEnd)
    const anchorSpan = spanDaysInclusive(rangeStart.value, rangeEnd.value)
    const spanForGran = loadedSpan < anchorSpan ? anchorSpan : loadedSpan
    const targetGran = pickGranularity(spanForGran)
    if (loadedSpan < anchorSpan && rangeStart.value && rangeEnd.value) {
      const { start, end } = clampDateRange(rangeStart.value, rangeEnd.value)
      await fetchCityCompWindow(start, end, true, targetGran)
      return
    }
    if (GRAN_RANK[targetGran] < GRAN_RANK[cityCompState.granularity]) {
      const { start, end } = clampDateRange(cityCompState.loadedStart, cityCompState.loadedEnd)
      await fetchCityCompWindow(start, end, true, targetGran)
    }
    return
  }

  const { viewStart, viewEnd, span, visiblePoints } = visibleCityWindowFromZoom(start, end)
  const { start: reqStart, end: reqEnd } = clampDateRange(viewStart, viewEnd)
  const reqSpan = spanDaysInclusive(reqStart, reqEnd)
  const targetGran = resolveCityCompTargetGran(reqSpan, visiblePoints)
  if (targetGran === cityCompState.granularity) return
  await fetchCityCompWindow(reqStart, reqEnd, true, targetGran)
}

const fetchCityCompWindow = async (start, end, keepLegend = false, forceGran = '') => {
  if (!start || !end) return
  if (cityCompState.fetching) return
  cityCompState.fetching = true
  try {
    const params = { city: city.value, start, end }
    if (forceGran) params.gran = forceGran
    const res = await axios.get('/api/data/weather/city-compare', { params })
    if (res.data.status !== 'success') return
    if (!keepLegend) {
      cityCompState.legendSelected = {}
      cityCompLegend.value = { cities: [], selected: {}, colors: {} }
    }
    const c = getOrInitChart(chartCity)
    if (!c) return
    if (!res.data.data?.length) {
      c.clear()
      return
    }
    renderCityCompChart(c, res.data)
  } catch (e) {
    getOrInitChart(chartCity)?.clear()
  } finally {
    cityCompState.fetching = false
  }
}

onMounted(async () => {
  try {
    const res = await axios.get('/api/data/cities')
    if (res.data.status === 'success') cities.value = res.data.data
    const sparse = await axios.get('/api/data/weather/sparse-cities')
    if (sparse.data.status === 'success') {
      sparseCities.value = Object.fromEntries(
        sparse.data.data.map(r => [r.city, r.weather_days])
      )
    }
    const ov = await axios.get('/api/data/overview')
    if (ov.data.status === 'success' && ov.data.data.date_to) {
      rangeEnd.value = String(ov.data.data.date_to).slice(0, 10)
      rangeStart.value = addDays(rangeEnd.value, -(RANGE_INIT_DAYS - 1))
    }
  } catch(e){}
  loadAll()
})

onUnmounted(() => instances.forEach(c => c.dispose()))
</script>

<style scoped>
*{margin:0;padding:0;box-sizing:border-box}
.page{min-height:100vh;background:#020917;color:#e2e8f0;font-family:'Segoe UI',system-ui,sans-serif}
.nav{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;padding:1rem 1.5rem;background:rgba(15,23,42,0.95);border-bottom:1px solid rgba(6,182,212,0.2);position:sticky;top:0;z-index:10}
.back{justify-self:start;color:#06b6d4;text-decoration:none;font-weight:600;font-size:.9rem;transition:color .2s}
.back:hover{color:#a5f3fc}
.nav h2{justify-self:center;font-size:1.1rem;font-weight:700;margin:0}
.nav-right{justify-self:end;display:flex;align-items:center;gap:.75rem}
.sel{padding:.4rem .8rem;background:var(--form-bg, rgba(30,50,78,0.82));border:1px solid rgba(6,182,212,0.28);border-radius:.4rem;color:#e2e8f0;font-size:.85rem;cursor:pointer;outline:none;color-scheme:dark}
.sep{color:#64748b;font-size:.85rem}
.hint{font-size:.75rem;color:#f59e0b;margin-bottom:.5rem}
.sparse-banner{margin:0 1rem;padding:.65rem 1rem;background:rgba(245,158,11,0.12);border:1px solid rgba(245,158,11,0.35);border-radius:.5rem;color:#fbbf24;font-size:.85rem;line-height:1.5}
.charts-grid{display:grid;grid-template-columns:1fr 1fr;gap:1rem;padding:1rem}
.chart-card{background:rgba(15,23,42,0.8);border:1px solid rgba(6,182,212,0.12);border-radius:.75rem;padding:1rem;transition:border-color .3s}
.chart-card:hover{border-color:rgba(6,182,212,0.35)}
.span2{grid-column:span 2}
.card-title{font-size:.85rem;font-weight:600;color:#94a3b8;margin-bottom:.75rem;padding-bottom:.5rem;border-bottom:1px solid rgba(6,182,212,0.1)}
.card-title-row{display:flex;align-items:flex-start;justify-content:space-between;gap:1rem;margin-bottom:.75rem;padding-bottom:.5rem;border-bottom:1px solid rgba(6,182,212,0.1)}
.card-title-row .card-title{margin:0;padding:0;border:none}
.chart-box{height:240px;width:100%}
.h360{height:360px}
.h480{height:480px}
.h300{height:300px}
.city-legend{display:flex;flex-wrap:wrap;align-items:center;gap:.45rem .9rem;width:100%;margin-bottom:.65rem;padding:0 .15rem}
.city-legend-item{display:inline-flex;align-items:center;gap:.4rem;padding:.15rem 0;border:none;background:transparent;color:#cbd5e1;font-size:.82rem;line-height:1.2;cursor:pointer;white-space:nowrap;transition:opacity .2s,color .2s}
.city-legend-item.off{opacity:.38;color:#64748b}
.city-legend-item:hover{color:#e2e8f0}
.city-legend-dot{width:12px;height:12px;border-radius:50%;flex-shrink:0}
@media(max-width:768px){.charts-grid{grid-template-columns:1fr}.span2{grid-column:span 1}}
</style>
