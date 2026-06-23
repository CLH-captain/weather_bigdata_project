<template>
  <div class="page">
    <nav class="nav">
      <router-link to="/dashboard" class="back">← 返回大屏</router-link>
      <h2>🤖 智能温度预测</h2>
      <div class="nav-right">
        <select v-model="city" @change="loadAll" class="sel">
          <option v-for="c in cities" :key="c" :value="c">{{ c }}</option>
        </select>
        <button class="refresh-btn" @click="loadAll" title="刷新预测">⟳</button>
      </div>
    </nav>

    <div v-if="loading && !forecast7.length" class="loading-wrap">
      <div class="spinner"></div>
      <p>模型推理中...</p>
    </div>

    <div v-else-if="forecast7.length" class="page-body">
      <div v-if="loading" class="loading-overlay">
        <div class="spinner sm"></div>
        <span>切换城市中...</span>
      </div>

      <div class="main-grid">
        <!-- 左：模型 & 实况 -->
        <aside class="side-panel">
          <div class="panel-block">
            <div class="city-title">{{ city }}</div>
            <div class="sub">基准日 {{ baseDate }} · 21日混合窗口 · GBR v4.1</div>
            <div class="hero-temp">
              <span class="big">{{ forecast7[0]?.max ?? '—' }}</span>
              <span class="unit">°C</span>
            </div>
            <div class="hero-range">
              <span class="hot">↑ {{ forecast7[0]?.max }}°</span>
              <span class="dash">|</span>
              <span class="cold">↓ {{ forecast7[0]?.min }}°</span>
            </div>
            <div class="badge-row">
              <span class="badge" :class="weatherBadgeClass">{{ weatherLabel }}</span>
              <span v-if="recentAvgAqi" class="badge aqi">AQI {{ recentAvgAqi }}</span>
            </div>
            <div class="mini-stats">
              <div class="mini"><span>7日AQI均值</span><b>{{ recentAvgAqi ?? '—' }}</b></div>
              <div class="mini"><span>观测最高</span><b>{{ recentMax ?? '—' }}°</b></div>
              <div class="mini"><span>观测最低</span><b>{{ recentMin ?? '—' }}°</b></div>
            </div>
          </div>

          <div class="panel-block model-block">
            <div class="block-title">🧠 模型信息</div>
            <div class="model-line"><span class="dot"></span>{{ meta?.model_type }} {{ meta?.model_version }}</div>
            <div class="metric-grid">
              <div class="metric"><span>MAE↑</span><b>{{ meta?.mae_max?.toFixed(2) }}°C</b></div>
              <div class="metric"><span>MAE↓</span><b>{{ meta?.mae_min?.toFixed(2) }}°C</b></div>
              <div class="metric"><span>R²↑</span><b>{{ meta?.r2_max?.toFixed(3) }}</b></div>
              <div class="metric"><span>R²↓</span><b>{{ meta?.r2_min?.toFixed(3) }}</b></div>
            </div>
          </div>
        </aside>

        <!-- 右：7日列表 -->
        <section class="list-panel">
          <div class="panel-head">
            <span>📅 未来 7 日预测明细</span>
            <span class="hint">基于 MySQL 历史序列 · 在线推理</span>
          </div>
          <div class="forecast-list">
            <div
              v-for="(day, idx) in forecast7"
              :key="day.date"
              class="fc-row"
              :class="{ today: idx === 0 }"
            >
              <div class="fc-date">
                <span class="wd">{{ idx === 0 ? 'Day+1' : idx === 1 ? 'Day+2' : day.weekday }}</span>
                <span class="ds">{{ day.dateStr }}</span>
              </div>
              <div class="fc-icon" :style="{ color: weatherColor(day) }">{{ weatherIcon(day) }}</div>
              <div class="fc-tag">{{ weatherLabelText(day) }}</div>
              <div class="fc-bar">
                <span class="t cold">{{ day.min }}°</span>
                <div class="track">
                  <div class="fill" :style="barStyle(day)"></div>
                </div>
                <span class="t hot">{{ day.max }}°</span>
              </div>
              <div class="fc-avg">{{ day.avg }}°</div>
              <div class="fc-rain">
                <span class="rain-prob" :class="rainProbClass(day.rainProb)">{{ day.rainProb }}%</span>
                <span class="rain-mm">{{ day.rainMm > 0 ? day.rainMm + 'mm' : '—' }}</span>
              </div>
            </div>
          </div>
        </section>
      </div>

      <!-- 双图表 -->
      <div class="charts-row">
        <div class="chart-card">
          <div class="card-title">📈 {{ city }} · 3 日温度 & 降雨预测</div>
          <div :key="'c3-' + city" ref="chart3Ref" class="chart-box"></div>
        </div>
        <div class="chart-card">
          <div class="card-title">📈 {{ city }} · 7 日温度 & 降雨预测</div>
          <div :key="'c7-' + city" ref="chart7Ref" class="chart-box"></div>
        </div>
      </div>

      <!-- 预测报告 -->
      <div v-if="report" class="report-section">
        <div class="report-head">
          <span>📋 智能预测分析报告</span>
          <span class="report-tag" :class="riskClass">风险 {{ report.risk_level }}</span>
        </div>
        <p class="report-summary">{{ report.summary }}</p>
        <ul class="report-bullets">
          <li v-for="(b, i) in report.bullets" :key="i">{{ b }}</li>
        </ul>
        <div class="report-stats">
          <div class="rs"><span>峰值日</span><b>{{ report.peak_day?.target_date }} · {{ report.peak_day?.pred_max_temp }}°C</b></div>
          <div class="rs"><span>低谷日</span><b>{{ report.low_day?.target_date }} · {{ report.low_day?.pred_min_temp }}°C</b></div>
          <div class="rs"><span>平均温度</span><b>{{ report.stats?.pred_avg_mean }}°C</b></div>
          <div class="rs"><span>最大降水</span><b>{{ report.stats?.max_precip_mm ?? '—' }} mm</b></div>
        </div>
        <div class="report-tip">💡 {{ report.risk_tip }}</div>
      </div>
    </div>

    <div v-else class="empty-state">
      <div class="empty-icon">📡</div>
      <p>{{ errorMsg || '暂无预测数据' }}</p>
      <p class="empty-sub">请确认该城市 MySQL 中有连续 7 天气象记录</p>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, nextTick, watch } from 'vue'
