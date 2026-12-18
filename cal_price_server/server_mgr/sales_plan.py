import json
from decimal import Decimal, ROUND_HALF_UP
from math import ceil, isfinite
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import Column, Integer, Text

from db.db_models import Base, ChannelConfig, SubDistrict, District, GoodsClassification
import config
from server_mgr.pricing_utils import calculate_surcharge_with_breakdown_new, get_pricing_for_web_comm, region_matches
from utils.sub_district_compat import normalize_destination


class SalesSettings(Base):
    __tablename__ = "t_sales_plan_settings"
    id = Column(Integer, primary_key=True)
    revision = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)


Amount = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]


class Tier(BaseModel):
    model_config = ConfigDict(extra="forbid")
    upto: int | None = Field(default=None, gt=0)
    price: Amount


class Region(BaseModel):
    type: Literal["district", "sub_district", "area_category"]
    id: int = Field(gt=0)


class RegionalDelivery(BaseModel):
    regions: list[Region] = Field(min_length=1)
    delivery: list[Tier] = Field(min_length=1, max_length=30)


class Surcharge(BaseModel):
    """沿用渠道附加费结构及计算逻辑，金额由销售报价单独维护。"""
    model_config = ConfigDict(extra="allow", str_strip_whitespace=True)
    key: str = Field(default="", max_length=30)
    title: str = Field(min_length=1, max_length=30)
    type: Literal["global", "area"] = "area"
    price: Amount
    combine: Literal["sum", "max", "first"] = "sum"
    conditions: dict | None = None
    scope: dict = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_scope(self):
        if self.type == "area" and (self.scope.get("mode") not in ("district", "sub_district", "area_category")
                                    or not self.scope.get("ids")):
            raise ValueError(f"附加费「{self.title}」请选择适用区域")
        return self


def crossing(amount=100):
    return Surcharge(key="crossing", title="过海费", price=amount, scope={"mode": "district", "ids": [1, 2, 3, 4]})


