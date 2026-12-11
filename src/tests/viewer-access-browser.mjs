// Keyboard-only use, 1280x720 and 470x705 layouts, and reduced motion for the three offline viewers.
// Usage (from source/): node tests/viewer-access-browser.mjs <built replay page> <archive folder> <comparison.json> [screenshot dir]
// The replay page is any page built from viewer-v1.template.html; the archive folder comes from
// `replay_archive.py write`; the comparison from `research_metrics.py --output`. Each page and size gets
// a fresh headless Chrome profile. Exits 1 and lists every failed check.
import {spawn} from 'node:child_process';
import {mkdtemp,readFile,writeFile,rm} from 'node:fs/promises';
import {tmpdir,hostname} from 'node:os';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';
const [replayPage,archiveDir,comparison,shots]=process.argv.slice(2).map(p=>p&&resolve(p));
if(!comparison){console.error('Usage: node tests/viewer-access-browser.mjs <replay page> <archive folder> <comparison.json> [screenshot dir]');process.exit(2);}
const runs=JSON.parse(await readFile(comparison,'utf8')).runs.length;
const delay=ms=>new Promise(r=>setTimeout(r,ms));
const SIZES=[[1280,720],[470,705]];
const PAGES={
 replay:{url:replayPage,ready:"document.querySelector('#seek')?.max>0&&document.querySelector('#map').width>0"},
 archive:{url:resolve('archive-viewer.html'),ready:"!!document.querySelector('#archive')",
  load:['#archive',archiveDir,"document.querySelector('#status').textContent.includes('Manifest indexed')"]},
 study:{url:resolve('study-viewer.html'),ready:"!!document.querySelector('#file')",
  load:['#file',comparison,`document.querySelectorAll('#data tr').length===${runs*4}`]},
};
const KEYS={Tab:[9,'Tab'],Enter:[13,'Enter','\r'],' ':[32,'Space',' '],Escape:[27,'Escape'],ArrowRight:[39,'ArrowRight'],'=':[187,'Equal','='],b:[66,'KeyB','b']};
const failures=[],checks=[],errors=[],requests=[];let browser;
const check=(ok,label)=>{checks.push(label);if(!ok)failures.push(label);};

