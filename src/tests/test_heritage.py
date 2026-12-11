from copy import deepcopy
import unittest

import culture
import heritage as h


class HeritageTest(unittest.TestCase):
    def setUp(self):
        w={'turn':0,'seats':{s:{'food':12,'timber':12} for s in 'abc'},
           'society':{s:{'cohorts':{s+'-hearth':{'population':7,'fed':7,'missing':0},
                                   s+'-river':{'population':7,'fed':7,'missing':0}}} for s in 'abc'}}
        self.w=h.initialize(culture.initialize(w))
        self.events=[]

    def ev(self,k,s,txt,**kw):self.events.append((k,s,kw))

    def ob(self,w,s):
        return h.observation(w,s,{'targets':{}})

    def turn(self,order='none',target='',effort=0):
        w=self.w;out=deepcopy(w);i=w['turn'];out['turn']=i+1
        h.advance(w,out,{'a':{'order':order,'target':target,'effort':effort}}, {'a':self.ob(w,'a')},i,self.ev)
        for s in 'abc': h.after_feed(out,s,i+1,self.ev)
        self.w=out

    def test_plural_language_work_recurring_attendance_and_memory(self):
        identity={k:(q['language'],q['identity']) for k,q in self.w['heritage']['a']['groups'].items()}
        self.assertEqual(len(set(i[0] for i in identity.values())),2)
        self.turn('commission_art','a-river',2)
        self.turn('schedule_gathering','work-a-river',1)
        self.w['society']['a']['cohorts']['a-hearth'].update(fed=4,missing=3)
        self.turn()
        cal=self.w['heritage']['a']['calendars']['work-a-river']
        self.assertEqual(cal['last_attendance'],{'a-river':3})
        self.assertEqual(cal['next_turn'],7)
        self.assertEqual(self.w['seats']['a']['food'],9)
        self.w['society']['a']['cohorts']['a-river'].update(fed=0,missing=7)
        for i in range(4):self.turn()
        self.assertEqual(self.w['heritage']['a']['calendars']['work-a-river']['occurrences'],1)
        self.assertEqual(self.w['seats']['a']['food'],9)
        self.turn('retire_gathering','work-a-river')
        state=self.w['heritage']['a']
        self.assertEqual({k:(q['language'],q['identity']) for k,q in state['groups'].items()},identity)
        self.assertEqual(state['art']['a-river']['id'],'work-a-river')
        self.assertTrue(any(e['kind']=='ceremonial_gathering_deferred' for e in state['memory']))
        self.assertEqual(state['memory'][-1]['kind'],'ceremonial_calendar_retired')

    def test_interpretation_requires_delivered_archive_paid_labor_and_explicit_reader(self):
        x='practice-x-b-a-002';src='practice-b-hearth'
        self.w['culture']['exchanges'][x]={'id':x,'from':'b','to':'a','archive':src,'status':'in_transit',
                                        'copy':{'id':src,'origin_seat':'b','version':1,'kind':'field'}}
        self.turn('start_interpretation',x,2)
        self.assertEqual(self.w['seats']['a']['timber'],12)
        self.w['culture']['exchanges'][x]['status']='delivered'
        self.turn('start_interpretation',x,2)
        self.assertEqual(self.w['seats']['a']['timber'],9)
        self.assertEqual(self.ob(self.w,'c')['targets']['start_interpretation'],[])
        self.turn('read_interpretation',src,1)
        self.turn('work_interpretation',x,2)
        self.turn('work_interpretation',x,2)
        self.assertEqual(self.ob(self.w,'a')['targets']['read_interpretation'],[src])
        self.assertEqual(self.w['culture']['local']['a']['education_points'],0)
        self.assertEqual(self.w['heritage']['a']['interpreted'][src]['source']['version'],1)
        self.turn('read_interpretation',src,1)
        self.turn('read_interpretation',src,1)
        self.assertEqual(self.w['culture']['local']['a']['education_points'],2)
        self.assertEqual(self.w['seats']['a']['timber'],9)

    def test_unknown_group_does_not_leak_and_private_evidence_survives_copy(self):
        self.turn('commission_art','b-hearth',2)
        self.assertEqual(self.events[-1][2]['private_to'],['a'])
        self.assertEqual(self.w['seats']['a']['timber'],12)
        self.turn('commission_art','a-hearth',2)
        o=self.ob(deepcopy(self.w),'b')
        self.assertEqual(o['heritage']['memory_count'],0)
        self.assertEqual(set(o['heritage']['groups']),{'b-hearth','b-river'})
