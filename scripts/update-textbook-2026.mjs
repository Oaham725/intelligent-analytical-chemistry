import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { execFileSync } from 'node:child_process';
const ROOT=path.resolve(import.meta.dirname,'..');
const BASE='f9991ed931e80a219b835321929a84a748dd816e';
const researchDir=process.argv[2];
if(!researchDir)throw new Error('Pass an absolute research directory.');
const files=['research_ch01_06.json','research_ch07_12.json','research_ch13_18.json'];
const chapters=new Map();
for(const f of files){const j=JSON.parse(fs.readFileSync(path.join(researchDir,f),'utf8'));for(const [key,c] of (Array.isArray(j.chapters)?j.chapters.map(c=>[c.chapter,c]):Object.entries(j.chapters))){c.chapter=Number(c.chapter||String(key).replace('ch',''));chapters.set(c.chapter,c);}}
if(chapters.size!==18)throw new Error('Expected all 18 researched chapters.');
const prose={};
for(const f of ['prose_ch01_06.json','prose_ch07_12.json','prose_ch13_18.json']){
 const replacements=JSON.parse(fs.readFileSync(path.join(researchDir,f),'utf8'));
 for(const [id,body]of Object.entries(replacements)){
  if(prose[id])throw new Error('Duplicate prose replacement '+id);
  if(typeof body!=='string'||body.split(/\n\s*\n/).length!==2||body.length<120)throw new Error('Invalid prose replacement '+id);
  prose[id]=body;
 }
}
if(Object.keys(prose).length!==499)throw new Error('Expected 499 completed prose replacements; got '+Object.keys(prose).length);
const usedProse=new Set();
const questions=JSON.parse(fs.readFileSync(path.join(ROOT,'resources/editorial/questions-core-20261206.json'),'utf8'));
for(const f of ['questions_ch01_06.json','questions_ch07_12.json','questions_ch13_18.json']){
 for(const [id,q]of Object.entries(JSON.parse(fs.readFileSync(path.join(researchDir,f),'utf8')))){
  if(questions[id])throw new Error('Duplicate question '+id);
  if(typeof q!=='string'||q.length<12)throw new Error('Invalid question '+id);
  questions[id]=q;
 }
}
if(Object.keys(questions).length!==577)throw new Error('Expected 577 specific recall questions.');
const framing=JSON.parse(fs.readFileSync(path.join(researchDir,'chapter_framing.json'),'utf8'));
if(Object.keys(framing).length!==14)throw new Error('Expected 14 non-template chapter frames.');
chapters.get(2).sections['2.6']={core:'Python语法练习的目标是把测量对象变成清晰的数据操作。列表保存一系列元素，NumPy数组还规定形状与数据类型；把一个长度为12的向量重排为3行4列，不会增加信息，只会改变索引含义。逐行拼接谱图前，应确认每一行代表什么样品，每一列对应哪个坐标。代码填空通过后，还应实际运行并检查形状、单位和预期结果。',question:'同样12个数，reshape成3×4和4×3是否表示同一个测量问题？',answer:'数值集合相同，但样品与变量的索引含义改变。重排必须服从采集和储存顺序，不能只看总元素数一致。'};
const lab={};const audit=[];
const noise=[
'教学上应把该概念落实为可观察变量、可运行程序和可反驳检验三层。',
'在真实项目中，还应保存参数、软件版本和输入校验结果，以便定位变化来自样品还是计算。',
'最终报告需要给出适用范围和拒绝条件，使方法在证据不足时能够停止输出。',
'读图或读指标时应返回原始数据抽查，避免把表示空间中的几何关系直接当成化学机制。',
'若该步骤改变了样品单位、统计独立性或物理峰形，必须在独立数据上重新证明其有效性。',
'若结果只能在同批数据或单次划分中成立，应把它视为探索性现象而非稳定规律。',
'它必须被写成可检查的输入、变换和输出：输入保留样品与仪器条件，变换说明参数从何处估计，输出对应可观察量或候选判断；缺少任何一层，概念就无法进入实验和代码。'
];
const defaults={1:'calibration',2:'signal',3:'matrix',4:'regression',5:'design',6:'molecule',7:'neural',8:'generation',9:'spectra',10:'mass',11:'imaging',12:'sampling',13:'fusion',14:'transfer',15:'uncertainty',16:'retrieval',17:'agent',18:'world'};
const sectionModels={
 1:['calibration','sampling','world','agent','agent','calibration'],
 2:['array','sampling','signal','pca','array','array'],
 3:['matrix','sampling','array','pca','regression','distance','uncertainty','regression'],
 4:['neural','sampling','regression','bayesopt','tree','classification','causal','transfer'],
 5:['design','design','response','bayes','bayesopt','bayesopt','causal','ramansnr'],
 6:['molecule','hammett','molecule','molecule','graph','geometry','classification'],
 7:['neural','neural','signal','recurrent','graph','attention','regression','regression'],
 8:['generation','latent','generation','diffusion','generation','signal','generation','generation'],
 9:['spectra','spectra','spectra','spectra','ramansnr','signal','regression','transfer'],
 10:['chromatography','chromatography','mass','chromatography','classification','mass','generation','fusion'],
 11:['imaging','imaging','signal','array','imaging','sampling','imaging','imaging'],
 12:['calibration','calibration','signal','signal','generation','sampling','fusion','sampling'],
 13:['fusion','fusion','attention','generation','regression','causal','fusion'],
 14:['calibration','spectra','transfer','transfer','transfer','array','retrieval'],
 15:['uncertainty','uncertainty','classification','causal','causal','causal','world','calibration'],
 16:['retrieval','retrieval','agent','agent','retrieval','agent','agent'],
 17:['bayesopt','decision','decision','agent','agent','agent','world','agent'],
 18:['world','world','kalman','world','world','world','world','agent','world']
};
function mode(ch,t){
 const index=Number(t.match(/^\d+\.(\d+)/)?.[1])-1;
 if(sectionModels[ch]?.[index])return sectionModels[ch][index];
 const pairs=[[/注意力|Transformer/i,'attention'],[/矩阵|求逆|\bSVD\b|奇异值|秩/,'matrix'],[/主成分|\bPCA\b/,'pca'],[/贝叶斯推理|后验|先验概率/,'bayes'],[/析因|正交|交互|响应面|实验设计/,'design'],[/样本|采样|伪重复|个体|批次/,'sampling'],[/阈值|概率校准|分类评价|拒识|Top-k/,'classification'],[/回归|正则化|多元校正|核方法/,'regression'],[/平滑|预处理|导数|噪声/,'signal'],[/色谱分离|峰检测|保留|柱效/,'chromatography'],[/离子化|质量分析|碎片|同位素/,'mass'],[/点扩散|成像|图像|去卷积|超分辨/,'imaging'],[/指纹|SMILES|描述符|Hammett|分子图|构象/,'molecule'],[/融合|模态|对比学习/,'fusion'],[/转移|迁移|标准化|主仪器|硬件标准/,'transfer'],[/不确定|覆盖|区间|适用域|风险/,'uncertainty'],[/RAG|检索|语言模型|事实|结构化输出/,'retrieval'],[/工具调用|智能体|工作流|状态机|行为树|异常恢复/,'agent'],[/世界模型|状态空间|卡尔曼|粒子滤波|MPC|sim-to-real|滚动/,'world']];
 for(const [re,m]of pairs)if(re.test(t))return m;return defaults[ch];
}
function clean(text){
 return text.trim().split(/\n\s*\n/).map(p=>p.trim()).filter(p=>!/^本节围绕“/.test(p)&&!/^在“.+”中，技术路线遵循/.test(p)&&!/^本节把“/.test(p)).map(p=>{
  p=p.replace(/^就“[^”]+”而言，/,'').replace(/^把“[^”]+”用于“[^”]+”时，/,'').replace(/^在“[^”]+”的语境下，/,'').replace(/^围绕“[^”]+”，/,'');
  for(const n of noise)p=p.replaceAll(n,'');
  return p.trim();
 }).filter(Boolean).join('\n\n');
}
function proseGuide(body,fallback){
 const paras=body.split(/\n\s*\n/).map(p=>p.trim()).filter(p=>p&&!/^(<|!|\$|```|\||\[)/.test(p));
 let guide=paras.find(p=>p.length>60&&!/具体限定了|本书用|实现时遵循/.test(p));
 if(!guide)guide=fallback;
 return guide.replace(/\$+|\*\*|`/g,'').slice(0,800);
}
function refLine(r,i){const yr=/documentation|official/.test(r.type)&&!r.doi?'（在线资料，访问日期：2026-12-06）':r.year?'（'+r.year+'）':'（在线资料，访问日期：2026-12-06）';return (i+1)+'. '+r.authors+'．['+r.title+']('+r.url+')'+yr+'。'+(r.supports||r.support||'');}

for(let n=1;n<=18;n++){
 const filename='ch'+String(n).padStart(2,'0')+'.md',filepath=path.join(ROOT,'docs',filename),c=chapters.get(n);
 let source=fs.readFileSync(filepath,'utf8');
 if(source.includes('<!-- textbook-update-20261206 -->')){
  if(!process.argv.includes('--rebuild-from-base'))throw new Error(filename+' already updated; explicit --rebuild-from-base restores the reviewed source commit and overwrites later chapter edits.');
  source=execFileSync('git',['show',BASE+':docs/'+filename],{cwd:ROOT,encoding:'utf8'});
 }
 const oldChars=source.length;
 if(n===6)source=source.replace(/^# 第6章 分子表征/m,'# 第6章 分子表示');
 let h2=0,h3=0,parent='',parentTitle='',parentGuide='';
 const parts=source.split(/(?=^#{1,3} )/m);
 const out=parts.map(block=>{
  let heading=block.match(/^(#{1,3}) (.+)\n/);if(!heading)return block;
  const title=heading[2],id=title.match(/^(\d+\.\d+(?:\.\d+)?)\s/);
  const frame=framing[n]||framing['ch'+String(n).padStart(2,'0')];
  if(!id){
   if(heading[1]==='##'&&frame){
    const bodies={'章首导引':frame.intro,'学习目标':frame.goals.map(g=>'- '+g).join('\n'),'本章综合案例':frame.case.join('\n\n'),'本章小结':frame.summary,'思考题与计算题':frame.questions.map((q,i)=>(i+1)+'. '+q).join('\n')};
    if(bodies[title])return heading[0]+'\n'+bodies[title]+'\n\n';
   }
   return block;
  }
  const key=id[1];let body=clean(block.slice(heading[0].length));
  if(heading[1]==='##'){
   if(!c.sections[key])throw new Error('Research missing '+key);
   h2++;parent=key;parentTitle=title;parentGuide=c.sections[key].core;
   lab[key]={id:key,title:title,mode:mode(n,title),question:c.sections[key].question,answer:c.sections[key].answer};
   const reading=c.refs.filter(r=>/textbook|official|foundational|online-textbook/.test(r.type)).slice(0,2).map(r=>'['+r.title+']('+r.url+')').join('；');
   return heading[0]+'\n'+c.sections[key].core+'\n\n'+(reading&&h2===1?'本章基础阅读：'+reading+'。完整来源列于章末。\n\n':'')+'<section class="textbook-lab" data-textbook-lab="'+key+'"></section>\n\n'+body+'\n\n';
  }
  if(heading[1]==='###'){
   if(prose[key]){body=prose[key];usedProse.add(key);}
   if(!questions[key])throw new Error('Missing specific question '+key);
   const q=questions[key];
   h3++;lab[key]={id:key,title:title.replace('$T^2$','T²'),question:typeof q==='string'?q:q.question,guide:typeof q==='string'?proseGuide(body,parentGuide):q.answer};
   return heading[0]+'\n'+body+'\n\n<section class="textbook-recall" data-textbook-recall="'+key+'"></section>\n\n';
  }
  return block;
 });
 const refs='<!-- textbook-update-20261206 -->\n\n## 经典来源与近年研究更新\n\n'+c.update+'\n\n### 本轮新增的可点击参考文献\n\n'+c.refs.map(refLine).join('\n\n')+'\n\n本章交互使用合成教学数据。文献链接供进一步阅读，研究结论的适用条件以原文为准。\n\n';
 let result=out.join('');const anchor='## 年度课程资源、传承题与更新引文';result=result.includes(anchor)?result.replace(anchor,refs+anchor):result+'\n'+refs;
 result=result.replaceAll('>Word出版稿<','>Word离线稿（未同步本轮更新）<').replaceAll('>Python代码<','>Python练习文件<');
 fs.writeFileSync(filepath,result);
 audit.push({chapter:n,title:c.title,mainSections:h2,subsections:h3,simulations:h2,recallActivities:h3,rewrittenSubsections:Object.keys(prose).filter(k=>k.startsWith(n+'.')).length,addedReferences:c.refs.length,charactersBefore:oldChars,charactersAfter:result.length});
}
if(usedProse.size!==Object.keys(prose).length)throw new Error('Unused prose replacement(s): '+Object.keys(prose).filter(k=>!usedProse.has(k)).join(', '));
fs.writeFileSync(path.join(ROOT,'assets/js/textbook-data.js'),'/* Generated from reviewed chapter notes, 2026-12-06. */\nwindow.IAC_TEXTBOOK_DATA = '+JSON.stringify(lab,null,2)+';\n');
fs.mkdirSync(path.join(ROOT,'resources/editorial'),{recursive:true});
fs.writeFileSync(path.join(ROOT,'resources/editorial/update-20261206.json'),JSON.stringify({updated:'2026-12-06',sourceCommit:BASE,coverage:audit,chapters:Array.from(chapters.values()),rewrittenProse:prose,specificQuestions:questions,framing},null,2));
const globalData={};vm.runInNewContext(fs.readFileSync(path.join(ROOT,'assets/js/textbook-data.js'),'utf8'),{window:globalData});
console.log(JSON.stringify({chapters:audit.length,mainSections:audit.reduce((s,c)=>s+c.mainSections,0),subsections:audit.reduce((s,c)=>s+c.subsections,0),newReferences:audit.reduce((s,c)=>s+c.addedReferences,0),dataRecords:Object.keys(globalData.IAC_TEXTBOOK_DATA).length,details:audit},null,2));
