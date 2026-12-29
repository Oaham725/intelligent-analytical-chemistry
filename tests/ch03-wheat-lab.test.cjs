// 第 3 章小麦蛋白活动（assets/js/ch03-wheat-lab.js）的数值验收。
// 运行：node --test tests/ch03-wheat-lab.test.cjs
// 该文件也会被 tests/textbook.test.cjs 引入，随课程现有检查一起执行。
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { calculate } = require("../assets/js/ch03-wheat-lab.js");

const round = (value) => Number(value.toFixed(6));
const scenarios = ["original", "common", "opposite"];
const models = ["pcr1", "pcr2", "pls1"];
const expected = {
  original: { pcr1: [0.5, 0.0], pcr2: [0.0, 0.0], pls1: [0.0, 0.0] },
  common: { pcr1: [0.5, 0.0], pcr2: [0.0, 0.0], pls1: [0.0, 0.0] },
  opposite: { pcr1: [0.5, 0.0], pcr2: [0.5, 0.5], pls1: [0.5, 0.5] },
};

test("第3章小麦活动：三种模型×三种偏移的误差与逐样品预测", () => {
  for (const model of models) {
    for (const scenario of scenarios) {
      const result = calculate(model, scenario);
      assert.equal(result.rows.length, 4);
      assert.deepEqual(
        result.rows.map((row) => row.id),
        ["T1", "T2", "T3", "T4"],
      );
      for (const row of result.rows) {
        const pred = model === "pcr1" ? 12 : 12 + 25 * (row.x1 - row.x2);
        assert.equal(round(row.pred), round(pred));
        assert.equal(round(row.err), round(pred - row.ref));
        for (const value of [row.x1, row.x2, row.ref, row.pred, row.err]) {
          assert.ok(Number.isFinite(value));
        }
      }
      const [rmse, bias] = expected[scenario][model];
      assert.equal(round(result.rmsep), round(rmse), `${model}/${scenario} RMSEP`);
      assert.equal(round(result.bias), round(bias), `${model}/${scenario} Bias`);
    }
  }
});

test("第3章小麦活动：反向偏移后 Q 降为零但预测偏差保留", () => {
  const before = calculate("pls1", "original");
  const after = calculate("pls1", "opposite");
  assert.equal(round(before.t2), 0.1875);
  assert.equal(round(before.q), 0.0002);
  assert.equal(round(after.t2), 0.1875);
  assert.equal(round(after.q), 0);
  // 反向偏移（x1 + 0.01, x2 - 0.01）使每份测试样品统一高估 0.50 个百分点。
  assert.deepEqual(
    after.rows.map((row) => round(row.err)),
    [0.5, 0.5, 0.5, 0.5],
  );
});

test("第3章小麦活动：拒绝未知模型或情形", () => {
  assert.throws(() => calculate("pcr1", "not-a-scenario"), RangeError);
  assert.throws(() => calculate("not-a-model", "original"), RangeError);
});
