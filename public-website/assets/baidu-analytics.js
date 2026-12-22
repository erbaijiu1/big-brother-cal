(() => {
  'use strict'

  let loaded = false

  function initialize() {
    if (loaded || window.location.protocol !== 'https:' ||
        window.location.hostname !== 'www.dagehk.com') return
    loaded = true
    window._hmt = window._hmt || []
    const script = document.createElement('script')
    script.async = true
    script.src = 'https://hm.baidu.com/hm.js?d4b7286f3f76649d87e7439d094aa103'
    document.head.appendChild(script)
  }

  initialize()
})()
