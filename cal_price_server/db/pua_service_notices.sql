-- 普A内部核价使用详细备注，对客只使用customer_quote_config.primary_notice。
-- 在align_pua_standard.py之后执行；先部署内部/公开备注分层返回的代码。
-- 不修改运输、派送及附加费的计算规则。
UPDATE t_channel_config
SET remark = '小件须同时满足重量不超过40kg、体积不超过0.2m³、长度不超过2米；系统按已知重量和体积估算，长度需人工核实。大件基础派送包含300kg及2m³，超出按规则续费，重量与体积计费取高。排队交仓及杂费、自提登记需单独核实；超长按实际长度核价；上楼需核实电梯、楼层及是否抛货，超长或重货搬运另议。上述特殊服务费用未全部自动计入报价，请客服确认。',
    customer_quote_config = JSON_SET(
        COALESCE(NULLIF(customer_quote_config, ''), '{}'),
        '$.primary_notice', '小件限2米長；交倉、自提、超長、上樓等特殊服務及費用，請與客服核對。'
    )
WHERE channel_code = '普A';
