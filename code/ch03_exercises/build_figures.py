from pathlib import Path
from html import escape
from math import sqrt,isclose
from collections import defaultdict
import csv
D=Path(__file__).resolve().parents[2]
P=D/'assets'/'graphs'
navy='#17334b'; text='#27465d'; muted='#526a7e'; blue='#175d9b'; gold='#9d4c22'; teal='#147477'; mist='#edf5fb'; edge='#c4d7e5'; sand='#faf2e8'
class Figure:
 def __init__(self,f,w,h,title,desc):
  self.f=f; self.a=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="title desc" xml:lang="zh-CN"><title id="title">{escape(title)}</title><desc id="desc">{escape(desc)}</desc><defs><marker id="arrow" markerWidth="9" markerHeight="9" refX="8" refY="4" orient="auto" markerUnits="userSpaceOnUse"><path d="M0 0 L8 4 L0 8 Z" fill="{muted}"/></marker></defs><g font-family="Noto Sans CJK SC, Microsoft YaHei, PingFang SC, sans-serif" fill="{navy}">']
  self.r(0,0,w,h,'#fff',rx=0)
 def r(self,x,y,w,h,c,stroke='none',rx=12): self.a.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{c}" stroke="{stroke}"/>')
 def t(self,x,y,s,n=21,c=navy,b=400,a='start'): self.a.append(f'<text x="{x}" y="{y}" font-size="{n}" font-weight="{b}" fill="{c}" text-anchor="{a}">{escape(s)}</text>')
 def l(self,x,y,xx,yy,c=muted,n=2,d='',arr=False):
  self.a.append(f'<path d="M{x} {y}L{xx} {yy}" fill="none" stroke="{c}" stroke-width="{n}"'+(f' stroke-dasharray="{d}"' if d else '')+(' marker-end="url(#arrow)"' if arr else '')+'/>')
 def path(self,d,c=muted,n=2,arr=False): self.a.append(f'<path d="{d}" fill="none" stroke="{c}" stroke-width="{n}"'+(' marker-end="url(#arrow)"' if arr else '')+'/>')
 def dot(self,x,y,c,sq=False):
  if sq: self.r(x-5,y-5,10,10,c,rx=0)
  else: self.a.append(f'<circle cx="{x}" cy="{y}" r="5.8" fill="{c}"/>')
 def save(self): (P/self.f).write_text('\n'.join(self.a+['</g></svg>'])+'\n', encoding='utf-8', newline='\n')
def head(f,k,t,s):
 f.t(34,33,k,17,teal,700); f.t(34,78,t,34,navy,700); f.t(35,111,s,19,muted)
f=Figure('ch03.svg',1040,738,'第 3 章知识图谱：从测量读数到可验证的化学判断','入口是采样、参照测量和数据预处理；PCA 解释 X 的变化；PCR 和 PLS 用于定量，距离、聚类和分类用于模式识别。留批次外验证并检查适用域；失效时回到采样或测量。')
head(f,'第 3 章 · 知识图谱','从测量读数到可验证的化学判断','先问数据哪里来，再问模型保留了什么，最后问未知样品能不能用。')
f.r(34,143,972,109,mist,edge); f.t(55,179,'01  采样与测量',23,navy,700);f.t(55,212,'§3.1–3.3｜X：样品 × 通道；y：独立参考值。训练集内拟合预处理。',21,text)
f.t(55,237,'独立响应决定可辨识性；相关变量、噪声和背景都可能改变观测秩。',17,muted)
for xx in (272,768): f.l(xx,252,xx,282,arr=True)
f.r(34,289,470,180,mist,edge);f.r(536,289,470,180,sand,'#e8d4c1')
f.t(55,323,'02A  解释 X 的变化',23,blue,700); f.t(55,357,'§3.4｜中心化后做 SVD / PCA',21,text);f.t(55,390,'得分：样品位置；载荷：通道方向。',20,text);f.t(55,425,'最大方差 ≠ 最大定量价值。',22,blue,700);f.t(55,452,'主成分数也不等于物种数。',17,muted)
f.t(557,323,'02B  把数据用于分析任务',23,gold,700); f.t(557,357,'§3.5｜定量：MLR 直接回归；PCR 用得分；',20,text); f.t(557,385,'PLS 提取与 y 协变的方向。',20,text); f.t(557,417,'§3.6｜识别：按任务选择距离、聚类、分类。',19,text);f.t(557,448,'分群不等于辨明了化学机制。',17,muted)
f.l(504,373,530,373,arr=True); f.l(272,469,272,496,arr=True);f.l(768,469,768,496,arr=True)
f.r(34,502,972,103,'#edf7f6','#bad8d4');f.t(55,538,'03  验证、适用域与复核',23,teal,700)
f.t(55,571,'§3.7–3.8｜留出未来批次 → 检查 RMSEP、Bias、T² / Q → 超域或漂移时复测。',20,text)
f.path('M984 606V626H18V196H33',teal,2,True); f.t(520,657,'诊断失效 → 回查采样、参考值和仪器 → 修正后重新验证',20,teal,700,'middle')
f.l(34,680,1006,680,edge); f.t(35,712,'读图提示：箭头表示数据流或复核；左向右的短箭头只指 PCA 得分用于 PCR。',17,muted); f.save()

