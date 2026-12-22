(() => {
  'use strict'

  const GA4_ID = 'G-SJFW3DRNHQ'
  const PRODUCTION_HOSTS = new Set(['www.yjhcai.cn', 'dagehk.com', 'www.dagehk.com'])
  let loaded = false

  function initialize() {
    if (loaded || window.location.protocol !== 'https:' ||
        !PRODUCTION_HOSTS.has(window.location.hostname)) return
    loaded = true
    window.dataLayer = window.dataLayer || []
    window.gtag = window.gtag || function () { window.dataLayer.push(arguments) }
    window.gtag('consent', 'default', {
      analytics_storage: 'granted',
      ad_storage: 'denied',
      ad_user_data: 'denied',
      ad_personalization: 'denied'
    })
    window.gtag('js', new Date())
    window.gtag('config', GA4_ID, {
      allow_google_signals: false,
      allow_ad_personalization_signals: false
    })
    if (!window.__logisticsGtagLoaded) {
      const script = document.createElement('script')
      script.async = true
      script.src = 'https://www.googletagmanager.com/gtag/js?id=' + GA4_ID
      script.onerror = () => { console.warn('GA4 代码加载失败，不影响访问或报价') }
      document.head.appendChild(script)
      window.__logisticsGtagLoaded = true
    }
    window.__logisticsGa4Id = GA4_ID
  }

  initialize()
})()
