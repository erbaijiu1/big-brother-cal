"""真实HTTP对比港岛合并前后：仅原漏匹配地点的目标附加费改变。"""
import argparse
import json
from pathlib import Path
import urllib.request

from sqlalchemy import text
from db.sqlalchemy_define import DatabaseManager
from server_mgr.jwt_helper import create_access_token
from utils.logger_config import logger


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=['before', 'after'], required=True)
    args = parser.parse_args()
    logger.disabled = True
    path = Path('/app/tool/output/acceptance/hong_kong_island/http_before_merge.json')
    with DatabaseManager.get_db_engine().connect() as c:
        subs = [list(r) for r in c.execute(text('SELECT id,district_id FROM sub_district WHERE id NOT IN (16,29) ORDER BY id'))]
        if args.mode == 'before':
            old = [r[0] for r in c.execute(text('SELECT sub_district_id FROM area_category_map WHERE category_id=7'))]
            # 全部港岛地点加每个其他行政区的一个代表地点。
            outside = {}
            for sub, district in subs:
                if district not in (1, 2, 3, 4):
                    outside.setdefault(district, [sub, district])
            baseline = {'old_members': old, 'subs': [r for r in subs if r[1] in (1, 2, 3, 4)] + list(outside.values())}
        else:
            baseline = json.loads(path.read_text(encoding='utf-8'))
    token = create_access_token({'sub': 'local-acceptance', 'uid': 0})
    results = {}
    calls = 0
    for sub, district in baseline['subs']:
        for category, weight in [(1, 20), (2, 20), (1, 120), (2, 120), (5, 20), (6, 20)]:
            body = {'category_id': category, 'weight': weight, 'volume': 0, 'quantity': 1,
                    'extra_fee_data': {'district': district, 'sub_district': sub}}
            req = urllib.request.Request('http://127.0.0.1:8088/cal_price/inner_query/min_pricing',
                data=json.dumps(body).encode(), headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token})
            rows = json.load(urllib.request.urlopen(req, timeout=20))['data']
            assert not any(r['channel'] == '普B' for r in rows), '普B不应恢复'
            for row in rows:
                results[f'{sub}/{category}/{weight}/{row["rule_id"]}'] = {'channel': row['channel'], 'price': row['total_price']}
            calls += 1
    if args.mode == 'before':
        path.parent.mkdir(parents=True, exist_ok=True)
        baseline['results'] = results
        path.write_text(json.dumps(baseline, ensure_ascii=False), encoding='utf-8')
        print('真实HTTP基线:', calls, '次请求;', len(results), '个报价；保存:', path)
        return
    assert results.keys() == baseline['results'].keys(), '渠道/报价记录发生计划外变化'
    districts = dict(baseline['subs'])
    changed = 0
    for key, row in results.items():
        sub, _, weight, _ = map(int, key.split('/'))
        old = baseline['results'][key]
        delta = 0
        if districts[sub] in (1, 2, 3, 4) and sub not in baseline['old_members']:
            delta = {'冻L': 100, '冻W': 30 if weight <= 110 else 100, '特A': 200}.get(row['channel'], 0)
        assert abs(row['price'] - old['price'] - delta) < 1e-6, (key, old, row, delta)
        changed += bool(delta)
    print('真实HTTP验收通过:', calls, '次请求;', len(results), '个报价；', changed, '项补收预期港岛附加费，其余不变；普B仍无报价。')
    req = urllib.request.Request('http://127.0.0.1:8088/cal_price/area_categories/', headers={'Authorization': 'Bearer ' + token})
    groups = json.load(urllib.request.urlopen(req, timeout=10))
    standard = [r for r in groups if r['name'] in ('香港島', '香港島（四行政區）')]
    assert len(standard) == 1 and standard[0]['id'] == 15 and len(standard[0]['sub_ids']) == 37, standard
    assert all(r['id'] != 7 for r in groups), '旧组仍在列表'
    print('管理接口确认：只显示标准香港島ID15，共37个地点，旧组7已移除。')


if __name__ == '__main__':
    main()
