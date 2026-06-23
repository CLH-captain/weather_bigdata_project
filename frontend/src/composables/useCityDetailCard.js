export const fmtMapNum = (v, unit = '', digits = 1) => {
  if (v == null || v === '') return '-'
  const n = Number(v)
  if (Number.isNaN(n)) return String(v)
  const s = digits === 0 ? String(Math.round(n)) : n.toFixed(digits).replace(/\.0$/, '')
  return `${s}${unit}`
}

export const getWxIcon = (wx) => {
  if (!wx) return '🌡️'
  if (wx.includes('暴')) return '🌊'
  if (wx.includes('雷')) return '⛈️'
  if (wx.includes('大雨') || wx.includes('中雨')) return '🌧️'
  if (wx.includes('小雨') || wx.includes('雨')) return '🌦️'
  if (wx.includes('雪')) return '❄️'
  if (wx.includes('晴')) return '☀️'
  if (wx.includes('多云')) return '⛅'
  if (wx.includes('阴')) return '☁️'
  if (wx.includes('雾') || wx.includes('霾')) return '🌫️'
  return '🌡️'
}

export const aqiColor = (aqi) => {
  if (!aqi) return '#94a3b8'
  if (aqi <= 50) return '#10b981'
  if (aqi <= 100) return '#06b6d4'
  if (aqi <= 150) return '#f59e0b'
  if (aqi <= 200) return '#f97316'
  return '#ef4444'
}

export const dayMaxTemp = (c) => c?.max_temp ?? c?.temp ?? null
export const dayMinTemp = (c) => c?.min_temp ?? c?.temp ?? null

export const buildWeatherItems = (latest, live) => {
  if (!latest && !live) return []
  const l = latest || {}
  const rt = live || {}

  const currentTemp = rt.temp ?? l.avg_temp ?? (
    l.max_temp != null && l.min_temp != null
      ? (Number(l.max_temp) + Number(l.min_temp)) / 2
      : l.max_temp ?? l.min_temp ?? null
  )
  const src = { ...l, ...rt }
  const maxTemp = dayMaxTemp(src)
  const minTemp = dayMinTemp(src)

  const windKmh = rt.wind_speed != null
    ? rt.wind_speed
    : (l.wind_speed_ms != null ? Number(l.wind_speed_ms) * 3.6 : null)

  const items = []
  if (currentTemp != null) {
    items.push({
      icon: '🌡️',
      label: rt.temp != null ? '当前温度' : '日均温',
      value: fmtMapNum(currentTemp, '°C'),
      color: '#f97316',
    })
  }
  if (maxTemp != null) {
    items.push({
      icon: '🌡️',
      label: '最高温',
      value: fmtMapNum(maxTemp, '°C'),
      color: '#ef4444',
    })
  }
  if (minTemp != null) {
    items.push({
      icon: '🌡️',
      label: '最低温',
      value: fmtMapNum(minTemp, '°C'),
      color: '#3b82f6',
    })
  }
  items.push(
    { icon: '🌡️', label: '体感', value: fmtMapNum(rt.feels_like, '°C'), color: '#fb923c' },
    { icon: '💧', label: '湿度', value: fmtMapNum(l.humidity ?? rt.humidity, '%'), color: '#10b981' },
    { icon: '🌧️', label: '降水量', value: fmtMapNum(l.precipitation ?? rt.precip, 'mm'), color: '#06b6d4' },
    { icon: '🌪️', label: '风向', value: rt.wind_dir || l.wind_direction || '-', color: '#f59e0b' },
    { icon: '💨', label: '风速', value: fmtMapNum(windKmh, ' km/h'), color: '#14b8a6' },
    { icon: '🌀', label: '风力等级', value: rt.wind_scale || l.wind_level || '-', color: '#a78bfa' },
    { icon: '📊', label: '气压', value: fmtMapNum(l.pressure_hpa ?? rt.pressure, ' hPa', 0), color: '#6366f1' },
    { icon: '👁️', label: '能见度', value: rt.vis != null && rt.vis !== '' ? `${rt.vis}km` : '-', color: '#94a3b8' },
  )
  return items
}

export const buildAirItems = (latest) => {
  if (!latest) return []
  return [
    { icon: '💨', label: 'PM2.5', value: fmtMapNum(latest.pm25, ' μg/m³'), color: '#ec4899' },
    { icon: '💨', label: 'PM10', value: fmtMapNum(latest.pm10, ' μg/m³'), color: '#f472b6' },
    { icon: '🏭', label: 'NO₂', value: fmtMapNum(latest.no2, ' μg/m³'), color: '#fb923c' },
    { icon: '🏭', label: 'SO₂', value: fmtMapNum(latest.so2, ' μg/m³'), color: '#fbbf24' },
    { icon: '🏭', label: 'CO', value: fmtMapNum(latest.co, ' mg/m³', 2), color: '#a3a3a3' },
    { icon: '☀️', label: 'O₃', value: fmtMapNum(latest.o3, ' μg/m³'), color: '#22d3ee' },
  ]
}

export const hasAirData = (latest) => {
  if (!latest) return false
  return [latest.aqi, latest.pm25, latest.pm10, latest.no2, latest.so2, latest.co, latest.o3]
    .some(v => v != null && v !== '')
}
