const {test} = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const vm = require('node:vm')
const path = require('node:path')
const code = fs.readFileSync(path.join(__dirname, '../public-website/assets/handoff.js'), 'utf8')
const siteCode = fs.readFileSync(path.join(__dirname, '../public-website/assets/site.js'), 'utf8')

function setup() {
  const clicks = []
  const window = {logisticsAnalytics:{trackEvent: (name, details) => {
    if (name === 'whatsapp_click') clicks.push(details.kind)
  }}}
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
  assert.doesNotMatch(message,/方案：/)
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

test('renderQuotes displays only the cheapest positive option per quote', () => {
  const {handoff} = setup()
  const parent = {children: [], replaceChildren() {this.children = []}, append(node) {this.children.push(node)}, get childElementCount() {return this.children.length}}
  handoff.renderQuotes(parent, [{quote_no:'QUO-1', currency:'CNY', options:[
    {option_no:1, transport_method:'陆运', total_price:356, route_codes:['普A']},
    {option_no:2, transport_method:'陆运', total_price:371.2},
    {option_no:3, transport_method:'海运', total_price:400}
  ]}], 'HC001')
  assert.equal(parent.children.length, 1)
  assert.match(parent.children[0].children[0].textContent, /356\.00/)
  const href = decodeURIComponent(parent.children[0].children.find(node => node.tag === 'a').href)
  assert.match(href, /運輸：陆运 普A/)
  assert.doesNotMatch(href, /報價渠道/)
})

test('self-service quote reuses one request id after a failed attempt', () => {
  assert.match(siteCode, /selfQuoteRetry\?\.requestKey !== requestKey/)
  assert.match(siteCode, /request_id: requestId/)
  assert.match(siteCode, /selfQuoteRetry = null/)
})


test('chat retains quote details and shows collapsible steps only for current quotes', () => {
  const {handoff} = setup()
  const parent = {children: [], replaceChildren() {this.children = []}, append(node) {this.children.push(node)},
    querySelector() {return this.children.find(node => node.tag === 'details')}}
  handoff.renderChatHandoff(parent, [{quote_no:'QUO-1', goods:'梳化', options:[
    {total_price:500, route_codes:['冻L']}, {total_price:460, route_codes:['冻A'], assumptions:['按地面交收計算']}
  ]}], 'HC001')
  assert.equal(parent.children.length, 2)
  const steps = parent.children[1]
  assert.equal(steps.tag, 'details')
  assert.ok(!steps.open)
  assert.equal(parent.children[0].tag, 'a')
  const message = decodeURIComponent(parent.children[0].href.split('?text=')[1])
  assert.match(message, /QUO-1/)
  assert.match(message, /460.00/)
  assert.match(message, /運輸：冻A/)
  assert.doesNotMatch(message, /報價渠道/)
  assert.doesNotMatch(message, /冻L/)
  assert.match(message, /地面交收/)
  steps.open = true
  handoff.renderChatHandoff(parent, [{options:[{total_price:460}]}], 'HC001')
  assert.equal(parent.children[1].open, true)
  for (const quotes of [[], [{expired:true, options:[{total_price:460}]}]]) {
    handoff.renderChatHandoff(parent, quotes, 'HC001')
    assert.equal(parent.children.length, 1)
  }
})

test('multi-cargo preserves missing routes and old quotes never invent a channel', () => {
  const {handoff} = setup()
  const quote = {quote_no:'QUO-1'}
  assert.match(handoff.messageFor(quote, {route_codes:['冻A', null, '冻B']}), /第1項 冻A、第2項 待核對、第3項 冻B/)
  assert.match(handoff.messageFor(quote, {option_no:2}), /待核對（方案 2）/)
})
