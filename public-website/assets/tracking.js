(() => {
  'use strict'

  const ADS_ID = 'AW-18608144715'
  const CONVERSION = ADS_ID + '/_zPtCPrnwsMdEMuCh61F'
  // Keep the existing stored choice for Google Ads.
  const STORAGE_KEY = 'logistics_measurement_consent_v2'
  const PRODUCTION_HOSTS = new Set(['www.yjhcai.cn', 'dagehk.com', 'www.dagehk.com'])
  // Local development never sends real ads traffic.
  const production = window.location.protocol === 'https:' &&
    PRODUCTION_HOSTS.has(window.location.hostname)
  const sent = new Set()
  let consent = 'granted'
  let initialized = false

  try {
    const saved = window.localStorage.getItem(STORAGE_KEY)
    if (saved === 'granted' || saved === 'denied') consent = saved
  } catch (_) { /* storage unavailable: retain the default */ }

  const panel = document.getElementById('ads-preferences')
  const status = document.getElementById('ads-preferences-status')
  const accept = document.getElementById('ads-consent-accept')
  const reject = document.getElementById('ads-consent-reject')
  const toggle = document.getElementById('ads-settings-toggle')
  let preferencesOpen = false

  function renderPreference() {
    if (!panel || !status || !accept || !reject) return
    panel.hidden = !production || !preferencesOpen
    if (toggle) {
      toggle.hidden = !production
      toggle.setAttribute('aria-expanded', String(production && preferencesOpen))
    }
    status.textContent = consent === 'granted'
      ? '已允許 Google Ads 廣告衡量。您可以隨時拒絕。'
      : consent === 'denied'
        ? '已拒絕 Google Ads 廣告衡量，不影響在線報價。'
        : '是否允許使用 Google Ads 衡量廣告效果？拒絕不影響在線報價。'
    accept.setAttribute('aria-pressed', String(consent === 'granted'))
    reject.setAttribute('aria-pressed', String(consent === 'denied'))
  }

  function initialize() {
    if (!production || consent !== 'granted' || initialized) return
    window.dataLayer = window.dataLayer || []
    window.gtag = window.gtag || function () { window.dataLayer.push(arguments) }
    if (window.__logisticsGtagLoaded) {
      window.gtag('consent', 'update', {
        ad_storage: 'granted',
        ad_user_data: 'granted',
        ad_personalization: 'denied',
        analytics_storage: window.__logisticsGa4Id ? 'granted' : 'denied'
      })
      window.gtag('config', ADS_ID, { allow_ad_personalization_signals: false })
    } else {
      window.gtag('consent', 'default', {
        ad_storage: 'granted',
        ad_user_data: 'granted',
        ad_personalization: 'denied',
        analytics_storage: 'denied'
      })
      window.gtag('js', new Date())
      window.gtag('config', ADS_ID, { allow_ad_personalization_signals: false })
      const script = document.createElement('script')
      script.async = true
      script.src = 'https://www.googletagmanager.com/gtag/js?id=' + ADS_ID
      script.onerror = () => { console.warn('Google Ads 代码加载失败，不影响报价') }
      document.head.appendChild(script)
      window.__logisticsGtagLoaded = true
    }
    initialized = true
  }

  function choose(value) {
    consent = value
    preferencesOpen = false
    try { window.localStorage.setItem(STORAGE_KEY, value) } catch (_) {}
    renderPreference()
    toggle?.focus()
    if (value === 'granted') {
      initialize()
    } else if (initialized) {
      // Stop additional events immediately; reload without loading the tag.
      try {
        window.gtag('consent', 'update', {
          ad_storage: 'denied', ad_user_data: 'denied',
          ad_personalization: 'denied',
          analytics_storage: window.__logisticsGa4Id ? 'granted' : 'denied'
        })
      } finally {
        window.location.reload()
      }
    }
  }

  function reportQuote(request, quotes) {
    if (!production || consent !== 'granted' || !initialized) return false
    if (!request || !Array.isArray(quotes) ||
        !quotes.some(q => Number.isFinite(Number(q?.total_price)) && Number(q.total_price) > 0)) return false
    // The caller validates the request and the API response first.
    // Deduplicate identical requests in this page; Ads also counts once per ad interaction.
    const key = JSON.stringify(request)
    if (sent.has(key)) return false
    window.gtag('event', 'conversion', { send_to: CONVERSION })
    sent.add(key)
    return true
  }

  function reportWebQuote(quoteId) {
    if (!production || consent !== 'granted' || !initialized ||
        typeof quoteId !== 'string' || !/^\d+$/.test(quoteId)) return false
    const key = 'web-quote:' + quoteId
    if (sent.has(key)) return false
    window.gtag('event', 'conversion', { send_to: CONVERSION })
    sent.add(key)
    return true
  }

  // These are intent events, not a confirmed message or sale.
  // Set a new Ads secondary conversion label only after creating it in the Ads account.
  const WHATSAPP_CONVERSION_LABEL = ''
  function reportWhatsAppClick(kind) {
    if (!production || consent !== 'granted' || !initialized) return false
    window.gtag('event', 'whatsapp_click', { send_to: ADS_ID, handoff_type: kind === 'quote' ? 'quote' : 'contact' })
    if (WHATSAPP_CONVERSION_LABEL && !sent.has('wa-click')) {
      window.gtag('event', 'conversion', { send_to: ADS_ID + '/' + WHATSAPP_CONVERSION_LABEL })
      sent.add('wa-click')
    }
    return true
  }
  function reportChatStart() {
    if (!production || consent !== 'granted' || !initialized || sent.has('chat-start')) return false
    window.gtag('event', 'ai_chat_start', { send_to: ADS_ID })
    sent.add('chat-start')
    return true
  }
  window.logisticsAds = Object.freeze({ reportQuote, reportWebQuote, reportWhatsAppClick, reportChatStart })
  accept?.addEventListener('click', () => choose('granted'))
  reject?.addEventListener('click', () => choose('denied'))
  toggle?.addEventListener('click', () => {
    preferencesOpen = !preferencesOpen
    renderPreference()
  })
  renderPreference()
  initialize()
})()
