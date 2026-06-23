<template>
  <div class="page">
    <nav class="nav">
      <router-link to="/dashboard" class="back">← 返回大屏</router-link>
      <h2>💬 智域天图 · 智能问答</h2>
      <div class="status-tag" :class="assistantOk ? 'online' : 'offline'">
        <span class="sdot"></span>
        {{ assistantOk ? '智能助手 · 在线' : '智能助手 · 离线' }}
      </div>
    </nav>

    <div class="chat-layout">
      <aside class="quick-panel">
        <div class="qp-title">💡 快捷提问</div>
        <div class="quick-list">
          <button v-for="q in quickQuestions" :key="q" class="quick-btn" @click="sendQuick(q)">{{ q }}</button>
        </div>
        <div class="qp-title" style="margin-top:1.5rem">📊 数据摘要</div>
        <div class="summary-list">
          <div class="sum-item" v-for="s in summary" :key="s.label">
            <span class="sum-icon">{{ s.icon }}</span>
            <div>
              <span class="sum-val">{{ s.value }}</span>
              <span class="sum-lbl">{{ s.label }}</span>
            </div>
          </div>
        </div>
      </aside>

      <div class="chat-main">
        <div class="messages" ref="msgBox">
          <div v-for="(m,i) in messages" :key="i" class="msg-row" :class="m.role">
            <div class="msg-avatar">{{ m.role==='user'?'👤':'🤖' }}</div>
            <div class="msg-bubble">
              <div v-if="showThinking && m.thinking" class="thinking-block">
                <div class="thinking-label">💭 思考过程</div>
                <div class="thinking-text thinking-history">{{ m.thinking }}</div>
              </div>
              <div class="msg-text">{{ m.content }}</div>
              <div class="msg-time">{{ m.time }}</div>
            </div>
          </div>

          <div v-if="streamMsg" ref="streamRowEl" class="msg-row assistant">
            <div class="msg-avatar">🤖</div>
            <div class="msg-bubble">
              <div v-if="streamMsg.notice" class="stream-notice">{{ streamMsg.notice }}</div>
              <div v-if="showThinking && (streamMsg.thinking || loading)" class="thinking-block streaming">
                <div class="thinking-label">{{ streamMsg.content ? '💭 思考过程' : '💭 思考中' }}</div>
                <div ref="streamThinkingEl" class="thinking-text">
                  {{ streamMsg.thinking || '正在分析，请稍候…' }}
                </div>
              </div>
              <div v-if="streamMsg.content" class="msg-text">
                {{ streamMsg.content }}<span class="stream-cursor">▍</span>
              </div>
              <div class="msg-time">{{ streamMsg.time }}</div>
            </div>
          </div>
          <div v-else-if="loading" class="msg-row assistant">
            <div class="msg-avatar">🤖</div>
            <div class="msg-bubble">
              <div class="typing"><span></span><span></span><span></span></div>
            </div>
          </div>
        </div>
        <div class="input-bar">
          <input
            v-model="input"
            @keyup.enter="send"
            :disabled="loading"
            placeholder="输入气象、空气质量相关问题，按 Enter 发送..."
            class="chat-input"
          />
          <button @click="send" :disabled="loading || !input.trim() || !assistantOk" class="send-btn">
            {{ loading ? '...' : '发送' }}
          </button>
          <button @click="clearChat" class="clear-btn">清空</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, nextTick } from 'vue'
import axios from 'axios'

const messages = ref([
  {
    role: 'assistant',
    content: '你好！我是智域天图智能助手，可解答气象、空气质量、气候趋势、灾害预警与平台功能等相关问题。有什么我能帮你的？',
    time: now(),
  },
])
const input = ref('')
const loading = ref(false)
const streamMsg = ref(null)
const assistantOk = ref(false)
const thinkEnabled = ref(false)
const msgBox = ref(null)
const streamRowEl = ref(null)
const streamThinkingEl = ref(null)

const summary = [
  { icon: '🗺️', label: '覆盖城市', value: '42个' },
  { icon: '🌡️', label: '气象记录', value: '127653条' },
  { icon: '💨', label: '空气记录', value: '159094条' },
  { icon: '📅', label: '数据年限', value: '10年' },
]

const quickQuestions = [
  '上海的空气质量如何？',
  '哪个城市的 AQI 最低？',
  '如何解读 PM2.5 指标？',
  '极端天气有哪些预警类型？',
  '气象数据对农业有什么影响？',
  '航空指数是怎么计算的？',
  '灾害风险指数高意味着什么？',
  '气温预测模型的大致原理是什么？',
]

const showThinking = computed(() => thinkEnabled.value)

function now() {
  return new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
}

const scrollBottom = async () => {
  await nextTick()
  if (streamThinkingEl.value) {
    streamThinkingEl.value.scrollTop = streamThinkingEl.value.scrollHeight
  }
  if (msgBox.value) msgBox.value.scrollTop = msgBox.value.scrollHeight
  if (streamRowEl.value) streamRowEl.value.scrollIntoView({ block: 'end', behavior: 'auto' })
}

