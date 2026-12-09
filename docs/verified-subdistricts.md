# 已核实地区增量补充

2026-12-09：仅新增以下四个子地区。沿用数据库现有行政区ID，不重建行政区或子地区，不修改旧ID、价格、共享区域分组和偏远标志。新增记录采用默认非偏远标志，不代表已核实所有渠道的覆盖范围。

| 中文 | 英文 | 所属行政区 |
| --- | --- | --- |
| 小欖 | Siu Lam | 屯門區 / Tuen Mun |
| 錦繡花園 | Fairview Park | 元朗區 / Yuen Long |
| 康樂園 | Hong Lok Yuen | 大埔區 / Tai Po |
| 小瀝源 | Siu Lek Yuen | 沙田區 / Sha Tin |

来源：[小欖社署服务范围](https://www.swd.gov.hk/storage/asset/section/643/sc/TM%28E%29IFSC_Service%20Boundary%20%28Oct%202024%29.pdf)、[錦繡花園差饷物业估价署名录](https://www.rvd.gov.hk/doc/tc/nt_201504.pdf)、[康樂園大埔屋苑名录](https://www.wastereduction.gov.hk/sites/default/files/resources_centre/ccrp_bldg_TP.pdf)、[小瀝源社署服务范围](https://www.swd.gov.hk/storage/asset/section/1208/en/STNFU_Jul_2025.pdf)。

## 执行

在目标报价服务容器的 `/app` 目录执行：

```sh
python tool/add_verified_subdistricts.py
python tool/add_verified_subdistricts.py --apply
```

第一次命令只预览。写入前保存 `/tmp/subdistricts_before_add_*.json` 快照；应将快照留存于持久目录。新增及一致性检查在同一事务内完成，发现名称、归属冲突立即终止。重复执行会跳过完全一致的记录。地区目录动态读取，无需重建前端或重启服务；已打开页面需刷新。

不要通过 `PUT /cal_price/districts/{id}` 批量保存这次补充：该旧接口会删除重建子地区。使用本增量脚本，不删除任何旧记录。

普A采用已确认的普通地区派送规则；不额外加入偏远分组。新增记录对所有渠道可见，其他渠道的默认匹配结果仍需按业务覆盖核对，不应由此推定渠道承运范围。

## 暂缓项

- 大榄：与现有「大欖湧 / Tai Lam Chung」的渠道派送范围关系待确认。
- 飞鹅山：具体地址、行政区及渠道派送范围待确认。
- 沙田西沙路：具体道路段待确认。
- 孔岭河霸村：准确地名及是否为多个地点待确认，不能直接关联「河背村」。

## 已核实重复项的合并

炮台山／炮臺山是同一东区地名 Fortress Hill，香港官方亦使用「炮台山」，不能仅凭「台」字认定为简体错误。系统统一显示现有正式记录「炮臺山」ID19。石澳 Shek O 属南区，原湾仔区ID16为错误归属，统一使用南区ID36。

依据：[选举事务处炮台山资料](https://www.elections.gov.hk/dc2019/pdf/polling/C1701_2019_M1.pdf)、[社署炮臺山／Fortress Hill资料](https://www.swd.gov.hk/storage/asset/section/270/tc/List%20of%20Participating%20Pre-primary%20Institutions_TC_as%20at%2023_9_2025.pdf)、[政府统计处南区石澳资料](https://www.census2021.gov.hk/doc/pub/21c-technical-report.pdf)。

在目标服务容器内先预览并执行：

```sh
python tool/merge_verified_subdistricts.py
python tool/merge_verified_subdistricts.py --apply
```

脚本校验旧ID与正式ID身份，保存 `/tmp/subdistricts_before_merge_*.json` 快照，事务内将活动分组关联29→19、16→36，按字段语义检查区域规则和渠道配置引用，绝不全局替换数字。当前本地规则JSON没有直接引用这两个旧ID，实际迁移只有分组关联。历史配置快照不改写。

旧地区行不删除、保留原值，明确仅作为历史别名；不把名称和归属更新成同一组合，以免与数据库地区名称唯一约束冲突。地区列表仅展示正式记录；所有旧ID查询及报价均转为正式记录，旧石澳携带的湾仔行政区也同步修正。`utils/sub_district_compat.py` 的兼容映射依赖本次已核实ID，生产执行脚本身份检查成功后再重启报价服务加载代码，不可在不同地区ID的数据集上直接启用。

本次不重建前端。应用后重启报价服务加载兼容代码，刷新页面后地区下拉框各显示一条。整区保存接口已禁止携带子地区做删除重建，返回409并提示逐条维护；只修改行政区名称时保留全部子地区及ID。子地区使用原有逐条新增、编辑接口，旧ID编辑会转到正式记录。

## 本地验证记录

- 活动关联：偏遠地區(1)保留石澳36，香港島(7)保留炮臺山19，普A香港岛(8)保留19/36，普A离岛及偏远地区(10)保留36；旧16/29不再出现在活动分组。
- 148个原始地区 × 50条启用规则 × 两组货物，共14,800组报价/过滤结果对比：除旧16/29外全部不变；两个旧ID与对应正式ID结果完全一致。旧入口原有30组差异已统一，并非调整单价。
- 重启后的实际HTTP验证：目录146个可选地区，炮臺山及石澳各一项；此前新增145–148仍在；旧ID查询及公开对客报价与正式ID一致。
- 地区迁移、兼容、防止整区删除，以及普A/虎门相关测试通过。历史 `test_pricing_utils_rule_matching.py` 有2个断言失败及2个错误，用HEAD代码复核存在同样结果（字符串地区ID和虚构SUB_*测试值与现有整数ID逻辑不一致），未在本次修改。
- 静态旧目录 `utils/area_conf.py` 与已弃用的 `src/common/hk_districts.json` 不用于当前API，不应重新导入覆盖真实数据库；本次不重建这些静态列表，以免改变初始化顺序与历史ID。
