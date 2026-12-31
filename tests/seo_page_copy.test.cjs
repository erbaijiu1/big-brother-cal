'use strict'

const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')

const ROOT = path.resolve(__dirname, '..')
const SCRIPT_PATH = path.join(ROOT, 'public-website/assets/seo-page.js')
const LOGISTICS_DIR = path.join(ROOT, 'public-website/logistics')

const BUSINESS_PAGES = [
  'sams-club-frozen-food-to-hong-kong/index.html',
  'sams-club-xiaohongshu-frozen-food-hong-kong/index.html',
  'frozen-food-consolidation-hong-kong/index.html',
  'cold-chain-freight-cost-hong-kong/index.html',
  'china-hong-kong-cold-chain/index.html',
  'online-food-cold-chain-hong-kong/index.html',
  'food-transport-hong-kong/index.html',
  'food-shipping-guide-hong-kong/index.html',
  'b2b-cold-chain-ltl-vs-ftl-hong-kong/index.html',
  'index.html',
  'guides/index.html',
  'mainland-hong-kong-parcel-consolidation/index.html',
  'online-shopping-shipping-to-hong-kong/index.html',
  'shenzhen-hong-kong-freight/index.html',
]

function loadSeoPageHarness(targetText) {
  const listeners = {}
  const copied = []
  const timers = []

  const buttonFactory = attrs => ({
    attrs,
    dataset: {},
    textContent: '一鍵複製填寫模板',
    classList: {
      toggle() {},
      remove() {},
    },
    hasAttribute(name) {
      return Object.prototype.hasOwnProperty.call(this.attrs, name)
    },
    getAttribute(name) {
      return this.hasAttribute(name) ? this.attrs[name] : null
    },
  })

  const context = {
    document: {
      addEventListener(type, fn) {
        listeners[type] = fn
      },
      getElementById(id) {
        if (id === 'copy-prompt') return { textContent: targetText }
        return null
      },
      createElement() {
        return {
          value: '',
          style: {},
          setAttribute() {},
          select() {},
        }
      },
      body: {
        appendChild() {},
        removeChild() {},
      },
      execCommand() {
        return true
      },
    },
    navigator: {
      clipboard: {
        writeText(text) {
          copied.push(text)
          return Promise.resolve()
        },
      },
    },
    setTimeout(fn) {
      timers.push(fn)
      return timers.length
    },
    clearTimeout() {},
  }

  vm.runInNewContext(fs.readFileSync(SCRIPT_PATH, 'utf8'), context, { filename: SCRIPT_PATH })

  return {
    copied,
    async clickButton(attrs) {
      const btn = buttonFactory(attrs)
      const event = {
        target: {
          closest(selector) {
            const hasTemplate = btn.hasAttribute('data-copy-template')
            const hasTarget = btn.hasAttribute('data-copy-target')
            if (selector.includes('[data-copy-template]') && hasTemplate) return btn
            if (selector.includes('[data-copy-target]') && hasTarget) return btn
            return null
          },
        },
      }
      listeners.click(event)
      await new Promise(resolve => setImmediate(resolve))
      return btn
    },
  }
}

test('seo-page.js prefers data-copy-template over data-copy-target', async () => {
  const harness = loadSeoPageHarness('「示例訂單：2 箱 16 公斤將軍澳」')
  const template = '山姆凍品查詢｜貨品：【 】｜總重：【 ／未確認】｜香港地區：【 】'

  const btn = await harness.clickButton({
    'data-copy-target': 'copy-prompt',
    'data-copy-template': template,
  })

  assert.deepEqual(harness.copied, [template])
  assert.equal(btn.textContent, '已複製 ✓')
})

test('seo-page.js falls back to data-copy-target when data-copy-template is omitted', async () => {
  const harness = loadSeoPageHarness('「示例文字內容」')

  const btn = await harness.clickButton({
    'data-copy-target': 'copy-prompt',
  })

  assert.deepEqual(harness.copied, ['示例文字內容'])
  assert.equal(btn.textContent, '已複製 ✓')
})

