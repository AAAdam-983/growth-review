import {test} from 'node:test';
import assert from 'node:assert/strict';
import d from '../docs/campaign.json' with {type:'json'};
import {arms,groups,plans,compare,choose,size} from '../docs/policy.mjs';
const {learn,hold}=d.stages, s={margin:.4,cost:.05};
test('counts and moments reconcile to all three arms',()=>{
  for(const stage of [learn,hold])assert.equal(groups.reduce((sum,g)=>sum+size(stage[g]),0),32000);
  for(const a of arms)for(const k in d.totals[a]){
    assert.equal(groups.reduce((n,g)=>n+learn[g][a][k]+hold[g][a][k],0),d.totals[a][k]);
  }
  assert.equal(arms.reduce((n,a)=>n+d.totals[a].buy,0),578);
});
test('frozen plan reverses on held-out rows and its interval includes zero',()=>{
  const picked=choose(learn,s);
  assert.equal(picked,'NMMWMW');
  const result=compare(hold,picked,plans.men,s);
  assert.equal((1000*compare(learn,picked,plans.men,s).net).toFixed(2),'63.77');
  assert.equal((1000*result.net).toFixed(2),'-75.31');
  assert.ok(result.low<0&&result.high>0);
});
test('common actions cancel and switching the reference reverses the interval',()=>{
  const same=compare(hold,plans.match,plans.match,s);
  assert.deepEqual([same.net,same.low,same.high],[0,0,0]);
  const a=compare(hold,plans.match,plans.women,s),b=compare(hold,plans.women,plans.match,s);
  assert.equal(a.low,-b.high);
});
test('zero margin picks no mail and every assignment is bounded',()=>{
  assert.equal(choose(learn,{...s,margin:0}),plans.none);
  for(let i=0;i<729;i++){
    const plan=Array.from(i.toString(3).padStart(6,'0'),x=>arms[x]).join('');
    const r=compare(hold,plan,plans.none,s);
    assert.ok(r.share>=0&&r.share<=1&&r.low<=r.net&&r.high>=r.net);
  }
  assert.throws(()=>compare(hold,'MM',plans.none,s));
  assert.throws(()=>compare(hold,plans.match,plans.none,{...s,cost:-.5}));
});
