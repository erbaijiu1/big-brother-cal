import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from server_mgr.pricing_utils import QuoteRequest
from server_mgr.sales_plan import PlanBook, Rates, SalesPlan, customer_pricing, upgrade_raw


def channel(code, cost):
    return dict(channel=code, rule_id=1, transport_method="陆运", total_price=cost,
                fee_details=[SimpleNamespace(name="unit_price", amount=cost)])


class SalesPlanTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.plan = SalesPlan(
            name="冻品", enabled=True, categories=[1], channels=["A", "B"], preferred="B",
            transport=[dict(upto=100, price=10), dict(upto=500, price=9), dict(price=8.5)],
            delivery=[dict(upto=3, price=120), dict(upto=7, price=250), dict(price=350)],
        )
        self.book = PlanBook(plans=[self.plan])
        self.db = Mock()
        self.db.query.return_value.filter_by.side_effect = lambda channel_code, **kw: Mock(
            first=lambda: SimpleNamespace(receiving_address="PRIVATE " + channel_code))
        self.db.get.return_value = SimpleNamespace(status=1, warehouse_acceptance_policy="AUTO_ACCEPT",
                                                   id=1, name_cn="中西區")
        self.request = QuoteRequest(category_id=1, quantity=3, weight=100, extra_fee_data={"district": 1})
        self.costs = AsyncMock(return_value={"data": [channel("A", 800), channel("B", 900)]})
        districts = {1: "中西區", 2: "灣仔區", 3: "東區", 4: "南區", 9: "觀塘區"}
        for target, value in [
            ("server_mgr.sales_plan.read_book", Mock(return_value=(1, self.book))),
            ("server_mgr.sales_plan.get_pricing_for_web_comm", self.costs),
            ("server_mgr.pricing_utils.get_district_name_by_id",
             lambda did: districts.get(did)),
            ("server_mgr.pricing_utils.get_districts_by_ids",
             lambda ids: [SimpleNamespace(id=i, name_cn=districts[i]) for i in ids if i in districts]),
            ("server_mgr.pricing_utils.get_sub_district_name_by_sub_id",
             lambda sid: "銅鑼灣" if sid == 23 else None),
            ("server_mgr.pricing_utils.get_sub_district_names_by_ids",
             lambda ids: ["銅鑼灣"] if 23 in ids else []),
        ]:
            mocker = patch(target, value)
            mocker.start()
            self.addCleanup(mocker.stop)

    async def test_boundaries_and_private_address(self):
        for weight, boxes, total in [(100, 3, 1220), (101, 4, 1259), (500, 7, 4850), (501, 8, 4708.5)]:
            self.request.weight, self.request.quantity = weight, boxes
            result = await customer_pricing(self.request, self.db)
            self.assertNotIn("PRIVATE", str(result))
            self.assertEqual(result["data"][0]["total_price"], total)
            self.assertEqual(result["data"][0]["channel"], "B")
        self.request.extra_fee_data["same_day"] = True
        row = (await customer_pricing(self.request, self.db, internal=True))["data"][0]
        self.assertEqual(row["sales_address"], "PRIVATE B")
        self.assertEqual(row["total_price"], 4708.5)
        self.assertTrue(self.costs.call_args.args[0].extra_fee_data["is_inner"])

    async def test_inherited_region_price_uses_backup_address(self):
        custom = Rates(transport=self.plan.transport, delivery=self.plan.delivery,
                       regional=[dict(regions=[dict(type="district", id=1)], delivery=[dict(price=150)])],
                       notice="停车实收")
        self.plan.overrides["B"] = custom
        self.costs.return_value = {"data": [channel("B", 1240), channel("A", 1000)]}
        row = (await customer_pricing(self.request, self.db, internal=True))["data"][0]
        self.assertEqual((row["sales_address"], row["total_price"], row["sales_notice"]),
                         ("PRIVATE A", 1250, "停车实收"))
        self.plan.overrides["A"] = Rates(transport=self.plan.transport, delivery=self.plan.delivery, surcharges=[])
        row = (await customer_pricing(self.request, self.db, internal=True))["data"][0]
        self.assertEqual(row["total_price"], 1120)
        # 停用 A 后，销售报价无可用渠道，回退原成本加价兜底并过滤已停用的 A
        self.plan.paused = ["A"]
        fallback = await customer_pricing(self.request, self.db)
        self.assertEqual([r["channel"] for r in fallback["data"]], ["B"])
        self.assertFalse(self.costs.call_args.args[0].extra_fee_data["is_inner"])

    async def test_transport_minimum_before_delivery_and_profit_check(self):
        self.request.extra_fee_data = {"district": 9}
        self.db.get.return_value.id = 9
        self.db.get.return_value.name_cn = "觀塘區"
        self.costs.return_value = {"data": [channel("B", 120)]}
        for weight, transport in [(2, 30), (3, 30), (4, 40)]:
            self.request.weight = weight
            row = (await customer_pricing(self.request, self.db))["data"][0]
            self.assertEqual([fee["amount"] for fee in row["fee_details"]], [transport, 120])
            self.assertEqual(row["total_price"], transport + 120)
        # 取消最低运输费后利润不足，自动回退原有成本加价报价（is_inner=False）
        self.request.weight = 2
        self.plan.min_transport_fee = 0
        fallback = await customer_pricing(self.request, self.db)
        self.assertEqual(fallback["data"][0]["channel"], "B")
        self.assertFalse(self.costs.call_args.args[0].extra_fee_data["is_inner"])

    async def test_kowloon_only_needs_district_when_prices_vary(self):
        self.db.query.return_value.all.return_value = []
        self.request.extra_fee_data = {"district": "九龙"}
        self.plan.overrides["B"] = Rates(
            transport=self.plan.transport, delivery=self.plan.delivery,
            regional=[dict(regions=[dict(type="district", id=9)], delivery=[dict(price=180)])])
        result = await customer_pricing(self.request, self.db, internal=True)
        self.assertEqual(result["missing_fields"], ["行政区"])
        self.assertEqual(result["data"], [])

    async def test_subdistrict_and_custom_area_surcharge(self):
        self.request.extra_fee_data = {"district": 1, "sub_district": 23}
        self.db.get.return_value.district_id = 1
        self.db.get.side_effect = lambda model, key: (
            SimpleNamespace(district_id=1, id=23) if key == 23 else self.db.get.return_value)
        self.plan.overrides["B"] = Rates(
            transport=self.plan.transport, delivery=self.plan.delivery,
            regional=[dict(regions=[dict(type="sub_district", id=23)], delivery=[dict(price=180)])],
            surcharges=[dict(key="special", title="特别派送", type="area", price=50,
                             combine="sum", scope=dict(mode="area_category", ids=[3]))])
        with patch("server_mgr.pricing_utils.get_sub_district_names_by_category_ids",
                   return_value=["銅鑼灣"]):
            result = await customer_pricing(self.request, self.db)
        self.assertEqual(result["data"][0]["total_price"], 1230)

    async def test_channel_scope_and_fallback_when_unconfigured(self):
        # 仅 B 在销售渠道里，利润门槛提高到 400 后 B 利润不足，回退原成本加价兜底
        self.plan.min_profit = 400
        self.plan.channels = ["B"]
        result = await customer_pricing(self.request, self.db)
        self.assertFalse(self.costs.call_args.args[0].extra_fee_data["is_inner"])
        self.assertEqual([r["channel"] for r in result["data"]], ["A", "B"])

        # 未配置任何销售渠道时，直接走原成本加价兜底，不拒绝服务
        self.plan.preferred = ""
        self.plan.channels = []
        self.costs.reset_mock()
        result = await customer_pricing(self.request, self.db)
        self.assertEqual(self.costs.call_count, 1)
        self.assertFalse(self.costs.call_args.args[0].extra_fee_data["is_inner"])
        self.assertEqual([r["channel"] for r in result["data"]], ["A", "B"])

    async def test_show_notice_toggle(self):
        self.plan.show_notice = False
        row = (await customer_pricing(self.request, self.db, internal=True))["data"][0]
        self.assertEqual(row["sales_notice"], "")
        self.assertEqual(row["remark"], "地面交收")

    async def test_missing_boxes_never_triggers_legacy_sale(self):
        self.request.quantity = 0
        result = await customer_pricing(self.request, self.db)
        self.assertEqual(result["missing_fields"], ["箱数"])
        self.costs.assert_not_called()

    async def test_chat_kowloon_estimate_and_explicit_boxes(self):
        self.db.query.return_value.all.return_value = []
        self.request.extra_fee_data = {"district": "九龙"}
        self.costs.return_value = {"data": [channel("B", 100)]}
        for weight, boxes, estimated, total in [(3, 0, 1, 150), (3, 4, 4, 280), (61, 0, 3, 730), (91, 0, 4, 1160)]:
            self.request.weight, self.request.quantity = weight, boxes
            row = (await customer_pricing(self.request, self.db, internal=True))["data"][0]
            self.assertEqual(row["total_price"], total)
            self.assertEqual(self.costs.call_args.args[0].quantity, estimated)
            self.assertEqual(self.request.quantity, boxes)
            self.assertEqual("按每30公斤一箱暂估" in row["remark"], not boxes)
        with patch("server_mgr.sales_plan.config.SALES_ESTIMATED_KG_PER_BOX", 20):
            self.request.weight, self.request.quantity = 61, 0
            row = (await customer_pricing(self.request, self.db, internal=True))["data"][0]
            self.assertEqual(row["total_price"], 860)
            self.assertEqual(self.costs.call_args.args[0].quantity, 4)
            self.assertIn("按每20公斤一箱暂估4箱", row["remark"])
        self.costs.side_effect = [{"data": [channel("B", 100)]}, {"data": [channel("A", 100)]}]
        self.assertFalse((await customer_pricing(self.request, self.db, internal=True))["data"])

    async def test_disabled_or_unmatched_reuses_original_markup(self):
        self.request.extra_fee_data["is_inner"] = True
        for enabled, category in [(True, 2), (False, 1)]:
            self.plan.enabled = enabled
            self.request.category_id = category
            self.assertIs(await customer_pricing(self.request, self.db), self.costs.return_value)
            self.assertFalse(self.costs.call_args.args[0].extra_fee_data["is_inner"])

    async def test_simplified_district_and_subdistrict_matching(self):
        from db.db_models import District, SubDistrict

        sai_kung = SimpleNamespace(id=17, name_cn="西貢區")
        wan_chai = SimpleNamespace(id=2, name_cn="灣仔區")
        causeway = SimpleNamespace(id=23, district_id=2, name_cn="銅鑼灣")
        sub_query = Mock()
        sub_query.filter.return_value = sub_query
        sub_query.limit.return_value.all.return_value = []
        sub_query.all.return_value = [causeway]

        def query_side_effect(model):
            if model is District:
                return Mock(all=Mock(return_value=[wan_chai, sai_kung]))
            if model is SubDistrict:
                return sub_query
            return Mock(filter_by=self.db.query.return_value.filter_by)

        self.db.query.side_effect = query_side_effect
        self.db.get.side_effect = lambda model, key: {
            1: SimpleNamespace(status=1, warehouse_acceptance_policy="AUTO_ACCEPT"),
            17: sai_kung,
            2: wan_chai,
        }.get(key)
        self.costs.return_value = {"data": [channel("B", 100)]}

        # 1. 「新界 + 西贡」和直接「西贡」均可匹配到 西貢區 (17) 并出价
        for extra in [{"district": "新界", "sub_district": "西贡"}, {"district": "西贡"}]:
            self.request = QuoteRequest(category_id=1, quantity=0, weight=3, extra_fee_data=extra)
            result = await customer_pricing(self.request, self.db, internal=True)
            self.assertEqual(result["missing_fields"], [])
            self.assertEqual(result["data"][0]["total_price"], 150)

        # 2. 简体「湾仔 + 铜锣湾」可归一化匹配 銅鑼灣 (23) -> 灣仔區 (2) 并计过海费
        self.request = QuoteRequest(category_id=1, quantity=1, weight=3,
                                    extra_fee_data={"district": "湾仔", "sub_district": "铜锣湾"})
        result = await customer_pricing(self.request, self.db, internal=True)
        self.assertEqual(result["missing_fields"], [])
        self.assertEqual(result["data"][0]["total_price"], 250)

    def test_legacy_upgrade_and_conflicts(self):
        upgraded = upgrade_raw({
            "address": "旧统一地址",
            "plans": [{
                "name": "冻肉", "enabled": True, "categories": [1],
                "transport": [{"upto": None, "price": "10"}],
                "delivery": [{"upto": None, "price": "120"}],
                "crossing_fee": "100", "express_fee": "200",
            }],
        })
        self.assertNotIn("address", upgraded)
        book = PlanBook.model_validate(upgraded)
        self.assertEqual(book.plans[0].surcharges[0].title, "过海费")
        self.assertEqual(book.plans[0].surcharges[0].scope, {"mode": "district", "ids": [1, 2, 3, 4]})

        # 旧简化版附加费升级
        upgraded2 = upgrade_raw({
            "plans": [{
                "name": "冻肉", "enabled": True, "categories": [1],
                "transport": [{"upto": None, "price": "10"}],
                "delivery": [{"upto": None, "price": "120"}],
                "surcharges": [{"name": "偏远费", "amount": 80, "regions": [{"type": "district", "id": 15}]}],
            }],
        })
        book2 = PlanBook.model_validate(upgraded2)
        self.assertEqual(book2.plans[0].surcharges[0].title, "偏远费")
        self.assertEqual(book2.plans[0].surcharges[0].price, 80)

        with self.assertRaises(ValueError):
            PlanBook(plans=[self.plan, self.plan])
        with self.assertRaises(ValueError):
            SalesPlan.model_validate({**self.plan.model_dump(), "paused": ["B"]})
        with self.assertRaises(ValueError):
            SalesPlan.model_validate({**self.plan.model_dump(), "delivery": [{"upto": 1, "price": 10}]})
