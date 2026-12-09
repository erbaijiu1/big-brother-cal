const {test} = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')

function setup(modelValue = '') {
  const props = {modelValue, options:[
    {value:'', label:'全部'}, {value:'普A', label:'普A - 港利发'},
    {value:'冻A', label:'冻A - 牛哥'}, {value:4, label:'常温食品'},
  ]}
  const events = []
  const context = {
    defineProps: () => props, defineEmits: () => (name, value) => events.push([name, value]),
    ref: value => ({value}), computed: getter => ({get value() {return getter()}}),
    nextTick: callback => callback(), onMounted() {}, onBeforeUnmount() {},
  }
  const source = fs.readFileSync(path.join(__dirname, '../uniapp-cal-price/src/components/SearchableFilter.vue'), 'utf8')
  const script = source.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*$/gm, '')
  vm.runInNewContext(script + '\nglobalThis.api={openPanel,onSearch,filtered,chooseActive,choose,move,opened,close}', context)
  return {api: context.api, events}
}

test('search matches code, Chinese name and fullwidth characters', () => {
  const {api} = setup()
  api.openPanel()
  for (const keyword of ['普a', '普Ａ', '港利发']) {
    api.onSearch({detail:{value:keyword}})
    assert.equal(api.filtered.value.length, 1)
    assert.equal(api.filtered.value[0].value, '普A')
  }
})

test('selecting a searched category preserves its numeric ID', () => {
  const {api, events} = setup()
  api.openPanel()
  api.onSearch({detail:{value:'食品'}})
  api.chooseActive()
  assert.deepEqual(events, [['update:modelValue', 4], ['change', 4]])
  assert.equal(api.opened.value, false)
})

test('no match and cancellation do not change the selected filter', () => {
  const {api, events} = setup('普A')
  api.openPanel()
  api.onSearch({detail:{value:'不存在'}})
  api.chooseActive()
  api.close(false)
  assert.equal(events.length, 0)
  api.openPanel()
  assert.equal(api.filtered.value.length, 4)
})
