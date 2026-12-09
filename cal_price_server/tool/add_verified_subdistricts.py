"""增量补齐普A清单中已核实的四个中英文地区；默认预览，--apply 写入。

保留所有旧地区ID、区域分组及渠道价格，不使用整区删除重建接口。
在报价服务容器内运行：python tool/add_verified_subdistricts.py --apply
地名依据及暂缓项见 docs/verified-subdistricts.md。
"""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text
from db.sqlalchemy_define import DatabaseManager


ADDITIONS = (
    ('屯門區', 'Tuen Mun', '小欖', 'Siu Lam'),
    ('元朗區', 'Yuen Long', '錦繡花園', 'Fairview Park'),
    ('大埔區', 'Tai Po', '康樂園', 'Hong Lok Yuen'),
    ('沙田區', 'Sha Tin', '小瀝源', 'Siu Lek Yuen'),
)
PROTECTED_TABLES = ('district', 'area_category', 'area_category_map',
                    't_pricing_rule', 't_channel_config')


def rows(conn, sql, params=None):
    return [dict(row) for row in conn.execute(text(sql), params or {}).mappings()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    with DatabaseManager.get_db_engine().begin() as conn:
        before = rows(conn, 'SELECT * FROM sub_district ORDER BY id FOR UPDATE')
        protected = {table: rows(conn, f'SELECT * FROM {table} ORDER BY 1, 2')
                     for table in PROTECTED_TABLES}
        plan = []
        for district_cn, district_en, name_cn, name_en in ADDITIONS:
            parents = [row for row in protected['district']
                       if row['name_cn'] == district_cn and row['name_en'] == district_en]
            if len(parents) != 1:
                raise RuntimeError(f'{district_cn}/{district_en} 行政区不唯一或名称变化，停止写入')
            parent_id = parents[0]['id']
            matches = [row for row in before
                       if row['name_cn'] == name_cn or row['name_en'].casefold() == name_en.casefold()]
            if matches:
                if len(matches) != 1 or any(matches[0][key] != value for key, value in
                        [('district_id', parent_id), ('name_cn', name_cn), ('name_en', name_en)]):
                    raise RuntimeError(f'{name_cn}/{name_en} 已有冲突记录，停止写入')
                print(f'已存在，保留 ID={matches[0]["id"]}: {name_cn} / {name_en}')
            else:
                plan.append(dict(district_id=parent_id, name_cn=name_cn, name_en=name_en))
        print(json.dumps({'mode': 'apply' if args.apply else 'preview', 'additions': plan}, ensure_ascii=False))
        if not args.apply or not plan:
            return
        backup = Path('/tmp') / f'subdistricts_before_add_{datetime.now():%Y%m%d_%H%M%S_%f}.json'
        backup.write_text(json.dumps({'sub_district': before, **protected},
                                     ensure_ascii=False, default=str), encoding='utf-8')
        print(f'变更前快照: {backup}')
        created_ids = []
        for item in plan:
            result = conn.execute(text('''INSERT INTO sub_district
                (district_id, name_cn, name_en, is_remote, created_at, updated_at)
                VALUES (:district_id, :name_cn, :name_en, 0, UTC_TIMESTAMP(), UTC_TIMESTAMP())'''), item)
            created_ids.append(result.lastrowid)
        after = rows(conn, 'SELECT * FROM sub_district ORDER BY id')
        originals = [row for row in after if row['id'] not in created_ids]
        if originals != before or len(after) != len(before) + len(plan):
            raise RuntimeError('旧地区数据变化，回滚本次新增')
        for table, expected in protected.items():
            if rows(conn, f'SELECT * FROM {table} ORDER BY 1, 2') != expected:
                raise RuntimeError(f'{table} 数据变化，回滚本次新增')
        print(f'检查通过：新增ID={created_ids}，原有地区、分组及渠道价格均未修改。')
    print('事务已提交。')


if __name__ == '__main__':
    main()
