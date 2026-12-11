"""Versioned, nonsecret setup for a Studio match. No network or credentials."""
import argparse
import json
import math
import re
from pathlib import Path
import seat_plan

DURATIONS=(30,60,90)
PROVIDERS={'OpenAI','Anthropic','Gemini','Grok'}
MANUAL_PROVIDERS=PROVIDERS|{'ChatGPT','Claude','Other'}
BLOCKED=lambda s: isinstance(s,str) and bool(re.search(r'(?i)\b(?:sk-(?:proj-|ant-)?[\w-]{20,}|AIza[\w-]{25,}|xai-[\w-]{20,}|bearer\s+[\w.-]{16,})',s))

def shape(d,keys,label):
    if type(d) is not dict or set(d)!=set(keys):
        raise ValueError(f'{label}: unexpected or missing fields')

def choice_text(s,label,limit=100,pattern=None):
    if not isinstance(s,str) or not s or len(s)>limit or s.strip()!=s or any(ord(c)<32 for c in s) or BLOCKED(s) or (pattern and not re.fullmatch(pattern,s)):
        raise ValueError(f'{label}: invalid label or ID')
    return s

def integer(x,lo,hi,label):
    if type(x) is not int or not lo<=x<=hi:
        raise ValueError(f'{label}: expected integer {lo}–{hi}')
    return x

def initial(duration=60):
    return {'schema_version':2,'duration_minutes':duration,'manual_policy':'assisted','cadence_seconds':55,
            'scenario':'scenario-timed-neutral.json',
            'seats':{s:{'mode':'local','provider':'Studio','model':m,'timeout_seconds':45} for s,m in zip(seat_plan.SEATS,('qwen2.5','llama3.2','llama3.2','qwen2.5'))}}

def normalize(config):
    if type(config) is dict and config.get('schema_version')==1:
        old=seat_plan.normalize(config)
        new=initial()
        for s,x in old['seats'].items():
            new['seats'][s]={**x,'provider':x.get('provider','Studio'),'timeout_seconds':45}
        config=new
    shape(config,('schema_version','duration_minutes','cadence_seconds','manual_policy','scenario','seats'),'match setup')
    if type(config['schema_version']) is not int or config['schema_version']!=2:
        raise ValueError('Match setup schema must be version 2')
    duration=config['duration_minutes']
    if type(duration) is not int or duration not in DURATIONS:
        raise ValueError('Choose 30, 60, or 90 minutes')
    cadence=integer(config['cadence_seconds'],25,55,'cadence')
    if duration*60//cadence>100:
        raise ValueError('This baseline scenario schema supports at most 100 decision windows; increase the cadence')
    policy=config['manual_policy']
    if policy not in ('assisted','strict'):
        raise ValueError('Choose assisted or strict manual timing')
    scenario=choice_text(config['scenario'],'scenario',90,r'scenario[-A-Za-z0-9_]*\.json')
    shape(config['seats'],seat_plan.SEATS,'seat roster')
    out={}
    for s in seat_plan.SEATS:
        item=config['seats'][s]
        mode=item.get('mode') if type(item) is dict else None
        if mode not in ('local','manual','hosted'):
            raise ValueError(f'{s}: choose local, manual or hosted')
        keys=['mode','provider','model','timeout_seconds']
        if mode=='hosted':
            keys+=['max_output_tokens','temperature','credential_ref']
        shape(item,keys,s)
        provider=choice_text(item['provider'],f'{s} provider')
        model=choice_text(item['model'],f'{s} model',100,r'[\w.:/@+ -]+')
        timeout=integer(item['timeout_seconds'],1,cadence-5,f'{s} timeout')
        new={'mode':mode,'provider':provider,'model':model,'timeout_seconds':timeout}
        if mode=='local' and (provider!='Studio' or model not in seat_plan.LOCAL):
            raise ValueError(f'{s}: local snapshot not installed in the validated baseline')
        if mode=='manual' and provider not in MANUAL_PROVIDERS:
            raise ValueError(f'{s}: unsupported manual provider label')
        if mode=='hosted':
            if provider not in PROVIDERS:
                raise ValueError(f'{s}: unsupported hosted provider')
            temp=item['temperature']
            if type(temp) not in (int,float) or not math.isfinite(temp) or not 0<=temp<=2:
                raise ValueError(f'{s}: invalid temperature')
            new.update(temperature=temp,max_output_tokens=integer(item['max_output_tokens'],1,4096,f'{s} output token cap'),
                       credential_ref=choice_text(item['credential_ref'],f'{s} credential reference',64,r'alias:[a-z][a-z0-9_-]*'))
        out[s]=new
    return {'schema_version':2,'duration_minutes':duration,'manual_policy':policy,'cadence_seconds':cadence,'scenario':scenario,'seats':out}

def preflight(config,root=None):
    d=normalize(config)
    root=Path(root or Path(__file__).resolve().parent)
    modes={}; supported={}
    for seat,x in d['seats'].items():
        mode=x['mode']; modes[seat]=mode
        if mode=='local':
            exists=(root.parent/'models'/f"{x['model']}.gguf").is_file()
            supported[seat]='installed locally' if exists else 'local file missing'
        elif mode=='manual': supported[seat]='operator relay; identity self-declared'
        else: supported[seat]='draft only; live adapter, access, and approved cap required'
    count=d['duration_minutes']*60//d['cadence_seconds']
    path=root/d['scenario']
    location=path.is_file() and not path.is_symlink()
    scenario_names={}
    scenario_rounds=None
    if location:
        import engine
        scenario=engine.load_config(path)
        scenario_names=scenario['names']
        scenario_rounds=scenario['turns']
    return {'setup':d,'windows_upper_bound':count,'seat_preflight':supported,
            'scenario_present':location,'scenario_names':scenario_names,'scenario_rounds':scenario_rounds,
            'scenario_can_fit_clock':scenario_rounds is not None and scenario_rounds>=count,
            'hosted_live_ready':False, 'all_local_ready':all(v=='installed locally' for v in supported.values())}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('setup',type=Path,nargs='?')
    args=p.parse_args()
    print(json.dumps(preflight(json.loads(args.setup.read_text()) if args.setup else initial()),indent=2))
