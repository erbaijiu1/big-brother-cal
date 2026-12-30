# 食品、家乡特产和冷链 SEO 变更记录

2026-12-30，本地验收版。未发布，未提交 GSC，未改 Serpfox。

## 排名基准

数据来自 12 月 30 日 Serpfox 截图，域名 dagehk.com，Google 香港、HK、Mobile。各词刷新时间不同。暂未取得关键词实际排名 URL、搜索量、GSC 曝光和点击。下表分工为内容规划。

| 关键词 | 排名 | 第一轮动作 |
| --- | ---: | --- |
| 食品集運香港 | 6 | 保护标题和正文主线，食品页补多店集运 |
| 急凍食品集運 | 9（降 7） | 保留官方拒收主题，补家人发货入口 |
| 凍品寄香港 | 12 | 冷链页补包装和费用，观察与品牌页的排名分布 |
| 熟食寄香港 | 12 | 食品页增加家乡特产、真空包装和独立询价 |
| 冷鏈集運香港 | 13 | 冷链页补多店交接 |
| 內地食品寄香港 | 18（升 1） | 食品页补发货前核实资料 |
| 凍肉寄香港 | 19（升 8） | 冷链页补来源、文件、冷冻生肉报价 |
| 冷凍食品寄香港 | 21 | 冷链与急冻页互链 |
| 中港冷鏈物流 | 未显示 | 保留现有冷链页定位 |
| 淘寶食品集運香港 | 未显示 | 网购页补分单及卖家交仓 |

13 页的 Title、H1、Canonical、robots 指令前后均相同。仅首页和食品运输页调整 Description 和 OG Description。站点地图只更新修改日期。保留已有现场照片，未使用客户聊天截图，未新增未经确认的案例、价格、时效或无条件承运承诺。涉及受规管食品的内容链接到[香港食物安全中心](https://www.cfs.gov.hk/tc_chi/import/import_ifc.html)。

## 发布后优先检查的 URL

部署 public-website 下的变更文件，包括配套脚本、样式和 sitemap.xml。先核验线上页面与资源，再按需在 GSC 检查以下规范网址并请求重新编入索引。只提交主地址，省略询价参数和页内锚点。

| 页面 | 新增入口或内容 |
| --- | --- |
| [首页](https://www.dagehk.com/) | 食品服务卡到 #homemade，指南到 #frozen-meat 和急冻集运 |
| [食品运输](https://www.dagehk.com/logistics/food-transport-hong-kong/) | #homemade、#food-consolidation、熟食询价、冷冻生肉提示 |
| [冷链物流](https://www.dagehk.com/logistics/china-hong-kong-cold-chain/) | #frozen-meat、#cold-consolidation，链接运费、急冻、特产、商户补货 |
| [急冻集运](https://www.dagehk.com/logistics/frozen-food-consolidation-hong-kong/) | 特产、冻肉和自制饺子问答，调整全页 WhatsApp 模板 |
| [网购食品](https://www.dagehk.com/logistics/online-food-cold-chain-hong-kong/) | #taobao-food，链接冻品和多店集运 |

其余 8 页沿用 /logistics/ 下原路径。业务总览、guides/、food-shipping-guide-hong-kong/、faq/ 引导家人发货。cold-chain-freight-cost-hong-kong/、sams-club-frozen-food-to-hong-kong/ 增加冻肉核实入口。sams-club-xiaohongshu-frozen-food-hong-kong/、b2b-cold-chain-ltl-vs-ftl-hong-kong/ 区分熟食与冻肉资料。

## 验收和复盘

- 已通过 45 项 Node 测试及 4 项静态 SEO 测试。检查了站点地图、236 个含锚点的内部链接、图片路径和 Alt，核对本地 Nginx 主要页面、分类接口和 18 个地区。测试未发送实际消息或生成订单。
- 发布前在手机检查首页卡片、页内导航、WhatsApp 草稿、客服输入框及分类切换。未完成浏览器视觉验收、移动性能实测和线上统计收数验证。
- GA4 沿用现有事件。inquiry_source 为入口类型，包含 food、homemade、cooked、cold、frozen、online、ambient、chilled、meat。它描述用户进入路径，手动改选品类后不能当作实际货类。上线后检查事件参数及报表维度。分别统计 CTA、WhatsApp 点击、聊天开始和报价成功，成交及复购另用业务记录核实。
- 上线日记录 Serpfox 排名 URL 及 GSC 香港移动端前 28 天查询与页面。第 7 天检查索引、跳转、预填和异常波动。第 14 天看排名页切换、点击及询价。第 28 天对比相同时长的曝光、点击、CTR、平均排名及有效询价，重点观察原第 6 和第 9 的两个词。短期单次波动先排查，持续下滑时按页面检查索引、内容和内链变更。
- 若熟食、冻品搜索长期落到不匹配的品牌页，且有真实曝光和咨询，再评估独立专题。暂不更换 URL 或批量改标题。
