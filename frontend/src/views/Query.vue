<template>
  <div class="page">
    <nav class="nav">
      <router-link to="/dashboard" class="back">← 返回大屏</router-link>
      <h2>🔍 历史数据查询</h2>
      <div></div>
    </nav>

    <div class="query-bar-wrap">
      <div class="query-bar">
        <div class="qb-left">
          <div class="qb-item qb-city">
          <label>城市</label>
            <select v-model="form.city" class="sel sel-city">
            <option v-for="c in cities" :key="c" :value="c">{{ c }}</option>
          </select>
        </div>
          <div class="qb-item qb-type">
          <label>类型</label>
          <div class="type-btns">
              <button :class="{ active: form.type === 'weather' }" @click="form.type = 'weather'">🌤 天气</button>
              <button :class="{ active: form.type === 'air' }" @click="form.type = 'air'">💨 空气</button>
            </div>
          </div>
        </div>
        <div class="qb-right">
          <div class="qb-item">
          <label>开始</label>
          <input type="date" v-model="form.start" class="inp" />
        </div>
          <div class="qb-item">
          <label>结束</label>
          <input type="date" v-model="form.end" class="inp" />
        </div>
          <div class="qb-item qb-action">
        <button @click="doQuery" :disabled="loading" class="search-btn">
          {{ loading ? '查询中...' : '🔍 开始查询' }}
        </button>
          </div>
        </div>
      </div>
    </div>

    <div v-if="sparseWarning" class="sparse-banner">
      <p>
        ⚠️ <strong>{{ form.city }}</strong> 为少样本城市（库内仅 {{ sparseWeatherDays }} 天气象日级记录，阈值 {{ sparseThreshold }} 天）。
        该城市因气象日级有效样本量不足，不参与排名与行业指数等统计。
      </p>
      <div v-if="sparseCityList.length" class="sparse-list">
        <span class="sparse-list-lbl">全部少样本城市：</span>
        <span v-for="c in sparseCityList" :key="c.city" class="sparse-chip" :class="{ current: c.city === form.city }">
          {{ c.city }}（{{ c.weather_days }}天）
        </span>
        </div>
      </div>

      <div class="result-area">
        <div v-if="!result.length && !loading" class="empty-state">
          <div class="es-icon">🔍</div>
          <p>选择城市和时间范围，开始查询</p>
        </div>

      <template v-if="result.length">
          <div class="table-wrap">
            <div class="table-hd">
              <span>📋 数据明细（共 {{ result.length }} 条）</span>
              <button @click="exportCSV" class="export-btn">⬇ 导出CSV</button>
            </div>
            <div class="table-scroll">
              <table>
              <thead>
                <tr>
                  <th v-for="col in tableCols" :key="col.key">{{ col.label }}</th>
                </tr>
              </thead>
                <tbody>
                  <tr v-for="row in pagedResult" :key="row.date" class="data-row">
                    <td v-for="col in tableCols" :key="col.key">
                    <span :class="getTagClass(col.key, row[col.key])">{{ formatCell(col.key, row[col.key]) }}</span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div class="pg">
            <button :disabled="page === 1" @click="page = 1">«</button>
            <button :disabled="page === 1" @click="page--">‹</button>
              <span>{{ page }} / {{ totalPages }}</span>
            <button :disabled="page === totalPages" @click="page++">›</button>
            <button :disabled="page === totalPages" @click="page = totalPages">»</button>
            <span class="pg-sep">跳转</span>
            <input
              v-model.number="jumpPage"
              type="number"
              class="pg-jump"
              min="1"
              :max="totalPages"
              @keyup.enter="goJumpPage"
            />
            <button class="pg-go" @click="goJumpPage">确定</button>
          </div>
        </div>

        <div class="charts-col">
          <div class="chart-card">
            <div class="card-title-row">
              <div class="card-title">{{ form.type === 'weather' ? '📈 气温序列分析' : '📊 AQI 及部分污染物趋势' }}</div>
              <span v-if="granLabelMain" class="gran-badge">{{ granLabelMain }}</span>
            </div>
            <div v-if="chartHintMain" class="hint">{{ chartHintMain }}</div>
            <div ref="chartMain" class="chart-box h360"></div>
          </div>
          <div class="chart-card">
            <div class="card-title-row">
              <div class="card-title">{{ form.type === 'weather' ? '💧 湿度 & 降水' : '🏭 污染物' }}</div>
              <span v-if="granLabelSub" class="gran-badge">{{ granLabelSub }}</span>
            </div>
            <div v-if="chartHintSub" class="hint">{{ chartHintSub }}</div>
            <div ref="chartSub" class="chart-box h360"></div>
          </div>
        </div>
      </template>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onUnmounted, nextTick } from 'vue'
