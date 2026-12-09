<template>
  <view class="rule-viewer">
    <view class="viewer-table-head">
      <text class="col-unit">计价方式</text>
      <!-- <text class="col-type">计价方式</text> -->
      <text class="col-range">区间范围</text>
      <text class="col-desc">价格说明</text>
    </view>

    <!-- 通用规则 -->
    <view v-for="(rule, idx) in ruleArr" :key="'gen-'+idx" class="viewer-row">
      <text class="col-unit">{{ unitOf(rule) || '-' }}</text>
      <text class="col-range">{{ rangeText(rule) }}</text>
      <text class="col-desc">{{ priceDesc(rule) }}</text>
    </view>
    
    <!-- 特定区域规则 -->
    <template v-for="(rRule, rIdx) in regionRuleList" :key="'reg-'+rIdx">
      <view class="region-header">
        <text class="region-tag">{{ getRegionLabel(rRule) }}</text>
      </view>
      <view v-for="(rule, idx) in getFeeRules(rRule)" :key="'reg-'+rIdx+'-'+idx" class="viewer-row region-row">
        <text class="col-unit">{{ unitOf(rule) || '-' }}</text>
        <text class="col-range">{{ rangeText(rule) }}</text>
        <text class="col-desc">{{ priceDesc(rule) }}</text>
      </view>
    </template>
  </view>
</template>

<script setup>
import { computed } from 'vue'

const DEFAULT_MAX = 99999999

const props = defineProps({
  rules: { type: [Array, String], default: () => [] },
  regionRules: { type: [Array, String], default: () => [] },
  feeType: { type: String, default: '' } // unit_price_rules | delivery_fee_rules
})

/* ========= utils ========= */
const toArray = (val) => {
  if (Array.isArray(val)) return val
  if (typeof val === 'string') {
    try { const a = JSON.parse(val); return Array.isArray(a) ? a : [] } catch { return [] }
  }
  return []
}

// 提取特定区域规则中，符合当前费用类型的规则
const regionRuleList = computed(() => {
  const arr = toArray(props.regionRules)
  if (!props.feeType) return []
  // 过滤出含有对应费用规则的区域配置
  return arr.filter(r => {
    const rules = toArray(r[props.feeType])
    return rules.length > 0
  })
})

const getFeeRules = (rRule) => {
  return toArray(rRule[props.feeType])
}

const getRegionLabel = (rRule) => {
  const typeMap = { area_category: '自定义区域', district: '行政区', sub_district: '子区' }
  
  // New Structure Support
  if (rRule.region_conf && Array.isArray(rRule.region_conf)) {
    const parts = rRule.region_conf.map(c => {
      const name = typeMap[c.regionType] || '区域'
      const count = (c.regionIds || []).length
      return `[${name}: ${count}个]`
    })
    return parts.join(' ') || '未指定区域'
  }

  // Old Structure Fallback
  const typeName = typeMap[rRule.regionType] || '区域'
  const count = (rRule.regionIds || []).length
  return `[${typeName}: 由${count}个区域指定]`
}

