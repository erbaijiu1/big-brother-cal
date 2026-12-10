"""审阅后同步渠道校价配置；默认只预览，ID冲突时禁止写入。不清空整表。"""
import argparse
from datetime import datetime
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, '/app')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import create_engine, text
from db.sqlalchemy_define import DatabaseManager
from utils.logger_config import logger


TABLES = ('district', 'sub_district', 't_goods_classification', 'area_category',
          'area_category_map', 't_pricing_rule', 't_channel_config')
PRICING_CHANNELS = {'虎门B', '普A', '普C', '冻A', '冻C', '冻Q', '冻G', '冻L', '冻W'}
CHANNELS = {'虎门B', '普A', '普C', '冻C', '冻Q', '冻G', '冻L', '冻W'}
JSON_COLUMNS = {'t_pricing_rule': ('region_rules', 'filter_rules', 'surcharge_fee_rules'),
                't_channel_config': ('surcharge_rules', 'filter_rules', 'customer_quote_config')}


def serializable(value):
    if isinstance(value, datetime):
        return value.isoformat(sep=' ')
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(type(value).__name__)


def normalized(value):
    return json.loads(json.dumps(value, ensure_ascii=False, default=serializable))


def rewrite_regions(value):
    if isinstance(value, str):
        try:
            decoded = json.loads(value)
        except (ValueError, TypeError):
            return value
        rewritten = rewrite_regions(decoded)
        return json.dumps(rewritten, ensure_ascii=False) if rewritten != decoded else value
    if isinstance(value, list):
        return [rewrite_regions(item) for item in value]
    if not isinstance(value, dict):
        return value
    result = {key: rewrite_regions(item) for key, item in value.items()}
    mode = value.get('mode') or value.get('regionType')
    ids_key = 'ids' if 'mode' in value else 'regionIds'
    mapping = {7: 15} if mode == 'area_category' else {16: 36, 29: 19} if mode == 'sub_district' else {}
    if mapping and isinstance(value.get(ids_key), list):
        result[ids_key] = list(dict.fromkeys(mapping.get(int(i), i) for i in value[ids_key]))
    names = value.get('sub_districts_in')
    if isinstance(names, str):
        result['sub_districts_in'] = names.replace('炮台山', '炮臺山')
    elif isinstance(names, list):
        result['sub_districts_in'] = [n.replace('炮台山', '炮臺山') if isinstance(n, str) else n for n in names]
    return result


