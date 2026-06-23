<template>
  <div class="month-picker" :class="{ compact, [`panel-${panelAlign}`]: true }" ref="rootRef">
    <button type="button" class="month-step" :disabled="!canStepPrev" @click="step(-1)" title="上一月" aria-label="上一月">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 7l-5 5 5 5" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>
    </button>
    <button
      type="button"
      class="month-display"
      :class="{ 'has-data': hasCurrentData, open: panelOpen }"
      @click="togglePanel"
      :title="hasCurrentData ? '该月有数据，点击展开' : '该月暂无数据，点击展开'"
    >
      <svg class="month-cal-icon" viewBox="0 0 24 24" aria-hidden="true">
        <rect x="3" y="4" width="18" height="18" rx="2" fill="none" stroke="currentColor" stroke-width="1.8"/>
        <line x1="16" y1="2" x2="16" y2="6" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>
        <line x1="8" y1="2" x2="8" y2="6" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>
        <line x1="3" y1="10" x2="21" y2="10" stroke="currentColor" stroke-width="1.8"/>
      </svg>
      <span class="month-label">{{ year }}年{{ month }}月</span>
      <span v-if="prefix" class="month-prefix">{{ prefix }}</span>
    </button>
    <button type="button" class="month-step" :disabled="!canStepNext" @click="step(1)" title="下一月" aria-label="下一月">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 7l5 5-5 5" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>
    </button>
    <div v-if="panelOpen" class="month-panel">
      <div class="panel-head">
        <span>选择统计月份</span>
        <span class="panel-range">{{ minYear }}–{{ maxYear }}</span>
      </div>
      <div class="panel-years">
        <button
          v-for="y in yearOptions"
          :key="y"
          type="button"
          class="panel-year"
          :class="{ active: y === panelYear }"
          @click="panelYear = y"
        >{{ y }}</button>
      </div>
      <div class="panel-months">
        <button
          v-for="m in 12"
          :key="m"
          type="button"
          class="panel-month"
          :class="{
            active: panelYear === year && m === month,
            'has-data': monthHasData(panelYear, m),
          }"
          @click="pick(panelYear, m)"
        >{{ m }}月</button>
      </div>
      <p class="panel-note">
        <span class="dot has-data"></span>
        {{ noteText }}
      </p>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'

const MIN_YEAR = 2016

const props = defineProps({
  modelValue: { type: String, default: '' },
  markedMonths: { type: Array, default: () => [] },
  allMonths: { type: Array, default: () => [] },
  minYear: { type: Number, default: MIN_YEAR },
  compact: { type: Boolean, default: false },
  panelAlign: { type: String, default: 'left' },
  prefix: { type: String, default: '' },
  noteText: {
    type: String,
    default: '表示当前指标库中已有数据；无标记月份亦可查询。',
  },
})

const emit = defineEmits(['update:modelValue', 'change'])

const rootRef = ref(null)
const panelOpen = ref(false)
const panelYear = ref(new Date().getFullYear())

const parsed = computed(() => {
  const ym = props.modelValue || ''
  const y = parseInt(ym.slice(0, 4), 10)
  const m = parseInt(ym.slice(5, 7), 10)
  return {
    year: Number.isFinite(y) ? y : new Date().getFullYear(),
    month: Number.isFinite(m) ? m : new Date().getMonth() + 1,
  }
})

const year = computed(() => parsed.value.year)
const month = computed(() => parsed.value.month)

const markedSet = computed(() => new Set(props.markedMonths))

const maxYear = computed(() => {
  const fromAll = props.allMonths.length
    ? Math.max(...props.allMonths.map(m => parseInt(m.slice(0, 4), 10)))
    : 0
  return Math.max(new Date().getFullYear() + 2, fromAll, props.minYear)
})

const yearOptions = computed(() => {
  const years = []
  for (let y = maxYear.value; y >= props.minYear; y--) years.push(y)
  return years
})

const monthIndex = computed(() => year.value * 12 + month.value)
const minMonthIndex = props.minYear * 12 + 1
const maxMonthIndex = computed(() => maxYear.value * 12 + 12)
const canStepPrev = computed(() => monthIndex.value > minMonthIndex)
const canStepNext = computed(() => monthIndex.value < maxMonthIndex.value)
const hasCurrentData = computed(() => markedSet.value.has(props.modelValue))

const monthHasData = (y, m) => markedSet.value.has(`${y}-${String(m).padStart(2, '0')}`)

const emitMonth = (y, m) => {
  const value = `${y}-${String(m).padStart(2, '0')}`
  emit('update:modelValue', value)
  emit('change', value)
}

const step = (delta) => {
  let y = year.value
  let m = month.value + delta
  if (m < 1) { m = 12; y -= 1 }
  if (m > 12) { m = 1; y += 1 }
  if (y < props.minYear || y > maxYear.value) return
  emitMonth(y, m)
}

