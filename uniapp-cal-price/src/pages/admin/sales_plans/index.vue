<template>
  <view class="page">
    <view class="container">
      <AdminHomeLink />

      <view v-if="!book" class="card empty-card">
        {{ error || '正在读取销售报价配置…' }}
      </view>

      <!-- ================= 首页：分类 → 渠道 ================= -->
      <template v-else-if="!draft">
        <view class="card">
          <view class="top-bar">
            <view class="field">
              <text class="field-label">货物分类</text>
              <picker :range="categories" range-key="name" :value="index" @change="selectCategory(Number($event.detail.value))">
                <view class="picker-box">
                  <text class="picker-text">{{ category.name }}</text>
                  <text class="picker-arrow">▾</text>
                </view>
              </picker>
            </view>

            <template v-if="plan">
              <view class="field">
                <text class="field-label">销售报价</text>
                <view class="switch-inline">
                  <switch :checked="plan.enabled" color="#2563eb" @change="plan.enabled = $event.detail.value" />
                  <text :class="['status-pill', plan.enabled ? 'pill-green' : 'pill-gray']">
                    {{ plan.enabled ? '已启用' : '已停用' }}
                  </text>
                </view>
              </view>

              <view class="field">
                <text class="field-label">最低单票利润</text>
                <view class="compact-input">
                  <input v-model="plan.min_profit" type="digit" class="c-input" />
                  <text class="c-unit">元</text>
                </view>
              </view>
            </template>

            <view v-else class="field">
              <button size="mini" type="primary" class="btn-primary" @click="createPlan">配置销售报价</button>
            </view>
          </view>

          <view v-if="plan" class="info-banner">
            优先使用首选渠道；若未配置销售渠道、利润不足、无法承运或需上楼，自动回退原有成本加价兜底。停用渠道不参与销售及兜底报价。入仓地址跟随实际承运渠道。
          </view>
          <view v-else class="info-banner muted">
            该分类当前沿用原有渠道加价报价。点击「配置销售报价」并启用后切换。
          </view>
        </view>

        <view v-if="plan" class="card">
          <view class="card-head">
            <view class="card-head-left">
              <text class="card-title">承运渠道</text>
              <text class="count-badge">{{ rows.length }} 个</text>
              <text v-if="plan.preferred" class="pref-hint">当前首选：{{ plan.preferred }}</text>
            </view>
            <view class="card-head-right">
              <button v-if="plan.preferred" size="mini" class="btn-ghost" @click="setPreferred('')">取消首选</button>
              <button size="mini" class="btn-ghost" @click="edit('')">编辑分类默认价</button>
              <picker v-if="addableChannels.length" :range="addableChannels" range-key="label" @change="addChannel(Number($event.detail.value))">
                <button size="mini" class="btn-outline">＋ 添加渠道</button>
              </picker>
            </view>
          </view>

          <view v-if="!rows.length" class="empty-box">
            尚未添加销售渠道，当前将使用原有成本加价兜底。
            <text v-if="addableChannels.length">请点击右上角「＋ 添加渠道」从已有渠道中选择。</text>
            <text v-else>（请先在渠道管理及报价规则中配置该分类的成本规则）</text>
          </view>

          <view v-else class="table">
            <view class="table-tr table-th">
              <text>渠道 / 收货地址</text>
              <text>优先级</text>
              <text>报价规则</text>
              <text class="th-right">操作</text>
            </view>

            <view v-for="row in rows" :key="row.code" :class="['table-tr', { 'row-paused': !active(row.code) }]">
              <view class="ch-cell">
                <view class="ch-main">
                  <text class="ch-code">{{ row.code }}</text>
                  <text v-if="row.name && row.name !== row.code" class="ch-name">{{ row.name }}</text>
                </view>
                <text :class="['addr-link', row.has_address ? 'addr-ok' : 'addr-warn']" @click="openChannels(row.code)">
                  {{ row.has_address ? '已配收货地址' : '⚠ 未配收货地址 · 去配置' }}
                </text>
              </view>

              <view>
                <text v-if="!active(row.code)" class="status-pill pill-gray">已停用</text>
                <text v-else-if="row.code === plan.preferred" class="status-pill pill-gold">★ 首选</text>
                <text v-else class="status-pill pill-blue">备用</text>
              </view>

              <view>
                <text v-if="!active(row.code)" class="rule-muted">—</text>
                <text v-else-if="plan.overrides[row.code]" class="rule-tag tag-custom">独立配置</text>
                <text v-else-if="row.code !== plan.preferred && plan.preferred" class="rule-tag tag-inherit">继承 {{ plan.preferred }}</text>
                <text v-else class="rule-tag tag-default">分类默认价</text>
              </view>

              <view class="row-actions">
                <button size="mini" class="btn-outline" @click="edit(row.code)">编辑报价</button>
                <button v-if="active(row.code) && row.code !== plan.preferred" size="mini" class="btn-ghost" @click="setPreferred(row.code)">设为首选</button>
                <button size="mini" class="btn-ghost" @click="toggle(row.code)">{{ active(row.code) ? '停用' : '启用' }}</button>
                <text v-if="row.code !== plan.preferred" class="text-danger" @click="removeChannel(row.code)">移出</text>
              </view>
            </view>
          </view>

          <view v-if="rows.length && !addableChannels.length" class="foot-note">
            该分类已配置成本规则的启用渠道均已加入列表。
          </view>
          <text v-if="plan.preferred && !rows.some(r => r.code === plan.preferred)" class="error-inline">
            首选渠道已不可用，请重新选择。
          </text>
        </view>
      </template>

      <!-- ================= 编辑页：分类 / 渠道 / 销售报价 ================= -->
      <template v-else>
        <view class="card editor-header">
          <view class="crumb-row">
            <view class="back-btn" @click="cancelEdit">← 返回列表</view>
            <view class="crumb">
              <text class="crumb-cat">{{ category.name }}</text>
              <text class="crumb-sep">/</text>
              <text class="crumb-target">{{ editing || '分类默认价' }}</text>
              <text v-if="editing && editing === plan.preferred" class="status-pill pill-gold">★ 首选</text>
              <text v-else-if="editing" class="status-pill pill-blue">备用</text>
            </view>
          </view>

          <view v-if="source && editing && editing !== plan.preferred" class="inherit-bar">
            <view class="inherit-left">
              <switch :checked="inherit" color="#2563eb" @change="inherit = $event.detail.value" />
              <text class="inherit-title">继承 {{ plan.preferred || '分类默认' }} 报价</text>
            </view>
            <text class="inherit-desc">
              {{ inherit ? '当前跟随首选报价变动，保存时将移除独立配置' : '已切换为独立配置，修改仅对当前渠道生效' }}
            </text>
          </view>
        </view>

        <view v-if="inherit" class="card empty-card">
          已启用继承模式，将自动沿用「{{ plan.preferred || '分类默认' }}」的运输费、派送费、附加费及对客提示。
          如需为「{{ editing }}」单独定价，请关闭上方继承开关。
        </view>

        <template v-else>
          <!-- 卡片 1：基础运费与默认派送 -->
          <view class="card">
            <view class="card-head">
              <view class="card-head-left">
                <text class="step-num">1</text>
                <text class="card-title">基础运费与默认派送</text>
              </view>
              <text class="card-sub">按整票重量/箱数选档，含上限，不分段累加</text>
            </view>

            <view class="two-col">
              <view class="sub-box">
                <Tiers
                  title="中港运输费"
                  subtitle="按实重计费"
                  :tiers="draft.transport"
                  start-label="起始重量"
                  end-label="截止重量"
                  price-label="单价"
                  unit="kg"
                  price-unit="元/kg"
                />
                <view class="min-fee-row">
                  <text class="min-fee-label">最低运输费</text>
                  <view class="compact-input">
                    <input v-model="draft.min_transport_fee" type="digit" class="c-input" />
                    <text class="c-unit">元/票</text>
                  </view>
                  <text class="min-fee-hint">填 0 表示不设最低收费</text>
                </view>
              </view>

              <view class="sub-box">
                <Tiers
                  title="香港派送费（默认）"
                  subtitle="未命中特殊区域时生效"
                  :tiers="draft.delivery"
                  start-label="起始箱数"
                  end-label="截止箱数"
                  price-label="派送费"
                  unit="箱"
                  price-unit="元/票"
                />
              </view>
            </view>
          </view>

          <!-- 卡片 2：特殊区域派送规则 -->
          <view class="card">
            <view class="card-head">
              <view class="card-head-left">
                <text class="step-num">2</text>
                <text class="card-title">特殊区域派送规则</text>
                <text class="count-badge">{{ draft.regional.length }} 条</text>
              </view>
              <view class="card-head-right">
                <text class="card-sub">按顺序匹配，命中即替换默认派送费</text>
                <button size="mini" class="btn-outline" @click="addRegional">＋ 添加区域规则</button>
              </view>
            </view>

            <view v-if="!draft.regional.length" class="empty-box">
              暂未配置特殊区域派送规则，所有区域将使用上方默认派送费。
            </view>

            <view v-for="(rule, i) in draft.regional" :key="'reg-' + i" class="reg-item">
              <view class="reg-head">
                <view class="reg-info">
                  <text class="reg-idx">#{{ i + 1 }}</text>
                  <text class="reg-regions">{{ formatRegions(rule.regions) }}</text>
                  <text class="reg-summary">{{ formatTiersSummary(rule.delivery) }}</text>
                </view>
                <view class="reg-ops">
                  <button v-if="i" size="mini" class="btn-ghost" @click="moveRegional(i, i - 1)">上移</button>
                  <button size="mini" class="btn-ghost" @click="toggleRegExpand(i)">
                    {{ expandedRegs.has(i) ? '收起' : '编辑' }}
                  </button>
                  <text class="text-danger" @click="removeRegional(i)">删除</text>
                </view>
              </view>

              <view v-if="expandedRegs.has(i)" class="reg-body">
                <view class="reg-section">
                  <text class="reg-label">适用区域（行政区 / 子地区 / 自定义区域）</text>
                  <RegionSelector v-model="rule.regions" :region-type="rule.regions[0]?.type || 'district'" />
                </view>
                <view class="reg-section">
                  <Tiers
                    title="该区域派送阶梯"
                    :tiers="rule.delivery"
                    start-label="起始箱数"
                    end-label="截止箱数"
                    price-label="派送费"
                    unit="箱"
                    price-unit="元/票"
                  />
                </view>
              </view>
            </view>
          </view>

          <!-- 卡片 3：附加费 -->
          <view class="card">
            <view class="card-head">
              <view class="card-head-left">
                <text class="step-num">3</text>
                <text class="card-title">附加费</text>
                <text class="count-badge">{{ draft.surcharges.length }} 项</text>
              </view>
              <view class="card-head-right">
                <text class="card-sub">复用渠道附加费能力，金额独立维护</text>
                <button size="mini" class="btn-outline" @click="openSurchargeEditor">配置附加费</button>
              </view>
            </view>

            <view class="surcharge-wrap">
              <SurchargeSummary :rules="{ surcharges: draft.surcharges }" :nameMaps="nameMaps" :limit="10" />
            </view>
          </view>

          <!-- 卡片 4：对客提示说明 -->
          <view class="card">
            <view class="card-head">
              <view class="card-head-left">
                <text class="step-num">4</text>
                <text class="card-title">对客提示说明</text>
              </view>
              <view class="switch-inline">
                <switch :checked="draft.show_notice" color="#2563eb" @change="draft.show_notice = $event.detail.value" />
                <text class="switch-text">{{ draft.show_notice ? '展示报价提示' : '隐藏报价提示' }}</text>
              </view>
            </view>

            <text class="card-sub">加急费和停车费仅做文字提示，不参与自动计价。请勿填写仓库地址或内部信息。</text>
            <textarea
              v-if="draft.show_notice"
              v-model="draft.notice"
              maxlength="300"
              class="notice-area"
              placeholder="例如：次日达为基础报价，当日达加急另加200元。如产生停车费，按实际费用收取。"
            />
            <view v-else class="empty-box">当前已隐藏对客提示，报价结果将不附带此说明。</view>
          </view>
        </template>
      </template>
    </view>

    <!-- 底部悬浮保存栏 -->
    <view v-if="book && (plan || error)" class="sticky-bar">
      <view class="sticky-inner">
        <text v-if="error" class="error-bar">{{ error }}</text>
        <text v-else class="save-tip">
          {{ draft ? `正在编辑：${category.name} / ${editing || '分类默认价'}` : `当前分类：${category.name}` }}
        </text>
        <view class="sticky-actions">
          <button v-if="draft" size="mini" class="btn-cancel" :disabled="saving" @click="cancelEdit">取消</button>
          <button v-if="plan" type="primary" size="mini" class="btn-save" :loading="saving" :disabled="saving" @click="save">
            保存报价
          </button>
        </view>
      </view>
    </view>

    <SurchargeEditor ref="surchargeRef" :persist="false" @saved="onSurchargeSaved" />
  </view>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { request } from '@/common/utils/request'