test('all 14 logistics business pages copy blank fill-in templates via seo-page.js?v=1.0.1', async () => {
  const forbiddenExamples = ['16 公斤', '8 公斤', '將軍澳', '乾木耳', '沙田', '觀塘']

  for (const relPath of BUSINESS_PAGES) {
    const html = fs.readFileSync(path.join(LOGISTICS_DIR, relPath), 'utf8')
    assert.match(html, /<script src="\/assets\/seo-page\.js\?v=1\.0\.1" defer><\/script>/, `${relPath} must load seo-page.js?v=1.0.1`)

    const btnMatch = html.match(/<button\b[^>]*class="[^"]*\bseo-copy-btn\b[^"]*"[^>]*>/)
    assert.ok(btnMatch, `${relPath} must include a .seo-copy-btn button`)
    const btnTag = btnMatch[0]
    const attrs = {}
    for (const m of btnTag.matchAll(/\b(data-copy-(?:target|template))="([^"]*)"/g)) {
      attrs[m[1]] = m[2]
    }
    assert.ok(
      Object.prototype.hasOwnProperty.call(attrs, 'data-copy-target') ||
        Object.prototype.hasOwnProperty.call(attrs, 'data-copy-template'),
      `${relPath} copy button must define data-copy-target or data-copy-template`
    )

    const promptMatch = html.match(/<p id="copy-prompt">([\s\S]*?)<\/p>/)
    assert.ok(promptMatch, `${relPath} must keep #copy-prompt example visible`)
    const promptText = promptMatch[1].trim()
    const normalizedPrompt = promptText.startsWith('「') && promptText.endsWith('」')
      ? promptText.slice(1, -1).trim()
      : promptText

    const harness = loadSeoPageHarness(promptText)
    await harness.clickButton(attrs)

    assert.equal(harness.copied.length, 1, `${relPath} must copy exactly one string`)
    const copiedText = harness.copied[0]
    assert.ok(copiedText.includes('【 】'), `${relPath} copied text must include blank 【 】 placeholder`)
    assert.notEqual(copiedText, normalizedPrompt, `${relPath} must not copy the #copy-prompt example verbatim`)

    for (const bad of forbiddenExamples) {
      assert.equal(copiedText.includes(bad), false, `${relPath} copied text must not include example value "${bad}"`)
    }
  }
})

test('sams-club page separates raw seafood from Cap. 132AK and syncs FAQPage JSON-LD', () => {
  const html = fs.readFileSync(
    path.join(LOGISTICS_DIR, 'sams-club-frozen-food-to-hong-kong/index.html'),
    'utf8'
  )

  const row4Match = html.match(/<th scope="row">冰鮮／急凍生肉、牛扒及蛋類（高風險）<\/th>[\s\S]*?<\/tr>/)
  assert.ok(row4Match, 'Row 4 for raw meat/eggs must exist')
  assert.equal(row4Match[0].includes('生海鮮'), false, 'Row 4 must not include 生海鮮 under Cap. 132AK')

  const row5Match = html.match(/<th scope="row">冰鮮／急凍生海鮮及水產（須逐項核實）<\/th>[\s\S]*?<\/tr>/)
  assert.ok(row5Match, 'Row 5 for raw seafood must exist')
  assert.ok(row5Match[0].includes('不屬第 132AK 章'))

  const ldScripts = [...html.matchAll(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/g)]
  const faqLd = ldScripts.map(m => JSON.parse(m[1])).find(data => data['@type'] === 'FAQPage')
  assert.ok(faqLd, 'FAQPage JSON-LD must exist')

  const visibleFaqs = [...html.matchAll(/<details class="seo-faq"[^>]*>\s*<summary>([\s\S]*?)<\/summary>\s*<div class="seo-faq-answer"><p>([\s\S]*?)<\/p><\/div>\s*<\/details>/g)]
  assert.equal(faqLd.mainEntity.length, visibleFaqs.length)

  visibleFaqs.forEach((m, idx) => {
    assert.equal(faqLd.mainEntity[idx].name, m[1].trim(), `FAQ #${idx + 1} question mismatch`)
    assert.equal(faqLd.mainEntity[idx].acceptedAnswer.text, m[2].trim(), `FAQ #${idx + 1} answer mismatch`)
  })
  assert.ok(faqLd.mainEntity[1].acceptedAnswer.text.includes('不屬第 132AK 章'))
  assert.ok(faqLd.mainEntity[1].acceptedAnswer.text.includes('魚、蝦、蟹、貝類'))
})

