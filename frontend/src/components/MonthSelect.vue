<template>
  <div class="month-select" :class="{ compact }">
    <input
      type="month"
      class="month-native"
      :value="modelValue"
      :min="minValue"
      :max="maxValue"
      title="系统月份选择，格式 YYYY-MM"
      @change="onNativeChange"
    >
    <div class="month-dropdowns">
      <select :value="year" class="month-sel year-sel" @change="onYearChange">
        <option v-for="y in yearOptions" :key="y" :value="y">{{ y }}年</option>
      </select>
      <select :value="monthNum" class="month-sel mon-sel" @change="onMonthChange">
        <option v-for="m in 12" :key="m" :value="pad(m)">{{ m }}月</option>
      </select>
    </div>
  </div>
</template>

<script setup>
import { computed, watch, onMounted } from 'vue'

const MIN_YEAR = 2016

const props = defineProps({
  modelValue: { type: String, default: '' },
  maxYear: { type: Number, default: 0 },
  compact: { type: Boolean, default: false },
})

const emit = defineEmits(['update:modelValue', 'change'])

const pad = (n) => String(n).padStart(2, '0')

const maxYearValue = computed(() =>
  Math.max(props.maxYear || 0, new Date().getFullYear() + 2, MIN_YEAR)
)

const minValue = computed(() => `${MIN_YEAR}-01`)
const maxValue = computed(() => `${maxYearValue.value}-12`)

const yearOptions = computed(() => {
  const years = []
  for (let y = maxYearValue.value; y >= MIN_YEAR; y--) years.push(y)
  return years
})

const parseValue = (raw) => {
  if (!/^\d{4}-\d{2}$/.test(raw || '')) return null
  const y = parseInt(raw.slice(0, 4), 10)
  const m = parseInt(raw.slice(5, 7), 10)
  if (!Number.isFinite(y) || !Number.isFinite(m) || m < 1 || m > 12) return null
  return { year: y, month: m }
}

const fallback = () => {
  const now = new Date()
  return { year: now.getFullYear(), month: now.getMonth() + 1 }
}

const resolved = computed(() => {
  const parsed = parseValue(props.modelValue)
  if (parsed) {
    return {
      year: Math.min(maxYearValue.value, Math.max(MIN_YEAR, parsed.year)),
      month: parsed.month,
    }
  }
  return fallback()
})

const year = computed(() => resolved.value.year)
const monthNum = computed(() => pad(resolved.value.month))

const emitMonth = (y, m) => {
  const ym = `${Math.min(maxYearValue.value, Math.max(MIN_YEAR, y))}-${pad(m)}`
  if (ym !== props.modelValue) emit('update:modelValue', ym)
  emit('change', ym)
}

const onNativeChange = (e) => {
  const parsed = parseValue(e.target.value)
  if (parsed) emitMonth(parsed.year, parsed.month)
}

const onYearChange = (e) => {
  emitMonth(Number(e.target.value), resolved.value.month)
}

const onMonthChange = (e) => {
  emitMonth(resolved.value.year, Number(e.target.value))
}

const ensureValid = () => {
  const parsed = parseValue(props.modelValue)
  if (!parsed) {
    const f = fallback()
    const ym = `${f.year}-${pad(f.month)}`
    if (ym !== props.modelValue) emit('update:modelValue', ym)
    return
  }
  const fixed = resolved.value
  const ym = `${fixed.year}-${pad(fixed.month)}`
  if (ym !== props.modelValue) emit('update:modelValue', ym)
}

onMounted(ensureValid)
watch(() => props.modelValue, ensureValid)
</script>

<style scoped>
.month-select{
  display:flex;flex-direction:column;gap:.3rem;width:100%;
}
.month-native{
  width:100%;height:34px;padding:0 .65rem;
  border-radius:.45rem;
  border:1px solid rgba(6,182,212,0.28);
  background:var(--form-bg, rgba(30,50,78,0.82));
  color:#e2e8f0;
  font-size:.78rem;font-weight:600;
  outline:none;
  color-scheme:dark;
  cursor:pointer;
}
.month-native:hover{border-color:rgba(56,189,248,0.45)}
.month-native:focus{
  border-color:rgba(56,189,248,0.55);
  box-shadow:0 0 0 2px rgba(56,189,248,0.12);
}
.month-native::-webkit-calendar-picker-indicator{
  filter:invert(0.9) brightness(1.2);
  cursor:pointer;
  opacity:1;
}
.month-dropdowns{display:flex;gap:.3rem;width:100%}
.month-sel{
  flex:1;min-width:0;height:32px;padding:0 1.6rem 0 .45rem;
  border-radius:.45rem;border:1px solid rgba(6,182,212,0.25);
  background:var(--form-bg, rgba(30,50,78,0.82));color:#e2e8f0;font-size:.72rem;font-weight:600;
  outline:none;cursor:pointer;appearance:none;-webkit-appearance:none;
  background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='10' viewBox='0 0 24 24' fill='none' stroke='%2393c5fd' stroke-width='2.5' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpolyline points='6 9 12 15 18 9'/%3E%3C/svg%3E");
  background-repeat:no-repeat;background-position:right .4rem center;
}
.month-sel:hover{background:var(--form-bg-hover, rgba(38,60,90,0.9))}
.month-sel option{background:#1e3a5f;color:#e2e8f0}
.compact .month-native{height:32px;font-size:.72rem}
.compact .month-sel{height:30px;font-size:.68rem}
</style>
