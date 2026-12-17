"""Real-clock Studio runner. Launch locally; inject other credential-owned adapters in Python."""
from host_policy import native_host_problem, receipt_host_trusted, require_native_host
import argparse
import copy
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
import fcntl
import json
import os
from pathlib import Path
from queue import Empty, Queue
import socket
from threading import Thread
import time
from uuid import uuid4

import engine
from match_clock import PRESETS, S, Schedule, StudioClock, elapsed
from orders import interpret
from seat_plan import parse_pasted_reply

ROOT=Path(__file__).resolve().parent
SEATS=engine.SEATS
MAX_REPLY=16000
FINISHED=('accepted','rejected','provider_failed','deadline_missed','interrupted_call','overlap_hold','eliminated')


def read(p):
    return json.loads(p.read_text())


def write(p,v):
    """Fsync file, atomically rename, then fsync directory metadata before acknowledgement."""
    p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    t=p.parent/('.'+p.name+'.tmp')
    fd=os.open(t,os.O_WRONLY|os.O_CREAT|os.O_TRUNC|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'w') as f:
        json.dump(v,f,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False)
        f.flush();os.fsync(f.fileno())
    os.replace(t,p)
    d=os.open(p.parent,os.O_RDONLY)
    try:os.fsync(d)
    finally:os.close(d)


@contextmanager
def exclusive(folder):
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (folder/'.timed.lock').open('a') as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield


@dataclass(frozen=True)
class DecisionRequest:
    seat:str
    window_id:int
    turn:int
    request_id:str
    observation:dict
    deadline_monotonic:float
    canonical_prompt:str


def canonical_decision(request,submitted,provider='injected',*,assignment=None,attempts=(),metadata=None):
    if type(submitted) is not str or len(submitted.encode('utf-8'))>MAX_REPLY:
        raise ValueError('Reply must be a UTF-8 string of at most 16 KB')
    raw=parse_pasted_reply(submitted) if assignment is not None else json.loads(submitted)
    o=request.observation
    action=engine.validate(raw,o)
    if o.get('order_targets_version'):action=interpret(action,o)
    log={'input':request.canonical_prompt,'output':submitted,
         'transport':'user-pasted' if assignment is not None else provider}
    if metadata is not None:log['metadata']=copy.deepcopy(metadata)
    d={'source':'manual-external' if assignment is not None else 'model',
       'action':action,'raw_action':raw,'attempts':[*copy.deepcopy(attempts),log]}
    if assignment is not None:d['assignment']=copy.deepcopy(assignment)
    return d


def verify_decision(d,o,assignment):
    src=d.get('source');logs=d.get('attempts',[])
    if o.get('governor_inactive'):
        import politics
        if d!=politics.inactive_decision(o):
            raise ValueError('Inactive charter received an unauthorized decision')
        return
    if not logs or logs[0].get('input')!=engine.prompt(o) or any(not x.get('error') for x in logs[:-1]):
        raise ValueError('Missing or mismatched canonical response trace')
    if src=='fallback':
        if d.get('clock_status') not in FINISHED[1:] or not logs[-1].get('error') or d.get('action')!=engine.fallback(o):
            raise ValueError('Scheduler hold is not the canonical, labeled fallback')
    elif src in ('model','manual-external'):
        manual=assignment.get('mode')=='manual'
        if d.get('clock_status')!='accepted' or ((src=='manual-external')!=manual):
            raise ValueError('Accepted decision source does not match the frozen assignment')
        if manual and (d.get('assignment')!=assignment or
                any(x.get('input')!=engine.prompt(o) or x.get('transport')!='user-pasted' for x in logs)):
            raise ValueError('Manual evidence is missing the exact pasted reply or assignment')
        if logs[-1].get('error'):raise ValueError('Rejected provider output cannot be accepted')
        req=DecisionRequest('',0,0,'',o,0,engine.prompt(o))
        result=canonical_decision(req,logs[-1]['output'],assignment=assignment if manual else None)
        if d.get('action')!=result['action'] or d.get('raw_action')!=result['raw_action']:
            raise ValueError('Accepted response differs from committed decision')
    else:raise ValueError('Unexpected timed decision attribution')


def verify_trace(r):
    return _verify_clock_segment(r,inherited=0)


