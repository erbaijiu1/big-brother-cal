import json
import math
from typing import Optional, Dict, Any, List, Tuple
from fastapi import HTTPException
from pydantic import BaseModel, Field

import config
from server_mgr.customer_quote_utils import customer_service_notice
from db.area_category_db_handle import get_sub_district_names_by_category_ids, get_sub_districts_by_category_id
from db.channel_db_handle import get_channel_config_by_channel
from db.db_models import PricingRule
from db.district_db_handle import get_districts_by_ids, get_district_name_by_id
from db.pricing_rule_db_handle import get_pricing_rule_by_category_id
from db.sub_district_db_handle import get_sub_district_names_by_ids, get_sub_district_name_by_sub_id
from utils.character_utils import contains_chinese
from utils.delivery_guard import requires_manual_delivery
from utils.sub_district_compat import canonical_sub_district_id, canonical_sub_district_name, normalize_destination
from utils.logger_config import logger


class QuoteRequest(BaseModel):
    category_id: int = Field(..., description="分类ID")
    weight: float = Field(0.0, description="重量 KG")
    volume: float = Field(0.0, description="体积 CBM")
    quantity: int = Field(0, description="件数（PCS）")
    extra_fee_data: Optional[Dict[str, Any]] = Field(
        default_factory=dict,
        description="附加上下文参数"
    )


class FeeDetail(BaseModel):
    name: str                      # 费用项名称，如 "unit_price"、"delivery_fee"、"surcharge_fee"
    rule: Dict[str, Any]           # 生效的规则原文
    applied_value: float           # 用于匹配规则的值（如 weight 或 volume)
    amount: float                  # 此项费用金额
    cn_name: Optional[ str]        # 中文名称


def parse_range(r: str) -> Tuple[float, float]:
    low, high = r.split('-')
    return float(low), float(high)


def match_range(value: float, r: str) -> bool:
    low, high = parse_range(r)
    return low < value <= high


def calculate_range_fee(value: float, rules: List[Dict[str, Any]]):
    for rule in rules:
        low, high = parse_range(rule['range'])
        if low < value <= high:
            if 'prize' in rule:
                return rule['prize'], rule
            if 'unit_price' in rule:
                v = value - rule.get('deduction_value', 0)

                min_unit = rule.get('minimum_unit', 0)
                if min_unit > 0:
                    v = max(v, value)
                    v = math.ceil(v / min_unit)

                if v <= 0:
                    v = 0.0

                base = rule.get('base_fees', 0)
                amount = round(base + v * rule['unit_price'], 2)
                # 此区间的成本保底，在选取KG/CBM较大金额及对客加价前执行。
                # 没有min_fee的既有规则保持原计算方式。
                if rule.get('min_fee') is not None:
                    minimum = float(rule['min_fee'])
                    if minimum < 0 or (rule.get('max_fee') is not None and minimum > float(rule['max_fee'])):
                        raise ValueError('成本最低费用须非负且不能超过成本上限')
                    amount = max(amount, minimum)
                if rule.get('max_fee') is not None:
                    amount = min(amount, float(rule['max_fee']))
                return amount, rule

    return 0.0, None


def calculate_customer_profit(cost_amount: float) -> float:
    """按“至少赚固定金额，否则按成本比例”计算对客利润。"""
    return max(config.MIN_EARN_MONEY, cost_amount * config.EARN_MONEY_RATIO)


