(function () {
  'use strict';
  const base = [{id:'T1', x1:.29,x2:.31,ref:11.5},{id:'T2',x1:.31,x2:.29,ref:12.5},{id:'T3',x1:.49,x2:.51,ref:11.5},{id:'T4',x1:.51,x2:.49,ref:12.5}];
  const shifts={original:[0,0], common:[.02,.02], opposite:[.01,-.01]};
  function calculate(model, scenario) {
    if (!['pcr1','pcr2','pls1'].includes(model) || !Object.hasOwn(shifts,scenario)) throw new RangeError('不支持的教学情形');
    const [a,b]=shifts[scenario];
    const rows=base.map(row=>{
      const x1=row.x1+a,x2=row.x2+b, pred=model==='pcr1'?12:12+25*(x1-x2);
      return {...row,x1,x2,pred,err:pred-row.ref};
    });
    const bias=rows.reduce((s,r)=>s+r.err,0)/rows.length;
    const rmsep=Math.sqrt(rows.reduce((s,r)=>s+r.err*r.err,0)/rows.length);
    const t=rows[0], z1=t.x1-.4,z2=t.x2-.4, score=(z1+z2)/Math.SQRT2;
    return {rows,bias,rmsep,t2:score*score/(.32/3),q:(z1-z2)**2/2};
  }
  if (typeof module==='object' && module.exports) {module.exports={calculate}; return;}
  function render(root) {
    if (root.dataset.ch03Mounted) return;
    root.dataset.ch03Mounted='true';
    const sel=(n,options)=>'<select name="'+n+'">'+options.map(o=>'<option value="'+o[0]+'">'+o[1]+'</option>').join('')+'</select>';
    root.innerHTML='<div class="g03lab"><h4>小麦蛋白定量台：漂移后还能报告吗？</h4>'
      +'<p>你在审核近红外仪器维护后的结果。下面是四份合成测试样品；假设模型已用独立的四份合成样品固定。先预测发生什么，再调整设置。</p>'
      +'<form><label>① 选模型 '+sel('model',[['pcr1','PCR(1)：只留 PC1'],['pcr2','PCR(2)：留 PC1 + PC2'],['pls1','PLS(1)：利用参考蛋白值']])+'</label>'
      +'<label>② 模拟新仪器读数 '+sel('scenario',[['original','原读数'],['common','同向：两通道各 +0.02'],['opposite','反向：通道一 +0.01，二 −0.01']])+'</label>'
      +'<label>③ 审核新仪器结果 '+sel('decision',[['unset','先看数据，再决定'],['publish','Q 变小即可直接报告'],['mean','平均偏差为零就足够'],['check','成对复测有参考值的质控样']])+'</label>'
      +'<button type="reset">重置并重做</button></form>'
      +'<p class="g03numbers" aria-live="polite"></p><div class="g03plot"></div>'
      +'<div class="g03table"><table><caption>测试样品结果（干基蛋白）</caption><thead><tr><th scope="col">样品</th><th scope="col">参考 / %</th><th scope="col">预测 / %</th><th scope="col">误差 / 百分点</th></tr></thead><tbody></tbody></table></div>'
      +'<p class="g03explain"></p><p class="g03choice" aria-live="polite"></p>'
      +'<details><summary>迁移判断：更换仪器后，两通道都升高，还要复核吗？</summary><p>在这个两通道差值模型里，同幅同向偏移相减后抵消；真实新仪器的峰位、分辨率和响应比例也可能不同。先以稳定参考样验证，不可把本例的抵消结论推广到任意仪器。</p></details>'
      +'<p class="g03foot">假设：仅列中心化、无缩放，背景与目标在校准集中独立变化。示范公式、图 1 和误差图见 §3.4.2、§3.5.2–3.5.3 和 §3.8。所有计算在本页完成，不上传数据。</p></div>';
    const q=s=>root.querySelector(s);
    const form=q('form'), controls=form.elements;
    function fmt(v,signed=false,d=2){return (signed&&v>1e-7?'+':'')+(Math.abs(v)<1e-7?0:v).toFixed(d)}
    function draw(){
      const m=controls.model.value, s=controls.scenario.value, d=controls.decision.value;
      const r=calculate(m,s), X=i=>112+84*i, Y=v=>99-v*100;
      q('.g03numbers').textContent='RMSEP '+fmt(r.rmsep)+' 个百分点；Bias '+fmt(r.bias,true)+' 个百分点。T1（PC1 监控）：T² '+fmt(r.t2,false,4)+'；Q '+fmt(r.q,false,4)+'。';
      q('tbody').innerHTML=r.rows.map(v=>'<tr><th scope="row">'+v.id+'</th><td>'+fmt(v.ref)+'</td><td>'+fmt(v.pred)+'</td><td>'+fmt(v.err,true)+'</td></tr>').join('');
      const marks=r.rows.map((v,i)=>'<line x1="'+X(i)+'" x2="'+X(i)+'" y1="99" y2="'+Y(v.err)+'" stroke="#176098" stroke-width="3"/><circle cx="'+X(i)+'" cy="'+Y(v.err)+'" r="6" fill="#176098"/><text x="'+X(i)+'" y="174">'+v.id+'</text>');
      q('.g03plot').innerHTML='<svg viewBox="0 0 445 187" role="img" aria-label="各样品有符号预测误差，具体读数见下表"><g fill="#244059" font-size="16" text-anchor="middle"><text x="143" y="21">预测 − 参考 / 百分点</text><line x1="74" x2="408" y1="49" y2="49" stroke="#b9cddd" stroke-dasharray="4 4"/><line x1="74" x2="408" y1="99" y2="99" stroke="#526a7e"/><line x1="74" x2="408" y1="149" y2="149" stroke="#b9cddd" stroke-dasharray="4 4"/><text x="45" y="54">+0.50</text><text x="45" y="104">0</text><text x="45" y="154">−0.50</text>'+marks.join('')+'</g></svg>';
      q('.g03explain').textContent=(m==='pcr1'?'只留 PC1 时，训练样品同一背景的高低蛋白被压到同一位置，回归只报均值 12%。':'本例 '+(m==='pcr2'?'PCR(2) 恢复 PC2 再回归':'PLS(1) 用参考值找到反向变化')+'，两者都得到 12 + 25(x₁−x₂)。')+' '+({original:'未施加偏移。',common:'同向增量在相减时抵消，但不能推广到任意仪器变化。',opposite:'差值增加 0.02，差值模型的预测因此整体增加 0.50 个百分点。'})[s];
      q('.g03choice').textContent=({unset:'先比较误差方向，再判断能否直接出报告。',publish:'不能。Q 衡量到光谱子空间的距离，不检验预测与参考值的关系是否还成立。',mean:'不够。高估和低估可相互抵消，需并看 RMSEP 与逐样品误差。',check:'可行。对同一批稳定质控样成对复测，比较通道差和有符号预测误差，可区分共同背景变化与相对通道偏移。'})[d];
    }
    form.addEventListener('change',draw);
    form.addEventListener('reset',()=>setTimeout(draw,0));draw();
  }
  function mount(){document.querySelectorAll('.interactive-lab[data-lab="ch03-wheat-decision"]').forEach(render);}
  window.$docsify=window.$docsify||{};
  window.$docsify.plugins=(window.$docsify.plugins||[]).concat(function(hook){hook.doneEach(function(){requestAnimationFrame(mount)});});
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',mount); else mount();
}());