import { onShow } from '@dcloudio/uni-app'
import RegionSelector from '@/components/RegionSelector.vue'
import SurchargeEditor from '@/components/SurchargeEditor.vue'
import SurchargeSummary from '@/components/SurchargeSummary.vue'
import Tiers from './Tiers.vue'

const url = '/cal_price/sales_plans/'
const clone = value => JSON.parse(JSON.stringify(value))
const book = ref(null)
const categories = ref([])
const channels = ref([])
const codes = ref([])
const index = ref(0)
const revision = ref(0)
const saving = ref(false)
const error = ref('')
const draft = ref(null)
const editing = ref('')
const inherit = ref(false)
const plan = ref(null)
const surchargeRef = ref(null)
const expandedRegs = ref(new Set())
const nameMaps = reactive({ areaCatsById: {}, distsById: {}, subsById: {} })

const category = computed(() => categories.value[index.value])
const channelMap = computed(() => Object.fromEntries(channels.value.map(c => [c.code, c])))
const rows = computed(() => {
  if (!plan.value) return []
  return (plan.value.channels || []).map(code => channelMap.value[code] || { code, name: code, has_address: false, disabled: false })
})
const addableChannels = computed(() => {
  const existing = new Set(plan.value?.channels || [])
  return channels.value
    .filter(c => codes.value.includes(c.code) && !c.disabled && !existing.has(c.code))
    .map(c => ({ code: c.code, label: c.name && c.name !== c.code ? `${c.code}（${c.name}）` : c.code }))
})
const source = computed(() => book.value?.plans.find(p => p.categories.includes(category.value.id) && p.enabled)
  || book.value?.plans.find(p => p.categories.includes(category.value.id)))
