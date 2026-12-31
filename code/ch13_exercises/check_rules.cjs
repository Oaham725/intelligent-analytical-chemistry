// Run with Node.js 22+ using only built-in modules. No experimental inputs.
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');
const html = readFileSync(process.argv[2] || join(__dirname, 'ir-raman.html'), 'utf8');
const choices = Object.fromEntries([...html.matchAll(/<select name="(\w+)">([\s\S]*?)<\/select>/g)]
  .map(([, key, options]) => [key, [...options.matchAll(/<option value="(\w+)"/g)].map(x => x[1])]));
function element() {
  return {
    children: [],
    addEventListener(type, fn) { this[type] = fn; },
    append(child) { this.children.push(child); },
    replaceChildren(...items) { this.children = items; }
  };
}
const form = element();
form.elements = Object.fromEntries(Object.entries(choices).map(([k, v]) => [k, {value: v[0]}]));
const output = element();
const buttons = [...html.matchAll(/<button [^>]*data-case="(\w+)"/g)]
  .map(([, key]) => Object.assign(element(), {dataset: {case: key}}));
const sandbox = {
  document: {
    querySelector: selector => ({'#scenario': form, '#recommendation': output})[selector],
    querySelectorAll: selector => selector === '[data-case]' ? buttons : [],
    createElement: element
  },
  FormData: function (f) { return Object.entries(f.elements).map(([k, el]) => [k, el.value]); }
};
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
vm.runInNewContext(script, sandbox, {timeout: 2000});
const route = () => output.children[0].textContent;
test('四个场景按钮及两次条件切换触发正确路径', () => {
  assert.deepEqual(buttons.map(b => b.dataset.case), ['paired', 'wrong', 'fallback', 'none']);
  const expected = [/数据级拼接/, /暂停样本级融合/, /红外单模态回退/, /暂缓判断/];
  buttons.forEach((b, i) => {
    b.click();
    assert.match(route(), expected[i]);
    for (const [k, v] of Object.entries(form.elements)) assert.ok(choices[k].includes(v.value));
    if (i === 0) {
      form.elements.size.value = 'small';
      form.change();
      assert.match(route(), /特征级/);
    } else if (i === 1) {
      form.elements.pair.value = 'yes';
      form.change();
      assert.match(route(), /跨批次/);
    }
  });
});
test('遍历全部选项组合，检查优先顺序、训练和部署提示', () => {
  const states = Object.entries(choices).reduce((rows, [key, values]) =>
    rows.flatMap(row => values.map(value => ({...row, [key]: value}))), [{}]);
  assert.equal(states.length, 512);
  const routes = new Set();
  for (const s of states) {
    for (const [k, value] of Object.entries(s)) form.elements[k].value = value;
    form.change();
    const notes = output.children[1].children.map(x => x.textContent).join('\n');
    const expected = s.mode === 'none' ? /暂缓判断/ :
      s.mode === 'ir' ? /红外单模态回退/ : s.mode === 'raman' ? /拉曼单模态回退/ :
      s.pair === 'no' ? /暂停样本级融合/ : s.batch === 'yes' ? /跨批次/ :
      s.noise === 'high' || s.size === 'small' ? /特征级/ : s.predict === 'yes' ? /决策融合/ : /数据级拼接/;
    assert.match(route(), expected);
    routes.add(route());
    if (s.mode === 'ir' || s.mode === 'raman') assert.match(notes, /质控.*适用域.*暂缓/);
    if (s.mode !== 'none' && s.noise === 'high') assert.match(notes, /质控未通过/);
    assert.equal(notes.includes('训练阶段'), s.train === 'yes');
    assert.equal(notes.includes('标记为估计'), s.predict === 'yes' || s.mode !== 'both');
    assert.equal(notes.includes('分层验证'),
      s.related === 'unknown' && (s.train === 'yes' || s.predict === 'yes' || s.mode !== 'both'));
  }
  assert.equal(routes.size, 8);
});

test('G05 反例：部署缺失不能跳过质控和小样本或高噪声下的基线比较', () => {
  // 固定配对与批次条件，单独切换部署缺失，检查必备步骤是否仍保留。
  const base = {mode:'both', pair:'yes', batch:'no', train:'no', related:'no'};
  for (const [size, noise] of [['small', 'high'], ['enough', 'high'], ['small', 'low']]) {
    const routes = [];
    for (const predict of ['yes', 'no']) {
      const state = {...base, size, noise, predict};
      for (const [key, value] of Object.entries(state)) form.elements[key].value = value;
      form.change();
      const notes = output.children[1].children.map(x => x.textContent);
      routes.push(route());
      assert.match(route(), /质控通过后.*单模态基线.*特征级/);
      assert.ok(notes.some(x => /同一留出集.*训练折/.test(x)));
      if (noise === 'high') assert.match(notes[0], /先检查.*质控未通过.*不可用/);
      assert.equal(notes.some(x => /真实缺失子群.*决策融合.*单模态回退.*已校准/.test(x)), predict === 'yes');
    }
    assert.equal(routes[0], routes[1]);
  }
});

test('质控失败后按剩余信号重新判断，不能继续组合两路输出', () => {
  buttons[0].click();
  form.elements.noise.value = 'high';
  form.elements.predict.value = 'yes';
  for (const [mode, expected] of [['ir', /红外单模态回退/], ['raman', /拉曼单模态回退/], ['none', /暂缓判断/]]) {
    form.elements.mode.value = mode;
    form.change();
    assert.match(route(), expected);
    assert.doesNotMatch(output.children[1].children.map(x => x.textContent).join(' '), /决策融合/);
  }
});
