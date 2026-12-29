/*
 * 第 3 章额外互动实验（G03）
 *
 * 五个实验：
 *   ch03-extra-batch       随机划分 vs 按批次留出
 *   ch03-extra-pls         同一批 X，换标签后 PLS 的方向
 *   ch03-extra-domain      T² / Q 四象限与维护后的复核
 *   ch03-extra-permutation 打乱标签的置换检验
 *   ch03-extra-pcadiag     PC1 是蛋白还是仪器漂移？
 *
 * 全部为合成教学数据。组件不采集姓名、学号或答案。
 */
(function (root) {
  'use strict';

  var DATA = (typeof module === 'object' && module.exports)
    ? require('./ch03-extra-data.js')
    : root.IAC_CH03_EXTRA_DATA;

  if (!DATA) {
    if (root.console) root.console.error('ch03-extra-labs.js 需要先加载 ch03-extra-data.js');
  }

  var STORAGE = 'iac-ch03-extra-v1:';

  function esc(value) {
    return String(value).replace(/[&<>"']/g, function (ch) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[ch];
    });
  }

  function fmt(value, digits) {
    var v = Number(value);
    if (!Number.isFinite(v)) return '—';
    return v.toFixed(digits === undefined ? 2 : digits);
  }

  function fmtSigned(value, digits) {
    var v = Number(value);
    if (!Number.isFinite(v)) return '—';
    return (v > 0 ? '+' : '') + v.toFixed(digits === undefined ? 2 : digits);
  }

  function fmtSci(value, digits) {
    var v = Number(value);
    if (!Number.isFinite(v)) return '—';
    return (Math.abs(v) < 1e-6 && v !== 0) ? v.toExponential(1) : v.toFixed(digits === undefined ? 4 : digits);
  }

  function fmtPct(value, digits) {
    return (Number(value) * 100).toFixed(digits === undefined ? 2 : digits) + '%';
  }

  function loadState(key, fallback) {
    try {
      var raw = root.localStorage.getItem(STORAGE + key);
      return raw ? Object.assign({}, fallback, JSON.parse(raw)) : Object.assign({}, fallback);
    } catch (error) {
      return Object.assign({}, fallback);
    }
  }

  function saveState(key, state) {
    try {
      root.localStorage.setItem(STORAGE + key, JSON.stringify(state));
    } catch (error) {
      // 无痕模式或禁用存储时，实验仍可在当前页面进行。
    }
  }

  function clearState(key) {
    try {
      root.localStorage.removeItem(STORAGE + key);
    } catch (error) {
      // 忽略。
    }
  }

  function predictionField(state) {
    return '<label class="g03x-predict">先写下你的预测（不会自动判分）'
      + '<textarea data-prediction rows="2" placeholder="改变选项前，先猜一猜会看到什么，并说明理由。">'
      + esc(state.prediction || '') + '</textarea></label>';
  }

  function resetButton(action) {
    return '<button type="button" class="g03x-btn g03x-btn--quiet" data-action="' + action + '">重置本实验</button>';
  }

  function optionButtons(name, options, current) {
    return options.map(function (option) {
      return '<button type="button" class="g03x-toggle' + (current === option[0] ? ' is-active' : '')
        + '" data-action="' + name + '" data-value="' + option[0] + '" aria-pressed="'
        + (current === option[0]) + '">' + esc(option[1]) + '</button>';
    }).join('');
  }

  function selectField(label, action, options, current) {
    return '<label class="g03x-field">' + esc(label)
      + '<select data-action="' + action + '">'
      + options.map(function (option) {
        return '<option value="' + esc(option[0]) + '"' + (String(current) === String(option[0]) ? ' selected' : '') + '>'
          + esc(option[1]) + '</option>';
      }).join('')
      + '</select></label>';
  }

  function rangeField(label, id, action, min, max, step, value, outputText, help) {
    return '<label class="g03x-field g03x-range-field" for="' + esc(id) + '">'
      + esc(label) + ' <output data-output="' + esc(action) + '">' + esc(outputText) + '</output>'
      + '<input id="' + esc(id) + '" type="range" min="' + min + '" max="' + max + '" step="' + step
      + '" value="' + esc(value) + '" data-action="' + esc(action) + '">'
      + (help ? '<span class="g03x-small">' + esc(help) + '</span>' : '')
      + '</label>';
  }

  function setOutput(root, action, text) {
    var output = root.querySelector('[data-output="' + action + '"]');
    if (output) output.textContent = text;
  }

  function feedback(kind, title, body) {
    if (!title) return '';
    return '<div class="g03x-feedback g03x-feedback--' + kind + '" role="status" aria-live="polite"><strong>'
      + esc(title) + '</strong><p>' + esc(body) + '</p></div>';
  }

  function details(summary, body) {
    return '<details class="g03x-details"><summary>' + esc(summary) + '</summary><div>' + body + '</div></details>';
  }

  /* ------------------------------------------------------------------ */
  /* 1. 随机划分 vs 按批次留出                                          */
  /* ------------------------------------------------------------------ */

  function batchMetric(model, mode, A) {
    var rows = DATA.batch.models[model][mode];
    return rows.filter(function (row) { return Number(row.A) === Number(A); })[0] || null;
  }

  function batchChart(model, state) {
    var m = DATA.batch.models[model];
    var pad = { l: 52, r: 18, t: 28, b: 34 };
    var width = 560, height = 240;
    var max = Math.max.apply(null, m.group.map(function (d) { return d.rmse; })
      .concat(m.random.map(function (d) { return d.rmse; })));
    var yMax = max * 1.12 || 1;
    function X(a) { return pad.l + (a - 1) / 4 * (width - pad.l - pad.r); }
    function Y(v) { return height - pad.b - v / yMax * (height - pad.t - pad.b); }
    function line(key, color) {
      return m[key].map(function (row, i) {
        return (i ? 'L' : 'M') + X(row.A).toFixed(1) + ' ' + Y(row.rmse).toFixed(1);
      }).join(' ');
    }
    var grid = [0, 0.5, 1].map(function (ratio) {
      var y = Y(yMax * ratio);
      return '<line x1="' + pad.l + '" x2="' + (width - pad.r) + '" y1="' + y.toFixed(1)
        + '" y2="' + y.toFixed(1) + '" class="g03x-grid"/>'
        + '<text x="' + (pad.l - 8) + '" y="' + (y + 4).toFixed(1)
        + '" text-anchor="end" class="g03x-axis">' + fmt(yMax * ratio, 2) + '</text>';
    }).join('');
    var xs = m.group.map(function (row) {
      return '<text x="' + X(row.A).toFixed(1) + '" y="' + (height - 14)
        + '" text-anchor="middle" class="g03x-axis">' + row.A + '</text>';
    }).join('');
    var points = ['group', 'random'].map(function (key) {
      var color = key === 'group' ? '#175d9b' : '#b95a20';
      return m[key].map(function (row) {
        var selected = Number(row.A) === Number(state.A);
        return '<circle cx="' + X(row.A).toFixed(1) + '" cy="' + Y(row.rmse).toFixed(1)
          + '" r="' + (selected ? 5.2 : 3.2) + '" fill="' + color + '"/>';
      }).join('');
    }).join('');
    return '<svg class="g03x-chart" viewBox="0 0 ' + width + ' ' + height + '" role="img" aria-label="潜变量数与验证 RMSE 的关系">'
      + '<rect x="0" y="0" width="' + width + '" height="' + height + '" class="g03x-plot-bg"/>'
      + '<text x="' + pad.l + '" y="17" class="g03x-axis">RMSE / 百分点</text>'
      + grid + xs
      + '<path d="' + line('group') + '" fill="none" stroke="#175d9b" stroke-width="2.2"/>'
      + '<path d="' + line('random') + '" fill="none" stroke="#b95a20" stroke-width="2.2"/>'
      + points
      + '<text x="' + (width - 185) + '" y="17" class="g03x-axis">— 按批次留出（蓝）  — 随机5折（橙）</text>'
      + '</svg>';
  }

  function renderBatch(root) {
    var key = 'batch';
    var initial = { model: 'PLS', A: '2', mode: 'group', decision: '', prediction: '' };
    var state = loadState(key, initial);

    function liveHtml() {
      var metric = batchMetric(state.model, state.mode, state.A);
      var nested = DATA.batch.models[state.model].nested;
      var leaks = state.mode === 'random'
        ? fmtPct(DATA.batch.random_leak_fraction, 0)
        : '0%';
      var feedbackHtml = '';
      if (state.decision) {
        if (state.decision === 'deploy') {
          feedbackHtml = feedback('warning', '先别直接上线',
            '随机划分时，验证集中的样品几乎都来自训练集里已经出现过的批次；这里随机划分的 100% 验证样品共享批次。误差看起来略低，不能说明新批次可用。');
        } else {
          feedbackHtml = feedback('success', '方向正确：先把“未来新批次”放进验证设计',
            '按批次留出时同批共享为 0%，并且选 A 要放在外层训练折内部完成。随机折与分组折的误差在这里相差不大，恰恰说明不能只看一个数字，要看验证单位是否模拟了未来使用。');
        }
      }
      var rows = DATA.batch.models[state.model].group.map(function (g, i) {
        var r = DATA.batch.models[state.model].random[i];
        var active = Number(g.A) === Number(state.A) ? ' class="is-active"' : '';
        return '<tr' + active + '><td>' + g.A + '</td><td>' + fmt(g.rmse, 4) + '</td><td>'
          + fmt(r.rmse, 4) + '</td></tr>';
      }).join('');
      var nestedRows = nested.rows.map(function (row) {
        return '<tr><td>' + row.batch + '</td><td>' + row.A + '</td><td>' + fmt(row.rmse, 4) + '</td></tr>';
      }).join('');
      return '<div class="g03x-controls">'
        + selectField('模型', 'batch-model', [['PLS', 'PLS'], ['PCR', 'PCR']], state.model)
        + selectField('验证方式', 'batch-mode', [['group', '按批次留出（每次留一整批）'], ['random', '随机 5 折']], state.mode)
        + '</div>'
        + '<div class="g03x-grid-2"><div>' + batchChart(state.model, state) + '</div>'
        + '<div class="g03x-side">'
        + '<div class="g03x-metrics"><div><span>当前 ' + esc(state.model) + '(' + esc(state.A) + ') ' + (state.mode === 'group' ? '按批留出' : '随机 5 折') + '</span>'
        + '<strong>' + fmt(metric.rmse, 4) + ' pp</strong></div>'
        + '<div><span>Bias</span><strong>' + fmtSigned(metric.bias, 4) + ' pp</strong></div>'
        + '<div><span>验证集中同批样品占比</span><strong>' + leaks + '</strong></div>'
        + '<div><span>验证单位</span><strong>' + (state.mode === 'group' ? '整批留出' : '样品随机') + '</strong></div></div>'
        + '<table class="g03x-table"><caption>各 A 的 RMSE（百分点）</caption><thead><tr><th>A</th><th>按批留出</th><th>随机5折</th></tr></thead><tbody>'
        + rows + '</tbody></table></div></div>'
        + '<div class="g03x-controls">'
        + selectField('上线决定', 'batch-decision', [['', '请选择'], ['deploy', '可直接上线'], ['new_batch', '先用全新批次验证'], ['more_batches', '还需要更多独立批次']], state.decision)
        + '</div>' + feedbackHtml
        + '<div class="g03x-note"><strong>内层选 A 后再做外层验证（' + esc(state.model) + '）：</strong>'
        + '外层 6 批各自的 RMSE 均值约 <strong>' + fmt(nested.rmse, 4) + ' pp</strong>，'
        + '内层选出的 A 依次为 ' + nested.rows.map(function (r) { return r.A; }).join('、') + '。'
        + '<details class="g03x-details"><summary>查看每折结果</summary><table class="g03x-table"><thead><tr><th>外层留出批</th><th>内层选 A</th><th>RMSE / pp</th></tr></thead><tbody>'
        + nestedRows + '</tbody></table></details></div>'
        + resetButton('batch-reset');
    }

    function draw() {
      root.innerHTML = '<div class="g03x-lab">'
        + '<header class="g03x-head"><p class="g03x-kicker">互动实验 1 · 3.2.3 / 3.5.4 / 3.7.1</p>'
        + '<h4 id="g03x-batch-title">下一批还能用吗？</h4>'
        + '<p>你是工厂近红外模型维护员。现有 6 个批次、每批 16 份小麦粉，每份扫描 2 次。上级问：这批数据建出的模型，能不能直接用到下一批？</p></header>'
        + predictionField(state)
        + '<div class="g03x-brief"><strong>数据背景</strong>：6 批 × 16 份 × 8 个通道，每份扫描 2 次取均值；全部为合成教学数据。'
        + ' <span class="g03x-chip">同批样品共享制样/仪器背景</span></div>'
        + rangeField('潜变量数 A（1–5）', 'g03x-batch-a', 'batch-A', 1, 5, 1, state.A,
          'A = ' + state.A, '左右拖动改变潜变量数，观察 RMSE、Bias 和图表高亮怎样变化。')
        + '<div data-live></div>'
        + details('对照本节推理', '<p>随机划分的验证样品大多与训练样品同批；同批样品共享制样和仪器条件。'
          + '按批次留出才模拟“下一批”的未知条件。若还要选择潜变量数 A，必须在每次外层训练折内部再选（嵌套），'
          + '否则外层测试批已经参与了模型选择。这里随机与分组 RMSE 差别不大，是因为这个合成数据的批次效应并不强；'
          + '但验证样品 100% 共享批次这一事实，足以使随机折的分母失去“新批次”的含义。</p>')
        + '</div>';
      update();
    }

    function update() {
      var live = root.querySelector('[data-live]');
      if (live) live.innerHTML = liveHtml();
    }

    root.addEventListener('change', function (event) {
      var target = event.target;
      var action = target && target.getAttribute('data-action');
      if (!action) return;
      if (action === 'batch-model') state.model = target.value;
      else if (action === 'batch-A') state.A = target.value;
      else if (action === 'batch-mode') state.mode = target.value;
      else if (action === 'batch-decision') state.decision = target.value;
      else return;
      if (action === 'batch-A') setOutput(root, 'batch-A', 'A = ' + state.A);
      saveState(key, state);
      update();
    });
    root.addEventListener('input', function (event) {
      var target = event.target;
      if (target && target.getAttribute('data-action') === 'batch-A') {
        state.A = target.value;
        setOutput(root, 'batch-A', 'A = ' + state.A);
        saveState(key, state);
        update();
      } else if (target && target.matches('[data-prediction]')) {
        state.prediction = target.value;
        saveState(key, state);
      }
    });
    root.addEventListener('click', function (event) {
      var button = event.target.closest('[data-action]');
      if (!button) return;
      if (button.getAttribute('data-action') === 'batch-reset') {
        clearState(key);
        state = Object.assign({}, initial);
        draw();
      }
    });
    draw();
  }

  /* ------------------------------------------------------------------ */
  /* 2. 同一批 X，换标签后的 PLS 方向                                    */
  /* ------------------------------------------------------------------ */

  var PLS_X = [[0.18, 0.22], [0.22, 0.18], [0.58, 0.62], [0.62, 0.58]];
  var PLS_TEST_X = [[0.29, 0.31], [0.31, 0.29], [0.49, 0.51], [0.51, 0.49]];
  var PLS_TEST_Y = [11.5, 12.5, 11.5, 12.5];
  var PLS_LABELS = {
    A: { name: '方案 A：按通道差分配标签', y: [11, 13, 11, 13] },
    B: { name: '方案 B：按共同背景分配标签', y: [11, 11, 13, 13] }
  };

  function meanRows(rows) {
    return rows[0].map(function (_, j) {
      return rows.reduce(function (sum, row) { return sum + row[j]; }, 0) / rows.length;
    });
  }

  function centerRows(rows, means) {
    return rows.map(function (row) { return row.map(function (v, j) { return v - means[j]; }); });
  }

  function eigen2(matrix) {
    var a = matrix[0][0], b = matrix[0][1], d = matrix[1][1];
    var tr = a + d;
    var disc = Math.sqrt(Math.max(0, (a - d) * (a - d) + 4 * b * b));
    var l1 = (tr + disc) / 2;
    var l2 = (tr - disc) / 2;
    var v1 = [b, l1 - a];
    if (Math.hypot(v1[0], v1[1]) < 1e-12) v1 = [1, 0];
    var n1 = Math.hypot(v1[0], v1[1]);
    v1 = [v1[0] / n1, v1[1] / n1];
    if (v1[0] + v1[1] < 0) v1 = [-v1[0], -v1[1]];
    var v2 = [v1[1], -v1[0]];
    if (v2[0] < 0) v2 = [-v2[0], -v2[1]];
    return [{ value: l1, vector: v1 }, { value: l2, vector: v2 }];
  }

  function pcaTwo(rows) {
    var mean = meanRows(rows);
    var xc = centerRows(rows, mean);
    var cov = [[0, 0], [0, 0]];
    xc.forEach(function (row) {
      for (var i = 0; i < 2; i += 1) for (var j = 0; j < 2; j += 1) cov[i][j] += row[i] * row[j];
    });
    var eig = eigen2(cov);
    var total = eig[0].value + eig[1].value;
    return {
      mean: mean,
      loadings: [eig[0].vector, eig[1].vector],
      explained: [eig[0].value / total, eig[1].value / total],
      scores: xc.map(function (row) {
        return [row[0] * eig[0].vector[0] + row[1] * eig[0].vector[1],
          row[0] * eig[1].vector[0] + row[1] * eig[1].vector[1]];
      })
    };
  }

  function plsOne(rows, y) {
    var xMean = meanRows(rows);
    var yMean = y.reduce(function (s, v) { return s + v; }, 0) / y.length;
    var xc = centerRows(rows, xMean);
    var yc = y.map(function (v) { return v - yMean; });
    var w = [0, 0];
    xc.forEach(function (row, i) { w[0] += row[0] * yc[i]; w[1] += row[1] * yc[i]; });
    var norm = Math.hypot(w[0], w[1]) || 1;
    w = [w[0] / norm, w[1] / norm];
    var t = xc.map(function (row) { return row[0] * w[0] + row[1] * w[1]; });
    var tt = t.reduce(function (s, v) { return s + v * v; }, 0) || 1;
    var q = yc.reduce(function (s, v, i) { return s + v * t[i]; }, 0) / tt;
    var coef = [w[0] * q, w[1] * q];
    var intercept = yMean - (xMean[0] * coef[0] + xMean[1] * coef[1]);
    return { w: w, q: q, coef: coef, intercept: intercept, meanX: xMean, meanY: yMean, t: t };
  }

  function plsAnalysisForY(y, label) {
    var pca = pcaTwo(PLS_X);
    var pls = plsOne(PLS_X, y);
    var pred = PLS_TEST_X.map(function (row) { return pls.intercept + row[0] * pls.coef[0] + row[1] * pls.coef[1]; });
    var err = pred.map(function (v, i) { return v - PLS_TEST_Y[i]; });
    var rmse = Math.sqrt(err.reduce(function (s, v) { return s + v * v; }, 0) / err.length);
    var bias = err.reduce(function (s, v) { return s + v; }, 0) / err.length;
    return { label: label, y: y, pca: pca, pls: pls, predictions: pred, errors: err, rmse: rmse, bias: bias };
  }

  function plsAnalysis(scheme) {
    var label = PLS_LABELS[scheme] || PLS_LABELS.A;
    var result = plsAnalysisForY(label.y, label);
    result.scheme = scheme;
    return result;
  }

  function plsAnalysisMix(mix) {
    var m = Math.max(0, Math.min(1, Number(mix)));
    if (!Number.isFinite(m)) m = 0;
    var a = PLS_LABELS.A.y;
    var b = PLS_LABELS.B.y;
    var y = a.map(function (v, i) { return v * (1 - m) + b[i] * m; });
    var label;
    if (m <= 1e-9) label = { name: '方案 A：按通道差分配标签', y: y };
    else if (m >= 1 - 1e-9) label = { name: '方案 B：按共同背景分配标签', y: y };
    else label = { name: '标签混合 α = ' + fmt(m, 2) + '（0=A，1=B）', y: y };
    var result = plsAnalysisForY(y, label);
    result.mix = m;
    return result;
  }

  function renderPls(root) {
    var key = 'pls';
    var initial = { mix: 0, deploy: '', next: '', prediction: '' };
    var state = loadState(key, initial);
    if (state.mix === undefined) state.mix = state.scheme === 'B' ? 1 : 0;
    state.mix = Math.max(0, Math.min(1, Number(state.mix) || 0));

    function liveHtml() {
      var analysis = plsAnalysisMix(state.mix);
      var pca = analysis.pca;
      var label = analysis.label;
      var formula = 'ŷ = ' + fmt(analysis.pls.intercept, 2)
        + (analysis.pls.coef[0] >= 0 ? ' + ' : ' − ') + fmt(Math.abs(analysis.pls.coef[0]), 2) + '·x₁'
        + (analysis.pls.coef[1] >= 0 ? ' + ' : ' − ') + fmt(Math.abs(analysis.pls.coef[1]), 2) + '·x₂';
      var presetCurrent = state.mix <= 0.001 ? '0' : state.mix >= 0.999 ? '1' : '';
      var testRows = PLS_TEST_X.map(function (row, i) {
        return '<tr><td>T' + (i + 1) + '</td><td>' + fmt(row[0], 2) + '</td><td>' + fmt(row[1], 2)
          + '</td><td>' + fmt(PLS_TEST_Y[i], 1) + '</td><td>' + fmt(analysis.predictions[i], 2)
          + '</td><td>' + fmtSigned(analysis.errors[i], 2) + '</td></tr>';
      }).join('');
      var calRows = PLS_X.map(function (row, i) {
        return '<tr><td>S' + (i + 1) + '</td><td>' + fmt(row[0], 2) + '</td><td>' + fmt(row[1], 2)
          + '</td><td>' + fmt(label.y[i], 2) + '</td></tr>';
      }).join('');
      var deployFeedback = '';
      if (state.deploy) {
        if (state.deploy === 'report') {
          deployFeedback = feedback('warning', '不能直接用训练误差下结论',
            '当前标签混合 α = ' + fmt(state.mix, 2) + '；α 越大，标签越与共同背景绑定，换到新产地或新批次时可能失效。需用独立新样品验证。');
        } else if (state.deploy === 'verify') {
          deployFeedback = feedback('success', '先独立验证是对的',
            state.mix >= 0.75
              ? '当 α 接近 1 时，训练集里的蛋白标签与共同背景高度对齐，模型可能学到年份/仪器背景；必须重新设计独立变化的样品。'
              : state.mix <= 0.25
                ? 'α 接近 0 时，这个合成算例的测试误差可以很小，但只有 4 份校准样品；仍需独立的新产地或新批次验证。'
                : 'α 处于 0 与 1 之间：PLS 权重正在从通道差方向转向共同背景方向；先补独立样品并检查新批次上的误差。');
        } else {
          deployFeedback = feedback('warning', '换更复杂的模型不能替代独立证据',
            '样本量小、标签可能混杂时，换成神经网络仍然是在学习同一个混合相关的结构。先补独立变化的样品。');
        }
      }
      var nextFeedback = '';
      if (state.next) {
        nextFeedback = state.next === 'samples'
          ? feedback('success', '正确：要让目标与背景独立变化',
            '增加“同背景不同蛋白、同蛋白不同背景”的样品，才能检验模型是否真的使用通道差，而不是共同背景。')
          : state.next === 'rescan'
            ? feedback('warning', '重复扫描解决不了这个问题',
              '重复扫描主要降低仪器随机噪声；它不能让标签与背景脱钩，也不能替代独立样品变化。')
            : feedback('warning', '换模型仍会面对同一个混杂结构',
              '如果在训练集里蛋白含量始终跟着共同背景一起变，复杂模型也可能利用它。');
      }
      return '<div class="g03x-controls">'
        + optionButtons('pls-preset', [['0', '方案 A：按通道差分配'], ['1', '方案 B：按共同背景分配']], presetCurrent)
        + '</div>'
        + '<div class="g03x-grid-2">'
        + '<div><table class="g03x-table"><caption>' + esc(label.name) + '</caption><thead><tr><th>样品</th><th>x₁</th><th>x₂</th><th>y</th></tr></thead><tbody>' + calRows + '</tbody></table>'
        + '<div class="g03x-vector"><span>PC1 载荷：(' + fmt(pca.loadings[0][0], 3) + ', ' + fmt(pca.loadings[0][1], 3) + ')；解释 ' + fmtPct(pca.explained[0], 2)
        + '</span><span>PC2 载荷：(' + fmt(pca.loadings[1][0], 3) + ', ' + fmt(pca.loadings[1][1], 3) + ')；解释 ' + fmtPct(pca.explained[1], 2) + '</span>'
        + '<span><strong>PLS 权重 w：</strong>(' + fmt(analysis.pls.w[0], 3) + ', ' + fmt(analysis.pls.w[1], 3)
        + ')；回归式：' + esc(formula) + '</span></div></div>'
        + '<div><table class="g03x-table"><caption>测试集（蛋白参考值与背景交叉）</caption><thead><tr><th>样品</th><th>x₁</th><th>x₂</th><th>参考</th><th>预测</th><th>误差</th></tr></thead><tbody>'
        + testRows + '</tbody></table>'
        + '<div class="g03x-metrics"><div><span>RMSEP</span><strong>' + fmt(analysis.rmse, 3) + ' pp</strong></div>'
        + '<div><span>Bias</span><strong>' + fmtSigned(analysis.bias, 3) + ' pp</strong></div></div></div></div>'
        + '<div class="g03x-controls">'
        + selectField('这四份样品来自同一产地/年份，能直接报告新产地吗？', 'pls-deploy', [['', '请选择'], ['report', '能，训练和测试误差已经够好'], ['verify', '不能，必须用独立新样品验证'], ['bigger', '不能，换一个更复杂的模型就行']], state.deploy)
        + selectField('如果标签可能被年份/背景混杂，下一步应先做什么？', 'pls-next', [['', '请选择'], ['samples', '增加同背景不同蛋白、同蛋白不同背景的样品'], ['rescan', '对同一批样品重复扫描更多次'], ['complex', '直接换神经网络']], state.next)
        + '</div>' + deployFeedback + nextFeedback + resetButton('pls-reset');
    }

    function draw() {
      root.innerHTML = '<div class="g03x-lab">'
        + '<header class="g03x-head"><p class="g03x-kicker">互动实验 2 · 3.5.2 / 3.5.3 / 3.1.3</p>'
        + '<h4 id="g03x-pls-title">标签一变，PLS 找到的方向也变了</h4>'
        + '<p>同一批 4 份两通道校准样品，读数完全不变；只改变蛋白标签的分配方案。先预测 PLS 会看中哪个方向，再检查测试集。</p></header>'
        + predictionField(state)
        + rangeField('标签混合系数 α（0=方案 A，1=方案 B）', 'g03x-pls-mix', 'pls-mix', 0, 1, 0.01, state.mix,
          'α = ' + fmt(state.mix, 2), '拖动观察 PLS 权重、回归式与测试误差怎样变化；0 和 1 是原来的两个标签方案。')
        + '<div data-live></div>'
        + details('对照本节推理', '<p>方案 A 的标签只跟通道差有关：X 中心化后 <strong>Xᵀy = (0.08, −0.08)</strong>，所以 PLS 首方向 w = (1, −1)/√2，得到 ŷ = 12 + 25(x₁ − x₂)。'
          + '方案 B 的标签与共同背景对齐，PLS 选中的是 (1, 1)/√2 共同背景方向；训练集上它仍能拟合标签，但新测试集中背景与蛋白不再一致，误差变大。</p>'
          + '<p>拖动 α 时，标签从方案 A 连续过渡到方案 B，PLS 权重和测试误差也随之变化。这不是说“PLS 一定不好”，而是：监督方法会抓住和 y 协变的方向，不管那个方向是否代表目标化合物。</p>')
        + '</div>';
      update();
    }

    function update() {
      var live = root.querySelector('[data-live]');
      if (live) live.innerHTML = liveHtml();
    }

    root.addEventListener('change', function (event) {
      var target = event.target;
      var action = target && target.getAttribute('data-action');
      if (!action) return;
      if (action === 'pls-deploy') state.deploy = target.value;
      else if (action === 'pls-next') state.next = target.value;
      else if (action === 'pls-mix') {
        state.mix = Math.max(0, Math.min(1, Number(target.value) || 0));
        setOutput(root, 'pls-mix', 'α = ' + fmt(state.mix, 2));
      } else return;
      saveState(key, state);
      update();
    });
    root.addEventListener('click', function (event) {
      var button = event.target.closest('[data-action]');
      if (!button) return;
      var action = button.getAttribute('data-action');
      if (action === 'pls-preset') {
        state.mix = Number(button.getAttribute('data-value'));
        state.mix = Math.max(0, Math.min(1, state.mix));
        var slider = root.querySelector('[data-action="pls-mix"]');
        if (slider) slider.value = String(state.mix);
        setOutput(root, 'pls-mix', 'α = ' + fmt(state.mix, 2));
        saveState(key, state);
        update();
      } else if (action === 'pls-reset') {
        clearState(key);
        state = Object.assign({}, initial);
        draw();
      }
    });
    root.addEventListener('input', function (event) {
      var target = event.target;
      if (target && target.getAttribute('data-action') === 'pls-mix') {
        state.mix = Math.max(0, Math.min(1, Number(target.value) || 0));
        setOutput(root, 'pls-mix', 'α = ' + fmt(state.mix, 2));
        saveState(key, state);
        update();
      } else if (target && target.matches('[data-prediction]')) {
        state.prediction = target.value;
        saveState(key, state);
      }
    });
    draw();
  }

  /* ------------------------------------------------------------------ */
  /* 3. T² / Q 四象限与维护后的 T1                                       */
  /* ------------------------------------------------------------------ */

  var DOMAIN_ACTIONS = [
    ['', '请选择处理动作'],
    ['report', '直接报告'],
    ['recheck', '复测并查原始谱'],
    ['reference', '用参考法确认'],
    ['remove', '删除样品']
  ];

  function domainPoint(id) {
    return DATA.domain.points.filter(function (point) { return point.id === id; })[0] || null;
  }

  function domainActionCheck(pointId, action) {
    if (pointId === 'normal') {
      if (action === 'remove') return ['warning', '不要因为‘落在域内’就删除样品', '正常样品也在适用域内；删除它只会缩小你以后校验模型的样本。若它有明确录入或仪器错误再回查。'];
      if (action === 'report') return ['warning', '域内不等于可以省略参考法', 'T²/Q 只检查 X 是否在模型覆盖范围内；报告时仍要说明不确定度和质控样状态。'];
      return ['success', '先复测或用参考法核查是稳妥的', '域内样品也可能有标签或仪器问题，复核不是只给域外样品准备的。'];
    }
    if (pointId === 'extreme_score') {
      if (action === 'report') return ['warning', '高 T² 不能直接报告', '样品在已有变化方向上走得很远，可能是浓度极端、饱和或仪器漂移；先回查原始谱和实验条件。'];
      if (action === 'remove') return ['warning', '不能只因为 T² 高就删除', '它可能是真实的高浓度样品或新状态；删除前要定位原因。'];
      return ['success', '先核查原因是正确的', '高 T²、低 Q 表示在模型子空间内比较极端；应检查是否饱和、稀释倍数或仪器状态变化。'];
    }
    if (action === 'report') return ['warning', '高 Q 时不能直接报告', 'Q 高表示出现了模型没有表示的新峰或新轮廓；先检查原始谱、仪器和样品来源，必要时扩展模型。'];
    if (action === 'remove') return ['warning', '高 Q 不等于该删除', 'Q 高可能是样品真实含有新结构、新基质或仪器故障；应先回查并复测。'];
    return ['success', '先复测/核查是对的', '新轮廓或新峰需要额外测量和化学判断；不要用“模型没学过”当作样品无效的证据。'];
  }

  function domainChart(state) {
    var width = 560, height = 255;
    var pad = { l: 62, r: 24, t: 24, b: 38 };
    var points = DATA.domain.points;
    var threshold = DATA.domain.threshold;
    var xMax = Math.max(threshold.T2 * 1.8, Math.max.apply(null, points.map(function (p) { return p.T2; })) * 1.12);
    var yMax = Math.max(threshold.Q * 2.0, Math.max.apply(null, points.map(function (p) { return p.Q; })) * 1.15);
    function X(v) { return pad.l + v / xMax * (width - pad.l - pad.r); }
    function Y(v) { return height - pad.b - v / yMax * (height - pad.t - pad.b); }
    var grid = [0, 0.5, 1].map(function (r) {
      var y = Y(yMax * r), x = X(xMax * r);
      return '<line x1="' + pad.l + '" x2="' + (width - pad.r) + '" y1="' + y.toFixed(1) + '" y2="' + y.toFixed(1) + '" class="g03x-grid"/>'
        + '<line x1="' + x.toFixed(1) + '" x2="' + x.toFixed(1) + '" y1="' + pad.t + '" y2="' + (height - pad.b) + '" class="g03x-grid"/>';
    }).join('');
    var dots = points.map(function (p) {
      var selected = state.selected === p.id;
      var labelX = X(p.T2) + 10;
      var anchor = 'start';
      if (labelX > width - 150) {
        labelX = X(p.T2) - 10;
        anchor = 'end';
      }
      return '<circle cx="' + X(p.T2).toFixed(1) + '" cy="' + Y(p.Q).toFixed(1) + '" r="' + (selected ? 7 : 5)
        + '" fill="' + (p.T2_flag || p.Q_flag ? '#b95a20' : '#175d9b') + '" opacity="' + (selected ? '1' : '.84') + '">'
        + '<title>' + esc(p.label) + ': T²=' + fmt(p.T2, 3) + ', Q=' + fmtSci(p.Q) + '</title></circle>'
        + '<text x="' + labelX.toFixed(1) + '" y="' + (Y(p.Q) - 9).toFixed(1)
        + '" text-anchor="' + anchor + '" class="g03x-axis">' + esc(p.label) + '</text>';
    }).join('');
    return '<svg class="g03x-chart" viewBox="0 0 ' + width + ' ' + height + '" role="img" aria-label="T平方与Q残差四象限">'
      + '<rect x="0" y="0" width="' + width + '" height="' + height + '" class="g03x-plot-bg"/>' + grid
      + '<line x1="' + X(threshold.T2).toFixed(1) + '" x2="' + X(threshold.T2).toFixed(1) + '" y1="' + pad.t + '" y2="' + (height - pad.b) + '" class="g03x-threshold"/>'
      + '<line x1="' + pad.l + '" x2="' + (width - pad.r) + '" y1="' + Y(threshold.Q).toFixed(1) + '" y2="' + Y(threshold.Q).toFixed(1) + '" class="g03x-threshold"/>'
      + dots
      + '<text x="' + (width - 196) + '" y="16" class="g03x-axis">虚线：训练集 99% 经验分位（教学演示）</text>'
      + '<text x="' + (width / 2) + '" y="' + (height - 10) + '" text-anchor="middle" class="g03x-axis">T²</text>'
      + '<text x="18" y="' + (height / 2) + '" class="g03x-axis" transform="rotate(-90 18 ' + (height / 2) + ')">Q</text>'
      + '</svg>';
  }

  function renderDomain(root) {
    var key = 'domain';
    var initial = { selected: 'normal', actions: {}, t1v: 0, t1answer: '', prediction: '' };
    var state = loadState(key, initial);
    if (typeof state.t1v !== 'number') state.t1v = state.t1 === 'opposite' ? 0.01 : 0;
    if (!state.actions) state.actions = {};

    function t1Values(v) {
      var value = Math.max(0, Math.min(0.02, Number(v) || 0));
      return {
        v: value,
        prediction: 11.5 + 50 * value,
        T2: 0.1875,
        Q: Math.pow(-0.02 + 2 * value, 2) / 2,
        error: 50 * value
      };
    }

    function t1LiveHtml(v, answer) {
      var t1 = t1Values(v);
      var answerHtml = '';
      if (answer) {
        answerHtml = answer === 'no'
          ? feedback('success', '对：Q 只描述 X 的位置',
            '当前 v=' + fmt(t1.v, 4) + ' 时，T²=' + fmt(t1.T2, 4) + '，Q=' + fmtSci(t1.Q)
            + '，预测=' + fmt(t1.prediction, 2) + '%（参考 11.5%，误差 ' + fmtSigned(t1.error, 2)
            + ' pp）。Q 下降不代表预测更可信；还要看参考值和质控样。')
          : feedback('warning', 'Q 低不等于预测更可信',
            '当前 v=' + fmt(t1.v, 4) + ' 时，T²=' + fmt(t1.T2, 4) + '，Q=' + fmtSci(t1.Q)
            + '，预测误差 ' + fmtSigned(t1.error, 2) + ' pp。Q 只看光谱到模型子空间的距离，不检查标签关系。');
      }
      return '<div class="g03x-metrics"><div><span>预测（参考 11.5%）</span><strong>' + fmt(t1.prediction, 2)
        + '%</strong></div><div><span>T²</span><strong>' + fmt(t1.T2, 4) + '</strong></div>'
        + '<div><span>Q</span><strong>' + fmtSci(t1.Q) + '</strong></div>'
        + '<div><span>有符号误差</span><strong>' + fmtSigned(t1.error, 2) + ' pp</strong></div></div>'
        + selectField('维护后 Q 变化，预测是否更可信？', 'domain-t1answer',
          [['', '请选择'], ['no', '不能，要结合参考值和质控样'], ['yes', '能，Q 越低越可信']], answer)
        + answerHtml;
    }

    function updateT1() {
      var live = root.querySelector('[data-t1-live]');
      if (live) live.innerHTML = t1LiveHtml(state.t1v, state.t1answer);
    }

    function draw() {
      var point = domainPoint(state.selected);
      var action = state.actions[state.selected] || '';
      var actionFeedback = action ? (function () {
        var result = domainActionCheck(state.selected, action);
        return feedback(result[0], result[1], result[2]);
      }()) : '';
      var cards = DATA.domain.points.map(function (p) {
        var active = state.selected === p.id;
        return '<button type="button" class="g03x-sample-card' + (active ? ' is-active' : '')
          + (p.T2_flag || p.Q_flag ? ' is-flagged' : '') + '" data-action="domain-select" data-value="' + p.id
          + '" aria-pressed="' + active + '"><strong>' + esc(p.label) + '</strong>'
          + '<small>T²=' + fmt(p.T2, 3) + ' · Q=' + fmtSci(p.Q) + '</small></button>';
      }).join('');
      root.innerHTML = '<div class="g03x-lab">'
        + '<header class="g03x-head"><p class="g03x-kicker">互动实验 3 · 3.4.4 / 3.7.3 / 3.8</p>'
        + '<h4 id="g03x-domain-title">报警了，先报告还是先复测？</h4>'
        + '<p>蛋白模型用 PCA 只保留两个主成分监控光谱。先点击样品卡，判断它在 T²–Q 平面的位置，再选择处理动作。</p></header>'
        + predictionField(state)
        + '<div class="g03x-controls">' + cards + '</div>'
        + '<div class="g03x-grid-2"><div>' + domainChart(state) + '</div>'
        + '<div class="g03x-side">'
        + '<div class="g03x-metrics"><div><span>当前样品</span><strong>' + esc(point.label) + '</strong></div>'
        + '<div><span>T²（参考限 ' + fmt(DATA.domain.threshold.T2, 2) + '）</span><strong>' + fmt(point.T2, 4) + '</strong></div>'
        + '<div><span>Q（参考限 ' + fmtSci(DATA.domain.threshold.Q) + '）</span><strong>' + fmtSci(point.Q) + '</strong></div>'
        + '<div><span>判定</span><strong>' + ((point.T2_flag || point.Q_flag) ? '有统计量超阈值' : '两个统计量均在阈值内') + '</strong></div></div>'
        + selectField('你准备怎么处理这份样品？', 'domain-action', DOMAIN_ACTIONS, action)
        + actionFeedback + '</div></div>'
        + '<div class="g03x-note"><strong>注意：</strong>上面的阈值来自另一个 8 通道演示模型的 99% 经验分位，不是生产限值。'
        + '<details class="g03x-details"><summary>查看 T²/Q 的定义</summary><p>T² 是样品在保留主成分子空间内离中心的距离；Q 是样品到该子空间的正交距离平方，即该样品各变量重构残差的平方和。'
        + '高 T² 低 Q 可能是已知方向的极端，低 T² 高 Q 可能是模型外的新结构；两者都不应自动删除，而应先回查原始测量和实验条件。</p></details></div>'
        + '<section class="g03x-sub"><h5>另一个小例子：维护后的 T1，Q 变小但预测偏了</h5>'
        + '<p>四份小麦合成样品模型的 PC1 监控，与上面的 8 通道演示不是同一训练集，阈值不能混用。</p>'
        + rangeField('T1 反向偏移 v（第一通道 +v，第二通道 −v）', 'g03x-domain-t1v', 'domain-t1v',
          0, 0.02, 0.0002, state.t1v, 'v = ' + fmt(state.t1v, 4), '拖动观察 Q 与预测偏差怎样变化；T² 会变吗？')
        + '<div data-t1-live>' + t1LiveHtml(state.t1v, state.t1answer) + '</div></section>'
        + resetButton('domain-reset')
        + details('对照本节推理', '<p>T²/Q 是适用域的诊断工具，不是“样品质量评分”。它们不能自动判断一个预测是否正确，更不能代替参考值、质控样和原始谱检查。'
          + '本活动中的数值均来自合成教学数据。</p>')
        + '</div>';
    }

    root.addEventListener('click', function (event) {
      var button = event.target.closest('[data-action]');
      if (!button) return;
      var action = button.getAttribute('data-action');
      if (action === 'domain-select') {
        state.selected = button.getAttribute('data-value');
        saveState(key, state);
        draw();
      } else if (action === 'domain-reset') {
        clearState(key);
        state = Object.assign({}, initial);
        state.actions = {};
        draw();
      }
    });
    root.addEventListener('change', function (event) {
      var target = event.target;
      var action = target && target.getAttribute('data-action');
      if (!action) return;
      if (action === 'domain-action') {
        state.actions[state.selected] = target.value;
      } else if (action === 'domain-t1answer') {
        state.t1answer = target.value;
      }
      saveState(key, state);
      if (action === 'domain-t1answer') updateT1();
      else draw();
    });
    root.addEventListener('input', function (event) {
      var target = event.target;
      if (target && target.getAttribute('data-action') === 'domain-t1v') {
        state.t1v = Math.max(0, Math.min(0.02, Number(target.value) || 0));
        setOutput(root, 'domain-t1v', 'v = ' + fmt(state.t1v, 4));
        saveState(key, state);
        updateT1();
      } else if (target && target.matches('[data-prediction]')) {
        state.prediction = target.value;
        saveState(key, state);
      }
    });
    draw();
  }

  /* ------------------------------------------------------------------ */
  /* 4. 置换检验                                                         */
  /* ------------------------------------------------------------------ */

  function solve3(matrix, rhs) {
    var m = matrix.map(function (row, i) { return row.concat([rhs[i]]); });
    for (var col = 0; col < 3; col += 1) {
      var pivot = col;
      for (var r = col + 1; r < 3; r += 1) {
        if (Math.abs(m[r][col]) > Math.abs(m[pivot][col])) pivot = r;
      }
      if (Math.abs(m[pivot][col]) < 1e-14) return null;
      var temp = m[col]; m[col] = m[pivot]; m[pivot] = temp;
      var div = m[col][col];
      for (var c = col; c < 4; c += 1) m[col][c] /= div;
      for (var r2 = 0; r2 < 3; r2 += 1) {
        if (r2 === col) continue;
        var factor = m[r2][col];
        for (var c2 = col; c2 < 4; c2 += 1) m[r2][c2] -= factor * m[col][c2];
      }
    }
    return [m[0][3], m[1][3], m[2][3]];
  }

  function olsFit(samples, yValues) {
    var ata = [[0, 0, 0], [0, 0, 0], [0, 0, 0]];
    var aty = [0, 0, 0];
    samples.forEach(function (s, i) {
      var row = [1, s.x1, s.x2];
      for (var a = 0; a < 3; a += 1) {
        aty[a] += row[a] * yValues[i];
        for (var b = 0; b < 3; b += 1) ata[a][b] += row[a] * row[b];
      }
    });
    return solve3(ata, aty);
  }

  function cvRmse(data, yValues) {
    var samples = data.samples;
    var sum = 0, count = 0;
    data.folds.forEach(function (fold) {
      var val = new Set(fold);
      var train = [], trainY = [], test = [], testY = [];
      samples.forEach(function (s, i) {
        if (val.has(i)) { test.push(s); testY.push(yValues[i]); }
        else { train.push(s); trainY.push(yValues[i]); }
      });
      var beta = olsFit(train, trainY);
      if (!beta) return;
      test.forEach(function (s, i) {
        var pred = beta[0] + beta[1] * s.x1 + beta[2] * s.x2;
        var err = pred - testY[i];
        sum += err * err; count += 1;
      });
    });
    return Math.sqrt(sum / Math.max(1, count));
  }

  function mulberry32(seed) {
    var a = seed >>> 0;
    return function () {
      a = (a + 0x6D2B79F5) >>> 0;
      var t = a;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function shuffleInPlace(array, rng) {
    for (var i = array.length - 1; i > 0; i -= 1) {
      var j = Math.floor(rng() * (i + 1));
      var tmp = array[i]; array[i] = array[j]; array[j] = tmp;
    }
    return array;
  }

  function runPermutations(data, count, seed, baseValues) {
    var rng = mulberry32(seed);
    var base = baseValues || data.samples.map(function (s) { return s.y; });
    var out = [];
    for (var n = 0; n < count; n += 1) {
      var shuffled = shuffleInPlace(base.slice(), rng);
      out.push(cvRmse(data, shuffled));
    }
    return out;
  }

  function permutationStats(values, observed) {
    var less = values.filter(function (v) { return v <= observed; }).length;
    return {
      n: values.length,
      p: (less + 1) / (values.length + 1),
      mean: values.reduce(function (s, v) { return s + v; }, 0) / Math.max(1, values.length)
    };
  }

  function histogramSvg(values, observed) {
    var width = 560, height = 230, pad = { l: 52, r: 20, t: 24, b: 36 };
    var max = Math.max(observed, Math.max.apply(null, values.length ? values : [1]));
    max = max * 1.08 || 1;
    var bins = 12;
    var counts = new Array(bins).fill(0);
    values.forEach(function (v) {
      var idx = Math.min(bins - 1, Math.floor(v / max * bins));
      counts[idx] += 1;
    });
    var maxCount = Math.max.apply(null, counts) || 1;
    var barW = (width - pad.l - pad.r) / bins;
    function X(v) { return pad.l + v / max * (width - pad.l - pad.r); }
    function Y(c) { return height - pad.b - c / maxCount * (height - pad.t - pad.b); }
    var bars = counts.map(function (c, i) {
      var x = pad.l + i * barW + 1;
      var y = Y(c);
      return '<rect x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + (barW - 2).toFixed(1)
        + '" height="' + (height - pad.b - y).toFixed(1) + '" fill="#b95a20" opacity=".78"><title>'
        + fmt(i * max / bins, 2) + '–' + fmt((i + 1) * max / bins, 2) + ': ' + c + ' 次</title></rect>';
    }).join('');
    return '<svg class="g03x-chart" viewBox="0 0 ' + width + ' ' + height + '" role="img" aria-label="置换检验零分布直方图">'
      + '<rect x="0" y="0" width="' + width + '" height="' + height + '" class="g03x-plot-bg"/>'
      + '<line x1="' + pad.l + '" x2="' + (width - pad.r) + '" y1="' + (height - pad.b) + '" y2="' + (height - pad.b) + '" class="g03x-grid"/>'
      + bars
      + '<line x1="' + X(observed).toFixed(1) + '" x2="' + X(observed).toFixed(1) + '" y1="' + pad.t + '" y2="' + (height - pad.b) + '" stroke="#175d9b" stroke-width="2.4" stroke-dasharray="5 4"/>'
      + '<text x="' + (X(observed) + 5).toFixed(1) + '" y="' + (pad.t + 12) + '" class="g03x-axis">观察值 ' + fmt(observed, 3) + '</text>'
      + '<text x="' + (width - 160) + '" y="16" class="g03x-axis">蓝虚线：观察到的 RMSE</text>'
      + '<text x="' + (width / 2) + '" y="' + (height - 9) + '" text-anchor="middle" class="g03x-axis">打乱标签后的验证 RMSE / 百分点</text>'
      + '<text x="14" y="24" class="g03x-axis">次数</text>'
      + '<text x="' + pad.l + '" y="' + (height - 22) + '" class="g03x-axis">0</text>'
      + '<text x="' + X(max / 2).toFixed(1) + '" y="' + (height - 22) + '" text-anchor="middle" class="g03x-axis">' + fmt(max / 2, 2) + '</text>'
      + '<text x="' + (width - pad.r) + '" y="' + (height - 22) + '" text-anchor="end" class="g03x-axis">' + fmt(max, 2) + '</text>'
      + '</svg>';
  }

  function renderPermutation(root) {
    var key = 'permutation';
    var initial = { conclusion: '', next: '', noise: 0, prediction: '' };
    var state = loadState(key, initial);
    state.noise = Math.max(0, Math.min(1, Number(state.noise) || 0));
    var data = DATA.permutation;
    var nextSeed = 20261225;
    var currentY = effectiveY();
    var observed = cvRmse(data, currentY);
    var nullValues = runPermutations(data, 199, 20261224, currentY);

    function effectiveY() {
      return data.samples.map(function (s) { return s.y + state.noise * (s.noise || 0); });
    }

    function recompute() {
      currentY = effectiveY();
      observed = cvRmse(data, currentY);
      nullValues = runPermutations(data, 199, 20261224, currentY);
      nextSeed = 20261225;
    }

    function liveHtml() {
      var stats = permutationStats(nullValues, observed);
      var questionText = stats.p < 0.05
        ? '观察到的误差比大多数置换结果都小（近似 p = ' + fmt(stats.p, 4) + '）。最稳妥的结论是？'
        : '观察到的误差与置换分布接近（近似 p = ' + fmt(stats.p, 4) + '）。最稳妥的结论是？';
      var answerHtml = '';
      if (state.conclusion) {
        if (state.conclusion === 'verify') {
          answerHtml = stats.p < 0.05
            ? feedback('success', '最稳妥：关联不太像偶然，但还不能证明机制或跨批次',
              '置换结果说明随机分配标签不容易产生这么小的误差；但它没有排除批次混杂、数据泄漏，也不能替代独立样品验证。')
            : feedback('warning', '当前观察误差并没有明显小于零分布',
              '即使把标签关系当成真实，也不能抵抗这么多额外噪声；先改善测量或标签质量，再看置换检验。');
        } else if (state.conclusion === 'mechanism') {
          answerHtml = feedback('warning', '置换检验不能证明化学机制',
            '它只回答“标签随机打乱时，误差会不会常常这么好”。要证明机制，还需要干预、已知谱、独立样品和化学判断。');
        } else if (state.conclusion === 'deploy') {
          answerHtml = feedback('warning', '不能从置换检验推出可跨批次部署',
            '置换检验不能检查新仪器、新批次上的分布变化；需要按批次/仪器留出的外部验证。');
        } else {
          answerHtml = feedback('warning', '置换检验结果也要和模型设置一起解释',
            '这里用 2 通道线性模型（PCR(2)）和固定 4 折，y 被随机打乱后重新拟合；它检验的是标签与当前 X 的关联。');
        }
      }
      var nextHtml = '';
      if (state.next) {
        nextHtml = state.next === 'external'
          ? feedback('success', '对：置换不能替代独立外部验证',
            '需要新批次、新仪器或独立样品检查分布变化和泛化；置换只在当前样本和当前 X 上检验标签关联。')
          : state.next === 'more_permutations'
            ? feedback('warning', '继续增加置换次数不会把问题变简单',
              '更多置换只会让 p 值更稳定；它不会排除批次混杂、测试集泄漏或分布漂移。')
            : feedback('warning', 'p 值小不等于证明了化学机制',
              '仍需探测因果、已知谱和互补测量；置换检验只能排除“标签随机时常见的好误差”。');
      }
      return '<div class="g03x-metrics"><div><span>当前标签的 4 折 RMSE</span><strong>' + fmt(observed, 3) + ' pp</strong></div>'
        + '<div><span>置换次数</span><strong>' + nullValues.length + '</strong></div>'
        + '<div><span>置换 RMSE 均值</span><strong>' + fmt(stats.mean, 3) + ' pp</strong></div>'
        + '<div><span>近似 p 值（(≤观察+1)/(N+1)）</span><strong>' + fmt(stats.p, 4) + '</strong></div></div>'
        + histogramSvg(nullValues, observed)
        + '<div class="g03x-controls"><button type="button" class="g03x-btn" data-action="perm-add">再置换 100 次</button>'
        + '<button type="button" class="g03x-btn g03x-btn--quiet" data-action="perm-reset">重置置换</button></div>'
        + '<p class="g03x-small"><strong>原始观察值为什么低？</strong> 这是合成教学数据：原始 y 近似由 x₁−x₂ 决定，两通道线性模型很容易拟合；'
        + '拖动上面的“额外标签噪声 σ”会改变原始 y，当前观察值随之升高，p 值也可能变大。'
        + '点击“再置换”只增加零分布次数，<strong>不会改变原始数据和观察值</strong>。</p>'
        + '<p class="g03x-small">模型：两通道多元线性回归（PCR(2)，固定 4 折）。每次都对打乱后的 y 重新拟合并计算验证误差；p 值只是有限次置换的近似。</p>'
        + selectField(questionText, 'perm-conclusion', [['', '请选择'], ['verify', '标签与 X 的关联不太像偶然，但仍需外部验证'], ['mechanism', '已经证明蛋白是唯一机制'], ['deploy', '模型已经可以跨批次部署'], ['none', '置换检验不能说明任何问题']], state.conclusion)
        + selectField('得到这个结果后，下一步最该补什么？', 'perm-next', [['', '请选择'], ['external', '在独立新批次/新仪器上验证'], ['more_permutations', '再置换更多次让 p 值更小'], ['mechanism', '认为已经证明化学机制']], state.next)
        + answerHtml + nextHtml;
    }

    function draw() {
      root.innerHTML = '<div class="g03x-lab">'
        + '<header class="g03x-head"><p class="g03x-kicker">互动实验 4 · 3.7.2</p>'
        + '<h4 id="g03x-perm-title">把标签打乱，模型还能这么准吗？</h4>'
        + '<p>12 份两通道合成样品；先把 y 与 X 的关系建好并做 4 折验证，再把 y 随机打乱、重新拟合同样的线性模型。</p></header>'
        + predictionField(state)
        + rangeField('额外标签噪声 σ（叠加到原始 y）', 'g03x-perm-noise', 'perm-noise',
          0, 1, 0.01, state.noise, 'σ = ' + fmt(state.noise, 2),
          '拖动改变标签噪声：观察 RMSE 与 p 值如何变化；μ=0 时是原始教学数据。')
        + '<div data-live></div>'
        + details('对照本节推理', '<p>把 y 随机打乱后重新运行完整建模流程，可以得到“没有真实关联”时的零分布。'
          + '如果原模型误差远小于零分布，只能说明当前数据里的关联不太容易由偶然产生；它不能排除数据泄漏、批次混杂或标签选择，也不能证明因果机制。</p>'
          + '<p>拖动噪声滑块是在改变原始标签的质量，不是在做置换；点击“再置换”才是生成零分布。</p>'
          + '<p>分组数据还要注意保留分组结构；若同一批样品被打乱到训练/验证两侧，置换结果本身也会被泄漏影响。</p>')
        + '</div>';
      update();
    }

    function update() {
      var live = root.querySelector('[data-live]');
      if (live) live.innerHTML = liveHtml();
    }

    root.addEventListener('click', function (event) {
      var button = event.target.closest('[data-action]');
      if (!button) return;
      var action = button.getAttribute('data-action');
      if (action === 'perm-add') {
        nullValues = nullValues.concat(runPermutations(data, 100, nextSeed, currentY));
        nextSeed += 1;
        update();
      } else if (action === 'perm-reset') {
        clearState(key);
        state = Object.assign({}, initial);
        recompute();
        draw();
      }
    });
    root.addEventListener('change', function (event) {
      var target = event.target;
      var action = target && target.getAttribute('data-action');
      if (action === 'perm-conclusion' || action === 'perm-next') {
        if (action === 'perm-conclusion') state.conclusion = target.value;
        if (action === 'perm-next') state.next = target.value;
        saveState(key, state);
        update();
      } else if (action === 'perm-noise') {
        state.noise = Math.max(0, Math.min(1, Number(target.value) || 0));
        setOutput(root, 'perm-noise', 'σ = ' + fmt(state.noise, 2));
        saveState(key, state);
        recompute();
        update();
      }
    });
    root.addEventListener('input', function (event) {
      var target = event.target;
      if (target && target.getAttribute('data-action') === 'perm-noise') {
        state.noise = Math.max(0, Math.min(1, Number(target.value) || 0));
        setOutput(root, 'perm-noise', 'σ = ' + fmt(state.noise, 2));
        saveState(key, state);
        recompute();
        update();
      } else if (target && target.matches('[data-prediction]')) {
        state.prediction = target.value;
        saveState(key, state);
      }
    });
    draw();
  }

  /* ------------------------------------------------------------------ */
  /* 5. PC1 是蛋白，还是仪器漂移？                                       */
  /* ------------------------------------------------------------------ */

  function pcaSummary(data) {
    var dates = data.samples.map(function (s) { return s.date ? 1 : -1; });
    var ys = data.samples.map(function (s) { return s.y; });
    function corr(a, b) {
      var ma = a.reduce(function (s, v) { return s + v; }, 0) / a.length;
      var mb = b.reduce(function (s, v) { return s + v; }, 0) / b.length;
      var num = 0, da = 0, db = 0;
      for (var i = 0; i < a.length; i += 1) {
        num += (a[i] - ma) * (b[i] - mb);
        da += (a[i] - ma) * (a[i] - ma);
        db += (b[i] - mb) * (b[i] - mb);
      }
      return num / Math.sqrt(da * db || 1);
    }
    return {
      explained: data.explained,
      pc1Date: corr(data.samples.map(function (s) { return s.score1; }), dates),
      pc1Y: corr(data.samples.map(function (s) { return s.score1; }), ys),
      pc2Date: corr(data.samples.map(function (s) { return s.score2; }), dates),
      pc2Y: corr(data.samples.map(function (s) { return s.score2; }), ys)
    };
  }

  function colorForPca(sample, colorBy, yLevels) {
    if (colorBy === 'date') return sample.date === 0 ? '#175d9b' : '#c2571a';
    var idx = yLevels.indexOf(sample.y);
    return ['#cfe3f0', '#7fb3d0', '#e7a262', '#b94e1d'][Math.max(0, Math.min(3, idx))];
  }

  function pcaLegend(data, state) {
    var ys = data.samples.map(function (s) { return s.y; })
      .filter(function (v, i, arr) { return arr.indexOf(v) === i; })
      .sort(function (a, b) { return a - b; });
    if (state.colorBy === 'date') {
      return '<span><i style="background:#175d9b"></i>测量日期 1</span>'
        + '<span><i style="background:#c2571a"></i>测量日期 2</span>';
    }
    return ys.map(function (y) {
      return '<span><i style="background:' + colorForPca({ y: y, date: 0 }, 'protein', ys) + '"></i>'
        + fmt(y, 1) + '% 蛋白</span>';
    }).join('');
  }

  function pcaPointsSvg(data, state) {
    var width = 540, height = 260, pad = { l: 58, r: 22, t: 24, b: 38 };
    var ys = data.samples.map(function (s) { return s.y; }).filter(function (v, i, arr) { return arr.indexOf(v) === i; }).sort(function (a, b) { return a - b; });
    var xs = data.samples.map(function (s) { return s.score1; });
    var yy = data.samples.map(function (s) { return s.score2; });
    var xMin = Math.min.apply(null, xs) * 1.12, xMax = Math.max.apply(null, xs) * 1.12;
    var yMin = Math.min.apply(null, yy) * 1.15, yMax = Math.max.apply(null, yy) * 1.15;
    function X(v) { return pad.l + (v - xMin) / (xMax - xMin) * (width - pad.l - pad.r); }
    function Y(v) { return height - pad.b - (v - yMin) / (yMax - yMin) * (height - pad.t - pad.b); }
    var points = data.samples.map(function (s) {
      var color = colorForPca(s, state.colorBy, ys);
      return '<circle cx="' + X(s.score1).toFixed(1) + '" cy="' + Y(s.score2).toFixed(1)
        + '" r="5" fill="' + color + '" stroke="#fff" stroke-width="1"><title>'
        + '日期 ' + (s.date + 1) + '，蛋白 ' + fmt(s.y, 1) + '%：得分 (' + fmt(s.score1, 2) + ', ' + fmt(s.score2, 3) + ')</title></circle>';
    }).join('');
    return '<svg class="g03x-chart" viewBox="0 0 ' + width + ' ' + height + '" role="img" aria-label="PCA 得分图，按当前选择的变量着色">'
      + '<rect x="0" y="0" width="' + width + '" height="' + height + '" class="g03x-plot-bg"/>'
      + '<line x1="' + pad.l + '" x2="' + (width - pad.r) + '" y1="' + (height - pad.b) + '" y2="' + (height - pad.b) + '" class="g03x-grid"/>'
      + '<line x1="' + pad.l + '" x2="' + pad.l + '" y1="' + pad.t + '" y2="' + (height - pad.b) + '" class="g03x-grid"/>'
      + points
      + '<text x="' + (width / 2) + '" y="' + (height - 9) + '" text-anchor="middle" class="g03x-axis">PC1 得分（解释 ' + fmtPct(data.explained[0], 2) + ' 方差）</text>'
      + '<text x="18" y="' + (height / 2) + '" transform="rotate(-90 18 ' + (height / 2) + ')" class="g03x-axis">PC2 得分（' + fmtPct(data.explained[1], 3) + '）</text>'
      + '</svg>';
  }

  function pcaLoadingsSvg(data) {
    var width = 540, height = 260, pad = { l: 54, r: 20, t: 24, b: 38 };
    var pc1 = data.loadings.pc1, pc2 = data.loadings.pc2;
    var vals = pc1.concat(pc2);
    var min = Math.min.apply(null, vals.concat([0])) * 1.12;
    var max = Math.max.apply(null, vals.concat([0])) * 1.12;
    var yRange = max - min || 1;
    function X(i) { return pad.l + i / 7 * (width - pad.l - pad.r); }
    function Y(v) { return height - pad.b - (v - min) / yRange * (height - pad.t - pad.b); }
    function line(vals2, color) {
      return vals2.map(function (v, i) { return (i ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(v).toFixed(1); }).join(' ');
    }
    var ticks = [1, 2, 3, 4, 5, 6, 7, 8].map(function (n) {
      return '<text x="' + X(n - 1).toFixed(1) + '" y="' + (height - 12) + '" text-anchor="middle" class="g03x-axis">' + n + '</text>';
    }).join('');
    var zero = Y(0);
    return '<svg class="g03x-chart" viewBox="0 0 ' + width + ' ' + height + '" role="img" aria-label="前两个主成分的载荷随通道变化">'
      + '<rect x="0" y="0" width="' + width + '" height="' + height + '" class="g03x-plot-bg"/>'
      + '<line x1="' + pad.l + '" x2="' + (width - pad.r) + '" y1="' + zero.toFixed(1) + '" y2="' + zero.toFixed(1) + '" class="g03x-grid"/>'
      + ticks
      + '<path d="' + line(pc1, '#175d9b') + '" fill="none" stroke="#175d9b" stroke-width="2.3"/>'
      + '<path d="' + line(pc2, '#c2571a') + '" fill="none" stroke="#c2571a" stroke-width="2.3"/>'
      + '<text x="' + pad.l + '" y="16" class="g03x-axis">载荷（蓝色 PC1，橙色 PC2）</text>'
      + '<text x="' + (width / 2) + '" y="' + (height - 9) + '" text-anchor="middle" class="g03x-axis">通道编号</text>'
      + '</svg>';
  }

  function pcaView(scale) {
    var grid = DATA.pca.grid || [];
    if (!grid.length) return DATA.pca;
    var target = Number(scale);
    var best = grid[0];
    var bestDiff = Infinity;
    grid.forEach(function (entry) {
      var diff = Math.abs(entry.scale - target);
      if (diff < bestDiff) { best = entry; bestDiff = diff; }
    });
    var samples = DATA.pca.samples.map(function (sample, i) {
      return {
        date: sample.date,
        y: sample.y,
        score1: best.scores[i][0],
        score2: best.scores[i][1]
      };
    });
    return { scale: best.scale, explained: best.explained, loadings: best.loadings, samples: samples };
  }

  function renderPca(root) {
    var key = 'pcadiag';
    var initial = { bgScale: 1, colorBy: 'date', view: 'scores', guess: '', threshold: '', prediction: '' };
    var state = loadState(key, initial);
    state.bgScale = Math.max(0, Math.min(1, Number(state.bgScale) || 0));

    function liveHtml() {
      var data = pcaView(state.bgScale);
      var summary = pcaSummary(data);
      var corrDate = Math.abs(summary.pc1Date);
      var corrY = Math.abs(summary.pc1Y);
      var correctGuess = corrDate > 0.6 && corrDate > corrY
        ? 'background'
        : corrY > 0.6 && corrY > corrDate ? 'protein' : 'unknown';
      var guessLabels = { protein: '蛋白含量', background: '测量日期/仪器背景', unknown: '暂时无法确定' };
      var guessHtml = '';
      if (state.guess) {
        if (state.guess === correctGuess) {
          guessHtml = feedback('success', '判断与当前数据一致：PC1 更像' + guessLabels[correctGuess],
            '当前背景强度 s=' + fmt(data.scale, 2) + '；PC1 与日期相关 r=' + fmt(corrDate, 3)
            + '，与蛋白相关 r=' + fmt(corrY, 3) + '；PC1 解释 ' + fmtPct(data.explained[0], 2) + ' 方差。');
        } else {
          guessHtml = feedback('warning', '方差最大不等于目标相关',
            '当前背景强度 s=' + fmt(data.scale, 2) + '；PC1 与日期相关 r=' + fmt(corrDate, 3)
            + '，与蛋白相关 r=' + fmt(corrY, 3) + '。请结合着色、载荷形状和相关性再判断。');
        }
      }
      var r1 = data.explained[0];
      var r2 = data.explained[1];
      var keep = r1 >= 0.95 ? 'pc1' : (r1 + r2 >= 0.95 ? 'both' : 'more');
      var keepLabels = { pc1: '只保留 PC1', both: '保留 PC1 和 PC2', more: '还需要更多主成分' };
      var thresholdHtml = '';
      if (state.threshold) {
        if (state.threshold === keep) {
          thresholdHtml = feedback('success', '按累计 95% 方差：最少保留到“' + keepLabels[keep] + '”',
            '当前 PC1 解释 ' + fmtPct(r1, 2) + '，PC2 解释 ' + fmtPct(r2, 3) + '；但累计方差规则不负责保留目标信息。');
        } else {
          thresholdHtml = feedback('warning', '按当前累计方差，正确选择是“' + keepLabels[keep] + '”',
            '当前 PC1 解释 ' + fmtPct(r1, 2) + '，PC2 解释 ' + fmtPct(r2, 3) + '。即使某个主成分方差很小，也可能承载与目标相关的信息。');
        }
      }
      return '<div class="g03x-controls">'
        + optionButtons('pca-color', [['date', '按测量日期着色'], ['protein', '按蛋白含量着色']], state.colorBy)
        + optionButtons('pca-view', [['scores', '得分图'], ['loadings', '载荷图']], state.view)
        + '</div>'
        + (state.view === 'scores' ? pcaPointsSvg(data, state) : pcaLoadingsSvg(data))
        + (state.view === 'scores' ? '<div class="g03x-legend">' + pcaLegend(data, state) + '</div>' : '')
        + '<p class="g03x-small">得分图的横、纵轴分别按各自范围缩放；点的相对位置用于比较样品模式，不代表 PC1/PC2 数值的绝对比例。</p>'
        + '<div class="g03x-metrics"><div><span>当前背景强度</span><strong>' + fmt(data.scale, 2) + '</strong></div>'
        + '<div><span>PC1 解释方差</span><strong>' + fmtPct(r1, 2) + '</strong></div>'
        + '<div><span>PC2 解释方差</span><strong>' + fmtPct(r2, 3) + '</strong></div>'
        + '<div><span>PC2 与蛋白的相关</span><strong>' + fmt(Math.abs(summary.pc2Y), 3) + '</strong></div></div>'
        + selectField('当前 PC1 最可能代表什么？', 'pca-guess', [['', '请选择'], ['protein', '蛋白含量'], ['background', '测量日期/仪器背景'], ['unknown', '暂时无法确定']], state.guess)
        + guessHtml
        + selectField('如果按累计 95% 方差截断，最少要保留到哪个主成分？', 'pca-threshold', [['', '请选择'], ['pc1', '只保留 PC1'], ['both', '保留 PC1 和 PC2'], ['more', '还需要更多主成分']], state.threshold)
        + thresholdHtml
        + resetButton('pca-reset')
        + details('对照本节推理', '<p>通过滑块改变日期/背景效应强度 s：s=1 是原始合成数据，s=0 去掉日期背景。'
          + '在当前 s=' + fmt(data.scale, 2) + ' 下，PC1 与日期的相关为 r=' + fmt(Math.abs(summary.pc1Date), 3)
          + '，与蛋白的相关为 r=' + fmt(Math.abs(summary.pc1Y), 3) + '。方差最大只说明变异大；'
          + '需要结合载荷形状、实验日期、已知纯谱和独立验证判断化学含义。</p>');
    }

    function draw() {
      root.innerHTML = '<div class="g03x-lab">'
        + '<header class="g03x-head"><p class="g03x-kicker">互动实验 5 · 3.4.3 / 3.4.4 / 3.3.3</p>'
        + '<h4 id="g03x-pca-title">这个主成分是蛋白，还是仪器漂移？</h4>'
        + '<p>8 通道合成光谱，16 份样品。拖动背景强度，观察 PC1 的解释方差和化学角色怎样改变。</p></header>'
        + predictionField(state)
        + rangeField('日期/背景效应强度 s（0=去掉背景，1=原始数据）', 'g03x-pca-bg', 'pca-bg',
          0, 1, 0.01, state.bgScale, 's = ' + fmt(state.bgScale, 2),
          '拖动改变背景幅度：观察 PC1 从日期/背景方向变成蛋白方向时，方差解释和得分图怎样变化。')
        + '<div data-live></div>'
        + '</div>';
      update();
    }

    function update() {
      var live = root.querySelector('[data-live]');
      if (live) live.innerHTML = liveHtml();
    }

    root.addEventListener('click', function (event) {
      var button = event.target.closest('[data-action]');
      if (!button) return;
      var action = button.getAttribute('data-action');
      if (action === 'pca-color') state.colorBy = button.getAttribute('data-value');
      else if (action === 'pca-view') state.view = button.getAttribute('data-value');
      else if (action === 'pca-reset') {
        clearState(key);
        state = Object.assign({}, initial);
        draw();
        return;
      } else return;
      saveState(key, state);
      update();
    });
    root.addEventListener('change', function (event) {
      var target = event.target;
      var action = target && target.getAttribute('data-action');
      if (action === 'pca-guess') state.guess = target.value;
      else if (action === 'pca-threshold') state.threshold = target.value;
      else if (action === 'pca-bg') {
        state.bgScale = Math.max(0, Math.min(1, Number(target.value) || 0));
        setOutput(root, 'pca-bg', 's = ' + fmt(state.bgScale, 2));
      } else return;
      saveState(key, state);
      update();
    });
    root.addEventListener('input', function (event) {
      var target = event.target;
      if (target && target.getAttribute('data-action') === 'pca-bg') {
        state.bgScale = Math.max(0, Math.min(1, Number(target.value) || 0));
        setOutput(root, 'pca-bg', 's = ' + fmt(state.bgScale, 2));
        saveState(key, state);
        update();
      } else if (target && target.matches('[data-prediction]')) {
        state.prediction = target.value;
        saveState(key, state);
      }
    });
    draw();
  }

  /* ------------------------------------------------------------------ */
  /* 挂载与导出                                                          */
  /* ------------------------------------------------------------------ */

  var LABS = {
    'ch03-extra-batch': renderBatch,
    'ch03-extra-pls': renderPls,
    'ch03-extra-domain': renderDomain,
    'ch03-extra-permutation': renderPermutation,
    'ch03-extra-pcadiag': renderPca
  };

  function mountAll() {
    if (typeof document === 'undefined') return;
    document.querySelectorAll('.interactive-lab[data-lab]').forEach(function (node) {
      var name = node.getAttribute('data-lab');
      // The original chapter loader also marks unrelated labs as data-mounted.
      if (!LABS[name] || node.getAttribute('data-g03-mounted') === 'true') return;
      node.setAttribute('data-g03-mounted', 'true');
      try {
        LABS[name](node);
      } catch (error) {
        node.innerHTML = '<p class="g03x-error">互动组件加载失败：' + esc(error.message) + '</p>';
        if (root.console) root.console.error(error);
      }
    });
  }

  var api = {
    data: DATA,
    labs: LABS,
    mountAll: mountAll,
    plsAnalysis: plsAnalysis,
    plsAnalysisMix: plsAnalysisMix,
    batchMetric: batchMetric,
    domainPoint: domainPoint,
    domainActionCheck: domainActionCheck,
    cvRmse: cvRmse,
    runPermutations: runPermutations,
    permutationStats: permutationStats,
    pcaSummary: pcaSummary,
    pcaView: pcaView
  };

  if (typeof module === 'object' && module.exports) {
    module.exports = api;
    return;
  }

  root.IACCh03ExtraLabs = api;
  root.$docsify = root.$docsify || {};
  root.$docsify.plugins = (root.$docsify.plugins || []).concat(function (hook) {
    hook.doneEach(function () { root.requestAnimationFrame(mountAll); });
    hook.mounted(function () { root.requestAnimationFrame(mountAll); });
  });
  if (typeof document !== 'undefined') {
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mountAll);
    else mountAll();
  }
})(typeof window !== 'undefined' ? window : globalThis);