import axios from 'axios'
import * as echarts from 'echarts'

const city = ref('上海')
const cities = ref([])
const forecast3 = ref([])
const forecast7 = ref([])
const report = ref(null)
const meta = ref(null)
const baseDate = ref('-')
const recentMax = ref(null)
const recentMin = ref(null)
const recentAvgAqi = ref(null)
const loading = ref(false)
const errorMsg = ref('')
const chart3Ref = ref(null)
const chart7Ref = ref(null)
let chart3 = null
let chart7 = null

const WEEKDAYS = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']

function mapDays(raw) {
  return raw.map(r => {
    const d = new Date(r.target_date)
    const max = parseFloat(r.pred_max_temp)
    const min = parseFloat(r.pred_min_temp)
    return {
      date: r.target_date,
      dateStr: `${d.getMonth() + 1}/${d.getDate()}`,
      weekday: WEEKDAYS[d.getDay()],
      max: Math.round(max),
      min: Math.round(min),
      avg: Math.round((max + min) / 2),
      rainProb: Math.round(parseFloat(r.rain_probability ?? 0)),
      rainMm: parseFloat(r.pred_precipitation_mm ?? 0),
      rainLevel: r.rain_level || '无雨',
    }
  })
}

function rainProbClass(p) {
  if (p >= 55) return 'rp-high'
  if (p >= 35) return 'rp-mid'
  if (p >= 18) return 'rp-low'
  return 'rp-none'
}

