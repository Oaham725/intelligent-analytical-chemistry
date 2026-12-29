/*
 * 第 6 章分节互动实验室
 *
 * 章首一个综合案例，6.1–6.7 每节一个模块，操作对象各不相同。
 * 数字来自 assets/js/ch06-lab-data.js（由 code/ch06_exercises/export_lab_data.py 生成），
 * 浏览器里不训练模型。所有状态只保存在浏览器本地。
 */
(function () {
  'use strict';

  var prefix = 'iac-ch06-section-lab-v2:';
  var BLUE = '#2a78d6', ORANGE = '#eb6834', AQUA = '#1baf7a', INK = '#172033', MUTED = '#6b7f8c', GRID = '#dde7ed';

  function data() { return window.CH06_LAB_DATA || null; }

  function read(key, initial) {
    try {
      var stored = window.localStorage.getItem(prefix + key);
      return stored ? Object.assign({}, initial, JSON.parse(stored)) : JSON.parse(JSON.stringify(initial));
    } catch (error) {
      return JSON.parse(JSON.stringify(initial));
    }
  }

  function save(key, value) {
    try { window.localStorage.setItem(prefix + key, JSON.stringify(value)); } catch (error) { /* 本地存储不可用时仍可完成当前操作。 */ }
  }

  function clear(key) {
    try { window.localStorage.removeItem(prefix + key); } catch (error) { /* 无需处理。 */ }
  }

  function feedback(type, title, text) {
    return '<div class="section-lab-feedback section-lab-feedback--' + type + '" role="status" aria-live="polite"><strong>' + title + '</strong><p>' + text + '</p></div>';
  }

  function shell(kicker, title, objective, body) {
    return '<section class="section-lab ch06-lab" aria-label="' + title + '"><header class="section-lab__header"><p>' + kicker + '</p><h4>' + title + '</h4><span>' + objective + '</span></header><div class="section-lab__body">' + body + '</div></section>';
  }

  function resetButton(action) {
    return '<div class="section-lab-actions"><button type="button" class="section-lab-secondary" data-action="' + action + '">重置，重新来</button></div>';
  }

  function fmt(value, digits) { return Number(value).toFixed(digits === undefined ? 2 : digits); }

  function choices(action, options, selected, group) {
    return '<div class="ch06-choices" role="group" aria-label="' + group + '">' + options.map(function (option, index) {
      var on = selected === option.id;
      var mark = on ? (option.good ? ' is-correct' : ' is-incorrect') : '';
      return '<button type="button" class="section-lab-choice section-lab-choice--compact' + (on ? ' is-selected' : '') + mark + '" data-action="' + action + '" data-id="' + option.id + '" aria-pressed="' + on + '"><b>' + String.fromCharCode(65 + index) + '</b> ' + option.label + '</button>';
    }).join('') + '</div>';
  }

  function chosen(options, id) {
    return options.filter(function (option) { return option.id === id; })[0];
  }

  function missing(root, name) {
    root.innerHTML = shell(name, '互动数据没有加载', '请检查 index.html 是否引入了 assets/js/ch06-lab-data.js。', '<p class="section-lab-lead">正文和图不受影响。</p>');
  }

  function installStyle() {
    if (document.getElementById('ch06-lab-style')) return;
    var style = document.createElement('style');
    style.id = 'ch06-lab-style';
    style.textContent = [
      '.ch06-lab .ch06-step{margin:1.05rem 0 .45rem;font-weight:700;color:#245a73}',
      '.ch06-lab .ch06-row{display:flex;flex-wrap:wrap;gap:.45rem;margin:.45rem 0 .7rem;align-items:center}',
      '.ch06-lab .ch06-row>span{font-size:.84rem;color:#58778a;margin-right:.2rem}',
      '.ch06-lab .ch06-choices{display:grid;gap:.42rem}',
      '.ch06-lab .section-lab-choice{text-align:left}',
      '.ch06-lab .ch06-scroll{overflow-x:auto;margin:.5rem 0}',
      '.ch06-lab table.ch06-table{display:table;width:100%;border-collapse:collapse;font-size:.85rem;margin:0}',
      '.ch06-lab .ch06-table th,.ch06-lab .ch06-table td{border:1px solid #d6e6ee;padding:.34rem .5rem;text-align:left;white-space:nowrap}',
      '.ch06-lab .ch06-table th{background:#f2f8fb;color:#245a73;font-weight:650}',
      '.ch06-lab .ch06-table td.is-same{background:#fff8ec}',
      '.ch06-lab .ch06-plot{display:block;width:100%;max-width:640px;height:auto;margin:.4rem 0;background:#fff;border:1px solid #d6e6ee;border-radius:8px}',
      '.ch06-lab .ch06-stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(132px,1fr));gap:.5rem;margin:.6rem 0}',
      '.ch06-lab .ch06-stats div{border:1px solid #d6e6ee;border-radius:8px;padding:.5rem .62rem;background:#f7fbfd}',
      '.ch06-lab .ch06-stats b{display:block;font-size:1.12rem;color:#123c61;line-height:1.3}',
      '.ch06-lab .ch06-stats span{font-size:.8rem;color:#58778a}',
      '.ch06-lab .ch06-slider{display:grid;grid-template-columns:minmax(150px,auto) 1fr;gap:.3rem .8rem;align-items:center;margin:.5rem 0}',
      '.ch06-lab .ch06-slider label{font-size:.88rem;color:#315d73}',
      '.ch06-lab .ch06-slider input{width:100%}',
      '.ch06-lab .ch06-pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.6rem}',
      '.ch06-lab .ch06-pair figure{margin:0;text-align:center;font-size:.85rem;color:#315d73}',
      '.ch06-lab .ch06-bar{display:flex;height:28px;border-radius:6px;overflow:hidden;border:1px solid #d6e6ee;margin:.4rem 0}',
      '.ch06-lab .ch06-bar span{display:flex;align-items:center;justify-content:center;color:#fff;font-size:.8rem;font-weight:700;min-width:2px}',
      '.ch06-lab .ch06-done{color:#145d41;font-weight:700}',
      '@media (max-width:600px){.ch06-lab .ch06-slider{grid-template-columns:1fr}.ch06-lab .ch06-pair{grid-template-columns:1fr}}'
    ].join('\n');
    document.head.appendChild(style);
  }

  /* ------------------------------------------------------------ 章首：表示选择诊断室 */
  function triageLab(root) {
    var d = data();
    if (!d) { missing(root, '章首互动案例'); return; }
    var initial = { end: '', rep: '', split: '', transfer: '' };
    var state = read('triage', initial);

    function cm(split, model) {
      var rows = (d.cmrt && Array.isArray(d.cmrt.summary) ? d.cmrt.summary : []).filter(function (r) { return r.column === 'ADH' && r.split === split && r.model === model; });
      return rows[0] || {};
    }
    var available = d.cmrt && d.cmrt.column && d.cmrt.consistency &&
      ['row','molecule','literature'].every(function (s) {
        var v = cm(s, 'morgan_chiral');
        return Number.isFinite(v.r2) && (s === 'row' || Number.isFinite(v.order));
      });
    var stats = available && d.cmrt.column, c = available && d.cmrt.consistency;
    var steps = [
      { key: 'end', title: '第 1 步　终点和条件：数据表里记什么？', options: [
        { id: 'rt', label: '只记保留时间和分子结构', good: false, why: '流速和流动相变化会改变保留时间，遗漏条件会混淆条件与结构的影响。' },
        { id: 'full', label: '结构、保留时间，加色谱柱、流速和流动相比例', good: true, why: '终点连同测量条件才是一个可以建模的对象，对应正文的 ŷ = g(φ(M, C))。这份数据仍然缺柱温和死时间，所以算不出保留因子，结论只能停在保留时间上。' },
        { id: 'pool', label: '把不同色谱柱的数据合在一起，不记柱型', good: false, why: '手性固定相不同，识别机理就不同，同一对对映体在两根柱上的洗脱顺序可以相反。把柱型丢掉，等于把两种不同的测量当成同一种。' }
      ] },
      { key: 'rep', title: '第 2 步　表示：结构怎样写成数字？', options: [
        { id: 'desc', label: '分子量、logP、TPSA 等 8 个描述符', good: false, why: '同条件下这些量会把镜像合并，预测并列只能得 0.5 分。仅看 R² 检查不出这个问题。' },
        { id: 'plain', label: '不含手性的 Morgan 指纹', good: false, why: '不含手性时，一对镜像分子的指纹完全相同，Tanimoto 相似度是 1。输入相同，后面的模型再复杂也补不回手性。' },
        { id: 'chiral', label: '含手性的 Morgan 指纹（半径 2）', good: true, why: '它可区分许多镜像候选，但不能保证全部区分。S=O 写法的亚砜就是反例。' + (available ? '本柱评分对中仍有 ' + stats.chiral_equal_pairs + '/' + stats.mirror_pairs + ' 对的指纹相同。' : '') }
      ] },
      { key: 'split', title: '第 3 步　验证：用哪种划分检验新来源表现？', options: [
        { id: 'row', label: '随机按行划分', good: false, why: '按行随机可能拆散重复记录和镜像对。' + (available ? '本柱 R² 为 ' + fmt(cm('row','morgan_chiral').r2,3) + '，不能作新来源的依据。' : '') },
        { id: 'molecule', label: '按分子划分，一对对映体留在同一侧', good: false, why: '按去立体结构分组可以检查新分子，但同一来源的其他记录仍可能参与训练。' + (available ? '本柱顺序得分 ' + fmt(cm('molecule','morgan_chiral').order,3) + '。' : '') },
        { id: 'literature', label: '按来源留出，整篇文献的数据一起进测试集', good: true, why: '与新来源目标相符，但同一实验室和底物仍可能出现。' + (available ? '按来源留出 R² 为 ' + fmt(cm('literature','morgan_chiral').r2,3) + '，顺序得分 ' + fmt(cm('literature','morgan_chiral').order,3) + '。本柱多来源组中 ' + (c.entries-c.opposite) + '/' + c.entries + ' 组全部同序，这不是得分上限。' : '') }
      ] }
    ];
    var transfer = [
      { id: 'all', label: '对映体的手性和双键的顺反都必须保留', good: false, why: '同一非手性环境下，对映纯物质的正常沸点相同。保留手性会把同一个性质值拆成两个样本，没有增加信息。' },
      { id: 'none', label: '立体信息都可以去掉', good: false, why: '顺- 和反-1,2-二氯乙烯的沸点是 60.1 和 47.6 °C，去掉双键立体后两者的表示完全相同，这 12.5 °C 的差别就无从预测。' },
      { id: 'split', label: '对映体的手性可以去掉，双键的顺反要保留', good: true, why: '判断标准没有变：表示相同的两个样本，是否存在无法同时满足预测容差的冲突。对沸点，对映体之间没有差别，顺反异构体之间有。' }
    ];

    function draw() {
      var body = '<p class="section-lab-lead">任务：预判不同文献来源的手性中间体在 AD-H 柱上的保留时间和洗脱顺序。作三个决定，判断结果是否支持预筛。' + (available ? '数据为本章五次重复的均值。' : '未载入完整色谱汇总，本次仅作定性判断。') + '</p>';
      var answered = 0;
      steps.forEach(function (step) {
        var pick = chosen(step.options, state[step.key]);
        body += '<p class="ch06-step">' + step.title + '</p>' + choices('triage-' + step.key, step.options, state[step.key], step.title);
        if (pick) { answered += 1; body += feedback(pick.good ? 'success' : 'warning', pick.good ? '这一步站得住' : '这一步会出问题', pick.why); }
      });
      if (answered === steps.length) {
        var good = steps.every(function (step) { return chosen(step.options, state[step.key]).good; });
        body += '<div class="section-lab-callout">' + (good ? '三步选择对应任务。' : '至少有一步需要调整。') + (available ? '本例新来源顺序得分接近随机，尚不足以支持直接预筛。' : '还需用来源留出的顺序得分检验方案。') + '</div>';
        var pickT = chosen(transfer, state.transfer);
        body += '<p class="ch06-step">迁移　把终点换成非手性环境下纯物质的正常沸点，单点容差 5 °C。立体信息还要保留吗？</p>' + choices('triage-transfer', transfer, state.transfer, '迁移判断');
        if (pickT) body += feedback(pickT.good ? 'success' : 'warning', pickT.good ? '判断正确' : '再想一想', pickT.why);
      }
      root.innerHTML = shell('互动案例六', '表示选择诊断室', '目标：一个表示够不够用，要看终点、条件和验证方式。', body + resetButton('triage-reset'));
    }

    root.onclick = function (event) {
      var target = event.target.closest('[data-action]');
      if (!target || !root.contains(target)) return;
      var action = target.getAttribute('data-action');
      if (action === 'triage-reset') { clear('triage'); state = JSON.parse(JSON.stringify(initial)); draw(); return; }
      var key = action.replace('triage-', '');
      if (Object.prototype.hasOwnProperty.call(initial, key)) { state[key] = target.getAttribute('data-id'); save('triage', state); draw(); }
    };
    draw();
  }

  /* ------------------------------------------------------------ 6.1 问题卡审查台 */
  function reportLab(root) {
    var initial = { answers: {}, checked: false };
    var state = read('report', initial);
    var principles = ['明确的终点', '明确的算法', '界定的适用域', '拟合、稳健性和预测能力的度量', '尽可能给出机理解释'];
    var items = [
      { id: 'a', text: '“溶解度数据合并自三篇文献，测定温度在 20 到 37 °C 之间，建模时未作区分。”', answer: 0, why: '同一个分子在不同温度下的溶解度不同。温度不固定也不进入输入，终点就不是一个确定的量。' },
      { id: 'b', text: '“描述符由某商业软件的默认流程计算，软件版本和参数未记录。”', answer: 1, why: '别人无法重算出同样的输入，模型就无法被复核或复用。' },
      { id: 'c', text: '“模型用 300 个芳香胺训练，可用于预测任意有机分子。”', answer: 2, why: '训练集只覆盖一类结构。超出这类结构时，模型没有任何证据支持。' },
      { id: 'd', text: '“模型的训练集 R² 为 0.98，说明预测能力很强。”', answer: 3, why: '训练集上的拟合不等于预测能力。至少要有独立测试集，最好再加 y 随机化检验。' },
      { id: 'e', text: '“贡献最大的变量是一个拓扑指数，其化学含义未作讨论。”', answer: 4, why: '这一条是“尽可能”：缺少解释不算错，但读者无从判断这个相关是否只在这批分子里成立。' }
    ];

    function draw() {
      var body = '<p class="section-lab-lead">任务：下面 5 句话摘自一份有缺陷的 QSPR 报告。为每一句选出它最直接涉及的 OECD 原则，然后检查。</p>';
      body += '<p class="section-lab-caption">' + principles.map(function (p, i) { return (i + 1) + ' ' + p; }).join('　') + '</p>';
      items.forEach(function (item) {
        var picked = state.answers[item.id];
        body += '<p class="ch06-step">' + item.text + '</p><div class="ch06-row" role="group" aria-label="选择原则">' + principles.map(function (p, i) {
          var on = picked === i;
          return '<button type="button" class="section-lab-chip' + (on ? ' is-selected' : '') + '" data-action="report-pick" data-item="' + item.id + '" data-id="' + i + '" aria-pressed="' + on + '">' + (i + 1) + ' ' + p + '</button>';
        }).join('') + '</div>';
        if (state.checked && picked !== undefined) {
          var right = picked === item.answer;
          body += feedback(right ? 'success' : 'warning', right ? '对应原则 ' + (item.answer + 1) : '更直接对应原则 ' + (item.answer + 1) + '：' + principles[item.answer], item.why);
        }
      });
      var done = items.every(function (item) { return state.answers[item.id] !== undefined; });
      body += '<div class="section-lab-actions"><button type="button" class="section-lab-primary" data-action="report-check"' + (done ? '' : ' disabled') + '>检查</button><button type="button" class="section-lab-secondary" data-action="report-reset">重置，重新来</button></div>';
      if (state.checked) {
        var score = items.filter(function (item) { return state.answers[item.id] === item.answer; }).length;
        body += '<div class="section-lab-callout">' + score + ' / 5。这五条原则原本是为监管用途的 (Q)SAR 模型写的；用到机器学习模型时，问的还是同样五件事。</div>';
      }
      root.innerHTML = shell('6.1 问题定义', '问题卡审查台', '目标：把 OECD 五原则用在一份具体的报告上。', body);
    }

    root.onclick = function (event) {
      var target = event.target.closest('[data-action]');
      if (!target || !root.contains(target)) return;
      var action = target.getAttribute('data-action');
      if (action === 'report-pick') { state.answers[target.getAttribute('data-item')] = Number(target.getAttribute('data-id')); state.checked = false; }
      if (action === 'report-check') state.checked = true;
      if (action === 'report-reset') { clear('report'); state = JSON.parse(JSON.stringify(initial)); draw(); return; }
      save('report', state); draw();
    };
    draw();
  }

  /* ------------------------------------------------------------ 6.2 Hammett 工作台 */
  function hammettLab(root) {
    var d = data();
    if (!d) { missing(root, '6.2 物理有机参数'); return; }
    var points = d.hammett;
    var initial = { off: {}, minus: false, ortho: '' };
    var state = read('hammett', initial);
    var pka0 = points.filter(function (p) { return p.label === 'H'; })[0].pKa;
    var ortho = [
      { id: 'yes', label: '可以，邻位和对位都能和反应中心共轭，用对位的 σ 代入', good: false, why: '邻位取代基紧挨着羟基，位阻、分子内氢键和场效应同时起作用。Hammett 的 σ 只为间位和对位定义，没有邻位值。' },
      { id: 'no', label: '不可以，这条线只对间位和对位取代成立', good: true, why: '线性自由能关系的前提是：取代基只通过电子效应影响反应中心，机理不变。邻位取代打破了这个前提，要用 Taft 那样把位阻分出来的办法（见 6.2.2）。' }
    ];

    function fit(active) {
      var n = active.length, sx = 0, sy = 0, sxx = 0, sxy = 0;
      active.forEach(function (p) { sx += p.x; sy += p.y; sxx += p.x * p.x; sxy += p.x * p.y; });
      var slope = (n * sxy - sx * sy) / (n * sxx - sx * sx), intercept = (sy - slope * sx) / n;
      var mean = sy / n, sse = 0, sst = 0;
      active.forEach(function (p) { sse += Math.pow(p.y - intercept - slope * p.x, 2); sst += Math.pow(p.y - mean, 2); });
      return { slope: slope, intercept: intercept, r2: 1 - sse / sst, n: n };
    }

    function plot(all, result) {
      var w = 600, h = 340, left = 56, right = 20, top = 16, bottom = 46;
      var x0 = -0.4, x1 = 1.4, y0 = -1, y1 = 4;
      // 左下角几个点靠得近，标签逐个错开
      var offsets = { 'p-OCH3': [0, -10, 'middle'], 'p-CH3': [-8, 17, 'end'], 'm-CH3': [5, 19, 'start'], 'H': [9, -6, 'start'] };
      function px(x) { return left + (x - x0) / (x1 - x0) * (w - left - right); }
      function py(y) { return h - bottom - (y - y0) / (y1 - y0) * (h - top - bottom); }
      var out = '<svg class="ch06-plot" viewBox="0 0 ' + w + ' ' + h + '" role="img" aria-label="取代苯酚的 Hammett 图">';
      [-1, 0, 1, 2, 3, 4].forEach(function (y) { out += '<line x1="' + left + '" x2="' + (w - right) + '" y1="' + py(y) + '" y2="' + py(y) + '" stroke="' + GRID + '"/><text x="' + (left - 8) + '" y="' + (py(y) + 4) + '" text-anchor="end" font-size="12" fill="' + MUTED + '">' + y + '</text>'; });
      [0, 0.5, 1].forEach(function (x) { out += '<text x="' + px(x) + '" y="' + (h - bottom + 18) + '" text-anchor="middle" font-size="12" fill="' + MUTED + '">' + x.toFixed(1) + '</text>'; });
      out += '<text x="' + ((left + w - right) / 2) + '" y="' + (h - 8) + '" text-anchor="middle" font-size="12.5" fill="' + INK + '">取代基常数</text>';
      out += '<text x="14" y="' + ((top + h - bottom) / 2) + '" text-anchor="middle" font-size="12.5" fill="' + INK + '" transform="rotate(-90 14 ' + ((top + h - bottom) / 2) + ')">pKa(苯酚) − pKa(取代苯酚)</text>';
      if (result) out += '<line x1="' + px(x0) + '" y1="' + py(result.intercept + result.slope * x0) + '" x2="' + px(x1) + '" y2="' + py(result.intercept + result.slope * x1) + '" stroke="' + BLUE + '" stroke-width="2"/>';
      all.forEach(function (p) {
        out += '<circle cx="' + px(p.x) + '" cy="' + py(p.y) + '" r="6" fill="' + (p.on ? INK : '#fff') + '" stroke="' + (p.on ? '#fff' : MUTED) + '" stroke-width="1.5"/>';
        var place = offsets[p.label] || [9, 15, 'start'];
        out += '<text x="' + (px(p.x) + place[0]) + '" y="' + (py(p.y) + place[1]) + '" text-anchor="' + place[2] + '" font-size="11.5" fill="' + (p.on ? INK : MUTED) + '">' + p.label.replace('CH3', 'CH₃').replace('NO2', 'NO₂') + '</text>';
      });
      return out + '</svg>';
    }

    function draw() {
      var all = points.map(function (p) {
        var useMinus = state.minus && p.sigma_minus !== p.sigma;
        return { label: p.label, x: useMinus ? p.sigma_minus : p.sigma, y: pka0 - p.pKa, on: !state.off[p.label] };
      });
      var active = all.filter(function (p) { return p.on; });
      var result = active.length >= 3 ? fit(active) : null;
      var body = '<p class="section-lab-lead">任务：用 苯酚及 7 个取代物作等权拟合 ΔpKa = b + ρσ（自由截距）。点取代基可以把它移出或放回拟合；再切换对位硝基用 σ 还是 σ⁻，看 ρ 和 R² 怎样变。</p>';
      body += '<div class="ch06-row" role="group" aria-label="参与拟合的取代基"><span>参与拟合</span>' + all.map(function (p) {
        return '<button type="button" class="section-lab-chip' + (p.on ? ' is-selected' : '') + '" data-action="hammett-toggle" data-id="' + p.label + '" aria-pressed="' + p.on + '">' + p.label + '</button>';
      }).join('') + '</div>';
      body += '<div class="ch06-row"><span>对位硝基的横坐标</span><button type="button" class="section-lab-toggle' + (!state.minus ? ' is-selected' : '') + '" data-action="hammett-sigma" data-id="plain" aria-pressed="' + (!state.minus) + '">σ = 0.78</button><button type="button" class="section-lab-toggle' + (state.minus ? ' is-selected' : '') + '" data-action="hammett-sigma" data-id="minus" aria-pressed="' + state.minus + '">σ⁻ = 1.27</button></div>';
      body += plot(all, result);
      body += result ? '<div class="ch06-stats"><div><b>' + fmt(result.slope, 3) + '</b><span>反应常数 ρ（斜率）</span></div><div><b>' + fmt(result.intercept, 3) + '</b><span>截距 b</span></div><div><b>' + fmt(result.r2, 3) + '</b><span>R²</span></div><div><b>' + result.n + '</b><span>参与拟合的点数</span></div></div>' : feedback('warning', '点太少', '本练习至少留 3 个点，以便检查残差。');
      body += '<p class="section-lab-caption">苯酚电离后负电荷在氧上，对位硝基可以通过共振直接分散它，稳定作用比苯甲酸体系里更强。σ 是用苯甲酸定义的，所以低估了这个点；σ⁻ 标度用过酚类数据，拟合改善不能视为独立验证。</p>';
      var pick = chosen(ortho, state.ortho);
      body += '<p class="ch06-step">迁移　邻氯苯酚的 pKa 能用这条直线预测吗？</p>' + choices('hammett-ortho', ortho, state.ortho, '迁移判断');
      if (pick) body += feedback(pick.good ? 'success' : 'warning', pick.good ? '判断正确' : '再想一想', pick.why);
      root.innerHTML = shell('6.2 物理有机参数', 'Hammett 工作台', '目标：ρ 是从数据里拟合出来的，它只在同一机理的范围内有意义。', body + resetButton('hammett-reset'));
    }

    root.onclick = function (event) {
      var target = event.target.closest('[data-action]');
      if (!target || !root.contains(target)) return;
      var action = target.getAttribute('data-action'), id = target.getAttribute('data-id');
      if (action === 'hammett-toggle') state.off[id] = !state.off[id];
      if (action === 'hammett-sigma') state.minus = id === 'minus';
      if (action === 'hammett-ortho') state.ortho = id;
      if (action === 'hammett-reset') { clear('hammett'); state = JSON.parse(JSON.stringify(initial)); draw(); return; }
      save('hammett', state); draw();
    };
    draw();
  }

  /* ------------------------------------------------------------ 6.3 描述符审查台 */
  function descriptorLab(root) {
    var d = data();
    if (!d) { missing(root, '6.3 描述符'); return; }
    var mols = d.isomers;
    var initial = { picked: [], found: {} };
    var state = read('descriptor', initial);
    var columns = [['MolWt', '分子量'], ['HBD', '氢键供体数'], ['HBA', '氢键受体数'], ['TPSA', 'TPSA / Å²'], ['CrippenLogP', 'Crippen logP']];

    function draw() {
      var body = '<p class="section-lab-lead">任务：C₄H₁₀O 有 8 个异构体（2-丁醇算作一对对映体）。任选两个，看哪些描述符分不开它们。目标是找出两类“碰撞”：描述符完全相同而沸点相差 10 °C 以上的一对，以及沸点相同、需手性识别手段区分的一对。</p>';
      body += '<div class="ch06-row" role="group" aria-label="选择两个分子">' + mols.map(function (m, i) {
        var on = state.picked.indexOf(i) >= 0;
        return '<button type="button" class="section-lab-chip' + (on ? ' is-selected' : '') + '" data-action="descriptor-pick" data-id="' + i + '" aria-pressed="' + on + '">' + m.name + '</button>';
      }).join('') + '</div>';
      if (state.picked.length === 2) {
        var a = mols[state.picked[0]], b = mols[state.picked[1]];
        var sameBasic = ['MolWt', 'HBD', 'HBA', 'TPSA'].every(function (k) { return a[k] === b[k]; });
        var sameAll = sameBasic && a.CrippenLogP === b.CrippenLogP;
        var gap = Math.abs(a.boiling_point_C - b.boiling_point_C);
        body += '<div class="ch06-scroll"><table class="ch06-table"><thead><tr><th>量</th><th>' + a.name + '</th><th>' + b.name + '</th></tr></thead><tbody>';
        columns.forEach(function (c) { var same = a[c[0]] === b[c[0]]; body += '<tr><td>' + c[1] + '</td><td class="' + (same ? 'is-same' : '') + '">' + a[c[0]] + '</td><td class="' + (same ? 'is-same' : '') + '">' + b[c[0]] + '</td></tr>'; });
        body += '<tr><td>正常沸点 / °C</td><td>' + a.boiling_point_C + '</td><td>' + b.boiling_point_C + '</td></tr></tbody></table></div>';
        if (sameAll && gap === 0) {
          state.found.chiral = true;
          body += feedback('success', '找到第二类碰撞', '这是一对对映体。5 个描述符全同，沸点也相同，所以对沸点任务，这一对没有显示超出容差的冲突。换成手性色谱柱上的保留时间，若要预测不同顺序就需区分，这 5 个量一个也帮不上。');
        } else if (sameAll && gap >= 10) {
          state.found.boiling = true;
          body += feedback('success', '找到第一类碰撞', '5 个描述符全同，沸点却差 ' + fmt(gap, 1) + ' °C。模型拿到相同的输入，只能给出相同的预测。要分开它们，得加入能反映支化或取代位置的信息。');
        } else if (sameBasic && !sameAll) {
          body += feedback('warning', '前 4 个量相同，logP 不同', '分子量、氢键数和 TPSA 只看得出“醇还是醚”。Crippen logP 按原子类型加和，能分出一部分支化差别。沸点差 ' + fmt(gap, 1) + ' °C。');
        } else if (sameAll) {
          body += feedback('warning', '描述符相同，沸点差不到 10 °C', '这也是一次碰撞，只是性质差别小。沸点差 ' + fmt(gap, 1) + ' °C。再找差别更大的一对。');
        } else {
          body += feedback('warning', '这一对分得开', '至少有一个描述符不同（表中未标底色的行）。沸点差 ' + fmt(gap, 1) + ' °C。换一对试试。');
        }
        save('descriptor', state);
      }
      body += '<p class="section-lab-caption">进度：<span class="' + (state.found.boiling ? 'ch06-done' : '') + '">描述符相同、沸点差 10 °C 以上 ' + (state.found.boiling ? '✓ 已找到' : '未找到') + '</span>　<span class="' + (state.found.chiral ? 'ch06-done' : '') + '">沸点相同的对映体 ' + (state.found.chiral ? '✓ 已找到' : '未找到') + '</span></p>';
      if (state.found.boiling && state.found.chiral) body += '<div class="section-lab-callout">同一组描述符，对沸点任务丢了支化信息，对手性色谱任务丢了手性。表示够不够用，离开任务没法回答。</div>';
      root.innerHTML = shell('6.3 描述符', '描述符审查台', '目标：全局描述符保留了大小和极性，丢了取代位置和立体。', body + resetButton('descriptor-reset'));
    }

    root.onclick = function (event) {
      var target = event.target.closest('[data-action]');
      if (!target || !root.contains(target)) return;
      var action = target.getAttribute('data-action');
      if (action === 'descriptor-reset') { clear('descriptor'); state = JSON.parse(JSON.stringify(initial)); draw(); return; }
      if (action === 'descriptor-pick') {
        var id = Number(target.getAttribute('data-id')), at = state.picked.indexOf(id);
        if (at >= 0) state.picked.splice(at, 1); else { state.picked.push(id); if (state.picked.length > 2) state.picked.shift(); }
        save('descriptor', state); draw();
      }
    };
    draw();
  }

  /* ------------------------------------------------------------ 6.4 指纹碰撞台 */
  function fingerprintLab(root) {
    var d = data();
    if (!d) { missing(root, '6.4 指纹'); return; }
    var pairs = d.fingerprints;
    var initial = { pair: pairs[0].id, radius: 2, count: false, stereo: false, verdict: {} };
    var state = read('fingerprint', initial);
    var explain = {
      alkanes: '两条链含有的局部环境种类相同，只是中间 CH₂ 的个数不同。位型只记“有没有”，所以分不开；计数型记个数，就能分开。本面板半径 1–3 的位型均相同，增至半径 4 时已能区分。',
      alkene: '顺反异构的差别在双键两侧的相对位置。打开立体选项后，指纹里才有这条信息。',
      butanol: '对映体只有手性不同。打开立体选项后，手性碳的标识符里多了 R 或 S，指纹才不同。',
      sulfoxide: '这一对的手性中心是硫。RDKit 的 Morgan 指纹只在一部分情形下写入手性标签，这里的硫没有被写入，所以面板中 S=O 写法的全部设置都分不开。要区分它们，得用立体 SMILES 或保留镜像差异的三维表示。',
      rings: '同型边和元素初始化下，颜色细化分不开这对图。RDKit 默认按覆盖键去冗余，半径 3 计数型开始不同，保留冗余环境时仍相同。'
    };

    function current() { return pairs.filter(function (p) { return p.id === state.pair; })[0]; }
    function value(pair) { return pair.tanimoto['r' + state.radius + '-' + (state.stereo ? 'stereo' : 'plain') + '-' + (state.count ? 'count' : 'bit')]; }

    function draw() {
      var pair = current(), t = value(pair);
      var separable = Object.keys(pair.tanimoto).some(function (k) { return pair.tanimoto[k] < 1; });
      var claimed = state.verdict[pair.id] === 'claimed';
      if (t < 1 || (claimed && !separable)) state.verdict[pair.id] = 'ok';
      var body = '<p class="section-lab-lead">任务：下面 5 对分子，每一对都是不同的物质。调半径、类型和立体选项，为每一对找到一组能把它们分开的设置（Tanimoto 小于 1）；如果认定怎么调都分不开，点“这一对分不开”。</p>';
      body += '<div class="section-lab-tabs" role="group" aria-label="分子对">' + pairs.map(function (p) {
        var on = p.id === state.pair, mark = state.verdict[p.id] === 'ok' ? ' ✓' : '';
        return '<button type="button" class="section-lab-tab' + (on ? ' is-selected' : '') + '" data-action="fp-pair" data-id="' + p.id + '" aria-pressed="' + on + '">' + p.name + mark + '</button>';
      }).join('') + '</div>';
      body += '<p class="section-lab-caption"><code>' + pair.smiles[0] + '</code>　<code>' + pair.smiles[1] + '</code>　' + pair.note + '</p>';
      body += '<div class="ch06-row" role="group" aria-label="半径"><span>半径</span>' + [1, 2, 3].map(function (r) { return '<button type="button" class="section-lab-chip' + (state.radius === r ? ' is-selected' : '') + '" data-action="fp-radius" data-id="' + r + '" aria-pressed="' + (state.radius === r) + '">' + r + '</button>'; }).join('') + '</div>';
      body += '<div class="ch06-row" role="group" aria-label="类型"><span>类型</span><button type="button" class="section-lab-toggle' + (!state.count ? ' is-selected' : '') + '" data-action="fp-type" data-id="bit" aria-pressed="' + (!state.count) + '">位型</button><button type="button" class="section-lab-toggle' + (state.count ? ' is-selected' : '') + '" data-action="fp-type" data-id="count" aria-pressed="' + state.count + '">计数型</button><span>立体</span><button type="button" class="section-lab-toggle' + (!state.stereo ? ' is-selected' : '') + '" data-action="fp-stereo" data-id="off" aria-pressed="' + (!state.stereo) + '">不含</button><button type="button" class="section-lab-toggle' + (state.stereo ? ' is-selected' : '') + '" data-action="fp-stereo" data-id="on" aria-pressed="' + state.stereo + '">包含</button></div>';
      body += '<div class="ch06-stats"><div><b>' + fmt(t, 3) + '</b><span>Tanimoto 相似度（2048 位）</span></div><div><b>' + (t < 1 ? '分得开' : '分不开') + '</b><span>当前设置下</span></div></div>';
      if (t < 1) body += feedback('success', '这组设置能分开这一对', explain[pair.id]);
      else if (!separable && state.verdict[pair.id] === 'ok') body += feedback('success', '本面板中均分不开', explain[pair.id]);
      else if (claimed) body += feedback('warning', '还有设置能分开', '再试试别的半径、计数型或立体选项。');
      body += '<div class="section-lab-actions"><button type="button" class="section-lab-primary" data-action="fp-claim">这一对分不开</button><button type="button" class="section-lab-secondary" data-action="fp-reset">重置，重新来</button></div>';
      var solved = pairs.filter(function (p) { return state.verdict[p.id] === 'ok'; }).length;
      body += '<p class="section-lab-caption">已解决 ' + solved + ' / ' + pairs.length + ' 对。</p>';
      if (solved === pairs.length) body += '<div class="section-lab-callout">5 对分子，分不开的原因有 4 种：个数、双键立体、手性、环系。没有哪一组设置对所有任务都够用，有一对在本面板的设置下无法区分。</div>';
      save('fingerprint', state);
      root.innerHTML = shell('6.4 分子指纹', '指纹碰撞台', '目标：分清“设置不对”和“这种表示里在当前编码下缺少这条信息”。', body);
    }

    root.onclick = function (event) {
      var target = event.target.closest('[data-action]');
      if (!target || !root.contains(target)) return;
      var action = target.getAttribute('data-action'), id = target.getAttribute('data-id');
      if (action === 'fp-pair') state.pair = id;
      if (action === 'fp-radius') state.radius = Number(id);
      if (action === 'fp-type') state.count = id === 'count';
      if (action === 'fp-stereo') state.stereo = id === 'on';
      if (action === 'fp-claim' && state.verdict[state.pair] !== 'ok') state.verdict[state.pair] = 'claimed';
      if (action === 'fp-reset') { clear('fingerprint'); state = JSON.parse(JSON.stringify(initial)); }
      draw();
    };
    draw();
  }

  /* ------------------------------------------------------------ 6.5 WL 颜色传递台 */
  function wlLab(root) {
    var d = data();
    if (!d) { missing(root, '6.5 分子图'); return; }
    var graphs = d.graphs;
    var initial = { rounds: 0, answer: '' };
    var state = read('wl', initial);
    var palette = [BLUE, ORANGE, AQUA, '#eda100', '#6250d6', '#e34948'];
    var letters = 'abcdefgh';
    var fixes = [
      { id: 'deeper', label: '再多叠几层消息传递', good: false, why: '颜色已经稳定，再传多少轮结果都不变。层数解决的是“看得不够远”，解决不了“两个图的邻域结构本来就一样”。' },
      { id: 'pool', label: '把求和池化换成平均或最大值', good: false, why: '池化之前，两个分子的节点颜色集合已经相同。无论怎样汇总，输出都一样。' },
      { id: 'feature', label: '给原子加上“所在环的大小”这类特征，或者加入三维距离', good: true, why: '十氢萘的原子在六元环上，联环戊烷的在五元环上。把环大小写进初始特征，第 0 轮颜色就不同了。三维距离也能区分它们。这正是 6.5.2 强调特征设计的原因。' }
    ];

    function neighbours(graph) {
      var list = graph.nodes.map(function () { return []; });
      graph.edges.forEach(function (e) { list[e[0]].push(e[1]); list[e[1]].push(e[0]); });
      return list;
    }

    function refine(rounds) {
      var adj = graphs.map(neighbours);
      var colors = graphs.map(function (g) { return g.nodes.map(function () { return 'C'; }); });
      var stableAt = null;
      for (var r = 0; r < rounds; r += 1) {
        var next = colors.map(function (c, gi) {
          return c.map(function (own, i) { return own + '(' + adj[gi][i].map(function (j) { return c[j]; }).sort().join(',') + ')'; });
        });
        var before = {}, after = {};
        colors.forEach(function (c) { c.forEach(function (v) { before[v] = 1; }); });
        next.forEach(function (c) { c.forEach(function (v) { after[v] = 1; }); });
        if (stableAt === null && Object.keys(before).length === Object.keys(after).length) stableAt = r;
        colors = next;
      }
      // 给颜色排一个固定的字母顺序，与图 6-4 一致：连接数多的在前，其次是与三连接原子相邻的
      var names = {};
      colors.forEach(function (c, gi) {
        c.forEach(function (v, i) {
          if (names[v]) return;
          var near = adj[gi][i].filter(function (j) { return adj[gi][j].length === 3; }).length;
          names[v] = [-adj[gi][i].length, -near];
        });
      });
      var order = Object.keys(names).sort(function (a, b) {
        return names[a][0] - names[b][0] || names[a][1] - names[b][1] || (a < b ? -1 : 1);
      });
      var index = {};
      order.forEach(function (v, i) { index[v] = i; });
      return { ids: colors.map(function (c) { return c.map(function (v) { return index[v]; }); }), kinds: order.length, stableAt: stableAt };
    }

    function picture(graph, ids) {
      var w = 280, h = 200, pad = 34;
      var top = Math.max.apply(null, graph.nodes.map(function (n) { return n.y; }));
      function px(v) { return pad + v * (w - 2 * pad); }
      function py(v) { return h - pad - (v + (1 - top) / 2) * (h - 2 * pad); }      // 竖直方向居中
      var out = '<svg class="ch06-plot" viewBox="0 0 ' + w + ' ' + h + '" role="img" aria-label="' + graph.name + ' 的重原子图">';
      graph.edges.forEach(function (e) { out += '<line x1="' + px(graph.nodes[e[0]].x) + '" y1="' + py(graph.nodes[e[0]].y) + '" x2="' + px(graph.nodes[e[1]].x) + '" y2="' + py(graph.nodes[e[1]].y) + '" stroke="' + INK + '" stroke-width="2"/>'; });
      graph.nodes.forEach(function (n, i) {
        var k = ids[i];
        out += '<circle cx="' + px(n.x) + '" cy="' + py(n.y) + '" r="13" fill="' + palette[k % palette.length] + '" stroke="#fff" stroke-width="2"/><text x="' + px(n.x) + '" y="' + (py(n.y) + 4.5) + '" text-anchor="middle" font-size="12.5" font-weight="700" fill="' + (k % palette.length === 2 || k % palette.length === 3 ? INK : '#fff') + '">' + letters[k] + '</text>';
      });
      return out + '</svg>';
    }

    function histogram(ids, kinds) {
      var counts = [];
      for (var k = 0; k < kinds; k += 1) counts.push(0);
      ids.forEach(function (k) { counts[k] += 1; });
      return counts;
    }

    function draw() {
      var result = refine(state.rounds);
      var hist = result.ids.map(function (ids) { return histogram(ids, result.kinds); });
      var same = hist[0].join(',') === hist[1].join(',');
      var stable = result.stableAt !== null;
      var body = '<p class="section-lab-lead">任务：十氢萘和联环戊烷都是 C₁₀H₁₈。开始时所有碳原子同色。每点一次“传递一轮”，每个原子就把自己的颜色和邻居颜色的组合换成一种新颜色。看两个分子的颜色统计什么时候出现差别。</p>';
      body += '<div class="ch06-pair">' + graphs.map(function (g, i) { return '<figure>' + picture(g, result.ids[i]) + '<figcaption>' + g.name + '</figcaption></figure>'; }).join('') + '</div>';
      body += '<div class="ch06-scroll"><table class="ch06-table"><thead><tr><th>颜色</th>' + hist[0].map(function (_, k) { return '<th>' + letters[k] + '</th>'; }).join('') + '</tr></thead><tbody>' + graphs.map(function (g, i) { return '<tr><td>' + g.name + '</td>' + hist[i].map(function (c) { return '<td>' + c + '</td>'; }).join('') + '</tr>'; }).join('') + '</tbody></table></div>';
      body += '<div class="section-lab-actions"><button type="button" class="section-lab-primary" data-action="wl-step"' + (state.rounds >= 6 ? ' disabled' : '') + '>传递一轮</button><button type="button" class="section-lab-secondary" data-action="wl-reset">重置，重新来</button></div>';
      body += '<p class="section-lab-caption">已传递 ' + state.rounds + ' 轮。两个分子的颜色统计' + (same ? '相同' : '不同') + '。</p>';
      if (stable && state.rounds > result.stableAt) {
        body += feedback('warning', '颜色不再细分，两个分子仍然分不开', '第 ' + result.stableAt + ' 轮以后颜色种类不再增加。三种颜色分别对应：连 3 个碳的 CH（2 个）、与它相邻的 CH₂（4 个）、只与 CH₂ 相邻的 CH₂（4 个），两个分子完全一样。在初始特征相同、边同型的条件下，标准消息传递网络的分辨能力不超过这个过程。');
        var pick = chosen(fixes, state.answer);
        body += '<p class="ch06-step">迁移　要让图模型区分这两个分子，下面哪一项有效？</p>' + choices('wl-answer', fixes, state.answer, '迁移判断');
        if (pick) body += feedback(pick.good ? 'success' : 'warning', pick.good ? '判断正确' : '这一项没有用', pick.why);
      }
      root.innerHTML = shell('6.5 分子图', 'WL 颜色传递台', '目标：亲手看到消息传递的分辨上限。', body);
    }

    root.onclick = function (event) {
      var target = event.target.closest('[data-action]');
      if (!target || !root.contains(target)) return;
      var action = target.getAttribute('data-action');
      if (action === 'wl-step' && state.rounds < 6) state.rounds += 1;
      if (action === 'wl-answer') state.answer = target.getAttribute('data-id');
      if (action === 'wl-reset') { clear('wl'); state = JSON.parse(JSON.stringify(initial)); draw(); return; }
      save('wl', state); draw();
    };
    draw();
  }

  /* ------------------------------------------------------------ 6.6 构象与镜像台 */
  function conformerLab(root) {
    var d = data();
    if (!d) { missing(root, '6.6 三维表示'); return; }
    var initial = { dg: 1.0, temp: 300, mirrored: false, answer: '' };
    var state = read('conformer', initial);
    var R = 1.987204e-3;
    var options = [
      { id: 'yes', label: '能，距离矩阵包含了全部三维信息', good: false, why: '镜像前后所有原子间距离都不变，两个对映体的距离矩阵完全相同。输入相同，输出只能相同。' },
      { id: 'no', label: '不能，需要带符号的量，例如带符号的体积或扭转角', good: true, why: '距离对镜像不变，带符号的体积和扭转角在镜像下变号。要让模型感知手性，输入里必须有这类量，或者显式给出手性标记。' }
    ];

    function population(dg, temp) { var ratio = Math.exp(dg / (R * temp)); return { ratio: ratio, low: ratio / (1 + ratio), high: 1 / (1 + ratio) }; }

    function draw(mode) {
      var p = population(state.dg, state.temp), under = population(state.dg - 1, state.temp), over = population(state.dg + 1, state.temp);
      var body = '<p class="section-lab-lead">任务一：一个分子有两个构象，自由能相差 ΔG。跟踪原先较低的指定构象，允许实际能级反转。拖动滑块，看它们各占多少，再看能量算错 1 kcal/mol 时占比会偏到哪里。</p>';
      body += '<div class="ch06-slider"><label for="ch06-dg">能量差 ΔG：' + fmt(state.dg, 1) + ' kcal/mol</label><input id="ch06-dg" type="range" min="0" max="3" step="0.1" value="' + state.dg + '" data-input="dg"><label for="ch06-temp">温度：' + state.temp + ' K</label><input id="ch06-temp" type="range" min="200" max="400" step="1" value="' + state.temp + '" data-input="temp"></div>';
      body += '<div class="ch06-bar" role="img" aria-label="两个构象的占比"><span style="width:' + (p.low * 100) + '%;background:' + BLUE + '">' + fmt(p.low * 100, 0) + '%</span><span style="width:' + (p.high * 100) + '%;background:' + ORANGE + '">' + (p.high > 0.07 ? fmt(p.high * 100, 0) + '%' : '') + '</span></div>';
      body += '<div class="ch06-stats"><div><b>' + fmt(p.low * 100, 1) + '%</b><span>指定构象的估计占比</span></div><div><b>' + fmt(p.ratio, 2) + '</b><span>低能与高能构象之比</span></div><div><b>' + fmt(under.low * 100, 1) + '%–' + fmt(over.low * 100, 1) + '%</b><span>ΔG 偏差 ±1 kcal/mol 时的占比范围</span></div></div>';
      body += '<p class="section-lab-caption">布居比 r = exp(ΔG / RT)，指定构象占比为 r/(1+r)。±1 kcal/mol 仅为演示设定。</p>';
      body += '<p class="ch06-step">任务二：对 (R)-2-丁醇的一个计算构象取镜像，哪些量变了？</p>';
      body += '<div class="ch06-row"><button type="button" class="section-lab-toggle' + (!state.mirrored ? ' is-selected' : '') + '" data-action="conformer-mirror" data-id="off" aria-pressed="' + (!state.mirrored) + '">原构象</button><button type="button" class="section-lab-toggle' + (state.mirrored ? ' is-selected' : '') + '" data-action="conformer-mirror" data-id="on" aria-pressed="' + state.mirrored + '">镜像后</button></div>';
      body += '<div class="ch06-stats"><div><b>' + (state.mirrored ? '(S)' : '(R)') + '</b><span>手性中心的构型</span></div><div><b>' + fmt(d.mirror.distance_difference, 1) + ' Å</b><span>与原构象的距离矩阵最大差</span></div><div><b>' + fmt(state.mirrored ? d.mirror.volume_mirrored : d.mirror.volume, 2) + ' Å³</b><span>手性中心处的带符号体积</span></div></div>';
      var pick = chosen(options, state.answer);
      body += '<p class="ch06-step">迁移　只把孤立溶质的镜像对应构象的原子间距离作为输入的模型，能预测一对对映体在手性柱上谁先出峰吗？</p>' + choices('conformer-answer', options, state.answer, '迁移判断');
      if (pick) body += feedback(pick.good ? 'success' : 'warning', pick.good ? '判断正确' : '再想一想', pick.why);
      var html = shell('6.6 三维表示', '构象与镜像台', '目标：判断能量误差和对称性的影响。', body + resetButton('conformer-reset'));
      if (mode === 'slide') {
        var temp = document.createElement('div');
        temp.innerHTML = html;
        ['.ch06-bar','.ch06-stats','label[for="ch06-dg"]','label[for="ch06-temp"]'].forEach(function (sel) {
          root.querySelector(sel).innerHTML = temp.querySelector(sel).innerHTML;
        });
      } else root.innerHTML = html;
    }

    root.oninput = function (event) {
      var key = event.target.getAttribute('data-input');
      if (!key) return;
      state[key] = Number(event.target.value);
      save('conformer', state); draw('slide');


    };
    root.onclick = function (event) {
      var target = event.target.closest('[data-action]');
      if (!target || !root.contains(target)) return;
      var action = target.getAttribute('data-action');
      if (action === 'conformer-mirror') state.mirrored = target.getAttribute('data-id') === 'on';
      if (action === 'conformer-answer') state.answer = target.getAttribute('data-id');
      if (action === 'conformer-reset') { clear('conformer'); state = JSON.parse(JSON.stringify(initial)); draw(); return; }
      save('conformer', state); draw();
    };
    draw();
  }

  /* ------------------------------------------------------------ 6.7 划分实验台 */
  function splitLab(root) {
    var d = data();
    if (!d) { missing(root, '6.7 划分与适用域'); return; }
    var models = [['descriptor_ridge', '描述符 + Ridge'], ['descriptor_rf', '描述符 + 随机森林'], ['morgan_ridge', 'Morgan + Ridge'], ['morgan_rf', 'Morgan + 随机森林']];
    var initial = { model: 'morgan_rf', filter: 'all', answer: '' };
    var state = read('split', initial);
    var options = [
      { id: 'random', label: '随机划分的均值，因为它最稳定', good: false, why: '随机划分的测试分子在训练集里大多有同骨架的近邻。它回答的是“同类分子上的误差”，稳定，但答非所问。' },
      { id: 'best', label: '骨架划分里误差最小的那一次', good: false, why: '那一次只是碰巧留出了容易的骨架。挑最好的一次报告，等于用测试集选结果。' },
      { id: 'range', label: '骨架划分 30 次的均值和范围，并说明测试集是否含大骨架组', good: true, why: '骨架划分的难度取决于留出了哪些骨架。把无环分子或苯环这两个大组整组留出时，Morgan 模型的误差明显更大。均值、范围和分层三样一起给，读者才知道这个数的适用条件。' }
    ];

    function series(split) {
      var s = d.esol.repeats[split][state.model];
      var keep = s.rmse.map(function (_, i) { return split !== 'scaffold' || state.filter === 'all' || (state.filter === 'large') === (s.large[i] === 1); });
      return { rmse: s.rmse.filter(function (_, i) { return keep[i]; }), large: s.large.filter(function (_, i) { return keep[i]; }) };
    }

    function stats(values) {
      if (!values.length) return null;
      var mean = values.reduce(function (a, b) { return a + b; }, 0) / values.length;
      var sd = values.length > 1 ? Math.sqrt(values.reduce(function (a, b) { return a + Math.pow(b - mean, 2); }, 0) / (values.length - 1)) : 0;
      return { mean: mean, sd: sd, min: Math.min.apply(null, values), max: Math.max.apply(null, values), n: values.length };
    }

    function plot(random, scaffold) {
      var w = 600, h = 300, left = 52, right = 16, top = 14, bottom = 44, y0 = 0.5, y1 = 2.3;
      function py(v) { return h - bottom - (v - y0) / (y1 - y0) * (h - top - bottom); }
      var out = '<svg class="ch06-plot" viewBox="0 0 ' + w + ' ' + h + '" role="img" aria-label="30 次划分的测试集 RMSE">';
      [0.5, 1.0, 1.5, 2.0].forEach(function (v) { out += '<line x1="' + left + '" x2="' + (w - right) + '" y1="' + py(v) + '" y2="' + py(v) + '" stroke="' + GRID + '"/><text x="' + (left - 8) + '" y="' + (py(v) + 4) + '" text-anchor="end" font-size="12" fill="' + MUTED + '">' + v.toFixed(1) + '</text>'; });
      out += '<text x="14" y="' + ((top + h - bottom) / 2) + '" text-anchor="middle" font-size="12.5" fill="' + INK + '" transform="rotate(-90 14 ' + ((top + h - bottom) / 2) + ')">测试集 RMSE（logS 单位）</text>';
      [[random, '按分子身份随机留出', 0.28], [scaffold, '按骨架留出', 0.74]].forEach(function (group) {
        var cx = left + group[2] * (w - left - right), values = group[0].rmse;
        values.forEach(function (v, i) {
          var offset = ((i * 37) % 100) / 100 * 120 - 60, big = group[0].large[i] === 1 && group[1] === '按骨架留出';
          out += '<circle cx="' + (cx + offset) + '" cy="' + py(v) + '" r="5" fill="' + (big ? ORANGE : '#fff') + '" stroke="' + (big ? '#fff' : BLUE) + '" stroke-width="1.5"/>';
        });
        var s = stats(values);
        if (s) out += '<line x1="' + (cx - 78) + '" x2="' + (cx + 78) + '" y1="' + py(s.mean) + '" y2="' + py(s.mean) + '" stroke="' + INK + '" stroke-width="2.5"/><text x="' + (cx + 84) + '" y="' + (py(s.mean) + 4) + '" font-size="12" fill="' + INK + '">' + fmt(s.mean) + '</text>';
        out += '<text x="' + cx + '" y="' + (h - 16) + '" text-anchor="middle" font-size="12.5" fill="' + INK + '">' + group[1] + '</text>';
      });
      return out + '</svg>';
    }

    function draw() {
      var random = series('random'), scaffold = series('scaffold');
      var sr = stats(random.rmse), ss = stats(scaffold.rmse);
      var body = '<p class="section-lab-lead">任务：同一批 ESOL 溶解度数据，四个模型各做了 30 次随机留出和 30 次骨架留出。选模型，再筛选骨架划分的种类，看“骨架划分的误差”这个数有多不稳定。</p>';
      body += '<div class="ch06-row" role="group" aria-label="模型"><span>模型</span>' + models.map(function (m) { return '<button type="button" class="section-lab-chip' + (state.model === m[0] ? ' is-selected' : '') + '" data-action="split-model" data-id="' + m[0] + '" aria-pressed="' + (state.model === m[0]) + '">' + m[1] + '</button>'; }).join('') + '</div>';
      body += '<div class="ch06-row" role="group" aria-label="骨架划分的筛选"><span>骨架划分只看</span>' + [['all', '全部 30 次'], ['large', '测试集含大骨架组'], ['small', '测试集不含大骨架组']].map(function (f) { return '<button type="button" class="section-lab-toggle' + (state.filter === f[0] ? ' is-selected' : '') + '" data-action="split-filter" data-id="' + f[0] + '" aria-pressed="' + (state.filter === f[0]) + '">' + f[1] + '</button>'; }).join('') + '</div>';
      body += plot(random, scaffold);
      body += '<p class="section-lab-caption">每个点是一次划分，横线是均值。橙色实心点表示这次骨架划分的测试集里有无环分子（317 条）或单苯环分子（254 条）这样的大组。</p>';
      if (sr && ss) body += '<div class="ch06-stats"><div><b>' + fmt(sr.mean) + ' ± ' + fmt(sr.sd) + '</b><span>随机留出，' + sr.n + ' 次</span></div><div><b>' + fmt(ss.mean) + ' ± ' + fmt(ss.sd) + '</b><span>骨架留出，' + ss.n + ' 次</span></div><div><b>' + fmt(ss.min) + '–' + fmt(ss.max) + '</b><span>骨架留出的范围</span></div></div>';
      else body += feedback('warning','所选组没有记录','请切换筛选或恢复完整的 30 次实验数据。');
      var pick = chosen(options, state.answer);
      body += '<p class="ch06-step">迁移　同事问：“这个模型用到新骨架的分子上，误差大概多少？”应该报哪个数？</p>' + choices('split-answer', options, state.answer, '迁移判断');
      if (pick) body += feedback(pick.good ? 'success' : 'warning', pick.good ? '判断正确' : '这个数会误导人', pick.why);
      root.innerHTML = shell('6.7 划分与适用域', '划分实验台', '目标：一个测试分数只在它对应的划分方式下有意义。', body + resetButton('split-reset'));
    }

    root.onclick = function (event) {
      var target = event.target.closest('[data-action]');
      if (!target || !root.contains(target)) return;
      var action = target.getAttribute('data-action'), id = target.getAttribute('data-id');
      if (action === 'split-model') state.model = id;
      if (action === 'split-filter') state.filter = id;
      if (action === 'split-answer') state.answer = id;
      if (action === 'split-reset') { clear('split'); state = JSON.parse(JSON.stringify(initial)); draw(); return; }
      save('split', state); draw();
    };
    draw();
  }

  // 每次操作后模块会整体重画。这里把键盘焦点放回刚才按下的那个控件，Tab 顺序不会被打断。
  function keepFocus(root) {
    root.addEventListener('click', function (event) {
      var target = event.target.closest('[data-action]');
      if (!target || !root.contains(target)) return;
      var selector = '[data-action="' + target.getAttribute('data-action') + '"]';
      ['data-id', 'data-item'].forEach(function (name) {
        if (target.hasAttribute(name)) selector += '[' + name + '="' + target.getAttribute(name) + '"]';
      });
      window.setTimeout(function () {
        var again = root.querySelector(selector + ':enabled') || root.querySelector('[data-action="wl-answer"]') || root.querySelector('button:enabled');
        if (again && document.activeElement !== again) again.focus({ preventScroll: true });
      }, 0);
    }, true);
  }

  function mountCh06Labs() {
    var roots = document.querySelectorAll('.interactive-lab[data-lab^="ch06-"]');
    if (!roots.length) return;
    installStyle();
    var renderers = {
      'ch06-triage': triageLab, 'ch06-report': reportLab, 'ch06-hammett': hammettLab, 'ch06-descriptor': descriptorLab,
      'ch06-fingerprint': fingerprintLab, 'ch06-wl': wlLab, 'ch06-conformer': conformerLab, 'ch06-split': splitLab
    };
    roots.forEach(function (root) {
      if (root.getAttribute('data-ch06-mounted') === 'true') return;
      var renderer = renderers[root.getAttribute('data-lab')];
      if (renderer) { root.setAttribute('data-ch06-mounted', 'true'); renderer(root); keepFocus(root); }
    });
  }

  // 页面在后台标签页里打开时 requestAnimationFrame 不触发，所以再用定时器补挂一次；挂载是幂等的。
  function schedule() {
    window.requestAnimationFrame(mountCh06Labs);
    window.setTimeout(mountCh06Labs, 250);
  }

  window.$docsify = window.$docsify || {};
  window.$docsify.plugins = (window.$docsify.plugins || []).concat(function (hook) {
    hook.doneEach(schedule);
    hook.mounted(schedule);
  });
  document.addEventListener('DOMContentLoaded', mountCh06Labs);
}());
