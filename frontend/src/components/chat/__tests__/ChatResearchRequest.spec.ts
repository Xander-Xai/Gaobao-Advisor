import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { chatResearchAPI } from '../../../api/client'
import { useChatStore } from '../../../stores/chat'
import ChatResearchRequest from '../ChatResearchRequest.vue'

const task = {
  run_id: 'research_' + 'a'.repeat(32),
  status: 'PENDING_APPROVAL',
}

const optionsData = {
  schools: [{ id: 101, name: 'Authorized School A' }, { id: 102, name: 'Authorized School B' }],
  majors: [{ id: 42, name: 'Authorized Major' }],
}

async function fillScope(wrapper) {
  const fields: Record<string, string> = {
    'school-a': '101', 'school-b': '102', major: '42', province: '广东',
    subject: '物理', batch: '本科', 'year-from': '2022', 'year-to': '2024',
  }
  for (const [name, value] of Object.entries(fields)) {
    await wrapper.find(`[data-testid="research-${name}"]`).setValue(value)
  }
}

beforeEach(() => {
  vi.restoreAllMocks()
  setActivePinia(createPinia())
  vi.spyOn(chatResearchAPI, 'capability').mockResolvedValue({
    data: { enabled: true, execution_ready: true, reasons: [] }, error: null,
  })
})

