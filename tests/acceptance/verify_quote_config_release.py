"""仅在本地执行：独立MySQL库验证配置包，不改当前报价库，结束删除本次临时库。"""
import copy
import json
from pathlib import Path
import sys

from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from db.sqlalchemy_define import DatabaseManager
from tool.apply_quote_config_release import TABLES, build_plan, execute_plan, normalized
from utils.logger_config import logger


def main():
    logger.disabled = True
    source = json.loads(Path('/app/tool/output/releases/quote-config-20261209/config-data.json').read_text())['tables']
    engine = DatabaseManager.get_db_engine()
    name = 'db_quote_release_acceptance_20261209'
    with engine.connect() as c:
        if c.execute(text('SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME=:name'), {'name': name}).first():
            raise RuntimeError('验收库已存在，停止，不覆盖')
        ddl = {t: c.execute(text('SHOW CREATE TABLE ' + t)).first()[1] for t in TABLES}
        c.execute(text('CREATE DATABASE `' + name + '` CHARACTER SET utf8mb4'))
        c.commit()
    test = create_engine(engine.url.set(database=name))
    def snapshot(c):
        return {t: normalized([dict(r) for r in c.execute(text('SELECT * FROM ' + t + ' ORDER BY 1,2')).mappings()]) for t in TABLES}
    try:
        with test.begin() as c:
            for t in TABLES:
                c.execute(text(ddl[t]))
            # 实际执行导出的SQL INSERT，验证中文、JSON及NULL等可无损恢复。
            for statement in Path('/app/tool/output/releases/quote-config-20261209/config-snapshot.sql').read_text().splitlines():
                if statement.startswith('INSERT INTO '):
                    c.exec_driver_sql(statement)
            assert snapshot(c) == source, 'SQL快照未无损恢复'
            c.execute(text('UPDATE area_category SET id=7 WHERE id=15'))
            c.execute(text('UPDATE area_category_map SET category_id=7 WHERE category_id=15'))
            c.execute(text('DELETE FROM area_category_map WHERE category_id BETWEEN 8 AND 14'))
            c.execute(text('DELETE FROM area_category WHERE id BETWEEN 8 AND 14'))
            c.execute(text('DELETE FROM t_goods_classification WHERE category_id BETWEEN 21 AND 27'))
            c.execute(text('DELETE FROM t_pricing_rule WHERE id BETWEEN 80 AND 83'))
            c.execute(text('DELETE FROM sub_district WHERE id BETWEEN 145 AND 148'))
            c.execute(text("UPDATE t_channel_config SET surcharge_rules=REPLACE(surcharge_rules,'[15]','[7]')"))
            c.execute(text("UPDATE t_channel_config SET receiving_address='PROD_WAREHOUSE_KEEP',customer_quote_config='{}' WHERE channel_code='冻L'"))
            c.execute(text("UPDATE t_channel_config SET customer_quote_config=:config WHERE channel_code='冻L'"), {'config': json.dumps({'online_only': 'keep'})})
            c.execute(text("UPDATE t_pricing_rule SET unit_price_rules='[]' WHERE id=49"))
            c.execute(text("UPDATE t_pricing_rule SET remark='KEEP_FROZEN_B' WHERE id=37"))
            c.execute(text("UPDATE t_pricing_rule SET status=1,remark='KEEP_PUB_PRICE' WHERE channel='普B' AND id=7"))
            c.execute(text('INSERT INTO area_category (id,name) VALUES (99,\'线上额外分组\')'))
            c.execute(text('INSERT INTO area_category_map VALUES (99,77)'))
            c.execute(text("INSERT INTO sub_district (id,district_id,name_cn,name_en,is_remote) VALUES (149,4,'线上额外港岛地点','Online HK test',0)"))
            c.execute(text('INSERT INTO area_category_map VALUES (1,16)'))
        with test.connect() as c:
            before = snapshot(c)
        plan, blockers = build_plan(source, before)
        assert not blockers, blockers
        assert plan
        # 注入末尾失败，验证前面的报价/分组迁移全部回滚。
        try:
            with test.begin() as c:
                execute_plan(c, plan + [{'table': 'district', 'key': 'id', 'identity': 1, 'before': None, 'after': source['district'][0]}])
        except IntegrityError:
            pass
        else:
            raise AssertionError('预期的事务失败未发生')
        with test.connect() as c:
            assert snapshot(c) == before, '失败后未完整回滚'
        with test.begin() as c:
            execute_plan(c, plan)
        with test.connect() as c:
            after = snapshot(c)
        assert next(r for r in after['t_channel_config'] if r['channel_code'] == '冻L')['receiving_address'] == 'PROD_WAREHOUSE_KEEP'
        assert json.loads(next(r for r in after['t_channel_config'] if r['channel_code'] == '冻L')['customer_quote_config'])['online_only'] == 'keep'
        assert next(r for r in after['t_pricing_rule'] if r['id'] == 37)['remark'] == 'KEEP_FROZEN_B'
        assert next(r for r in after['t_pricing_rule'] if r['id'] == 7)['remark'] == 'KEEP_PUB_PRICE'
        assert next(r for r in after['t_pricing_rule'] if r['id'] == 7)['status'] == 0
        assert next(r for r in after['t_pricing_rule'] if r['id'] == 49)['unit_price_rules'] == next(r for r in source['t_pricing_rule'] if r['id'] == 49)['unit_price_rules']
        assert not any(r['id'] == 7 for r in after['area_category'])
        maps = {(r['category_id'], r['sub_district_id']) for r in after['area_category_map']}
        assert (99,77) in maps and (15,149) in maps and (1,36) in maps and (1,16) not in maps
        assert not any(s in (16,29) for _,s in maps)
        assert len(after['t_goods_classification']) == 27 and len(after['sub_district']) == 149
        again, blockers = build_plan(source, after)
        assert not again and not blockers, (again, blockers)
        conflict = copy.deepcopy(after)
        next(r for r in conflict['t_goods_classification'] if r['category_id'] == 26)['main_category'] = '线上不同分类'
        _, blockers = build_plan(source, conflict)
        assert blockers, 'ID冲突没有阻断'
        print('隔离MySQL验收通过：旧库增量补齐、七表关联、收货地址和额外配置保留、普B失效、旧组迁移、额外港岛地点纳入、ID冲突阻断、幂等及失败回滚。')
    finally:
        test.dispose()
        with engine.connect() as c:
            c.execute(text('DROP DATABASE `' + name + '`'))
            c.commit()


if __name__ == '__main__':
    main()
