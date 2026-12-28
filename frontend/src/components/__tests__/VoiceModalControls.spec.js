import { beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import VoiceModal from '../voice/VoiceModal.vue'
import { useChatStore } from '../../stores/chat'
import { useVoiceStore } from '../../stores/voice'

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

describe('VoiceModal controls and feedback', () => {
  beforeEach(() => {
    FakeWebSocket.instances = []
    vi.stubGlobal('WebSocket', FakeWebSocket)
    setActivePinia(createPinia())
  })

  it('provides an accessible close button even when disconnected', async () => {
    const voiceStore = useVoiceStore()
    voiceStore.open()
    const wrapper = mount(VoiceModal, {
      props: { visible: true },
      global: { stubs: { teleport: true } },
    })

    const closeButton = wrapper.find('button[aria-label="关闭"]')
    expect(closeButton.exists()).toBe(true)
    await closeButton.trigger('click')
    expect(voiceStore.showModal).toBe(false)
    wrapper.unmount()
  })

  it('closes on Escape regardless of connection state', async () => {
    const voiceStore = useVoiceStore()
    voiceStore.open()
    const wrapper = mount(VoiceModal, {
      props: { visible: true },
      global: { stubs: { teleport: true } },
    })

    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await nextTick()
    expect(voiceStore.showModal).toBe(false)
    wrapper.unmount()
  })

  it('shows close-code feedback from the voice socket', async () => {
    const chat = useChatStore()
    chat.currentSessionId = 'session-voice-1'
    chat.sessionToken = 'voice-token'
    const voiceStore = useVoiceStore()
    voiceStore.open()
    const wrapper = mount(VoiceModal, {
      props: { visible: true },
      global: { stubs: { teleport: true } },
    })

    await wrapper.find('button[title="连接语音"]').trigger('click')
    const socket = FakeWebSocket.instances.at(-1)
    socket.onopen()
    socket.onclose({ code: 4001, reason: 'invalid_token' })
    await nextTick()

    expect(wrapper.find('[role="alert"]').text()).toMatch(/认证/)
    wrapper.unmount()
  })
})
