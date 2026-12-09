-- 普B报价表暂无可用标准，暂停自动报价，保留所有规则及价格。
-- status=0：失效；status=1：启用；status=2：原有软删除。
-- 仅失效现有启用规则，不恢复原已删除规则；重复执行无额外影响。
UPDATE t_pricing_rule
SET status = 0
WHERE channel = '普B' AND status = 1;
