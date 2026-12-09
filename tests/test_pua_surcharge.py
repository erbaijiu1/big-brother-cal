import unittest
from unittest.mock import patch

from server_mgr.pricing_utils import calculate_surcharge_with_breakdown_new
from api.channel_mgr_api import ChannelSurchargePayload


class PuaSurchargeTest(unittest.TestCase):
    def test_editor_payload_preserves_grouping_and_size_conditions(self):
        payload = ChannelSurchargePayload(surcharges=[
            {'key': 'cross_sea', 'title': '过海费', 'price': 30, 'conditions': {'cargo_size': 'small'}},
            {'key': 'remote', 'title': '偏远费', 'price': 200},
        ])
        saved = payload.model_dump()['surcharges']
        self.assertEqual(saved[0]['key'], 'cross_sea')
        self.assertEqual(saved[0]['conditions']['cargo_size'], 'small')
        self.assertEqual(saved[1]['key'], 'remote')

    def test_known_weight_or_volume_is_sufficient_for_cross_sea_fee(self):
        rules = [
            {'key': 'cross_sea', 'type': 'area', 'price': 30,
             'conditions': {'cargo_size': 'small'}, 'scope': {}, 'combine': 'max'},
            {'key': 'cross_sea', 'type': 'area', 'price': 50,
             'conditions': {'cargo_size': 'large'}, 'scope': {}, 'combine': 'max'},
        ]
        with patch('server_mgr.pricing_utils.get_district_name_by_id', return_value='中西區'), \
             patch('server_mgr.pricing_utils.get_sub_district_name_by_sub_id', return_value='中環'):
            for weight, volume, expected in [(20, 0, 30), (0, 0.1, 30), (40, 0.2, 30),
                                              (40.01, 0, 50), (0, 0.2001, 50), (100, 1, 50), (0, 0, 0)]:
                with self.subTest(weight=weight, volume=volume):
                    fees = calculate_surcharge_with_breakdown_new({'weight': weight, 'volume': volume}, rules)
                    self.assertEqual(sum(f.amount for f in fees), expected)


if __name__ == '__main__':
    unittest.main()
