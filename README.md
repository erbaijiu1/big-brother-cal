# big-brother-cal

中港物流成本价、计价规则和货物分类管理服务。

## 对客报价

销售报价管理：<http://localhost/cal_static/#/pages/admin/sales_plans/index>，管理员使用。首次启动新版本前在计价服务目录运行 `python -m tool.init_sales_plans`，详见[方案启停和验证](docs/sales-plans.md)。

2026-12-17：基础运费成本的默认加价比例从 30% 调至 45%（`EARN_MONEY_RATIO=0.45`）。最低利润默认仍为 30 元。例如基础运费成本 200 元，加价 90 元，对客基础运费 290 元，派送等费用另计。部署环境显式设置的参数优先。

## 本地管理后台

先确保 `cal_price_server` 已通过统一环境启动：

```bash
cd /Users/hc/Desktop/code/local_dev_env
docker compose up -d cal_price_server
```

管理前端默认使用已经构建好的 H5，由统一环境的 Nginx 直接托管，不需要长期启动 Vite。访问：

- 登录页：<http://localhost/cal_static/#/pages/login/index>
- 管理首页：<http://localhost/cal_static/#/pages/admin/index>
- 计价规则：<http://localhost/cal_static/#/pages/admin/pricing_mgr/index>
- 分类管理：<http://localhost/cal_static/#/pages/admin/classify_mgr/index>
- 渠道管理：<http://localhost/cal_static/#/pages/admin/channel/index>
- 渠道成本计算：<http://localhost/cal_static/#/pages/admin/pricing_cal/index>

前端代码修改后重新构建：

```bash
cd /Users/hc/Desktop/code/toCom/big-brother-cal/uniapp-cal-price
npm run build:h5
```

构建产物位于 `uniapp-cal-price/dist/build/h5`，该目录已挂载到统一 Nginx 的 `/cal_static/`。

如需前端热更新调试，可临时启动 Vite：

```bash
cd /Users/hc/Desktop/code/toCom/big-brother-cal/uniapp-cal-price
npm run dev:h5 -- --host 0.0.0.0
```

成本报价更新后重点检查：

1. 在“计价规则”确认目标渠道和分类的 KG、CBM、派送费及阶梯边界。
2. 在“分类管理”确认分类示例；例如分类 14“蔬菜水果”应包含“芒果”。
3. 前端请求后端地址来自 `.env.h5dev`，本地默认是 `http://localhost:8088`。

管理后台需要使用已有后台账号登录。不要把账号或密码写入 README。
