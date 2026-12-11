import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdtemp, readFile, rm, writeFile, mkdir } from 'node:fs/promises';
import { tmpdir,hostname } from 'node:os';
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
 await send('Runtime.enable');await send('Network.enable');
 await send('Emulation.setDeviceMetricsOverride',{width:1280,height:720,deviceScaleFactor:1,mobile:false});
 await send('Page.navigate',{url:pathToFileURL(target).href});
 for(let i=0;i<50&&!(await js("!!document.querySelector('#run')?.options.length"));i++)await wait(100);
 const datasets=await js(`replays.map(r=>({version:r.schema_version,mode:r.mode,title:r.title,jurisdiction:r.scenario?.jurisdiction,mobility:r.scenario?.mobility,welfare:r.scenario?.welfare,arbitration:r.scenario?.arbitration,habitat:r.scenario?.habitat,migration:r.scenario?.migration,barter:r.scenario?.contract_terms,covenant:r.scenario?.covenant_terms,heritage:r.scenario?.heritage,earth:r.scenario?.earthly_geography,vital:r.scenario?.vital_records,infra:r.scenario?.infrastructure,price:r.scenario?.price_shocks,transport:r.scenario?.transport,cultureFinance:r.scenario?.culture&&r.scenario?.finance,institutions:r.scenario?.institutions,accords:r.scenario?.accords,recovery:r.scenario?.recovery,advanced:r.scenario?.ecology&&r.scenario?.market,diplomacy:!!r.scenario?.diplomacy,colonies:r.turns.some(t=>t.events?.some?.(e=>e.kind==='colony_founded')),civic:r.turns.some(t=>t.after.civic&&Object.keys(t.after.civic.cargo||{}).length),field:r.turns.some(t=>Object.keys(t.after.fields||{}).length),units:r.turns.some(t=>Object.keys(t.after.units||{}).length), signatures:r.turns.flatMap(t=>(Array.isArray(t.events)?t.events:[]).map(e=>({turn:t.turn,kind:e.kind,seat:e.seat,id:e.id,food:e.terms?.food,other:e.terms?.timber??e.terms?.turns})))}))`);
 // Every authored smoke chooses its scenario by observable behavior, not
 // a flag that may also be present in a model-run or an alternate fixture.
 const seenEvent=(r,kind,turn,seat,food,other)=>!!r.signatures.some(e=>e.kind===kind
  &&(turn===undefined||e.turn===turn)&&(seat===undefined||e.seat===seat)
  &&(food===undefined||e.food===food)&&(other===undefined||e.other===other));
 const authored=(r,...events)=>r.mode==='scripted'&&events.every(e=>seenEvent(r,...(Array.isArray(e)?e:[e])));
 const fullFamilies={
  institutions:[['council_vote',4,'a'],['council_program_delivered',5,'a'],['era_advanced',11,'d'],['era_advanced',17,'d']],
  accords:[['accord_relief_granted',11,'c']],
  recovery:[['recovery_pact_ratified',11,'a'],['civic_services_reopened',12,'c']],
  welfare:[['garden_tended',2,'a'],['garden_harvested',3,'a'],['variety_spoiled',7,'b']],
  mobility:[['tuition_granted',2,'a'],['apprenticeship_worked',4,'a'],['apprenticeship_completed',5,'a'],['cooperative_approved',7,'a']],
  jurisdiction:[['title_registered',5,'a'],['appeal_transferred',9,'a']],
 };
 const societyFixture=r=>r.diplomacy&&authored(r,'colony_worked','colony_founded',['note_sent',7,'c'],['note_arrived',8,'a'])
    &&r.signatures.some(e=>e.id==='evt-007-006'&&e.kind==='note_sent');
 if(output){
  const liveIndex=datasets.findIndex(r=>r.mode==='local-models'&&r.version>=3&&seenEvent(r,'field_planted'));
  if(liveIndex>=0){
   await change('#run',String(liveIndex));await act('#world-view');await change('#seek','0','input');
   await frame('21-live-model-opening.png');
   const active=datasets[liveIndex].signatures.find(e=>e.kind==='field_planted');
   await change('#seek',String(active.turn),'input');await change('#seat-view',active.seat);
   assert.match(await txt('#decision-source'),/Recorded policy output/);
   await frame('22-live-model-decision.png');await act('#world-view');
  }
 }
 const index=datasets.findIndex(r=>r.version>=3&&r.field&&r.units&&authored(r,'field_planted','field_harvested','group_moved','group_trained'));
 assert.ok(index>=0,'expected a scripted schema-3 farm and unit replay');
 await change('#run',String(index));
 let world=await js(`replays[${index}]`);
 assert.equal(await visible('#map'),true);
 await change('#seek','0','input');await frame('01-foundings.png');
 const findTurn=(predicate)=>world.turns.find(t=>predicate(t.events,t.after));
 const fieldTurn=findTurn(es=>es.some(e=>e.kind==='field_planted'));
 assert.ok(fieldTurn,'planted field exists at an evidenced turn');
 let e=fieldTurn.events.find(e=>e.kind==='field_planted');
 let field=Object.values(fieldTurn.after.fields).find(f=>f.id===e.field||f.tile===e.tile&&f.seat===e.seat);
 assert.ok(field);
 await change('#seek',String(fieldTurn.turn),'input');
 assert.ok(await visible(`#event-strip [data-event-id="${e.id}"]`),'planted event marker visible');
 await act(`#event-strip [data-event-id="${e.id}"]`);
 assert.match(await txt('#selected-event'),/plant/i);
 assert.match(await txt('#entity-detail'),/status/i);
 assert.match(await txt('#entity-table'),/planted/i);
 await act('#close-inspector');
 const motionXY=async(id,offsetX=0,offsetY=0)=>{
    const tile=world.tiles.find(x=>x.id===id);assert.ok(tile,'recorded map tile exists');
    return await js(`(()=>{const m=document.querySelector('#map'),r=m.getBoundingClientRect(),f=Number(m.dataset.zoom);return [r.x+Number(m.dataset.panX)+f*(${(tile.x+.5)*64+offsetX}),r.y+Number(m.dataset.panY)+f*(${(tile.y+.5)*51+offsetY})]})()`)
 };
 await pointerClick(...await motionXY(field.tile));
 assert.match(await txt('#entity-title'),/field/i,'canvas click inspects actual field');
 assert.match(await txt('#entity-table'),/water/i);await frame('02-field-planted.png');
 const harvest=findTurn(es=>es.some(e=>e.kind==='field_harvested'));
 if(harvest){
    e=harvest.events.find(e=>e.kind==='field_harvested');
    await change('#seek',String(harvest.turn),'input');await act(`#event-strip [data-event-id="${e.id}"]`);assert.match(await txt('#selected-event'),/harvest/i);
    await frame('03-field-harvest.png');
 }
 const unitMove=findTurn(es=>es.some(e=>e.kind==='group_moved'));
 assert.ok(unitMove,'committed group movement recorded');
 e=unitMove.events.find(e=>e.kind==='group_moved');
 await change('#seek',String(unitMove.turn),'input');await change('#map-layer','forces');
 await act(`#event-strip [data-event-id="${e.id}"]`);assert.match(await txt('#selected-event'),/mov/i);
 assert.match(await txt('#entity-table'),/member/i);assert.match(await txt('#entity-table'),/provision/i);
 await frame('04-group-movement.png');
 const targetState=Object.values(unitMove.after.units).find(x=>x.id===e.unit);
 assert.ok(targetState);await act('#close-inspector');
 await pointerClick(...await motionXY(targetState.tile,17,-12));assert.match(await txt('#entity-title'),/group/i);
 const groupSeat=targetState.seat;
 await change('#seat-view',groupSeat);
 assert.equal(await js("document.querySelector('#map').dataset.view"),groupSeat);
 assert.match(await txt('#visibility'),/unknown tiles/i);
 const choices=await js("Array.from(document.querySelector('#entity-select').options).slice(1).map(x=>x.value)");
 const seen=unitMove.observations[groupSeat];
 assert.deepEqual(choices.sort(),[seen.fields,seen.units,seen.water_sources,seen.diplomacy?.scouts,seen.civic?.projects,seen.civic?.roads,seen.civic?.cargo].flatMap(k=>Object.values(k||{}).map(x=>x.id)).sort());
 assert.match(await txt('#resource'),/Unknown/);
 await frame('05-same-turn-model-view.png');
 const civicIndex=datasets.findIndex(r=>r.version>=3&&r.civic&&authored(r,'road_queued','cargo_progress','cargo_failed','cargo_delivered'));
 if(civicIndex>=0){
   await change('#run',String(civicIndex));await change('#map-layer','economy');
   world=await js(`replays[${civicIndex}]`);
   const queued=findTurn(es=>es.some(e=>e.kind==='road_queued'));
   e=queued.events.find(e=>e.kind==='road_queued');
   await change('#seek',String(queued.turn),'input');await act(`#event-strip [data-event-id="${e.id}"]`);
   assert.match(await txt('#entity-table'),/condition[\s\S]*queued/i);assert.match(await txt('#entity-table'),/timber reserved/i);
   await frame('06-road-queued.png');
   const traveling=world.turns.find(t=>t.events.some(e=>e.kind==='cargo_progress'));
   assert.ok(traveling,'cargo movement recorded');
   e=traveling.events.find(e=>e.kind==='cargo_progress');
   await change('#seek',String(traveling.turn),'input');await act(`#event-strip [data-event-id="${e.id}"]`);
   assert.match(await txt('#entity-table'),/traveling/i);assert.match(await txt('#entity-table'),/food position/i);
   await frame('07-cargo-in-transit.png');
   const failed=findTurn(es=>es.some(e=>e.kind==='cargo_failed'));
   e=failed.events.find(e=>e.kind==='cargo_failed');
   await change('#seek',String(failed.turn),'input');await act(`#event-strip [data-event-id="${e.id}"]`);
   assert.match(await txt('#selected-event'),/returned/i);assert.match(await txt('#entity-table'),/failed/i);
   await frame('08-cargo-disrupted.png');
   const delivered=findTurn(es=>es.some(e=>e.kind==='cargo_delivered'));
   e=delivered.events.find(e=>e.kind==='cargo_delivered');
   await change('#seek',String(delivered.turn),'input');await act(`#event-strip [data-event-id="${e.id}"]`);
   assert.match(await txt('#entity-table'),/delivered/i);assert.match(await txt('#selected-event'),/credited once/i);
   await frame('09-cargo-delivered.png');
   const cargo=delivered.after.civic.cargo[e.cargo], outsider=['a','b','c','d'].find(id=>![cargo.seller,cargo.buyer].includes(id));
   await change('#seat-view',outsider);
   assert.equal(await js(`Array.from(document.querySelector('#entity-select').options).some(x=>x.value===${JSON.stringify(e.cargo)})`),false);
   assert.doesNotMatch(await txt('#event-strip'),/Cargo delivered/);
 }
 const societyIndex=datasets.findIndex(societyFixture);
 if(societyIndex>=0){
   await change('#run',String(societyIndex));await change('#map-layer','world');
   world=await js(`replays[${societyIndex}]`);
   const worked=findTurn(es=>es.some(e=>e.kind==='colony_worked'));
   const town=findTurn(es=>es.some(e=>e.kind==='colony_founded'));
   e=worked.events.find(e=>e.kind==='colony_worked');
   await change('#seek',String(worked.turn),'input');await act(`#event-strip [data-event-id="${e.id}"]`);
   assert.match(await txt('#entity-table'),/queued/i);assert.match(await txt('#entity-table'),/1 \/ 2/);
   await frame('10-outpost-before.png');
   const zoom=await js("document.querySelector('#map').dataset.zoom");
   e=town.events.find(e=>e.kind==='colony_founded');
   await change('#seek',String(town.turn),'input');await act(`#event-strip [data-event-id="${e.id}"]`);
   assert.equal(await js("document.querySelector('#map').dataset.zoom"),zoom);
   assert.match(await txt('#entity-table'),/queued → inhabited/i);
   assert.match(await txt('#entity-table'),/Residents3/);
   assert.match(await txt('#entity-table'),/Shelter4/);
   assert.match(await txt('#entity-table'),/Stability1/);
   await frame('11-outpost-after.png');
   const arrived=findTurn(es=>es.some(e=>e.kind==='note_arrived'));
   const sent=findTurn(es=>es.some(e=>e.kind==='note_sent'));
   const who=arrived.events.find(e=>e.kind==='note_arrived'), note=arrived.after.diplomacy.mail[who.note], outsider=['a','b','c','d'].find(x=>x!==note.from&&x!==note.to);
   for(const [when,seat,allowed] of [[sent.turn,note.to,false],[arrived.turn,outsider,false],[arrived.turn,note.to,true],[arrived.turn,note.from,true]]){
     await change('#seek',String(when),'input');await change('#seat-view',seat);
     assert.equal((await txt('#diplomacy-list')).includes(note.body),allowed,`notes UI for ${seat} at turn ${when}`);
     assert.equal(Object.hasOwn(JSON.parse(await txt('#exact')).observation.diplomacy.mail,note.id),allowed,`exact evidence for ${seat} at ${when}`);
   }
   await change('#seek',String(arrived.turn),'input');await change('#seat-view',outsider);
   assert.equal(await js(`Array.from(document.querySelectorAll('#event-strip button')).some(x=>x.dataset.eventId===${JSON.stringify(who.id)})`),false);
 }
 const advancedIndex=datasets.findIndex(r=>r.advanced&&authored(r,'watershed_harvest','market_filled')&&r.signatures.some(e=>e.kind==='watershed_harvest'&&seenEvent(r,'field_harvested',e.turn)));
 if(advancedIndex>=0){
   await change('#run',String(advancedIndex));await change('#map-layer','economy');
   world=await js(`replays[${advancedIndex}]`);
   const drought=findTurn(es=>es.some(e=>e.kind==='watershed_harvest'));
   e=drought.events.find(e=>e.kind==='field_harvested');
   await change('#seek',String(drought.turn),'input');await act(`#event-strip [data-event-id="${e.id}"]`);
   assert.match(await txt('#entity-table'),/Soil fertility/i);
   assert.match(await txt('#ecosystem-details'),/Water: basin/i);
   await frame('12-watershed-drought.png');
   const sale=findTurn(es=>es.some(e=>e.kind==='market_filled'));
   e=sale.events.find(e=>e.kind==='market_filled');
   await change('#seek',String(sale.turn),'input');await act(`#event-strip [data-event-id="${e.id}"]`);
   assert.match(await txt('#market-details'),/Public levy: 1/);
   assert.match(await txt('#selected-event'),/sold at/i);
   await change('#seat-view','a');assert.match(await txt('#market-details'),/Workshop:/);
   assert.match(await txt('#resource'),/Unknown/);
 }
 const governanceChecks=[];
 for(const feature of ['institutions','accords','recovery']){
   const ix=datasets.findIndex(d=>d[feature]&&authored(d,...fullFamilies[feature]));if(ix<0)continue;
   await change('#run',String(ix));await change('#seat-view','a');
   const turn=async(n)=>change('#seek',String(n),'input');
   if(feature==='institutions'){
     await turn(5);assert.match(await txt('#institutions-list'),/14 of 14/);
     assert.doesNotMatch(await txt('#institutions-list'),/shelter 8 → 9/);
     await turn(6);assert.match(await txt('#institutions-list'),/shelter 8 → 9/);
     await change('#seat-view','d');await turn(12);assert.match(await txt('#institutions-list'),/Era: scholastic/);
     await turn(18);assert.match(await txt('#institutions-list'),/Era: networked/);
     governanceChecks.push('council delivery timing, resident cohorts and era progression');
   }else if(feature==='accords'){
     await turn(11);assert.match(await txt('#accords-list'),/pending/);
     await turn(12);assert.match(await txt('#accords-list'),/granted/);
     await change('#seat-view','d');assert.doesNotMatch(await txt('#accords-list'),/accord-007-abc|granted/);
     assert.doesNotMatch(await txt('#exact'),/petition-010-c/);
     governanceChecks.push('member-only shared reserve and approval chronology');
   }else{
     await turn(10);assert.match(await txt('#recovery-list'),/Local administration: inactive/);
     await turn(13);assert.match(await txt('#recovery-list'),/reopened/);
     assert.match(await txt('#recovery-list'),/ratified turn 11/);
     await act('[data-recovery-site]');assert.match(await txt('#entity-table'),/Territorial owner/);
     await change('#seat-view','b');assert.doesNotMatch(await txt('#recovery-list'),/t-06-06|ratified/);
     governanceChecks.push('territory, inactive administration, ratification and reopening with POV isolation');
   }
 }
 const cf=datasets.findIndex(d=>d.cultureFinance&&authored(d,['practice_archived',1,'a'],['practice_dispatched',4,'a'],['practice_delivered',6,'a'],['practice_studied',7,'c'],['credit_freeze',3],['credit_defaulted',5,'c']));
 if(cf>=0){
   await change('#run',String(cf));
   const seat=async(s)=>change('#seat-view',s), turn=async(n)=>change('#seek',String(n),'input');
   await seat('a');await turn(2);assert.match(await txt('#culture-list'),/Archived: Ridge Marking · revision 1/);
   await seat('c');await turn(5);assert.doesNotMatch(await txt('#culture-list'),/Addressed copy|Ridge Marking/);
   await seat('a');assert.match(await txt('#culture-list'),/in transit/);
   await seat('c');await turn(7);assert.match(await txt('#culture-list'),/delivered turn 6/);
   assert.doesNotMatch(await txt('#culture-list'),/Studied:/);
   await turn(8);assert.match(await txt('#culture-list'),/Studied: Ridge Marking/);assert.match(await txt('#culture-list'),/local identity identity-c-hearth/);
   await seat('d');assert.doesNotMatch(await txt('#culture-list'),/Ridge Marking|practice-x-a-c/);
   await turn(3);assert.match(await txt('#finance-public'),/Public freeze: no new credit/);
   assert.doesNotMatch(await txt('#finance-loans'),/Due turn|Principal/);
   await seat('c');assert.match(await txt('#finance-loans'),/Due turn/);
   await turn(7);assert.match(await txt('#finance-loans'),/defaulted/);
   await seat('b');assert.match(await txt('#finance-loans'),/repaid/);assert.doesNotMatch(await txt('#finance-loans'),/defaulted/);
   governanceChecks.push('private archive, delivery chronology, identity separation, public freeze and borrower-only terms');
 }
 const ts=datasets.findIndex(d=>d.transport&&!d.earth&&authored(d,['port_queued',5],['port_opened',7],['freight_held',11],['freight_delivered',15]));
 if(ts>=0){
   await change('#run',String(ts));await change('#map-layer','economy');
   const run=await js(`replays[${ts}]`);
   const event=async(kind,n)=>{const e=run.turns[n-1].events.find(e=>e.kind===kind);await change('#seek',String(n),'input');await act(`#event-strip [data-event-id="${e.id}"]`);};
   await event('port_queued',5);assert.match(await txt('#entity-table'),/0 \/ 2/);
   await frame('13-port-queued.png');
   await event('port_opened',7);assert.match(await txt('#entity-table'),/Opening turn7/);
   await frame('14-port-open.png');
   await event('freight_held',11);assert.match(await txt('#entity-table'),/traveling → held/);
   assert.match(await txt('#transport-list'),/Public closure: sea:/);
   await frame('15-shipment-held.png');
   await event('freight_delivered',15);assert.match(await txt('#transport-list'),/booked on arrival turn 15/);
   await frame('16-shipment-delivered.png');
   await change('#seat-view','c');await change('#seek','11','input');
   assert.match(await txt('#transport-list'),/Public closure: sea:/);assert.match(await txt('#transport-list'),/Port open/);
   assert.doesNotMatch(await txt('#transport-list'),/freight-008-a|in transit|booked on arrival/);
   assert.doesNotMatch(await txt('#event-strip'),/Shipment held/);
   await change('#seat-view','a');await change('#seek','12','input');
   assert.match(await txt('#transport-list'),/held/);
   governanceChecks.push('paid ports, physical freight and closure, booked delivery, public channel and participant-only evidence');
 }
 for(const type of ['welfare','mobility','jurisdiction']){
   const arr=datasets.map((d,i)=>[d,i]).filter(([d])=>d[type]&&authored(d,...fullFamilies[type])&&(type!=='jurisdiction'||seenEvent(d,'title_appeal_upheld',11,'a')||seenEvent(d,'title_appeal_denied',11,'a')));
   for(const [r,i] of arr){
     await change('#run',String(i));
     const run=await js(`replays[${i}]`);
     const turn=n=>change('#seek',String(n),'input'), seat=s=>change('#seat-view',s);
     const event=async(kind,n)=>{const e=run.turns[n-1].events.find(e=>e.kind===kind&&e.seat==='a');await turn(n);await act(`#event-strip [data-event-id="${e.id}"]`);};
     if(type==='welfare'){
       await event('garden_tended',2);assert.match(await txt('#entity-table'),/1 \/ 2/);
       await event('garden_harvested',3);assert.match(await txt('#welfare-list'),/Only meals already served qualify/);
       await frame('17-garden-harvest.png');
       await seat('b');await turn(7);assert.match(await txt('#welfare-list'),/Temporary stock: .+available through turn/);
       await seat('d');assert.doesNotMatch(await txt('#welfare-list'),/b-river|t-17-04|Temporary stock/);
     }else if(type==='mobility'){
       await seat('a');await turn(5);assert.match(await txt('#mobility-list'),/grower training 1 \/ 2/);
       await turn(6);assert.match(await txt('#mobility-list'),/Credentials: grower/);
       await turn(8);assert.match(await txt('#mobility-list'),/formed turn 7.*a-hearth, a-river/);
       await seat('d');assert.doesNotMatch(await txt('#mobility-list'),/a-river|formed turn 7/);
       assert.doesNotMatch(await txt('#exact'),/a-river/);
     }else{
       const accepted=run.turns[10].events.some(e=>e.kind==='title_appeal_upheld');
       await event('title_registered',5);assert.match(await txt('#jurisdiction-list'),/planting restricted/);
       await event('appeal_transferred',9);assert.match(await txt('#jurisdiction-list'),/pending.*docket term 2.*review turn 11/);
       await event(accepted?'title_appeal_upheld':'title_appeal_denied',11);
       assert.match(await txt('#jurisdiction-list'),accepted?/planting allowed.*upheld/:/planting restricted.*denied/);
       if(accepted)await frame('18-municipal-review.png');
       await seat('d');assert.doesNotMatch(await txt('#jurisdiction-list'),/appeal-008-a|t-06-05/);
     }
   }
   if(arr.length)governanceChecks.push(type==='welfare'?'garden work, perishable variety, served-meal constraint and local privacy':type==='mobility'?'tuition, training progress, savings/co-op and local privacy':'municipal election, title and succession with upheld/denied comparison');
 }
 const assertTurn=(n)=>change('#seek',String(n),'input');
 const choose=(s)=>change('#seat-view',s);
 for(const [idx,d] of datasets.entries()){
  const earth=d.earth&&authored(d,['freight_delivered',54],['customs_assessed',54,'b']);
  const vital=d.vital&&authored(d,['vital_birth',5,'a'],['vital_lifespan_ended',25,'a']);
  const infra=d.infra&&authored(d,['joinery_produced',20,'a'],['service_fault',21,'a'],['service_repaired',22,'a'],['workshop_off',25,'a']);
  const price=d.price&&authored(d,[d.price.length?'price_level_changed':'market_filled',2])&&(!d.price.length||d.price.some(x=>x.turn===2&&x.min_price===5));
  if(!(earth||vital||infra||price))continue;
  await change('#run',String(idx));
  const data=await js(`replays[${idx}]`);
  const ev=async(kind,n)=>{const e=data.turns[n-1].events.find(e=>e.kind===kind);assert.ok(e);await assertTurn(n);await act(`#event-strip [data-event-id="${e.id}"]`);};
  if(earth){
   await ev('customs_assessed',54);assert.match(await txt('#earth-run-list'),/institutions are fictional/);
   assert.match(await txt('#revenue-list'),/collected 2 food of 2 assessed on 4 physically delivered/);
   assert.match(await txt('#entity-table'),/Arrived turn54/);
   await frame('19-physical-iceland-freight.png');
   await choose('c');await assertTurn(55);assert.doesNotMatch(await txt('#exact'),/freight-007-a:b:food/);
   governanceChecks.push('fictional Earth-mask route and real delivered customs, participant-only');
  }
  if(vital){
   await choose('a');await assertTurn(26);
   assert.match(await txt('#life-list'),/births · 2 lifespan exits.*Migration and relocation are counted separately/);
   const rows=data.turns[24].events.filter(e=>e.seat==='a'&&e.kind==='vital_lifespan_ended');
   await choose('c');assert.doesNotMatch(await txt('#life-list'),/a-hearth|a-river/);
   assert.doesNotMatch(await txt('#event-strip'),new RegExp(rows[0].resident));
   if(!governanceChecks.includes('birth and lifespan distinct from migration in both runs'))governanceChecks.push('birth and lifespan distinct from migration in both runs');
  }
  if(infra){
   await ev('joinery_produced',20);assert.match(await txt('#utilities-list'),/joinery: online/);
   await ev('service_fault',21);assert.match(await txt('#entity-table'),/Online → Offline/);
   await frame('20-utility-shock.png');
   await ev('service_repaired',22);assert.match(await txt('#utilities-list'),/joinery: online/);
   await ev('workshop_off',25);assert.match(await txt('#utilities-list'),/owned road corridor is unavailable/);
   await choose('b');assert.doesNotMatch(await txt('#utilities-list'),/t-06-04|t-06-05/);
   governanceChecks.push('utility productive, shocked, repaired and disconnected with local evidence');
  }
  if(price){
   await ev(d.price.length?'price_level_changed':'market_filled',2);
   assert.match(await txt('#market-details'),d.price.length?/Minimum nominal price: 5 tokens.*No exchange fill/:/Minimum nominal price: 1 tokens.*fuel filled at 2/);
   if(!governanceChecks.includes('fixed-order nominal shock vs control'))governanceChecks.push('fixed-order nominal shock vs control');
  }
 }
 const privacyRun=datasets.findIndex(societyFixture);
 if(privacyRun>=0){
  await change('#run',String(privacyRun));await change('#seat-view','c');await change('#seek','7','input');
  assert.equal(await js("observation('c').tiles['t-06-04'].status"),'known');
  assert.ok(await js("t().events.some(e=>e.seat==='a'&&e.tile==='t-06-04'&&e.kind==='household_meals')"));
  assert.ok(await js("visibleEvents().every(e=>e.seat!=='a'||e.kind!=='household_meals')"));
  const result=await js(`(()=>{
    const rows=[
     {id:'legacy-local',kind:'household_meals',seat:'a',target_seat:'c',tile:'t-06-04',cargo:'test-reused-cargo'},
     {id:'explicit-private',kind:'trade_cleared',seat:'a',target_seat:'c',tile:'t-06-04',cargo:'test-reused-cargo',private_to:['a']},
     {id:'explicit-public-to-c',kind:'resident_aged',seat:'a',target_seat:'c',tile:'t-06-04',private_to:['a','c']},
     {id:'actual-counterparty',kind:'trade_cleared',seat:'a',target_seat:'c',tile:'t-06-04',cargo:'test-reused-cargo'}
    ]; t().events.push(...rows);
    try{return visibleEvents().filter(e=>rows.includes(e)).map(e=>e.id)}finally{t().events.splice(-rows.length)}
  })()`);
  assert.deepEqual(result,['explicit-public-to-c','actual-counterparty']);
  governanceChecks.push('known rival home does not bypass legacy privacy; explicit permission takes precedence');
 }
 const hr=datasets.findIndex(d=>d.heritage&&authored(d,['interpretation_queued',7,'c'],['interpretation_worked',8,'c'],['interpretation_opened',9,'c'],['localized_archive_read',10,'c']));
 if(hr>=0){
  await change('#run',String(hr));await change('#seat-view','c');await change('#seek','9','input');
  assert.match(await txt('#heritage-list'),/Interpretation underway.*1 \/ 2/);
  await change('#seek','11','input');assert.match(await txt('#heritage-list'),/Reading room: Ridge Marking.*opened turn 9.*source identity/);
  assert.match(await txt('#heritage-list'),/Local reading: .*turn 10.*2 education points/);
  await change('#seat-view','a');assert.doesNotMatch(await txt('#heritage-list'),/Reading room|heritage-c-/);
  governanceChecks.push('recorded art, interpretation progression and local heritage privacy');
 }
 for(const [index,d] of datasets.entries()){
  const migration=d.migration&&authored(d,['migration_proposed',7,'a'])&&(authored(d,['migration_cancelled',8,'a'])||authored(d,['migration_scheduled',8,'c'],['migration_arrived',9,'c']));
  const barter=d.barter&&authored(d,['offer_posted',7,'a',2,1],['offer_posted',8,'c',6,3],['cargo_failed',10],['cargo_delivered',24]);
  const covenant=d.covenant&&authored(d,['covenant_offered',8,'a'],['covenant_accepted',9,'c'],['covenant_fulfilled',10,'a'])&&d.covenant.some(x=>x.food===2&&x.turns===3);
  if(!(migration||barter||covenant))continue;
  await change('#run',String(index));
  const run=await js(`replays[${index}]`);
  const turn=n=>change('#seek',String(n),'input'), seat=s=>change('#seat-view',s);
  const event=async(kind,n)=>{const e=run.turns[n-1].events.find(e=>e.kind===kind);assert.ok(e);await turn(n);await act(`#event-strip [data-event-id="${e.id}"]`);};
  if(migration){
   const cancelled=run.turns[7].events.some(e=>e.kind==='migration_cancelled');
   if(cancelled){
    await event('migration_cancelled',8);assert.match(await txt('#selected-event'),/Refunded 1 timber/);
    assert.match(await txt('#migration-list'),/cancelled.*Origin escrow balance: 0/);
   }else{
    await seat('a');await turn(8);assert.match(await txt('#migration-list'),/proposed.*resident-a-0001/);
    await seat('c');await turn(9);assert.match(await txt('#migration-list'),/scheduled.*resident-a-0001.*scheduled for turn 9/);
    await turn(10);assert.match(await txt('#migration-list'),/Resident archive: resident-a-0001.*home-a → home-c/);
   }
   await seat('b');await turn(10);assert.doesNotMatch(await txt('#migration-list'),/resident-a-0001/);
   assert.doesNotMatch(await txt('#exact'),/resident-a-0001/);
   if(!governanceChecks.includes('migration consent, same identity, cancellation refund and outsider privacy'))governanceChecks.push('migration consent, same identity, cancellation refund and outsider privacy');
  }
  if(barter){
   await event('offer_posted',7);assert.match(await txt('#selected-event'),/2 food ↔ 1 timber/);
   await event('offer_posted',8);assert.match(await txt('#selected-event'),/6 food ↔ 3 timber/);
   await event('cargo_failed',10);assert.match(await txt('#selected-event'),/Returned 6 food and 3 timber; no delivery credited/);
   await event('cargo_delivered',24);assert.match(await txt('#selected-event'),/Booked 8 food and 4 timber/);
   governanceChecks.push('negotiated amounts, stopped cargo refund, and distinct actual delivery');
  }
  if(covenant){
   await seat('a');await turn(10);assert.match(await txt('#diplomacy-list'),/2 food × 3 scheduled turns · due 10, 11, 12/);
   await seat('b');assert.doesNotMatch(await txt('#diplomacy-list'),/2 food × 3/);
   governanceChecks.push('recorded negotiated covenant schedule and private terms');
  }
 }
 if(privacyRun>=0){
   await change('#run',String(privacyRun));await change('#seat-view','a');await change('#seek','7','input');
   assert.equal(await js("!!document.querySelector('[data-event-id=evt-007-006]')"),false);
   await change('#seat-view','c');assert.equal(await visible('[data-event-id=evt-007-006]'),true);
   await change('#seat-view','a');await change('#seek','8','input');
   assert.equal(await visible('[data-event-id=evt-008-007]'),true);
   await act('#world-view');await change('#seek','7','input');assert.equal(await visible('[data-event-id=evt-007-006]'),true);
   governanceChecks.push('transit note event hidden from recipient until delivery');
 }
 for(const [ix,d] of datasets.entries()){
  const arbitration=d.arbitration&&authored(d,['arbitration_requested',10,'c'],['arbitration_authorized',11,'c'],['arbitration_settled',12,'b']);
  const habitat=d.habitat&&authored(d,['habitat_changed',3,'a'],['habitat_order_committed',4,'a'],['habitat_changed',5,'a']);
  if(!(arbitration||habitat))continue;
  await change('#run',String(ix));
  const data=await js(`replays[${ix}]`);
  const turn=n=>change('#seek',String(n),'input'), seat=s=>change('#seat-view',s);
  if(arbitration){
   await seat('b');await turn(10);assert.doesNotMatch(await txt('#arbitration-list'),/arbitration-010-c/);
   await turn(12);assert.match(await txt('#arbitration-list'),/2 \/ 2 consented.*Disputed installment: turn 9.*6 food due.*capped at 4 food/);
   assert.doesNotMatch(await txt('#arbitration-list'),/4 food paid/);
   await turn(13);assert.match(await txt('#arbitration-list'),/4 food awarded · 4 food paid/);
   await seat('d');assert.doesNotMatch(await txt('#arbitration-list'),/arbitration-010-c|paid/);
   governanceChecks.push('reviewer minimized evidence only after both consents; actual capped payment and outsider isolation');
  }
  if(habitat){
   const show=async(n,kind)=>{
    const e=data.turns[n-1].events.find(x=>x.kind===kind&&x.tile==='t-05-05');
    await turn(n);await act(`#event-strip [data-event-id="${e.id}"]`);
   };
   await show(3,'habitat_changed');assert.match(await txt('#entity-table'),/Habitat quality3 \/ 6 → 2 \/ 6.*Forest stock6 → 1/);
   await show(4,'habitat_order_committed');assert.match(await txt('#selected-event'),/Paid 2 timber/);
   await show(5,'habitat_changed');assert.match(await txt('#entity-table'),/4 \/ 6 → 6 \/ 6.*reopening turn8/);
   await seat('d');assert.equal(await js("Array.from(document.querySelector('#entity-select').options).some(x=>x.value==='habitat-t-05-05')"),false);
   governanceChecks.push('habitat depletion, paid restoration, actual reopening date and current-visibility isolation');
  }
 }
 await change('#run',String(index));await act('#world-view');
 const keyInput=(type,key,v)=>send('Input.dispatchKeyEvent',{type,key,windowsVirtualKeyCode:v,nativeVirtualKeyCode:v});
 await act('#map','focus');assert.equal(await js("document.activeElement.id"),'map');
 const pan=Number(await js("document.querySelector('#map').dataset.panX"));
 await keyInput('keyDown','ArrowLeft',37);await keyInput('keyUp','ArrowLeft',37);
 assert.equal(Number(await js("document.querySelector('#map').dataset.panX")),pan+40);
 await keyInput('keyDown','Home',36);await keyInput('keyUp','Home',36);
 assert.equal(Number(await js("document.querySelector('#map').dataset.panX")),pan);
 await send('Emulation.setEmulatedMedia',{features:[{name:'prefers-reduced-motion',value:'reduce'}]});
 assert.equal(await js("matchMedia('(prefers-reduced-motion: reduce)').matches"),true);
 assert.equal(await js("getComputedStyle(document.querySelector('#world')).transitionDuration"),'0s');
 assert.equal(await js(`(()=>{app.delta={event:'test',time:performance.now()}; const target=point('t-06-05'), result=movementPhase('unit','test','t-06-04','t-06-05');return result.x===target.x&&result.y===target.y})()`),true);
 await send('Emulation.setEmulatedMedia',{features:[]});
 governanceChecks.push('keyboard focus, arrow pan, Home reset and prefers-reduced-motion');
 const crowns=datasets.findIndex(d=>authored(d,['crown_control_transferred',14,'c'],['crown_recovery_funded',15,'c'],['crown_services_restored',17,'c'],['crown_service_unfunded',23,'c']));
 if(crowns>=0){
  await change('#run',String(crowns));await change('#map-layer','world');
  const jump=async(n,kind)=>{
   await change('#seek',String(n),'input');
   const e=await js(`visibleEvents().find(x=>x.kind===${JSON.stringify(kind)}&&x.crown==='crown-a')?.id`);
   assert.ok(e);await act(`#event-strip [data-event-id="${e}"]`);
  };
  await jump(14,'crown_control_transferred');
  assert.match(await txt('#entity-table'),/Legal home charterAlderbank.*Marker controllerAlderbank → Copperford.*ordinary → suspended/);
  assert.ok(Number(await js("document.querySelector('#map').dataset.callouts"))>0);
  await frame('13-crown-marker-transferred.png');
  await jump(15,'crown_recovery_funded');assert.match(await txt('#selected-event'),/Supplies: 3 food \/ 1 timber.*turn 17/);
  await jump(17,'crown_services_restored');assert.match(await txt('#entity-table'),/restoring → serving.*Support due19/);
  await frame('14-crown-services-reopened.png');
  await jump(23,'crown_service_unfunded');assert.match(await txt('#entity-table'),/serving → suspended/);
  await change('#seat-view','c');await change('#seek','16','input');
  await change('#entity-select','crown-a');assert.match(await txt('#entity-table'),/Funded reopening turn17/);
  await act('#open-history');await change('#history-query','crown transferred','input');await change('#history-query','evt-014-005','input');
  assert.match(await txt('#history-summary'),/^1 /);
  await act('#close-history');await change('#seat-view','d');
  assert.equal(await js("Array.from(document.querySelector('#entity-select').options).some(x=>x.value==='crown-a')"),false);
  assert.doesNotMatch(await txt('#exact'),/crown-a/);
  await act('#open-history');assert.match(await txt('#history-summary'),/^0 /);await act('#close-history');
  governanceChecks.push('recorded crown marker handoff, reopening/lapse, and entitled-only model evidence/history');
 }
 await send('Emulation.setDeviceMetricsOverride',{width:470,height:705,deviceScaleFactor:1,mobile:false});await wait(200);
 assert.ok(await visible('#seek'));
 assert.ok(await js('document.documentElement.scrollWidth <= innerWidth+2'));
 await send('Emulation.setDeviceMetricsOverride',{width:1280,height:720,deviceScaleFactor:1,mobile:false});await wait(180);
 await act('#files-button');assert.ok(await visible('#files-drawer'));
 for(let i=0;i<40&&(await js("document.querySelector('#scenario-preview').dataset.seed"))===undefined;i++)await wait(100);
 assert.match(await txt('#sc-preview-label'),/24×16/);
 const putFile=async(sel,data,name)=>js(`(()=>{const input=document.querySelector(${JSON.stringify(sel)}),dt=new DataTransfer();dt.items.add(new File([${JSON.stringify(data)}],${JSON.stringify(name)},{type:'application/json'}));input.files=dt.files;input.dispatchEvent(new Event('change',{bubbles:true}));return true})()`);
 const fileStatus=()=>txt('#files-status');
 const waitStatus=async(pattern)=>{for(let i=0;i<120;i++){const a=await fileStatus();if(pattern.test(a))return a;await wait(50)}throw Error('File status failed to match '+pattern+': '+await fileStatus())};
 const base=await readFile('replays/scripted-completion.json','utf8');
 for(const p of ['replays/scripted-completion.json','replays/scripted-earth.json','replays/scripted-v1.json','../replays/local-models.json']){
   const raw=await readFile(p,'utf8');
   await putFile('#replay-file',raw,p.split('/').at(-1));await waitStatus(/continuity verified/);
 }
 let relayRaw=null;try{relayRaw=await readFile('replays/manual-relay-test.json','utf8')}catch(err){if(err.code!=='ENOENT')throw err}
 if(relayRaw!==null){
  await putFile('#replay-file',relayRaw,'manual-relay-test.json');await waitStatus(/continuity verified/);
  await act('#close-files');assert.match(await txt('#mode'),/Manual relay test fixture/);
  const relay=JSON.parse(relayRaw);
  const seat=Object.keys(relay.turns[0].decisions).find(k=>relay.turns[0].decisions[k].source==='manual-external');
  await change('#seat-view',seat);
  assert.match(await txt('#decision-source'),/Test fixture pasted response.*operator-declared, not provider-verified.*No automatic provider call.*Imported file: manual-relay-test\.json/);
  const exact=JSON.parse(await txt('#exact'));
  assert.equal(exact.source,'manual-external');assert.deepEqual(exact.assignment,relay.runtime.seat_plan.seats[seat]);
  assert.ok(exact.attempts.every(x=>x.transport==='user-pasted'));
  assert.equal(await js("document.querySelector('#run').selectedOptions[0].text.includes('Scripted')"),false);
  await act('#files-button');
  const bad=JSON.parse(relayRaw);bad.turns[0].decisions[seat].attempts.at(-1).transport='api';
  await putFile('#replay-file',JSON.stringify(bad),'bad-attribution.json');await waitStatus(/Invalid manually pasted evidence/);
  governanceChecks.push('manual relay replay checksum, operator-declared seat attribution and false transport rejection');
 }
 await putFile('#replay-file',base.replace('Working Lands','Counterfeit title'),'forged.json');await waitStatus(/checksum does not match/);
 await putFile('#replay-file','{bad','bad.json');await waitStatus(/Could not import replay/);
 const profiledIndex=await js("replays.findIndex(r=>r.mode==='scripted'&&r.title?.includes('authored browser proof')&&r.scenario?.calendar_profile&&r.scenario?.observation_policy)");
 if(profiledIndex>=0){
  await act('#close-files');await change('#run',String(profiledIndex));await change('#seek','2','input');await change('#seat-view','a');
  assert.match(await txt('#season'),/Step 2\/2.*Round 2 \/ 4/);
  assert.match(await txt('#visibility'),/Policy: 6 recent records/);
  await act('#files-button');await act('#clone-scenario');
  assert.deepEqual(JSON.parse(await js("document.querySelector('#sc-calendar').value")),{schema_version:1,rounds_per_season:2});
  assert.deepEqual(JSON.parse(await js("document.querySelector('#sc-observation').value")),{schema_version:1,recent_per_category:6});
  governanceChecks.push('calendar rounds and observation policy from exact engine fixture and replay clone');
 }
 const draft={title:'A validated clone',calendar_profile:{schema_version:1,rounds_per_season:2},observation_policy:{schema_version:1,recent_per_category:6},seed:3,turns:12,drought_turns:[6],founding:{workers:15,food:25,timber:8,capacity:30},names:{a:'First',b:'Second',c:'Third',d:'Fourth'},extended:true,civic:true,diplomacy:true,society:true,colonies:true,ecology:true,market:true,generations:true,institutions:true,accords:true,recovery:true,culture:true,finance:true,credit_freeze_turns:[3,8],rule_profile:{initial_policy:'reserve_first',reserve_floor:14,technologies:{soil_study:{timber:3},learning_house:{requires:['soil_study'],turns:4}}},earthly_geography:{source:'Natural Earth',source_sha256:'c'.repeat(64),coast_sha256:'d'.repeat(64),domain:[-24,63,-14,66],units:'degrees',year_label:'fictional'},price_shocks:[{turn:2,min_price:6}],infrastructure:{shock_turns:[8]},revenue:true,vital_records:true,heritage:true,migration:true,habitat:true,arbitration:{award_cap:4,consent_window:4,review_window:3},contract_terms:[{food:2,timber:1},{food:8,timber:4}],covenant_terms:[{food:2,turns:3}],resources:true,welfare:true,mobility:true,jurisdiction:true,transport:{sea_tiles:['t-11-04','t-12-04'],river_reaches:[{from:'t-11-05',to:'t-11-06'}],public_water_tiles:['t-11-04','t-12-04'],public_port_sites:['t-10-04','t-13-04'],disruptions:[{turn:11,edge:'sea:t-11-04@t-12-04'}]},route_disruptions:[{turn:9,edge:'t-06-04@t-06-05'}],terrain_overrides:{'t-08-04':'forest'}};
 await putFile('#scenario-file',JSON.stringify(draft),'draft.json');await waitStatus(/validated/);
 assert.equal(await js("document.querySelector('#scenario-preview').dataset.seed"),'3');
 assert.match(await txt('#sc-preview-label'),/2 rounds per season.*6 recent records per category/);
 await change('#sc-calendar',JSON.stringify({schema_version:1,rounds_per_season:0}),'input');await act('#validate-scenario');await waitStatus(/1–4 rounds per season/);
 await change('#sc-calendar',JSON.stringify(draft.calendar_profile),'input');
 await change('#sc-observation',JSON.stringify({schema_version:1,recent_per_category:13}),'input');await act('#validate-scenario');await waitStatus(/2–12 recent records per category/);
 await change('#sc-observation',JSON.stringify(draft.observation_policy),'input');

 const earth=await readFile('data/geography/iceland-profile.json','utf8');
 await js("document.querySelector('#earth-preview details').open=true");
 await putFile('#earth-file',earth+' ','modified-earth.json');
 for(let i=0;i<50&&!/does not match/.test(await txt('#earth-status'));i++)await wait(50);
 assert.match(await txt('#earth-status'),/does not match/);
 await putFile('#earth-file',earth,'iceland-profile.json');
 for(let i=0;i<50&&!/SHA-256 matched/.test(await txt('#earth-status'));i++)await wait(50);
 assert.match(await txt('#earth-status'),/SHA-256 matched/);assert.ok(await visible('#earth-map'));
 await change('#sc-rules',JSON.stringify({technologies:{soil_study:{requires:['learning_house']},learning_house:{requires:['soil_study']}}}),'input');
 await act('#validate-scenario');await waitStatus(/cannot form a cycle/);
 await change('#sc-rules',JSON.stringify({reserve_floor:31}),'input');
 await act('#validate-scenario');await waitStatus(/integer from 0 to 30/);
 await change('#sc-rules',JSON.stringify(draft.rule_profile),'input');
 await change('#sc-food','999','input');await act('#validate-scenario');await waitStatus(/Food: 0 to capacity/);
 await change('#sc-food','25','input');
 const dl=join(profile,'downloads');await mkdir(dl);
 await send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dl});
 if(await js("!!document.querySelector('#model-assignment')")){
  const replayBefore=await js("replay().replay_sha256 + ':' + app.turn");
  const assignmentStatus=()=>txt('#assignment-status');
  await change('#assignment-a','ChatGPT');
  await act('#export-assignment');assert.match(await assignmentStatus(),/Seat A: enter the exact model label/);
  await change('#assignment-label-a','Exact ChatGPT test label','input');
  await change('#assignment-b','Claude');
  await change('#assignment-label-b','Exact Claude test label','input');
  await change('#assignment-c','llama3.2');
  await change('#assignment-d','qwen2.5');
  await act('#export-assignment');assert.match(await assignmentStatus(),/applies only.*new Studio runner/);
  let assignment=null;for(let i=0;i<60&&!assignment;i++){try{assignment=JSON.parse(await readFile(join(dl,'model-assignment.json'),'utf8'))}catch{await wait(50)}}
  assert.deepEqual(assignment,{schema_version:1,seats:{a:{mode:'manual',provider:'ChatGPT',model:'Exact ChatGPT test label'},b:{mode:'manual',provider:'Claude',model:'Exact Claude test label'},c:{mode:'local',model:'llama3.2'},d:{mode:'local',model:'qwen2.5'}}});
  await putFile('#assignment-file',JSON.stringify({...assignment,seats:{a:assignment.seats.a}}),'bad-assignment.json');
  for(let i=0;i<30&&!/Could not open/.test(await assignmentStatus());i++)await wait(50);
  assert.match(await assignmentStatus(),/Could not open assignment/);
  await change('#assignment-a','llama3.2');await putFile('#assignment-file',JSON.stringify(assignment),'model-assignment.json');
  for(let i=0;i<30&&!/editable draft/.test(await assignmentStatus());i++)await wait(50);
  assert.match(await assignmentStatus(),/No runner was started/);
  assert.equal(await js("document.querySelector('#assignment-a').value"),'ChatGPT');
  assert.equal(await js("document.querySelector('#assignment-label-a').value"),'Exact ChatGPT test label');
  assert.equal(await js("replay().replay_sha256 + ':' + app.turn"),replayBefore);
  governanceChecks.push('mixed model assignment label validation, import/export roundtrip, current replay unchanged');
 }
 await act('#export-scenario');await waitStatus(/Download started/);
 let exported=null;for(let i=0;i<60&&!exported;i++){try{exported=JSON.parse(await readFile(join(dl,'founding-lines-scenario-3.json'),'utf8'))}catch{await wait(50)}}
 assert.deepEqual(exported,draft);
 await act('#close-files');await act('#world-view');await act('#files-button');
 assert.ok(await visible('#trends-chart'));
 await change('#compare-run',String(civicIndex>=0?civicIndex:index));
 assert.ok((await txt('#trend-legend')).length>12);
 await change('#curve-metric','trade');await act('#export-trends');
 let csv='';for(let i=0;i<60&&!csv;i++){try{csv=await readFile(join(dl,'founding-lines-trade.csv'),'utf8')}catch{await wait(50)}}
 assert.match(csv,/scenario_sha256,turn,value/);assert.match(csv,/"selected"/);assert.match(csv,/"comparison"/);
 assert.deepEqual(network,[]);assert.deepEqual(errors,[]);
 console.log(JSON.stringify({host:hostname(),browser:await js('navigator.userAgent'),checks:['offline world opening','founding state','real planted field event and canvas hit','actual water and crop data','movement event and group inventory','same-turn own vision excludes hidden entities','470px no overflow','schema 1/2/3 disk imports verified by hash','malformed and modified replays rejected','scenario validation, seed preview and downloaded round-trip incl. calendar/history policy','cross-run chart and CSV','rule-profile prerequisite validation and exact download','offline pinned coastline verification and tamper rejection',...governanceChecks,...(societyIndex>=0?['private note chronology and outsider isolation','settlement founding before/after at same zoom']:[]),...(advancedIndex>=0?['watershed/soil evidence and recorded market fill']:[]),...(civicIndex>=0?['road queue and cost evidence','cargo movement, disruption, delivery and counterpart-only visibility']:[])],network:network.length,errors:errors.length},null,2));
}finally{
 ws?.close();
 if(chrome.exitCode===null){chrome.kill();await Promise.race([once(chrome,'exit'),wait(2500)])}
 await rm(profile,{force:true,recursive:true,maxRetries:4});
}
