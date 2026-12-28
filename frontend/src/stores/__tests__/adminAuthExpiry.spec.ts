import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { AdminApiError, adminApi } from '../../api/admin'
import { useAdminStore } from '../admin'

describe('admin 401 expiry feedback', () => {
  beforeEach(() => {
    window.sessionStorage.clear()
    vi.restoreAllMocks()
  })

  it('keeps the session-expired notice after the 401 logout finishes', async () => {
    setActivePinia(createPinia())
    let resolveLogout!: () => void
    vi.spyOn(adminApi, 'logout').mockReturnValue(
      new Promise<void>((resolve) => {
        resolveLogout = resolve
      }),
    )
    vi.spyOn(adminApi, 'stats').mockRejectedValue(
      new AdminApiError('登录已过期', { code: 'UNAUTHORIZED', status: 401 }),
    )

    const store = useAdminStore()
    store.token = 'expired-token'
    window.sessionStorage.setItem('gaobao.admin.token', 'expired-token')

    await store.loadStats()
    resolveLogout()
    await flushPromises()

    expect(store.token).toBeNull()
    expect(store.actionError).toBe('登录已过期，请重新登录')
  })
})
