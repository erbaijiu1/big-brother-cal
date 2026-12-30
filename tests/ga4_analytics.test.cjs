const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')

const ga4Source = fs.readFileSync(path.join(__dirname, '../public-website/assets/ga4.js'), 'utf8')
const trackingSource = fs.readFileSync(path.join(__dirname, '../public-website/assets/tracking.js'), 'utf8')
const analyticsSource = fs.readFileSync(path.join(__dirname, '../public-website/assets/analytics.js'), 'utf8')

function createEnv({ hostname = 'www.yjhcai.cn', protocol = 'https:', pathname = '/', saved = null } = {}) {
  const scripts = []
  const nodes = new Map()
  const listeners = []
  const window = {
    location: { hostname, protocol, pathname, reload() {} },
    localStorage: { getItem: () => saved, setItem: (_, v) => { saved = v } },
    _hmt: []
  }
  const document = {
    getElementById(id) {
      if (!nodes.has(id)) nodes.set(id, {
        addEventListener(_, fn) { this.click = fn },
        setAttribute(name, value) { this[name] = value },
        focus() {}
      })
      return nodes.get(id)
    },
    addEventListener(type, fn) { listeners.push({ type, fn }) },
    createElement: () => ({}),
    head: { appendChild: node => scripts.push(node) }
  }
  return { window, document, scripts, listeners }
}

test('ga4.js loads G-SJFW3DRNHQ on allowed production HTTPS hosts only', () => {
  for (const host of ['www.yjhcai.cn', 'dagehk.com', 'www.dagehk.com']) {
    const env = createEnv({ hostname: host })
    vm.runInNewContext(ga4Source, { window: env.window, document: env.document, console })
    assert.equal(env.scripts.length, 1)
    assert.equal(env.scripts[0].src, 'https://www.googletagmanager.com/gtag/js?id=G-SJFW3DRNHQ')
    assert.equal(env.window.__logisticsGa4Id, 'G-SJFW3DRNHQ')
    const configs = Array.from(env.window.dataLayer.filter(item => item[0] === 'config').map(item => item[1]))
    assert.deepEqual(configs, ['G-SJFW3DRNHQ'])
  }

  for (const [host, protocol] of [['localhost', 'http:'], ['127.0.0.1', 'http:'], ['www.yjhcai.cn', 'http:']]) {
    const env = createEnv({ hostname: host, protocol })
    vm.runInNewContext(ga4Source, { window: env.window, document: env.document, console })
    assert.equal(env.scripts.length, 0)
    assert.equal(env.window.__logisticsGa4Id, undefined)
  }
})

test('ga4.js + tracking.js load only one gtag script and configure both IDs', () => {
  const env = createEnv({ hostname: 'dagehk.com' })
  vm.runInNewContext(ga4Source, { window: env.window, document: env.document, console })
  vm.runInNewContext(trackingSource, { window: env.window, document: env.document, console })
  assert.equal(env.scripts.length, 1)
  const configs = Array.from(env.window.dataLayer.filter(item => item[0] === 'config').map(item => item[1]))
  assert.deepEqual(configs, ['G-SJFW3DRNHQ', 'AW-18608144715'])
})

test('analytics.js forwards events to GA4 without PII or quote numbers and avoids double-counting', () => {
  const env = createEnv({ hostname: 'www.yjhcai.cn', pathname: '/logistics/guides/' })
  vm.runInNewContext(ga4Source, { window: env.window, document: env.document, console })
  vm.runInNewContext(trackingSource, { window: env.window, document: env.document, console })
  vm.runInNewContext(analyticsSource, { window: env.window, document: env.document, console })

  const request = { category_id: 1, name: 'secret-customer' }
  const quotes = [{ total_price: 150 }]
  assert.equal(env.window.logisticsAnalytics.trackEvent('quote_success', { request, quotes, quoteNo: 'QUO-0123456789ABCDEF' }), true)
  assert.equal(env.window.logisticsAnalytics.trackEvent('quote_success', { request, quotes, quoteNo: 'QUO-0123456789ABCDEF' }), false)
  assert.equal(env.window.logisticsAnalytics.trackEvent('ai_quote_success', { quoteId: '42', quoteNo: 'QUO-ABCDEF0123456789' }), true)
  assert.equal(env.window.logisticsAnalytics.trackEvent('whatsapp_click', { kind: 'quote', phone: '12345' }), true)
  assert.equal(env.window.logisticsAnalytics.trackEvent('phone_click'), true)
  assert.equal(env.window.logisticsAnalytics.trackEvent('chat_start'), true)
  assert.equal(env.window.logisticsAnalytics.trackEvent('chat_start'), false)

  const ga4Events = env.window.dataLayer.filter(item => item[0] === 'event' && item[2]?.send_to === 'G-SJFW3DRNHQ')
  assert.deepEqual(Array.from(ga4Events, item => item[1]), [
    'quote_success',
    'ai_quote_success',
    'whatsapp_click',
    'phone_click',
    'chat_start'
  ])
  const serialized = JSON.stringify(ga4Events)
  assert.equal(serialized.includes('secret-customer'), false)
  assert.equal(serialized.includes('QUO-'), false)
  assert.equal(serialized.includes('12345'), false)
  assert.equal(ga4Events[2][2].page_path, '/logistics/guides/')
})

