import * as echarts from 'echarts'

const CHINA_GEO_URL = 'https://geo.datav.aliyun.com/areas_v3/bound/100000_full.json'

let loadPromise = null

/** 注册 ECharts 中国地图（全局缓存，避免重复请求） */
export async function registerChinaMap() {
  if (echarts.getMap('china')) return true

  if (!loadPromise) {
    loadPromise = (async () => {
      try {
        const res = await fetch(CHINA_GEO_URL)
        if (!res.ok) throw new Error(`HTTP ${res.status}`)
        const geo = await res.json()
        echarts.registerMap('china', geo)
        return true
      } catch (e) {
        console.error('中国地图 GeoJSON 加载失败:', e)
        echarts.registerMap('china', { type: 'FeatureCollection', features: [] })
        return false
      }
    })()
  }

  return loadPromise
}
