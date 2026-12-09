"""冻W仅整理内外说明，保留110kg历史分界和全部收费；默认预览。"""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import text
from db.sqlalchemy_define import DatabaseManager
from utils.logger_config import logger


NOTICE = '小件一般當晚派送，大件一般次日派送；實際時效及上樓安排請與客服確認。'
INTERNAL = (
    '内部核对：陆运，生货5元/kg、熟货4元/kg。小件派送120元含30kg，超出1元/kg；'
    '大件派送200元含400kg，超出1元/kg。港岛小件过海费30元、大件附加100元，均为人民币，匹配标准香港島组。'
    '大小件分界待渠道确认：110kg仅为现有自动报价的历史分界及基础派送价交点，不是行业标准，也不是已确认的渠道上限；'
    '本次暂保留该分界，不擅自改成其他重量或按较低费用自动选方案。须向渠道确认按单件、整票重量或包装/车型划分。'
    '小件下午提货、晚上派送，有电梯包上楼；大件次日下午到并当天派完。晚上8点前可交仓，具体班次与渠道确认。'
    '大件上楼原表为“上楼加1元一公斤，抵消50”，抵扣口径及搬运条件人工核实，未自动计入报价。'
    '大陆关查扣退一赔二，按原赔付条款执行，不扩大到香港关、货损或延误赔付。'
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    logger.disabled = True
    with DatabaseManager.get_db_engine().begin() as c:
        tables = ('t_pricing_rule', 't_channel_config', 'district', 'sub_district', 'area_category', 'area_category_map')
        def snapshot():
            return {t: [dict(r) for r in c.execute(text(f'SELECT * FROM {t} ORDER BY 1,2 FOR UPDATE')).mappings()] for t in tables}
        before = snapshot()
        rules = [r for r in before['t_pricing_rule'] if r['channel'] == '冻W']
        if {(r['id'], r['category_id'], r['status']) for r in rules} != {(69, 1, 1), (70, 2, 1)}:
            raise RuntimeError('冻W规则身份或状态变化，停止')
        channels = [r for r in before['t_channel_config'] if r['channel_code'] == '冻W' and r['delete_flag'] == 0]
        if len(channels) != 1:
            raise RuntimeError('冻W渠道不唯一或已停用，停止')
        channel = channels[0]
        config = json.loads(channel['customer_quote_config'] or '{}')
        if not isinstance(config, dict):
            raise RuntimeError('对客配置格式不符，停止')
        config['primary_notice'] = NOTICE
        print('仅整理内部规则备注、渠道通用说明和对客短提示；20点前交仓及110kg待核仅放内部。')
        print('价格、大小件分界、附加费、过滤、时效字段、包装、赔付及其他渠道均不改。')
        if not args.apply:
            return
        output = Path(__file__).resolve().parent / 'output/acceptance/frozen_w'
        output.mkdir(parents=True, exist_ok=True)
        backup = output / f'before_notes_{datetime.now():%Y%m%d_%H%M%S_%f}.json'
        backup.write_text(json.dumps(before, ensure_ascii=False, default=str), encoding='utf-8')
        c.execute(text("UPDATE t_pricing_rule SET remark=:remark WHERE channel='冻W' AND id IN (69,70)"), {'remark': INTERNAL})
        c.execute(text('UPDATE t_channel_config SET remark=:notice,customer_quote_config=:config,config_updated_at=NOW() WHERE id=:id'),
                  {'id': channel['id'], 'notice': NOTICE, 'config': json.dumps(config, ensure_ascii=False)})
        after = snapshot()
        for table in tables:
            if len(before[table]) != len(after[table]):
                raise RuntimeError('记录数变化，回滚')
            for old, new in zip(before[table], after[table]):
                allowed = set()
                if table == 't_pricing_rule' and old['id'] in (69, 70):
                    allowed = {'remark'}
                if table == 't_channel_config' and old['id'] == channel['id']:
                    allowed = {'remark', 'customer_quote_config', 'config_updated_at'}
                if {k: v for k, v in old.items() if k not in allowed} != {k: v for k, v in new.items() if k not in allowed}:
                    raise RuntimeError(f'{table}存在计划外变化，回滚')
        print('一致性检查通过；快照:', backup)
    print('事务已提交。')


if __name__ == '__main__':
    main()
