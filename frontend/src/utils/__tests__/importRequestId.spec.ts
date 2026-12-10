import { beforeEach, describe, expect, it } from 'vitest'
import {
  clearStoredPublishKeys,
  readStoredPublishKey,
  storePublishKey,
} from '../importRequestId'

describe('importRequestId storage', () => {
  beforeEach(() => {
    sessionStorage.clear()
  })

  it('stores and reads a per-batch publish request id', () => {
    storePublishKey(7, 'import-publish-abc')
    expect(readStoredPublishKey(7)).toBe('import-publish-abc')
    expect(readStoredPublishKey(8)).toBeNull()
  })

  it('clears only import publish keys and preserves unrelated session values', () => {
    sessionStorage.setItem('gaobao.admin.token', 'session-token')
    storePublishKey(1, 'import-publish-1')
    storePublishKey(2, 'import-publish-2')

    clearStoredPublishKeys()

    expect(readStoredPublishKey(1)).toBeNull()
    expect(readStoredPublishKey(2)).toBeNull()
    expect(sessionStorage.getItem('gaobao.admin.token')).toBe('session-token')
  })
})
