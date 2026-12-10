from runtime.dispatch import invoke
from runtime.errors import BusinessError
from tests.support import ServiceCase, contains


class FittingTests(ServiceCase):
    def open_session(self, record_id='f1', seats=24, base='e1'):
        return invoke('open-fitting', {'record_id': record_id, 'series_id': 's1',
                                       'base_edition_id': base, 'seats': seats},
                      'operator', self.database)

    def claim_all(self, session_id='f1', seats=24):
        return [invoke('claim-sample', {'session_id': session_id, 'seat': seat},
                       'operator', self.database) for seat in range(1, seats + 1)]

    def test_session_record_saved(self):
        result = self.open_session()
        contains(self, result, {'record_id': 'f1', 'series_id': 's1',
                                'base_edition_id': 'e1', 'seats': 24, 'revision': 1})
        result = invoke('list-fitting', {'series_id': 's1'}, 'viewer', self.database)
        contains(self, result, {'items': [{'record_id': 'f1', 'seats': 24}]})

    def test_round_robin_splits_two_editions_evenly(self):
        # 朴素地总取排序第一的替版会让第二版无人翻阅；轮询必须两版各 12。
        self.open_session()
        claims = self.claim_all()
        editions = [item['edition_id'] for item in claims]
        self.assertEqual(editions.count('e1'), 12)
        self.assertEqual(editions.count('e2'), 12)
        result = invoke('fitting-results', {'session_id': 'f1'}, 'viewer', self.database)
        contains(self, result, {'claimed': 24,
                                'per_edition': [{'edition_id': 'e1', 'count': 12},
                                                {'edition_id': 'e2', 'count': 12}]})

    def test_seat_number_and_table_layout(self):
        # 每场 12 桌，每桌两人，席号相邻者同桌。
        self.open_session()
        claims = self.claim_all()
        self.assertEqual([item['seat'] for item in claims], list(range(1, 25)))
        self.assertEqual([item['table_no'] for item in claims],
                         [number for number in range(1, 13) for _ in range(2)])
        # 席 1、2 同桌且看不同版，可对比哪版翻开更平。
        self.assertNotEqual(claims[0]['edition_id'], claims[1]['edition_id'])

    def test_claim_replay_does_not_take_the_seat_again(self):
        self.open_session()
        first = invoke('claim-sample', {'session_id': 'f1', 'seat': 7},
                       'operator', self.database)
        contains(self, first, {'seat': 7, 'replayed': False})
        second = invoke('claim-sample', {'session_id': 'f1', 'seat': 7},
                        'operator', self.database)
        contains(self, second, {'seat': 7, 'edition_id': first['edition_id'], 'replayed': True})
        result = invoke('fitting-results', {'session_id': 'f1'}, 'viewer', self.database)
        self.assertEqual(result['claimed'], 1)

    def test_request_key_replay_is_idempotent(self):
        self.open_session()
        body = {'session_id': 'f1', 'seat': 3}
        first = invoke('claim-sample', body, 'operator', self.database, request_key='k-3')
        second = invoke('claim-sample', body, 'operator', self.database, request_key='k-3')
        self.assertEqual(first, second)
        with self.assertRaises(BusinessError) as rejected:
            invoke('claim-sample', {'session_id': 'f1', 'seat': 4}, 'operator',
                   self.database, request_key='k-3')
        self.assertEqual(rejected.exception.code, 'business_rule')

    def test_revoked_relation_only_affects_remaining_seats(self):
        self.open_session()
        early = [invoke('claim-sample', {'session_id': 'f1', 'seat': seat},
                        'operator', self.database) for seat in range(1, 5)]
        self.assertEqual([item['edition_id'] for item in early], ['e1', 'e2', 'e1', 'e2'])
        # 开场后收到 e2 的许可撤回记录。
        invoke('revoke-relation', {'record_id': 'c1', 'expected': 1}, 'admin', self.database)
        rest = [invoke('claim-sample', {'session_id': 'f1', 'seat': seat},
                       'operator', self.database) for seat in range(5, 25)]
        self.assertTrue(all(item['edition_id'] == 'e1' for item in rest))
        # 已领席位按原号查到的仍是当时看过的版次，未被追溯改写。
        result = invoke('fitting-results', {'session_id': 'f1'}, 'viewer', self.database)
        by_seat = {item['seat']: item['edition_id'] for item in result['claims']}
        self.assertEqual([by_seat[seat] for seat in range(1, 5)], ['e1', 'e2', 'e1', 'e2'])
        self.assertEqual(result['per_edition'],
                         [{'edition_id': 'e1', 'count': 22}, {'edition_id': 'e2', 'count': 2}])

    def test_withdrawn_edition_is_skipped_live(self):
        self.open_session(seats=4)
        invoke('withdraw-edition', {'record_id': 'e2', 'expected': 1}, 'admin', self.database)
        claims = [invoke('claim-sample', {'session_id': 'f1', 'seat': seat},
                         'operator', self.database) for seat in range(1, 5)]
        self.assertTrue(all(item['edition_id'] == 'e1' for item in claims))

    def test_seat_outside_session_rejected(self):
        self.open_session(seats=4)
        with self.assertRaises(BusinessError) as rejected:
            invoke('claim-sample', {'session_id': 'f1', 'seat': 5}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')
        with self.assertRaises(BusinessError) as rejected:
            invoke('claim-sample', {'session_id': 'f1', 'seat': 0}, 'operator', self.database)
        self.assertEqual(rejected.exception.code, 'input')

    def test_claim_requires_write_role(self):
        self.open_session()
        with self.assertRaises(BusinessError) as rejected:
            invoke('claim-sample', {'session_id': 'f1', 'seat': 1}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 403)
        self.assertEqual(rejected.exception.code, 'forbidden')

    def test_open_requires_known_series_and_edition(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('open-fitting', {'record_id': 'f-x', 'series_id': 'nope',
                                    'base_edition_id': 'e1', 'seats': 4}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 422)
        self.assertEqual(rejected.exception.code, 'reference')

    def test_open_rejects_edition_from_other_series(self):
        invoke('register-series', {'record_id': 's2', 'name': 'Other Set',
                                   'volumes': 3, 'language': 'en', 'status': 'active'},
               'admin', self.database)
        with self.assertRaises(BusinessError) as rejected:
            invoke('open-fitting', {'record_id': 'f-x', 'series_id': 's2',
                                    'base_edition_id': 'e1', 'seats': 4}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 422)
        self.assertEqual(rejected.exception.code, 'series')

    def test_open_replay_is_idempotent(self):
        first = self.open_session()
        second = self.open_session()
        contains(self, second, {'record_id': 'f1', 'revision': first['revision']})

    def test_session_id_cannot_be_reassigned(self):
        self.open_session()
        with self.assertRaises(BusinessError) as rejected:
            invoke('open-fitting', {'record_id': 'f1', 'series_id': 's1',
                                    'base_edition_id': 'e1', 'seats': 20}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 409)
        self.assertEqual(rejected.exception.code, 'duplicate')

    def test_history_records_creation(self):
        self.open_session()
        result = invoke('history-fitting', {'record_id': 'f1'}, 'operator', self.database)
        contains(self, result, {'revision': 1, 'next_revision': None,
                                'history': [{'revision': 1,
                                             'snapshot': {'series_id': 's1',
                                                          'base_edition_id': 'e1', 'seats': 24}}]})

    def test_history_requires_write_role(self):
        self.open_session()
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-fitting', {'record_id': 'f1'}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 403)

    def test_query_validation_matches_other_domains(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-fitting', {'limit': True}, 'viewer', self.database)
        self.assertEqual(rejected.exception.code, 'input')
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-fitting', {'series_id': 99}, 'viewer', self.database)
        self.assertEqual(rejected.exception.code, 'input')
        with self.assertRaises(BusinessError) as rejected:
            invoke('fitting-results', {'session_id': 'missing'}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 404)
        self.assertEqual(rejected.exception.code, 'not_found')

    def test_single_claim_memory_does_not_scale_with_catalog(self):
        # 登记 96 种获准替版（基准自身 + 95 个候选），本场只带其中两种到场。
        self.open_session(seats=24)
        invoke('register-series', {'record_id': 's9', 'name': 'Big Catalog',
                                   'volumes': 2, 'language': 'zh', 'status': 'active'},
               'admin', self.database)
        invoke('register-edition', {'record_id': 'b0', 'series_id': 's9',
                                    'binding': 'cloth', 'height': 200,
                                    'print_year': 2000, 'status': 'active'},
               'operator', self.database)
        for index in range(1, 96):
            invoke('register-edition', {'record_id': f'b{index}', 'series_id': 's9',
                                        'binding': 'cloth', 'height': 200,
                                        'print_year': 2000 + index, 'status': 'active'},
                   'operator', self.database)
            invoke('bind-editions', {'record_id': f'cb{index}', 'base_id': 'b0',
                                     'candidate_id': f'b{index}', 'condition': 'matching',
                                     'status': 'allowed'}, 'admin', self.database)
        invoke('open-fitting', {'record_id': 'f9', 'series_id': 's9',
                                'base_edition_id': 'b0', 'seats': 24},
               'operator', self.database)
        import tracemalloc
        tracemalloc.start()
        invoke('claim-sample', {'session_id': 'f9', 'seat': 1}, 'operator', self.database)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        self.assertLess(peak, 24 * 1024)
