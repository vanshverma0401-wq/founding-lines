"""Authored culture exchange and fictional credit during different shocks."""
from collections import Counter
import engine as e
PLAN={
 1:{'a':('archive_practice','practice-a-hearth',2),'b':('credit_fund','common-credit-pool',0),'d':('credit_fund','common-credit-pool',0)},
 2:{'a':('scout','t-06-06',1),'b':('credit_borrow','line-4',0),'c':('credit_borrow','line-4',0)},
 3:{'a':('scout','t-06-09',1),'b':('credit_repay','loan-002-b',0),'d':('credit_borrow','line-4',0)},
 4:{'a':('share_practice','practice-a-hearth@c',1)},
 5:{'a':('festival','practice-a-hearth',2)},
 6:{'c':('study_import','practice-x-a-c-004',2)},
 7:{'c':('study_import','practice-x-a-c-004',2)},
}
def fixture():
    sc=e.scenario_state(e.load_config(e.ROOT/'scenario-completion.json'))
    sc.update(title='Working Lands • Archives and the Token Pool',turns=10,drought_turns=[6],
              extended=True,society=True,diplomacy=True,market=True,culture=True,finance=True,credit_freeze_turns=[3])
    c=e.prepare(sc);w=e.start(c);turns=[]
    for i in range(c['turns']):
        ds={}
        for s in e.SEATS:
            o,k,eff=PLAN.get(i+1,{}).get(s,('none','',0));n=w['seats'][s]['workers'];farm=min(8,n-eff)
            ds[s]={'source':'scripted','attempts':[],'action':{'order':o,'target':k,'effort':eff,
                    'farm':farm,'wood':n-farm-eff,'priority':'Authored policy test','statement':'Authored input.'}}
        t=e.record(c,w,ds,i);turns.append(t);w=t['after']
    r=e.make_replay(c,{s:'Authored fixture' for s in e.SEATS},turns,'scripted',
                   {'machine':'reference-host.local','purpose':'delayed archive sharing and closed-ledger game credit'})
    e.verify(r);return r

if __name__=='__main__':
    r=fixture();e.write(r,e.ROOT/'replays'/'scripted-culture-finance.json');print(r['replay_sha256'])
    print(Counter(e['kind'] for t in r['turns'] for e in t['events']))
