(() => {
  'use strict'
  const phone = '8614739720184' // Existing website business contact.
  const cta = 'WhatsApp 聯絡客服確認寄件'
  const has = value => value !== null && value !== undefined && value !== ''
  const flag = value => value === true || value === '1' || value === 1
  function messageFor(quote, option) {
    const lines = ['你好，我想確認以下寄件報價：']
    if (quote.customer_no) lines.push('客戶編號：' + quote.customer_no)
    if (quote.quote_no) lines.push('報價編號：' + quote.quote_no)
    if (quote.goods) lines.push('貨物：' + quote.goods)
    if (Number(quote.weight) > 0) lines.push('重量：' + quote.weight + ' kg')
    if (Number(quote.volume) > 0) lines.push('體積：' + quote.volume + ' m³')
    if (Number(quote.quantity) > 0) lines.push('件數：' + quote.quantity)
    if (quote.district || quote.sub_district) lines.push('派送：' + [quote.district, quote.sub_district].filter(Boolean).join(' / '))
    if (has(quote.need_go_upstairs)) {
      lines.push('上樓：' + (flag(quote.need_go_upstairs) ? (has(quote.has_elevator) ? (flag(quote.has_elevator) ? '有電梯' : '無電梯') : '待確認') : '地面交收'))
    }
    const routes = option.route_codes || []
    let routeText = ''
    if (routes.length > 1) {
      routeText = routes.map((code, index) => '第' + (index + 1) + '項 ' + (code || '待核對')).join('、')
    } else if (routes[0]) {
      routeText = routes[0]
    } else if (quote.quote_no) {
      routeText = '待核對' + (option.option_no ? '（方案 ' + option.option_no + '）' : '')
    }
    const transportParts = [option.transport_method, routeText].filter(Boolean)
    if (transportParts.length) lines.push('運輸：' + transportParts.join(' '))
    if (Number(option.total_price) > 0) lines.push('參考運費：' + (quote.currency || 'CNY') + ' ' + Number(option.total_price).toFixed(2))
    for (const assumption of option.assumptions || []) lines.push('備註：' + assumption)
    if (quote.expired) lines.push('此報價已過期，請重新核價。')
    lines.push('請問下一步如何安排寄件？')
    return lines.join('\n')
  }
  function link(text, label, kind = 'contact', position = 'other') {
    const node = document.createElement('a')
    node.className = 'wa-handoff'
    node.href = 'https://wa.me/' + phone + '?text=' + encodeURIComponent(text)
    node.target = '_blank'
    node.rel = 'noopener noreferrer'
    node.textContent = label
    node.__waTracked = true
    node.addEventListener('click', () => {
      try { window.logisticsAnalytics?.trackEvent('whatsapp_click', { kind, position }) } catch (_) {}
    })
    return node
  }
  function contact(customerNo, label = 'WhatsApp 聯絡客服', position = 'other') {
    return link('你好，我想查詢內地至香港物流。' + (customerNo ? '\n客戶編號：' + customerNo : ''), label, 'contact', position)
  }
  function shippingSteps() {
    const details = document.createElement('details')
    details.className = 'wa-steps'
    const summary = document.createElement('summary')
    summary.textContent = '寄件流程'
    const list = document.createElement('ol')
    for (const step of ['聯絡客服確認貨物及取得倉庫地址', '安排賣家或自行寄貨到倉', '到倉核實重量及運費', '付款後安排發貨至香港']) {
      const item = document.createElement('li')
      item.textContent = step
      list.append(item)
    }
    details.append(summary, list)
    return details
  }
  function quoteCard(quote, option) {
    const card = document.createElement('article')
    card.className = 'wa-quote-card'
    const heading = document.createElement('strong')
    heading.textContent = '參考運費 · ' + (quote.currency || 'CNY') + ' ' + Number(option.total_price).toFixed(2)
    const details = document.createElement('p')
    const summary = []
    if (quote.goods) summary.push('貨物：' + quote.goods)
    if (Number(quote.weight) > 0) summary.push('重量：' + quote.weight + ' kg')
    if (Number(quote.volume) > 0) summary.push('體積：' + quote.volume + ' m³')
    if (quote.district || quote.sub_district) summary.push('目的地：' + [quote.district, quote.sub_district].filter(Boolean).join(' / '))
    details.textContent = summary.join(' · ')
    const notice = document.createElement('small')
    notice.textContent = quote.expired ? '歷史報價已過期，請客服重新核價。' : '參考報價，運費會根據貨物重量及體積計算，最終以實際入倉及派送確認為準。'
    card.append(heading, details)
    for (const fee of option.fee_details || []) {
      const row = document.createElement('small')
      row.textContent = fee.name + '：' + (quote.currency || 'CNY') + ' ' + fee.amount
      card.append(row)
    }
    for (const assumption of option.assumptions || []) {
      if (assumption.includes('地面交收')) continue
      const row = document.createElement('small')
      row.textContent = assumption
      card.append(row)
    }
    card.append(notice, link(messageFor(quote, option), quote.expired ? 'WhatsApp 重新核價' : cta, 'quote', 'quote_card'))
    const handoffHint = document.createElement('small')
    handoffHint.textContent = '點擊後會帶上報價資料，客服將協助確認。'
    card.append(handoffHint)
    if (!quote.expired) card.append(shippingSteps())
    return card
  }
  function renderQuotes(parent, quotes, customerNo) {
    parent.replaceChildren()
    for (const [index, quote] of (quotes || []).entries()) {
      if (index > 0) {
        const label = document.createElement('small')
        label.textContent = '歷史報價 · ' + (quote.quote_no || '')
        parent.append(label)
      }
      const cheapest = (quote.options || [])
        .filter(option => Number.isFinite(Number(option.total_price)) && Number(option.total_price) > 0)
        .reduce((best, option) => !best || Number(option.total_price) < Number(best.total_price) ? option : best, null)
      if (cheapest) parent.append(quoteCard(quote, cheapest))
    }
    if (!parent.childElementCount) parent.append(contact(customerNo, undefined, 'quote_card'))
  }
  function renderChatHandoff(parent, quotes, customerNo) {
    const previousSteps = parent.querySelector('.wa-steps')
    parent.replaceChildren()
    const quote = (quotes || [])[0]
    const option = (quote?.options || [])
      .filter(item => Number(item.total_price) > 0)
      .reduce((best, item) => !best || Number(item.total_price) < Number(best.total_price) ? item : best, null)
    parent.append(option
      ? link(messageFor(quote, option), 'WhatsApp 聯絡客服', 'quote', 'chat_handoff')
      : contact(customerNo, undefined, 'chat_handoff'))
    if (option && !quote.expired) parent.append(previousSteps || shippingSteps())
  }
  window.logisticsHandoff = Object.freeze({messageFor, link, contact, quoteCard, renderQuotes, renderChatHandoff})
})()