test('faq page syncs 13 Q&As with FAQPage JSON-LD and follows confirmed facts', () => {
  const html = fs.readFileSync(path.join(LOGISTICS_DIR, 'faq/index.html'), 'utf8')
  const ldScripts = [...html.matchAll(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/g)]
  const faqLd = ldScripts.map(m => JSON.parse(m[1])).find(data => data['@type'] === 'FAQPage')
  assert.ok(faqLd, 'FAQPage JSON-LD must exist')

  const visibleSummaries = [...html.matchAll(/<details class="seo-faq"[^>]*>\s*<summary>([\s\S]*?)<\/summary>/g)].map(m => m[1].trim())
  assert.equal(faqLd.mainEntity.length, 13)
  assert.equal(visibleSummaries.length, 13)
  visibleSummaries.forEach((summary, idx) => {
    assert.equal(faqLd.mainEntity[idx].name, summary, `FAQ #${idx + 1} summary mismatch`)
  })

  for (const required of ['不支持配送至香港', 'AlipayHK', '最快 1–2 日', '按需協助補冰', '不屬第 132AK 章', '<ol class="seo-flowchart"']) {
    assert.ok(html.includes(required), `faq page must include "${required}"`)
  }
  assert.match(html, /<link rel="stylesheet" href="\/assets\/seo\.css\?v=1\.2\.1">/)
  const flowSteps = [...html.matchAll(/<span class="seo-flow-step">(\d+)<\/span>/g)].map(m => m[1])
  assert.deepEqual(flowSteps, ['01', '02', '03', '04'])
  for (const forbidden of ['FPS', '全部買到', '**', 'seo-tldr-card', 'sec-template', 'seo-cta-band']) {
    assert.equal(html.includes(forbidden), false, `faq page must not include "${forbidden}"`)
  }
  assert.equal(/\bAI\b/.test(html), false, 'faq page must not contain standalone AI wording')
})

test('floating WhatsApp button stays fixed on mobile H5', () => {
  const chatCss = fs.readFileSync(path.join(ROOT, 'public-website/assets/chat.css'), 'utf8')
  const indexHtml = fs.readFileSync(path.join(ROOT, 'public-website/index.html'), 'utf8')

  assert.equal(
    /\.wa-floating\s*\{[^}]*position\s*:\s*static/.test(chatCss),
    false,
    'chat.css must not reset .wa-floating to position:static on mobile'
  )
  assert.match(chatCss, /\.wa-floating\{[^}]*position:fixed/)
  assert.match(indexHtml, /<link rel="stylesheet" href="\/assets\/chat\.css\?v=1\.4\.8">/)
})

test('llms.txt lists all sitemap URLs and accurate brand/compliance facts', () => {
  const llms = fs.readFileSync(path.join(ROOT, 'public-website/llms.txt'), 'utf8')
  const sitemap = fs.readFileSync(path.join(ROOT, 'public-website/sitemap.xml'), 'utf8')
  const urls = [...sitemap.matchAll(/<loc>([^<]+)<\/loc>/g)].map(m => m[1])
  assert.equal(urls.length, 16)
  for (const url of urls) {
    assert.ok(llms.includes(url), `llms.txt must include sitemap URL ${url}`)
  }
  for (const required of ['大哥中港物流', 'https://www.dagehk.com/', 'AlipayHK', '不屬第 132AK 章']) {
    assert.ok(llms.includes(required), `llms.txt must include "${required}"`)
  }
  for (const forbidden of ['FPS', '全部買到', 'yjhcai.cn']) {
    assert.equal(llms.includes(forbidden), false, `llms.txt must not include "${forbidden}"`)
  }
})

test('food guides keep visible FAQs and structured questions in order with matching new answers', () => {
  const pages = ['food-transport-hong-kong', 'cold-chain-freight-cost-hong-kong', 'china-hong-kong-cold-chain', 'frozen-food-consolidation-hong-kong', 'faq']
  for (const page of pages) {
    const html = fs.readFileSync(path.join(LOGISTICS_DIR, page, 'index.html'), 'utf8')
    const schemas = [...html.matchAll(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/g)]
      .map(m => JSON.parse(m[1])).filter(obj => obj['@type'] === 'FAQPage')
    assert.equal(schemas.length, 1)
    const questions = schemas[0].mainEntity
    const visible = [...html.matchAll(/<summary>(.*?)<\/summary>\s*<div class="seo-faq-answer">([\s\S]*?)<\/div>/g)]
    assert.deepEqual(questions.map(q => q.name), visible.map(m => m[1]), page)
    for (const [i, [, title, body]] of visible.entries()) {
      if (/家人寄自製|真空包裝嘅熟食|深圳凍肉寄香港|自己包嘅急凍|鄉下屋企人|^(5|10|20) 公斤/.test(title)) {
        assert.equal(questions[i].acceptedAnswer.text, body.replace(/<[^>]+>/g, '').trim(), title)
      }
    }
  }
})
