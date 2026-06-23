<template>
  <div class="page">
    <nav class="nav">
      <router-link to="/dashboard" class="back">← 返回大屏</router-link>
      <h2>💨 空气质量分析</h2>
      <div class="nav-right">
        <select v-model="city" @change="loadAll" class="sel">
          <option v-for="c in cities" :key="c" :value="c">{{ c }}</option>
        </select>
        <input v-model="rangeStart" type="date" class="sel" @change="onPageRangeCommit" @blur="onPageRangeCommit">
        <span class="sep">~</span>
        <input v-model="rangeEnd" type="date" class="sel" @change="onPageRangeCommit" @blur="onPageRangeCommit">
      </div>
    </nav>
    <div class="charts-grid">
      <div class="chart-card span2">
        <div class="card-title">📊 AQI 及污染物趋势</div>
        <div ref="chartTrend" class="chart-box h360"></div>
      </div>
      <div class="chart-card">
        <div class="card-title">🥧 空气质量等级分布</div>
        <div ref="chartLevel" class="chart-box h360"></div>
      </div>
      <div class="chart-card">
        <div class="card-title">🔬 多城市污染物雷达对比</div>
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
        <div ref="chartRadar" class="chart-box h360"></div>
      </div>
      <div class="chart-card span2">
        <div class="card-title">🏭 各污染物均值对比</div>
        <div v-if="pollLegend.cities.length" class="city-legend">
          <button
            v-for="(ct, i) in pollLegend.cities"
            :key="ct"
            type="button"
            class="city-legend-item"
            :class="{ off: !pollLegend.selected[ct] }"
            @click="togglePollCity(ct)"
          >
            <span class="city-legend-dot" :style="{ background: pollLegend.colors[ct] || COLORS[i % COLORS.length] }"></span>
            {{ ct }}
          </button>
        </div>
        <div ref="chartPoll" class="chart-box h400"></div>
      </div>
      <div class="chart-card span2">
        <div class="card-title-row">
          <div class="card-title">🏙️ 城市 AQI 排名（均值，越低越好）</div>
          <div class="rank-date-picks">
            <select v-model="rankYear" class="sel sm" @change="onRankYearChange">
              <option v-for="y in rankYearOptions" :key="y" :value="String(y)">{{ y }}年</option>
            </select>
            <select v-model="rankMonth" class="sel sm" :disabled="!rankYear" @change="onRankMonthChange">
              <option value="">月份不限</option>
              <option v-for="m in rankMonthOptions" :key="m" :value="m">{{ parseInt(m, 10) }}月</option>
            </select>
            <select v-model="rankDay" class="sel sm" :disabled="!rankMonth" @change="loadRank">
              <option value="">日期不限</option>
              <option v-for="d in rankDayOptions" :key="d" :value="d">{{ parseInt(d, 10) }}日</option>
            </select>
          </div>
        </div>
        <div ref="chartRank" class="chart-box" :style="{ height: rankChartHeight }"></div>
        <div class="aqi-ref">
          <div class="aqi-ref-title">空气质量指数（AQI）分级参考标准（GB 3095-2012）</div>
          <div class="aqi-ref-scroll">
            <table class="aqi-ref-table">
              <thead>
                <tr>
                  <th class="aqi-ref-corner"></th>
                  <th v-for="row in AQI_REF_LEVELS" :key="row.level" :style="{ background: row.color }">{{ row.level }}</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <th scope="row">AQI 数值</th>
                  <td v-for="row in AQI_REF_LEVELS" :key="row.level + 'aqi'">{{ row.aqi }}</td>
                </tr>
                <tr>
                  <th scope="row">对健康的影响程度</th>
                  <td v-for="row in AQI_REF_LEVELS" :key="row.level + 'health'">{{ row.health }}</td>
                </tr>
                <tr>
                  <th scope="row">建议采取的措施</th>
                  <td v-for="row in AQI_REF_LEVELS" :key="row.level + 'action'">{{ row.action }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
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
const rangeStart = ref('')
const rangeEnd = ref('')
const chartTrend = ref(null)
const chartLevel = ref(null)
const chartPoll = ref(null)
const chartRank = ref(null)
const chartRadar = ref(null)
const rankChartHeight = ref('320px')
const rankYear = ref('')
const rankMonth = ref('')
const rankDay = ref('')
const airDataFrom = ref('')
const airDataTo = ref('')
const minDataYear = ref(2016)
const maxDataYear = ref(new Date().getFullYear())
const radarZoom = ref(1)
const pollCompareData = ref([])
const radarCompareData = ref([])
const pollLegend = ref({ cities: [], selected: {}, colors: {} })
const radarLegend = ref({ cities: [], selected: {}, colors: {} })

const DEFAULT_COMPARE_CITIES = ['北京', '上海', '广州', '深圳', '盐城']
const MIN_RANK_YEAR = 2016
const AQI_REF_LEVELS = [
  {
    level: '一级（优）',
    color: '#22c55e',
    aqi: '0 – 50',
    health: '空气质量令人满意，基本无空气污染；各类人群对空气质量的适应性和耐受性良好，几乎不会对健康产生不利影响。',
    action: '各类人群可正常活动，适宜开窗通风、户外活动、晨练等；无需采取特殊防护措施，可放心进行日常出行与运动。',
  },
  {
    level: '二级（良）',
    color: '#eab308',
    aqi: '51 – 100',
    health: '空气质量可接受，但某些污染物可能对极少数异常敏感人群有较弱影响；敏感人群可能出现轻微不适，一般人群基本无影响。',
    action: '空气质量较好，极少数过敏体质、呼吸道敏感人群应适当减少长时间、高强度的户外活动；其余人群可正常活动，无需过度防护。',
  },
  {
    level: '三级（轻度）',
    color: '#f97316',
    aqi: '101 – 150',
    health: '易感人群症状有轻度加剧，健康人群出现刺激症状；敏感人群可能出现咳嗽、咽痛等不适，一般人群长时间户外活动也可能感到不适。',
    action: '儿童、老年人、呼吸道疾病及心脏病患者应减少长时间、高强度的户外锻炼；一般人群适量减少户外活动，外出时可佩戴一般防护口罩。',
  },
  {
    level: '四级（中度）',
    color: '#ef4444',
    aqi: '151 – 200',
    health: '进一步加剧易感人群症状，可能对健康人群心脏、呼吸系统有影响；敏感人群症状明显加重，一般人群也可能出现咳嗽、胸闷等不适。',
    action: '儿童、老年人、慢性病患者应避免户外活动；一般人群减少户外活动，外出时做好防护（建议佩戴 N95 等防护口罩），减少开窗通风时间。',
  },
  {
    level: '五级（重度）',
    color: '#a855f7',
    aqi: '201 – 300',
    health: '心脏病和肺病患者症状显著加剧，运动耐受力降低，健康人群普遍出现症状；长时间暴露可能诱发或加重慢性疾病，对公众健康威胁较大。',
    action: '儿童、老年人、所有慢性病患者务必留在室内，避免体力消耗；一般人群应尽量避免外出，必须外出时须佩戴专业防护口罩，并缩短户外停留时间。',
  },
  {
    level: '六级（严重）',
    color: '#991b1b',
    aqi: '> 300',
    health: '健康人群运动耐受力大幅降低，有明显强烈症状，提前出现某些疾病；空气污染已达危险水平，对所有人群健康均构成严重威胁。',
    action: '所有人群应尽量留在室内，关闭门窗，减少室内外空气交换；避免任何户外活动；有心脑血管、呼吸道疾病的人群需加强防护，出现不适及时就医。',
  },
]
const AIR_LEVEL_ORDER = ['优', '良', '轻度污染', '中度污染', '重度污染', '严重污染']
const RADAR_KEYS = ['pm25', 'pm10', 'no2', 'so2', 'o3', 'co']
const POLL_STANDARDS = { pm25: 75, pm10: 150, no2: 80, so2: 60, o3: 160, co: 4 }

const RANGE_INIT_DAYS = 90
const GRAN_RANK = { month: 0, day: 1, hour: 2 }
let instances = []

const BG = '#0f172a'
const TC = '#94a3b8'
const GC = 'rgba(148,163,184,0.08)'
const COLORS = ['#06b6d4', '#10b981', '#f59e0b', '#8b5cf6', '#ef4444', '#ec4899', '#f97316', '#a3e635']
const TT = { backgroundColor: 'rgba(15,23,42,0.95)', borderColor: 'rgba(6,182,212,0.3)', textStyle: { color: '#e2e8f0' } }
const GRID = { left: '3%', right: '4%', bottom: '10%', top: '15%', containLabel: true }
const GRID_ZOOM = { left: '3%', right: '6%', bottom: '22%', top: '16%', containLabel: true }

const POLLUTANTS = [
  { key: 'aqi', name: 'AQI', unit: '', color: '#06b6d4', axis: 0, type: 'line' },
  { key: 'pm25', name: 'PM2.5', unit: 'μg/m³', color: '#ef4444', axis: 0, type: 'line' },
  { key: 'pm10', name: 'PM10', unit: 'μg/m³', color: '#f59e0b', axis: 0, type: 'line' },
  { key: 'no2', name: 'NO₂', unit: 'μg/m³', color: '#8b5cf6', axis: 1, type: 'bar' },
  { key: 'so2', name: 'SO₂', unit: 'μg/m³', color: '#ec4899', axis: 1, type: 'bar' },
  { key: 'o3', name: 'O₃', unit: 'μg/m³', color: '#10b981', axis: 1, type: 'bar' },
  { key: 'co', name: 'CO', unit: 'mg/m³', color: '#f97316', axis: 2, type: 'line' },
]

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

/** 仅当浏览器已提交完整合法日期时才做范围校正与加载（避免改年份时段被 clamp 拉回 2016） */
const isCompleteYmd = (s) => {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(String(s || ''))) return false
  const [y, m, d] = String(s).slice(0, 10).split('-').map(Number)
  if (y < 1000 || m < 1 || m > 12 || d < 1 || d > 31) return false
  const dt = new Date(y, m - 1, d)
  return dt.getFullYear() === y && dt.getMonth() + 1 === m && dt.getDate() === d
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
  if (airDataFrom.value && parseYmd(s) < parseYmd(airDataFrom.value)) s = airDataFrom.value
  if (airDataTo.value && parseYmd(e) > parseYmd(airDataTo.value)) e = airDataTo.value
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

const pad2 = (n) => String(n).padStart(2, '0')

const airDateParts = (ymd) => {
  if (!ymd) return null
  const [y, m, d] = String(ymd).slice(0, 10).split('-').map(Number)
  return { y, m, d }
}

const airMaxParts = computed(() => airDateParts(airDataTo.value) || { y: 9999, m: 12, d: 31 })
const airMinParts = computed(() => airDateParts(airDataFrom.value) || { y: MIN_RANK_YEAR, m: 1, d: 1 })

const clampYmdToAir = (ymd) => {
  if (!ymd) return ymd
  let s = ymd
  if (airDataFrom.value && parseYmd(s) < parseYmd(airDataFrom.value)) s = airDataFrom.value
  if (airDataTo.value && parseYmd(s) > parseYmd(airDataTo.value)) s = airDataTo.value
  return s
}

const rankYearOptions = computed(() => {
  const years = []
  const lo = minDataYear.value || MIN_RANK_YEAR
  for (let y = maxDataYear.value; y >= lo; y--) years.push(y)
  return years
})

const rankMonthOptions = computed(() => {
  if (!rankYear.value) return []
  const y = parseInt(rankYear.value, 10)
  const { y: minY, m: minM } = airMinParts.value
  const { y: maxY, m: maxM } = airMaxParts.value
  const startM = y === minY ? minM : 1
  const endM = y === maxY ? maxM : 12
  if (startM > endM) return []
  return Array.from({ length: endM - startM + 1 }, (_, i) => pad2(startM + i))
})

const rankDayOptions = computed(() => {
  if (!rankMonth.value || !rankYear.value) return []
  const y = parseInt(rankYear.value, 10)
  const m = parseInt(rankMonth.value, 10)
  const daysInMonth = new Date(y, m, 0).getDate()
  const { y: maxY, m: maxM, d: maxD } = airMaxParts.value
  const { y: minY, m: minM, d: minD } = airMinParts.value
  let startD = y === minY && m === minM ? minD : 1
  let endD = y === maxY && m === maxM ? maxD : daysInMonth
  if (startD > endD) return []
  return Array.from({ length: endD - startD + 1 }, (_, i) => pad2(startD + i))
})

const rankDateRange = () => {
  const y = rankYear.value
  if (!y) return { start: '', end: '' }
  const minP = airMinParts.value
  const maxP = airMaxParts.value
  const yi = parseInt(y, 10)
  if (!rankMonth.value) {
    const start = yi === minP.y ? `${y}-${pad2(minP.m)}-${pad2(minP.d)}` : `${y}-01-01`
    const end = yi === maxP.y ? `${y}-${pad2(maxP.m)}-${pad2(maxP.d)}` : `${y}-12-31`
    return { start: clampYmdToAir(start), end: clampYmdToAir(end) }
  }
  const m = rankMonth.value
  const mi = parseInt(m, 10)
  if (!rankDay.value) {
    const last = new Date(yi, mi, 0).getDate()
    let start = `${y}-${m}-01`
    let end = `${y}-${m}-${pad2(last)}`
    if (yi === minP.y && mi === minP.m) start = `${y}-${m}-${pad2(minP.d)}`
    if (yi === maxP.y && mi === maxP.m) end = `${y}-${m}-${pad2(maxP.d)}`
    return { start: clampYmdToAir(start), end: clampYmdToAir(end) }
  }
  const d = rankDay.value
  return { start: clampYmdToAir(`${y}-${m}-${d}`), end: clampYmdToAir(`${y}-${m}-${d}`) }
}

const validateRankMonth = () => {
  if (!rankMonth.value) return
  if (!rankMonthOptions.value.includes(rankMonth.value)) rankMonth.value = ''
}

const validateRankDay = () => {
  if (!rankDay.value) return
  if (!rankDayOptions.value.includes(rankDay.value)) rankDay.value = ''
}

const validateRankSelection = () => {
  validateRankMonth()
  validateRankDay()
}

const onRankYearChange = () => {
  validateRankSelection()
  loadRank()
}

const onRankMonthChange = () => {
  if (!rankMonth.value) rankDay.value = ''
  else validateRankDay()
  loadRank()
}

let lastCommittedRange = ''

const initFromAirMeta = (meta) => {
  airDataFrom.value = String(meta.date_from || '').slice(0, 10)
  airDataTo.value = String(meta.date_to || '').slice(0, 10)
  if (airDataFrom.value) {
    minDataYear.value = parseInt(airDataFrom.value.slice(0, 4), 10)
  }
  if (airDataTo.value) {
    maxDataYear.value = parseInt(airDataTo.value.slice(0, 4), 10)
    rangeEnd.value = airDataTo.value
    rangeStart.value = addDays(airDataTo.value, -(RANGE_INIT_DAYS - 1))
    if (parseYmd(rangeStart.value) < parseYmd(airDataFrom.value)) {
      rangeStart.value = airDataFrom.value
    }
    // 排名默认最新月份，避免整年聚合拖慢首屏
    rankYear.value = airDataTo.value.slice(0, 4)
    rankMonth.value = airDataTo.value.slice(5, 7)
    rankDay.value = ''
    lastCommittedRange = `${rangeStart.value}|${rangeEnd.value}`
  }
}

const onPageRangeCommit = () => {
  if (!isCompleteYmd(rangeStart.value) || !isCompleteYmd(rangeEnd.value)) return

  let start = rangeStart.value
  let end = rangeEnd.value
  if (airDataFrom.value && parseYmd(start) < parseYmd(airDataFrom.value)) start = airDataFrom.value
  if (airDataTo.value && parseYmd(end) > parseYmd(airDataTo.value)) end = airDataTo.value
  if (parseYmd(start) > parseYmd(end)) end = start

  rangeStart.value = start
  rangeEnd.value = end

  const key = `${start}|${end}`
  if (key === lastCommittedRange) return
  lastCommittedRange = key
  loadRangeSeries()
}

const colorForAirLevel = (level) => ({
  优: '#10b981',
  良: '#06b6d4',
  轻度污染: '#f59e0b',
  中度污染: '#f97316',
  重度污染: '#ef4444',
  严重污染: '#7f1d1d',
}[level] || '#94a3b8')

const initDefaultCitySelection = (cityList, prevSelected = {}) => {
  const selected = {}
  cityList.forEach((ct) => {
    if (prevSelected[ct] !== undefined) {
      selected[ct] = prevSelected[ct]
    } else {
      selected[ct] = DEFAULT_COMPARE_CITIES.includes(ct)
    }
  })
  if (!cityList.some(ct => selected[ct])) {
    DEFAULT_COMPARE_CITIES.filter(ct => cityList.includes(ct)).forEach(ct => { selected[ct] = true })
    if (!cityList.some(ct => selected[ct])) {
      cityList.slice(0, 5).forEach(ct => { selected[ct] = true })
    }
  }
  return selected
}

const syncCityLegend = (legendRef, cityList, selectedMap) => {
  legendRef.value = {
    cities: cityList,
    selected: { ...selectedMap },
    colors: Object.fromEntries(cityList.map((ct, i) => [ct, COLORS[i % COLORS.length]])),
  }
}

const normalizeForRadar = (row) => RADAR_KEYS.map((k) => {
  const v = row[`avg_${k}`]
  if (v == null || !POLL_STANDARDS[k]) return 0
  return Math.min(100, Math.round((Number(v) / POLL_STANDARDS[k]) * 1000) / 10)
})

const computeRadarAutoMax = (active) => {
  let mx = 0
  active.forEach((r) => {
    normalizeForRadar(r).forEach((v) => { if (v > mx) mx = v })
  })
  return Math.min(100, Math.max(12, Math.ceil(mx * 1.25) || 12))
}

const getRadarIndicatorMax = (active) => {
  const auto = computeRadarAutoMax(active)
  return Math.max(8, auto / radarZoom.value)
}

const resetRadarZoom = () => {
  radarZoom.value = 1
  renderRadarChart()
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

const xAx = (data) => ({ type: 'category', data, axisLabel: { color: TC, rotate: 30, fontSize: 11 }, axisLine: { lineStyle: { color: GC } }, splitLine: { show: false } })
const yAx = (name, extra = {}) => ({ type: 'value', name, nameTextStyle: { color: TC }, splitLine: { lineStyle: { color: GC } }, axisLabel: { color: TC }, ...extra })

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

const rangeQueryParams = () => ({
  city: city.value,
  start: rangeStart.value,
  end: rangeEnd.value,
})

const dateRangeParams = () => ({
  start: rangeStart.value,
  end: rangeEnd.value,
})

function createSeriesController({ chartRef, apiPath, prefix, render }) {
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
    if (!start || !end) return
    if (state.fetching) return
    state.fetching = true
    try {
      const params = { city: city.value, start, end }
      if (forceGran) params.gran = forceGran
      const res = await axios.get(apiPath, { params })
      const c = getChart()
      if (!c) return
      if (res.data.status !== 'success' || !res.data.data?.length) {
        c.clear()
        return
      }
      renderPayload(c, res.data)
    } catch (e) {
      getChart()?.clear()
    } finally {
      state.fetching = false
    }
  }

  return { fetchWindow, getChart }
}

const trendCtrl = createSeriesController({
  chartRef: chartTrend,
  apiPath: '/api/data/air/trend-series',
  prefix: 'air',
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
      xAxis: xAx(labels),
      yAxis: [
        yAx('AQI / 颗粒物'),
        { ...yAx('μg/m³'), splitLine: { show: false }, nameGap: 10 },
        { ...yAx('CO'), offset: 52, splitLine: { show: false }, nameGap: 10 },
      ],
      series: POLLUTANTS.map((p) => ({
        name: p.name,
        type: p.type,
        yAxisIndex: p.axis,
        smooth: p.type === 'line' ? smooth : undefined,
        showSymbol: p.type === 'line' && labels.length <= 48,
        data: data.map(r => r[p.key]),
        barMaxWidth: p.type === 'bar' ? 10 : undefined,
        lineStyle: p.type === 'line' ? { color: p.color, width: p.key === 'aqi' ? 3 : 2 } : undefined,
        itemStyle: { color: p.color, opacity: p.type === 'bar' ? 0.65 : 1 },
        areaStyle: p.key === 'aqi' ? { color: 'rgba(6,182,212,0.1)' } : undefined,
      })),
    }, true)
  },
})

