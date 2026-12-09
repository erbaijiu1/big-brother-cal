"""冻L：核对已有价格及完整港岛范围，仅整理对客提示与内部说明。默认预览。"""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import text
from db.sqlalchemy_define import DatabaseManager
from utils.logger_config import logger
from utils.sub_district_compat import LEGACY_SUB_DISTRICTS


NOTICE = '海運凍櫃，預計約3天；週六不收貨，僅工業大廈可安排上樓；港島附加費及具體安排請與客服確認。'
INTERNAL = ('内部核对：海运冻柜，按实际重量计费，派送按重量计算，不要求提供箱数。'
            '每周二、四、日装货；周二货量不足顺延周四，当天4点前交货，周六不收货；预计约3天，以实际班次及派送安排为准。'
            '港岛附加费按起步价100元自动计入，不是封顶价，超出起步价部分由客服核实。'
            '仅工业大厦可安排上楼，其他地址不上楼，不自动推算额外上楼费。'
            '查扣赔付以原赔付条款为准，不扩大到损坏或延误赔付。')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    logger.disabled = True
    with DatabaseManager.get_db_engine().begin() as c:
        tables = ('district', 'sub_district', 'area_category', 'area_category_map', 't_pricing_rule', 't_channel_config')
        def snapshot():
            return {t: [dict(row) for row in c.execute(text(f'SELECT * FROM {t} ORDER BY 1,2 FOR UPDATE')).mappings()] for t in tables}
        before = snapshot()
        rules = [r for r in before['t_pricing_rule'] if r['channel'] == '冻L']
        if {(r['id'], r['category_id'], r['status']) for r in rules} != {(42, 1, 1), (43, 2, 1)}:
            raise RuntimeError('冻L规则身份或状态变化，停止')
        for rule in rules:
            price = 5.5 if rule['category_id'] == 1 else 5
            if rule['transport_method'] != '海运冻柜' or rule['min_consumption'] != 0:
                raise RuntimeError('运输方式或最低消费不符，停止')
            if json.loads(rule['unit_price_rules']) != [{'range': '0-99999999', 'prize_type': 'KG', 'unit_price': price}]:
                raise RuntimeError('运输单价不符，停止')
            if json.loads(rule['delivery_fee_rules']) != [{'range': '0-99999999', 'prize_type': 'KG', 'unit_price': .3, 'base_fees': 350, 'deduction_value': 500}]:
                raise RuntimeError('派送价格不符，停止')
        channels = [r for r in before['t_channel_config'] if r['channel_code'] == '冻L' and r['delete_flag'] == 0]
        if len(channels) != 1:
            raise RuntimeError('渠道身份不唯一或已停用，停止')
        channel = channels[0]
        standard = [r for r in before['area_category'] if r['name'] == '香港島']
        if len(standard) != 1:
            raise RuntimeError('标准港岛组不唯一，停止')
        group_id = standard[0]['id']
        district_ids = {r['id'] for r in before['district'] if r['name_cn'] in ('中西區', '灣仔區', '東區', '南區')}
        expected = {r['id'] for r in before['sub_district'] if r['district_id'] in district_ids and r['id'] not in LEGACY_SUB_DISTRICTS}
        actual = {r['sub_district_id'] for r in before['area_category_map'] if r['category_id'] == group_id}
        surcharges = json.loads(channel['surcharge_rules'])['surcharges']
        if len(district_ids) != 4 or actual != expected or len(surcharges) != 1:
            raise RuntimeError('港岛范围或附加规则不符，停止')
        surcharge = surcharges[0]
        if (surcharge['price'], surcharge['scope'], surcharge.get('conditions'), surcharge['combine']) != (100, {'mode': 'area_category', 'ids': [group_id]}, None, 'max'):
            raise RuntimeError('港岛附加费未对齐标准配置，停止')
        config = json.loads(channel['customer_quote_config'] or '{}')
        if not isinstance(config, dict):
            raise RuntimeError('对客配置格式不符，停止')
        config['primary_notice'] = NOTICE
        print('已核对生5.5/熟5元每kg；派送350含500kg、续0.3；完整港岛起步附加100。')
        print('仅更新内部备注、渠道通用说明和对客短提示；不改价格、过滤、时效、包装、赔付及其他渠道。')
        if not args.apply:
            return
        output = Path(__file__).resolve().parent / 'output/acceptance/frozen_l'
        output.mkdir(parents=True, exist_ok=True)
        backup = output / f'before_align_{datetime.now():%Y%m%d_%H%M%S_%f}.json'
        backup.write_text(json.dumps(before, ensure_ascii=False, default=str), encoding='utf-8')
        c.execute(text("UPDATE t_pricing_rule SET remark=:remark WHERE channel='冻L' AND id IN (42,43)"), {'remark': INTERNAL})
        c.execute(text("UPDATE t_channel_config SET remark=:notice,customer_quote_config=:config,config_updated_at=NOW() WHERE id=:id"),
                  {'notice': NOTICE, 'config': json.dumps(config, ensure_ascii=False), 'id': channel['id']})
        after = snapshot()
        for table in tables:
            if len(before[table]) != len(after[table]):
                raise RuntimeError('记录数变化，回滚')
            for old, new in zip(before[table], after[table]):
                allowed = set()
                if table == 't_pricing_rule' and old['id'] in (42, 43):
                    allowed = {'remark'}
                if table == 't_channel_config' and old['id'] == channel['id']:
                    allowed = {'remark', 'customer_quote_config', 'config_updated_at'}
                if {k: v for k, v in old.items() if k not in allowed} != {k: v for k, v in new.items() if k not in allowed}:
                    raise RuntimeError(f'{table}存在计划外变更，回滚')
        print('一致性检查通过；快照:', backup)
    print('事务已提交。')


if __name__ == '__main__':
    main()
