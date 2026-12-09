"""G线：修正港岛行政区匹配、拦截缺箱数，人工自提同数值按人民币记录。默认预览。"""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from sqlalchemy import text
from db.sqlalchemy_define import DatabaseManager


def region_rules():
    return [{'region_conf':[{'regionType':'district','regionIds':[1,2,3,4]}],
             'unit_price_rules':[],
             'delivery_fee_rules':[{'range':'0-99999999','prize_type':'PCS','unit_price':160,'minimum_unit':3}],
             'surcharge_fee_rules':[]}]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    with DatabaseManager.get_db_engine().begin() as c:
        def rows(table):
            return [dict(row) for row in c.execute(text(f'SELECT * FROM {table} ORDER BY 1,2 FOR UPDATE')).mappings()]
        tables=('t_pricing_rule','t_channel_config','area_category','area_category_map','sub_district')
        before={table:rows(table) for table in tables}
        rules={r['id']:r for r in before['t_pricing_rule']}
        for rule_id,category in ((66,1),(67,2)):
            row=rules.get(rule_id,{})
            if (row.get('channel'),row.get('category_id'),row.get('status'))!=('冻G',category,1):
                raise RuntimeError(f'冻G规则{rule_id}身份/状态变化，停止')
        channels=[r for r in before['t_channel_config'] if r['channel_code']=='冻G' and r['delete_flag']==0]
        if len(channels)!=1: raise RuntimeError('冻G渠道不唯一或已停用')
        if json.loads(channels[0]['filter_rules'] or '{}') not in ({},{'quantity_lt':1}):
            raise RuntimeError('已有其他过滤条件，请先核对，停止覆盖')
        print('生熟单价4元/kg及每3箱续费不改；港岛按四行政区匹配；数量缺失/小于1不出价。')
        print('自提人工参考统一人民币160/260/460，同数值使用、不做汇率换算；卡板自提不自动计费。')
        if not args.apply: return
        output=Path(__file__).resolve().parent/'output'/'acceptance'/'frozen_g'
        output.mkdir(parents=True,exist_ok=True)
        backup=output/f'before_align_{datetime.now():%Y%m%d_%H%M%S_%f}.json'
        backup.write_text(json.dumps(before,ensure_ascii=False,default=str),encoding='utf-8')
        print('变更前快照（项目内）:',backup)
        packaging='内部人工核价：按箱与卡板是不同方案，不能从箱数推算板数。普通地区首板300元、续板100元/板；港岛首板400元起、续板100元/板。上水自提按用户确认的同数值人民币参考：1—2吨160元/票、2—3吨260元/票、4吨及以上460元/票，不做汇率换算；原表标港币，实际结算币种须核实。低于1吨、3—4吨及档位边界未明确，人工确认，不自动推档。有电梯可上楼，具体楼层及安排与客服确认。'
        c.execute(text('''UPDATE t_pricing_rule SET region_rules=:regions,remark=:remark,
            packaging_requirement=:packaging WHERE channel='冻G' AND id IN (66,67)'''),
            {'regions':json.dumps(region_rules(),ensure_ascii=False),
             'remark':'内部核对：按外包装箱数报价，每满或不足3箱按一组续费；港岛包含中西区、湾仔区、东区、南区。按箱报价不替代卡板或自提核价。每周出3—4次，正常3—5天送达；须确认货物适合-18℃冻柜。查扣或变坏的赔付范围与渠道核实，以原赔付条款为准。',
             'packaging':packaging})
        config=json.loads(channels[0]['customer_quote_config'] or '{}')
        config['primary_notice']='本渠道為－18℃凍櫃，正常3～5天送達；按外包裝箱數核算，卡板、自提及上樓安排請與客服確認。'
        c.execute(text('''UPDATE t_channel_config SET filter_rules=:filters,customer_quote_config=:config,
            remark=:remark,config_updated_at=NOW() WHERE channel_code='冻G' '''),
            {'filters':json.dumps({'quantity_lt':1}),'config':json.dumps(config,ensure_ascii=False),
             'remark':'-18℃冻柜，每周出3—4次，正常3—5天送达；普通报价按外包装箱数核算，卡板、自提和具体上楼安排由客服确认。'})
        after={table:rows(table) for table in tables}
        if len(before['t_pricing_rule'])!=len(after['t_pricing_rule']): raise RuntimeError('规则记录数变化，回滚')
        for old,new in zip(before['t_pricing_rule'],after['t_pricing_rule']):
            allowed={'region_rules','remark','packaging_requirement'} if old['id'] in (66,67) else set()
            if {k:v for k,v in old.items() if k not in allowed}!={k:v for k,v in new.items() if k not in allowed}:
                raise RuntimeError(f'计划外规则变更{old["id"]}，回滚')
        for old,new in zip(before['t_channel_config'],after['t_channel_config']):
            allowed={'filter_rules','customer_quote_config','remark','config_updated_at'} if old['channel_code']=='冻G' else set()
            if {k:v for k,v in old.items() if k not in allowed}!={k:v for k,v in new.items() if k not in allowed}:
                raise RuntimeError('计划外渠道变更，回滚')
        for table in ('area_category','area_category_map','sub_district'):
            if before[table]!=after[table]: raise RuntimeError('地区或共享分组变更，回滚')
        print('一致性校验通过：单价、普通派送、状态、时效和原赔付条款未改，其他渠道及共享分组未改。')
    print('事务已提交。')


if __name__=='__main__':
    main()
