"""P09 optional mail window: an authored long game of letters between two towns.

Alderbank (a) finds Copperford (c) by scouting; Copperford never finds Alderbank on the
map, so its contact with a comes only from a's first letter. The same orders are played
with the window (the study value, 8 rounds) and without it, so the two replays differ only
in what the observations show of old letters and in the lapse events.
"""
import json
from pathlib import Path
import engine

WINDOW=8
TURNS=30
# round -> (sender, recipient). Round 3's letter is delivered in round 4 and, with the
# window, is last shown in round 11 and gone from round 12. Copperford has no letter from
# Alderbank in view in rounds 12-16, and writes back in round 13 through the kept contact.
NOTES={3:('a','c'),5:('c','a'),13:('c','a'),16:('a','c'),18:('c','a'),20:('a','c'),
       22:('c','a'),24:('a','c'),26:('c','a'),28:('a','c')}
SCOUTS={1:('a','t-06-06'),2:('a','t-06-09')}


def note_id(turn,sender):
    return f'note-{turn:03d}-{sender}'


def body(turn,sender):
    """A distinct, realistic-length letter; the marker lets privacy checks search prompt text."""
    head=f'Letter {note_id(turn,sender)} marker MW{turn:02d}{sender}. '
    return (head+'We keep our granary full and our road open; we propose to share news of harvests, '
            'floods and travellers each season, and to settle any quarrel over the river fords by '
            'letter before anyone acts.')[:300]


def spec(window=WINDOW):
    data=engine.scenario_state(engine.load_config(engine.ROOT/'scenario-completion.json'))
    data.update(title='The Riven Vale • Letters That Lapse',turns=TURNS,drought_turns=[],
                extended=True,diplomacy=True)
    if window is not None:data['mail_window']=window
    return data


def decisions(c,w,i):
    out={}
    for s in engine.SEATS:
        ob=engine.observe(c,w,s,i)
        order,target,effort,statement='none','',0,'This is a scripted choice, not model output.'
        if SCOUTS.get(i+1,(None,))[0]==s:
            order,target,effort='scout',SCOUTS[i+1][1],1
        elif NOTES.get(i+1,(None,))[0]==s:
            order,target,statement='send_note',NOTES[i+1][1],body(i+1,s)
        n=ob['own']['workers'];farm=min(n-effort,max(5,n*2//3))
        out[s]={'source':'scripted','attempts':[],
                'action':dict(order=order,target=target,effort=effort,farm=farm,wood=n-farm-effort,
                              priority='Authored mail-window test',statement=statement)}
    return out


def play(c,w,records):
    """Continue an authored game from state w after the given records; returns all records."""
    records=list(records)
    for i in range(len(records),c['turns']):
        row=engine.record(c,w,decisions(c,w,i),i);records.append(row);w=row['after']
    return records


def game(window=WINDOW):
    c=engine.prepare(spec(window))
    rs=play(c,engine.start(c),[])
    r=engine.make_replay(c,{s:'Authored fixture' for s in engine.SEATS},rs,'scripted',
                         {'purpose':'fictional mail-window integration, not model behavior'})
    engine.verify(r)
    for turn,(sender,_) in sorted(NOTES.items()):
        kinds=[(e['kind'],e.get('note')) for e in rs[turn-1]['events']]
        if ('note_sent',note_id(turn,sender)) not in kinds:
            raise RuntimeError(f'Round {turn}: authored letter was not sent: {kinds}')
    return r


if __name__=='__main__':
    import argparse
    arg=argparse.ArgumentParser()
    arg.add_argument('--no-window',action='store_true',help='play the same orders without mail_window')
    arg.add_argument('--output',type=Path,required=True)
    a=arg.parse_args();r=game(None if a.no_window else WINDOW);engine.write(r,a.output);print(r['replay_sha256'])
