// The archive viewer lists the scenario's scheduled shocks for the world observer and goes to each one.
// usage, from the source root: env PYTHONPATH="$PWD:$PWD/.." node tests/archive-shock-browser.mjs [receipt.json]
// It writes small archives from shipped scripted replays into a temporary folder, opens archive-viewer.html
// as a direct file in headless Chrome, and removes the folder. No server, no network.
import assert from 'node:assert/strict';
import {spawn,execFileSync} from 'node:child_process';
import {mkdtemp,readFile,writeFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';
const out=process.argv[2];
const work=await mkdtemp(join(tmpdir(),'fl-shock-'));
const FIX={civic:'replays/scripted-civic.json',finance:'replays/scripted-culture-finance.json',prices:'replays/scripted-prices-shock.json',calm:'replays/scripted-arbitration.json'};
execFileSync('python3',['-c',`
import json,sys
from pathlib import Path
import replay_archive as r
w=Path(sys.argv[1])
for name,path in zip(sys.argv[2::2],sys.argv[3::2]):
    r.write(json.loads(Path(path).read_text()),w/name)
r.write(json.loads(Path(sys.argv[3]).read_text()),w/'spectator',public=True)
`,work,...Object.entries(FIX).flat()],{stdio:'inherit'});
const replays={};for(const [k,p] of Object.entries(FIX))replays[k]=JSON.parse(await readFile(p,'utf8'));
// Expected rows, from the scenario as the engine prepared it, checked against the recorded rounds where possible.
function expected(r){
 const sc=r.scenario,rows=[];
 for(const n of sc.drought_turns||[]){assert.equal(r.turns[n-1].harvest,1,'a drought round must record harvest level 1');rows.push({round:n,what:'Drought: harvest level 1 this round'});}
 for(const n of sc.credit_freeze_turns||[])rows.push({round:n,what:'Credit freeze: no new credit this round'});
 for(const x of sc.price_shocks||[])rows.push({round:x.turn,what:'Price shock: minimum price '+x.min_price+', easing by 1 each round'});
 for(const x of sc.route_disruptions||[]){
  const [a,b]=x.edge.split('@');
  assert.ok(r.turns[x.turn-1].events.some(e=>e.kind==='route_disruption'),'a closure round must record the closure');
  rows.push({round:x.turn,what:'Road closed this round: '+a+' – '+b});
 }
 return rows.sort((p,q)=>p.round-q.round);
}
const chrome=spawn('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
 ['--headless=new','--no-first-run','--disable-background-networking','--disable-sync','--remote-debugging-port=0','--remote-debugging-address=127.0.0.1','--user-data-dir='+join(work,'profile'),'about:blank'],{stdio:'ignore'});
const delay=ms=>new Promise(r=>setTimeout(r,ms));let ws;
try{
 let port;for(let i=0;i<100&&!port;i++){try{port=(await readFile(join(work,'profile','DevToolsActivePort'),'utf8')).split('\n')[0]}catch{await delay(80)}}
 const [tab]=await(await fetch('http://127.0.0.1:'+port+'/json/list')).json();
 ws=new WebSocket(tab.webSocketDebuggerUrl);
 await new Promise((yes,no)=>{ws.addEventListener('open',yes,{once:true});ws.addEventListener('error',no,{once:true})});
 const pending=new Map(),errors=[],requests=[];let id=0;
 ws.addEventListener('message',e=>{const d=JSON.parse(e.data),p=pending.get(d.id);if(p){pending.delete(d.id);d.error?p.no(Error(JSON.stringify(d.error))):p.yes(d.result);}
  else if(d.method==='Runtime.exceptionThrown')errors.push(d.params.exceptionDetails?.exception?.description||d.params.exceptionDetails?.text);
  else if(d.method==='Network.requestWillBeSent'&&!/^(file|blob|data|about):/.test(d.params.request.url))requests.push(d.params.request.url);});
 const send=(method,params={})=>new Promise((yes,no)=>{const i=++id;pending.set(i,{yes,no});ws.send(JSON.stringify({id:i,method,params}));});
 const js=async expression=>{const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value;};
 const waitUntil=async (expr,tries=400)=>{for(let i=0;i<tries;i++){if(await js(expr))return;await delay(50);}throw Error('Not reached: '+expr+' / status: '+await js("document.querySelector('#status')?.textContent"));};
 await send('Runtime.enable');await send('Network.enable');await send('Page.enable');
 const size=(width,height)=>send('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:false});
 await size(1280,800);
 await send('Page.navigate',{url:pathToFileURL(resolve('archive-viewer.html')).href});
 await waitUntil("document.readyState==='complete'&&!!document.querySelector('#archive')");
 const load=async name=>{const prior=await js("typeof opening==='undefined'?null:opening");
  const {root}=await send('DOM.getDocument');const {nodeId}=await send('DOM.querySelector',{nodeId:root.nodeId,selector:'#archive'});
  await send('DOM.setFileInputFiles',{nodeId,files:[join(work,name)]});
  await waitUntil("document.querySelector('#status').textContent.includes('Manifest indexed')"+(prior===null?'':' && opening>'+prior));};
 const change=(i,value,type='change')=>js(`(()=>{const e=document.getElementById(${JSON.stringify(i)});e.value=${JSON.stringify(value)};e.dispatchEvent(new Event(${JSON.stringify(type)}));})()`);
 const seek=async n=>{await js(`(()=>{const e=document.querySelector('#turn');e.value=${n};e.dispatchEvent(new Event('input'));})()`);
  await waitUntil(`document.querySelector('#time').textContent.startsWith('Round ${n} /')`);await waitUntil("/verified/.test(document.querySelector('#status').textContent)");};
 const panel=()=>js("(()=>{const d=document.querySelector('#shock-history');return {hidden:d.hidden,rows:[...d.querySelectorAll('li')].map(li=>({go:li.querySelector('button').textContent,what:li.querySelector('span').textContent,when:li.querySelector('small').textContent,current:li.getAttribute('aria-current')==='true'}))};})()");
 const check=async (name,at)=>{
  const want=expected(replays[name]);await seek(at);await js("document.querySelector('#shock-history').open=true");
  const p=await panel();assert.equal(p.hidden,false,name+' panel hidden');
  assert.deepEqual(p.rows.map(r=>[r.go,r.what]),want.map(r=>['Round '+r.round,r.what]),name);
  assert.deepEqual(p.rows.map(r=>r.when),want.map(r=>r.round<at?'past':r.round===at?'this round':'ahead'),name+' at '+at);
  assert.deepEqual(p.rows.map(r=>r.current),want.map(r=>r.round===at),name+' current at '+at);
  assert.equal(await js("document.querySelector('#shock-data .hint').textContent"),'From the scenario’s schedule; '+want.length+' scheduled.');
  return want;
 };
 const receipt={};
 // 1. Droughts and a road closure, seen from before, during and after.
 await load('civic');
 let want=await check('civic',1);
 assert.equal(want.length,3);
 await check('civic',want[1].round);
 await check('civic',replays.civic.turns.length);
 // Each round button goes to that round.
 for(const [i,r] of want.entries()){
  await js(`document.querySelectorAll('#shock-history li button')[${i}].click()`);
  await waitUntil(`document.querySelector('#time').textContent.startsWith('Round ${r.round} /')&&document.querySelector('#shock-history li[aria-current=true] button')?.textContent==='Round ${r.round}'`);
 }
 receipt.civicRows=want.length;
 // 2. A seat's view does not list the schedule; returning to the observer does.
 await change('seat','a');assert.equal((await panel()).hidden,true);
 await change('seat','');assert.equal((await panel()).hidden,false);
 // 3. A credit freeze with a drought, and a price shock.
 await load('finance');receipt.financeRows=(await check('finance',3)).length;
 await load('prices');receipt.pricesRows=(await check('prices',1)).length;
 // 4. A run with nothing scheduled shows no panel.
 await load('calm');await seek(2);assert.deepEqual(expected(replays.calm),[]);assert.equal((await panel()).hidden,true);
 // 5. A spectator copy has no scenario and shows no panel.
 await load('spectator');await seek(3);assert.equal((await panel()).hidden,true);
 // 6. It fits at both widths with the list open.
 await load('civic');await check('civic',9);
 for(const [w,h] of [[1280,800],[470,760]]){await size(w,h);await delay(120);assert.equal(await js("document.documentElement.scrollWidth<=innerWidth"),true,'overflow at '+w);
  // Each row fits inside its own box and inside the side panel, so nothing is clipped.
  assert.equal(await js("(()=>{const box=document.querySelector('#shock-history').getBoundingClientRect();return [...document.querySelectorAll('#shock-history li')].every(li=>{const r=li.getBoundingClientRect();return li.scrollWidth<=li.clientWidth+1&&r.left>=box.left-1&&r.right<=box.right+1;});})()"),true,'a row is clipped at '+w);}
 await size(1280,800);
 assert.deepEqual(errors,[]);assert.deepEqual(requests,[]);
 Object.assign(receipt,{buttonsGoToEachRound:true,seatViewHidesSchedule:true,calmRunShowsNone:true,spectatorCopyShowsNone:true,fitsAt1280And470:true,consoleExceptions:errors.length,nonFileRequests:requests.length});
 if(out)await writeFile(out,JSON.stringify(receipt,null,2)+'\n');
 console.log(JSON.stringify(receipt));
}finally{
 try{ws?.close()}catch{}
 chrome.kill();await delay(200);
 await rm(work,{recursive:true,force:true});
}
