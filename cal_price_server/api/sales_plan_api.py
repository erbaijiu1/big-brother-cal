from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from api.login import get_user_priority, jwt_auth
from db.pricing_rule_db_handle import get_pricing_rule_by_category_id
from db.db_models import ChannelConfig, GoodsClassification
from db.sqlalchemy_define import get_db
from server_mgr.sales_plan import PlanBook, SalesSettings, read_book


def require_manager(payload: dict = Depends(jwt_auth)):
    if get_user_priority(payload) < 100:
        raise HTTPException(403, "需要管理员权限")


router = APIRouter(prefix="/sales_plans", tags=["销售报价"], dependencies=[Depends(require_manager)])


def available_codes(category_id):
    return {rule.channel for rule in get_pricing_rule_by_category_id(category_id)}


@router.get("/channels/{category_id}")
def category_channels(category_id: int):
    return {"codes": sorted(available_codes(category_id))}


@router.get("/")
def settings(db: Session = Depends(get_db)):
    revision, book = read_book(db)
    categories = db.query(GoodsClassification).filter(GoodsClassification.status == 1).order_by(
        GoodsClassification.category_id).all()
    channels = db.query(ChannelConfig).order_by(ChannelConfig.channel_code).all()
    # 旧版允许多个分类共享同一份设置，编辑时各自独立。
    book.plans = [plan.model_copy(update={"categories": [category_id]}, deep=True)
                  for plan in book.plans for category_id in plan.categories]
    return {"revision": revision, "book": book,
            "categories": [{"id": row.category_id, "name": row.main_category} for row in categories],
            "channels": [{"code": row.channel_code, "name": row.channel_name,
                          "has_address": bool((row.receiving_address or "").strip()), "disabled": bool(row.delete_flag)} for row in channels]}


@router.put("/{revision}")
def save(revision: int, book: PlanBook, db: Session = Depends(get_db)):
    active = [plan for plan in book.plans if plan.enabled]
    if active:
        categories = {row.category_id for row in db.query(GoodsClassification).filter(
            GoodsClassification.status == 1, GoodsClassification.warehouse_acceptance_policy != "REJECTED")}
        enabled_channels = {row.channel_code for row in db.query(ChannelConfig).filter(ChannelConfig.delete_flag == 0)}
        for plan in active:
            if not set(plan.categories) <= categories:
                raise HTTPException(422, f"{plan.name}：请移除停用或禁运分类")
            for category_id in plan.categories:
                valid_codes = available_codes(category_id) & enabled_channels
                invalid = set(plan.channels) - valid_codes
                if invalid:
                    raise HTTPException(422, f"{plan.name}：渠道 {', '.join(sorted(invalid))} 未启用或无该分类成本规则")
                active_codes = (set(plan.channels) & valid_codes) - set(plan.paused)
                if plan.preferred and plan.preferred not in active_codes:
                    raise HTTPException(422, f"{plan.name}：请检查首选渠道")
    if len(book.model_dump_json().encode()) > 65535:
        raise HTTPException(422, "报价配置超过存储上限，请减少重复的独立规则")
    changed = db.query(SalesSettings).filter(SalesSettings.id == 1, SalesSettings.revision == revision).update(
        {"revision": revision + 1, "content": book.model_dump_json()})
    if not changed:
        raise HTTPException(409, "配置已更新，请刷新后重试")
    db.commit()
    return {"revision": revision + 1}