const dirty = () => JSON.stringify(plan.value) !== JSON.stringify(source.value || null)

let returning = false
function openChannels(code) {
  returning = true
  uni.navigateTo({ url: '/pages/admin/channel/index?keyword=' + encodeURIComponent(code) })
}

onShow(async () => {
  if (!returning) return
  returning = false
  try {
    const result = await request({ url })
    if (result.channels) channels.value = result.channels
    if (result.revision !== revision.value) error.value = '报价配置已更新，请刷新页面'
  } catch {
    error.value = '未能刷新渠道信息'
  }
})

async function preloadNameMaps() {
  try {
    const [areas, dists] = await Promise.all([
      request({ url: '/cal_price/area_categories/', method: 'GET' }),
      request({ url: '/cal_price/districts/', method: 'GET' })
    ])
    ;(areas || []).forEach(c => { nameMaps.areaCatsById[c.id] = c.name })
    ;(dists || []).forEach(d => {
      nameMaps.distsById[d.id] = d.name_cn
      ;(d.subs || []).forEach(s => { nameMaps.subsById[s.id] = `${d.name_cn}·${s.name_cn}` })
    })
  } catch { /* ignore */ }
}

function formatRegions(regions) {
  if (!regions?.length) return '未选择区域'
  const names = regions.map(r => {
    if (r.type === 'district') return nameMaps.distsById[r.id] || `区#${r.id}`
    if (r.type === 'sub_district') return nameMaps.subsById[r.id] || `子区#${r.id}`
    return nameMaps.areaCatsById[r.id] || `自定义区#${r.id}`
  })
  return names.join('、')
}

