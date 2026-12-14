# 深圳市大哥物流有限公司官网生产部署说明

本文档供线上服务器上的 Codex 或运维人员执行。部署前先检查服务器现状并备份，
不要直接覆盖未知的线上配置。

## 1. 部署目标

- 主站地址：`https://www.yjhcai.cn/`
- `https://yjhcai.cn/` 永久跳转到 `https://www.yjhcai.cn/`
- 官网首页直接部署在域名根路径 `/`
- 不部署到 `/quote/`、`/cal_static/` 等子路径
- 官网无需登录，公开展示企业资料、物流业务、联系方式、报价、隐私政策和服务条款
- 原管理端是独立系统，不得用管理端静态包覆盖官网首页

官网源文件位于 `public-website/`。这是可直接发布的静态站点，**不需要执行 npm build**。
旧的 `uniapp-cal-price/dist/...` 不是本次官网发布物。

## 2. 发布目录

建议线上目录：

```text
/var/www/yjhcai.cn/
├── index.html
├── assets/
├── privacy/
├── terms/
├── data-deletion/
├── robots.txt
└── sitemap.xml
```

从仓库同步 `public-website/` 的站点文件，排除仅供本地测试的文件：

```bash
python3 scripts/generate_website_sitemap.py
sudo mkdir -p /var/www/yjhcai.cn
sudo rsync -av --delete \
  --exclude docker-compose.local.yml \
  --exclude nginx.local.conf \
  --exclude README.md \
  public-website/ /var/www/yjhcai.cn/
```

执行 `--delete` 前，必须确认目标路径精确为 `/var/www/yjhcai.cn/`，并已备份旧站点。

## 3. 后端要求

官网采用同域接口，不在前端写死服务器 IP：

- `POST /cal_price/classify/classify_list`：读取货物分类
- `GET /cal_price/public/districts`：读取公开地区列表
- `POST /cal_price/pricing_rule/min_pricing`：计算报价

本次代码新增了 `cal_price_server/api/public_quote_api.py`，并在
`cal_price_server/main.py` 注册公开地区接口。线上拉取新代码后，需要按现有部署方式重建或
重启 `cal_price_server`，确保新路由生效。

不要取消旧管理接口 `/cal_price/districts/` 的登录校验；官网只使用新的只读接口
`/cal_price/public/districts`。

后端位于宿主机时，Nginx upstream 通常使用 `127.0.0.1:8088`。如果 Nginx 和后端都在
Docker 中，需让两者加入同一网络，并将 upstream 改为 `cal_price_server:8088`。

## 4. Nginx 与 HTTPS

生产模板：`deploy/nginx/yjhcai.cn.conf.example`

执行前确认：

1. `yjhcai.cn` 和 `www.yjhcai.cn` 的 DNS 已指向当前服务器。
2. 静态目录确实是 `/var/www/yjhcai.cn/`。
3. 后端 upstream 地址能从 Nginx 所在环境访问。
4. HTTPS 证书覆盖 `yjhcai.cn` 和 `www.yjhcai.cn`。
5. 服务器已有其他站点时，不覆盖其配置文件。

可将模板复制成独立站点配置，再按服务器发行版启用：

```bash
sudo cp deploy/nginx/yjhcai.cn.conf.example /etc/nginx/conf.d/yjhcai.cn.conf
sudo nginx -t
sudo systemctl reload nginx
```

如果尚无证书，可先保留仅用于 ACME 验证的 HTTP 配置，再按服务器现有证书方案申请。
使用 Certbot 时可参考：

```bash
sudo certbot certonly --webroot -w /var/www/certbot \
  -d yjhcai.cn -d www.yjhcai.cn
```

证书路径与模板不一致时，以服务器实际路径为准。不得在证书未生成时直接启用 443 配置。

## 5. 上线验证

先检查配置并重新加载：

```bash
sudo nginx -t
sudo systemctl reload nginx
```

