-- 来源：最新成本9.30.xlsx「普A」内的“2026中港出货标准”图片。
-- 仅统一现有六条启用规则的基础派送费，不修改运输费、地区附加费或启用状态。
-- 0.2m³且40kg以内为小件100元；大件170元含2m³/300kg。
-- 重量与体积各自计算后取较高费用；小件2米长度限制仍需人工核实。
-- 请在事务内执行，先保存旧 delivery_fee_rules 以便回滚。
UPDATE t_pricing_rule
SET delivery_fee_rules = '[
  {"range":"0-40","prize_type":"KG","prize":100},
  {"range":"40-99999999","prize_type":"KG","base_fees":170,"deduction_value":300,"unit_price":0.3},
  {"range":"0-0.2","prize_type":"CBM","prize":100},
  {"range":"0.2-99999999","prize_type":"CBM","base_fees":170,"deduction_value":2,"unit_price":50}
]'
WHERE channel = '普A' AND status = 1 AND id IN (1,2,3,6,30,46);

SELECT id, category_id, transport_method, delivery_fee_rules
FROM t_pricing_rule WHERE channel = '普A' AND status = 1 ORDER BY id;
