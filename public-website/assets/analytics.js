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
  const PRODUCTION_HOSTS = new Set(['www.yjhcai.cn', 'dagehk.com', 'www.dagehk.com'])
  const baiduSent = new Set()
  const ga4Sent = new Set()

  function isValidQuote(details) {
    return Boolean(
      details.request && Array.isArray(details.quotes) &&
      details.quotes.some(q => Number.isFinite(Number(q?.total_price)) && Number(q.total_price) > 0)
    )
  }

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
        !PRODUCTION_HOSTS.has(window.location.hostname)) return reported

    try {
      const ga4Id = window.__logisticsGa4Id
      if (ga4Id && typeof window.gtag === 'function') {
        let key = null
        let params = null
        if (name === 'quote_success') {
          if (isValidQuote(details)) {
            key = typeof details.quoteNo === 'string' && /^QUO-[A-F0-9]{16}$/.test(details.quoteNo)
              ? 'quote-no:' + details.quoteNo : 'quote:' + JSON.stringify(details.request)
            params = { send_to: ga4Id, quote_source: 'self_service' }
          }
        } else if (name === 'ai_quote_success') {
          if (typeof details.quoteId === 'string' && /^\d+$/.test(details.quoteId)) {
            key = 'ai-quote:' + details.quoteId
            params = { send_to: ga4Id, quote_source: 'ai_chat' }
          }
        } else if (name === 'whatsapp_click') {
          params = {
            send_to: ga4Id,
            handoff_type: details.kind === 'quote' ? 'quote' : 'contact',
            page_path: window.location.pathname || '/'
          }
        } else if (name === 'phone_click') {
          params = { send_to: ga4Id, page_path: window.location.pathname || '/' }
        } else if (name === 'chat_start') {
          key = 'chat-start'
          params = { send_to: ga4Id }
        }
        if (params && (!key || !ga4Sent.has(key))) {
          window.gtag('event', name, params)
          if (key) ga4Sent.add(key)
          reported = true
        }
      }
    } catch (error) {
      console.warn('GA4 reporting failed', error)
    }

    try {
      if (!Array.isArray(window._hmt)) return reported
      let key = null
      if (name === 'quote_success') {
        if (!isValidQuote(details)) return reported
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
      if (!window.logisticsHandoff && event.target?.closest?.('a[href^="https://wa.me/"]')) {
        trackEvent('whatsapp_click', { kind: 'contact' })
      }
    })
  }
})()
