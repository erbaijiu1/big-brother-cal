import unittest
from types import SimpleNamespace
from unittest.mock import patch

from server_mgr.pricing_utils import check_if_channel_rule_filter, check_filter_rule_imp


FILTER = {'sub_districts_in': ['南丫岛', '南丫島'], 'kg_gt': 30}


class HumenLammaFilterTest(unittest.TestCase):
    def test_only_lamma_above_30kg_is_excluded(self):
        for area, weight, excluded in [
            ('南丫岛', 29.9, False), ('南丫島', 30, False),
            ('南丫岛', 30.01, True), ('南丫島', 100, True),
            ('观塘', 100, False), ('', 100, False), (None, 100, False),
        ]:
            with self.subTest(area=area, weight=weight):
                self.assertEqual(check_filter_rule_imp(FILTER, {'sub_district': area}, weight, 0), excluded)

    def test_numeric_district_id_is_resolved(self):
        with patch('server_mgr.pricing_utils.get_sub_district_name_by_sub_id', return_value='南丫島') as resolve:
            self.assertTrue(check_filter_rule_imp(FILTER, {'sub_district': '140'}, 31, 0))
            self.assertFalse(check_filter_rule_imp(FILTER, {'sub_district': '140'}, 30, 0))
            resolve.assert_called_with(140)

    def test_missing_area_does_not_match_legacy_combined_filter(self):
        legacy = {'sub_districts_in': '南丫島', 'kg_range': '30-999999'}
        self.assertFalse(check_filter_rule_imp(legacy, {}, 50, 0))

    def test_channel_configuration_does_not_affect_other_channels(self):
        def channel_config(channel):
            return SimpleNamespace(filter_rules=FILTER if channel == '虎门B' else '{}')

        with patch('server_mgr.pricing_utils.get_channel_config_by_channel', side_effect=channel_config):
            for channel, excluded in [('虎门B', True), ('普A', False)]:
                rule = SimpleNamespace(channel=channel, filter_rules='[]')
                self.assertEqual(check_if_channel_rule_filter(rule, {'sub_district': '南丫岛'}, 31, 0), excluded)


if __name__ == '__main__':
    unittest.main()