def calculate_surcharge_with_breakdown(
    context: Dict[str, Any],
    surcharge_rules: Dict[str, List[Dict[str, Any]]]
) -> List[FeeDetail]:
    """
    对 context 中的 weight, volume, sub_district, destination, elevator 信息进行匹配，
    返回每条命中规则的 FeeDetail 列表（不累加，逐条返回）
    """
    breakdown: List[FeeDetail] = []
    volume = context.get('volume', 0.0)
    weight = context.get('weight', 0.0)

    # 海跨费
    for rule in surcharge_rules.get('sea_crossing_fee', []):
        vmin, vmax = parse_range(rule['volume_range'])
        wmin, wmax = parse_range(rule['weight_range'])
        if vmin < volume <= vmax and wmin < weight <= wmax \
                and context.get("district", 'not_found') in rule.get("district_cn_in", "empty_list"):
            breakdown.append(FeeDetail(
                name='sea_crossing_fee',
                cn_name = '海跨费',
                rule=rule,
                applied_value=max(volume, weight),
                amount=rule['price']
            ))

    # 区域附加费
    for rule in surcharge_rules.get('area_fee', []):
        subs = [s.strip() for s in rule['sub_districts_in'].replace('，', ',').split(',')]
        if context.get('sub_district') in subs:
            breakdown.append(FeeDetail(
                name='area_fee',
                rule=rule,
                applied_value=0.0,
                amount=rule['price'],
                cn_name = '区域附加费'
            ))

    # 远程区附加费（取最高档次）
    max_price = 0.0
    best_rule: Optional[Dict[str, Any]] = None
    for rule in surcharge_rules.get('remote_area_add_fee', []):
        subs = [s.strip() for s in rule['sub_districts_in'].replace('，', ',').split(',')]
        if context.get('sub_district') in subs and rule['price'] > max_price:
            max_price = rule['price']
            best_rule = rule
    if best_rule:
        breakdown.append(FeeDetail(
            name='remote_area_add_fee',
            rule=best_rule,
            applied_value=0.0,
            amount=max_price,
            cn_name='远程区附加费'
        ))

    # 电梯搬运费
    upstairs_cfg = surcharge_rules.get('elevator_handling_fee', {})
    if upstairs_cfg:
        match = True
        for k in ['need_go_upstairs', 'has_elevator', 'need_stairs']:
            if k not in upstairs_cfg:
                continue
            if context.get(k, -1) != upstairs_cfg.get(k, -1):
                match = False
                break
        if match and 'price' in upstairs_cfg:
            breakdown.append(FeeDetail(
                name='elevator_handling_fee',
                rule=upstairs_cfg,
                applied_value=0.0,
                amount=upstairs_cfg['price']
                ,cn_name='上楼费'
            ))

    return breakdown


def get_type_max_fee(price_rules: str, volume: float, weight: float, quantity: int, details: List[FeeDetail], name: str, cn_name: str, extra_fee_data: Dict[str, Any]) -> float:
    if not price_rules or len(price_rules)<=0 :
        return 0.0

    unit_rules = json.loads(price_rules)
    # 原有KG/CBM处理逻辑（保持不变）
    kg_unit_rules = [r for r in unit_rules if r.get('prize_type') == 'KG']
    cbm_unit_rules = [r for r in unit_rules if r.get('prize_type') == 'CBM']
    pcs_unit_rules = [r for r in unit_rules if r.get('prize_type') == 'PCS']
    # 如果没有 CBM 规则，刚CBM转换成KG , 一立方等于200公斤, 向上取整，2位
    if not cbm_unit_rules:
        weight = max(round(volume * 200, 2), weight)

    # 渠道可按整公斤计费；先取实重/体积重较大值，再向上取整及匹配阶梯。
    if any(rule.get('round_weight_up') is True for rule in kg_unit_rules):
        weight = math.ceil(weight)

    kg_price, w_unit_rule = calculate_range_fee(weight, kg_unit_rules)
    cbm_price, v_unit_rule = calculate_range_fee(volume, cbm_unit_rules)
    pcs_price, pcs_unit_rule = calculate_range_fee(quantity, pcs_unit_rules)

    # 取最大的数据返回
    unit_price = max(kg_price, cbm_price, pcs_price)
    target_rule, target_unit = w_unit_rule, weight
    if cbm_price == unit_price:
        target_rule, target_unit = v_unit_rule, volume
    if pcs_price == unit_price:
        target_rule, target_unit = pcs_unit_rule, quantity

    # 增加我们要挣的钱
    if name in config.EXTRA_FEE_ITEMS and not extra_fee_data.get('is_inner', False):
        earn_money = calculate_customer_profit(unit_price)
        unit_price = unit_price + earn_money
        logger.debug(f"earn_money: {earn_money}, unit_price: {unit_price}")

    # logger.info(f"unit_price: {unit_price}, earn_money: {earn_money}")
    # 未命中数量规则时仍可能产生基础费用，必须随总价返回，避免对客明细漏项。
    if target_rule is not None or unit_price > 0:
        details.append(FeeDetail(
            name=name, rule=target_rule or {}, applied_value=target_unit,
            amount=unit_price,
            cn_name=cn_name
        ))

    return unit_price


