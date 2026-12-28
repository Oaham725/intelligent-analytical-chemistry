const test = require('node:test')
const assert = require('node:assert/strict')
const {measure} = require('../assets/js/ch12-spatial.js')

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
