import { shallowRef, ref } from 'vue'
import axios from 'axios'

const catalog = shallowRef(null)
const loading = ref(false)

export function useMonthCatalog() {
  const load = async (force = false) => {
    if (catalog.value && !force) return catalog.value
    loading.value = true
    try {
      const res = await axios.get('/api/data/available-months')
      if (res.data.status === 'success') {
        catalog.value = {
          all: res.data.data || [],
          bySource: res.data.by_source || {},
        }
      }
    } catch (e) {
      console.error(e)
    } finally {
      loading.value = false
    }
    return catalog.value
  }

  const monthsFor = (source = 'all') => {
    if (!catalog.value) return []
    if (source === 'all') return catalog.value.all
    return catalog.value.bySource[source] || catalog.value.all
  }

  return { catalog, loading, load, monthsFor }
}
