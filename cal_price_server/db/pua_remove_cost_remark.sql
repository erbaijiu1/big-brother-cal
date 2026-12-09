-- 清除普A建材/家具规则中重复的成本备注，不修改任何计价字段。
UPDATE t_pricing_rule
SET remark = ''
WHERE id = 1 AND channel = '普A' AND category_id = 8
  AND remark = '最新成本9.30：0.6元/kg或120元/cbm，二者取大';
