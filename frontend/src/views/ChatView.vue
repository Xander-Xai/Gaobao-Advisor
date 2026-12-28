<template>
  <div class="relative flex h-screen overflow-hidden bg-gray-50">
    <AppSidebar
      data-testid="chat-sidebar"
      :class="['w-64 shrink-0 border-r border-gray-200 bg-white lg:flex', showSidebar ? 'flex fixed inset-y-0 left-0 z-40 shadow-lg lg:static lg:shadow-none' : 'hidden']"
    />
    <div class="flex min-w-0 flex-1 flex-col">
      <div class="flex items-center justify-between border-b border-gray-200 bg-white px-3 py-2 lg:hidden">
        <button
          type="button"
          data-testid="toggle-sidebar"
          aria-label="切换会话列表"
          class="rounded border border-gray-200 px-2 py-1 text-xs text-gray-600 hover:bg-gray-50"
          @click="showSidebar = !showSidebar; if (showSidebar) showRightPanel = false"
        >☰ 会话</button>
        <button
          type="button"
          data-testid="toggle-right-panel"
          aria-label="切换用户画像"
          class="rounded border border-gray-200 px-2 py-1 text-xs text-gray-600 hover:bg-gray-50"
          @click="showRightPanel = !showRightPanel; if (showRightPanel) showSidebar = false"
        >画像 ☰</button>
      </div>
      <AppHeader />
      <ChatArea class="flex-1 overflow-y-auto" />
      <ChatResearchRequest />
      <MessageInput />
    </div>
    <AppRightPanel
      data-testid="app-right-panel"
      :class="['w-80 shrink-0 border-l border-gray-200 bg-white lg:block', showRightPanel ? 'block fixed inset-y-0 right-0 z-40 shadow-lg lg:static lg:shadow-none' : 'hidden']"
    />
    <VoiceModal :visible="voiceStore.showModal" />
  </div>
</template>
<script setup>
import { ref } from 'vue'
import AppSidebar from '../components/layout/AppSidebar.vue'
import AppHeader from '../components/layout/AppHeader.vue'
import ChatArea from '../components/chat/ChatArea.vue'
import MessageInput from '../components/chat/MessageInput.vue'
import ChatResearchRequest from '../components/chat/ChatResearchRequest.vue'
import AppRightPanel from '../components/layout/AppRightPanel.vue'
import VoiceModal from '../components/voice/VoiceModal.vue'
import { useVoiceStore } from '../stores/voice'
const voiceStore = useVoiceStore()
const showSidebar = ref(false)
const showRightPanel = ref(false)
</script>
