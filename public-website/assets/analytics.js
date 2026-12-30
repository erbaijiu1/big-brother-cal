(() => {
  'use strict'

  // Only the server-generated quote number is sent as a variable label to Baidu;
  // customer details, free text and arbitrary caller values stay local.
  const events = {
    quote_success: { category: 'quote', action: 'success', label: 'self_service' },
    ai_quote_success: { category: 'quote', action: 'success', label: 'ai_chat' },
    whatsapp_click: { category: 'contact', action: 'whatsapp_click' },
    phone_click: { category: 'contact', action: 'phone_click', label: 'contact' },
    chat_start: { category: 'contact', action: 'chat_start', label: 'ai_chat' },
    email_click: { ga4Only: true },
    chat_message_send: { ga4Only: true },
    chat_error: { ga4Only: true },
    cta_click: { ga4Only: true },
    quote_form_start: { ga4Only: true },
    quote_submit: { ga4Only: true }
  }
  const PRODUCTION_HOSTS = new Set(['www.yjhcai.cn', 'dagehk.com', 'www.dagehk.com'])
  const ALLOWED_WA_POSITIONS = new Set([
    'floating', 'chat_handoff', 'quote_card', 'contact_section',
    'footer', 'seo_cta', 'seo_aside', 'other'
  ])
  const ALLOWED_CTA_TARGETS = new Set(['web_chat', 'quote', 'contact'])
  const ALLOWED_CTA_POSITIONS = new Set([
    'header', 'nav', 'hero', 'chat_alt', 'seo_hero',
    'seo_body', 'seo_cta', 'seo_aside', 'other'
  ])
  const ALLOWED_CHAT_STAGES = new Set(['send_failed', 'poll_failed', 'backend_failed', 'timeout'])
  const ALLOWED_QUOTE_RESULTS = new Set(['validation_error', 'empty', 'api_error', 'success'])
  const baiduSent = new Set()
  const ga4Sent = new Set()

  function isValidQuote(details) {
    return Boolean(
      details.request && Array.isArray(details.quotes) &&
      details.quotes.some(q => Number.isFinite(Number(q?.total_price)) && Number(q.total_price) > 0)
    )
  }

  function detectWhatsAppPosition(link) {
    if (link?.id === 'wa-contact-float' || link?.classList?.contains?.('wa-floating')) return 'floating'
    if (link?.closest?.('.contact-links, #contact')) return 'contact_section'
    if (link?.closest?.('footer, .site-footer, .seo-footer')) return 'footer'
    if (link?.closest?.('.seo-aside, aside')) return 'seo_aside'
    if (link?.closest?.('.seo-cta, .seo-actions, .seo-content')) return 'seo_cta'
    return 'other'
  }

  function detectCtaPosition(link) {
    if (link?.closest?.('.site-nav')) return 'nav'
    if (link?.closest?.('.site-header')) return 'header'
    if (link?.closest?.('.web-chat-alternative')) return 'chat_alt'
    if (link?.closest?.('.hero')) return 'hero'
    if (link?.closest?.('.seo-hero')) return 'seo_hero'
    if (link?.closest?.('.seo-aside, aside')) return 'seo_aside'
    if (link?.closest?.('.seo-cta')) return 'seo_cta'
    if (link?.closest?.('.seo-content, main')) return 'seo_body'
    return 'other'
  }

  // Record only the fixed guide entry, never free text or a WhatsApp URL.
  const inquiries = new Set(['food', 'homemade', 'cooked', 'cold', 'frozen', 'online', 'meat', 'ambient', 'chilled'])
  const entry = window.location.search ? new URLSearchParams(window.location.search).get('inquiry') : null

  function detectCtaTarget(link) {
    const raw = (typeof link?.getAttribute === 'function' ? link.getAttribute('href') : '') || link?.href || ''
    if (raw.endsWith('#web-chat')) return 'web_chat'
    if (raw.endsWith('#quote')) return 'quote'
    if (raw.endsWith('#contact')) return 'contact'
    return null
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
        const pagePath = window.location.pathname || '/'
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
          const position = ALLOWED_WA_POSITIONS.has(details.position) ? details.position : 'other'
          params = {
            send_to: ga4Id,
            handoff_type: details.kind === 'quote' ? 'quote' : 'contact',
            click_position: position,
            page_path: pagePath
          }
        } else if (name === 'phone_click' || name === 'email_click') {
          params = { send_to: ga4Id, page_path: pagePath }
        } else if (name === 'chat_start') {
          key = 'chat-start'
          params = { send_to: ga4Id }
          if (typeof details.returning === 'boolean') params.is_returning_session = details.returning
        } else if (name === 'chat_message_send') {
          const turn = Number(details.turnIndex)
          if (Number.isInteger(turn) && turn >= 1) {
            params = { send_to: ga4Id, turn_index: turn, page_path: pagePath }
          }
        } else if (name === 'chat_error') {
          if (ALLOWED_CHAT_STAGES.has(details.stage)) {
            params = { send_to: ga4Id, error_stage: details.stage, page_path: pagePath }
          }
        } else if (name === 'cta_click') {
          if (ALLOWED_CTA_TARGETS.has(details.target)) {
            const position = ALLOWED_CTA_POSITIONS.has(details.position) ? details.position : 'other'
            params = {
              send_to: ga4Id,
              cta_target: details.target,
              cta_position: position,
              page_path: pagePath
            }
          }
        } else if (name === 'quote_form_start') {
          key = 'quote-form-start'
          params = { send_to: ga4Id, page_path: pagePath }
        } else if (name === 'quote_submit') {
          if (ALLOWED_QUOTE_RESULTS.has(details.result)) {
            params = { send_to: ga4Id, submit_result: details.result, page_path: pagePath }
          }
        }
        if (params && (!key || !ga4Sent.has(key))) {
          const source = details.inquiry || entry
          if (inquiries.has(source)) params.inquiry_source = source
          window.gtag('event', name, params)
          if (key) ga4Sent.add(key)
          reported = true
        }
      }
    } catch (error) {
      console.warn('GA4 reporting failed', error)
    }

    if (event.ga4Only) return reported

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
    const CTA_SELECTOR = [
      'a[href="#web-chat"]', 'a[href="/#web-chat"]',
      'a[href^="/?inquiry="][href$="#web-chat"]', 'a[href^="/?inquiry="][href$="#quote"]',
      'a[href="#quote"]', 'a[href="/#quote"]',
      'a[href="#contact"]', 'a[href="/#contact"]'
    ].join(', ')
    document.addEventListener('click', event => {
      if (event.target?.closest?.('a[href^="tel:"]')) trackEvent('phone_click')
      if (event.target?.closest?.('a[href^="mailto:"]')) trackEvent('email_click')
      const waLink = event.target?.closest?.('a[href^="https://wa.me/"]')
      if (waLink && !waLink.__waTracked) {
        trackEvent('whatsapp_click', { kind: 'contact', position: detectWhatsAppPosition(waLink), inquiry: waLink.dataset?.inquiry })
      }
      const ctaLink = event.target?.closest?.(CTA_SELECTOR)
      if (ctaLink) {
        const target = detectCtaTarget(ctaLink)
        const inquiry = ctaLink.getAttribute('href')?.match(/^\/\?inquiry=([a-z]+)#/)?.[1]
        if (target) trackEvent('cta_click', { target, position: detectCtaPosition(ctaLink), inquiry })
      }
    })
  }
})()
