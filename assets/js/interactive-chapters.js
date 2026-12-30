/*
 * 《智能分析化学》互动教材组件
 *
 * 约定：Markdown 中放置 <section class="interactive-lab" data-lab="..."></section>。
 * 组件只在浏览器本地保存学习进度，不上传任何学生数据。
 */
(function () {
  'use strict';

  var storagePrefix = 'iac-interactive-v1:';

  function readState(key, fallback) {
    try {
      var value = window.localStorage.getItem(storagePrefix + key);
      return value ? Object.assign({}, fallback, JSON.parse(value)) : Object.assign({}, fallback);
    } catch (error) {
      return Object.assign({}, fallback);
    }
  }

  function saveState(key, value) {
    try {
      window.localStorage.setItem(storagePrefix + key, JSON.stringify(value));
    } catch (error) {
      // 无痕浏览或禁用本地存储时，互动仍可在当前页面完成。
    }
  }

  function clearState(key) {
    try {
      window.localStorage.removeItem(storagePrefix + key);
    } catch (error) {
      // 忽略本地存储不可用的情形。
    }
  }

  function countSelected(values) {
    return Object.keys(values || {}).filter(function (key) { return values[key]; }).length;
  }

  function progressDots(current, total) {
    var dots = [];
    for (var index = 0; index < total; index += 1) {
      dots.push('<span class="lab-progress-dot ' + (index < current ? 'is-done' : '') + '" aria-hidden="true"></span>');
    }
    return dots.join('');
  }

  function feedbackBox(type, title, body) {
    return '<div class="lab-feedback lab-feedback--' + type + '" role="status" aria-live="polite">'
      + '<strong>' + title + '</strong><p>' + body + '</p></div>';
  }

  function renderChapterOne(root) {
    var initial = { choices: {}, submitted: false, matches: {}, matchChecked: false };
    var state = readState('ch01-measurement-loop', initial);
    var stages = [
      {
        id: 'sample',
        short: '样品',
        title: '先界定样品代表性',
        question: '河流异味只出现在雨后。你准备怎样取样？',
        options: [
          { id: 'one', label: '在岸边取一瓶水，尽快送检', detail: '速度快，但无法判断空间、时间与采样操作造成的差异。', correct: false },
          { id: 'design', label: '设置上、下游与投诉点；记录时间；加入平行样、现场空白和保存条件', detail: '把“河水”变成有边界、可比较的样品集合。', correct: true }
        ],
        explanation: '模型只能处理进入仪器的样品，不能补回未被采到的空间异质性。代表性是整条证据链的起点。'
      },
      {
        id: 'measure',
        short: '测量',
        title: '把测量写成可复核的接口',
        question: '你希望报告“疑似污染物的浓度”。测量方案应优先补上什么？',
        options: [
          { id: 'single', label: '直接测未知样品，用单次读数与阈值比较', detail: '没有量程、空白、校准和质量控制，读数还不是可比较的浓度。', correct: false },
          { id: 'calibrated', label: '明确目标物和量程，使用空白、标准/加标、质量控制与仪器状态记录', detail: '让仪器响应能够追溯到一个有适用范围的量值。', correct: true }
        ],
        explanation: '“测到了一个信号”与“得到了一个浓度”之间，隔着校准、基质效应和仪器稳定性。'
      },
      {
        id: 'signal',
        short: '信号',
        title: '分清化学信息与测量伪影',
        question: '光谱出现宽背景和峰位轻微移动。你的第一步是？',
        options: [
          { id: 'model', label: '立刻投入复杂神经网络，让模型自动忽略异常', detail: '模型可能把背景、批次或漂移当成目标物的证据。', correct: false },
          { id: 'diagnose', label: '核对空白、标准物、重复测量与坐标轴，再决定是否校正、对齐或重测', detail: '先解释信号的来源，才知道怎样处理不会损伤化学信息。', correct: true }
        ],
        explanation: '预处理不是修图。每一步都在声明“哪些变化是无关干扰，哪些变化可能就是目标信息”。'
      },
      {
        id: 'decision',
        short: '决策',
        title: '让结论能指导行动，也能承认未知',
        question: '投诉点预测值接近行动阈值，且样品基质与校准集不同。报告应该怎样写？',
        options: [
          { id: 'number', label: '只给一个预测浓度，并直接宣布“达标”或“不达标”', detail: '一个数字掩盖了适用域之外的风险，也没有说明下一步要做什么。', correct: false },
          { id: 'conditional', label: '报告预测值、证据和不确定性；标记域外风险；建议补充确证测量或加密采样', detail: '把模型结论变成可审查、可行动的判断。', correct: true }
        ],
        explanation: '分析系统不仅要会接受或拒绝，还必须在证据不足时会说“需要补充测量”。'
      }
    ];

    function choice(stage) {
      return stages.filter(function (item) { return item.id === stage; })[0].options.filter(function (item) {
        return item.id === state.choices[stage];
      })[0];
    }

    function stageMarkup(stage, index) {
      var selected = choice(stage.id);
      var options = stage.options.map(function (option) {
        var active = state.choices[stage.id] === option.id;
        var status = state.submitted && active ? (option.correct ? ' is-correct' : ' is-incorrect') : '';
        return '<button type="button" class="lab-option' + (active ? ' is-selected' : '') + status + '" '
          + 'data-action="ch01-choice" data-stage="' + stage.id + '" data-value="' + option.id + '" '
          + 'aria-pressed="' + (active ? 'true' : 'false') + '">'
          + '<span class="lab-option-letter">' + String.fromCharCode(65 + stage.options.indexOf(option)) + '</span>'
          + '<span><strong>' + option.label + '</strong><small>' + option.detail + '</small></span></button>';
      }).join('');
      var result = '';
      if (state.submitted && selected) {
        result = feedbackBox(selected.correct ? 'success' : 'warning', selected.correct ? '这一步站得住脚' : '这一步会让结论失去支撑', stage.explanation);
      }
      return '<article class="lab-stage"><div class="lab-stage-number">' + (index + 1) + '</div><div class="lab-stage-content">'
        + '<p class="lab-stage-kicker">' + stage.short + '</p><h4>' + stage.title + '</h4><p>' + stage.question + '</p>'
        + '<div class="lab-option-grid">' + options + '</div>' + result + '</div></article>';
    }

    function matchMarkup() {
      var prompts = [
        { id: 'turbidity', label: '雨后浑浊度升高，不同采样点差别很大', answer: 'sample' },
        { id: 'drift', label: '质量控制样峰位整批向高波数移动', answer: 'measure' },
        { id: 'background', label: '未知样出现强荧光背景，目标峰几乎被覆盖', answer: 'signal' },
        { id: 'outside', label: '样品颜色与训练集完全不同，模型仍给出高置信度', answer: 'decision' }
      ];
      return prompts.map(function (item) {
        var selected = state.matches[item.id] || '';
        var checked = state.matchChecked;
        var correct = selected === item.answer;
        return '<div class="lab-match-row"><p>' + item.label + '</p><div class="lab-select-wrap"><label class="sr-only" for="ch01-' + item.id + '">选择问题先出现在哪一环</label>'
          + '<select id="ch01-' + item.id + '" data-action="ch01-match" data-id="' + item.id + '" class="' + (checked ? (correct ? ' is-correct' : ' is-incorrect') : '') + '">'
          + '<option value="">请选择</option><option value="sample"' + (selected === 'sample' ? ' selected' : '') + '>样品</option>'
          + '<option value="measure"' + (selected === 'measure' ? ' selected' : '') + '>测量</option>'
          + '<option value="signal"' + (selected === 'signal' ? ' selected' : '') + '>信号</option>'
          + '<option value="decision"' + (selected === 'decision' ? ' selected' : '') + '>模型 / 决策</option></select></div></div>';
      }).join('');
    }

    function draw() {
      var selectedCount = countSelected(state.choices);
      var correctCount = stages.filter(function (stage) {
        var selected = choice(stage.id);
        return selected && selected.correct;
      }).length;
      var closure = state.submitted
        ? feedbackBox(correctCount === 4 ? 'success' : 'warning', correctCount === 4 ? '你已形成可辩护的测量闭环' : '闭环仍有断点', correctCount === 4
          ? '你没有把 AI 当作捷径，而是把它放在代表性样品、稳定测量、可解释信号和条件化决策之间。下一步才值得讨论用什么模型。'
          : '请回看标红步骤：后续算法无法可靠弥补采样、校准或信号归因中留下的缺口。')
        : '';
      var matchResult = '';
      if (state.matchChecked) {
        var matchTotal = 4;
        var matchScore = ['turbidity', 'drift', 'background', 'outside'].filter(function (id) {
          var answers = { turbidity: 'sample', drift: 'measure', background: 'signal', outside: 'decision' };
          return state.matches[id] === answers[id];
        }).length;
        matchResult = feedbackBox(matchScore === matchTotal ? 'success' : 'warning', '归因检查：' + matchScore + ' / ' + matchTotal,
          matchScore === matchTotal ? '很好。复杂问题常跨越多个环节，但首先把失效位置说清，才能避免用“换一个算法”掩盖测量问题。' : '提示：空间异质性优先追溯到样品；峰位整体漂移优先检查测量坐标；背景属于信号问题；训练集之外的样品属于模型与决策边界。');
      }
      root.innerHTML = '<section class="lab-shell lab-shell--ch01" aria-labelledby="ch01-lab-title">'
        + '<header class="lab-header"><div><p class="lab-eyebrow">互动案例 · 约 12 分钟 · 浏览器本地保存进度</p><h3 id="ch01-lab-title">任务一：雨后河流异味，今晚能否发布风险提示？</h3>'
        + '<p>你是应急检测小组的分析负责人。请在发布建议前，为每个环节选择一条能被复核的证据路线。</p></div>'
        + '<div class="lab-progress" aria-label="已完成 ' + selectedCount + ' / 4 个测量决策">' + progressDots(selectedCount, 4) + '<span>' + selectedCount + ' / 4</span></div></header>'
        + '<div class="lab-brief"><strong>现场简报</strong><ul><li>雨后 6 小时，两个取水点出现藻腥味投诉。</li><li>目标并未完全确定；初筛光谱有弱峰，也有明显基质背景。</li><li>监管方今晚需要的不是“一个漂亮分数”，而是一份可追溯的行动建议。</li></ul></div>'
        + '<div class="lab-stage-list">' + stages.map(stageMarkup).join('') + '</div>'
        + '<div class="lab-actions"><button type="button" class="lab-primary" data-action="ch01-submit" ' + (selectedCount === 4 ? '' : 'disabled') + '>形成并审查测量闭环</button>'
        + '<button type="button" class="lab-secondary" data-action="ch01-reset">重置本题</button></div>' + closure
        + '<section class="lab-transfer"><div><p class="lab-eyebrow">迁移检查</p><h4>把失效信号放回它最先出现的位置</h4><p>同一问题可能影响后续多个环节；这里请先指出最早应被处理的位置。</p></div>'
        + '<div class="lab-match-list">' + matchMarkup() + '</div><div class="lab-actions"><button type="button" class="lab-secondary" data-action="ch01-check-match">检查归因</button></div>' + matchResult + '</section>'
        + '<aside class="lab-note"><strong>带走的原则：</strong>可信化学信息不是模型分数的同义词，而是代表性样品、稳定测量、高质量信号、适当模型和可行动解释共同构成的证据链。</aside>'
        + '</section>';
    }

    root.onclick = function (event) {
      var button = event.target.closest('[data-action]');
      if (!button || !root.contains(button)) return;
      var action = button.getAttribute('data-action');
      if (action === 'ch01-choice') {
        state.choices[button.getAttribute('data-stage')] = button.getAttribute('data-value');
        state.submitted = false;
        saveState('ch01-measurement-loop', state);
        draw();
      } else if (action === 'ch01-submit') {
        state.submitted = true;
        saveState('ch01-measurement-loop', state);
        draw();
      } else if (action === 'ch01-reset') {
        clearState('ch01-measurement-loop');
        state = Object.assign({}, initial);
        draw();
      } else if (action === 'ch01-check-match') {
        state.matchChecked = true;
        saveState('ch01-measurement-loop', state);
        draw();
      }
    };
    root.onchange = function (event) {
      var target = event.target;
      if (target && target.getAttribute('data-action') === 'ch01-match') {
        state.matches[target.getAttribute('data-id')] = target.value;
        state.matchChecked = false;
        saveState('ch01-measurement-loop', state);
        draw();
      }
    };
    draw();
  }

  function gaussian(x, center, width, height) {
    return height * Math.exp(-Math.pow((x - center) / width, 2));
  }

  function movingAverage(values, radius) {
    return values.map(function (_, index) {
      var start = Math.max(0, index - radius);
      var end = Math.min(values.length - 1, index + radius);
      var sum = 0;
      for (var point = start; point <= end; point += 1) sum += values[point];
      return sum / (end - start + 1);
    });
  }

  function spectrum(mode) {
    var points = [];
    for (var index = 0; index <= 72; index += 1) {
      var x = 400 + index * 5;
      var baseline = 0.22 + 0.00115 * (x - 400) + 0.0000011 * Math.pow(x - 590, 2);
      var peak = gaussian(x, 515, 22, 0.72) + gaussian(x, 645, 34, 1.05);
      var noise = 0.045 * Math.sin(index * 2.25) + 0.025 * Math.sin(index * 5.8);
      points.push({ x: x, y: baseline + peak + noise });
    }
    if (mode === 'baseline' || mode === 'smooth' || mode === 'normalised') {
      points = points.map(function (point) {
        var correction = 0.22 + 0.00115 * (point.x - 400) + 0.0000011 * Math.pow(point.x - 590, 2);
        return { x: point.x, y: point.y - correction };
      });
    }
    if (mode === 'smooth' || mode === 'normalised') {
      var smoothed = movingAverage(points.map(function (point) { return point.y; }), 2);
      points = points.map(function (point, index) { return { x: point.x, y: smoothed[index] }; });
    }
    if (mode === 'normalised') {
      var maximum = Math.max.apply(null, points.map(function (point) { return point.y; }));
      points = points.map(function (point) { return { x: point.x, y: point.y / maximum }; });
    }
    return points;
  }

  function plotSpectrum(mode) {
    var data = spectrum(mode);
    var width = 650;
    var height = 230;
    var pad = { left: 46, right: 18, top: 18, bottom: 34 };
    var values = data.map(function (point) { return point.y; });
    var min = Math.min.apply(null, values);
    var max = Math.max.apply(null, values);
    var range = max - min || 1;
    var path = data.map(function (point, index) {
      var x = pad.left + index * (width - pad.left - pad.right) / (data.length - 1);
      var y = height - pad.bottom - (point.y - min) / range * (height - pad.top - pad.bottom);
      return (index === 0 ? 'M' : 'L') + x.toFixed(1) + ' ' + y.toFixed(1);
    }).join(' ');
    var grid = [0.2, 0.5, 0.8].map(function (ratio) {
      var y = pad.top + ratio * (height - pad.top - pad.bottom);
      return '<line x1="' + pad.left + '" x2="' + (width - pad.right) + '" y1="' + y.toFixed(1) + '" y2="' + y.toFixed(1) + '" class="lab-gridline" />';
    }).join('');
    return '<svg class="lab-spectrum" viewBox="0 0 ' + width + ' ' + height + '" role="img" aria-label="' + ({ raw: '原始光谱，带有基线和噪声', baseline: '基线校正后的光谱', smooth: '基线校正并平滑后的光谱', normalised: '归一化后的光谱' }[mode]) + '">'
      + '<rect width="' + width + '" height="' + height + '" rx="10" class="lab-plot-bg" />' + grid
      + '<path d="' + path + '" class="lab-spectrum-line lab-spectrum-line--' + mode + '" />'
      + '<text x="' + pad.left + '" y="' + (height - 10) + '" class="lab-axis-text">400</text><text x="' + (width / 2 - 15) + '" y="' + (height - 10) + '" class="lab-axis-text">波长 / nm</text><text x="' + (width - 40) + '" y="' + (height - 10) + '" class="lab-axis-text">760</text>'
      + '<text x="14" y="24" class="lab-axis-text">强度</text></svg>';
  }

  function renderChapterTwo(root) {
    var initial = { held: {}, metadata: {}, mode: 'raw', split: '', normalise: '', checked: false };
    var state = readState('ch02-data-clinic', initial);
    var holdRecords = [
      { id: 'axis', name: 'Q-021', issue: '只有强度数组，缺失波长坐标与单位', correct: true },
      { id: 'saturation', name: 'Q-034', issue: '检测器饱和标记为 true，峰顶被削平', correct: true },
      { id: 'repeat', name: 'Q-043', issue: '完整元数据的技术重复，两个峰高度略有差异', correct: false },
      { id: 'normal', name: 'Q-052', issue: '样品、坐标、方法、批次和质控记录完整', correct: false }
    ];
    var metadata = [
      { id: 'identity', label: '样品 ID 与独立取样单位', correct: true },
      { id: 'axis', label: '坐标轴、单位与网格信息', correct: true },
      { id: 'instrument', label: '仪器、方法参数与校准状态', correct: true },
      { id: 'batch', label: '采集时间、批次与质量控制记录', correct: true },
      { id: 'reference', label: '前处理、参照方法与标签不确定度', correct: true },
      { id: 'folder', label: '文件夹颜色和电脑用户名', correct: false }
    ];
    var modes = [
      { id: 'raw', label: '原始信号', metric: '基线漂移明显；峰 / 噪声估计约 5.1', explanation: '此图告诉你“仪器看到了什么”；它不是直接送入模型的理由。' },
      { id: 'baseline', label: '校正基线', metric: '宽背景被移除；需检查宽峰是否被一并扣除', explanation: '校正假设缓慢变化主要来自背景。这个假设必须与空白、标准或机制相符。' },
      { id: 'smooth', label: '再做平滑', metric: '随机起伏变小；峰高和峰宽必须重新核验', explanation: '平滑交换的是方差与偏差。视觉更顺眼，不等于定量更准确。' },
      { id: 'normalised', label: '向量归一化', metric: '尺度信息被统一；浓度信息可能同时被删除', explanation: '归一化适用于重视相对谱形的任务；本案目标是浓度，不能把它当默认步骤。' }
    ];

    function hasCorrectSet(items, values) {
      return items.every(function (item) { return Boolean(values[item.id]) === item.correct; });
    }

    function heldMarkup(record) {
      var active = Boolean(state.held[record.id]);
      var status = state.checked ? (active === record.correct ? ' is-correct' : ' is-incorrect') : '';
      return '<button type="button" class="lab-record' + (active ? ' is-selected' : '') + status + '" data-action="ch02-hold" data-id="' + record.id + '" aria-pressed="' + active + '">'
        + '<span class="lab-checkbox" aria-hidden="true">' + (active ? '✓' : '') + '</span><span><strong>' + record.name + '</strong><small>' + record.issue + '</small></span></button>';
    }

    function metadataMarkup(item) {
      var active = Boolean(state.metadata[item.id]);
      var status = state.checked ? (active === item.correct ? ' is-correct' : ' is-incorrect') : '';
      return '<button type="button" class="lab-chip' + (active ? ' is-selected' : '') + status + '" data-action="ch02-meta" data-id="' + item.id + '" aria-pressed="' + active + '">'
        + '<span aria-hidden="true">' + (active ? '✓' : '+') + '</span> ' + item.label + '</button>';
    }

    function draw() {
      var metaScore = metadata.filter(function (item) { return Boolean(state.metadata[item.id]) === item.correct; }).length;
      var holdScore = holdRecords.filter(function (item) { return Boolean(state.held[item.id]) === item.correct; }).length;
      var splitCorrect = state.split === 'grouped';
      var normCorrect = state.normalise === 'verify';
      var readyCount = (hasCorrectSet(holdRecords, state.held) ? 1 : 0) + (hasCorrectSet(metadata, state.metadata) ? 1 : 0) + (splitCorrect ? 1 : 0) + (normCorrect ? 1 : 0);
      var mode = modes.filter(function (item) { return item.id === state.mode; })[0];
      var assessment = '';
      if (state.checked) {
        assessment = feedbackBox(readyCount === 4 ? 'success' : 'warning', readyCount === 4 ? '这批数据可以进入“受控的”建模流程' : '先修复数据对象，再训练模型', readyCount === 4
          ? '你保留了数据谱系：坏记录被隔离，元数据定义了边界，数据划分模拟未来使用场景，预处理没有被当成默认美化。接下来才能在训练集内拟合处理参数。'
          : '当前得分 ' + readyCount + ' / 4。模型训练之前，先处理未闭合的数据边界；否则再高的交叉验证分数也可能只是批次或处理流程的记忆。');
      }
      root.innerHTML = '<section class="lab-shell lab-shell--ch02" aria-labelledby="ch02-lab-title">'
        + '<header class="lab-header"><div><p class="lab-eyebrow">互动案例 · 约 15 分钟 · 浏览器本地保存进度</p><h3 id="ch02-lab-title">任务二：数据急诊室——这批光谱能进入模型吗？</h3>'
        + '<p>你接手了一批用于水样浓度建模的光谱文件。目标不是“清洗得好看”，而是判断哪些数据对象仍然可信。</p></div>'
        + '<div class="lab-progress" aria-label="已完成 ' + readyCount + ' / 4 项质量关卡">' + progressDots(readyCount, 4) + '<span>' + readyCount + ' / 4</span></div></header>'
        + '<div class="lab-brief"><strong>批次背景</strong><ul><li>数据来自两台仪器、三个采样日；目标是预测水样中某指标的浓度。</li><li>后续模型会部署到下一周的新样品，而不是只解释今天这批文件。</li><li>每一个“处理”选择，都在改变可被模型看见的化学信息。</li></ul></div>'
        + '<article class="lab-stage"><div class="lab-stage-number">1</div><div class="lab-stage-content"><p class="lab-stage-kicker">质量门 1</p><h4>先隔离无法被正确解释的记录</h4><p>请选择必须在建模前<strong>暂缓</strong>的文件。暂缓不等于删除：它意味着先回查、补测或补齐元数据。</p><div class="lab-record-grid">' + holdRecords.map(heldMarkup).join('') + '</div>'
        + (state.checked ? feedbackBox(holdScore === 4 ? 'success' : 'warning', '记录判定：' + holdScore + ' / 4', '缺少坐标轴时，强度没有物理位置；饱和时，峰顶已丢失。技术重复则是估计误差的重要证据，不应因“不完全相同”而直接删除。') : '') + '</div></article>'
        + '<article class="lab-stage"><div class="lab-stage-number">2</div><div class="lab-stage-content"><p class="lab-stage-kicker">质量门 2</p><h4>把数值放回测量语境</h4><p>哪些字段必须伴随光谱进入可建模数据对象？</p><div class="lab-chip-grid">' + metadata.map(metadataMarkup).join('') + '</div>'
        + (state.checked ? feedbackBox(metaScore === metadata.length ? 'success' : 'warning', '元数据选择：' + metaScore + ' / ' + metadata.length, '化学数据至少由数值、坐标、样品与方法元数据、误差和处理历史共同构成。电脑用户名不能界定化学含义。') : '') + '</div></article>'
        + '<article class="lab-stage"><div class="lab-stage-number">3</div><div class="lab-stage-content"><p class="lab-stage-kicker">质量门 3</p><h4>观察预处理怎样改变信号</h4><p>切换处理步骤，观察图形与解释同时发生的变化。</p><div class="lab-mode-tabs" role="tablist" aria-label="光谱处理步骤">' + modes.map(function (item) {
          return '<button type="button" role="tab" aria-selected="' + (state.mode === item.id) + '" class="lab-tab' + (state.mode === item.id ? ' is-selected' : '') + '" data-action="ch02-mode" data-id="' + item.id + '">' + item.label + '</button>';
        }).join('') + '</div><div class="lab-plot-wrap">' + plotSpectrum(state.mode) + '<div class="lab-plot-note"><strong>' + mode.metric + '</strong><p>' + mode.explanation + '</p></div></div>'
        + '<section class="lab-inline-question" aria-label="归一化判断"><h5>本案要预测<strong>绝对浓度</strong>。向量归一化能否直接作为默认步骤？</h5><div class="lab-option-grid"><button type="button" class="lab-option' + (state.normalise === 'always' ? ' is-selected' : '') + '" data-action="ch02-normalise" data-id="always" aria-pressed="' + (state.normalise === 'always') + '"><span class="lab-option-letter">A</span><span><strong>可以，曲线越统一越适合建模</strong><small>把视觉整齐误当成了量值可靠。</small></span></button><button type="button" class="lab-option' + (state.normalise === 'verify' ? ' is-selected' : '') + '" data-action="ch02-normalise" data-id="verify" aria-pressed="' + (state.normalise === 'verify') + '"><span class="lab-option-letter">B</span><span><strong>不能默认使用；先判断整体强度是否携带浓度信息，并在独立样品上验证</strong><small>预处理必须服从任务目标与验证证据。</small></span></button></div></section>'
        + (state.checked && state.normalise ? feedbackBox(normCorrect ? 'success' : 'warning', normCorrect ? '预处理边界判断正确' : '这里混淆了“整齐”与“有用”', '归一化会主动移除尺度差异。对于相对组成可能有益；对于绝对浓度，尺度恰可能是主要信息。') : '') + '</div></article>'
        + '<article class="lab-stage"><div class="lab-stage-number">4</div><div class="lab-stage-content"><p class="lab-stage-kicker">质量门 4</p><h4>让验证模拟未来，而不是记住今天</h4><p>数据来自三天、两台仪器。哪一种划分最能检验下周新样品的表现？</p><div class="lab-option-grid"><button type="button" class="lab-option' + (state.split === 'random' ? ' is-selected' : '') + (state.checked && state.split === 'random' ? ' is-incorrect' : '') + '" data-action="ch02-split" data-id="random" aria-pressed="' + (state.split === 'random') + '"><span class="lab-option-letter">A</span><span><strong>把所有扫描随机打散</strong><small>同一样品、同一批次的相似记录可能同时进入训练与测试。</small></span></button><button type="button" class="lab-option' + (state.split === 'grouped' ? ' is-selected' : '') + (state.checked && state.split === 'grouped' ? ' is-correct' : '') + '" data-action="ch02-split" data-id="grouped" aria-pressed="' + (state.split === 'grouped') + '"><span class="lab-option-letter">B</span><span><strong>按独立样品、采样日或仪器批次分组保留测试集</strong><small>让测试样品更接近真正部署时尚未见过的条件。</small></span></button></div>'
        + (state.checked && state.split ? feedbackBox(splitCorrect ? 'success' : 'warning', splitCorrect ? '划分方式符合任务边界' : '随机划分可能制造数据泄露', '测试集不应只是训练样本的近邻副本。独立单位必须由未来实际要预测的对象决定。') : '') + '</div></article>'
        + '<div class="lab-actions"><button type="button" class="lab-primary" data-action="ch02-check">执行数据入库审计</button><button type="button" class="lab-secondary" data-action="ch02-reset">重置本题</button></div>' + assessment
        + '<aside class="lab-note"><strong>带走的原则：</strong>数据清洗不是把表格变整齐，而是让每一次变换都能回答“它基于什么测量假设、可能损失什么信息、是否只在训练数据内学得”。</aside></section>';
    }

    root.onclick = function (event) {
      var button = event.target.closest('[data-action]');
      if (!button || !root.contains(button)) return;
      var action = button.getAttribute('data-action');
      var id = button.getAttribute('data-id');
      if (action === 'ch02-hold') state.held[id] = !state.held[id];
      if (action === 'ch02-meta') state.metadata[id] = !state.metadata[id];
      if (action === 'ch02-mode') state.mode = id;
      if (action === 'ch02-normalise') state.normalise = id;
      if (action === 'ch02-split') state.split = id;
      if (action === 'ch02-check') state.checked = true;
      if (action === 'ch02-reset') {
        clearState('ch02-data-clinic');
        state = Object.assign({}, initial);
      }
      saveState('ch02-data-clinic', state);
      draw();
    };
    draw();
  }

  function renderChapterFourteen(root) {
    'use strict';
    // G14. Synthetic paired spectra. No network requests or external libraries.
    const key = 'iac.ch14.transfer.v1';
    const blank = () => ({ step:0, example:0, target:0, width:4, mode:0, answers:{} });
    let s = blank(), memoryOnly = false;
    const cases = [
      ['局部波长漂移','左峰仍在 1408 nm，右峰从 1450 nm 移到 1458 nm。差谱先负后正，表明峰位改变。'],
      ['全局强度缩放','两个峰的位置不动。平坦区从 0.10 到 0.12，右峰从 0.70 到 0.84，吸光度均变为原来的 1.20 倍。'],
      ['加性基线偏移','平坦区从 0.10 到 0.20，右峰从 0.70 到 0.80。两处都增加 0.10，差谱是一条水平线。']
    ];
    const tasks = [
      ['要用目标波长附近的从仪器读数，重建主仪器的一个读数。','pds','PDS 逐点使用邻近波长。窗口限制了可用信息，也减少了待估计的系数。'],
      ['要让整段从仪器光谱都能参与重建每个主仪器读数。','ds','DS 对全谱建立映射。波长变量多、传递样品少时，需限制模型复杂度，避免过拟合。'],
      ['只有原模型的预测值和配对参照值，两者存在线性偏差。要修正最终水分读数。','sb','斜率—偏差校正直接修正预测值。它不重建光谱，也不能恢复已丢失的峰形信息。']
    ];
    const methods = {pds:'分段直接标准化（PDS）',ds:'直接标准化（DS）',sb:'斜率—偏差校正',raw:'直接套用主模型'};
    const reasons = {pds:'PDS 需要配对光谱，且把输入限制在局部窗口内。',ds:'DS 需要配对光谱，并允许使用全谱变量。',sb:'斜率—偏差只调整最终预测值，不逐点重建光谱。',raw:'直接套用可以作对照，但它没有估计任何校正关系。'};
    const decisions = {
      pred:['若以 1450 nm 为中心取 ±4 nm，能覆盖 1458 nm 的峰顶吗？',['能','不能'],1,'上界只有 1454 nm。把半窗宽调到 8 nm，再看右峰峰顶。','窗口的上界等于中心波长加半窗宽。1450 + 4 还不到 1458。'],
      fit:['传递样品已用来拟合映射。把它们换个顺序再测一次，就能当作独立测试样品。',['对','错'],1,'同一实物的重复谱仍属于原样品。测试样品要按实体隔离，不能参加拟合或调参。','改变测量顺序不会产生新样品。把同一样品的重复谱拆到两组，会泄露信息。'],
      valid:['用开发集内部的验证结果选窗宽。冻结方法和参数后，再在同一批独立从仪器样品上比较迁移前后误差。',['对','错'],0,'两种方案在同一批测试样品上使用同一组参照值，能公平比较直接套用和迁移方案。','先用开发数据选参，再封存方案。两种预测共用独立测试样品是公平配对，不是泄漏。'],
      shift:['换成麸皮后，即使两台仪器都合格，也可以直接沿用面粉的验收结论。',['对','错'],1,'麸皮改变了样品基质。应补充有参照值的代表性麸皮样品，重新评估适用范围。','仪器合格不保证新基质也适用。不要把样品的真实化学差异当作仪器误差消掉。'],
      release:['按预设的两条限值，这个方案能用于全部面粉样品吗？',['可以，整体误差已达标','暂缓，高水分组仍有偏差'],1,'总体误差达标，但高水分组平均高估 0.35 个百分点。查清原因并调整方案后，要另取独立样品复验。','高水分组的三个残差都为正，均值为 +0.35，超过 0.20。总体平均掩盖了系统性高估。'],
      record:['另一实验室要复核这个判断，哪份归档更有用？',['仅存校正后的谱和总误差','关联原始谱、样品划分、参数、模型版本和验收结果'],1,'再注明单位、仪器编号、时间、文件校验值、访问条件与许可，才能追溯处理过程。未通过的验证也要保存。','没有原始输入、划分和参数，无法复查样品泄漏或重建本次结果。FAIR 允许有条件访问。']
    };
    const groups = [['a0','a1','a2'],['b0','b1','b2','pred'],['fit','valid','shift'],['release','record']];
    const all = groups.flat(), titles=['辨认差异','选择方法','独立验证','交付判断'];
    function allowed(k,v) {
      if (/^a[012]$/.test(k)) return [0,1,2].includes(v);
      if (/^b[012]$/.test(k)) return Object.prototype.hasOwnProperty.call(methods,v);
      return Object.prototype.hasOwnProperty.call(decisions,k) && (v===0||v===1);
    }
    function correct(k) {
      if(k[0]==='a') return s.answers[k]===Number(k[1]);
      if(k[0]==='b') return s.answers[k]===tasks[Number(k[1])][1];
      return s.answers[k]===decisions[k][2];
    }
    try {
      const old=JSON.parse(localStorage.getItem(key));
      if(old) {
        for(const [k,n] of [['step',4],['example',3],['target',3],['mode',2]]) {
          if(Number.isInteger(old[k]) && old[k]>=0 && old[k]<n) s[k]=old[k];
        }
        if([2,4,6,8,10,12,14,16].includes(old.width)) s.width=old.width;
        for(const k of all) if(old.answers && allowed(k,old.answers[k])) s.answers[k]=old.answers[k];
      }
    } catch(err) {memoryOnly=true;}
    function save() {
      try {localStorage.setItem(key,JSON.stringify(s));} catch(err){memoryOnly=true;}
    }
    const q = x => root.querySelector(x);
    const count = keys=>keys.filter(correct).length;
    const has = k=>s.answers[k]!==undefined;
    const btn = (k,v,str,pressed,cl='') => `<button type="button" class="${cl}" data-do="${k}" data-v="${v}" ${pressed===null?'':'aria-pressed="'+pressed+'"'}>${str}</button>`;
    const badge=(k)=>correct(k)?' ✓':'';
    function note(k,msg) {
      return '<div role="status" aria-live="polite" class="ct-note '+(has(k)?(correct(k)?'ct-ok':'ct-warn'):'')+'">'+
        (has(k)?'<strong>'+(correct(k)?'正确。':'再想一想。')+'</strong>'+msg:'')+'</div>';
    }
    function question(k) {
      const [prompt,opts,,yes,no]=decisions[k];
      return `<fieldset class="ct-question"><legend>${prompt}</legend><div class="ct-options">${opts.map((o,i)=>btn(k,i,o,s.answers[k]===i)).join('')}</div>${note(k,correct(k)?yes:no)}</fieldset>`;
    }
    // The axis is sampled every 2 nm. The dense display curve is for readability only.
    function spectrum(x,kind,slave) {
      const gauss=(mid,w)=>Math.exp(-0.5*((x-mid)/w)**2);
      const right=1450+(slave&&kind===0?8:0);
      let y=0.10+0.31*gauss(1408,8)+0.60*gauss(right,9);
      if(slave && kind===1) y*=1.20;
      if(slave && kind===2) y+=0.10;
      return y;
    }
    function plot(kind,diff=false,windowMode='') {
      const X=x=>51+(x-1380)*4.75;
      const Y=y=>diff?140-y*310:234-y*220;
      const line=(a,b,c,d,color='#dbe6ef',dashes='')=>`<line x1="${a}" y1="${b}" x2="${c}" y2="${d}" stroke="${color}" stroke-dasharray="${dashes||'none'}"/>`;
      const label=(x,y,a,anchor='middle',c='#47617b')=>`<text x="${x}" y="${y}" text-anchor="${anchor}" fill="${c}" font-size="16">${a}</text>`;
      let body='';
      const h=windowMode==='ds'?0:s.width;
      if(windowMode==='ds'||windowMode==='pds') {
        const l=h?1450-h:1380,r=h?1450+h:1500;
        body+=`<rect x="${X(l)}" y="34" width="${X(r)-X(l)}" height="200" fill="#d6f3e9"/>`;
        for(let z=l;z<=r;z+=2) body+=`<circle cx="${X(z)}" cy="234" r="2.6" fill="#06796c"/>`;
      }
      for(const y of (diff?[-0.3,-0.15,0,0.15,0.30]:[0,0.2,0.4,0.6,0.8])) {
        body+=line(51,Y(y),621,Y(y),y===0?'#91a9bf':'#dae5ef')+label(43,Y(y)+5,y.toFixed(diff?2:1),'end');
      }
      for(let x=1380;x<=1500;x+=20) body+=label(X(x),259,x);
      body+=label(51,20,diff?'吸光度差  ΔA = Aₛ − Aₘ':'吸光度 A','start')+label(336,287,'波长 λ（nm）');
      if(kind===0&&!diff) {
        body+=line(X(1450),39,X(1450),234,'#4672c8','5 5')+line(X(1458),39,X(1458),234,'#b44b18','5 5');
        body+=label(X(1450)-4,28,'1450','end','#154fbb')+label(X(1458)+4,28,'1458','start','#ab4110');
      }
      function curve(slave) {
        let d='';
        for(let x=1380;x<=1500;x+=0.5) {
          const y=spectrum(x,kind,slave)-(diff?spectrum(x,kind,false):0);
          d+=(d?' L':'M')+X(x).toFixed(2)+' '+Y(y).toFixed(2);
        }
        return `<path fill="none" stroke-width="3.6" stroke-linecap="round" stroke-linejoin="round" stroke="${diff?'#00786c':slave?'#bd5019':'#185ac2'}" ${slave&&!diff?'stroke-dasharray="9 7"':''} d="${d}"/>`;
      }
      body+=(diff?'':curve(false))+curve(true);
      const info=['两台仪器的左峰同在 1408 nm，右峰分别在 1450、1458 nm。','两仪器峰位相同，右峰分别高 0.70 和 0.84，平坦区分别为 0.10 和 0.12。','峰位相同，右峰分别高 0.70 和 0.80，平坦区分别为 0.10 和 0.20。'][kind];
      return `<svg viewBox="0 0 654 298" role="img" aria-label="${diff?'差谱。':'主从仪器光谱。'}${info}">${body}</svg>`;
    }
    const legend = (diff=false) => diff?'<div class="ct-key"><span class="ct-diff">差谱（从仪器减主仪器）</span></div>':'<div class="ct-key"><span>主仪器 M</span><span class="ct-s">从仪器 S</span></div>';
    function diagnose() {
      const i=s.example,k='a'+i;
      const explain=correct(k)?cases[i][1]:[
        '比较两个峰的位置。若峰位都没动，再看峰顶和平坦区的比值或差值。',
        '全谱缩放要求各处比值相同。比较平坦区和右峰，或切到差谱看形状。',
        '若整条谱都加了同一个数，差谱应当水平。切换到差谱核对。'
      ][s.answers[k]];
      return `<p class="ct-lead">质检室想把主仪器的水分模型用在新仪器上。两台仪器均已通过硬件核查，请比较同一份面粉的两条谱线，逐一判断 A、B、C 三种情境。</p>
      <div class="ct-grid"><div><div class="ct-row">${legend(s.mode)}<div class="ct-pick">${['叠谱','差谱'].map((x,j)=>btn('mode',j,x,j===s.mode)).join('')}</div></div>
      ${plot(i,s.mode)}<p class="ct-small">横轴为波长，纵轴为吸光度或吸光度差。虚线与实线重合处表示读数相同。</p>
      <details><summary>查看三个波长的读数</summary><table><thead><tr><th>波长 / nm</th><th>主仪器</th><th>从仪器</th><th>从 − 主</th></tr></thead><tbody>${[1380,1450,1458].map(x=>{let m=spectrum(x,i,false),a=spectrum(x,i,true);return '<tr><td>'+x+'</td><td>'+m.toFixed(3)+'</td><td>'+a.toFixed(3)+'</td><td>'+(a-m).toFixed(3)+'</td></tr>';}).join('')}</tbody></table></details></div>
      <div class="ct-side"><div class="ct-pick">${['情境 A','情境 B','情境 C'].map((a,j)=>btn('example',j,a+badge('a'+j),j===i)).join('')}</div>
      <fieldset><legend>从仪器的光谱发生了什么变化？</legend><div class="ct-stack">${[1,2,0].map(j=>btn(k,j,cases[j][0],s.answers[k]===j)).join('')}</div>${note(k,explain)}</fieldset>
      ${correct(k)&&count(groups[0])<3?btn('example',[0,1,2].find(j=>!correct('a'+j)),'看下一组光谱 →',null,'ct-link'):''}</div></div>`;
    }
    function windowText() {
      const w=s.width;
      return `<b>${1450-w}–${1450+w} nm</b>，共 ${1+w} 个波长点。${w>=8?'包含 1458 nm 的峰顶。覆盖峰顶并不等于预测最优，继续加宽还可能纳入无关变量。':'没有覆盖 1458 nm 的峰顶，仍可利用部分峰侧信息。'}`;
    }
    function method() {
      const i=s.target,k='b'+i,m=s.answers[k]||'', win=i===0&&m==='pds'&&has('pred');
      const plotMode=win?'pds':(i===0&&m==='pds'?'':m);
      return `<p class="ct-lead">现在回到情境 A。先判断要修正光谱还是预测值。完成三项任务，再比较局部窗口与全谱的输入范围。</p>
      <div class="ct-grid"><div>${i===2?"":legend()}${i===2?`<div class="ct-formula"><strong>原模型预测值 → 校正后的水分值</strong><p>开发集中拟合得到线性关系</p><b>ŷ<sub>校正</sub> = 0.50 + 1.05 × ŷ</b><p>原预测水分为 12.00% 时，校正值为 13.10%。</p></div>`:`<div data-plot>${plot(0,false,plotMode)}</div>`}
      ${win?`<div class="ct-slider"><label>拖动半窗宽，观察绿色区域 <output data-width>±${s.width} nm</output><input type="range" min="2" max="16" step="2" value="${s.width}" aria-label="PDS 半窗宽，单位纳米"></label><div data-readout aria-live="polite">${windowText()}</div></div>`:i!==2?'<p class="ct-small">'+(m==='ds'?'绿色范围表示 DS 的全谱输入。':m==='pds'?(i===0?'请先预测窗口能否覆盖峰顶，再拖动滑块验证。':'绿色范围表示 PDS 当前使用的局部输入。'):'目标点为主仪器的 1450 nm，采样间隔为 2 nm。')+'</p>':''}
      </div><div class="ct-side"><div class="ct-pick">${['局部重建','全谱重建','修正读数'].map((a,j)=>btn('target',j,a+badge('b'+j),j===i)).join('')}</div>
      <p><strong>${tasks[i][0]}</strong></p><label>选择迁移方案<select data-method><option value="">请选择方法</option>${['sb','ds','pds','raw'].map(j=>'<option value="'+j+'" '+(m===j?'selected':'')+'>'+methods[j]+'</option>').join('')}</select></label>
      ${note(k,correct(k)?tasks[i][2]:reasons[m])}
      ${i===0&&m==='pds'?question('pred'):''}
      ${correct(k)&&count(groups[1])<4&&((i!==0)||correct('pred'))?btn('target',[0,1,2].find(j=>!correct('b'+j))??0,'继续比较 →',null,'ct-link'):''}</div></div>
      <p class="ct-small">绿色区域只表示可用输入范围。本页不拟合 DS 或 PDS，不用峰位覆盖情况代替预测误差。</p>`;
    }
    function validate() {
      return `<p class="ct-lead">主模型已建立。下面三批样品按实物编号隔离，测试集有独立的水分参照值。请审核操作是否合理。</p>
      <div class="ct-grid"><div><div class="ct-split"><span>01</span><div><strong>传递集 · 20 份</strong>同一样品在 M 和 S 上配对测量，用于拟合映射。</div></div>
      <div class="ct-split"><span>02</span><div><strong>验证集 · 12 份</strong>用开发阶段的独立样品选窗宽和模型复杂度。</div></div>
      <div class="ct-split"><span>03</span><div><strong>封存测试集 · 6 份</strong>冻结方案后只作最终对照，不能据此回头挑参数。</div></div>
      <p class="ct-small">以上数量只用于课堂推演。实际样本量应由任务、样品覆盖和精度要求决定。</p></div>
      <div class="ct-side">${question('fit')}${question('valid')}${question('shift')}</div></div>`;
    }
    function release() {
      const before=[-0.40,0.50,-0.30,0.65,0.60,0.55],after=[-0.10,0.00,0.10,0.30,0.35,0.40];
      const rmse=r=>Math.sqrt(r.reduce((a,v)=>a+v*v,0)/r.length);
      const fmt=x=>(x>0?'+':'')+x.toFixed(2);
      const group=after.slice(3).reduce((a,b)=>a+b,0)/3;
      return `<p class="ct-lead">预先约定两项条件必须同时满足。整体 RMSEP ≤ 0.30 个百分点，且高水分组平均残差的绝对值 ≤ 0.20 个百分点。</p>
      <div class="ct-grid"><div><p class="ct-small">独立测试 · 残差 = 水分预测值 − 参照值，单位为百分点</p>
      <table><thead><tr><th>样品</th><th>水分组</th><th>直接套用</th><th>迁移后</th></tr></thead><tbody>${after.map((v,i)=>'<tr '+(i>=3?'class="ct-high"':'')+'><td>F0'+(i+1)+'</td><td>'+(i<3?'常规':'高')+'</td><td>'+fmt(before[i])+'</td><td>'+fmt(v)+'</td></tr>').join('')}</tbody>
      <tfoot><tr><th colspan="2">整体 RMSEP</th><th>${rmse(before).toFixed(3)}</th><th>${rmse(after).toFixed(3)}</th></tr></tfoot></table>
      <details><summary>展开计算过程</summary><p>每个残差先平方，取六个平方值的平均数，再开平方，得到预测均方根误差（RMSEP）。</p><p>高水分组平均残差 = (0.30 + 0.35 + 0.40) ÷ 3 = ${fmt(group)} 个百分点。</p></details></div>
      <div class="ct-side">${question('release')}${question('record')}</div></div>
      <p class="ct-small">此处采用另设的合成验收记录和教学限值，与上一步的窗宽无关，不代表任何仪器实测结果或行业标准。</p>`;
    }
    const css=/*css*/`.ct14{--ink:#16314f;--sub:#49637c;--blue:#165abc;--line:#d7e4ef;color:var(--ink);font:16px/1.65 "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", sans-serif;background:#fff;border:1px solid var(--line);border-radius:18px;overflow-wrap:anywhere;container:ct14 / inline-size;text-align:left;letter-spacing:normal;color-scheme:light}
  .ct14 *{box-sizing:border-box;font-family:inherit}
  .ct14 .ct-head,.ct14 .ct-row,.ct14 footer,.ct14 footer>div,.ct14 .ct-key,.ct14 .ct-options,.ct14 .ct-pick{display:flex;align-items:center;flex-wrap:wrap;gap:10px}
  .ct14 .ct-head,.ct14 .ct-row,.ct14 footer{justify-content:space-between}
  .ct14 .ct-head{padding:26px 30px 22px;background:#f0f7ff;border-radius:18px 18px 0 0}
  .ct14 .ct-eyebrow{font-size:14px;color:var(--blue);font-weight:700;letter-spacing:.06em}
  .ct14 h3{margin:7px 0 0!important;color:var(--ink);font-size:clamp(20px,3cqw,28px);font-weight:700;line-height:1.42;padding:0;border:none}
  .ct14 .ct-meter{min-width:128px;font-size:14px;font-weight:700;text-align:right;color:var(--blue)}
  .ct14 progress{display:block;accent-color:#097d72;margin:6px 0;height:7px;width:100%;border:0;border-radius:8px;background:#d1e3f4;overflow:hidden}
  .ct14 progress::-webkit-progress-bar{background:#d1e3f4}
  .ct14 progress::-webkit-progress-value{background:#097d72}
  .ct14 nav{position:static;float:none;margin:0;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));border-bottom:1px solid var(--line);background:#fff;padding:0;width:100%;height:auto}
  .ct14 button,.ct14 select{box-shadow:none;background:#fff;color:var(--ink);border:1px solid #b9ccdf;border-radius:9px;padding:9px 15px;margin:0;min-height:44px;line-height:1.55;letter-spacing:0;font-size:15px;font-weight:500;cursor:pointer;white-space:normal;max-width:100%;height:auto;text-transform:none}
  .ct14 button:hover,.ct14 button[aria-pressed=true]{border-color:var(--blue);color:#114da3;background:#edf5ff}
  .ct14 button[aria-pressed=true]{box-shadow:inset 0 0 0 1px #165abc;font-weight:700}
  .ct14 nav button{border:0;border-radius:0;box-shadow:none;padding:15px 6px;font-size:16px;background:#fff;color:var(--sub)}
  .ct14 nav button[aria-pressed=true]{box-shadow:inset 0 -3px 0 var(--blue);color:var(--blue);background:white}
  .ct14 button.ct-next{color:white;background:var(--blue);border-color:var(--blue);font-weight:700;padding:10px 22px}
  .ct14 button.ct-next:hover{background:#104b9e}
  .ct14 button.ct-link{color:var(--blue);font-weight:700;border:0;padding-left:0;padding-right:0;background:transparent;box-shadow:none}
  .ct14 :is(select,button,input,summary):focus-visible{outline:3px solid #1067d1;outline-offset:3px}
  .ct14 h3:focus{outline:none}
  .ct14 .ct-body{padding:22px 30px 26px}
  .ct14 p{margin:0 0 12px;padding:0;line-height:1.75;font-size:inherit;color:inherit}
  .ct14 .ct-lead{font-size:16px;margin:0 0 22px}
  .ct14 .ct-grid{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(0,1fr);align-items:start;gap:30px}
  .ct14 .ct-side{border-left:1px solid var(--line);padding-left:25px;min-width:0}
  .ct14 fieldset{border:none;min-width:0;padding:0;margin:0}
  .ct14 legend,.ct14 label{font-size:16px;font-weight:700;color:var(--ink);line-height:1.65;padding:0;margin:0 0 12px;display:block}
  .ct14 .ct-side>.ct-pick{margin-bottom:18px}
  .ct14 .ct-pick{gap:6px}
  .ct14 .ct-pick button{min-height:38px;padding:6px 11px;font-size:14px}
  .ct14 .ct-stack{display:grid;gap:10px}
  .ct14 .ct-stack button{text-align:left;min-height:46px}
  .ct14 .ct-key{font-size:14px;color:#1c4eaa;font-weight:600;gap:14px}
  .ct14 .ct-key span:before{display:inline-block;vertical-align:middle;content:"";width:23px;border-top:3px solid currentColor;margin-right:6px}
  .ct14 .ct-key .ct-s{color:#ad4514}
  .ct14 .ct-key .ct-s:before{border-top-style:dashed}
  .ct14 .ct-key .ct-diff{color:#00776a}
  .ct14 svg{display:block;width:100%;max-width:100%;height:auto;margin:16px 0 10px;background:transparent}
  .ct14 .ct-small{font-size:14px;color:var(--sub);line-height:1.65}
  .ct14 .ct-grid+p{margin:20px 0 0}
  .ct14 .ct-question+.ct-question,.ct14 .ct-note+.ct-question{margin-top:18px}
  .ct14 .ct-options button{text-align:left}
  .ct14 .ct-note:not(:empty),.ct14 .ct-slider,.ct14 .ct-final{padding:13px 15px;margin:14px 0 0;border-radius:8px;font-size:15px;line-height:1.7}
  .ct14 .ct-note:empty{display:none}
  .ct14 .ct-ok,.ct14 .ct-final{background:#e9f8f4;color:#005f50}
  .ct14 .ct-warn{background:#fff4e6;color:#8e400e}
  .ct14 .ct-slider{background:#eef6ff}
  .ct14 .ct-slider output{color:var(--blue);font-weight:700;float:right}
  .ct14 input[type=range]{box-shadow:none;accent-color:var(--blue);display:block;width:100%;padding:0;margin:8px 0;height:26px;cursor:pointer}
  .ct14 select{display:block;width:100%;font-weight:500;margin-top:9px;white-space:nowrap}
  .ct14 .ct-split{display:flex;gap:16px;align-items:flex-start;padding:14px 0 19px;margin-bottom:10px;border-bottom:1px solid var(--line);font-size:15px;color:var(--sub)}
  .ct14 .ct-split span{font-size:21px;line-height:1.4;font-weight:700;color:var(--blue);font-variant-numeric:tabular-nums}
  .ct14 .ct-split strong{display:block;font-size:17px;color:var(--ink);margin-bottom:4px}
  .ct14 .ct-formula{padding:24px 18px;background:#eef6ff;margin-top:22px;border-radius:10px}
  .ct14 .ct-formula b{font-size:21px;display:block;margin:12px 0 16px;color:var(--blue)}
  .ct14 details{margin-top:12px}
  .ct14 summary{font-size:15px;font-weight:600;cursor:pointer;color:var(--blue);padding:6px 0}
  .ct14 table{border-collapse:collapse;font-variant-numeric:tabular-nums;width:100%;display:table;margin:12px 0;font-size:15px;border:0}
  .ct14 tr,.ct14 tr:nth-child(2n){border:0;background:white}
  .ct14 td,.ct14 th{border:0;border-bottom:1px solid var(--line);padding:9px 5px;text-align:center;color:var(--ink)}
  .ct14 th{background:#eef6ff;font-weight:700}
  .ct14 .ct-high td{background:#fff7ee;color:#803e12}
  .ct14 footer{border-top:1px solid var(--line);margin:0;padding:16px 30px}
  .ct14 .ct-final{display:block;position:static;margin:0 26px 22px;width:auto;height:auto;transform:none;float:none;border:none}
  @container ct14 (max-width:790px){
    .ct14 .ct-grid{grid-template-columns:minmax(0,1fr);gap:20px}
    .ct14 .ct-side{border:0;border-top:1px solid var(--line);padding:20px 0 0}
    .ct14 .ct-head,.ct14 .ct-body,.ct14 footer{padding:18px}
    .ct14 nav button{font-size:14px;padding:12px 3px}
    .ct14 .ct-meter{display:flex;gap:14px;align-items:center;width:100%;text-align:left}
    .ct14 .ct-meter progress{flex:1}
    .ct14 .ct-question+ .ct-question{margin-top:23px}
  }
  @container ct14 (max-width:495px){
    .ct14 nav{grid-template-columns:1fr 1fr}
    .ct14 .ct-head,.ct14 .ct-body,.ct14 footer{padding:14px}
    .ct14 .ct-head h3{font-size:20px}
    .ct14 .ct-pick button{padding:7px 8px}
    .ct14 .ct-row{gap:10px}
    .ct14 footer>div{justify-content:space-between;width:100%;gap:6px}
    .ct14 footer .ct-small{font-size:13px}
    .ct14 footer button,.ct14 footer button.ct-next{font-size:14px;padding:9px 12px}
    .ct14 table{font-size:13px}
    .ct14 .ct-key{font-size:13px}
    .ct14 .ct-options button,.ct14 .ct-pick button{min-height:44px}
    .ct14 .ct-stack,.ct14 .ct-options{gap:9px}
    .ct14 .ct-final{margin:0 14px 18px}
    .ct14 legend,.ct14 label,.ct14 .ct-lead{font-size:15px}
    .ct14 .ct-grid svg text{font-size:19px}
  }
  `;
    function draw(focus) {
      save();
      const n=count(all),pending=groups[s.step].filter(k=>!correct(k));
      const complete=n===all.length;
      const next=s.step===3?groups.findIndex(g=>g.some(k=>!correct(k))):s.step+1;
      root.innerHTML=`<style>${css}</style><div class="ct14">
        <header class="ct-head"><div><div class="ct-eyebrow">第 14 章　/　近红外光谱　·　合成教学数据</div>
        <h3 tabindex="-1">换一台仪器，面粉水分结果还能用吗？</h3></div>
        <div class="ct-meter"><span aria-live="polite">答对 ${n} / ${all.length}</span><progress value="${n}" max="${all.length}" aria-label="当前答对数"></progress></div></header>
        <nav aria-label="实验进度">${titles.map((v,i)=>btn('step',i,'0'+(i+1)+'　'+v+(count(groups[i])===groups[i].length?' ✓':''),i===s.step)).join('')}</nav>
        <div class="ct-body">${[diagnose,method,validate,release][s.step]()}</div>
        ${complete?'<div class="ct-final" role="status"><strong>全部判断正确 · 暂缓全范围交付</strong><br>能覆盖峰顶只说明窗口包含相关读数。方案能否交付，还要看独立测试中各组的误差是否达标，并保留可追溯的证据。</div>':''}
        <footer><div>${btn('reset',0,'重新开始',null,'ct-link')}<span class="ct-small">${memoryOnly?'当前页面内保存':'进度只保存在本机'}</span></div>
        <div>${pending.length?'<span class="ct-small">本步还有 '+pending.length+' 项待完成</span>':''}${s.step>0?btn('prev',s.step-1,'上一步',null):''}${next>=0&&next!==s.step?btn('next',next,s.step===3?'回到未完成项':'下一步 →',null,'ct-next'):''}</div></footer>
      </div>`;
      if(focus) {
        const el=q(focus)||q('h3');
        if(focus==='h3') el.focus(); else el.focus({preventScroll:true});
      }
    }
    root.addEventListener('click',e=>{
      const el=e.target.closest('button[data-do]');
      if(!el||!root.contains(el)) return;
      const k=el.dataset.do,v=Number(el.dataset.v);
      let focus='button[data-do="'+k+'"][data-v="'+v+'"]';
      if(k==='reset') { s=blank(); focus='h3'; }
      else if(['step','next','prev'].includes(k)) {s.step=v; focus='h3';}
      else if(['mode','example','target'].includes(k)) s[k]=v;
      else if(allowed(k,v)) s.answers[k]=v;
      else return;
      draw(focus);
    });
    root.addEventListener('change',e=>{
      if(!e.target.matches('select[data-method]')) return;
      const k='b'+s.target,v=e.target.value;
      if(allowed(k,v)) s.answers[k]=v;
      else delete s.answers[k];
      draw('select[data-method]');
    });
    root.addEventListener('input',e=>{
      if(!e.target.matches('input[type="range"]')) return;
      s.width=Number(e.target.value);
      q('[data-plot]').innerHTML=plot(0,false,'pds');
      q('[data-width]').textContent='±'+s.width+' nm';
      q('[data-readout]').innerHTML=windowText();
      save();
    });
    draw();
  }

  function mountLabs() {
    var labs = document.querySelectorAll('.interactive-lab[data-lab]');
    labs.forEach(function (root) {
      if (root.getAttribute('data-mounted') === 'true') return;
      root.setAttribute('data-mounted', 'true');
      if (root.getAttribute('data-lab') === 'ch01-measurement-loop') renderChapterOne(root);
      if (root.getAttribute('data-lab') === 'ch02-data-clinic') renderChapterTwo(root);
      if (root.getAttribute('data-lab') === 'ch14-calibration-transfer') renderChapterFourteen(root);
    });
  }

  window.$docsify = window.$docsify || {};
  window.$docsify.plugins = (window.$docsify.plugins || []).concat(function (hook) {
    hook.doneEach(function () {
      window.requestAnimationFrame(mountLabs);
    });
    hook.mounted(function () {
      window.requestAnimationFrame(mountLabs);
    });
  });
  document.addEventListener('DOMContentLoaded', mountLabs);
}());