const renderPollChart = () => {
  const all = pollCompareData.value
  if (!all.length) return
  const active = all.filter(r => pollLegend.value.selected[r.city])
  if (!active.length) return
  const barPoll = POLLUTANTS.filter(p => p.key !== 'aqi')
  const n = active.length
  const barGap = n <= 5 ? '18%' : n <= 10 ? '12%' : '8%'
  const c = getOrInitChart(chartPoll)
  if (!c) return
  c.setOption({
    backgroundColor: BG,
    tooltip: {
      ...TT,
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      formatter: (params) => {
        if (!params?.length) return ''
        const header = params[0].axisValue
        const body = params
          .filter(p => p.value != null)
          .map((p) => {
            const pol = POLLUTANTS.find(x => x.name === p.seriesName)
            const unit = pol?.unit ? ` ${pol.unit}` : ''
            return `${p.marker}${p.seriesName}: ${p.value}${unit}`
          })
          .join('<br/>')
        return `${header}<br/>${body}`
      },
    },
    legend: { textStyle: { color: TC }, top: 4, type: 'scroll' },
    grid: { left: '3%', right: '5%', bottom: n > 8 ? '20%' : '14%', top: '16%', containLabel: true },
    dataZoom: n > 8 ? dataZoomFor('poll').map(z => ({ ...z, start: 0, end: Math.min(100, (8 / n) * 100) })) : [],
    xAxis: { ...xAx(active.map(r => r.city)), axisLabel: { color: TC, rotate: n > 6 ? 35 : 20, fontSize: 10 } },
    yAxis: [
      yAx('μg/m³'),
      { ...yAx('CO'), splitLine: { show: false } },
    ],
    series: barPoll.map((p) => ({
      name: p.name,
      type: 'bar',
      yAxisIndex: p.key === 'co' ? 1 : 0,
      barGap,
      barCategoryGap: n <= 5 ? '28%' : '36%',
      data: active.map(r => r[`avg_${p.key}`]),
      barMaxWidth: n <= 5 ? 22 : n <= 10 ? 16 : 12,
      itemStyle: { color: p.color, opacity: p.key === 'co' ? 1 : 0.88 },
    })),
  }, true)
}