const ensureStreamMsg = () => {
  if (!streamMsg.value) {
    streamMsg.value = { thinking: '', content: '', notice: '', time: now() }
  }
}

const consumeSseStream = async (response) => {
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let reply = ''
  let thinking = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const parts = buffer.split('\n\n')
    buffer = parts.pop() || ''
    for (const part of parts) {
      const line = part.trim()
      if (!line.startsWith('data:')) continue
      try {
        const data = JSON.parse(line.slice(5).trim())
        if (data.thinking_clear) {
          thinking = ''
          ensureStreamMsg()
          streamMsg.value.thinking = ''
        }
        if (data.thinking) {
          thinking = data.thinking_replace ? data.thinking : thinking + data.thinking
          ensureStreamMsg()
          streamMsg.value.thinking = thinking
          await scrollBottom()
        }
        if (data.text) {
          reply += data.text
          ensureStreamMsg()
          streamMsg.value.content = reply
          await scrollBottom()
        }
        if (data.notice) {
          ensureStreamMsg()
          streamMsg.value.notice = data.notice
          await scrollBottom()
        }
        if (data.error) {
          reply = data.error
          streamMsg.value = { thinking: '', content: reply, time: now() }
        }
      } catch (_) { /* ignore partial json */ }
    }
  }
  return { content: reply, thinking }
}

const send = async () => {
  if (!input.value.trim() || loading.value || !assistantOk.value) return
  const text = input.value.trim()
  messages.value.push({ role: 'user', content: text, time: now() })
  input.value = ''
  loading.value = true
  streamMsg.value = thinkEnabled.value
    ? { thinking: '', content: '', notice: '', time: now() }
    : null
  scrollBottom()

  let finalContent = ''
  let finalThinking = ''

  try {
    const response = await fetch('/api/ai/chat-stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: text }),
    })
    if (!response.ok) {
      let err = '请求失败，请稍后重试'
      try {
        const j = await response.json()
        err = j.message || err
      } catch (_) {}
      finalContent = err
    } else {
      const result = await consumeSseStream(response)
      finalContent = result.content || '暂未获得回复，请重试。'
      finalThinking = showThinking.value ? (result.thinking || '') : ''
    }
  } catch (_) {
    finalContent = '连接失败，请检查网络与后端服务。'
  }

  loading.value = false
  streamMsg.value = null
  messages.value.push({
    role: 'assistant',
    content: finalContent,
    thinking: finalThinking,
    time: now(),
  })
  scrollBottom()
}

const sendQuick = (q) => { input.value = q; send() }
const clearChat = () => {
  messages.value = [{
    role: 'assistant',
    content: '对话已清空。欢迎继续咨询气象与空气质量相关问题。',
    time: now(),
  }]
}

onMounted(async () => {
  try {
    const statRes = await axios.get('/api/ai/status')
    assistantOk.value = !!statRes.data.available
    thinkEnabled.value = !!statRes.data.think_enabled
  } catch (_) {}
})
</script>

