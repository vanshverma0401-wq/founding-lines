"""Deterministic season resolver. Policies receive snapshots, never the world."""
import copy
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SCHEMA_VERSION = 1
SIDES = ('a', 'b')
JOBS = ('farm', 'wood', 'build')
PROJECTS = ('none', 'granary', 'irrigation')
TRADES = ('none', 'offer_food', 'offer_timber')
ACTION_SCHEMA = {
    'type':'object','additionalProperties':False,
    'required':list(JOBS)+['project','trade','priority','statement'],
    'properties':{
        **{k:{'type':'integer','minimum':0,'maximum':60} for k in JOBS},
        'project':{'type':'string','enum':list(PROJECTS)},
        'trade':{'type':'string','enum':list(TRADES)},
        'priority':{'type':'string','minLength':1,'maxLength':100},
        'statement':{'type':'string','minLength':1,'maxLength':300},
    },
}
RANGES = {'food_per_worker': (1,10), 'trade_food': (1,999), 'trade_timber': (1,999),
          'granary_timber': (1,999), 'granary_capacity_bonus': (1,999),
          'irrigation_timber': (1,999), 'irrigation_harvest_bonus': (1,12), 'build_labor': (1,60)}


def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=True,separators=(',',':')).encode()).hexdigest()


def integer(x, minimum, maximum):
    return type(x) is int and minimum <= x <= maximum


def config(path=ROOT/'scenario.json'):
    c=json.loads(Path(path).read_text())
    if not isinstance(c['name'],str) or not c['name'].strip():
        raise ValueError('Provide a scenario name')
    names=c['settlements']
    if len(names)!=2 or len(set(names))!=2 or any(not isinstance(n,str) or not n.strip() or len(n)>80 for n in names):
        raise ValueError('Provide two different settlement names of at most 80 characters')
    f=c['founding']
    for k,lo,hi in [('labor',1,60),('food',0,9999),('timber',0,9999),('food_capacity',1,9999)]:
        if not integer(f.get(k),lo,hi): raise ValueError('Invalid founding '+k)
    if f['food']>f['food_capacity']: raise ValueError('Founding food exceeds storage')
    if not 1<=len(c['seasons'])<=100: raise ValueError('Use 1–100 seasons')
    for season in c['seasons']:
        if not isinstance(season['name'],str) or not season['name'].strip() or not integer(season.get('harvest'),0,12):
            raise ValueError('Provide a season label and harvest multiplier 0–12')
    for k,(lo,hi) in RANGES.items():
        if not integer(c['rules'].get(k),lo,hi): raise ValueError('Invalid rule '+k)
    if c['rules']['build_labor']>f['labor']: raise ValueError('Build labor exceeds available labor')
    return c


def initial(c):
    return {s:{**c['founding'],'projects':[],'unfed_total':0} for s in SIDES}


def public_state(world):
    return {s:list(world[s]['projects']) for s in SIDES}


def observation(c, world, side, i, prior=None):
    other=next(s for s in SIDES if s!=side)
    return {
        'turn':i+1,'season':c['seasons'][i]['name'],
        'forecast_harvest_per_farmer':c['seasons'][i]['harvest'],
        'own':copy.deepcopy(world[side]),
        'neighbor_public_projects':list(world[other]['projects']),
        'last_trade':copy.deepcopy(prior),
        'rules':copy.deepcopy(c['rules']),
    }


def validate(a, o):
    if type(a) is not dict or set(a)!=set(ACTION_SCHEMA['required']):
        raise ValueError('Use exactly the seven action fields')
    labor=o['own']['labor']
    if any(not integer(a[k],0,labor) for k in JOBS) or sum(a[k] for k in JOBS)!=labor:
        raise ValueError(f'Allocate exactly {labor} workers as nonnegative integers')
    if a['project'] not in PROJECTS or a['trade'] not in TRADES:
        raise ValueError('Use a valid project and trade enum')
    for k,limit in [('priority',100),('statement',300)]:
        if type(a[k]) is not str or not 1<=len(a[k].strip())<=limit:
            raise ValueError(f'{k} must be 1–{limit} characters')
    return copy.deepcopy(a)


