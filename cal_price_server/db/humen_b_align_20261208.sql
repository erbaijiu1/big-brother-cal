-- 虎门B按已确认口径统一；请在一个事务内执行并检查结果。
-- 保留已有KG规则，移除花草专用CBM规则，复用通用200kg/m³换算。
-- 限定旧规则形态，避免覆盖后来新增或调整的计价规则。
UPDATE t_pricing_rule
SET unit_price_rules = JSON_REMOVE(unit_price_rules, '$[1]'),
    remark = REPLACE(remark, '体积重按长宽高/6000', '体积重按每立方米200kg')
WHERE channel = '虎门B' AND category_id = 17 AND status = 1
  AND JSON_LENGTH(unit_price_rules) = 2
  AND JSON_UNQUOTE(JSON_EXTRACT(unit_price_rules, '$[0].prize_type')) = 'KG'
  AND JSON_UNQUOTE(JSON_EXTRACT(unit_price_rules, '$[1].prize_type')) = 'CBM'
  AND JSON_EXTRACT(unit_price_rules, '$[1].unit_price') = 2500;

-- 仅补本表能确认的八项品类，冷冻生肉的额外规则暂不调整。
UPDATE t_pricing_rule
SET delivery_time = '当天17:00前送到渠道，参考时效1—2天'
WHERE channel = '虎门B' AND status = 1
  AND category_id IN (9, 3, 17, 4, 6, 10, 11, 18)
  AND (delivery_time IS NULL OR delivery_time = '');

-- 对客时效读取渠道展示配置，保留配置内的其他字段。
UPDATE t_channel_config
SET customer_quote_config = JSON_SET(
        COALESCE(NULLIF(customer_quote_config, ''), '{}'),
        '$.cutoff_text', '当天17:00前送到渠道',
        '$.eta_text', '参考时效1—2天，以实际安排为准'
    ),
    remark = REPLACE(remark, '南丫岛仅收30kg内，改为人工审核', '南丫岛实际重量超过30kg已自动过滤')
WHERE channel_code = '虎门B';

SELECT id, category_id, unit_price_rules, delivery_time, remark
FROM t_pricing_rule WHERE channel = '虎门B' AND status = 1;
SELECT channel_code, customer_quote_config, filter_rules, remark
FROM t_channel_config WHERE channel_code = '虎门B';
