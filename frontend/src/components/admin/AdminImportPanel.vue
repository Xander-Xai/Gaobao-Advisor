<template>
  <section class="space-y-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm" data-testid="import-panel">
    <header>
      <h2 class="text-base font-semibold">招生数据写入 · Java Catalog</h2>
      <p class="text-xs text-slate-600">
        导入 → 质检 → 审核 → 事务发布。数据在发布前对查询不可见；发布是单事务并带幂等键与乐观并发。
        仅使用合成演示数据。Java 写入域使用独立的运营令牌，与 Python 工作台登录令牌不同。
      </p>
    </header>
    <label class="block text-xs">
      Java 写入域运营令牌（仅本地测试/演示，保存在内存中，不写入存储）
      <input
        v-model="javaToken"
        data-testid="import-token"
        type="password"
        autocomplete="off"
        class="mt-1 w-full rounded border p-2 font-mono text-xs"
      />
    </label>
    <label class="block text-xs">
      导入批次 JSON（SYNTHETIC_DEMO）
      <textarea
        v-model="payloadText"
        data-testid="import-payload"
        rows="10"
        class="mt-1 w-full rounded border p-2 font-mono text-xs"
      />
    </label>
    <div class="flex flex-wrap gap-2">
      <button
        type="button"
        data-testid="import-create"
        :disabled="busy || !javaToken"
        class="rounded bg-slate-900 px-3 py-2 text-xs text-white disabled:opacity-50"
        @click="create"
      >
        创建并暂存
      </button>
      <button
        type="button"
        data-testid="import-refresh"
        :disabled="busy || !javaToken"
        class="rounded border px-3 py-2 text-xs disabled:opacity-50"
        @click="refreshList"
      >
        刷新批次
      </button>
    </div>
    <p v-if="error" role="alert" data-testid="import-error" class="text-sm text-red-700">{{ error }}</p>

    <div v-if="batches.length" class="space-y-1">
      <h3 class="text-sm font-medium">最近批次</h3>
      <button
        v-for="b in batches"
        :key="b.id"
        type="button"
        class="w-full rounded bg-slate-50 p-2 text-left text-xs hover:bg-slate-100"
        @click="openBatch(b.id)"
      >
        #{{ b.id }} · {{ b.state }} · valid {{ b.valid_count }}/{{ b.record_count }} · invalid {{ b.invalid_count }}
      </button>
    </div>

    <div v-if="detail" class="space-y-3 rounded border p-3" data-testid="import-detail">
      <p class="text-sm font-semibold">
        批次 #{{ detail.batch.id }} · 状态 {{ detail.batch.state }} · 版本 {{ detail.batch.version }}
      </p>
      <p class="text-xs text-slate-600">
        记录 {{ detail.batch.record_count }} · 有效 {{ detail.batch.valid_count }} · 无效 {{ detail.batch.invalid_count }}
        · 审核人 {{ detail.batch.approved_by || '—' }} · 发布人 {{ detail.batch.published_by || '—' }}
      </p>
      <div class="flex flex-wrap gap-2">
        <button type="button" data-testid="import-validate" :disabled="busy" class="rounded border px-3 py-2 text-xs" @click="validateBatch">质检</button>
        <button type="button" data-testid="import-approve" :disabled="busy" class="rounded border px-3 py-2 text-xs" @click="approveBatch">审核通过</button>
        <button type="button" data-testid="import-publish" :disabled="busy" class="rounded bg-slate-900 px-3 py-2 text-xs text-white" @click="publishBatch">发布</button>
      </div>
      <p v-if="publishOutcome" data-testid="import-outcome" class="text-xs text-emerald-700">
        已发布 {{ publishOutcome.published_records }} 条（新增 {{ publishOutcome.inserted_count }} / 更新 {{ publishOutcome.updated_count }}）
      </p>
      <ul class="max-h-64 space-y-1 overflow-auto text-xs">
        <li v-for="r in detail.records" :key="r.id" class="rounded bg-slate-50 p-2">
          #{{ r.row_no }} · {{ r.validation_status }} ·
          {{ r.school_id }} / {{ r.major_id ?? 'NULL' }} · {{ r.province }} {{ r.subject_type }} {{ r.year }}
          <span v-if="r.issues.length" class="text-red-700"> · {{ r.issues.map((i) => i.code).join(', ') }}</span>
        </li>
      </ul>
    </div>
  </section>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { AdminApiError, adminApi } from '../../api/admin'