def _verify_clock_segment(r, *, inherited):
    t=r['runtime']['timed']
    if t['schema_version']!=(2 if inherited else 1):raise ValueError('Unknown timed receipt version')
    if inherited and t.get('inherited_rounds')!=inherited:raise ValueError('Child clock must identify but not count inherited history')
    cfg=Schedule(**t['schedule'])
    if not t.get('sealed') or t['status'] not in ('ended','terminal'):
        raise ValueError('Timed session is not sealed')
    if t['status']=='ended' and t['active_elapsed_ns']!=cfg.duration_ns:
        raise ValueError('Ended match did not record its full configured duration')
    if t['real_elapsed_ns']<t['active_elapsed_ns']+t['paused_elapsed_ns']:
        raise ValueError('Real clock shorter than active plus paused time')
    if set(t['assignments'])!=set(SEATS) or t['scheduled_windows']!=cfg.count:
        raise ValueError('Timed assignment or clock count mismatch')
    if t['evidence'] not in ('synthetic','studio-real-clock') or (
            t['evidence']=='studio-real-clock' and not receipt_host_trusted(t['host'])):
        raise ValueError('Timed run host provenance is invalid')
    if elapsed(t['origin'],t['sealed_sample'])<t['real_elapsed_ns']:
        raise ValueError('Sealed sample does not cover reported real elapsed time')
    pauses={p['window_index']:p for p in t['pauses']}
    if len(pauses)!=len(t['pauses']) or (pauses and cfg.policy!='assisted'):
        raise ValueError('Assisted pauses do not match the selected clock policy')
    seen=0;accepted_count=0;holds_count=0;received_count=0;missed_count=0;opened_count=0
    for index,win in enumerate(t['windows']):
        if any(win.get(k)!=v for k,v in cfg.window(index).items()):
            raise ValueError('Schedule mismatch')
        if win['status']=='missed':
            if win['turn'] is not None:raise ValueError('A missed window applied a transition')
            missed_count+=1
            opened_count+=('observed_but_uncommitted' in win)
            continue
        opened_count+=1
        if not win['open_ns']<=win['opened_active_ns']<win['deadline_ns']:
            raise ValueError('Frozen observations opened outside the decision window')
        if index in pauses:
            p=pauses[index]
            if p['active_ns']!=win['deadline_ns'] or not 0<=p['started_real_ns']<=p['ended_real_ns']<=t['real_elapsed_ns']:
                raise ValueError('Assisted pause does not match its fixed cutoff')
        end=win.get('committed_active_ns')
        if (win['status']!='committed' or type(end) is not int or end<win['open_ns'] or
            end>win['close_ns'] or win['turn']!=inherited+seen+1 or
            (inherited and win.get('new_round')!=seen+1)):
            raise ValueError('Turn committed outside its once-only schedule')
        record=r['turns'][inherited+seen];seen+=1
        if record['checkpoint_sha256']!=win['checkpoint_sha256'] or win.get('season',record['season'])!=record['season']:
            raise ValueError('Window journal does not seal the same state or calendar')
        if set(win['seats'])!=set(SEATS):raise ValueError('Incomplete seat receipt')
        for s in SEATS:
            status=win['seats'][s];d=record['decisions'][s];assignment=t['assignments'][s]
            verify_decision(d,record['observations'][s],assignment)
            decision_status='eliminated' if d.get('source')=='inactive' else d.get('clock_status')
            if decision_status!=status['status'] or status['observation_sha256']!=engine.digest(record['observations'][s]):
                raise ValueError('Decision receipt differs from frozen observation')
            received_count+=bool(status.get('reply_received'))
            if status['status']=='accepted':
                accepted_count+=1
                received=status['received_active_ns']
                assisted=assignment['mode']=='manual' and index in pauses and status.get('assisted') is True
                due=status.get('adapter_deadline_ns',win['deadline_ns'])
                if (type(due) is not int or not win['opened_active_ns']<=due<=win['deadline_ns']
                    or type(received) is not int or not win['opened_active_ns']<=received<=end
                    or (received>=due and not assisted)):
                    raise ValueError('Late response was improperly accepted')
            else:holds_count+=1
    if (t['accepted_decisions'],t['recorded_holds'],t['received_decisions'],t['opened_windows'],t['missed_windows'])!=(
        accepted_count,holds_count,received_count,opened_count,missed_count):
        raise ValueError('Timed receipt window or action totals are inconsistent')
    if seen!=len(r['turns'])-inherited or seen!=t['committed_rounds'] or (t['status']=='ended' and len(t['windows'])!=cfg.count):
        raise ValueError('Missing or duplicated timed windows')
    final=r['turns'][-1]['after'] if inherited+seen else r['initial']
    if t['final_state_sha256']!=engine.digest(final) or t['unfinished']!=unfinished(final):
        raise ValueError('Invalid final state seal or obligation snapshot')
    return True


def unfinished(w):
    """Final unresolved inventory from available engine ledgers, without inference."""
    live_status={'active','open','proposed','pending','in-transit','held','outbound','accepted','breached','in_transit','shipping','paused','offered','authorized','awaiting_consent','moving','booked','building','queued','rivalry'}
    def relevant(d):
        return type(d) is dict and d.get('status','active') in live_status
    advanced=any(k in w for k in ('federation','watershed','civic_network','guild_placements'))
    if advanced:
        live_status.update(('traveling','winding_down'))
    take={}
    for name in ('offers','treaties'):
        take[name]=[copy.deepcopy(x) for x in w.get(name,[]) if relevant(x)]
    books=(
        ('civic','cargo'),('civic','projects'),('diplomacy','covenants'),('transport','offers'),('transport','freight'),
        ('migration','requests'),('arbitration','cases'),('politics','terms'),('politics','relations'))
    if advanced:
        books+=(('watershed','permits'),('federation','charters'),('federation','petitions'),('civic_network','charters'))
    for outer,inner in books:
        if (outer,inner) in (('watershed','permits'),('federation','charters'),('federation','petitions'),('civic_network','charters')) and outer not in w:
            continue
        rows=w.get(outer,{}).get(inner,{})
        if type(rows) is dict: take[f'{outer}.{inner}']={k:copy.deepcopy(v) for k,v in rows.items() if relevant(v)}
        if type(rows) is list: take[f'{outer}.{inner}']=[copy.deepcopy(v) for v in rows if relevant(v)]
    return take


