/* 第12章：固定同一张模拟切片，仅改变采样网格与捕获概率。 */
(function () {
  'use strict'
  function measure(side, effA, effB) {
    const n = 128 / side
    let seed = 61
    const random = () => {
      seed = (Math.imul(1664525, seed) + 1013904223) >>> 0
      return seed / 4294967296
    }
    const bins = Array.from({length:n*n}, () => ({types:0, a:0, b:0}))
    const cells = []
    for(let y=0;y<16;y++) for(let x=0;x<16;x++) {
      const high = (x-6)**2 + (y-7)**2 < 24 || (x-12)**2 + (y-11)**2 < 6
      cells.push(high)
      const bin = bins[Math.floor(y*8/side)*n + Math.floor(x*8/side)]
      bin.types |= high ? 2 : 1
      for(let i=0;i<(high?20:2);i++) {
        if(random()<effA/100) bin.a++
        if(random()<effB/100) bin.b++
      }
    }
    const total = k => bins.reduce((s,b)=>s+b[k],0)
    return {cells,bins,n,side,effA,effB,a:total('a'),b:total('b'),
      mixed:bins.filter(v=>v.types===3).length}
  }
  function draw(m) {
    const {n,cells,bins,side,effA,effB}=m
    const heat=['#f2f5f8','#cce9e6','#8fd4ca','#42b4ae','#15858f','#175677','#132f56']
    const ink='#203f59'
    let svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 314" role="img" aria-label="模拟组织及两批目标基因捕获密度图" font-family="Microsoft YaHei,sans-serif" fill="'+ink+'"><rect width="720" height="314" fill="white"/>'
    const label=(x,y,t,size=16)=>'<text text-anchor="middle" x="'+x+'" y="'+y+'" font-size="'+size+'">'+t+'</text>'
    const step=208/n
    for(let j=0;j<3;j++){
      svg+='<g transform="translate('+(16+j*240)+' 0)">'+label(104,21,['组织与采样网格','批次 A · '+effA+'%','批次 B · '+ effB+'%'][j])
      if(!j){
        cells.forEach((v,i)=>{svg+='<circle cx="'+(6.5+i%16*13)+'" cy="'+(39.5+Math.floor(i/16)*13)+'" r="5.6" fill="'+(v?'#df774b':'#9fbcd4')+'"/>'})
        for(let i=0;i<=n;i++) svg+='<path d="M'+i*step+' 33v208 M0 '+(33+i*step)+'h208" stroke="#45627d" stroke-opacity=".62" fill="none"/>'
        svg+='<circle cx="28" cy="264" r="6" fill="#df774b"/><circle cx="135" cy="264" r="6" fill="#9fbcd4"/>'+label(67,269,'高表达',15)+label(174,269,'低表达',15)
      }else{
        bins.forEach((b,i)=>{
          const count=j===1?b.a:b.b
          const value=count/(side/8)**2
          const color=heat[[0,2,4,8,12,16].filter(k=>value>k).length]
          svg+='<rect x="'+(i%n*step)+'" y="'+(33+Math.floor(i/n)*step)+'" width="'+step+'" height="'+step+'" stroke="white" stroke-width=".75" fill="'+color+'"><title>第'+(Math.floor(i/n)+1)+'行，第'+(i%n+1)+'列\n捕获总数：'+count+' 个分子\n归一化计数：'+value.toFixed(2)+' 个分子 / 64 μm²</title></rect>'
        })
        svg+=label(104,269,'共捕获 '+(j===1?m.a:m.b)+' 个分子',15)
      }
      svg+='</g>'
    }
    svg+=label(120,301,side+' μm × '+side+' μm / 格',15)
    heat.forEach((c,i)=>{svg+='<rect x="'+(250+i*41)+'" y="281" width="40" height="12" fill="'+c+'"/>'+label(270+i*41,310,['0','≤2','≤4','≤8','≤12','≤16','>16'][i],13)})
    return svg+label(623,297,'分子数 / 64 μm²',15)+'</svg>'
  }
  function gridSummary({bins,mixed}) {
    const percent=count=>+(100*count/bins.length).toFixed(1)+'%'
    const missing=key=>{
      const count=bins.filter(bin=>bin[key]===0).length
      return `${count} 格（${percent(count)}）`
    }
    return `共 ${bins.length} 格，其中 ${mixed} 格混合两类细胞（占 ${percent(mixed)}）。未检出目标 RNA 的网格：批次 A ${missing('a')}、批次 B ${missing('b')}。`
  }
  if(typeof module!=='undefined' && module.exports){module.exports={measure,draw,gridSummary};return}
  function mount(){
    const el=document.getElementById('spatial-lab')
    if(!el||el.shadowRoot)return
    const root=el.attachShadow({mode:'open'})
    root.innerHTML=`<style>
      :host{display:block;margin:24px 0;color:#23445d;font:15px/1.6 "Microsoft YaHei",sans-serif}
      section{border:1px solid #c5d9e3;border-top:4px solid #126882;border-radius:9px;padding:16px;background:white}
      header,footer{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
      strong{font-size:18px;margin-right:auto}p{margin:9px 0}
      .controls{display:grid;grid-template-columns:repeat(auto-fit,minmax(158px,1fr));gap:14px;padding:12px;background:#eff6f9;border-radius:6px}
      label{font-size:14px;display:flex;flex-direction:column}output{margin-top:auto;display:block;font-weight:bold;color:#135c80}input{width:100%;margin:8px 0 0;accent-color:#126882;cursor:pointer}
      svg{width:100%;display:block;margin:14px 0}
      button,a{font:inherit;font-size:14px;cursor:pointer;color:#135e86;background:white;border:1px solid #bbd1df;border-radius:5px;padding:4px 9px;text-decoration:none}
      button:hover,a:hover{background:#e9f4f8}summary{cursor:pointer;color:#185f80}details{margin:10px 0}
      #result{background:#f0f7f6;padding:9px 12px;border-left:3px solid #22887e}
      </style><section><header><strong>空间分辨率如何影响基因表达图？</strong><button id="reset">重置</button></header>
      <p><b>A 和 B 代表两个平行的测量批次。</b>两份模拟组织的细胞分布和基因表达水平完全相同，样品处理和检测条件的差异可能使两批的 RNA 捕获效率不同。</p><p>先让两批捕获效率相同，改变网格边长，观察右下方高表达区的边界。再固定网格，只调节其中一个批次的捕获效率，比较两张热图。</p>
      <div class="controls">
      <label>空间采样区域大小（边长）<output></output><input aria-label="空间采样区域大小（边长）" type="range" min="0" max="3" value="1"></label>
      <label>批次 A 的 RNA 捕获效率<output></output><input aria-label="批次 A 的 RNA 捕获效率" type="range" min="10" max="100" step="5" value="65"></label>
      <label>批次 B 的 RNA 捕获效率<output></output><input aria-label="批次 B 的 RNA 捕获效率" type="range" min="10" max="100" step="5" value="65"></label></div>
      <div id="plot"></div><div id="result" aria-live="polite"></div>
      <p>增大网格只是合并已有计数，捕获的分子总数不变。未检出目标 RNA 的网格比例可能随之降低，但不同细胞的信号也更容易混在一起，空间细节随之减少。</p>
      <details><summary>模拟条件与计算方法</summary><p>128 μm 见方的组织分成 16 × 16 个边长 8 μm 的理想细胞。橙色和蓝色细胞各含目标 RNA 20 和 2 个分子。每个分子在各批次中按该批次设定的概率独立被捕获。固定随机种子 61，改变网格只合并计数。</p><p>混合格指同时覆盖两类细胞的网格。色阶按每格计数 × 64 / 边长² 划分，单位为每 64 μm² 捕获的分子数。最细网格恰好与细胞对齐，模型忽略扩散与边界偏移。这里仅模拟捕获效率造成的批次差异。</p></details>
      <footer><button id="csv">下载模拟数据 CSV</button><button id="svg">保存图解 SVG</button><a href="./code/ch12_exercises/spatial_grid.py" download>Python 练习</a></footer></section>`
    const inputs=[...root.querySelectorAll('input')]
    const get=id=>root.getElementById(id)
    let m
    function update(){
      const [idx,effA,effB]=inputs.map(i=>+i.value)
      m=measure(8*2**idx,effA,effB)
      inputs[0].setAttribute('aria-valuetext',m.side+' 微米')
      root.querySelectorAll('output').forEach((o,i)=>o.value=[m.side+' μm',effA+'%',effB+'%'][i])
      get('plot').innerHTML=draw(m)
      get('result').textContent=gridSummary(m)+(effA===effB ? (effA===100?'两批均捕获全部目标分子，热图一致。':'两批捕获效率相同，计数差异来自随机波动。') : '批次 '+(effA>effB?'A':'B')+' 的捕获效率更高，平均能检出更多分子。两批真实表达量相同。')
    }
    root.addEventListener('input',update)
    get('reset').onclick=()=>{inputs.forEach(i=>i.value=i.defaultValue);update()}
    function save(ext,mime,content){
      const a=document.createElement('a')
      a.href=URL.createObjectURL(new Blob([content],{type:mime}))
      a.download='ch12-'+m.side+'um-'+m.effA+'-'+m.effB+'.'+ext
      a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)
    }
    get('svg').onclick=()=>save('svg','image/svg+xml',draw(m))
    get('csv').onclick=()=>save('csv','text/csv',['row,col,side_um,eff_A_pct,eff_B_pct,mixed,A,B',...m.bins.map((b,i)=>[Math.floor(i/m.n)+1,i%m.n+1,m.side,m.effA,m.effB,+(b.types===3),b.a,b.b].join(','))].join('\n')+'\n')
    update()

    // 跨页返回代码实践或从题库直达实验时，等待章节组件完成排版。
    const target = location.hash
    const [path, query] = target.split('?')
    if (path !== '#/docs/ch12') return
    const id = new URLSearchParams(query).get('id')
    const destination = id === 'spatial-lab' ? el :
      id === '代码实践' ? document.querySelector('article h2[id="代码实践"]') : null
    if (!destination) return
    const controller = new AbortController()
    const cancel = () => controller.abort()
    for (const event of ['wheel', 'touchstart', 'keydown', 'pointerdown', 'hashchange']) {
      window.addEventListener(event, cancel, {once:true, passive:true, signal:controller.signal})
    }
    // Docsify 会按组件挂载前的高度滚动。等滚动和布局均稳定后再校准。
    let timer
    const align = () => {
      if (!controller.signal.aborted && destination.isConnected && location.hash === target) {
        cancel()
        destination.scrollIntoView({block:'start', behavior:'instant'})
      }
    }
    const schedule = () => {
      clearTimeout(timer)
      timer = setTimeout(align, 180)
    }
    const observer = new ResizeObserver(schedule)
    controller.signal.addEventListener('abort', () => {
      observer.disconnect()
      clearTimeout(timer)
    }, {once:true})
    observer.observe(destination.closest('article') || document.body)
    window.addEventListener('scroll', schedule, {passive:true, signal:controller.signal})
    schedule()
  }
  window.$docsify.plugins=(window.$docsify.plugins||[]).concat(hook=>hook.doneEach(mount))
})()

