// 第 3 章额外互动实验的数值与渲染冒烟测试。
// 运行：node --test tests/ch03-extra-labs.test.cjs
const { test } = require("node:test");
const assert = require("node:assert/strict");
const api = require("../assets/js/ch03-extra-labs.js");

const close = (actual, expected, tolerance = 1e-6) => {
  assert.ok(Math.abs(actual - expected) <= tolerance, `${actual} ~= ${expected}`);
};

test("批次实验：同批样品分布在训练/验证两侧，分组与随机误差由同一数据给出", () => {
  const group = api.batchMetric("PLS", "group", "2");
  const random = api.batchMetric("PLS", "random", "2");
  close(group.rmse, 0.077054, 1e-5);
  close(random.rmse, 0.073355, 1e-5);
  assert.equal(api.data.batch.random_leak_fraction, 1);
  const m = api.data.batch.models.PCR;
  assert.equal(m.group.length, 5);
  assert.equal(m.random.length, 5);
  assert.equal(m.nested.rows.length, 6);
  for (const row of m.nested.rows) {
    assert.ok(Number.isInteger(row.batch) && row.batch >= 1 && row.batch <= 6);
    assert.ok(row.A >= 1 && row.A <= 5);
    assert.ok(Number.isFinite(row.rmse));
  }
  // A=1 与 A=2 的差异足够让“潜变量数”成为一个有意义的决策。
  assert.ok(api.batchMetric("PCR", "group", "1").rmse > 0.5);
  assert.ok(group.rmse < 0.1);
});

test("PLS 实验：同一个 X，换标签改变权重方向和测试误差", () => {
  const a = api.plsAnalysis("A");
  const b = api.plsAnalysis("B");
  close(a.pca.explained[0], 0.9900990099, 1e-10);
  close(a.pca.loadings[0][0], Math.SQRT1_2, 1e-10);
  close(a.pls.w[0], Math.SQRT1_2, 1e-10);
  close(a.pls.w[1], -Math.SQRT1_2, 1e-10);
  close(a.pls.coef[0], 25, 1e-8);
  close(a.pls.coef[1], -25, 1e-8);
  close(a.pls.intercept, 12, 1e-8);
  close(a.rmse, 0, 1e-10);
  close(a.bias, 0, 1e-10);

  close(b.pls.w[0], Math.SQRT1_2, 1e-10);
  close(b.pls.w[1], Math.SQRT1_2, 1e-10);
  close(b.pls.coef[0], 2.5, 1e-8);
  close(b.pls.coef[1], 2.5, 1e-8);
  assert.deepEqual(
    b.predictions.map((v) => Number(v.toFixed(6))),
    [11.5, 11.5, 12.5, 12.5],
  );
  close(b.rmse, Math.SQRT1_2, 1e-10);
  close(b.bias, 0, 1e-10);
  // PCA 本身不知道 y，因此方案 A/B 的 PC1、PC2 相同。
  close(a.pca.explained[0], b.pca.explained[0], 1e-12);
  close(a.pca.loadings[0][0], b.pca.loadings[0][0], 1e-12);
  // 连续混合系数：0 和 1 分别回到 A/B，中间应介于两者之间。
  assert.deepEqual(api.plsAnalysisMix(0).pls.w, api.plsAnalysis("A").pls.w);
  assert.deepEqual(api.plsAnalysisMix(1).pls.w, api.plsAnalysis("B").pls.w);
  const half = api.plsAnalysisMix(0.5);
  assert.ok(half.pls.w[0] > 0.707 && half.pls.w[1] > -0.707 && half.pls.w[1] < 0.707);
  assert.ok(half.rmse > a.rmse && half.rmse < b.rmse);
});

test("T²/Q 实验：三种样品的象限判定与动作反馈", () => {
  const normal = api.domainPoint("normal");
  const extreme = api.domainPoint("extreme_score");
  const shape = api.domainPoint("new_shape");
  const both = api.domainPoint("both");
  assert.equal(normal.T2_flag || normal.Q_flag, false);
  assert.equal(extreme.T2_flag, true);
  assert.equal(extreme.Q_flag, false);
  assert.equal(shape.T2_flag, false);
  assert.equal(shape.Q_flag, true);
  assert.equal(both.T2_flag, true);
  assert.equal(both.Q_flag, true);
  assert.equal(api.domainActionCheck("extreme_score", "report")[0], "warning");
  assert.equal(api.domainActionCheck("new_shape", "recheck")[0], "success");
  assert.equal(api.domainActionCheck("both", "remove")[0], "warning");
  assert.equal(api.domainActionCheck("normal", "remove")[0], "warning");
  const t1 = api.data.domain.t1;
  assert.equal(t1.original.T2, 0.1875);
  assert.equal(t1.original.Q, 0.0002);
  assert.equal(t1.opposite.Q, 0);
  assert.equal(t1.opposite.PLS_error_pp, 0.5);
});