def calculate_total_price(
    rule: PricingRule,
    weight: float,
    volume: float,
    quantity: int,
    extra_fee_data: Dict[str, Any]
) -> Tuple[float, Any, List[FeeDetail]]:
    """
    返回(total_amount, channel_config, details)
    details 含：unit_price、delivery_fee 以及命中的附加费明细
    """
    extra_fee_data = normalize_destination(extra_fee_data)
    details: List[FeeDetail] = []
    try:
        unit_price_rules, delivery_fee_rules = get_region_rules(rule.region_rules, extra_fee_data)
        # unit_price_rules = json.dumps(unit_price_rules, ensure_ascii=False) if unit_price_rules else None
        # delivery_fee_rules = json.dumps(delivery_fee_rules, ensure_ascii=False) if delivery_fee_rules else None

        # 应该是这里，遍历region_rules里的每一条不是default的规则，得到 unit_price_rules, delivery_fee_rules
        unit_price_rules = json.dumps(unit_price_rules) if unit_price_rules else rule.unit_price_rules
        delivery_fee_rules = json.dumps(delivery_fee_rules) if delivery_fee_rules else rule.delivery_fee_rules
        # if not unit_price_rules and not delivery_fee_rules:
        #     unit_price_rules = rule.unit_price_rules
        #     delivery_fee_rules = rule.delivery_fee_rules

        # 1. 运输费用
        unit_price = get_type_max_fee(unit_price_rules, volume, weight, quantity, details, 'unit_price', '运输费用', extra_fee_data)

        # 2. 派送费
        delivery = get_type_max_fee(delivery_fee_rules, volume, weight, quantity, details, 'delivery_fee', '派送费', extra_fee_data)

        # 3. 附加费（新结构）
        channel_cfg = get_channel_config_by_channel(rule.channel)
        cfg_json = json.loads(channel_cfg.surcharge_rules or '{}')
        surcharge_list = cfg_json.get('surcharges', [])      # 新结构：数组

        ctx = {**extra_fee_data, "weight": weight, "volume": volume, "pricing_rule_id": rule.id}
        for fee in calculate_surcharge_with_breakdown_new(ctx, surcharge_list):
            details.append(fee)

        total = unit_price + delivery + sum(f.amount for f in details if f.name not in ['unit_price','delivery_fee'])
        return total, channel_cfg, details
    except Exception as e:
        logger.error(f"Error in calculate_total_price: rule_id:{rule.id}, error:{e}", exc_info=True)
        return -1, None, []


def check_if_channel_filter(channel: str, context, weight: float, volume: float) -> bool:
    channel_config = get_channel_config_by_channel(channel)
    logger.debug(f"check_if_channel_filter: channel:{channel}, context:{context}, weight:{weight}, volume:{volume}")
    return check_filter_rule_imp(channel_config.filter_rules, context, weight, volume)