function formatTiersSummary(tiers) {
  if (!tiers?.length) return ''
  return tiers.map((t, idx) => {
    const start = idx === 0 ? 1 : (Number(tiers[idx - 1]?.upto || 0) + 1)
    const range = t.upto ? `${start}-${t.upto}箱` : `${start}箱+`
    return `${range} ¥${t.price ?? '—'}`
  }).join(' / ')
}

function toggleRegExpand(i) {
  const next = new Set(expandedRegs.value)
  if (next.has(i)) next.delete(i)
  else next.add(i)
  expandedRegs.value = next
}

function moveRegional(from, to) {
  const list = draft.value.regional
  const [moved] = list.splice(from, 1)
  list.splice(to, 0, moved)
  const next = new Set()
  expandedRegs.value.forEach(idx => {
    if (idx === from) next.add(to)
    else if (idx === to) next.add(from)
    else next.add(idx)
  })
  expandedRegs.value = next
}

function removeRegional(i) {
  draft.value.regional.splice(i, 1)
  const next = new Set()
  expandedRegs.value.forEach(idx => {
    if (idx < i) next.add(idx)
    else if (idx > i) next.add(idx - 1)
  })
  expandedRegs.value = next
}

async function load() {
  preloadNameMaps()
  try {
    const result = await request({ url })
    if (!result.book || !result.categories.length) throw Error(result.detail || '暂无可用分类')
    categories.value = result.categories
    channels.value = result.channels
    revision.value = result.revision
    book.value = result.book
    const first = result.book.plans.find(p => p.enabled) || result.book.plans[0]
    await selectCategory(Math.max(0, categories.value.findIndex(c => first?.categories.includes(c.id))), true)
  } catch (err) {
    error.value = err.message || '读取失败，请刷新重试'
  }
}
load()

