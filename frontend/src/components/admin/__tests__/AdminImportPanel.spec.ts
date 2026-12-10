import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import { AdminApiError, adminApi } from '../../../api/admin'
import { clearStoredPublishKeys } from '../../../utils/importRequestId'
import type { ImportBatchDetail, ImportBatchView, PublishOutcome } from '../../../types/admin'
import AdminImportPanel from '../AdminImportPanel.vue'

function batchView(id: number, overrides: Partial<ImportBatchView> = {}): ImportBatchView {
  return {
    id,
    title: `合成批次 ${id}`,
    source_note: 'SYNTHETIC_DEMO',
    state: 'APPROVED',
    version: 2,
    record_count: 1,
    valid_count: 1,
    invalid_count: 0,
    created_by: 'operator',
    validated_by: 'operator',
    approved_by: 'operator',
    rejected_by: null,
    published_by: null,
    reject_reason: null,
    created_at: '2026-12-09T10:00:00',
    updated_at: '2026-12-09T10:00:00',
    validated_at: '2026-12-09T10:00:00',
    approved_at: '2026-12-09T10:00:00',
    rejected_at: null,
    published_at: null,
    ...overrides,
  }
}

function detailOf(id: number, overrides: Partial<ImportBatchView> = {}): ImportBatchDetail {
  return { batch: batchView(id, overrides), records: [] }
}

function outcomeOf(id: number): PublishOutcome {
  return {
    batch_id: id,
    state: 'PUBLISHED',
    published_records: 1,
    inserted_count: 1,
    updated_count: 0,
  }
}

function networkError(): AdminApiError {
  return new AdminApiError('网络请求失败', { code: 'NETWORK_ERROR', status: 0 })
}

async function mountPanel(): Promise<VueWrapper> {
  const wrapper = mount(AdminImportPanel)
  await wrapper.find('[data-testid="import-token"]').setValue('java-token')
  return wrapper
}

function batchButton(wrapper: VueWrapper, id: number) {
  const button = wrapper.findAll('button').find((item) => item.text().startsWith(`#${id} `))
  if (!button) throw new Error(`batch ${id} not found`)
  return button
}

beforeEach(() => {
  vi.restoreAllMocks()
  sessionStorage.clear()
})