const renderRadarChart = () => {
  const all = radarCompareData.value
  if (!all.length) return
  const active = all.filter(r => radarLegend.value.selected[r.city])
  if (!active.length) return
  const radarPoll = POLLUTANTS.filter(p => RADAR_KEYS.includes(p.key))
  const indicatorMax = getRadarIndicatorMax(active)
  const c = getOrInitChart(chartRadar)
  if (!c) return
  c.setOption({
    backgroundColor: BG,
    legend: { show: false },
    tooltip: {
      ...TT,
      formatter: (p) => {
        const row = active.find(r => r.city === p.name)
        if (!row) return p.name
        const lines = RADAR_KEYS.map((k, i) => {
          const pol = POLLUTANTS.find(x => x.key === k)
          const raw = row[`avg_${k}`]
          const pct = p.value?.[i]
          const unit = pol?.unit ? ` ${pol.unit}` : ''
          return `${pol?.name}: ${raw ?? '-'}${unit}（占标 ${pct ?? '-'}%）`
        })
        return `${p.name}<br/>${lines.join('<br/>')}`
      },
    },
    radar: {
      center: ['50%', '54%'],
      radius: '62%',
      indicator: radarPoll.map(p => ({
        name: p.name,
        max: indicatorMax,
      })),
      axisName: { color: TC, fontSize: 11 },
      splitLine: { lineStyle: { color: GC } },
      axisLine: { lineStyle: { color: GC } },
      splitArea: { areaStyle: { color: ['rgba(148,163,184,0.03)', 'rgba(148,163,184,0.06)'] } },
    },
    series: [{
      type: 'radar',
      data: active.map((r) => {
        const color = radarLegend.value.colors[r.city] || COLORS[0]
        return {
          name: r.city,
          value: normalizeForRadar(r),
          lineStyle: { color, width: 2 },
          areaStyle: { color: `${color}33` },
          itemStyle: { color },
          symbolSize: 5,
        }
      }),
    }],
  }, true)
}

