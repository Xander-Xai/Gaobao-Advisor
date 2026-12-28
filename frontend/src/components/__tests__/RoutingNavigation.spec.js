import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter, RouterLink } from 'vue-router'
import AppHeader from '../layout/AppHeader.vue'
import AppRightPanel from '../layout/AppRightPanel.vue'
import AdminView from '../../views/AdminView.vue'
import { useChatStore } from '../../stores/chat'
import { reportAPI } from '../../api/client'

function makeRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', name: 'chat', component: { template: '<div />' } },
      { path: '/data', name: 'data', component: { template: '<div />' } },
      { path: '/profile/:sessionId', name: 'profile', component: { template: '<div />' } },
      { path: '/report/:id', name: 'report', component: { template: '<div />' } },
      { path: '/admin', name: 'admin', component: { template: '<div />' } },
    ],
  })
}

async function withRouter() {
  const pinia = createPinia()
  setActivePinia(pinia)
  const router = makeRouter()
  await router.push('/')
  await router.isReady()
  return { pinia, router }
}

beforeEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

describe('in-app routing navigation', () => {
  it('uses RouterLink for the data browser instead of a full-page anchor', async () => {
    const { pinia, router } = await withRouter()
    const wrapper = mount(AppHeader, { global: { plugins: [pinia, router] } })

    const links = wrapper.findAllComponents(RouterLink)
    expect(links.some(link => link.props('to') === '/data')).toBe(true)
  })

  it('links to the current session profile when a session id exists', async () => {
    const { pinia, router } = await withRouter()
    const chat = useChatStore()
    chat.currentSessionId = 'session-profile-1'
    const wrapper = mount(AppHeader, { global: { plugins: [pinia, router] } })

    const profileLink = wrapper
      .findAllComponents(RouterLink)
      .find(link => link.props('to')?.name === 'profile')
    expect(profileLink).toBeTruthy()
    expect(profileLink.props('to')).toEqual({ name: 'profile', params: { sessionId: 'session-profile-1' } })
  })

  it('uses RouterLink for returning from admin to chat', async () => {
    const { pinia, router } = await withRouter()
    const wrapper = mount(AdminView, { global: { plugins: [pinia, router] } })

    const links = wrapper.findAllComponents(RouterLink)
    expect(links.some(link => link.props('to') === '/')).toBe(true)
  })

  it('generates a report and navigates to the report route', async () => {
    const { pinia, router } = await withRouter()
    const chat = useChatStore()
    chat.currentSessionId = 'session-report-1'
    chat.sessionToken = 'report-token'
    const generate = vi
      .spyOn(reportAPI, 'generate')
      .mockResolvedValue({ data: { report_id: 'r1', status: 'completed', message: 'ok' }, error: null })

    const wrapper = mount(AppRightPanel, { global: { plugins: [pinia, router] } })
    const button = wrapper.findAll('button').find(b => b.text().includes('生成报告'))
    expect(button).toBeTruthy()
    await button.trigger('click')
    await flushPromises()

    expect(generate).toHaveBeenCalledWith(
      { sessionId: 'session-report-1', studentName: '' },
      'report-token'
    )
    expect(router.currentRoute.value.name).toBe('report')
    expect(router.currentRoute.value.params.id).toBe('r1')
  })
})
