"""合并已核实重复地区的活动关联，保留旧ID行兼容历史数据；默认预览。"""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text
from db.sqlalchemy_define import DatabaseManager


def rewrite_references(value):
    """只替换有明确地区语义的字段，绝不替换价格、行政区或分组ID。"""
    from utils.sub_district_compat import canonical_sub_district_id, canonical_sub_district_name
    if isinstance(value, list):
        return [rewrite_references(item) for item in value]
    if not isinstance(value, dict):
        return value
    result = {key: rewrite_references(item) for key, item in value.items()}
    ids_key = ('regionIds' if value.get('regionType') == 'sub_district' else
               'ids' if value.get('mode') == 'sub_district' else None)
    if ids_key and isinstance(value.get(ids_key), list):
        mapped = [canonical_sub_district_id(item) for item in value[ids_key]]
        result[ids_key] = list(dict.fromkeys(mapped))
    if 'sub_districts_in' in value:
        names = value['sub_districts_in']
        if isinstance(names, list):
            result['sub_districts_in'] = [canonical_sub_district_name(item) for item in names]
        elif isinstance(names, str):
            result['sub_districts_in'] = names.replace('炮台山', '炮臺山')
    return result


def query(conn, sql, params=None):
    return [dict(row) for row in conn.execute(text(sql), params or {}).mappings()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    with DatabaseManager.get_db_engine().begin() as conn:
        tables = ('district', 'sub_district', 'area_category', 'area_category_map',
                  't_pricing_rule', 't_channel_config')
        snapshot = {table: query(conn, f'SELECT * FROM {table} ORDER BY 1, 2 FOR UPDATE') for table in tables}
        subs = {row['id']: row for row in snapshot['sub_district']}
        expected = {19: (3, '炮臺山', 'Fortress Hill'), 36: (4, '石澳', 'Shek O')}
        for sub_id, identity in expected.items():
            row = subs.get(sub_id, {})
            if tuple(row.get(key) for key in ('district_id', 'name_cn', 'name_en')) != identity:
                raise RuntimeError(f'正式地区ID{sub_id}与已核实记录不符，停止')
        for old, canonical in ((29, 19), (16, 36)):
            row = subs.get(old, {})
            if row.get('name_en') != subs[canonical]['name_en'] or row.get('name_cn') not in (
                    subs[canonical]['name_cn'], '炮台山' if old == 29 else '石澳'):
                raise RuntimeError(f'旧ID{old}不符，停止')
            allowed_parent = (3,) if old == 29 else (2,4)
            if row['district_id'] not in allowed_parent or row['is_remote'] != subs[canonical]['is_remote']:
                raise RuntimeError(f'旧ID{old}归属/偏远标志变化，停止')
        changes = []
        for table, columns in (
            ('t_pricing_rule', ('region_rules', 'filter_rules', 'surcharge_fee_rules')),
            ('t_channel_config', ('surcharge_rules', 'filter_rules', 'customer_quote_config')),
        ):
            for row in snapshot[table]:
                for column in columns:
                    raw = row.get(column)
                    if not raw:
                        continue
                    obj = json.loads(raw)  # 非法JSON不忽略，写入前直接停止。
                    replacement = rewrite_references(obj)
                    if replacement != obj:
                        changes.append((table, row['id'], column, json.dumps(replacement, ensure_ascii=False)))
        print('预览: 旧29→正式19；旧16→正式36；迁移活动分组，旧行只作历史别名，保持原值。')
        print('需迁移规则字段:', [(table, row_id, column) for table, row_id, column, _ in changes])
        print('已有分组:', [row for row in snapshot['area_category_map'] if row['sub_district_id'] in (16,19,29,36)])
        if not args.apply:
            return
        backup = Path('/tmp') / f'subdistricts_before_merge_{datetime.now():%Y%m%d_%H%M%S_%f}.json'
        backup.write_text(json.dumps(snapshot, ensure_ascii=False, default=str), encoding='utf-8')
        print('变更前快照:', backup)
        for old, canonical in ((29,19),(16,36)):
            conn.execute(text('''INSERT IGNORE INTO area_category_map (category_id,sub_district_id)
                SELECT category_id,:canonical FROM area_category_map WHERE sub_district_id=:old'''),
                         {'canonical': canonical, 'old': old})
            conn.execute(text('DELETE FROM area_category_map WHERE sub_district_id=:old'), {'old': old})
        for table, row_id, column, raw in changes:
            conn.execute(text(f'UPDATE {table} SET {column}=:raw WHERE id=:id'), {'raw':raw,'id':row_id})
        after = query(conn, 'SELECT * FROM sub_district ORDER BY id')
        if len(after) != len(subs) or any(row != subs[row['id']] for row in after):
            raise RuntimeError('其他地区变化，回滚')
        expected_maps = {(row['category_id'], {16:36,29:19}.get(row['sub_district_id'],row['sub_district_id']))
                         for row in snapshot['area_category_map']}
        actual_maps = {(row['category_id'],row['sub_district_id']) for row in query(conn,'SELECT * FROM area_category_map')}
        if actual_maps != expected_maps:
            raise RuntimeError('分组迁移结果不符，回滚')
        print('地区及分组检查通过；没有删除地区记录或修改任何费用值。')
    print('事务已提交。')


if __name__ == '__main__':
    main()