const togglePollCity = (ct) => {
  pollLegend.value.selected[ct] = !pollLegend.value.selected[ct]
  renderPollChart()
}

const toggleRadarCity = (ct) => {
  radarLegend.value.selected[ct] = !radarLegend.value.selected[ct]
  renderRadarChart()
}

const loadCompareData = async () => {
  if (!rangeStart.value || !rangeEnd.value) return
  try {
    const res = await axios.get('/api/data/air/pollutant-compare', { params: dateRangeParams() })
    if (res.data.status !== 'success') return
    const all = res.data.data || []
    pollCompareData.value = all
    radarCompareData.value = all
    const cityList = all.map(r => r.city)
    const pollSelected = initDefaultCitySelection(cityList, pollLegend.value.selected)
    const radarSelected = initDefaultCitySelection(cityList, radarLegend.value.selected)
    syncCityLegend(pollLegend, cityList, pollSelected)
    syncCityLegend(radarLegend, cityList, radarSelected)
    renderPollChart()
    renderRadarChart()
  } catch (e) {}
}

const loadRangeSeries = () => {
  if (!rangeStart.value || !rangeEnd.value) return
  trendCtrl.fetchWindow(rangeStart.value, rangeEnd.value)
  loadLevel()
  loadCompareData()
}

const loadAll = () => {
  if (rangeStart.value && rangeEnd.value) {
    loadRangeSeries()
  } else {
    loadLevel()
    loadCompareData()
  }
  loadRank()
}

