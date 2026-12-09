"""建立/同步香港島（四行政區）标准自定义区；默认预览，不修改旧组或收费引用。"""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from sqlalchemy import text
from db.sqlalchemy_define import DatabaseManager
from utils.sub_district_compat import LEGACY_SUB_DISTRICTS


GROUP_NAME='香港島'
DISTRICTS=(('中西區','Central and Western'),('灣仔區','Wan Chai'),('東區','Eastern'),('南區','Southern'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    with DatabaseManager.get_db_engine().begin() as c:
        def rows(table):
            return [dict(r) for r in c.execute(text(f'SELECT * FROM {table} ORDER BY 1,2 FOR UPDATE')).mappings()]
        tables=('district','sub_district','area_category','area_category_map','t_pricing_rule','t_channel_config')
        before={table:rows(table) for table in tables}
        district_ids=[]
        for cn,en in DISTRICTS:
            found=[row for row in before['district'] if row['name_cn']==cn and row['name_en']==en]
            if len(found)!=1: raise RuntimeError(f'{cn}/{en}缺失或不唯一，停止')
            district_ids.append(found[0]['id'])
        members={row['id'] for row in before['sub_district']
                 if row['district_id'] in district_ids and row['id'] not in LEGACY_SUB_DISTRICTS}
        if not members: raise RuntimeError('四区没有有效子地区，停止')
        # 合并完成前优先使用独立标准组，避免把旧的部分地点组当成完整组。
        existing=[row for row in before['area_category'] if row['name']=='香港島（四行政區）']
        if not existing:
            existing=[row for row in before['area_category'] if row['name']==GROUP_NAME]
        if len(existing)>1: raise RuntimeError('标准组重名，停止')
        group_id=existing[0]['id'] if existing else None
        old_members={row['sub_district_id'] for row in before['area_category_map'] if row['category_id']==group_id}
        print('固定定义:',DISTRICTS,'；行政区ID:',district_ids)
        print('目标组:',GROUP_NAME,'；现有ID:',group_id,'；有效地点数量:',len(members))
        print('新增成员:',sorted(members-old_members),'；移除本组过期成员:',sorted(old_members-members))
        if not args.apply or (group_id is not None and old_members==members): return
        output=Path(__file__).resolve().parent/'output'/'acceptance'/'hong_kong_island'
        output.mkdir(parents=True,exist_ok=True)
        backup=output/f'before_sync_{datetime.now():%Y%m%d_%H%M%S_%f}.json'
        backup.write_text(json.dumps(before,ensure_ascii=False,default=str),encoding='utf-8')
        if group_id is None:
            group_id=c.execute(text('''INSERT INTO area_category(name,created_at,updated_at)
                VALUES (:name,NOW(),NOW())'''),{'name':GROUP_NAME}).lastrowid
        for sub in members-old_members:
            c.execute(text('INSERT INTO area_category_map(category_id,sub_district_id) VALUES (:id,:sub)'),{'id':group_id,'sub':sub})
        for sub in old_members-members:
            c.execute(text('DELETE FROM area_category_map WHERE category_id=:id AND sub_district_id=:sub'),{'id':group_id,'sub':sub})
        after={table:rows(table) for table in tables}
        for table in ('district','sub_district','t_pricing_rule','t_channel_config'):
            if before[table]!=after[table]: raise RuntimeError(f'{table}计划外变化，回滚')
        for table,key in [('area_category','id'),('area_category_map','category_id')]:
            if [row for row in before[table] if row[key]!=group_id]!=[row for row in after[table] if row[key]!=group_id]:
                raise RuntimeError('其他自定义区变化，回滚')
        actual={row['sub_district_id'] for row in after['area_category_map'] if row['category_id']==group_id}
        if actual!=members: raise RuntimeError('标准组成员不符，回滚')
        print('标准组ID:',group_id,'；旧分组、全部地区及收费配置均未修改。')
        print('快照:',backup)
    print('事务已提交。')


if __name__=='__main__':
    main()
