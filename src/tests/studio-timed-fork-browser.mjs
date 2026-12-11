// Real Chromium + real private archived parent preflight. Explicitly mocks child process launch.
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {createHash} from 'node:crypto';
import {mkdtemp,readFile,rm,readdir} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {resolve,join} from 'node:path';
const exactParent=resolve(process.argv[2]);
const root=await mkdtemp(join(tmpdir(),'fl-native-fork-ui-'));
const python=String.raw`
import json,sys
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer
import studio_setup
class Process:
    def poll(self):return None
root=Path(sys.argv[1])
def no_model_process(args,**kwargs):
    assert args[1].endswith('timed_fork_native.py') and args[2]=='start' and '--setup' not in args
    (root/'mocked-start.json').write_text(json.dumps(args))
    return Process()
with patch('studio_setup.subprocess.Popen',side_effect=no_model_process):
    with ThreadingHTTPServer(('127.0.0.1',0),studio_setup.SetupHandler) as http:
        http.launcher=studio_setup.LocalLauncher(root/'operator-matches')
        print(f'http://127.0.0.1:{http.server_port}/',flush=True)
        http.serve_forever()
`;
// Do not patch subprocess.Popen globally; pinning invokes llama-server --version
// through live.pins. Instead replace only LocalLauncher.start_process for this QA.
const code=python.replace("with patch('studio_setup.subprocess.Popen',side_effect=no_model_process):",
"def mock_start(self,cmd,folder,kind,log):\n    self.proc=no_model_process(cmd);self.folder=folder;self.kind=kind\nwith patch.object(studio_setup.LocalLauncher,'start_process',mock_start):");
const server=spawn('python3',['-c',code,root],{stdio:['ignore','pipe','inherit']});
const base=await new Promise((ok,no)=>{server.stdout.once('data',b=>ok(b.toString().trim()));server.once('exit',n=>no(Error('Panel exited '+n)));});
const profile=join(root,'browser');
const chrome=spawn('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',[
 '--headless=new','--no-first-run','--disable-background-networking','--disable-sync','--remote-debugging-port=0','--remote-debugging-address=127.0.0.1','--user-data-dir='+profile,'about:blank'],{stdio:'ignore'});
const pause=ms=>new Promise(r=>setTimeout(r,ms));let ws;
try{
 let port;for(let i=0;i<100&&!port;i++){try{port=(await readFile(join(profile,'DevToolsActivePort'),'utf8')).split('\n')[0]}catch{await pause(75)}}
 const [tab]=await(await fetch('http://127.0.0.1:'+port+'/json/list')).json();
 ws=new WebSocket(tab.webSocketDebuggerUrl);
 await new Promise((ok,no)=>{ws.addEventListener('open',ok,{once:true});ws.addEventListener('error',no,{once:true});});
 const pending=new Map(), errors=[];let id=0;
 ws.addEventListener('message',e=>{const d=JSON.parse(e.data), p=pending.get(d.id);if(p){pending.delete(d.id);d.error?p.no(d.error):p.ok(d.result)}else if(d.method==='Runtime.exceptionThrown')errors.push(d.params);});
 const send=(method,params={})=>new Promise((ok,no)=>{const i=++id;pending.set(i,{ok,no});ws.send(JSON.stringify({id:i,method,params}));});
 const js=async expression=>{const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.text);return r.result.value;};
 const wait=async expr=>{for(let i=0;i<400;i++){if(await js(expr))return;await pause(50)}throw Error('Did not reach '+expr+' / '+await js("document.querySelector('#native-state')?.innerText"));};
 await send('Runtime.enable');await send('Page.navigate',{url:base+'scenario'});
 await wait("document.querySelector('#native-prepare')?.disabled===false");
 await js("document.querySelector('#native-prepare').closest('details').open=true");
 const doc=await send('DOM.getDocument');
 const file=await send('DOM.querySelector',{nodeId:doc.root.nodeId,selector:'#parent'});
 await send('DOM.setFileInputFiles',{files:[exactParent],nodeId:file.nodeId});
 await js(`document.querySelector('#ancestor').value='18';document.querySelector('#future').value='{"drought_turns":[20,30,39,48,57,66,75,84,93]}';document.querySelector('#native-prepare').click()`);
 await wait("document.querySelector('#native-start').disabled===false && document.querySelector('#native-state').innerText.includes('18 unchanged rounds')");
 const run=await js("document.querySelector('#native-run').value");
 assert.match(run,/^fork-[a-f0-9]{32}$/);
 const h=b=>createHash('sha256').update(b).digest('hex');
 assert.equal(h(await readFile(exactParent)),h(await readFile(join(root,'operator-timed-forks',run,'parent-replay.json'))));
 assert.ok(!(await readdir(root)).includes('mocked-start.json'));
 await js("window.confirm=()=>false;document.querySelector('#native-start').click()");
 assert.ok(!(await readdir(root)).includes('mocked-start.json'));
 await send('Page.reload');
 await wait("document.querySelector('#native-start')?.disabled===false");
 await js("document.querySelector('#native-prepare').closest('details').open=true");
 assert.equal(await js("document.querySelector('#native-run').value"),run);
 await js("window.confirm=()=>true;document.querySelector('#native-start').click()");
 await wait("document.querySelector('#native-state').innerText.startsWith('running')");
 assert.equal(await js("document.querySelector('#native-private').disabled && document.querySelector('#native-redacted').disabled"),true);
 const command=JSON.parse(await readFile(join(root,'mocked-start.json'),'utf8'));
 assert.equal(command[2],'start');assert.equal(command.at(-1).endsWith(run),true);
 assert.deepEqual(errors,[]);
 console.log(JSON.stringify({exactArchivedParentBytes:true,realNoInferencePin:true,parentCutoff:18,
   browserCancelStopsLaunch:true,reloadRetainsPrivateId:true,explicitMockNativeLaunch:true,noPresetLaunch:true,
   sealedDownloadsGated:true,modelCalls:0,consoleExceptions:0}));
}finally{
 ws?.close();chrome.kill();server.kill();
 await pause(300);await rm(root,{recursive:true,force:true,maxRetries:4});
}
