const {test}=require('node:test'), assert=require('node:assert/strict'),{readFileSync}=require('node:fs'),p=require('node:path');
const {calculate}=require('../assets/js/ch03-wheat-lab.js');
const round=v=>Number(v.toFixed(6));
const csv=readFileSync(p.join(__dirname,'../code/ch03_exercises/data/predictions.csv'),'utf8').trim().split(/\r?\n/).slice(1).map(r=>r.split(','));
test('三个模型×三种漂移的逐样品结果与 G03 CSV 一致',()=>{
  for(const [m,j] of [['pcr1',5],['pcr2',6],['pls1',7]]){
    for(const s of ['original','common','opposite']){
      const r=calculate(m,s), expected=csv.filter(v=>v[0]===s);
      assert.equal(expected.length,4);
      r.rows.forEach((row,i)=>assert.deepEqual([row.id,...[row.x1,row.x2,row.ref,row.pred].map(round)],[expected[i][1],...expected[i].slice(2,5).map(Number),Number(expected[i][j])]));
    }
  }
});
test('反向偏移：同 RMSEP 不同 Bias；T1 的 Q 下降，T² 不变',()=>{
 const a=calculate('pcr1','opposite'),b=calculate('pls1','opposite'),before=calculate('pls1','original');
 assert.deepEqual([a.rmsep,a.bias,b.rmsep,b.bias].map(round),[.5,0,.5,.5]);
 assert.deepEqual([before.t2,b.t2,before.q,b.q].map(round),[.1875,.1875,.0002,0]);
});
test('拒绝未知选择',()=>assert.throws(()=>calculate('pcr1','null'),RangeError));
