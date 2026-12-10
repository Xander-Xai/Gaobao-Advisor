// Stable per-batch publish request identifiers for the admin import panel.
// Only random identifiers are persisted; no tokens, student data or business
// payloads are written to storage. Scope is a single browser tab
// (sessionStorage) and the current admin identity: callers clear these keys on
// logout and on login so a different identity never reuses a prior request id.
export const IMPORT_PUBLISH_KEY_PREFIX = 'gaobao.admin.import.publish.'

export function readStoredPublishKey(batchId: number): string | null {
  try {
    return globalThis.sessionStorage?.getItem(`${IMPORT_PUBLISH_KEY_PREFIX}${batchId}`) ?? null
  } catch {
    return null
  }
}

export function storePublishKey(batchId: number, key: string): void {
  try {
    globalThis.sessionStorage?.setItem(`${IMPORT_PUBLISH_KEY_PREFIX}${batchId}`, key)
  } catch {
    // storage unavailable; rely on the in-memory map only
  }
}

export function clearStoredPublishKeys(): void {
  try {
    const storage = globalThis.sessionStorage
    if (!storage) return
    const stale: string[] = []
    for (let index = 0; index < storage.length; index += 1) {
      const name = storage.key(index)
      if (name && name.startsWith(IMPORT_PUBLISH_KEY_PREFIX)) stale.push(name)
    }
    for (const name of stale) storage.removeItem(name)
  } catch {
    // ignore storage failures; in-memory keys are discarded on unmount anyway
  }
}
