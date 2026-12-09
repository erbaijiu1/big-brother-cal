import json
import unittest
from unittest.mock import patch

from server_mgr.pricing_utils import get_type_max_fee, calculate_surcharge_with_breakdown_new
from tool.align_puc_standard import transport_rules, delivery_rules


def cost(rules,weight,volume,inner=True):
    return get_type_max_fee(json.dumps(rules),volume,weight,1,[],
                            'unit_price','运输费',{'is_inner':inner})


class PucPricingTest(unittest.TestCase):
    def test_general_transport_floor_and_larger_dimension(self):
        for weight,volume,expected in [(20,.1,80),(0,.1,80),(20,0,80),
                                      (160,.8,80),(200,.1,100),(20,2,200)]:
            with self.subTest(weight=weight,volume=volume):
                self.assertEqual(cost(transport_rules(),weight,volume),expected)

    def test_food_keeps_220_volume_rate_on_both_sides_of_two_tonnes(self):
        for weight,volume,expected in [(20,.1,100),(2000,1,2400),
                                      (2000.01,1,2000.01),(2100,20,4400),(0,.1,100)]:
            with self.subTest(weight=weight,volume=volume):
                self.assertAlmostEqual(cost(transport_rules(food=True),weight,volume),expected,places=2)

    def test_delivery_included_allowances_and_excess(self):
        for weight,volume,expected in [(20,.1,200),(500,3,200),(501,3,200.3),
                                      (500,3.1,205),(600,4,250),(0,4,250),(600,0,230)]:
            self.assertAlmostEqual(cost(delivery_rules(),weight,volume),expected,places=2)

    def test_transport_floor_is_applied_before_customer_profit(self):
        with patch('config.EXTRA_FEE_ITEMS',['unit_price']),patch('config.MIN_EARN_MONEY',30),patch('config.EARN_MONEY_RATIO',.2):
            self.assertEqual(cost(transport_rules(),20,.1,False),110)

    def test_overlapping_area_surcharges_take_one_highest_tier(self):
        rules=[{'key':'remote','type':'area','price':price,'combine':'max',
                'scope':{'mode':'area_category','ids':[price]},'conditions':{}}
               for price in (100,300,400)]
        with patch('server_mgr.pricing_utils.get_district_name_by_id',return_value='中西區'), \
             patch('server_mgr.pricing_utils.get_sub_district_name_by_sub_id',return_value='半山'), \
             patch('server_mgr.pricing_utils.get_sub_district_names_by_category_ids',side_effect=lambda ids:['半山'] if ids[0] in (100,300) else []):
            fees=calculate_surcharge_with_breakdown_new({'district':1,'sub_district':8,'weight':20,'volume':.1},rules)
            self.assertEqual([fee.amount for fee in fees],[300])

    def test_existing_rules_without_floor_are_unchanged(self):
        self.assertEqual(cost([{'range':'0-99999999','prize_type':'KG','unit_price':.5}],20,0),10)
        self.assertEqual(cost([{'range':'0-40','prize_type':'KG','unit_price':6,
                              'base_fees':30,'deduction_value':1,'max_fee':155}],40,0),155)


if __name__=='__main__':
    unittest.main()