import { useRoute } from 'vue-router'
import axios from 'axios'
import * as echarts from 'echarts'

const route = useRoute()

const cities = ref([])
const form = ref({ city: '上海', type: 'weather', start: '2024-01-01', end: '2024-12-31' })
const result = ref([])
const loading = ref(false)
const page = ref(1)
const jumpPage = ref(1)
const PAGE_SIZE = 20
const chartMain = ref(null)
const chartSub = ref(null)
const chartHintMain = ref('')
const chartHintSub = ref('')
const granLabelMain = ref('')
const granLabelSub = ref('')
const sparseCities = ref({})
const sparseCityList = ref([])
const sparseThreshold = ref(100)

const GRAN_RANK = { month: 0, day: 1, hour: 2 }
let instances = []
let tempCtrl = null
let humidPrecipCtrl = null
let airAqiCtrl = null
let airPollCtrl = null

const BG = '#0f172a'
const TC = '#94a3b8'
const GC = 'rgba(148,163,184,0.08)'
const TT = { backgroundColor: 'rgba(15,23,42,0.95)', borderColor: 'rgba(6,182,212,0.3)', textStyle: { color: '#e2e8f0' } }
const GRID_ZOOM = { left: '3%', right: '4%', bottom: '22%', top: '16%', containLabel: true }

const POLLUTANTS = [
  { key: 'aqi', name: 'AQI', unit: '', color: '#06b6d4', axis: 0, type: 'line' },
  { key: 'pm25', name: 'PM2.5', unit: 'μg/m³', color: '#ef4444', axis: 0, type: 'line' },
  { key: 'pm10', name: 'PM10', unit: 'μg/m³', color: '#f59e0b', axis: 0, type: 'line' },
  { key: 'no2', name: 'NO₂', unit: 'μg/m³', color: '#8b5cf6', axis: 1, type: 'bar' },
  { key: 'so2', name: 'SO₂', unit: 'μg/m³', color: '#ec4899', axis: 1, type: 'bar' },
  { key: 'o3', name: 'O₃', unit: 'μg/m³', color: '#10b981', axis: 1, type: 'bar' },
  { key: 'co', name: 'CO', unit: 'mg/m³', color: '#f97316', axis: 2, type: 'line' },
]

const POLL_CHART_KEYS = POLLUTANTS.filter(p => p.key !== 'aqi')
const AQI_LINE_KEYS = POLLUTANTS.filter(p => p.type === 'line' && ['aqi', 'pm25', 'pm10'].includes(p.key))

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

const getAnchorStart = () => form.value.start
const getAnchorEnd = () => form.value.end
const getQueryCity = () => form.value.city

