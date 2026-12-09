import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from api.channel_mgr_api import ChannelSurchargePayload
from server_mgr.pricing_utils import calculate_surcharge_with_breakdown_new, calculate_total_price


FEES=[{'key':'remote','title':'偏远附加费','type':'area','price':100,'combine':'max',
       'conditions':{'pricing_rule_ids':[38,39]},'scope':{'mode':'area_category','ids':[1]}}]


class FrozenCSurchargeTest(unittest.TestCase):
    def setUp(self):
        patches=[patch('server_mgr.pricing_utils.get_district_name_by_id',return_value='南區'),
                 patch('server_mgr.pricing_utils.get_sub_district_name_by_sub_id',return_value='石澳'),
                 patch('server_mgr.pricing_utils.get_sub_district_names_by_category_ids',return_value=['石澳'])]
        for p in patches:
            p.start();self.addCleanup(p.stop)

    def test_remote_fee_applies_only_to_raw_and_cooked_rules(self):
        for rule_id,expected in [(38,100),(39,100),(77,0),(None,0)]:
            context={'district':4,'sub_district':36,'weight':20,'volume':0,'pricing_rule_id':rule_id}
            actual=calculate_surcharge_with_breakdown_new(context,FEES)
            self.assertEqual(sum(f.amount for f in actual),expected)

    def test_non_remote_destination_does_not_pay_extra(self):
        with patch('server_mgr.pricing_utils.get_sub_district_name_by_sub_id',return_value='觀塘'):
            self.assertEqual(calculate_surcharge_with_breakdown_new({'pricing_rule_id':38},FEES),[])

    def test_admin_roundtrip_preserves_rule_restriction(self):
        payload=ChannelSurchargePayload(surcharges=FEES).model_dump()
        self.assertEqual(payload['surcharges'][0]['conditions']['pricing_rule_ids'],[38,39])

    def test_client_cannot_apply_cold_food_surcharge_to_crab_rule(self):
        rule=SimpleNamespace(id=77,region_rules=None,channel='冻C',
                             unit_price_rules=json.dumps([{'range':'0-99999999','prize_type':'PCS','unit_price':500}]),
                             delivery_fee_rules='[]')
        cfg=SimpleNamespace(surcharge_rules=json.dumps({'surcharges':FEES}))
        with patch('server_mgr.pricing_utils.get_channel_config_by_channel',return_value=cfg):
            total,_,fees=calculate_total_price(rule,20,0,1,{'pricing_rule_id':38,'is_inner':True})
            self.assertEqual(total,500)
            self.assertFalse(any(f.name=='surcharge_fee' for f in fees))

    def test_existing_unrestricted_surcharges_remain_unrestricted(self):
        fee={**FEES[0],'conditions':{}}
        actual=calculate_surcharge_with_breakdown_new({'pricing_rule_id':77},[fee])
        self.assertEqual(sum(f.amount for f in actual),100)


if __name__=='__main__':
    unittest.main()
