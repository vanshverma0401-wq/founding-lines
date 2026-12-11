"""Synthetic model buffers/adapters; no server, provider, API key or live model."""
import json
from hashlib import sha256
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import study_four_local as s
from release_acceptance_study import study_check


def fixture_gguf(architecture,context):
    def pack_str(v):
        b=v.encode();return struct.pack('<Q',len(b))+b
    rows=pack_str('general.architecture')+struct.pack('<I',8)+pack_str(architecture)
    rows+=pack_str('tokenizer.placeholder')+struct.pack('<IIQbb',9,0,2,1,2)
    rows+=pack_str(architecture+'.context_length')+struct.pack('<II',4,context)
    return struct.pack('<4sIQQ',b'GGUF',3,0,3)+rows


def models():
    return {r:{'local_id':k,'label':label,'snapshot_id':tag+'@'+h,
                'weights_sha256':'sha256:'+h} for r,(k,label,tag,h) in zip('ABCD',s.CATALOG)}


def plan(nonce='0123456789abcdef0123456789abcdef'):
    return {'registration_sha256':'1'*64,'rotations':{r:s.rotation_seats(models(),r,nonce) for r in s.ROTATIONS}}


def qualification(p,success=True):
    return s.digest_record({'schema_version':1,'host':'Mac-Studio.local','api_spend_usd':0,
        'registration_sha256':p['registration_sha256'],'qualification_passed':success,'source_refs':{'example.json':'d'*64},
        'token_checks':{r:{'context_pass':True,'spare_after_output_tokens':16384-256-10000,
                          'samples':264,'max_prompt_tokens':10000,'native_slot_context_tokens':16384} for r in 'ABCD'},
        'benchmark_rounds':[{r:{'role':r,'accepted':True,'seconds':16.0,'attempts':1} for r in 'ABCD'} for _ in range(2)]},
        'qualification_sha256')


