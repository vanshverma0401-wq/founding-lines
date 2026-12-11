from copy import deepcopy
import unittest

import generations
import migration as m


class MigrationTest(unittest.TestCase):
    def setUp(self):
        fresh={'turn':0,
          'seats':{s:{'workers':12,'population':14,'shelter':16,'lodging_used':0,'assigned_groups':0,
                            'timber':6,'food':9,'open_lodging':2} for s in 'abc'},
          'society':{s:{'cohorts':{s+'-'+g:{'population':7,'shelter':8,'worker_base':6,
                                   'missing':0,'strain':0,'stability':3} for g in ('hearth','river')}}
                     for s in 'abc'},
          'settlements':[{'id':'home-'+s,'seat':s,'population':14} for s in 'abc']}
        self.w=m.initialize(generations.initialize(fresh));self.ev=[]
        self.pid='resident-a-0002'
        self.key='move-a-b-001'

    def event(self,k,s,text,**fields):self.ev.append((k,s,fields))

    def observe(self,s,contacts=None):
        names={next_:next_.upper() for next_ in 'abc' if next_!=s} if contacts is None else contacts
        return m.observation(self.w,s,{'contacts':names,'targets':{},'turn':self.w['turn']+1})

    def go(self,orders):
        w=self.w;i=w['turn'];out=deepcopy(w);out['turn']=i+1
        obs={s:self.observe(s) for s in 'abc'}
        active={s:dict(order=k,target=x,effort=n) for s,(k,x,n) in orders.items()}
        m.advance(w,out,active,obs,i,self.event)
        m.resolve(out,i+1,self.event)
        self.w=out

    def propose(self):
        self.go({'a':('propose_migration',self.pid+'@b',1)})

    def accept(self):
        self.go({'b':('accept_migration',self.key+'@b-hearth',0)})

    def test_private_two_consent_scheduled_move_keeps_identity_and_people(self):
        self.w['generations']['a']['residents'][self.pid]['occupation']='artisan'
        self.w['heritage']={'a':{'groups':{'a-hearth':{'identity':'home-origin','language':'Rill Notes'}}}}
        self.assertEqual(self.observe('a',{})['targets']['propose_migration'],[])
        self.propose()
        self.assertEqual(self.w['seats']['a']['timber'],5)
        self.assertNotIn(self.key,self.observe('c')['migration']['requests'])
        self.accept()
        self.assertIn(self.pid,self.w['generations']['a']['residents'])
        self.assertEqual(self.w['seats']['b']['food'],9)
        self.go({})
        st=self.w['seats']; p=self.w['generations']['b']['residents'][self.pid]
        self.assertNotIn(self.pid,self.w['generations']['a']['residents'])
        self.assertEqual((p['place'],p['cohort'],p['origin_seat'],p['origin_cohort'],p['occupation']),
                         ('home-b','b-hearth','a','a-hearth','artisan'))
        self.assertEqual(p['origin_heritage'],{'identity':'home-origin','language':'Rill Notes'})
        self.assertEqual((st['a']['population'],st['b']['population'],st['c']['population']),(13,15,14))
        self.assertEqual((st['a']['workers'],st['b']['workers']),(11,13))
        self.assertEqual((st['a']['open_lodging'],st['b']['open_lodging']),(3,1))
        self.assertEqual(sum(g['population'] for g in st.values()),42)
        self.assertEqual(st['b']['food'],7)
        self.assertEqual(self.w['migration']['requests'][self.key]['timber_escrow'],0)
        self.go({})
        self.assertEqual(self.w['seats']['b']['food'],7)
        self.assertEqual([e[0] for e in self.ev].count('migration_arrived'),1)

    def test_host_loses_capacity_between_consent_and_settlement_exact_refund(self):
        self.propose();self.accept()
        self.w['seats']['b']['lodging_used']=2
        self.go({})
        q=self.w['migration']['requests'][self.key]
        self.assertEqual(q['status'],'failed')
        self.assertIn('shelter',q['reason'])
        self.assertEqual((self.w['seats']['a']['timber'],self.w['seats']['b']['food']),(6,9))
        self.assertIn(self.pid,self.w['generations']['a']['residents'])
        self.go({})
        self.assertEqual(self.w['seats']['a']['timber'],6)
        self.assertEqual([e[0] for e in self.ev].count('migration_failed'),1)

    def test_withdrawal_beats_simultaneous_consent_and_keeps_population(self):
        self.propose()
        self.go({'a':('cancel_migration',self.key,0),'b':('accept_migration',self.key+'@b-hearth',0)})
        self.go({})
        self.assertEqual(self.w['seats']['a']['population'],14)
        self.assertEqual(self.w['seats']['a']['timber'],6)
        self.assertEqual(self.w['migration']['requests'][self.key]['status'],'cancelled')

    def test_colony_capacity_does_not_spuriously_create_home_shelter(self):
        self.propose()
        self.w['settlement_development']={'colonies':{'post-b':{'seat':'b','cohort':'b-hearth','shelter':4}}}
        self.w['seats']['b']['shelter']+=4
        self.w['society']['b']['cohorts']['b-hearth']['shelter']+=4
        self.w['seats']['b']['lodging_used']=2
        self.assertEqual(self.w['seats']['b']['shelter'],20)
        self.assertEqual(self.observe('b')['targets']['accept_migration'],[])
        for _ in range(4):self.go({})
        self.assertEqual(self.w['migration']['requests'][self.key]['status'],'expired')
        self.assertEqual(self.w['seats']['a']['timber'],6)

    def test_willingness_is_rechecked_after_scheduled_acceptance(self):
        self.propose();self.accept()
        self.w['society']['a']['cohorts']['a-hearth']['strain']=1
        self.go({})
        self.assertEqual(self.w['migration']['requests'][self.key]['status'],'failed')
        self.assertIn('consent conditions',self.w['migration']['requests'][self.key]['reason'])
        self.assertEqual(sum(s['population'] for s in self.w['seats'].values()),42)
