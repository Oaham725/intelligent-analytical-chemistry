// Run: node --test tests/ch03-wheat-slider.test.cjs
// Uses a minimal DOM for the local page's numerical/interaction tests. No package install.
const {test}=require("node:test");
const assert=require("node:assert/strict");
const src=require("node:fs").readFileSync(require("node:path").join(__dirname,"../assets/labs/ch03-wheat/index.html"),"utf8");
const items={};
for(const [,id] of src.matchAll(/\bid="([^"]+)"/g)){
  assert.ok(!(id in items),"duplicate id");
  items[id]={value:"0",setAttribute(n,x){assert.ok(Number.isFinite(x));this[n]=x},addEventListener(n,f){this[n]=f}};
}
items.keep.value="1";
const vm = require("node:vm");
const c = vm.createContext({document:{getElementById:id=>items[id]}});
vm.runInContext(src.match(/<script>([\s\S]*?)<\/script>/)[1],c);
const near=(x,y)=>assert.ok(Math.abs(x-y)<1e-9, x+" vs "+y);
test("初始值与正文一致",()=>{
  assert.equal(items.py.textContent,"12.00%");
  assert.equal(items.ly.textContent,"11.50%");
  assert.equal(items.pr.textContent,"0.50");
  assert.equal(items.lr.textContent,"0.00");
  assert.equal(items.recval.textContent,"0.300，0.300");
});
test("传承题与预设按钮",()=>{
  items.both.onclick();assert.equal(items.ly.textContent,"11.50%");
  items.opp.onclick();assert.equal(items.lb.textContent,"+0.50");
  assert.equal(items.diag.textContent,"T² = 0.1875，Q = 0.000000");
  items.keep.value="2";items.keep.change();assert.equal(items.pb.textContent,"+0.50");
  items.reset.onclick();assert.equal(items.py.textContent,"12.00%");
  assert.equal(items.diag.textContent,"T² = 0.1875，Q = 0.000200");
});
test("遍历 306 组可选值，比较解析结果并检查坐标边界",()=>{
  for(const k of [1,2])for(let i=-8;i<=8;i++)for(let j=-4;j<=4;j++){
    const u=i*.005,v=j*.005;
    c.preset(u,v,k);
    const h=c.trial(k,u,v);
    near(h.l.bias,50*v);near(h.l.rmse,Math.abs(50*v));
    near(h.p.rmse,k===1?.5:Math.abs(50*v));near(h.p.bias,k===1?0:50*v);
    near(h.q,2*(v-.01)**2);near(h.T2,2*(u-.10)**2/(.32/3));
    for(const f of ["ol","rl"])for(const a of ["y1","y2"])
      assert.ok(items[f][a]>=24 && items[f][a]<=200);
  }
});
