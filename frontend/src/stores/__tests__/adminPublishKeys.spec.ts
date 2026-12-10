import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { adminApi } from '../../api/admin'
import { IMPORT_PUBLISH_KEY_PREFIX } from '../../utils/importRequestId'
import { useAdminStore } from '../admin'

const TOKEN_KEY = 'gaobao.admin.token'

function seedStoredPublishKey(): void {
  window.sessionStorage.setItem(`${IMPORT_PUBLISH_KEY_PREFIX}42`, 'stale-request-id')
}

function mockViewerLogin(): void {
  vi.spyOn(adminApi, 'login').mockResolvedValue({
    access_token: 'viewer-token',
    token_type: 'bearer',
    expires_in: 3600,
    user: { username: 'viewer', role: 'viewer' },
  })
  vi.spyOn(adminApi, 'stats').mockResolvedValue({} as never)
  vi.spyOn(adminApi, 'systemStatus').mockResolvedValue({} as never)
  vi.spyOn(adminApi, 'filterOptions').mockResolvedValue({} as never)
  vi.spyOn(adminApi, 'schools').mockResolvedValue({ items: [], total: 0 } as never)
  vi.spyOn(adminApi, 'jobs').mockResolvedValue({ items: [], total: 0 } as never)
}

describe('admin publish request-id lifecycle (R03)', () => {
  beforeEach(() => {
    window.sessionStorage.clear()
    setActivePinia(createPinia())
    vi.restoreAllMocks()
  })

  it('clears stored publish keys on login so a new identity never reuses them', async () => {
    seedStoredPublishKey()
    mockViewerLogin()

    const store = useAdminStore()
    const ok = await store.login('viewer', 'password')

    expect(ok).toBe(true)
    expect(window.sessionStorage.getItem(`${IMPORT_PUBLISH_KEY_PREFIX}42`)).toBeNull()
  })

  it('clears stored publish keys on logout', async () => {
    seedStoredPublishKey()
    window.sessionStorage.setItem(TOKEN_KEY, 'viewer-token')
    vi.spyOn(adminApi, 'logout').mockResolvedValue(undefined)

    const store = useAdminStore()
    store.token = 'viewer-token'
    await store.logout()

    expect(window.sessionStorage.getItem(`${IMPORT_PUBLISH_KEY_PREFIX}42`)).toBeNull()
    expect(window.sessionStorage.getItem(TOKEN_KEY)).toBeNull()
  })
})
