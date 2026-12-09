"""冻L真实HTTP验收：港岛范围、重量边界及内部/公开说明。"""
import json
import urllib.request

from sqlalchemy import text
from db.sqlalchemy_define import DatabaseManager
from server_mgr.jwt_helper import create_access_token
from utils.logger_config import logger


def main():
    logger.disabled = True
    token = create_access_token({'sub': 'local-acceptance', 'uid': 0})
    calls = 0
    def request(path, body=None, private=True):
        req = urllib.request.Request('http://127.0.0.1:8088/cal_price/' + path,
            data=json.dumps(body).encode() if body is not None else None,
            headers={'Content-Type': 'application/json', **({'Authorization': 'Bearer ' + token} if private else {})})
        return json.load(urllib.request.urlopen(req, timeout=20))
    def quote(category, weight, sub, district, quantity=1):
        nonlocal calls
        body = {'category_id': category, 'weight': weight, 'volume': 0,
                'extra_fee_data': {'district': district, 'sub_district': sub}}
        if quantity is not None:
            body['quantity'] = quantity
        rows = request('inner_query/min_pricing', body)['data']
        found = [r for r in rows if r['channel'] == '冻L']
        assert len(found) == 1, (category, weight, sub, found)
        calls += 1
        return found[0]
    with DatabaseManager.get_db_engine().connect() as c:
        port = c.execute(text('SELECT id,district_id FROM sub_district WHERE district_id IN (1,2,3,4) AND id NOT IN (16,29)')).all()
        seafood = c.execute(text("SELECT category_id FROM t_goods_classification WHERE main_category='熟海鲜' AND status=1")).scalar_one()
    assert len(port) == 37
    for sub, district in port:
        for category, rate in [(1, 5.5), (2, 5)]:
            row = quote(category, 20, sub, district)
            assert row['total_price'] == rate * 20 + 350 + 100, row
            surcharges = [f['amount'] for f in row['fee_details'] if f['name'] == 'surcharge_fee']
            assert surcharges == [100], (sub, surcharges)
    for category, rate in [(1, 5.5), (2, 5)]:
        for weight in (1, 499.9, 500, 500.1, 501, 1000):
            for sub, district, extra in [(77, 9, 0), (36, 4, 100)]:
                row = quote(category, weight, sub, district)
                delivery = round(350 + max(0, weight - 500) * .3, 2)
                expected = round(rate * weight, 2) + delivery + extra
                assert abs(row['total_price'] - expected) < 1e-6, (weight, row, expected)
        for quantity in (None, 0, 10):
            assert quote(category, 20, 77, 9, quantity)['total_price'] == rate * 20 + 350
    assert quote(seafood, 20, 36, 4)['total_price'] == 550
    private = request('pricing_mgr/42')
    assert '内部核对' in private['remark'] and '不是封顶价' in private['remark']
    assert private['compensation_policy'] == '大陆关查扣退一赔二；香港关不包，运费照付'
    body = {'category_id': 1, 'weight': 20, 'volume': 0, 'quantity': 1, 'extra_fee_data': {'district': 4, 'sub_district': 36}}
    public = next(r for r in request('pricing_rule/min_pricing', body, False)['data'] if r['channel'] == '冻L')
    assert '週六不收貨' in public['remark'] and '工業大廈' in public['remark']
    assert all(s not in public['remark'] for s in ('内部核对', '100元', 'EXCEL_ALL', '退一赔二'))
    assert 'packaging_requirement' not in public and 'compensation_policy' not in public
    print('冻L真实HTTP验收通过:', calls, '组成本报价；37个港岛地点、重量边界、生熟及继承、缺箱数不误挡。')
    print('内部备注/原赔付保留，公开仅显示简短服务提示。')


if __name__ == '__main__':
    main()
