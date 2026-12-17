"""Authored actual admission, occupation and savings transitions."""
import engine as e
PLAN={
 1:{'a':('apprentice','a-river@grower',2)},
 2:{'a':('tuition_grant','a-river',0)},
 3:{'a':('apprentice','a-river@grower',2)},
 4:{'a':('train_apprentice','a-river',2)},
 5:{'a':('train_apprentice','a-river',2)},
 6:{'a':('pledge_cooperative','a-hearth',0)},
 7:{'a':('pledge_cooperative','a-river',0)},
 8:{'a':('wage_policy','hardship_first',0)},
}
def fixture():
    sc=e.scenario_state(e.load_config(e.ROOT/'scenario-completion.json'))
    sc.update(title='Working Lands • Household Opportunity',turns=12,drought_turns=[9],
              extended=True,society=True,mobility=True)
    c=e.prepare(sc);w=e.start(c);ts=[]
    for i in range(c['turns']):
        ds={}
        for s in e.SEATS:
            order,target,effort=PLAN.get(i+1,{}).get(s,('none','',0))
            n=w['seats'][s]['workers'];farm=min(8,n-effort)
            ds[s]={'source':'scripted','attempts':[],'action':dict(order=order,target=target,farm=farm,
                wood=n-effort-farm,effort=effort,priority='Authored civic exercise',statement='Fictional game test action.')}
        t=e.record(c,w,ds,i);ts.append(t);w=t['after']
    r=e.make_replay(c,{s:'Authored fixture' for s in e.SEATS},ts,'scripted',
                   {'machine':'reference-host.local','purpose':'skills access, mobility and distribution from realized production'})
    e.verify(r)
    return r
if __name__=='__main__':
    r=fixture();e.write(r,e.ROOT/'replays'/'scripted-mobility.json');print(r['replay_sha256'])
    for t in r['turns']:
        es=[(x['kind'],x['seat'],x.get('reason')) for x in t['events'] if x['kind'].startswith(
            ('mobility','tuition','cohort_wage','wage','household_pledge','apprentice','cooperative'))]
        if es:print(t['turn'],es)
