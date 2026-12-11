import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {mkdtemp,readFile,writeFile,rm} from 'node:fs/promises';
import {tmpdir,hostname} from 'node:os';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';
const input=resolve(process.argv[2]),out=process.argv[3];
const viewer=resolve(process.argv[4]||'study-viewer.html'), runs=Number(process.argv[5]||2);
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
 await send('Page.navigate',{url:pathToFileURL(viewer).href});
 await waitUntil("!!document.querySelector('#file')");
 const {root}=await send('DOM.getDocument');const {nodeId}=await send('DOM.querySelector',{nodeId:root.nodeId,selector:'#file'});
 await send('DOM.setFileInputFiles',{nodeId,files:[input]});
 await waitUntil(`document.querySelectorAll('#data tr').length===${runs*4}`);
 assert.match(await js("document.querySelector('#status').textContent"),/differ/);
 await js("document.querySelector('#seat').value='a';document.querySelector('#seat').dispatchEvent(new Event('change'))");
 assert.equal(await js("document.querySelectorAll('#data tr').length"),runs);
 assert.equal(await js("document.querySelector('#download').disabled"),false);
 if(out){const z=await send('Page.captureScreenshot',{format:'png',fromSurface:true});await writeFile(out,Buffer.from(z.data,'base64'));}
 // Capture the exported CSV in the page instead of saving a file, then read it back.
 await js("window.__csv=[];const make=URL.createObjectURL.bind(URL);URL.createObjectURL=b=>{b.text().then(t=>window.__csv.push(t));return make(b)};"+
          "HTMLAnchorElement.prototype.click=function(){window.__name=this.download}");
 const exported=async()=>{await js("window.__csv=[];document.querySelector('#download').click()");await waitUntil('window.__csv.length===1');
   return (await js('window.__csv[0]')).trimEnd().split('\n');};
 const header='"recording","seat","model","decision_records","menu_shown","order_recorded","from_menu","from_menu_ratio","food","population","duties","decision_source_view","order"';
 let lines=await exported();
 assert.equal(lines[0],header);assert.equal(lines.length,runs+1);assert.equal(await js('window.__name'),'founding-lines-comparison.csv');
 const doc=JSON.parse(await readFile(input,'utf8'));
 lines.slice(1).forEach((line,i)=>{const cells=line.slice(1,-1).split('","');
   assert.equal(cells[1],'A');assert.ok(cells[0].startsWith(`${i+1} · `)&&cells[0].endsWith(doc.runs[i].replay_sha256.slice(0,8)));
   assert.equal(cells[8],String(doc.runs[i].seats.a.finished_food));assert.equal(cells[9],String(doc.runs[i].seats.a.finished_population));});
 // A label that a spreadsheet would read as a formula is exported as text.
 doc.runs[0].seats.a.model_label='=SUM(1)';const risky=join(profile,'risky-label.json');await writeFile(risky,JSON.stringify(doc));
 await send('DOM.setFileInputFiles',{nodeId,files:[risky]});
 await waitUntil(`document.querySelectorAll('#data tr').length===${runs}&&document.querySelector('#data td:nth-child(3)').textContent==='=SUM(1)'`);
 lines=await exported();assert.equal(lines[1].slice(1,-1).split('","')[2],"'=SUM(1)");
 assert.deepEqual(errors,[]);assert.deepEqual(requests,[]);
 const browser=(await(await fetch('http://127.0.0.1:'+port+'/json/version')).json()).Browser;
 console.log(JSON.stringify({host:hostname(),browser,checks:['load separate runs','unmatched warning','filter to seat A','export enabled',
   'csv header, one row per run, seat A food and population match the input','formula-like label exported as text'],errors,requests}));
}finally{ws?.close();cp.kill();await delay(500);await rm(profile,{recursive:true,force:true});}
