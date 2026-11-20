import unittest
from unittest.mock import patch
import hayes_scene_review_runtime as runner

class BirthHistoryRuntimeTests(unittest.TestCase):
    def call(self, settings, ancestors=False):
        return runner.read_history_with_policy({'frames':[]}, 8, [], [0,1], [1,1,4], lambda f:None,
                                               settings, use_distinct_ancestors=ancestors)
    def test_default_and_enabled_are_forwarded_to_real_history_reader(self):
        for settings,expected in [({},False),({'observed_division_endpoints':False},False),
                                  ({'observed_division_endpoints':True},True)]:
            with self.subTest(settings=settings), patch('hayes_tracking.scene_persistence.historical_basin_separation',return_value={'marker':1}) as reader:
                self.assertEqual(self.call(settings),{'marker':1})
                self.assertEqual(reader.call_args.kwargs,{'observed_division_endpoints':expected})
    def test_invalid_policy_is_not_coerced_or_sent_to_reader(self):
        for value in ('true','false',1,0,None):
            with self.subTest(value=value), patch('hayes_tracking.scene_persistence.historical_basin_separation') as reader:
                with self.assertRaisesRegex(ValueError,'explicit boolean'):self.call({'observed_division_endpoints':value})
                reader.assert_not_called()
    def test_ancestry_path_keeps_its_original_interface(self):
        with patch('hayes_tracking.scene_ancestry.ancestral_basin_separation',return_value={'marker':2}) as reader, patch('hayes_tracking.scene_persistence.historical_basin_separation') as direct:
            self.assertEqual(self.call({'observed_division_endpoints':True},True),{'marker':2})
            self.assertEqual(reader.call_args.kwargs,{})
            direct.assert_not_called()
if __name__=='__main__':unittest.main()
