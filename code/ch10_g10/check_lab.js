const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const path = require('node:path');
const root = path.resolve(__dirname, '../..');
const elements = new Map();
function element(id) {
  if (!elements.has(id)) elements.set(id, {
    value: id === 'sample' ? 'U01' : id === 'sigma' ? '15' : '',
    checked: true, classList: { toggle() {} },
    setAttribute() {}, addEventListener() {},
  });
  return elements.get(id);
}
const ctx = vm.createContext({ document: { getElementById: element }, setTimeout });
vm.runInContext(fs.readFileSync(path.join(root, 'assets/labs/g10/data.js'), 'utf8'), ctx);
vm.runInContext(fs.readFileSync(path.join(root, 'assets/labs/g10/lab.js'), 'utf8'), ctx);
const check = (expression, expected) => assert.equal(vm.runInContext(expression, ctx), expected);
check('rankCandidates(G10_DATA.U01, false, 15)[0].candidate', 'B');
check('rankCandidates(G10_DATA.U01, true, 15)[0].candidate', 'A');
check('describeDecision(G10_DATA.U01, rankCandidates(G10_DATA.U01,true,15),true)[0]', '优先验证候选 A');
check('describeDecision(G10_DATA.U01, rankCandidates(G10_DATA.U01,true,60),true)[0]', '拒判 · 证据不足或候选过近');
check('describeDecision(G10_DATA.U02, rankCandidates(G10_DATA.U02,true,15),true)[0]', '拒判 · 共洗脱风险');
check('describeDecision(G10_DATA.U03, rankCandidates(G10_DATA.U03,true,15),true)[0]', '拒判 · 证据不足或候选过近');
check('describeDecision({rs:1}, [{candidate:"A",score:.8},{candidate:"B",score:.75}],true)[0]', '优先验证候选 A');
for (const [rs, a, b] of [[.9999,.8,.75], [1.5,.7999,.7], [1.5,.85,.8001]]) {
  assert(vm.runInContext(`describeDecision({rs:${rs}}, [{candidate:"A",score:${a}},{candidate:"B",score:${b}}],true)[0]`, ctx).startsWith('拒判'));
}
const csv = fs.readFileSync(path.join(root, 'code/ch10_g10/results/ranking.csv'), 'utf8').replace(/^\uFEFF/,'').trim().split(/\r?\n/);
const headers = csv.shift().split(',');
for (const line of csv) {
  const row = Object.fromEntries(headers.map((h, i) => [h, line.split(',')[i]]));
  const jsRow = vm.runInContext(`rankCandidates(G10_DATA.${row.sample},true,15).find(r=>r.candidate===${JSON.stringify(row.candidate)})`, ctx);
  assert(Math.abs(jsRow.score - Number(row.score)) < 1e-12);
}
console.log('PASS: Python/JavaScript scores agree for all 9 sample-candidate pairs.');
console.log('PASS: U01 reversal and sigma sensitivity; U02/U03 refusal; equality and below-boundary behavior.');
