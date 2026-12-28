import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { chatAPI } from '../../api/client'
import { useChatStore } from '../chat'
import { useSceneStore } from '../scene'

vi.mock('../../api/client', () => ({ chatAPI: { send: vi.fn() } }))

function mockSend(events = []) {
  return (sessionId, message, slots, scene, token, { onEvent } = {}) => {
    for (const event of events) onEvent?.(event)
    return Promise.resolve(events)
  }
}

beforeEach(() => {
  vi.restoreAllMocks()
  vi.resetAllMocks()
  setActivePinia(createPinia())
})

describe('chat scene forwarding', () => {
  it('forwards the session scene when created for a non-default scene', async () => {
    const store = useChatStore()
    store.createSession('kaoyan')
    chatAPI.send.mockImplementationOnce(mockSend())

    await store.sendMessage('考研规划')

    expect(chatAPI.send).toHaveBeenLastCalledWith(
      expect.any(String),
      '考研规划',
      {},
      'kaoyan',
      null,
      expect.objectContaining({ onEvent: expect.any(Function) })
    )
  })

  it('forwards an explicitly selected scene on sendMessage', async () => {
    const store = useChatStore()
    store.createSession()
    chatAPI.send.mockImplementationOnce(mockSend())

    await store.sendMessage('职业方向', 'career')

    expect(chatAPI.send).toHaveBeenLastCalledWith(
      expect.any(String),
      '职业方向',
      {},
      'career',
      null,
      expect.objectContaining({ onEvent: expect.any(Function) })
    )
  })

  it('uses the active scene store selection', async () => {
    const sceneStore = useSceneStore()
    sceneStore.switchScene('kaoyan')
    const store = useChatStore()
    store.createSession()
    chatAPI.send.mockImplementationOnce(mockSend())

    await store.sendMessage('继续考研')

    expect(chatAPI.send).toHaveBeenLastCalledWith(
      expect.any(String),
      '继续考研',
      {},
      'kaoyan',
      null,
      expect.objectContaining({ onEvent: expect.any(Function) })
    )
  })
})
