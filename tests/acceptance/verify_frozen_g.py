"""G线真实HTTP验收；在报价容器内通过stdin运行本项目脚本。"""
import json
import math
import urllib.request

from sqlalchemy import text
from db.sqlalchemy_define import DatabaseManager
from server_mgr.jwt_helper import create_access_token
from utils.logger_config import logger


def main():
    logger.disabled=True
    token=create_access_token({'sub':'local-acceptance','uid':0})
    base='http://127.0.0.1:8088'
    def quote(category,quantity,district,sub,extra=None):
        body={'category_id':category,'weight':20,'volume':0,
              'extra_fee_data':{'district':district,'sub_district':sub,**(extra or {})}}
        if quantity is not None: body['quantity']=quantity
        req=urllib.request.Request(base+'/cal_price/inner_query/min_pricing',data=json.dumps(body).encode(),
                                   headers={'Content-Type':'application/json','Authorization':'Bearer '+token})
        data=json.load(urllib.request.urlopen(req,timeout=20))
        return [row for row in data['data'] if row['channel']=='冻G']
    with DatabaseManager.get_db_engine().connect() as c:
        port=c.execute(text('SELECT id,district_id FROM sub_district WHERE district_id IN (1,2,3,4) AND id NOT IN (16,29) ORDER BY id')).all()
    checks=0
    for sub,district in port:
        for category in (1,2):
            for quantity in (1,4):
                rows=quote(category,quantity,district,sub)
                assert len(rows)==1,(sub,category,quantity)
                assert rows[0]['total_price']==80+160*math.ceil(quantity/3),(sub,rows)
                checks+=1
    for category in (1,2):
        for quantity in (1,3,4,6,7,10,100):
            rows=quote(category,quantity,9,77)
            assert len(rows)==1 and rows[0]['total_price']==80+90*math.ceil(quantity/3),(category,quantity,rows)
            checks+=1
        for quantity in (None,0,-1):
            assert not quote(category,quantity,9,77),(category,quantity)
        assert not quote(category,0,9,77,{'_quote_quantity':1})
        assert quote(category,7,4,36,{'need_go_upstairs':'1','has_elevator':'1'})[0]['total_price']==560
    # 精确熟海鲜类继承G线熟货渠道，新规则也必须应用正确港岛价。
    with DatabaseManager.get_db_engine().connect() as c:
        seafood=c.execute(text("SELECT category_id FROM t_goods_classification WHERE main_category='熟海鲜' AND status=1")).scalar_one()
    assert quote(seafood,4,4,36)[0]['total_price']==400
    req=urllib.request.Request(base+'/cal_price/pricing_mgr/66',headers={'Authorization':'Bearer '+token})
    private=json.load(urllib.request.urlopen(req,timeout=10))
    assert '人民币参考' in private['packaging_requirement']
    assert all(value in private['packaging_requirement'] for value in ('160元','260元','460元'))
    req=urllib.request.Request(base+'/cal_price/pricing_rule/min_pricing',data=json.dumps(
        {'category_id':1,'weight':20,'volume':0,'quantity':1,'extra_fee_data':{'district':4,'sub_district':36}}).encode(),
        headers={'Content-Type':'application/json'})
    public=next(row for row in json.load(urllib.request.urlopen(req,timeout=10))['data'] if row['channel']=='冻G')
    assert '3～5天' in public['remark']
    assert '人民币参考' not in public['remark'] and 'packaging_requirement' not in public
    print('G线实际HTTP验收通过:',checks,'组港岛/普通地区续箱报价；缺失/零/负箱数被拦；4箱以上和有电梯上楼未误挡。')
    print('精确熟海鲜继承、人民币自提内部参考及公开短提示检查通过；未自动计算卡板或自提。')


if __name__=='__main__':
    main()
