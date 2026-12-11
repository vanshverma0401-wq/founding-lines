import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdtemp, readFile, rm, writeFile, mkdir } from 'node:fs/promises';
import { tmpdir,hostname } from 'node:os';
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
 const candidate=dirname(target), opts=process.argv.slice(4).map(x=>Number(x));
 const requested=opts.length?opts:[30,60,90];
 const expect=async p=>{for(let n=0;n<120;n++){if(await js(p))return;await wait(35);}throw Error('Unreached: '+p+' / '+await js("document.querySelector('#status')?.textContent"));};
 const txt=id=>js(`document.getElementById(${JSON.stringify(id)})?.textContent`);
 const change=(id,value,type='change')=>js(`(()=>{const e=document.getElementById(${JSON.stringify(id)});e.value=${JSON.stringify(value)};e.dispatchEvent(new Event(${JSON.stringify(type)},{bubbles:true}));})()`);
 const clickable=id=>js(`document.getElementById(${JSON.stringify(id)})?.click()`);
 const seek=async n=>{await change('turn',String(n),'input');await expect(`document.querySelector('#time').textContent.startsWith('Round ${n} /')`)};
 const frame=async name=>{if(output){const r=await send('Page.captureScreenshot',{format:'png',fromSurface:true});await writeFile(join(output,name),Buffer.from(r.data,'base64'))}};
 const nav=async file=>send('Page.navigate',{url:pathToFileURL(file).href});
 await send('Runtime.enable');await send('Network.enable');
 await send('Emulation.setDeviceMetricsOverride',{width:1280,height:720,deviceScaleFactor:1,mobile:false});
 await nav(join(candidate,'Founding-Lines-Studio-Candidate.html'));
 await expect("document.querySelector('#run')?.options.length>=4");
 assert.equal(await js("document.querySelector('#map').hidden"),false);
 await nav(target);
 await expect("Boolean(document.querySelector('#archive'))");
 const receipts=[];
 for(const n of requested){
  const path=join(candidate,'archives','preset-'+n);
  const manifest=JSON.parse(await readFile(join(path,'manifest.json'),'utf8'));
  const clock=manifest.header.runtime.timed;
  assert.equal(clock.schedule.preset_minutes,n);
  assert.equal(clock.active_elapsed_ns,n*60e9);
  const old=await js('opening');
  const {root}=await send('DOM.getDocument');
  const {nodeId}=await send('DOM.querySelector',{nodeId:root.nodeId,selector:'#archive'});
  await send('DOM.setFileInputFiles',{nodeId,files:[path]});
  await expect(`opening>${old}&&document.querySelector('#status').textContent.includes('Manifest indexed')`);
  assert.match(await txt('mode'),/Recorded Studio clock/);
  const marks=[1,Math.round(manifest.turn_count/2),manifest.turn_count];
  for(const k of marks){await seek(k);assert.match(await txt('status'),/verified/);}
  assert.equal(await txt('time').then(x=>x.startsWith(`Round ${manifest.turn_count} / ${manifest.turn_count}`)),true);
  await change('seat','a');assert.match(await txt('data'),/Decision-time seat observation/);
  assert.ok(await js("document.querySelector('#round-compare').hidden"));
  await clickable('rewind');await expect("document.querySelector('#time').textContent.startsWith('Round 0 /')");
  await change('seat','');await clickable('play');await expect("document.querySelector('#time').textContent.startsWith('Round 1 /')");await clickable('play');
  assert.equal(await txt('play'),'Play');
  await send('Emulation.setDeviceMetricsOverride',{width:470,height:705,deviceScaleFactor:1,mobile:false});await wait(120);
  assert.ok(await js("document.documentElement.scrollWidth<=innerWidth+2 && document.querySelector('#turn').getBoundingClientRect().bottom<=innerHeight+1"));
  await frame('preset-'+n+'-narrow.png');
  await send('Emulation.setDeviceMetricsOverride',{width:1280,height:720,deviceScaleFactor:1,mobile:false});
  receipts.push({preset_minutes:n,replay_sha256:manifest.header.replay_sha256,seek_rounds:marks,viewport_narrow:[470,705]});
 }
 await nav(join(candidate,'Founding-Lines-Study-Comparison.html'));
 await expect("Boolean(document.querySelector('#file'))");
 assert.match(await txt('status'),/No data loaded/);
 assert.deepEqual(errors,[]);assert.deepEqual(network,[]);
 console.log(JSON.stringify({host:hostname(),engine:'Chrome',what:'exact extracted private candidate only',receipts,checks:['main viewer opens','private archives seek early/mid/late','narrow viewport timeline','seat viewpoint and separate playback','comparison page opens but data needs a separate file'],errors,network},null,2));
}finally{if(ws)ws.close();chrome.kill();await Promise.race([once(chrome,'exit'),wait(2000)]);await rm(profile,{recursive:true,force:true});}