const loadLevel = async () => {
  if (!rangeStart.value || !rangeEnd.value) return
  try {
    const res = await axios.get('/api/data/air/level-distribution', { params: rangeQueryParams() })
    if (res.data.status !== 'success') return
    const map = Object.fromEntries(res.data.data.map(r => [r.level, r.count]))
    const d = AIR_LEVEL_ORDER.filter(l => map[l]).map(level => ({ level, count: map[level] }))
    const c = getOrInitChart(chartLevel)
    c.setOption({
      backgroundColor: BG,
      tooltip: { ...TT, trigger: 'item', formatter: p => `${p.name}<br/>${p.value} 天 · ${p.percent}%` },
      legend: { orient: 'vertical', right: 8, top: 'middle', textStyle: { color: TC, fontSize: 11 } },
      series: [{
        type: 'pie',
        radius: ['40%', '72%'],
        center: ['40%', '50%'],
        data: d.map(r => ({
          name: r.level,
          value: r.count,
          itemStyle: { color: colorForAirLevel(r.level) },
        })),
        label: { color: TC, fontSize: 11 },
        labelLine: { lineStyle: { color: 'rgba(148,163,184,0.35)' } },
        emphasis: {
          scale: true,
          scaleSize: 8,
          itemStyle: { shadowBlur: 18, shadowColor: 'rgba(6,182,212,0.55)' },
        },
      }],
    }, true)
  } catch (e) {}
}

