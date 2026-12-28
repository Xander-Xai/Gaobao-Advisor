import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useVoice } from '../useVoice'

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

describe('useVoice authentication transport', () => {
  beforeEach(() => {
    FakeWebSocket.instances = []
    vi.stubGlobal('WebSocket', FakeWebSocket)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('sends the session token in the first frame, never in the URL', () => {
    const voice = useVoice()
    voice.connect('session-1234', 'gaokao', 'tok-secret')

    const socket = FakeWebSocket.instances.at(-1)
    expect(socket.url).toContain('session_id=session-1234')
    expect(socket.url).not.toContain('tok-secret')
    expect(socket.url).not.toContain('token=')

    socket.onopen()
    expect(socket.send).toHaveBeenCalledWith(
      JSON.stringify({ type: 'auth', session_id: 'session-1234', token: 'tok-secret' })
    )
  })

  it('uses wss when the page is served over https', () => {
    vi.stubGlobal('location', { protocol: 'https:', host: 'voice.example.test' })
    const voice = useVoice()
    voice.connect('session-1234', 'gaokao', 'tok-secret')

    const socket = FakeWebSocket.instances.at(-1)
    expect(socket.url).toBe('wss://voice.example.test/ws/call?session_id=session-1234&scene=gaokao')
  })

  it('uses ws when the page is served over http', () => {
    vi.stubGlobal('location', { protocol: 'http:', host: 'voice.example.test' })
    const voice = useVoice()
    voice.connect('session-1234', 'gaokao', 'tok-secret')

    const socket = FakeWebSocket.instances.at(-1)
    expect(socket.url).toBe('ws://voice.example.test/ws/call?session_id=session-1234&scene=gaokao')
  })

  it('surfaces an auth error when the server closes with code 4001', () => {
    const voice = useVoice()
    voice.connect('session-1234', 'gaokao', 'tok-secret')

    FakeWebSocket.instances.at(-1).onclose({ code: 4001, reason: 'invalid_token' })
    expect(voice.errorMessage.value).toMatch(/认证/)
  })

  it('surfaces disabled feedback when the server closes with code 1008', () => {
    const voice = useVoice()
    voice.connect('session-1234', 'gaokao', 'tok-secret')

    FakeWebSocket.instances.at(-1).onclose({ code: 1008, reason: 'Voice disabled' })
    expect(voice.errorMessage.value).toMatch(/未启用|不支持|未开放/)
  })
})