def check_filter_rule_imp(filter_rules:str, context, weight: float, volume: float):
    context = normalize_destination(context)
    if not filter_rules or len(filter_rules) <= 0:
        return False

    filter_config = json.loads(filter_rules) if isinstance(filter_rules, str) else (filter_rules or {})
    # 没有过滤条件，直接返回 True 或 False，看你的业务需求
    if not filter_config or not isinstance(filter_config, dict):
        # logger.error("Invalid filter_rules: %s", filter_rules)
        return False

    for key, value in filter_config.items():
        if key == 'manual_delivery_guard':
            if not requires_manual_delivery(context,value):
                return False
        # 处理“区在列表里”
        elif key == "sub_districts_in":
            sub_district = context.get('sub_district', '')
            if not sub_district:
                return False
            if contains_chinese(str(value)) and not contains_chinese(str(sub_district)):
                district_id = int(sub_district) if str(sub_district).isdigit() else sub_district
                sub_district = get_sub_district_name_by_sub_id(district_id)

            allowed = value if isinstance(value, list) else str(value).replace('，', ',').split(',')
            normalize = lambda name: canonical_sub_district_name(str(name).strip()).replace('島', '岛')
            if normalize(sub_district) not in {normalize(name) for name in allowed}:
                return False

        # 处理“重量区间”
        elif key == "kg_range":
            low, high = parse_range(filter_config['kg_range'])
            if weight < low or weight > high:
                return False
        elif key == "kg_gt":
            # 禁收条件使用严格大于，30kg 本身仍可报价。
            if weight <= float(value):
                return False
        elif key == 'quantity_lt':
            # 数量由请求顶层传入；缺失也按不能完成按箱报价处理。
            quantity=context.get('_quote_quantity')
            if quantity is not None and quantity >= float(value):
                return False
        # 处理“必须是冷链”
        # elif key == "need_cold_chain":
        #     if context.get('need_cold_chain') != value:
        #         return False
        # ... 未来你可以加 elif 来处理其他类型的过滤条件
        # else:
        #     # 未知字段，按需决定，通常默认跳过或认为不通过
        #     # return False  # 如果遇到未知过滤字段就直接失败
        #     pass

    # 所有过滤条件都通过才返回 True
    return True

def pricing_requires_box_count(rule: PricingRule, context) -> bool:
    """依赖件/箱数的费用项必须有数量，即使同时有重量价也不能漏掉比较。"""
    regional_transport, regional_delivery = get_region_rules(getattr(rule, 'region_rules', None), context)
    for overrides, column in ((regional_transport, 'unit_price_rules'), (regional_delivery, 'delivery_fee_rules')):
        fees = overrides or json.loads(getattr(rule, column, None) or '[]')
        if any(fee.get('prize_type') == 'PCS' for fee in fees):
            return True
    return False


def check_if_channel_rule_filter(rule: PricingRule, context, weight, volume, quantity=None):
    context={**(context or {}),'_quote_quantity':quantity,'_quote_weight':weight,'_quote_volume':volume}
    if (quantity is None or quantity <= 0) and pricing_requires_box_count(rule, context):
        return True
    if check_if_channel_filter(rule.channel, context, weight, volume):
        logger.info(f"Skipping rule {rule.channel} due to filters")
        return True

    return check_filter_rule_imp(rule.filter_rules, context, weight, volume)


# —— 工具 —— #
def _split_names(s: str) -> list[str]:
    if not s:
        return []
    return [x.strip() for x in s.replace('，', ',').split(',') if x.strip()]

def _in_range(v: float, r: str | None) -> bool:
    if not r:
        return True
    low, high = parse_range(r)  # 你已有 parse_range(low-high)
    return low < v <= high


