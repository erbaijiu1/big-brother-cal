"""合并两个港岛组；预览为默认。只迁移明确的五处作用域引用，不改金额、条件或状态。"""
import argparse
import copy
from datetime import datetime
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import text
from db.sqlalchemy_define import DatabaseManager
from utils.logger_config import logger
from sync_hong_kong_island_group import DISTRICTS
from utils.sub_district_compat import LEGACY_SUB_DISTRICTS


def references(value, target):
    """仅识别带类型的地区引用，避免误把金额、规则ID等当成分组ID。"""
    if isinstance(value, str):
        try:
            return references(json.loads(value), target)
        except (ValueError, TypeError):
            return 0
    if isinstance(value, list):
        return sum(references(item, target) for item in value)
    if not isinstance(value, dict):
        return 0
    count = 0
    for kind, ids in [('mode', 'ids'), ('regionType', 'regionIds')]:
        if value.get(kind) == 'area_category':
            count += sum(str(item) == str(target) for item in value.get(ids, []))
    return count + sum(references(item, target) for item in value.values() if isinstance(item, (dict, list)))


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
        groups = {row['name']: row['id'] for row in before['area_category']}
        if '香港島（四行政區）' not in groups:
            print('不存在待合并的独立标准组；请先预览 sync_hong_kong_island_group.py，勿重复迁移。')
            return
        old_id, new_id = groups['香港島'], groups['香港島（四行政區）']
        district_ids = {row['id'] for row in before['district'] if (row['name_cn'], row['name_en']) in DISTRICTS}
        if len(district_ids) != 4:
            raise RuntimeError('四行政区不完整，停止')
        expected = {row['id'] for row in before['sub_district'] if row['district_id'] in district_ids and row['id'] not in LEGACY_SUB_DISTRICTS}
        members = {r['sub_district_id'] for r in before['area_category_map'] if r['category_id'] == new_id}
        if members != expected:
            raise RuntimeError('标准组成员与四区不符，请先同步，停止')
        updates = {}
        expected_refs = {'冻L': 1, '冻W': 2, '特A': 1, '普B': 1}
        found = {}
        for row in before['t_channel_config']:
            count = sum(references(v, old_id) for v in row.values())
            if not count:
                continue
            code = row['channel_code']
            config = json.loads(row['surcharge_rules'])
            changed = 0
            for rule in config['surcharges']:
                scope = rule.get('scope') or {}
                if scope.get('mode') == 'area_category':
                    changed += sum(str(i) == str(old_id) for i in scope.get('ids', []))
                    scope['ids'] = [new_id if str(i) == str(old_id) else i for i in scope.get('ids', [])]
            if changed != count or references(config, old_id):
                raise RuntimeError(f'{code}存在未识别的旧引用，停止')
            found[code] = count
            updates[row['id']] = json.dumps(config, ensure_ascii=False)
        if found != expected_refs or any(references(v, old_id) for row in before['t_pricing_rule'] for v in row.values()):
            raise RuntimeError(f'引用与已核对的五处不一致：{found}，停止')
        print('引用迁移:', found, '；旧组:', old_id, '→标准组:', new_id, '；完整地点:', len(members))
        print('仅修正范围，金额/条件/启用状态均不改；普B保持失效。特A费率未重新核价。')
        if not args.apply:
            return
        output = Path(__file__).resolve().parent / 'output/acceptance/hong_kong_island'
        output.mkdir(parents=True, exist_ok=True)
        backup = output / f'before_merge_{datetime.now():%Y%m%d_%H%M%S_%f}.json'
        backup.write_text(json.dumps(before, ensure_ascii=False, default=str), encoding='utf-8')
        expected_after = copy.deepcopy(before)
        for row in expected_after['t_channel_config']:
            if row['id'] in updates:
                row['surcharge_rules'] = updates[row['id']]
                c.execute(text('UPDATE t_channel_config SET surcharge_rules=:rules WHERE id=:id'), {'id': row['id'], 'rules': updates[row['id']]})
        # 先迁移引用，再删除旧成员关系和旧组，最后释放并统一标准名称。
        c.execute(text('DELETE FROM area_category_map WHERE category_id=:id'), {'id': old_id})
        c.execute(text('DELETE FROM area_category WHERE id=:id'), {'id': old_id})
        renamed_at = c.execute(text('SELECT NOW()')).scalar_one()
        c.execute(text("UPDATE area_category SET name='香港島',updated_at=:updated WHERE id=:id"), {'id': new_id, 'updated': renamed_at})
        expected_after['area_category_map'] = [r for r in expected_after['area_category_map'] if r['category_id'] != old_id]
        expected_after['area_category'] = [r for r in expected_after['area_category'] if r['id'] != old_id]
        for row in expected_after['area_category']:
            if row['id'] == new_id:
                row['name'] = '香港島'
                row['updated_at'] = renamed_at
        actual = snapshot()
        if actual != expected_after:
            for table in tables:
                if actual[table] != expected_after[table]:
                    for row, planned in zip(actual[table], expected_after[table]):
                        if row != planned:
                            print('差异字段:', table, row.get('id'), [k for k, v in row.items() if planned.get(k) != v])
            raise RuntimeError('存在计划外变化，回滚')
        if any(references(v, old_id) for t in ('t_channel_config', 't_pricing_rule') for row in actual[t] for v in row.values()):
            raise RuntimeError('旧引用未清空，回滚')
        print('一致性通过；快照:', backup)
    print('事务提交成功；标准香港島ID:', new_id)


if __name__ == '__main__':
    main()