再执行接口和页面冒烟测试：

```bash
curl -I http://yjhcai.cn/
curl -I https://yjhcai.cn/
curl -I https://www.yjhcai.cn/
curl -I https://www.yjhcai.cn/logistics/privacy/
curl -fsS https://www.yjhcai.cn/cal_price/public/districts
curl -fsS -X POST https://www.yjhcai.cn/cal_price/classify/classify_list \
  -H 'Content-Type: application/json' -d '{}'
```

浏览器还需人工确认：

- 访问 `/` 直接看到官网首页，无需登录
- 公司名称、地址、电话、WhatsApp、邮箱和统一社会信用代码正确
- 分类和地区下拉框能加载，并能完成一次实际报价
- `/logistics/privacy/`、`/logistics/terms/`、`/logistics/data-deletion/` 均能访问；旧地址返回 301 跳转
- 手机端布局正常，电话、WhatsApp、邮箱和二维码可用
- `yjhcai.cn` 能跳转到 `www.yjhcai.cn`
- 未列入白名单的 `/cal_price/` 管理接口不能经官网域名访问

## 6. 安全边界

官网域名只反向代理上述三个报价接口，其他 `/cal_price/` 请求统一返回 404。
管理端建议使用独立域名并增加登录、VPN 或 IP 白名单，不要挂在公开官网首页下。

## 7. 回滚

部署前保存：

- 原网站目录备份
- 原 Nginx 站点配置备份
- 当前运行的后端镜像或版本号

如页面或接口验证失败，恢复旧静态目录和旧 Nginx 配置，执行 `nginx -t` 成功后再 reload，
并按原版本恢复后端。不要在验证失败时继续修改 DNS。

## 8. Google Ads 转化追踪（V1.1）

本版本只发布官网静态资源和更新生产站点 CSP，无后端数据库或计价接口改动。确认实际线上 Nginx 配置后合并模板变更，不直接覆盖其他站点。跟踪仅在 `https://www.yjhcai.cn/` 主机且用户主动允许广告衡量后启用。转换目标为“用户主动发送报价请求”；现有表单校验成功、接口返回 code=200 且存在正金额报价后触发，不是每次按钮点击，也不是成交。相同请求在页面内去重；Google Ads 统计方式另设为仅一次（每次广告互动）。