describe('ChatResearchRequest', () => {
  it('submits a session-bound structured request without starting execution', async () => {
    const chat = useChatStore()
    chat.currentSessionId = 'session-user-1234'
    await flushPromises()
    chat.sessionToken = 'session-capability'
    const options = vi.spyOn(chatResearchAPI, 'options').mockResolvedValue({ data: optionsData, error: null })
    const create = vi.spyOn(chatResearchAPI, 'create').mockResolvedValue({ data: task, error: null })
    vi.spyOn(chatResearchAPI, 'follow').mockResolvedValue(undefined)
    const wrapper = mount(ChatResearchRequest)
    await flushPromises()
    await wrapper.find('[data-testid="research-options-search"]').trigger('click')
    await flushPromises()
    expect(options).toHaveBeenCalledOnce()
    await fillScope(wrapper)
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(create).toHaveBeenCalledWith(expect.objectContaining({
      sessionId: 'session-user-1234',
      token: 'session-capability',
      scope: expect.objectContaining({ school_ids: [101, 102], major_id: 42 }),
    }))
    expect(chatResearchAPI.follow).toHaveBeenCalledOnce()
    expect(wrapper.text()).toContain('待运营人员审批')
    expect(wrapper.text()).toContain(task.run_id)
    expect(wrapper.get('[data-testid="research-capability"]').text()).toContain('执行就绪')
  })

  it('fails closed when capability state cannot be confirmed', async () => {
    vi.spyOn(chatResearchAPI, 'capability').mockRejectedValue(new Error('offline'))
    vi.spyOn(chatResearchAPI, 'options').mockRejectedValue(new Error('offline'))
    const chat = useChatStore()
    chat.currentSessionId = 'session-user-1234'
    chat.sessionToken = 'session-capability'
    const wrapper = mount(ChatResearchRequest)
    await flushPromises()
    await flushPromises()
    expect(wrapper.get('[data-testid="research-capability-unknown"]').text()).toContain('尚未确认')
    expect(wrapper.find('button[type="submit"]').attributes('disabled')).toBeDefined()
  })

  it('requires a chat session bearer before a research request can be submitted', () => {
    const wrapper = mount(ChatResearchRequest)
    expect(wrapper.text()).toContain('请先在本会话发送一条消息')
    expect(wrapper.find('button[type="submit"]').attributes('disabled')).toBeDefined()
  })

  it('opens the structured request form for a detected, enabled research intent', async () => {
    const chat = useChatStore()
    chat.messages.push({ role: 'assistant', content: '请选择范围。', researchIntent: { enabled: true } })
    const wrapper = mount(ChatResearchRequest)
    await flushPromises()
    await flushPromises()
    expect((wrapper.find('[data-testid="chat-research"]').element as HTMLDetailsElement).open).toBe(true)
  })

  it('makes a failed retry a new request that returns to operator approval', async () => {
    const chat = useChatStore()
    chat.currentSessionId = 'session-user-1234'
    await flushPromises()
    chat.sessionToken = 'session-capability'
    vi.spyOn(chatResearchAPI, 'options').mockResolvedValue({ data: optionsData, error: null })
    const create = vi.spyOn(chatResearchAPI, 'create')
      .mockResolvedValueOnce({ data: task, error: null })
      .mockResolvedValueOnce({ data: { ...task, run_id: 'research_' + 'b'.repeat(32) }, error: null })
    vi.spyOn(chatResearchAPI, 'follow').mockImplementation(async ({ runId, onEvent }) => {
      onEvent({ type: 'progress', run_id: runId, status: 'FAILED', stage: 'execution_failed', failure_code: 'failed' })
    })
    const wrapper = mount(ChatResearchRequest)
    await flushPromises()
    await wrapper.find('[data-testid="research-options-search"]').trigger('click')
    await flushPromises()
    await fillScope(wrapper)
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    expect(wrapper.text()).toContain('失败原因：failed')
    await wrapper.find('[data-testid="research-resubmit"]').trigger('click')
    await flushPromises()

    expect(create).toHaveBeenCalledTimes(2)
    expect(create.mock.calls[1][0].idempotencyKey).not.toBe(create.mock.calls[0][0].idempotencyKey)
    expect(create.mock.calls[1][0].scope).toEqual(create.mock.calls[0][0].scope)
    expect(wrapper.text()).toContain('重新提交会创建新的 TaskRun')
  })

  it('does not render a prior session report after the active chat changes', async () => {
    const chat = useChatStore()
    chat.currentSessionId = 'session-user-1234'
    await flushPromises()
    chat.sessionToken = 'session-capability'
    vi.spyOn(chatResearchAPI, 'options').mockResolvedValue({ data: optionsData, error: null })
    vi.spyOn(chatResearchAPI, 'create').mockResolvedValue({ data: { ...task, status: 'SUCCEEDED' }, error: null })
    vi.spyOn(chatResearchAPI, 'follow').mockResolvedValue(undefined)
    let resolveReport: (value: { data: string; error: null }) => void = () => undefined
    vi.spyOn(chatResearchAPI, 'report').mockReturnValue(new Promise(resolve => { resolveReport = resolve }))
    const wrapper = mount(ChatResearchRequest)
    await flushPromises()
    await wrapper.find('[data-testid="research-options-search"]').trigger('click')
    await flushPromises()
    await fillScope(wrapper)
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    await wrapper.find('[data-testid="research-report"]').trigger('click')
    await flushPromises()

    chat.currentSessionId = 'session-other-1234'
    await flushPromises()
    resolveReport({ data: 'PRIVATE REPORT FROM OLD SESSION', error: null })
    await flushPromises()

    expect(wrapper.text()).not.toContain('PRIVATE REPORT FROM OLD SESSION')
  })

  it('explains a disabled capability with server reasons and blocks submission', async () => {
    vi.spyOn(chatResearchAPI, 'capability').mockResolvedValue({
      data: { enabled: false, execution_ready: false, reasons: ['研究能力已由主开关关闭'] }, error: null,
    })
    const chat = useChatStore()
    chat.currentSessionId = 'session-user-1234'
    await flushPromises()
    chat.sessionToken = 'session-capability'
    const create = vi.spyOn(chatResearchAPI, 'create')
    const wrapper = mount(ChatResearchRequest)
    await flushPromises()
    await flushPromises()

    expect(wrapper.get('[data-testid="research-capability"]').text()).toContain('研究能力已由主开关关闭')
    expect(wrapper.text()).toContain('不会生成研究进度或结果')
    expect(wrapper.find('button[type="submit"]').attributes('disabled')).toBeDefined()
    expect(wrapper.get('[data-testid="research-options-search"]').attributes('disabled')).toBeUndefined()
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    expect(create).not.toHaveBeenCalled()
  })

  it('labels an emergency stop from the capability response', async () => {
    vi.spyOn(chatResearchAPI, 'capability').mockResolvedValue({
      data: { enabled: false, execution_ready: false, reasons: ['研究能力处于紧急停止状态'] }, error: null,
    })
    const wrapper = mount(ChatResearchRequest)
    await flushPromises()
    await flushPromises()
    expect(wrapper.get('[data-testid="research-capability"]').text()).toContain('紧急停止中')
    expect(wrapper.get('[data-testid="research-capability"]').text()).toContain('研究能力处于紧急停止状态')
  })

  it('explains a configured but not execution-ready capability', async () => {
    vi.spyOn(chatResearchAPI, 'capability').mockResolvedValue({
      data: { enabled: true, execution_ready: false, reasons: ['研究模型凭据或批准的端点未配置'] }, error: null,
    })
    const chat = useChatStore()
    chat.currentSessionId = 'session-user-1234'
    await flushPromises()
    chat.sessionToken = 'session-capability'
    const wrapper = mount(ChatResearchRequest)
    await flushPromises()
    await flushPromises()

    const notice = wrapper.get('[data-testid="research-capability"]').text()
    expect(notice).toContain('执行未就绪')
    expect(notice).toContain('研究模型凭据或批准的端点未配置')
    expect(wrapper.find('button[type="submit"]').attributes('disabled')).toBeDefined()
  })

  it('falls back to the capability block in the options response', async () => {
    vi.spyOn(chatResearchAPI, 'capability').mockResolvedValue({ data: null, error: { code: 'NETWORK_ERROR', message: 'offline' } })
    vi.spyOn(chatResearchAPI, 'options').mockResolvedValue({
      data: { ...optionsData, capability: { enabled: false, execution_ready: false, reasons: ['用户提交入口已关闭'] } },
      error: null,
    })
    const chat = useChatStore()
    chat.currentSessionId = 'session-user-1234'
    await flushPromises()
    chat.sessionToken = 'session-capability'
    const wrapper = mount(ChatResearchRequest)
    await flushPromises()
    await wrapper.find('[data-testid="research-options-search"]').trigger('click')
    await flushPromises()

    expect(wrapper.get('[data-testid="research-capability"]').text()).toContain('用户提交入口已关闭')
    expect(wrapper.find('button[type="submit"]').attributes('disabled')).toBeDefined()
  })

  it('shows auto-authorized status, server-derived stage and data source only', async () => {
    const chat = useChatStore()
    chat.currentSessionId = 'session-user-1234'
    await flushPromises()
    chat.sessionToken = 'session-capability'
    vi.spyOn(chatResearchAPI, 'options').mockResolvedValue({ data: optionsData, error: null })
    vi.spyOn(chatResearchAPI, 'create').mockResolvedValue({
      data: {
        ...task,
        status: 'APPROVED',
        approved_by: 'auto_policy:v1',
        spec: { dataset_ref: 'approved-catalog-v1', model_reasoning: 'SECRET_HIDDEN_REASONING' },
      },
      error: null,
    })
    vi.spyOn(chatResearchAPI, 'follow').mockImplementation(async ({ runId, onEvent }) => {
      onEvent({ type: 'progress', run_id: runId, status: 'APPROVED', stage: 'awaiting_authorized_worker', failure_code: null })
    })
    const get = vi.spyOn(chatResearchAPI, 'get').mockResolvedValue({
      data: { ...task, status: 'RUNNING', approved_by: 'auto_policy:v1', spec: { dataset_ref: 'approved-catalog-v1' } },
      error: null,
    })
    const wrapper = mount(ChatResearchRequest)
    await flushPromises()
    await wrapper.find('[data-testid="research-options-search"]').trigger('click')
    await flushPromises()
    await fillScope(wrapper)
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.text()).toContain('已审批，等待授权 Worker')
    expect(wrapper.text()).toContain('等待 Worker')
    expect(wrapper.text()).toContain('服务端低风险策略自动授权')
    expect(wrapper.text()).toContain('auto_policy:v1')
    expect(wrapper.text()).toContain('数据来源：已授权数据集')
    expect(wrapper.text()).toContain('approved-catalog-v1')
    expect(wrapper.text()).not.toContain('SECRET_HIDDEN_REASONING')
    expect(wrapper.find('[role="progressbar"]').exists()).toBe(false)

    await wrapper.findAll('button').find(button => button.text() === '刷新状态')?.trigger('click')
    await flushPromises()
    expect(get).toHaveBeenCalledOnce()
    expect(wrapper.text()).toContain('受控 Deep Agents 执行中')
    expect(wrapper.text()).toContain('执行中')
  })

  it('renders only the verified report text with its authorized data source', async () => {
    const verifiedReport = '任务: research_' + 'a'.repeat(32) + '\n数据来源: 已授权数据集 approved-catalog-v1\n历史分数与位次统计: []'
    const chat = useChatStore()
    chat.currentSessionId = 'session-user-1234'
    await flushPromises()
    chat.sessionToken = 'session-capability'
    vi.spyOn(chatResearchAPI, 'options').mockResolvedValue({ data: optionsData, error: null })
    vi.spyOn(chatResearchAPI, 'create').mockResolvedValue({
      data: { ...task, status: 'SUCCEEDED', spec: { dataset_ref: 'approved-catalog-v1' } }, error: null,
    })
    vi.spyOn(chatResearchAPI, 'follow').mockResolvedValue(undefined)
    vi.spyOn(chatResearchAPI, 'report').mockResolvedValue({ data: verifiedReport, error: null })
    const wrapper = mount(ChatResearchRequest)
    await flushPromises()
    await wrapper.find('[data-testid="research-options-search"]').trigger('click')
    await flushPromises()
    await fillScope(wrapper)
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    await wrapper.find('[data-testid="research-report"]').trigger('click')
    await flushPromises()

    expect(wrapper.get('[data-testid="research-report-content"]').text()).toBe(verifiedReport)
    expect(wrapper.text()).toContain('报告为服务端验证后的历史汇总')
  })
})
