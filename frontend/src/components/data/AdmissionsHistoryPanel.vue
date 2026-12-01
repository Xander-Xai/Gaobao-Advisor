<template>
  <section
    aria-label="招生历史查询"
    data-testid="admissions-history-panel"
    class="mt-4 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200"
  >
    <div class="flex flex-wrap items-start justify-between gap-2">
      <div>
        <h2 class="text-sm font-semibold text-slate-800">招生历史查询</h2>
        <p class="mt-1 text-xs text-slate-400">
          经 Gateway 转发至 Java Catalog 的确定性只读查询；按省份、年份和科类筛选，不生成录取建议。
        </p>
      </div>
      <span class="rounded-full bg-slate-100 px-2.5 py-1 text-[11px] text-slate-500">Java Catalog</span>
    </div>

    <form class="mt-3 grid gap-3 md:grid-cols-4" @submit.prevent="search">
      <label class="text-xs font-medium text-slate-500">
        省份
        <select
          v-model="form.province"
          data-testid="admissions-province"
          class="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="">请选择</option>
          <option v-for="item in provinces" :key="item" :value="item">{{ item }}</option>
        </select>
      </label>
      <label class="text-xs font-medium text-slate-500">
        年份
        <select
          v-model="form.year"
          data-testid="admissions-year"
          class="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="">全部</option>
          <option v-for="item in years" :key="item" :value="String(item)">{{ item }}</option>
        </select>
      </label>
      <label class="text-xs font-medium text-slate-500">
        科类
        <select
          v-model="form.subjectType"
          data-testid="admissions-subject"
          class="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="">全部</option>
          <option v-for="item in subjectTypes" :key="item" :value="item">{{ item }}</option>
        </select>
      </label>
      <div class="flex items-end">
        <button
          type="submit"
          data-testid="admissions-submit"
          :disabled="loading"
          class="w-full rounded-xl bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
        >
          {{ loading ? '查询中…' : '查询' }}
        </button>
      </div>
    </form>

    <p v-if="error" role="alert" class="mt-3 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">
      {{ error }}
    </p>
    <p v-else-if="searched && !loading && items.length === 0" class="mt-3 text-sm text-slate-500">
      当前条件下没有匹配的招生历史记录。
    </p>

    <div v-if="items.length" class="mt-3 overflow-x-auto">
      <div class="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
        <span>共 {{ total }} 条，已展示 {{ items.length }} 条</span>
        <span v-if="items.some(item => item.synthetic)">含 SYNTHETIC_DEMO 合成演示记录</span>
      </div>
      <table class="w-full min-w-[640px] text-left text-sm">
        <thead class="text-xs text-slate-400">
          <tr>
            <th class="py-2 pr-3 font-medium">院校</th>
            <th class="py-2 pr-3 font-medium">专业</th>
            <th class="py-2 pr-3 font-medium">年份</th>
            <th class="py-2 pr-3 font-medium">科类</th>
            <th class="py-2 pr-3 font-medium">最低分</th>
            <th class="py-2 pr-3 font-medium">最低位次</th>
            <th class="py-2 font-medium">来源</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-100">
          <tr v-for="item in items" :key="item.id">
            <td class="py-2 pr-3 text-slate-700">{{ item.school_name }}</td>
            <td class="py-2 pr-3 text-slate-500">{{ item.major_name || '院校线' }}</td>
            <td class="py-2 pr-3 text-slate-500">{{ item.year }}</td>
            <td class="py-2 pr-3 text-slate-500">{{ item.subject_type }}</td>
            <td class="py-2 pr-3 text-slate-500">{{ item.min_score ?? '—' }}</td>
            <td class="py-2 pr-3 text-slate-500">{{ item.min_rank ?? '—' }}</td>
            <td class="py-2 text-slate-400">
              {{ item.synthetic ? '合成演示' : (item.data_source_note || '未标注') }}
            </td>
          </tr>
        </tbody>
      </table>
      <button
        v-if="hasMore"
        type="button"
        data-testid="admissions-more"
        :disabled="loading"
        class="mt-3 rounded-xl border border-slate-300 px-3 py-1.5 text-xs text-slate-600 hover:bg-slate-50 disabled:opacity-50"
        @click="search({ append: true })"
      >
        加载更多
      </button>
    </div>
  </section>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { dataAPI } from '../../api/client'
import { useDataCatalogStore } from '../../stores/dataCatalog'

const store = useDataCatalogStore()
const form = reactive({ province: '', year: '', subjectType: '' })
const items = ref([])
const total = ref(0)
const nextCursor = ref(null)
const hasMore = ref(false)
const loading = ref(false)
const error = ref('')
const searched = ref(false)

const provinces = computed(() => store.filterOptions?.provinces || [])
const years = computed(() => store.filterOptions?.years || [])
const subjectTypes = computed(() => store.filterOptions?.subject_types || [])

async function search({ append = false } = {}) {
  if (!form.province) {
    error.value = '请先选择省份，再查询招生历史。'
    return
  }
  loading.value = true
  error.value = ''
  const cursor = append ? nextCursor.value : null
  const { data, error: requestError } = await dataAPI.admissionsHistory({
    province: form.province,
    year: form.year || undefined,
    subjectType: form.subjectType || undefined,
    limit: 20,
    cursor,
  })
  if (requestError) {
    error.value = requestError.message || '招生历史查询失败'
    if (!append) {
      items.value = []
      total.value = 0
      nextCursor.value = null
      hasMore.value = false
    }
  } else {
    const page = data.items || []
    items.value = append ? [...items.value, ...page] : page
    total.value = Number(data.total ?? items.value.length)
    nextCursor.value = data.next_cursor ?? null
    hasMore.value = Boolean(data.has_more)
    searched.value = true
  }
  loading.value = false
}
</script>