- Google tag ID: `AW-18608144715`
- Conversion Label: `_zPtCPrnwsMdEMuCh61F`（部署前与后台复制值核对）
- [Google 官方 CSP 指南](https://developers.google.com/tag-platform/security/guides/csp#google_ads)：模板允许基本 Ads 域名及香港域名；若实际区域出现其他 Google 域名被拦截，先核实官方清单再补充，不放开所有域名，不加入 unsafe-eval 或 script unsafe-inline。
- 本地执行 `node --test tests/google_ads_tracking.test.cjs`（Node.js 18+）。测试位于官网发布目录之外，不应同步至公网。
- 保持广告暂停。部署前 `nginx -t`，部署后检查首页 `curl -I` 返回 CSP（包括重定向后的最终页面），确认未重复安装 Tag；新浏览器默认加载 Google tag，在广告设置中关闭后验证报价正常且不再加载 Google tag。重新开启并使用 [Tag Assistant](https://tagassistant.google.com/) 连接官网，成功报价应出现正确 conversion 事件，空报价/失败/重复相同提交不触发新事件。检查关闭设置和隐私链接。测试不会证明真实广告归因；真实点击归因需正式投放后确认。
- 保留广告点击参数（如 gclid、gbraid、wbraid），不要在跳转中丢弃查询字符串；不自行上传客户资料。Google Tag 自动处理支持的点击参数。若实际域名变化，需修改 tracking.js 的主机白名单并重新验收。
- 正式投放前确认结算、广告系列转化目标仅选本次有效报价操作，并核实隐私政策及广告衡量同意机制符合实际适用要求。不要为了测试点击自己的真实广告。

## 9. 官网 AI 对话 V1.2

依赖 logistics_ai_agent 的 feature/web-chat-v1.2 分支，先部署 AI 服务。保留现有报价后端和表单。
在 AI 服务 env 设置 WEB_CHAT_ENABLED=true、WEB_CHAT_SERVICE_TOKEN=随机长密钥、WEB_CHAT_MAX_MESSAGES=40；线上 Nginx 私有文件 /etc/nginx/private/logistics-web-chat-token.conf 内容为 proxy_set_header X-Web-Service-Token "同一个密钥"; ，限制读取权限，不提交仓库。Nginx 宿主机 upstream 默认 127.0.0.1:8010，容器部署按实际网络改为 logistics-ai-agent:8000。不要公网开放 AI 服务端口。将新增限流 zone 放在 http 上下文，避免重复定义。先 nginx -t 再 reload。若 AI 未就绪，保留现有官网版本或仅发布静态页（AI 会提示失败，不影响表单）。
测试：两浏览器独立会话、连续追问、刷新恢复、报价成功/无匹配、人工确认、AI 超时、限流、错误令牌、现有表单、Google Tag Assistant。AI 报价成功由后端持久化的 SUCCESS 正金额报价 ID 驱动；恢复历史不补报转化。官网仅开放两个 WEB POST 接口，不开放后台接口。关闭标签页或新对话不删除服务端历史。发布前确认模型供应商及隐私告知、日志保留和全局费用限额。广告继续暂停。


## V1.3 WhatsApp 人工承接
部署按宿主 `local_dev_env/readme.txt` 核对 Compose include、web 网络及 Nginx 加载位置。在已有生产库确认表齐全后设置 `AUTO_CREATE_TABLES=false`。先执行 `docker compose config --quiet`，再定向更新 AI 服务。内部客服入口和令牌配置见 AI 仓库 `docs/web-chat-v1.3.md`。保留旧官网静态目录及站点配置，便于成套回滚。
先更新 AI 后端到 feature/web-chat-v1.2 的 V1.3 提交，再同步官网静态资源。实际生产 Nginx 保持现有 upstream、证书及 Docker 网络，仅新增模板中的 self-quote 精确 POST location；不要整体覆盖生产配置。旧 /message、/history 继续使用现有网关 token。公开站禁止代理 web-handoff-staff。
- 官网使用既有 WhatsApp 商务号码 8614739720184；请实机核实号码、手机/桌面跳转、预填信息与发送。跳转不代表发送成功。
- AI 报价历史含结构化报价编号及方案；自助报价改由 AI 后端调用真实计价服务保存快照。拒收/无报价时仅提供人工联系入口，不回退绕过行业规则。
- 匿名 AI 会话在浏览器 localStorage 保留30天（闲置到期），新对话清除本地凭证，不删除服务器记录；不同浏览器不能恢复。
- Google Ads 旧成功报价事件保持。新增 consent-gated ai_chat_start、whatsapp_click；要在 Ads 中创建独立次要转化动作，并把对应 label 填入 tracking.js 的 WHATSAPP_CONVERSION_LABEL 后才会发送该 Ads conversion。禁止用旧报价 label 冒充点击。未确认实际消息/发货前不算成交。
- 验收：AI 和自助报价正确、预填客户/报价编号和方案、拒绝跟踪不影响功能、不同会话数据隔离、实际收到消息后才在内部关联客户。后端部署及内部 staff token 见 logistics_ai_agent/docs/web-chat-v1.3.md。

本地测试 public-website/nginx.local.conf 同步了 self-quote 路由。内部客服工作台路径 /logistics_ai_agent/api/web-handoff-staff/console，仅通过内部网络访问；需独立 WEB_HANDOFF_STAFF_TOKEN。实际线上已有 Nginx 路由必须手工更新并 nginx -t 验证。
