"""Run python -m tool.init_sales_plans once before enabling or upgrading the sales-plan API."""

import json

from db.db_models import ChannelConfig, GoodsClassification
from db.pricing_rule_db_handle import get_pricing_rule_by_category_id
from db.sqlalchemy_define import get_session_factory
from server_mgr.sales_plan import PlanBook, SalesPlan, SalesSettings, Tier, upgrade_raw


def active_category_channels(db, category_id):
    enabled = {row.channel_code for row in db.query(ChannelConfig).filter(ChannelConfig.delete_flag == 0)}
    codes = {rule.channel for rule in get_pricing_rule_by_category_id(category_id)}
    return sorted(codes & enabled)


def initialize(db):
    SalesSettings.__table__.create(db.get_bind(), checkfirst=True)
    row = db.get(SalesSettings, 1)
    if row is None:
        book = PlanBook()
        for name, prices in [("冷冻生肉", [10, 9, 8.5]), ("冷链熟食·烘焙·豆制品", [6, 5.5, 5])]:
            category = db.query(GoodsClassification).filter_by(main_category=name, status=1).one_or_none()
            if category:
                book.plans.append(SalesPlan(
                    name=name + "标准价", categories=[category.category_id],
                    channels=active_category_channels(db, category.category_id),
                    transport=[Tier(upto=end, price=price) for end, price in zip([100, 500, None], prices)],
                    delivery=[Tier(upto=3, price=120), Tier(upto=7, price=250), Tier(price=350)],
                ))
        db.add(SalesSettings(id=1, revision=1, content=book.model_dump_json()))
        db.commit()
        return

    # 幂等迁移：清理旧版统一地址、升级附加费结构、为旧版空渠道清单按当前可用渠道补齐。
    raw = upgrade_raw(json.loads(row.content))
    for item in raw.get("plans", []):
        if not item.get("channels"):
            codes = []
            for cat_id in item.get("categories", []):
                for code in active_category_channels(db, cat_id):
                    if code not in codes:
                        codes.append(code)
            item["channels"] = codes
    book = PlanBook.model_validate(raw)
    new_content = book.model_dump_json()
    if new_content != row.content:
        row.content = new_content
        row.revision += 1
        db.commit()


if __name__ == "__main__":
    with get_session_factory()() as session:
        initialize(session)
