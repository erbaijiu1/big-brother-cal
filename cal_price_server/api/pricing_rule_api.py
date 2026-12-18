from fastapi import APIRouter, Depends
from db.sqlalchemy_define import get_db
from server_mgr.pricing_utils import QuoteRequest
from server_mgr.sales_plan import customer_pricing

router = APIRouter()


@router.post("/min_pricing")
async def get_best_quotes(data: QuoteRequest, db=Depends(get_db)):
    return await customer_pricing(data, db)
