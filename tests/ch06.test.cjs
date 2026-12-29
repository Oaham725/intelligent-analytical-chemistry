const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const read = name => fs.readFileSync(path.join(__dirname,'..',name),'utf8').replace(/^\uFEFF/,'');
const chapter = read('docs/ch06.md');
const results = 'resources/annual/2026-2027/results/ch06/';
const box = {window:{}};
vm.runInNewContext(read('assets/js/ch06-lab-data.js'),box);
const data = box.window.CH06_LAB_DATA;
function csv(file) {
  // 仅用于本章无带引号字段的数值汇总表。
  const [header,...rows]=read(results+file).trim().split(/\r?\n/);
  const keys=header.split(',');
  return rows.map(row=>{
    const values=row.split(',');
    assert.equal(values.length,keys.length);
    return Object.fromEntries(keys.map((k,i)=>[k,values[i]]));
  });
}
test('ch06: combined activities and ordered script loading',()=>{
  for (const [attr,n] of [['data-textbook-lab',7],['data-textbook-recall',34],['data-lab',8]]) {
    const ids=[...chapter.matchAll(new RegExp('<section [^>]*'+attr+'="([^"]+)"','g'))].map(m=>m[1]);
    assert.equal(ids.length,n);assert.equal(new Set(ids).size,n);
  }
  const index=read('index.html');
  let last=-1;
  for (const name of ['ch06-lab-data.js','ch06-section-labs.js','textbook-data.js','textbook-labs.js','katex@0.19.1/dist/katex.min.js','textbook-math.js','docsify@4/lib/docsify.min.js']) {
    assert.ok(index.indexOf(name)>last,name);last=index.indexOf(name);
  }
  assert.ok(index.includes('textbook-labs.css'));
});
test('ch06: free intercept fits and bit / count controls',()=>{
  const a=data.hammett;
  for(const [key,rho,b,R2] of [['sigma','2.564','0.180','0.887'],['sigma_minus','2.060','0.153','0.979']]){
    const x=a.map(v=>v[key]), y=a.map(v=>a[0].pKa-v.pKa);
    const sum=v=>v.reduce((s,w)=>s+w,0),avg=v=>sum(v)/v.length;
    const slope=sum(x.map((v,i)=>(v-avg(x))*(y[i]-avg(y))))/sum(x.map(v=>(v-avg(x))**2));
    const intercept=avg(y)-slope*avg(x);
    const r=1-sum(y.map((v,i)=>(v-intercept-slope*x[i])**2))/sum(y.map(v=>(v-avg(y))**2));
    assert.deepEqual([slope,intercept,r].map(v=>v.toFixed(3)),[rho,b,R2]);
  }
  const fp=data.fingerprints.find(v=>v.id==='alkanes').tanimoto;
  assert.equal(fp['r2-plain-count'],0.824);assert.equal(fp['r2-plain-bit'],1);
});
test('ch06: ESOL table and interactive split series',()=>{
  const rows=csv('esol/metrics_summary.csv');
  assert.equal(rows.length,10);
  const lines=chapter.split('**表 6-6')[1].split('\n').filter(l=>l.startsWith('| ')).slice(1,6);
  ['mean','descriptor_ridge','descriptor_rf','morgan_ridge','morgan_rf'].forEach((model,i)=>{
    ['random','scaffold'].forEach((split,j)=>{
      const r=rows.find(v=>v.model===model && v.split===split);
      assert.equal(lines[i].split('|')[j+2].trim(),[r.RMSE_mean,r.RMSE_std].map(v=>Number(v).toFixed(2)).join(' ± '));
      const s=data.esol.repeats[split][model];
      assert.equal(s.rmse.length,30);
      if(split==='scaffold')assert.equal(s.large.reduce((a,b)=>a+b),10);
      assert.ok(Math.abs(s.rmse.reduce((a,b)=>a+b)/30-Number(r.RMSE_mean))<0.00051);
    });
  });
});
test('ch06: CMRT audit, controls, withheld row scores, table and export',()=>{
  const a=JSON.parse(read(results+'cmrt/audit.json'));
  const e=a.elution_order_across_literature;
  assert.deepEqual([a.rows_used,a.literature_sources,a.mirror_pairs.n],[25864,644,10697]);
  assert.equal(Object.values(e.by_column).reduce((n,v)=>n+v.entries,0),254);
  assert.equal(Object.values(e.by_column).reduce((n,v)=>n+v.opposite,0),54);
  assert.deepEqual(e.by_column.ADH,{entries:22,opposite:7});
  assert.ok(data.cmrt, 'release must include the CMRT summary');
  assert.equal(data.cmrt.column.mirror_pairs,2188);
  const rows=csv('cmrt/summary.csv');
  assert.equal(rows.length,32);
  const lines=chapter.split('**表 6-7')[1].split('\n').filter(l=>/^\| (AD|OD)-H，/.test(l));
  assert.equal(lines.length,8);
  for(const r of rows){
    const j=['row','molecule','scaffold','literature'].indexOf(r.split);
    const k=['morgan_chiral','morgan_plain','descriptors','conditions'].indexOf(r.model);
    const line=lines[j+(r.column==='ADH'?0:4)].split('|').map(s=>s.trim());
    assert.equal(line[2+k],Number(r.R2_mean).toFixed(3));
    assert.equal(+r.n_pairs_scored,j?(r.column==='ADH'?2188:2041):0);
    if(!j)assert.equal(r.order_mean,'');
    else if(k)assert.equal(+r.order_mean,0.5);
    if(!k)assert.equal(line[6],j?Number(r.order_mean).toFixed(3):'不计');
    if(data.cmrt){
      const v=data.cmrt.summary.find(x=>x.column===r.column&&x.split===r.split&&x.model===r.model);
      assert.equal(v.r2.toFixed(3),line[2+k]);
      if(!j)assert.equal(v.order,null);
      else assert.equal(v.order.toFixed(3),Number(r.order_mean).toFixed(3));
    }
  }
});
