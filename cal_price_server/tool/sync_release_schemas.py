"""按源结构生成CREATE/ADD/MODIFY计划；不删列、不删表，默认只预览。MySQL DDL不支持事务回滚。"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, '/app')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import text
from db.sqlalchemy_define import DatabaseManager
from utils.logger_config import logger

PRICING_DB = 'db_prize_cal'
AI_DB = 'db_logistics_ai'
COLUMN_FIELDS = ('COLUMN_TYPE', 'IS_NULLABLE', 'COLUMN_DEFAULT', 'EXTRA', 'CHARACTER_SET_NAME', 'COLLATION_NAME', 'COLUMN_COMMENT', 'GENERATION_EXPRESSION')


def ident(name):
    if not re.fullmatch(r'[A-Za-z0-9_]+', name):
        raise ValueError('非法数据库或表标识符')
    return '`' + name + '`'


def read_schema(conn, database):
    result = {}
    tables = conn.execute(text('SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA=:db AND TABLE_TYPE=\'BASE TABLE\' ORDER BY TABLE_NAME'), {'db': database}).scalars()
    for table in tables:
        if table.startswith(('z_bak_', 'z_plan_')):
            continue
        ddl = conn.execute(text('SHOW CREATE TABLE ' + ident(database) + '.' + ident(table))).first()[1]
        ddl = re.sub(r' AUTO_INCREMENT=\d+', '', ddl)
        columns = [dict(r) for r in conn.execute(text('SELECT COLUMN_NAME,ORDINAL_POSITION,' + ','.join(COLUMN_FIELDS) + ' FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=:db AND TABLE_NAME=:table ORDER BY ORDINAL_POSITION'), {'db': database, 'table': table}).mappings()]
        indexes = [dict(r) for r in conn.execute(text('SELECT INDEX_NAME,NON_UNIQUE,SEQ_IN_INDEX,COLUMN_NAME,SUB_PART,INDEX_TYPE,EXPRESSION FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=:db AND TABLE_NAME=:table ORDER BY INDEX_NAME,SEQ_IN_INDEX'), {'db': database, 'table': table}).mappings()]
        foreign_keys = [dict(r) for r in conn.execute(text('SELECT k.CONSTRAINT_NAME,k.COLUMN_NAME,k.REFERENCED_TABLE_NAME,k.REFERENCED_COLUMN_NAME,k.ORDINAL_POSITION,r.UPDATE_RULE,r.DELETE_RULE FROM information_schema.KEY_COLUMN_USAGE k JOIN information_schema.REFERENTIAL_CONSTRAINTS r ON r.CONSTRAINT_SCHEMA=k.CONSTRAINT_SCHEMA AND r.CONSTRAINT_NAME=k.CONSTRAINT_NAME AND r.TABLE_NAME=k.TABLE_NAME WHERE k.TABLE_SCHEMA=:db AND k.TABLE_NAME=:table AND k.REFERENCED_TABLE_NAME IS NOT NULL ORDER BY k.CONSTRAINT_NAME,k.ORDINAL_POSITION'), {'db': database, 'table': table}).mappings()]
        result[table] = {'ddl': ddl, 'columns': columns, 'indexes': indexes, 'foreign_keys': foreign_keys}
    return result


def ordered_tables(schema):
    remaining = set(schema)
    ordered = []
    while remaining:
        ready = sorted(t for t in remaining if not {f['REFERENCED_TABLE_NAME'] for f in schema[t]['foreign_keys']} & remaining)
        if not ready:
            raise RuntimeError('源结构存在循环外键，需人工核对')
        ordered.extend(ready)
        remaining.difference_update(ready)
    return ordered


def grouped(rows, key):
    result = {}
    for row in rows:
        result.setdefault(row[key], []).append(row)
    return result


def schema_plan(source, target, database):
    plan, blockers = [], []
    for table in ordered_tables(source):
        expected, current = source[table], target.get(table)
        if current is None:
            plan.append({'database': database, 'table': table, 'sql': expected['ddl']})
            continue
        definitions = {}
        for line in expected['ddl'].splitlines():
            match = re.match(r'\s*`([^`]+)`\s+', line)
            if match:
                definitions[match.group(1)] = line.strip().rstrip(',')
        current_columns = {c['COLUMN_NAME']: c for c in current['columns']}
        previous = None
        for column in expected['columns']:
            name = column['COLUMN_NAME']
            old = current_columns.get(name)
            if old is None:
                position = ' FIRST' if previous is None else ' AFTER ' + ident(previous)
                plan.append({'database': database, 'table': table, 'sql': f'ALTER TABLE {ident(table)} ADD COLUMN {definitions[name]}{position}'})
            elif any(old[field] != column[field] for field in COLUMN_FIELDS):
                plan.append({'database': database, 'table': table, 'sql': f'ALTER TABLE {ident(table)} MODIFY COLUMN {definitions[name]}'})
            previous = name
        source_indexes = grouped(expected['indexes'], 'INDEX_NAME')
        target_indexes = grouped(current['indexes'], 'INDEX_NAME')
        lines = [line.strip().rstrip(',') for line in expected['ddl'].splitlines()]
        for name, rows in source_indexes.items():
            if name in target_indexes:
                if rows != target_indexes[name]:
                    blockers.append(f'{database}.{table}索引{name}定义不同，禁止自动删除重建')
                continue
            prefix = 'PRIMARY KEY' if name == 'PRIMARY' else f'UNIQUE KEY `{name}`' if not rows[0]['NON_UNIQUE'] else f'KEY `{name}`'
            definition = next(line for line in lines if line.startswith(prefix))
            plan.append({'database': database, 'table': table, 'sql': f'ALTER TABLE {ident(table)} ADD {definition}'})
        old_fks = grouped(current['foreign_keys'], 'CONSTRAINT_NAME')
        for name, rows in grouped(expected['foreign_keys'], 'CONSTRAINT_NAME').items():
            if name in old_fks:
                if rows != old_fks[name]:
                    blockers.append(f'{database}.{table}外键{name}定义不同，需人工核对')
                continue
            definition = next(line for line in lines if line.startswith(f'CONSTRAINT `{name}` '))
            plan.append({'database': database, 'table': table, 'sql': f'ALTER TABLE {ident(table)} ADD {definition}'})
    return plan, blockers


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--plan-sha256')
    parser.add_argument('--pricing-db', default=PRICING_DB)
    parser.add_argument('--ai-db', default=AI_DB)
    parser.add_argument('--output', type=Path, default=Path('/app/tool/output/releases/table-schema-preview'))
    args = parser.parse_args()
    logger.disabled = True
    source = json.loads(args.manifest.read_text(encoding='utf-8'))['schemas']
    mapping = {PRICING_DB: args.pricing_db, AI_DB: args.ai_db}
    plan, blockers, before = [], [], {}
    engine = DatabaseManager.get_db_engine()
    with engine.connect() as conn:
        for source_db, destination in mapping.items():
            ident(destination)
            exists = conn.execute(text('SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME=:db'), {'db': destination}).first()
            current = read_schema(conn, destination) if exists else {}
            before[destination] = current
            if not exists:
                plan.append({'database': None, 'table': None, 'sql': f'CREATE DATABASE {ident(destination)} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci'})
            changes, errors = schema_plan(source[source_db], current, destination)
            plan.extend(changes)
            blockers.extend(errors)
        digest = hashlib.sha256(json.dumps(plan, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output/'schema-plan.json').write_text(json.dumps({'changes': plan, 'blockers': blockers, 'sha256': digest}, ensure_ascii=False, indent=2), encoding='utf-8')
        (args.output/'schema-plan.sql').write_text('\n'.join((f'USE {ident(p["database"])};\n' if p['database'] else '') + p['sql'] + ';' for p in plan), encoding='utf-8')
        print('结构变更数:', len(plan), '；计划SHA256:', digest, '；差异目录:', args.output)
        if blockers:
            raise RuntimeError('\n'.join(blockers))
        if not args.apply:
            print('仅预览，未修改数据库。核对计划并备份后，可加 --apply --plan-sha256 上述摘要。')
            return
        if args.plan_sha256 != digest:
            raise RuntimeError('计划摘要不符，未执行')
        (args.output/'before-structure.json').write_text(json.dumps(before, ensure_ascii=False, indent=2), encoding='utf-8')
        for operation in plan:
            if operation['database']:
                conn.exec_driver_sql('USE ' + ident(operation['database']))
            conn.exec_driver_sql(operation['sql'])
            conn.commit()
        for source_db, destination in mapping.items():
            remaining, errors = schema_plan(source[source_db], read_schema(conn, destination), destination)
            if remaining or errors:
                raise RuntimeError(f'{destination}结构复核未通过，请保持维护状态核查')
    print('结构迁移及复核完成；未删除表或列，未导入AI数据。')


if __name__ == '__main__':
    main()
