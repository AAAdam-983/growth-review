import {arms,groups,plans,size,value,mean,choose,compare} from './policy.mjs';
const $=id=>document.getElementById(id);
const fmt=(n,p=2)=>n.toLocaleString('en-US',{minimumFractionDigits:p,maximumFractionDigits:p});
const sign=(n,p=2)=>(n>0?'+':n<0?'−':'')+fmt(Math.abs(n),p);
const names={N:'不发',M:'男装',W:'女装'};
const categories={M:'只买男装',W:'只买女装',B:'两类都买'};
const label=g=>categories[g[0]]+' · '+(g[1]==='1'?'新客':'老客');
const presets={best:'按净贡献选',traffic:'访问优先',match:'按品类',men:'全发男装',women:'全发女装',none:'全不发'};
let data,plan,selected='best',shown=false,seen=false,prior=false;
const settings=()=>({cost:+$('cost').value/100,margin:+$('margin').value/100});
const result=(stage,ref='none')=>compare(data.stages[stage],plan,plans[ref],settings());
const perK=r=>sign(r.net*1000);
const range=r=>`[${sign(r.low*1000)}, ${sign(r.high*1000)}]`;
function updatePlan(){
  if(selected!=='custom')plan=plans[selected]??choose(data.stages.learn,settings(),selected==='traffic'?'visit':'net');
  if(shown){shown=false;prior=true;}
  draw();
}
function draw(){
  const metric=$('measure').value;
  $('costText').textContent='$'+fmt(settings().cost);
  $('marginText').textContent=fmt(settings().margin*100,0)+'%';
  for(const el of $('presets').children)el.setAttribute('aria-pressed',el.dataset.plan===selected);
  const groupRows=groups.map((g,i)=>{
    const cells=data.stages.learn[g];
    const score=a=>metric==='net'?value(cells,a,settings()):mean(cells[a],metric)*100;
    const buttons=arms.map(a=>`<button data-action="${a}" data-index="${i}" aria-label="${label(g)} · ${names[a]} ${sign(score(a)-score('N'))}" aria-pressed="${plan[i]===a}">${sign(score(a)-score('N'))}</button>`).join('');
    return `<strong>${categories[g[0]]}<small>${g[1]==='1'?'新客':'老客'}</small></strong>${buttons}`;
  });
  $('choices').innerHTML='<span></span><span>不发</span><span>发男装</span><span>发女装</span>'+groupRows.join('');
  const stage=shown?'hold':'learn',r=result(stage),vs=result(stage,'men');
  $('tag').textContent=shown?'验证组 · 32,000 人':'探索组估计';
  const line=(a,b)=>`<div class="row"><span>${a}</span><b>${b}</b></div>`;
  $('score').innerHTML=`<div class="amount">${perK(vs)} <small style="font:16px sans-serif">美元</small></div>
   <div class="mini">${shown?'近似 95% 区间 '+range(vs):'探索组挑选和计分共用数据，可能高估效果。'}</div>
   <div class="facts">${line('预计发送 / 千人',fmt(r.share*1000,0)+' 封')}
   ${line('相对不发 · 增量访问',sign(r.visit.delta*1000,1)+' 人')}
   ${line('相对不发 · 增量购买',sign(r.buy.delta*1000,1)+' 人')}
   ${line('相对不发 · 净贡献',sign(r.net*1000)+' 美元')}</div>`;
  $('reveal').textContent=shown?'调整方案，返回探索组':seen?'再次查看验证组 →':'用另外 32,000 人验证 →';
  let message=vs.low>0?'估计高于全发男装。建议先在新样本复验。':vs.high<0?'估计低于全发男装。建议重新检查分群策略。':'区间跨零，尚不能确认分群方案比全发男装更好。';
  if(plan===plans.men)message='当前方案就是对照。可改选「按净贡献选」检验分群是否有价值。';
  $('verdict').textContent=(shown?message:'先检查哪些人被排除。验证时保持人群动作、成本和毛利率不变。')+
    (prior?' 已查看过验证样本，后续调整仅供探索。':'');
  $('diagnosis').hidden=!shown;
  if(shown)diagnose();
}
function diagnose(){
  const vs=result('hold','men');
  const threshold=vs.sales.delta*settings().margin/vs.extra;
  const sensitivity=vs.extra===0?'两个方案发送量相同，单封成本不会改变它们的相对排名。':
    threshold<=0?'保持动作不变时，验证样本中该方案少发邮件且估计销售额不低于全发男装。':
    '固定当前六组动作和毛利率，验证组的估计盈亏平衡点为每封 $'+fmt(threshold,3)+'。高于该成本，少发邮件的节省才足以抵消相对全发男装损失的销售毛利。';
  const parts=groups.map((g,i)=>{
    const amount=s=>{
      const cells=data.stages[s][g];
      return 1000*size(cells)/32000*(value(cells,plan[i],settings())-value(cells,'M',settings()));
    };
    return {g,i,learn:amount('learn'),hold:amount('hold')};
  });
  const largest=parts.slice().sort((a,b)=>Math.abs(b.hold-b.learn)-Math.abs(a.hold-a.learn))[0];
  function counts(s,g){return arms.map(k=>data.stages[s][g][k].buy).join(' / ');}
  $('diagnosis').innerHTML=`<h2>03　哪一群改变了判断？</h2>
    <p>同一套方案，和全发男装相比，探索组每千人 ${perK(result('learn','men'))} 美元，验证组 ${perK(result('hold','men'))} 美元。${plan===plans.men?'':'变化最大的是「'+label(largest.g)+'」。'}</p>
    <p>${sensitivity}</p>
    <div class="scroll"><table><thead><tr><th>人群</th><th>动作</th><th>探索组贡献差</th><th>验证组贡献差</th><th>探索组购买人数</th><th>验证组购买人数</th></tr></thead><tbody>
    ${parts.map(p=>`<tr class="${largest===p&&plan!==plans.men?'em':''}"><td>${label(p.g)}</td><td>${names[plan[p.i]]}</td><td>${sign(p.learn)}</td><td>${sign(p.hold)}</td><td>${counts('learn',p.g)}</td><td>${counts('hold',p.g)}</td></tr>`).join('')}</tbody></table></div>
    <p class="desc">购买人数依次为不发 / 发男装 / 发女装。贡献差按组在该样本中的占比加权，单位为美元 / 千人。两种策略选相同动作时差值为零。人数未校正组间样本量，不能直接相减估计效果。</p>`;
}
function download(){
  const s=settings();
  const lines=['# Growth Review · Hillstrom 投放记录','',`假设毛利率 ${fmt(100*s.margin,0)}%，每封成本 $${fmt(s.cost)}。每千名顾客美元净贡献。`,
    prior?'已看过验证数据，后续试算属于探索。':'半样本历史回放，仅供离线研究。','',
    ...groups.map((g,i)=>'- '+label(g)+' → '+names[plan[i]]),'',
    '探索组相对全发男装 '+perK(result('learn','men')),
    shown?'验证组相对全发男装 '+perK(result('hold','men'))+'，近似 95% 区间 '+range(result('hold','men')):'本轮未查看验证组。',
    shown?'验证组相对不发 '+perK(result('hold'))+'，近似 95% 区间 '+range(result('hold')):'',
    $('verdict').textContent,'','数据源 '+data.source,'SHA-256 '+data.sha256];
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([lines.join('\n')],{type:'text/markdown;charset=utf-8'}));
  a.download='growth-review-'+plan+'.md';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000);
}
function init(){
  $('presets').innerHTML=Object.entries(presets).map(([k,v])=>`<button data-plan="${k}">${v}</button>`).join('');
  $('presets').onclick=e=>{if(e.target.dataset.plan){selected=e.target.dataset.plan;updatePlan();}};
  $('choices').onclick=e=>{
    const {action,index}=e.target.dataset;
    if(!action)return;
    plan=plan.slice(0,+index)+action+plan.slice(+index+1);selected='custom';updatePlan();
    document.querySelector(`[data-action="${action}"][data-index="${index}"]`).focus({preventScroll:true});
  };
  $('margin').oninput=$('cost').oninput=updatePlan;
  $('measure').onchange=draw;
  try {seen=prior=localStorage.getItem('growth-hillstrom-seen')==='yes';}catch{}
  $('reveal').onclick=()=>{
    shown=!shown;
    if(shown){prior=seen;seen=true;try{localStorage.setItem('growth-hillstrom-seen','yes');}catch{}}
    else prior=true;
    draw();
  };
  $('export').onclick=download;
  $('totals').innerHTML='<table><thead><tr><th>分组</th><th>人数</th><th>访问人数</th><th>购买人数</th><th>销售额</th><th>购买率差及 95% 区间（百分点）</th></tr></thead><tbody>'+
  arms.map(a=>{
    const c=data.totals[a],d=data.effects[a]?.buy;
    return `<tr><td>${names[a]}</td><td>${fmt(c.n,0)}</td><td>${fmt(c.visit,0)}</td><td>${c.buy}</td><td>$${fmt(c.cents/100)}</td><td>${d?sign(d.lift*100)+' ['+sign(d.low*100)+', '+sign(d.high*100)+']':'基准'}</td></tr>`;
  }).join('')+'</tbody></table>';
  updatePlan();$('error').hidden=true;$('ready').hidden=false;
}
fetch('./campaign.json').then(r=>r.json()).then(d=>{data=d;init();}).catch(()=>{
  $('error').textContent='无法载入数据。请使用在线演示，或在本地通过 HTTP 服务打开此页。';
});
