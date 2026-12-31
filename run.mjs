import {spawn,spawnSync} from 'node:child_process';import {mkdirSync,mkdtempSync,openSync,closeSync,rmSync,readFileSync,writeFileSync} from 'node:fs';import os from 'node:os';import path from 'node:path';import net from 'node:net';import {fileURLToPath} from 'node:url';
const root=path.dirname(fileURLToPath(import.meta.url)),args=process.argv.slice(2);
const read=(k,d)=>{const i=args.indexOf(k);return i<0?d:args[i+1];};
const port=Number(read('--port','8792'));if(!Number.isInteger(port)||port<1024||port>65535)throw new Error('Invalid local port');
const base='http://127.0.0.1:'+port,out=path.resolve(root,read('--out','runs/'+new Date().toISOString().replace(/[:.]/g,'-')));
mkdirSync(out,{recursive:true});
await new Promise((resolve,reject)=>{const probe=net.createServer();probe.once('error',reject);probe.listen(port,'127.0.0.1',()=>probe.close(resolve));});
const temp=mkdtempSync(path.join(os.tmpdir(),'locator-recovery-')),log=openSync(path.join(out,'service.log'),'w');
let server,exit=1;
try{
  server=spawn(process.env.LOCATOR_PYTHON||'python3',[path.join(root,'app/server.py'),'--port',String(port),'--db',path.join(temp,'fixture.sqlite')],{cwd:root,stdio:['ignore',log,log]});
  let ready=false;for(let i=0;i<60;i++){if(server.exitCode!==null)throw new Error('Fixture exited, see service.log');try{if((await fetch(base+'/health',{signal:AbortSignal.timeout(1000)})).ok){ready=true;break;}}catch{}await new Promise(r=>setTimeout(r,250));}
  if(!ready)throw new Error('Fixture health timeout');
  const cmd=['node_modules/@playwright/test/cli.js','test'];const grep=read('--grep',null);if(grep)cmd.push('--grep',grep);
  const result=spawnSync(process.execPath,cmd,{cwd:root,stdio:'inherit',env:{...process.env,LOCATOR_URL:base,LOCATOR_OUT:out}});exit=result.status??1;
  try{const report=JSON.parse(readFileSync(path.join(out,'playwright.json'),'utf8'));writeFileSync(path.join(out,'summary.json'),JSON.stringify({suite:'Locator Recovery QA',execution:'Actual Chromium desktop; isolated synthetic SQLite fixture',utc:new Date().toISOString(),...report.stats,exit},null,2)+'\n');}catch(e){console.error('No valid result JSON',e.message);}
}finally{if(server&&server.exitCode===null&&server.signalCode===null){const end=new Promise(r=>server.once('exit',r));server.kill('SIGTERM');if(await Promise.race([end,new Promise(r=>setTimeout(()=>r('timeout'),3000))])==='timeout'){server.kill('SIGKILL');await end;}}closeSync(log);rmSync(temp,{recursive:true,force:true});}
process.exitCode=exit;
