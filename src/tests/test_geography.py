from copy import deepcopy
import hashlib
import json
from pathlib import Path
import unittest

import geography as g

DATA=Path(__file__).resolve().parents[1]/'data'/'geography'

def read(name):
    return json.loads((DATA/name).read_text())


class CoastlineTests(unittest.TestCase):
    def test_pinned_cropped_profile_is_exact_and_reproducible(self):
        prov=read('provenance.json')
        raw=(DATA/'iceland-land.geojson').read_bytes()
        grid=(DATA/'iceland-profile.json').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),prov['crop_file_sha256'])
        self.assertEqual(hashlib.sha256(grid).hexdigest(),prov['grid_file_sha256'])
        shape=json.loads(raw)
        self.assertEqual(len(shape['features']),1)
        first=g.rasterize(shape,prov['crop_bbox'],*prov['grid_size'])
        second=g.rasterize(shape,[float(v) for v in prov['crop_bbox']],*prov['grid_size'])
        self.assertEqual(first,second)
        grid=json.loads(grid)
        self.assertEqual({k:v for k,v in grid.items() if k!='source_sha256'},first)
        self.assertEqual(first['grid_sha256'],prov['grid_sha256'])
        tiles=first['tiles']
        self.assertEqual(len(set(t['id'] for t in tiles)),640)
        self.assertEqual(sum(t['terrain']=='plains' for t in tiles),139)
        self.assertEqual(sum(t['terrain']=='sea' for t in tiles),501)
        self.assertTrue(any(t['coast'] for t in tiles))

    def test_polygon_holes_and_multipolygon_from_cell_centers(self):
        p=[[[-1,-1],[2,-1],[2,2],[-1,2],[-1,-1]],[[0,0],[1,0],[1,1],[0,1],[0,0]]]
        island=[[[2,2],[3,2],[3,3],[2,3],[2,2]]]
        grid=g.rasterize({'type':'MultiPolygon','coordinates':[p,island]},[-1,-1,3,3],4,4)
        t={(x['x'],x['y']):x['terrain'] for x in grid['tiles']}
        self.assertEqual(t[(1,2)],'sea')
        self.assertEqual(t[(0,2)],'plains')
        self.assertEqual(t[(3,0)],'plains')
        self.assertEqual(t[(0,0)],'sea')

    def test_malformed_unsupported_and_antimeridian_inputs_rejected(self):
        valid={'type':'Polygon','coordinates':[[[0,0],[1,0],[1,1],[0,0]]]}
        with self.assertRaises(ValueError):g.rasterize(valid,[170,-20,-170,20],10,10)
        with self.assertRaises(ValueError):g.rasterize(valid,[None,-1,1,1],10,10)
        with self.assertRaises(ValueError):g.rasterize(valid,[0,0,2,2],121,10)
        with self.assertRaises(ValueError):g.rasterize({'type':'Point','coordinates':[0,0]},[0,0,1,1],10,10)
        with self.assertRaises(ValueError):g.rasterize({'type':'Polygon','coordinates':[[[0,0],[1,0],[1,1],[0,1]]]},[0,0,1,1],10,10)
        with self.assertRaises(ValueError):g.rasterize({'type':'Polygon','coordinates':[[[0,0],[1,0],[2,0],[0,0]]]},[0,0,2,1],10,10)


