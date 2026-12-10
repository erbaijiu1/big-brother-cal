"""按表导出两个库：报价十表完整替换、管理员可选、AI仅结构；不操作线上。"""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import shutil
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from sqlalchemy import text
from db.sqlalchemy_define import DatabaseManager
from utils.logger_config import logger
from tool.export_quote_config_release import sql_value
from tool.sync_release_schemas import PRICING_DB, AI_DB, ident, read_schema, ordered_tables

DATA_TABLES = ('district', 'sub_district', 't_goods_classification', 'area_category',
               'area_category_map', 't_channel_config', 't_pricing_rule',
               't_cooperation_quote_config', 't_consignment_trade', 't_performance_statement')


def write_structure(path, database, schema):
    sql = ['SET NAMES utf8mb4;', f'CREATE DATABASE IF NOT EXISTS {ident(database)} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;', f'USE {ident(database)};']
    sql.extend(schema[t]['ddl'].replace('CREATE TABLE ', 'CREATE TABLE IF NOT EXISTS ', 1) + ';' for t in ordered_tables(schema))
    path.write_text('-- 新库建表用；已有库请先用00_sync_schemas.py生成并执行增量结构计划。\n' + '\n\n'.join(sql) + '\n', encoding='utf-8')


def write_replace_data(conn, path, tables, procedure):
    counts = {}
    names = ','.join("'" + t + "'" for t in tables)
    with path.open('w', encoding='utf-8') as f:
        f.write('-- 整表替换指定表的数据。先备份、停写、同步结构；在独立连接执行。\nSET NAMES utf8mb4;\nSET @release_saved_sql_mode=@@SESSION.sql_mode;\nSET SESSION sql_mode=CONCAT_WS(\',\',@@SESSION.sql_mode,\'STRICT_ALL_TABLES\');\nUSE `db_prize_cal`;\n')
        for table in tables:
            stage = '__release_' + table
            f.write(f'DROP TEMPORARY TABLE IF EXISTS {ident(stage)};\nCREATE TEMPORARY TABLE {ident(stage)} LIKE {ident(table)};\n')
            columns = [r[0] for r in conn.execute(text(f'SHOW COLUMNS FROM {ident(PRICING_DB)}.{ident(table)}'))]
            cols = ','.join(ident(col) for col in columns)
            counts[table] = 0
            for row in conn.execute(text(f'SELECT * FROM {ident(PRICING_DB)}.{ident(table)} ORDER BY 1,2')).mappings():
                f.write(f'INSERT INTO {ident(stage)} ({cols}) VALUES (' + ','.join(sql_value(v) for v in row.values()) + ');\n')
                counts[table] += 1
        f.write(f'''DELIMITER $$
DROP PROCEDURE IF EXISTS `{procedure}`$$
CREATE PROCEDURE `{procedure}`()
BEGIN
 DECLARE saved_fk_checks INT DEFAULT @@SESSION.FOREIGN_KEY_CHECKS;
 DECLARE EXIT HANDLER FOR SQLEXCEPTION
 BEGIN
  ROLLBACK;
  SET SESSION FOREIGN_KEY_CHECKS=saved_fk_checks;
  RESIGNAL;
 END;
 IF EXISTS (SELECT 1 FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME IN ({names}) AND ENGINE<>'InnoDB') THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Expected InnoDB tables; no data replaced';
 END IF;
 IF EXISTS (SELECT 1 FROM information_schema.TRIGGERS WHERE EVENT_OBJECT_SCHEMA=DATABASE() AND EVENT_OBJECT_TABLE IN ({names})) THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Unexpected triggers; review before replacing data';
 END IF;
 IF EXISTS (SELECT 1 FROM information_schema.KEY_COLUMN_USAGE
  WHERE REFERENCED_TABLE_SCHEMA=DATABASE() AND REFERENCED_TABLE_NAME IN ({names})
   AND (TABLE_SCHEMA<>DATABASE() OR TABLE_NAME NOT IN ({names}))
   AND NOT (TABLE_SCHEMA=DATABASE() AND TABLE_NAME='t_channel_quote_config_history' AND COLUMN_NAME='channel_id' AND REFERENCED_TABLE_NAME='t_channel_config' AND REFERENCED_COLUMN_NAME='id')) THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Unexpected external FK; review before replacing data';
 END IF;
 START TRANSACTION;
''')
        if 't_channel_config' in tables:
            f.write(" IF EXISTS (SELECT 1 FROM t_channel_quote_config_history h LEFT JOIN __release_t_channel_config c ON c.id=h.channel_id WHERE c.id IS NULL) THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Channel history would lose its referenced channel; no data replaced'; END IF;\n")
        if 't_goods_classification' in tables:
            f.write(" IF EXISTS (SELECT 1 FROM t_goods_price_tier_history h LEFT JOIN __release_t_goods_classification c ON c.category_id=h.category_id WHERE c.category_id IS NULL) THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Price history would lose its category; no data replaced'; END IF;\n")
        f.write(' SET SESSION FOREIGN_KEY_CHECKS=0;\n')
        for table in reversed(tables):
            f.write(f' DELETE FROM {ident(table)};\n')
        for table in tables:
            columns = [r[0] for r in conn.execute(text(f'SHOW COLUMNS FROM {ident(PRICING_DB)}.{ident(table)}'))]
            cols = ','.join(ident(col) for col in columns)
            f.write(f' INSERT INTO {ident(table)} ({cols}) SELECT {cols} FROM {ident("__release_"+table)};\n')
            f.write(f" IF (SELECT COUNT(*) FROM {ident(table)})<>{counts[table]} THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Row count mismatch: {table}'; END IF;\n")
        f.write(f''' SET SESSION FOREIGN_KEY_CHECKS=saved_fk_checks;
 COMMIT;
END$$
CALL `{procedure}`()$$
DROP PROCEDURE `{procedure}`$$
DELIMITER ;
''')
        for table in tables:
            f.write(f'DROP TEMPORARY TABLE {ident("__release_"+table)};\n')
        f.write('SET SESSION sql_mode=@release_saved_sql_mode;\n')
    return counts