def governed(w,s):
    return w.get('politics',{}).get('charters',{}).get(s,{}).get('status','active')=='active'


def require_unforked_scenario(c):
    if 'lineage' in c:
        raise ValueError('Timed replay forks are preview-only; this runner must not count inherited turns on a new clock')


class Runner:
    def __init__(self,folder,c,schedule,assignments,pins,adapters,clock=None,*, testing=False, resume=False,verified_fork=None,native_session=None):
        self.fork=verified_fork
        if self.fork is None:
            require_unforked_scenario(c)
        else:
            # A genuinely executable testing/on-device engineering path, not a
            # way to earn unattested live receipts with injected mock callbacks.
            if not testing:
                from timed_fork_native import _NativeSession
                if type(native_session) is not _NativeSession or not native_session._allows(
                        verified_fork,pins,adapters,clock):
                    raise ValueError('Real timed child execution requires the private Studio-local native launch gate')
            if c!=self.fork.config or schedule!=self.fork.schedule or assignments!=self.fork.assignments:
                raise ValueError('Child config, clock, and assignment must match the verified private fork')
            if engine.digest(self.fork.inherited)!=self.fork.manifest['inherited_prefix_sha256']:
                raise ValueError('Fork context inheritance fingerprint changed')
        self.inherited=len(self.fork.inherited) if self.fork else 0
        self.folder=Path(folder);self.path=self.folder/'journal.json'
        self.cfg=c;self.schedule=schedule;self.assignments=copy.deepcopy(assignments);self.adapters=adapters
        self.clock=StudioClock() if clock is None else clock
        self.testing=testing
        if not testing:
            require_native_host()
            if type(self.clock) is not StudioClock:
                raise ValueError('Real clock runs require the verified Mac Studio clock')
        if not testing and schedule.preset_minutes is not None and any(
            x.get('mode')=='fixture' for x in assignments.values()):
            raise ValueError('Authored/mock fixture adapters cannot earn real preset receipts')
        if schedule.count+self.inherited>c['turns']:raise ValueError('Scenario seasons must cover the full schedule')
        if set(assignments)!=set(SEATS) or any(x.get('mode') not in ('manual','local','hosted','fixture') or
                type(x.get('model')) is not str or not x['model'] for x in assignments.values()):
            raise ValueError('Four exact versioned seat assignments are required')
        manual={s for s in SEATS if assignments[s]['mode']=='manual'}
        if bool(manual)!=(schedule.policy!='automatic'):
            raise ValueError('Manual seats require assisted or explicit strict-manual clock')
        if set(adapters)!=set(SEATS)-manual:raise ValueError('Assign exactly one adapter per automatic seat')
        guard={'scenario_sha256':engine.digest(engine.scenario_state(c)), 'schedule':schedule.__dict__,
               'assignments':assignments,'source':pins,'evidence':'synthetic' if testing else 'studio-real-clock'}
        if self.fork:guard['fork_ancestry_sha256']=engine.digest(self.fork.manifest)
        if self.path.exists()!=resume:raise ValueError('Use --resume only for an existing timed journal')
        self.queue=Queue();self.running={}
        self.cursors={};self.mono_origins={}
        if resume:
            self.j=read(self.path)
            if self.j['guard']!=guard:raise ValueError('Frozen timed run pins do not match')
            prefix=copy.deepcopy(self.fork.inherited) if self.fork else []
            records=[read(self._recordfile(x['turn'])) for x in self.j['windows'] if x['status']=='committed']
            if self.fork:self._check_child_journal(records)
            self.records=prefix+records
            self.world=engine.resume(c,self.records)
            if self.fork and self.j['pending']:
                step=len(self.records)
                expected={s:engine.observe(c,self.world,s,step) for s in SEATS}
                if self.j['pending']['turn']!=step+1 or self.j['pending']['observations']!=expected:
                    raise ValueError('Pending child observations are not from the restored boundary')
            if self.j['status'] not in ('ended','terminal'):
                anchor=self.j['updated'];now=self.clock.sample()
                down=elapsed(anchor,now)
                recovering={'sample':now,'since':anchor,'downtime_ns':down,
                            'boot_crossing':anchor['boot']!=now['boot'],'policy':schedule.policy}
                self.j['recoveries'].append(recovering)
                if schedule.policy=='assisted' and not self.j['paused']:
                    self.j['pause_deduct_ns']+=down
                p=self.j['pending']
                if p:
                    recovering['window_index']=p['index']
                    recovering['recovered_accepted']=[s for s,x in p['seats'].items() if x['status']=='accepted']
                    for s,x in p['seats'].items():
                        if x['status']=='started':x.update(status='interrupted_call',error='Uncertain prior call; no automatic resend')
                self._save()
        else:
            self.records=copy.deepcopy(self.fork.inherited) if self.fork else []
            self.world=engine.resume(c,self.records) if self.fork else engine.start(c)
            now=self.clock.sample()
            self.j={'schema_version':2 if self.fork else 1,'guard':guard,'run_id':uuid4().hex,'origin':now,
                    'updated':now,'pause_deduct_ns':0,'paused':None,'pauses':[],'recoveries':[],
                    'status':'active','pending':None,'windows':[]}
            self._save()

    def _check_child_journal(self,records):
        if self.j.get('schema_version')!=2:raise ValueError('An exact child journal version is required')
        seen=0
        for n,win in enumerate(self.j['windows']):
            if any(win.get(k)!=v for k,v in self.schedule.window(n).items()):
                raise ValueError('Child window no longer matches its independent schedule')
            if win['status']=='missed' and win['turn'] is None:continue
            if win['status']!='committed' or win['turn']!=self.inherited+seen+1 or win.get('new_round')!=seen+1:
                raise ValueError('Child journal contains an invalid committed world offset')
            x=records[seen];seen+=1
            if x['turn']!=win['turn'] or x['checkpoint_sha256']!=win['checkpoint_sha256']:
                raise ValueError('Child committed round changed after journaling')
            opened=win['opened_active_ns']; done=win['committed_active_ns']
            if not win['open_ns']<=opened<win['deadline_ns'] or not opened<=done<=win['close_ns']:
                raise ValueError('Child history timing changed after journaling')
            if set(win['seats'])!=set(SEATS):
                raise ValueError('Child committed receipt omitted a seat')
            for s in SEATS:
                verify_decision(x['decisions'][s],x['observations'][s],self.assignments[s])
                d=x['decisions'][s];claimed='eliminated' if d.get('source')=='inactive' else d.get('clock_status')
                if win['seats'][s]['observation_sha256']!=engine.digest(x['observations'][s]) or claimed!=win['seats'][s]['status']:
                    raise ValueError('Child committed receipt does not match its recorded observations')
        if seen!=len(records):raise ValueError('Child journal and its committed round set differ')
        pending=self.j['pending']
        if pending:
            if any(pending.get(k)!=v for k,v in self.schedule.window(len(self.j['windows'])).items()):
                raise ValueError('Recovered pending child window changed its fixed deadline')
            if set(pending['seats'])!=set(SEATS):
                raise ValueError('Child pending window omitted a seat')
            if not pending['open_ns']<=pending['opened_active_ns']<pending['deadline_ns']:
                raise ValueError('Child pending observation has no valid opening time')
            for s,x in pending['seats'].items():
                observed=pending['observations'][s]
                if x.get('observation_sha256')!=engine.digest(observed):
                    raise ValueError('Pending child seat does not bind the stored observation')
                if (x['status']=='accepted')!=bool(x.get('decision')):
                    raise ValueError('Pending child acceptance has no exact response')
                if x.get('decision'):
                    due=x.get('adapter_deadline_ns',pending['deadline_ns'])
                    recv=x.get('received_active_ns')
                    previous_pause=self.j.get('paused')
                    if not (type(due) is int and pending['opened_active_ns']<=due<=pending['deadline_ns']
                            and type(recv) is int and pending['opened_active_ns']<=recv<=pending['close_ns']
                            and (recv<due or (self.assignments[s]['mode']=='manual' and
                                             previous_pause and x.get('assisted') is True))):
                        raise ValueError('Pending child response violates the saved deadline')
                    verify_decision(x['decision'],observed,self.assignments[s])

    def _recordfile(self,n):return self.folder/'turns'/f'{n:03d}.json'

    def _save(self):
        self.j['updated']=self.clock.sample()
        write(self.path,self.j)

    def _times(self,now=None):
        now=self.clock.sample() if now is None else now
        real=elapsed(self.j['origin'],now)
        pause=self.j['paused']
        deducted=self.j['pause_deduct_ns']
        if pause:deducted=max(deducted,real-pause['active_ns'])
        return max(0,real-deducted),real,deducted

    def _adapter_now(self):
        return self.clock.adapter_now() if hasattr(self.clock,'adapter_now') else self.clock.sample()['mono']

    def _request(self,p,s):
        obs=copy.deepcopy(p['observations'][s])
        deadline=self.mono_origins.get(p['index'],self._adapter_now()/S)
        adapter_deadline=p['seats'][s].get('adapter_deadline_ns',p['deadline_ns'])
        deadline-=(p['deadline_ns']-adapter_deadline)/S
        return DecisionRequest(s,p['index'],p['turn'],f"{self.j['run_id']}:{p['index']}:{s}",
                               obs,deadline,engine.prompt(obs))

    def _open(self,index,now_active):
        spec=self.schedule.window(index)
        turn=len(self.records)+1
        observations={s:engine.observe(self.cfg,self.world,s,turn-1) for s in SEATS}
        seats={s:{'status':'waiting','observation_sha256':engine.digest(o)} for s,o in observations.items()}
        for s,x in seats.items():
            if not governed(self.world,s):x['status']='eliminated'
            elif self.assignments[s]['mode']=='manual':x['status']='manual_pending'
            elif s in self.running:x['status']='overlap_hold'
        p={**spec,'turn':turn,'observations':observations,'seats':seats,'opened_active_ns':now_active}
        self.j['pending']=p
        now=self.clock.sample()
        self.mono_origins[index]=(self._adapter_now()+max(0,spec['deadline_ns']-self._times(now)[0]))/S
        self._save()
        self._start_calls(p)

    def _start_calls(self,p):
        dispatch=[s for s,x in p['seats'].items() if x['status']=='waiting']
        active=self._times()[0]
        self.mono_origins.setdefault(p['index'],(self._adapter_now()+max(0,p['deadline_ns']-active))/S)
        for s in dispatch:
            r=p['seats'][s];r['status']='started';r['started_active_ns']=active
            timeout=self.assignments[s].get('timeout_seconds')
            if timeout is not None:r['adapter_deadline_ns']=min(p['deadline_ns'],active+timeout*S)
        if dispatch:self._save()
        for s in dispatch:
            req=self._request(p,s);self.running[s]=p['index']
            Thread(target=self._invoke,args=(req,),daemon=True).start()

    def _invoke(self,req):
        try:d=self.adapters[req.seat](req);error=None
        except Exception as e:d=None;error=type(e).__name__  # avoid archiving credential-bearing URLs/messages
        self.queue.put((req.window_id,req.seat,self.clock.sample(),d,error))

    def _collect(self):
        while True:
            try:index,s,sample,d,error=self.queue.get_nowait()
            except Empty:return
            if self.running.get(s)==index:self.running.pop(s)
            p=self.j['pending']
            if p is None or p['index']!=index or p['seats'][s]['status']!='started':
                self.j.setdefault('discarded_responses',[]).append({'window_index':index,'seat':s,'reason':'closed_window'})
                self._save();continue
            r=p['seats'][s]
            received=self._times(sample)[0] if not self.j['paused'] else elapsed(self.j['origin'],sample)-self.j['pause_deduct_ns']
            r.update(received_active_ns=received,reply_received=error is None)
            due=r.get('adapter_deadline_ns',p['deadline_ns'])
            if received>=due:
                r.update(status='deadline_missed',error='Response returned at or after exclusive deadline')
            elif error:
                r.update(status='provider_failed',error=error)
            else:
                try:
                    d=copy.deepcopy(d)
                    if d.get('source')=='fallback':d['clock_status']='rejected'
                    else:d['clock_status']='accepted'
                    verify_decision(d,p['observations'][s],self.assignments[s])
                    engine.digest(d)
                except (ValueError,AttributeError,TypeError,KeyError,OverflowError):
                    r.update(status='rejected',error='Automatic reply failed canonical validation')
                else:r.update(status=d['clock_status'],decision=d)
            self._save()

    def manual_prompts(self):
        p=self.j['pending']
        if not p:return {}
        return {s:{'request_id':r.request_id,'turn':r.turn,'seat':s,'canonical_prompt':r.canonical_prompt,
                   'deadline_active_ns':p['deadline_ns'],'assisted_pause':bool(self.j['paused'])}
                for s in SEATS if p['seats'][s]['status']=='manual_pending'
                for r in [self._request(p,s)]}

    def submit(self,s,request_id,text):
        p=self.j['pending']
        if p is None or s not in SEATS or p['seats'][s]['status']!='manual_pending':
            raise ValueError('Seat has no pending manual request')
        req=self._request(p,s)
        if req.request_id!=request_id:raise ValueError('Stale or misassigned reply')
        assisted=self.schedule.policy=='assisted'
        active=self._times()[0]
        if active>=p['deadline_ns']:
            if not assisted or not self.j['paused']:raise ValueError('Manual deadline elapsed')
        r=p['seats'][s];prior=r.setdefault('manual_rejected',[])
        if len(prior)>=20:raise ValueError('Manual invalid reply cap reached')
        try:d=canonical_decision(req,text,assignment=self.assignments[s],attempts=prior)
        except (ValueError,KeyError,TypeError) as e:
            if type(text) is str and len(text.encode('utf-8'))<=MAX_REPLY:
                prior.append({'input':req.canonical_prompt,'output':text,'transport':'user-pasted',
                              'error':str(e)[:300],'error_kind':'manual-validation'})
                self._save()
            raise
        d['clock_status']='accepted'
        r.update(status='accepted',decision=d,received_active_ns=active,assisted=bool(self.j['paused']),reply_received=True)
        self._save()

    def _miss(self,spec,reason,p=None):
        if self.j['paused']:raise ValueError('Paused session cannot lose a window')
        r={**{k:spec[k] for k in ('index','open_ns','deadline_ns','close_ns')},
           'turn':None,'status':'missed','reason':reason}
        if p:r['observed_but_uncommitted']=p
        self.j['windows'].append(r);self.j['pending']=None
        self._save()

    def _resolve(self,p):
        d={}
        for s,x in p['seats'].items():
            st=x['status'];o=p['observations'][s]
            if st=='eliminated':
                import politics
                d[s]=politics.inactive_decision(o)
            elif x.get('decision'):d[s]=x['decision']
            else:d[s]={'source':'fallback','clock_status':st,'action':engine.fallback(o),
                'attempts':[{'input':engine.prompt(o),'error':x.get('error',st),'error_kind':st}]}
        i=len(self.records)
        record=engine.record(self.cfg,self.world,d,i)
        if record['observations']!=p['observations']:raise ValueError('Frozen observations changed before neutral resolution')
        self._recordfile(i+1).parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        write(self._recordfile(i+1),record)
        finish=self._times()[0]
        if finish>p['close_ns']:
            self._miss(p,'resolution_overrun_or_outage',p);return
        rr={k:v for k,v in p.items() if k not in ('observations','seats')}
        rr.update(status='committed',committed_active_ns=finish,checkpoint_sha256=record['checkpoint_sha256'],season=record['season'],
             seats={s:{k:v for k,v in x.items() if k not in ('decision','manual_rejected')} for s,x in p['seats'].items()})
        if self.fork:rr['new_round']=i+1-self.inherited
        self.j['pending']=None;self.j['windows'].append(rr)
        self._save()
        self.records.append(record);self.world=record['after']
        if not self.testing:
            print('Timed window',p['index']+1,'committed turn',i+1,{s:x['status'] for s,x in rr['seats'].items()},flush=True)

    def tick(self):
        """Advance only what is available, without sleeping. Caller holds exclusive lock."""
        self._collect()
        if self.j['status'] in ('ended','terminal'):return self.j['status']
        p=self.j['pending'];active,real,deducted=self._times()
        if not self.j['paused'] and not any(governed(self.world,s) for s in SEATS):
            self._seal('terminal');return 'terminal'
        if p:
            pending=[s for s,x in p['seats'].items() if x['status']=='manual_pending']
            if self.j['paused'] and not pending:
                pause=self.j['paused'];self.j['paused']=None;self.j['status']='active'
                self.j['pause_deduct_ns']=deducted
                self.j['pauses'].append({**pause,'ended_real_ns':real})
                self._save()
            elif self.j['paused']:return 'paused'
            if active>=p['close_ns'] and self.schedule.policy!='assisted':
                self._miss(p,'window_expired_before_commit',p);return 'active'
            for x in p['seats'].values():
                if x['status']=='started' and active>=x.get('adapter_deadline_ns',p['deadline_ns']):
                    x.update(status='deadline_missed')
            if active>=p['deadline_ns']:
                for x in p['seats'].values():
                    if x['status'] in ('waiting','started'):x.update(status='deadline_missed')
                if pending and self.schedule.policy=='assisted':
                    pause_real=p['deadline_ns']+deducted
                    self.j.update(paused={'window_index':p['index'],'started_real_ns':pause_real,
                                         'active_ns':p['deadline_ns']},status='paused')
                    self._save();return 'paused'
                for s in pending:p['seats'][s].update(status='deadline_missed')
            if all(x['status'] in FINISHED for x in p['seats'].values()):
                self._resolve(p)
            elif any(x['status']=='waiting' for x in p['seats'].values()):
                self._start_calls(p)
            return self.j['status']
        index=len(self.j['windows'])
        while index<self.schedule.count:
            spec=self.schedule.window(index)
            if active>=spec['deadline_ns']:
                self._miss(spec,'window_missed_while_interrupted');index+=1;continue
            if active>=spec['open_ns']:self._open(index,active)
            break
        if active>=self.schedule.duration_ns:
            self._seal('ended')
        return self.j['status']

    def _seal(self,status):
        active,real,deducted=self._times()
        self.j.update(status=status,sealed_active_ns=min(active,self.schedule.duration_ns),
                      sealed_real_ns=real,sealed_paused_ns=deducted)
        self._save()

    def receipt(self):
        if self.j['status'] not in ('ended','terminal'):raise ValueError('Finish the match before sealing a receipt')
        windows=copy.deepcopy(self.j['windows'])
        observed=[x['seats'] for x in windows if x['status']=='committed']
        receipt={'schema_version':2 if self.fork else 1,'sealed':True,'run_id':self.j['run_id'],'host':socket.gethostname(),
                'evidence':self.j['guard']['evidence'],'status':self.j['status'],
                'schedule':self.schedule.__dict__,'assignments':self.assignments,
                'scheduled_windows':self.schedule.count,'opened_windows':sum(x['status']=='committed' or 'observed_but_uncommitted' in x for x in windows),
                'committed_rounds':len(self.records)-self.inherited,'missed_windows':sum(x['status']=='missed' for x in windows),
                'received_decisions':sum(bool(x.get('reply_received')) for row in observed for x in row.values()),
                'accepted_decisions':sum(x['status']=='accepted' for row in observed for x in row.values()),
                'recorded_holds':sum(x['status']!='accepted' for row in observed for x in row.values()),
                'active_elapsed_ns':self.j['sealed_active_ns'],'real_elapsed_ns':self.j['sealed_real_ns'],
                'paused_elapsed_ns':self.j['sealed_paused_ns'],'pauses':self.j['pauses'],'recoveries':self.j['recoveries'],
                'origin':self.j['origin'],'sealed_sample':self.j['updated'],
                'discarded_responses':self.j.get('discarded_responses',[]),
                'runtime_pins':self.j['guard']['source'],'final_state_sha256':engine.digest(self.world),
                'unfinished':unfinished(self.world),'windows':windows}
        if self.fork:receipt['inherited_rounds']=self.inherited
        return receipt

    def export(self):
        receipt=self.receipt()
        labels={s:x.get('label',x['model']) for s,x in self.assignments.items()}
        if self.fork:
            from timed_fork_runner import MODE, verify_artifact
            r=engine.make_replay(self.cfg,labels,self.records,MODE,{'timed':receipt,'fork':self.fork.manifest})
            verify_artifact(r,self.fork.ancestor_path,allow_native=not self.testing)
        else:
            r=engine.make_replay(self.cfg,labels,self.records,'timed-models',{'timed':receipt})
            engine.verify(r)
        write(self.folder/'replay.json',r)
        write(self.folder/'clock-receipt.json',{**receipt,'replay_sha256':r['replay_sha256']})
        return r

