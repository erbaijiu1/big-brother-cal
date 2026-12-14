const test = require('node:test')
const assert = require('node:assert/strict')
const vm = require('node:vm')
const fs = require('node:fs')
const path = require('node:path')
const source = fs.readFileSync(path.join(__dirname, '../public-website/assets/baidu-analytics.js'), 'utf8')

function setup(choice, hostname = 'www.yjhcai.cn') {
  const listeners = {}
  const scripts = []
  const window = {
    location: { protocol: 'https:', hostname },
    localStorage: { getItem: key => key === 'logistics_measurement_consent_v2' ? choice : null },
    addEventListener: (name, listener) => { listeners[name] = listener }
  }
  const document = { createElement: () => ({}), head: { appendChild: node => scripts.push(node) } }
  vm.runInNewContext(source, { window, document })
  return { scripts, listeners, choose: value => { choice = value } }
}

test('Baidu analytics requires fresh consent and production origin', () => {
  for (const choice of [null, 'denied']) assert.equal(setup(choice).scripts.length, 0)
  assert.equal(setup('granted', 'localhost').scripts.length, 0)
  const allowed = setup('granted')
  assert.equal(allowed.scripts.length, 1)
  assert.equal(allowed.scripts[0].src, 'https://hm.baidu.com/hm.js?d4b7286f3f76649d87e7439d094aa103')
})

test('grant on current page loads once', () => {
  const page = setup(null)
  page.choose('granted')
  page.listeners['logistics-measurement-consent']()
  page.listeners['logistics-measurement-consent']()
  assert.equal(page.scripts.length, 1)
})