class FourLocal(unittest.TestCase):
    def test_fixed_exact_rotations_and_predeclared_different_seeds(self):
        p=plan()
        self.assertEqual(tuple(p['rotations']),s.ROTATIONS)
        self.assertEqual(s.SCHEDULE.count,65)
        self.assertEqual(len({v['seed_base'] for a in p['rotations'].values() for v in a.values()}),16)
        self.assertNotEqual(p['rotations'],plan('2'*32)['rotations'])
        self.assertEqual(p,plan())
        for lane in 'abcd':
            self.assertEqual(len({a[lane]['weights_sha256'] for a in p['rotations'].values()}),4)
        with self.assertRaisesRegex(ValueError,'Select exact'):
            s.rotation_seats(models(),'ABDC','0'*32)

    def test_exact_gguf_hash_context_partial_and_symlink_vectors(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)/'local';extra=Path(d)/'extra';base.mkdir();extra.mkdir();catalog=[]
            for i in range(4):
                p=(base if i<2 else extra)/f'x{i}.gguf'
                b=fixture_gguf(f'arch{i}',32768);p.write_bytes(b)
                catalog.append((f'x{i}',f'Label {i}',f'local/arch{i}',sha256(b).hexdigest()))
            self.assertEqual([x['declared_context_tokens'] for x in s.model_pins(base,extra,catalog).values()],[32768]*4)
            p=extra/'x3.gguf'
            p.rename(extra/'x3.gguf.part')
            with self.assertRaisesRegex(ValueError,'already-staged'):
                s.model_pins(base,extra,catalog)
            p.symlink_to(extra/'x3.gguf.part')
            with self.assertRaisesRegex(ValueError,'already-staged'):
                s.model_pins(base,extra,catalog)
            p.unlink();p.write_bytes(fixture_gguf('other',4096))
            with self.assertRaisesRegex(ValueError,'context'):
                s.model_pins(base,extra,catalog)
            p.write_bytes(fixture_gguf('other',32768))
            with self.assertRaisesRegex(ValueError,'checksum'):
                s.model_pins(base,extra,catalog)

    def test_duplicate_snapshot_bytes_rejected_even_when_labels_differ(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);catalog=[]
            for i in range(4):
                b=fixture_gguf(f'arch{i%3}',32768)
                (p/f'x{i}.gguf').write_bytes(b)
                catalog.append((f'x{i}',f'Label {i}',f'local/arch{i}',sha256(b).hexdigest()))
            with self.assertRaisesRegex(ValueError,'distinct'):
                s.model_pins(p,p,catalog)

    def test_study_excludes_changed_clock_resume_and_redacted_refs(self):
        pristine={'status':'ended','evidence':'studio-real-clock','active_elapsed_ns':3600000000000,
                  'paused_elapsed_ns':0,'recoveries':[],'missed_windows':0,'committed_rounds':65,
                  'schedule':dict(s.SCHEDULE.__dict__)}
        self.assertTrue(s.eligible_clock(pristine))
        for details in ({'recoveries':[{}]},{'missed_windows':1},{'committed_rounds':64},
                {'evidence':'synthetic'},{'schedule':{**s.SCHEDULE.__dict__,'cadence_ns':59}},
                {'active_elapsed_ns':3599000000000}):
            self.assertFalse(s.eligible_clock({**pristine,**details}))
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'public.json';path.write_text(json.dumps({'mode':'public-map-only','turns':[]}))
            c=s.engine.load_config(s.ROOT/'scenario-study-fair-start.json')
            with self.assertRaisesRegex(ValueError,'not a redacted archive'):
                s.corpus(c,[path])

    def test_registration_is_read_only_and_nonce_round_trips(self):
        with tempfile.TemporaryDirectory() as d:
            native=Path(d)/'llama-server';native.write_bytes(b'not a server')
            case=Path(d)/'scenario.json';original=(s.ROOT/'scenario-study-fair-start.json').read_text()
            case.write_text(original)
            with patch.object(s.shutil,'which',return_value=str(native)),patch.object(s,'model_pins',return_value=models()),                    patch.object(s.live,'server') as noncall:
                a=s.register(case,d,d,nonce='e'*32)
                s.reverify(a)
                self.assertFalse(a['models_qualified'])
                self.assertEqual(a['api_spend_usd'],0)
                self.assertEqual(a['sampling_nonce'],'e'*32)
                self.assertEqual(set(a['rotations']),set(s.ROTATIONS))
                self.assertIn('study_four_local.py',a['source_pins'])
                self.assertEqual(a['study_verifier_sha256'],s.live.sha(s.VERIFIER))
                with patch.object(s.timed_match,'source_pins',return_value={'study_four_local.py':'changed'}):
                    with self.assertRaisesRegex(ValueError,'source'):
                        s.reverify(a)
                noncall.assert_not_called()
                edited=json.loads(original);edited['seed']+=2
                case.write_text(json.dumps(edited))
                with self.assertRaisesRegex(ValueError,'scenario'):
                    s.reverify(a)
                case.write_text(original)
                native.write_bytes(b'changed')
                with self.assertRaisesRegex(ValueError,'binary changed'):
                    s.reverify(a)

    def test_timing_and_context_receipt_cannot_be_omitted_or_substituted(self):
        p=plan();q=qualification(p)
        self.assertEqual(s.validate_qualification(p,q),q)
        with self.assertRaisesRegex(ValueError,'successful'):
            s.validate_qualification(p,qualification(p,False))
        with self.assertRaisesRegex(ValueError,'successful'):
            s.validate_qualification({**p,'registration_sha256':'2'*64},q)
        q['benchmark_rounds'][1]['D']['seconds']=40
        q.pop('qualification_sha256')
        q=s.digest_record(q,'qualification_sha256')
        with self.assertRaisesRegex(ValueError,'timing'):
            s.validate_qualification(p,q)

    def test_blocked_preregistration_cannot_reach_native_or_lease(self):
        p=plan()
        with patch.object(s,'reverify'),patch.object(s,'acquire') as lock,patch.object(s,'open_servers') as server:
            with self.assertRaisesRegex(ValueError,'successful'):
                s.run_match(p,qualification(p,False),'ABCD',Path('not-used'),Path('not-used'))
            lock.assert_not_called();server.assert_not_called()

    def test_exact_only_once_fresh_serial_sessions(self):
        p=plan();q=qualification(p)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);registry=root/'plan.sessions'
            with self.assertRaisesRegex(ValueError,'in order'):
                s.reserve_session(registry,p,q,'BADC',root/'wrong')
            file,a=s.reserve_session(registry,p,q,'ABCD',root/'abcd')
            with self.assertRaisesRegex(ValueError,'preserved'):
                s.reserve_session(registry,p,q,'ABCD',root/'not_reused')
            with self.assertRaisesRegex(ValueError,'must seal'):
                s.reserve_session(registry,p,q,'BADC',root/'badc')
            file.write_text(json.dumps({**a,'status':'sealed'}))
            _,data=s.reserve_session(registry,p,q,'BADC',root/'badc')
            self.assertEqual(data['rotation'],'BADC')

    def test_only_committed_registered_seed_differences_may_vary(self):
        p=plan();rows=[]
        for i,rotation in enumerate(s.ROTATIONS):
            a=p['rotations'][rotation]
            rows.append({'common':{'live_mode':'timed-models','schedule':{'policy':'automatic','preset_minutes':60},
                 'scenario_sha256':'same','seat_seed_bases':{k:v['seed_base'] for k,v in a.items()}},
                 'replay_sha256':str(i),'sealed_status':'ended','clock_evidence':'studio-real-clock','active_elapsed_ns':3600000000000,
                 'seats':{k:{'identity':{'mode':'local','provider':'llama.cpp','id':v['exact_model'],'weights_sha256':v['weights_sha256']},
                             'denominators':{'accepted_automatic_model':1}} for k,v in a.items()}})
        with self.assertRaisesRegex(ValueError,'mismatch'):
            study_check(rows)  # the old gate remains strict
        v=s.registered_design(p,rows,study_check)
        self.assertTrue(v['each_identity_once_per_seat'])
        rows[2]['common']['seat_seed_bases']['a']+=1
        with self.assertRaisesRegex(ValueError,'do not match'):
            s.registered_design(p,rows,study_check)


if __name__=='__main__':unittest.main()
