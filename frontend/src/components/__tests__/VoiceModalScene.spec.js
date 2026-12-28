import { beforeEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import VoiceModal from '../voice/VoiceModal.vue'
import { useChatStore } from '../../stores/chat'
import { useSceneStore } from '../../stores/scene'

class FakeWebSocket {
  static instances = []
  static OPEN = 1

  constructor(url) {
    this.url = url
    this.readyState = FakeWebSocket.OPEN
    this.send = vi.fn()
    this.close = vi.fn()
    FakeWebSocket.instances.push(this)
  }
}

describe('VoiceModal scene forwarding', () => {
  beforeEach(() => {
    FakeWebSocket.instances = []
    vi.stubGlobal('WebSocket', FakeWebSocket)
    setActivePinia(createPinia())
  })

  it('connects with the actively selected scene instead of hardcoded gaokao', async () => {
    const chat = useChatStore()
    chat.currentSessionId = 'session-voice-1'
    chat.sessionToken = 'voice-token'
    useSceneStore().switchScene('kaoyan')

    const wrapper = mount(VoiceModal, {
      props: { visible: true },
      global: { stubs: { teleport: true } },
    })

    await wrapper.find('button[title="连接语音"]').trigger('click')

    const socket = FakeWebSocket.instances.at(-1)
    expect(socket).toBeTruthy()
    expect(socket.url).toContain('session_id=session-voice-1')
    expect(socket.url).toContain('scene=kaoyan')
    expect(socket.url).not.toContain('scene=gaokao')
  })
})
