"""按已确认口径调整普C：普通货物、食品、派送及专用偏远分组。默认仅预览。"""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from sqlalchemy import text
from db.sqlalchemy_define import DatabaseManager


def dump(value):
    return json.dumps(value,ensure_ascii=False,default=str)


def transport_rules(food=False):
    minimum=100 if food else 80
    kg=[{'range':'0-2000','unit_price':1.2},
        {'range':'2000-99999999','unit_price':1}] if food else [
        {'range':'0-99999999','unit_price':.5}]
    return [{**row,'prize_type':'KG','min_fee':minimum} for row in kg]+[
        {'range':'0-99999999','prize_type':'CBM','unit_price':220 if food else 100,'min_fee':minimum}]


def delivery_rules():
    return [
        {'range':'0-500','prize_type':'KG','prize':200},
        {'range':'500-99999999','prize_type':'KG','base_fees':200,'deduction_value':500,'unit_price':.3},
        {'range':'0-3','prize_type':'CBM','prize':200},
        {'range':'3-99999999','prize_type':'CBM','base_fees':200,'deduction_value':3,'unit_price':50},
    ]


def area_groups(subs):
    # 仅复用已核实的现有地名，不将未知别名绑定到相近地点。
    by_name={}
    for row in subs:
        if row['id'] not in (16,29):
            by_name.setdefault(row['name_cn'],[]).append(row)
    def ids(names):
        result=set()
        for name in names.split('、'):
            found=by_name.get(name,[])
            if len(found)!=1:
                raise RuntimeError(f'{name} 地区缺失或不唯一，停止')
            result.add(found[0]['id'])
        return result
    high=ids('淺水灣、清水灣、山頂、半山、赤柱、薄扶林、會展中心')
    islands=ids('迪士尼樂園、東涌、愉景灣、大嶼山、馬灣、長洲、珀麗灣、南丫島、西貢市')
    normal=ids('黃竹坑、香港仔、鴨脷洲、深水灣、將軍澳、元朗、天水圍、石澳、灣仔、屯門、柴灣、上環、中環、馬鞍山、沙頭角、上水、大埔、錦田、八鄉、新田、粉嶺、小欖、青衣、昂船洲')
    normal|={r['id'] for r in subs if r['district_id'] in (1,2,3,4) and r['id'] not in (16,29)}
    return {100:normal-high-islands,300:high,400:islands}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    with DatabaseManager.get_db_engine().begin() as c:
        def query(sql,params=None):
            return [dict(row) for row in c.execute(text(sql),params or {}).mappings()]
        tables=('t_pricing_rule','t_channel_config','district','sub_district','area_category','area_category_map')
        before={t:query(f'SELECT * FROM {t} ORDER BY 1,2 FOR UPDATE') for t in tables}
        rules={r['id']:r for r in before['t_pricing_rule'] if r['channel']=='普C'}
        for rule_id,category in ((13,9),(15,8),(16,4)):
            if rules.get(rule_id,{}).get('category_id')!=category:
                raise RuntimeError(f'普C规则{rule_id}身份变化，停止')
        channels=[r for r in before['t_channel_config'] if r['channel_code']=='普C' and r['delete_flag']==0]
        if len(channels)!=1:
            raise RuntimeError('普C渠道不唯一或已停用，停止')
        # 平洲是否指坪洲、博览中心是否指机场附近设施均未确认；不能漏收偏远费后自动报价。
        manual_filter={'sub_districts_in':['坪洲','赤臘角國際機場']}
        existing_filter=json.loads(channels[0]['filter_rules'] or '{}')
        if existing_filter not in ({},manual_filter):
            raise RuntimeError('普C已有其他过滤条件，请先核对如何合并，停止')
        groups=area_groups(before['sub_district'])
        print('恢复日杂规则13；家具15；食品16最低100元、方价220；运输费保底先于利润；基础派送200元，地区另加100/300/400元取高。')
        print('专用地区分组:',{fee:sorted(members) for fee,members in groups.items()})
        print('不恢复广州规则14；不新增品牌、粉液、入仓、自提、包车的自动报价；未确认地点保留人工核价。')
        if not args.apply:
            return
        backup=Path('/tmp')/f'puc_before_standard_{datetime.now():%Y%m%d_%H%M%S_%f}.json'
        backup.write_text(dump(before),encoding='utf-8')
        print('变更前快照:',backup)
        for rule_id in (13,15,16):
            c.execute(text('''UPDATE t_pricing_rule SET status=1, min_consumption=0,
                unit_price_rules=:transport, delivery_fee_rules=:delivery,
                remark=:remark WHERE id=:id AND channel='普C' '''),
                {'id':rule_id,'transport':dump(transport_rules(food=rule_id==16)),
                 'delivery':dump(delivery_rules()),'remark':'普通派送报价；品牌货及特殊服务须由客服确认。'})
        group_ids={}
        for fee,members in groups.items():
            name=f'普C附加{fee}元地区'
            existing=query('SELECT id FROM area_category WHERE name=:name',{'name':name})
            if existing:
                if len(existing)!=1: raise RuntimeError('普C分组重名，停止')
                group_id=existing[0]['id']
            else:
                group_id=c.execute(text('''INSERT INTO area_category(name,created_at,updated_at)
                    VALUES (:name,UTC_TIMESTAMP(),UTC_TIMESTAMP())'''),{'name':name}).lastrowid
            group_ids[fee]=group_id
            c.execute(text('DELETE FROM area_category_map WHERE category_id=:id'),{'id':group_id})
            for sub in sorted(members):
                c.execute(text('INSERT INTO area_category_map(category_id,sub_district_id) VALUES (:id,:sub)'),{'id':group_id,'sub':sub})
        surcharges=[{'key':'remote','title':'区域附加费','type':'area','price':fee,'combine':'max',
                     'conditions':{},'scope':{'mode':'area_category','ids':[group_ids[fee]]},'resolve':'runtime'}
                    for fee in (100,300,400)]
        config=json.loads(channels[0]['customer_quote_config'] or '{}')
        config['primary_notice']='偏遠及鄉村地區、品牌貨、入倉、自提、上樓等特殊服務及費用，請與客服核對。'
        c.execute(text('''UPDATE t_channel_config SET surcharge_rules=:fees,customer_quote_config=:config,filter_rules=:filters,
            remark=:remark,config_updated_at=NOW() WHERE channel_code='普C' '''),
            {'fees':dump({'surcharges':surcharges}),'config':dump(config),'filters':dump(manual_filter),
             'remark':'普通派送基础费用另加对应区域费用，同一地区取最高档；其他乡村及未确认地名、品牌货、粉末液体、入仓、自提、包车和异常杂费由客服核价。'})
        # 只允许目标规则、渠道及三个专用分组发生变化，不更新任何地区或共享分组。
        after={t:query(f'SELECT * FROM {t} ORDER BY 1,2') for t in tables}
        for table in ('district','sub_district'):
            if after[table]!=before[table]: raise RuntimeError(f'{table}变化，回滚')
        for table,field,value in [('t_pricing_rule','channel','普C'),('t_channel_config','channel_code','普C')]:
            if [r for r in after[table] if r[field]!=value]!=[r for r in before[table] if r[field]!=value]:
                raise RuntimeError(f'其他渠道{table}变化，回滚')
        after_rules={r['id']:r for r in after['t_pricing_rule']}
        for row in before['t_pricing_rule']:
            if row['id'] not in (13,15,16) and after_rules[row['id']]!=row:
                raise RuntimeError('非目标规则变化，回滚')
        allowed=set(group_ids.values())
        for table,key in [('area_category','id'),('area_category_map','category_id')]:
            if [r for r in before[table] if r[key] not in allowed]!=[r for r in after[table] if r[key] not in allowed]:
                raise RuntimeError('共享地区分组变化，回滚')
        if len(after['t_pricing_rule'])!=len(before['t_pricing_rule']): raise RuntimeError('规则数量变化，回滚')
        print('一致性检查通过，其他渠道、地区及共享分组未改。')
    print('事务已提交。')


if __name__=='__main__':
    main()
