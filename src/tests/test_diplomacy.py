from copy import deepcopy
import unittest
import diplomacy as d


class DiplomacyTest(unittest.TestCase):
    def setUp(self):
        self.w={'seats':{s:{'food':10} for s in 'abc'},'memory':{s:{} for s in 'abc'}}
        self.names={'a':'Alderbank','b':'Stonewater','c':'Copperford'}
        self.tiles={'t-06-04':{'x':6,'y':4},'t-06-05':{'x':6,'y':5}}
        d.initialize(self.w)
    def observe(self,s,i):
        x={'tiles':{t:{'status':'known','terrain':'plains'} for t in self.tiles},
           'home':'t-06-04','targets':{}}
        d.observe(self.w,x,s,i,self.tiles)
        return x
    def step(self,i,**by_seat):
        o={s:self.observe(s,i) for s in 'abc'}
        a={s:{'order':'none','target':'','statement':'', 'effort':0} for s in 'abc'}
        for s,row in by_seat.items():a[s].update(**row)
        event=[]
        out=deepcopy(self.w)
        d.advance({'names':self.names},self.w,out,a,o,i,lambda k,s,t,**x:event.append((k,s,x)),
                  lambda s,r:event.append(('failure',s,r)))
        self.w=out
        return event
    def discover(self):
        self.w['memory']['a']['t-06-04']={'last_seen':0,'settlement':{'seat':'b'}}
        d.refresh(self.w,self.names,0)
    def test_geographic_contact_and_mail(self):
        self.assertFalse(self.observe('a',0)['contacts'])
        self.discover()
        self.assertEqual(self.observe('a',0)['contacts'],{'b':'Stonewater'})
        actions=self.step(0,a={'order':'send_note','target':'b','statement':'Visible to you.'})
        self.assertEqual(actions[0][0],'note_sent')
        self.assertFalse(self.observe('b',0)['diplomacy']['mail'])
        self.assertFalse(self.observe('c',1)['diplomacy']['mail'])
        self.assertEqual(self.observe('b',1)['contacts'],{'a':'Alderbank'})
        self.assertEqual(self.observe('b',1)['diplomacy']['mail']['note-001-a']['body'],'Visible to you.')
        self.assertEqual(self.step(1)[0][0],'note_arrived')
    def test_installment_breach_and_withdrawal(self):
        self.discover()
        self.step(0,a={'order':'offer_covenant','target':'b'})
        cid='covenant-001-a'
        self.assertFalse(self.observe('c',1)['diplomacy']['covenants'])
        self.step(1,b={'order':'accept_covenant','target':cid})
        self.step(2,a={'order':'honor_covenant','target':cid})
        self.assertEqual((self.w['seats']['a']['food'],self.w['seats']['b']['food']),(9,11))
        self.step(3)
        self.step(4,b={'order':'withdraw_covenant','target':cid},a={'order':'honor_covenant','target':cid})
        c=self.w['diplomacy']['covenants'][cid]
        self.assertEqual(c['status'],'withdrawn')
        self.assertEqual([x['state'] for x in c['history']],['fulfilled','breached'])
        self.assertEqual(self.w['seats']['a']['food'],9)
    def test_scout_sight_moves_through_known_terrain(self):
        self.step(0,a={'order':'assign_scout','target':'t-06-04','effort':1})
        self.step(1,a={'order':'move_scout','target':'scout-a-001@t-06-05','effort':1})
        self.assertEqual(self.w['diplomacy']['scouts']['scout-a-001']['tile'],'t-06-05')
        self.assertIn('t-06-07',d.sight(self.w,'a',self.tiles))
        result=self.step(2,b={'order':'move_scout','target':'scout-a-001@t-06-04','effort':1})
        self.assertTrue(any(e[0]=='failure' for e in result))
