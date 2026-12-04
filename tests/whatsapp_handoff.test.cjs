const {test} = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const vm = require('node:vm')
const path = require('node:path')
const code = fs.readFileSync(path.join(__dirname, '../public-website/assets/handoff.js'), 'utf8')

function setup() {
  const clicks = []
  const window = {logisticsAds:{reportWhatsAppClick: kind => clicks.push(kind)}}
  const document = {createElement: tag => ({tag, children: [], listeners:{},
    append(...nodes) {this.children.push(...nodes)},
    addEventListener(name, callback) {this.listeners[name] = callback}
  })}
  vm.runInNewContext(code, {window, document, encodeURIComponent})
  return {handoff:window.logisticsHandoff, clicks}
}

test('quote prefill includes real business reference, selected option and price', () => {
  const {handoff, clicks} = setup()
  const message = handoff.messageFor({customer_no:'HC001',quote_no:'QUO-TEST',goods:'傢俬',weight:80,volume:1.5,
    district:'觀塘',currency:'CNY',need_go_upstairs:'1',has_elevator:'1'},
    {option_no:2,transport_method:'海運',total_price:'480.00'})
  const a = handoff.link(message,'WhatsApp 確認寄件','quote')
  assert.match(message,/HC001/)
  assert.match(message,/QUO-TEST/)
  assert.match(message,/方案：2/)
  assert.match(message,/CNY 480.00/)
  assert.match(message,/有電梯/)
  assert.equal(decodeURIComponent(a.href.split('?text=')[1]),message)
  assert.equal(a.rel,'noopener noreferrer')
  assert.equal(clicks.length,0)
  a.listeners.click()
  assert.deepEqual(clicks,['quote'])
})

test('expired quote is explicitly flagged; anonymous contact has no fake ID', () => {
  const {handoff} = setup()
  assert.match(handoff.messageFor({expired:true},{total_price:1}),/重新核價/)
  assert.doesNotMatch(decodeURIComponent(handoff.contact(null).href),/客戶編號/)
})
