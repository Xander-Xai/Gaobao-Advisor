import { defineStore } from 'pinia'
import { computed, reactive, ref, watch } from 'vue'
import { chatAPI } from '../api/client'
import { useSceneStore } from './scene'

// Bucket used before any session is selected (direct test/component use).
const UNBOUND_VIEW = ''

export const useChatStore = defineStore('chat', () => {
  const sessions = ref([])
  const currentSessionId = ref(null)
  const isStreaming = ref(false)
  // HMAC session token returned by the backend in the SSE `done` event.
  // Required to call /api/v1/profile/* and the /ws/call voice endpoint.
  const sessionTokens = ref({}) // Private, in-memory credentials by server-owned session ID.
  const idempotentSessions = new Set() // Capability advertised by a successful server turn.
  // Last user-visible stream/network error. Cleared at the start of each turn.
  const lastError = ref(null)

  // Per-session message arrays and slot snapshots. They are exposed through
  // the computed `messages` / `slots` getters below so the public store API
  // stays stable while different sessions never share a view.
  const messagesBySession = reactive(new Map())
  const slotsBySession = reactive(new Map())
  const viewKey = id => id ?? UNBOUND_VIEW
  const messagesView = id => {
    const key = viewKey(id)
    let view = messagesBySession.get(key)
    if (!view) {
      view = reactive([])
      messagesBySession.set(key, view)
    }
    return view
  }
  const slotsView = id => {
    const key = viewKey(id)
    let view = slotsBySession.get(key)
    if (!view) {
      view = reactive({})
      slotsBySession.set(key, view)
    }
    return view
  }
  const setSlotsForSession = (id, data) => {
    slotsBySession.set(viewKey(id), data && typeof data === 'object' ? data : {})
  }

  // Stable fallbacks for a session ID selected without a sessions entry (some
  // callers assign currentSessionId directly). The sync watcher below normally
  // materializes a real bucket first; these only prevent throwing.
  const EMPTY_MESSAGES = reactive([])
  const EMPTY_SLOTS = reactive({})
  const messages = computed({
    get: () => messagesBySession.get(viewKey(currentSessionId.value)) || EMPTY_MESSAGES,
    set: view => messagesBySession.set(viewKey(currentSessionId.value), Array.isArray(view) ? view : []),
  })
  const slots = computed({
    get: () => slotsBySession.get(viewKey(currentSessionId.value)) || EMPTY_SLOTS,
    set: view => setSlotsForSession(currentSessionId.value, view),
  })
  // The credential always follows the currently selected server session ID.
  // The writable setter keeps direct `store.sessionToken = ...` use working
  // while still storing the value in the session-keyed map.
  const sessionToken = computed({
    get() {
      return sessionTokens.value[viewKey(currentSessionId.value)] || null
    },
    set(token) {
      const key = viewKey(currentSessionId.value)
      if (token === null || token === undefined || token === '') delete sessionTokens.value[key]
      else sessionTokens.value[key] = token
    },
  })

  let viewEpoch = 0
  // Materialize the selected session's view synchronously so a direct
  // `store.currentSessionId = id` assignment has a stable messages/slots view.
  watch(currentSessionId, id => {
    viewEpoch += 1
    messagesView(id)
    slotsView(id)
  }, { flush: 'sync' })

  // Move a placeholder session's view (messages, slots, token) to the
  // server-assigned ID without detaching the in-progress turn's array.
  function bindSessionView(fromId, toId) {
    if (!fromId || fromId === toId) return
    const fromKey = viewKey(fromId)
    const toKey = viewKey(toId)
    const sessionMessages = messagesBySession.get(fromKey)
    if (sessionMessages) {
      messagesBySession.delete(fromKey)
      messagesBySession.set(toKey, sessionMessages)
    }
    const sessionSlots = slotsBySession.get(fromKey)
    if (sessionSlots) {
      slotsBySession.delete(fromKey)
      slotsBySession.set(toKey, sessionSlots)
    }
    if (Object.prototype.hasOwnProperty.call(sessionTokens.value, fromKey)) {
      sessionTokens.value[toKey] = sessionTokens.value[fromKey]
      delete sessionTokens.value[fromKey]
    }
    if (idempotentSessions.has(fromId)) {
      idempotentSessions.delete(fromId)
      idempotentSessions.add(toId)
    }
  }

  // Explicit opt-in capability; never written to local/session storage.
  let memoryCredential = null
  const memoryEnabled = ref(false)
  function setMemoryCredential(token) {
    if (token !== null && !/^mem1_[A-Za-z0-9_-]{64}$/.test(token)) throw new Error('Invalid memory credential')
    memoryCredential = token
    memoryEnabled.value = Boolean(token)
  }

  const currentScene = computed(() => {
    const entry = sessions.value.find(s => s.id === currentSessionId.value)
    return entry?.scene || useSceneStore().current || 'gaokao'
  })

  function createSession(scene = null) {
    const sceneStore = useSceneStore()
    const resolvedScene = scene || sceneStore.current || 'gaokao'
    if (scene && sceneStore.current !== scene) sceneStore.switchScene(scene)
    const prefix = `session-${Date.now()}`
    let id = prefix
    for (let i = 1; sessions.value.some(s => s.id === id); i++) id = `${prefix}-${i}`
    sessions.value.unshift({ id, scene: resolvedScene, title: '新对话', createdAt: new Date() })
    messagesView(id)
    slotsView(id)
    currentSessionId.value = id
    lastError.value = null
    return id
  }

  async function sendMessage(text, scene = null) {
    if (isStreaming.value) return // Only one in-flight stream owns this global message view.
    if (!currentSessionId.value) createSession(scene)
    const initiatingId = currentSessionId.value
    const sessionEntry = sessions.value.find(s => s.id === initiatingId)
    const activeScene = scene || useSceneStore().current || sessionEntry?.scene || 'gaokao'
    if (sessionEntry && scene) sessionEntry.scene = scene
    // Bind this turn to the initiating session's own views. Guards below still
    // check `isCurrent()`, but every write targets this session explicitly so
    // a later selection change can never redirect it into another session.
    const initiatingMessages = messagesView(initiatingId)
    const credential = sessionTokens.value[initiatingId] || null
    const epoch = viewEpoch
    const isCurrent = () => currentSessionId.value === initiatingId && viewEpoch === epoch
    const memory = memoryCredential
    const originalSlots = JSON.parse(JSON.stringify(slotsView(initiatingId)))
    const key = credential && !memory && idempotentSessions.has(initiatingId) && globalThis.crypto?.getRandomValues
      ? Array.from(globalThis.crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, '0')).join('')
      : null
    isStreaming.value = true
    lastError.value = null
    initiatingMessages.push({ role: 'user', content: text })
    let assistantContent = ''
    let doneReceived = false
    let serverError = false
    let nextSlots = null
    const assistantIndex = initiatingMessages.length
    // Metadata may arrive before the first token (sources/rag_status) — buffer
    // it and fold it onto the assistant message once it exists.
    const pending = {
      sources: null,
      ragStatus: null,
      structured: null,
      degraded: false,
      qualityGrade: null,
      rewritten: false,
      researchIntent: null,
    }

    const findAssistant = () => initiatingMessages[initiatingMessages.length - 1]
    const applyPendingMeta = msg => {
      if (!msg || msg.role !== 'assistant') return
      if (pending.sources) msg.sources = pending.sources
      if (pending.ragStatus) msg.ragStatus = pending.ragStatus
      if (pending.structured) msg.structured = pending.structured
      if (pending.degraded) {
        msg.degraded = true
        if (pending.degradedMessage) msg.degradedMessage = pending.degradedMessage
      }
      if (pending.qualityGrade !== null) msg.qualityGrade = pending.qualityGrade
      if (pending.rewritten) msg.rewritten = true
      if (pending.researchIntent !== null) msg.researchIntent = pending.researchIntent
    }

    const applyEvent = event => {
      if (doneReceived || serverError) return
      if (event.type === 'done') {
        if (key && (event.idempotency_supported !== true || event.session_id !== initiatingId || !event.session_token || !event.message_id)) {
          serverError = true
          if (isCurrent()) lastError.value = '服务器幂等能力或会话不一致，请核对历史记录'
          idempotentSessions.delete(initiatingId)
          return
        }
        // A different session may have been selected while fetch was in-flight.
        // Only the session which *initiated* the request may be updated; the
        // selected session's view must remain untouched.
        const ownsView = isCurrent()
        doneReceived = true
        const issuedId = event.session_id || initiatingId
        const entry = sessions.value.find(s => s.id === initiatingId)
        if (entry) entry.id = issuedId
        // Rename the per-session view so switching back later restores the
        // same messages/slots under the server-assigned ID.
        bindSessionView(initiatingId, issuedId)
        if (event.session_token) sessionTokens.value[issuedId] = event.session_token
        else if (ownsView) delete sessionTokens.value[issuedId]
        if (event.idempotency_supported === true && event.session_token) idempotentSessions.add(issuedId)
        else idempotentSessions.delete(issuedId)
        if (ownsView) {
          if (key && nextSlots !== null) setSlotsForSession(issuedId, nextSlots)
          if (key && findAssistant()?.role === 'assistant') findAssistant().messageId = event.message_id
          currentSessionId.value = issuedId
        }
        return
      }
      // Never write one session's reply or slots into a newly selected session.
      if (event.type === 'error' && !isCurrent()) serverError = true
      if (!isCurrent()) return
      if (event.type === 'token') {
        assistantContent += event.content
        const last = findAssistant()
        if (last?.role === 'assistant') {
          last.content = assistantContent
        } else {
          initiatingMessages.push({
            role: 'assistant',
            content: assistantContent,
            qualityGrade: null,
            rewritten: false,
          })
          applyPendingMeta(findAssistant())
        }
      } else if (event.type === 'slots') {
        if (key) nextSlots = event.data
        else setSlotsForSession(initiatingId, event.data)
      } else if (event.type === 'quality') {
        pending.qualityGrade = event.grade || null
        pending.rewritten = event.rewritten || false
        const last = findAssistant()
        if (last?.role === 'assistant') last.qualityGrade = pending.qualityGrade
      } else if (event.type === 'structured') {
        // Backend emits this before the first token. Buffer it until an
        // assistant bubble exists, then fold it onto that message.
        pending.structured = event.result || null
        applyPendingMeta(findAssistant())
      } else if (event.type === 'sources') {
        pending.sources = Array.isArray(event.data) ? event.data : []
        applyPendingMeta(findAssistant())
      } else if (event.type === 'rag_status') {
        pending.ragStatus = { state: event.state, reason: event.reason || '' }
        applyPendingMeta(findAssistant())
      } else if (event.type === 'degraded') {
        pending.degraded = true
        pending.degradedMessage = event.message || pending.degradedMessage || ''
        applyPendingMeta(findAssistant())
      } else if (event.type === 'research_intent') {
        pending.researchIntent = event.enabled === true
          ? { enabled: true }
          : { enabled: false, reasons: Array.isArray(event.reasons) ? event.reasons : [] }
        applyPendingMeta(findAssistant())
      } else if (event.type === 'error') {
        serverError = true
        // A server-declared failure is never a successful turn.
        lastError.value = event.message || '服务暂时不可用，请稍后重试'
        initiatingMessages.push({
          role: 'assistant',
          content: lastError.value,
          error: true,
          qualityGrade: null,
          rewritten: false,
        })
      }
    }

    // Mark whatever partial answer exists as an error/incomplete reply, without
    // discarding already-streamed content.
    const markFailed = fallbackMessage => {
      const last = findAssistant()
      if (last?.role === 'assistant') {
        if (!last.error) last.incomplete = true
      } else {
        initiatingMessages.push({
          role: 'assistant',
          content: fallbackMessage,
          error: true,
          qualityGrade: null,
          rewritten: false,
        })
      }
    }

    try {
      // Retry only a transport failure or EOF, only with an advertised durable
      // receipt, and only while the initiating view still owns the turn.
      const options = { onEvent: applyEvent, ...(memory ? { memoryToken: memory } : {}), ...(key ? { idempotencyKey: key } : {}) }
      for (let attempt = 0; attempt < 2; attempt++) {
        try {
          await chatAPI.send(initiatingId, text, originalSlots, activeScene, credential, options)
        } catch (error) {
          if (doneReceived) break
          if (!(key && attempt === 0 && isCurrent() && !serverError && error.retryableTransport === true)) throw error
        }
        if (doneReceived || serverError || !key || attempt !== 0 || !isCurrent()) break
        // Replay begins from byte zero. Remove only this turn's assistant
        // output; never append a second user message or apply partial slots.
        initiatingMessages.splice(assistantIndex)
        assistantContent = ''
        nextSlots = null
        Object.assign(pending, {
          sources: null, ragStatus: null, structured: null, degraded: false,
          qualityGrade: null, rewritten: false, researchIntent: null,
        })
      }

      // The backend always terminates a stream with an explicit `done`. If it
      // never arrived (connection cut, proxy timeout), do not present the turn
      // as a completed, persisted answer. Only the session that initiated the
      // request may be touched — a request that ends after the user switched
      // sessions must not mutate the now-selected session's view.
      if (!doneReceived && isCurrent()) {
        if (!lastError.value) lastError.value = '连接中断，回复可能不完整'
        markFailed(lastError.value)
      }
    } catch (err) {
      // Same isolation rule as above: a failed background request must never
      // surface its error or mutate messages/slots of a different session.
      if (isCurrent()) {
        lastError.value = err?.message || '服务暂时不可用'
        markFailed(lastError.value)
      }
    } finally {
      isStreaming.value = false
    }
  }

  return {
    sessions,
    currentSessionId,
    currentScene,
    messages,
    isStreaming,
    slots,
    sessionToken,
    lastError,
    memoryEnabled,
    setMemoryCredential,
    createSession,
    sendMessage,
  }
})