const loadRank = async () => {
  const { start, end } = rankDateRange()
  if (!start || !end) return
  try {
    const res = await axios.get('/api/data/air/city-rank', { params: { start, end } })
    if (res.data.status !== 'success') return
    const d = res.data.data || []
    rankChartHeight.value = `${Math.max(280, Math.min(720, d.length * 24 + 48))}px`
    await new Promise(r => setTimeout(r, 0))
    const c = getOrInitChart(chartRank)
    if (!c) return
    c.resize()
    c.setOption({
      backgroundColor: BG,
      tooltip: {
        ...TT,
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        formatter: (params) => {
          const p = params[0]
          const cityName = p.axisValue ?? p.name
          const row = d.find(r => r.city === cityName)
          if (!row) return `${cityName}: ${p.value}`
          return `${row.city}<br/>均值: ${row.avg_aqi}<br/>最低: ${row.min_aqi}<br/>最高: ${row.max_aqi}`
        },
      },
      grid: { left: '12%', right: '8%', bottom: '4%', top: '4%', containLabel: true },
      xAxis: yAx('AQI均值'),
      yAxis: {
        type: 'category',
        data: d.map(r => r.city).reverse(),
        axisLabel: { color: TC, fontSize: 11 },
        axisLine: { lineStyle: { color: GC } },
      },
      series: [{
        type: 'bar',
        data: d.map(r => ({
          name: r.city,
          value: r.avg_aqi,
          itemStyle: {
            color: r.avg_aqi <= 50 ? '#10b981' : r.avg_aqi <= 100 ? '#06b6d4' : r.avg_aqi <= 150 ? '#f59e0b' : '#ef4444',
          },
        })).reverse(),
        barMaxWidth: 18,
        label: { show: true, position: 'right', color: TC, fontSize: 10, formatter: p => `${p.value}` },
      }],
    }, true)
  } catch (e) {}
}

