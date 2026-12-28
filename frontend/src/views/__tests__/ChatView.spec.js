import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import ChatView from '../ChatView.vue'

describe('ChatView responsive layout', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('offline')))
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('hides sidebars by default on narrow viewports and opens them via toggles', async () => {
    const wrapper = mount(ChatView, {
      global: {
        stubs: {
          AppSidebar: true,
          AppHeader: true,
          ChatArea: true,
          MessageInput: true,
          ChatResearchRequest: true,
          AppRightPanel: true,
          VoiceModal: true,
        },
      },
    })

    const sidebar = wrapper.find('[data-testid="chat-sidebar"]')
    const right = wrapper.find('[data-testid="app-right-panel"]')
    expect(sidebar.exists()).toBe(true)
    expect(sidebar.classes()).toContain('hidden')
    expect(sidebar.classes()).toContain('lg:flex')
    expect(right.exists()).toBe(true)
    expect(right.classes()).toContain('hidden')
    expect(right.classes()).toContain('lg:block')

    await wrapper.find('[data-testid="toggle-sidebar"]').trigger('click')
    expect(wrapper.find('[data-testid="chat-sidebar"]').classes()).toContain('flex')

    await wrapper.find('[data-testid="toggle-right-panel"]').trigger('click')
    expect(wrapper.find('[data-testid="app-right-panel"]').classes()).toContain('block')
  })
})