# —— 新：统一“新格式”附加费计算 —— #
def calculate_surcharge_with_breakdown_new(
    context: Dict[str, Any],
    surcharges_list: List[Dict[str, Any]]
) -> List[FeeDetail]:
    """
    仅支持新结构:
    - 每条 surcharge: { key,title,type,price,conditions,scope,combine }
    - scope.mode: district | sub_district | area_category
    - combine: sum|max|first，针对“同 key”如何聚合
    返回：逐条命中的 FeeDetail（已按 combine 处理）
    """
    context = normalize_destination(context)
    breakdown: list[FeeDetail] = []
    vol = float(context.get("volume", 0.0))
    kg  = float(context.get("weight", 0.0))

    cur_district     = context.get("district")
    if str(cur_district).isdigit():
        cur_district = int(cur_district)
    cur_district = get_district_name_by_id(cur_district)

    cur_sub_district = context.get("sub_district")
    if str(cur_sub_district).isdigit():
        cur_sub_district = int(cur_sub_district)
    cur_sub_district = get_sub_district_name_by_sub_id(cur_sub_district)

    # 命中按 key 分桶，最后按 combine 聚合
    hit_by_key: dict[str, list[FeeDetail]] = {}

    for rule in (surcharges_list or []):
        key     = rule.get("key") or "surcharge"
        title   = rule.get("title") or key
        rtype   = (rule.get("type") or "area").lower()
        price   = float(rule.get("price", 0))

        # 1) 条件
        cond = rule.get("conditions") or {}
        # 同一渠道可包含独立的大闸蟹等业务；附加费可限定到明确的报价规则。
        if cond.get('pricing_rule_ids') is not None:
            if str(context.get('pricing_rule_id')) not in {str(value) for value in cond['pricing_rule_ids']}:
                continue
        if cond.get("cargo_size"):
            # 仅提供实重或体积时，按已知数据判断；大件条件任一满足即生效。
            cargo_size = None
            if kg > 0 or vol > 0:
                cargo_size = "large" if kg > 40 or vol > 0.2 else "small"
            if cond["cargo_size"] != cargo_size:
                continue
        if not _in_range(vol, cond.get("volume_range")):
            continue
        if not _in_range(kg,  cond.get("weight_range")):
            continue
        ok = True
        for k, v in cond.items():
            if k in ("volume_range", "weight_range", "cargo_size", "pricing_rule_ids"):
                continue
            if context.get(k) and len(context.get(k)) > 0 and context.get(k) != v:
                ok = False
                break
        if not ok:
            continue

        # 2) 作用域
        scope = rule.get("scope") or {}
        mode = scope.get("mode")
        ids = scope.get("ids", [])

        match_scope = True

        if rtype == "area":
            if mode == "district":
                id_list = get_districts_by_ids(ids)
                names = [x.name_cn for x in id_list]
                match_scope = cur_district in names

            elif mode == "sub_district":
                names = get_sub_district_names_by_ids(ids)
                match_scope = cur_sub_district in names
                logger.debug(f"is {cur_sub_district} in {names} ? {match_scope}")

            elif mode == "area_category":
                # 假设 names 放的是 int 的 category_id；若你用字符串别名，也可以在此做映射
                try:
                    names = get_sub_district_names_by_category_ids(ids)
                    match_scope = cur_sub_district in names
                except Exception as e:
                    logger.exception(f"Error in calculate_surcharge_with_breakdown_new: {e}")
                    # names 不是数字，也可直接和 extra 传进来的别名列表做交集
                    match_scope = False
            else:
                match_scope = True  # 无 scope 默认放行

        if not match_scope:
            continue

        fd = FeeDetail(
            name="surcharge_fee",
            cn_name=title,
            rule=rule,
            applied_value=max(vol, kg),
            amount=price
        )
        hit_by_key.setdefault(key, []).append(fd)

    # 3) 同 key 聚合
    for key, items in hit_by_key.items():
        if not items:
            continue
        comb = (items[0].rule.get("combine") or "sum").lower()
        if comb == "sum":
            breakdown.extend(items)
        elif comb == "max":
            breakdown.append(max(items, key=lambda x: x.amount))
        elif comb == "first":
            breakdown.append(items[0])
        else:
            breakdown.extend(items)  # 未知策略 -> sum

    return breakdown


