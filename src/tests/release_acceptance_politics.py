"""Audit authored game diplomacy, exact stock transfer, and inactive charter handling."""
import copy
import json
from pathlib import Path
import sys
from completion_contract_audit import check, check_inventory, digest, engine

r=json.loads(Path(sys.argv[1] if len(sys.argv)>1 else 'replays/scripted-politics.json').read_text())
check(r['mode']=='scripted' and r['complete'] and engine.verify(r), 'Expected full authored replay')
turns={t['turn']:t for t in r['turns']}
want={3:'terms_proposed',4:'terms_countered',5:'terms_accepted',6:'terms_duty_fulfilled',7:'terms_duty_breached',
      12:'contested',13:'negotiated_peace_started',14:'order_deferred',16:'negotiated_peace_ended',
      18:'charter_surrendered',19:'project_completed',20:'project_completed'}
events={}
for t in r['turns']:
    n=t['turn']
    ledger=copy.deepcopy(t)
    for e in ledger['events'][:]:
        if e['kind']=='terms_duty_fulfilled':
            check(n==6 and e['transfers']=={'a':{'food':-2},'c':{'food':2}},'Dated duty paid twice or wrong amount')
            ledger['events'].remove(e)
            ledger['events'].extend({'kind':'qa_dated_aid_transfer','seat':s,'deltas':delta} for s,delta in e['transfers'].items())
    # Audits existing engine stock plus explicitly apportioned obligation stock.
    check_inventory(ledger,tuple(t['observations']),t['observations']['a']['rules'])
    if n in want:
        ix=[e for e in t['events'] if e['kind']==want[n]]
        check(len(ix)==1,'Missing or ambiguous diplomacy consequence')
        events[n]=ix[0]
    for s,o in t['observations'].items():
        for pact in o['politics']['terms'].values():
            check(s in (pact['from'],pact['to']) and pact['offered_turn']<n and
                  all(h['turn']<n for h in pact['history']), 'Private or future treaty state leaked')
        for pair in o['politics']['relations'].values():
            check(s in pair['parties'] and pair['opened_turn']<n,'Private or future rivalry leaked')
    for e in t['events']:
        if 'agreement' in e:
            check(set(e['private_to'])=={'a','c'},'Private terms published to nonparties')
check(events[4]['responds_to']==events[3]['agreement'] and events[4]['agreement']==events[5]['agreement'] and
      events[5]['due']==[6,7,8], 'Counteroffer and due schedule not linked')
q=turns[8]['before']['politics']['terms'][events[5]['agreement']]
check(q['status']=='breached' and q['history']==[{'turn':6,'result':'fulfilled','food':2},{'turn':7,'result':'breached','food':0}], 'Breach did not stop later obligation')
claim=events[12]['tile']
check(turns[12]['before']['ownership'][claim]=='a' and turns[12]['after']['ownership'][claim]=='c', 'Contest did not change board state')
check(events[14]['order']=='contest' and events[13]['until']==15 and turns[14]['before']['ownership']==turns[14]['after']['ownership'], 'Blocked contest changed ownership')
check(events[18]['retired'] and turns[18]['after']['politics']['charters']['a']['status']=='retired', 'Retirement not recorded')
for n in range(19,len(turns)+1):
    t=turns[n]
    check(t['observations']['a']['governor_inactive'] is True and t['decisions']['a']['source']=='inactive' and not t['decisions']['a']['attempts'] and
          t['after']['seats']['a']['population']==t['before']['seats']['a']['population'] and
          all(t['decisions'][s]['source']=='scripted' for s in 'bcd'),'Retired seat or survivors misattributed')
check(events[19]['seat']=='b' and events[20]['seat']=='c','Survivor play not exercised')
print(json.dumps({'replay_sha256':r['replay_sha256'],'terminal_sha256':digest(r['turns'][-1]['after']),
                  'timeline':want,'retired_turn':18,'inactive_seat_requested_turns':0,
                  'usage':'authored abstraction of playable contract, not neutral model preference'},indent=2))
