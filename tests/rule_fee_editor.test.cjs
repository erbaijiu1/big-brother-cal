const {test} = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const vm = require('node:vm')
const path = require('node:path')

function editor() {
  const source = fs.readFileSync(path.join(__dirname, '../uniapp-cal-price/src/components/RuleFeeEditor.vue'), 'utf8')
  const script = source.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*$/gm, '')
  const context = {
    reactive: value => value, ref: value => ({value}),
    computed: getter => ({get value() {return getter()}}),
    defineProps: () => ({modelValue: [], dense: true}), defineEmits: () => () => {},
    watch: (getter, callback) => callback(getter()), defineExpose: () => {},
    uni: {showToast() {}},
  }
  vm.runInNewContext(script + '\nglobalThis.editor = {ingest, save, state}', context)
  context.editor.ingest([{range:'0-40', prize_type:'KG', unit_price:6, base_fees:30,
    deduction_value:1, max_fee:155, round_weight_up:true}])
  return context.editor
}

test('cost cap is loaded and preserved when saving a rule', () => {
  const form = editor()
  assert.equal(form.state.KG.rows[0].max_fee, '155')
  const result = form.save(true)
  assert.equal(result.ok, true)
  assert.equal(result.data[0].max_fee, 155)
  assert.equal(result.data[0].round_weight_up, true)
})

test('clearing cost cap removes the limit', () => {
  const form = editor()
  form.state.KG.rows[0].max_fee = ''
  const result = form.save(true)
  assert.equal(result.ok, true)
  assert.equal(Object.hasOwn(result.data[0], 'max_fee'), false)
})

test('negative caps and flat price combined with cap are rejected', () => {
  const form = editor()
  form.state.KG.rows[0].max_fee = '-1'
  assert.equal(form.save(true).ok, false)
  form.state.KG.rows[0].max_fee = '155'
  form.state.KG.rows[0]._prize = '100'
  assert.equal(form.save(true).ok, false)
})

test('cost floor is preserved on edit and can be cleared', () => {
  const form = editor()
  form.ingest([{range:'0-99999999',prize_type:'KG',unit_price:0.5,min_fee:80}])
  assert.equal(form.state.KG.rows[0].min_fee,'80')
  assert.equal(form.save(true).data[0].min_fee,80)
  form.state.KG.rows[0].min_fee=''
  assert.equal(Object.hasOwn(form.save(true).data[0],'min_fee'),false)
})

test('invalid floors and floor exceeding cap are rejected', () => {
  const form=editor()
  form.state.KG.rows[0].min_fee='-1'
  assert.equal(form.save(true).ok,false)
  form.state.KG.rows[0].min_fee='156'
  assert.equal(form.save(true).ok,false)
})
