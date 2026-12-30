const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')

const root = path.join(__dirname, '../public-website')
const script = fs.readFileSync(path.join(root, 'assets/site.js'), 'utf8')
const categories = ['冷冻生肉', '冷链熟食·烘焙·豆制品', '常温食品'].map((main_category, i) => ({
  main_category, category_id: 80 + i, sales_by_box: i < 2, sub_examples: 'example'
}))

async function page(inquiry, hash, items = categories, draft = '') {
  const nodes = new Map()
  const get = selector => {
    if (!nodes.has(selector)) nodes.set(selector, {
      value: '', dataset: {}, hidden: true, options: [],
      addEventListener() {},
      add(option) { this.options.push(option) },
      replaceChildren(option) { this.options = [option] },
      get selectedOptions() { return this.options.filter(o => o.value === this.value) }
    })
    return nodes.get(selector)
  }
  get('#web-chat-input').value = draft
  const calls = []
  const document = { querySelector: get, querySelectorAll: () => [], addEventListener() {} }
  const window = { location: { search: '?inquiry=' + inquiry, hash } }
  const fetch = async url => {
    calls.push(url)
    return { ok: true, json: () => url.endsWith('districts') ? [] : { code: 200, data: items } }
  }
  function Option(text, value) { Object.assign(this, { text, value: String(value), dataset: {} }) }
  vm.runInNewContext(script, { window, document, fetch, Option, URLSearchParams, console })
  await new Promise(resolve => setImmediate(resolve))
  assert.deepEqual(calls, ['/cal_price/classify/classify_list', '/cal_price/public/districts'])
  assert.equal(get('#api-status').className, 'api-status ready')
  return get
}

test('quote presets require a unique live category and run normal box and description rules', async () => {
  for (const [i, source] of ['meat', 'chilled', 'ambient'].entries()) {
    const get = await page(source, '#quote')
    assert.equal(get('#category').value, String(categories[i].category_id))
    assert.equal(get('#sales-speed').hidden, i === 2)
    assert.match(get('#category-description').textContent, /example/)
  }
  for (const [source, items] of [['meat', []], ['meat', categories.concat(categories)], ['frozen'], ['homemade'], ['unknown']]) {
    const get = await page(source, '#quote', items)
    assert.equal(get('#category').value, '')
  }
})

test('chat drafts respect existing input and never assume a purchase for family food', async () => {
  const get = await page('homemade', '#web-chat')
  assert.match(get('#web-chat-input').value, /家鄉特產/)
  assert.equal((await page('food', '#web-chat', categories, 'old'))('#web-chat-input').value, 'old')
  assert.equal((await page('unknown', '#web-chat'))('#web-chat-input').value, '')
  assert.equal((await page('food', '#quote'))('#web-chat-input').value, '')
  const html = fs.readFileSync(path.join(root, 'logistics/frozen-food-consolidation-hong-kong/index.html'), 'utf8')
  const messages = [...html.matchAll(/href="(https:\/\/wa.me\/[^"]+)"/g)]
  assert.ok(messages.length > 0)
  for (const [, href] of messages) {
    const message = new URL(href).searchParams.get('text')
    assert.match(message, /家人寄出/)
    assert.doesNotMatch(message, /京東|淘寶/)
  }
})

test('weight enquiries prefill only the requested scenario, without public fee amounts', () => {
  for (const [slug, weight, source] of [
    ['cold-chain-freight-cost-hong-kong', 5, 'meat'],
    ['cold-chain-freight-cost-hong-kong', 10, 'frozen'],
    ['food-transport-hong-kong', 20, 'cooked'],
    ['b2b-cold-chain-ltl-vs-ftl-hong-kong', 100, 'cold']
  ]) {
    const html = fs.readFileSync(path.join(root, 'logistics', slug, 'index.html'), 'utf8')
    const links = [...html.matchAll(/<a [^>]*href="(https:\/\/wa\.me\/[^"]+)"[^>]*>/g)]
    const matching = links.filter(([tag, url]) =>
      tag.includes('data-inquiry="' + source + '"') &&
      new URL(url).searchParams.get('text').includes('約 ' + weight + ' 公斤'))
    assert.equal(matching.length, 1, slug + ' ' + weight)
    const scene = html.match(/<section id="(?:shipment-examples|weekly-supply)">([\s\S]*?)<\/section>/)
    assert.ok(scene, slug)
    assert.doesNotMatch(scene[1] + new URL(matching[0][1]).searchParams.get('text'), /[$¥￥]|(?:HKD|CNY)\s*\d|\d\s*元/)
  }
})
