"""普通按箱派送的自动报价边界；不确定的服务不返回不完整总价。"""


def requires_manual_delivery(context, guard):
    import math
    weight=context.get('_quote_weight',0)
    volume=context.get('_quote_volume',0)
    if not all(math.isfinite(value) and value>=0 for value in (weight,volume)) or not (weight>0 or volume>0):
        return True
    boxes=context.get('_quote_quantity')
    # 数量必须来自请求顶层quantity，由服务端填入，不能信任extra_fee_data。
    if boxes is None or boxes < guard.get('min_boxes',1) or boxes > guard.get('max_boxes',3):
        return True
    raw_district=context.get('district')
    if not str(raw_district).isdigit() or not 1 <= int(raw_district) <= 18:
        return True
    sub_id=context.get('sub_district')
    if sub_id not in (None,''):
        if not str(sub_id).isdigit():
            return True
        from db.sub_district_db_handle import get_sub_district_by_id
        sub=get_sub_district_by_id(int(sub_id))
        if not sub or sub.district_id != int(raw_district):
            return True
    if int(raw_district) in guard.get('excluded_district_ids',[]):
        return True
    mode=context.get('delivery_type',context.get('service_type','delivery'))
    if mode not in ('delivery','door_delivery','派送'):
        return True
    def selected(value):
        return str(value).strip().lower() not in ('','0','false','none','no','否')
    return selected(context.get('need_go_upstairs')) or selected(context.get('self_pickup'))