def read_clock_status(folder, *, process_running=None, clock=None):
    """Sanitized Studio HUD signal only. Never expose pending, assignments, or any model text."""
    j=read(Path(folder)/'journal.json')
    clock=StudioClock() if clock is None else clock
    schedule=Schedule(**j['guard']['schedule'])
    status=j['status'];done=status in ('ended','terminal')
    if done:
        active=j['sealed_active_ns'];real=j['sealed_real_ns'];paused=j['sealed_paused_ns']
    else:
        latest=clock.sample()
        if j['origin'].get('clock_source')!=latest.get('clock_source'):
            raise ValueError('HUD is unavailable for an older clock epoch')
        real=elapsed(j['origin'],latest)
        paused=j['pause_deduct_ns']
        if j['paused']:paused=max(paused,real-j['paused']['active_ns'])
        if process_running is False:
            status='interrupted'
            if schedule.policy=='assisted' and not j['paused']:
                paused+=elapsed(j['updated'],latest)
        active=max(0,min(schedule.duration_ns,real-paused))
    committed_windows=[w for w in j['windows'] if w['status']=='committed']
    committed=len(committed_windows)
    reported=committed_windows[-1].get('season') if committed else None
    return {'schema_version':1,'status':status,'clock_policy':schedule.policy,
            'scheduled_windows':schedule.count,'committed_rounds':committed,
            'duration_ns':schedule.duration_ns,'active_elapsed_ns':active,
            'paused_elapsed_ns':paused,'real_elapsed_ns':real,
            'remaining_ns':max(0,schedule.duration_ns-active),
            'settlement_season':reported or (f"{('Spring','Summer','Autumn','Winter')[(committed-1)%4]} · Year {(committed-1)//4+1}"
              if committed else None)}


