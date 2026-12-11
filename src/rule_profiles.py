"""Bounded scenario-level authoring of starting allocation and two existing technologies."""
import copy
import society


def prepare(raw):
    if type(raw) is not dict or set(raw)-{'initial_policy','reserve_floor','technologies'}:
        raise ValueError('rule_profile accepts initial_policy, reserve_floor and technologies')
    out={}
    if 'initial_policy' in raw:
        if raw['initial_policy'] not in society.POLICIES:raise ValueError('Unknown initial distribution policy')
        out['initial_policy']=raw['initial_policy']
    if 'reserve_floor' in raw:
        n=raw['reserve_floor']
        if type(n) is not int or not 0<=n<=30:raise ValueError('Reserve floor must be an integer from 0 to 30')
        out['reserve_floor']=n
    tech=raw.get('technologies',{})
    if type(tech) is not dict or set(tech)-set(society.STUDIES):
        raise ValueError('Technologies may edit soil_study and learning_house')
    if tech:
        out['technologies']={}
    for name,values in sorted(tech.items()):
        ranges={'timber':(0,100),'effort':(1,40),'turns':(1,20),'bonus':(1,6)}
        if type(values) is not dict or set(values)-set(ranges)-{'requires'}:
            raise ValueError('Technology edits accept timber, effort, turns, bonus and requires')
        for k,v in values.items():
            if k=='requires':
                if type(v) is not list or len(v)>1 or any(x not in society.STUDIES or x==name for x in v):
                    raise ValueError('Technology prerequisite must be the other recorded technology or empty')
            else:
                a,b=ranges[k]
                if type(v) is not int or not a<=v<=b:raise ValueError(f'Invalid {k} for {name}')
        out['technologies'][name]=copy.deepcopy(values)
    if all(out.get('technologies',{}).get(name,{}).get('requires') for name in society.STUDIES):
        raise ValueError('Technology prerequisites must not cycle')
    return out


def initialize(w,data):
    for s in sorted(w['society']):
        st=w['society'][s]
        st['profile']=copy.deepcopy(data)
        st['policy']=data.get('initial_policy','balanced')
