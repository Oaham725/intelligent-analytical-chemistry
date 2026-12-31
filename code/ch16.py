"""第16章  分析化学智能体的受限工具调用（教学模拟）
运行 python code/ch16.py code/ch16_exercises/pass.csv
输入 UTF-8 CSV，表头为 id,role,c,A,D,unit,method。
只计算一个样品和一个独立质控，不连接真实仪器。
"""
import csv, json, sys, statistics
from datetime import datetime, timezone
from pathlib import Path
from tempfile import mkdtemp
import matplotlib
import numpy as np
import matplotlib.pyplot as plt

audit_log = []
LIMIT = 5.0
MAX_C = 10.0
FIELDS = 'id,role,c,A,D,unit,method'.split(',')


VOLUMES = ['aliquot_mL', 'final_mL']


def check_units(rows):
    if not rows:
        raise ValueError('没有数据')
    ids = set()
    groups = {'std': [], 'sample': [], 'qc': []}
    for raw in rows:
        if list(raw) not in (FIELDS, FIELDS + VOLUMES) or None in raw.values():
            raise ValueError('请核对字段与行宽')
        r = {k: v.strip() for k, v in raw.items()}
        if not r['id'] or r['id'] in ids:
            raise ValueError('空编号或编号重复')
        ids.add(r['id'])
        if r['unit'] != 'mg/L':
            raise ValueError('浓度单位应为 mg/L')
        if not r['method'] or r['method'] != rows[0]['method'].strip():
            raise ValueError('方法缺失或不一致')
        role = r['role']
        if role not in groups:
            raise ValueError('未知记录类型')
        for key in ('A', 'D' if role == 'sample' else 'c'):
            if not r[key] or not np.isfinite(float(r[key])):
                raise ValueError(f"{r['id']} 缺失或无效的 {key}")
        groups[role].append(r)
    if len(groups['sample']) != 1 or len(groups['qc']) != 1:
        raise ValueError('需要一个样品和一个独立质控')
    sample, qc = groups['sample'][0], groups['qc'][0]
    if float(sample['D']) < 1 or float(qc['c']) <= 0:
        raise ValueError('稀释倍数或质控浓度错误')
    std = sorted(groups['std'], key=lambda r: float(r['c']))
    x = [float(r['c']) for r in std]
    y = [float(r['A']) for r in std]
    return dict(x=x, y=y, sample=sample, qc=qc)


def fit_model(x, y):
    if len(set(x)) < 3 or min(x) < 0 or max(x) > MAX_C:
        raise ValueError('至少三个不同的标准浓度，范围 0 至 10 mg/L')
    k, b = map(float, np.polyfit(x, y, 1))
    if k <= 1e-8 or not np.isfinite([k, b]).all():
        raise ValueError('校准系数异常')
    e = np.asarray(y) - np.polyval([k, b], x)
    return dict(k=k, b=b, residuals=e.tolist())


def plot_residuals(x, y, k, b, residuals, folder):
    fig, (a, r) = plt.subplots(2, 1, sharex=True, layout='constrained')
    a.scatter(x, y)
    a.plot(x, np.polyval([k, b], x))
    a.set_ylabel('Absorbance')
    r.scatter(x, residuals)
    r.axhline(0, color='gray')
    r.set(xlabel='Concentration (mg/L)', ylabel='Residual')
    fig.savefig(folder / 'calibration.png')
    plt.close(fig)
    return 'calibration.png'