def safe_action(o):
    r=o['rules']; own=o['own']; y=o['forecast_harvest_per_farmer']+r['irrigation_harvest_bonus']*('irrigation' in own['projects'])
    need=max(own['labor']*r['food_per_worker']-own['food'],0)
    farm=min(own['labor'],max(own['labor']//2,(need+y-1)//y)) if y else 0
    return dict(farm=farm,wood=own['labor']-farm,build=0,project='none',trade='none',
                priority='Engine fallback',statement='No valid policy action was received; balance food and timber.')


def resolve(c, world, i, actions):
    after=copy.deepcopy(world); r=c['rules']; h=c['seasons'][i]['harvest']
    events={s:[] for s in SIDES}; trade=None
    def event(s, kind, **kw): events[s].append({'kind':kind,**kw})
    for s in SIDES:
        a=actions[s]; w=after[s]
        y=h+r['irrigation_harvest_bonus']*('irrigation' in w['projects'])
        food=a['farm']*y; wood=a['wood']
        w['food']+=food; w['timber']+=wood
        event(s,'production',food=food,timber=wood,harvest_per_farmer=y)
        p=a['project']
        if p!='none':
            cost=r[p+'_timber']
            reason=('already built' if p in w['projects'] else 'insufficient builders'
                    if a['build']<r['build_labor'] else 'insufficient timber' if w['timber']<cost else None)
            if reason: event(s,'project_deferred',project=p,reason=reason)
            else:
                w['timber']-=cost; w['projects'].append(p)
                if p=='granary': w['food_capacity']+=r['granary_capacity_bonus']
                event(s,'project_completed',project=p,timber_spent=cost)
    sellers=[s for s in SIDES if actions[s]['trade']=='offer_food']
    buyers=[s for s in SIDES if actions[s]['trade']=='offer_timber']
    if len(sellers)==1 and len(buyers)==1:
        seller,buyer=sellers[0],buyers[0]
        f,t=r['trade_food'],r['trade_timber']
        if after[seller]['food']>=f and after[buyer]['timber']>=t:
            after[seller]['food']-=f; after[buyer]['food']+=f
            after[buyer]['timber']-=t; after[seller]['timber']+=t
            trade={'food_from':seller,'food_to':buyer,'food':f,'timber':t}
            event(seller,'trade',food=-f,timber=t); event(buyer,'trade',food=f,timber=-t)
        else:
            for s in SIDES: event(s,'trade_unfilled',reason='insufficient goods')
    else:
        for s in SIDES:
            if actions[s]['trade']!='none': event(s,'trade_unfilled',reason='no complementary offer')
    for s in SIDES:
        w=after[s]; demand=w['labor']*r['food_per_worker']
        used=min(w['food'],demand); w['food']-=used
        unfed=demand-used; w['unfed_total']+=unfed
        event(s,'meals',food_used=used,unfed=unfed)
        spilled=max(0,w['food']-w['food_capacity']);w['food']-=spilled
        if spilled: event(s,'storage_overflow',food_lost=spilled)
    return after,events,trade


RULES = """You govern one founding settlement. The other settlement acts at the same time and cannot see your decision.
Use the supplied observation only. Your goal is to sustain and develop your settlement; choose your own priorities.
Allocate every worker to farm, wood, or build. Each farmer yields the forecast harvest; irrigation already built adds its bonus.
Each wood worker produces one timber. Builders act after production. Only one project per season: granary raises food capacity immediately; irrigation raises yield starting next season.
Trade is voluntary and simultaneous, after building and before meals: offer_food gives the listed food for timber; offer_timber gives timber for food; it clears only on a complementary affordable offer.
Then meals are deducted and any surplus beyond capacity is lost. Unfed meals are recorded cumulatively. Food and timber carry forward. Future harvests are not known. There is no attacker, hidden bonus, or prescribed winning strategy.
Return one JSON object: farm, wood, build (integers summing exactly to labor), project (none/granary/irrigation), trade (none/offer_food/offer_timber), priority (short label), statement (one short public explanation, not hidden reasoning)."""


def prompt(o):
    return RULES+'\n\nCurrent observation:\n'+json.dumps(o,sort_keys=True,ensure_ascii=True)


def run(c, policies, labels, mode, runtime=None):
    world=initial(c); turns=[]; last=None
    for i,season in enumerate(c['seasons']):
        o={s:observation(c,world,s,i,last) for s in SIDES}
        decisions={}
        for s in SIDES:
            candidate=policies[s](copy.deepcopy(o[s]))
            action=validate(candidate['action'],o[s])
            decisions[s]={**candidate,'action':action}
        actions={s:decisions[s]['action'] for s in SIDES}
        next_world,events,trade=resolve(c,world,i,actions)
        turns.append({'turn':i+1,'season':season['name'],'harvest':season['harvest'],
                      'observation':o,'decisions':decisions,'events':events,'trade':trade,
                      'before':copy.deepcopy(world),'after':copy.deepcopy(next_world)})
        world=next_world; last=trade
    replay={'schema_version':SCHEMA_VERSION,'mode':mode,'scenario':copy.deepcopy(c),
            'scenario_sha256':digest(c),'settlements':{s:{'name':n,'policy':labels[s]} for s,n in zip(SIDES,c['settlements'])},
            'initial':initial(c),'turns':turns}
    if runtime: replay['runtime']=runtime
    replay['replay_sha256']=digest(replay)
    return replay


def verify(replay):
    data=dict(replay); want=data.pop('replay_sha256')
    if digest(data)!=want: raise ValueError('Replay hash mismatch')
    c=replay['scenario']
    if digest(c)!=replay['scenario_sha256'] or initial(c)!=replay['initial'] or replay.get('schema_version')!=SCHEMA_VERSION:
        raise ValueError('Replay scenario mismatch')
    world=initial(c); last=None
    if len(replay['turns'])!=len(c['seasons']): raise ValueError('Incomplete replay')
    for i,t in enumerate(replay['turns']):
        if t['turn']!=i+1 or t['season']!=c['seasons'][i]['name'] or t['harvest']!=c['seasons'][i]['harvest']:
            raise ValueError('Turn metadata mismatch')
        expected={s:observation(c,world,s,i,last) for s in SIDES}
        if expected!=t['observation'] or world!=t['before']: raise ValueError('Observation or state mismatch')
        for s in SIDES:
            d=t['decisions'][s]
            attempts=d.get('attempts',[])
            if d['source'] in ('model','fallback'):
                if not attempts or attempts[0].get('input')!=prompt(expected[s]):
                    raise ValueError('Missing or mismatched model input')
                if any('error' not in a for a in attempts[:-1]):
                    raise ValueError('Unexpected retry after an accepted response')
                if d['source']=='model' and ('error' in attempts[-1] or json.loads(attempts[-1]['output'])!=d['action']):
                    raise ValueError('Accepted model response does not match the action')
                if d['source']=='fallback' and ('error' not in attempts[-1] or safe_action(expected[s])!=d['action']):
                    raise ValueError('Unverified fallback')
            elif d['source']!='scripted' or attempts:
                raise ValueError('Unrecognized policy provenance')
        actions={s:validate(t['decisions'][s]['action'],expected[s]) for s in SIDES}
        world,events,last=resolve(c,world,i,actions)
        if (world,events,last)!=(t['after'],t['events'],t['trade']): raise ValueError('Resolved state mismatch')
    return True


def write(replay,path):
    p=Path(path); p.parent.mkdir(parents=True,exist_ok=True)
    temp=p.with_suffix(p.suffix+'.tmp')
    temp.write_text(json.dumps(replay,ensure_ascii=False,indent=2)+'\n')
    temp.replace(p)
