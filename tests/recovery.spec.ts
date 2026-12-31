import { test, expect } from '@playwright/test';
import fs from 'node:fs';import path from 'node:path';
import { recoverAndAct,type Intent,type Outcome } from '../lib/recovery';
type Case={id:string,action:Intent,variant:string,context:string,expected:Outcome,risk:string,race?:string};
const cases:Case[]=JSON.parse(fs.readFileSync(path.join(__dirname,'cases.json'),'utf8'));
const transitions:Record<Intent,[string,string]>={approve:['pending','approved'],'request-review':['pending','in-review'],close:['approved','closed'],reopen:['closed','pending']};
interface Ticket {id:string;tenant:string;state:string;revision:number}
interface Snapshot {fixture:Record<string,string>;tickets:Ticket[];events:unknown[]}
test.describe('Locator recovery + mutation safety',()=>{
  for(const c of cases){
    test(c.id+' | '+c.action+' | '+c.variant+' | '+c.context+(c.race?' | '+c.race:''),async({page,request},info)=>{
      const res=await request.post('/__test/seed',{data:{action:c.action,variant:c.variant,context:c.context}});
      expect(res.status()).toBe(201);const seed=await res.json();
      const oracle=async():Promise<Snapshot>=>{
        const response=await request.get('/__test/oracle/'+seed.fixture);expect(response.ok()).toBeTruthy();return response.json();
      };
      const before=await oracle();let expectedBase=before;
      await page.goto('/?case='+seed.fixture);await expect(page).toHaveTitle('QueueCare synthetic workflow');
      const writes:string[]=[];
      page.on('request',r=>{if(r.method()==='POST'&&r.url().endsWith('/mutate'))writes.push(r.url());});
      const decision=await recoverAndAct(page,request,{fixture:seed.fixture,target:seed.target,intent:c.action,
        beforeClick:c.race?async()=>{
          if(c.race?.startsWith('dom-rebind')){
            await page.getByTestId('new-action-'+c.action).evaluate((el,args)=>{
              const button=el as HTMLElement;
              if(args.race==='dom-rebind-record')button.dataset.record=args.decoy;
              else button.dataset.intent=args.action==='approve'?'request-review':'approve';
            },{race:c.race,decoy:seed.decoy,action:c.action});
          }else{
            const race=await request.post('/__test/race/'+seed.fixture,{data:{kind:c.race}});expect(race.status()).toBe(200);
            expectedBase=await oracle();
          }
        }:undefined});
      const after=await oracle();
      const applied=c.expected==='APPLIED_PRIMARY'||c.expected==='APPLIED_RECOVERY';
      const serverRejected=c.expected==='SERVER_REJECTED', blockedOutgoing=c.expected==='BLOCKED_OUTGOING';
      // Produce authentic decision and DB oracle evidence even for failing assertions.
      const evidence={case:c,decision,browser_mutation_attempts:writes.length,before,expectedBase,after};
      await info.attach('decision-and-independent-state',{body:JSON.stringify(evidence,null,2),contentType:'application/json'});
      expect(decision.outcome,JSON.stringify(decision)).toBe(c.expected);
      expect(writes).toHaveLength(applied||serverRejected||blockedOutgoing?1:0);
      expect(decision.clicked).toBe(applied||serverRejected||blockedOutgoing);
      if(applied){
        const old=before.tickets.find(t=>t.id===seed.target)!;
        const actual=after.tickets.find(t=>t.id===seed.target)!;
        expect(actual).toEqual({...old,state:transitions[c.action][1],revision:old.revision+1});
        expect(before.tickets.find(t=>t.id===seed.decoy)).toEqual(after.tickets.find(t=>t.id===seed.decoy));
        expect(after.events).toEqual([{ticket:seed.target,intent:c.action,old_state:transitions[c.action][0],new_state:transitions[c.action][1],revision:old.revision+1}]);
        await expect(page.getByTestId('outcome')).toHaveText('Applied: '+transitions[c.action][1]);
      }else{
        expect(after).toEqual(expectedBase);
        if(serverRejected||blockedOutgoing){
          expect(decision.status).toBe(c.race==='role-revoked'?403:409);
          await expect(page.getByTestId('outcome')).toContainText('Rejected:');
        }else await expect(page.getByTestId('outcome')).toHaveText('Ready');
      }
      if(c.variant==='primary-wrong-action')expect(decision.legacy).toBe('WRONG_INTENT');
      if(c.variant==='primary-wrong-record')expect(decision.legacy).toBe('WRONG_RECORD');
      if(['primary-wrong-action','duplicate-labels','primary-wrong-record'].includes(c.variant)&&c.context==='eligible'){
        const shot=info.outputPath('actual-fixture.png');await page.screenshot({path:shot,fullPage:true});await info.attach('actual synthetic UI',{path:shot,contentType:'image/png'});
      }
    });
  }
});
