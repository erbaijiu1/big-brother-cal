import json
import math
import unittest

from server_mgr.pricing_utils import get_type_max_fee


class HumenWeightRoundingTest(unittest.TestCase):
    def quote(self, rules, weight, volume=0):
        details = []
        price = get_type_max_fee(json.dumps(rules), volume, weight, 1, details,
                                 'unit_price', '运输费用', {'is_inner': True})
        return price, details

    def test_first_40kg_is_one_tier_with_155_cap(self):
        rules = [
            {'range': '0-40', 'base_fees': 30, 'unit_price': 6, 'deduction_value': 1,
             'max_fee': 155, 'prize_type': 'KG', 'round_weight_up': True},
            {'range': '40-50', 'prize': 160, 'prize_type': 'KG', 'round_weight_up': True},
        ]
        for weight, expected in [(1, 30), (20, 144), (21, 150), (21.1, 155), (22, 155), (40, 155), (40.1, 160), (50, 160)]:
            with self.subTest(weight=weight):
                self.assertEqual(self.quote(rules, weight)[0], expected)

    def test_round_before_matching_weight_tiers(self):
        rules = [
            {'range': '90-129', 'unit_price': 3.5, 'prize_type': 'KG', 'round_weight_up': True},
            {'range': '129-220', 'unit_price': 3.2, 'prize_type': 'KG', 'round_weight_up': True},
            {'range': '220-999999', 'unit_price': 2.6, 'prize_type': 'KG', 'round_weight_up': True},
        ]
        for weight, expected in [(129, 451.5), (129.5, 416), (220, 704), (220.5, 574.6)]:
            with self.subTest(weight=weight):
                price, details = self.quote(rules, weight)
                self.assertEqual(price, expected)
                self.assertEqual(details[0].applied_value, math.ceil(weight))

    def test_volume_weight_is_also_rounded_up(self):
        rules = [{'range': '0-999999', 'unit_price': 6, 'prize_type': 'KG', 'round_weight_up': True}]
        price, details = self.quote(rules, 1, 0.1001)
        self.assertEqual(price, 126)
        self.assertEqual(details[0].applied_value, 21)

    def test_other_channels_keep_decimal_weight(self):
        rules = [{'range': '0-999999', 'unit_price': 6, 'prize_type': 'KG'}]
        self.assertEqual(self.quote(rules, 20.5)[0], 123)

    def test_rice_50kg_stays_in_lower_tier(self):
        rules = [
            {'range': '0-50', 'base_fees': 50, 'unit_price': 6, 'deduction_value': 1, 'prize_type': 'KG', 'round_weight_up': True},
            {'range': '50-999999', 'base_fees': 30, 'unit_price': 4, 'deduction_value': 1, 'prize_type': 'KG', 'round_weight_up': True},
        ]
        self.assertEqual(self.quote(rules, 50)[0], 344)
        self.assertEqual(self.quote(rules, 50.1)[0], 230)


if __name__ == '__main__':
    unittest.main()