function resolveWeather(day) {
  const avg = day?.avg ?? 20
  const rainProb = day?.rainProb ?? 0
  const rainMm = day?.rainMm ?? 0
  const rainLevel = day?.rainLevel ?? '无雨'

  if (rainMm > 0 || rainLevel === '较大') {
    if (rainMm >= 5 || rainLevel === '较大') {
      return { icon: '🌧️', label: '中到大雨', color: '#2563eb', badge: 'wb-rain', mood: '有雨' }
    }
    if (rainMm >= 2 || rainLevel === '中雨') {
      return { icon: '🌦️', label: '中雨', color: '#0ea5e9', badge: 'wb-rain', mood: '中雨' }
    }
    return { icon: '🌦️', label: '小雨', color: '#38bdf8', badge: 'wb-rain-light', mood: '小雨' }
  }

  if (rainProb >= 35) {
    return { icon: '🌥️', label: '阴有阵雨', color: '#64748b', badge: 'wb-cloud-rain', mood: '可能下雨' }
  }
  if (rainProb >= 22) {
    return { icon: '☁️', label: '多云转阴', color: '#94a3b8', badge: 'wb-cloud', mood: '局部有雨' }
  }

  if (avg >= 30) return { icon: '☀️', label: '晴热', color: '#ef4444', badge: 'wb-hot', mood: '炎热' }
  if (avg >= 25) return { icon: '🌤️', label: '晴暖', color: '#f97316', badge: 'wb-warm', mood: '温暖' }
  if (avg >= 20) return { icon: '⛅', label: '多云', color: '#f59e0b', badge: 'wb-nice', mood: '舒适' }
  if (avg >= 15) return { icon: '☁️', label: '阴凉', color: '#10b981', badge: 'wb-cool', mood: '微凉' }
  if (avg >= 8) return { icon: '🌥️', label: '偏冷', color: '#06b6d4', badge: 'wb-cool', mood: '较冷' }
  return { icon: '❄️', label: '寒冷', color: '#3b82f6', badge: 'wb-cold', mood: '寒冷' }
}

const weatherLabel = computed(() => {
  const day = forecast7.value[0]
  if (!day) return '—'
  return resolveWeather(day).mood
})

const weatherBadgeClass = computed(() => {
  const day = forecast7.value[0]
  if (!day) return 'wb-nice'
  return resolveWeather(day).badge
})

const riskClass = computed(() => {
  const r = report.value?.risk_level
  if (r === '高') return 'risk-high'
  if (r === '中') return 'risk-mid'
  return 'risk-low'
})

function formatNum(n) {
  if (!n) return '—'
  return n >= 10000 ? `${(n / 10000).toFixed(1)}万` : String(n)
}

function weatherIcon(day) {
  const d = typeof day === 'object' ? day : { avg: day }
  return resolveWeather(d).icon
}

function weatherColor(day) {
  const d = typeof day === 'object' ? day : { avg: day }
  return resolveWeather(d).color
}

function weatherLabelText(day) {
  const d = typeof day === 'object' ? day : { avg: day }
  return resolveWeather(d).label
}

const barGlobal = computed(() => {
  const all = [...forecast7.value.map(d => d.min), ...forecast7.value.map(d => d.max)]
  if (!all.length) return { min: 0, max: 35 }
  return {
    min: Math.floor(Math.min(...all) / 5) * 5 - 5,
    max: Math.ceil(Math.max(...all) / 5) * 5 + 5,
  }
})

function barStyle(day) {
  const { min, max } = barGlobal.value
  const range = max - min || 1
  const top = ((max - day.max) / range) * 100
  const bottom = ((day.min - min) / range) * 100
  return { top: `${top}%`, bottom: `${bottom}%` }
}

