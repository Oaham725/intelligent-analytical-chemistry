// 由实际章节生成离线测试页面。用独立的浏览器上下文运行，避免覆盖学习进度。
const fs = require('node:fs');
const read = p => fs.readFileSync(p, 'utf8');
const labs = read('docs/ch06.md').split('\n').filter(x => x.startsWith('<section class='));
const styles = ['theme','textbook-labs'].map(n => read('assets/'+n+'.css')).join('\n');
const sources = ['textbook-data','textbook-labs','ch06-lab-data','ch06-section-labs']
  .map(n => read('assets/js/'+n+'.js')).join('\n');
async function checkChapter() {
  const log = document.querySelector('#log');
  const assert = (v,n) => {
    if(!v) throw Error(n);
    log.textContent += 'OK '+n+'\n';
  };
  const pause = () => new Promise(resolve => setTimeout(resolve,30));
  const roots = [...document.querySelectorAll('.interactive-lab')];
  const pick = (i,a,id) => roots[i].querySelector('[data-action="'+a+'"]'+(id===undefined?'':'[data-id="'+id+'"]')).click();
  const clear = r => r.querySelector('button[data-action$="-reset"]').click();
  const has = (i,t) => roots[i].textContent.includes(t);
  assert(document.querySelectorAll('.textbook-lab [data-result]').length===7,'7 labs');
  assert(document.querySelectorAll('.textbook-recall [data-guide]').length===34,'34 recalls');
  assert(roots.length===8 && roots.every(r=>r.querySelector('.ch06-lab')),'8 custom');
  roots.forEach(clear);
  const initial = roots.map(r=>r.innerHTML);
  pick(0,'triage-end','full');pick(0,'triage-rep','chiral');pick(0,'triage-split','literature');pick(0,'triage-transfer','split');
  assert(has(0,'判断正确') && (!window.CH06_LAB_DATA.cmrt || has(0,'15/22')), 'transfer');
  for (let i=0;i<5;i++) roots[1].querySelector('[data-item="'+'abcde'[i]+'"][data-id="'+i+'"]').click();
  pick(1,'report-check');assert(has(1,'5 / 5'),'OECD');
  assert(has(2,'2.564') && has(2,'0.180') && has(2,'0.887'),'sigma');
  pick(2,'hammett-sigma','minus');
  assert(has(2,'2.060')&&has(2,'0.153')&&has(2,'0.979'),'sigma minus');
  for (const v of window.CH06_LAB_DATA.hammett) pick(2,'hammett-toggle',v.label);
  assert(has(2,'点太少'),'empty fit');
  for (const id of [1,2,4]) pick(3,'descriptor-pick',id);
  assert(has(3,'17.1')&&roots[3].querySelectorAll('.ch06-done').length===2,'two collision cases');
  pick(4,'fp-type','count');assert(has(4,'0.824'),'count T');
  pick(4,'fp-stereo','on');pick(4,'fp-radius',3);
  for(const v of ['alkene','butanol','rings','sulfoxide'])pick(4,'fp-pair',v);
  pick(4,'fp-claim');assert(has(4,'5 / 5'),'fingerprints');
  await pause();
  for(let n=0;n<6;n++){pick(5,'wl-step');await pause();}
  assert(document.activeElement.dataset.action==='wl-answer','WL focus');
  pick(5,'wl-answer','feature');assert(has(5,'判断正确'),'WL');
  const slide=(k,v)=>{const input=document.querySelector('#ch06-'+k);input.value=v;input.dispatchEvent(new Event('input',{bubbles:true}));if(!input.isConnected)throw Error('lost slider');};
  for (const t of [200,400,298]) for (const g of [0,3,0.8]){slide('temp',t);slide('dg',g);}
  assert(has(6,'41.6%–95.4%'),'level inversion');
  pick(6,'conformer-mirror','on');assert(has(6,'2.04')&&has(6,'(S)'),'mirror');
  pick(7,'split-filter','large');assert(has(7,'2.01 ± 0.08'),'10 large');
  pick(7,'split-filter','small');assert(has(7,'1.54 ± 0.30'),'20 small');
  const series=window.CH06_LAB_DATA.esol.repeats.scaffold.morgan_rf;
  const saved=series.large;series.large=saved.map(()=>0);pick(7,'split-filter','large');
  assert(has(7,'所选组没有记录'),'empty group');series.large=saved;
  assert(roots.every((r,i)=>r.innerHTML!==initial[i]),'all changed');
  roots.forEach(clear);
  assert(roots.every((r,i)=>r.innerHTML===initial[i]),'all reset');
  const savedCM=window.CH06_LAB_DATA.cmrt;
  window.CH06_LAB_DATA.cmrt=null;
  const copy=roots[0].cloneNode(false);
  copy.removeAttribute('data-ch06-mounted');
  document.body.appendChild(copy);
  document.dispatchEvent(new Event('DOMContentLoaded'));
  copy.querySelector('button').click();
  assert(copy.textContent.includes('仅作定性')&&!copy.textContent.includes('NaN'),'CMRT unavailable');
  clear(copy);copy.remove();window.CH06_LAB_DATA.cmrt=savedCM;
  await pause();
  assert(!/NaN|Infinity/.test(document.body.innerText),'finite');
  assert(document.documentElement.scrollWidth<=innerWidth,'width '+innerWidth);
  log.textContent+='PASS';
}
console.log('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><style>'+styles+'</style><pre id="log"></pre><article class="markdown-section">'+labs.join('\n')+'</article><script>'+sources+'\n'+checkChapter.toString()+'\ndocument.addEventListener("DOMContentLoaded",()=>checkChapter().catch(e=>document.querySelector("#log").textContent+="FAIL "+e),{once:true});</script>');
