"""本地冻Q真实HTTP验收；在报价容器中从stdin运行，源文件保存在项目tests。"""
import json
import urllib.request

from sqlalchemy import text
from db.sqlalchemy_define import DatabaseManager
from server_mgr.jwt_helper import create_access_token
from utils.logger_config import logger


def main():
    logger.disabled=True
    token=create_access_token({'sub':'local-acceptance','uid':0})
    base='http://127.0.0.1:8088'
    def request(path,body,authorization=None):
        headers={'Content-Type':'application/json'}
        if authorization: headers['Authorization']='Bearer '+authorization
        req=urllib.request.Request(base+path,data=json.dumps(body).encode(),headers=headers)
        return json.load(urllib.request.urlopen(req,timeout=20))
    def quotes(category,boxes=1,district=9,sub=77,extra=None,inner=True,weight=20,volume=0):
        path='/cal_price/inner_query/min_pricing' if inner else '/cal_price/pricing_rule/min_pricing'
        body={'category_id':category,'weight':weight,'volume':volume,'quantity':boxes,
              'extra_fee_data':{'district':district,'sub_district':sub,**(extra or {})}}
        return request(path,body,token if inner else None)['data']
    with DatabaseManager.get_db_engine().connect() as c:
        names={r['main_category']:r['category_id'] for r in c.execute(text('SELECT main_category,category_id FROM t_goods_classification')).mappings()}
    children=[(names['熟海鲜'],5,2),(names['干货食品'],3.5,4)]
    public_categories=request('/cal_price/classify/classify_list',{})['data']
    assert all(any(row['category_id']==child[0] for row in public_categories) for child in children)
    checks=0
    for category,rate in [(1,9)]+[(row[0],row[1]) for row in children]:
        for boxes,delivery in [(1,90),(2,150),(3,150)]:
            candidates=quotes(category,boxes)
            found=[row for row in candidates if row['channel']=='冻Q']
            assert len(found)==1,(category,boxes,found)
            row=found[0]
            assert row['total_price']==20*rate+delivery,(category,boxes,row)
            checks+=1
        for boxes in (0,4,100):
            assert not any(row['channel']=='冻Q' for row in quotes(category,boxes)),(category,boxes)
            checks+=1
        for parent,sub in [(1,6),(2,11),(3,19),(4,36)]:
            assert not any(row['channel']=='冻Q' for row in quotes(category,district=parent,sub=sub)),(category,parent)
            checks+=1
        for extra in [{'delivery_type':'self_pickup'},{'service_type':'pickup'},{'self_pickup':True},
                      {'need_go_upstairs':'1'},{'_quote_quantity':1}]:
            boxes=4 if '_quote_quantity' in extra else 1
            assert not any(row['channel']=='冻Q' for row in quotes(category,boxes,extra=extra)),(category,extra)
            checks+=1
        assert not any(row['channel']=='冻Q' for row in quotes(category,weight=0,volume=0))
    for old_category in (2,4,15):
        assert not any(row['channel']=='冻Q' for row in quotes(old_category)),old_category
    for category,rate,parent in children:
        for boxes in (1,3,4):
            parent_rows={row['rule_id']:row for row in quotes(parent,boxes) if row['channel']!='冻Q'}
            child_rows={row['rule_id']:row for row in quotes(category,boxes) if row['channel']!='冻Q'}
            assert parent_rows==child_rows,(category,parent,boxes)
    public=quotes(names['熟海鲜'],inner=False)
    q=next(row for row in public if row['channel']=='冻Q')
    assert q['total_price']>190  # 内部成本20*5+90；对客继续加价。
    assert '四箱或以上' in q['remark']
    assert not any('rule' in fee for fee in q['fee_details'])
    service_verified=False
    from config import CUSTOMER_QUOTE_SERVICE_TOKEN
    if CUSTOMER_QUOTE_SERVICE_TOKEN:
        def customer(category):
            return request('/cal_price/internal/customer-quotes/calculate',
                           {'category_id':category,'weight':20,'volume':0,'quantity':1,
                            'extra_fee_data':{'district':9,'sub_district':77}},CUSTOMER_QUOTE_SERVICE_TOKEN)['data']
        parent=customer(2);child=customer(names['熟海鲜'])
        inherited=next(row for row in child['options'] if row['channel']=='冻A')
        original=next(row for row in parent['options'] if row['channel']=='冻A')
        assert inherited['total_price']==original['total_price']
        assert inherited['customer_price_tiers']==original['customer_price_tiers']
        assert inherited['price_tiers_updated_at']==original['price_tiers_updated_at']
        service_verified=True
    print('实际HTTP通过:',checks,'组自动/人工报价边界；错误货类无冻Q报价；精确类继承其他渠道原报价；公开信息无成本规则。')
    print('服务报价元数据继承验证:',service_verified)
    print('分类ID:',{name:names[name] for name in ('熟海鲜','干货食品')})


if __name__=='__main__':
    main()
