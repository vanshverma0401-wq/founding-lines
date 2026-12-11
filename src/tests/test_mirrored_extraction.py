import json
import unittest

import engine
from geography_preflight import demo, HOLDOUTS, audit
import resources
from study_opening_fairness import Reflection
from orders import model_grammar


def matched_game(seed):
    raw,probe=demo(seed); raw['resource_extraction_order']=resources.MIRRORED
    c=engine.prepare(raw);w=engine.start(c);rows=[]
    for i in range(c['turns']):
        ds={}
        for s in engine.SEATS:
            o=engine.observe(c,w,s,i);n=o['own']['workers']
            ds[s]={'source':'scripted','attempts':[],'action':
                   engine.validate({'order':'none','target':'','farm':n-5,'wood':5,'effort':0,
                                    'priority':'Authored fixed geometry trial','statement':'No model called.'},o)}
        t=engine.record(c,w,ds,i);rows.append(t);w=t['after']
    r=engine.make_replay(c,{s:'Authored fixture' for s in engine.SEATS},rows,'scripted')
    engine.verify(json.loads(json.dumps(r,sort_keys=True)))
    return c,r


class MirroredExtraction(unittest.TestCase):
    def test_two_maps_actual_wood_outcomes_and_exact_repeat(self):
        games=[matched_game(s) for s in HOLDOUTS]
        self.assertEqual(games[0][1],matched_game(HOLDOUTS[0])[1])
        self.assertNotEqual(games[0][1]['tiles'],games[1][1]['tiles'])
        for c,r in games:
            for t in r['turns']:
                def events(s):
                    return sorted((e['grove'],-e['stock_delta']) for e in t['events']
                                  if e['kind']=='forest_stock_drawn' and e['seat']==s)
                key=lambda k:t['after']['resources']['groves'][k]['stock']
                for s in 'abcd':
                    m=Reflection(c,s).tile
                    self.assertEqual(sorted((m[k],v) for k,v in events('a')),events(s))
                    self.assertTrue(all(key(k)==key(m[k]) for k in m if k in t['after']['resources']['groves']))
            w=engine.resume(c,r['turns'][:3])
            self.assertEqual(r['turns'][3],engine.record(c,w,r['turns'][3]['decisions'],3))

    def test_static_masks_equal_and_target_grammar_preserved_against_option_off(self):
        raw,p=demo(HOLDOUTS[0]);old=audit(raw,p)
        enabled={**raw,'resource_extraction_order':resources.MIRRORED}; new=audit(enabled,p)
        self.assertTrue(old['static_geography_pass'] and new['static_geography_pass'])
        self.assertFalse(old['strict_opening_extraction_path_parity'])
        self.assertTrue(new['strict_opening_extraction_path_parity'])
        for seat in 'abcd':
            a,b=[engine.observe(q,engine.start(q),seat,0) for q in map(engine.prepare,(raw,enabled))]
            self.assertEqual(a['targets'],b['targets'])
            self.assertEqual(model_grammar(a,engine.allowed_orders(a)),model_grammar(b,engine.allowed_orders(b)))
            self.assertIn('observer-relative usable order',engine.prompt(b))

    def test_invalid_override_rejected_only_when_opted_in(self):
        raw,_=demo(HOLDOUTS[0]); c=engine.prepare(raw)
        t='t-06-03'
        prior=engine.byid(c)[t]['terrain']
        new='forest' if prior!='forest' else 'ridge'
        raw['terrain_overrides'][t]=new
        engine.start(engine.prepare(raw))
        raw['resource_extraction_order']=resources.MIRRORED
        with self.assertRaisesRegex(ValueError,'requires reflected terrain'):
            engine.prepare(raw)
        for s in 'abcd':raw['terrain_overrides'][Reflection(c,s).tile[t]]=new
        engine.start(engine.prepare(raw))
        for k in ('resources','study_target_order'):
            unsupported={j:v for j,v in raw.items() if j!=k}
            with self.assertRaisesRegex(ValueError,'requires mirrored_study_v1'):
                engine.prepare(unsupported)

    def test_shared_odd_remainder_no_seat_priority_and_real_alternate_credits(self):
        def run(seats):
            stock={k:{'stock':v,'last_cut':None} for k,v in {'contended':3,'alternate':1}.items()}
            rows={s:(['contended','alternate'] if s=='a' else ['contended']) for s in seats}
            got,drew=resources.mirrored_allocate(stock,rows,{s:2 for s in seats},7)
            return got,drew,stock
        a,b=run('ab'),run('ba')
        self.assertEqual(a,b)
        got,drew,stock=a
        self.assertEqual(drew,{('a','contended'):1,('b','contended'):1,('a','alternate'):1})
        self.assertEqual((got,stock['contended']['stock']),({'a':2,'b':1},1))