function buildChartOption(days, title) {
  const BG = '#0f172a', TC = '#94a3b8', GC = 'rgba(148,163,184,0.08)'
  return {
    backgroundColor: BG,
    title: { text: title, left: 'center', top: 0, textStyle: { color: '#64748b', fontSize: 12, fontWeight: 400 } },
    tooltip: {
      backgroundColor: 'rgba(15,23,42,0.97)',
      borderColor: 'rgba(6,182,212,0.4)',
      textStyle: { color: '#e2e8f0' },
      trigger: 'axis',
      formatter(params) {
        const idx = params[0]?.dataIndex ?? 0
        const d = days[idx]
        let s = `<b>${d.weekday} ${d.dateStr}</b><br/>`
        params.forEach(p => {
          const unit = p.seriesName.includes('概率') ? '%' : p.seriesName.includes('降水') ? 'mm' : '°C'
          s += `${p.marker}${p.seriesName}: ${p.value}${unit}<br/>`
        })
        const wx = resolveWeather(d)
        s += `<br/>天气: ${wx.icon} ${wx.label}`
        if (d.rainProb > 0) s += ` · 降水概率 ${d.rainProb}%`
        if (d.rainMm > 0) s += ` · ${d.rainMm}mm`
        return s
      },
    },
    legend: { data: ['最高温', '最低温', '平均温', '降雨概率', '预估降水量'], textStyle: { color: TC, fontSize: 11 }, top: 24 },
    grid: { left: '8%', right: '10%', bottom: '14%', top: '26%', containLabel: true },
    xAxis: {
      type: 'category',
      data: days.map(d => d.date),
      axisLabel: {
        interval: 0,
        formatter(_val, idx) {
          const d = days[idx]
          if (!d) return ''
          return `{wd|${d.weekday}}\n{dt|${d.dateStr}}`
        },
        rich: {
          wd: { color: TC, fontSize: 11, lineHeight: 18, padding: [0, 0, 5, 0] },
          dt: { color: '#64748b', fontSize: 10, lineHeight: 14 },
        },
        margin: 10,
      },
      axisLine: { lineStyle: { color: GC } },
    },
    yAxis: [
      {
        type: 'value',
        name: '°C',
        nameTextStyle: { color: TC },
        splitLine: { lineStyle: { color: GC } },
        axisLabel: { color: TC },
      },
      {
        type: 'value',
        name: '概率%/mm',
        nameTextStyle: { color: '#64748b' },
        splitLine: { show: false },
        axisLabel: { color: '#64748b', fontSize: 10 },
        max: 100,
      },
    ],
    series: [
      {
        name: '最高温',
        type: 'line',
        smooth: 0.45,
        yAxisIndex: 0,
        data: days.map(d => d.max),
        lineStyle: { color: '#ef4444', width: 3 },
        itemStyle: { color: '#ef4444' },
        symbolSize: 8,
      },
      {
        name: '最低温',
        type: 'line',
        smooth: 0.45,
        yAxisIndex: 0,
        data: days.map(d => d.min),
        lineStyle: { color: '#06b6d4', width: 3 },
        itemStyle: { color: '#06b6d4' },
        symbolSize: 8,
      },
      {
        name: '平均温',
        type: 'line',
        smooth: 0.45,
        yAxisIndex: 0,
        data: days.map(d => d.avg),
        lineStyle: { color: '#a78bfa', width: 2, type: 'dashed' },
        itemStyle: { color: '#a78bfa' },
        symbolSize: 6,
      },
      {
        name: '降雨概率',
        type: 'bar',
        yAxisIndex: 1,
        data: days.map(d => d.rainProb),
        barWidth: '35%',
        itemStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(59,130,246,0.85)' },
            { offset: 1, color: 'rgba(59,130,246,0.25)' },
          ]),
          borderRadius: [4, 4, 0, 0],
        },
      },
      {
        name: '预估降水量',
        type: 'bar',
        yAxisIndex: 1,
        data: days.map(d => d.rainMm),
        barWidth: '20%',
        barGap: '10%',
        itemStyle: {
          color: 'rgba(14,165,233,0.55)',
          borderRadius: [3, 3, 0, 0],
        },
      },
    ],
  }
}

function renderCharts() {
  const run = () => {
    if (chart3Ref.value && forecast3.value.length) {
      if (chart3) {
        chart3.dispose()
        chart3 = null
      }
      chart3 = echarts.init(chart3Ref.value)
      chart3.setOption(buildChartOption(forecast3.value, '短期 3 日'), true)
      chart3.resize()
    }
    if (chart7Ref.value && forecast7.value.length) {
      if (chart7) {
        chart7.dispose()
        chart7 = null
      }
      chart7 = echarts.init(chart7Ref.value)
      chart7.setOption(buildChartOption(forecast7.value, '中期 7 日'), true)
      chart7.resize()
    }
  }
  nextTick(() => {
    run()
    requestAnimationFrame(() => {
      run()
      setTimeout(run, 120)
    })
  })
}

