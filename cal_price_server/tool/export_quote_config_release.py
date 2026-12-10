"""导出本轮渠道校价七张配置表的结构、数据及可预览同步工具，不导出业务记录。"""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import shutil
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import text
from db.sqlalchemy_define import DatabaseManager
from utils.logger_config import logger
from apply_quote_config_release import TABLES, normalized


def sql_value(value):
    if value is None:
        return 'NULL'
    if isinstance(value, (int, float)):
        return str(value)
    # 十六进制文本不依赖客户端引号转义规则，包含中文及JSON也可完整恢复。
    return "CONVERT(0x" + str(value).encode('utf-8').hex() + " USING utf8mb4)" if str(value) else "''"


def snapshot_sql(tables, ddl):
    statements = ['-- 仅用于空的核对库；不是线上增量脚本。线上同步使用apply_quote_config_release.py。',
                  'SET NAMES utf8mb4;']
    for table in TABLES:
        statements.append(ddl[table].replace('CREATE TABLE ', 'CREATE TABLE IF NOT EXISTS ', 1) + ';')
    statements.append('START TRANSACTION;')
    for table in TABLES:
        for row in tables[table]:
            cols = ','.join(f'`{k}`' for k in row)
            values = ','.join(sql_value(v) for v in row.values())
            statements.append(f'INSERT INTO `{table}` ({cols}) VALUES ({values});')
    statements.append('COMMIT;')
    return '\n'.join(statements) + '\n'


