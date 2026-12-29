const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const read = name => readFileSync(path.join(__dirname, '..', name), 'utf8');
const chapter = read('docs/ch03.md');
const names = ['pcadiag', 'pls', 'batch', 'permutation', 'domain'].map(n => 'ch03-extra-' + n);

test('第三章六项活动各出现一次，数据先于组件加载，年度链接指向对应的 ch03 小节', () => {
  const page = read('index.html');
  const script = file => {
    const tag = 'src="assets/js/' + file + '.js"';
    assert.equal(page.split(tag).length, 2, tag);
    return page.indexOf(tag);
  };
  assert.ok(script('ch03-extra-data') < script('ch03-extra-labs'));
  assert.ok(script('ch03-wheat-lab') < page.indexOf('docsify.min.js'));
  // Docsify 会把以 # 开头的 Markdown 链接当作当前页锚点。
  for (const section of ['ppt', 'questions', 'references']) {
    const link = '](/resources/annual/2026-2027/' + section + '/README.md#ch03)';
    assert.equal(chapter.split(link).length, 2, section);
  }
  for (const name of [...names, 'ch03-wheat-decision']) {
    assert.equal(chapter.split('data-lab="' + name + '"').length, 2, name);
  }
  for (const file of ['ch03.svg','ch03-pca-wheat.svg','ch03-wheat-signed-error.svg']) {
    assert.ok(chapter.includes('assets/graphs/' + file));
    const svg = read('assets/graphs/' + file);
    assert.ok(svg.includes('<text') && !svg.includes('<image'));
  }
});

test('原站已设置 data-mounted 时仍能渲染五项实验，切换章节不会重复绑定', () => {
  const nodes = names.map(name => {
    const attrs = new Map([['data-lab',name], ['data-mounted','true']]);
    return {
      innerHTML: '', bindings: 0,
      getAttribute(key) { return attrs.get(key); },
      setAttribute(key,value) { attrs.set(key,value); },
      addEventListener() { this.bindings++; },
      querySelector() { return {innerHTML:'', textContent:'', value:''}; }
    };
  });
  const env = vm.createContext({
    document: {readyState:'loading',addEventListener(){},querySelectorAll(){ return nodes; }},
    window: {}
  });
  for (const name of ['ch03-extra-data','ch03-extra-labs']) {
    vm.runInContext(read('assets/js/' + name + '.js'), env);
  }
  const {mountAll} = env.window.IACCh03ExtraLabs;
  mountAll();
  for (const node of nodes) {
    assert.match(node.innerHTML, /class="g03x-lab"/);
    assert.ok(node.bindings > 0);
  }
  const counts = nodes.map(node => node.bindings);
  mountAll();
  assert.deepEqual(nodes.map(node => node.bindings),counts);
});
