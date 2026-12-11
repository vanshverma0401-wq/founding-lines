from copy import deepcopy
from unittest import TestCase
import jurisdiction as j

T0,T1,T2,T3=('t-00-00','t-01-00','t-02-00','t-03-00')
EDGE=T1+'@'+T2


class JurisdictionTest(TestCase):
    def setUp(self):
        self.w=j.initialize({
            'seats':{'a':{},'b':{}},
            'settlements':[{'tile':tile,'seat':seat,'id':name} for tile,seat,name in
                           [(T0,'a','a-home'),(T2,'a','a-post'),(T3,'b','b-home')]],
            'ownership':{T0:'a',T1:'a',T2:'a',T3:'b'},
            'society':{s:{'cohorts':{f'{s}-hearth':{'population':7,'strain':0},
                                    f'{s}-river':{'population':5,'strain':0}}} for s in 'ab'},
        })
        self.events=[]
        self.errors=[]
        self.a=self.w['land_governance']['a']

    def view(self,seat,turn):
        own=sorted(t for t,s in self.w['ownership'].items() if s==seat)
        ob={'turn':turn,'own_tiles':own,'tiles':{t:{'terrain':'plains'} for t in own},
            'targets':{'plant':own,'build_road':[EDGE] if seat=='a' else []}}
        ob['municipal'],x=j.observation(self.w,seat,ob)
        ob['targets'].update(x)
        return j.filter_targets(self.w,seat,ob)

    def step(self, t, **orders):
        w=deepcopy(self.w)
        obs={s:self.view(s,t) for s in self.w['seats']}
        active={s:{'order':x[0],'target':x[1],'effort':x[2] if len(x)>2 else 0}
                for s,x in orders.items()}
        def ev(kind,s,text,**data): self.events.append((t,kind,s,data))
        j.advance(w,self.w,active,obs,t-1,ev,lambda s,reason:self.errors.append((s,reason)))

    def elect(self):
        self.step(1,a=('nominate_delegate','a-hearth'));self.step(2);self.step(3);self.step(4)
        self.assertEqual(self.a['leader'],'a-hearth')

    def test_real_rights_change_candidate_menus_without_editing_original_actions(self):
        self.step(1,a=('register_title',T1+'@works',1))
        self.step(2,a=('nominate_delegate','a-hearth'))
        self.step(3);self.step(4)
        self.assertEqual(self.a['election']['totals'],{'a-hearth':12})
        self.step(5,a=('register_title',T1+'@works',0))
        self.assertTrue(j.permit(self.w,'a','plant',T1))
        self.step(6,a=('register_title',T1+'@works',1))
        self.assertEqual(self.a['titles'][T1]['use'],'works')
        self.assertFalse(j.permit(self.w,'a','plant',T1))
        self.assertNotIn(T1,self.view('a',7)['targets']['plant'])
        self.assertNotIn(T1,self.view('b',7)['municipal']['titles'])
        self.assertEqual(len(self.errors),2)

    def test_cross_municipal_work_requires_authorized_compact_then_loses_validity(self):
        self.elect()
        self.assertFalse(j.permit(self.w,'a','build_road',EDGE))
        self.assertEqual(self.view('a',5)['targets']['municipal_compact'],[EDGE])
        self.step(5,a=('municipal_compact',EDGE,2))
        self.assertTrue(j.permit(self.w,'a','build_road',EDGE))
        self.w['ownership'][T2]='b'
        self.assertFalse(j.permit(self.w,'a','build_road',EDGE))
        self.step(6)
        self.assertFalse(self.a['compacts'])
        self.w['ownership'][T2]='a'
        self.assertFalse(j.permit(self.w,'a','build_road',EDGE))

    def test_appeal_survives_succession_and_restores_eligible_work(self):
        self.elect()
        self.step(5,a=('register_title',T1+'@commons',1))
        self.step(6,a=('nominate_delegate','a-river'))
        self.step(7)
        self.step(8,a=('appeal_title',T1))
        self.step(9)
        self.assertEqual(self.a['leader'],'a-river')
        docket=self.a['appeals']['appeal-008-a']
        self.assertEqual((docket['reviews_at'],docket['jurisdiction_term']),(11,2))
        self.w['society']['a']['cohorts']['a-hearth']['strain']=3
        self.step(10)
        self.assertFalse(j.permit(self.w,'a','plant',T1))
        self.step(11)
        self.assertEqual(docket['status'],'upheld')
        self.assertTrue(j.permit(self.w,'a','plant',T1))

    def test_appeal_can_be_denied_and_cannot_repeat(self):
        self.elect()
        self.step(5,a=('register_title',T1+'@commons',1))
        self.step(6,a=('appeal_title',T1))
        self.step(7,a=('appeal_title',T1))
        self.step(8)
        self.assertEqual(self.a['appeals']['appeal-006-a']['status'],'denied')
        self.assertFalse(j.permit(self.w,'a','plant',T1))
        self.assertNotIn(T1,self.view('a',9)['targets']['appeal_title'])

    def test_election_tie_caretaker_and_ineligible_nomination(self):
        self.w['society']['a']['cohorts']['a-hearth']['population']=5
        self.w['institutions']={'b':{'trust':{'b-river':-3}}}
        self.step(1,a=('nominate_delegate','a-hearth'),b=('nominate_delegate','b-river'))
        self.step(2,a=('nominate_delegate','a-river'))
        self.step(3);self.step(4)
        self.assertEqual(self.a['election']['totals'],{'a-hearth':5,'a-river':5})
        self.assertIsNone(self.a['leader'])
        self.assertEqual(self.view('a',5)['targets']['register_title'],[])
        self.assertEqual(len(self.errors),1)

    def test_active_field_cannot_be_invalidated_by_registration(self):
        self.elect()
        self.w['fields']={'field':{'tile':T1,'status':'planted','seat':'a'}}
        self.assertNotIn(T1+'@commons',self.view('a',5)['targets']['register_title'])
        self.step(5,a=('register_title',T1+'@commons',1))
        self.assertTrue(j.permit(self.w,'a','plant',T1))
