<template>
  <div class="rt-screen">
    <header class="rt-header">
      <router-link to="/dashboard" class="rt-back">← 返回大屏</router-link>
      <div class="rt-title"><span class="rt-dot-live"></span>全国实时气象大屏<span class="rt-time">{{ currentTime }}</span></div>
      <div class="rt-actions"><span class="rt-update">更新于 {{ lastUpdate || '加载中...' }}</span><button @click="loadData" class="rt-refresh">⟳ 刷新</button></div>
    </header>
    <div class="rt-body">
      <aside class="rt-left">
        <div class="rank-panel" v-for="rank in rankings" :key="rank.title">
          <div class="rank-hd">{{ rank.title }}</div>
          <div class="rank-list">
            <div v-for="(c,i) in rank.data" :key="c.city" class="rank-row" @click="selectCity(c)">
              <span class="rank-no" :class="'no'+i">{{ i+1 }}</span>
              <span class="rank-city">{{ c.city }}</span>
              <span class="rank-val" :style="{color:rank.color}">{{ rank.fmt(c) }}</span>
              <span class="rank-wx">{{ rank.wxFmt ? rank.wxFmt(c) : c.weather_text }}</span>
            </div>
          </div>
        </div>
      </aside>
      <div class="rt-center">
        <div class="layer-tabs">
          <button v-for="l in layers" :key="l.key" :class="{active:activeLayer===l.key}"
            @click="switchLayer(l.key)" :style="activeLayer===l.key?{borderColor:l.color,color:l.color,background:'rgba(0,0,0,0.4)'}:{}"
          >{{ l.label }}</button>
        </div>
        <div ref="mapEl" class="rt-map"></div>
        <div class="legend">
          <div class="legend-title">{{ activeLayerInfo.label }}</div>
          <div class="legend-bar"><span>{{ activeLayerInfo.min }}</span><div class="legend-gradient" :style="{background:activeLayerInfo.gradient}"></div><span>{{ activeLayerInfo.max }}</span></div>
        </div>
        <transition name="fade">
          <div v-if="cityDetailLoading || cityDetail" class="hover-card">
            <CityDetailCard
              :city="cityDetail?.city || ''"
              :date-label="cityDetail?.latest?.date || snapshotDate || ''"
              :latest="cityDetail?.latest"
              :live="cityDetail?.live"
              :loading="cityDetailLoading"
              @close="closeCityDetail"
              @query="goQuery"
              @analyze="goWeather"
            />
          </div>
        </transition>
      </div>
      <aside class="rt-right">
        <div class="rt-right-hd">城市实况 <span class="rt-count">{{ allCities.length }}个城市</span></div>
        <div class="city-cards">
          <div v-for="c in allCities" :key="c.city" class="city-card" :class="{selected:cityDetail?.city===c.city}" @click="selectCity(c)">
            <div class="cc-top"><span class="cc-city">{{ c.city }}</span><span class="cc-temp" :style="{color:tempColor(c.temp)}">{{ c.temp }}°C</span></div>
            <div class="cc-mid">{{ c.weather_text }}</div>
            <div class="cc-bot"><span>湿度{{ c.humidity }}%</span><span>风速{{ c.wind_scale }}</span><span>能见度{{ c.vis }}km</span></div>
          </div>
        </div>
      </aside>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import axios from 'axios'
import * as echarts from 'echarts'
import { CITY_COORDS } from '../constants/cityCoords'
import { registerChinaMap } from '../utils/chinaGeo'
import CityDetailCard from '../components/CityDetailCard.vue'
import { dayMaxTemp, dayMinTemp } from '../composables/useCityDetailCard'

const router = useRouter()
const mapEl = ref(null)
const allCities = ref([])
const cityDetail = ref(null)
const cityDetailLoading = ref(false)
const snapshotDate = ref('')
const activeLayer = ref('temp')
const currentTime = ref('')
const lastUpdate = ref('')
let mapInstance = null, clockTimer = null, refreshTimer = null