const clampDateRange = (start, end) => {
  let s = start
  let e = end
  const anchorStart = getAnchorStart()
  const anchorEnd = getAnchorEnd()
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

const xAxis = (data) => ({ type: 'category', data, axisLabel: { color: TC, rotate: 30, fontSize: 11 }, axisLine: { lineStyle: { color: GC } }, splitLine: { show: false } })
const yAxis = (name, extra = {}) => ({ type: 'value', name, nameTextStyle: { color: TC }, splitLine: { lineStyle: { color: GC } }, axisLabel: { color: TC }, ...extra })

const init = (el) => {
  if (!el) return null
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

function createSeriesController({ chartRef, hintRef, granLabelRef, apiPath, prefix, render, fetchPayload }) {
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
      const anchorSpan = spanDaysInclusive(getAnchorStart(), getAnchorEnd())
      const spanForGran = loadedSpan < anchorSpan ? anchorSpan : loadedSpan
      const targetGran = pickGranularity(spanForGran)
      if (loadedSpan < anchorSpan && getAnchorStart() && getAnchorEnd()) {
        const { start: s, end: e } = clampDateRange(getAnchorStart(), getAnchorEnd())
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
    const seen = new Set()
    state.labelList = []
    ;(payload.data || []).forEach((r) => {
      if (r.label && !seen.has(r.label)) {
        seen.add(r.label)
        state.labelList.push(r.label)
      }
    })
    if (granLabelRef) {
      granLabelRef.value = payload.granularity_label ? `${payload.granularity_label}粒度` : ''
    }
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
      const params = { city: getQueryCity(), start, end }
      if (forceGran) params.gran = forceGran
      const res = fetchPayload
        ? await fetchPayload(params)
        : await axios.get(apiPath, { params }).then(r => r.data)
      const c = getChart()
      if (!c) return
      if (res.status !== 'success') {
        if (hintRef) hintRef.value = res.message || '加载失败'
        if (granLabelRef) granLabelRef.value = ''
        c.clear()
        return
      }
      if (hintRef) hintRef.value = ''
      if (!res.data?.length) {
        if (hintRef) hintRef.value = '该时间范围内暂无数据'
        if (granLabelRef) granLabelRef.value = ''
        c.clear()
        return
      }
      renderPayload(c, res)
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

const buildWeatherControllers = () => {
  tempCtrl = createSeriesController({
    chartRef: chartMain,
    hintRef: chartHintMain,
    granLabelRef: granLabelMain,
    apiPath: '/api/data/weather/temp-series',
    prefix: 'qTemp',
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

  humidPrecipCtrl = createSeriesController({
    chartRef: chartSub,
    hintRef: chartHintSub,
    granLabelRef: granLabelSub,
    prefix: 'qHumid',
    fetchPayload: async (params) => {
      const [humRes, preRes] = await Promise.all([
        axios.get('/api/data/weather/humidity-series', { params }),
        axios.get('/api/data/weather/precip-series', { params }),
      ])
      if (humRes.data.status !== 'success') return humRes.data
      return {
        ...humRes.data,
        precipData: preRes.data.status === 'success' ? preRes.data.data : [],
      }
    },
    render: (c, payload, dataZoom) => {
      const { data, granularity: gran, precipData = [] } = payload
      const labels = data.map(r => r.label)
      const smooth = smoothForGran(gran)
      const preMap = Object.fromEntries(precipData.map(r => [r.label, r.value]))
      c.setOption({
        backgroundColor: BG,
        tooltip: {
          ...TT,
          trigger: 'axis',
          formatter: (params) => {
            if (!params?.length) return ''
            const header = params[0].axisValueLabel ?? params[0].axisValue
            const body = params
              .filter(p => p.value != null && p.value !== '')
              .map((p) => {
                const unit = p.seriesName === '降水' ? ' mm' : p.seriesName === '相对湿度' ? '%' : ''
                return `${p.marker}${p.seriesName}: ${p.value}${unit}`
              })
              .join('<br/>')
            return `${header}<br/>${body}`
          },
        },
        legend: { textStyle: { color: TC }, top: 4 },
        grid: GRID_ZOOM,
        dataZoom: dataZoom.map(z => ({ ...z, start: 0, end: 100 })),
        xAxis: xAxis(labels),
        yAxis: [
          yAxis('湿度(%)', { min: 0, max: 100 }),
          { ...yAxis('降水(mm)'), splitLine: { show: false } },
        ],
        series: [
          {
            name: '相对湿度', type: 'line', smooth, showSymbol: false, yAxisIndex: 0,
            data: data.map(r => r.value),
            lineStyle: { color: '#10b981', width: 2 },
            itemStyle: { color: '#10b981' },
            areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: 'rgba(16,185,129,0.4)' }, { offset: 1, color: 'rgba(16,185,129,0.02)' }]) },
          },
          {
            name: '降水', type: 'bar', yAxisIndex: 1, barMaxWidth: 10,
            data: labels.map(l => preMap[l] ?? 0),
            itemStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: '#06b6d4' }, { offset: 1, color: 'rgba(6,182,212,0.15)' }]), opacity: 0.75 },
          },
        ],
      }, true)
    },
  })
}

