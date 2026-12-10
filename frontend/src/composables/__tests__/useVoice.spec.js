import { beforeEach, describe, expect, it, vi } from 'vitest'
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
})
