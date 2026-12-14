(() => {
  'use strict'

  // Only the server-generated quote number is sent as a variable label;
  // customer details, free text and arbitrary caller values stay local.
  const events = {
    quote_success: { category: 'quote', action: 'success', label: 'self_service' },
    ai_quote_success: { category: 'quote', action: 'success', label: 'ai_chat' },
    whatsapp_click: { category: 'contact', action: 'whatsapp_click' },
    phone_click: { category: 'contact', action: 'phone_click', label: 'contact' },
    chat_start: { category: 'contact', action: 'chat_start', label: 'ai_chat' }
  }
  const baiduSent = new Set()

  function trackEvent(name, details = {}) {
    if (!Object.prototype.hasOwnProperty.call(events, name)) return false
    const event = events[name]
    if (!details || typeof details !== 'object') return false

    let reported = false
    try {
      const ads = window.logisticsAds
      if (name === 'quote_success') reported = ads?.reportQuote(details.request, details.quotes) === true
      if (name === 'ai_quote_success') reported = ads?.reportWebQuote(details.quoteId) === true
      if (name === 'whatsapp_click') reported = ads?.reportWhatsAppClick(details.kind) === true
      if (name === 'chat_start') reported = ads?.reportChatStart() === true
    } catch (error) {
      console.warn('Google Ads reporting failed', error)
    }

    if (window.location.protocol !== 'https:' ||
        window.location.hostname !== 'www.yjhcai.cn') return reported
    try {
      if (window.localStorage.getItem('logistics_measurement_consent_v2') !== 'granted' ||
          !Array.isArray(window._hmt)) return reported
      let key = null
      if (name === 'quote_success') {
        if (!details.request || !Array.isArray(details.quotes) ||
            !details.quotes.some(q => Number.isFinite(Number(q?.total_price)) && Number(q.total_price) > 0)) return reported
        key = typeof details.quoteNo === 'string' && /^QUO-[A-F0-9]{16}$/.test(details.quoteNo)
          ? 'quote-no:' + details.quoteNo : 'quote:' + JSON.stringify(details.request)
      }
      if (name === 'ai_quote_success') {
        if (typeof details.quoteId !== 'string' || !/^\d+$/.test(details.quoteId)) return reported
        key = 'ai-quote:' + details.quoteId
      }
      if (name === 'chat_start') key = 'chat-start'
      if (key && baiduSent.has(key)) return reported
      const label = name === 'whatsapp_click' ? (details.kind === 'quote' ? 'quote' : 'contact') : event.label
      window._hmt.push(['_trackEvent', event.category, event.action, label])
      if ((name === 'quote_success' || name === 'ai_quote_success') &&
          typeof details.quoteNo === 'string' && /^QUO-[A-F0-9]{16}$/.test(details.quoteNo)) {
        window._hmt.push(['_trackEvent', 'quote', 'reference', details.quoteNo])
      }
      if (key) baiduSent.add(key)
      reported = true
    } catch (error) {
      console.warn('Baidu analytics reporting failed', error)
    }
    return reported
  }

  window.logisticsAnalytics = Object.freeze({ trackEvent })
  if (typeof document !== 'undefined') {
    document.addEventListener('click', event => {
      if (event.target?.closest?.('a[href^="tel:"]')) trackEvent('phone_click')
    })
  }
})()