async def get_pricing_for_web_comm(data):
    category_id = data.category_id
    weight = data.weight
    volume = data.volume
    quantity = data.quantity
    extra_fee_data = data.extra_fee_data

    try:
        rules = get_pricing_rule_by_category_id(category_id)
        quote_list = []
        missing_fields = set()

        for rule in rules:
            try:
                if check_if_channel_rule_filter(rule, extra_fee_data, weight, volume, quantity):
                    if (quantity is None or quantity <= 0) and pricing_requires_box_count(rule, extra_fee_data):
                        missing_fields.add('箱数')
                    logger.info(f"跳过规则, 渠道: {rule.channel}, 规则ID: {rule.id}")
                    continue

                total_price, channel_conf, fee_details = calculate_total_price(rule, weight, volume, quantity, extra_fee_data)
                if total_price <= 0:
                    continue
                if rule.min_consumption is not None and total_price < rule.min_consumption:
                    total_price = rule.min_consumption

                is_inner = bool(extra_fee_data.get('is_inner', False))
                # 成本规则及渠道内部备注只供后台核价，对客仅返回已加价的费用金额。
                visible_details = fee_details if is_inner else [
                    {"name": fee.name, "cn_name": fee.cn_name, "amount": fee.amount}
                    for fee in fee_details
                ]
                quote_list.append({
                    "channel": rule.channel,
                    "transport_method": rule.transport_method,
                    "warehouse": rule.warehouse,
                    "total_price": round(total_price, 2),
                    "rule_id": rule.id,
                    "remark": (
                        (channel_conf.remark or "") if is_inner else customer_service_notice(channel_conf.customer_quote_config)
                    ) if channel_conf else "",
                    "fee_details": visible_details
                })
                logger.info(f"渠道 {rule.channel} 报价为 {total_price}, 费用详情:{fee_details}")
            except Exception as e:
                logger.error(f"计算渠道 {rule.channel} 报价失败, 规则ID:{rule.id}: {e}", exc_info=True)

        sorted_quotes = sorted(quote_list, key=lambda x: x['total_price'])
        return {"code": 200, "message": "success", "data": sorted_quotes, "missing_fields": sorted(missing_fields)}

    except Exception as e:
        logger.error(f"获取报价列表失败: {e}")
        raise HTTPException(status_code=500, detail=e)


def get_region_rules(region_rules, extra_fee_data):
    extra_fee_data = normalize_destination(extra_fee_data)
    district = extra_fee_data.get('district', '')
    sub_district = extra_fee_data.get('sub_district', '')


    # 获取区域规则
    region_rule_list = json.loads(region_rules) if region_rules else []
    for rule in region_rule_list:
        # 新逻辑：支持 region_conf 列表 (OR 关系)
        if "region_conf" in rule and isinstance(rule["region_conf"], list):
            matched_any = False
            for conf in rule["region_conf"]:
                r_type = conf.get("regionType")
                r_ids_json = conf.get("regionIds", [])
                r_ids = [int(x) for x in r_ids_json]

                if r_type == "district":
                    if district in r_ids:
                        matched_any = True
                        break
                elif r_type == "sub_district":
                    if sub_district in [canonical_sub_district_id(value) for value in r_ids]:
                        matched_any = True
                        break
                elif r_type == "area_category":
                    # 构造一个临时对象以复用 match_area_category
                    temp_rule = {"regionIds": r_ids_json}
                    if match_area_category(temp_rule, sub_district):
                        matched_any = True
                        break
            
            if matched_any:
                return rule.get("unit_price_rules"), rule.get("delivery_fee_rules")

        # 旧逻辑：直接读取外层字段
        else:
            rule_ids_json = rule.get("regionIds", [])
            rule_ids = [int(x) for x in rule_ids_json]

            if rule.get("regionType") == "district" and district not in rule_ids:
                continue
            if rule.get("regionType") == "sub_district" and sub_district not in [canonical_sub_district_id(value) for value in rule_ids]:
                continue
            if rule.get("regionType") == "area_category" and not match_area_category(rule, sub_district):
                continue

            # 找到匹配的特殊规则，立即返回
            return rule.get("unit_price_rules"), rule.get("delivery_fee_rules")

    else:
        return [], []

def match_area_category(rule, sub_district):
    sub_district = canonical_sub_district_id(sub_district)
    try:
        rule_ids_json = rule.get("regionIds")
        rule_ids = [int(x) for x in rule_ids_json]
        if not rule_ids:
            return False

        all_rule_subs_ids = []
        for x in rule_ids:
            all_rule_subs_ids.extend(get_sub_districts_by_category_id(x))

        if not all_rule_subs_ids:
            return False

        sub_district_ids = [canonical_sub_district_id(item['sub_district_id']) for item in all_rule_subs_ids]
        if sub_district in sub_district_ids:
            return True

        return False

    except Exception as e:
        logger.exception(f"Error in get_region_rules: {e}")
        return  False
