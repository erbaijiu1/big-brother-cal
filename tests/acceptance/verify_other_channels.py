"""只读报价回归。脚本在项目内，基线写入Git忽略的tool/output/acceptance目录。

容器内执行示例（从项目根目录将本文件通过stdin传入）：
python - --mode before --exclude-channel 冻Q --baseline /app/tool/output/acceptance/frozen_q/baseline.json
变更后以相同参数将mode改为after。PYTHONPATH须包含报价后端目录。
"""
import argparse
import json
from pathlib import Path

from sqlalchemy import text
from db.sqlalchemy_define import DatabaseManager,get_session_factory
from db.db_models import PricingRule
from server_mgr.pricing_utils import calculate_total_price,check_if_channel_rule_filter
from utils.logger_config import logger


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',choices=('before','after'),required=True)
    parser.add_argument('--exclude-channel',required=True)
    parser.add_argument('--baseline',type=Path,required=True)
    args=parser.parse_args()
    logger.disabled=True
    with DatabaseManager.get_db_engine().connect() as c:
        subs=c.execute(text('SELECT id,district_id FROM sub_district WHERE id NOT IN (16,29) ORDER BY id')).all()
    with get_session_factory()() as s:
        rules=s.query(PricingRule).filter(PricingRule.status==1,PricingRule.channel!=args.exclude_channel).all()
        results={}
        for sub,parent in subs:
            for weight,volume in [(20,.1),(100,1)]:
                for rule in rules:
                    ctx={'district':parent,'sub_district':sub,'is_inner':True}
                    total,_,fees=calculate_total_price(rule,weight,volume,1,ctx)
                    results[f'{sub}/{weight}/{rule.id}']=[check_if_channel_rule_filter(rule,ctx,weight,volume,1),total,
                                                        [[f.name,f.amount] for f in fees]]
    current={'exclude_channel':args.exclude_channel,'results':results}
    if args.mode=='before':
        args.baseline.parent.mkdir(parents=True,exist_ok=True)
        args.baseline.write_text(json.dumps(current,ensure_ascii=False),encoding='utf-8')
        print('已保存其他渠道基线:',len(results),'组；路径:',args.baseline)
    else:
        before=json.loads(args.baseline.read_text(encoding='utf-8'))
        if before['exclude_channel']!=args.exclude_channel:
            raise RuntimeError('基线排除渠道不一致')
        changed=[key for key in set(results)|set(before['results']) if results.get(key)!=before['results'].get(key)]
        if changed: raise RuntimeError(f'报价/过滤结果变化:{changed[:10]}')
        print('其他渠道回归通过:',len(results),'组全部不变')


if __name__=='__main__':
    main()
