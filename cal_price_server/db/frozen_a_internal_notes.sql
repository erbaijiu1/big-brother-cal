-- 冻A：水果继续统一25元/箱；仅整理内部信息，不改计价JSON、状态或地区规则。
-- 规则备注/包装要求供已登录后台查看，公开报价不返回这些字段。
-- 渠道备注可被内部渠道查询接口读取，因此只保留不含价格的通用说明。
UPDATE t_channel_config
SET remark = '偏远、等候、包装和冷藏等费用需人工核价；截单及班次按具体货类确认，大闸蟹另行安排。'
WHERE channel_code = '冻A';

UPDATE t_pricing_rule
SET delivery_time = '中午1点前交货',
    remark = '内部核对：生货中午1点前交货；派送按重量与箱数分别计算后取大，数量单位须确认是箱。偏远及等候附加费10—100元，按地点和实际情况人工核价，未自动计入报价。包装和冷藏等另计，详见包装要求。'
WHERE channel = '冻A' AND id = 49 AND category_id = 1;

UPDATE t_pricing_rule
SET delivery_time = '中午1点前交货',
    remark = '内部核对：熟货中午1点前交货；派送按重量与箱数分别计算后取大，数量单位须确认是箱。偏远及等候附加费10—100元，按地点和实际情况人工核价，未自动计入报价。包装和冷藏等另计，详见包装要求。'
WHERE channel = '冻A' AND id = 50 AND category_id = 2;

UPDATE t_pricing_rule
SET delivery_time = '周一、周三、周五；中午1点前交货',
    remark = '内部核对：青菜按周一、周三、周五批次安排，中午1点前交货；非出货日询价仍可受理，实际批次与渠道确认。运输按箱数分档，派送按重量与箱数取大，数量单位须确认是箱。偏远及等候附加费10—100元人工核价，未自动计入报价。'
WHERE channel = '冻A' AND id = 52 AND category_id = 14;

UPDATE t_pricing_rule
SET delivery_time = '周一、周三、周五；中午1点前交货，具体批次与渠道确认',
    remark = '内部确认：当前无法区分水果小、中、大箱，继续统一25元/箱；不另套青菜50/40/30元的箱数阶梯。表中青菜及水果按周一、周三、周五批次安排，中午1点前交货，具体批次与渠道确认。派送按重量与箱数取大；偏远及等候附加费10—100元人工核价，未自动计入报价。'
WHERE channel = '冻A' AND id = 53 AND category_id = 19;

UPDATE t_pricing_rule
SET packaging_requirement = '内部杂费参考（人工核价，未自动计入报价）：纸箱7元、冰袋0.6元、干冰3.5元；保温袋/气泡袋2元/个；打包费10元；冷藏5元/天/件；蛋托（含海绵及托）9元/个。纸箱、冰袋、干冰及打包费的计费单位、数量和实际使用情况须与渠道核实。'
WHERE channel = '冻A' AND id IN (49,50,52,53);

-- 大闸蟹规则72来自另一张表，保留下午2点交货及原有说明，本脚本不修改。
