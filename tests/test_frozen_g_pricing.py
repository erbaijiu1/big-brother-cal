import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from server_mgr.pricing_utils import check_if_channel_rule_filter,get_region_rules,get_type_max_fee
from tool.align_frozen_g import region_rules


class FrozenGPricingTest(unittest.TestCase):
    def test_missing_zero_negative_quantity_is_filtered_but_large_box_counts_are_allowed(self):
        rule=SimpleNamespace(channel='冻G',filter_rules='[]')
        cfg=SimpleNamespace(filter_rules='{"quantity_lt":1}')
        with patch('server_mgr.pricing_utils.get_channel_config_by_channel',return_value=cfg):
            for quantity,expected in [(None,True),(0,True),(-1,True),(1,False),(4,False),(100,False)]:
                self.assertEqual(check_if_channel_rule_filter(rule,{},20,0,quantity),expected)
            self.assertTrue(check_if_channel_rule_filter(rule,{'_quote_quantity':1},20,0,0))

    def test_quantity_condition_does_not_add_frozen_q_upstairs_or_island_restrictions(self):
        rule=SimpleNamespace(channel='冻G',filter_rules='[]')
        cfg=SimpleNamespace(filter_rules='{"quantity_lt":1}')
        with patch('server_mgr.pricing_utils.get_channel_config_by_channel',return_value=cfg):
            self.assertFalse(check_if_channel_rule_filter(rule,{'district':4,'need_go_upstairs':'1','has_elevator':'1'},20,0,7))

    def test_all_four_hong_kong_island_districts_use_island_delivery(self):
        for district in (1,2,3,4):
            _,delivery=get_region_rules(json.dumps(region_rules()),{'district':district})
            self.assertEqual(delivery[0]['unit_price'],160)
        self.assertEqual(get_region_rules(json.dumps(region_rules()),{'district':9}),([],[]))

    def test_normal_and_island_delivery_charge_per_started_group_of_three(self):
        for price in (90,160):
            rules=json.dumps([{'range':'0-99999999','prize_type':'PCS','unit_price':price,'minimum_unit':3}])
            for quantity,groups in [(1,1),(3,1),(4,2),(6,2),(7,3),(10,4)]:
                fee=get_type_max_fee(rules,0,20,quantity,[],'delivery_fee','派送费',{'is_inner':True})
                self.assertEqual(fee,price*groups)


if __name__=='__main__':
    unittest.main()
