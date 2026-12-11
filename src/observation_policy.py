"""Optional recent-history projection applied after constructing a legal menu."""
from collections import Counter
from copy import deepcopy

ACTIVE={'active','offered','pending','approved','in_force','accepted'}

def prepare(raw):
    if type(raw) is not dict or set(raw)!={'schema_version','recent_per_category'} or type(raw['schema_version']) is not int or raw['schema_version']!=1:
        raise ValueError('Observation policy requires v1 and recent_per_category')
    n=raw['recent_per_category']
    if type(n) is not int or not 2<=n<=12:
        raise ValueError('Retain 2–12 recent relationship records per category')
    return deepcopy(raw)

def date(row):
    return max((v for k,v in row.items() if type(v) is int and k in {
        'turn','opened_turn','ended_turn','sent_turn','deliver_turn','created_turn','accepted_turn','start','offer_end','expires'}),default=0)

def apply(obs,cfg):
    n=cfg['recent_per_category'];t=obs['turn'];s=obs['seat'];summary={}
    choices={item.split('@',1)[0] for row in obs['targets'].values() if isinstance(row,list)
             for item in row if isinstance(item,str)}
    def narrow_record(group,kind,standing):
        book=obs.get(group,{}).get(kind)
        if not isinstance(book,dict):return
        must={k for k,v in book.items() if k in choices or standing(v)}
        recent=sorted(book,key=lambda k:(date(book[k]),k),reverse=True)
        keep=must|set(recent[:n])
        gone=[book[k] for k in book if k not in keep]
        if gone:
            obs[group][kind]={k:v for k,v in book.items() if k in keep}
            summary[f'{group}.{kind}']={'omitted':len(gone),'status_counts':dict(sorted(Counter(v.get('status','historical') for v in gone).items()))}
    narrow_record('diplomacy','mail',lambda v:v.get('from')==s and v.get('deliver_turn',0)>t)
    narrow_record('diplomacy','covenants',lambda v:v.get('status') in ACTIVE)
    narrow_record('politics','terms',lambda v:v.get('status') in ACTIVE)
    for group,kind in (('politics','relations'),):
        for row in obs.get(group,{}).get(kind,{}).values():
            past=row.get('history',[])
            if len(past)>n:
                row['older_history_count']=len(past)-n
                row['history']=past[-n:]
    institutions=obs.get('institutions',{})
    hist=institutions.get('history',[])
    if len(hist)>n:
        institutions['history']=hist[-n:]
        summary['institutions.history']={'omitted':len(hist)-n}
    obs['observation_policy']={**cfg,
       'note':'Only recent closed relationship history is detailed. Current commitments, contact, pending deliveries and all legal targets are retained.',
       'summaries':summary}
    return obs
