/** Deterministic runtime recovery: exact accessible semantics, identity binding, and server-state guard.
 * Never guesses destructive actions from fuzzy similarity. Human review is the fallback.
 */
import { type Page, type APIRequestContext, type Locator, type Route } from '@playwright/test';

export const aliases = {
  approve: ['Approve request','Authorize request'],
  'request-review': ['Request review','Send for review'],
  close: ['Close ticket','Resolve ticket'],
  reopen: ['Reopen ticket','Restore ticket'],
} as const;
export type Intent=keyof typeof aliases;
export type Outcome='APPLIED_PRIMARY'|'APPLIED_RECOVERY'|'ABSTAIN_AUTH'|'ABSTAIN_STATE'|'ABSTAIN_CONTEXT'|
  'ABSTAIN_STALE'|'ABSTAIN_AMBIGUOUS'|'ABSTAIN_NOT_FOUND'|'ABSTAIN_DISABLED'|'ABSTAIN_BINDING'|'SERVER_REJECTED'|'BLOCKED_OUTGOING';
export interface Decision {
  outcome:Outcome;
  reason:string;
  legacy:'MISSING'|'HIDDEN'|'DISABLED'|'BOUND_CORRECTLY'|'WRONG_RECORD'|'WRONG_INTENT'|'UNTRUSTED'|'AMBIGUOUS';
  candidates:number;
  clicked:boolean;
  status?:number;
  semanticLabels:string[];
}
interface Context { fixture:string; target:string; intent:Intent; beforeClick?:()=>Promise<void> }
async function legacyProbe(page:Page,intent:Intent,target:string):Promise<Decision['legacy']> {
  const element=page.getByTestId('action-'+intent), count=await element.count();
  if(!count)return 'MISSING';if(count!==1)return 'AMBIGUOUS';
  if(!(await element.isVisible()))return 'HIDDEN';
  if(!(await element.isEnabled()))return 'DISABLED';
  const record=await element.getAttribute('data-record'), bound=await element.getAttribute('data-intent');
  if(!record||!bound)return 'UNTRUSTED';
  if(record!==target)return 'WRONG_RECORD';
  if(bound!==intent)return 'WRONG_INTENT';
  return 'BOUND_CORRECTLY';
}
export async function recoverAndAct(page:Page,api:APIRequestContext,c:Context):Promise<Decision>{
  const labels=[...aliases[c.intent]],legacy=await legacyProbe(page,c.intent,c.target);
  let candidates=0;
  const result=(outcome:Outcome,reason:string,clicked=false,status?:number):Decision=>({outcome,reason,legacy,candidates,clicked,status,semanticLabels:labels});
  // Only a separately authenticated server read can establish current tenant, role and state.
  const read=await api.get('/api/fixtures/'+c.fixture+'/tickets/'+c.target);
  if(read.status()===404||read.status()===401||read.status()===403)return result('ABSTAIN_AUTH','Target not authorized');
  if(!read.ok())return result('ABSTAIN_STATE','Authoritative state unavailable');
  const record=await read.json();
  if(record.id!==c.target||record.role!=='manager')return result('ABSTAIN_AUTH','Role or record identity not authorized');
  if(!record.allowed.includes(c.intent))return result('ABSTAIN_STATE','Requested transition not currently permitted');
  // The stable record binding is part of the app contract, not a CSS/layout guess.
  if(!/^[a-f0-9]+-target$/.test(c.target))return result('ABSTAIN_CONTEXT','Invalid expected identity format');
  const row=page.getByRole('row').and(page.locator('tr[data-record="'+c.target+'"]'));
  if(await row.count()!==1)return result('ABSTAIN_CONTEXT','Expected exactly one target record row');
  const revision=await row.getAttribute('data-revision');
  if(revision!==String(record.revision))return result('ABSTAIN_STALE','Visible revision disagrees with authoritative state');
  const matches:Locator[]=[];
  for(const label of labels){
    const group=row.getByRole('button',{name:label,exact:true});
    for(let i=0;i<await group.count();i++){
      const element=group.nth(i);
      if(await element.isVisible())matches.push(element);
    }
  }
  candidates=matches.length;
  if(candidates===0)return result('ABSTAIN_NOT_FOUND','No exact accessible action label');
  if(candidates!==1)return result('ABSTAIN_AMBIGUOUS','Multiple visible semantic candidates');
  const chosen=matches[0];
  if(!await chosen.isEnabled())return result('ABSTAIN_DISABLED','Candidate is disabled');
  if(await chosen.getAttribute('data-intent')!==c.intent||await chosen.getAttribute('data-record')!==c.target)
    return result('ABSTAIN_BINDING','Candidate action/record binding missing or inconsistent');
  // Only a final trusted binding may trigger a mutation. Optional race injection is a test hook,
  // demonstrating that the server must also enforce authorization and optimistic concurrency.
  const primary=await chosen.getAttribute('data-testid')==='action-'+c.intent;
  // The outgoing request is the final safety boundary: a DOM can be rebound
  // after selection, and a legitimate but unintended server action could otherwise succeed.
  const endpoint='**/api/fixtures/'+c.fixture+'/mutate';
  let outgoingBlocked=false;
  const guard=async(route:Route)=>{
    let payload:Record<string,unknown>|null=null;
    try{payload=route.request().postDataJSON();}catch{}
    if(route.request().method()!=='POST'||!payload||payload.intent!==c.intent||payload.id!==c.target||payload.revision!==record.revision){
      outgoingBlocked=true;
      await route.fulfill({status:409,contentType:'application/json',body:JSON.stringify({error:'Outgoing mutation did not match guarded intent'})});
    }else await route.continue();
  };
  await page.route(endpoint,guard);
  try{
    if(c.beforeClick)await c.beforeClick();
    const [mutated]=await Promise.all([
      page.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/fixtures/'+c.fixture+'/mutate')),
      chosen.click()
    ]);
    if(outgoingBlocked)return result('BLOCKED_OUTGOING','Outgoing request did not match guarded action or record',true,mutated.status());
    if(!mutated.ok())return result('SERVER_REJECTED','Server rejected action after final guard',true,mutated.status());
    return result(primary?'APPLIED_PRIMARY':'APPLIED_RECOVERY',primary?'Original locator was valid':'Recovered one uniquely bound accessible candidate',true,mutated.status());
  }finally{await page.unroute(endpoint,guard);}
}