const buildAirControllers = () => {
  airAqiCtrl = createSeriesController({
    chartRef: chartMain,
    hintRef: chartHintMain,
    granLabelRef: granLabelMain,
    apiPath: '/api/data/air/trend-series',
    prefix: 'qAqi',
    render: (c, payload, dataZoom) => {
      const { data, granularity: gran } = payload
      const labels = data.map(r => r.label)
      const smooth = smoothForGran(gran)
      const unitMap = Object.fromEntries(POLLUTANTS.map(p => [p.name, p.unit]))
      c.setOption({
        backgroundColor: BG,
        tooltip: {
          ...TT,
          trigger: 'axis',
          formatter: (params) => {
            if (!params?.length) return ''
            const header = params[0].axisValueLabel ?? params[0].axisValue
            const body = params
              .filter(p => p.value != null && p.value !== '')
              .map((p) => {
                const unit = unitMap[p.seriesName]
                const suffix = unit ? ` ${unit}` : ''
                return `${p.marker}${p.seriesName}: ${p.value}${suffix}`
              })
              .join('<br/>')
            return `${header}<br/>${body}`
          },
        },
        legend: { textStyle: { color: TC }, top: 4, type: 'scroll' },
        grid: GRID_ZOOM,
        dataZoom: dataZoom.map(z => ({ ...z, start: 0, end: 100 })),
        xAxis: xAxis(labels),
        yAxis: yAxis('AQI / 颗粒物'),
        series: AQI_LINE_KEYS.map((p) => ({
          name: p.name,
          type: 'line',
          smooth,
          showSymbol: p.key === 'aqi' && labels.length <= 48,
          data: data.map(r => r[p.key]),
          lineStyle: { color: p.color, width: p.key === 'aqi' ? 3 : 2 },
          itemStyle: { color: p.color },
          areaStyle: p.key === 'aqi' ? { color: 'rgba(6,182,212,0.1)' } : undefined,
        })),
      }, true)
    },
  })

  airPollCtrl = createSeriesController({
    chartRef: chartSub,
    hintRef: chartHintSub,
    granLabelRef: granLabelSub,
    apiPath: '/api/data/air/trend-series',
    prefix: 'qPoll',
    render: (c, payload, dataZoom) => {
      const { data, granularity: gran } = payload
      const labels = data.map(r => r.label)
      const smooth = smoothForGran(gran)
      const unitMap = Object.fromEntries(POLLUTANTS.map(p => [p.name, p.unit]))
      c.setOption({
        backgroundColor: BG,
        tooltip: {
          ...TT,
          trigger: 'axis',
          axisPointer: { type: 'cross' },
          formatter: (params) => {
            if (!params?.length) return ''
            const header = params[0].axisValueLabel ?? params[0].axisValue
            const body = params
              .filter(p => p.value != null && p.value !== '')
              .map((p) => {
                const unit = unitMap[p.seriesName]
                const suffix = unit ? ` ${unit}` : ''
                return `${p.marker}${p.seriesName}: ${p.value}${suffix}`
              })
              .join('<br/>')
            return `${header}<br/>${body}`
          },
        },
        legend: { textStyle: { color: TC }, top: 4, type: 'scroll' },
        grid: { ...GRID_ZOOM, right: '6%' },
        dataZoom: dataZoom.map(z => ({ ...z, start: 0, end: 100 })),
        xAxis: xAxis(labels),
        yAxis: [
          yAxis('AQI / 颗粒物'),
          { ...yAxis('μg/m³'), splitLine: { show: false }, nameGap: 10 },
          { ...yAxis('CO'), offset: 52, splitLine: { show: false }, nameGap: 10 },
        ],
        series: POLL_CHART_KEYS.map((p) => ({
          name: p.name,
          type: p.type,
          yAxisIndex: p.axis,
          smooth: p.type === 'line' ? smooth : undefined,
          showSymbol: p.type === 'line' && labels.length <= 48,
          data: data.map(r => r[p.key]),
          barMaxWidth: p.type === 'bar' ? 10 : undefined,
          stack: p.type === 'bar' ? 'poll' : undefined,
          lineStyle: p.type === 'line' ? { color: p.color, width: 2 } : undefined,
          itemStyle: { color: p.color, opacity: p.type === 'bar' ? 0.65 : 1 },
        })),
      }, true)
    },
  })
}