def build_plan(source, target):
    """生成可审阅的逐行变更；目标额外业务数据和收货地址不覆盖。"""
    plan, blockers = [], []
    def change(table, key, identity, before, after):
        if normalized(before) != normalized(after):
            plan.append({'table': table, 'key': key, 'identity': identity, 'before': before, 'after': after})
    def by_id(rows, key='id'):
        return {r[key]: r for r in rows}

    for table, key, fields, allowed_new in (
        ('district', 'id', ('name_cn', 'name_en'), set()),
        ('sub_district', 'id', ('district_id', 'name_cn', 'name_en'), {145, 146, 147, 148}),
        ('t_goods_classification', 'category_id', ('main_category',), set(range(21, 28))),
    ):
        existing = by_id(target[table], key)
        for row in source[table]:
            old = existing.get(row[key])
            if old is None:
                if row[key] not in allowed_new:
                    blockers.append(f'{table}缺少既有基础ID {row[key]}，需核对映射')
                elif any(all(r[f] == row[f] for f in fields) for r in target[table]):
                    blockers.append(f'{table}同名记录使用了其他ID：{row[key]}')
                else:
                    change(table, key, row[key], None, row)
            elif any(old[f] != row[f] for f in fields):
                blockers.append(f'{table} ID {row[key]}身份不一致：{[old[f] for f in fields]} → {[row[f] for f in fields]}')
            # 已有分类的阶梯价、审核策略以及地区偏远标志都留在线上，不整行覆盖。

    groups = by_id(target['area_category'])
    if 7 in groups and groups[7]['name'] != '香港島':
        blockers.append('旧分组7不是香港島，禁止迁移')
    for row in source['area_category']:
        old = groups.get(row['id'])
        if old is not None and old['name'] != row['name'] and not (row['id'] == 15 and old['name'] == '香港島（四行政區）'):
            blockers.append(f'自定义区ID {row["id"]}名称冲突')
        if any(r['name'] == row['name'] and r['id'] != row['id'] and not (r['id'] == 7 and row['id'] == 15) for r in target['area_category']):
            blockers.append(f'自定义区{row["name"]}已经使用其他ID')
        if old is None:
            change('area_category', 'id', row['id'], None, row)
        elif row['id'] == 15 and old['name'] == '香港島（四行政區）':
            change('area_category', 'id', 15, old, {**old, 'name': '香港島'})

    # ID8—15是此次新增的渠道组/标准组；旧共享组只迁移旧地区别名，不覆盖线上额外成员。
    existing_maps = {(r['category_id'], r['sub_district_id']) for r in target['area_category_map']}
    desired_maps = {(g, {16: 36, 29: 19}.get(s, s)) for g, s in existing_maps if g != 7}
    for group_id in (r['id'] for r in source['area_category'] if r['id'] >= 8):
        desired_maps = {(g, s) for g, s in desired_maps if g != group_id}
        if group_id == 15:
            # 标准香港島固定为四区，不漏掉生产独有的港岛子地区。
            subs = {r['id']: r for r in source['sub_district']}
            subs.update({r['id']: r for r in target['sub_district']})
            desired_maps.update((15, r['id']) for r in subs.values() if r['district_id'] in (1, 2, 3, 4) and r['id'] not in (16, 29))
        else:
            desired_maps.update((r['category_id'], r['sub_district_id']) for r in source['area_category_map'] if r['category_id'] == group_id)
    for g, s in sorted(existing_maps - desired_maps):
        change('area_category_map', ['category_id', 'sub_district_id'], [g, s], {'category_id': g, 'sub_district_id': s}, None)
    for g, s in sorted(desired_maps - existing_maps):
        change('area_category_map', ['category_id', 'sub_district_id'], [g, s], None, {'category_id': g, 'sub_district_id': s})

    existing_rules = by_id(target['t_pricing_rule'])
    source_ids = {r['id'] for r in source['t_pricing_rule']}
    for old in target['t_pricing_rule']:
        if old['channel'] in PRICING_CHANNELS and old['id'] not in source_ids:
            blockers.append(f'线上{old["channel"]}有本地不存在的规则ID {old["id"]}，需人工决定是否保留启用')
    for row in source['t_pricing_rule']:
        if row['channel'] not in PRICING_CHANNELS:
            continue
        old = existing_rules.get(row['id'])
        if old is not None and old['channel'] != row['channel']:
            blockers.append(f'报价规则ID {row["id"]}属于其他渠道')
            continue
        if old is None and any(all(r[f] == row[f] for f in ('channel', 'category_id', 'transport_method', 'warehouse')) for r in target['t_pricing_rule']):
            blockers.append(f'报价规则ID {row["id"]}同业务已存在其他ID')
            continue
        change('t_pricing_rule', 'id', row['id'], old, row)
    for old in target['t_pricing_rule']:
        if old['channel'] == '普B' and old['status'] == 1:
            change('t_pricing_rule', 'id', old['id'], old, {**old, 'status': 0})

    channels = {r['channel_code']: r for r in target['t_channel_config']}
    for row in source['t_channel_config']:
        if row['channel_code'] not in CHANNELS:
            continue
        old = channels.get(row['channel_code'])
        if old is None:
            blockers.append(f'线上缺少渠道{row["channel_code"]}，请先核对渠道资料')
            continue
        after = dict(old)
        for field in ('surcharge_rules', 'filter_rules', 'remark'):
            after[field] = row[field]
        config = json.loads(old['customer_quote_config'] or '{}')
        config.update(json.loads(row['customer_quote_config'] or '{}'))
        if config:
            after['customer_quote_config'] = json.dumps(config, ensure_ascii=False)
        # 收货地址、渠道名称、上下架状态及线上独有展示配置均保留。
        change('t_channel_config', 'id', old['id'], old, after)

    # 给未被此次校价覆盖的特A、普B等配置迁移旧分组引用，不改它们的费率。
    for table, columns in JSON_COLUMNS.items():
        for row in target[table]:
            pending = next((p for p in plan if p['table'] == table and p['identity'] == row['id']), None)
            after = dict(pending['after'] if pending else row)
            for column in columns:
                if not after.get(column):
                    continue
                obj = json.loads(after[column])
                rewritten = rewrite_regions(obj)
                if rewritten != obj:
                    after[column] = json.dumps(rewritten, ensure_ascii=False)
            if pending:
                pending['after'] = after
            else:
                change(table, 'id', row['id'], row, after)
    if 7 in groups:
        # 实际执行时先改临时名，以释放标准香港島的唯一名称，再迁移后删除旧组。
        change('area_category', 'id', 7, groups[7], None)
    return plan, blockers