class Rates(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    transport: list[Tier] = Field(min_length=1, max_length=30)
    delivery: list[Tier] = Field(min_length=1, max_length=30)
    min_transport_fee: Amount = Decimal("30")
    regional: list[RegionalDelivery] = Field(default_factory=list)
    surcharges: list[Surcharge] = Field(default_factory=lambda: [crossing()])
    show_notice: bool = True
    notice: str = Field(default="次日达为基础报价，当日达加急另加200元。如产生停车费，按实际费用收取。", max_length=300)

    @model_validator(mode="after")
    def validate_ranges(self):
        for tiers in [self.transport, self.delivery, *(item.delivery for item in self.regional)]:
            last = 0
            for tier in tiers[:-1]:
                if not tier.upto or tier.upto <= last:
                    raise ValueError("阶梯上限必须递增")
                last = tier.upto
            if tiers[-1].upto is not None:
                raise ValueError("最后一档须不限上限")
        if any(tier.price <= 0 for tier in self.transport):
            raise ValueError("运输单价必须大于零")
        return self


class SalesPlan(Rates):
    name: str = Field(min_length=1, max_length=100)
    enabled: bool = False
    categories: list[int] = Field(min_length=1)
    min_profit: Amount = Decimal("30")
    # 销售渠道清单：只有清单内的渠道按销售价报价；均无法报价时回退原成本加价逻辑。
    channels: list[str] = Field(default_factory=list)
    preferred: str = ""
    # 方案内停用的渠道：销售报价和兜底报价都不使用。
    paused: list[str] = Field(default_factory=list)
    overrides: dict[str, Rates] = Field(default_factory=dict)

    def rates_for(self, code):
        return self.overrides.get(code, self.overrides.get(self.preferred, self))

    def sales_channels(self):
        return [code for code in self.channels if code not in self.paused]

    @model_validator(mode="after")
    def validate_channels(self):
        if self.preferred and self.preferred in self.paused:
            raise ValueError("首选渠道不能停用")
        if self.preferred and self.preferred not in self.channels:
            raise ValueError("首选渠道必须在销售渠道中")
        return self


class PlanBook(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    plans: list[SalesPlan] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def unique_active_categories(self):
        used = set()
        for plan in self.plans:
            if not plan.enabled:
                continue
            if used.intersection(plan.categories):
                raise ValueError("同一分类只能启用一个方案")
            used.update(plan.categories)
        return self

    def match(self, category_id):
        return next((plan for plan in self.plans if plan.enabled and category_id in plan.categories), None)


def legacy_surcharges(fees):
    """把旧版 {name, regions, amount} 转为渠道附加费结构；不同类型区域拆分后按同 key 取最大。"""
    result = []
    for fee in fees:
        if "title" in fee:
            result.append(fee)
            continue
        key = "crossing" if fee["name"] == "过海费" else fee["name"]
        modes = {}
        for region in fee.get("regions", []):
            modes.setdefault(region["type"], []).append(region["id"])
        for mode, ids in modes.items():
            result.append(dict(key=key, title=fee["name"], type="area", price=fee["amount"],
                               combine="max", conditions=None, scope=dict(mode=mode, ids=ids)))
    return result


def upgrade_rates(item):
    if "crossing_fee" in item:
        item["surcharges"] = [crossing(item.pop("crossing_fee")).model_dump(mode="json")]
    if "express_fee" in item:
        amount = Decimal(str(item.pop("express_fee")))
        urgent = f"当日达加急另加{amount:g}元。" if amount else ""
        item["notice"] = f"次日达为基础报价。{urgent}停车费实报实销。"
    if "surcharges" in item:
        item["surcharges"] = legacy_surcharges(item["surcharges"])
    for override in (item.get("overrides") or {}).values():
        upgrade_rates(override)
    return item


def upgrade_raw(raw):
    """兼容旧版存储：统一地址已改为跟随渠道，附加费改为渠道附加费结构。"""
    raw.pop("address", None)
    for item in raw["plans"]:
        upgrade_rates(item)
    return raw


def read_book(db):
    row = db.get(SalesSettings, 1)
    if row is None:
        raise RuntimeError("销售报价配置未初始化")
    return row.revision, PlanBook.model_validate(upgrade_raw(json.loads(row.content)))


def rate(tiers, quantity):
    return next(tier.price for tier in tiers if tier.upto is None or quantity <= tier.upto)


def matches(regions, context):
    # 沿用成本规则的区域匹配逻辑，同一条规则内多个区域取并集。
    return any(region_matches(r.type, [r.id], context["district"], context.get("sub_district"))
               for r in regions)


def sales_fees(rates, weight, boxes, context):
    transport = (Decimal(str(weight)) * rate(rates.transport, weight)).quantize(Decimal("0.01"), ROUND_HALF_UP)
    delivery = next((r.delivery for r in rates.regional if matches(r.regions, context)), rates.delivery)
    fees = [
        ("unit_price", "中港运输费", max(transport, rates.min_transport_fee)),
        ("delivery_fee", "香港派送费", rate(delivery, boxes)),
    ]
    # 附加费沿用渠道附加费的匹配与合并规则（区域、重量体积条件、sum/max/first）。
    rules = [dict(fee.model_dump(mode="json"), key=fee.key or f"sales_{i}")
             for i, fee in enumerate(rates.surcharges) if fee.price]
    ctx = dict(context, weight=weight, volume=context.get("volume") or 0.0)
    for i, hit in enumerate(calculate_surcharge_with_breakdown_new(ctx, rules)):
        key = (hit.rule or {}).get("key")
        fees.append(("crossing" if key == "crossing" else f"surcharge_{i}", hit.cn_name, Decimal(str(hit.amount))))
    return [{"name": key, "cn_name": label, "amount": float(amount)} for key, label, amount in fees]


PLACE_TRAD_TO_SIMP = str.maketrans({
    "區": "区", "灣": "湾", "東": "东", "龍": "龙", "黃": "黄", "門": "门", "觀": "观", "離": "离",
    "島": "岛", "貢": "贡", "環": "环", "堅": "坚", "寶": "宝", "園": "园", "頂": "顶", "營": "营",
    "盤": "盘", "鐘": "钟", "會": "会", "馬": "马", "銅": "铜", "鑼": "锣", "臺": "台", "鰂": "鲗",
    "魚": "鱼", "湧": "涌", "壽": "寿", "淺": "浅", "紅": "红", "鴨": "鸭", "脷": "利", "窩": "窝",
    "長": "长", "啟": "启", "筆": "笔", "頭": "头", "圍": "围", "雲": "云", "崗": "岗", "樂": "乐",
    "橫": "横", "鑽": "钻", "藍": "蓝", "鯉": "鲤", "樹": "树", "麗": "丽", "欖": "榄", "掃": "扫",
    "灘": "滩", "鄉": "乡", "廈": "厦", "橋": "桥", "錦": "锦", "繡": "绣", "烏": "乌", "騰": "腾",
    "嶺": "岭", "聯": "联", "頸": "颈", "篤": "笃", "瀝": "沥", "網": "网", "將": "将", "軍": "军",
    "調": "调", "嶼": "屿", "臘": "腊", "國": "国", "際": "际", "機": "机", "場": "场", "硤": "硖",
})


def normalize_place(name):
    return str(name).strip().translate(PLACE_TRAD_TO_SIMP)


def district_for(db, value):
    if str(value).isdigit():
        return db.get(District, int(value))
    target = normalize_place(value).removesuffix("区")
    return next((row for row in db.query(District).all()
                 if normalize_place(row.name_cn).removesuffix("区") == target), None)


KOWLOON_IDS = (5, 6, 7, 8, 9)


async def covered_costs(data, extra, boxes, district_ids):
    """区域预报价只保留各区均可用的线路，按最高成本检查利润。"""
    common = None
    for district_id in district_ids:
        context = dict(extra, district=district_id, is_inner=True)
        costs = await get_pricing_for_web_comm(data.model_copy(update={
            "quantity": boxes, "extra_fee_data": context,
        }))
        current = {(row["channel"], row["rule_id"]): row for row in costs["data"]
                   if any(f.name == "unit_price" and f.amount > 0 for f in row["fee_details"])}
        if common is None:
            common = current
        else:
            common = {key: max(common[key], current[key], key=lambda row: row["total_price"])
                      for key in common.keys() & current.keys()}
        if not common:
            return []
    return list(common.values())


def resolve_destination(db, extra):
    raw = extra.get("district")
    district = district_for(db, raw)
    sub = extra.get("sub_district")
    if not sub:
        return district
    if not district and not str(sub).isdigit():
        area = district_for(db, sub)
        if area:
            extra["sub_district"] = ""
            return area
    if str(sub).isdigit():
        place = db.get(SubDistrict, int(sub))
    else:
        query = db.query(SubDistrict)
        if district:
            query = query.filter(SubDistrict.district_id == district.id)
        places = query.filter(SubDistrict.name_cn == sub).limit(2).all()
        if not places:
            target = normalize_place(sub)
            places = [row for row in query.all() if normalize_place(row.name_cn) == target]
        place = places[0] if len(places) == 1 else None
    if place:
        if district and place.district_id != district.id:
            return None
        extra["sub_district"] = place.id
        return db.get(District, place.district_id)
    return district


def select_offer(plan, costs, weight, boxes, extra, districts):
    allowed = set(plan.sales_channels())
    if not allowed:
        return None
    offers = []
    for cost in costs:
        code = cost["channel"]
        if code not in allowed:
            continue
        rates = plan.rates_for(code)
        variants = [sales_fees(rates, weight, boxes, dict(extra, district=d)) for d in districts]
        fees = variants[0]
        if any(other != fees for other in variants):
            continue
        total = sum(Decimal(str(fee["amount"])) for fee in fees)
        if total - Decimal(str(cost["total_price"])) >= plan.min_profit:
            notice = rates.notice if rates.show_notice else ""
            offers.append((cost, fees, total, notice))
    return min(offers, key=lambda x: (x[0]["channel"] != plan.preferred,
                                     x[0]["total_price"], x[0]["rule_id"]), default=None)


async def fallback_legacy(data, extra, paused):
    """销售渠道未配置、无法承运或利润不足时，回退原有成本加价报价，排除方案内已停用渠道。"""
    legacy = await get_pricing_for_web_comm(data.model_copy(update={"extra_fee_data": dict(extra, is_inner=False)}))
    if paused and isinstance(legacy, dict) and isinstance(legacy.get("data"), list):
        legacy = dict(legacy, data=[row for row in legacy["data"] if row.get("channel") not in paused])
    return legacy


async def customer_pricing(data, db, *, internal=False):
    revision, book = read_book(db)
    plan = book.match(data.category_id)
    extra = {**(data.extra_fee_data or {}), "is_inner": False}
    if not plan:
        return await get_pricing_for_web_comm(data.model_copy(update={"extra_fee_data": extra}))

    result = {"code": 200, "message": "success", "data": [], "missing_fields": []}
    category = db.get(GoodsClassification, data.category_id)
    if not category or category.status != 1 or category.warehouse_acceptance_policy == "REJECTED":
        return result
    extra = normalize_destination(extra)
    district = resolve_destination(db, extra)
    kowloon = internal and extra.get("district") in ("九龙", "九龍", "Kowloon") and not extra.get("sub_district")
    if data.quantity < 0 or (not internal and data.quantity == 0):
        result["missing_fields"].append("箱数")
    if not isfinite(data.weight) or data.weight <= 0:
        result["missing_fields"].append("重量")
    if not district and not kowloon:
        result["missing_fields"].append("行政区")
    if result["missing_fields"]:
        return result
    if extra.get("need_go_upstairs") in (True, "1", "true") or extra.get("need_stairs") in (True, "1", "true"):
        if not district:
            result["missing_fields"].append("行政区")
            return result
        return await fallback_legacy(data, extra, set(plan.paused))

    kg_per_box = config.SALES_ESTIMATED_KG_PER_BOX if config.SALES_ESTIMATED_KG_PER_BOX > 0 else 30.0
    boxes = data.quantity or ceil(data.weight / kg_per_box)
    districts = [district.id] if district else KOWLOON_IDS
    costs = await covered_costs(data, extra, boxes, districts) if plan.sales_channels() else []
    offer = select_offer(plan, costs, data.weight, boxes, extra, districts)
    if not offer:
        if not district:
            if costs:
                result["missing_fields"].append("行政区")
            return result
        return await fallback_legacy(data, extra, set(plan.paused))
    selected, fees, total, notice = offer
    result["data"].append({
        "channel": selected["channel"], "rule_id": selected["rule_id"],
        "transport_method": selected["transport_method"], "total_price": float(total),
        "fee_details": fees, "remark": "地面交收" + ("；" + notice if notice else ""),
    })
    if internal:
        if not data.quantity:
            result["data"][0]["remark"] += f"；按每{kg_per_box:g}公斤一箱暂估{boxes}箱，到仓按实际重量及箱数复核"
        if not district:
            result["data"][0]["remark"] += "；九龙具体派送地址待确认"
        channel = db.query(ChannelConfig).filter_by(channel_code=selected["channel"], delete_flag=0).first()
        address = (channel.receiving_address or "").strip() if channel else ""
        result["data"][0].update(sales_address=address, sales_plan=plan.name,
                                 sales_revision=revision, sales_notice=notice)
    return result
