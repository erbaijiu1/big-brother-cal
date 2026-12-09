import unittest
from types import SimpleNamespace
from unittest.mock import patch

from server_mgr.pricing_utils import check_if_channel_rule_filter
from tool.align_frozen_q import MANUAL_GUARD
from utils.delivery_guard import requires_manual_delivery
from utils.quote_categories import merge_category_rules


class FrozenQPricingTest(unittest.TestCase):
    def context(self,**overrides):
        return {'district':9,'_quote_quantity':1,'_quote_weight':20,'_quote_volume':0,**overrides}

    def test_only_one_to_three_boxes_auto_quote(self):
        guard=MANUAL_GUARD['manual_delivery_guard']
        for boxes,manual in [(0,True),(1,False),(2,False),(3,False),(4,True),(100,True),(None,True)]:
            self.assertEqual(requires_manual_delivery(self.context(_quote_quantity=boxes),guard),manual)

    def test_hong_kong_island_unknown_destination_and_missing_cargo_are_manual(self):
        guard=MANUAL_GUARD['manual_delivery_guard']
        for district in (1,2,3,4,None,'香港島',999):
            self.assertTrue(requires_manual_delivery(self.context(district=district),guard))
        self.assertTrue(requires_manual_delivery(self.context(_quote_weight=0),guard))
        self.assertFalse(requires_manual_delivery(self.context(_quote_weight=0,_quote_volume=.1),guard))

    def test_pickup_and_upstairs_are_manual_but_false_flags_are_allowed(self):
        guard=MANUAL_GUARD['manual_delivery_guard']
        for extra in [{'delivery_type':'self_pickup'},{'service_type':'pickup'},
                      {'self_pickup':True},{'need_go_upstairs':'1'}]:
            self.assertTrue(requires_manual_delivery(self.context(**extra),guard))
        self.assertFalse(requires_manual_delivery(self.context(need_go_upstairs='0',self_pickup=False),guard))

    def test_extra_data_cannot_spoof_box_count_or_cargo_weight(self):
        config=SimpleNamespace(filter_rules=MANUAL_GUARD)
        rule=SimpleNamespace(channel='冻Q',filter_rules='[]')
        with patch('server_mgr.pricing_utils.get_channel_config_by_channel',return_value=config):
            self.assertTrue(check_if_channel_rule_filter(rule,{'district':9,'_quote_quantity':1},20,0,4))
            self.assertTrue(check_if_channel_rule_filter(rule,{'district':9,'_quote_weight':20},0,0,1))
            self.assertFalse(check_if_channel_rule_filter(rule,{'district':9},20,0,3))

    def test_destination_subdistrict_mismatch_requires_manual_confirmation(self):
        with patch('db.sub_district_db_handle.get_sub_district_by_id',return_value=SimpleNamespace(district_id=1)):
            self.assertTrue(requires_manual_delivery(self.context(sub_district=6),MANUAL_GUARD['manual_delivery_guard']))

    def test_specific_channel_overrides_parent_without_losing_other_channels(self):
        specific=[SimpleNamespace(id=60,channel='冻Q')]
        parent=[SimpleNamespace(id=50,channel='冻A'),SimpleNamespace(id=44,channel='冻B'),
                SimpleNamespace(id=39,channel='冻C'),SimpleNamespace(id=999,channel='冻Q')]
        self.assertEqual([row.id for row in merge_category_rules(specific,parent)],[60,50,44,39])

    def test_explicitly_disabled_child_rule_does_not_fall_back_to_parent(self):
        parents=[SimpleNamespace(id=50,channel='冻A'),SimpleNamespace(id=44,channel='冻B')]
        self.assertEqual([row.id for row in merge_category_rules([],parents,{'冻A'})],[44])


if __name__=='__main__':
    unittest.main()
