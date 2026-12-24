(() => {
  'use strict'

  function fallbackCopy(text) {
    const area = document.createElement('textarea')
    area.value = text
    area.setAttribute('readonly', '')
    area.style.position = 'fixed'
    area.style.top = '-9999px'
    area.style.left = '-9999px'
    document.body.appendChild(area)
    area.select()
    let ok = false
    try {
      ok = document.execCommand('copy')
    } catch (_) {
      ok = false
    }
    document.body.removeChild(area)
    return ok
  }

  function copyText(text) {
    if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
      return navigator.clipboard.writeText(text).then(
        () => true,
        () => fallbackCopy(text)
      )
    }
    return Promise.resolve(fallbackCopy(text))
  }

  function normalizePrompt(raw) {
    const trimmed = String(raw || '').trim()
    if (trimmed.startsWith('「') && trimmed.endsWith('」') && trimmed.length >= 2) {
      return trimmed.slice(1, -1).trim()
    }
    return trimmed
  }

  document.addEventListener('click', event => {
    const button = event.target?.closest?.('.seo-copy-btn[data-copy-template], .seo-copy-btn[data-copy-target]')
    if (!button) return
    let text = ''
    if (button.hasAttribute('data-copy-template')) {
      text = normalizePrompt(button.getAttribute('data-copy-template'))
    } else {
      const targetId = button.getAttribute('data-copy-target')
      const target = targetId ? document.getElementById(targetId) : null
      if (!target) return
      text = normalizePrompt(target.textContent)
    }
    if (!text) return

    if (!button.dataset.originalLabel) {
      button.dataset.originalLabel = button.textContent.trim()
    }
    copyText(text).then(ok => {
      if (button.__copyTimer) clearTimeout(button.__copyTimer)
      button.textContent = ok ? '已複製 ✓' : '請手動選取複製'
      button.classList.toggle('is-copied', ok)
      button.__copyTimer = setTimeout(() => {
        button.textContent = button.dataset.originalLabel
        button.classList.remove('is-copied')
      }, 2200)
    })
  })
})()
