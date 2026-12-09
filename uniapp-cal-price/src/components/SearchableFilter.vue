<template>
  <div ref="root" class="searchable-filter" :class="{ 'is-open': opened }">
    <div ref="trigger" class="filter-trigger" role="button" tabindex="0"
      :aria-label="label" aria-haspopup="listbox" :aria-expanded="opened" :aria-controls="id + '-list'"
      @click="toggle" @keydown.enter.prevent="toggle" @keydown.space.prevent="toggle"
      @keydown.down.prevent="openPanel">
      <span>{{ selectedLabel }}</span><span class="filter-arrow" aria-hidden="true">⌄</span>
    </div>
    <div v-if="opened" class="filter-panel" @keydown.esc.prevent.stop="close(true)" @keydown.tab="close(false)">
      <input class="filter-search" type="text" :focus="opened" :value="keyword"
        :placeholder="'搜索' + label" :aria-label="'搜索' + label"
        :aria-controls="id + '-list'" :aria-activedescendant="filtered.length ? id + '-option-' + activeIndex : undefined"
        @input="onSearch" @keydown.down.prevent="move(1)" @keydown.up.prevent="move(-1)"
        @keydown.enter.prevent="chooseActive" />
      <div :id="id + '-list'" ref="list" class="filter-options" role="listbox" :aria-label="label">
        <div v-for="(option, index) in filtered" :id="id + '-option-' + index" :key="option.value"
          class="filter-option" :class="{ selected: String(option.value) === String(modelValue), active: index === activeIndex }"
          role="option" :aria-selected="String(option.value) === String(modelValue)"
          @mouseenter="activeIndex = index" @click="choose(option)">{{ option.label }}</div>
        <div v-if="!filtered.length" class="filter-empty">没有匹配结果</div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, nextTick, onMounted, onBeforeUnmount } from 'vue'

const props = defineProps({
  id: { type: String, required: true },
  label: { type: String, required: true },
  modelValue: { type: [String, Number], default: '' },
  options: { type: Array, default: () => [] },
})
const emit = defineEmits(['update:modelValue', 'change'])
const root = ref(null)
const trigger = ref(null)
const list = ref(null)
const opened = ref(false)
const keyword = ref('')
const activeIndex = ref(0)
const normalize = value => String(value).normalize('NFKC').toLowerCase().replace(/\s+/g, '')
const filtered = computed(() => props.options.filter(option => normalize(option.label).includes(normalize(keyword.value))))
const selectedLabel = computed(() => props.options.find(option => String(option.value) === String(props.modelValue))?.label || '全部')

function openPanel() {
  keyword.value = ''
  activeIndex.value = 0
  opened.value = true
}
function toggle() { opened.value ? close(false) : openPanel() }
function close(restoreFocus) {
  opened.value = false
  if (restoreFocus) nextTick(() => trigger.value?.focus())
}
function onSearch(event) {
  keyword.value = event.detail?.value ?? event.target?.value ?? ''
  activeIndex.value = 0
  if (list.value) list.value.scrollTop = 0
}
function move(step) {
  if (!filtered.value.length) return
  activeIndex.value = (activeIndex.value + step + filtered.value.length) % filtered.value.length
  nextTick(() => list.value?.children[activeIndex.value]?.scrollIntoView({ block: 'nearest' }))
}
function choose(option) {
  if (!option) return
  close(true)
  if (String(option.value) === String(props.modelValue)) return
  emit('update:modelValue', option.value)
  emit('change', option.value)
}
function chooseActive() { choose(filtered.value[activeIndex.value]) }
function onOutside(event) {
  if (opened.value && root.value && !root.value.contains(event.target)) close(false)
}
onMounted(() => document.addEventListener('pointerdown', onOutside))
onBeforeUnmount(() => document.removeEventListener('pointerdown', onOutside))
</script>

<style scoped>
.searchable-filter { position: relative; width: 100%; font-size: 14px; color: #40534b; }
.searchable-filter.is-open { z-index: 100; }
.filter-trigger { min-height: 38px; padding: 8px 12px; box-sizing: border-box; border: 1px solid #d5deda; border-radius: 5px; background: #fff; display: flex; align-items: center; justify-content: space-between; gap: 12px; cursor: pointer; text-align: left; }
.filter-trigger:focus-visible, .is-open .filter-trigger { border-color: #16835f; outline: 2px solid #16835f22; }
.filter-trigger > span:first-child { min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.filter-arrow { color: #7d8a84; flex-shrink: 0; }
.filter-panel { position: absolute; top: calc(100% + 5px); left: 0; width: 100%; min-width: 200px; max-width: calc(100vw - 32px); box-sizing: border-box; padding: 8px; background: #fff; border: 1px solid #d5deda; border-radius: 6px; box-shadow: 0 8px 24px #183a301c; }
.filter-search { width: 100%; height: 36px; box-sizing: border-box; padding: 0 10px; background: #f6f8f7; border: 1px solid #dce4df; border-radius: 4px; font-size: 14px; text-align: left; }
.filter-options { max-height: 260px; overflow-y: auto; margin-top: 6px; }
.filter-option { padding: 9px 10px; line-height: 1.5; border-radius: 3px; text-align: left; cursor: pointer; overflow-wrap: anywhere; }
.filter-option.active { background: #eef5f1; }
.filter-option.selected { color: #087c4f; font-weight: 600; }
.filter-empty { padding: 18px 10px; color: #7d8a84; text-align: left; }
</style>