async function session(motion){
 const profile=await mkdtemp(join(tmpdir(),'fl-viewer-access-'));
 const cp=spawn('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',['--headless=new','--no-first-run','--disable-background-networking','--disable-sync',
  '--remote-debugging-port=0','--remote-debugging-address=127.0.0.1','--user-data-dir='+profile,'about:blank'],{stdio:'ignore'});
 let port;for(let i=0;i<100&&!port;i++){try{port=(await readFile(join(profile,'DevToolsActivePort'),'utf8')).split('\n')[0]}catch{await delay(80)}}
 const [tab]=await(await fetch('http://127.0.0.1:'+port+'/json/list')).json();
 browser??=(await(await fetch('http://127.0.0.1:'+port+'/json/version')).json()).Browser;
 const ws=new WebSocket(tab.webSocketDebuggerUrl);
 await new Promise((yes,no)=>{ws.addEventListener('open',yes,{once:true});ws.addEventListener('error',no,{once:true})});
 const pending=new Map();let id=0;
 ws.addEventListener('message',e=>{const d=JSON.parse(e.data),p=pending.get(d.id);if(p){pending.delete(d.id);d.error?p.no(d.error):p.yes(d.result);}
  else if(d.method==='Runtime.exceptionThrown')errors.push(d.params.exceptionDetails?.exception?.description||d.params.exceptionDetails?.text);
  else if(d.method==='Network.requestWillBeSent'&&/^https?:/.test(d.params.request.url))requests.push(d.params.request.url);});
 const send=(method,params={})=>new Promise((yes,no)=>{const i=++id;pending.set(i,{yes,no});ws.send(JSON.stringify({id:i,method,params}));});
 const js=async expression=>{const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.text);return r.result.value;};
 const waitUntil=async(expr,n=150)=>{for(let i=0;i<n;i++){if(await js(expr))return;await delay(40);}throw Error('Not reached: '+expr);};
 const key=async k=>{const [vk,code,text]=KEYS[k];
  await send('Input.dispatchKeyEvent',{type:text?'keyDown':'rawKeyDown',key:k,code,windowsVirtualKeyCode:vk,nativeVirtualKeyCode:vk,text,unmodifiedText:text});
  await send('Input.dispatchKeyEvent',{type:'keyUp',key:k,code,windowsVirtualKeyCode:vk,nativeVirtualKeyCode:vk});await delay(30);};
 await send('Runtime.enable');await send('Network.enable');await send('Page.enable');
 await send('Emulation.setEmulatedMedia',{features:[{name:'prefers-reduced-motion',value:motion}]});
 // Count requested animation frames so motion can be compared between the two settings.
 await send('Page.addScriptToEvaluateOnNewDocument',{source:"window.__raf=0;const __r=window.requestAnimationFrame.bind(window);window.requestAnimationFrame=f=>{window.__raf++;return __r(f)};"});
 const open=async(name,[w,h])=>{const p=PAGES[name];
  await send('Emulation.setDeviceMetricsOverride',{width:w,height:h,deviceScaleFactor:1,mobile:false});
  await send('Page.navigate',{url:pathToFileURL(p.url).href});await delay(300);await waitUntil(p.ready);
  if(p.load){const {root}=await send('DOM.getDocument');const {nodeId}=await send('DOM.querySelector',{nodeId:root.nodeId,selector:p.load[0]});
   await send('DOM.setFileInputFiles',{nodeId,files:[p.load[1]]});await waitUntil(p.load[2]);}
  await delay(400);await js("document.activeElement?.blur();window.scrollTo(0,0)");};
 const shot=async file=>{if(!shots)return;const z=await send('Page.captureScreenshot',{format:'png',fromSurface:true});await writeFile(join(shots,file),Buffer.from(z.data,'base64'));};
 const close=async()=>{ws.close();cp.kill();await delay(400);await rm(profile,{recursive:true,force:true});};
 return {js,key,open,shot,close};
}
async function withSession(motion,fn){const s=await session(motion);try{return await fn(s)}finally{await s.close()}}

const CONTROLS="button,select,input:not([type=hidden]),a[href],textarea,summary,[tabindex]:not([tabindex='-1'])";
const HELPERS=`const vis=el=>{if(el.disabled||el.closest('[hidden],[inert],details:not([open])>:not(summary)'))return false;
  for(let p=el;p;p=p.parentElement){const q=getComputedStyle(p);if(q.display==='none'||q.visibility==='hidden')return false}
  const r=el.getBoundingClientRect();return r.width>0&&r.height>0};
 const who=el=>!el||el===document.body?'body':el.id?'#'+el.id:el.tagName.toLowerCase()+(el.className?'.'+String(el.className).split(' ')[0]:'')+(el.textContent?':'+el.textContent.trim().slice(0,20):'');
 const scrollsSideways=el=>{for(let p=el.parentElement;p;p=p.parentElement){if(/auto|scroll/.test(getComputedStyle(p).overflowX)&&p.scrollWidth>p.clientWidth)return true}return false};`;

const layout=s=>s.js(`(()=>{${HELPERS}const W=innerWidth;
 const cut=[...document.querySelectorAll(${JSON.stringify(CONTROLS)})].filter(vis).filter(e=>{const r=e.getBoundingClientRect();return (r.left<-1||r.right>W+1)&&!scrollsSideways(e)}).map(who);
 return {overflow:document.documentElement.scrollWidth>W+2,scrollWidth:document.documentElement.scrollWidth,cut}})()`);

