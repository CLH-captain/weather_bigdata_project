<template>
  <div class="cdc-card">
    <div class="cdc-header">
      <span class="cdc-city">📍 {{ city || '加载中…' }}</span>
      <span v-if="dateLabel" class="cdc-date">{{ dateLabel }}</span>
      <button v-if="closable" type="button" class="cdc-close" @click="$emit('close')">✕</button>
    </div>
    <div v-if="loading" class="cdc-loading">加载城市详情…</div>
    <template v-else-if="latest">
      <div class="cdc-weather">
        <span class="cdc-wx-icon">{{ getWxIcon(dayWeather) }}</span>
        <span class="cdc-wx-text">{{ dayWeather || '-' }}</span>
      </div>
      <div class="cdc-section">
        <div class="cdc-section-title">🌤 气象要素</div>
        <div class="cdc-grid">
          <div v-for="item in weatherItems" :key="item.label" class="cdc-item">
            <span class="cdc-icon">{{ item.icon }}</span>
            <div>
              <span class="cdc-val" :style="{ color: item.color }">{{ item.value }}</span>
              <span class="cdc-lbl">{{ item.label }}</span>
            </div>
          </div>
        </div>
      </div>
      <div v-if="showAir" class="cdc-section">
        <div class="cdc-section-title">💨 空气质量</div>
        <div v-if="latest.aqi != null" class="cdc-aqi">
          <div class="aqi-row">
            <span>AQI:</span>
            <span class="aqi-num" :style="{ color: aqiColor(latest.aqi) }">{{ latest.aqi }}</span>
            <span class="aqi-lv" :style="{ color: aqiColor(latest.aqi) }">{{ latest.air_quality || '-' }}</span>
          </div>
          <div class="aqi-bar">
            <div
              class="aqi-fill"
              :style="{ width: Math.min((latest.aqi / 300) * 100, 100) + '%', background: aqiColor(latest.aqi) }"
            ></div>
          </div>
        </div>
        <div class="cdc-grid">
          <div v-for="item in airItems" :key="item.label" class="cdc-item">
            <span class="cdc-icon">{{ item.icon }}</span>
            <div>
              <span class="cdc-val" :style="{ color: item.color }">{{ item.value }}</span>
              <span class="cdc-lbl">{{ item.label }}</span>
            </div>
          </div>
        </div>
      </div>
      <div class="cdc-actions">
        <button type="button" @click="$emit('query', 'weather')">📈 天气历史</button>
        <button type="button" @click="$emit('query', 'air')">💨 空气历史</button>
        <button type="button" @click="$emit('analyze')">🌤 深度分析</button>
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import {
  getWxIcon,
  aqiColor,
  buildWeatherItems,
  buildAirItems,
  hasAirData,
} from '../composables/useCityDetailCard'

const props = defineProps({
  city: { type: String, default: '' },
  dateLabel: { type: String, default: '' },
  latest: { type: Object, default: null },
  live: { type: Object, default: null },
  loading: { type: Boolean, default: false },
  closable: { type: Boolean, default: true },
})

defineEmits(['close', 'query', 'analyze'])

const dayWeather = computed(() =>
  props.latest?.day_weather || props.live?.weather_text || props.live?.weather || '',
)

const weatherItems = computed(() => buildWeatherItems(props.latest, props.live))
const airItems = computed(() => buildAirItems(props.latest))
const showAir = computed(() => hasAirData(props.latest))
</script>

<style scoped>
.cdc-card{width:100%}
.cdc-header{display:flex;align-items:center;gap:.35rem;margin-bottom:.5rem;flex-wrap:wrap}
.cdc-city{flex:1;font-size:.95rem;font-weight:700;color:#06b6d4;min-width:0}
.cdc-date{font-size:.72rem;color:#64748b;margin-left:auto}
.cdc-close{background:none;border:none;color:#64748b;cursor:pointer;font-size:1rem;line-height:1;padding:0;margin-left:.25rem}
.cdc-close:hover{color:#e2e8f0}
.cdc-loading{padding:.5rem 0;font-size:.78rem;color:#64748b}
.cdc-weather{display:flex;align-items:center;gap:.5rem;padding:.6rem;background:rgba(6,182,212,0.06);border-radius:.5rem;border:1px solid rgba(6,182,212,0.12);margin-bottom:.5rem}
.cdc-wx-icon{font-size:1.6rem}
.cdc-wx-text{font-size:.88rem;font-weight:600}
.cdc-section{margin-bottom:.55rem}
.cdc-section-title{font-size:.72rem;font-weight:700;color:#64748b;margin-bottom:.4rem;letter-spacing:.04em}
.cdc-grid{display:grid;grid-template-columns:1fr 1fr;gap:.35rem;margin-bottom:.5rem}
.cdc-item{display:flex;align-items:center;gap:.35rem;padding:.35rem;background:rgba(15,23,42,0.6);border-radius:.4rem;border:1px solid rgba(255,255,255,0.05)}
.cdc-icon{font-size:.85rem}
.cdc-val{display:block;font-size:.82rem;font-weight:700}
.cdc-lbl{display:block;font-size:.6rem;color:#64748b}
.cdc-aqi{padding:.55rem;background:rgba(15,23,42,0.6);border-radius:.5rem;border:1px solid rgba(255,255,255,0.05);margin-bottom:.45rem}
.aqi-row{display:flex;align-items:center;gap:.45rem;margin-bottom:.35rem;font-size:.82rem}
.aqi-num{font-size:1.1rem;font-weight:700}
.aqi-lv{font-size:.78rem;font-weight:600}
.aqi-bar{height:.35rem;background:rgba(255,255,255,0.08);border-radius:.2rem;overflow:hidden}
.aqi-fill{height:100%;border-radius:.2rem;transition:width .6s ease}
.cdc-actions{display:flex;flex-direction:column;gap:.35rem;margin-top:.15rem}
.cdc-actions button{padding:.45rem;background:rgba(6,182,212,0.08);border:1px solid rgba(6,182,212,0.2);border-radius:.4rem;color:#06b6d4;font-size:.76rem;cursor:pointer;transition:all .2s;text-align:left}
.cdc-actions button:hover{background:rgba(6,182,212,0.2)}
</style>
