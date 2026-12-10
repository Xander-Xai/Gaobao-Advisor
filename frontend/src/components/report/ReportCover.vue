<template>
  <div class="cover-container">
    <img v-if="coverUrl" :src="coverUrl" alt="金榜题名封面" class="cover-image" />
    <div v-else class="cover-placeholder"><p>{{ failed ? '封面加载失败' : '封面加载中...' }}</p></div>
  </div>
</template>

<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'

const props = defineProps({
  reportId: { type: String, required: true },
  // Bearer session token; the SVG endpoint is owner-authenticated, and an
  // <img src> cannot attach an Authorization header, so we fetch it as a blob.
  sessionToken: { type: String, default: null },
})
const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api/v1'
const coverUrl = ref('')
const failed = ref(false)
let objectUrl = ''

function revoke() {
  if (objectUrl) {
    URL.revokeObjectURL(objectUrl)
    objectUrl = ''
  }
}

async function load() {
  revoke()
  coverUrl.value = ''
  failed.value = false
  if (!props.sessionToken) {
    failed.value = true
    return
  }
  try {
    const response = await fetch(`${API_BASE}/report/${encodeURIComponent(props.reportId)}/cover.svg`, {
      headers: { Authorization: `Bearer ${props.sessionToken}` },
    })
    if (!response.ok) throw new Error(`HTTP ${response.status}`)
    const blob = await response.blob()
    objectUrl = URL.createObjectURL(blob)
    coverUrl.value = objectUrl
  } catch {
    failed.value = true
  }
}

watch(() => [props.reportId, props.sessionToken], load, { immediate: true })
onBeforeUnmount(revoke)
</script>

<style scoped>
.cover-container { display: flex; justify-content: center; padding: 20px; background: linear-gradient(135deg, #FFF8DC 0%, #FAEBD7 100%); }
.cover-image { max-width: 100%; height: auto; border-radius: 12px; box-shadow: 0 8px 30px rgba(0, 0, 0, 0.15); }
.cover-placeholder { width: 800px; height: 500px; display: flex; align-items: center; justify-content: center; background: linear-gradient(135deg, #FFD700 0%, #FFA500 100%); border-radius: 12px; color: #8B0000; font-size: 24px; }
</style>