onMounted(async () => {
  try {
    const res = await axios.get('/api/data/cities')
    if (res.data.status === 'success') cities.value = res.data.data
    try {
      const meta = await axios.get('/api/data/air/meta')
      if (meta.data.status === 'success' && meta.data.data?.date_to) {
        initFromAirMeta(meta.data.data)
      }
    } catch (e) {}
    if (!airDataTo.value) {
      const ov = await axios.get('/api/data/overview')
      if (ov.data.status === 'success' && ov.data.data.date_to) {
        initFromAirMeta({ date_from: ov.data.data.date_from, date_to: ov.data.data.date_to })
      }
    }
  } catch (e) {}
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
.charts-grid{display:grid;grid-template-columns:1fr 1fr;gap:1rem;padding:1rem}
.chart-card{background:rgba(15,23,42,0.8);border:1px solid rgba(6,182,212,0.12);border-radius:.75rem;padding:1rem;transition:border-color .3s}
.chart-card:hover{border-color:rgba(6,182,212,0.35)}
.span2{grid-column:span 2}
.card-title{font-size:.85rem;font-weight:600;color:#94a3b8;margin-bottom:.75rem;padding-bottom:.5rem;border-bottom:1px solid rgba(6,182,212,0.1)}
.card-title-row{display:flex;align-items:center;justify-content:space-between;gap:1rem;flex-wrap:wrap;margin-bottom:.65rem;padding-bottom:.5rem;border-bottom:1px solid rgba(6,182,212,0.1)}
.card-title-row .card-title{margin:0;padding:0;border:none}
.rank-date-picks{display:flex;align-items:center;gap:.45rem;flex-wrap:wrap}
.sel.sm{padding:.32rem .55rem;font-size:.78rem}
.radar-zoom{display:flex;align-items:center;gap:.55rem;margin-bottom:.45rem;font-size:.75rem;color:#94a3b8}
.radar-zoom-range{flex:1;min-width:80px;max-width:160px;accent-color:#06b6d4}
.radar-zoom-reset{padding:.15rem .45rem;border:1px solid rgba(6,182,212,0.35);border-radius:.35rem;background:transparent;color:#06b6d4;font-size:.72rem;cursor:pointer}
.radar-zoom-reset:hover{background:rgba(6,182,212,0.12)}
.aqi-ref{margin-top:1rem;padding-top:.85rem;border-top:1px solid rgba(6,182,212,0.12)}
.aqi-ref-title{font-size:.92rem;font-weight:600;color:#cbd5e1;margin-bottom:.65rem;text-align:center}
.aqi-ref-scroll{overflow-x:auto}
.aqi-ref-table{width:100%;min-width:920px;border-collapse:collapse;font-size:.82rem;line-height:1.65}
.aqi-ref-table th,.aqi-ref-table td{border:1px solid rgba(148,163,184,0.22);padding:.65rem .5rem;vertical-align:top;color:#e2e8f0;text-align:center}
.aqi-ref-table thead th{color:#0f172a;font-weight:700;font-size:.82rem;line-height:1.35}
.aqi-ref-corner{background:rgba(15,23,42,0.6)!important;min-width:5.5rem}
.aqi-ref-table tbody th{background:rgba(15,23,42,0.55);color:#cbd5e1;font-weight:600;font-size:.78rem;white-space:nowrap;text-align:center}
.aqi-ref-table tbody tr:first-child td{font-weight:600;color:#f1f5f9;font-size:.85rem}
.aqi-ref-table tbody tr:nth-child(2) td,.aqi-ref-table tbody tr:nth-child(3) td{text-align:left;font-size:.78rem;color:#cbd5e1;line-height:1.7;padding:.7rem .55rem}
.chart-box{height:240px;width:100%}
.h360{height:360px}
.h400{height:400px}
.city-legend{display:flex;flex-wrap:wrap;align-items:center;gap:.4rem .75rem;width:100%;margin-bottom:.55rem;padding:0 .1rem;max-height:72px;overflow-y:auto}
.city-legend-item{display:inline-flex;align-items:center;gap:.35rem;padding:.12rem 0;border:none;background:transparent;color:#cbd5e1;font-size:.78rem;line-height:1.2;cursor:pointer;white-space:nowrap;transition:opacity .2s,color .2s}
.city-legend-item.off{opacity:.35;color:#64748b}
.city-legend-item:hover{color:#e2e8f0}
.city-legend-dot{width:10px;height:10px;border-radius:50%;flex-shrink:0}
@media(max-width:768px){.charts-grid{grid-template-columns:1fr}.span2{grid-column:span 1}}
</style>