describe('AdminImportPanel idempotency', () => {
  it('reuses the create idempotency key across failed attempts', async () => {
    const create = vi.spyOn(adminApi, 'createImportBatch')
      .mockRejectedValueOnce(networkError())
      .mockRejectedValueOnce(networkError())
    const wrapper = await mountPanel()

    await wrapper.find('[data-testid="import-create"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="import-error"]').text()).toContain('NETWORK_ERROR')

    await wrapper.find('[data-testid="import-create"]').trigger('click')
    await flushPromises()
    expect(create).toHaveBeenCalledTimes(2)
    const firstKey = create.mock.calls[0][2]
    expect(firstKey).toBeTruthy()
    expect(create.mock.calls[1][2]).toBe(firstKey)
    expect(create.mock.calls[1][0]).toEqual(create.mock.calls[0][0])
  })

  it('rotates the create key after the payload is edited and after a successful create', async () => {
    const create = vi.spyOn(adminApi, 'createImportBatch')
      .mockRejectedValueOnce(networkError())
      .mockResolvedValueOnce(detailOf(1))
      .mockResolvedValueOnce(detailOf(2))
    const wrapper = await mountPanel()

    await wrapper.find('[data-testid="import-create"]').trigger('click')
    await flushPromises()
    const failedKey = create.mock.calls[0][2]

    await wrapper.find('[data-testid="import-payload"]').setValue(
      JSON.stringify({ title: '编辑后的合成导入', source_note: 'SYNTHETIC_DEMO', records: [] }, null, 2),
    )
    await wrapper.find('[data-testid="import-create"]').trigger('click')
    await flushPromises()
    const editedKey = create.mock.calls[1][2]
    expect(editedKey).not.toBe(failedKey)
    expect(wrapper.find('[data-testid="import-detail"]').exists()).toBe(true)

    await wrapper.find('[data-testid="import-create"]').trigger('click')
    await flushPromises()
    const afterSuccessKey = create.mock.calls[2][2]
    expect(afterSuccessKey).not.toBe(editedKey)
  })

  it('replays publish with the same X-Request-Id after a lost response', async () => {
    vi.spyOn(adminApi, 'listImportBatches').mockResolvedValue([batchView(1)])
    vi.spyOn(adminApi, 'getImportBatch').mockImplementation(async (id: number) => detailOf(id))
    const publish = vi.spyOn(adminApi, 'publishImportBatch')
      .mockRejectedValueOnce(networkError())
      .mockResolvedValue(outcomeOf(1))
    const wrapper = await mountPanel()

    await wrapper.find('[data-testid="import-refresh"]').trigger('click')
    await flushPromises()
    await batchButton(wrapper, 1).trigger('click')
    await flushPromises()

    await wrapper.find('[data-testid="import-publish"]').trigger('click')
    await flushPromises()
    expect(publish).toHaveBeenCalledTimes(1)
    const requestId = publish.mock.calls[0][2]
    expect(requestId).toBeTruthy()
    expect(wrapper.find('[data-testid="import-outcome"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="import-error"]').text()).toContain('NETWORK_ERROR')

    await wrapper.find('[data-testid="import-publish"]').trigger('click')
    await flushPromises()
    await flushPromises()
    expect(publish.mock.calls[1][2]).toBe(requestId)
    expect(wrapper.find('[data-testid="import-outcome"]').text()).toContain('已发布 1 条')
    expect(wrapper.find('[data-testid="import-error"]').exists()).toBe(false)

    await wrapper.find('[data-testid="import-publish"]').trigger('click')
    await flushPromises()
    await flushPromises()
    expect(publish.mock.calls[2][2]).toBe(requestId)
  })

  it('restores the publish request id from sessionStorage after a page refresh', async () => {
    vi.spyOn(adminApi, 'listImportBatches').mockResolvedValue([batchView(1)])
    vi.spyOn(adminApi, 'getImportBatch').mockImplementation(async (id: number) => detailOf(id))
    const publish = vi.spyOn(adminApi, 'publishImportBatch')
      .mockRejectedValueOnce(networkError())
      .mockResolvedValue(outcomeOf(1))

    const first = await mountPanel()
    await first.find('[data-testid="import-refresh"]').trigger('click')
    await flushPromises()
    await batchButton(first, 1).trigger('click')
    await flushPromises()

    await first.find('[data-testid="import-publish"]').trigger('click')
    await flushPromises()
    const originalId = publish.mock.calls[0][2]
    expect(originalId).toBeTruthy()
    expect(first.find('[data-testid="import-outcome"]').exists()).toBe(false)

    first.unmount()

    const second = await mountPanel()
    await second.find('[data-testid="import-refresh"]').trigger('click')
    await flushPromises()
    await batchButton(second, 1).trigger('click')
    await flushPromises()
    await second.find('[data-testid="import-publish"]').trigger('click')
    await flushPromises()
    await flushPromises()
    expect(publish.mock.calls[1][2]).toBe(originalId)
    expect(second.find('[data-testid="import-outcome"]').text()).toContain('已发布 1 条')
    expect(second.find('[data-testid="import-error"]').exists()).toBe(false)
  })

  it('does not reuse a stored publish request id after the identity session is cleared', async () => {
    vi.spyOn(adminApi, 'listImportBatches').mockResolvedValue([batchView(1)])
    vi.spyOn(adminApi, 'getImportBatch').mockImplementation(async (id: number) => detailOf(id))
    const publish = vi.spyOn(adminApi, 'publishImportBatch')
      .mockRejectedValueOnce(networkError())
      .mockResolvedValue(outcomeOf(1))

    const first = await mountPanel()
    await first.find('[data-testid="import-refresh"]').trigger('click')
    await flushPromises()
    await batchButton(first, 1).trigger('click')
    await flushPromises()
    await first.find('[data-testid="import-publish"]').trigger('click')
    await flushPromises()
    const originalId = publish.mock.calls[0][2]
    expect(sessionStorage.getItem('gaobao.admin.import.publish.1')).toBe(originalId)
    first.unmount()

    // Logout / identity switch clears stored import request ids in this tab.
    clearStoredPublishKeys()
    expect(sessionStorage.getItem('gaobao.admin.import.publish.1')).toBeNull()

    const second = await mountPanel()
    await second.find('[data-testid="import-refresh"]').trigger('click')
    await flushPromises()
    await batchButton(second, 1).trigger('click')
    await flushPromises()
    await second.find('[data-testid="import-publish"]').trigger('click')
    await flushPromises()
    await flushPromises()
    expect(publish.mock.calls[1][2]).not.toBe(originalId)
    expect(second.find('[data-testid="import-outcome"]').exists()).toBe(true)
  })

  it('starts a fresh publish key and clears the stale outcome when opening another batch', async () => {
    vi.spyOn(adminApi, 'listImportBatches').mockResolvedValue([batchView(1), batchView(2)])
    vi.spyOn(adminApi, 'getImportBatch').mockImplementation(async (id: number) => detailOf(id))
    const publish = vi.spyOn(adminApi, 'publishImportBatch')
      .mockImplementation(async (id: number) => outcomeOf(id))
    const wrapper = await mountPanel()

    await wrapper.find('[data-testid="import-refresh"]').trigger('click')
    await flushPromises()
    await batchButton(wrapper, 1).trigger('click')
    await flushPromises()
    await wrapper.find('[data-testid="import-publish"]').trigger('click')
    await flushPromises()
    await flushPromises()
    const firstKey = publish.mock.calls[0][2]
    expect(firstKey).toBeTruthy()
    expect(wrapper.find('[data-testid="import-outcome"]').exists()).toBe(true)

    await batchButton(wrapper, 2).trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="import-outcome"]').exists()).toBe(false)

    await wrapper.find('[data-testid="import-publish"]').trigger('click')
    await flushPromises()
    await flushPromises()
    const secondKey = publish.mock.calls[1][2]
    expect(secondKey).toBeTruthy()
    expect(secondKey).not.toBe(firstKey)
  })
})
