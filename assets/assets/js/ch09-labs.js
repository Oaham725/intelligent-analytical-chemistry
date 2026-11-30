/*
 * 《智能分析化学》第9章 互动教材组件
 *
 * 约定：Markdown 中放置 <section class="interactive-lab" data-lab="ch09-..."></section>。
 * 所有计算在浏览器本地完成；只把学习进度保存在 localStorage，不上传任何数据。
 * 光谱由文档化的前向模型实时生成，用于教学演示，不是实测数据。
 */
(function () {
  'use strict';

  var STORAGE_PREFIX = 'iac-interactive-v1:';
  var AXIS = makeAxis(200, 3700, 4);
  var N = AXIS.length;

  /* ------------------------------------------------------------------ *
   * 基础工具
   * ------------------------------------------------------------------ */

  function makeAxis(start, stop, step) {
    var out = [];
    for (var v = start; v <= stop + 1e-9; v += step) out.push(v);
    return out;
  }

  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }

  function fmt(v, digits) {
    if (!isFinite(v)) return '—';
    if (v !== 0 && (Math.abs(v) >= 1e5 || Math.abs(v) < 1e-3)) {
      return v.toExponential(digits == null ? 2 : digits);
    }
    return v.toFixed(digits == null ? 2 : digits);
  }

  function esc(s) {
    return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function loadState(key, initial) {
    try {
      var raw = window.localStorage.getItem(STORAGE_PREFIX + key);
      if (!raw) return JSON.parse(JSON.stringify(initial));
      var saved = JSON.parse(raw);
      var merged = JSON.parse(JSON.stringify(initial));
      Object.keys(saved || {}).forEach(function (k) { merged[k] = saved[k]; });
      if (initial.params) {
        merged.params = JSON.parse(JSON.stringify(initial.params));
        Object.keys((saved && saved.params) || {}).forEach(function (k) {
          if (k in merged.params) merged.params[k] = saved.params[k];
        });
      }
      return merged;
    } catch (e) {
      return JSON.parse(JSON.stringify(initial));
    }
  }

  function saveState(key, state) {
    try { window.localStorage.setItem(STORAGE_PREFIX + key, JSON.stringify(state)); } catch (e) { /* 本地存储不可用时仍可继续 */ }
  }

  function clearState(key) {
    try { window.localStorage.removeItem(STORAGE_PREFIX + key); } catch (e) { /* ignore */ }
  }

  function mulberry32(seed) {
    var a = seed >>> 0;
    return function () {
      a = (a + 0x6D2B79F5) >>> 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function gaussian(rng) {
    var u = Math.max(1e-12, rng());
    var v = Math.max(1e-12, rng());
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
  }

  function sum(arr) { var s = 0; for (var i = 0; i < arr.length; i++) s += arr[i]; return s; }
  function mean(arr) { return arr.length ? sum(arr) / arr.length : 0; }
  function std(arr) {
    if (arr.length < 2) return 0;
    var m = mean(arr), s = 0;
    for (var i = 0; i < arr.length; i++) s += (arr[i] - m) * (arr[i] - m);
    return Math.sqrt(s / (arr.length - 1));
  }

  function progressDots(done, total) {
    var html = '';
    for (var i = 0; i < total; i++) html += '<span class="lab-progress-dot ' + (i < done ? 'is-done' : '') + '" aria-hidden="true"></span>';
    return html;
  }

  function feedback(type, title, body) {
    return '<div class="lab-feedback lab-feedback--' + type + '" role="status" aria-live="polite">'
      + '<strong>' + title + '</strong><p>' + body + '</p></div>';
  }

  function metric(label, value, note) {
    return '<div class="ch09-metric"><span>' + esc(label) + '</span><strong>' + value + '</strong>'
      + (note ? '<small>' + note + '</small>' : '') + '</div>';
  }

  function control(name, label, min, max, step, value, unit) {
    return '<label class="ch09-control"><span>' + esc(label)
      + '<output data-out="' + name + '">' + value + (unit || '') + '</output></span>'
      + '<input type="range" data-param="' + name + '" min="' + min + '" max="' + max + '" step="' + step
      + '" value="' + value + '" aria-label="' + esc(label) + '"></label>';
  }

  function selectControl(name, label, options) {
    return '<label class="ch09-control"><span>' + esc(label) + '</span><select data-param="' + name + '" aria-label="' + esc(label) + '">'
      + options.map(function (o) {
        return '<option value="' + esc(o.value) + '">' + esc(o.label) + '</option>';
      }).join('') + '</select></label>';
  }

  function toggleControl(name, label, checked) {
    return '<label class="ch09-toggle"><input type="checkbox" data-param="' + name + '"'
      + (checked ? ' checked' : '') + '><span>' + esc(label) + '</span></label>';
  }

  function resetButton(label) {
    return '<div class="lab-actions"><button type="button" class="lab-secondary" data-action="reset">'
      + esc(label || '重置参数') + '</button></div>';
  }

  function syncOutputs(root, params, units) {
    Object.keys(units).forEach(function (name) {
      var out = root.querySelector('[data-out="' + name + '"]');
      if (!out) return;
      var v = params[name];
      var text = typeof v === 'number' ? (Math.abs(v) >= 100 ? v.toFixed(0) : v.toFixed(v % 1 === 0 ? 0 : 1)) : v;
      out.textContent = text + (units[name] || '');
    });
  }

  /* ------------------------------------------------------------------ *
   * SVG 折线图
   * ------------------------------------------------------------------ */

  function linePlot(opts) {
    var W = opts.width || 720, H = opts.height || 300;
    var m = { l: 62, r: 16, t: 18, b: 40 };
    var xr = opts.x, yr = opts.y;
    if (!(yr[1] > yr[0])) yr = [yr[0], yr[0] + 1];
    var sx = (W - m.l - m.r) / (xr[1] - xr[0]);
    var sy = (H - m.t - m.b) / (yr[1] - yr[0]);
    function X(v) { return m.l + (v - xr[0]) * sx; }
    function Y(v) { return H - m.b - (v - yr[0]) * sy; }

    var out = ['<svg viewBox="0 0 ' + W + ' ' + H + '" class="lab-spectrum" role="img" aria-label="' + esc(opts.aria || '光谱图') + '">'];
    out.push('<rect class="lab-plot-bg" x="' + m.l + '" y="' + m.t + '" width="' + (W - m.l - m.r) + '" height="' + (H - m.t - m.b) + '"/>');

    var i, v;
    for (i = 0; i <= 4; i++) {
      v = yr[0] + (yr[1] - yr[0]) * i / 4;
      var yy = Y(v);
      out.push('<line class="lab-gridline" x1="' + m.l + '" y1="' + yy + '" x2="' + (W - m.r) + '" y2="' + yy + '"/>');
      out.push('<text class="lab-axis-text" x="' + (m.l - 8) + '" y="' + (yy + 4) + '" text-anchor="end">' + esc(tickLabel(v)) + '</text>');
    }
    for (i = 0; i <= 5; i++) {
      v = xr[0] + (xr[1] - xr[0]) * i / 5;
      var xx = X(v);
      out.push('<line class="lab-gridline" x1="' + xx + '" y1="' + m.t + '" x2="' + xx + '" y2="' + (H - m.b) + '"/>');
      out.push('<text class="lab-axis-text" x="' + xx + '" y="' + (H - m.b + 18) + '" text-anchor="middle">' + esc(tickLabel(v)) + '</text>');
    }

    if (opts.regions) {
      opts.regions.forEach(function (r) {
        out.push('<rect x="' + X(r.x0) + '" y="' + m.t + '" width="' + Math.max(0, X(r.x1) - X(r.x0)) + '" height="' + (H - m.t - m.b)
          + '" fill="' + (r.color || '#0b6095') + '" opacity="' + (r.opacity || 0.06) + '"/>');
      });
    }

    (opts.series || []).forEach(function (s) {
      var pts = s.points.filter(function (p) { return isFinite(p[1]); });
      if (!pts.length) return;
      var d = '';
      for (var j = 0; j < pts.length; j++) {
        d += (j === 0 ? 'M' : 'L') + X(pts[j][0]).toFixed(2) + ' ' + Y(pts[j][1]).toFixed(2);
      }
      out.push('<path d="' + d + '" fill="none" stroke="' + s.color + '" stroke-width="' + (s.width || 2)
        + '"' + (s.dash ? ' stroke-dasharray="' + s.dash + '"' : '') + ' stroke-linejoin="round" stroke-linecap="round"/>');
    });

    (opts.markers || []).forEach(function (mk) {
      var x = X(mk.x);
      out.push('<line x1="' + x + '" y1="' + m.t + '" x2="' + x + '" y2="' + (H - m.b) + '" stroke="' + (mk.color || '#b03a2e')
        + '" stroke-width="1.2" stroke-dasharray="4 4"/>');
      out.push('<text x="' + x + '" y="' + (m.t + 12) + '" text-anchor="middle" font-size="10" fill="' + (mk.color || '#b03a2e') + '">' + esc(mk.label) + '</text>');
    });

    if (opts.xLabel) out.push('<text class="lab-axis-text" x="' + ((W + m.l - m.r) / 2) + '" y="' + (H - 6) + '" text-anchor="middle">' + esc(opts.xLabel) + '</text>');
    if (opts.yLabel) out.push('<text class="lab-axis-text" x="14" y="' + ((H - m.b + m.t) / 2) + '" text-anchor="middle" transform="rotate(-90 14 ' + ((H - m.b + m.t) / 2) + ')">' + esc(opts.yLabel) + '</text>');
    out.push('</svg>');
    return out.join('');
  }

  function tickLabel(v) {
    if (Math.abs(v) >= 10000) return (v / 1000).toFixed(0) + 'k';
    if (Math.abs(v) >= 10) return v.toFixed(0);
    if (Math.abs(v) >= 1) return v.toFixed(1);
    if (Math.abs(v) >= 0.01) return v.toFixed(2);
    return v.toExponential(1);
  }

  function barPlot(bars, opts) {
    opts = opts || {};
    var W = 720, H = 260, m = { l: 62, r: 16, t: 26, b: 52 };
    var max = Math.max.apply(null, bars.map(function (b) { return b.value; }).concat([1e-9]));
    var out = ['<svg viewBox="0 0 ' + W + ' ' + H + '" class="lab-spectrum" role="img" aria-label="' + esc(opts.aria || '柱状图') + '">'];
    out.push('<rect class="lab-plot-bg" x="' + m.l + '" y="' + m.t + '" width="' + (W - m.l - m.r) + '" height="' + (H - m.t - m.b) + '"/>');
    for (var i = 0; i <= 4; i++) {
      var v = max * i / 4, y = H - m.b - (H - m.t - m.b) * i / 4;
      out.push('<line class="lab-gridline" x1="' + m.l + '" y1="' + y + '" x2="' + (W - m.r) + '" y2="' + y + '"/>');
      out.push('<text class="lab-axis-text" x="' + (m.l - 8) + '" y="' + (y + 4) + '" text-anchor="end">' + esc(fmt(v, v < 1 ? 2 : 1)) + '</text>');
    }
    var bw = (W - m.l - m.r) / bars.length;
    bars.forEach(function (b, idx) {
      var h = (H - m.t - m.b) * b.value / max;
      var x = m.l + idx * bw + bw * 0.18;
      out.push('<rect x="' + x + '" y="' + (H - m.b - h) + '" width="' + (bw * 0.64) + '" height="' + h
        + '" rx="4" fill="' + (b.color || '#0b6095') + '" opacity="0.9"/>');
      out.push('<text x="' + (x + bw * 0.32) + '" y="' + (H - m.b - h - 6) + '" text-anchor="middle" font-size="11" fill="#163b57">' + esc(fmt(b.value, b.value < 1 ? 2 : 1)) + '</text>');
      out.push('<text x="' + (x + bw * 0.32) + '" y="' + (H - m.b + 18) + '" text-anchor="middle" font-size="10.5" fill="#4a6c7f">' + esc(b.label) + '</text>');
      if (b.note) out.push('<text x="' + (x + bw * 0.32) + '" y="' + (H - m.b + 34) + '" text-anchor="middle" font-size="9.5" fill="#6b8798">' + esc(b.note) + '</text>');
    });
    out.push('</svg>');
    return out.join('');
  }

  /* ------------------------------------------------------------------ *
   * 光谱前向模型（乙醇–水体系，含荧光、宇宙射线、仪器线形与噪声）
   * ------------------------------------------------------------------ */

  var ETHANOL_BANDS = [
    [432, 16, 0.10], [883, 13, 1.00], [1050, 22, 0.22], [1095, 18, 0.18],
    [1275, 24, 0.16], [1450, 30, 0.42], [2875, 32, 0.72], [2928, 26, 0.88], [2970, 24, 0.46]
  ];
  var WATER_BANDS = [
    [1640, 55, 0.16], [3210, 150, 0.55], [3420, 170, 0.85]
  ];
  var METHANOL_BANDS = [[1035, 14, 1.0], [1450, 34, 0.35], [2830, 40, 0.65], [2945, 32, 0.85]];
  var ACETONE_BANDS = [[787, 14, 0.55], [1430, 26, 0.42], [1710, 18, 0.55], [2920, 34, 0.72]];

  function pseudoVoigt(x, mu, fwhm, amp) {
    var t = (x - mu) / fwhm;
    var g = Math.exp(-4 * Math.LN2 * t * t);
    var l = 1 / (1 + 4 * t * t);
    return amp * (0.58 * g + 0.42 * l);
  }

  function addBands(y, bands, scale) {
    for (var b = 0; b < bands.length; b++) {
      var mu = bands[b][0], fw = bands[b][1], amp = bands[b][2] * scale;
      for (var i = 0; i < N; i++) y[i] += pseudoVoigt(AXIS[i], mu, fw, amp);
    }
  }

  function convolveGaussian(y, fwhm) {
    if (!fwhm || fwhm <= 0.1) return y.slice();
    var step = AXIS[1] - AXIS[0];
    var sigma = fwhm / 2.3548 / step;
    var half = Math.ceil(sigma * 3);
    var kernel = [], k, s = 0;
    for (k = -half; k <= half; k++) { var w = Math.exp(-0.5 * (k / sigma) * (k / sigma)); kernel.push(w); s += w; }
    for (k = 0; k < kernel.length; k++) kernel[k] /= s;
    var out = new Array(N).fill(0);
    for (var i = 0; i < N; i++) {
      var acc = 0;
      for (var j = -half; j <= half; j++) {
        var idx = clamp(i + j, 0, N - 1);
        acc += y[idx] * kernel[j + half];
      }
      out[i] = acc;
    }
    return out;
  }

  /**
   * 生成一条乙醇–水拉曼谱。
   * opt: { conc, fluo, cr, noise, seed, shiftCm, fwhm, intensity, baseline, species }
   */
  function makeRaman(opt) {
    opt = opt || {};
    var conc = opt.conc == null ? 20 : opt.conc;
    var species = opt.species || 'ethanol';
    var f = clamp(conc / 40, 0, 1);
    var y = new Array(N).fill(0);
    var bands = species === 'methanol' ? METHANOL_BANDS : species === 'acetone' ? ACETONE_BANDS : ETHANOL_BANDS;
    var scale = species === 'water' ? 0 : (0.82 + 0.36 * f);
    addBands(y, bands, scale * (species === 'ethanol' ? f : 1));

    var waterScale = species === 'water' ? 1.0 : (1 - 0.72 * f);
    addBands(y, WATER_BANDS, waterScale);
    if (species === 'ethanol') addBands(y, [[3320, 210, 0.35 * f]], 1);

    var base = opt.baseline || 0;
    for (var i = 0; i < N; i++) {
      var xn = (AXIS[i] - 200) / 3500;
      y[i] += base * (0.7 - 0.9 * xn + 0.45 * xn * xn);
    }

    var fluo = opt.fluo || 0;
    if (fluo) {
      for (i = 0; i < N; i++) {
        var x = AXIS[i];
        y[i] += fluo * (0.65 * Math.exp(-(x - 200) / 1100) + 0.45 * Math.exp(-Math.pow((x - 2600) / 700, 2))
          + 0.10 * Math.sin((x - 200) / 60) * Math.exp(-(x - 200) / 1800));
      }
    }

    if (opt.cr) {
      var rngCR = mulberry32(opt.seed == null ? 7 : opt.seed + 99);
      for (var c = 0; c < 4; c++) {
        var pos = Math.floor(rngCR() * (N - 10)) + 5;
        y[pos] += (2.5 + 6 * rngCR()) * (opt.cr > 1 ? opt.cr : 1);
        if (pos + 1 < N) y[pos + 1] += 0.35 * y[pos];
      }
    }

    y = convolveGaussian(y, opt.fwhm == null ? 8 : opt.fwhm);

    if (opt.shiftCm) {
      var step = AXIS[1] - AXIS[0], shift = opt.shiftCm / step;
      var shifted = new Array(N).fill(0);
      for (i = 0; i < N; i++) {
        var src = i - shift;
        var i0 = Math.floor(src), frac = src - i0;
        var a = y[clamp(i0, 0, N - 1)], b = y[clamp(i0 + 1, 0, N - 1)];
        shifted[i] = a * (1 - frac) + b * frac;
      }
      y = shifted;
    }

    var inten = opt.intensity == null ? 1 : opt.intensity;
    var noise = opt.noise == null ? 0.006 : opt.noise;
    var fluoNoise = opt.fluoNoise == null ? 0 : opt.fluoNoise;
    var rng = mulberry32(opt.seed == null ? 1 : opt.seed);
    for (i = 0; i < N; i++) {
      y[i] = y[i] * inten * (1 + 0.012 * Math.sin(i / 37)) + noise * gaussian(rng) + 0.0015 * gaussian(rng)
        + fluoNoise * gaussian(rng);
    }
    return y;
  }

  function fwhmAround(x, y, center, halfWindow) {
    var lo = center - halfWindow, hi = center + halfWindow;
    var peak = -Infinity, pi = 0, i;
    for (i = 0; i < N; i++) {
      if (x[i] >= lo && x[i] <= hi && y[i] > peak) { peak = y[i]; pi = i; }
    }
    if (!isFinite(peak) || peak <= 0) return { peak: 0, fwhm: NaN, area: 0, index: pi };
    var half = peak / 2, left = pi, right = pi;
    while (left > 0 && y[left] > half) left--;
    while (right < N - 1 && y[right] > half) right++;
    return {
      peak: peak,
      fwhm: x[right] - x[left],
      area: sum(y.slice(Math.max(0, pi - 25), Math.min(N, pi + 26))) * (x[1] - x[0]),
      index: pi
    };
  }

  /* ------------------------------------------------------------------ *
   * 线性代数：Jacobi 特征分解、岭回归、PCR
   * ------------------------------------------------------------------ */

  function jacobiEigen(Ain) {
    var n = Ain.length, A = Ain.map(function (r) { return r.slice(); });
    var V = [], i, j;
    for (i = 0; i < n; i++) { V.push(new Array(n).fill(0)); V[i][i] = 1; }
    for (var sweep = 0; sweep < 60; sweep++) {
      var off = 0;
      for (i = 0; i < n; i++) for (j = i + 1; j < n; j++) off += A[i][j] * A[i][j];
      if (off < 1e-18) break;
      for (var p = 0; p < n - 1; p++) {
        for (var q = p + 1; q < n; q++) {
          if (Math.abs(A[p][q]) < 1e-15) continue;
          var theta = (A[q][q] - A[p][p]) / (2 * A[p][q]);
          var t = (theta >= 0 ? 1 : -1) / (Math.abs(theta) + Math.sqrt(theta * theta + 1));
          var c = 1 / Math.sqrt(t * t + 1), s = t * c;
          var app = A[p][p], aqq = A[q][q], apq = A[p][q];
          for (i = 0; i < n; i++) {
            if (i === p || i === q) continue;
            var aip = A[i][p], aiq = A[i][q];
            A[i][p] = c * aip - s * aiq;
            A[i][q] = s * aip + c * aiq;
            A[p][i] = A[i][p];
            A[q][i] = A[i][q];
          }
          A[p][p] = c * c * app - 2 * s * c * apq + s * s * aqq;
          A[q][q] = s * s * app + 2 * s * c * apq + c * c * aqq;
          A[p][q] = 0;
          A[q][p] = 0;
          for (i = 0; i < n; i++) {
            var vip = V[i][p], viq = V[i][q];
            V[i][p] = c * vip - s * viq;
            V[i][q] = s * vip + c * viq;
          }
        }
      }
    }
    var order = [];
    for (i = 0; i < n; i++) order.push(i);
    order.sort(function (a, b) { return A[b][b] - A[a][a]; });
    return {
      values: order.map(function (k) { return A[k][k]; }),
      vectors: order.map(function (k) {
        return V.map(function (row) { return row[k]; });
      })
    };
  }

  function solve(A, b) {
    var n = b.length, M = A.map(function (r, i) { return r.slice().concat([b[i]]); });
    for (var col = 0; col < n; col++) {
      var piv = col;
      for (var r = col + 1; r < n; r++) if (Math.abs(M[r][col]) > Math.abs(M[piv][col])) piv = r;
      if (Math.abs(M[piv][col]) < 1e-12) return new Array(n).fill(0);
      var tmp = M[col]; M[col] = M[piv]; M[piv] = tmp;
      var d = M[col][col];
      for (var c = col; c <= n; c++) M[col][c] /= d;
      for (r = 0; r < n; r++) {
        if (r === col) continue;
        var f = M[r][col];
        if (!f) continue;
        for (c = col; c <= n; c++) M[r][c] -= f * M[col][c];
      }
    }
    return M.map(function (row) { return row[n]; });
  }

  function ridgeSolve(A, b, lambda) {
    var q = A[0].length;
    var AtA = [], Atb = [], i, j, k;
    for (i = 0; i < q; i++) { AtA.push(new Array(q).fill(0)); Atb.push(0); }
    for (k = 0; k < A.length; k++) {
      for (i = 0; i < q; i++) {
        Atb[i] += A[k][i] * b[k];
        for (j = 0; j < q; j++) AtA[i][j] += A[k][i] * A[k][j];
      }
    }
    for (i = 0; i < q; i++) AtA[i][i] += lambda;
    return solve(AtA, Atb);
  }

  function centerM(X) {
    var n = X.length, p = X[0].length, mx = new Array(p).fill(0);
    for (var i = 0; i < n; i++) for (var j = 0; j < p; j++) mx[j] += X[i][j] / n;
    return { mx: mx, Xc: X.map(function (row) { return row.map(function (v, j) { return v - mx[j]; }); }) };
  }

  function pcrFit(X, y, kMax) {
    var c = centerM(X), n = X.length, p = X[0].length;
    var my = mean(y), yc = y.map(function (v) { return v - my; });
    var G = [], i, j, k;
    for (i = 0; i < n; i++) { G.push(new Array(n).fill(0)); }
    for (i = 0; i < n; i++) for (j = i; j < n; j++) {
      var s = 0;
      for (k = 0; k < p; k++) s += c.Xc[i][k] * c.Xc[j][k];
      G[i][j] = s; G[j][i] = s;
    }
    var eig = jacobiEigen(G);
    var maxK = Math.min(kMax, n - 1);
    var S = [], U = [], V = [], B = [];
    for (k = 0; k < maxK; k++) {
      var lam = Math.max(eig.values[k], 0);
      var sK = Math.sqrt(lam);
      S.push(sK);
      U.push(eig.vectors[k]);
      var v = [];
      for (j = 0; j < p; j++) {
        var acc = 0;
        for (i = 0; i < n; i++) acc += c.Xc[i][j] * U[k][i];
        v.push(sK > 1e-10 ? acc / sK : 0);
      }
      V.push(v);
      var dot = 0;
      for (i = 0; i < n; i++) dot += U[k][i] * yc[i];
      B.push(sK > 1e-10 ? dot / sK : 0);
    }
    return { mx: c.mx, my: my, U: U, S: S, V: V, B: B, kMax: maxK };
  }

  function pcrPredict(model, x, k) {
    var out = model.my;
    for (var a = 0; a < Math.min(k, model.V.length); a++) {
      var score = 0;
      for (var j = 0; j < x.length; j++) score += (x[j] - model.mx[j]) * model.V[a][j];
      out += score * model.B[a];
    }
    return out;
  }

  function rmse(pred, truth) {
    var s = 0;
    for (var i = 0; i < pred.length; i++) s += (pred[i] - truth[i]) * (pred[i] - truth[i]);
    return Math.sqrt(s / pred.length);
  }

  /* 预处理：SG 平滑/导数、SNV、多项式基线 */
  function sgWeights(window, order, deriv) {
    if (window % 2 === 0) window += 1;
    var half = (window - 1) / 2;
    var q = order + 1;
    var rows = [], t, j, k, i;
    for (t = -half; t <= half; t++) {
      var row = [];
      for (j = 0; j < q; j++) row.push(Math.pow(t, j));
      rows.push(row);
    }
    var AtA = [];
    for (i = 0; i < q; i++) AtA.push(new Array(q).fill(0));
    for (i = 0; i < rows.length; i++) for (j = 0; j < q; j++) for (k = 0; k < q; k++) {
      AtA[j][k] += rows[i][j] * rows[i][k];
    }
    var inv = [];
    for (i = 0; i < q; i++) {
      var e = new Array(q).fill(0); e[i] = 1;
      inv.push(solve(AtA, e));
    }
    var step = AXIS[1] - AXIS[0];
    var fact = 1;
    for (k = 2; k <= deriv; k++) fact *= k;
    var w = [];
    for (j = 0; j < rows.length; j++) {
      var acc = 0;
      for (k = 0; k < q; k++) acc += inv[deriv][k] * rows[j][k];
      w.push(fact * acc / Math.pow(step, deriv));
    }
    return w;
  }

  function sgFilter(y, window, order, deriv) {
    deriv = deriv || 0;
    if (window % 2 === 0) window += 1;
    window = clamp(window, order + 2 + (deriv > 0 ? 1 : 0), 61);
    if (window % 2 === 0) window += 1;
    var coef = sgWeights(window, order, deriv);
    var half = (window - 1) / 2;
    var out = new Array(y.length).fill(0);
    for (var i = 0; i < y.length; i++) {
      var acc = 0;
      for (var j = -half; j <= half; j++) acc += y[clamp(i + j, 0, y.length - 1)] * coef[j + half];
      out[i] = acc;
    }
    return out;
  }

  function snv(y) {
    var m = mean(y), s = std(y) || 1;
    return y.map(function (v) { return (v - m) / s; });
  }

  function polyBaseline(y, order) {
    var x = AXIS, n = x.length, A = [], i, j;
    for (i = 0; i < n; i++) {
      var row = [];
      for (j = 0; j <= order; j++) row.push(Math.pow((x[i] - 200) / 3500, j));
      A.push(row);
    }
    var AtA = [], Atb = [];
    for (i = 0; i <= order; i++) { AtA.push(new Array(order + 1).fill(0)); Atb.push(0); }
    for (i = 0; i < n; i++) for (j = 0; j <= order; j++) {
      Atb[j] += A[i][j] * y[i];
      for (var k = 0; k <= order; k++) AtA[j][k] += A[i][j] * A[i][k];
    }
    var coef = solve(AtA, Atb);
    return y.map(function (v, idx) {
      var b = 0;
      for (var j2 = 0; j2 <= order; j2++) b += coef[j2] * Math.pow((x[idx] - 200) / 3500, j2);
      return v - b;
    });
  }

  /* ------------------------------------------------------------------ *
   * 互动 0：章首分诊
   * ------------------------------------------------------------------ */

  function mountTriage(root) {
    var key = 'ch09-sample-triage';
    root.setAttribute('data-state-key', key);
    var stages = [
      {
        id: 'receive', kicker: '收货', title: '先确认这批样品代表什么',
        q: '供应商 COA 显示乙醇 40.0%。验收员准备直接取样上机。你会先补哪一步？',
        options: [
          { id: 'coa', label: '以 COA 为准，取样后直接测', detail: 'COA 是供应商的声明，不是本批样品的测量证据。', correct: false },
          { id: 'sample', label: '记录批号、取样位置、封样与温度；确认样品均匀性并保留留样', detail: '把“一批货”变成有边界、可追溯的样品集合。', correct: true }
        ],
        why: '拉曼和 NIR 都只能测量进入仪器的那个试份。若样品分层、吸湿或取样不具代表性，后面的模型再准也无法补救。'
      },
      {
        id: 'measure', kicker: '测量', title: '相似度 0.98 意味着什么',
        q: '便携拉曼给出“乙醇，相似度 0.98”，但荧光背景明显高于平时。下一步最合理的是？',
        options: [
          { id: 'pass', label: '相似度超过 0.95，直接放行', detail: '阈值是方法验证的结果，不是通用常数；高荧光还可能压低真匹配分数。', correct: false },
          { id: 'verify', label: '核查波数校准与容器背景，增加积分或换波长，并另做定量', detail: '识别与定量是两条证据链，不能互相替代。', correct: true }
        ],
        why: '库检索回答“主要成分像什么”，不回答“含量是多少”。波数未校准、容器荧光或激光功率不足都会改变相似度。'
      },
      {
        id: 'process', kicker: '处理', title: '38.2% 与 40.0% 的差距',
        q: 'NIR 定量为 38.2%，低于内控下限。你首先做什么？',
        options: [
          { id: 'tune', label: '调整预处理和模型参数，直到结果接近 40%', detail: '为了让结果“好看”而调参，是把验证集变成训练集。', correct: false },
          { id: 'audit', label: '检查参考方法、模型适用域、批次差异与不确定度，再判断差距是否显著', detail: '先判断差异是否超出测量不确定度，再决定复测或拒收。', correct: true }
        ],
        why: '1.8% 的差距可能来自真实浓度、参考方法偏差、仪器漂移或模型外推。没有不确定度的比较只是数字相减。'
      },
      {
        id: 'report', kicker: '报告', title: '把结论写成可执行的行动',
        q: '综合两项结果，报告应该怎样写？',
        options: [
          { id: 'label', label: '写“不合格”，因为 NIR 低于下限', detail: '忽略了不确定度、适用域和识别/定量的证据边界。', correct: false },
          { id: 'bounded', label: '写预测值、区间、适用域状态与互补证据，并建议复测或标准方法确证', detail: '让结论可审查、可行动，并在证据不足时停止输出。', correct: true }
        ],
        why: '一个可辩护的结论至少包含：数值、不确定度、适用域、证据边界和下一步行动。'
      }
    ];

    var initial = { choices: {}, submitted: false };
    var state = loadState(key, initial);

    function draw() {
      var done = stages.filter(function (s) { return state.choices[s.id]; }).length;
      var body = stages.map(function (s, idx) {
        var chosen = state.choices[s.id];
        var options = s.options.map(function (o, oi) {
          var active = chosen === o.id;
          var mark = state.submitted && active ? (o.correct ? ' is-correct' : ' is-incorrect') : '';
          return '<button type="button" class="lab-option' + (active ? ' is-selected' : '') + mark + '" data-action="choose" data-stage="' + s.id
            + '" data-value="' + o.id + '" aria-pressed="' + (active ? 'true' : 'false') + '">'
            + '<span class="lab-option-letter">' + String.fromCharCode(65 + oi) + '</span>'
            + '<span><strong>' + esc(o.label) + '</strong><small>' + esc(o.detail) + '</small></span></button>';
        }).join('');
        var fb = '';
        if (state.submitted && chosen) {
          var opt = s.options.filter(function (o) { return o.id === chosen; })[0];
          fb = feedback(opt.correct ? 'success' : 'warning', opt.correct ? '这一步站得住脚' : '这一步会让结论失去支撑', esc(s.why));
        }
        return '<article class="lab-stage"><div class="lab-stage-number">' + (idx + 1) + '</div><div class="lab-stage-content">'
          + '<p class="lab-stage-kicker">' + esc(s.kicker) + '</p><h4>' + esc(s.title) + '</h4><p>' + esc(s.q) + '</p>'
          + '<div class="lab-option-grid">' + options + '</div>' + fb + '</div></article>';
      }).join('');

      var score = 0;
      stages.forEach(function (s) {
        var opt = s.options.filter(function (o) { return o.id === state.choices[s.id]; })[0];
        if (opt && opt.correct) score++;
      });
      var summary = '';
      if (state.submitted) {
        summary = feedback(score === 4 ? 'success' : 'warning', '四步判断：' + score + ' / 4',
          score === 4
            ? '你保持了“识别—定量—不确定度—行动”的证据分层。学完 9.3–9.9 后，请回到本题检查：你是否能说出每一步对应的失效边界？'
            : '至少有一个环节把“一个数字”或“一个相似度”当成了结论。请回到相应小节：收货与代表性（9.9）、识别与库检索（9.8）、定量与不确定度（9.3、9.9）、报告与 guard band（9.9）。');
      }

      root.innerHTML = '<section class="lab-shell"><header class="lab-header"><div>'
        + '<p class="lab-eyebrow">互动案例 · 第9章</p><h3>这批原料能不能放行？</h3>'
        + '<p>你是光谱分析负责人。四个判断分别对应收货、测量、处理和报告；每次选择都会改变后续可用的证据。</p></div>'
        + '<div class="lab-progress" aria-label="已完成 ' + done + ' / 4">' + progressDots(done, 4) + '<span>' + done + ' / 4</span></div></header>'
        + '<div class="lab-brief"><strong>批次背景</strong><ul>'
        + '<li>标示 40.0%（v/v）乙醇原料，便携拉曼相似度 0.98，NIR 定量 38.2%。</li>'
        + '<li>内控下限 39.0%；客户要求当天放行。</li>'
        + '<li>两台仪器分别在不同日期、由不同人员校准。</li></ul></div>'
        + '<div class="lab-stage-list">' + body + '</div>'
        + '<div class="lab-actions"><button type="button" class="lab-primary" data-action="submit">提交四步判断</button>'
        + '<button type="button" class="lab-secondary" data-action="reset">重置本题</button></div>'
        + summary
        + '<aside class="lab-note"><strong>带走的原则：</strong>识别回答“是什么”，定量回答“有多少”，不确定度回答“能不能据此行动”。三者不能互相替代。</aside>'
        + '</section>';
    }

    root.onclick = function (e) {
      var btn = e.target.closest('[data-action]');
      if (!btn || !root.contains(btn)) return;
      var action = btn.getAttribute('data-action');
      if (action === 'choose') {
        state.choices[btn.getAttribute('data-stage')] = btn.getAttribute('data-value');
        state.submitted = false;
      } else if (action === 'submit') {
        state.submitted = true;
      } else if (action === 'reset') {
        clearState(key);
        state = JSON.parse(JSON.stringify(initial));
      }
      saveState(key, state);
      draw();
    };
    draw();
  }
  /* ------------------------------------------------------------------ *
   * 互动 1：光子账本（9.1）
   * ------------------------------------------------------------------ */

  function mountPhoton(root) {
    var key = 'ch09-photon-ledger';
    root.setAttribute('data-state-key', key);
    var initial = { params: { laser: '785', shift: 1000, temp: 298 } };
    var state = loadState(key, initial);
    var p = state.params;

    function calc() {
      var lam = parseFloat(p.laser);
      var nu0 = 1e7 / lam;
      var shift = p.shift;
      var T = p.temp;
      return {
        lam: lam, nu0: nu0, shift: shift, T: T,
        ePhoton: 1239.841984 / lam,
        eShift: shift * 0.0001239842,
        stokesNm: 1e7 / (nu0 - shift),
        antiNm: 1e7 / (nu0 + shift),
        ratio: Math.pow((nu0 + shift) / (nu0 - shift), 4) * Math.exp(-1.4387769 * shift / T)
      };
    }

    function levelDiagram(c) {
      var W = 720, H = 300;
      var out = ['<svg viewBox="0 0 ' + W + ' ' + H + '" class="lab-spectrum" role="img" aria-label="能级与 Stokes/anti-Stokes 跃迁示意图">'];
      out.push('<defs><marker id="ch09ArrowPhoton" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#0b6095"/></marker></defs>');
      out.push('<rect class="lab-plot-bg" x="0" y="0" width="' + W + '" height="' + H + '"/>');
      out.push('<line x1="90" y1="238" x2="640" y2="238" stroke="#163b57" stroke-width="3"/>');
      out.push('<line x1="90" y1="120" x2="640" y2="120" stroke="#163b57" stroke-width="3"/>');
      out.push('<line x1="90" y1="58" x2="640" y2="58" stroke="#7a8f9c" stroke-width="2" stroke-dasharray="6 5"/>');
      out.push('<text x="78" y="243" text-anchor="end" font-size="12" fill="#163b57">v = 0</text>');
      out.push('<text x="78" y="125" text-anchor="end" font-size="12" fill="#163b57">v = 1（Δν̃ = ' + esc(fmt(c.shift, 0)) + ' cm⁻¹）</text>');
      out.push('<text x="78" y="63" text-anchor="end" font-size="12" fill="#7a8f9c">虚拟能级</text>');

      out.push('<line x1="250" y1="66" x2="250" y2="228" stroke="#b03a2e" stroke-width="3" marker-end="url(#ch09ArrowPhoton)"/>');
      out.push('<text x="262" y="150" font-size="12" fill="#b03a2e">Stokes：' + esc(fmt(c.stokesNm, 1)) + ' nm</text>');
      out.push('<text x="262" y="168" font-size="10.5" fill="#7b3b32">光子能量降低；常温下强度高</text>');

      out.push('<line x1="470" y1="228" x2="470" y2="66" stroke="#0b6095" stroke-width="3" marker-end="url(#ch09ArrowPhoton)"/>');
      out.push('<text x="482" y="150" font-size="12" fill="#0b6095">anti-Stokes：' + esc(fmt(c.antiNm, 1)) + ' nm</text>');
      out.push('<text x="482" y="168" font-size="10.5" fill="#0b6095">光子能量升高；强度 ∝ 激发态布居</text>');

      out.push('<line x1="120" y1="44" x2="120" y2="238" stroke="#147d54" stroke-width="2" stroke-dasharray="4 4"/>');
      out.push('<text x="126" y="38" font-size="11" fill="#147d54">激发 ' + esc(p.laser) + ' nm（' + esc(fmt(c.nu0, 0)) + ' cm⁻¹）</text>');
      out.push('</svg>');
      return out.join('');
    }

    function draw() {
      var c = calc();
      var logRatio = Math.log10(c.ratio);
      var barPct = clamp((logRatio + 6) / 6, 0, 1) * 100;
      var level = c.ratio > 0.02 ? '较强（可做 anti-Stokes 测温）' : c.ratio > 1e-4 ? '弱但可测（需长积分）' : '极弱（常规仪器难以检出）';
      var msg = c.ratio > 0.02
        ? '在这个温度与位移下，anti-Stokes 约为 Stokes 的 ' + fmt(c.ratio * 100, 1) + '%，足以用于温度传感；但也意味着样品温度波动会明显改变强度比。'
        : 'anti-Stokes 仅为 Stokes 的 ' + fmt(c.ratio * 100, 3) + '%。这解释了为什么常规拉曼几乎只测 Stokes，以及为什么 anti-Stokes 测温需要高功率、长积分或高温。';

      root.innerHTML = '<section class="lab-shell"><header class="lab-header"><div>'
        + '<p class="lab-eyebrow">互动 9.1 · 光子账本</p><h3>换一个激光波长，什么变了，什么没变？</h3>'
        + '<p>调节激发波长、拉曼位移和温度，观察峰位、光子能量与 anti-Stokes/Stokes 强度比。公式见式（9-2）。</p></div></header>'
        + '<div class="ch09-controls">'
        + selectControl('laser', '激发波长', [
          { value: '405', label: '405 nm' }, { value: '532', label: '532 nm' },
          { value: '633', label: '633 nm' }, { value: '785', label: '785 nm' }, { value: '1064', label: '1064 nm' }
        ])
        + control('shift', '拉曼位移 Δν̃', 100, 3500, 50, p.shift, ' cm⁻¹')
        + control('temp', '样品温度 T', 250, 420, 1, p.temp, ' K')
        + '</div>'
        + '<div class="lab-plot-wrap">' + levelDiagram(c)
        + '<div class="ch09-side">' + metric('光子能量', fmt(c.ePhoton, 2) + ' eV', '激发线')
          + metric('振动能量', fmt(c.eShift * 1000, 1) + ' meV', fmt(c.shift, 0) + ' cm⁻¹')
          + metric('强度比 I_AS / I_S', fmt(c.ratio, 4), level)
          + '<div class="ch09-mini-bar" role="img" aria-label="强度比的 log 尺度"><span style="width:' + barPct.toFixed(1) + '%"></span></div>'
          + '<p class="ch09-hint">横条为 log₁₀(比值) 从 −6 到 0 的位置；越靠右，anti-Stokes 越容易测到。</p>'
          + '</div></div>'
        + feedback('success', '读图要点', msg + ' 注意：峰位（拉曼位移）由分子决定，换激光只改变激发线与散射光的绝对波长。')
        + '<aside class="lab-note"><strong>边界：</strong>式（9-2）假设样品处于热平衡、激发体积内温度均匀。激光加热、相变或荧光背景会让实测比值偏离该式。</aside>'
        + '</section>';

      var sel = root.querySelector('[data-param="laser"]');
      if (sel) sel.value = String(p.laser);
      syncOutputs(root, p, { shift: ' cm⁻¹', temp: ' K' });
    }

    root.addEventListener('input', function (e) {
      var el = e.target.closest('[data-param]');
      if (!el) return;
      var name = el.getAttribute('data-param');
      p[name] = el.tagName === 'SELECT' ? el.value : parseFloat(el.value);
      saveState(key, state);
      draw();
    });
    draw();
  }

  /* ------------------------------------------------------------------ *
   * 互动 2：分辨率工作台（9.2）
   * ------------------------------------------------------------------ */

  function mountResolution(root) {
    var key = 'ch09-resolution-bench';
    root.setAttribute('data-state-key', key);
    var initial = { params: { trueFwhm: 8, instFwhm: 8, sep: 20 } };
    var state = loadState(key, initial);
    var p = state.params;

    function fineAxis(a, b, step) {
      var out = [];
      for (var v = a; v <= b + 1e-9; v += step) out.push(v);
      return out;
    }

    function compute() {
      var x = fineAxis(850, 1150, 0.5);
      var c1 = 1000 - p.sep / 2, c2 = 1000 + p.sep / 2;
      var trueY = x.map(function (v) {
        return pseudoVoigt(v, c1, p.trueFwhm, 1) + pseudoVoigt(v, c2, p.trueFwhm, 1);
      });
      var step = x[1] - x[0];
      var sigma = p.instFwhm / 2.3548 / step;
      var half = Math.ceil(sigma * 3);
      var kern = [], s = 0, k;
      for (k = -half; k <= half; k++) { var w = Math.exp(-0.5 * Math.pow(k / sigma, 2)); kern.push(w); s += w; }
      for (k = 0; k < kern.length; k++) kern[k] /= s;
      var obs = x.map(function (_, i) {
        var acc = 0;
        for (var j = -half; j <= half; j++) acc += trueY[clamp(i + j, 0, x.length - 1)] * kern[j + half];
        return acc;
      });
      function peakOf(arr) { return Math.max.apply(null, arr); }
      function fwhmOf(arr) {
        var pk = peakOf(arr), idx = arr.indexOf(pk), halfV = pk / 2, l = idx, r = idx;
        while (l > 0 && arr[l] > halfV) l--;
        while (r < arr.length - 1 && arr[r] > halfV) r++;
        return x[r] - x[l];
      }
      var centerIdx = Math.round((1000 - 850) / step);
      var dip = obs[centerIdx] / peakOf(obs);
      return {
        x: x, trueY: trueY, obs: obs,
        obsFwhm: fwhmOf(obs), trueFwhm: fwhmOf(trueY),
        dip: dip, retention: peakOf(obs) / peakOf(trueY),
        resolved: dip < 0.8
      };
    }

    function draw() {
      var r = compute();
      var yMax = Math.max.apply(null, r.trueY.concat(r.obs)) * 1.12;
      var plot = linePlot({
        x: [850, 1150], y: [0, yMax], aria: '真实双峰与仪器卷积后的观测谱',
        series: [
          { points: r.x.map(function (v, i) { return [v, r.trueY[i]]; }), color: '#147d54', width: 1.6, dash: '5 4' },
          { points: r.x.map(function (v, i) { return [v, r.obs[i]]; }), color: '#0b6095', width: 2.6 }
        ],
        xLabel: '拉曼位移 / cm⁻¹', yLabel: '强度（归一化）'
      });
      var verdict = r.resolved ? '可分辨（谷/峰 = ' + fmt(r.dip, 2) + '）' : '合并为一个峰（谷/峰 = ' + fmt(r.dip, 2) + '）';
      var msg = r.resolved
        ? '当前间距大于观测线宽，两个峰仍能看到谷。峰高保留 ' + fmt(r.retention * 100, 1) + '%，峰宽从 ' + fmt(r.trueFwhm, 1) + ' 变为 ' + fmt(r.obsFwhm, 1) + ' cm⁻¹；若用峰高定量，两台仪器会得到不同斜率。'
        : '仪器线形把两个峰卷积成一个宽峰。此时报告“峰位”仍有意义，但报告“两个峰的面积”或“峰高比”已经失去分辨基础。应提高分辨率、换仪器或改用能处理重叠峰的模型。';

      root.innerHTML = '<section class="lab-shell"><header class="lab-header"><div>'
        + '<p class="lab-eyebrow">互动 9.2 · 分辨率工作台</p><h3>同一个双峰，为什么两台仪器给出不同峰高？</h3>'
        + '<p>真实双峰为洛伦兹型，仪器线形为高斯型。改变真实峰宽、仪器分辨率与峰间距，观察卷积后的峰高、峰宽和谷深。</p></div></header>'
        + '<div class="ch09-controls">'
        + control('trueFwhm', '真实峰 FWHM', 2, 30, 0.5, p.trueFwhm, ' cm⁻¹')
        + control('instFwhm', '仪器线形 FWHM', 0.5, 30, 0.5, p.instFwhm, ' cm⁻¹')
        + control('sep', '双峰间距 Δ', 2, 80, 1, p.sep, ' cm⁻¹')
        + '</div>'
        + '<div class="lab-plot-wrap">' + plot
        + '<div class="ch09-side">' + metric('观测 FWHM', fmt(r.obsFwhm, 1) + ' cm⁻¹', '真实 ' + fmt(r.trueFwhm, 1))
          + metric('峰高保留率', fmt(r.retention * 100, 1) + '%', '卷积使峰高下降')
          + metric('谷 / 峰', fmt(r.dip, 2), r.resolved ? '可分辨' : '已合并')
          + '<p class="ch09-hint">虚线：真实双峰；实线：仪器卷积后的观测谱。谷/峰 &lt; 0.8 是常用判据，实际应结合信噪比。</p>'
          + '</div></div>'
        + feedback(r.resolved ? 'success' : 'warning', verdict, msg)
        + '<aside class="lab-note"><strong>公式：</strong>高斯近似下 FWHM<sub>obs</sub>² = FWHM<sub>true</sub>² + FWHM<sub>ILS</sub>²（式 9-6）。洛伦兹峰与高斯线形卷积后不再是纯高斯，因此图中用数值卷积而不是直接套公式。</aside>'
        + '</section>';
      syncOutputs(root, p, { trueFwhm: ' cm⁻¹', instFwhm: ' cm⁻¹', sep: ' cm⁻¹' });
    }

    root.addEventListener('input', function (e) {
      var el = e.target.closest('[data-param]');
      if (!el) return;
      p[el.getAttribute('data-param')] = parseFloat(el.value);
      saveState(key, state);
      draw();
    });
    draw();
  }

  /* ------------------------------------------------------------------ *
   * 互动 3：Beer–Lambert 边界（9.3）
   * ------------------------------------------------------------------ */

  function mountBeer(root) {
    var key = 'ch09-beer-law';
    root.setAttribute('data-state-key', key);
    var initial = { params: { conc: 40, stray: '0', bw: 4 } };
    var state = loadState(key, initial);
    var p = state.params;

    function measure(cMgL, strayIndex, bw) {
      var eps = 12000, mw = 300, path = 1;
      var cM = cMgL / mw / 1000;
      var aPeak = eps * cM * path;
      var bandFwhm = 25, center = 520;
      var slitPoints = 41;
      var lo = center - bw / 2, hi = center + bw / 2;
      var tSum = 0;
      for (var i = 0; i < slitPoints; i++) {
        var lam = lo + (hi - lo) * i / (slitPoints - 1);
        var a = aPeak * Math.exp(-4 * Math.LN2 * Math.pow((lam - center) / bandFwhm, 2));
        tSum += Math.pow(10, -a);
      }
      var aBand = -Math.log10(tSum / slitPoints);
      var s = [1e-4, 3e-4, 1e-3, 3e-3][parseInt(strayIndex, 10)] || 1e-4;
      var aApp = Math.log10((1 + s) / (Math.pow(10, -aBand) + s));
      return { aTrue: aPeak, aBand: aBand, aApp: aApp, s: s };
    }

    function draw() {
      var cur = measure(p.conc, p.stray, p.bw);
      var concs = [], apps = [], ideals = [];
      for (var c = 0; c <= 120; c += 2) {
        var m = measure(c, p.stray, p.bw);
        concs.push(c); apps.push(m.aApp); ideals.push(m.aTrue);
      }
      var yMax = Math.max.apply(null, apps.concat(ideals)) * 1.08 || 0.1;
      var linearMax = 0;
      for (var i = 0; i < concs.length; i++) {
        var dev = Math.abs(apps[i] - ideals[i]) / Math.max(ideals[i], 1e-9);
        if (concs[i] === 0) continue;
        if (dev <= 0.05) linearMax = concs[i];
        else break;
      }
      var bias = cur.aTrue > 0 ? (cur.aApp - cur.aTrue) / cur.aTrue * 100 : 0;
      var needDilution = cur.aTrue > 2 ? Math.ceil(cur.aTrue / 1.5) : 1;

      var plot = linePlot({
        x: [0, 120], y: [0, yMax], aria: '表观吸光度与真实吸光度随浓度变化的校准曲线',
        series: [
          { points: concs.map(function (cc, k) { return [cc, ideals[k]]; }), color: '#147d54', width: 1.8, dash: '6 4' },
          { points: concs.map(function (cc, k) { return [cc, apps[k]]; }), color: '#0b6095', width: 2.8 }
        ],
        markers: [{ x: p.conc, label: '当前 ' + fmt(p.conc, 0) + ' mg/L', color: '#b03a2e' }],
        regions: [{ x0: 0, x1: linearMax, color: '#147d54', opacity: 0.07 }],
        xLabel: '浓度 / mg·L⁻¹', yLabel: '吸光度 A'
      });

      var msg = cur.aTrue > 2
        ? '当前真实 A = ' + fmt(cur.aTrue, 2) + '，已进入非线性区；表观 A = ' + fmt(cur.aApp, 2) + '，偏差 ' + fmt(bias, 1) + '%。建议至少稀释 ' + needDilution + ' 倍后重测。'
        : '当前真实 A = ' + fmt(cur.aTrue, 2) + '，表观 A = ' + fmt(cur.aApp, 2) + '，偏差 ' + fmt(bias, 1) + '%。在线性区内，但仍需检查带宽与基质。';
      if (cur.s >= 1e-3 && cur.aTrue > 2.5) msg += ' 杂散光 s = ' + fmt(cur.s, 0) + ' 使高浓度端被“压缩”，曲线趋于平台。';

      root.innerHTML = '<section class="lab-shell"><header class="lab-header"><div>'
        + '<p class="lab-eyebrow">互动 9.3 · Beer–Lambert 边界</p><h3>校准曲线为什么会弯？</h3>'
        + '<p>改变浓度、杂散光和狭缝带宽，观察表观吸光度如何偏离线性。虚线是无偏离的理想值，绿色区域是按 5% 偏差判定的线性区。</p></div></header>'
        + '<div class="ch09-controls">'
        + control('conc', '浓度', 0, 120, 1, p.conc, ' mg/L')
        + selectControl('stray', '杂散光 s', [
          { value: '0', label: '1×10⁻⁴' }, { value: '1', label: '3×10⁻⁴' },
          { value: '2', label: '1×10⁻³' }, { value: '3', label: '3×10⁻³' }
        ])
        + control('bw', '狭缝带宽', 0, 20, 1, p.bw, ' nm')
        + '</div>'
        + '<div class="lab-plot-wrap">' + plot
        + '<div class="ch09-side">' + metric('真实 A', fmt(cur.aTrue, 2), 'εbc')
          + metric('表观 A', fmt(cur.aApp, 2), '含杂散光与带宽')
          + metric('相对偏差', fmt(bias, 1) + '%', '相对真实值')
          + metric('5% 线性上限', fmt(linearMax, 0) + ' mg/L', '按本模型')
          + '<p class="ch09-hint">把杂散光调到 10⁻³、浓度推到 80 mg/L，再观察曲线末端。</p>'
          + '</div></div>'
        + feedback(cur.aTrue > 2 ? 'warning' : 'success', cur.aTrue > 2 ? '已越过线性边界' : '仍在线性区内', msg)
        + '<aside class="lab-note"><strong>边界：</strong>杂散光公式见式（9-9）：A<sub>app</sub> = log₁₀[(1+s)/(10<sup>−A</sup>+s)]。当 A 很大时，10<sup>−A</sup> → 0，A<sub>app</sub> 趋于 −log₁₀s。</aside>'
        + '</section>';
      var sel = root.querySelector('[data-param="stray"]');
      if (sel) sel.value = String(p.stray);
      syncOutputs(root, p, { conc: ' mg/L', bw: ' nm' });
    }

    root.addEventListener('input', function (e) {
      var el = e.target.closest('[data-param]');
      if (!el) return;
      var name = el.getAttribute('data-param');
      p[name] = el.tagName === 'SELECT' ? el.value : parseFloat(el.value);
      saveState(key, state);
      draw();
    });
    draw();
  }

  /* ------------------------------------------------------------------ *
   * 互动 4：官能团归属（9.4）
   * ------------------------------------------------------------------ */

  function mountIrAssignment(root) {
    var key = 'ch09-ir-assignment';
    root.setAttribute('data-state-key', key);
    var peaks = [
      { wn: 3350, answer: 'oh', label: 'O–H 伸缩' },
      { wn: 2960, answer: 'ch', label: 'C–H 伸缩（sp³）' },
      { wn: 1715, answer: 'co', label: 'C=O 伸缩' },
      { wn: 1600, answer: 'cc', label: '芳环 C=C' },
      { wn: 1450, answer: 'bend', label: 'CH₂ 弯曲' },
      { wn: 1220, answer: 'co', label: 'C–O 伸缩' },
      { wn: 1050, answer: 'co', label: 'C–O 伸缩' },
      { wn: 750, answer: 'bend', label: '芳环 C–H 面外弯曲' }
    ];
    var questions = {
      oh: { q: '该峰（{wn} cm⁻¹）最可能来自哪种振动？', options: [['ch', 'C–H 伸缩'], ['oh', 'O–H 伸缩（氢键）'], ['co', 'C=O 伸缩']], why: '3200–3550 cm⁻¹ 的宽峰是氢键化 O–H 的典型特征；游离 O–H 更尖、更靠 3600 cm⁻¹。' },
      ch: { q: '该峰（{wn} cm⁻¹）最可能来自？', options: [['oh', 'O–H 伸缩'], ['ch', 'C–H 伸缩'], ['cc', 'C=C 伸缩']], why: 'sp³ C–H 伸缩集中在 2850–2960 cm⁻¹，是烷基链的常见强峰。' },
      co: { q: '该峰（{wn} cm⁻¹）最可能来自？', options: [['cc', 'C=C 伸缩'], ['co', 'C=O 或 C–O 伸缩'], ['oh', 'O–H 弯曲']], why: '1700 cm⁻¹ 附近通常是 C=O 伸缩；1000–1300 cm⁻¹ 则常见 C–O 伸缩。两者位置不同，不能只凭“含氧”判断。' },
      cc: { q: '该峰（{wn} cm⁻¹）最可能来自？', options: [['co', 'C=O 伸缩'], ['cc', '芳环 C=C 骨架振动'], ['ch', 'C–H 伸缩']], why: '芳环骨架振动通常在 1450–1600 cm⁻¹ 出现多峰；单凭一个峰不能确定取代模式。' },
      bend: { q: '该峰（{wn} cm⁻¹）最可能来自？', options: [['oh', 'O–H 伸缩'], ['bend', 'CH₂ 弯曲或芳环 C–H 面外弯曲'], ['co', 'C=O 伸缩']], why: '1450 cm⁻¹ 常见 CH₂ 弯曲；750 cm⁻¹ 附近的强峰常与芳环单取代的 C–H 面外弯曲有关。' }
    };
    var initial = { selected: 0, answers: {}, checked: false };
    var state = loadState(key, initial);

    function spectrum() {
      var x = [], y = [];
      var bands = [
        [3350, 130, 0.52], [2960, 45, 0.72], [1715, 32, 0.95], [1600, 36, 0.52],
        [1450, 32, 0.5], [1220, 48, 0.62], [1050, 55, 0.68], [750, 42, 0.46]
      ];
      for (var v = 600; v <= 3800; v += 4) {
        var s = 0.045;
        for (var b = 0; b < bands.length; b++) s += pseudoVoigt(v, bands[b][0], bands[b][1], bands[b][2]);
        x.push(v); y.push(s);
      }
      return { x: x, y: y };
    }

    function draw() {
      var sp = spectrum();
      var selectedPeak = peaks[state.selected];
      var q = questions[selectedPeak.answer];
      var options = q.options.map(function (o, idx) {
        var active = state.answers[state.selected] === o[0];
        var mark = state.checked && active ? (o[0] === selectedPeak.answer ? ' is-correct' : ' is-incorrect') : '';
        return '<button type="button" class="lab-option' + (active ? ' is-selected' : '') + mark + '" data-action="answer" data-value="' + o[0] + '" aria-pressed="' + (active ? 'true' : 'false') + '">'
          + '<span class="lab-option-letter">' + String.fromCharCode(65 + idx) + '</span><span><strong>' + esc(o[1]) + '</strong></span></button>';
      }).join('');
      var score = peaks.filter(function (pk, idx) {
        return state.answers[idx] === pk.answer;
      }).length;
      var fb = '';
      if (state.checked) {
        var ans = state.answers[state.selected];
        if (!ans) fb = feedback('warning', '请先选择一个归属', '每个峰至少要给出一个判断，才能检验你是否真正理解峰位与结构的关系。');
        else {
          var ok = ans === selectedPeak.answer;
          var correctText = q.options.filter(function (o) { return o[0] === selectedPeak.answer; })[0][1];
          fb = feedback(ok ? 'success' : 'warning', ok ? '归属正确' : '归属需要修正', esc(q.why) + (ok ? '' : ' 正确答案是「' + esc(correctText) + '」。'));
        }
      }
      var plot = linePlot({
        x: [600, 3800], y: [0, Math.max.apply(null, sp.y) * 1.1],
        series: [{ points: sp.x.map(function (v, i) { return [v, sp.y[i]]; }), color: '#0b6095', width: 2.2 }],
        markers: peaks.map(function (pk, idx) {
          return { x: pk.wn, label: String(idx + 1), color: idx === state.selected ? '#b03a2e' : '#6b8798' };
        }),
        xLabel: '波数 / cm⁻¹', yLabel: '吸光度（示意）', aria: '含八个标注峰的示意红外谱'
      });

      root.innerHTML = '<section class="lab-shell"><header class="lab-header"><div>'
        + '<p class="lab-eyebrow">互动 9.4 · 峰归属诊断</p><h3>先选峰，再判断：它说明什么？</h3>'
        + '<p>下面是含八个特征峰的示意 MIR 谱。点击峰号，选择一个最可能的归属；每个峰只考一个判断，但都要求你说明依据。</p></div>'
        + '<div class="lab-progress">' + progressDots(Object.keys(state.answers).length, peaks.length) + '<span>' + Object.keys(state.answers).length + ' / ' + peaks.length + '</span></div></header>'
        + '<div class="ch09-peak-row">' + peaks.map(function (pk, idx) {
          return '<button type="button" class="lab-tab' + (idx === state.selected ? ' is-selected' : '') + '" data-action="select" data-idx="' + idx + '">' + (idx + 1) + '　' + pk.wn + '</button>';
        }).join('') + '</div>'
        + '<div class="lab-plot-wrap">' + plot
        + '<div class="ch09-side">' + metric('当前峰', selectedPeak.wn + ' cm⁻¹', '第 ' + (state.selected + 1) + ' 号')
          + '<h4 class="ch09-question">' + esc(q.q.replace('{wn}', selectedPeak.wn)) + '</h4>'
          + '<div class="lab-option-grid ch09-option-stack">' + options + '</div>'
          + '</div></div>'
        + fb
        + '<div class="lab-actions"><button type="button" class="lab-primary" data-action="check">提交本题</button>'
        + '<button type="button" class="lab-secondary" data-action="reset">重置</button>'
        + '<span class="ch09-score">已答对 ' + score + ' / ' + peaks.length + '</span></div>'
        + '<aside class="lab-note"><strong>边界：</strong>峰位只是候选证据。氢键、共轭、晶型和取代基都会移动峰位；归属应结合多条峰、拉曼互补信息和标准谱比对。</aside>'
        + '</section>';
    }

    root.onclick = function (e) {
      var btn = e.target.closest('[data-action]');
      if (!btn || !root.contains(btn)) return;
      var action = btn.getAttribute('data-action');
      if (action === 'select') {
        state.selected = parseInt(btn.getAttribute('data-idx'), 10);
        state.checked = false;
      } else if (action === 'answer') {
        state.answers[state.selected] = btn.getAttribute('data-value');
        state.checked = false;
      } else if (action === 'check') {
        state.checked = true;
      } else if (action === 'reset') {
        clearState(key); state = JSON.parse(JSON.stringify(initial));
      }
      saveState(key, state);
      draw();
    };
    draw();
  }
  /* ------------------------------------------------------------------ *
   * 互动 5：荧光救援（9.5）
   * ------------------------------------------------------------------ */

  function mountFluorescence(root) {
    var key = 'ch09-fluorescence-rescue';
    root.setAttribute('data-state-key', key);
    var initial = { params: { laser: '785', conc: 20, fluo: 1.0, baseline: 4, median: 0 } };
    var state = loadState(key, initial);
    var p = state.params;

    function medianFilter(y, width) {
      var half = (width - 1) / 2, out = [];
      for (var i = 0; i < y.length; i++) {
        var win = [];
        for (var j = -half; j <= half; j++) win.push(y[clamp(i + j, 0, y.length - 1)]);
        win.sort(function (a, b) { return a - b; });
        out.push(win[half]);
      }
      return out;
    }

    function compute() {
      var laser = String(p.laser);
      var fluoScale = laser === '532' ? 1.7 : laser === '785' ? 0.55 : 0.12;
      var ramanScale = laser === '532' ? 1.25 : laser === '785' ? 1.0 : 0.32;
      var noise = laser === '532' ? 0.004 : laser === '785' ? 0.006 : 0.014;
      var clean = makeRaman({ conc: p.conc, fluo: 0, cr: 0, noise: 0.001, fwhm: laser === '1064' ? 12 : 8, intensity: ramanScale, seed: 11 });
      var fluoAmp = p.fluo * fluoScale;
      var raw = makeRaman({ conc: p.conc, fluo: fluoAmp, cr: 1, noise: noise, fwhm: laser === '1064' ? 12 : 8, intensity: ramanScale, seed: 23, fluoNoise: 0.09 * Math.sqrt(fluoAmp + 1e-6) });
      var corrected = p.median ? medianFilter(raw, 3) : raw.slice();
      corrected = polyBaseline(corrected, parseInt(p.baseline, 10));
      var cleanC = polyBaseline(clean, parseInt(p.baseline, 10));
      var region = [];
      for (var i = 0; i < N; i++) if (AXIS[i] >= 950 && AXIS[i] <= 1030) region.push(corrected[i]);
      var noiseSd = std(region) || 1e-6;
      var pk = fwhmAround(AXIS, corrected, 883, 40);
      return { raw: raw, corrected: corrected, clean: cleanC, snr: pk.peak / noiseSd, peak: pk.peak, noiseSd: noiseSd };
    }

    function draw() {
      var r = compute();
      var yMax = Math.max.apply(null, r.raw.concat(r.corrected, r.clean)) * 1.08;
      var yMin = Math.min.apply(null, r.corrected) - 0.05;
      var plot = linePlot({
        x: [200, 3700], y: [yMin, yMax], aria: '原始拉曼谱、荧光基线与校正后的谱',
        series: [
          { points: AXIS.map(function (v, i) { return [v, r.raw[i]]; }), color: '#b06a8a', width: 1.3 },
          { points: AXIS.map(function (v, i) { return [v, r.corrected[i]]; }), color: '#0b6095', width: 2.4 },
          { points: AXIS.map(function (v, i) { return [v, r.clean[i]]; }), color: '#147d54', width: 1.5, dash: '5 4' }
        ],
        markers: [{ x: 883, label: '883 cm⁻¹', color: '#b03a2e' }],
        xLabel: '拉曼位移 / cm⁻¹', yLabel: '强度（任意单位）'
      });
      var visible = r.snr > 3;
      var msg = visible
        ? '校正后 883 cm⁻¹ 峰的 SNR ≈ ' + fmt(r.snr, 1) + '，可以进入下一步定量。但请检查基线是否削掉了宽峰，以及宇宙射线是否留下了残余。'
        : '校正后 SNR ≈ ' + fmt(r.snr, 1) + '，仍低于常用检出判据（SNR > 3）。继续调基线参数不会“创造”信号：应增加积分时间、换更长波长降低荧光，或改用 SERS/其他方法。';
      var laserMsg = String(p.laser) === '532' ? '532 nm 的荧光通常最强；若样品有荧光，优先尝试 785 nm。' : String(p.laser) === '1064' ? '1064 nm 荧光最低，但拉曼强度按 ν⁴ 下降，需要更长积分或更高功率。' : '785 nm 是手持拉曼常用的折中：荧光较低，硅探测器效率仍高。';

      root.innerHTML = '<section class="lab-shell"><header class="lab-header"><div>'
        + '<p class="lab-eyebrow">互动 9.5 · 荧光救援</p><h3>信号被荧光淹没时，先换波长还是先调基线？</h3>'
        + '<p>改变激发波长、荧光强度和基线阶数，观察 883 cm⁻¹ 峰的 SNR。虚线是无荧光、无宇宙射线的参考谱。</p></div></header>'
        + '<div class="ch09-controls">'
        + selectControl('laser', '激发波长', [
          { value: '532', label: '532 nm' }, { value: '785', label: '785 nm' }, { value: '1064', label: '1064 nm' }
        ])
        + control('fluo', '荧光强度', 0, 3, 0.1, p.fluo, '×')
        + control('baseline', '基线阶数', 0, 6, 1, p.baseline, '')
        + toggleControl('median', '先去宇宙射线（3 点中值）', !!parseInt(p.median, 10))
        + '</div>'
        + '<div class="lab-plot-wrap">' + plot
        + '<div class="ch09-side">' + metric('SNR（883 cm⁻¹）', fmt(r.snr, 1), visible ? '可检出' : '低于判据')
          + metric('噪声 σ', fmt(r.noiseSd, 4), '950–1030 cm⁻¹ 残差')
          + metric('峰高', fmt(r.peak, 3), '基线校正后')
          + metric('荧光水平', fmt(p.fluo, 1) + '×', laserMsg)
          + '</div></div>'
        + feedback(visible ? 'success' : 'warning', visible ? '峰已恢复到可检出水平' : '仍然不可靠', msg)
        + '<aside class="lab-note"><strong>边界：</strong>多项式基线只能去除慢变荧光；若荧光结构与拉曼峰宽相当，基线校正会同时削掉信号。此时应换波长、做 SERDS 或改用其他技术，而不是继续加高阶多项式。</aside>'
        + '</section>';
      var sel = root.querySelector('[data-param="laser"]');
      if (sel) sel.value = String(p.laser);
      syncOutputs(root, p, { fluo: '×', baseline: '' });
    }

    root.addEventListener('input', function (e) {
      var el = e.target.closest('[data-param]');
      if (!el) return;
      var name = el.getAttribute('data-param');
      if (el.type === 'checkbox') p[name] = el.checked ? 1 : 0;
      else p[name] = el.tagName === 'SELECT' ? el.value : parseFloat(el.value);
      saveState(key, state);
      draw();
    });
    draw();
  }

  /* ------------------------------------------------------------------ *
   * 互动 6：预处理实验台（9.6）
   * ------------------------------------------------------------------ */

  function mountPreprocess(root) {
    var key = 'ch09-preprocess-bench';
    root.setAttribute('data-state-key', key);
    var initial = { params: { window: 11, order: '3', deriv: '0', norm: 'none', baseline: 1 } };
    var state = loadState(key, initial);
    var p = state.params;

    function process(y, withBaseline, skipSg) {
      var out = withBaseline ? polyBaseline(y, 3) : y.slice();
      if (!skipSg) out = sgFilter(out, parseInt(p.window, 10), parseInt(p.order, 10), parseInt(p.deriv, 10));
      if (p.norm === 'snv') out = snv(out);
      if (p.norm === 'vector') {
        var norm = Math.sqrt(sum(out.map(function (v) { return v * v; }))) || 1;
        out = out.map(function (v) { return v / norm; });
      }
      return out;
    }

    function compute() {
      var noisyRaw = makeRaman({ conc: 20, fluo: 1.1, cr: 0, noise: 0.012, fwhm: 8, baseline: 0.08, seed: 31 });
      var base = process(noisyRaw, !!parseInt(p.baseline, 10), true);
      var proc = process(noisyRaw, !!parseInt(p.baseline, 10), false);
      var hBase = fwhmAround(AXIS, base, 883, 45);
      var hProc = fwhmAround(AXIS, proc, 883, 45);
      var h1450Base = fwhmAround(AXIS, base, 1450, 60).peak;
      var h1450Proc = fwhmAround(AXIS, proc, 1450, 60).peak;
      var deriv = parseInt(p.deriv, 10);
      var ratioBase = h1450Base > 1e-6 ? hBase.peak / h1450Base : null;
      var ratioProc = h1450Proc > 1e-6 ? hProc.peak / h1450Proc : null;
      var region = [];
      for (var i = 0; i < N; i++) if (AXIS[i] >= 950 && AXIS[i] <= 1030) region.push(proc[i]);
      var sd = std(region) || 1e-9;
      return {
        raw: noisyRaw, base: base, proc: proc,
        retention: deriv === 0 && hBase.peak > 0 ? hProc.peak / hBase.peak : null,
        widthChange: deriv === 0 && hBase.fwhm > 0 ? hProc.fwhm / hBase.fwhm : null,
        ratioBias: (deriv === 0 && ratioBase != null && ratioProc != null)
          ? (ratioProc - ratioBase) / Math.max(1e-9, Math.abs(ratioBase)) : null,
        snr: hProc.peak / sd
      };
    }

    function draw() {
      var r = compute();
      var shown = parseInt(p.deriv, 10) > 0 ? [r.proc] : [r.base, r.proc];
      var yMax = Math.max.apply(null, shown.reduce(function (acc, arr) { return acc.concat(arr); }, [])) * 1.08;
      var yMin = Math.min.apply(null, shown.reduce(function (acc, arr) { return acc.concat(arr); }, [])) - 0.02;
      var series = [];
      if (parseInt(p.deriv, 10) === 0) {
        series.push({ points: AXIS.map(function (v, i) { return [v, r.base[i]]; }), color: '#147d54', width: 1.6, dash: '5 4' });
      }
      series.push({ points: AXIS.map(function (v, i) { return [v, r.proc[i]]; }), color: '#0b6095', width: 2.4 });
      var plot = linePlot({
        x: [600, 3700], y: [yMin, yMax], aria: '未平滑谱与预处理后的谱',
        series: series,
        markers: [{ x: 883, label: '883', color: '#b03a2e' }, { x: 1450, label: '1450', color: '#6b8798' }],
        xLabel: '拉曼位移 / cm⁻¹', yLabel: p.norm === 'none' ? '强度' : '归一化强度'
      });
      var tooWide = parseInt(p.window, 10) > 25 || (r.retention != null && r.retention < 0.8);
      var msg = tooWide
        ? '窗口 ' + p.window + ' 点已接近或超过 883 cm⁻¹ 峰的宽度，峰高保留率仅 ' + fmt(r.retention * 100, 1) + '%。平滑不是“越平越好”。'
        : '当前峰高保留 ' + (r.retention == null ? '—' : fmt(r.retention * 100, 1) + '%')
          + '，峰宽变为参考的 ' + (r.widthChange == null ? '—' : fmt(r.widthChange, 2) + ' 倍')
          + '，峰高比偏差 ' + (r.ratioBias == null ? '—' : fmt(r.ratioBias * 100, 1) + '%') + '。';
      if (parseInt(p.deriv, 10) > 0) msg += ' 导数谱增强峰位信息，但会把噪声放大；峰高与面积比的物理含义改变，图中仅作相对比较。';
      if (p.norm === 'snv' || p.norm === 'vector') msg += ' 归一化会删除整体强度；若目标是绝对浓度，这一步需要证据支持。';

      root.innerHTML = '<section class="lab-shell"><header class="lab-header"><div>'
        + '<p class="lab-eyebrow">互动 9.6 · 预处理实验台</p><h3>把曲线调“漂亮”，还是把假设调正确？</h3>'
        + '<p>同一套参数会同时改变峰高、峰宽、峰高比和 SNR。虚线是未做 SG 的同一谱（基线/归一化相同）；请寻找“保留信号”与“压制噪声”的平衡。</p></div></header>'
        + '<div class="ch09-controls">'
        + control('window', 'SG 窗口', 3, 41, 2, p.window, ' 点')
        + selectControl('order', '多项式阶数', [{ value: '2', label: '2' }, { value: '3', label: '3' }, { value: '4', label: '4' }])
        + selectControl('deriv', '导数阶数', [{ value: '0', label: '0（平滑）' }, { value: '1', label: '1 阶' }, { value: '2', label: '2 阶' }])
        + selectControl('norm', '归一化', [{ value: 'none', label: '不归一化' }, { value: 'snv', label: 'SNV' }, { value: 'vector', label: '向量' }])
        + toggleControl('baseline', '先做 3 阶多项式基线', !!parseInt(p.baseline, 10))
        + '</div>'
        + '<div class="lab-plot-wrap">' + plot
        + '<div class="ch09-side">' + metric('峰高保留率', r.retention == null ? '—' : fmt(r.retention * 100, 1) + '%', '相对参考谱')
          + metric('峰宽比', r.widthChange == null ? '—' : fmt(r.widthChange, 2), '1.0 为不变')
          + metric('峰高比偏差', r.ratioBias == null ? '—' : fmt(r.ratioBias * 100, 1) + '%', '883 / 1450（导数谱不适用）')
          + metric('SNR（883）', fmt(r.snr, 1), '950–1030 残差')
          + '</div></div>'
        + feedback(tooWide ? 'warning' : 'success', tooWide ? '平滑正在吃掉信号' : '当前参数可接受', msg)
        + '<aside class="lab-note"><strong>边界：</strong>任何预处理参数都应在训练折内选择，并用独立样品验证。图中“峰高保留率”和“峰高比偏差”是比“曲线是否平滑”更可靠的检查指标。</aside>'
        + '</section>';
      ['order', 'deriv', 'norm'].forEach(function (name) {
        var sel = root.querySelector('[data-param="' + name + '"]');
        if (sel) sel.value = String(p[name]);
      });
      syncOutputs(root, p, { window: ' 点' });
    }

    root.addEventListener('input', function (e) {
      var el = e.target.closest('[data-param]');
      if (!el) return;
      var name = el.getAttribute('data-param');
      if (el.type === 'checkbox') p[name] = el.checked ? 1 : 0;
      else p[name] = el.tagName === 'SELECT' ? el.value : parseFloat(el.value);
      saveState(key, state);
      draw();
    });
    draw();
  }

  /* ------------------------------------------------------------------ *
   * 互动 7：潜变量与划分（9.7）
   * ------------------------------------------------------------------ */

  function mountLatent(root) {
    var key = 'ch09-latent-components';
    root.setAttribute('data-state-key', key);
    var initial = { k: 4 };
    var state = loadState(key, initial);
    var K_MAX = 8;
    var cache = null;

    function buildData() {
      var train = [], test = [];
      var rng = mulberry32(20261009);
      for (var b = 0; b < 3; b++) {
        var lo = [2, 15, 28][b], hi = [15, 28, 40][b];
        for (var i = 0; i < 16; i++) {
          var conc = clamp(lo + i * (hi - lo) / 15 + (rng() - 0.5) * 1.5, 0.5, 40);
          var raw = makeRaman({
            conc: conc, fluo: 0.12 + 0.05 * b, cr: 0, noise: 0.008,
            baseline: 0.02 * (b - 1), seed: 500 + b * 100 + i,
            fwhm: 10, intensity: 0.9 + 0.06 * b
          });
          train.push({ x: snv(polyBaseline(raw, 3)), y: conc, batch: b });
        }
      }
      for (var t = 0; t < 12; t++) {
        var c2 = 3 + t * 34 / 11 + (rng() - 0.5) * 1.2;
        var raw2 = makeRaman({
          conc: c2, fluo: 0.16, cr: 0, noise: 0.008, baseline: 0.01,
          seed: 900 + t, fwhm: 10, intensity: 1.0
        });
        test.push({ x: snv(polyBaseline(raw2, 3)), y: c2, batch: t % 3 });
      }
      return { train: train, test: test };
    }

    function cvCurve(samples, folds) {
      var errs = new Array(K_MAX).fill(0), count = 0;
      folds.forEach(function (testIdx) {
        var train = [], test = [];
        samples.forEach(function (s, i) {
          if (testIdx.indexOf(i) >= 0) test.push(s); else train.push(s);
        });
        var model = pcrFit(train.map(function (s) { return s.x; }), train.map(function (s) { return s.y; }), K_MAX);
        test.forEach(function (s) {
          for (var k = 1; k <= K_MAX; k++) {
            var pred = pcrPredict(model, s.x, k);
            errs[k - 1] += (pred - s.y) * (pred - s.y);
          }
        });
        count += test.length;
      });
      return errs.map(function (e) { return Math.sqrt(e / count); });
    }

    function randomFolds(n, groups) {
      var idx = [];
      for (var i = 0; i < n; i++) idx.push(i);
      var rng = mulberry32(7);
      for (i = n - 1; i > 0; i--) {
        var j = Math.floor(rng() * (i + 1));
        var tmp = idx[i]; idx[i] = idx[j]; idx[j] = tmp;
      }
      var folds = [];
      for (var f = 0; f < groups; f++) folds.push([]);
      idx.forEach(function (v, pos) { folds[pos % groups].push(v); });
      return folds;
    }

    function groupFolds(samples) {
      var map = {};
      samples.forEach(function (s, i) {
        if (!map[s.batch]) map[s.batch] = [];
        map[s.batch].push(i);
      });
      return Object.keys(map).map(function (k) { return map[k]; });
    }

    function compute() {
      if (!cache) cache = buildData();
      var tr = cache.train;
      var random = cvCurve(tr, randomFolds(tr.length, 5));
      var grouped = cvCurve(tr, groupFolds(tr));
      var bestR = 0, bestG = 0;
      for (var i = 1; i < K_MAX; i++) {
        if (random[i] < random[bestR]) bestR = i;
        if (grouped[i] < grouped[bestG]) bestG = i;
      }
      return { train: tr, test: cache.test, random: random, grouped: grouped, bestR: bestR + 1, bestG: bestG + 1 };
    }

    function draw() {
      var r = compute();
      var yMax = Math.max.apply(null, r.random.concat(r.grouped)) * 1.12;
      var plot = linePlot({
        x: [1, K_MAX], y: [0, yMax], aria: '随机划分与按批次分组的交叉验证误差曲线',
        series: [
          { points: r.random.map(function (v, i) { return [i + 1, v]; }), color: '#b06a8a', width: 2.2, dash: '5 4' },
          { points: r.grouped.map(function (v, i) { return [i + 1, v]; }), color: '#0b6095', width: 3 }
        ],
        markers: [{ x: state.k, label: '当前 k=' + state.k, color: '#b03a2e' }],
        xLabel: '潜变量数 k', yLabel: '交叉验证 RMSE / %(v/v)'
      });
      var chosenR = r.random[state.k - 1], chosenG = r.grouped[state.k - 1];
      var gap = (r.grouped[state.k - 1] - r.random[state.k - 1]) / Math.max(1e-9, r.grouped[state.k - 1]) * 100;
      var advice;
      if (state.k > r.bestG + 1) advice = '当前 k 已超过分组 CV 的最优点（k=' + r.bestG + '），分组误差开始上升：模型正在学习批次特征。';
      else if (state.k < r.bestG - 1) advice = '当前 k 低于分组 CV 的最优点（k=' + r.bestG + '），模型欠拟合，浓度信息尚未充分利用。';
      else advice = '当前 k 接近分组 CV 的最优点（k=' + r.bestG + '）。注意随机 CV 的最优点是 k=' + r.bestR + '，两者不一致本身就是警告。';

      root.innerHTML = '<section class="lab-shell"><header class="lab-header"><div>'
        + '<p class="lab-eyebrow">互动 9.7 · 潜变量与划分</p><h3>为什么随机交叉验证会“更好看”？</h3>'
        + '<p>48 条模拟拉曼谱来自三个批次，但三个批次的浓度范围不同（B1 低、B2 中、B3 高），批次与浓度混杂。分别用随机 5 折与按批次留一做 PCR；真实计算，非示意曲线。切换 k，观察两条误差曲线如何分叉。</p></div></header>'
        + '<div class="ch09-controls ch09-k-row">'
        + '<span class="ch09-control-label">潜变量数 k</span>'
        + '<div class="ch09-k-buttons">' + Array.apply(null, Array(K_MAX)).map(function (_, i) {
          return '<button type="button" class="lab-tab' + (state.k === i + 1 ? ' is-selected' : '') + '" data-action="k" data-k="' + (i + 1) + '">' + (i + 1) + '</button>';
        }).join('') + '</div></div>'
        + '<div class="lab-plot-wrap">' + plot
        + '<div class="ch09-side">' + metric('随机 5 折 RMSE', fmt(chosenR, 2), '最优点 k=' + r.bestR)
          + metric('按批次留一 RMSE', fmt(chosenG, 2), '最优点 k=' + r.bestG)
          + metric('乐观偏差', fmt(gap, 1) + '%', '相对分组误差')
          + '<p class="ch09-hint">粉色虚线：随机 5 折；蓝色实线：按批次留一。两条线共享同一批谱图与同一套 PCR 实现。</p>'
          + '</div></div>'
        + feedback(state.k > r.bestG + 1 ? 'warning' : 'success', advice, '随机划分会把同批次、同荧光水平的样品同时放进训练与测试，模型可以“记住批次”而不是“学会浓度”。部署到新批次时，只有分组误差更接近真实表现。')
        + '<aside class="lab-note"><strong>边界：</strong>分组 CV 也不是万能的。若未来样品来自全新仪器或全新基质，还需要“留一仪器/留一基质”验证；划分单位必须由部署场景决定。</aside>'
        + '</section>';
    }

    root.onclick = function (e) {
      var btn = e.target.closest('[data-action="k"]');
      if (!btn || !root.contains(btn)) return;
      state.k = parseInt(btn.getAttribute('data-k'), 10);
      saveState(key, state);
      draw();
    };
    draw();
  }

  /* ------------------------------------------------------------------ *
   * 互动 8：跨仪器迁移（9.8）
   * ------------------------------------------------------------------ */

  function mountTransfer(root) {
    var key = 'ch09-transfer-bench';
    root.setAttribute('data-state-key', key);
    var initial = { method: 'pds' };
    var state = loadState(key, initial);
    var cache = null;

    function prep(raw) { return snv(polyBaseline(raw, 3)); }

    function buildData() {
      var master = [], pairedM = [], pairedS = [], testS = [], testY = [];
      var rng = mulberry32(31415);
      var i;
      for (i = 0; i < 30; i++) {
        var c = 2 + i * 38 / 29 + (rng() - 0.5) * 1.0;
        var raw = makeRaman({ conc: c, fluo: 0.16, cr: 0, noise: 0.006, baseline: 0.02, seed: 1000 + i, fwhm: 8, intensity: 1.0 });
        master.push({ x: prep(raw), y: c });
      }
      for (i = 0; i < 18; i++) {
        var cp = 2 + i * 38 / 17;
        pairedM.push(prep(makeRaman({ conc: cp, fluo: 0.16, cr: 0, noise: 0.006, baseline: 0.02, seed: 2000 + i, fwhm: 8, intensity: 1.0 })));
        pairedS.push(prep(makeRaman({ conc: cp, fluo: 0.05, cr: 0, noise: 0.009, baseline: 0.05, seed: 2500 + i, fwhm: 16, intensity: 0.7, shiftCm: 10 })));
      }
      for (i = 0; i < 12; i++) {
        var ct = 3 + i * 34 / 11;
        testS.push(prep(makeRaman({ conc: ct, fluo: 0.05, cr: 0, noise: 0.009, baseline: 0.05, seed: 3000 + i, fwhm: 16, intensity: 0.7, shiftCm: 10 })));
        testY.push(ct);
      }
      return { master: master, pairedM: pairedM, pairedS: pairedS, testS: testS, testY: testY };
    }

    function sbFit(Xm, Xs) {
      var p = Xm[0].length, a = [], b = [];
      for (var j = 0; j < p; j++) {
        var mx = 0, my = 0, n = Xm.length, i;
        for (i = 0; i < n; i++) { mx += Xs[i][j] / n; my += Xm[i][j] / n; }
        var cov = 0, varx = 0;
        for (i = 0; i < n; i++) {
          cov += (Xs[i][j] - mx) * (Xm[i][j] - my);
          varx += (Xs[i][j] - mx) * (Xs[i][j] - mx);
        }
        var bb = varx > 1e-12 ? cov / varx : 1;
        b.push(bb); a.push(my - bb * mx);
      }
      return { a: a, b: b };
    }

    function applySB(X, fit) {
      return X.map(function (row) { return row.map(function (v, j) { return fit.a[j] + fit.b[j] * v; }); });
    }

    function pdsFit(Xm, Xs, w, lambda) {
      var p = Xm[0].length, F = [], j;
      for (j = 0; j < p; j++) F.push(new Array(p).fill(0));
      for (j = 0; j < p; j++) {
        var lo = Math.max(0, j - w), hi = Math.min(p - 1, j + w);
        var A = Xs.map(function (row) { return row.slice(lo, hi + 1); });
        var b = Xm.map(function (row) { return row[j]; });
        var f = ridgeSolve(A, b, lambda);
        for (var k = 0; k < f.length; k++) F[lo + k][j] = f[k];
      }
      return F;
    }

    function applyF(X, F) {
      return X.map(function (row) {
        var out = new Array(row.length).fill(0);
        for (var k = 0; k < row.length; k++) {
          var v = row[k];
          if (!v) continue;
          var col = F[k];
          for (var j = 0; j < row.length; j++) out[j] += v * col[j];
        }
        return out;
      });
    }

    function compute() {
      if (cache) return cache;
      var d = buildData();
      var k = 6;
      var model = pcrFit(d.master.map(function (s) { return s.x; }), d.master.map(function (s) { return s.y; }), k);
      function predict(X) { return X.map(function (x) { return pcrPredict(model, x, k); }); }
      var rawPred = predict(d.testS);
      var sb = sbFit(d.pairedM, d.pairedS);
      var sbPred = predict(applySB(d.testS, sb));
      var F = pdsFit(d.pairedM, d.pairedS, 9, 0.01);
      var pdsPred = predict(applyF(d.testS, F));
      var meanM = new Array(N).fill(0), meanS = new Array(N).fill(0), meanP = new Array(N).fill(0);
      var correctedS = applyF(d.testS, F);
      for (var i = 0; i < N; i++) {
        for (var a = 0; a < d.master.length; a++) meanM[i] += d.master[a].x[i] / d.master.length;
        for (a = 0; a < d.testS.length; a++) { meanS[i] += d.testS[a][i] / d.testS.length; meanP[i] += correctedS[a][i] / d.testS.length; }
      }
      cache = {
        rmseRaw: rmse(rawPred, d.testY),
        rmseSB: rmse(sbPred, d.testY),
        rmsePDS: rmse(pdsPred, d.testY),
        meanM: meanM, meanS: meanS, meanP: meanP,
        nTransfer: d.pairedS.length
      };
      return cache;
    }

    function draw() {
      var r = compute();
      var bars = [
        { label: '无校正', value: r.rmseRaw, color: '#b06a8a' },
        { label: 'S/B', value: r.rmseSB, color: '#b9770e' },
        { label: 'PDS', value: r.rmsePDS, color: '#147d54' }
      ];
      var plot = barPlot(bars, { aria: '三种迁移方法的独立测试 RMSEP' });
      var spectra = linePlot({
        x: [600, 1800], y: [Math.min.apply(null, r.meanS.concat(r.meanM, r.meanP)) - 0.2, Math.max.apply(null, r.meanS.concat(r.meanM, r.meanP)) * 1.1],
        series: [
          { points: AXIS.map(function (v, i) { return [v, r.meanM[i]]; }), color: '#0b6095', width: 2.4 },
          { points: AXIS.map(function (v, i) { return [v, r.meanS[i]]; }), color: '#b06a8a', width: 1.6, dash: '4 4' },
          { points: AXIS.map(function (v, i) { return [v, r.meanP[i]]; }), color: '#147d54', width: 1.6, dash: '6 4' }
        ],
        xLabel: '拉曼位移 / cm⁻¹', yLabel: 'SNV 强度', aria: '主仪器、从仪器与 PDS 校正后的平均谱'
      });
      var chosen = state.method === 'none' ? r.rmseRaw : state.method === 'sb' ? r.rmseSB : r.rmsePDS;
      var best = Math.min(r.rmseRaw, r.rmseSB, r.rmsePDS);
      var close = Math.abs(r.rmseSB - r.rmsePDS) / Math.max(r.rmseSB, r.rmsePDS) < 0.08;
      var msg = state.method === 'pds'
        ? 'PDS 用局部窗口同时吸收波数偏移与线形差异，独立测试 RMSEP 从 ' + fmt(r.rmseRaw, 2) + '% 降到 ' + fmt(r.rmsePDS, 2) + '%。窗口 9 点（±36 cm⁻¹）覆盖了 10 cm⁻¹ 的偏移，但仍需检查边缘波段是否过校正。'
          + (close ? ' 注意：S/B 的结果与 PDS 接近（' + fmt(r.rmseSB, 2) + '%），方法更复杂不等于一定更好。' : '')
        : state.method === 'sb'
          ? 'S/B 逐波长做线性映射，能校正强度与基线，却无法真正移动峰位；当前残余误差 ' + fmt(r.rmseSB, 2) + '%，与 PDS 的 ' + fmt(r.rmsePDS, 2) + '% '
            + (close ? '接近。这说明在本例的偏移/线形差异下，简单方法已足够。' : '仍有差距。')
          : '无校正时，从仪器的波数偏移、较宽线形和不同荧光全部进入模型，RMSEP 为 ' + fmt(r.rmseRaw, 2) + '%。';
      root.innerHTML = '<section class="lab-shell"><header class="lab-header"><div>'
        + '<p class="lab-eyebrow">互动 9.8 · 迁移工作台</p><h3>同一批样品，换一台仪器还准吗？</h3>'
        + '<p>主仪器（785 nm，FWHM 8 cm⁻¹）建立 PCR 模型；从仪器（1064 nm，FWHM 16 cm⁻¹，偏移 10 cm⁻¹）只测 12 个独立样品。比较三种迁移策略。</p></div></header>'
        + '<div class="ch09-method-row">'
        + ['none', 'sb', 'pds'].map(function (m, i) {
          var label = ['无校正', '斜率/偏差 S/B', 'PDS'][i];
          return '<button type="button" class="lab-tab' + (state.method === m ? ' is-selected' : '') + '" data-action="method" data-m="' + m + '">' + label + '</button>';
        }).join('') + '</div>'
        + '<div class="lab-plot-wrap">' + plot
        + '<div class="ch09-side">' + metric('当前方法 RMSEP', fmt(chosen, 2) + '%', '12 个独立从仪器样品')
          + metric('无校正', fmt(r.rmseRaw, 2) + '%', '基线')
          + metric('S/B', fmt(r.rmseSB, 2) + '%', '逐波长线性')
          + metric('PDS 改善', fmt((1 - r.rmsePDS / r.rmseRaw) * 100, 1) + '%', '相对无校正')
          + metric('转移样品数', String(r.nTransfer), '配对测量')
          + '</div></div>'
        + '<div class="ch09-subplot">' + spectra + '</div>'
        + feedback(state.method === 'pds' ? 'success' : 'warning', '当前策略：' + (state.method === 'pds' ? 'PDS' : state.method === 'sb' ? 'S/B' : '无校正'), msg)
        + '<aside class="lab-note"><strong>边界：</strong>PDS 需要配对转移样品，且假设从仪器窗口内的局部线性关系可迁移。转移样品不覆盖的浓度/基质区间仍属外推，必须用独立样品验证。</aside>'
        + '</section>';
    }

    root.onclick = function (e) {
      var btn = e.target.closest('[data-action="method"]');
      if (!btn || !root.contains(btn)) return;
      state.method = btn.getAttribute('data-m');
      saveState(key, state);
      draw();
    };
    draw();
  }

  /* ------------------------------------------------------------------ *
   * 互动 9：报告审稿人（9.9）
   * ------------------------------------------------------------------ */

  function mountReport(root) {
    var key = 'ch09-report-audit';
    root.setAttribute('data-state-key', key);
    var items = [
      { id: 'unit', text: '预测值 38.2。', answer: 'fix', why: '缺少单位与量纲；浓度必须写清 %(v/v) 或 g/L，并说明是否按体积/质量计。' },
      { id: 'model', text: '使用 PLS 模型，RMSEP 0.8%。', answer: 'fix', why: '缺少潜变量数、预处理步骤、训练集范围与验证方式。没有这些，RMSEP 无法复核。' },
      { id: 'ad', text: '样品在适用域内。', answer: 'fix', why: '没有给出 T²/Q 数值、阈值和判定方法；“在域内”是一个结论，不是证据。' },
      { id: 'unc', text: '结果 38.2% ± 1.1%（k=2，bootstrap，按批次分组验证）。', answer: 'ok', why: '给出了区间、覆盖因子、构造方法和验证单位，符合最小报告要求。' },
      { id: 'infer', text: '拉曼相似度 0.98，因此含量合格。', answer: 'fix', why: '识别相似度不能推出含量合格；这是把两条证据链混为一条。' },
      { id: 'inst', text: '仪器：便携拉曼。', answer: 'fix', why: '缺少激光波长、功率、分辨率、积分时间与探头/容器信息；这些直接决定谱图可比性。' },
      { id: 'retest', text: '建议复测。', answer: 'fix', why: '没有写触发条件、复测方法与判定规则；无法执行，也无法审计。' },
      { id: 'cal', text: '校准：2026-09-01 用聚苯乙烯 1001.4/1602.3 cm⁻¹ 核查，偏差 < 0.5 cm⁻¹。', answer: 'ok', why: '给出了日期、标准物质、参考峰位与可接受偏差，可追溯。' }
    ];
    var initial = { marks: {}, checked: false };
    var state = loadState(key, initial);

    function draw() {
      var answered = Object.keys(state.marks).length;
      var rows = items.map(function (it) {
        var m = state.marks[it.id];
        var mark = state.checked && m ? (m === it.answer ? ' is-correct' : ' is-incorrect') : '';
        return '<div class="ch09-audit-row' + mark + '"><p>' + esc(it.text) + '</p>'
          + '<div class="ch09-audit-btns">'
          + '<button type="button" class="lab-tab' + (m === 'ok' ? ' is-selected' : '') + '" data-action="mark" data-id="' + it.id + '" data-v="ok">可接受</button>'
          + '<button type="button" class="lab-tab' + (m === 'fix' ? ' is-selected' : '') + '" data-action="mark" data-id="' + it.id + '" data-v="fix">需补充</button>'
          + '</div></div>' + (state.checked && m ? '<p class="ch09-audit-why">' + esc(it.why) + '</p>' : '');
      }).join('');
      var score = items.filter(function (it) { return state.marks[it.id] === it.answer; }).length;
      root.innerHTML = '<section class="lab-shell"><header class="lab-header"><div>'
        + '<p class="lab-eyebrow">互动 9.9 · 报告审稿人</p><h3>这份报告“看起来完整”，但能否被复核？</h3>'
        + '<p>逐条判断：哪些可以直接接受，哪些必须补充。依据是 9.9 节的报告最小字段与 guard band 规则。</p></div>'
        + '<div class="lab-progress">' + progressDots(answered, items.length) + '<span>' + answered + ' / ' + items.length + '</span></div></header>'
        + '<div class="ch09-audit-list">' + rows + '</div>'
        + '<div class="lab-actions"><button type="button" class="lab-primary" data-action="check">提交审稿</button>'
        + '<button type="button" class="lab-secondary" data-action="reset">重置</button>'
        + '<span class="ch09-score">判定正确 ' + (state.checked ? score + ' / ' + items.length : '—') + '</span></div>'
        + (state.checked ? feedback(score === items.length ? 'success' : 'warning', '审稿结果：' + score + ' / ' + items.length,
          '一个可复核的报告至少要有：单位、模型与预处理版本、验证方式、不确定度、适用域数值、仪器条件、复测触发条件；识别相似度不能替代定量结论。') : '')
        + '<aside class="lab-note"><strong>原则：</strong>报告不是“把数字写全”，而是让另一位分析者能在不看原始记录的情况下判断：这个数字在什么条件下成立、什么时候不成立。</aside>'
        + '</section>';
    }

    root.onclick = function (e) {
      var btn = e.target.closest('[data-action]');
      if (!btn || !root.contains(btn)) return;
      var action = btn.getAttribute('data-action');
      if (action === 'mark') {
        state.marks[btn.getAttribute('data-id')] = btn.getAttribute('data-v');
        state.checked = false;
      } else if (action === 'check') {
        state.checked = true;
      } else if (action === 'reset') {
        clearState(key); state = JSON.parse(JSON.stringify(initial));
      }
      saveState(key, state);
      draw();
    };
    draw();
  }

  /* ------------------------------------------------------------------ *
   * 注册
   * ------------------------------------------------------------------ */

  var LABS = {
    'ch09-sample-triage': mountTriage,
    'ch09-photon-ledger': mountPhoton,
    'ch09-resolution-bench': mountResolution,
    'ch09-beer-law': mountBeer,
    'ch09-ir-assignment': mountIrAssignment,
    'ch09-fluorescence-rescue': mountFluorescence,
    'ch09-preprocess-bench': mountPreprocess,
    'ch09-latent-components': mountLatent,
    'ch09-transfer-bench': mountTransfer,
    'ch09-report-audit': mountReport
  };

  function ensureReset(root) {
    var shell = root.querySelector('.lab-shell');
    if (!shell) return;
    if (shell.querySelector('[data-action="reset"],[data-action="reset-lab"]')) return;
    var bar = document.createElement('div');
    bar.className = 'lab-actions';
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'lab-secondary';
    btn.textContent = '重置本模块';
    btn.setAttribute('data-action', 'reset-lab');
    bar.appendChild(btn);
    shell.appendChild(bar);
    btn.addEventListener('click', function () {
      var k = root.getAttribute('data-state-key');
      if (k) clearState(k);
      root.innerHTML = '';
      root.removeAttribute('data-mounted');
      mountLabs();
    });
  }

  function mountLabs() {
    var nodes = document.querySelectorAll('.interactive-lab[data-lab]');
    Array.prototype.forEach.call(nodes, function (root) {
      if (root.getAttribute('data-mounted') === 'true') return;
      var id = root.getAttribute('data-lab');
      if (!LABS[id]) return;
      root.setAttribute('data-mounted', 'true');
      try {
        LABS[id](root);
        ensureReset(root);
        if (window.MutationObserver) {
          new MutationObserver(function () { ensureReset(root); }).observe(root, { childList: true, subtree: false });
        }
      } catch (err) {
        root.innerHTML = '<div class="lab-feedback lab-feedback--warning" role="status">'
          + '<strong>本模块加载失败</strong><p>' + esc(err && err.message ? err.message : '未知错误') + '</p></div>';
      }
    });
  }

  window.$docsify = window.$docsify || {};
  window.$docsify.plugins = (window.$docsify.plugins || []).concat(function (hook) {
    hook.doneEach(function () { window.requestAnimationFrame(mountLabs); });
    hook.mounted(function () { window.requestAnimationFrame(mountLabs); });
  });
  document.addEventListener('DOMContentLoaded', mountLabs);
  window.addEventListener('hashchange', function () { window.requestAnimationFrame(mountLabs); });
  if (document.readyState === 'interactive' || document.readyState === 'complete') {
    window.requestAnimationFrame(mountLabs);
  }
  window.setTimeout(mountLabs, 400);
  window.setTimeout(mountLabs, 1200);
  var appRoot = document.getElementById('app') || document.body;
  if (appRoot && window.MutationObserver) {
    new MutationObserver(function () { mountLabs(); }).observe(appRoot, { childList: true, subtree: true });
  }
  var mountTries = 0;
  var mountTimer = window.setInterval(function () {
    mountLabs();
    mountTries += 1;
    var all = document.querySelectorAll('.interactive-lab[data-lab]').length;
    var done = document.querySelectorAll('.interactive-lab[data-mounted="true"]').length;
    if (mountTries > 20 || (all > 0 && done >= all)) window.clearInterval(mountTimer);
  }, 400);
}());