test('analytics.js auto-tracks WhatsApp clicks on SEO pages without logisticsHandoff', () => {
  const env = createEnv({ hostname: 'www.yjhcai.cn', pathname: '/logistics/' })
  vm.runInNewContext(ga4Source, { window: env.window, document: env.document, console })
  vm.runInNewContext(analyticsSource, { window: env.window, document: env.document, console })

  const clickHandler = env.listeners.find(item => item.type === 'click').fn
  clickHandler({
    target: { closest: selector => selector === 'a[href^="https://wa.me/"]' ? {} : null }
  })
  const ga4Events = env.window.dataLayer.filter(item => item[0] === 'event' && item[2]?.send_to === 'G-SJFW3DRNHQ')
  assert.equal(ga4Events.length, 1)
  assert.equal(ga4Events[0][1], 'whatsapp_click')
  assert.equal(ga4Events[0][2].page_path, '/logistics/')
  assert.equal(ga4Events[0][2].click_position, 'other')
})

test('analytics.js tracks footer WhatsApp with handoff present, skips __waTracked, and records P1/P2 funnel events', () => {
  const env = createEnv({ hostname: 'www.dagehk.com', pathname: '/' })
  env.window.logisticsHandoff = {}
  vm.runInNewContext(ga4Source, { window: env.window, document: env.document, console })
  vm.runInNewContext(analyticsSource, { window: env.window, document: env.document, console })

  const clickHandler = env.listeners.find(item => item.type === 'click').fn
  const footerWaLink = { closest: selector => selector.includes('footer') ? {} : null }
  clickHandler({ target: { closest: selector => selector === 'a[href^="https://wa.me/"]' ? footerWaLink : null } })

  const trackedHandoffLink = { __waTracked: true }
  clickHandler({ target: { closest: selector => selector === 'a[href^="https://wa.me/"]' ? trackedHandoffLink : null } })

  clickHandler({ target: { closest: selector => selector === 'a[href^="mailto:"]' ? {} : null } })

  const ctaLink = {
    getAttribute: name => name === 'href' ? '/#web-chat' : null,
    closest: selector => selector === '.seo-hero' ? {} : null
  }
  clickHandler({ target: { closest: selector => selector.includes('#web-chat') ? ctaLink : null } })

  assert.equal(env.window.logisticsAnalytics.trackEvent('chat_message_send', { turnIndex: 1 }), true)
  assert.equal(env.window.logisticsAnalytics.trackEvent('chat_message_send', { turnIndex: 2 }), true)
  assert.equal(env.window.logisticsAnalytics.trackEvent('chat_error', { stage: 'send_failed' }), true)
  assert.equal(env.window.logisticsAnalytics.trackEvent('chat_error', { stage: 'arbitrary-secret' }), false)
  assert.equal(env.window.logisticsAnalytics.trackEvent('quote_form_start'), true)
  assert.equal(env.window.logisticsAnalytics.trackEvent('quote_form_start'), false)
  assert.equal(env.window.logisticsAnalytics.trackEvent('quote_submit', { result: 'validation_error' }), true)
  assert.equal(env.window.logisticsAnalytics.trackEvent('quote_submit', { result: 'success' }), true)
  assert.equal(env.window.logisticsAnalytics.trackEvent('quote_submit', { result: 'bad-status' }), false)

  const ga4Events = env.window.dataLayer.filter(item => item[0] === 'event' && item[2]?.send_to === 'G-SJFW3DRNHQ')
  assert.deepEqual(Array.from(ga4Events, item => item[1]), [
    'whatsapp_click',
    'email_click',
    'cta_click',
    'chat_message_send',
    'chat_message_send',
    'chat_error',
    'quote_form_start',
    'quote_submit',
    'quote_submit'
  ])
  assert.equal(ga4Events[0][2].click_position, 'footer')
  assert.equal(ga4Events[2][2].cta_target, 'web_chat')
  assert.equal(ga4Events[2][2].cta_position, 'seo_hero')
  assert.equal(ga4Events[3][2].turn_index, 1)
  assert.equal(ga4Events[4][2].turn_index, 2)
  assert.equal(ga4Events[5][2].error_stage, 'send_failed')
  assert.equal(ga4Events[7][2].submit_result, 'validation_error')
  assert.equal(ga4Events[8][2].submit_result, 'success')
  // Only whatsapp_click should be forwarded to Baidu; GA4-only funnel events must not pollute Baidu.
  assert.equal(env.window._hmt.length, 1)
})

test('food guide attribution uses only known inquiry sources across CTA, WhatsApp and quote events', () => {
  const env = createEnv({ hostname: 'www.dagehk.com' })
  const { window, document } = env
  window.location.search = '?inquiry=chilled'
  vm.runInNewContext(ga4Source, { window, document, console })
  vm.runInNewContext(analyticsSource, { window, document, URLSearchParams, console })
  const click = env.listeners.find(item => item.type === 'click').fn
  const link = { getAttribute: () => '/?inquiry=homemade#web-chat' }
  click({ target: { closest: selector => selector.includes('/?inquiry=') ? link : null } })
  click({ target: { closest: selector => selector.includes('wa.me') ? { dataset: { inquiry: 'meat' } } : null } })
  window.logisticsAnalytics.trackEvent('quote_submit', { result: 'success' })
  window.logisticsAnalytics.trackEvent('chat_start', { inquiry: 'private-text' })
  const params = Array.from(window.dataLayer.filter(row => row[0] === 'event'), row => row[2])
  assert.deepEqual(params.map(item => item.inquiry_source), ['homemade', 'meat', 'chilled', undefined])
  assert.equal(params[0].cta_target, 'web_chat')
  assert.ok(!JSON.stringify(params).includes('private-text'))
})
