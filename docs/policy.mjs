export const arms = ['N','M','W'];
export const groups = ['M0','M1','W0','W1','B0','B1'];
export const plans = {none:'NNNNNN',men:'MMMMMM',women:'WWWWWW',match:'MMWWMM'};
export const size = group => arms.reduce((sum,a)=>sum+group[a].n,0);
const sent = a => +(a!=='N');
export function mean(cell,metric) {
  return metric==='sales' ? cell.cents/(100*cell.n) : cell[metric]/cell.n;
}
// Variance of one arm's sample mean (dollars, not cents).
function variance(cell,metric) {
  const sum2=metric==='sales'?cell.squares/10000:cell[metric];
  return Math.max(0,sum2/cell.n-mean(cell,metric)**2)/(cell.n-1);
}
export function value(group,arm,{margin,cost}) {
  return margin*mean(group[arm],'sales')-cost*sent(arm);
}
export function choose(learn,settings,metric='net') {
  return groups.map(g=>{
    const score=a=>metric==='net'?value(learn[g],a,settings):mean(learn[g][a],metric);
    return arms.reduce((a,b)=>score(b)>score(a)?b:a);
  }).join('');
}
export function compare(stage,plan,ref,settings) {
  if(![plan,ref].every(s=>/^[NMW]{6}$/.test(s)))throw Error('Bad assignment');
  const {cost,margin}=settings;
  if(![cost,margin].every(Number.isFinite)||margin<0||margin>1||cost<0)throw Error('Bad assumptions');
  const total=groups.reduce((sum,g)=>sum+size(stage[g]),0);
  let share=0,extra=0;
  const metrics={};
  for(const metric of ['visit','buy','sales']){
    let delta=0,v=0;
    groups.forEach((g,i)=>{
      const group=stage[g], weight=size(group)/total;
      const a=group[plan[i]], b=group[ref[i]];
      if(metric==='sales'){
        share+=weight*sent(plan[i]);
        extra+=weight*(sent(plan[i])-sent(ref[i]));
      }
      if(plan[i]===ref[i])return; // Both policies reuse the same randomized arm.
      delta+=weight*(mean(a,metric)-mean(b,metric));
      v+=weight**2*(variance(a,metric)+variance(b,metric));
    });
    metrics[metric]={delta,se:Math.sqrt(v)};
  }
  const net=metrics.sales.delta*margin-extra*cost;
  const radius=1.959964*metrics.sales.se*margin;
  return {total,share,extra,...metrics,net,low:net-radius,high:net+radius};
}
