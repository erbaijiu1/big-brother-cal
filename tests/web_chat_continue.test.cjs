const test = require('node:test')
const assert = require('node:assert/strict')
const vm = require('node:vm')
const fs = require('node:fs')
const path = require('node:path')
const source = fs.readFileSync(path.join(__dirname, '../public-website/assets/chat.js'), 'utf8')

test('old manual history does not lock sending; contact hint points above', async () => {
  const nodes = new Map()
  const node = () => ({ value: '', disabled: false, handlers: {}, scrollHeight: 0,
    addEventListener(name, fn) { this.handlers[name] = fn },
    after() {}, append() {}, replaceChildren() {} })
  const document = { getElementById(id) { if (!nodes.has(id)) nodes.set(id, node()); return nodes.get(id) }, createElement: node }
  const stored = new Map([['logistics_web_chat_v1', JSON.stringify({token: 'a'.repeat(64), expiresAt: Date.now() + 60000})]])
  const localStorage = { getItem: key => stored.get(key), setItem: (key, value) => stored.set(key, value), removeItem: key => stored.delete(key) }
  const sessionStorage = { getItem() { return null }, removeItem() {} }
  const requests = []
  const window = { logisticsHandoff: { renderChatHandoff() {}, contact() { return {href: '#whatsapp'} } } }
  const fetch = async (url, options) => {
    requests.push({url, body: JSON.parse(options.body)})
    return {ok: true, json: async () => url.endsWith('history')
      ? {status: 'COMPLETED', manual_mode: true, handoff_required: true, messages: [], quotes: []}
      : {status: 'buffered'}}
  }
  vm.runInNewContext(source, {window, document, localStorage, sessionStorage, fetch, AbortController,
    setTimeout, clearTimeout, crypto: {randomUUID: () => '00000000-0000-4000-8000-000000000001'}})
  for (let i = 0; i < 5; i++) await new Promise(resolve => setImmediate(resolve))
  assert.equal(nodes.get('web-chat-send').disabled, false)
  assert.match(nodes.get('web-chat-status').textContent, /上方 WhatsApp/)
  nodes.get('web-chat-input').value = '你不能决定吗？'
  await nodes.get('web-chat-form').handlers.submit({preventDefault() {}})
  for (let i = 0; i < 5; i++) await new Promise(resolve => setImmediate(resolve))
  assert.ok(requests.some(r => r.url.endsWith('message') && r.body.content === '你不能决定吗？'))
  assert.equal(nodes.get('web-chat-send').disabled, false)
})
