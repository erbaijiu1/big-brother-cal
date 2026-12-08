import unittest
from unittest.mock import patch

from server_mgr.pricing_utils import get_type_max_fee
from server_mgr.customer_quote_utils import build_customer_fee_summary


class PricingFeeDetailsTest(unittest.TestCase):
    def test_unmatched_transport_rule_still_exposes_calculated_base_fee(self):
        details = []
        rules = '[{"prize_type":"KG", "range":"100-200", "unit_price":1}]'
        with patch('server_mgr.pricing_utils.calculate_range_fee', return_value=(0, None)), \
             patch('server_mgr.pricing_utils.config.EXTRA_FEE_ITEMS', 'unit_price'), \
             patch('server_mgr.pricing_utils.calculate_customer_profit', return_value=30):
            amount = get_type_max_fee(rules, 0, 20, 1, details, 'unit_price', '运输费用', {})
        self.assertEqual(amount, 30)
        details.append({'name': 'delivery_fee', 'amount': 105})
        summary = build_customer_fee_summary(details, 135, None)
        self.assertEqual(summary['customer_fee_details'][0],
                         {'code': 'transport_fee', 'name': '中港运输费', 'amount': 30})
        self.assertEqual(summary['calculated_subtotal'], 135)
        self.assertFalse(summary['minimum_applied'])

    def test_no_positive_fee_does_not_create_artificial_transport_charge(self):
        details = []
        with patch('server_mgr.pricing_utils.calculate_range_fee', return_value=(0, None)):
            amount = get_type_max_fee('[{}]', 0, 20, 1, details, 'unit_price', '运输费用', {'is_inner': True})
        self.assertEqual(amount, 0)
        self.assertEqual(details, [])


if __name__ == '__main__':
    unittest.main()