def _manual_io(r):
    """A private Studio-only mailbox. A single file per request contains exact pasted text."""
    if not any(x['mode']=='manual' for x in r.assignments.values()):return
    box=r.folder/'manual';box.mkdir(mode=0o700,exist_ok=True)
    prompts=r.manual_prompts()
    write(box/'pending.json',{'status':r.j['status'],'requests':prompts})
    for s,p in prompts.items():
        stem=p['request_id'].replace(':','-')
        path=box/f'{stem}.reply.json'
        if not path.is_file():continue
        try:
            if path.stat().st_size>MAX_REPLY*7:raise ValueError('Paste file is too large')
            data=read(path)
            if set(data)!={'request_id','seat','reply'} or data['seat']!=s:
                raise ValueError('Paste envelope has missing or misassigned fields')
            r.submit(s,data['request_id'],data['reply'])
        except (ValueError,TypeError,KeyError,UnicodeError) as e:
            write(box/f'{stem}.error.json',{'request_id':p['request_id'],'error':str(e)[:300]})
            path.replace(box/f'{stem}.rejected.json')
        else:
            path.replace(box/f'{stem}.saved.json')
            (box/f'{stem}.error.json').unlink(missing_ok=True)


def _next_tick(r):
    pending=r.j['pending'];active,_,_=r._times()
    if pending and not r.j['paused']:
        return max(.002,min(.15,(pending['deadline_ns']-active)/S))
    if not pending:
        idx=len(r.j['windows'])
        at=r.schedule.window(idx)['open_ns'] if idx<r.schedule.count else r.schedule.duration_ns
        return max(.002,min(.25,(at-active)/S))
    return .25


