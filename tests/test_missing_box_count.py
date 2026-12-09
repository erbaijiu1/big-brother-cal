import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from server_mgr.pricing_utils import check_if_channel_rule_filter, get_type_max_fee, pricing_requires_box_count


class MissingBoxCountTest(unittest.TestCase):
    def rule(self, delivery, regions=None):
        return SimpleNamespace(channel='test', filter_rules='[]', unit_price_rules='[]',
                               delivery_fee_rules=json.dumps(delivery), region_rules=regions)

    def test_weight_and_boxes_take_maximum_for_one_fee_not_sum(self):
        fees = [{'range': '0-99999', 'prize_type': 'KG', 'base_fees': 80, 'deduction_value': 30, 'unit_price': 1},
                {'range': '0-99999', 'prize_type': 'PCS', 'base_fees': 80, 'deduction_value': 1, 'unit_price': 30}]
        for weight, boxes, expected in [(60, 3, 140), (100, 2, 150)]:
            self.assertEqual(get_type_max_fee(json.dumps(fees), 0, weight, boxes, [], 'delivery_fee', '派送费', {'is_inner': True}), expected)

    def test_missing_count_blocks_mixed_and_box_only_rules_not_weight_only(self):
        for fees, expected in [([{'prize_type': 'KG'}], False),
                               ([{'prize_type': 'KG'}, {'prize_type': 'PCS'}], True),
                               ([{'prize_type': 'PCS'}], True)]:
            rule = self.rule(fees)
            with patch('server_mgr.pricing_utils.check_if_channel_filter', return_value=False):
                for count in (None, 0):
                    self.assertEqual(check_if_channel_rule_filter(rule, {}, 60, 0, count), expected)
                self.assertFalse(check_if_channel_rule_filter(rule, {}, 60, 0, 3))

    def test_regional_box_rules_are_detected_and_top_level_spoofing_cannot_bypass(self):
        rule = self.rule([{'prize_type': 'KG'}])
        with patch('server_mgr.pricing_utils.get_region_rules', return_value=([], [{'prize_type': 'PCS'}])):
            self.assertTrue(pricing_requires_box_count(rule, {}))
            self.assertTrue(check_if_channel_rule_filter(rule, {'_quote_quantity': 3}, 60, 0, 0))


if __name__ == '__main__':
    unittest.main()