import { readStoredPublishKey, storePublishKey } from '../../utils/importRequestId'
import type { ImportBatchDetail, ImportBatchView, PublishOutcome } from '../../types/admin'

const javaToken = ref('')
const payloadText = ref(
  JSON.stringify(
    {
      title: '示例合成招生导入',
      source_note: 'SYNTHETIC_DEMO',
      records: [
        {
          school_id: 1,
          major_id: 1,
          province: '示例省·甲',
          year: 2025,
          batch: '本科批',
          subject_type: '物理类',
          min_score: 526,
          avg_score: 561,
          max_score: 596,
          min_rank: 12350,
          plan_count: 50,
        },
      ],
    },
    null,
    2,
  ),
)
const busy = ref(false)
const error = ref('')
const batches = ref<ImportBatchView[]>([])
const detail = ref<ImportBatchDetail | null>(null)
const publishOutcome = ref<PublishOutcome | null>(null)
const createKey = ref<string | null>(null)
const publishKeys = new Map<number, string>()

function newKey(prefix: string): string {
  const value = globalThis.crypto?.randomUUID?.()
  return value ? `${prefix}-${value}` : `${prefix}-${Date.now().toString(16)}-${Math.random().toString(16).slice(2)}`
}

function ensureCreateKey(): string {
  if (!createKey.value) createKey.value = newKey('import-create')
  return createKey.value
}

function ensurePublishKey(batchId: number): string {
  let key = publishKeys.get(batchId)
  if (!key) {
    key = readStoredPublishKey(batchId) ?? newKey('import-publish')
    publishKeys.set(batchId, key)
  }
  storePublishKey(batchId, key)
  return key
}

watch(payloadText, () => {
  createKey.value = null
})

function fail(exc: unknown): void {
  error.value = exc instanceof AdminApiError ? `${exc.code} (${exc.status})` : String(exc)
}

async function create(): Promise<void> {
  if (!javaToken.value) return
  busy.value = true
  error.value = ''
  publishOutcome.value = null
  try {
    const payload = JSON.parse(payloadText.value)
    detail.value = await adminApi.createImportBatch(payload, javaToken.value, ensureCreateKey())
    createKey.value = null
  } catch (exc) {
    fail(exc)
  } finally {
    busy.value = false
  }
}

async function refreshList(): Promise<void> {
  if (!javaToken.value) return
  busy.value = true
  error.value = ''
  try {
    batches.value = await adminApi.listImportBatches(javaToken.value)
  } catch (exc) {
    fail(exc)
  } finally {
    busy.value = false
  }
}

async function openBatch(id: number): Promise<void> {
  busy.value = true
  error.value = ''
  try {
    const loaded = await adminApi.getImportBatch(id, javaToken.value)
    if (detail.value?.batch.id !== id) publishOutcome.value = null
    detail.value = loaded
  } catch (exc) {
    fail(exc)
  } finally {
    busy.value = false
  }
}

async function validateBatch(): Promise<void> {
  if (!detail.value) return
  busy.value = true
  error.value = ''
  try {
    detail.value = await adminApi.validateImportBatch(detail.value.batch.id, javaToken.value)
  } catch (exc) {
    fail(exc)
  } finally {
    busy.value = false
  }
}

async function approveBatch(): Promise<void> {
  if (!detail.value) return
  busy.value = true
  error.value = ''
  try {
    detail.value = await adminApi.approveImportBatch(detail.value.batch.id, javaToken.value)
  } catch (exc) {
    fail(exc)
  } finally {
    busy.value = false
  }
}

async function publishBatch(): Promise<void> {
  if (!detail.value) return
  const batchId = detail.value.batch.id
  busy.value = true
  error.value = ''
  try {
    publishOutcome.value = await adminApi.publishImportBatch(batchId, javaToken.value, ensurePublishKey(batchId))
    detail.value = await adminApi.getImportBatch(batchId, javaToken.value)
  } catch (exc) {
    fail(exc)
  } finally {
    busy.value = false
  }
}
</script>
