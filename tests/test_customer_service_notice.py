import unittest

from server_mgr.customer_quote_utils import customer_service_notice


class CustomerServiceNoticeTest(unittest.TestCase):
    def test_only_public_notice_is_selected(self):
        config = {'primary_notice': ' 小件限2米長，特殊服務請與客服核對。 ',
                  'remark': '内部详细条件和成本', 'internal_note': '内部记录'}
        self.assertEqual(customer_service_notice(config), '小件限2米長，特殊服務請與客服核對。')

    def test_missing_or_disabled_config_never_falls_back_to_internal_notes(self):
        for config in [None, '', 'bad-json', {'remark': '内部成本'}, {'primary_notice': None},
                       {'enabled': False, 'primary_notice': '不应显示'}]:
            with self.subTest(config=config):
                self.assertEqual(customer_service_notice(config), '')


if __name__ == '__main__':
    unittest.main()
