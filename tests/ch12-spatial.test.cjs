const test = require('node:test')
const assert = require('node:assert/strict')
const {measure,draw,gridSummary} = require('../assets/js/ch12-spatial.js')

test('spatial grid conserves counts and separates capture from aggregation', () => {
  for(const side of [8,16,32,64]){
    const m=measure(side,65,65)
    assert.equal(m.bins.length,(128/side)**2)
    assert.deepEqual([m.a,m.b],[1344,1370])
    for(const p of [10,90,100]){
      const a=measure(side,p,65), b=measure(side,65,p)
      assert.deepEqual(a.bins.map(x=>x.b),m.bins.map(x=>x.b))
      assert.deepEqual(b.bins.map(x=>x.a),m.bins.map(x=>x.a))
      assert.equal(a.a>m.a,p>65)
      assert.equal(b.b>m.b,p>65)
    }
    assert.ok(measure(side,65,10).b<m.b)
    assert.deepEqual(measure(side,100,100).bins.map(x=>x.a),measure(side,100,100).bins.map(x=>x.b))
  }
  assert.equal(measure(8,65,65).mixed,0)
  assert.equal(measure(64,65,65).mixed,4)
})

test('undetected grid percentages use the current grid count for each batch', () => {
  assert.ok(gridSummary(measure(8,65,65)).includes('批次 A 20 格（7.8%）、批次 B 24 格（9.4%）'))
  assert.ok(gridSummary(measure(16,100,10)).includes('批次 A 0 格（0%）、批次 B 14 格（21.9%）'))
  for(const side of [16,32,64]){
    assert.ok(gridSummary(measure(side,65,65)).includes('批次 A 0 格（0%）、批次 B 0 格（0%）'))
  }
})

test('heatmap tooltips show raw and area-normalized counts for both batches', () => {
  for(const side of [8,16,32,64]){
    const m=measure(side,65,35)
    const tips=Array.from(draw(m).matchAll(/<title>([^<]+)<\/title>/g),match=>match[1])
    const counts=['a','b'].flatMap(key=>m.bins.map(bin=>bin[key]))
    assert.equal(tips.length,counts.length)
    counts.forEach((count,i)=>{
      const density=(count*64/(side*side)).toFixed(2)
      assert.ok(tips[i].endsWith('捕获总数：'+count+' 个分子\n归一化计数：'+density+' 个分子 / 64 μm²'))
    })
  }
  assert.ok(draw(measure(64,65,65)).includes('第1行，第1列\n捕获总数：388 个分子\n归一化计数：6.06 个分子 / 64 μm²'))
})
