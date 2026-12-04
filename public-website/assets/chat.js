(() => {
  'use strict'
  const form = document.getElementById('web-chat-form')
  if (!form) return
  const input = document.getElementById('web-chat-input')
  const consent = document.getElementById('web-chat-consent')
  const send = document.getElementById('web-chat-send')
  const reset = document.getElementById('web-chat-reset')
  const messages = document.getElementById('web-chat-messages')
  const status = document.getElementById('web-chat-status')
  const STORAGE = 'logistics_web_chat_v1'
  const SESSION_TTL = 30 * 24 * 60 * 60 * 1000
  const quotePanel = document.createElement('div')
  quotePanel.id = 'web-chat-quotes'
  messages.after(quotePanel)
  let customerNo = null
  window.logisticsHandoff.renderQuotes(quotePanel, [], null)
  const API = '/logistics_ai_agent/api/web-chat/'
  let token = null, busy = false, generation = 0, retry = null
  let seenQuotes = new Set()
  let knownMessages = []
  let manual = false

  function randomToken() {
    return Array.from(crypto.getRandomValues(new Uint8Array(32)), b => b.toString(16).padStart(2, '0')).join('')
  }
  function save() {
    try { localStorage.setItem(STORAGE, JSON.stringify({token, seenQuotes: [...seenQuotes], expiresAt: Date.now() + SESSION_TTL})) } catch (_) {}
  }
  function setBusy(value) {
    busy = value
    send.disabled = value || manual
    input.disabled = value
    reset.disabled = value
  }
  async function request(route, body) {
    const controller = new AbortController()
    const timeout = setTimeout(() => controller.abort(), 15000)
    try {
      const response = await fetch(API + route, {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        credentials: 'same-origin', cache: 'no-store', signal: controller.signal,
        body: JSON.stringify(body)
      })
      if (!response.ok) throw new Error('HTTP ' + response.status)
      return await response.json()
    } finally { clearTimeout(timeout) }
  }
  function render(history) {
    messages.replaceChildren()
    for (const m of history) {
      const node = document.createElement('div')
      node.className = 'web-chat-message ' + (m.role === 'user' ? 'user' : 'assistant')
      node.textContent = m.content
      messages.append(node)
    }
    knownMessages = history
    messages.scrollTop = messages.scrollHeight
  }
  async function refresh(activeGeneration, track) {
    const data = await request('history', {session_token: token})
    if (activeGeneration !== generation) return null
    render(data.messages || [])
    customerNo = data.customer_no || null
    window.logisticsHandoff.renderQuotes(quotePanel, data.quotes || [], customerNo)
    const floating = document.getElementById('wa-contact-float')
    if (floating && customerNo) floating.href = window.logisticsHandoff.contact(customerNo).href
    for (const id of data.quote_ids || []) {
      if (!seenQuotes.has(id)) {
        // Initial history restoration never backfills conversions.
        if (track) {
          try { window.logisticsAds?.reportWebQuote(id) } catch (_) {}
        }
        seenQuotes.add(id)
      }
    }
    save()
    manual = Boolean(data.manual_mode)
    return data
  }
  async function poll(activeGeneration, track) {
    for (let i = 0; i < 90; i++) {
      if (activeGeneration !== generation) return
      let data
      try { data = await refresh(activeGeneration, track) }
      catch (_) {
        if (i >= 5) throw new Error('history unavailable')
        await new Promise(resolve => setTimeout(resolve, 2000))
        continue
      }
      if (!data) return
      if (data.manual_mode) {
        status.textContent = '此需求需要人工確認，請使用下方聯絡方式進一步查詢。'
        return
      }
      if (data.status === 'FAILED') {
        status.textContent = '暫時未能處理此查詢，請重試或使用自助報價。'
        return
      }
      if (!['PENDING','PROCESSING'].includes(data.status)) {
        status.textContent = ''
        return
      }
      status.textContent = '正在處理您的查詢…'
      await new Promise(resolve => setTimeout(resolve, 2000))
    }
    status.textContent = '處理時間較長，重新整理本頁可查看回覆。'
  }
  form.addEventListener('submit', async event => {
    event.preventDefault()
    const content = input.value.trim()
    if (!content || !consent.checked || busy || manual) return
    token ||= randomToken()
    save()
    try { window.logisticsAds?.reportChatStart() } catch (_) {}
    const current = generation
    const requestId = retry?.content === content ? retry.id : crypto.randomUUID()
    retry = {content, id: requestId}
    setBusy(true)
    status.textContent = '正在發送查詢…'
    try {
      await request('message', {session_token: token, request_id: requestId, content})
      retry = null
      input.value = ''
      await poll(current, true)
    } catch (_) {
      status.textContent = '查詢服務暫時不可用。請重試，或使用自助報價工具。'
    } finally { if (current === generation) setBusy(false) }
  })
  reset.addEventListener('click', () => {
    generation++
    token = null
    retry = null
    manual = false
    seenQuotes.clear()
    try { localStorage.removeItem(STORAGE); sessionStorage.removeItem(STORAGE); sessionStorage.removeItem('logistics_self_quote_v1') } catch (_) {}
    customerNo = null
    window.logisticsHandoff.renderQuotes(quotePanel, [], null)
    const floating = document.getElementById('wa-contact-float')
    if (floating) floating.href = window.logisticsHandoff.contact(null).href
    render([])
    status.textContent = ''
    input.value = ''
    consent.checked = false
    setBusy(false)
  })
  try {
    const old = sessionStorage.getItem(STORAGE)
    const stored = JSON.parse(localStorage.getItem(STORAGE) || old || 'null')
    if (stored && /^[a-f0-9]{64}$/.test(stored.token) && (stored.expiresAt > Date.now() || (!stored.expiresAt && old))) {
      token = stored.token
      seenQuotes = new Set(stored.seenQuotes || [])
      consent.checked = true
      save()
      sessionStorage.removeItem(STORAGE)
      setBusy(true)
      poll(generation, false).catch(() => {status.textContent = '暫時無法恢復對話。'})
        .finally(() => setBusy(false))
    } else {
      localStorage.removeItem(STORAGE)
      sessionStorage.removeItem(STORAGE)
    }
  } catch (_) {}
})()
