import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {mkdtemp,readFile,writeFile,rm} from 'node:fs/promises';
import {tmpdir,hostname} from 'node:os';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';
const input=resolve(process.argv[2]),legacy=resolve(process.argv[3]),out=process.argv[4];
const profile=await mkdtemp(join(tmpdir(),'fl-archive-browser-'));
const cp=spawn('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
 ['--headless=new','--no-first-run','--disable-background-networking','--disable-sync','--remote-debugging-port=0','--remote-debugging-address=127.0.0.1','--user-data-dir='+profile,'about:blank'],{stdio:'ignore'});
const delay=ms=>new Promise(r=>setTimeout(r,ms));let ws;
try {
 let port;for(let i=0;i<100&&!port;i++){try{port=(await readFile(join(profile,'DevToolsActivePort'),'utf8')).split('\n')[0]}catch{await delay(80)}}
 const [tab]=await(await fetch('http://127.0.0.1:'+port+'/json/list')).json();
 ws=new WebSocket(tab.webSocketDebuggerUrl);
 await new Promise((yes,no)=>{ws.addEventListener('open',yes,{once:true});ws.addEventListener('error',no,{once:true})});
 const pending=new Map(), errors=[],requests=[];let id=0;
 ws.addEventListener('message',e=>{const d=JSON.parse(e.data), p=pending.get(d.id);if(p){pending.delete(d.id);d.error?p.no(d.error):p.yes(d.result);}else if(d.method==='Runtime.exceptionThrown')errors.push(d.params);else if(d.method==='Network.requestWillBeSent'&&/^https?:/.test(d.params.request.url))requests.push(d.params.request.url);});
 const send=(method,params={})=>new Promise((yes,no)=>{const i=++id;pending.set(i,{yes,no});ws.send(JSON.stringify({id:i,method,params}));});
 const js=async expression=>{const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.text);return r.result.value;};
 const waitUntil=async expr=>{for(let i=0;i<80;i++){if(await js(expr))return;await delay(40);}throw Error('Not reached: '+expr+' / '+await js("document.querySelector('#status')?.textContent"));};
 await send('Runtime.enable');await send('Network.enable');
 await send('Emulation.setDeviceMetricsOverride',{width:1280,height:720,deviceScaleFactor:1,mobile:false});
 await send('Page.navigate',{url:pathToFileURL(resolve('study-viewer.html')).href});
 await waitUntil("!!document.querySelector('#file')");
 const set=async f=>{const {root}=await send('DOM.getDocument');const {nodeId}=await send('DOM.querySelector',{nodeId:root.nodeId,selector:'#file'});
  await send('DOM.setFileInputFiles',{nodeId,files:[f]});};
 const change=(id,value)=>js(`(()=>{const e=document.getElementById(${JSON.stringify(id)});e.value=${JSON.stringify(value)};e.dispatchEvent(new Event('change'));})()`);
 const row=i=>js(`[...document.querySelectorAll('#data tr')][${i}]?.textContent`);
 const cell=(i,j)=>js(`document.querySelectorAll('#data tr')[${i}]?.cells[${j}]?.textContent`);
 await set(input);
 await waitUntil("document.querySelectorAll('#data tr').length===8");
 assert.equal(await js("document.querySelector('#source').value"),'accepted');
 assert.match(await js("document.querySelector('#status').textContent"),/differ/);
 await change('seat','a');await change('metric','expand');
 assert.equal(await js("document.querySelectorAll('#data tr').length"),2);
 assert.equal(await cell(0,3),'32');assert.equal(await cell(1,3),'0');
 assert.equal(await cell(1,5),'0');
 await change('source','automatic');
 assert.equal(await cell(0,3),'32');assert.equal(await cell(1,3),'0');
 await change('source','manual');
 assert.equal(await cell(0,3),'0');assert.equal(await cell(0,7),'—');
 assert.match(await js("document.querySelector('#units').textContent"),/not provider-verified/);
 await change('source','all');
 assert.equal(await cell(0,3),'32');assert.equal(await cell(1,3),'15');assert.equal(await cell(1,7),'—');
 assert.match(await js("document.querySelector('#units').textContent"),/fallback and inactive/);
 await set(legacy);
 await waitUntil("document.querySelector('#status').textContent.includes('Legacy report')");
 assert.equal(await js("document.querySelector('#source').value"),'all');
 assert.equal(await js("document.querySelector('#source option[value=accepted]').disabled"),true);
 assert.equal(await js("document.querySelector('#download').disabled"),false);
 await send('Emulation.setDeviceMetricsOverride',{width:470,height:705,deviceScaleFactor:1,mobile:false});await delay(150);
 assert.equal(await js("document.documentElement.scrollWidth<=innerWidth+2"),true);
 if(out){const z=await send('Page.captureScreenshot',{format:'png',fromSurface:true});await writeFile(out,Buffer.from(z.data,'base64'));}
 assert.deepEqual(errors,[]);assert.deepEqual(requests,[]);
 console.log(JSON.stringify({host:hostname(),checks:['real prior timed A 32 accepted vs authored 0','automatic and manual controls separate','all committed authored A 15, no choice ratio','legacy forced all committed','470px no page overflow','network and exceptions zero'],errors,requests}));
}finally{ws?.close();cp.kill();await delay(500);await rm(profile,{recursive:true,force:true});}