async function selectCategory(pos, initial = false) {
  if (saving.value) return
  if (!initial && dirty() && !(await uni.showModal({ title: '放弃当前分类未保存的修改？' })).confirm) return
  index.value = pos
  plan.value = clone(source.value || null)
  codes.value = []
  error.value = ''
  const id = category.value.id
  try {
    const result = await request({ url: url + 'channels/' + id })
    if (!result.codes) throw Error()
    if (id === category.value.id) codes.value = result.codes
  } catch {
    if (id === category.value.id) error.value = '渠道读取失败，请重新选择分类'
  }
}

function createPlan() {
  plan.value = {
    name: category.value.name, categories: [category.value.id], enabled: false,
    min_profit: 30, channels: [], preferred: '', paused: [], overrides: {},
    transport: [{ upto: null, price: '' }], delivery: [{ upto: null, price: 0 }], min_transport_fee: 30,
    regional: [], surcharges: [], show_notice: true,
    notice: '次日达为基础报价，当日达加急另加200元。如产生停车费，按实际费用收取。'
  }
}

function active(code) {
  return !plan.value.paused.includes(code)
}

function rates(code) {
  const p = plan.value
  const from = (code && (p.overrides[code] || p.overrides[p.preferred])) || p
  const { transport, delivery, min_transport_fee, regional, surcharges, show_notice = true, notice } = from
  return clone({ transport, delivery, min_transport_fee, regional, surcharges, show_notice, notice })
}

function setPreferred(code) {
  const p = plan.value
  if (code && p.preferred && !p.overrides[code]) p.overrides[code] = rates(code)
  p.preferred = code
}

function addChannel(pickIdx) {
  const item = addableChannels.value[pickIdx]
  if (!item) return
  plan.value.channels.push(item.code)
  plan.value.paused = plan.value.paused.filter(c => c !== item.code)
}

function removeChannel(code) {
  const p = plan.value
  p.channels = p.channels.filter(c => c !== code)
  p.paused = p.paused.filter(c => c !== code)
  delete p.overrides[code]
}

