-- 先部署支持 kg_gt 的 pricing_utils.py，再执行本脚本。
-- 仅限制虎门B：南丫岛实际重量超过30kg时不提供该渠道报价。
-- 只更新空配置；若未更新且现有配置不同，请人工合并，避免覆盖其他限制。
UPDATE t_channel_config
SET filter_rules = '{"sub_districts_in":["南丫岛","南丫島"],"kg_gt":30}'
WHERE channel_code = '虎门B'
  AND (filter_rules IS NULL OR TRIM(filter_rules) IN ('', '{}'));

SELECT channel_code, filter_rules FROM t_channel_config WHERE channel_code = '虎门B';
