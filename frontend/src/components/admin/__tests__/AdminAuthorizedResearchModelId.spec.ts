import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { adminApi } from '../../../api/admin'
import { useAdminStore } from '../../../stores/admin'
import type { AuthorizedResearchRun } from '../../../types/admin'
import AdminAuthorizedResearchPanel from '../AdminAuthorizedResearchPanel.vue'

const task: AuthorizedResearchRun = {
  run_id: 'research_' + 'a'.repeat(32),
  owner: 'operator',
  status: 'PENDING_APPROVAL',
  spec: {
    scope: {
      school_ids: [101, 102],
      major_id: 42,
      province: '广东',
      subject_type: '物理',
      batch: '本科',
      year_from: 2022,
      year_to: 2024,
    },
    dataset_ref: 'approved-fixture',
    model_id: 'openai:Qwen/Qwen3-8B',
    image_id: 'sha256:' + 'b'.repeat(64),
    approval_ref: null,
  },
  spec_sha256: 'c'.repeat(64),
  approved_by: null,
  result: null,
  failure_code: null,
  automatic_paid_replay: false,
  created_at: 123,
  updated_at: 123,
}

async function fillForm(wrapper: ReturnType<typeof mount>, modelId: string): Promise<void> {
  const fields: Record<string, string> = {
    'school-a': '101',
    'school-b': '102',
    major: '42',
    province: '广东',
    subject: '物理',
    batch: '本科',
    from: '2022',
    to: '2024',
    model: modelId,
    image: task.spec.image_id,
    ref: 'approval-42',
  }
  for (const [name, value] of Object.entries(fields)) {
    await wrapper.find(`[data-testid="research-${name}"]`).setValue(value)
  }
}

beforeEach(() => {
  vi.restoreAllMocks()
  setActivePinia(createPinia())
  const admin = useAdminStore()
  admin.token = 'test-token'
  admin.user = { username: 'operator', role: 'operator' }
})

describe('authorized research model_id parity', () => {
  it('accepts provider-qualified model IDs containing a slash', async () => {
    const create = vi.spyOn(adminApi, 'createAuthorizedResearch').mockResolvedValue(task)
    const wrapper = mount(AdminAuthorizedResearchPanel)
    await fillForm(wrapper, 'openai:Qwen/Qwen3-8B')

    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(create).toHaveBeenCalledOnce()
    expect(create.mock.calls[0][0].model_id).toBe('openai:Qwen/Qwen3-8B')
  })

  it('rejects model IDs outside the backend contract', async () => {
    const create = vi.spyOn(adminApi, 'createAuthorizedResearch').mockResolvedValue(task)
    const wrapper = mount(AdminAuthorizedResearchPanel)
    await fillForm(wrapper, 'openai:Qwen/Qwen3-8B/extra')

    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(create).not.toHaveBeenCalled()
    expect(wrapper.find('[role="alert"]').text()).toContain('请核对')
  })
})
