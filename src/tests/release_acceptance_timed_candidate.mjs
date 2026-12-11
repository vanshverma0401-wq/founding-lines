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
 const change=(sel,value,type='change')=>js(`(()=>{const e=document.querySelector(${JSON.stringify(sel)});e.value=${JSON.stringify(value)};e.dispatchEvent(new Event(${JSON.stringify(type)},{bubbles:true}));return e.value})()`);
 const txt=sel=>js(`document.querySelector(${JSON.stringify(sel)})?.textContent?.trim()`);
 const visible=sel=>js(`document.querySelector(${JSON.stringify(sel)})?.getBoundingClientRect().height>0`);
 const frame=async(name)=>{await wait(220);if(!output)return;const r=await send('Page.captureScreenshot',{format:'png',fromSurface:true});await writeFile(join(output,name),Buffer.from(r.data,'base64'))};
 const pointerClick=async(x,y)=>{await send('Input.dispatchMouseEvent',{type:'mousePressed',x,y,button:'left',buttons:1,clickCount:1});await send('Input.dispatchMouseEvent',{type:'mouseReleased',x,y,button:'left',buttons:0,clickCount:1})};
 const candidate=dirname(target);
 const expect=async p=>{for(let n=0;n<80;n++){if(await js(p))return;await wait(75);}throw Error('Unreached: '+p)};
 const label=x=>JSON.stringify(x);
 const look=async id=>{
  await act('#open-history');
  assert.equal(await js('document.activeElement.id'),'history-query');
  await change('#history-query',id,'input');
  const result='[data-history-event="'+id+'"]';
  assert.ok(await visible(result),'Search result must be visible');
  return result;
 };
 await send('Network.enable');await send('Runtime.enable');
 await send('Emulation.setDeviceMetricsOverride',{width:1280,height:720,deviceScaleFactor:1,mobile:false});
 await send('Page.navigate',{url:pathToFileURL(target).href});
 await expect("Boolean(document.querySelector('#run')?.options.length)");
 const pick=async (filename,predicate)=>{
  const manifest=JSON.parse(await readFile(join(candidate,'examples',filename),'utf8'));
  const index=await js(`replays.findIndex(r=>r.replay_sha256===${label(manifest.replay_sha256)})`);
  assert.ok(index>=0,'Exact packaged replay not embedded');
  assert.equal(await js(`JSON.stringify(replays[${index}])`),JSON.stringify(manifest),'Embedded replay differs from signed example');
  await change('#run',String(index));
  return manifest.turns.flatMap(t=>t.events.map(e=>({turn:t.turn,...e}))).find(predicate);
 };
 const economy=await pick('scripted-economic-openings.json',e=>e.kind==='cargo_delivered');
 assert.equal(economy.turn,21);
 await act(await look(economy.id));
 assert.equal(await js("Number(document.querySelector('#seek').value)"),21);
 assert.match(await txt('#selected-event'),/arrived|delivered/i);
 await frame('economy-world-cargo.png');
 const hotspots={};
 for(const [width,height] of [[1280,720],[470,705]]){
  await send('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:false});await wait(225);
  if(await visible('#close-inspector'))await act('#close-inspector');
  await act(await look(economy.id));
  await wait(225);
  const at=await js(`(()=>{const p=point(${label(economy.tile)}), rect=document.querySelector('#map').getBoundingClientRect(),
      x=rect.left + app.camera.offsetX + p.x*app.camera.scale, y=rect.top + app.camera.offsetY + p.y*app.camera.scale,
      node=document.elementFromPoint(x,y);
      return {x,y,hit:node?.id,covered:node?.closest('#inspector,#map-layer,#resource,#event-history')?.id??null};
  })()`);
  hotspots[width]=at;
  assert.equal(at.hit,'map','Jump focus must land an actual visible map point while inspector is open');
 }
 await send('Emulation.setDeviceMetricsOverride',{width:1280,height:720,deviceScaleFactor:1,mobile:false});await wait(180);

 const terms=await pick('scripted-politics.json',e=>e.kind==='terms_duty_fulfilled');
 await change('#seek','7','input');await change('#seat-view','a');
 const termsResult=await look(terms.id);
 assert.ok(await visible(termsResult));
 await act(termsResult);
 assert.equal(await js("Number(document.querySelector('#seek').value)"),6);
 await frame('politics-party-event.png');
 await change('#seat-view','b');
 await act('#open-history');await change('#history-query',terms.id,'input');
 assert.equal(await visible(termsResult),false,'Outsider must not see a private exact event');
 await act('#close-history');
 await act('#world-view');
 await send('Page.navigate',{url:pathToFileURL(join(candidate,'Founding-Lines-Archive-Library.html')).href});
 await expect("Boolean(document.querySelector('#archive'))");
 const {root}=await send('DOM.getDocument');
 const {nodeId}=await send('DOM.querySelector',{nodeId:root.nodeId,selector:'#archive'});
 await send('DOM.setFileInputFiles',{nodeId,files:[join(candidate,'archives','scripted-earth')]});
 await expect("document.querySelector('#status').textContent.includes('Manifest indexed')");
 const measurements={};
 for(const n of [1,28,56,28,1]) {
  const t=performance.now();
  await change('#turn',String(n),'input');
  await expect(`document.querySelector('#time').textContent.startsWith('Round ${n} / 56')`);
  assert.match(await txt('#status'),/verified/);
  (measurements[n]??=[]).push(performance.now()-t);
 }
 await change('#turn','56','input');
 await expect("document.querySelector('#time').textContent.startsWith('Round 56 /')");
 await change('#seat','a');
 assert.match(await txt('#data'),/Decision-time seat observation/);
 await frame('archive-earth-56-seat.png');

 const timed={};
 for(const [minutes,total] of [[30,32],[60,65],[90,98]]){
  await send('Page.navigate',{url:pathToFileURL(join(candidate,'Founding-Lines-Archive-Library.html')).href});
  await expect("Boolean(document.querySelector('#archive'))");
  const {root}=await send('DOM.getDocument');
  const {nodeId}=await send('DOM.querySelector',{nodeId:root.nodeId,selector:'#archive'});
  await send('DOM.setFileInputFiles',{nodeId,files:[join(candidate,'archives','preset-'+minutes)]});
  await expect("document.querySelector('#status').textContent.includes('Manifest indexed')");
  const samples=[];
  for(const n of [1,Math.floor(total/2),total,Math.floor(total/2),1]){
   const started=performance.now();
   await change('#turn',String(n),'input');
   await expect(`document.querySelector('#time').textContent.startsWith('Round ${n} / ${total}')`);
   assert.match(await txt('#status'),/verified/);
   samples.push({round:n,ms:performance.now()-started});
  }
  await change('#turn',String(total),'input');
  await expect(`document.querySelector('#time').textContent.startsWith('Round ${total} /')`);
  for(const seat of ['a','b','c','d']){
   await change('#seat',seat);
   assert.match(await txt('#data'),/Decision-time seat observation/);
  }
  await frame('preset-'+minutes+'-final-seat.png');
  timed[minutes]=samples;
 }
  assert.deepEqual(errors,[]);assert.deepEqual(network,[]);
 console.log(JSON.stringify({host:hostname(),trace:'Exact candidate package, Studio headless Chrome; not MacBook/Safari',measurements_with_cdp_poll_ms:measurements,timed,hotspots,economy,terms,errors,network},null,2));
}finally{
 if(ws)ws.close();chrome.kill();await Promise.race([once(chrome,'exit'),wait(2000)]);await rm(profile,{recursive:true,force:true});
}
