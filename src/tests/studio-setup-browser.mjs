import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {mkdtemp,readFile,writeFile,rm} from 'node:fs/promises';
import {tmpdir,hostname} from 'node:os';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';
const out=process.argv[2];
const server=spawn('python3',['studio_setup.py','--port','0'],{stdio:['ignore','pipe','inherit']});
const base=await new Promise((yes,no)=>{server.stdout.once('data',x=>yes(x.toString().trim()));server.once('exit',n=>no(Error('Studio setup exit '+n)));});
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
 await send('Page.navigate',{url:base});
 await waitUntil("!!document.querySelector('#validate')");
 const set=async (q,v)=>js(`(()=>{let e=document.querySelector(${JSON.stringify(q)});e.value=${JSON.stringify(v)};e.dispatchEvent(new Event('change'));})()`);
 await set('#duration','90');await set('.cards .mode','manual');await set('.cards .provider','Claude');await set('.cards .model','Sonnet fixture');
 await js("document.querySelector('#validate').click()");
 await waitUntil("document.querySelector('#status').textContent.includes('98 possible windows')");
 assert.match(await js("document.querySelector('#status').textContent"),/identity self-declared/);
 assert.equal(await js("document.querySelector('#launch').hidden"),true);
 if(out){const z=await send('Page.captureScreenshot',{format:'png',fromSurface:true});await writeFile(out,Buffer.from(z.data,'base64'));}
 await set('.cards .mode','hosted');await set('.cards .provider','Gemini');await set('.cards .model','gemini-test');await set('.cards .reference','alias:gemini');
 await js("document.querySelector('#validate').click()");await waitUntil("document.querySelector('#status').textContent.includes('draft only')");
 await set('.cards .reference','sk-proj-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa');
 await js("document.querySelector('#validate').click()");await waitUntil("document.querySelector('#status').textContent.includes('invalid label')");
 assert.deepEqual(errors,[]);assert.ok(requests.every(x=>x.startsWith(base)));
 console.log(JSON.stringify({host:hostname(),checks:['90 minute setup','manual label','hosted draft only','invalid secret rejected','no enabled launch by default'],errors,nonLoopbackRequests:requests.filter(x=>!x.startsWith(base))}));
}finally{server.kill();ws?.close();cp.kill();await delay(500);await rm(profile,{recursive:true,force:true});}
