"""Synthetic offline cross-module checks; no live map, camera, or vehicle access."""
import unittest
from route_review import review
from curve_pair_review import audit

class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.route = dict(trigger='route_control', route_revision='v1',
                          location_route_revision='v1', fetch_status='ok',
                          location=[13.7, 100.6], location_fresh=True,
                          route_fresh=True, provider_match='matched')
        self.m = dict(run_id='synthetic', route_revision='v1', curve_id='c1',
                      source='map', mono_s=10, direction='left', fresh=True)
        self.c = dict(self.m, source='camera', mono_s=18)

    def pair(self, route=None, camera=None):
        observed = review(self.route if route is None else route)
        m = dict(self.m, route_match_reported=(observed['status']=='REVIEW_MATCH_REPORTED'))
        return audit([m, self.c if camera is None else camera])

    def test_agreement(self):
        result = self.pair()
        self.assertEqual(result['counts'], {'DIRECTION_AGREEMENT': 1})
        self.assertEqual(result['pairs'][0]['map_lead_seconds'], 8)

    def test_disagreement(self):
        self.assertEqual(self.pair(camera=dict(self.c,direction='right'))['counts'], {'DIRECTION_DISAGREEMENT': 1})

    def test_timeout(self):
        self.assertEqual(self.pair(route=dict(self.route,fetch_status='timeout'))['comparable_pairs'], 0)

    def test_stale_route(self):
        self.assertEqual(self.pair(route=dict(self.route,route_fresh=False))['comparable_pairs'], 0)

    def test_ambiguous_location(self):
        self.assertEqual(self.pair(route=dict(self.route,provider_match='ambiguous'))['comparable_pairs'], 0)

    def test_revision_mismatch(self):
        self.assertEqual(self.pair(route=dict(self.route,location_route_revision='v2'))['comparable_pairs'], 0)

    def test_reroute_separates_pairs(self):
        self.assertEqual(self.pair(camera=dict(self.c,route_revision='v2'))['counts'], {'MAP_ONLY':1,'CAMERA_ONLY':1})

    def test_rerouting_trigger(self):
        self.assertEqual(self.pair(route=dict(self.route,trigger='rerouting'))['comparable_pairs'], 1)

    def test_camera_only(self):
        self.assertEqual(audit([self.c])['counts'], {'CAMERA_ONLY':1})

    def test_map_only(self):
        self.assertEqual(audit([self.m])['counts'], {'MAP_ONLY':1})

    def test_camera_first(self):
        self.assertEqual(self.pair(camera=dict(self.c,mono_s=9))['pairs'][0]['map_lead_seconds'], -1)

    def test_duplicate(self):
        self.assertEqual(audit([self.m,self.m,self.c])['counts'], {'DUPLICATE_REVIEW_REQUIRED':1})

if __name__ == '__main__':
    unittest.main()
