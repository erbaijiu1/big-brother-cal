"""本地隔离MySQL按表同步验收：配合MySQL客户端执行导出SQL，不改业务库。"""
import argparse
import hashlib
import json
from pathlib import Path

from sqlalchemy import create_engine, text
from db.sqlalchemy_define import DatabaseManager
from tool.export_table_sync_release import DATA_TABLES
from tool.sync_release_schemas import ident, ordered_tables, read_schema, schema_plan
from utils.logger_config import logger

PRICE = 'db_table_sync_price_verify_20261210'
AI = 'db_table_sync_ai_verify_20261210'
ROOT = Path('/app/tool/output/releases/table-sync-20261210')
QA = Path('/app/tool/output/releases/table-sync-verification')


def data_digest(conn, database):
    digest = hashlib.sha256()
    for table in DATA_TABLES:
        for row in conn.execute(text('SELECT * FROM '+ident(database)+'.'+ident(table)+' ORDER BY 1,2')).mappings():
            digest.update(json.dumps(dict(row), ensure_ascii=False, sort_keys=True, default=str).encode())
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('step', choices=('prepare', 'verify-main', 'verify-rollback', 'history-conflict', 'verify-history', 'verify-admin', 'prepare-final', 'cleanup'))
    args = parser.parse_args()
    logger.disabled = True
    engine = DatabaseManager.get_db_engine()
    with engine.connect() as c:
        if args.step == 'prepare':
            if c.execute(text('SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME IN (:p,:a)'), {'p': PRICE, 'a': AI}).first():
                raise RuntimeError('验收库已存在，禁止覆盖')
            for db in (PRICE, AI):
                c.exec_driver_sql('CREATE DATABASE '+ident(db)+' CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci')
            QA.mkdir(parents=True, exist_ok=True)
            (QA/'created.json').write_text(json.dumps([PRICE, AI]))
            source = json.loads((ROOT/'00_schema_manifest.json').read_text())['schemas']
            for origin, db in [('db_prize_cal', PRICE), ('db_logistics_ai', AI)]:
                c.exec_driver_sql('USE '+ident(db))
                for table in ordered_tables(source[origin]):
                    c.exec_driver_sql(source[origin][table]['ddl'])
            c.exec_driver_sql('USE '+ident(AI))
            c.exec_driver_sql("INSERT INTO t_ai_customer (id,customer_no,whatsapp_user_id,language,source,status) VALUES (1,'QA_KEEP','qa-keep','zh-CN','WEB','ACTIVE')")
            c.exec_driver_sql('DROP TABLE t_ai_reply_draft')
            c.exec_driver_sql('ALTER TABLE t_ai_customer DROP COLUMN whatsapp_account_code')
            plan, blockers = schema_plan(source['db_logistics_ai'], read_schema(c, AI), AI)
            assert len(plan) == 2 and not blockers, (plan, blockers)
            for p in plan:
                c.exec_driver_sql(p['sql'])
            assert not any(schema_plan(source['db_logistics_ai'], read_schema(c, AI), AI))
            assert c.exec_driver_sql('SELECT customer_no FROM t_ai_customer').scalar_one() == 'QA_KEEP'
            assert c.exec_driver_sql('SELECT COUNT(*) FROM t_ai_reply_draft').scalar_one() == 0
            c.exec_driver_sql('USE '+ident(PRICE))
            c.exec_driver_sql("INSERT INTO admin_user (id,username,password,status) VALUES (777,'QA_KEEP_ADMIN','qa-test-only',1)")
            c.commit()
            sql = (ROOT/'02_db_prize_cal_replace_data.sql').read_text().replace('`db_prize_cal`', ident(PRICE))
            (QA/'main.sql').write_text(sql)
            (QA/'rollback.sql').write_text(sql.replace(' INSERT INTO `district`', " SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='EXPECTED_QA_ROLLBACK';\n INSERT INTO `district`", 1))
            (QA/'admin.sql').write_text((ROOT/'04_admin_user_optional_replace.sql').read_text().replace('`db_prize_cal`', ident(PRICE)))
            print('准备完成：AI旧15表补齐到16表、已有客户保留；报价隔离库及SQL测试文件已准备。')
            return
        assert json.loads((QA/'created.json').read_text()) == [PRICE, AI]
        c.exec_driver_sql('USE '+ident(PRICE))
        if args.step == 'verify-main':
            manifest = json.loads((ROOT/'manifest.json').read_text())
            for table, expected in manifest['data_tables'].items():
                assert c.exec_driver_sql('SELECT COUNT(*) FROM '+ident(table)).scalar_one() == expected
            assert data_digest(c, PRICE) == data_digest(c, 'db_prize_cal'), '完整数据内容与源库不同'
            assert c.exec_driver_sql('SELECT username FROM admin_user').scalar_one() == 'QA_KEEP_ADMIN'
            (QA/'baseline.sha256').write_text(data_digest(c, PRICE))
            print('十表完整内容和28,116条记录全部一致；管理员保持原账号。')
        elif args.step == 'verify-rollback':
            assert data_digest(c, PRICE) == (QA/'baseline.sha256').read_text()
            print('替换中途注入失败后，十表数据全部回滚。')
        elif args.step == 'history-conflict':
            c.exec_driver_sql("INSERT INTO t_channel_config (id,channel_code,channel_name) VALUES (999,'QA_EXTRA','QA extra')")
            c.exec_driver_sql("INSERT INTO t_channel_quote_config_history (channel_id,channel_code,config_snapshot) VALUES (999,'QA_EXTRA','{}')")
            c.commit()
            (QA/'conflict.sha256').write_text(data_digest(c, PRICE))
        elif args.step == 'verify-history':
            assert data_digest(c, PRICE) == (QA/'conflict.sha256').read_text()
            print('历史渠道引用冲突已阻断替换，原十表数据未变。')
        elif args.step == 'verify-admin':
            original = [tuple(r) for r in c.execute(text('SELECT * FROM db_prize_cal.admin_user ORDER BY id'))]
            actual = [tuple(r) for r in c.exec_driver_sql('SELECT * FROM admin_user ORDER BY id')]
            assert original == actual
            print('可选管理员文件单独执行通过，3个账号完整一致。')
        elif args.step == 'prepare-final':
            c.exec_driver_sql('DELETE FROM t_channel_quote_config_history WHERE channel_id=999')
            c.exec_driver_sql('DELETE FROM t_channel_config WHERE id=999')
            c.exec_driver_sql('DELETE FROM admin_user')
            c.exec_driver_sql("INSERT INTO admin_user (id,username,password,status) VALUES (777,'QA_KEEP_ADMIN','qa-test-only',1)")
            c.commit()
            final = Path('/app/tool/output/releases/table-sync-20261210-production/02_db_prize_cal_replace_data.sql').read_text()
            (QA/'final.sql').write_text(final.replace('`db_prize_cal`', ident(PRICE)))
        elif args.step == 'cleanup':
            c.exec_driver_sql('USE db_prize_cal')
            for db in (AI, PRICE):
                c.exec_driver_sql('DROP DATABASE '+ident(db))
            c.commit()
            (QA/'created.json').unlink()
            print('已清理本次创建的两个隔离验收库，业务库未改。')


if __name__ == '__main__':
    main()