function toggle(code) {
  const p = plan.value
  if (active(code)) {
    if (p.preferred === code) setPreferred('')
    p.paused.push(code)
  } else {
    p.paused = p.paused.filter(c => c !== code)
  }
}

function edit(code) {
  editing.value = code
  inherit.value = !!source.value && !!code && code !== plan.value.preferred && !plan.value.overrides[code]
  draft.value = rates(code)
  expandedRegs.value = new Set()
  error.value = ''
  uni.pageScrollTo({ scrollTop: 0, duration: 0 })
}

function cancelEdit() {
  draft.value = null
  error.value = ''
}

function addRegional() {
  draft.value.regional.push({ regions: [], delivery: clone(draft.value.delivery) })
  const next = new Set(expandedRegs.value)
  next.add(draft.value.regional.length - 1)
  expandedRegs.value = next
}

function openSurchargeEditor() {
  surchargeRef.value?.open(null, { surcharges: draft.value.surcharges || [] })
}

function onSurchargeSaved(payload) {
  if (draft.value && payload?.surcharges) {
    draft.value.surcharges = payload.surcharges
  }
}

async function save() {
  if (saving.value) return
  const item = clone(plan.value)
  if (!source.value && !draft.value && !item.transport?.[0]?.price) {
    error.value = '请先编辑分类默认价或渠道报价'
    return
  }
  if (draft.value) {
    if (!source.value && editing.value && !item.preferred && active(editing.value)) item.preferred = editing.value
    if (!source.value || !editing.value) Object.assign(item, clone(draft.value))
    if (editing.value && inherit.value) delete item.overrides[editing.value]
    else if (editing.value) item.overrides[editing.value] = clone(draft.value)
  }
  const payload = clone(book.value)
  const pos = book.value.plans.indexOf(source.value)
  if (pos < 0) payload.plans.push(item)
  else payload.plans[pos] = item
  saving.value = true
  error.value = ''
  try {
    const result = await request({ url: url + revision.value, method: 'PUT', data: payload })
    if (!result.revision) {
      const issue = result.detail?.[0]
      error.value = Array.isArray(result.detail)
        ? (issue.msg.startsWith('Value error, ') ? issue.msg.slice(13) : '请检查阶梯、区域及金额，金额最多两位小数')
        : result.detail || '保存失败'
      return
    }
    revision.value = result.revision
    book.value = payload
    plan.value = clone(item)
    draft.value = null
    uni.pageScrollTo({ scrollTop: 0, duration: 0 })
    uni.showToast({ title: '报价已保存' })
  } catch {
    error.value = '保存失败，请核对网络并刷新'
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.page {
  min-height: 100vh;
  background: #f4f6f9;
  padding-bottom: 84px;
  font-size: 14px;
  color: #334155;
  line-height: 1.5;
}
.container {
  max-width: 1040px;
  margin: 0 auto;
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.card {
  background: #ffffff;
  border: 1px solid #e5e9f0;
  border-radius: 12px;
  padding: 18px 20px;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.empty-card {
  text-align: center;
  color: #64748b;
  padding: 36px 20px;
}

/* 顶部筛选与总控 */
.top-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 20px 28px;
}
.field {
  display: flex;
  align-items: center;
  gap: 10px;
}
.field-label {
  font-size: 13px;
  font-weight: 600;
  color: #475569;
  white-space: nowrap;
}
.picker-box {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-width: 180px;
  height: 36px;
  padding: 0 12px;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  background: #f8fafc;
  color: #0f172a;
  font-weight: 600;
}
.picker-arrow {
  color: #64748b;
  font-size: 12px;
}
.switch-inline {
  display: flex;
  align-items: center;
  gap: 8px;
}
.switch-text {
  font-size: 13px;
  color: #334155;
}
.compact-input {
  display: flex;
  align-items: center;
  width: 124px;
  height: 34px;
  padding: 0 10px;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  background: #ffffff;
  box-sizing: border-box;
}
.compact-input:focus-within {
  border-color: #2563eb;
  box-shadow: 0 0 0 2px rgba(37, 99, 235, 0.12);
}
.c-input {
  flex: 1;
  min-width: 0;
  height: 32px;
  font-size: 14px;
  font-weight: 600;
  color: #0f172a;
}
.c-unit {
  font-size: 12px;
  color: #64748b;
  margin-left: 4px;
  flex-shrink: 0;
}
.info-banner {
  padding: 10px 14px;
  border-radius: 8px;
  background: #f0f6ff;
  border: 1px solid #dbeafe;
  color: #1e40af;
  font-size: 12.5px;
  line-height: 1.6;
}
.info-banner.muted {
  background: #f8fafc;
  border-color: #e2e8f0;
  color: #64748b;
}

/* 卡片头部 */
.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
}
.card-head-left, .card-head-right {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.step-num {
  width: 22px;
  height: 22px;
  border-radius: 999px;
  background: #eff6ff;
  color: #2563eb;
  font-size: 12px;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.card-title {
  font-size: 16px;
  font-weight: 700;
  color: #0f172a;
}
.card-sub {
  font-size: 12.5px;
  color: #64748b;
}
.count-badge {
  padding: 2px 8px;
  border-radius: 999px;
  background: #f1f5f9;
  color: #475569;
  font-size: 12px;
}
.pref-hint {
  font-size: 12.5px;
  color: #b45309;
  font-weight: 500;
}

/* 渠道表格 */
.table {
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  overflow: hidden;
}
.table-tr {
  display: grid;
  grid-template-columns: 1.5fr 0.8fr 0.9fr 2fr;
  align-items: center;
  gap: 12px;
  padding: 12px 14px;
  border-top: 1px solid #f1f5f9;
  background: #ffffff;
}
.table-th {
  border-top: none;
  background: #f8fafc;
  font-size: 12px;
  font-weight: 600;
  color: #64748b;
  padding: 9px 14px;
}
.th-right {
  text-align: right;
}
.row-paused {
  background: #fafbfc;
  opacity: 0.78;
}
.ch-cell {
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.ch-main {
  display: flex;
  align-items: baseline;
  gap: 6px;
}
.ch-code {
  font-size: 15px;
  font-weight: 700;
  color: #0f172a;
}
.ch-name {
  font-size: 12.5px;
  color: #64748b;
}
.addr-link {
  font-size: 12px;
  cursor: pointer;
}
.addr-ok { color: #059669; }
.addr-warn { color: #d97706; }

/* 状态与规则胶囊 */
.status-pill {
  display: inline-block;
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
}
.pill-green { background: #ecfdf5; color: #059669; }
.pill-gold { background: #fef3c7; color: #b45309; }
.pill-blue { background: #eff6ff; color: #2563eb; }
.pill-gray { background: #f1f5f9; color: #64748b; }

.rule-tag {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 6px;
  font-size: 12px;
}
.tag-custom { background: #f3e8ff; color: #7e22ce; }
.tag-inherit { background: #f0f9ff; color: #0369a1; }
.tag-default { background: #f1f5f9; color: #475569; }
.rule-muted { color: #94a3b8; }

.row-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
}
.foot-note {
  font-size: 12px;
  color: #94a3b8;
}

/* 编辑页头部 */
.editor-header {
  gap: 12px;
}
.crumb-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
}
.back-btn {
  padding: 5px 12px;
  border-radius: 8px;
  background: #f1f5f9;
  color: #334155;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
}
.back-btn:hover {
  background: #e2e8f0;
}
.crumb {
  display: flex;
  align-items: center;
  gap: 8px;
}
.crumb-cat {
  font-size: 15px;
  color: #64748b;
}
.crumb-sep {
  color: #cbd5e1;
}
.crumb-target {
  font-size: 17px;
  font-weight: 700;
  color: #0f172a;
}
.inherit-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  padding: 10px 14px;
  border-radius: 8px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
}
.inherit-left {
  display: flex;
  align-items: center;
  gap: 8px;
}
.inherit-title {
  font-weight: 600;
  color: #1e293b;
}
.inherit-desc {
  font-size: 12.5px;
  color: #64748b;
}

/* 基础运费双栏 */
.two-col {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(360px, 100%), 1fr));
  gap: 16px;
}
.sub-box {
  padding: 14px;
  border-radius: 10px;
  background: #fafbfd;
  border: 1px solid #e8eef5;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.min-fee-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  padding-top: 8px;
  border-top: 1px dashed #e2e8f0;
}
.min-fee-label {
  font-size: 13px;
  font-weight: 600;
  color: #334155;
}
.min-fee-hint {
  font-size: 12px;
  color: #94a3b8;
}

/* 特殊区域规则折叠卡 */
.empty-box {
  padding: 20px 16px;
  text-align: center;
  font-size: 13px;
  color: #94a3b8;
  border: 1px dashed #cbd5e1;
  border-radius: 8px;
  background: #fafbfd;
}
.reg-item {
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  overflow: hidden;
  background: #ffffff;
}
.reg-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  padding: 11px 14px;
  background: #f8fafc;
}
.reg-info {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.reg-idx {
  font-size: 12px;
  font-weight: 700;
  color: #2563eb;
  background: #eff6ff;
  padding: 1px 7px;
  border-radius: 6px;
}
.reg-regions {
  font-weight: 600;
  color: #0f172a;
}
.reg-summary {
  font-size: 12.5px;
  color: #64748b;
}
.reg-ops {
  display: flex;
  align-items: center;
  gap: 8px;
}
.reg-body {
  padding: 14px;
  border-top: 1px solid #e2e8f0;
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.reg-section {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.reg-label {
  font-size: 13px;
  font-weight: 600;
  color: #334155;
}

/* 附加费与提示 */
.surcharge-wrap {
  padding: 12px 14px;
  border-radius: 8px;
  background: #fafbfd;
  border: 1px solid #e8eef5;
}
.notice-area {
  width: 100%;
  box-sizing: border-box;
  height: 92px;
  padding: 10px 12px;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  background: #ffffff;
  color: #0f172a;
  font-size: 13.5px;
  line-height: 1.6;
}

/* 按钮体系 */
button[size=mini] {
  margin: 0;
  line-height: 28px;
  height: 30px;
  padding: 0 12px;
  border-radius: 7px;
  font-size: 12.5px;
}
.btn-outline {
  color: #2563eb;
  background: #eff6ff;
  border: 1px solid #bfdbfe;
}
.btn-ghost {
  color: #475569;
  background: #ffffff;
  border: 1px solid #cbd5e1;
}
.btn-primary {
  background: #2563eb;
  color: #ffffff;
}
.text-danger {
  font-size: 12.5px;
  color: #94a3b8;
  cursor: pointer;
  padding: 4px 6px;
}
.text-danger:hover {
  color: #dc2626;
}

/* 底部悬浮保存栏 */
.sticky-bar {
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(255, 255, 255, 0.96);
  backdrop-filter: blur(6px);
  border-top: 1px solid #e2e8f0;
  box-shadow: 0 -4px 16px rgba(15, 23, 42, 0.06);
  z-index: 20;
}
.sticky-inner {
  max-width: 1040px;
  margin: 0 auto;
  padding: 12px 16px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.save-tip {
  font-size: 13px;
  color: #64748b;
}
.error-bar, .error-inline {
  font-size: 13px;
  color: #dc2626;
  font-weight: 500;
}
.sticky-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}
.btn-cancel {
  height: 36px !important;
  line-height: 34px !important;
  padding: 0 18px !important;
  color: #475569;
  background: #ffffff;
  border: 1px solid #cbd5e1;
}
.btn-save {
  height: 36px !important;
  line-height: 36px !important;
  padding: 0 22px !important;
  background: #2563eb !important;
  color: #ffffff !important;
  font-weight: 600;
}

@media (max-width: 740px) {
  .container { padding: 10px; }
  .card { padding: 14px; }
  .table-th { display: none; }
  .table-tr { grid-template-columns: 1fr auto; }
  .row-actions { grid-column: 1 / -1; justify-content: flex-start; }
  .save-tip { display: none; }
}
</style>
