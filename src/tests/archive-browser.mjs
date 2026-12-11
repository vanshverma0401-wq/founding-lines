import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {mkdtemp,readFile,writeFile,rm} from 'node:fs/promises';
import {tmpdir,hostname} from 'node:os';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';
const dirs=process.argv.slice(2,5).map(p=>resolve(p)), out=process.argv[5];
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
 await send('Page.navigate',{url:pathToFileURL(resolve('archive-viewer.html')).href});
 await waitUntil("!!document.querySelector('#archive')");
 const set=async folder=>{const {root}=await send('DOM.getDocument');const {nodeId}=await send('DOM.querySelector',{nodeId:root.nodeId,selector:'#archive'});await send('DOM.setFileInputFiles',{nodeId,files:[folder]});};
 const seek=async n=>js(`(()=>{const e=document.querySelector('#turn');e.value=${n};e.dispatchEvent(new Event('input'));})()`);
 const timeline=async n=>waitUntil(`document.querySelector('#time').textContent.startsWith('Round ${n} /')`);
 await set(dirs[0]);await waitUntil("document.querySelector('#status').textContent.includes('Manifest indexed')");
 await seek(12);await timeline(12);assert.match(await js("document.querySelector('#status').textContent"),/verified/);
 await js("document.querySelector('#seat').value='a';document.querySelector('#seat').dispatchEvent(new Event('change'))");
 await waitUntil("document.querySelector('#data').textContent.includes('Decision-time seat observation')");
 if(out){const z=await send('Page.captureScreenshot',{format:'png',fromSurface:true});await writeFile(out,Buffer.from(z.data,'base64'));}
 await set(dirs[1]);await waitUntil("document.querySelector('#kind').textContent.startsWith('Redacted')");
 await seek(12);await timeline(12);assert.equal(await js("document.querySelector('#seat').disabled&&document.querySelector('#detail').hidden"),true);
 await set(dirs[2]);await timeline(0);await seek(1);await waitUntil("document.querySelector('#status').textContent.includes('checksum mismatch')");
 assert.deepEqual(errors,[]);assert.deepEqual(requests,[]);
 console.log(JSON.stringify({host:hostname(),tests:['exact folder opens','lazy seek verified','seat decision view','redacted seat unavailable','mutated chunk refused'],errors,requests}));
}finally{ws?.close();cp.kill();await delay(500);await rm(profile,{recursive:true,force:true});}