def execute_plan(conn, plan):
    if any(p['table'] == 'area_category' and p['identity'] == 7 and p['after'] is None for p in plan):
        conn.execute(text("UPDATE area_category SET name='__legacy_hk_island_7' WHERE id=7"))
    for operation in plan:
        table, before, after = operation['table'], operation['before'], operation['after']
        keys = operation['key'] if isinstance(operation['key'], list) else [operation['key']]
        identity = operation['identity'] if isinstance(operation['identity'], list) else [operation['identity']]
        where = ' AND '.join(f'`{key}`=:key{i}' for i, key in enumerate(keys))
        params = {f'key{i}': value for i, value in enumerate(identity)}
        if after is None:
            conn.execute(text(f'DELETE FROM `{table}` WHERE {where}'), params)
        elif before is None:
            columns = list(after)
            cols = ','.join(f'`{col}`' for col in columns)
            vals = ','.join(f':v{i}' for i in range(len(columns)))
            conn.execute(text(f'INSERT INTO `{table}` ({cols}) VALUES ({vals})'), {f'v{i}': after[col] for i, col in enumerate(columns)})
        else:
            changed = [key for key in after if key not in keys and normalized(after[key]) != normalized(before[key])]
            if changed:
                assignments = ','.join(f'`{col}`=:v{i}' for i, col in enumerate(changed))
                conn.execute(text(f'UPDATE `{table}` SET {assignments} WHERE {where}'), {**params, **{f'v{i}': after[col] for i, col in enumerate(changed)}})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data', type=Path)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--plan-sha256', help='执行时必须指定本次预览输出的计划摘要，线上变化则停止')
    parser.add_argument('--database', help='仅供隔离测试或明确切换目标数据库，不改变连接凭据')
    args = parser.parse_args()
    logger.disabled = True
    package = json.loads(args.data.read_text(encoding='utf-8'))
    source = package['tables']
    if package.get('format_version') != 1 or set(source) != set(TABLES):
        raise RuntimeError('发布数据格式/表范围不符')
    engine = DatabaseManager.get_db_engine()
    if args.database:
        engine = create_engine(engine.url.set(database=args.database))
    output = Path('/app/tool/output/releases/production_backups')
    output.mkdir(parents=True, exist_ok=True)
    with engine.begin() as conn:
        target = {}
        for table in TABLES:
            rows = [dict(r) for r in conn.execute(text(f'SELECT * FROM `{table}` ORDER BY 1,2 FOR UPDATE')).mappings()]
            columns = {r[0] for r in conn.execute(text(f'SHOW COLUMNS FROM `{table}`'))}
            if any(set(row) - columns for row in source[table]):
                raise RuntimeError(f'{table}线上缺少字段，先核对代码和结构，未执行变更')
            target[table] = normalized(rows)
        plan, blockers = build_plan(source, target)
        fingerprint = hashlib.sha256(json.dumps(plan, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        report = output / f'preview_{stamp}.json'
        report.write_text(json.dumps({'database': engine.url.database, 'plan_sha256': fingerprint, 'blockers': blockers, 'changes': plan}, ensure_ascii=False, indent=2), encoding='utf-8')
        print('目标库:', engine.url.database, '；逐项差异:', report)
        print('变更数:', len(plan), '；计划SHA256:', fingerprint)
        if blockers:
            for blocker in blockers:
                print('阻断:', blocker)
            raise RuntimeError('预检查未通过，没有写入；不能绕过ID冲突')
        if not args.apply:
            print('仅预览，未写入数据库。审阅差异后用 --apply --plan-sha256 上述摘要执行。')
            return
        if args.plan_sha256 != fingerprint:
            raise RuntimeError('计划摘要未确认或已变化，未写入；重新预览并核对')
        backup = output / f'before_sync_{stamp}.json'
        backup.write_text(json.dumps({'tables': target}, ensure_ascii=False, indent=2), encoding='utf-8')
        execute_plan(conn, plan)
        for operation in plan:
            keys = operation['key'] if isinstance(operation['key'], list) else [operation['key']]
            identity = operation['identity'] if isinstance(operation['identity'], list) else [operation['identity']]
            where = ' AND '.join(f'`{key}`=:key{i}' for i, key in enumerate(keys))
            actual = conn.execute(text(f'SELECT * FROM `{operation["table"]}` WHERE {where}'), {f'key{i}': v for i, v in enumerate(identity)}).mappings().first()
            expected = operation['after']
            if expected is None:
                if actual is not None:
                    raise RuntimeError('旧关联未移除，回滚')
            elif actual is None or any(normalized(actual[k]) != normalized(v) for k, v in expected.items() if k not in ('updated_at', 'last_modified')):
                raise RuntimeError(f'{operation["table"]}写后校验不一致，回滚')
        print('变更前七表完整备份:', backup)
    print('事务提交成功。请核对报价和渠道配置，再恢复业务流量。')


if __name__ == '__main__':
    main()
