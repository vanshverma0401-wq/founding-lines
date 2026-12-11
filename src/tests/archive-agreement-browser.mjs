// The archive viewer can follow one agreement through every recorded step, counter-offers included.
// usage, from the source root: env PYTHONPATH="$PWD:$PWD/.." node tests/archive-agreement-browser.mjs [receipt.json]
// It writes small archives from three shipped scripted replays into a temporary folder, opens
// archive-viewer.html as a direct file in headless Chrome, and removes the folder. No server, no network.
import assert from 'node:assert/strict';
import {spawn,execFileSync} from 'node:child_process';
import {mkdtemp,readFile,writeFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';
const out=process.argv[2];
const work=await mkdtemp(join(tmpdir(),'fl-agreement-'));
const FIX={politics:'replays/scripted-politics.json',covenant:'replays/scripted-covenant-terms.json',accords:'replays/scripted-accords.json'};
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
// Expected steps, worked out from the replay itself: events joined to the chosen id through shared ids,
// limited to what the view may read (a seat: events addressed to it, in rounds that hold its observation).
const KEYS=['agreement','covenant','accord','note','petition','responds_to'];
const ids=e=>KEYS.map(k=>e[k]).filter(x=>typeof x==='string'&&x);
const readableBy=(e,seat)=>!seat||(e.kind==='note_sent'&&e.seat!==seat?false:Array.isArray(e.private_to)&&e.private_to.includes(seat));
function chain(replay,start,seat=''){
 const rows=[];for(const t of replay.turns){if(seat&&!t.observations?.[seat])continue;for(const e of t.events)if(ids(e).length&&readableBy(e,seat))rows.push({...e,round:t.turn});}
 const set=new Set([start]);let grew=true;
 while(grew){grew=false;for(const e of rows)if(ids(e).some(x=>set.has(x)))for(const x of ids(e))if(!set.has(x)){set.add(x);grew=true;}}
 return rows.filter(e=>ids(e).some(x=>set.has(x)));
}
const find=(replay,kind,pred=()=>true)=>{for(const t of replay.turns)for(const e of t.events){const x={...e,round:t.turn};if(e.kind===kind&&pred(x))return x;}throw Error('no '+kind);};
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
 const settled="document.querySelector('#search-cancel').hidden&&!/Verifying/.test(document.querySelector('#event-count').textContent)";
 const hits=()=>js("[...document.querySelectorAll('#events button')].map(b=>({id:b.dataset.eventId,round:Number(b.dataset.round),detail:b.querySelector('small').textContent}))");
 const followHidden=()=>js("document.querySelector('#follow-thread').hidden");
 // The observer picks an event from the round's own list, then follows it.
 const pickInRound=async (n,eventId)=>{await change('search-scope','round');await change('event-query','','input');await seek(n);
  await js(`document.querySelector('#events button[data-event-id=${JSON.stringify(eventId)}]').click()`);
  await waitUntil(`document.querySelector('#events [aria-current=true]')?.dataset.eventId===${JSON.stringify(eventId)}`);};
 const follow=async ()=>{assert.equal(await followHidden(),false,'follow control hidden');await js("document.querySelector('#follow-thread').click()");await waitUntil(settled,1200);return js("document.querySelector('#event-count').textContent");};
 const typed=async (scope,q)=>{await change('search-scope',scope);await change('outcome-filter','');await change('event-query',q,'input');await js("document.querySelector('#search-go').click()");await waitUntil(settled,1200);return js("document.querySelector('#event-count').textContent");};
 const expectSteps=async (label,want)=>{
  assert.equal(label,want.length?want.length+' matching steps of this agreement':'No matching steps of this agreement in this run.');
  const got=await hits();assert.deepEqual(got.map(h=>h.id),want.map(e=>e.id));assert.deepEqual(got.map(h=>h.round),want.map(e=>e.round));return got;};
 const receipt={};

 // 1. Charter terms: a proposal, a counter-offer under a new id, acceptance, one paid installment, a breach.
 const P=replays.politics,accepted=find(P,'terms_accepted'),proposal=find(P,'terms_proposed'),later=find(P,'terms_proposed',e=>e.round>accepted.round);
 const terms=chain(P,accepted.agreement);
 assert.deepEqual(terms.map(e=>e.kind),['terms_proposed','terms_countered','terms_accepted','terms_duty_fulfilled','terms_duty_breached']);
 await load('politics');
 await pickInRound(accepted.round,accepted.id);
 let got=await expectSteps(await follow(),terms);
 const counter=terms[1];assert.ok(got[1].detail.includes(counter.agreement+' answers '+counter.responds_to),got[1].detail);
 assert.ok(!got.some(h=>h.id===later.id),'a later, separate proposal joined the thread');
 // The same thread from its first step, and a later separate agreement on its own.
 await pickInRound(proposal.round,proposal.id);await expectSteps(await follow(),terms);
 const peace=chain(P,later.agreement);assert.ok(peace.length>=2&&peace.every(e=>!terms.some(x=>x.id===e.id)));
 await pickInRound(later.round,later.id);await expectSteps(await follow(),peace);
 // Choosing a step goes to its round.
 await js("document.querySelectorAll('#events button')[1].click()");await waitUntil(`document.querySelector('#time').textContent.startsWith('Round ${peace[1].round} /')`);
 receipt.termsThread=terms.length;receipt.peaceThread=peace.length;
 // An event with no agreement offers no control.
 const contest=find(P,'contested');await pickInRound(contest.round,contest.id);assert.equal(await followHidden(),true);
 // 2. Seat views read only what was addressed to them.
 await change('seat',counter.target_seat);
 assert.equal(await followHidden(),true,'a seat change clears the selection');
 const forParty=chain(P,accepted.agreement,counter.target_seat);assert.equal(forParty.length,terms.length);
 await typed('outcomes',counter.agreement);
 await js(`document.querySelector('#events button[data-event-id=${JSON.stringify(accepted.id)}]').click()`);
 await waitUntil(`document.querySelector('#time').textContent.startsWith('Round ${accepted.round} /')&&!document.querySelector('#follow-thread').hidden`);
 await expectSteps(await follow(),forParty);
 const outsider=['a','b','c','d'].find(s=>!accepted.private_to.includes(s));
 await change('seat',outsider);
 await expectSteps(await typed('outcomes','agreement:'+accepted.agreement),chain(P,accepted.agreement,outsider));
 assert.equal(chain(P,accepted.agreement,outsider).length,0);
 await change('seat','');
 receipt.partySeesWholeThread=forParty.length;receipt.outsiderSeesNone=true;
 // 3. A covenant and a note are separate threads; a note's sender-only record stays with the sender.
 const C=replays.covenant,cov=find(C,'covenant_accepted'),arrived=find(C,'note_arrived');
 await load('covenant');
 await pickInRound(cov.round,cov.id);const covenant=chain(C,cov.covenant);await expectSteps(await follow(),covenant);
 assert.ok(covenant.length>=4&&covenant.every(e=>e.covenant===cov.covenant));
 await pickInRound(arrived.round,arrived.id);await expectSteps(await follow(),chain(C,arrived.note));
 const receiver=arrived.private_to.find(s=>s!==find(C,'note_sent').seat);
 await change('seat',receiver);
 const forReceiver=chain(C,arrived.note,receiver);assert.ok(forReceiver.length<chain(C,arrived.note).length,'the receiver should not read the sender-only record');
 await expectSteps(await typed('outcomes','agreement:'+arrived.note),forReceiver);
 await change('seat','');
 // A typed id without the prefix finds the same records through the ordinary search.
 assert.equal(await typed('whole',cov.covenant),covenant.length+' matching events');
 receipt.covenantThread=covenant.length;receipt.noteThreadForReceiver=forReceiver.length;
 // 4. A three-member accord with a petition joins through the accord id; a non-member sees nothing.
 const A=replays.accords,proposed=find(A,'accord_proposed');
 await load('accords');
 await pickInRound(proposed.round,proposed.id);const accord=chain(A,proposed.accord);await expectSteps(await follow(),accord);
 assert.ok(accord.some(e=>e.petition)&&accord.length>=8);
 const nonMember=['a','b','c','d'].find(s=>!proposed.private_to.includes(s)),member=proposed.private_to.find(s=>s!==proposed.seat);
 await change('seat',nonMember);await expectSteps(await typed('outcomes','agreement:'+proposed.accord),[]);
 await change('seat',member);await expectSteps(await typed('outcomes','agreement:'+proposed.accord),chain(A,proposed.accord,member));
 await change('seat','');
 receipt.accordThread=accord.length;
 // 5. It fits at both widths with a thread listed.
 await pickInRound(proposed.round,proposed.id);await follow();
 for(const [w,h] of [[1280,800],[470,760]]){await size(w,h);await delay(120);assert.equal(await js("document.documentElement.scrollWidth<=innerWidth"),true,'overflow at '+w);}
 await size(1280,800);
 // 6. A spectator copy keeps no agreement ids and offers no control.
 await load('spectator');await change('search-scope','round');
 await seek(contest.round);
 const first=await js("document.querySelector('#events button')?.dataset.eventId||null");assert.ok(first,'no public event to pick');
 await js("document.querySelector('#events button').click()");await delay(150);assert.equal(await followHidden(),true);
 assert.equal(await typed('whole','agreement:'+accepted.agreement),'No matching steps of this agreement in this run.');
 assert.deepEqual(errors,[]);assert.deepEqual(requests,[]);
 Object.assign(receipt,{fitsAt1280And470:true,spectatorCopyOffersNone:true,consoleExceptions:errors.length,nonFileRequests:requests.length});
 if(out)await writeFile(out,JSON.stringify(receipt,null,2)+'\n');
 console.log(JSON.stringify(receipt));
}finally{
 try{ws?.close()}catch{}
 chrome.kill();await delay(200);
 await rm(work,{recursive:true,force:true});
}
