import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdtemp, readFile, rm, writeFile, mkdir } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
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
 await send('Runtime.enable');
 await send('Network.enable');
 await send('Page.navigate',{url:pathToFileURL(target).href});
 for(let t=0;t<60&&!await visible('#map');t++)await wait(100);
 assert.ok(await visible('#map'));
 const measure = async (width,height)=> {
  await send('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:false});
  await wait(220);
  const geometry = ()=>js(`(()=> {
    const sels=['#world','#map','#resource','#inspector','#seat-view','#world-view','#seek','#run','#files-button'];
    const boxes=Object.fromEntries(sels.map(key=>{const node=document.querySelector(key);if(!node)return [key,null];const e=node.getBoundingClientRect();return [key,{x:e.x,y:e.y,w:e.width,h:e.height,visible:!node.hidden&&e.width>0&&e.height>0}]}));
    return {width:innerWidth,height:innerHeight,bodyWidth:document.documentElement.scrollWidth,horizontalOverflow:document.documentElement.scrollWidth>innerWidth+2,boxes};
  })()`);
  const overview=await geometry();
  // Seat view opens the recorded-world inspector, minimizing pixel-dependent clicking.
  await change('#seek','1','input');
  await change('#seat-view','a');
  assert.ok(await visible('#inspector'),'recorded-seat inspector is open');
  const perspective=await geometry();
  await frame(`viewport-${width}x${height}-seat.png`);
  await act('#world-view');
  if(await visible('#close-inspector')) await act('#close-inspector');
  await frame(`viewport-${width}x${height}-world.png`);
  return {overview,perspective};
 };
 const captures=[];
 for(const [width,height] of [[1280,720],[470,705]])captures.push(await measure(width,height));
 console.log(JSON.stringify({browser:await js('navigator.userAgent'),captures,network:network.length,errors},null,2));
 assert.equal(errors.length,0);assert.equal(network.length,0);
 assert.equal(captures.flatMap(x=>[x.overview,x.perspective]).every(x=>!x.horizontalOverflow),true);
}finally{
 if(ws)ws.close();
 chrome.kill();await Promise.race([once(chrome,'exit'),wait(2000)]);
 await rm(profile,{recursive:true,force:true});
}