README = '''按表同步发布包 · 2026-12-10

一、明确的替换范围
报价库db_prize_cal：02文件完整替换10张表，包含八张报价配置表＋t_consignment_trade、t_performance_statement。
这次会覆盖线上对应数据，包括渠道收货地址、展示设置、成交与业绩记录，统一以本地导出版本为准；不是旧的保留地址增量包。
admin_user默认保留线上数据，04文件才会替换成导出时本地3个账号；密码字段、权限、账号ID会随之替换，必须单独决定。
两张配置历史表只补结构、保留线上历史，不导入本地历史。不会同步z_bak_/z_plan_表。
AI库db_logistics_ai：仅同步16张表结构，包含t_ai_reply_draft；不导入本地客户、聊天、任务、报价、账号及客户编号分配记录。
新建AI表不继承本地AUTO_INCREMENT计数；已有表的数据及自增进度保留。不清空AI库。

二、文件
00_sync_schemas.py＋00_schema_manifest.json：已有库的结构预览/迁移工具，默认只预览。
01_db_prize_cal_schema.sql：报价库13张正式表的新库建表SQL。
02_db_prize_cal_replace_data.sql：10张表完整数据及受控替换SQL。
03_db_logistics_ai_schema.sql：AI库16张表的新库建表SQL，不含数据。
04_admin_user_optional_replace.sql：管理员数据可选替换，默认不要执行。
05_verify_counts.sql：导入后核对10张表的实际/预期数量。
manifest.json：导出时间、表范围、记录数和验收信息；SHA256SUMS.txt：文件校验。

三、先备份、停写
先用现有方式完整备份线上两个库，保存到宿主机安全目录，再暂停官网询价及后台写操作。
不得只备份报价配置，因为本次会替换成交和业绩记录。替换admin前另确认可接受账号、密码与权限变化。
MySQL结构DDL会隐式提交，不能靠事务回滚结构；结构失败时保持维护状态，按备份处理。
使用MySQL8（本地验收8.4），执行账号需CREATE/ALTER、索引/外键、数据读写及CREATE ROUTINE权限。

四、上传到项目内目录
解压后进入包内目录：
  sha256sum -c SHA256SUMS.txt
  docker cp . cal_price_server:/app/tool/output/releases/table-sync-20261210

以下服务名和容器名按你线上现状调整；不要复制本地env或密钥。

五、已有库先预览结构，不直接靠CREATE TABLE IF NOT EXISTS
  docker exec -w /app cal_price_server python tool/output/releases/table-sync-20261210/00_sync_schemas.py /app/tool/output/releases/table-sync-20261210/00_schema_manifest.json
查看输出目录schema-plan.sql及schema-plan.json。确认目标为线上两个库、变更符合预期、完成备份后执行：
  docker exec -w /app cal_price_server python tool/output/releases/table-sync-20261210/00_sync_schemas.py /app/tool/output/releases/table-sync-20261210/00_schema_manifest.json --apply --plan-sha256 替换为预览输出的64位摘要

工具仅CREATE缺表、ADD缺列/索引/外键、MODIFY已有列为导出定义，不删除表、列或现有数据。
同名索引/外键定义冲突会停止，不自动删除重建。保留线上额外字段和索引；额外非空无默认字段可能使数据导入失败，先审阅结构差异。
01/03适合空库建表；已有库必须执行本步骤，因为CREATE TABLE IF NOT EXISTS不会更新已有列。

六、导入十表数据
在本地上传文件的目录，用线上现有MySQL认证方式执行02文件。
如果线上mysql_db容器使用MYSQL_ROOT_PASSWORD环境变量，可在生产宿主机执行：
  docker exec -i mysql_db sh -c 'test -n "$MYSQL_ROOT_PASSWORD" && exec mysql -uroot -p"$MYSQL_ROOT_PASSWORD" --default-character-set=utf8mb4' < 02_db_prize_cal_replace_data.sql
该命令使用线上容器自己的密码，不会带入本地密码。认证方式不同时使用你现有数据库客户端。
也可在Navicat新连接执行02文件；设置遇错立即停止，禁止忽略错误或mysql --force。

02先把完整数据装入临时表，再在单一事务中替换目标十表，失败会ROLLBACK并恢复本连接外键开关。
若线上历史指向本地不存在的渠道/分类，或存在未预期的外部外键/触发器，会在替换前停止；不要强行跳过检查。
无需单独运行旧七表增量工具，也不要逐个复制旧SQL叠加执行。

七、可选管理员替换
默认跳过04。需要使用本地账号时，单独执行04_admin_user_optional_replace.sql。
执行后原线上账号/密码/权限会被本地版本替换，原登录会话需要重新登录；AI中的旧账号归属还需核查，不会帮你导入本地WhatsApp账号。

八、验收及恢复
运行05_verify_counts.sql，十表的actual_count必须与expected_count相同。
再次运行结构工具，预期结构变更为0；核对admin_user未执行04时仍为原线上账号。
部署两个项目最新main代码，按生产Compose重建/重启报价和AI服务，核对健康检查后恢复流量。
核对普B失效、标准香港島、渠道报价、合作报价、业绩统计；聊天3箱/每箱20kg应传总重60kg，改4箱应传80kg。
本包未连接、未操作线上。内部成本、成交数据和可选账号数据只用于内部部署，不要放公开仓库或官网目录。
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    logger.disabled = True
    output = args.output
    if output.exists():
        raise RuntimeError('输出目录已存在，停止覆盖')
    output.mkdir(parents=True)
    engine = DatabaseManager.get_db_engine()
    with engine.connect().execution_options(isolation_level='REPEATABLE READ') as conn:
        with conn.begin():
            schemas = {db: read_schema(conn, db) for db in (PRICING_DB, AI_DB)}
            (output/'00_schema_manifest.json').write_text(json.dumps({'schemas': schemas}, ensure_ascii=False, indent=2), encoding='utf-8')
            write_structure(output/'01_db_prize_cal_schema.sql', PRICING_DB, schemas[PRICING_DB])
            write_structure(output/'03_db_logistics_ai_schema.sql', AI_DB, schemas[AI_DB])
            counts = write_replace_data(conn, output/'02_db_prize_cal_replace_data.sql', DATA_TABLES, '_apply_quote_tables_20261210')
            admin_counts = write_replace_data(conn, output/'04_admin_user_optional_replace.sql', ('admin_user',), '_apply_quote_admin_20261210')
    now = datetime.now(ZoneInfo('Asia/Shanghai'))
    (output/'manifest.json').write_text(json.dumps({'exported_at': now.isoformat(), 'data_tables': counts, 'optional_admin': admin_counts, 'ai_schema_tables': len(schemas[AI_DB]), 'pricing_schema_tables': len(schemas[PRICING_DB])}, ensure_ascii=False, indent=2), encoding='utf-8')
    (output/'05_verify_counts.sql').write_text('USE `db_prize_cal`;\n' + '\n'.join(f"SELECT '{t}' AS table_name,{n} AS expected_count,COUNT(*) AS actual_count FROM {ident(t)};" for t,n in counts.items()) + '\n', encoding='utf-8')
    (output/'README.txt').write_text(README, encoding='utf-8')
    shutil.copyfile(Path(__file__).with_name('sync_release_schemas.py'), output/'00_sync_schemas.py')
    checksums = [f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}' for p in sorted(output.iterdir())]
    (output/'SHA256SUMS.txt').write_text('\n'.join(checksums)+'\n', encoding='utf-8')
    archive = shutil.make_archive(str(output), 'zip', output.parent, output.name)
    print('同步包:', archive)
    print('十表数据量:', counts, '；合计:', sum(counts.values()))
    print('AI仅结构:', len(schemas[AI_DB]), '张表；管理员可选:', admin_counts)


if __name__ == '__main__':
    main()