class CivilianFreightTests(unittest.TestCase):
    def setUp(self):
        self.src=read('freight-basin.json')
        self.r=self.plan()

    def plan(self,**edit):
        c={**self.src,**edit}
        return g.plan_routes(c['tiles'],c['roads'],c['rivers'],c['ports'])

    def test_freight_mode_and_season_change_the_quote(self):
        spring=g.quote(self.r,'a','d','spring')
        self.assertEqual(spring['duration_turns'],5)
        self.assertEqual([x['mode'] for x in spring['steps']],['transfer','river','river','river','transfer'])
        winter=g.quote(self.r,'a','d','winter')
        self.assertEqual(winter['duration_turns'],11)
        self.assertEqual([x['mode'] for x in winter['steps']],['road','road','road'])
        self.assertEqual(g.quote(self.r,'a','d','summer')['duration_turns'],8)
        self.assertEqual([x['turns'] for x in winter['steps']],[3,4,4])
        self.assertIsNone(g.quote(self.r,'r0','r3','winter'))

    def test_river_flow_direction_and_port_transfer(self):
        up=g.quote(self.r,'d','a','spring')
        self.assertEqual(up['duration_turns'],8)
        self.assertEqual([x['direction'] for x in up['steps'] if x['mode']=='river'],['upstream']*3)
        self.assertEqual(up['steps'][0]['port'],'eastern-quay')
        self.assertEqual(up['steps'][-1]['next_mode'],'road')
        sealed=self.plan(roads=[],ports=[self.src['ports'][0]])
        self.assertIsNone(g.quote(sealed,'a','d','spring'))

    def test_disrupted_edges_force_sea_detour_or_no_route(self):
        closed=['road:b@c','river:r1@r2']
        sea=g.quote(self.r,'a','d','summer',closed_edges=closed)
        self.assertEqual(sea['tiles'],['a','s0','s1','s2','s3','d'])
        self.assertEqual(sea['duration_turns'],8)
        self.assertEqual(sum(x['mode']=='sea' for x in sea['steps']),3)
        self.assertEqual(sum(x['turns'] for x in sea['steps']),sea['duration_turns'])
        self.assertIsNone(g.quote(self.r,'a','d','summer',closed_edges=closed+['sea:s1@s2']))

    def test_restricted_quote_has_no_hidden_ports_edges_or_endpoints(self):
        all_tiles={x['id'] for x in self.src['tiles']}
        known={'tiles':all_tiles,'roads':{'road:a@b','road:b@c','road:c@d'},'rivers':set(),'ports':set()}
        self.assertEqual(g.quote(self.r,'a','d','spring',visibility=known)['tiles'],['a','b','c','d'])
        self.assertIsNone(g.quote(self.r,'a','d','spring',visibility={**known,'roads':set()}))
        self.assertIsNone(g.quote(self.r,'a','d','spring',visibility={**known,'tiles':all_tiles-{'d'}}))
        self.assertIsNone(g.quote(self.r,'a','not-in-map','spring',visibility=known))

    def test_transport_refuses_teleporting_or_illegal_infrastructure(self):
        with self.assertRaisesRegex(ValueError,'adjacent'):self.plan(roads=[{'a':'a','b':'d'}])
        with self.assertRaisesRegex(ValueError,'terrain'):self.plan(roads=[{'a':'a','b':'r0'}])
        with self.assertRaisesRegex(ValueError,'terrain'):self.plan(rivers=[{'from':'s0','to':'s1'}])
        with self.assertRaisesRegex(ValueError,'unique'):self.plan(roads=[{'a':'a','b':'b'},{'a':'b','b':'a'}])
        with self.assertRaisesRegex(ValueError,'stand on land'):self.plan(ports=[{'id':'p','land':'s0','berths':['a']}])
        with self.assertRaisesRegex(ValueError,'adjacent sea'):self.plan(ports=[{'id':'p','land':'a','berths':['s3']}])
        with self.assertRaisesRegex(ValueError,'navigable river'):self.plan(rivers=[],ports=[{'id':'p','land':'a','berths':['r0']}])
        with self.assertRaisesRegex(ValueError,'season'):g.quote(self.r,'a','d','monsoon')

    def test_reordered_inputs_remain_deterministic_and_independent_of_units(self):
        rev={k:list(reversed(self.src[k])) for k in ('tiles','roads','rivers','ports')}
        r=self.plan(**rev)
        for season in g.SEASONS:
            self.assertEqual(g.quote(self.r,'d','a',season),g.quote(r,'d','a',season))
        c=deepcopy(self.src)
        c['units']=[{'tile':'b','kind':'decorative'}]
        u=self.plan(**c)
        self.assertEqual(g.quote(self.r,'a','d','summer'),g.quote(u,'a','d','summer'))
        c['tiles'][0]['terrain']='sea'
        self.assertEqual(g.quote(self.r,'a','d','summer'),g.quote(u,'a','d','summer'))

if __name__=='__main__':unittest.main()
