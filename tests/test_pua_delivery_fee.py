import json
from pathlib import Path
import re
import unittest

from server_mgr.pricing_utils import get_type_max_fee


class PuaDeliveryFeeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sql_path = Path('/app/db/pua_delivery_170.sql')
        if not sql_path.exists():
            sql_path = Path(__file__).resolve().parents[1] / 'cal_price_server/db/pua_delivery_170.sql'
        sql = sql_path.read_text()
        cls.rules = re.search(r"SET delivery_fee_rules = '(.*?)'", sql, re.S).group(1)
        json.loads(cls.rules)

    def test_small_large_and_excess_boundaries(self):
        cases = [
            (20, 0.1, 100), (40, 0.2, 100),
            (40.01, 0.2, 170), (40, 0.2001, 170),
            (100, 1, 170), (300, 2, 170),
            (301, 2, 170.3), (300, 2.1, 175),
            (400, 3, 220),
            (20, 0, 100), (0, 0.1, 100),
            (100, 0, 170), (0, 1, 170),
        ]
        for weight, volume, expected in cases:
            with self.subTest(weight=weight, volume=volume):
                price = get_type_max_fee(self.rules, volume, weight, 1, [],
                                         'delivery_fee', '派送费', {'is_inner': True})
                self.assertEqual(price, expected)


if __name__ == '__main__':
    unittest.main()