const sparseWeatherDays = computed(() => sparseCities.value[form.value.city] ?? 0)
const sparseWarning = computed(() => form.value.type === 'weather' && form.value.city in sparseCities.value)

const totalPages = computed(() => Math.max(1, Math.ceil(result.value.length / PAGE_SIZE)))
const pagedResult = computed(() => result.value.slice((page.value - 1) * PAGE_SIZE, page.value * PAGE_SIZE))

const weatherCols = [
  { key: 'date', label: '日期' },
  { key: 'day_weather', label: '白天天气' },
  { key: 'night_weather', label: '夜间天气' },
  { key: 'max_temp', label: '最高温(°C)' },
  { key: 'min_temp', label: '最低温(°C)' },
  { key: 'avg_temp', label: '均温(°C)' },
  { key: 'humidity', label: '湿度(%)' },
  { key: 'precipitation', label: '降水(mm)' },
  { key: 'wind_direction', label: '风向' },
  { key: 'wind_level', label: '风力(级)' },
]
const airCols = [
  { key: 'date', label: '日期' },
  { key: 'aqi', label: 'AQI' },
  { key: 'air_quality', label: '等级' },
  { key: 'pm25', label: 'PM2.5(μg/m³)' },
  { key: 'pm10', label: 'PM10(μg/m³)' },
  { key: 'no2', label: 'NO₂(μg/m³)' },
  { key: 'so2', label: 'SO₂(μg/m³)' },
  { key: 'o3', label: 'O₃(μg/m³)' },
  { key: 'co', label: 'CO(mg/m³)' },
]
const tableCols = computed(() => (form.value.type === 'weather' ? weatherCols : airCols))

watch(page, (p) => { jumpPage.value = p })

const goJumpPage = () => {
  const p = Math.min(totalPages.value, Math.max(1, Math.floor(Number(jumpPage.value)) || 1))
  page.value = p
  jumpPage.value = p
}

const formatCell = (key, val) => {
  if (val == null || val === '') return '-'
  if (key === 'date') return formatExportDate(val)
  if (['pm25', 'pm10', 'no2', 'so2', 'o3'].includes(key)) return Number(val).toFixed(1)
  if (key === 'co') return Number(val).toFixed(2)
  if (['max_temp', 'min_temp', 'avg_temp', 'precipitation'].includes(key)) {
    const n = Number(val)
    return Number.isFinite(n) ? n.toFixed(1) : val
  }
  if (key === 'wind_level') {
    const s = String(val)
    return s.includes('级') ? s : `${s}级`
  }
  if (key === 'wind_direction') {
    const s = String(val)
    return s.endsWith('风') ? s : `${s}风`
  }
  return val
}

/** 导出用：统一为零填充的 YYYY-MM-DD，避免 Excel 对部分日期识别为文本 */
const formatExportDate = (val) => {
  if (val == null || val === '') return ''
  const s = String(val).trim()
  const m = s.match(/^(\d{4})[-/](\d{1,2})[-/](\d{1,2})/)
  if (m) return `${m[1]}-${m[2].padStart(2, '0')}-${m[3].padStart(2, '0')}`
  return s.slice(0, 10)
}

const formatExportCell = (key, val) => {
  if (key === 'date') return formatExportDate(val)
  const display = formatCell(key, val)
  return display === '-' ? '' : display
}