async function tabWalk(s){
 const stops=[];
 for(let i=0;i<260;i++){await s.key('Tab');
  const f=await s.js(`(()=>{${HELPERS}const el=document.activeElement;if(!el||el===document.body)return {who:'body'};
   const r=el.getBoundingClientRect(),q=getComputedStyle(el);
   return {who:who(el),visible:vis(el),onscreen:r.bottom>0&&r.right>0&&r.top<innerHeight&&r.left<innerWidth,
    ring:(q.outlineStyle!=='none'&&parseFloat(q.outlineWidth)>0)||q.boxShadow!=='none'}})()`);
  if(stops.length>3&&f.who===stops[0].who)break;stops.push(f);}
 const expected=await s.js(`(()=>{${HELPERS}return [...document.querySelectorAll(${JSON.stringify(CONTROLS)})].filter(vis).map(who)})()`);
 const reached=new Set(stops.map(x=>x.who)),real=stops.filter(x=>x.who!=='body');
 return {stops:stops.length,unreached:expected.filter(x=>!reached.has(x)),hidden:real.filter(x=>!x.visible).map(x=>x.who),
  offscreen:real.filter(x=>x.visible&&!x.onscreen).map(x=>x.who),noRing:real.filter(x=>x.visible&&!x.ring).map(x=>x.who)};
}
async function focusTo(s,id){for(let i=0;i<260;i++){if(await s.js(`document.activeElement?.id===${JSON.stringify(id)}`))return true;await s.key('Tab');}return false;}
const mapHash=s=>s.js("(()=>{const u=document.querySelector('#map').toDataURL();let h=0;for(let i=0;i<u.length;i+=7)h=(h*31+u.charCodeAt(i))|0;return h})()");
async function dialogByKey(s,button,panel,isOpen){
 if(!await focusTo(s,button))return false;await s.key('Enter');await delay(250);
 const opened=await s.js(isOpen),inside=await s.js(`document.querySelector('${panel}').contains(document.activeElement)`);
 await s.key('Escape');await delay(250);
 return opened&&inside&&!await s.js(isOpen)&&await s.js(`document.activeElement?.id===${JSON.stringify(button)}`);
}

async function actions(s,name,tag){
 const at=label=>`${name} ${tag}: ${label}`;
 const playToggles=async()=>{if(!await focusTo(s,'play'))return false;const st=()=>s.js("document.querySelector('#play').getAttribute('aria-pressed')");
  const a=await st();await s.key(' ');await delay(200);const b=await st();await s.key(' ');await delay(200);return a==='false'&&b==='true'&&await st()==='false';};
 if(name==='replay'){const turn=()=>s.js("Number(document.querySelector('#seek').value)");
  check(await focusTo(s,'next')&&await(async()=>{const a=await turn();await s.key('Enter');await delay(150);return await turn()===a+1})(),at('Enter on Next advances one round'));
  check(await focusTo(s,'previous')&&await(async()=>{const a=await turn();await s.key(' ');await delay(150);return await turn()===a-1})(),at('Space on Previous goes back one round'));
  check(await focusTo(s,'seek')&&await(async()=>{const a=await turn();await s.key('ArrowRight');await delay(150);return await turn()===a+1})(),at('ArrowRight on the seek bar moves one round'));
  check(await playToggles(),at('Space on Play starts and stops playback'));
  check(await focusTo(s,'map')&&await(async()=>{const a=await mapHash(s);await s.key('=');await delay(300);return a!==await mapHash(s)})(),at('= zooms the focused map'));
  check(await focusTo(s,'map')&&await(async()=>{const a=await mapHash(s);await s.key('ArrowRight');await delay(300);return a!==await mapHash(s)})(),at('ArrowRight pans the focused map'));
  check(await dialogByKey(s,'open-history','#event-history',"!document.querySelector('#event-history').hidden"),at('event history opens by key, Escape closes it and focus returns'));
  check(await dialogByKey(s,'files-button','#files-drawer',"!document.querySelector('#files-drawer').hidden"),at('files drawer opens by key, Escape closes it and focus returns'));}
 if(name==='archive'){const round=()=>s.js("Number(/Round (\\d+)/.exec(document.querySelector('#time').textContent)?.[1])");
  check(await focusTo(s,'next')&&await(async()=>{const a=await round();await s.key('Enter');await delay(400);return await round()===a+1})(),at('Enter on Next advances one round'));
  check(await focusTo(s,'turn')&&await(async()=>{const a=await round();await s.key('ArrowRight');await delay(500);return await round()===a+1})(),at('ArrowRight on the round slider moves one round'));
  check(await playToggles(),at('Space on Play starts and stops playback'));
  check(await focusTo(s,'map')&&await(async()=>{const a=await mapHash(s);await s.key('=');await delay(300);return a!==await mapHash(s)})(),at('= zooms the focused map'));
  // Last in its session: a modal dialog opened through CDP keys can stop later file-input loads in the same browser.
  check(await dialogByKey(s,'jump-open','#jump-dialog',"document.querySelector('#jump-dialog').open"),at('Go to dialog opens by key, Escape closes it and focus returns'));}
 if(name==='study'){
  check(await focusTo(s,'seat')&&await(async()=>{await s.key('b');await delay(200);return await s.js(`document.querySelector('#seat').value==='b'&&document.querySelectorAll('#data tr').length===${runs}`)})(),at('typing b in the seat filter shows seat B only'));
  await s.js("window.__csv=[];const m=URL.createObjectURL.bind(URL);URL.createObjectURL=b=>{b.text().then(t=>window.__csv.push(t));return m(b)};HTMLAnchorElement.prototype.click=function(){}");
  check(await focusTo(s,'download')&&await(async()=>{await s.key('Enter');await delay(300);return await s.js(`window.__csv.length===1&&window.__csv[0].trim().split('\\n').length===${runs+1}`)})(),at('Enter on Export downloads the filtered CSV'));}
}

