"""用真实ORM查询验证渠道开关，不连接业务数据库。"""
import unittest
from unittest.mock import patch

from sqlalchemy import MetaData, create_engine
from sqlalchemy.orm import sessionmaker

from db.db_models import ChannelConfig, GoodsClassification, PricingRule
from db.pricing_rule_db_handle import get_pricing_rule_by_category_id


class ChannelQuoteStatusTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine('sqlite:///:memory:')
        metadata = MetaData()
        for model in (ChannelConfig, GoodsClassification, PricingRule):
            table = model.__table__.to_metadata(metadata)
            # SQLite只承载查询测试，不使用MySQL专属的服务端更新时间默认值。
            for column in table.columns:
                column.server_default = None
        metadata.create_all(self.engine)
        self.sessions = sessionmaker(bind=self.engine)
        self.factory_patch = patch('db.pricing_rule_db_handle.get_session_factory', return_value=self.sessions)
        self.factory_patch.start()
        with self.sessions.begin() as session:
            for category_id, name in ((2, '冷链熟食·烘焙·豆制品'), (26, '熟海鲜')):
                session.add(GoodsClassification(category_id=category_id, main_category=name,
                    sub_examples='', description='', temperature_req='', hazard_level='', storage_level='', status=1))

    def tearDown(self):
        self.factory_patch.stop()
        self.engine.dispose()

    def channel(self, name, flag=0):
        with self.sessions.begin() as session:
            session.add(ChannelConfig(channel_code=name, channel_name=name, delete_flag=flag))

    def rule(self, rule_id, channel, category=2, status=1):
        with self.sessions.begin() as session:
            session.add(PricingRule(id=rule_id, category_id=category, channel=channel,
                transport_method='陆运', warehouse='测试仓', unit_price_rules='[]', status=status))

    def test_direct_quotes_require_both_enabled_channel_and_active_rule(self):
        self.channel('enabled')
        self.channel('disabled', 1)
        self.rule(1, 'enabled')
        self.rule(2, 'disabled')
        self.rule(3, 'missing-channel')
        self.rule(4, 'enabled', status=0)
        self.rule(5, 'enabled', status=2)
        self.assertEqual([r.id for r in get_pricing_rule_by_category_id(2)], [1])

    def test_specific_and_inherited_quotes_both_respect_channel_switch(self):
        for name, flag in [('direct', 0), ('fallback', 0), ('off-parent', 1), ('off-child', 1), ('stopped-rule', 0)]:
            self.channel(name, flag)
        self.rule(1, 'direct')
        self.rule(2, 'direct', 26)
        self.rule(3, 'fallback')
        self.rule(4, 'off-parent')
        self.rule(5, 'off-child', 26)
        self.rule(6, 'stopped-rule')
        self.rule(7, 'stopped-rule', 26, 0)
        self.assertEqual({r.id for r in get_pricing_rule_by_category_id(26)}, {2, 3})

    def test_reenabling_channel_restores_only_previously_active_rules(self):
        self.channel('toggle')
        for rule_id, status in ((1, 1), (2, 0), (3, 2)):
            self.rule(rule_id, 'toggle', status=status)
        for flag, expected in ((0, [1]), (1, []), (0, [1])):
            with self.sessions.begin() as session:
                session.query(ChannelConfig).filter_by(channel_code='toggle').update({'delete_flag': flag})
            self.assertEqual([r.id for r in get_pricing_rule_by_category_id(2)], expected)
            with self.sessions() as session:
                self.assertEqual([(r.id, r.status) for r in session.query(PricingRule).order_by(PricingRule.id)], [(1, 1), (2, 0), (3, 2)])


if __name__ == '__main__':
    unittest.main()