def run(folder,c,schedule,assignments,pins,adapters,clock=None,*,testing=False,resume=False,already_locked=False,interrupt_after_windows=None,verified_fork=None,native_session=None):
    lock=exclusive(folder) if not already_locked else ExitStack()
    with lock:
        if interrupt_after_windows is not None and not 1<=interrupt_after_windows<schedule.count:
            raise ValueError('Engineering interruption must leave one or more planned windows')
        r=Runner(folder,c,schedule,assignments,pins,adapters,clock,testing=testing,resume=resume,verified_fork=verified_fork,native_session=native_session)
        while True:
            r.tick()
            _manual_io(r)
            if r.j['status'] in ('ended','terminal'):
                return r.export()
            if interrupt_after_windows is not None and len(r.j['windows'])>=interrupt_after_windows:
                return None  # intentional test interruption; journal persists, no receipt exists
            remaining=_next_tick(r)
            r.clock.wait(remaining)


def source_pins():
    # Includes rules, adapters, all interpreter/validator files, and native bridge.
    from live import sha
    paths={x.name:sha(x) for x in sorted(ROOT.glob('*.py'))}
    paths['../match.py']=sha(ROOT.parent/'match.py')
    paths['../sim.py']=sha(ROOT.parent/'sim.py')
    return paths