test("置换实验：观察误差位于 199 次置换零分布的左侧", () => {
  const data = api.data.permutation;
  const observed = api.cvRmse(data, data.samples.map((s) => s.y));
  close(observed, 0.043086, 1e-5);
  const values = api.runPermutations(data, 199, 20261224);
  assert.equal(values.length, 199);
  assert.ok(values.every(Number.isFinite));
  const stats = api.permutationStats(values, observed);
  assert.equal(stats.n, 199);
  assert.ok(stats.p < 0.02, `p=${stats.p}`);
  assert.ok(stats.mean > observed * 5);
  // 使用相同种子可复现。
  assert.deepEqual(values, api.runPermutations(data, 199, 20261224));
  // 标签噪声滑块使用的噪声向量存在，并可改变观察 RMSE。
  const noisy = data.samples.map((s) => s.y + 0.5 * s.noise);
  const noisyObserved = api.cvRmse(data, noisy);
  assert.ok(noisyObserved > observed * 2);
  const noisyNull = api.runPermutations(data, 50, 20261224, noisy);
  assert.equal(noisyNull.length, 50);
  assert.ok(noisyNull.every(Number.isFinite));
});

test("PCA 诊断实验：PC1 跟日期、PC2 跟蛋白，载荷形状与数据一致", () => {
  const summary = api.pcaSummary(api.data.pca);
  assert.ok(summary.explained[0] > 0.99);
  assert.ok(summary.explained[1] < 0.01);
  assert.ok(summary.pc1Date > 0.99);
  assert.ok(summary.pc1Y < 0.1);
  assert.ok(summary.pc2Y > 0.9);
  const pc2 = api.data.pca.loadings.pc2;
  assert.equal(pc2.indexOf(Math.max(...pc2)), 2); // 第 3 个通道是窄峰峰顶
  assert.ok(pc2[3] > 0);
  assert.ok(pc2[0] < 0.1);
  // 背景强度滑块：s=0 时 PC1 与蛋白相关，s=1 时 PC1 与日期相关。
  const low = api.pcaSummary(api.pcaView(0));
  const high = api.pcaSummary(api.pcaView(1));
  assert.ok(Math.abs(low.pc1Y) > 0.9);
  assert.ok(low.explained[0] < 0.95);
  assert.ok(Math.abs(high.pc1Date) > 0.99);
  assert.ok(high.explained[0] > 0.99);
});

test("五个互动挂载入口都能生成可用 HTML（无 DOM 的冒烟测试）", () => {
  for (const [name, render] of Object.entries(api.labs)) {
    const root = {
      innerHTML: "",
      listeners: {},
      addEventListener(type, fn) { this.listeners[type] = fn; },
      querySelector(selector) {
        if (!this.nodes) this.nodes = {};
        if (!this.nodes[selector]) this.nodes[selector] = { innerHTML: "", value: "", textContent: "" };
        return this.nodes[selector];
      },
      setAttribute() {},
      getAttribute() {},
    };
    assert.doesNotThrow(() => render(root), name);
    assert.ok(root.innerHTML.includes("g03x-lab"), name);
    const live = root.nodes && root.nodes["[data-live]"] ? root.nodes["[data-live]"].innerHTML : "";
    assert.ok(root.innerHTML.length + live.length > 1000, name);
    assert.ok(root.listeners.click || root.listeners.change, name + " should listen");
  }
});

test("改变下拉框、切换按钮和重置按钮都会重绘而不抛错", () => {
  const makeRoot = () => ({
    innerHTML: "",
    listeners: {},
    addEventListener(type, fn) { this.listeners[type] = fn; },
    querySelector(selector) {
      if (!this.nodes) this.nodes = {};
      if (!this.nodes[selector]) this.nodes[selector] = { innerHTML: "", value: "", textContent: "" };
      return this.nodes[selector];
    },
    setAttribute() {},
    getAttribute() {},
  });
  const event = (action, value) => {
    const target = {
      value,
      getAttribute(name) {
        if (name === "data-action") return action;
        if (name === "data-value") return value;
        return null;
      },
      matches() { return false; },
      closest() { return target; },
    };
    return { target };
  };
  const run = (name, steps) => {
    const root = makeRoot();
    api.labs[name](root);
    for (const [type, action, value] of steps) {
      assert.ok(root.listeners[type], `${name} has no ${type} listener`);
      root.listeners[type](event(action, value));
      assert.ok(root.innerHTML.includes("g03x-lab"), `${name}/${action}`);
    }
  };
  run("ch03-extra-batch", [
    ["change", "batch-model", "PCR"],
    ["input", "batch-A", "3"],
    ["change", "batch-A", "2"],
    ["change", "batch-mode", "random"],
    ["change", "batch-decision", "deploy"],
    ["click", "batch-reset", null],
  ]);
  run("ch03-extra-pls", [
    ["click", "pls-preset", "1"],
    ["input", "pls-mix", "0.5"],
    ["change", "pls-deploy", "report"],
    ["change", "pls-next", "samples"],
    ["click", "pls-reset", null],
  ]);
  run("ch03-extra-domain", [
    ["click", "domain-select", "new_shape"],
    ["change", "domain-action", "recheck"],
    ["input", "domain-t1v", "0.01"],
    ["change", "domain-t1answer", "no"],
    ["click", "domain-reset", null],
  ]);
  run("ch03-extra-permutation", [
    ["input", "perm-noise", "0.5"],
    ["click", "perm-add", null],
    ["change", "perm-conclusion", "verify"],
    ["change", "perm-next", "external"],
    ["click", "perm-reset", null],
  ]);
  run("ch03-extra-pcadiag", [
    ["input", "pca-bg", "0.05"],
    ["click", "pca-color", "protein"],
    ["click", "pca-view", "loadings"],
    ["change", "pca-guess", "background"],
    ["change", "pca-threshold", "pc1"],
    ["click", "pca-reset", null],
  ]);
});