const loadAll = async () => {
  loading.value = true
  errorMsg.value = ''
  try {
    const [r3, r7, rMeta, rReport] = await Promise.all([
      axios.get(`/api/forecast/3d?city=${encodeURIComponent(city.value)}`),
      axios.get(`/api/forecast/7d?city=${encodeURIComponent(city.value)}`),
      axios.get('/api/forecast/meta'),
      axios.get(`/api/forecast/report?city=${encodeURIComponent(city.value)}&days=7`),
    ])

    if (r7.data.status !== 'success' || !r7.data.data?.length) {
      forecast3.value = []
      forecast7.value = []
      errorMsg.value = r7.data.message || '推理失败'
      return
    }

    forecast3.value = mapDays(r3.data.data || [])
    forecast7.value = mapDays(r7.data.data)
    baseDate.value = r7.data.base_date || '-'
    recentMax.value = r7.data.recent?.latest_max ?? null
    recentMin.value = r7.data.recent?.latest_min ?? null
    recentAvgAqi.value = r7.data.recent?.avg_aqi_7d ?? null

    if (rMeta.data.status === 'success') meta.value = rMeta.data.data
    if (rReport.data.status === 'success') report.value = rReport.data.data
  } catch (e) {
    console.error(e)
    forecast3.value = []
    forecast7.value = []
    errorMsg.value = e.response?.data?.message || '加载失败，请确认后端已重启'
  } finally {
    loading.value = false
    renderCharts()
  }
}

watch(city, () => {
  if (forecast7.value.length) renderCharts()
})

const onResize = () => {
  chart3?.resize()
  chart7?.resize()
}

onMounted(async () => {
  try {
    const res = await axios.get('/api/data/cities')
    if (res.data.status === 'success') cities.value = res.data.data
  } catch (e) {}
  await loadAll()
  window.addEventListener('resize', onResize)
})

onUnmounted(() => {
  window.removeEventListener('resize', onResize)
  chart3?.dispose()
  chart7?.dispose()
})
</script>

