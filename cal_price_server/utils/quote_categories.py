"""精确货类复用已有大类渠道；仅限定本次新增的两个分类，不改共享分类。"""

PARENT_CATEGORY_NAMES = {
    '熟海鲜': '冷链熟食·烘焙·豆制品',
    '干货食品': '常温食品',
}


def parent_category(session, category):
    from db.db_models import GoodsClassification
    parent_name=PARENT_CATEGORY_NAMES.get(category.main_category) if category else None
    if not parent_name:
        return None
    return session.query(GoodsClassification).filter(
        GoodsClassification.main_category==parent_name,
        GoodsClassification.status==1,
    ).one_or_none()


def merge_category_rules(specific, inherited, disabled_channels=()):
    """有精确货类规则的渠道使用精确规则，其余渠道继续使用原大类规则。"""
    overridden={rule.channel for rule in specific}|set(disabled_channels)
    return specific+[rule for rule in inherited if rule.channel not in overridden]
