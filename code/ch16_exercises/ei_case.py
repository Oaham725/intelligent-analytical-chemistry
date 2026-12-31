"""MassBank EI library exclusion exercise. Run with Python 3.10+."""
import math
from pathlib import Path
import csv, sys

def record(path):
    text = path.read_text(encoding='utf-8')
    def field(tag):
        return text.split(tag + ': ',1)[1].splitlines()[0]
    assert field('LICENSE') == 'CC BY-NC-SA'
    assert field('CH$FORMULA') == 'C6H4Cl2O'
    peaks = {}
    for line in text.split('PK$PEAK:')[1].splitlines()[1:]:
        if line.startswith('//'):
            break
        mz, intensity, relative = map(float, line.split())
        assert mz.is_integer() and mz not in peaks
        peaks[int(mz)] = relative
    assert len(peaks) == int(field('PK$NUM_PEAK'))
    return field('CH$NAME'), peaks

def cosine(a,b):
    return sum(a[k]*b.get(k,0) for k in a)/(math.hypot(*a.values())*math.hypot(*b.values()))

def results():
    lib = dict(record(p) for p in sorted(Path(__file__).with_name('massbank').glob('JP*.txt')))
    assert len(lib)==6
    yield ['query','self_control','excluded_top1','score1','runner_up','score2','gap','decision']
    for name, q in lib.items():
        ranked=sorted(((cosine(q,v),k) for k,v in lib.items()), reverse=True)
        assert ranked[0][1]==name and math.isclose(ranked[0][0],1)
        (a,u),(b,v)=ranked[1:3]
        yield [name,'1.000000',u,f'{a:.6f}',v,f'{b:.6f}',f'{a-b:.6f}','hold']

if __name__=='__main__':
    csv.writer(sys.stdout,lineterminator='\n').writerows(results())
