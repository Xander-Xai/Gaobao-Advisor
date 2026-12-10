import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { nextTick } from 'vue'
import { useChatStore } from '../chat'

/**
 * Per-session isolation proof against the REAL client: every assertion uses
 * differentially-timed SSE streams so a session's late events, EOF or network
 * throw can be shown not to leak into whichever session is selected.
 */

const encoder = new TextEncoder()

function frame(event) {
  return encoder.encode(`data: ${JSON.stringify(event)}\n\n`)
}

function createGatedStream() {
  const queue = []
  let waiting = null
  let closed = false
  const reader = {
    read() {
      if (queue.length) return Promise.resolve({ done: false, value: queue.shift() })
      if (closed) return Promise.resolve({ done: true })
      return new Promise((resolve, reject) => {
        waiting = { resolve, reject }
      })
    },
  }
  return {
    reader,
    push(chunk) {
      if (waiting) {
        const { resolve } = waiting
        waiting = null
        resolve({ done: false, value: chunk })
      } else {
        queue.push(chunk)
      }
    },
    close() {
      closed = true
      if (waiting) {
        const { resolve } = waiting
        waiting = null
        resolve({ done: true })
      }
    },
    fail(error) {
      closed = true
      if (waiting) {
        const { reject } = waiting
        waiting = null
        reject(error)
      }
    },
  }
}

function bufferedResponse(events) {
  const stream = createGatedStream()
  for (const event of events) stream.push(frame(event))
  stream.close()
  return { ok: true, status: 200, body: { getReader: () => stream.reader } }
}

function snapshot(store) {
  return {
    currentSessionId: store.currentSessionId,
    messages: JSON.parse(JSON.stringify(store.messages)),
    slots: JSON.parse(JSON.stringify(store.slots)),
    token: store.sessionToken,
    lastError: store.lastError,
  }
}

const sentBody = call => JSON.parse(call[1].body)
const authHeader = call => call[1].headers.Authorization

beforeEach(() => {
  vi.restoreAllMocks()
  setActivePinia(createPinia())
})

