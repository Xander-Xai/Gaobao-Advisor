<template>
  <div ref="container" class="flex-1 p-4 space-y-4">
    <div v-if="!messages.length" class="flex items-center justify-center h-full text-gray-400">
      <div class="text-center">
        <div class="text-4xl mb-4">&#x1F393;</div>
        <p class="text-lg">您好！我是高考志愿AI顾问</p>
        <p class="text-sm mt-2">请告诉我您的省份、分数和兴趣方向</p>
      </div>
    </div>
    <MessageBubble v-for="(msg, i) in messages" :key="i" :message="{...msg, messageIndex: i, sessionId: chat.currentSessionId, sessionToken: chat.sessionToken}" />
    <div v-if="isStreaming" class="flex items-center gap-2 text-gray-400 text-sm pl-12">
      <span class="animate-pulse">&#x25CF;</span> 正在思考...
    </div>
  </div>
</template>

<script setup>
import { ref, watch, nextTick } from 'vue'
import { storeToRefs } from 'pinia'
import { useChatStore } from '../../stores/chat'
import MessageBubble from './MessageBubble.vue'
const chat = useChatStore()
const container = ref(null)
// Keep the store ref, not a snapshot: `messages` is a per-session getter, and
// switching sessions swaps the underlying array for that session's own view.
const { messages, isStreaming } = storeToRefs(chat)
watch(() => messages.value.length, async () => {
  await nextTick()
  container.value?.scrollTo?.({ top: container.value.scrollHeight, behavior: 'smooth' })
})
</script>