const layers = [
  {key:'temp',label:'\u5b9e\u65f6\u6e29\u5ea6',color:'#f97316',gradient:'linear-gradient(90deg,#1e3a8a,#3b82f6,#06b6d4,#10b981,#f59e0b,#ef4444)',min:'-10\u00b0C',max:'40\u00b0C'},
  {key:'humidity',label:'\u76f8\u5bf9\u6e7f\u5ea6',color:'#06b6d4',gradient:'linear-gradient(90deg,#fef3c7,#34d399,#06b6d4,#1e3a5f)',min:'0%',max:'100%'},
  {key:'wind',label:'\u98ce\u901f',color:'#10b981',gradient:'linear-gradient(90deg,#d1fae5,#10b981,#065f46)',min:'0',max:'60km/h'},
  {key:'pressure',label:'\u6c14\u538b',color:'#8b5cf6',gradient:'linear-gradient(90deg,#ede9fe,#8b5cf6,#2e1065)',min:'980hPa',max:'1025hPa'},
]
const activeLayerInfo = computed(() => layers.find(l => l.key===activeLayer.value))
const rankings = computed(() => [
  { title: '最高温 TOP5', color: '#ef4444', data: [...allCities.value].sort((a, b) => dayMaxTemp(b) - dayMaxTemp(a)).slice(0, 5), fmt: c => dayMaxTemp(c) + '°C' },
  { title: '最低温 TOP5', color: '#3b82f6', data: [...allCities.value].sort((a, b) => dayMinTemp(a) - dayMinTemp(b)).slice(0, 5), fmt: c => dayMinTemp(c) + '°C' },
  { title: '最高湿度 TOP5', color: '#06b6d4', data: [...allCities.value].sort((a, b) => b.humidity - a.humidity).slice(0, 5), fmt: c => c.humidity + '%' },
  { title: '最大风速 TOP5', color: '#10b981', data: [...allCities.value].sort((a, b) => b.wind_speed - a.wind_speed).slice(0, 5), fmt: c => c.wind_speed + 'km/h' },
  {
    title: '最优 AQI TOP5',
    color: '#22c55e',
    data: [...allCities.value].filter(c => c.aqi != null && c.aqi !== '').sort((a, b) => a.aqi - b.aqi).slice(0, 5),
    fmt: c => c.aqi,
    wxFmt: c => c.air_quality || '-',
  },
])
const tempColor = t => t>=35?'#ef4444':t>=28?'#f97316':t>=20?'#f59e0b':t>=10?'#10b981':t>=0?'#06b6d4':'#3b82f6'
const layerValue = c => activeLayer.value==='temp'?c.temp:activeLayer.value==='humidity'?c.humidity:activeLayer.value==='wind'?c.wind_speed:(c.pressure||1000)-980
const layerColor = c => {
  if(activeLayer.value==='temp'){const t=c.temp;return t>=38?'#7f1d1d':t>=35?'#ef4444':t>=30?'#f97316':t>=25?'#f59e0b':t>=20?'#10b981':t>=10?'#06b6d4':t>=0?'#3b82f6':'#1e3a8a'}
  if(activeLayer.value==='humidity'){const h=c.humidity;return h>=90?'#1e3a5f':h>=70?'#06b6d4':h>=50?'#34d399':h>=30?'#fcd34d':'#fef3c7'}
  if(activeLayer.value==='wind'){const w=c.wind_speed;return w>=40?'#065f46':w>=25?'#10b981':w>=15?'#34d399':w>=8?'#a7f3d0':'#d1fae5'}
  const p=c.pressure||1000;return p>=1020?'#2e1065':p>=1010?'#8b5cf6':p>=1000?'#c4b5fd':'#ede9fe'
}
const updateMap = () => {
  if(!mapInstance||!allCities.value.length) return
  const lbl=activeLayer.value
  const data=allCities.value.map(c=>{
    const coord=CITY_COORDS[c.city];if(!coord)return null
    return{name:c.city,value:[...coord,layerValue(c)],itemStyle:{color:layerColor(c)},cityData:c}
  }).filter(Boolean)
  const seriesOpt = {
    type:'effectScatter', coordinateSystem:'geo', data,
    symbolSize:v=>Math.max(16,Math.min(36,Math.abs(v[2])*0.6+16)),
    rippleEffect:{brushType:'fill',scale:3.5,period:3},
    label:{show:true,formatter:p=>{const c=p.data.cityData;return lbl==='temp'?c.city+'\n'+c.temp+'\u00b0':lbl==='humidity'?c.city+'\n'+c.humidity+'%':lbl==='wind'?c.city+'\n'+c.wind_speed:c.city+'\n'+c.pressure},
      color:'#e2e8f0',fontSize:9,fontWeight:700,textShadowColor:'rgba(0,0,0,0.9)',textShadowBlur:6},
    emphasis:{scale:true},
  }
  if (!mapInstance._geoReady) {
    mapInstance.setOption({
      backgroundColor:'transparent',
      geo:{map:'china',roam:true,zoom:1.2,center:[104,35],scaleLimit:{min:0.6,max:5},label:{show:false},
        itemStyle:{areaColor:'rgba(6,182,212,0.04)',borderColor:'rgba(6,182,212,0.2)',borderWidth:0.6},
        emphasis:{itemStyle:{areaColor:'rgba(6,182,212,0.1)'},label:{show:false}}},
      series:[seriesOpt],
    })
    mapInstance._geoReady = true
  } else {
    mapInstance.setOption({ series:[seriesOpt] })
  }
}
const switchLayer = key => { activeLayer.value=key; updateMap() }
const closeCityDetail = () => { cityDetail.value=null; cityDetailLoading.value=false }
const selectCity = async (c) => {
  if (cityDetail.value?.city === c.city && !cityDetailLoading.value) {
    closeCityDetail()
    return
  }
  cityDetail.value = { city: c.city, latest: null, live: c }
  cityDetailLoading.value = true
  try {
    const res = await axios.get(`/api/data/city/detail?city=${encodeURIComponent(c.city)}`)
    if (res.data.status === 'success') {
      cityDetail.value = { city: c.city, ...res.data.data, live: c }
    }
  } catch (e) {
    console.error(e)
  } finally {
    cityDetailLoading.value = false
  }
}
const goQuery = type => { if(cityDetail.value?.city) router.push({path:'/query',query:{city:cityDetail.value.city,type}}) }
const goWeather = () => { if(cityDetail.value?.city) router.push({path:'/weather',query:{city:cityDetail.value.city}}) }
const loadData = async () => {
  try {
    const res = await axios.get('/api/realtime/now')
    if(res.data.status==='success'){
      allCities.value=res.data.data
      snapshotDate.value=res.data.snapshot_date || ''
      lastUpdate.value=res.data.snapshot_date ? `${res.data.snapshot_date} ` : res.data.server_time
      updateMap()
    }
  } catch(e) {
    if(!allCities.value.length){
      allCities.value=[{city:'\u5317\u4eac',temp:18,feels_like:16,humidity:45,wind_dir:'\u5317\u98ce',wind_scale:'3',wind_speed:12,pressure:1012,vis:15,weather_text:'\u6674',updated_at:'--'},{city:'\u4e0a\u6d77',temp:22,feels_like:21,humidity:68,wind_dir:'\u4e1c\u98ce',wind_scale:'2',wind_speed:8,pressure:1008,vis:12,weather_text:'\u591a\u4e91',updated_at:'--'}]
      lastUpdate.value='\u540e\u7aef\u672a\u542f\u52a8';updateMap()
    }
  }
}
const initMap = async () => {
  await registerChinaMap()
  if(!mapEl.value) return
  if (mapInstance) {
    mapInstance.dispose()
    mapInstance = null
  }
  mapInstance = echarts.init(mapEl.value)
  mapInstance._geoReady = false
  mapInstance.on('click', p => { if(p.seriesType==='effectScatter') selectCity(p.data.cityData) })
  new ResizeObserver(() => { if (mapInstance && !mapInstance.isDisposed()) mapInstance.resize() }).observe(mapEl.value)
  await loadData()
  setTimeout(() => mapInstance?.resize(), 100)
  setTimeout(() => mapInstance?.resize(), 500)
}
onMounted(async () => {
  currentTime.value=new Date().toLocaleTimeString('zh-CN')
  clockTimer=setInterval(()=>{currentTime.value=new Date().toLocaleTimeString('zh-CN')},1000)
  await nextTick()
  setTimeout(initMap, 200)
  refreshTimer=setInterval(loadData,60000)
})
onUnmounted(()=>{clearInterval(clockTimer);clearInterval(refreshTimer);mapInstance?.dispose()})
</script>
<style scoped>
*{margin:0;padding:0;box-sizing:border-box}
.rt-screen{width:100vw;height:100vh;background:#020917;color:#e2e8f0;display:flex;flex-direction:column;overflow:hidden;font-family:'Segoe UI',system-ui,sans-serif}
.rt-header{display:flex;align-items:center;justify-content:space-between;padding:0 1.5rem;height:52px;background:rgba(2,9,23,0.95);border-bottom:1px solid rgba(6,182,212,0.2);flex-shrink:0}
.rt-back{color:#06b6d4;text-decoration:none;font-size:.85rem;font-weight:600}
.rt-back:hover{color:#a5f3fc}
.rt-title{display:flex;align-items:center;gap:.6rem;font-size:1.1rem;font-weight:700;background:linear-gradient(135deg,#06b6d4,#8b5cf6);-webkit-background-clip:text;-webkit-text-fill-color:transparent;background-clip:text}
.rt-dot-live{width:.55rem;height:.55rem;border-radius:50%;background:#10b981;box-shadow:0 0 8px #10b981;animation:blink 1.5s infinite;flex-shrink:0}
@keyframes blink{0%,100%{opacity:1}50%{opacity:.3}}
.rt-time{font-size:.8rem;color:#64748b;-webkit-text-fill-color:#64748b}
.rt-actions{display:flex;align-items:center;gap:.75rem}
.rt-update{font-size:.72rem;color:#475569}
.rt-refresh{padding:.3rem .7rem;background:rgba(6,182,212,0.1);border:1px solid rgba(6,182,212,0.25);border-radius:.35rem;color:#06b6d4;font-size:.9rem;cursor:pointer;transition:all .2s}
.rt-refresh:hover{background:rgba(6,182,212,0.25)}
.rt-body{flex:1;display:grid;grid-template-columns:210px 1fr 195px;overflow:hidden;min-height:0}
.rt-left{display:flex;flex-direction:column;gap:.5rem;padding:.6rem;overflow-y:auto;background:rgba(2,9,23,0.6);border-right:1px solid rgba(6,182,212,0.1)}
.rt-right{display:flex;flex-direction:column;padding:.6rem;overflow:hidden;background:rgba(2,9,23,0.6);border-left:1px solid rgba(6,182,212,0.1)}
.rt-right-hd{font-size:.78rem;font-weight:700;color:#94a3b8;margin-bottom:.5rem;display:flex;justify-content:space-between;align-items:center;flex-shrink:0}
.rt-count{font-size:.65rem;color:#475569}
.rank-panel{background:rgba(15,23,42,0.8);border:1px solid rgba(6,182,212,0.12);border-radius:.55rem;padding:.55rem}
.rank-hd{font-size:.7rem;font-weight:700;color:#94a3b8;margin-bottom:.35rem}
.rank-list{display:flex;flex-direction:column;gap:.2rem}
.rank-row{display:flex;align-items:center;gap:.3rem;padding:.22rem .3rem;border-radius:.3rem;cursor:pointer;font-size:.72rem;transition:background .2s}
.rank-row:hover{background:rgba(6,182,212,0.08)}
.rank-no{width:1.1rem;height:1.1rem;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:.6rem;font-weight:700;flex-shrink:0;background:rgba(100,116,139,0.3);color:#94a3b8}
.no0{background:rgba(251,191,36,0.3);color:#fbbf24}.no1{background:rgba(156,163,175,0.3);color:#9ca3af}.no2{background:rgba(180,83,9,0.3);color:#b45309}
.rank-city{flex:1;font-weight:600}.rank-val{font-weight:700;font-size:.75rem}
.rank-wx{font-size:.62rem;color:#475569;flex-shrink:0;max-width:3rem;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.rt-center{position:relative;display:flex;flex-direction:column;overflow:hidden;min-height:0}
.layer-tabs{display:flex;gap:.4rem;padding:.6rem .6rem 0;flex-shrink:0}
.layer-tabs button{padding:.3rem .65rem;background:rgba(15,23,42,0.8);border:1px solid rgba(255,255,255,0.08);border-radius:.4rem;color:#64748b;font-size:.75rem;cursor:pointer;transition:all .25s}
.layer-tabs button:hover{color:#94a3b8}.layer-tabs button.active{font-weight:700}
.rt-map{flex:1;min-height:280px;width:100%;height:100%}
.legend{position:absolute;bottom:.75rem;left:50%;transform:translateX(-50%);background:rgba(2,9,23,0.85);border:1px solid rgba(6,182,212,0.2);border-radius:.5rem;padding:.4rem .75rem;display:flex;align-items:center;gap:.6rem;z-index:5}
.legend-title{font-size:.7rem;color:#94a3b8;white-space:nowrap}
.legend-bar{display:flex;align-items:center;gap:.4rem;font-size:.65rem;color:#64748b}
.legend-gradient{width:100px;height:.4rem;border-radius:.2rem}
.hover-card{position:absolute;top:3.5rem;right:.75rem;width:280px;max-height:calc(100% - 4.5rem);overflow-y:auto;background:rgba(2,9,23,0.95);border:1px solid rgba(6,182,212,0.3);border-radius:.65rem;padding:.75rem;z-index:10;box-shadow:0 8px 32px rgba(0,0,0,0.5)}
.fade-enter-active,.fade-leave-active{transition:opacity .2s}.fade-enter-from,.fade-leave-to{opacity:0}
.city-cards{flex:1;overflow-y:auto;display:flex;flex-direction:column;gap:.35rem}
.city-card{padding:.5rem .6rem;background:rgba(15,23,42,0.75);border:1px solid rgba(255,255,255,0.06);border-radius:.5rem;cursor:pointer;transition:all .2s;flex-shrink:0}
.city-card:hover{border-color:rgba(6,182,212,0.3)}.city-card.selected{border-color:rgba(6,182,212,0.5);background:rgba(6,182,212,0.08)}
.cc-top{display:flex;justify-content:space-between;align-items:center;margin-bottom:.15rem}
.cc-city{font-size:.78rem;font-weight:700}.cc-temp{font-size:.85rem;font-weight:800}
.cc-mid{font-size:.68rem;color:#64748b;margin-bottom:.2rem}
.cc-bot{display:flex;gap:.4rem;font-size:.62rem;color:#475569}
</style>