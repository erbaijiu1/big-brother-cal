(() => {
  'use strict'
  const form = document.getElementById('web-chat-form')
  if (!form) return
  const input = document.getElementById('web-chat-input')
  const send = document.getElementById('web-chat-send')
  const reset = document.getElementById('web-chat-reset')
  const messages = document.getElementById('web-chat-messages')
  const status = document.getElementById('web-chat-status')
  const intro = document.getElementById('web-chat-intro')
  const STORAGE = 'logistics_web_chat_v1'
  const SESSION_TTL = 30 * 24 * 60 * 60 * 1000
  const quotePanel = document.createElement('div')
  quotePanel.id = 'web-chat-quotes'
  quotePanel.hidden = true
  messages.after(quotePanel)
  let customerNo = null
  window.logisticsHandoff.renderChatHandoff(quotePanel, [], null)
  const API = '/logistics_ai_agent/api/web-chat/'
  let token = null, generation = 0
  let monitorTask = null
  let progressTimer = null, progressStartedAt = 0
  let sendingCount = 0
  const PROGRESS_STAGES = [
    [0, '收到您的需求，正在核對貨類與路線…'],
    [5000, '正在核算中港運費與香港派送明細…'],
    [11000, '正在整理報價回覆，請稍候片刻…'],
    [18000, '查詢資料較細，正在為您核實中；如趕時間亦可直接點 WhatsApp 聯絡客服…']
  ]
  function setStatus(text, loading = false) {
    status.className = loading ? 'is-loading' : ''
    status.textContent = text
  }
  function stopProgress() {
    if (progressTimer) { clearTimeout(progressTimer); progressTimer = null }
    progressStartedAt = 0
  }
  function scheduleProgress(activeGeneration) {
    if (activeGeneration !== generation) { stopProgress(); return }
    const elapsed = Date.now() - progressStartedAt
    let message = PROGRESS_STAGES[0][1]
    let nextThreshold = null
    for (const [threshold, text] of PROGRESS_STAGES) {
      if (elapsed >= threshold) message = text
      else if (nextThreshold === null) nextThreshold = threshold
    }
    setStatus(message, true)
    if (nextThreshold !== null) {
      progressTimer = setTimeout(() => scheduleProgress(activeGeneration), nextThreshold - elapsed + 20)
    } else {
      progressTimer = null
    }
  }
  function startProgress(activeGeneration) {
    if (progressStartedAt) return
    progressStartedAt = Date.now()
    scheduleProgress(activeGeneration)
  }
  let seenQuotes = new Set()
  let knownMessages = []
  let historyAligned = false
  let userTurnCount = 0
  let returningSession = false

  // Cross-page anchors must work even without a stored conversation.
  const entry = window.location?.hash
  const target = ['#web-chat', '#quote'].includes(entry) && document.getElementById(entry.slice(1))
  let userMoved = false
  function alignEntry() {
    if (!target || userMoved) return
    window.requestAnimationFrame(() => {
      if (userMoved || window.location.hash !== entry) return
      const bottom = document.querySelector('.site-header').getBoundingClientRect().bottom
      const delta = target.getBoundingClientRect().top - bottom - 12
      if (Math.abs(delta) > 1) window.scrollBy({top: delta, behavior: 'instant'})
    })
  }
  if (target) {
    for (const event of ['pointerdown', 'wheel', 'touchstart', 'keydown', 'hashchange']) {
      window.addEventListener(event, () => { userMoved = true }, {once: true, passive: true})
    }
    window.addEventListener('pageshow', event => {
      if (!event.persisted) alignEntry()
    }, {once: true})
    document.fonts?.ready.then(alignEntry)
  }

  function resizeInput() {
    input.style.height = 'auto'
    input.style.height = Math.min(input.scrollHeight, 144) + 'px'
  }
  input.addEventListener('input', resizeInput)
  resizeInput()

  function randomToken() {
    return Array.from(crypto.getRandomValues(new Uint8Array(32)), b => b.toString(16).padStart(2, '0')).join('')
  }
  function save() {
    try { localStorage.setItem(STORAGE, JSON.stringify({token, seenQuotes: [...seenQuotes], expiresAt: Date.now() + SESSION_TTL})) } catch (_) {}
  }
  function setBusy() {
    send.disabled = false
    reset.disabled = false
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
    const previousTop = messages.scrollTop
    const readingHistory = knownMessages.length && messages.scrollHeight - messages.clientHeight - previousTop > 24
    messages.replaceChildren()
    for (const m of history) {
      const node = document.createElement('div')
      node.className = 'web-chat-message ' + (m.role === 'user' ? 'user' : 'assistant')
      node.textContent = m.content
      messages.append(node)
    }
    knownMessages = history
    intro.hidden = history.length > 0
    messages.scrollTop = readingHistory ? previousTop : messages.scrollHeight
  }
  async function refresh(activeGeneration, track) {
    const data = await request('history', {session_token: token})
    if (activeGeneration !== generation) return null
    const history = data.messages || []
    customerNo = data.customer_no || null
    window.logisticsHandoff.renderChatHandoff(quotePanel, data.quotes || [], customerNo)
    const hasQuote = (data.quotes?.[0]?.options || []).some(option => Number(option.total_price) > 0)
    const mentionsWhatsApp = history.some(message => message.role === 'assistant' && /WhatsApp/i.test(message.content))
    quotePanel.hidden = !(hasQuote || data.handoff_required || mentionsWhatsApp)
    render(history)
    if (!userTurnCount) {
      userTurnCount = history.filter(message => message.role === 'user').length
    }
    if (!track && !historyAligned) {
      historyAligned = true
      alignEntry()
    }
    const floating = document.getElementById('wa-contact-float')
    if (floating && customerNo) floating.href = window.logisticsHandoff.contact(customerNo).href
    for (const id of data.quote_ids || []) {
      if (!seenQuotes.has(id)) {
        // Initial history restoration never backfills conversions.
        if (track) {
          const quote = (data.quotes || []).find(item => item.quote_id === id)
          try { window.logisticsAnalytics?.trackEvent('ai_quote_success', { quoteId: id, quoteNo: quote?.quote_no }) } catch (_) {}
        }
        seenQuotes.add(id)
      }
    }
    save()
    send.disabled = false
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
      if (data.status === 'FAILED') {
        stopProgress()
        setStatus('暫時未能處理此查詢，請重試或使用自助報價。', false)
        if (track) try { window.logisticsAnalytics?.trackEvent('chat_error', { stage: 'backend_failed' }) } catch (_) {}
        return
      }
      if (!['PENDING','PROCESSING'].includes(data.status)) {
        stopProgress()
        setStatus('', false)
        return
      }
      startProgress(activeGeneration)
      await new Promise(resolve => setTimeout(resolve, 2000))
    }
    stopProgress()
    setStatus('處理時間較長，重新整理本頁可查看回覆。', false)
    if (track) try { window.logisticsAnalytics?.trackEvent('chat_error', { stage: 'timeout' }) } catch (_) {}
  }
  form.addEventListener('submit', async event => {
    event.preventDefault()
    const content = input.value.trim()
    if (!content) return
    token ||= randomToken()
    save()
    userTurnCount += 1
    try { window.logisticsAnalytics?.trackEvent('chat_start', { returning: returningSession }) } catch (_) {}
    try { window.logisticsAnalytics?.trackEvent('chat_message_send', { turnIndex: userTurnCount }) } catch (_) {}
    input.value = ''
    resizeInput()
    sendMessage(content, crypto.randomUUID(), generation)
  })
  async function sendMessage(content, requestId, current) {
    sendingCount++
    stopProgress()
    setStatus('正在傳送查詢…', true)
    try {
      await request('message', {session_token: token, request_id: requestId, content})
      if (current === generation) startMonitor(current, true)
    } catch (_) {
      if (current === generation) {
        stopProgress()
        setStatus('查詢服務暫時不可用，請重試。', false)
        try { window.logisticsAnalytics?.trackEvent('chat_error', { stage: 'send_failed' }) } catch (_) {}
      }
    } finally {
      sendingCount--
      if (current === generation) send.disabled = false
    }
  }
  function startMonitor(current, track) {
    if (current !== generation || monitorTask) return
    const task = poll(current, track)
      .catch(() => {
        if (current === generation) {
          stopProgress()
          setStatus('查詢服務暫時不可用，請重試。', false)
          if (track) try { window.logisticsAnalytics?.trackEvent('chat_error', { stage: 'poll_failed' }) } catch (_) {}
        }
      })
      .finally(() => {
        if (monitorTask === task) monitorTask = null
        if (current === generation && sendingCount === 0 && !monitorTask) {
          // A message can arrive as the previous monitor is completing.
          refresh(current, false).then(data => {
            if (data && ['PENDING', 'PROCESSING'].includes(data.status)) startMonitor(current, track)
          }).catch(() => {})
        }
      })
    monitorTask = task
  }
  reset.addEventListener('click', () => {
    generation++
    token = null
    monitorTask = null
    seenQuotes.clear()
    userTurnCount = 0
    returningSession = false
    try { localStorage.removeItem(STORAGE); sessionStorage.removeItem(STORAGE); sessionStorage.removeItem('logistics_self_quote_v1') } catch (_) {}
    customerNo = null
    window.logisticsHandoff.renderChatHandoff(quotePanel, [], null)
    quotePanel.hidden = true
    const floating = document.getElementById('wa-contact-float')
    if (floating) floating.href = window.logisticsHandoff.contact(null).href
    render([])
    stopProgress()
    setStatus('', false)
    input.value = ''
    resizeInput()
    input.focus()
    setBusy(false)
  })
  try {
    const old = sessionStorage.getItem(STORAGE)
    const stored = JSON.parse(localStorage.getItem(STORAGE) || old || 'null')
    if (stored && /^[a-f0-9]{64}$/.test(stored.token) && (stored.expiresAt > Date.now() || (!stored.expiresAt && old))) {
      token = stored.token
      seenQuotes = new Set(stored.seenQuotes || [])
      returningSession = true
      save()
      sessionStorage.removeItem(STORAGE)
      startMonitor(generation, false)
    } else {
      localStorage.removeItem(STORAGE)
      sessionStorage.removeItem(STORAGE)
    }
  } catch (_) {}
})()
