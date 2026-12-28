<template>
  <div class="bg-white p-4 overflow-y-auto">
    <h3 class="text-sm font-semibold text-gray-500 uppercase mb-3">用户画像</h3>
    <div v-if="Object.keys(chat.slots).length" class="space-y-2">
      <div v-for="(v, k) in chat.slots" :key="k" class="flex justify-between text-sm" v-show="v">
        <span class="text-gray-500">{{ k }}</span>
        <span class="font-medium">{{ v }}</span>
      </div>
    </div>
    <p v-else class="text-sm text-gray-400">对话后将显示用户画像</p>
    <div class="mt-4 space-y-2">
      <button
        v-if="canGenerateReport"
        type="button"
        data-testid="generate-report"
        :disabled="generating"
        class="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm text-gray-600 hover:border-blue-200 hover:bg-blue-50 hover:text-blue-700 disabled:opacity-50"
        @click="generateReport"
      >{{ generating ? '报告生成中...' : '生成报告' }}</button>
      <p v-if="reportError" role="alert" class="text-xs text-red-500">{{ reportError }}</p>
    </div>
    <UserMemoryPanel />
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import UserMemoryPanel from './UserMemoryPanel.vue'
import { useChatStore } from '../../stores/chat'
import { useReportStore } from '../../stores/report'
const chat = useChatStore()
const reportStore = useReportStore()
const router = useRouter()
const generating = ref(false)
const reportError = ref('')
const canGenerateReport = computed(() => Boolean(chat.currentSessionId && chat.sessionToken))

async function generateReport() {
  if (!canGenerateReport.value || generating.value) return
  generating.value = true
  reportError.value = ''
  try {
    const result = await reportStore.generateReport(chat.currentSessionId, '', chat.sessionToken)
    const reportId = result?.report_id || result?.id
    if (reportId) await router?.push({ name: 'report', params: { id: reportId } })
  } catch (err) {
    reportError.value = err instanceof Error ? err.message : '生成报告失败'
  } finally {
    generating.value = false
  }
}
</script>