def main(argv=None):
    from live import MODELS, choose, pins, server
    from studio_timed_lease import acquire as acquire_studio_lease
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--preset',type=int,choices=PRESETS)
    p.add_argument('--setup',type=Path,help='Use a validated v2 Studio match setup (local/manual only)')
    p.add_argument('--smoke-seconds',type=int,help='Real short preflight, never a preset receipt')
    p.add_argument('--cadence',type=int)
    p.add_argument('--resolution-budget',type=int,default=5)
    p.add_argument('--scenario',type=Path)
    p.add_argument('--folder',type=Path,required=True)
    p.add_argument('--resume',action='store_true')
    p.add_argument('--interrupt-after-windows',type=int,help='Engineering restart test; no receipt is sealed at interruption')
    p.add_argument('--assignments',type=Path,help='Schema 1 four local/manual seats and exact labels, no secrets')
    p.add_argument('--strict-manual',action='store_true')
    args=p.parse_args(argv)
    problem=native_host_problem()
    if problem:p.error(problem)
    assignment={s:{'mode':'local','provider':'llama.cpp',
                    'model':m,'label':l,'seed_base':seed}
                for s,(m,l,seed) in MODELS.items()}
    if args.setup is not None:
        if any(v is not None for v in (args.assignments,args.scenario,args.preset,args.smoke_seconds,args.cadence)) or args.strict_manual or args.resolution_budget!=5:
            p.error('--setup owns scenario, assignment, duration and clock options')
        from match_setup import normalize
        try:setup=normalize(read(args.setup))
        except (ValueError,OSError,TypeError) as e:p.error(str(e))
        if any(x['mode']=='hosted' for x in setup['seats'].values()):
            p.error('Hosted seats require a separately authorized injected adapter and approved spend ceiling; no provider called')
        args.scenario=(ROOT/setup['scenario']).resolve()
        if args.scenario.parent!=ROOT:p.error('Use a scenario file inside the pinned Studio source directory')
        args.preset=setup['duration_minutes'];args.cadence=setup['cadence_seconds']
        args.strict_manual=any(x['mode']=='manual' for x in setup['seats'].values()) and setup['manual_policy']=='strict'
        refs={m:l for m,l,_ in MODELS.values()}
        for s,x in setup['seats'].items():
            label=refs[x['model']] if x['mode']=='local' else f"{x['provider']} / {x['model']} (operator-declared)"
            assignment[s]={**x,'label':label,**({'seed_base':MODELS[s][2]} if x['mode']=='local' else {})}
    else:
        setup=None
    if args.scenario is None:p.error('Specify --scenario or --setup')
    if args.assignments:
        raw=read(args.assignments)
        if (type(raw) is not dict or set(raw)!={'schema_version','seats'} or
            raw['schema_version']!=1 or set(raw['seats'])!=set(SEATS)):
            p.error('Assign all four seats using schema_version 1')
        for s,expected in raw['seats'].items():
            if expected.get('mode')=='local' and set(expected)=={'mode','model'}:
                refs={m:l for m,l,_ in MODELS.values()}
                m=expected['model']
                if m not in refs:p.error(f'{s} is not an installed local model')
                assignment[s].update(model=m,label=refs[m])
            elif (expected.get('mode')=='manual' and set(expected)=={'mode','provider','model'}
                and all(type(expected[k]) is str and 1<=len(expected[k].strip())<=80
                and expected[k]==expected[k].strip() and not any(ord(i)<32 for i in expected[k])
                for k in ('provider','model'))):
                assignment[s]={**expected,'label':f"{expected['provider']} / {expected['model']} (operator-declared)"}
            else:p.error(f'{s}: timed CLI only opens configured local servers and generic manual paste')
    has_manual=any(x['mode']=='manual' for x in assignment.values())
    if args.strict_manual and not has_manual:p.error('Strict manual mode requires a manual seat')
    policy=('strict-manual' if args.strict_manual else 'assisted') if has_manual else 'automatic'
    try:
        schedule=(Schedule(args.smoke_seconds*S,(args.cadence or 20)*S,args.resolution_budget*S,policy)
                  if args.smoke_seconds is not None else Schedule.preset(args.preset or 30,args.cadence,args.resolution_budget,policy))
        c=engine.load_config(args.scenario)
        require_unforked_scenario(c)
        if c['turns']<schedule.count:raise ValueError(f'Scenario needs at least {schedule.count} seasons')
        local={s:(x['model'],x['label'],x['seed_base']) for s,x in assignment.items() if x['mode']=='local'}
        frozen={'assignments_schema_version':2 if setup is not None else 1,'scenario_file':str(args.scenario.resolve()),
                'sources':source_pins(),'local':pins(args.scenario,c['turns'],local) if local else None}
        if setup is not None:frozen['setup_sha256']=engine.digest(setup)
        with acquire_studio_lease(ROOT.parent,consume_handoff=True), exclusive(args.folder), ExitStack() as stack:
            urls={m:stack.enter_context(server(m,args.folder/'local-logs')) for m in sorted({x[0] for x in local.values()})}
            def bind(m,l,seed):
                return lambda req: choose(urls[m],l,seed+17*(req.turn-1),req.observation,req.deadline_monotonic)
            adapters={s:bind(*x) for s,x in local.items()}
            print('Studio preflight passed:',schedule.__dict__,flush=True)
            r=run(args.folder,c,schedule,assignment,frozen,adapters,resume=args.resume,already_locked=True,
                  interrupt_after_windows=args.interrupt_after_windows)
        if r is None:
            print('Deliberately interrupted with a durable journal; no receipt sealed.',flush=True)
            return 75
        receipt=r['runtime']['timed']
        print(json.dumps({k:v for k,v in receipt.items() if k.endswith('elapsed_ns') or k.endswith('windows') and k!='windows' or k in ('committed_rounds','accepted_decisions','recorded_holds','status')},sort_keys=True),flush=True)
    except (ValueError,OSError) as e:p.exit(2,str(e)+'\n')
    return 0

if __name__=='__main__':raise SystemExit(main())