describe('chat per-session view isolation', () => {
  it('keeps a stable empty view for a directly assigned session ID without an entry', async () => {
    const store = useChatStore()
    expect(store.messages).toEqual([])

    store.currentSessionId = 'external-session'
    expect(store.messages).toEqual([])
    expect(store.slots).toEqual({})
    store.messages.push({ role: 'assistant', content: '直接写入' })
    store.slots = { score: 600 }

    store.currentSessionId = 'another-external'
    expect(store.messages).toEqual([])
    expect(store.slots).toEqual({})

    store.currentSessionId = 'external-session'
    expect(store.messages.map(m => m.content)).toEqual(['直接写入'])
    expect(store.slots).toEqual({ score: 600 })
  })

  it('restores each session messages/slots/token and sends with the selected session snapshot', async () => {
    const store = useChatStore()
    const placeholderA = store.createSession()
    global.fetch = vi.fn().mockResolvedValueOnce(bufferedResponse([
      { type: 'slots', data: { province: 'A省', score: 601 } },
      { type: 'token', content: 'A 的回复' },
      { type: 'done', session_id: 'server-A', session_token: 'token-A' },
    ]))
    await store.sendMessage('A 的问题')

    expect(store.currentSessionId).toBe('server-A')
    expect(store.sessionToken).toBe('token-A')
    expect(store.messages.map(m => m.content)).toEqual(['A 的问题', 'A 的回复'])
    expect(store.slots).toEqual({ province: 'A省', score: 601 })
    expect(store.sessions.map(s => s.id)).toContain('server-A')
    expect(store.sessions.map(s => s.id)).not.toContain(placeholderA)

    const placeholderB = store.createSession()
    expect(store.messages).toEqual([])
    expect(store.slots).toEqual({})
    expect(store.sessionToken).toBeNull()
    global.fetch.mockResolvedValueOnce(bufferedResponse([
      { type: 'slots', data: { province: 'B省', score: 602 } },
      { type: 'token', content: 'B 的回复' },
      { type: 'done', session_id: 'server-B', session_token: 'token-B' },
    ]))
    await store.sendMessage('B 的问题')

    expect(store.currentSessionId).toBe('server-B')
    expect(store.sessionToken).toBe('token-B')
    expect(store.messages.map(m => m.content)).toEqual(['B 的问题', 'B 的回复'])
    expect(store.slots).toEqual({ province: 'B省', score: 602 })
    expect(store.sessions.map(s => s.id)).not.toContain(placeholderB)

    store.currentSessionId = 'server-A'
    await nextTick()
    expect(store.messages.map(m => m.content)).toEqual(['A 的问题', 'A 的回复'])
    expect(store.slots).toEqual({ province: 'A省', score: 601 })
    expect(store.sessionToken).toBe('token-A')

    store.currentSessionId = 'server-B'
    await nextTick()
    expect(store.messages.map(m => m.content)).toEqual(['B 的问题', 'B 的回复'])
    expect(store.slots).toEqual({ province: 'B省', score: 602 })
    expect(store.sessionToken).toBe('token-B')

    store.currentSessionId = 'server-A'
    await nextTick()
    global.fetch.mockResolvedValueOnce(bufferedResponse([
      { type: 'token', content: 'A 的补充' },
      { type: 'done', session_id: 'server-A', session_token: 'token-A' },
    ]))
    await store.sendMessage('A 的追问')
    const aCall = global.fetch.mock.calls.at(-1)
    expect(sentBody(aCall)).toMatchObject({
      session_id: 'server-A',
      message: 'A 的追问',
      slots: { province: 'A省', score: 601 },
    })
    expect(authHeader(aCall)).toBe('Bearer token-A')
    expect(store.messages.map(m => m.content)).toEqual(['A 的问题', 'A 的回复', 'A 的追问', 'A 的补充'])

    store.currentSessionId = 'server-B'
    await nextTick()
    global.fetch.mockResolvedValueOnce(bufferedResponse([
      { type: 'token', content: 'B 的补充' },
      { type: 'done', session_id: 'server-B', session_token: 'token-B' },
    ]))
    await store.sendMessage('B 的追问')
    const bCall = global.fetch.mock.calls.at(-1)
    expect(sentBody(bCall)).toMatchObject({
      session_id: 'server-B',
      message: 'B 的追问',
      slots: { province: 'B省', score: 602 },
    })
    expect(authHeader(bCall)).toBe('Bearer token-B')
    expect(store.messages.map(m => m.content)).toEqual(['B 的问题', 'B 的回复', 'B 的追问', 'B 的补充'])
  })

  it('keeps a renamed placeholder view attached and restores it after switching away', async () => {
    const store = useChatStore()
    const placeholder = store.createSession()
    global.fetch = vi.fn().mockResolvedValueOnce(bufferedResponse([
      { type: 'slots', data: { score: 600, province: '广东' } },
      { type: 'token', content: '第一轮回复' },
      { type: 'done', session_id: 'server-renamed', session_token: 'token-renamed' },
    ]))
    await store.sendMessage('第一轮')

    expect(store.sessions).toHaveLength(1)
    expect(store.sessions[0].id).toBe('server-renamed')
    expect(store.messages).toHaveLength(2)
    expect(store.slots).toEqual({ score: 600, province: '广东' })
    expect(store.sessionToken).toBe('token-renamed')

    store.createSession()
    expect(store.messages).toEqual([])
    expect(store.slots).toEqual({})

    store.currentSessionId = 'server-renamed'
    await nextTick()
    expect(store.messages.map(m => m.content)).toEqual(['第一轮', '第一轮回复'])
    expect(store.slots).toEqual({ score: 600, province: '广东' })
    expect(store.sessionToken).toBe('token-renamed')
    expect(store.sessions.some(s => s.id === placeholder)).toBe(false)

    global.fetch.mockResolvedValueOnce(bufferedResponse([
      { type: 'token', content: '第二轮回复' },
      { type: 'done', session_id: 'server-renamed', session_token: 'token-renamed' },
    ]))
    await store.sendMessage('第二轮')
    const call = global.fetch.mock.calls.at(-1)
    expect(sentBody(call)).toMatchObject({
      session_id: 'server-renamed',
      message: '第二轮',
      slots: { score: 600, province: '广东' },
    })
    expect(authHeader(call)).toBe('Bearer token-renamed')
    expect(store.messages.map(m => m.content)).toEqual(['第一轮', '第一轮回复', '第二轮', '第二轮回复'])
  })

  it('an in-flight A stream completing after switching to B leaves B untouched and keeps A content', async () => {
    const store = useChatStore()
    store.createSession()
    global.fetch = vi.fn().mockResolvedValueOnce(bufferedResponse([
      { type: 'slots', data: { province: 'B省' } },
      { type: 'token', content: 'B 已完成回复' },
      { type: 'done', session_id: 'server-B', session_token: 'token-B' },
    ]))
    await store.sendMessage('B 的问题')

    const stream = createGatedStream()
    global.fetch.mockResolvedValueOnce({ ok: true, status: 200, body: { getReader: () => stream.reader } })
    const placeholderA = store.createSession()
    const pendingA = store.sendMessage('A 的问题')
    stream.push(frame({ type: 'token', content: 'A 的已渲染部分' }))
    await vi.waitFor(() => expect(store.messages.at(-1)?.content).toBe('A 的已渲染部分'))

    store.currentSessionId = 'server-B'
    await nextTick()
    const before = snapshot(store)

    stream.push(frame({ type: 'slots', data: { province: 'A省' } }))
    stream.push(frame({ type: 'token', content: '切换后才到达' }))
    stream.push(frame({ type: 'done', session_id: 'server-A', session_token: 'token-A' }))
    stream.close()
    await pendingA

    expect(snapshot(store)).toEqual(before)
    expect(store.sessionToken).toBe('token-B')
    expect(store.lastError).toBeNull()

    store.currentSessionId = 'server-A'
    await nextTick()
    expect(store.messages.map(m => m.content)).toEqual(['A 的问题', 'A 的已渲染部分'])
    expect(store.slots).toEqual({})
    expect(store.sessionToken).toBe('token-A')
    expect(store.sessions.map(s => s.id)).toContain('server-A')
    expect(store.sessions.map(s => s.id)).not.toContain(placeholderA)
  })

  it('an EOF in A while B is selected does not pollute B', async () => {
    const store = useChatStore()
    store.createSession()
    global.fetch = vi.fn().mockResolvedValueOnce(bufferedResponse([
      { type: 'slots', data: { province: 'B省' } },
      { type: 'token', content: 'B 回复' },
      { type: 'done', session_id: 'server-B', session_token: 'token-B' },
    ]))
    await store.sendMessage('B 的问题')

    const stream = createGatedStream()
    global.fetch.mockResolvedValueOnce({ ok: true, status: 200, body: { getReader: () => stream.reader } })
    store.createSession()
    const pendingA = store.sendMessage('A 的问题')
    stream.push(frame({ type: 'token', content: 'A 半截' }))
    await vi.waitFor(() => expect(store.messages.at(-1)?.content).toBe('A 半截'))

    store.currentSessionId = 'server-B'
    await nextTick()
    const before = snapshot(store)
    stream.close()
    await pendingA

    expect(snapshot(store)).toEqual(before)
    expect(store.sessionToken).toBe('token-B')
    expect(store.lastError).toBeNull()
    expect(store.messages.every(m => !m.error && !m.incomplete)).toBe(true)
  })

  it('a network error in A while B is selected does not pollute B', async () => {
    const store = useChatStore()
    store.createSession()
    global.fetch = vi.fn().mockResolvedValueOnce(bufferedResponse([
      { type: 'slots', data: { province: 'B省' } },
      { type: 'token', content: 'B 回复' },
      { type: 'done', session_id: 'server-B', session_token: 'token-B' },
    ]))
    await store.sendMessage('B 的问题')

    const stream = createGatedStream()
    global.fetch.mockResolvedValueOnce({ ok: true, status: 200, body: { getReader: () => stream.reader } })
    store.createSession()
    const pendingA = store.sendMessage('A 的问题')
    stream.push(frame({ type: 'token', content: 'A 半截' }))
    await vi.waitFor(() => expect(store.messages.at(-1)?.content).toBe('A 半截'))

    store.currentSessionId = 'server-B'
    await nextTick()
    const before = snapshot(store)
    stream.fail(new Error('network reset'))
    await pendingA

    expect(snapshot(store)).toEqual(before)
    expect(store.sessionToken).toBe('token-B')
    expect(store.lastError).toBeNull()
    expect(store.messages.every(m => !m.error && !m.incomplete)).toBe(true)
  })
})
