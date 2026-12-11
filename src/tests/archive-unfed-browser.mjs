// The archive viewer can find the rounds and towns where meals went unserved.
// usage, from the source root: env PYTHONPATH="$PWD:$PWD/.." node tests/archive-unfed-browser.mjs [receipt.json]
// It writes three small archives from shipped scripted replays into a temporary folder, opens
// archive-viewer.html as a direct file in headless Chrome, and removes the folder. No server, no network.
import assert from 'node:assert/strict';
import {spawn,execFileSync} from 'node:child_process';
import {mkdtemp,readFile,writeFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';
const out=process.argv[2];
const work=await mkdtemp(join(tmpdir(),'fl-unfed-'));
const SHORT='replays/scripted-watershed-rights.json',FED='replays/scripted-completion.json';
execFileSync('python3',['-c',`
import json,sys
from pathlib import Path
import replay_archive as r
w=Path(sys.argv[1])
short=json.loads(Path(sys.argv[2]).read_text()); fed=json.loads(Path(sys.argv[3]).read_text())
r.write(short,w/'short'); r.write(fed,w/'fed'); r.write(short,w/'spectator',public=True)
`,work,SHORT,FED],{stdio:'inherit'});
const replay=JSON.parse(await readFile(SHORT,'utf8'));
const expected=replay.turns.flatMap(t=>t.events.filter(e=>e.kind==='meals'&&e.unfed>0).map(e=>({round:t.turn,seat:e.seat,unfed:e.unfed,tile:e.tile,text:e.text})));
assert.ok(expected.length>=10,'the fixture replay must contain meal shortfalls');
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
 const outcomesSearch=async (filter,q='')=>{await change('search-scope','outcomes');await change('outcome-filter',filter);await change('event-query',q,'input');
  assert.equal(await js("document.querySelector('#search-go').disabled"),false);
  await js("document.querySelector('#search-go').click()");await waitUntil("document.querySelector('#search-cancel').hidden&&!/Verifying/.test(document.querySelector('#event-count').textContent)",1200);
  return js("document.querySelector('#event-count').textContent");};
 const hits=()=>js("[...document.querySelectorAll('#events button')].map(b=>({round:Number(b.dataset.round),label:b.firstChild.textContent,detail:b.querySelector('small').textContent}))");
 const table=()=>js("(()=>{const t=document.querySelector('#compare-data table');if(!t)return null;return {head:[...t.tHead.rows[0].cells].map(c=>c.textContent),rows:[...t.tBodies[0].rows].map(r=>({name:r.cells[0].textContent,last:r.cells[r.cells.length-1].textContent,short:r.cells[r.cells.length-1].classList.contains('unfed')}))};})()");

 // 1. A private exact archive with shortfalls: the filter lists every short meals record and nothing else.
 await load('short');
 assert.deepEqual(await js("[...document.querySelector('#outcome-filter').options].map(o=>[o.value,o.textContent])"),
  [['','All outcome types'],['unavailable','Denied or failed'],['completed','Completed or received'],['progress','Work or delay'],['unfed','Meals went unserved']]);
 assert.equal(await outcomesSearch('unfed'),expected.length+' matching outcomes');
 const listed=await hits();
 assert.deepEqual(listed.map(h=>h.round),expected.map(e=>e.round));
 listed.forEach((h,i)=>{const e=expected[i];assert.equal(h.label,'Household meals');
  for(const part of ['Round '+e.round,'After resolution',e.tile,e.text,e.unfed+' unserved this round'])assert.ok(h.detail.includes(part),h.detail+' lacks '+part);});
 // 2. Choosing a hit goes to its round and selects the town's meals record.
 const first=expected[0];
 await js("document.querySelector('#events button').click()");
 await waitUntil(`document.querySelector('#time').textContent.startsWith('Round ${first.round} /')&&document.querySelector('#events [aria-current=true]')!==null`);
 assert.ok((await js("document.querySelector('#selection').textContent")).includes(first.text));
 // 3. The stock table for that round names the towns that went short, with the engine's running total.
 const names=replay.seats;
 const checkTable=async n=>{
  if(await js("Number(document.querySelector('#turn').value)")!==n)await seek(n);
  await js("document.querySelector('#round-compare').open=true");
  const frame=replay.turns[n-1],t=await table();
  assert.deepEqual(t.head,['Settlement','Food','Timber','Workers','Unserved meals']);
  for(const [seat,v] of Object.entries(frame.after.seats)){
   const now=expected.filter(e=>e.round===n&&e.seat===seat).reduce((k,e)=>k+e.unfed,0),row=t.rows.find(r=>r.name===names[seat].name);
   assert.ok(row,'no row for '+seat);assert.equal(row.last,now+'(total '+v.unfed_total+')','round '+n+' seat '+seat);assert.equal(row.short,now>0);
  }
  return t;
 };
 const t=await checkTable(first.round);
 assert.ok(t.rows.some(r=>r.short)&&t.rows.some(r=>!r.short));
 // A later round where a town's running total is larger than what it went without that round,
 // so the column must show this round's shortfall and not the total.
 const later=replay.turns.find(f=>f.turn>first.round&&Object.entries(f.after.seats).some(([seat,v])=>v.unfed_total>0&&
  v.unfed_total!==expected.filter(e=>e.round===f.turn&&e.seat===seat).reduce((k,e)=>k+e.unfed,0)));
 assert.ok(later,'the fixture needs a round where a running total differs from that round');
 await checkTable(later.turn);
 // 4. The filter narrows with a typed word, and the other filters never list a short meals record as something else.
 const home=first.tile,atHome=expected.filter(e=>e.tile===home).length;
 assert.equal(await outcomesSearch('unfed',home.toLowerCase()),atHome+' matching outcomes');
 assert.equal(await outcomesSearch('','unserved this round'),expected.length+' matching outcomes');
 for(const other of ['unavailable','completed','progress']){await outcomesSearch(other,'meals');assert.equal((await hits()).filter(h=>h.label==='Household meals').length,0,other);}
 // 5. A seat's view lists only that seat's own short meals, and only where the archive holds its observation.
 const seat=first.seat,own=expected.filter(e=>e.seat===seat&&replay.turns[e.round-1].observations?.[seat]).length;
 await change('seat',seat);
 const seatLabel=await outcomesSearch('unfed');
 assert.equal(seatLabel,own?own+' matching outcomes':'No matching outcomes in this run.');
 assert.ok(own<expected.length);
 await change('seat','');
 // 6. It fits at both widths with the table open.
 await checkTable(first.round);
 for(const [w,h] of [[1280,800],[470,760]]){await size(w,h);await delay(120);assert.equal(await js("document.documentElement.scrollWidth<=innerWidth"),true,'overflow at '+w);}
 await size(1280,800);
 // 7. A run with no shortfall says so, and its table shows zeros without a mark.
 await load('fed');
 assert.equal(await outcomesSearch('unfed'),'No matching outcomes in this run.');
 await seek(3);
 const calm=await table();assert.equal(calm.head[4],'Unserved meals');assert.ok(calm.rows.length===4&&calm.rows.every(r=>r.last==='0(total 0)'&&!r.short));
 // 8. A spectator copy has no outcome records, so the filter is off there as before.
 await load('spectator');
 await change('search-scope','outcomes');
 assert.equal(await js("document.querySelector('#outcome-filter').disabled"),true);
 assert.equal(await js("document.querySelector('#event-count').textContent"),'Outcome records are unavailable in a map-only archive.');
 assert.equal(await js("document.querySelector('#round-compare').hidden"),true);
 assert.deepEqual(errors,[]);assert.deepEqual(requests,[]);
 const receipt={shortMealRecordsListed:expected.length,choosingAHitOpensItsRound:true,stockTableNamesShortTowns:true,laterRoundChecked:later.turn,narrowsWithATypedWord:true,
  seatViewListsOnlyItsOwn:own,fitsAt1280And470:true,fedRunSaysNone:true,spectatorCopyUnchanged:true,consoleExceptions:errors.length,nonFileRequests:requests.length};
 if(out)await writeFile(out,JSON.stringify(receipt,null,2)+'\n');
 console.log(JSON.stringify(receipt));
}finally{
 try{ws?.close()}catch{}
 chrome.kill();await delay(200);
 await rm(work,{recursive:true,force:true});
}