README = '''报价配置同步包（2026-12-09）

范围：本轮虎门B、普A/B/C、冻A/C/Q/G/L/W校价，新增分类/地区/分组及旧地区、香港島关联迁移。
冻B费率未改；特A仅迁移旧香港島引用。保留冻W现有110kg分界，仍待渠道核实。
最近聊天箱数仅改代码、复用JSON存储；AI数据库无需导入客户或聊天数据。

一、包内文件
- config-data.json：七张配置表完整数据快照。
- config-schema.sql：七表结构，仅供核对，不要直接覆盖线上结构。
- config-snapshot.sql：结构＋数据，只能导入空的核对库，不能直接导入已有生产库。
- apply_quote_config_release.py：生产增量同步工具，默认只预览；不清空整表。
- SHA256SUMS.txt：文件校验。

二、先部署代码
两个项目均使用main的最新代码；确认已包含本轮取整、max_fee、min_fee、分类继承、quantity_lt、缺箱数过滤等改动。
只同步数据库而未更新代码，部分费用/过滤可能不生效。先确认代码已推送或已传到生产机器，再进入维护窗口。
生产部署路径及Compose以生产现有readme为准，不照搬本机/Users/hc路径；不要复制本地env或令牌。

三、上传并预览（以下从解压后的目录执行）
  sha256sum -c SHA256SUMS.txt
  docker cp . cal_price_server:/tmp/quote-config-release
  docker exec -w /app cal_price_server python /tmp/quote-config-release/apply_quote_config_release.py /tmp/quote-config-release/config-data.json

预览会打印目标数据库、逐项差异文件路径及计划SHA256，没有--apply不会写库。
检查目标确实是线上报价库，差异中的旧价、新价、规则状态、分类及地区映射均符合预期。
发现ID/名称冲突、缺列或线上存在本地未知规则时停止，不会猜测映射。把预览报告交回核对，不要跳过检查。

四、执行
先暂停官网询价流量并备份生产数据库。把下面的“预览输出的摘要”替换为实际打印的64位值：
  docker exec -w /app cal_price_server python /tmp/quote-config-release/apply_quote_config_release.py /tmp/quote-config-release/config-data.json --apply --plan-sha256 预览输出的摘要

执行前自动将七张表的线上完整数据保存在/app/tool/output/releases/production_backups/before_sync_*.json。
差异报告preview_*.json也在同一容器目录。不要假定容器重建后仍在，请立即复制到宿主机安全目录：
  docker cp cal_price_server:/app/tool/output/releases/production_backups ./production_backups
任何异常会回滚数据库事务；自动备份不代替生产数据库原有备份措施。不要在未核清异常时恢复流量。

五、明确的覆盖范围
- district：仅校验ID及中英文身份，不修改。
- sub_district：只补新增145—148；旧16/29保留作兼容别名，既有偏远标志不覆盖。
- t_goods_classification：只补新增21—27；已有分类的阶梯价、审核策略等保留。
- area_category/area_category_map：建立并同步新增8—15组；旧共享组仅迁移16→36、29→19关联，保留线上额外成员。
  将旧香港島7的引用迁移到标准15，再移除旧组7；标准港岛覆盖四行政区有效地点，包含线上独有的港岛地点。
- t_pricing_rule：同步所列校价渠道的本地规则字段（会更新对应费用与备注）；普B仅将启用规则改失效，保留原价和记录。
  其他渠道只迁移有明确地区语义的旧ID引用，不改价格。不删除报价规则；不删除线上额外规则，发现冲突先阻断。
- t_channel_config：同步校价渠道附加费、过滤、备注与对客配置；线上独有的对客配置键保留。
  保留线上收货地址、渠道名称、上下架状态。特A/普B等仅迁移旧地区引用。
- 不同步admin_user、合作报价表、客户阶梯价历史、业绩/成交记录或AI客户/聊天/报价记录。

六、验收后恢复流量
1. 部署并重启报价服务cal_price_server及AI服务logistics-ai-agent（按线上Compose执行），确认健康检查正常。
2. 内部报价核对虎门40/50/90/129/130/220/221kg、普A派送170、普C200基础派送、冻品报价。
3. 确认普B仍失效；自定义区只保留标准香港島，半山/石澳等附加费命中。
4. 聊天“3箱生牛肉，每箱20kg，送观塘”应传数量3、总重60；改4箱应按80kg重新报价。
5. 缺箱数不能默认1；依赖箱数渠道不出不完整总价，重量渠道继续参与。核对线上收货地址仍为原值。

包内所有数据含内部成本，仅用于内部部署，请勿放到官网静态目录或公开Git仓库。
已在本地独立MySQL验收旧库增量补齐、保留线上额外资料、ID冲突阻断、幂等及异常事务回滚；线上差异仍须以实际预览为准。
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    logger.disabled = True
    now = datetime.now(ZoneInfo('Asia/Shanghai'))
    output = args.output or Path(__file__).resolve().parent / 'output/releases' / f'quote-config-{now:%Y%m%d-%H%M%S}'
    if output.exists():
        raise RuntimeError('输出目录已存在，停止覆盖')
    output.mkdir(parents=True)
    tables, ddl = {}, {}
    with DatabaseManager.get_db_engine().connect().execution_options(isolation_level='REPEATABLE READ') as conn:
        with conn.begin():
            for table in TABLES:
                tables[table] = normalized([dict(r) for r in conn.execute(text(f'SELECT * FROM `{table}` ORDER BY 1,2')).mappings()])
                ddl[table] = conn.execute(text(f'SHOW CREATE TABLE `{table}`')).first()[1]
    package = {'format_version': 1, 'exported_at': now.isoformat(), 'tables': tables}
    (output / 'config-data.json').write_text(json.dumps(package, ensure_ascii=False, indent=2), encoding='utf-8')
    (output / 'config-schema.sql').write_text('\n\n'.join(ddl[t] + ';' for t in TABLES) + '\n', encoding='utf-8')
    (output / 'config-snapshot.sql').write_text(snapshot_sql(tables, ddl), encoding='utf-8')
    (output / 'README.txt').write_text(README, encoding='utf-8')
    shutil.copyfile(Path(__file__).with_name('apply_quote_config_release.py'), output / 'apply_quote_config_release.py')
    checksums = [f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}' for p in sorted(output.iterdir())]
    (output / 'SHA256SUMS.txt').write_text('\n'.join(checksums) + '\n', encoding='utf-8')
    archive = shutil.make_archive(str(output), 'zip', output.parent, output.name)
    print('导出:', output)
    print('压缩包:', archive)
    print('配置表行数:', {t: len(rows) for t, rows in tables.items()})


if __name__ == '__main__':
    main()
