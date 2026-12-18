<template>
  <view class="tiers-box">
    <view class="tiers-head">
      <text class="tiers-title">{{ title }}</text>
      <text v-if="subtitle" class="tiers-sub">{{ subtitle }}</text>
    </view>

    <view class="tiers-table">
      <view class="tiers-tr tiers-th">
        <text class="col-range">{{ startLabel }}</text>
        <text class="col-upto">{{ endLabel }}</text>
        <text class="col-price">{{ priceLabel }}</text>
        <text class="col-op"></text>
      </view>

      <view v-for="(tier, i) in tiers" :key="i" class="tiers-tr">
        <view class="col-range">
          <text class="range-text">{{ startText(i) }}</text>
        </view>
        <view class="col-upto">
          <view v-if="i < tiers.length - 1" class="input-unit">
            <input v-model="tier.upto" type="number" placeholder="上限" class="num-input" />
            <text v-if="unit" class="unit">{{ unit }}</text>
          </view>
          <text v-else class="unlimited-tag">不限</text>
        </view>
        <view class="col-price">
          <view class="input-unit">
            <input v-model="tier.price" type="digit" placeholder="金额" class="num-input" />
            <text v-if="priceUnit" class="unit">{{ priceUnit }}</text>
          </view>
        </view>
        <view class="col-op">
          <text v-if="i < tiers.length - 1" class="del-btn" @click="tiers.splice(i, 1)">删除</text>
        </view>
      </view>
    </view>

    <view class="add-tier-btn" @click="tiers.splice(-1, 0, { upto: '', price: '' })">
      ＋ 添加阶梯
    </view>
  </view>
</template>

<script setup>
const props = defineProps({
  title: String,
  subtitle: String,
  tiers: Array,
  startLabel: { type: String, default: '起始' },
  endLabel: { type: String, default: '截止（含）' },
  priceLabel: { type: String, default: '单价' },
  unit: { type: String, default: '' },
  priceUnit: { type: String, default: '' }
})

function startText(i) {
  if (i === 0) return props.unit === '箱' ? '1' : '0 起'
  const prev = props.tiers[i - 1]?.upto
  if (prev === '' || prev === null || prev === undefined) return '上一档起'
  return props.unit === '箱' ? String(Number(prev) + 1) : `> ${prev}`
}
</script>

<style scoped>
.tiers-box {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.tiers-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}
.tiers-title {
  font-size: 15px;
  font-weight: 600;
  color: #1e293b;
}
.tiers-sub {
  font-size: 12px;
  color: #64748b;
}
.tiers-table {
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  overflow: hidden;
  background: #ffffff;
}
.tiers-tr {
  display: grid;
  grid-template-columns: 76px 1fr 1fr 44px;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  border-top: 1px solid #f1f5f9;
}
.tiers-th {
  border-top: none;
  background: #f8fafc;
  font-size: 12px;
  font-weight: 600;
  color: #64748b;
  padding: 7px 10px;
}
.range-text {
  font-size: 13px;
  color: #475569;
  font-variant-numeric: tabular-nums;
}
.input-unit {
  display: flex;
  align-items: center;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  background: #ffffff;
  padding: 0 8px;
  height: 34px;
  box-sizing: border-box;
}
.input-unit:focus-within {
  border-color: #2563eb;
  box-shadow: 0 0 0 2px rgba(37, 99, 235, 0.12);
}
.num-input {
  flex: 1;
  min-width: 0;
  height: 32px;
  font-size: 13px;
  color: #0f172a;
  background: transparent;
  border: none;
}
.unit {
  font-size: 12px;
  color: #94a3b8;
  margin-left: 4px;
  flex-shrink: 0;
}
.unlimited-tag {
  display: inline-block;
  padding: 4px 10px;
  font-size: 12px;
  color: #475569;
  background: #f1f5f9;
  border-radius: 999px;
}
.col-op {
  text-align: right;
}
.del-btn {
  font-size: 12px;
  color: #94a3b8;
  cursor: pointer;
  padding: 4px;
}
.del-btn:hover {
  color: #dc2626;
}
.add-tier-btn {
  text-align: center;
  padding: 7px 12px;
  font-size: 13px;
  color: #2563eb;
  background: #f8fafc;
  border: 1px dashed #93c5fd;
  border-radius: 8px;
  cursor: pointer;
}
.add-tier-btn:hover {
  background: #eff6ff;
}
</style>
