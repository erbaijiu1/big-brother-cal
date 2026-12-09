import json
import unittest
from unittest.mock import patch
from unittest.mock import Mock
from types import SimpleNamespace
from fastapi import HTTPException
from api.district_mgr import update_district
from api.district_mgr import list_districts
from db.sub_district_db_handle import get_sub_district_by_id, get_sub_district_by_name
from api_model.api_district import DistrictCreate, SubDistrictBase

from utils.sub_district_compat import canonical_sub_district_id, normalize_destination
from server_mgr.pricing_utils import get_region_rules, check_filter_rule_imp
from tool.merge_verified_subdistricts import rewrite_references


class SubDistrictCompatTest(unittest.TestCase):
    def test_directory_excludes_old_aliases(self):
        db = Mock()
        district = SimpleNamespace(id=4)
        canonical = SimpleNamespace(id=36,district_id=4)
        db.query.return_value.all.side_effect = [[district],[SimpleNamespace(id=16,district_id=2),canonical]]
        self.assertEqual(list_districts(db)[0].subs,[canonical])

    def test_old_lookup_returns_correct_record_and_parent(self):
        canonical = SimpleNamespace(id=36,district_id=4,name_cn='石澳')
        old = SimpleNamespace(id=16,district_id=2,name_cn='石澳')
        with patch('db.sub_district_db_handle._get_all_sub_districts_from_cache',return_value=[old,canonical]):
            self.assertIs(get_sub_district_by_id(16),canonical)
            self.assertIs(get_sub_district_by_name('石澳'),canonical)

    def test_old_spelling_resolves_to_canonical_record(self):
        canonical = SimpleNamespace(id=19,district_id=3,name_cn='炮臺山')
        with patch('db.sub_district_db_handle._get_all_sub_districts_from_cache',return_value=[canonical]):
            self.assertIs(get_sub_district_by_name('炮台山'),canonical)

    def test_bulk_edit_cannot_destroy_existing_ids(self):
        db = Mock()
        payload = DistrictCreate(name_cn='南區',name_en='Southern',subs=[
            SubDistrictBase(district_id=4,name_cn='石澳',name_en='Shek O')])
        with self.assertRaises(HTTPException) as error:
            update_district(4,payload,db)
        self.assertEqual(error.exception.status_code,409)
        db.query.assert_not_called()
        db.commit.assert_not_called()

    def test_district_rename_leaves_children_untouched(self):
        db = Mock()
        update_district(4,DistrictCreate(name_cn='南區',name_en='Southern'),db)
        db.query.assert_not_called()
        db.add.assert_not_called()
        db.commit.assert_called_once()

    def test_old_id_and_wrong_parent_are_corrected_without_mutating_request(self):
        for source, expected in [
            ({'district':2,'sub_district':16}, {'district':4,'sub_district':36}),
            ({'district':'2','sub_district':'16'}, {'district':4,'sub_district':36}),
            ({'district':3,'sub_district':29}, {'district':3,'sub_district':19}),
            ({'district':12,'sub_district':145}, {'district':12,'sub_district':145}),
        ]:
            original = dict(source)
            self.assertEqual(normalize_destination(source), expected)
            self.assertEqual(source, original)

    def test_region_override_matches_old_and_new_ids(self):
        for configured in (16,36):
            rules = json.dumps([{'regionType':'sub_district','regionIds':[configured],
                                 'unit_price_rules':[{'prize':123}]}])
            for incoming in (16,36,'16'):
                self.assertEqual(get_region_rules(rules, {'district':2,'sub_district':incoming})[0], [{'prize':123}])

    def test_new_region_format_uses_correct_parent_and_canonical_id(self):
        for condition, context in [
            ({'regionType':'district','regionIds':[4]}, {'district':2,'sub_district':16}),
            ({'regionType':'sub_district','regionIds':[29]}, {'district':3,'sub_district':19}),
        ]:
            rules=json.dumps([{'region_conf':[condition],'delivery_fee_rules':[{'prize':170}]}])
            self.assertEqual(get_region_rules(rules,context)[1],[{'prize':170}])

    def test_name_filter_accepts_both_spellings(self):
        with patch('server_mgr.pricing_utils.get_sub_district_name_by_sub_id',return_value='炮臺山'):
            self.assertTrue(check_filter_rule_imp({'sub_districts_in':['炮台山']}, {'sub_district':29},20,.1))

    def test_migration_never_rewrites_fees_district_ids_or_group_ids(self):
        source = {'price':29,'unit_price':19,'max_fee':16,
                  'scope':{'mode':'area_category','ids':[16,29]},
                  'region_conf':[{'regionType':'district','regionIds':[16]},
                                 {'regionType':'sub_district','regionIds':[16,36,29]}]}
        result = rewrite_references(source)
        self.assertEqual(result['price'],29)
        self.assertEqual(result['unit_price'],19)
        self.assertEqual(result['max_fee'],16)
        self.assertEqual(result['scope'],source['scope'])
        self.assertEqual(result['region_conf'][0],source['region_conf'][0])
        self.assertEqual(result['region_conf'][1]['regionIds'],[36,19])


if __name__ == '__main__':
    unittest.main()
