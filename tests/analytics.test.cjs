const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')
const source = fs.readFileSync(path.join(__dirname, '../public-website/assets/analytics.js'), 'utf8')

function setup({ consent = 'granted', host = 'www.dagehk.com', ads = null } = {}) {
  const window = {
    location: { protocol: 'https:', hostname: host },
    localStorage: { getItem: () => consent },
    _hmt: [], logisticsAds: ads
  }
  vm.runInNewContext(source, { window, console })
  return window
}

test('tracks Baidu events independently and never exports customer details', () => {
  const win = setup()
  const payload = { request: { name: 'private', category_id: 2 }, quotes: [{ total_price: 5 }] }
  assert.equal(win.logisticsAnalytics.trackEvent('quote_success', payload), true)
  assert.equal(win.logisticsAnalytics.trackEvent('quote_success', payload), false)
  assert.equal(JSON.stringify(win._hmt), JSON.stringify([['_trackEvent', 'quote', 'success', 'self_service']]))
  assert.equal(win.logisticsAnalytics.trackEvent('whatsapp_click', {kind: 'quote', phone: 'private'}), true)
  assert.equal(JSON.stringify(win._hmt[1]), JSON.stringify(['_trackEvent', 'contact', 'whatsapp_click', 'quote']))
})

test('Baidu events ignore ad consent, require production origin, and reject invalid events', () => {
  const denied = setup({consent: 'denied'})
  assert.equal(denied.logisticsAnalytics.trackEvent('chat_start'), true)
  const local = setup({host: 'localhost'})
  assert.equal(local.logisticsAnalytics.trackEvent('chat_start'), false)
  assert.equal(local._hmt.length, 0)
  const win = setup()
  assert.equal(win.logisticsAnalytics.trackEvent('toString'), false)
  assert.equal(win.logisticsAnalytics.trackEvent('quote_success', {request: {}, quotes: []}), false)
  assert.equal(win.logisticsAnalytics.trackEvent('ai_quote_success', {quoteId: 'bad'}), false)
  assert.equal(win._hmt.length, 0)
})

test('forwards Ads conversions and reports the server quote number separately to Baidu', () => {
  const calls = []
  const win = setup({ads: { reportWebQuote: id => { calls.push(id); return true } }})
  assert.equal(win.logisticsAnalytics.trackEvent('ai_quote_success', {quoteId: '123', quoteNo: 'QUO-0123456789ABCDEF'}), true)
  assert.deepEqual(calls, ['123'])
  assert.equal(JSON.stringify(win._hmt), JSON.stringify([['_trackEvent', 'quote', 'success', 'ai_chat'], ['_trackEvent', 'quote', 'reference', 'QUO-0123456789ABCDEF']]))
})

test('only reports well-formed quote numbers regardless of ad consent', () => {
  const win = setup()
  const request = {category_id: 1}
  const quotes = [{total_price: 5}]
  win.logisticsAnalytics.trackEvent('quote_success', {request, quotes, quoteNo: 'QUO-0123456789ABCDEF'})
  assert.equal(win._hmt[1][3], 'QUO-0123456789ABCDEF')
  win.logisticsAnalytics.trackEvent('quote_success', {request, quotes, quoteNo: 'person@example.com'})
  assert.equal(win._hmt.some(event => event[3] === 'person@example.com'), false)
  const denied = setup({consent: 'denied'})
  denied.logisticsAnalytics.trackEvent('quote_success', {request, quotes, quoteNo: 'QUO-0123456789ABCDEF'})
  assert.equal(denied._hmt[1][3], 'QUO-0123456789ABCDEF')
})
