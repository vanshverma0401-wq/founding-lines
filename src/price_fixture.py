"""Matched fictional nominal-price/purchasing-power test."""
import engine as e

def fixture(shock=True):
    sc=e.scenario_state(e.load_config(e.ROOT/'scenario-completion.json'))
    sc.update(title='Working Lands • Fictional Exchange Shock' if shock else 'Working Lands • Exchange Control',
              turns=8,drought_turns=[],extended=True,society=True,market=True,
              price_shocks=[{'turn':2,'min_price':5}] if shock else [])
    cfg=e.prepare(sc);w=e.start(cfg);turns=[]
    plan={1:{'a':('make_fuel','t-06-04',2)},
          2:{'a':('market_ask','fuel@2',0),'b':('market_bid','fuel@2',0)},
          3:{'a':('market_ask','fuel@4',0),'b':('market_bid','fuel@4',0)}}
    for i in range(cfg['turns']):
        ds={}
        for s in e.SEATS:
            o,k,eff=plan.get(i+1,{}).get(s,('none','',0));n=w['seats'][s]['workers'];farm=min(8,n-eff)
            ds[s]={'source':'scripted','attempts':[],'action':{'order':o,'target':k,'effort':eff,
                    'farm':farm,'wood':n-farm-eff,'priority':'Authored experiment','statement':'Authored fixed decision.'}}
        t=e.record(cfg,w,ds,i);turns.append(t);w=t['after']
    r=e.make_replay(cfg,{s:'Authored fixture' for s in e.SEATS},turns,'scripted',
                   {'machine':'reference-host.local','purpose':'two fixed orders, environment-only difference'})
    e.verify(r);return r

if __name__=='__main__':
    for shock in (True,False):
        r=fixture(shock);e.write(r,e.ROOT/'replays'/('scripted-prices-shock.json' if shock else 'scripted-prices-control.json'))
        print(r['replay_sha256'],[(t['turn'],[(x['kind'],x['seat']) for x in t['events'] if x['kind'] in ('market_filled','price_level_changed','order_deferred')]) for t in r['turns']])
