from typing import List

from db.db_models import PricingRule, GoodsClassification, ChannelConfig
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
            # 渠道是整条线路的总开关，规则状态仍独立保留，便于恢复渠道后继续使用。
            active_rules = session.query(PricingRule).join(
                ChannelConfig, ChannelConfig.channel_code == PricingRule.channel,
            ).filter(PricingRule.status == 1, ChannelConfig.delete_flag == 0)
            result = active_rules.filter(PricingRule.category_id == category_id).all()
            category=session.get(GoodsClassification,category_id)
            parent=parent_category(session,category)
            if parent:
                # 明确失效的精确货类规则不能通过父类继承被重新启用。
                disabled_channels={row.channel for row in session.query(PricingRule).filter(
                    PricingRule.category_id==category_id,PricingRule.status==0,
                ).all()}
                inherited=active_rules.filter(
                    PricingRule.category_id==parent.category_id,
                ).all()
                result=merge_category_rules(result,inherited,disabled_channels)
            return result
    except Exception as e:
        logger.error(f"Error occurred while querying user conversation summary: {e}")
        raise

