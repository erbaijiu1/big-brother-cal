"""冻Q精确货类与普通派送调整；默认预览。需先部署货类继承及人工派送边界代码。"""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from sqlalchemy import text
from db.sqlalchemy_define import DatabaseManager


DELIVERY=[{'range':'0-1','prize_type':'PCS','prize':90},
          {'range':'1-3','prize_type':'PCS','prize':150}]
MANUAL_GUARD={'manual_delivery_guard':{'min_boxes':1,'max_boxes':3,'excluded_district_ids':[1,2,3,4]}}
CATEGORY_SPECS=(
    ('熟海鲜','冷链熟食·烘焙·豆制品','熟制虾、熟制贝肉等熟海鲜；不含烘焙、豆制品或鲜活水产'),
    ('干货食品','常温食品','饼干、面包干等干燥食品；不含液体、湿货'),
)


def dump(value): return json.dumps(value,ensure_ascii=False,default=str)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    with DatabaseManager.get_db_engine().begin() as c:
        def rows(table):
            key='category_id' if table=='t_goods_classification' else 'id'
            return [dict(row) for row in c.execute(text(f'SELECT * FROM {table} ORDER BY {key} FOR UPDATE')).mappings()]
        tables=('t_pricing_rule','t_channel_config','t_goods_classification','area_category','sub_district')
        before={table:rows(table) for table in tables}
        goods=before['t_goods_classification']
        parents={}
        for child,parent,_ in CATEGORY_SPECS:
            found=[row for row in goods if row['main_category']==parent and row['status']==1]
            if len(found)!=1: raise RuntimeError(f'{parent} 原分类不唯一，停止')
            parents[child]=found[0]
        rules={row['id']:row for row in before['t_pricing_rule']}
        for rule_id,category in ((59,1),(60,2),(61,4),(62,15)):
            row=rules.get(rule_id,{})
            existing_child=[g['category_id'] for g in goods if g['main_category']==('熟海鲜' if rule_id==60 else '干货食品')]
            allowed=[category]+(existing_child if rule_id in (60,61) else [])
            if row.get('channel')!='冻Q' or row.get('category_id') not in allowed:
                raise RuntimeError(f'冻Q规则{rule_id}身份变化，停止')
        channels=[row for row in before['t_channel_config'] if row['channel_code']=='冻Q' and row['delete_flag']==0]
        if len(channels)!=1: raise RuntimeError('冻Q渠道不唯一或已失效，停止')
        current_guard=json.loads(channels[0]['filter_rules'] or '{}')
        if current_guard not in ({},MANUAL_GUARD): raise RuntimeError('冻Q已有其他过滤条件，请先核对')
        if json.loads(channels[0]['surcharge_rules'] or '{}') not in ({},{'surcharges':[]}):
            raise RuntimeError('冻Q已有附加费规则，请先核对')
        print('熟海鲜改5元/kg；干货3.5、生货9不变；新增精确货类，不改共享大类；原水生动物规则62设失效。')
        print('仅非港岛普通地面派送1—3箱自动报价；4箱以上、港岛、自提、上楼及信息不足转人工。')
        if not args.apply: return
        output=Path(__file__).resolve().parent/'output'/'acceptance'/'frozen_q'
        output.mkdir(parents=True,exist_ok=True)
        backup=output/f'before_align_{datetime.now():%Y%m%d_%H%M%S_%f}.json'
        backup.write_text(dump(before),encoding='utf-8')
        print('变更前快照（项目内忽略目录）:',backup)
        child_ids={}
        for child,parent_name,examples in CATEGORY_SPECS:
            found=[row for row in goods if row['main_category']==child]
            if found:
                if len(found)!=1 or '冻Q精确货类' not in (found[0]['description'] or ''):
                    raise RuntimeError(f'{child} 已存在不同定义，停止以免覆盖')
                child_ids[child]=found[0]['category_id']
                continue
            parent=parents[child]
            child_ids[child]=c.execute(text('''INSERT INTO t_goods_classification
                (main_category,sub_examples,description,temperature_req,hazard_level,storage_level,
                 status,priority,warehouse_acceptance_policy,acceptance_notice,create_time,last_modified)
                VALUES (:name,:examples,:description,:temperature,:hazard,:storage,1,:priority,
                        'AUTO_ACCEPT',:notice,NOW(),NOW())'''),
                {'name':child,'examples':examples,'description':f'冻Q精确货类；其他渠道复用{parent_name}现有计价，不修改原大类。',
                 'temperature':parent['temperature_req'],'hazard':parent['hazard_level'],'storage':parent['storage_level'],
                 'priority':parent['priority'],'notice':'仅限本货类；包装、数量和具体派送安排需确认。'}).lastrowid
        packaging='内部人工核价：4箱及以上须确认卡板数，首板300元、续板100元；上水自提160元/票，币种及是否替代派送费需与渠道确认；港岛隧道费按当天实际出货核算，约100元仅供参考，不能按每票固定加收；有电梯且易停车方可上楼。上述项目不自动计入普通派送报价。'
        for rule_id,category,rate in [(59,1,9),(60,child_ids['熟海鲜'],5),(61,child_ids['干货食品'],3.5)]:
            note='内部：仅适用明确货类，报价数量须为外包装箱数；普通自动派送限1—3箱，其他服务按包装要求人工核价。'
            if rule_id==60: note+='熟海鲜参考单价已统一处理，不再另加抛货0.5元。'
            c.execute(text('''UPDATE t_pricing_rule SET category_id=:category,status=1,
                unit_price_rules=:transport,delivery_fee_rules=:delivery,filter_rules='[]',region_rules='[]',
                remark=:remark,packaging_requirement=:packaging WHERE id=:id AND channel='冻Q' '''),
                {'category':category,'id':rule_id,'transport':dump([{'range':'0-99999999','prize_type':'KG','unit_price':rate}]),
                 'delivery':dump(DELIVERY),'remark':note,'packaging':packaging})
        c.execute(text('''UPDATE t_pricing_rule SET status=0,remark=:remark,packaging_requirement=:packaging
            WHERE id=62 AND channel='冻Q' '''),
            {'remark':'内部：此规则原关联观赏水生动物，现已失效。活牛蛙/黄鳝参考150元/件，包装单位、承运和派送须人工确认；不用于观赏鱼、虾苗自动报价。',
             'packaging':packaging})
        config=json.loads(channels[0]['customer_quote_config'] or '{}')
        config['primary_notice']='此方案按外包裝箱數核算；四箱或以上、港島派送、自提及上樓等安排，請與客服確認。'
        c.execute(text('''UPDATE t_channel_config SET filter_rules=:guard,customer_quote_config=:config,
            config_updated_at=NOW(),remark=:remark WHERE channel_code='冻Q' '''),
            {'guard':dump(MANUAL_GUARD),'config':dump(config),
             'remark':'普通自动报价按外包装箱数核算；多箱、港岛、自提、上楼及特殊货物请与客服确认。'})
        after={table:rows(table) for table in tables}
        if len(before['t_pricing_rule'])!=len(after['t_pricing_rule']): raise RuntimeError('规则记录数量变化，回滚')
        for old,new in zip(before['t_pricing_rule'],after['t_pricing_rule']):
            if old['channel']!='冻Q' and old!=new: raise RuntimeError('其他渠道规则变化，回滚')
        for old,new in zip(before['t_channel_config'],after['t_channel_config']):
            if old['channel_code']!='冻Q' and old!=new: raise RuntimeError('其他渠道配置变化，回滚')
        after_goods={row['category_id']:row for row in after['t_goods_classification']}
        if any(after_goods[row['category_id']]!=row for row in goods): raise RuntimeError('原共享分类变化，回滚')
        if set(after_goods)-{row['category_id'] for row in goods} != set(child_ids.values())-{row['category_id'] for row in goods}:
            raise RuntimeError('新增货类不符，回滚')
        for table in ('area_category','sub_district'):
            if before[table]!=after[table]: raise RuntimeError('地区数据变化，回滚')
        print('精确分类ID:',child_ids,'；一致性检查通过：原共享分类及其他渠道未修改。')
    print('事务已提交。')


if __name__=='__main__':
    main()
