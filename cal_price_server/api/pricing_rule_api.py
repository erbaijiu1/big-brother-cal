from fastapi import APIRouter
from server_mgr.pricing_utils import QuoteRequest, \
    get_pricing_for_web_comm

router = APIRouter()


@router.post("/min_pricing")
async def get_best_quotes(data: QuoteRequest):
    # 公开接口不得由调用方切换为成本核价模式。
    data.extra_fee_data = {**(data.extra_fee_data or {}), "is_inner": False}
    return await get_pricing_for_web_comm(data)
