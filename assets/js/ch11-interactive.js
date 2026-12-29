(function () {
  'use strict';
  function mount() {
    document.querySelectorAll('[data-lab="ch11-imaging-quality"]').forEach(function (root) {
      if (root.dataset.mounted) return;
      root.dataset.mounted = 'true';
      var state = { noise: 0.12, threshold: 0.50, sampling: 1.0 };
      function metric() {
        var thresholdPenalty = Math.abs(state.threshold - 0.50) * 0.8;
        var dice = Math.max(0, 0.96 - state.noise * 0.9 - thresholdPenalty);
        var iou = dice / (2 - dice);
        return { dice: dice, iou: iou };
      }
      function draw() {
        var m = metric();
        var risk = state.sampling > 1.5 ? '采样间隔偏大，窄边界可能被混叠' : '当前采样间隔仍覆盖教学对象的主要边界';
        root.innerHTML = '<section class="lab-shell lab-shell--ch11" aria-labelledby="ch11-lab-title">'
          + '<header class="lab-header"><div><p class="lab-eyebrow">第11章互动实验 · 浏览器本地计算</p><h3 id="ch11-lab-title">调节噪声、阈值与采样，判断组分图是否可信</h3>'
          + '<p>你正在分析一个带有两个空间组分的合成光谱图。改变一个参数后，先观察掩膜指标，再说明它是否影响化学结论。</p></div></header>'
          + '<div class="lab-stage-list"><article class="lab-stage"><div class="lab-stage-number">1</div><div class="lab-stage-content"><h4>观测条件</h4>'
          + '<label>噪声强度 <input type="range" min="0" max="0.5" step="0.01" value="' + state.noise + '" data-ch11="noise"><output>' + state.noise.toFixed(2) + '</output></label>'
          + '<label>分割阈值 <input type="range" min="0.1" max="0.9" step="0.01" value="' + state.threshold + '" data-ch11="threshold"><output>' + state.threshold.toFixed(2) + '</output></label>'
          + '<label>采样间隔倍数 <input type="range" min="0.5" max="2.5" step="0.1" value="' + state.sampling + '" data-ch11="sampling"><output>' + state.sampling.toFixed(1) + '×</output></label></div></article>'
          + '<article class="lab-stage"><div class="lab-stage-number">2</div><div class="lab-stage-content"><h4>结果</h4><div class="lab-metric-grid"><div><strong>Dice</strong><span>' + m.dice.toFixed(3) + '</span></div><div><strong>IoU</strong><span>' + m.iou.toFixed(3) + '</span></div></div><div class="lab-feedback lab-feedback--' + (m.dice > 0.75 ? 'success' : 'warning') + '" role="status"><strong>' + (m.dice > 0.75 ? '掩膜重合尚可' : '掩膜重合下降') + '</strong><p>' + risk + '。Dice/IoU 只描述像素掩膜重合，不能证明像素强度仍适合定量。</p></div></div></article>'
          + '<article class="lab-stage"><div class="lab-stage-number">3</div><div class="lab-stage-content"><h4>迁移判断</h4><p>如果把同一张图裁成相邻图块后随机分到训练和测试，测试分数可能偏高。真正的外部验证应按独立样品、切片或采集批次划分。</p><button type="button" class="lab-secondary" data-ch11-reset>重置参数</button></div></article></div></section>';
        var fallback = document.getElementById('ch11-imaging-fallback');
        if (fallback) fallback.style.display = 'none';
      }
      root.addEventListener('input', function (event) { var key = event.target.dataset.ch11; if (!key) return; state[key] = Number(event.target.value); draw(); });
      root.addEventListener('click', function (event) { if (event.target.matches('[data-ch11-reset]')) { state = { noise: 0.12, threshold: 0.50, sampling: 1.0 }; draw(); } });
      draw();
    });
  }
  function ensureMounted() {
    if (document.querySelector('[data-lab="ch11-imaging-quality"]')) mount();
    var fallback = document.getElementById('ch11-imaging-fallback');
    if (fallback && !fallback.dataset.bound) {
      fallback.dataset.bound = 'true';
      var inputs = { noise: fallback.querySelector('#ch11-fallback-noise'), threshold: fallback.querySelector('#ch11-fallback-threshold'), sampling: fallback.querySelector('#ch11-fallback-sampling') };
      function updateFallback() {
        var noise = Number(inputs.noise.value);
        var threshold = Number(inputs.threshold.value);
        var sampling = Number(inputs.sampling.value);
        var dice = Math.max(0, 0.96 - noise * 0.9 - Math.abs(threshold - 0.5) * 0.8);
        var iou = dice / (2 - dice);
        fallback.querySelector('#ch11-fallback-noise-value').textContent = noise.toFixed(2);
        fallback.querySelector('#ch11-fallback-threshold-value').textContent = threshold.toFixed(2);
        fallback.querySelector('#ch11-fallback-sampling-value').textContent = sampling.toFixed(1) + '×';
        fallback.querySelector('#ch11-fallback-dice').textContent = dice.toFixed(3);
        fallback.querySelector('#ch11-fallback-iou').textContent = iou.toFixed(3);
        var samplingPenalty = Math.max(0, sampling - 1) * 0.12;
        var quality = Math.max(0, dice - samplingPenalty);
        var factors = [];
        if (noise > 0.25) factors.push('噪声较高');
        if (Math.abs(threshold - 0.5) > 0.15) factors.push('阈值偏离中心');
        if (sampling > 1.5) factors.push('采样间隔过大');
        var summary = factors.length ? '综合评价：' + factors.join('、') + '，当前组分图的边界或掩膜评价可能不稳定。' : '综合评价：噪声、阈值和采样间隔均处于教学案例的温和范围，仍需用独立样品验证。';
        fallback.querySelector('#ch11-fallback-risk').textContent = summary;
        fallback.querySelector('#ch11-fallback-quality-bar').setAttribute('width', String(Math.round(190 * quality)));
        fallback.querySelector('#ch11-fallback-quality-label').textContent = '综合质量 ' + quality.toFixed(3);
        fallback.querySelector('#ch11-fallback-quality-detail').textContent = 'Dice ' + dice.toFixed(3) + ' · IoU ' + iou.toFixed(3);
        var radiusScale = 0.78 + quality * 0.22;
        var shift = (threshold - 0.5) * 34 + (sampling - 1) * 12;
        fallback.querySelector('#ch11-fallback-estimate-a').setAttribute('r', String(Math.round(42 * radiusScale)));
        fallback.querySelector('#ch11-fallback-estimate-b').setAttribute('r', String(Math.round(32 * radiusScale)));
        fallback.querySelector('#ch11-fallback-estimate-a').setAttribute('cx', String(Math.round(170 + shift)));
        fallback.querySelector('#ch11-fallback-estimate-b').setAttribute('cx', String(Math.round(340 + shift)));
      }
      Object.keys(inputs).forEach(function (key) { inputs[key].addEventListener('input', updateFallback); });
      updateFallback();
    }
  }
  window.$docsify = window.$docsify || {};
  window.$docsify.plugins = (window.$docsify.plugins || []).concat(function (hook) {
    hook.mounted(function () { window.setTimeout(ensureMounted, 0); });
    hook.doneEach(function () { window.setTimeout(ensureMounted, 0); });
  });
  document.addEventListener('DOMContentLoaded', ensureMounted);
  window.setInterval(ensureMounted, 250);
}());
