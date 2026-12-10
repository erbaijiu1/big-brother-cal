"""本地验收：临时禁用/恢复冻G，验证三个报价入口，finally恢复原配置。"""
import json
import urllib.request

from sqlalchemy import text
from config import CUSTOMER_QUOTE_SERVICE_TOKEN
from db.sqlalchemy_define import DatabaseManager
from server_mgr.jwt_helper import create_access_token
from utils.logger_config import logger


def main():
    logger.disabled = True
    engine = DatabaseManager.get_db_engine()
    with engine.connect() as c:
        channel = dict(c.execute(text("SELECT * FROM t_channel_config WHERE channel_code='冻G'")).mappings().one())
        before_rules = [dict(r) for r in c.execute(text('SELECT * FROM t_pricing_rule ORDER BY id')).mappings()]
    assert channel['delete_flag'] == 0, '冻G当前不在启用状态，停止，不改变用户配置'
    jwt = create_access_token({'sub': 'local-acceptance', 'uid': 0})
    def request(path, body=None, token=jwt, method=None):
        req = urllib.request.Request('http://127.0.0.1:8088/cal_price/' + path,
            data=json.dumps(body).encode() if body is not None else None,
            headers={'Content-Type': 'application/json', **({'Authorization': 'Bearer ' + token} if token else {})}, method=method)
        return json.load(urllib.request.urlopen(req, timeout=20))
    def quotes():
        results = {}
        for category in (1, 26):
            body = {'category_id': category, 'weight': 60, 'volume': 0, 'quantity': 3,
                    'extra_fee_data': {'district': 9, 'sub_district': 77}}
            for path, token in [('inner_query/min_pricing', jwt), ('pricing_rule/min_pricing', None), ('internal/customer-quotes/calculate', CUSTOMER_QUOTE_SERVICE_TOKEN)]:
                data = request(path, body, token)['data']
                rows = data['options'] if isinstance(data, dict) else data
                results[(category, path)] = {r['rule_id']: (r['channel'], r['total_price']) for r in rows}
        return results
    try:
        before = quotes()
        assert all(any(channel == '冻G' for channel, price in rows.values()) for rows in before.values())
        request(f'channel_mgr/{channel["id"]}', method='DELETE')
        disabled = quotes()
        for key, rows in disabled.items():
            assert not any(channel == '冻G' for channel, price in rows.values()), key
            assert rows == {k: v for k, v in before[key].items() if v[0] != '冻G'}, key
        request(f'channel_mgr/recover/{channel["id"]}', {}, method='POST')
        assert quotes() == before, '恢复渠道后原报价未完整恢复'
    finally:
        with engine.begin() as c:
            c.execute(text('UPDATE t_channel_config SET delete_flag=:flag,config_updated_at=:updated WHERE id=:id'),
                      {'flag': channel['delete_flag'], 'updated': channel['config_updated_at'], 'id': channel['id']})
    with engine.connect() as c:
        after_rules = [dict(r) for r in c.execute(text('SELECT * FROM t_pricing_rule ORDER BY id')).mappings()]
        after_channel = dict(c.execute(text('SELECT * FROM t_channel_config WHERE id=:id'), {'id': channel['id']}).mappings().one())
    assert before_rules == after_rules and channel == after_channel
    print('18组真实HTTP验证通过：内部查询、公开报价、AI计价均遵循渠道禁用；精确货类继承同样过滤。')
    print('恢复后报价与原来一致，其他渠道报价不变；全部规则及冻G配置已核对保持原值。')


if __name__ == '__main__':
    main()
