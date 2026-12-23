const test = require('node:test')
const assert = require('node:assert/strict')
const vm = require('node:vm')
const fs = require('node:fs')
const path = require('node:path')
const source = fs.readFileSync(path.join(__dirname, '../public-website/assets/chat.js'), 'utf8')

test('old manual history keeps chatting available with one WhatsApp action and no duplicate hint', async () => {
  const nodes = new Map()
  const node = () => ({ value: '', disabled: false, style: {}, handlers: {}, scrollHeight: 44,
    addEventListener(name, fn) { this.handlers[name] = fn },
    after() {}, append() {}, replaceChildren() {}, focus() {} })
  let quotePanel
  const document = { getElementById(id) { if (!nodes.has(id)) nodes.set(id, node()); return nodes.get(id) },
    createElement(tag) { const element = node(); if (tag === 'div' && !quotePanel) quotePanel = element; return element } }
  const stored = new Map([['logistics_web_chat_v1', JSON.stringify({token: 'a'.repeat(64), expiresAt: Date.now() + 60000})]])
  const localStorage = { getItem: key => stored.get(key), setItem: (key, value) => stored.set(key, value), removeItem: key => stored.delete(key) }
  const sessionStorage = { getItem() { return null }, removeItem() {} }
  const requests = []
  const window = { logisticsHandoff: { renderChatHandoff() {}, contact() { return {href: '#whatsapp'} } } }
  const fetch = async (url, options) => {
    requests.push({url, body: JSON.parse(options.body)})
    return {ok: true, json: async () => url.endsWith('history')
      ? {status: 'COMPLETED', manual_mode: true, handoff_required: true,
        messages: [{role: 'assistant', content: '優惠請透過 WhatsApp 聯絡客服確認。'}], quotes: []}
      : {status: 'buffered'}}
  }
  vm.runInNewContext(source, {window, document, localStorage, sessionStorage, fetch, AbortController,
    setTimeout, clearTimeout, crypto: {randomUUID: () => '00000000-0000-4000-8000-000000000001'}})
  for (let i = 0; i < 5; i++) await new Promise(resolve => setImmediate(resolve))
  assert.equal(nodes.get('web-chat-send').disabled, false)
  assert.equal(nodes.get('web-chat-status').textContent, '')
  assert.equal(quotePanel.hidden, false)
  assert.equal(nodes.get('web-chat-intro').hidden, true)
  const input = nodes.get('web-chat-input')
  input.scrollHeight = 300
  input.handlers.input()
  assert.equal(input.style.height, '144px')
  const messages = nodes.get('web-chat-messages')
  messages.scrollHeight = 900
  messages.clientHeight = 370
  messages.scrollTop = 100
  nodes.get('web-chat-input').value = '你不能决定吗？'
  await nodes.get('web-chat-form').handlers.submit({preventDefault() {}})
  for (let i = 0; i < 5; i++) await new Promise(resolve => setImmediate(resolve))
  assert.ok(requests.some(r => r.url.endsWith('message') && r.body.content === '你不能决定吗？'))
  assert.equal(messages.scrollTop, 100)
  assert.equal(nodes.get('web-chat-send').disabled, false)
  nodes.get('web-chat-reset').handlers.click()
  assert.equal(quotePanel.hidden, true)
  assert.equal(nodes.get('web-chat-intro').hidden, false)
  assert.equal(input.value, '')
})

test('processing status shows animated loading state and clears cleanly on completion', async () => {
  const nodes = new Map()
  const node = () => ({ value: '', disabled: false, className: '', textContent: '', style: {}, handlers: {}, scrollHeight: 44,
    addEventListener(name, fn) { this.handlers[name] = fn },
    after() {}, append() {}, replaceChildren() {}, focus() {} })
  const document = { getElementById(id) { if (!nodes.has(id)) nodes.set(id, node()); return nodes.get(id) },
    createElement() { return node() } }
  const stored = new Map([['logistics_web_chat_v1', JSON.stringify({token: 'b'.repeat(64), expiresAt: Date.now() + 60000})]])
  const localStorage = { getItem: key => stored.get(key), setItem: (key, value) => stored.set(key, value), removeItem: key => stored.delete(key) }
  const sessionStorage = { getItem() { return null }, removeItem() {} }
  const window = { logisticsHandoff: { renderChatHandoff() {}, contact() { return {href: '#whatsapp'} } } }
  let polls = 0
  const timers = new Map()
  let nextTimerId = 1
  const fakeSetTimeout = (fn, delay) => {
    const id = nextTimerId++
    timers.set(id, {fn, delay})
    return id
  }
  const fakeClearTimeout = id => timers.delete(id)
  const fetch = async () => ({
    ok: true,
    json: async () => {
      polls += 1
      return polls === 1
        ? {status: 'PROCESSING', messages: [{role: 'user', content: '3公斤牛扒送觀塘幾錢？'}], quotes: []}
        : {status: 'COMPLETED', messages: [{role: 'user', content: '3公斤牛扒送觀塘幾錢？'}, {role: 'assistant', content: '參考運費150元。'}], quotes: []}
    }
  })
  vm.runInNewContext(source, {window, document, localStorage, sessionStorage, fetch, AbortController,
    setTimeout: fakeSetTimeout, clearTimeout: fakeClearTimeout, crypto: {randomUUID: () => '00000000-0000-4000-8000-000000000002'}})
  for (let i = 0; i < 6; i++) await new Promise(resolve => setImmediate(resolve))
  const status = nodes.get('web-chat-status')
  assert.equal(status.className, 'is-loading')
  assert.equal(status.textContent, '收到您的需求，正在核對貨類與路線…')
  // Trigger the poll timer (2000ms) so the second response completes and clears status/timers.
  const pollEntry = [...timers.entries()].find(([, entry]) => entry.delay === 2000)
  assert.ok(pollEntry, 'poll timer should be scheduled')
  timers.delete(pollEntry[0])
  pollEntry[1].fn()
  for (let i = 0; i < 8; i++) await new Promise(resolve => setImmediate(resolve))
  assert.equal(status.className, '')
  assert.equal(status.textContent, '')
  assert.equal(timers.size, 0, 'all progress and poll timers should be cleared on completion')
})
