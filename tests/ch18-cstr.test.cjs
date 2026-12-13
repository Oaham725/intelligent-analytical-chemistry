// node --test tests/ch18-cstr.test.cjs   •   Python 3.9+，Node 18+
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {execFileSync} = require('node:child_process');
const base = path.resolve(__dirname,'..');
const folder = path.join(base,'code/ch18_exercises/cstr');
const html = fs.readFileSync(path.join(base,'assets/labs/ch18-cstr/index.html'),'utf8');
const script = html.match(/<script id="simulator">([\s\S]*?)<\/script>/)[1];
const api = vm.runInNewContext(script+'\n;({simulate,step,plan,csvText})');
const {simulate,step,plan,csvText} = api;
function python(d,s,seed,c){
  return execFileSync(process.env.PYTHON || (process.platform==='win32'?'python':'python3'),
    ['-B',path.join(folder,'simulate.py'),'--delta',String(d),'--sigma',String(s),
      '--seed',String(seed),'--enrichment',String(c),'--csv','-'],{encoding:'utf8'}).replace(/\r/g,'');
}
function match(a,b){
  const A=a.trim().split('\n'),B=b.trim().split('\n');
  assert.equal(A.length,42);assert.equal(B.length,42);assert.equal(A[0],B[0]);
  for(let i=1;i<A.length;i++){
    const x=A[i].split(','),y=B[i].split(',');
    assert.equal(x.length,12);assert.equal(y.length,12);
    x.forEach((v,j)=>{
      if(v===''||y[j]==='')assert.equal(v,y[j]);
      else assert.ok(Math.abs(Number(v)-Number(y[j]))<1e-7,'step '+(i-1)+', col '+j);
    });
  }
}
test('存档数据与页面导出一致',()=>{
  match(csvText(simulate()),fs.readFileSync(path.join(folder,'default.csv'),'utf8').replace(/\r/g,''));
});
test('页面与 Python 逐项比对，覆盖高噪声、降温、增浓、不同种子',()=>{
  for(const p of [[4,.3,18,0],[0,0,18,0],[4,0,18,0],[0,1.2,18,0],
    [0,.3,18,.4],[-6,1.2,743,.5],[8,0,18,.5],[8,1.2,2147483646,.5]]){
    match(csvText(simulate(...p)),python(...p));
  }
});
test('初始稳态和第一个受扰刻度可手算，动作不会预知温度扰动',()=>{
  const base=simulate(0,0),warm=simulate(4,0);
  assert.ok(base.every(r=>r[4]===50&&r[5]===50&&r[3]===.5));
  assert.equal(plan(.5,50,1,1),1);
  for(let i=0;i<=10;i++)assert.equal(base[i][11],warm[i][11]);
  assert.equal(warm[10][5],50);assert.equal(warm[11][5],50.2);
  assert.equal(warm[11][8],50.2);assert.equal(warm[11][11],1.25);
  assert.equal(warm[30][1],50);
  assert.ok(warm[40][10]===null && warm[40][11]===null);
});
test('物料衡算、状态更新、控制档位和观测因果性',()=>{
  for(const r of [simulate(4,.3),simulate(-6,1.2,18,.5),simulate(8,0,18,.5)]){
    for(let i=0;i<40;i++){
      const x=r[i],n=r[i+1];
      assert.equal(n[3],step(x[3],x[5],x[11],x[1],x[2])[0]);
      assert.ok(n[3]>=0&&n[3]<=x[2]);
      assert.equal(n[5],step(x[3],x[5],x[11],x[1],x[2])[1]);
      assert.equal(n[7],step(x[3],x[8],x[11],50,x[2])[1]);
      assert.ok([.5,.75,1,1.25,1.5].includes(x[11]));
      assert.ok(n[9]>0&&n[9]<=1);
      assert.equal(n[8],n[7]+n[9]*(n[6]-n[7]));
    }
  }
  const noiseOnly=simulate(0,1.2);
  assert.ok(noiseOnly.every(r=>r[4]===50));
  assert.ok(noiseOnly.some(r=>r[5]!==50));
});