const togglePanel = () => {
  panelOpen.value = !panelOpen.value
  if (panelOpen.value) panelYear.value = year.value
}

const pick = (y, m) => {
  emitMonth(y, m)
  panelOpen.value = false
}

const onDocumentClick = (e) => {
  if (!panelOpen.value) return
  if (rootRef.value && !rootRef.value.contains(e.target)) panelOpen.value = false
}

watch(() => props.modelValue, (v) => {
  if (v) panelYear.value = parseInt(v.slice(0, 4), 10) || panelYear.value
})

onMounted(() => document.addEventListener('click', onDocumentClick))
onUnmounted(() => document.removeEventListener('click', onDocumentClick))
</script>

<style scoped>
.month-picker{
  position:relative;display:flex;align-items:center;gap:.15rem;
  height:40px;border-radius:.7rem;
  border:1px solid rgba(191,219,254,0.22);
  background-color:var(--form-bg, rgba(30,50,78,0.82));padding:0 .12rem;
}
.month-picker.compact{height:34px;border-radius:.55rem;gap:.1rem}
.month-step{
  width:28px;height:28px;display:flex;align-items:center;justify-content:center;
  border:1px solid transparent;border-radius:.45rem;
  background:rgba(147,197,253,0.06);color:#7dd3fc;cursor:pointer;transition:all .15s;
}
.compact .month-step{width:24px;height:24px;border-radius:.4rem}
.month-step svg{width:14px;height:14px}
.month-step:hover:not(:disabled){
  background:rgba(125,211,252,0.18);border-color:rgba(125,211,252,0.28);color:#bae6fd;
}
.month-step:disabled{opacity:.22;cursor:not-allowed;background:transparent;border-color:transparent}
.month-display{
  display:flex;align-items:center;gap:.35rem;height:30px;padding:0 .5rem;
  border:none;border-radius:.5rem;background:transparent;color:#e6f0fb;
  font-size:.84rem;font-weight:700;cursor:pointer;white-space:nowrap;
}
.compact .month-display{height:26px;font-size:.74rem;padding:0 .35rem;gap:.25rem}
.month-display:hover,.month-display.open{background:rgba(147,197,253,0.10)}
.month-display.has-data .month-cal-icon{color:#7dd3fc}
.month-cal-icon{width:14px;height:14px;color:#93c5fd;flex-shrink:0}
.compact .month-cal-icon{width:12px;height:12px}
.month-prefix{font-size:.68rem;color:#64748b;font-weight:600}
.month-panel{
  position:absolute;top:calc(100% + .45rem);left:0;z-index:40;width:min(300px,92vw);
  padding:.8rem;border-radius:.85rem;
  border:1px solid rgba(191,219,254,0.18);
  background:rgba(12,20,34,0.98);
  box-shadow:0 16px 40px rgba(0,0,0,0.35);
}
.month-picker.panel-right .month-panel{left:auto;right:0}
.compact .month-panel{width:min(280px,96vw);padding:.7rem}
.panel-head{
  display:flex;justify-content:space-between;align-items:center;
  margin-bottom:.6rem;font-size:.76rem;color:#9fb3c8;
}
.panel-range{font-size:.68rem;color:#64748b}
.panel-years{
  display:flex;gap:.3rem;overflow-x:auto;padding-bottom:.4rem;margin-bottom:.5rem;
  border-bottom:1px solid rgba(191,219,254,0.08);
}
.panel-year{
  flex-shrink:0;padding:.24rem .5rem;border-radius:.4rem;cursor:pointer;
  border:1px solid rgba(191,219,254,0.14);background:rgba(21,32,48,0.7);
  color:#b6c8dc;font-size:.74rem;font-weight:600;
}
.panel-year.active,.panel-year:hover{
  border-color:rgba(125,211,252,0.45);background:rgba(125,211,252,0.14);color:#e0f2fe;
}
.panel-months{display:grid;grid-template-columns:repeat(4,1fr);gap:.35rem}
.panel-month{
  padding:.38rem 0;border-radius:.45rem;cursor:pointer;
  border:1px solid rgba(191,219,254,0.10);background:rgba(21,32,48,0.55);
  color:#b6c8dc;font-size:.74rem;font-weight:600;
}
.panel-month.has-data::after{
  content:'';display:block;width:4px;height:4px;margin:.12rem auto 0;border-radius:50%;
  background:#38bdf8;
}
.panel-month.active,.panel-month:hover{
  border-color:rgba(125,211,252,0.42);background:rgba(125,211,252,0.14);color:#e0f2fe;
}
.panel-note{
  margin-top:.65rem;font-size:.66rem;line-height:1.5;color:#64748b;
  display:flex;align-items:flex-start;gap:.35rem;
}
.panel-note .dot{width:6px;height:6px;margin-top:.28rem;border-radius:50%;background:#475569;flex-shrink:0}
.panel-note .dot.has-data{background:#38bdf8}
</style>
