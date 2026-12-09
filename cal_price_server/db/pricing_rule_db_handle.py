from typing import List

from db.db_models import PricingRule, GoodsClassification
from utils.quote_categories import parent_category, merge_category_rules
from db.sqlalchemy_define import get_session_factory
from utils.logger_config import logger

def get_pricing_rules():
    Session = get_session_factory()
    try:
        with Session() as session:
            result = session.query(PricingRule).all()
            return result
    except Exception as e:
        logger.error(f"Error occurred while querying user conversation summary: {e}")
        raise


def get_pricing_rule_by_category_id(category_id)-> List[PricingRule]:
    Session = get_session_factory()
    try:
        with Session() as session:
            result = session.query(PricingRule).filter(
                PricingRule.category_id == category_id).filter(
                PricingRule.status == 1
            ).all()
            category=session.get(GoodsClassification,category_id)
            parent=parent_category(session,category)
            if parent:
                # 明确失效的精确货类规则不能通过父类继承被重新启用。
                disabled_channels={row.channel for row in session.query(PricingRule).filter(
                    PricingRule.category_id==category_id,PricingRule.status==0,
                ).all()}
                inherited=session.query(PricingRule).filter(
                    PricingRule.category_id==parent.category_id,
                    PricingRule.status==1,
                ).all()
                result=merge_category_rules(result,inherited,disabled_channels)
            return result
    except Exception as e:
        logger.error(f"Error occurred while querying user conversation summary: {e}")
        raise

