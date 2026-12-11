from copy import deepcopy
import unittest

import decision_chain_audit as audit
import engine
from barter_collateral_fixture import run
from harvest_stakes_fixture import case, scenario
from operational_relief_fixture import steps


def rows(report,order,selected=True):
    return [x for x in report['observations'] if x['order']==order and
            (not selected or x['selected'])]


class ExactAttribution(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.field=case(scenario(448931),'lean','harvest')
        cls.relief=steps('relief')

    def test_field_causal_chain_uses_id_and_cycle_and_never_counts_script_as_model(self):
        r=audit.audit(self.field)
        p,=rows(r,'plant');h,=rows(r,'harvest')
        self.assertEqual(p['terminal']['event_id'],h['start']['event_id'])
        self.assertEqual(p['chain_id'],h['chain_id'])
        self.assertEqual(p['terminal']['control_by_exact_event'],'scripted')
        self.assertEqual(p['identity']['identity_evidence'],'not_a_model_choice')
        self.assertEqual({x['control'] for x in r['groups']},{'scripted'})
        truncated=self.field['turns'][:3]
        partial=engine.make_replay(engine.prepare(self.field['scenario']),{s:'fake model label' for s in 'abcd'},truncated,'scripted')
        p,=rows(audit.audit(partial),'plant')
        self.assertEqual(p['terminal']['status'],'right_censored')

    def test_freight_joins_recipient_choice_to_sender_dispatch_to_differently_acted_arrival(self):
        r=audit.audit(self.relief)
        posted,=rows(r,'offer_freight'); accepted,=rows(r,'accept_relief')
        self.assertEqual(accepted['seat'],'b')
        self.assertEqual(accepted['start']['event_seat'],'a')
        self.assertEqual(accepted['terminal']['status'],'delivered')
        self.assertEqual(accepted['terminal']['round'],15)
        self.assertIsNone(accepted['terminal']['control_by_exact_event'])
        self.assertEqual(posted['terminal']['event_id'],accepted['terminal']['event_id'])
        self.assertEqual(accepted['opportunity']['known_inbound_terms'][accepted['chain_id']]['expires_round_inclusive'],10)

    def test_transport_refund_and_expiry_separate_from_delivery(self):
        failure=audit.audit(run('disrupted')[0])
        posted,=rows(failure,'pledge_food'); accepted,=rows(failure,'accept')
        self.assertEqual(posted['terminal']['status'],'refunded')
        self.assertEqual(posted['terminal']['event_id'],accepted['terminal']['event_id'])
        expired,=rows(audit.audit(run('wait')[0]),'pledge_food')
        self.assertEqual(expired['terminal']['status'],'expired')

    def test_denial_never_manufactures_start_and_altered_state_fails_closed(self):
        r=audit.audit(run('unfunded')[0])
        refused,=rows(r,'accept')
        self.assertEqual(refused['selection'],'validated_target')
        self.assertEqual(refused['start_status'],'not_started')
        self.assertIsNone(refused['terminal'])
        false=deepcopy(self.field)
        false['turns'][-1]['after']['seats']['a']['food']+=1
        false['replay_sha256']=engine.digest({k:v for k,v in false.items() if k!='replay_sha256'})
        with self.assertRaisesRegex(ValueError,'Checkpoint differs'):
            audit.audit(false)

    def test_readout_does_not_treat_worker_shortfall_as_workable_or_manual_as_attested(self):
        o=deepcopy(self.field['turns'][-1]['observations']['a']);o['own']['workers']=0
        op=audit.option_evidence(o,'harvest')
        self.assertTrue(op['listed'])
        self.assertEqual(op['worker_feasible_targets'],0)
        r={'seats':{'a':{'policy':'An operator label'}},'runtime':{'timed':{'evidence':'synthetic'}}}
        self.assertEqual(audit.identity(r,'a',{'source':'manual-external'})['identity_evidence'],'operator_declared_only')
        self.assertEqual(audit.identity(r,'a',{'source':'model'})['control'],'synthetic_adapter')


class LongPolicyAttribution(unittest.TestCase):
    def test_teaching_choice_qualifies_after_two_lessons_and_censors_before_completion(self):
        from resident_mentorship_fixture import run as teach
        replay=teach(448931,'completed')
        r=audit.audit(replay)
        first,=rows(r,'begin_mentorship')
        lesson,final=rows(r,'work_mentorship')
        self.assertEqual((first['round'],lesson['round'],final['round']),(16,17,18))
        self.assertEqual(first['terminal']['qualification'],'artisan')
        self.assertEqual(first['terminal']['recipient'],'resident-c-0001')
        self.assertEqual(first['terminal']['control_by_exact_event'],'scripted')
        self.assertEqual(final['start']['event_id'],first['terminal']['event_id'])
        prefix=engine.make_replay(engine.prepare(replay['scenario']),{s:'authored' for s in 'abcd'},
                                  replay['turns'][:17],'scripted')
        begin,=rows(audit.audit(prefix),'begin_mentorship')
        self.assertEqual(begin['terminal']['status'],'right_censored')

    def test_governor_end_differs_from_automatic_interruption(self):
        from resident_mentorship_fixture import run as teach
        declined=audit.audit(teach(448931,'declined'))
        stopped,=rows(declined,'begin_mentorship')
        self.assertEqual(stopped['terminal']['status'],'declined')
        self.assertEqual(stopped['terminal']['control_by_exact_event'],'scripted')
        interruption=audit.audit(teach(448931,'interrupted'))
        stopped,=rows(interruption,'begin_mentorship')
        self.assertEqual(stopped['terminal']['status'],'interrupted')
        self.assertIsNone(stopped['terminal']['control_by_exact_event'])

    def test_refund_and_rebook_are_distinct_from_real_recipient_shelter(self):
        from civic_works_recovery_fixture import run as works
        r=audit.audit(works(448931,'completed'))
        old,unready,new=rows(r,'book_service_works')
        self.assertEqual((unready['round'],unready['selection']),(15,'target_unverified'))
        self.assertIsNone(unready['start'])
        stale=next(x for x in rows(r,'work_service_works') if x['round']==12)
        self.assertEqual(stale['selection'],'validated_target')
        self.assertIsNone(stale['start'])
        self.assertNotEqual(old['chain_id'],new['chain_id'])
        self.assertEqual(old['terminal']['refund'],2)
        self.assertEqual(old['terminal']['reason'],'charter_interrupted')
        self.assertIsNone(old['terminal']['control_by_exact_event'])
        self.assertEqual(new['terminal']['shelter_places_added'],2)
        self.assertEqual(new['terminal']['recipient'],'a')
        self.assertEqual(new['terminal']['control_by_exact_event'],'scripted')
        final=next(x for x in rows(r,'work_service_works') if x['round']==19)
        self.assertEqual(final['start']['event_id'],new['terminal']['event_id'])
        self.assertNotEqual(final['start']['event_id'],new['terminal']['recipient_receipt_id'])
        for x in r['observations']:
            if x['seat']=='d' and x['order']=='book_service_works':
                self.assertNotIn(new['chain_id'],(x['opportunity'] or {}).get('listed',[]))

    def test_crew_maturity_and_separate_harvest_are_not_the_same_decision(self):
        from farm_work_order_fixture import run as crew
        r=audit.audit(crew('follow'))
        commission,=rows(r,'commission_field_crew')
        self.assertFalse(rows(r,'tend'))
        self.assertEqual(commission['terminal']['status'],'mature')
        self.assertEqual(commission['terminal']['round'],4)
        self.assertIsNone(commission['terminal']['control_by_exact_event'])
        self.assertEqual(commission['subsequent_harvest']['food'],8)
        self.assertEqual(commission['subsequent_harvest']['round'],5)
        self.assertEqual(commission['subsequent_harvest']['control_by_exact_event'],'scripted')
        c=audit.audit(crew('cancel'))
        commission,=rows(c,'commission_field_crew')
        self.assertEqual(commission['terminal']['status'],'cancelled')
        self.assertEqual(commission['terminal']['food_returned'],1)
        self.assertNotIn('subsequent_harvest',commission)
        d=audit.audit(crew('unfunded'))
        request,=rows(d,'commission_field_crew')
        self.assertIsNone(request['start'])

    def test_unique_chain_not_double_counted_when_both_parties_choose(self):
        r=audit.audit(steps('relief'))
        [shipment]=[x for x in r['unique_chains'] if x['channel']=='freight']
        self.assertEqual(shipment['status'],'delivered')
        self.assertEqual({q['order'] for q in shipment['recorded_choices_with_effect']},
                         {'offer_freight','accept_relief'})
        self.assertEqual(len({q['seat'] for q in shipment['recorded_choices_with_effect']}),2)
        field=audit.audit(case(scenario(448931),'lean','harvest'))
        [crop]=[x for x in field['unique_chains'] if x['channel']=='field']
        self.assertEqual(crop['status'],'harvested')
        self.assertIn('plant',[q['order'] for q in crop['recorded_choices_with_effect']])
        self.assertIn('harvest',[q['order'] for q in crop['recorded_choices_with_effect']])

    def test_workshop_delivery_links_actual_yard_credit_and_seller_payment_once(self):
        from workshop_freight_fixture import run as forge
        r=audit.audit(forge('held'))
        post,=rows(r,'offer_workshop_freight')
        purchase,=rows(r,'accept_workshop_freight')
        self.assertEqual(post['terminal'],purchase['terminal'])
        t=purchase['terminal']
        self.assertEqual((t['round'],t['gross_timber'],t['net_workshop_timber'],t['customs_paid'],
                         t['seller_payment_tokens']),(24,4,3,1,3))
        self.assertIsNone(t['control_by_exact_event'])
        self.assertEqual(len({t['event_id'],t['admission_receipt_id'],t['seller_payment_receipt_id']}),3)
        [unique]=[x for x in r['unique_chains'] if x['channel']=='freight']
        self.assertEqual(unique['terminal'],t)
        self.assertEqual({q['order'] for q in unique['recorded_choices_with_effect']},
                         {'offer_workshop_freight','accept_workshop_freight'})

    def test_joint_held_recall_preserves_two_requests_and_one_two_asset_refund(self):
        from workshop_freight_fixture import run as forge
        r=audit.audit(forge('recall-joint'))
        recall=rows(r,'cancel_held_workshop_freight')
        self.assertEqual({x['seat'] for x in recall},{'a','b'})
        self.assertEqual(len({x['start']['event_id'] for x in recall}),1)
        [chain]=[x for x in r['unique_chains'] if x['channel']=='freight']
        end=chain['terminal']
        self.assertEqual((end['round'],end['status']), (17,'refunded'))
        self.assertEqual((end['seller_timber_refund'],end['buyer_token_refund']),(4,3))
        self.assertEqual(set(end['recorded_requesters']),{'a','b'})
        self.assertIsNone(end['control_by_exact_event'])
        self.assertNotIn('admission_receipt_id',end)

    def test_relief_votes_pay_one_grant_and_do_not_infer_that_paid_means_served(self):
        from federation_terms_fixture import fixture
        for branch,served in (('meals',3),('hold',0),('no-votes',None)):
            r=audit.audit(fixture(branch))
            [chain]=[x for x in r['unique_chains'] if x['channel']=='federation_relief']
            self.assertEqual(len(chain['recorded_choices_with_effect']),3 if served is not None else 1)
            if served is None:
                self.assertEqual(chain['status'],'expired')
                self.assertNotIn('grant_food',chain['terminal'])
            else:
                end=chain['terminal']
                self.assertEqual(end['grant_food'],3)
                self.assertEqual(end['same_round_all_reserve_meals'],served)
                self.assertEqual(end['reserve_meal_attribution'],'pooled_stock_not_attributed_to_this_grant')
                self.assertEqual(end['recorded_independent_approvals'],['b','c'])
                self.assertIsNone(end['control_by_exact_event'])
            forged=next(x for x in rows(r,'approve_federation') if x['seat']=='d')
            self.assertIsNone(forged['start'])
            self.assertEqual(forged['selection'],'target_unverified')
