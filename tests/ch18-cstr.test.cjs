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

// 直接执行实验页的两个脚本。用最小 DOM 代替浏览器，检查实际事件回调产生的文字和 SVG。
function laboratory(){
  const element=()=>({value:'',textContent:'',innerHTML:'',setAttribute(k,v){this[k]=String(v)}});
  const nodes=Object.fromEntries([...html.matchAll(/\bid="([^"]+)"/g)].map(m=>[m[1],element()]));
  for(const m of html.matchAll(/<input [^>]*id="([^"]+)"[^>]*value="([^"]+)"/g))nodes[m[1]].value=m[2];
  Object.assign(nodes.plot,{clientWidth:720,clientHeight:280});
  const tabs=Array.from({length:4},element),presets=Array.from({length:3},element);
  const document={
    getElementById:id=>nodes[id],
    querySelectorAll:selector=>({'.tabs button':tabs,'.presets button':presets})[selector]
  };
  const ctx=vm.createContext({document,window:{addEventListener(){}}});
  for(const m of html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g))vm.runInContext(m[1],ctx);
  function change(id,value){nodes[id].value=String(value);nodes[id].oninput()}
  return {nodes,tabs,presets,change};
}

test('页首与四个视图共用进料条件，手动调节和重置都能恢复底色',()=>{
  const {nodes:n,tabs,presets,change}=laboratory();
  function check(text,changed){
    assert.ok(n.feedNote.textContent.includes(text));
    for(const tab of tabs){
      tab.onclick();
      assert.equal(n.plot.innerHTML.includes('id="feedWindow"'),changed);
      assert.ok(n.plot.innerHTML.includes(changed?'进料变化期间':'进料保持不变'));
    }
  }
  check('改变进料温度，',true);
  presets[1].onclick();check('进料全程不变',false);
  presets[2].onclick();check('改变进料浓度',true);
  change('delta',-2);check('温度和浓度',true);
  change('enrich',0);check('改变进料温度，',true);
  change('delta',0);check('进料全程不变',false);
  n.reset.onclick();check('改变进料温度，',true);
  assert.equal(n.timeOut.textContent,'7.0 min');
});

test('仅有噪声时定位到首次调档，关闭噪声后读数与模拟釜温一致',()=>{
  const {nodes:n,presets,change}=laboratory();
  presets[1].onclick();
  assert.equal(n.timeOut.textContent,'4.5 min');
  assert.match(n.explain.textContent,/50\.00 °C.*51\.73 °C.*50\.16 °C.*1\.00 调到 1\.25.*5\.0 分钟.*49\.875 °C/);
  const noise=simulate(0,1.2);
  assert.equal(noise.find(r=>r[11]!==1)[0],4.5);
  assert.equal(noise[10][5],49.875);
  change('time',5);assert.doesNotMatch(n.explain.textContent,/51\.73/);
  change('sigma',0);change('time',4.5);
  assert.match(n.sensorNote.textContent,/噪声已关闭/);
  assert.match(n.explain.textContent,/维持在 1\.00/);
  assert.equal(n.peakB.textContent,'0.00');
  change('time',0);assert.doesNotMatch(n.worked.textContent,/带噪声/);
  change('time',20);assert.match(n.explain.textContent,/没有新的冷却指令/);
  n.reset.onclick();assert.match(n.sensorNote.textContent,/0\.30 °C/);
});

test('第 6.5 分钟测量权重下降，修正量绝对值却增大',()=>{
  const {nodes:n,tabs,change}=laboratory();
  tabs[1].onclick();change('time',6.5);
  assert.match(n.explain.textContent,/-0\.13515.*0\.45453.*-0\.06143/);
  change('sigma',1.2);
  assert.match(n.explain.textContent,/-1\.56294.*0\.10444.*-0\.16323/);
  for(const sigma of [.3,1.2]){
    const row=simulate(4,sigma)[13];
    assert.ok(Math.abs((row[8]-row[7])-row[9]*(row[6]-row[7]))<1e-12);
  }
});
