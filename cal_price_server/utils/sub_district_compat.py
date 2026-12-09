"""已核实重复地区的旧ID兼容；配合 merge_verified_subdistricts.py 部署。

旧行保留用于历史数据，不再作为可选地区。只处理本次核实的两个旧ID，
不能对任意数字或费用字段做全局替换。
"""

# 旧ID -> 正式ID；16原来误挂湾仔，36为南区石澳；19为东区炮臺山。
LEGACY_SUB_DISTRICTS = {16: 36, 29: 19}
CANONICAL_DISTRICTS = {36: 4, 19: 3}


def canonical_sub_district_id(value):
    if isinstance(value, bool):
        return value
    number = int(value) if str(value).isdigit() else value
    return LEGACY_SUB_DISTRICTS.get(number, value)


def normalize_destination(context):
    """不修改调用方对象；修正旧入口携带的过期行政区及子地区ID。"""
    result = dict(context or {})
    sub_id = canonical_sub_district_id(result.get('sub_district'))
    number = int(sub_id) if str(sub_id).isdigit() else sub_id
    if number in CANONICAL_DISTRICTS:
        result['sub_district'] = number
        result['district'] = CANONICAL_DISTRICTS[number]
    return result


def canonical_sub_district_name(value):
    return '炮臺山' if value == '炮台山' else value