async function motion(s,name,reduce){
 const tag=`${name} reduced-motion ${reduce?'on':'off'}`;
 check(await s.js("matchMedia('(prefers-reduced-motion: reduce)').matches")===reduce,tag+': setting seen by the page');
 if(reduce)check(await s.js(`[...document.querySelectorAll('*')].every(e=>{const q=getComputedStyle(e);return !q.transitionDuration.split(',').some(x=>parseFloat(x)>0)&&(q.animationName==='none'||!q.animationDuration.split(',').some(x=>parseFloat(x)>0))})`),tag+': no CSS transitions or animations');
 if(name==='replay'&&await focusTo(s,'next')){await s.js('window.__raf=0');await s.key('Enter');await delay(1200);const frames=await s.js('window.__raf');
  check(reduce?frames===0:frames>5,`${tag}: animation frames after a step (${frames})`);}
 if(name==='archive')check(await s.js("document.querySelector('#speed').value")===(reduce?'1600':'800'),`${tag}: playback interval`);
}

for(const name of Object.keys(PAGES)){
 for(const size of SIZES){const tag=size.join('x');
  await withSession('no-preference',async s=>{
   await s.open(name,size);const lay=await layout(s);await s.shot(`${name}-${tag}.png`);
   check(!lay.overflow,`${name} ${tag}: no sideways page scroll (width ${lay.scrollWidth})`);
   check(lay.cut.length===0,`${name} ${tag}: no control cut off outside a scrolling row ${lay.cut.join(' ')}`);
   await s.open(name,size);const w=await tabWalk(s);
   check(w.unreached.length===0,`${name} ${tag}: Tab reaches every visible control ${w.unreached.join(' ')}`);
   check(w.hidden.length===0&&w.offscreen.length===0,`${name} ${tag}: focus never lands on a hidden or off-screen element ${[...w.hidden,...w.offscreen].join(' ')}`);
   check(w.noRing.length===0,`${name} ${tag}: every focus stop shows a focus ring ${w.noRing.join(' ')}`);
   await s.open(name,size);await actions(s,name,tag);});}
 for(const reduce of [false,true])await withSession(reduce?'reduce':'no-preference',async s=>{await s.open(name,[1280,720]);await motion(s,name,reduce);});
}
check(errors.length===0,'no page errors '+errors.join(' | '));
check(requests.length===0,'no network requests '+requests.join(' '));
console.log(JSON.stringify({host:hostname(),browser,checks:checks.length,failures},null,1));
process.exit(failures.length?1:0);
