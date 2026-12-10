import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import ReportCover from '../ReportCover.vue'

describe('ReportCover authenticated fetch', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    vi.stubGlobal('fetch', vi.fn())
    URL.createObjectURL = vi.fn(() => 'blob:report-cover')
    URL.revokeObjectURL = vi.fn()
  })

  it('shows a failure placeholder and does not fetch without a session token', async () => {
    const wrapper = mount(ReportCover, { props: { reportId: 'r1', sessionToken: null } })
    await flushPromises()
    expect(fetch).not.toHaveBeenCalled()
    expect(wrapper.find('img').exists()).toBe(false)
    expect(wrapper.text()).toContain('封面加载失败')
  })

  it('fetches the svg with a Bearer token and renders a blob url', async () => {
    vi.mocked(fetch).mockResolvedValue({
      ok: true,
      blob: async () => new Blob(['<svg/>'], { type: 'image/svg+xml' }),
    })
    const wrapper = mount(ReportCover, { props: { reportId: 'r1', sessionToken: 'session-token' } })
    await flushPromises()

    expect(fetch).toHaveBeenCalledTimes(1)
    const [url, init] = vi.mocked(fetch).mock.calls[0]
    expect(String(url)).toContain('/report/r1/cover.svg')
    expect(init.headers.Authorization).toBe('Bearer session-token')
    expect(wrapper.find('img').attributes('src')).toBe('blob:report-cover')
  })
})