<style scoped>
*{margin:0;padding:0;box-sizing:border-box}
.page{min-height:100vh;background:#020917;color:#e2e8f0;font-family:'Segoe UI',system-ui,sans-serif;padding-bottom:2rem}

.nav{display:flex;align-items:center;justify-content:space-between;padding:1rem 1.5rem;
  background:rgba(15,23,42,0.98);border-bottom:1px solid rgba(6,182,212,0.2);position:sticky;top:0;z-index:10}
.back{color:#06b6d4;text-decoration:none;font-weight:600;font-size:.9rem}
.nav h2{font-size:1.05rem;font-weight:700}
.nav-right{display:flex;gap:.75rem;align-items:center}
.sel{padding:.4rem .8rem;background:rgba(30,50,78,0.82);border:1px solid rgba(6,182,212,0.28);
  border-radius:.4rem;color:#e2e8f0;font-size:.85rem;outline:none}
.refresh-btn{background:rgba(6,182,212,0.1);border:1px solid rgba(6,182,212,0.3);
  border-radius:.4rem;color:#06b6d4;font-size:1.1rem;padding:.2rem .6rem;cursor:pointer}

.loading-wrap,.empty-state{display:flex;flex-direction:column;align-items:center;justify-content:center;height:60vh;gap:.5rem}
.spinner{width:40px;height:40px;border:3px solid rgba(6,182,212,0.2);border-top-color:#06b6d4;border-radius:50%;animation:spin .8s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}
.empty-icon{font-size:3rem;opacity:.3}
.empty-sub{font-size:.8rem;color:#475569}

.page-body{position:relative}
.loading-overlay{position:fixed;inset:0;top:56px;z-index:15;background:rgba(2,9,23,0.55);
  display:flex;align-items:center;justify-content:center;gap:.6rem;color:#94a3b8;font-size:.85rem;pointer-events:none}
.spinner.sm{width:22px;height:22px;border-width:2px}
.risk-high{color:#ef4444}.risk-mid{color:#f59e0b}.risk-low{color:#10b981}
.hot{color:#ef4444}.cold{color:#06b6d4}

.main-grid{display:grid;grid-template-columns:300px 1fr;gap:1rem;padding:1rem 1.5rem;align-items:start}
.side-panel{display:flex;flex-direction:column;gap:.75rem}
.panel-block{background:rgba(15,23,42,0.75);border:1px solid rgba(6,182,212,0.12);border-radius:.75rem;padding:1.2rem}
.city-title{font-size:1.25rem;font-weight:700}
.sub{font-size:.72rem;color:#64748b;margin:.2rem 0 .8rem}
.hero-temp{display:flex;align-items:flex-start;line-height:1}
.big{font-size:3.5rem;font-weight:700}
.unit{font-size:1.4rem;color:#94a3b8;margin:.4rem 0 0 .2rem}
.hero-range{display:flex;gap:.5rem;margin:.4rem 0 .8rem;font-size:.9rem;font-weight:600}
.dash{color:#334155}
.badge-row{display:flex;gap:.5rem;flex-wrap:wrap;margin-bottom:.8rem}
.badge{padding:.2rem .65rem;border-radius:12px;font-size:.75rem;font-weight:600}
.wb-hot{background:rgba(239,68,68,0.15);color:#ef4444;border:1px solid rgba(239,68,68,0.3)}
.wb-warm{background:rgba(249,115,22,0.15);color:#f97316;border:1px solid rgba(249,115,22,0.3)}
.wb-nice{background:rgba(245,158,11,0.15);color:#f59e0b;border:1px solid rgba(245,158,11,0.3)}
.wb-cool{background:rgba(6,182,212,0.15);color:#06b6d4;border:1px solid rgba(6,182,212,0.3)}
.wb-cold{background:rgba(59,130,246,0.15);color:#3b82f6;border:1px solid rgba(59,130,246,0.3)}
.wb-rain{background:rgba(37,99,235,0.18);color:#60a5fa;border:1px solid rgba(37,99,235,0.35)}
.wb-rain-light{background:rgba(56,189,248,0.15);color:#38bdf8;border:1px solid rgba(56,189,248,0.3)}
.wb-cloud-rain{background:rgba(100,116,139,0.18);color:#94a3b8;border:1px solid rgba(100,116,139,0.35)}
.wb-cloud{background:rgba(148,163,184,0.12);color:#cbd5e1;border:1px solid rgba(148,163,184,0.25)}
.badge.aqi{background:rgba(16,185,129,0.12);color:#10b981;border:1px solid rgba(16,185,129,0.25)}
.mini-stats{display:grid;grid-template-columns:1fr 1fr 1fr;gap:.4rem}
.mini{background:rgba(6,182,212,0.04);border:1px solid rgba(6,182,212,0.08);border-radius:.4rem;padding:.4rem;text-align:center}
.mini span{display:block;font-size:.62rem;color:#64748b}
.mini b{font-size:.85rem}

.block-title{font-size:.82rem;font-weight:700;margin-bottom:.6rem;color:#94a3b8}
.model-line{font-size:.72rem;color:#64748b;margin-bottom:.3rem;display:flex;align-items:center;gap:.4rem}
.dot{width:6px;height:6px;border-radius:50%;background:#10b981;box-shadow:0 0 5px #10b981}
.metric-grid{display:grid;grid-template-columns:1fr 1fr;gap:.4rem;margin-top:.6rem}
.metric{background:rgba(6,182,212,0.04);border-radius:.4rem;padding:.45rem .6rem}
.metric span{font-size:.62rem;color:#64748b;display:block}
.metric b{font-size:.85rem;color:#e2e8f0}

.list-panel{background:rgba(15,23,42,0.75);border:1px solid rgba(6,182,212,0.12);border-radius:.75rem;padding:1rem}
.panel-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:.8rem;padding-bottom:.6rem;border-bottom:1px solid rgba(6,182,212,0.1);font-weight:700;font-size:.9rem}
.hint{font-size:.68rem;color:#475569;font-weight:400}
.forecast-list{display:flex;flex-direction:column;gap:.25rem}
.risk-high{color:#ef4444}.risk-mid{color:#f59e0b}.risk-low{color:#10b981}

.fc-row{display:grid;grid-template-columns:72px 44px 56px 1fr 48px 58px;align-items:center;gap:.6rem;padding:.55rem .7rem;border-radius:.45rem}
.fc-rain{display:flex;flex-direction:column;align-items:center;gap:2px}
.rain-prob{font-size:.72rem;font-weight:700;padding:.1rem .35rem;border-radius:8px}
.rain-mm{font-size:.62rem;color:#64748b}
.rp-high{background:rgba(59,130,246,0.2);color:#60a5fa}
.rp-mid{background:rgba(14,165,233,0.15);color:#38bdf8}
.rp-low{background:rgba(100,116,139,0.15);color:#94a3b8}
.rp-none{background:rgba(51,65,85,0.2);color:#64748b}
.fc-row:hover{background:rgba(6,182,212,0.04)}
.fc-row.today{background:rgba(6,182,212,0.07);border:1px solid rgba(6,182,212,0.15)}
.fc-date{display:flex;flex-direction:column;gap:.28rem;line-height:1.2}
.wd{font-size:.78rem;font-weight:600;display:block}
.ds{font-size:.65rem;color:#475569;display:block;margin-top:1px}
.fc-icon{font-size:1.4rem;text-align:center}
.fc-tag{font-size:.68rem;color:#94a3b8;text-align:center}
.fc-bar{display:flex;align-items:center;gap:.35rem}
.fc-bar .t{font-size:.65rem;color:#64748b;min-width:24px;text-align:center}
.track{flex:1;height:6px;background:rgba(148,163,184,0.1);border-radius:3px;position:relative}
.fill{position:absolute;left:0;right:0;background:linear-gradient(90deg,#06b6d4,#8b5cf6);border-radius:3px}
.fc-avg{font-size:.78rem;font-weight:700;text-align:center;color:#a78bfa}

.charts-row{display:grid;grid-template-columns:1fr 1fr;gap:1rem;padding:0 1.5rem;margin-top:.5rem}
.chart-card{background:rgba(15,23,42,0.75);border:1px solid rgba(6,182,212,0.12);border-radius:.75rem;padding:1rem}
.card-title{font-size:.85rem;font-weight:600;color:#94a3b8;margin-bottom:.5rem}
.chart-box{height:360px;width:100%;min-height:360px}

.report-section{margin:1rem 1.5rem 0;background:linear-gradient(135deg,rgba(15,23,42,0.9),rgba(30,41,59,0.7));
  border:1px solid rgba(6,182,212,0.18);border-radius:.75rem;padding:1.2rem 1.4rem}
.report-head{display:flex;justify-content:space-between;align-items:center;font-weight:700;font-size:.95rem;margin-bottom:.75rem}
.report-tag{font-size:.72rem;padding:.2rem .65rem;border-radius:10px;font-weight:600}
.report-summary{font-size:.88rem;line-height:1.65;color:#cbd5e1;margin-bottom:.8rem}
.report-bullets{list-style:none;display:flex;flex-direction:column;gap:.35rem;margin-bottom:.9rem}
.report-bullets li{font-size:.78rem;color:#94a3b8;padding-left:1rem;position:relative;line-height:1.5}
.report-bullets li::before{content:'▸';position:absolute;left:0;color:#06b6d4}
.report-stats{display:grid;grid-template-columns:repeat(4,1fr);gap:.6rem;margin-bottom:.8rem}
.rs{background:rgba(6,182,212,0.05);border:1px solid rgba(6,182,212,0.1);border-radius:.45rem;padding:.55rem .7rem}
.rs span{display:block;font-size:.65rem;color:#64748b;margin-bottom:.2rem}
.rs b{font-size:.78rem;color:#e2e8f0}
.report-tip{font-size:.78rem;color:#64748b;padding:.6rem .8rem;background:rgba(6,182,212,0.04);border-radius:.4rem;border-left:3px solid #06b6d4}

@media(max-width:1100px){
  .kpi-row{grid-template-columns:repeat(2,1fr)}
  .main-grid,.charts-row{grid-template-columns:1fr}
  .report-stats{grid-template-columns:1fr 1fr}
}
</style>
