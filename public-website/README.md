# 大哥物流官网（本地验收）

2026-12-18：聊天、自助报价的 WhatsApp 预填消息增加「報價渠道」，来自同一报价方案的 `route_codes`。多件按顺序列出，缺失时按报价编号核对。渠道短码由 AI 服务 `web_handoff_service.py` 的公开清单控制，新增渠道须同步审核；上线时先更新 AI 服务，再更新官网。

本地启动：

```bash
docker compose -f docker-compose.local.yml up -d
```

访问地址：

- 官网首页：<http://localhost:4174/>
- 隐私政策：<http://localhost:4174/logistics/privacy/>
- 服务条款：<http://localhost:4174/logistics/terms/>
- 数据删除：<http://localhost:4174/logistics/data-deletion/>
- 中港物流：<http://localhost:4174/logistics/>
- 深圳到香港貨運：<http://localhost:4174/logistics/shenzhen-hong-kong-freight/>
- 食品運輸：<http://localhost:4174/logistics/food-transport-hong-kong/>
- 中港冷鏈：<http://localhost:4174/logistics/china-hong-kong-cold-chain/>
- 內地包裹集運：<http://localhost:4174/logistics/mainland-hong-kong-parcel-consolidation/>
- 中港貨運指南：<http://localhost:4174/logistics/guides/>
- 網購食品冷鏈集運：<http://localhost:4174/logistics/online-food-cold-chain-hong-kong/>
- 網購寄倉及付款流程：<http://localhost:4174/logistics/online-shopping-shipping-to-hong-kong/>
- 食品寄件清單：<http://localhost:4174/logistics/food-shipping-guide-hong-kong/>

本地 Nginx 只代理官网所需的分类、公开地区和报价接口，其他计费管理接口返回 404。
官网与 `localhost/cal_static` 管理端互不覆盖。
`/logistics/` 使用真实静态页面；不存在的页面返回 404。更新 Nginx 配置后需重新创建本地容器，以重新挂载配置文件。

## 搜索与 AI 搜索维护

服务页以可直接抓取的 HTML 提供问题与答案、业务主体、联系入口及面包屑；食品相关内容链接香港食物安全中心。更新价格、承运范围、冷链设备、时效或案例时应先核实事实，同步修改页面上的内容更新日期，不要添加未经证实的服务承诺。

新增公开静态页面时，填写指向自身正式地址的 canonical，发布前从仓库根目录运行 `python3 scripts/generate_website_sitemap.py` 自动更新站点地图；不应收录的页面可使用 `noindex` 或不设置自指 canonical。`python3 scripts/generate_website_sitemap.py --check` 可检查地图是否过期。robots.txt 不是访问控制，敏感内容必须由服务端限制访问。

百度统计在 `www.dagehk.com` 的 HTTPS 页面直接加载，不受首页 Google Ads 广告设置控制；本地环境不加载。发布时需同时更新实际 Nginx CSP，并验证百度统计后台是否收到数据。

## 统计事件扩展

业务脚本统一使用 `window.logisticsAnalytics.trackEvent(name, details)`，事件及各平台映射集中在 `assets/analytics.js`。目前支持 `quote_success`、`ai_quote_success`、`whatsapp_click`、`phone_click` 和 `chat_start`；百度浏览量由基础统计脚本记录，不额外发送页面浏览事件。成功报价和聊天开始会去重，WhatsApp/电话是点击事件，不代表客户已发送消息或成交。

成功报价时，百度另接收 `quote / reference` 事件，其标签是后台生成的 `QUO-` 报价编号，用于关联后台记录；若本次响应没有编号，则只发送常规成功事件。百度对事件类别、动作及标签的多样性有限制，唯一报价编号不断增加时可能导致事件被丢弃，需要在百度后台监测并评估自有 API 等替代方式。Google Ads 保持原转化数据，不接收此编号。

新增事件需在公共文件中明确命名和验证，按需要单独接入其他平台；当前 GA4 和自有 API 均未接入。不要将客户资料、聊天内容、订单号或任意输入作为统计参数发送。百度仅在生产域名发送；Google Ads 在生产域名默认启用，访客可以在首页广告设置中关闭。新增平台时应明确其运行条件并更新隐私说明。

正式发布后，在 Google Search Console 验证站点、提交 `https://www.dagehk.com/sitemap.xml`，检查各服务页的索引状态，并按页面及香港地区跟踪搜索查询、展示和点击。可定期用实际客户问题检查 AI 搜索中的呈现；索引、引用和排名不能保证。

停止：

```bash
docker compose -f docker-compose.local.yml down
```
