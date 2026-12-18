import json
from fastapi import APIRouter, Body, HTTPException, Depends
from fastapi.encoders import jsonable_encoder
from db.sqlalchemy_define import get_db
from server_mgr.sales_plan import read_book
from starlette.responses import JSONResponse, StreamingResponse
from db import classify_db_handle
from utils.logger_config import logger

router = APIRouter()

@router.post("/classify_list")
async def get_classify_list(data: dict= Body(...), db=Depends(get_db)):
    try:
        classify_list = jsonable_encoder(classify_db_handle.get_classify_list())
        _, book = read_book(db)
        for category in classify_list:
            plan = book.match(category["category_id"])
            if plan:
                category["sales_by_box"] = True
                category["customer_price_tiers"] = []
        # logger.info(f"classify_list: {classify_list}")
        # return JSONResponse(content={"code": 200, "message": "success", "data": classify_list})
        return {"code": 200, "message": "success", "data": classify_list}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

