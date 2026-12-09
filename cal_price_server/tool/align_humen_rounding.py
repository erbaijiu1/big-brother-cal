"""虎门B规则核对：停用冷冻生肉，启用整公斤计费；默认仅预览。"""
import argparse
import json
from datetime import datetime
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text
from db.sqlalchemy_define import DatabaseManager


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='保存快照并更新数据库')
    args = parser.parse_args()
    with DatabaseManager.get_db_engine().begin() as connection:
        rows = connection.execute(text(
            "SELECT * FROM t_pricing_rule WHERE channel=:channel FOR UPDATE"
        ), {'channel': '虎门B'}).mappings().all()
        updates = []
        for row in rows:
            if row['id'] == 45 and row['category_id'] == 1:
                if row['status'] == 1:
                    updates.append((row['id'], {'status': 2}))
                continue
            if row['status'] != 1 or row['category_id'] not in {9, 3, 17, 4, 6, 10, 11, 18}:
                continue
            rules = json.loads(row['unit_price_rules'])
            if not isinstance(rules, list) or not rules:
                raise ValueError(f"规则{row['id']}没有预期的重量规则，停止更新")
            if not all(rule.get('prize_type') == 'KG' for rule in rules):
                raise ValueError(f"规则{row['id']}仍有独立体积价，请先执行虎门统一脚本")
            for rule in rules:
                rule['round_weight_up'] = True
            if row['category_id'] in {9, 18}:
                if len(rules) == 10 and rules[0].get('range') == '0-21.833333' and rules[1].get('range') == '21.833333-40' and rules[1].get('prize') == 155:
                    rules = [{
                        'range': '0-40', 'prize_type': 'KG', 'base_fees': 30,
                        'unit_price': 6, 'deduction_value': 1, 'max_fee': 155,
                        'round_weight_up': True,
                    }, *rules[2:]]
                elif not (rules[0].get('range') == '0-40' and rules[0].get('max_fee') == 155):
                    raise ValueError(f"规则{row['id']}的40kg内阶梯已变化，请先核对")
            if rules != json.loads(row['unit_price_rules']):
                updates.append((row['id'], {'unit_price_rules': json.dumps(rules, ensure_ascii=False)}))
        print(json.dumps({'apply': args.apply, 'updates': updates}, ensure_ascii=False))
        if not args.apply or not updates:
            return
        snapshot = Path('/tmp') / f"humen_before_rounding_{datetime.now():%Y%m%d_%H%M%S_%f}.json"
        snapshot.write_text(json.dumps([dict(row) for row in rows], ensure_ascii=False, default=str))
        print('变更前快照：', snapshot)
        for rule_id, fields in updates:
            assignments = ', '.join(f'{key}=:{key}' for key in fields)
            connection.execute(text(
                f"UPDATE t_pricing_rule SET {assignments} WHERE id=:rule_id AND channel=:channel"
            ), {**fields, 'rule_id': rule_id, 'channel': '虎门B'})


if __name__ == '__main__':
    main()