f=Figure('ch03-pca-wheat.svg',1040,584,'保留 99.01% 方差，为什么仍丢了蛋白信号？','合成教学数据。S1 的两通道为 0.18、0.22，S2 为 0.22、0.18，仅保留 PC1 都得到 0.20、0.20，补回 PC2 后读数恢复。四个校准样品的 PC1 解释方差为 99.01%。')
head(f,'§3.4.2 · 基础图解','保留 99.01% 方差，仍可能丢掉蛋白信号','四份样品用于求 PCA；图中仅展示共同背景相同的 S1 和 S2。')
f.dot(44,149,blue); f.t(60,156,'S1｜蛋白 11%',20,blue,700);f.dot(245,149,gold,True);f.t(261,156,'S2｜蛋白 13%',20,gold,700);f.t(1006,156,'合成教学数据 · x₁、x₂ 为无量纲读数',17,muted,400,'end')
def panel(x,title,lab,yp,detail,shade):
 f.r(x,182,304,267,shade,edge)
 f.t(x+20,215,title,22,navy,700);f.t(x+20,242,lab,17,muted)
 left=x+103; right=x+251
 def Y(v): return 350-(v-.18)*1900
 for v in (.18,.20,.22):
  y=Y(v);f.l(left-11,y,right+12,y,edge,1,'4 4')
  f.t(left-22,y+5,f'{v:.2f}',15,muted,400,'end')
 for name,q in [('x₁',left),('x₂',right)]: f.t(q,387,name,19,text,700,'middle')
 for i,(c,a,b) in enumerate(yp):
  f.l(left,Y(a),right,Y(b),c,3,'8 5' if i else '')
  for px,v in [(left,a),(right,b)]:f.dot(px,Y(v),c,i==1)
 if yp[0][1:]==yp[1][1:]:
  for px in (left,right):
   f.r(px-8,Y(.20)-8,16,16,'none',gold,0);f.dot(px,Y(.20),blue)
 f.t(x+20,425,detail,18,navy,700)
panel(34,'01  原始读数','同一平均值，通道方向相反',[(blue,.18,.22),(gold,.22,.18)],'通道差：−0.04 / +0.04', '#f8fbfd')
panel(368,'02  只留 PC1','秩一重构并加回训练均值',[(blue,.20,.20),(gold,.20,.20)],'两条线重合；通道差均为 0',mist)
panel(702,'03  补回 PC2','双通道信息在此例恢复',[(blue,.18,.22),(gold,.22,.18)],'通道差：−0.04 / +0.04', '#f8fbfd')
for x in (342,676):f.l(x,310,x+22,310,arr=True)
f.t(35,492,'PC1 同向变化：99.01% 方差（共同背景）；PC2 反向变化：0.99%（本例的蛋白信息）。',20,navy,700)
f.t(35,529,'条件：只按列中心化、不缩放；在这套合成校准数据中，背景与蛋白变化正交。',18,muted)
f.t(35,558,'箭头是重构顺序，不代表时间。真实光谱中，目标信号可分布在多个方向。',18,muted);f.save()

with (Path(__file__).parent/'data'/'predictions.csv').open(encoding='utf-8-sig') as h: rows=[v for v in csv.DictReader(h) if v['scenario']=='opposite']
assert [r['id'] for r in rows]==['T1','T2','T3','T4']
errors={lab:[float(r[key])-float(r['ref_pct']) for r in rows] for lab,key in [('PCR(1)','PCR1_pct'),('PLS(1)','PLS1_pct')]}
assert errors=={'PCR(1)':[.5,-.5,.5,-.5],'PLS(1)':[.5,.5,.5,.5]}
f=Figure('ch03-wheat-signed-error.svg',1040,525,'RMSEP 相同，模型却以不同方式出错','在反向偏移的四份合成测试样品中，PCR(1) 误差为 +0.50、−0.50、+0.50、−0.50 个百分点，PLS(1) 四个均为 +0.50。二者 RMSEP 均为 0.50，但偏差分别为 0.00 和 +0.50 个百分点。')
head(f,'§3.8 · 诊断图','RMSEP 相同，模型却以不同方式出错','固定建模结果；测试读数 x₁ 加 0.01、x₂ 减 0.01。')
for j,(label,vals) in enumerate(errors.items()):
 x=34+j*497; c=(blue,gold)[j]; f.r(x,139,475,287,(mist,sand)[j],edge)
 bias=sum(vals)/4; rmse=sqrt(sum(v*v for v in vals)/4)
 f.t(x+20,173,label,23,c,700)
 f.t(x+20,201,f'RMSEP {rmse:.2f}    Bias '+('0.00' if bias==0 else f'{bias:+.2f}'),20,text,700)
 for v,y,lab in [(.5,238,'+0.50'),(0,289,'0'),(-.5,340,'−0.50')]:
  f.t(x+79,y+5,lab,16,muted,400,'end');f.l(x+89,y,x+444,y,muted if v==0 else edge,2 if v==0 else 1,'4 3' if v else '')
 for i,(r,v) in enumerate(zip(rows,vals)):
  px=x+130+89*i; y=289-v*102
  f.l(px,289,px,y,c,2);f.dot(px,y,c,j==1);f.t(px,371,r['id'],17,text,700,'middle')
 f.t(x+20,405,('高估和低估相抵，不代表准。','四份样品都被报高。')[j],18,c,700)
f.t(35,465,'纵轴：预测值 − 参考值（蛋白质量分数的百分点）。零线上方为高估，下方为低估。',18,text)
f.t(35,496,'仅为合成测试情形；PCR(2) 在此例与 PLS(1) 结果相同。无实测样本或重复误差棒。',17,muted);f.save()
