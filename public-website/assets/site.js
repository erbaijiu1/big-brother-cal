(() => {
  'use strict'

  const $ = (selector) => document.querySelector(selector)
  const form = $('#quote-form')

  // Reveal sections only after JavaScript is confirmed available.
  const revealItems = [...document.querySelectorAll('[data-reveal]')]
  if (revealItems.length && 'IntersectionObserver' in window) {
    document.body.classList.add('reveal-ready')

    const revealObserver = new IntersectionObserver((entries, observer) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return

        entry.target.classList.add('is-visible')
        observer.unobserve(entry.target)
      })
    }, { threshold: 0.14 })

    revealItems.forEach((item) => revealObserver.observe(item))
  }

  $('#current-year').textContent = new Date().getFullYear()
  if (!form) return

  // A guide link can suggest a draft or a specific category, never submit it.
  const inquiry = new URLSearchParams(window.location.search).get('inquiry')
  const drafts = new Map([
    ['food', '想查詢內地食品集運到香港。食品名稱、保存方式、重量及香港收貨地區：'],
    ['homemade', '屋企人想寄家鄉特產到香港，可以幫我核實嗎？材料、做法、製作日期、保存方式及重量：'],
    ['cooked', '想問熟食寄香港。食品成分、包裝、保存溫度、食用期限、重量及收貨地區：'],
    ['cold', '想問冷鏈集運到香港。貨品、保存溫度、到倉日期、箱數、重量及收貨地區：'],
    ['frozen', '想問急凍食品寄香港。食品名稱、來源、包裝、重量及收貨地區：'],
    ['online', '想問網購食品集運。各店食品、保存方式、預計到倉日期及香港收貨地區：']
  ])
  const chatInput = $('#web-chat-input')
  if (window.location.hash === '#web-chat' && drafts.has(inquiry) && chatInput && !chatInput.value) {
    chatInput.value = drafts.get(inquiry)
  }

  const elements = {
    apiStatus: $('#api-status'),
    category: $('#category'),
    categoryDescription: $('#category-description'),
    quantity: $('#quantity'),
    weight: $('#weight'),
    length: $('#length'),
    width: $('#width'),
    height: $('#height'),
    volume: $('#volume'),
    chargeWeightTip: $('#charge-weight-tip'),
    district: $('#district'),
    subDistrict: $('#sub-district'),
    remoteTip: $('#remote-tip'),
    upstairsOptions: $('#upstairs-options'),
    submit: $('#quote-submit'),
    error: $('#form-error'),
    results: $('#quote-results'),
    resultList: $('#result-list'),
    closeResults: $('#close-results')
  }

  const state = {
    categories: [],
    districts: [],
    categoryReady: false,
    districtReady: false
  }
  let selfQuoteRetry = null
  let quoteFormStarted = false

  function markQuoteFormStart() {
    if (quoteFormStarted) return
    quoteFormStarted = true
    try { window.logisticsAnalytics?.trackEvent('quote_form_start') } catch (_) {}
  }
  form.addEventListener('input', markQuoteFormStart, { once: true })
  form.addEventListener('change', markQuoteFormStart, { once: true })

  function numberValue(input, fallback = 0) {
    const value = Number(input.value)
    return Number.isFinite(value) && value >= 0 ? value : fallback
  }

  function setStatus(message, type = '') {
    elements.apiStatus.textContent = message
    elements.apiStatus.className = `api-status ${type}`.trim()
  }

  function setError(message = '') {
    elements.error.textContent = message
    elements.error.hidden = !message
  }

  function updateReadyState() {
    const ready = state.categoryReady && state.districtReady
    elements.submit.disabled = !ready
    if (ready) setStatus('报价服务连接正常，分类与香港地区数据已加载。', 'ready')
  }

  async function requestJson(url, options = {}) {
    const response = await fetch(url, {
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
      ...options
    })

    if (!response.ok) throw new Error(`接口返回 ${response.status}`)
    return response.json()
  }

  async function loadCategories() {
    const payload = await requestJson('/cal_price/classify/classify_list', {
      method: 'POST',
      body: '{}'
    })
    if (payload.code !== 200 || !Array.isArray(payload.data)) throw new Error('分类数据格式不正确')

    state.categories = payload.data
    elements.category.replaceChildren(new Option('请选择货物分类', ''))
    payload.data.forEach((item) => {
      const option = new Option(item.main_category, item.category_id)
      if (item.sales_by_box) option.dataset.byBox = '1'
      option.dataset.description = item.sub_examples || ''
      elements.category.add(option)
    })
    elements.category.disabled = false
    state.categoryReady = true
    // Mixed or unidentified foods must keep the manual picker.
    if (window.location.hash === '#quote' && !elements.category.value) {
      const category = new Map([
        ['meat', '冷冻生肉'],
        ['ambient', '常温食品'],
        ['chilled', '冷链熟食·烘焙·豆制品']
      ]).get(inquiry)
      const matches = category && payload.data.filter(item => item.main_category === category)
      if (matches && matches.length === 1) {
        elements.category.value = String(matches[0].category_id)
        updateCategoryFields()
      }
    }
  }

  async function loadDistricts() {
    const payload = await requestJson('/cal_price/public/districts')
    const districts = Array.isArray(payload) ? payload : payload.data
    if (!Array.isArray(districts)) throw new Error('地区数据格式不正确')

    state.districts = districts
    elements.district.replaceChildren(new Option('请选择香港行政区', ''))
    districts.forEach((item) => {
      elements.district.add(new Option(item.name_cn, item.id))
    })
    elements.district.disabled = false
    state.districtReady = true
  }

  async function initializeQuote() {
    const results = await Promise.allSettled([loadCategories(), loadDistricts()])
    const failed = results.filter((result) => result.status === 'rejected')

    if (failed.length) {
      console.error('报价基础数据加载失败', failed)
      setStatus('报价服务暂时无法连接，请稍后刷新，或通过企业邮箱联系客服。', 'error')
      return
    }
    updateReadyState()
  }

  function updateCategoryFields() {
    const option = elements.category.selectedOptions[0]
    const byBox = option?.dataset.byBox === '1'
    if ($('#sales-speed').hidden === byBox) elements.quantity.value = byBox ? '' : '1'
    $('#sales-speed').hidden = !byBox
    $('#same-day').checked = false
    $('#quantity-label').textContent = byBox ? '外包裝箱數' : '貨物件數'
    $('#quantity-tip').textContent = byBox ? '請填整票的外箱總數，按箱計派送費' : '多件貨物請填寫總件數'
    elements.categoryDescription.textContent = option?.dataset.description
      ? `常见示例：${option.dataset.description}`
      : '请选择最接近的货物分类'
  }
  elements.category.addEventListener('change', updateCategoryFields)

  elements.district.addEventListener('change', () => {
    const district = state.districts.find((item) => String(item.id) === elements.district.value)
    const subs = district?.subs || []

    elements.subDistrict.replaceChildren(new Option(subs.length ? '请选择分区 / 地段' : '该行政区暂无细分地区', ''))
    subs.forEach((item) => {
      const option = new Option(item.name_cn, item.id)
      option.dataset.remote = item.is_remote ? '1' : '0'
      elements.subDistrict.add(option)
    })
    elements.subDistrict.disabled = !subs.length
    elements.remoteTip.textContent = ''
  })

  elements.subDistrict.addEventListener('change', () => {
    const option = elements.subDistrict.selectedOptions[0]
    if (!elements.subDistrict.value) {
      elements.remoteTip.textContent = ''
      return
    }
    elements.remoteTip.textContent = option?.dataset.remote === '1' ? '该地段可能适用偏远地区附加费' : '该地段当前未标记为偏远地区'
  })

  function updateVolumeAndChargeWeight(event) {
    const dimensions = [elements.length, elements.width, elements.height].map((input) => numberValue(input))
    if (dimensions.every((value) => value > 0) && event?.target !== elements.volume) {
      elements.volume.value = ((dimensions[0] * dimensions[1] * dimensions[2]) / 1000000).toFixed(6)
    }

    const weight = numberValue(elements.weight)
    const volume = numberValue(elements.volume)
    if (!weight && !volume) {
      elements.chargeWeightTip.textContent = '实重或体积至少填写一项；体积重按体积 × 200 参考计算'
      return
    }

    const volumeWeight = volume * 200
    const chargeWeight = Math.max(weight, volumeWeight)
    elements.chargeWeightTip.textContent = `参考计费重量 ${chargeWeight.toFixed(2)} kg（实重 ${weight.toFixed(2)} kg / 体积重 ${volumeWeight.toFixed(2)} kg，取较大值）`
  }

  ;[elements.weight, elements.length, elements.width, elements.height, elements.volume].forEach((input) => {
    input.addEventListener('input', updateVolumeAndChargeWeight)
  })

  form.addEventListener('change', (event) => {
    if (event.target.name === 'upstairs') {
      elements.upstairsOptions.hidden = event.target.value !== '1'
    }
  })

  function selectedRadio(name) {
    return form.querySelector(`input[name="${name}"]:checked`)?.value || '0'
  }

  function buildRequest() {
    const selectedSub = elements.subDistrict.selectedOptions[0]
    const needUpstairs = selectedRadio('upstairs')

    return {
      category_id: Number(elements.category.value),
      weight: numberValue(elements.weight),
      volume: numberValue(elements.volume),
      quantity: elements.category.selectedOptions[0]?.dataset.byBox ? numberValue(elements.quantity) : Math.max(1, Math.floor(numberValue(elements.quantity, 1))),
      extra_fee_data: {
        same_day: $('#same-day').checked,
        type: '袋装',
        need_go_upstairs: needUpstairs,
        district: Number(elements.district.value),
        sub_district: elements.subDistrict.value ? Number(elements.subDistrict.value) : null,
        is_remote: selectedSub?.dataset.remote === '1',
        has_elevator: needUpstairs === '1' ? selectedRadio('elevator') : '0',
        need_stairs: needUpstairs === '1' ? selectedRadio('stairs') : '0',
        input_mode: 'lwh',
        length: numberValue(elements.length),
        width: numberValue(elements.width),
        height: numberValue(elements.height)
      }
    }
  }

  function validateRequest(data) {
    if (!data.category_id) return '请选择货物分类。'
    if (elements.category.selectedOptions[0]?.dataset.byBox) {
      if (!Number.isInteger(data.quantity) || data.quantity < 1) return '請填寫外包裝箱數。'
      if (!data.weight) return '請填寫整票重量（公斤）。'
    }
    if (!data.weight && !data.volume) return '请填写货物实重，或填写体积/长宽高。'
    if (!data.extra_fee_data.district) return '请选择香港收货行政区。'
    return ''
  }

  function formLabels() {
    return {
      goods: elements.category.selectedOptions[0]?.textContent || '',
      district: elements.district.selectedOptions[0]?.textContent || '',
      sub_district: elements.subDistrict.value ? elements.subDistrict.selectedOptions[0]?.textContent || '' : ''
    }
  }

  function selfQuoteToken() {
    // Reuse an explicitly consented AI session if present, otherwise keep the form visitor separate.
    try {
      const chat = JSON.parse(localStorage.getItem('logistics_web_chat_v1') || 'null')
      if (chat?.expiresAt > Date.now() && /^[a-f0-9]{64}$/.test(chat.token)) return chat.token
      const old = sessionStorage.getItem('logistics_self_quote_v1')
      if (/^[a-f0-9]{64}$/.test(old || '')) return old
    } catch (_) {}
    const token = Array.from(crypto.getRandomValues(new Uint8Array(32)), b => b.toString(16).padStart(2, '0')).join('')
    try { sessionStorage.setItem('logistics_self_quote_v1', token) } catch (_) {}
    return token
  }

  async function recordedQuote(data, requestId) {
    const extra = data.extra_fee_data
    return requestJson('/logistics_ai_agent/api/web-chat/self-quote', {
      method: 'POST', body: JSON.stringify({
        session_token: selfQuoteToken(), request_id: requestId,
        same_day: data.extra_fee_data.same_day,
        category_id: data.category_id, weight: data.weight,
        volume: data.volume, quantity: data.quantity, district: extra.district,
        sub_district: extra.sub_district, need_go_upstairs: extra.need_go_upstairs === '1',
        has_elevator: extra.has_elevator === '1', need_stairs: extra.need_stairs === '1',
        is_remote: extra.is_remote, length: extra.length, width: extra.width, height: extra.height
      })
    })
  }

  form.addEventListener('submit', async (event) => {
    event.preventDefault()
    setError()

    const data = buildRequest()
    const labels = formLabels()
    const validationMessage = validateRequest(data)
    if (validationMessage) {
      setError(validationMessage)
      try { window.logisticsAnalytics?.trackEvent('quote_submit', { result: 'validation_error' }) } catch (_) {}
      return
    }

    const previousLabel = elements.submit.querySelector('span').textContent
    elements.submit.disabled = true
    elements.submit.querySelector('span').textContent = '正在计算…'

    try {
      const requestKey = JSON.stringify(data)
      if (selfQuoteRetry?.requestKey !== requestKey) {
        selfQuoteRetry = { requestKey, requestId: crypto.randomUUID() }
      }
      const payload = await recordedQuote(data, selfQuoteRetry.requestId)
      if (!Array.isArray(payload.quotes)) throw new Error('报价数据格式不正确')
      selfQuoteRetry = null
      const quotes = payload.quotes.map(quote => ({...quote, ...labels}))
      window.logisticsHandoff.renderQuotes(elements.resultList, quotes, quotes[0]?.customer_no)
      elements.results.hidden = false
      elements.results.scrollTop = 0
      if (!quotes.length) {
        const empty = document.createElement('p')
        empty.textContent = '暫未匹配到可用報價，請聯絡客服確認。'
        elements.resultList.prepend(empty)
      }
      const quoteOptions = quotes.flatMap(q => q.options || [])
      const hasPositiveQuote = quoteOptions.some(o => Number.isFinite(Number(o?.total_price)) && Number(o.total_price) > 0)
      try { window.logisticsAnalytics?.trackEvent('quote_submit', { result: hasPositiveQuote ? 'success' : 'empty' }) } catch (_) {}
      // Track only successfully persisted real quotes.
      try {
        window.logisticsAnalytics?.trackEvent('quote_success', {
          request: data, quotes: quoteOptions,
          quoteNo: quotes[0]?.quote_no
        })
      } catch (trackingError) {
        console.warn("广告衡量不可用", trackingError)
      }
    } catch (error) {
      console.error('报价失败', error)
      setError('报价服务暂时不可用，请稍后重试或通过 WhatsApp 联系客服。')
      try { window.logisticsAnalytics?.trackEvent('quote_submit', { result: 'api_error' }) } catch (_) {}
    } finally {
      elements.submit.disabled = false
      elements.submit.querySelector('span').textContent = previousLabel
    }
  })

  elements.closeResults.addEventListener('click', () => {
    elements.results.hidden = true
  })

  initializeQuote()
})()
