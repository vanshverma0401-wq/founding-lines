"""Authored local election, title, appeal, and subsequent eligibility."""
import engine as e
PLAN={
 1:{'a':('nominate_delegate','a-hearth',0)},
 2:{'a':('expand','t-06-05',2)},
 5:{'a':('register_title','t-06-05@commons',1)},
 6:{'a':('nominate_delegate','a-river',0)},
 7:{'a':('plant','t-06-05',2)},
 8:{'a':('appeal_title','t-06-05',0)},
 12:{'a':('plant','t-06-05',2)},
}
def fixture(hardship=True):
    data=e.scenario_state(e.load_config(e.ROOT/'scenario-completion.json'))
    data.update(title='Working Lands • A Municipal Appeal',turns=13,drought_turns=[8,9,10,11],
                extended=True,society=True,jurisdiction=True)
    c=e.prepare(data);w=e.start(c);ts=[]
    for i in range(c['turns']):
        ds={}
        for s in e.SEATS:
            order,target,effort=PLAN.get(i+1,{}).get(s,('none','',0));n=w['seats'][s]['workers']
            farm=min(0 if s=='a' and i+1 in ((6,7,8,9,10,11) if hardship else (8,9,10,11)) else 8,n-effort)
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=order,target=target,farm=farm,
                wood=n-effort-farm,effort=effort,priority='Authored local government',statement='Fictional procedural test.')}
        t=e.record(c,w,ds,i);w=t['after'];ts.append(t)
    r=e.make_replay(c,{s:'Authored fixture' for s in e.SEATS},ts,'scripted',
                   {'machine':'reference-host.local','purpose':'land registration, election, succession and hardship appeal'})
    e.verify(r);return r
if __name__=='__main__':
    import sys
    hard='--no-hardship' not in sys.argv
    r=fixture(hard);e.write(r,e.ROOT/'replays'/('scripted-jurisdiction.json' if hard else 'scripted-jurisdiction-denied.json'));print(r['replay_sha256'])
    for t in r['turns']:
        es=[(x['kind'],x['seat'],x.get('text')) for x in t['events'] if x['kind'].startswith(('field_deferred','municipal','land_'))]
        if es:print(t['turn'],es)