<style scoped>
*{margin:0;padding:0;box-sizing:border-box}
.page{height:100vh;background:#020917;color:#e2e8f0;font-family:'Segoe UI',system-ui,sans-serif;display:flex;flex-direction:column;overflow:hidden}
.nav{display:flex;align-items:center;justify-content:space-between;padding:.75rem 1.5rem;background:rgba(15,23,42,0.95);border-bottom:1px solid rgba(6,182,212,0.2);flex-shrink:0}
.back{color:#06b6d4;text-decoration:none;font-weight:600;font-size:.9rem}
.back:hover{color:#a5f3fc}
.nav h2{font-size:1.1rem;font-weight:700}
.status-tag{display:flex;align-items:center;gap:.4rem;font-size:.8rem;padding:.3rem .75rem;border-radius:1rem}
.status-tag.online{background:rgba(16,185,129,0.15);color:#10b981;border:1px solid rgba(16,185,129,0.3)}
.status-tag.offline{background:rgba(239,68,68,0.15);color:#ef4444;border:1px solid rgba(239,68,68,0.3)}
.sdot{width:.5rem;height:.5rem;border-radius:50%;background:currentColor;animation:pulse 2s infinite}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.4}}

.chat-layout{display:flex;flex:1;overflow:hidden}
.quick-panel{width:220px;flex-shrink:0;padding:1rem;border-right:1px solid rgba(6,182,212,0.15);overflow-y:auto;background:rgba(15,23,42,0.5)}
.qp-title{font-size:.75rem;font-weight:700;color:#64748b;text-transform:uppercase;letter-spacing:.08em;margin-bottom:.6rem}
.quick-list{display:flex;flex-direction:column;gap:.4rem}
.quick-btn{padding:.45rem .7rem;background:rgba(6,182,212,0.06);border:1px solid rgba(6,182,212,0.15);border-radius:.45rem;color:#94a3b8;font-size:.75rem;text-align:left;cursor:pointer;transition:all .2s;line-height:1.4}
.quick-btn:hover{background:rgba(6,182,212,0.15);color:#e2e8f0;border-color:rgba(6,182,212,0.4)}
.summary-list{display:flex;flex-direction:column;gap:.5rem}
.sum-item{display:flex;align-items:center;gap:.5rem;padding:.4rem .5rem;background:rgba(6,182,212,0.04);border-radius:.4rem}
.sum-icon{font-size:1.1rem}
.sum-val{display:block;font-size:.85rem;font-weight:700;color:#06b6d4}
.sum-lbl{display:block;font-size:.65rem;color:#64748b}

.chat-main{flex:1;display:flex;flex-direction:column;overflow:hidden}
.messages{flex:1;overflow-y:auto;padding:1rem;display:flex;flex-direction:column;gap:.75rem}
.msg-row{display:flex;gap:.6rem;max-width:85%}
.msg-row.user{align-self:flex-end;flex-direction:row-reverse}
.msg-avatar{width:2rem;height:2rem;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:1rem;flex-shrink:0;background:rgba(15,23,42,0.8);border:1px solid rgba(6,182,212,0.2)}
.msg-bubble{display:flex;flex-direction:column;gap:.25rem}
.msg-text{padding:.65rem .9rem;border-radius:.75rem;font-size:.875rem;line-height:1.6;white-space:pre-wrap;word-break:break-word}
.user .msg-text{background:linear-gradient(135deg,#1e40af,#312e81);border-radius:.75rem .75rem 0 .75rem}
.assistant .msg-text{background:rgba(15,23,42,0.9);border:1px solid rgba(6,182,212,0.15);border-radius:.75rem .75rem .75rem 0}
.msg-time{font-size:.65rem;color:#475569}
.user .msg-time{text-align:right}

.typing{display:flex;gap:.3rem;padding:.65rem .9rem;background:rgba(15,23,42,0.9);border:1px solid rgba(6,182,212,0.15);border-radius:.75rem;width:fit-content}
.typing span{width:.5rem;height:.5rem;border-radius:50%;background:#06b6d4;animation:bounce .8s infinite}
.typing span:nth-child(2){animation-delay:.15s}
.typing span:nth-child(3){animation-delay:.3s}
@keyframes bounce{0%,80%,100%{transform:translateY(0)}40%{transform:translateY(-6px)}}

.input-bar{padding:.75rem 1rem;border-top:1px solid rgba(6,182,212,0.15);display:flex;gap:.5rem;background:rgba(15,23,42,0.9);flex-shrink:0}
.chat-input{flex:1;padding:.6rem 1rem;background:rgba(2,9,23,0.8);border:1px solid rgba(6,182,212,0.25);border-radius:.5rem;color:#e2e8f0;font-size:.875rem;outline:none;transition:border-color .2s}
.chat-input:focus{border-color:rgba(6,182,212,0.6)}
.chat-input::placeholder{color:#475569}
.send-btn{padding:.6rem 1.2rem;background:linear-gradient(135deg,#0284c7,#7c3aed);border:none;border-radius:.5rem;color:white;font-weight:600;font-size:.85rem;cursor:pointer;transition:all .2s;white-space:nowrap}
.send-btn:hover:not(:disabled){opacity:.85;transform:translateY(-1px)}
.send-btn:disabled{opacity:.4;cursor:not-allowed}
.clear-btn{padding:.6rem .9rem;background:rgba(239,68,68,0.1);border:1px solid rgba(239,68,68,0.25);border-radius:.5rem;color:#f87171;font-size:.85rem;cursor:pointer;transition:all .2s}
.clear-btn:hover{background:rgba(239,68,68,0.2)}
.stream-cursor{color:#06b6d4;animation:blink 1s step-end infinite}
@keyframes blink{50%{opacity:0}}
.thinking-block{margin-bottom:.5rem;padding:.5rem .65rem;border-radius:.5rem;background:rgba(139,92,246,0.08);border:1px solid rgba(139,92,246,0.25)}
.thinking-block.streaming{border-color:rgba(139,92,246,0.4)}
.thinking-label{font-size:.7rem;font-weight:700;color:#a78bfa;margin-bottom:.35rem}
.thinking-text{font-size:.78rem;line-height:1.55;color:#94a3b8;white-space:pre-wrap;word-break:break-word;overflow-y:auto}
.thinking-block.streaming .thinking-text{max-height:min(50vh,480px)}
.thinking-text.thinking-history{max-height:min(45vh,420px)}
.stream-notice{margin-bottom:.5rem;font-size:.78rem;color:#fbbf24;line-height:1.5}
</style>
