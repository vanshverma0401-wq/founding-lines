import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdtemp, readFile, rm, writeFile, mkdir } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { once } from 'node:events';
const target=resolve(process.argv[2]||'dist/Founding-Lines-Completion.html');
const output=process.argv[3]&&resolve(process.argv[3]);
if(output)await mkdir(output,{recursive:true});
const profile=await mkdtemp(join(tmpdir(),'founding-completion-chrome-'));
const chrome=spawn('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
 ['--headless=new','--no-first-run','--disable-background-networking','--disable-sync','--remote-debugging-port=0','--remote-debugging-address=127.0.0.1','--user-data-dir='+profile,'about:blank'],{stdio:'ignore'});
const wait=ms=>new Promise(r=>setTimeout(r,ms));
let ws;
try{
 let port;
 for(let i=0;i<100&&!port;i++){try{port=(await readFile(join(profile,'DevToolsActivePort'),'utf8')).split('\n')[0]}catch{await wait(100)}}
 assert.ok(port);
 const tabs=await (await fetch('http://127.0.0.1:'+port+'/json/list')).json();
 const tab=tabs.find(t=>t.type==='page');assert.ok(tab);
 ws=new WebSocket(tab.webSocketDebuggerUrl);
 await new Promise((ok,fail)=>{ws.addEventListener('open',ok,{once:true});ws.addEventListener('error',fail,{once:true})});
 let id=0;const pending=new Map(),errors=[],network=[];
 ws.addEventListener('message',e=>{const x=JSON.parse(e.data),p=pending.get(x.id);
  if(p){pending.delete(x.id);x.error?p.no(x.error):p.ok(x.result)}
  else if(x.method==='Runtime.exceptionThrown')errors.push(x.params.exceptionDetails.exception?.description||x.params.exceptionDetails.text);
  else if(x.method==='Network.requestWillBeSent'&&/^https?:/.test(x.params.request.url))network.push(x.params.request.url)
 });
 const send=(method,params={})=>new Promise((ok,no)=>{const i=++id;pending.set(i,{ok,no});ws.send(JSON.stringify({id:i,method,params}))});
 const js=async expression=>{const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value};
 const act=(sel,event='click')=>js(`document.querySelector(${JSON.stringify(sel)})?.[${JSON.stringify(event)}]()`);
 const text=id=>js(`document.getElementById(${JSON.stringify(id)}).textContent`);
 const change=(id,value,type='change')=>js(`(()=>{const e=document.getElementById(${JSON.stringify(id)});e.value=${JSON.stringify(value)};e.dispatchEvent(new Event(${JSON.stringify(type)},{bubbles:true}));})()`);
 const expect=async p=>{for(let n=0;n<90;n++){if(await js(p))return;await wait(50);}throw Error('Unreached: '+p+' / '+await text('status'))};
 const candidate=dirname(target);
 const stage=async p=>{
  const count=await js("typeof opening==='undefined'?0:opening");
  const {root}=await send('DOM.getDocument');
  const {nodeId}=await send('DOM.querySelector',{nodeId:root.nodeId,selector:'#archive'});
  await send('DOM.setFileInputFiles',{nodeId,files:[p]});
  await expect(`document.querySelector('#status').textContent.includes('Manifest indexed')&&opening>${count}`);
 };
 const archive=fixture=>stage(join(candidate,'archives',fixture));
 const seek=async n=>{await change('turn',String(n),'input');await expect(`document.querySelector('#time').textContent.startsWith('Round ${n} /')`)};
 const open=id=>js(`document.getElementById(${JSON.stringify(id)}).open=true`);
 const frame=async name=>{if(output){const r=await send('Page.captureScreenshot',{format:'png',fromSurface:true});await writeFile(join(output,name),Buffer.from(r.data,'base64'))}};
 await send('Runtime.enable');await send('Network.enable');
 await send('Emulation.setDeviceMetricsOverride',{width:1280,height:720,deviceScaleFactor:1,mobile:false});
 await send('Page.navigate',{url:pathToFileURL(target).href});
 await expect("Boolean(document.querySelector('#archive'))");
 await archive('scripted-government-forms');await seek(7);await open('institutions-evidence');
 assert.match(await text('institutions-data'),/resident weighted.*equal wards.*ratified/i);
 await seek(8);assert.match(await text('institutions-data'),/equal wards/i);
 await change('seat','a');await seek(19);
 assert.match(await text('institutions-data'),/equal wards/i);
 await change('seat','b');assert.doesNotMatch(await text('institutions-data'),/form-005-a|Seat A.*equal wards/i);
 await change('seat','');await seek(19);await frame('government-world-19.png');
 await archive('scripted-freight-reroute');await seek(12);await open('freight-evidence');
 assert.match(await text('freight-data'),/Reserved food 4.*Detour round 12.*ETA 15 → 25/);
 await change('seat','a');assert.doesNotMatch(await text('freight-data'),/Detour round 12/);
 await seek(13);assert.match(await text('freight-data'),/Detour round 12/);
 await change('seat','c');assert.equal(await text('freight-data'),'');
 await change('seat','');await seek(25);
 assert.match(await text('freight-data'),/delivered.*Reserved food 0.*Receipt at round 25.*Credited food 4/i);
 await frame('freight-world-25.png');
 await archive('frozen-180s-preflight');await seek(3);
 assert.match(await text('mode'),/Recorded Studio clock/);
 assert.match(await text('time'),/Round 3 \/ 3/);
 assert.equal(await text('freight-data'),'');
 assert.doesNotMatch(await text('institutions-data'),/form-005-a|equal wards/i);
 await change('seat','a');assert.match(await text('data'),/Decision-time seat observation/);
 await frame('exact-frozen-180s-smoke.png');
 await archive('prior-preset-90');await seek(98);
 assert.match(await text('time'),/Round 98 \/ 98/);
 await send('Emulation.setDeviceMetricsOverride',{width:470,height:705,deviceScaleFactor:1,mobile:false});await wait(150);
 assert.ok(await js("document.documentElement.scrollWidth<=innerWidth+2 && document.querySelector('#turn').getBoundingClientRect().bottom<=innerHeight+1"));
 if(process.argv[4]){
  await stage(resolve(process.argv[4]));await seek(19);
  assert.equal(await js("document.querySelector('#seat').disabled&&document.querySelector('#detail').hidden"),true);
  assert.equal(await text('institutions-data'),'');assert.equal(await text('freight-data'),'');
 }
 if(process.argv[5]){
  await stage(resolve(process.argv[5]));
  await change('turn','1','input');await expect("document.querySelector('#status').textContent.includes('checksum mismatch')");
  assert.match(await text('time'),/^Round 0 /);
 }
 assert.deepEqual(errors,[]);assert.deepEqual(network,[]);
 console.log(JSON.stringify({mode:'Exact extracted development candidate; Studio headless Chrome, not MacBook/Safari',checks:['government effective-round and seat privacy','freight current waypoint and once-only delivery; prior POV and outsider privacy','matching legacy 98-round archive','same pinned new 180s preflight; no post-freeze fields claimed','narrow timeline and no overflow','separate redacted physical archive','mutated chunk refused'],network,errors},null,2));
}finally{if(ws)ws.close();chrome.kill();await Promise.race([once(chrome,'exit'),wait(2000)]);await rm(profile,{recursive:true,force:true});}
