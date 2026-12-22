const test = require('node:test')
const assert = require('node:assert/strict')
const vm = require('node:vm')
const fs = require('node:fs')
const path = require('node:path')
const source = fs.readFileSync(path.join(__dirname, '../public-website/assets/baidu-analytics.js'), 'utf8')

function setup(hostname, protocol = 'https:') {
  const scripts = []
  const window = { location: { protocol, hostname } }
  const document = { createElement: () => ({}), head: { appendChild: node => scripts.push(node) } }
  vm.runInNewContext(source, { window, document })
  return { window, scripts }
}

test('Baidu analytics loads on the production HTTPS site without consent', () => {
  const page = setup('www.dagehk.com')
  assert.equal(page.scripts.length, 1)
  assert.equal(page.scripts[0].src, 'https://hm.baidu.com/hm.js?d4b7286f3f76649d87e7439d094aa103')
  assert.ok(Array.isArray(page.window._hmt))
})

test('Baidu analytics does not load on local or HTTP sites', () => {
  assert.equal(setup('localhost').scripts.length, 0)
  assert.equal(setup('www.dagehk.com', 'http:').scripts.length, 0)
})
