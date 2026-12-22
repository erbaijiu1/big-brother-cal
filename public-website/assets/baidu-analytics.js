(() => {
  'use strict'

  const PRODUCTION_HOSTS = new Set(['www.yjhcai.cn', 'dagehk.com', 'www.dagehk.com'])
  let loaded = false

  function initialize() {
    if (loaded || window.location.protocol !== 'https:' ||
        !PRODUCTION_HOSTS.has(window.location.hostname)) return
    loaded = true
    window._hmt = window._hmt || []
    const script = document.createElement('script')
    script.async = true
    script.src = 'https://hm.baidu.com/hm.js?d4b7286f3f76649d87e7439d094aa103'
    document.head.appendChild(script)
  }

  initialize()
})()
