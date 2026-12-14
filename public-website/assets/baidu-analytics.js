(() => {
  'use strict'

  let loaded = false

  function initialize() {
    if (loaded || window.location.protocol !== 'https:' ||
        window.location.hostname !== 'www.yjhcai.cn') return
    let allowed = false
    try {
      allowed = window.localStorage.getItem('logistics_measurement_consent_v2') === 'granted'
    } catch (_) {
      return
    }
    if (!allowed) return
    loaded = true
    window._hmt = window._hmt || []
    const script = document.createElement('script')
    script.async = true
    script.src = 'https://hm.baidu.com/hm.js?d4b7286f3f76649d87e7439d094aa103'
    document.head.appendChild(script)
  }

  window.addEventListener('logistics-measurement-consent', initialize)
  initialize()
})()