const csvCell = (key, val) => {
  const text = String(formatExportCell(key, val)).replace(/"/g, '""')
  // 日期前加制表符并加引号，强制 Excel 按文本显示，避免部分行被识别为日期导致 ####
  if (key === 'date') return text ? `"\t${text}"` : '""'
  return `"${text}"`
}

const getTagClass = (key, val) => {
  if (val == null || val === '') return ''
  if (key === 'air_quality') {
    const m = { 优: 'tg', 良: 'tm', 轻度污染: 'tl', 中度污染: 'th', 重度污染: 'ts', 严重污染: 'ts' }
    return m[val] || ''
  }
  if (key === 'day_weather' || key === 'night_weather') {
    const w = String(val)
    if (w.includes('暴') || w.includes('大雨') || w.includes('大雪')) return 'th'
    if (w.includes('雨') || w.includes('雪')) return 'tl'
    if (w.includes('晴')) return 'tg'
    return 'tm'
  }
  return ''
}

const clearCharts = () => {
  instances.forEach(c => c.dispose())
  instances = []
  tempCtrl = null
  humidPrecipCtrl = null
  airAqiCtrl = null
  airPollCtrl = null
  chartHintMain.value = ''
  chartHintSub.value = ''
  granLabelMain.value = ''
  granLabelSub.value = ''
}

const loadCharts = async () => {
  clearCharts()
  await nextTick()
  if (!result.value.length) return

  const { start, end } = form.value
  if (form.value.type === 'weather') {
    buildWeatherControllers()
    await tempCtrl.fetchWindow(start, end)
    await humidPrecipCtrl.fetchWindow(start, end)
  } else {
    buildAirControllers()
    await airAqiCtrl.fetchWindow(start, end)
    await airPollCtrl.fetchWindow(start, end)
  }
  setTimeout(() => instances.forEach(c => c.resize()), 100)
}

const doQuery = async () => {
  loading.value = true
  page.value = 1
  jumpPage.value = 1
  clearCharts()
  try {
    const ep = form.value.type === 'weather' ? '/api/data/query/weather' : '/api/data/query/air'
    const res = await axios.get(ep, { params: { city: form.value.city, start: form.value.start, end: form.value.end } })
    if (res.data.status === 'success') {
      result.value = res.data.data
      await loadCharts()
    } else {
      result.value = []
      alert('查询失败: ' + res.data.message)
    }
  } catch (e) {
    console.error(e)
    alert('请求错误: ' + e.message)
  }
  loading.value = false
}

const exportCSV = () => {
  if (!result.value.length) return
  const cols = tableCols.value
  const csv = [
    cols.map(c => `"${c.label}"`).join(','),
    ...result.value.map(r => cols.map(c => csvCell(c.key, r[c.key])).join(',')),
  ].join('\n')
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([`\uFEFF${csv}`], { type: 'text/csv;charset=utf-8;' }))
  a.download = `${form.value.city}_${form.value.type}_${form.value.start}_${form.value.end}.csv`
  a.click()
}

const loadSparseCities = async () => {
  try {
    const res = await axios.get('/api/data/weather/sparse-cities')
    if (res.data.status === 'success') {
      sparseThreshold.value = res.data.threshold ?? 100
      sparseCityList.value = res.data.data || []
      sparseCities.value = Object.fromEntries(
        sparseCityList.value.map(r => [r.city, r.weather_days]),
      )
    }
  } catch (e) { /* ignore */ }
}

const onResize = () => instances.forEach(c => c.resize())

onMounted(async () => {
  window.addEventListener('resize', onResize)
  await loadSparseCities()
  try {
    const res = await axios.get('/api/data/cities')
    if (res.data.status === 'success') cities.value = res.data.data
  } catch (e) { /* ignore */ }

  if (route.query.city) form.value.city = route.query.city
  if (route.query.type) form.value.type = route.query.type
  if (route.query.start) form.value.start = route.query.start
  if (route.query.end) form.value.end = route.query.end
  if (route.query.city) doQuery()
})

onUnmounted(() => {
  window.removeEventListener('resize', onResize)
  clearCharts()
})
</script>

