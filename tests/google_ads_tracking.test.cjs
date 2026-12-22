const test = require('node:test')
const assert = require('node:assert/strict')
const vm = require('node:vm')
const fs = require('node:fs')
const path = require('node:path')
const source = fs.readFileSync(path.join(__dirname, '../public-website/assets/tracking.js'), 'utf8')

function setup(saved, hostname = 'www.dagehk.com') {
  const nodes = new Map()
  const scripts = []
  let reloaded = false
  const window = {
    location: { hostname, protocol: 'https:', reload() { reloaded = true } },
    localStorage: { getItem: () => saved, setItem: (_, value) => { saved = value } }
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
    createElement: () => ({}),
    head: { appendChild: script => scripts.push(script) }
  }
  vm.runInNewContext(source, { window, document, console })
  return {
    window, scripts, nodes, reload: () => reloaded,
    events: () => (window.dataLayer || []).filter(x => x[0] === 'event')
  }
}
const request = { category_id: 1, weight: 120, volume: 1 }
const quotes = [{ total_price: 200 }]

test('default enables Ads, while a saved rejection disables it', () => {
  const t = setup(null)
  assert.equal(t.scripts.length, 1)
  assert.equal(t.window.logisticsAds.reportQuote(request, quotes), true)
  const denied = setup('denied')
  assert.equal(denied.scripts.length, 0)
  assert.equal(denied.window.logisticsAds.reportQuote(request, quotes), false)
})
test('preferences stay collapsed on every visit regardless of saved choice', () => {
  for (const choice of [null, 'granted', 'denied']) {
    const t = setup(choice)
    assert.equal(t.nodes.get('ads-preferences').hidden, true)
    assert.equal(t.nodes.get('ads-settings-toggle').hidden, false)
    assert.equal(t.nodes.get('ads-settings-toggle')['aria-expanded'], 'false')
  }
})
test('footer settings can reopen, choose and collapse without losing withdrawal access', () => {
  const t = setup(null)
  const toggle = t.nodes.get('ads-settings-toggle')
  toggle.click()
  assert.equal(t.nodes.get('ads-preferences').hidden, false)
  assert.equal(toggle['aria-expanded'], 'true')
  t.nodes.get('ads-consent-accept').click()
  assert.equal(t.nodes.get('ads-preferences').hidden, true)
  assert.equal(t.scripts.length, 1)
  toggle.click()
  assert.equal(t.nodes.get('ads-preferences').hidden, false)
  t.nodes.get('ads-consent-reject').click()
  assert.equal(t.nodes.get('ads-preferences').hidden, true)
  assert.equal(t.reload(), true)
})
test('consent loads only one tag and reports valid quote once', () => {
  const t = setup(null)
  t.nodes.get('ads-consent-accept').click()
  t.nodes.get('ads-consent-accept').click()
  assert.equal(t.scripts.length, 1)
  assert.equal(t.window.logisticsAds.reportQuote(request, quotes), true)
  assert.equal(t.window.logisticsAds.reportQuote(request, quotes), false)
  assert.equal(t.events().length, 1)
  assert.equal(t.events()[0][2].send_to, 'AW-18608144715/_zPtCPrnwsMdEMuCh61F')
  assert.deepEqual(Object.keys(t.events()[0][2]), ['send_to'])
})
test('empty or invalid quotes do not convert', () => {
  const t = setup('granted')
  for (const q of [[], null, [{ total_price: 0 }], [{ total_price: 'bad' }]]) {
    assert.equal(t.window.logisticsAds.reportQuote(request, q), false)
  }
  assert.equal(t.events().length, 0)
})
test('revoking consent stops future conversions', () => {
  const t = setup('granted')
  t.nodes.get('ads-consent-reject').click()
  assert.equal(t.reload(), true)
  assert.equal(t.window.logisticsAds.reportQuote(request, quotes), false)
})
test('local environment never sends advertising data', () => {
  const t = setup('granted', 'localhost')
  assert.equal(t.scripts.length, 0)
  assert.equal(t.window.logisticsAds.reportQuote(request, quotes), false)
})
test('new valid request can be reported', () => {
  const t = setup('granted')
  assert.equal(t.window.logisticsAds.reportQuote(request, quotes), true)
  assert.equal(t.window.logisticsAds.reportQuote({...request, weight: 121}, quotes), true)
  assert.equal(t.events().length, 2)
})