const stripZeros = (v) => {
  if (v === '' || v === undefined || v === null) return ''
  const n = Number(v)
  if (!Number.isFinite(n)) return String(v ?? '')
  return String(n).replace(/\.0+$/,'').replace(/(\.\d*[1-9])0+$/,'$1')
}
const unitOf = (r) => {
  const raw = (r?.prize_type ?? r?.unit ?? r?.unit_type ?? r?.price_unit ?? r?.type ?? '') + ''
  const U = raw.toUpperCase()
  if (!U) return ''
  if (U.includes('CBM') || U.includes('M3')) return 'CBM'
  if (U.includes('KG')) return 'KG'
  if (U.includes('PCS') || U.includes('件')) return '件'
  return U   // 兜底展示原值（极少数自定义单位）
}
const rangeText = (r) => {
  if (r?.round_weight_up === true && unitOf(r) === 'KG') {
    const parts = Array.isArray(r.range) ? r.range : String(r.range).replace(/[\[\]\s]/g, '').replace(',', '-').split('-')
    const [low, high] = parts.map(Number)
    if (parts.length === 2 && Number.isFinite(low) && Number.isFinite(high)) {
      if (low === 0) return `${stripZeros(high)}KG以内`
      const start = Math.floor(low) + 1
      return high === DEFAULT_MAX ? `${start}KG及以上` : `${start}–${Math.floor(high)}KG`
    }
  }
  // 支持 [min,max] / "min-max" / "[min,max]"
  if (Array.isArray(r?.range)) {
    const [a, b] = r.range
    const right = Number(b) === DEFAULT_MAX ? '∞' : stripZeros(b)
    return `${stripZeros(a)}-${right}`
  }
  if (typeof r?.range === 'string') {
    const s = r.range.replace(/[\[\]\s]/g, '').replace(',', '-')
    const parts = s.split('-')
    if (parts.length === 2) {
      const a = stripZeros(parts[0])
      const rb = Number(parts[1])
      const b = (rb === DEFAULT_MAX) ? '∞' : stripZeros(parts[1])
      return `${a}-${b}`
    }
    return s || '-'
  }
  // 一口价通常无区间，显示 "-"
  return '-'
}
const priceDesc = (r) => {
  if (r?.max_fee !== undefined && r?.base_fees !== undefined) {
    return `首重 ${stripZeros(r.base_fees)} 元（含 ${stripZeros(r.deduction_value || 0)}KG），续重 ${stripZeros(r.unit_price)} 元/KG，最高 ${stripZeros(r.max_fee)} 元`
  }
  // 一口价
  if (r?.prize !== undefined && r?.prize !== null && r?.prize !== '') {
    return `一口价 ${stripZeros(r.prize)} 元`
  }
  // 单价 + 基础费 + 包多少 + 起订量
  const unit = unitOf(r) || ''
  const up = (r?.unit_price ?? r?.price)
  const segs = []
  if (up !== undefined && up !== null && String(up) !== '') {
    let priceText = `单价 ${stripZeros(up)} 元`
    if (unit) {
      const minimumUnit = r?.minimum_unit ?? 0  // 默认0(不限制)
      if (minimumUnit > 0) {  // 只有大于0时才显示具体数值
        priceText += `/${stripZeros(minimumUnit)}${unit}`
      } else {
        priceText += `/${unit}`
      }
    }
    segs.push(priceText)
  }
  if (r?.base_fees !== undefined && r?.base_fees !== '') {
    segs.push(`${stripZeros(r.base_fees)} 元`)
  }
  if (r?.deduction_value !== undefined && r?.deduction_value !== '') {
    segs.push(`含 ${stripZeros(r.deduction_value)}${unit}`)
  }
  if (r?.min_fee !== undefined && r?.min_fee !== '') {
    segs.push(`成本最低 ${stripZeros(r.min_fee)} 元`)
  }
  return segs.length ? segs.join('， ') : '-'
}

/* ========= data ========= */
const ruleArr = computed(() => toArray(props.rules))
</script>

<style scoped>
.viewer-table-head,
.viewer-row {
  display: flex;
  align-items: center;
  font-size: 26rpx;
  margin-bottom: 8rpx;
}

.viewer-table-head {
  font-weight: bold;
  background: #f6f8fa;
}

.viewer-table-head text,
.viewer-row text {
  padding: 0 6rpx;
}

.col-unit {  flex: 0 0 120rpx; }
.col-type {  flex: 0 0 120rpx; }
.col-range { flex: 1 1 250rpx; }
.col-desc  {
  flex: 3 3 800rpx;
  color: #34495e;
  word-break: break-all;
}

.region-header {
  padding: 8rpx 0;
  margin-top: 8rpx;
  border-top: 1px dashed #eee;
}
.region-tag {
  font-size: 24rpx;
  color: #e67e22;
  background: #fff5e6;
  padding: 4rpx 12rpx;
  border-radius: 8rpx;
}
.region-row text {
  color: #666;
}
</style>
