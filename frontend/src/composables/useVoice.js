import { ref, onUnmounted } from 'vue'

export function useVoice(wsUrl) {
  const isConnected = ref(false)
  const isMuted = ref(false)
  const phase = ref('idle')
  const liveUserText = ref('')
  const liveAssistantText = ref('')
  const errorMessage = ref('')
  const ws = ref(null)

  function connect(sessionId, scene, token) {
    // The session token is NOT placed in the URL (proxy/access logs). The
    // backend reads an explicit auth frame before processing any business
    // frame; see server/routes/voice.py.
    errorMessage.value = ''
    const params = new URLSearchParams({ session_id: sessionId, scene })
    const scheme = location.protocol === 'https:' ? 'wss:' : 'ws:'
    const url = wsUrl || `${scheme}//${location.host}/ws/call?${params.toString()}`
    ws.value = new WebSocket(url)
    ws.value.binaryType = 'arraybuffer'

    ws.value.onopen = () => {
      ws.value.send(JSON.stringify({ type: 'auth', session_id: sessionId, token: token || '' }))
      isConnected.value = true
      phase.value = 'listening'
    }
    ws.value.onerror = () => {
      errorMessage.value = '语音连接异常，请稍后重试'
    }
    ws.value.onclose = (event) => {
      isConnected.value = false
      phase.value = 'idle'
      if (event?.code === 4001) {
        errorMessage.value = '语音认证失败，请重新建立会话后重试'
      } else if (event?.code === 1008) {
        errorMessage.value = '语音功能当前未启用'
      } else if (event?.code && event.code !== 1000) {
        errorMessage.value = `语音连接已断开（${event.code}）`
      }
    }

    ws.value.onmessage = (event) => {
      if (typeof event.data === 'string') {
        const msg = JSON.parse(event.data)
        if (msg.type === 'user_text') {
          liveUserText.value = msg.text
          phase.value = 'thinking'
        }
        if (msg.type === 'assistant_text') {
          liveAssistantText.value = msg.text
        }
        if (msg.type === 'tts_start') {
          phase.value = 'speaking'
        }
        if (msg.type === 'tts_end') {
          phase.value = 'listening'
        }
      }
    }
  }

  function sendAudio(pcmFrame) {
    if (ws.value?.readyState === WebSocket.OPEN && !isMuted.value) {
      ws.value.send(pcmFrame)
    }
  }

  function disconnect() {
    ws.value?.close()
    isConnected.value = false
    phase.value = 'idle'
  }

  onUnmounted(disconnect)

  return {
    isConnected,
    isMuted,
    phase,
    liveUserText,
    liveAssistantText,
    errorMessage,
    connect,
    sendAudio,
    disconnect,
  }
}
