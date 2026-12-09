"""按普A的170元标准图整理分类单价及附加费；先部署cargo_size支持再执行。"""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text
from db.sqlalchemy_define import DatabaseManager


def dump(value):
    return json.dumps(value, ensure_ascii=False, default=str)


def transport_rules(rate):
    return dump([
        {'range': '0-99999999', 'prize_type': 'KG', 'unit_price': rate},
        {'range': '0-99999999', 'prize_type': 'CBM', 'unit_price': rate * 200},
    ])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    if not args.apply:
        print('预览：食品30改为1/200，停用重复6及通用危险品3；新增D/E/F/G独立海运分类与蜂蜜人工核价分类；普A独立地区分组及过海费；清理内部成本备注。加--apply执行。')
        return

    with DatabaseManager.get_db_engine().begin() as conn:
        query = lambda sql, params=None: [dict(row) for row in conn.execute(text(sql), params or {}).mappings()]
        pua = {'channel': '普A'}
        rules = query('SELECT * FROM t_pricing_rule WHERE channel=:channel FOR UPDATE', pua)
        channels = query('SELECT * FROM t_channel_config WHERE channel_code=:channel FOR UPDATE', pua)
        assert len(channels) == 1
        by_id = {row['id']: row for row in rules}
        assert all(rule_id in by_id for rule_id in (1, 2, 3, 6, 30, 46)), '普A基础规则变化，请先核对'
        assert by_id[30]['category_id'] == 4 and by_id[30]['transport_method'] == '陆运'
        assert by_id[6]['category_id'] == 4 and by_id[3]['category_id'] == 7
        snapshot = {
            'rules': rules, 'channels': channels,
            'goods': query('SELECT * FROM t_goods_classification'),
            'areas': query('SELECT * FROM area_category'),
            'area_maps': query('SELECT * FROM area_category_map'),
        }
        backup = Path('/tmp') / f'pua_before_standard_{datetime.now():%Y%m%d_%H%M%S_%f}.json'
        backup.write_text(dump(snapshot))
        print('变更前快照：', backup)
        delivery = by_id[30]['delivery_fee_rules']
        assert all(rule.get('base_fees') == 170 for rule in json.loads(delivery) if 'base_fees' in rule)

        conn.execute(text('UPDATE t_pricing_rule SET unit_price_rules=:rules WHERE id=30 AND channel=:channel'),
                     {**pua, 'rules': transport_rules(1)})
        conn.execute(text('UPDATE t_pricing_rule SET status=2 WHERE id IN (3,6) AND channel=:channel'), pua)

        # 新增独立分类，不改原有通用分类及其他渠道的映射。
        categories = [
            ('普通液体', '水性涂料、非危化胶水、家用洗洁精、普通洗发护发用品', 1.5, '部分险'),
            ('危化工（油漆及化工原料）', '油漆、喷漆、化工原料、灭火器', 2, '险'),
            ('普通电池', '普通干电池、普通电池', 3, '部分险'),
            ('常规雪种', '雪种、制冷剂', 3.5, '险'),
            ('普通蜂蜜（人工核价）', '普通蜂蜜、蜂蜜', None, '非险'),
        ]
        created = []
        for name, examples, rate, hazard in categories:
            existing = query('SELECT * FROM t_goods_classification WHERE main_category=:name', {'name': name})
            if existing:
                assert len(existing) == 1 and existing[0]['warehouse_acceptance_policy'] == 'MANUAL_CONFIRM', f'{name}已有不同策略，请核对'
                category_id = existing[0]['category_id']
            else:
                result = conn.execute(text('''INSERT INTO t_goods_classification
                    (main_category,sub_examples,description,temperature_req,hazard_level,storage_level,status,priority,warehouse_acceptance_policy,acceptance_notice)
                    VALUES (:name,:examples,:description,'常温',:hazard,'需人工确认',1,50,'MANUAL_CONFIRM',:notice)'''),
                    {'name': name, 'examples': examples, 'hazard': hazard,
                     'description': '按普A货物分类标准单独核价，具体成分、包装及可承运性由客服确认。',
                     'notice': '需客服确认货物、包装及入仓安排；蜂蜜派送费用另议。' if rate is None else '需客服确认货物成分、包装及可承运性。'})
                category_id = result.lastrowid
            created.append((category_id, name))
            if rate is None:
                continue  # 蜂蜜派送另议，不生成不完整的自动总价。
            existing_rules = query('SELECT id FROM t_pricing_rule WHERE channel=:channel AND category_id=:category',
                                   {**pua, 'category': category_id})
            assert len(existing_rules) <= 1, f'{name}存在重复规则'
            if not existing_rules:
                conn.execute(text('''INSERT INTO t_pricing_rule
                    (category_id,channel,transport_method,warehouse,min_consumption,unit_price_rules,delivery_fee_rules,remark,status,filter_rules)
                    VALUES (:category,:channel,'海运','深圳仓',0,:rules,:delivery,'',1,'[]')'''),
                    {**pua, 'category': category_id, 'rules': transport_rules(rate), 'delivery': delivery})

        # 单独建立普A分组，不改其他渠道可能引用的共享地区分组。
        memberships = {}
        for row in snapshot['area_maps']:
            memberships.setdefault(row['category_id'], set()).add(row['sub_district_id'])
        subs = query('SELECT id,name_cn,district_id FROM sub_district')
        moved = {r['id'] for r in subs if r['name_cn'] in {'赤柱', '大潭', '紅山半島前', '石澳'}}
        groups = [
            ('普A香港岛', {r['id'] for r in subs if r['district_id'] in {1, 2, 3, 4}}),
            ('普A偏远地区', memberships.get(1, set()) - moved),
            ('普A离岛及偏远地区', memberships.get(2, set()) | moved),
            ('普A特殊地区', memberships.get(3, set())),
        ]
        group_ids = {}
        for name, members in groups:
            assert members, f'{name}无地区配置'
            existing = query('SELECT id FROM area_category WHERE name=:name', {'name': name})
            if existing:
                area_id = existing[0]['id']
                current = {r['sub_district_id'] for r in query('SELECT sub_district_id FROM area_category_map WHERE category_id=:id', {'id': area_id})}
                assert current == members, f'{name}已有不同成员，停止覆盖'
            else:
                area_id = conn.execute(text('INSERT INTO area_category(name) VALUES (:name)'), {'name': name}).lastrowid
                conn.execute(text('INSERT INTO area_category_map(category_id,sub_district_id) VALUES (:category,:sub)'),
                             [{'category': area_id, 'sub': member} for member in sorted(members)])
            group_ids[name] = area_id

        def surcharge(key, title, price, group, conditions=None):
            return {'key': key, 'title': title, 'type': 'area', 'price': price,
                    'scope': {'mode': 'area_category', 'ids': [group_ids[group]]},
                    'combine': 'max', 'conditions': conditions or {}}

        fees = [
            surcharge('普A过海费', '香港岛小件附加', 30, '普A香港岛', {'cargo_size': 'small'}),
            surcharge('普A过海费', '香港岛大件附加', 50, '普A香港岛', {'cargo_size': 'large'}),
            surcharge('普A区域档次', '偏远地区附加', 100, '普A偏远地区'),
            surcharge('普A区域档次', '离岛及偏远地区附加', 200, '普A离岛及偏远地区'),
            surcharge('普A区域档次', '特殊区域附加', 300, '普A特殊地区'),
        ]
        conn.execute(text('UPDATE t_channel_config SET surcharge_rules=:fees,remark=:remark WHERE channel_code=:channel'),
                     {**pua, 'fees': dump({'surcharges': fees}),
                      'remark': '地区附加费按配置计算；小件长度、交仓、自提登记、超长、上楼及特殊搬运要求和费用需人工确认。'})
        conn.execute(text("UPDATE t_pricing_rule SET remark='' WHERE channel=:channel"), pua)
        print('分类：', dump(created))
        print('食品单价已统一；重复6及通用危险品3已停用；地区使用普A独立分组。')


if __name__ == '__main__':
    main()
