-- 虎门成本保留在结构化计价规则中，备注不再重复成本金额或导入标记。
-- 本脚本不改变任何计价金额。部署顺序：虎门对齐脚本、取整脚本、本脚本。
UPDATE t_pricing_rule
SET remark = CASE category_id
    WHEN 9 THEN '普货按重量阶梯计费；木架、入仓及特殊服务需人工确认。'
    WHEN 3 THEN '化妆品；特殊货物及入仓要求需人工确认。'
    WHEN 17 THEN '花草树木按实重与体积重较大者计费；包装及入仓要求需人工确认。'
    WHEN 4 THEN '常温食品；特殊货物及入仓要求需人工确认。'
    WHEN 6 THEN '酒类；保价及入仓要求需人工确认。'
    WHEN 10 THEN '高价值货物；保价及入仓要求需人工确认。'
    WHEN 11 THEN '大米按重量阶梯计费。'
    WHEN 18 THEN '品牌家电；电视木架及特殊服务需人工确认。'
    ELSE remark END,
    packaging_requirement = CASE WHEN category_id = 18
        THEN '电视木架要求及费用需人工确认' ELSE packaging_requirement END
WHERE channel = '虎门B' AND category_id IN (9,3,17,4,6,10,11,18);

UPDATE t_channel_config
SET remark = '电梯上楼、无电梯搬运、入仓、敏感货、电视木架及酒类保价需人工确认；南丫岛实际重量超过30kg不承运。'
WHERE channel_code = '虎门B';