<style scoped>
* { margin: 0; padding: 0; box-sizing: border-box; }
.page { min-height: 100vh; background: #020917; color: #e2e8f0; font-family: 'Segoe UI', system-ui, sans-serif; }
.nav {
  display: grid; grid-template-columns: 1fr auto 1fr; align-items: center;
  padding: 1rem 1.5rem; background: rgba(15, 23, 42, 0.95);
  border-bottom: 1px solid rgba(6, 182, 212, 0.2); position: sticky; top: 0; z-index: 20;
}
.back { justify-self: start; color: #06b6d4; text-decoration: none; font-weight: 600; font-size: .9rem; }
.back:hover { color: #a5f3fc; }
.nav h2 { justify-self: center; font-size: 1.1rem; font-weight: 700; margin: 0; }

.query-bar-wrap {
  background: rgba(15, 23, 42, 0.75);
  border-bottom: 1px solid rgba(6, 182, 212, 0.12);
  padding: .85rem 1.5rem;
}
.query-bar {
  display: flex; justify-content: space-between; align-items: flex-end;
  gap: 1rem; width: 100%;
}
.qb-left, .qb-right {
  display: flex; align-items: flex-end; gap: 1rem; flex-wrap: wrap;
}
.qb-right { margin-left: auto; }
.qb-item { display: flex; flex-direction: column; gap: .3rem; flex-shrink: 0; }
.qb-item label { font-size: .72rem; color: #64748b; }
.qb-action { display: flex; align-items: flex-end; }
.sel, .inp {
  padding: .42rem .7rem; background: var(--form-bg, rgba(30, 50, 78, 0.82));
  border: 1px solid rgba(6, 182, 212, 0.28); border-radius: .4rem;
  color: #e2e8f0; font-size: .82rem; outline: none; cursor: pointer;
  color-scheme: dark;
}
.sel-city { width: 6.5rem; min-width: 6.5rem; }
.inp { width: 9.5rem; }
.sel:focus, .inp:focus { border-color: rgba(6, 182, 212, 0.6); }
.type-btns { display: flex; gap: .4rem; }
.type-btns button {
  flex: 1; padding: .42rem .5rem; background: rgba(6, 182, 212, 0.06);
  border: 1px solid rgba(6, 182, 212, 0.15); border-radius: .4rem;
  color: #94a3b8; font-size: .78rem; cursor: pointer; transition: all .2s; white-space: nowrap;
}
.type-btns button.active {
  background: rgba(6, 182, 212, 0.2); border-color: rgba(6, 182, 212, 0.5);
  color: #06b6d4; font-weight: 700;
}
.search-btn {
  padding: .48rem 1.25rem; background: linear-gradient(135deg, #0284c7, #7c3aed);
  border: none; border-radius: .5rem; color: #fff; font-weight: 700;
  font-size: .88rem; cursor: pointer; transition: all .2s; white-space: nowrap;
}
.search-btn:hover:not(:disabled) { opacity: .85; transform: translateY(-1px); }
.search-btn:disabled { opacity: .5; cursor: not-allowed; }

.sparse-banner {
  margin: .75rem 1.5rem 0; padding: .65rem 1rem;
  background: rgba(245, 158, 11, 0.12); border: 1px solid rgba(245, 158, 11, 0.35);
  border-radius: .5rem; color: #fbbf24; font-size: .85rem; line-height: 1.55;
}
.sparse-banner p { margin: 0; }
.sparse-list { display: flex; flex-wrap: wrap; align-items: center; gap: .35rem .5rem; margin-top: .55rem; }
.sparse-list-lbl { font-size: .75rem; color: #d97706; }
.sparse-chip {
  font-size: .72rem; padding: .15rem .45rem; border-radius: .3rem;
  background: rgba(245, 158, 11, 0.15); color: #fde68a; border: 1px solid rgba(245, 158, 11, 0.25);
}
.sparse-chip.current { background: rgba(245, 158, 11, 0.35); border-color: rgba(251, 191, 36, 0.6); font-weight: 700; }

.result-area {
  padding: 1rem 1.5rem 1.5rem; display: flex; flex-direction: column; gap: 1rem;
}
.empty-state {
  min-height: 50vh; display: flex; flex-direction: column;
  align-items: center; justify-content: center; color: #475569; gap: 1rem;
}
.es-icon { font-size: 3rem; }

.charts-col { display: flex; flex-direction: column; gap: 1rem; }
.chart-card {
  background: rgba(15, 23, 42, 0.8); border: 1px solid rgba(6, 182, 212, 0.12);
  border-radius: .75rem; padding: 1rem; transition: border-color .3s;
}
.chart-card:hover { border-color: rgba(6, 182, 212, 0.35); }
.card-title-row {
  display: flex; align-items: center; justify-content: space-between; gap: .75rem;
  margin-bottom: .75rem; padding-bottom: .5rem;
  border-bottom: 1px solid rgba(6, 182, 212, 0.1);
}
.card-title { font-size: .85rem; font-weight: 600; color: #94a3b8; }
.gran-badge {
  font-size: .68rem; padding: .15rem .45rem; border-radius: .25rem;
  background: rgba(6, 182, 212, 0.12); color: #67e8f9; border: 1px solid rgba(6, 182, 212, 0.25);
  white-space: nowrap;
}
.hint { font-size: .75rem; color: #f59e0b; margin-bottom: .5rem; }
.chart-box { width: 100%; }
.h360 { height: 360px; }

.table-wrap {
  background: rgba(15, 23, 42, 0.8); border: 1px solid rgba(6, 182, 212, 0.12);
  border-radius: .75rem; overflow: hidden;
}
.table-hd {
  display: flex; justify-content: space-between; align-items: center;
  padding: .75rem 1rem; border-bottom: 1px solid rgba(6, 182, 212, 0.1);
  font-size: .82rem; font-weight: 600; color: #94a3b8;
}
.export-btn {
  padding: .3rem .7rem; background: rgba(16, 185, 129, 0.1);
  border: 1px solid rgba(16, 185, 129, 0.3); border-radius: .35rem;
  color: #10b981; font-size: .75rem; cursor: pointer; transition: all .2s;
}
.export-btn:hover { background: rgba(16, 185, 129, 0.2); }

.table-scroll {
  overflow: auto; max-height: 420px;
  -webkit-overflow-scrolling: touch;
}
table {
  width: 100%; border-collapse: separate; border-spacing: 0; font-size: .78rem;
}
thead th {
  position: sticky; top: 0; z-index: 3;
  padding: .55rem .75rem; text-align: left; color: #94a3b8; font-weight: 600;
  white-space: nowrap; background: #0f172a;
  border-bottom: 1px solid rgba(6, 182, 212, 0.2);
  box-shadow: 0 1px 0 rgba(6, 182, 212, 0.15);
}
.data-row td {
  padding: .45rem .75rem; border-bottom: 1px solid rgba(15, 23, 42, 0.8);
  transition: background .15s; white-space: nowrap; background: rgba(15, 23, 42, 0.5);
}
.data-row:hover td { background: rgba(6, 182, 212, 0.06); }

.tg { background: rgba(16, 185, 129, 0.15); color: #10b981; padding: .15rem .4rem; border-radius: .25rem; font-size: .72rem; }
.tm { background: rgba(6, 182, 212, 0.15); color: #06b6d4; padding: .15rem .4rem; border-radius: .25rem; font-size: .72rem; }
.tl { background: rgba(245, 158, 11, 0.15); color: #f59e0b; padding: .15rem .4rem; border-radius: .25rem; font-size: .72rem; }
.th { background: rgba(249, 115, 22, 0.15); color: #f97316; padding: .15rem .4rem; border-radius: .25rem; font-size: .72rem; }
.ts { background: rgba(239, 68, 68, 0.15); color: #ef4444; padding: .15rem .4rem; border-radius: .25rem; font-size: .72rem; }

.pg {
  display: flex; align-items: center; justify-content: center; flex-wrap: wrap;
  gap: .5rem .65rem; padding: .65rem 1rem; font-size: .82rem; color: #64748b;
  border-top: 1px solid rgba(6, 182, 212, 0.1);
}
.pg button {
  padding: .3rem .65rem; background: rgba(6, 182, 212, 0.08);
  border: 1px solid rgba(6, 182, 212, 0.2); border-radius: .35rem;
  color: #06b6d4; cursor: pointer; font-size: .85rem; transition: all .2s;
}
.pg button:disabled { opacity: .3; cursor: not-allowed; }
.pg button:not(:disabled):hover { background: rgba(6, 182, 212, 0.2); }
.pg-sep { color: #475569; font-size: .78rem; margin-left: .25rem; }
.pg-jump {
  width: 3.5rem; padding: .28rem .4rem; text-align: center;
  background: rgba(30, 50, 78, 0.82); border: 1px solid rgba(6, 182, 212, 0.28);
  border-radius: .35rem; color: #e2e8f0; font-size: .82rem; outline: none;
  color-scheme: dark;
}
.pg-jump:focus { border-color: rgba(6, 182, 212, 0.6); }
.pg-go { font-size: .78rem !important; }

@media (max-width: 768px) {
  .query-bar { flex-direction: column; align-items: stretch; }
  .qb-left, .qb-right { width: 100%; margin-left: 0; }
  .qb-right { justify-content: flex-end; }
  .sel-city, .inp { width: 100%; min-width: 0; }
  .search-btn { width: 100%; }
  .result-area { padding: .75rem 1rem; }
}
</style>
