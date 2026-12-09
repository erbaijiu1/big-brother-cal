"""冻C生熟货按标准派送计费，引用现有偏远分组另加100元；默认预览。"""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from sqlalchemy import text
from db.sqlalchemy_define import DatabaseManager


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
        for rule_id,category in ((38,1),(39,2)):
            row=rules.get(rule_id,{})
            if (row.get('channel'),row.get('category_id'),row.get('status'))!=('冻C',category,1):
                raise RuntimeError(f'冻C规则{rule_id}身份或状态变化，请先核对')
        groups=[row for row in before['area_category'] if row['name']=='偏遠地區']
        if len(groups)!=1: raise RuntimeError('偏遠地區分组缺失或不唯一')
        group_id=groups[0]['id']
        members=[row['sub_district_id'] for row in before['area_category_map'] if row['category_id']==group_id]
        if not members: raise RuntimeError('偏遠地區分组为空，停止')
        channels=[row for row in before['t_channel_config'] if row['channel_code']=='冻C' and row['delete_flag']==0]
        if len(channels)!=1: raise RuntimeError('冻C渠道缺失或不唯一')
        fees={'surcharges':[{'key':'remote','title':'偏远附加费','type':'area','price':100,'combine':'max',
                            'conditions':{'pricing_rule_ids':[38,39]},
                            'scope':{'mode':'area_category','ids':[group_id]},'resolve':'runtime'}]}
        old_fees=json.loads(channels[0]['surcharge_rules'] or '{}')
        if old_fees not in ({},fees): raise RuntimeError('冻C已有其他附加配置，停止以免覆盖')
        print('移除生货旧地区覆盖；生熟货采用现有标准派送，偏遠地區分组',group_id,'另加100元。')
        print('分组成员ID:',sorted(members),'；不改成员；大闸蟹规则77不适用此附加费。')
        if not args.apply: return
        backup=Path('/tmp')/f'frozen_c_before_align_{datetime.now():%Y%m%d_%H%M%S_%f}.json'
        backup.write_text(json.dumps(before,ensure_ascii=False,default=str),encoding='utf-8')
        print('变更前快照:',backup)
        c.execute(text("UPDATE t_pricing_rule SET region_rules='[]',filter_rules='[]' WHERE channel='冻C' AND id=38"))
        c.execute(text('''UPDATE t_pricing_rule SET
            remark=:remark,packaging_requirement=:packaging
            WHERE channel='冻C' AND id IN (38,39)'''),
            {'remark':'内部核对：同票货物须清一色（同一货品），混装须先与渠道确认；系统目前不自动校验混货。中午1点前交货。派送按重量与箱数取大，数量单位须确认是箱；现有偏遠地區分组另加100元，系统已计入，不得重复人工加收；等候费仍人工核价，未自动计入。',
             'packaging':'货品要求清一色（同一货品），混装须先核实；包装、冷藏等服务及收费未提供明确标准，按实际需求人工核价，不套用冻A杂费。'})
        config=json.loads(channels[0]['customer_quote_config'] or '{}')
        config['primary_notice']='生熟凍品須為同一貨品；混裝、等候及其他特殊情況，請先與客服確認。'
        c.execute(text('''UPDATE t_channel_config SET surcharge_rules=:fees,
            customer_quote_config=:config,config_updated_at=NOW(),remark=:remark
            WHERE channel_code='冻C' '''),
            {'fees':json.dumps(fees,ensure_ascii=False),'config':json.dumps(config,ensure_ascii=False),
             'remark':'生熟冻品须为同一货品；混装、等候等特殊情况由客服确认。大闸蟹按独立规则执行。'})
        after={table:rows(table) for table in tables}
        if len(before['t_pricing_rule'])!=len(after['t_pricing_rule']): raise RuntimeError('规则数量变化，回滚')
        for old,new in zip(before['t_pricing_rule'],after['t_pricing_rule']):
            allowed={'remark','packaging_requirement'} if old['id'] in (38,39) else set()
            if old['id']==38: allowed|={'region_rules','filter_rules'}
            if {k:v for k,v in old.items() if k not in allowed}!={k:v for k,v in new.items() if k not in allowed}:
                raise RuntimeError(f'计划外规则变更{old["id"]}，回滚')
        for old,new in zip(before['t_channel_config'],after['t_channel_config']):
            allowed={'remark','surcharge_rules','customer_quote_config','config_updated_at'} if old['channel_code']=='冻C' else set()
            if {k:v for k,v in old.items() if k not in allowed}!={k:v for k,v in new.items() if k not in allowed}:
                raise RuntimeError('计划外渠道配置变化，回滚')
        for table in ('area_category','area_category_map','sub_district'):
            if before[table]!=after[table]: raise RuntimeError('地区或共享分组变化，回滚')
        print('一致性检查通过：生熟单价、标准派送公式、其他渠道、分组成员和大闸蟹规则未改变。')
    print('事务已提交。')


if __name__=='__main__':
    main()