def verify(x, y, sample, qc, k, b, diagnostic):
    A, D = float(sample['A']), float(sample['D'])
    ref, Aq = float(qc['c']), float(qc['A'])
    c, q = (A - b) / k, (Aq - b) / k
    bias = 100 * (q - ref) / ref
    if not np.isfinite([c, q, bias, c * D]).all():
        raise ValueError('反算结果超出数值范围')
    diagnostic.update(diluted=c, qc=q, bias_pct=bias,
                      unchecked_mg_L=c * D)
    m, h = statistics.linear_regression(x, y)
    if m <= 0:
        raise ValueError('复算斜率无效')
    other = [m, h, (A - h) * D / m, (Aq - h) / m]
    diagnostic['cross_check'] = other
    if not np.allclose([k, b, c * D, q], other,
                       rtol=1e-9, atol=1e-10):
        raise ValueError('复算不一致')
    if 'aliquot_mL' in sample:
        v, end = (float(sample[key]) for key in VOLUMES)
        if not np.isfinite([v, end]).all() or not 0 < v <= end:
            raise ValueError('请核对移取与定容体积')
        rebuilt = end / v
        if not np.isfinite(rebuilt):
            raise ValueError('体积比无效')
        diagnostic.update(D_recorded=D, D_from_volumes=rebuilt)
        if not np.isclose(D, rebuilt, rtol=1e-9, atol=0):
            raise ValueError('稀释倍数与原始体积不符')
    else:
        diagnostic['D_check'] = '未提供体积，须人工查原始记录'
    lo, hi = min(x) - 1e-10, max(x) + 1e-10
    if not all(lo <= v <= hi for v in (c, q, ref)):
        raise ValueError('超出教学校准范围')
    if abs(bias) > LIMIT + 1e-10:
        raise ValueError('质控偏差超过 ±5%')
    return round(c * D, 10)


TOOLS = {'check_units': check_units, 'fit': fit_model,
         'plot_residuals': plot_residuals, 'verify': verify}
PLAN = tuple(TOOLS)


def call_tool(name, kwargs):
    step = len(audit_log)
    event = dict(utc=datetime.now(timezone.utc).isoformat(),
                 tool=name, params=list(kwargs))
    audit_log.append(event)
    try:
        if name not in TOOLS or PLAN[step:step+1] != (name,):
            raise PermissionError('工具未授权或调用越序')
        if any('error' in e for e in audit_log):
            raise PermissionError('先前步骤已失败')
        event['output'] = TOOLS[name](**kwargs)
        return event['output']
    except Exception as exc:
        event['error'] = str(exc)
        raise


def main(src):
    audit_log.clear()
    folder = Path(mkdtemp(prefix='ch16_', dir=src.parent))
    versions = dict(python=sys.version.split()[0], numpy=np.__version__,
                    matplotlib=matplotlib.__version__, rules='16.2')
    report = dict(source=src.name, versions=versions, status='暂停',
                  result=None, diagnostic={}, log=audit_log,
                  qc_limit_pct=LIMIT, max_mg_L=MAX_C, unit='mg/L',
                  model_inference=None, hypothesis=None, tool_error=None)
    try:
        with src.open(encoding='utf-8-sig', newline='') as f:
            reader = csv.DictReader(f)
            if reader.fieldnames not in (FIELDS, FIELDS + VOLUMES):
                raise ValueError('CSV 表头或顺序错误')
            report['facts'] = list(reader)
        data = call_tool('check_units', {'rows': report['facts']})
        xy = dict(x=data['x'], y=data['y'])
        fit = call_tool('fit', xy)
        plot = dict(**xy, **fit, folder=folder)
        call_tool('plot_residuals', plot)
        args = dict(**data, k=fit['k'], b=fit['b'],
                    diagnostic=report['diagnostic'])
        value = call_tool('verify', args)
        print('复核试算（未签发）', report['diagnostic'])
        print('请查看', folder / 'calibration.png')
        reply = input('样品、单位、倍数、测量条件、残差和质控均通过？[y/N] ')
        if reply.strip().lower() == 'y':
            report.update(review='人工已确认', status='通过',
                          result={'original_mg_L': value})
        else:
            report['reason'] = '待人工核验'
    except Exception as exc:
        report['reason'] = str(exc)
        if audit_log and 'error' in audit_log[-1]:
            report['tool_error'] = audit_log[-1]['error']
        if '质控偏差' in str(exc):
            report['hypothesis'] = '质控配制可能有误，另配独立质控复测。'
    path = folder / 'audit.json'
    log = json.dumps(report, ensure_ascii=False, indent=2)
    path.write_text(log, encoding='utf8')
    print(report['status'], report.get('reason', report['result']), path)
    return int(report['status'] != '通过')


if __name__ == '__main__':
    name = sys.argv[1] if len(sys.argv) > 1 else input('CSV 文件：')
    sys.exit(main(Path(name.strip('"'))))
