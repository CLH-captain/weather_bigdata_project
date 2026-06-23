/** 历史月度城市排名 — 指标配置（与 backend /api/data/custom-rank 对齐） */
export const RANK_METRIC_GROUPS = [
  {
    label: '空气质量',
    metrics: [
      { value: 'aqi', label: 'AQI 指数' },
      { value: 'pm25', label: 'PM2.5' },
      { value: 'pm10', label: 'PM10' },
      { value: 'no2', label: '二氧化氮 NO₂' },
      { value: 'so2', label: '二氧化硫 SO₂' },
      { value: 'co', label: '一氧化碳 CO' },
      { value: 'o3', label: '臭氧 O₃' },
    ],
  },
  {
    label: '天气要素',
    metrics: [
      { value: 'max_temp', label: '最高温' },
      { value: 'min_temp', label: '最低温' },
      { value: 'avg_temp', label: '平均气温' },
      { value: 'humidity', label: '相对湿度' },
      { value: 'precipitation', label: '累计降雨量' },
      { value: 'rainy_days', label: '降雨日数' },
      { value: 'wind_speed', label: '平均风速' },
      { value: 'pressure', label: '平均气压' },
    ],
  },
  {
    label: '行业指数',
    metrics: [
      { value: 'agriculture_index', label: '农业气象指数' },
      { value: 'aviation_index', label: '航空适宜指数' },
      { value: 'disaster_risk_index', label: '灾害风险指数' },
    ],
  },
]

export const RANK_METRICS = RANK_METRIC_GROUPS.flatMap(g =>
  g.metrics.map(m => ({ ...m, label: `${g.label} · ${m.label}` }))
)

/** 三大类下拉框主题色（分类选择器用） */
export const RANK_CATEGORY_THEME = {
  空气质量: { border: 'rgba(52,211,153,0.45)', bg: 'rgba(18,72,62,0.58)', accent: '#6ee7b7' },
  天气要素: { border: 'rgba(56,189,248,0.48)', bg: 'rgba(24,58,92,0.62)', accent: '#7dd3fc' },
  行业指数: { border: 'rgba(196,181,253,0.45)', bg: 'rgba(48,40,96,0.58)', accent: '#d8b4fe' },
}

const METRIC_SOURCE = {
  aqi: 'air', pm25: 'air', pm10: 'air', no2: 'air', so2: 'air', co: 'air', o3: 'air',
  max_temp: 'weather', min_temp: 'weather', avg_temp: 'weather', humidity: 'weather',
  precipitation: 'weather', rainy_days: 'weather', wind_speed: 'weather', pressure: 'weather',
  agriculture_index: 'industry', aviation_index: 'industry', disaster_risk_index: 'industry',
}

const CATEGORY_SOURCE = {
  空气质量: 'air',
  天气要素: 'weather',
  行业指数: 'industry',
}

/** 排名指标对应的数据源（用于月份选择器「有数据」标记） */
export function getMetricDataSource(metric) {
  return METRIC_SOURCE[metric] || 'all'
}

export function getCategoryDataSource(category) {
  return CATEGORY_SOURCE[category] || 'all'
}
