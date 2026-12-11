"""Credential-free human selection of each governor model before a new run."""
from pathlib import Path
import json

SEATS=('a','b','c','d')
LOCAL={'qwen2.5':'Qwen2.5 3B Instruct','llama3.2':'Llama 3.2 3B Instruct'}
MANUAL={'ChatGPT','Claude'}


def normalize(x):
    if type(x) is not dict or set(x)!={'schema_version','seats'} or type(x['schema_version']) is not int or x['schema_version']!=1:
        raise ValueError('Model assignment must use schema_version 1 and contain seats')
    raw=x['seats']
    if type(raw) is not dict or set(raw)!=set(SEATS):
        raise ValueError('Assign a model to each seat: a, b, c and d')
    out={}
    for seat in SEATS:
        v=raw[seat]
        if type(v) is not dict:raise ValueError(f'{seat}: expected a model assignment')
        mode=v.get('mode');label=v.get('model')
        if type(label) is not str or not 1<=len(label.strip())<=80 or any(ord(a)<32 for a in label):
            raise ValueError(f'{seat}: enter a short exact model label')
        if mode=='local':
            if set(v)!={'mode','model'} or label not in LOCAL:raise ValueError(f'{seat}: choose an installed local model')
            out[seat]={'mode':'local','model':label}
        elif mode=='manual':
            if set(v)!={'mode','provider','model'} or v['provider'] not in MANUAL:raise ValueError(f'{seat}: choose ChatGPT or Claude for manual relay')
            out[seat]={'mode':'manual','provider':v['provider'],'model':label.strip()}
        else:raise ValueError(f'{seat}: choose local or manual')
    return {'schema_version':1,'seats':out}


def load(path):
    return normalize(json.loads(Path(path).read_text()))


def labels(plan):
    return {s:LOCAL[v['model']] if v['mode']=='local' else
              f"{v['provider']} / {v['model']} (manual relay)"
            for s,v in plan['seats'].items()}


def parse_pasted_reply(raw):
    """Accept literal JSON or exactly one standard fenced JSON block."""
    raw=raw.strip()
    if raw.startswith('```'):
        rows=raw.splitlines()
        if len(rows)<3 or rows[0].lower().strip() not in ('```','```json') or rows[-1].strip()!='```':
            raise ValueError('Use one complete JSON response block')
        raw='\n'.join(rows[1:-1])
    return json.loads(raw)
