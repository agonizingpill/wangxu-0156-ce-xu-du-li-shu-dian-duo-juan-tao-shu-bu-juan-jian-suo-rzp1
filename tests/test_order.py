from runtime.dispatch import invoke
from runtime.errors import BusinessError
from tests.support import ServiceCase, contains


class OrderTests(ServiceCase):
    def test_source_record_saved(self):
        result = invoke('open-order', {'record_id': 'o2', 'edition_id': 'e1', 'missing': '2', 'requested': 2, 'location': 'west'}, 'operator', self.database)
        contains(self, result, {'record_id': 'o2', 'edition_id': 'e1', 'missing': '2', 'requested': 2, 'location': 'west'})
        result = invoke('calculate-replacement', {'record_id': 'o2'}, 'viewer', self.database)
        contains(self, result, {'ready': True, 'lines': [{'stock': 'b1', 'volume': 2, 'quantity': 2}]})

    def test_source_replay_is_idempotent(self):
        result = invoke('open-order', {'record_id': 'o2', 'edition_id': 'e1', 'missing': '2', 'requested': 2, 'location': 'west'}, 'operator', self.database)
        contains(self, result, {'revision': 1})
        result = invoke('open-order', {'record_id': 'o2', 'edition_id': 'e1', 'missing': '2', 'requested': 2, 'location': 'west'}, 'operator', self.database)
        contains(self, result, {'revision': 1})

    def test_invalid_source_value(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('open-order', {'record_id': 'o2', 'edition_id': 'e1', 'missing': '2,2', 'requested': 2, 'location': 'west'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 422)
        self.assertEqual(rejected.exception.code, 'missing')

    def test_source_write_requires_editor(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('open-order', {'record_id': 'o2-denied', 'edition_id': 'e1', 'missing': '2', 'requested': 2, 'location': 'west'}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 403)
        self.assertEqual(rejected.exception.code, 'forbidden')

    def test_hold_propagates_to_order(self):
        result = invoke('adjust-volume', {'record_id': 'b1', 'expected': 1, 'quantity': 3, 'status': 'held'}, 'operator', self.database)
        contains(self, result, {'status': 'held'})
        result = invoke('calculate-replacement', {'record_id': 'o1'}, 'viewer', self.database)
        contains(self, result, {'ready': False, 'unsupplied': [{'volume': 2, 'quantity': 2}]})

    def test_compatibility_revoked(self):
        result = invoke('revoke-relation', {'record_id': 'c1', 'expected': 1}, 'admin', self.database)
        contains(self, result, {'status': 'revoked'})
        result = invoke('calculate-replacement', {'record_id': 'o1'}, 'viewer', self.database)
        contains(self, result, {'ready': False, 'unsupplied': [{'volume': 4, 'quantity': 2}]})

    def test_history_requires_write_role(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-order', {'record_id': 'o2'}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 403)
        self.assertEqual(rejected.exception.code, 'forbidden')

    def test_new_record_has_history(self):
        result = invoke('open-order', {'record_id': 'o2', 'edition_id': 'e1', 'missing': '2', 'requested': 2, 'location': 'west'}, 'operator', self.database)
        contains(self, result, {'record_id': 'o2', 'revision': 1})
        result = invoke('history-order', {'record_id': 'o2'}, 'operator', self.database)
        contains(self, result, {'revision': 1, 'next_revision': None, 'history': [{'revision': 1, 'snapshot': {'edition_id': 'e1', 'missing': '2', 'requested': 2, 'location': 'west'}}]})
        result = invoke('history-order', {'record_id': 'o2', 'after_revision': 1}, 'operator', self.database)
        contains(self, result, {'history': []})

    def test_partition_filter_rejects_non_value(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-order', {'edition_id': True}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')
        result = invoke('list-order', {'edition_id': 'e1', 'after': 'zzzz'}, 'viewer', self.database)
        contains(self, result, {'items': [], 'next': None})

    def test_query_cursor_rejects_boolean(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-order', {'limit': True}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-order', {'after': []}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')

    def test_read_missing_record_denied(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-order', {'record_id': 'unregistered-id'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 404)
        self.assertEqual(rejected.exception.code, 'not_found')

    def test_history_page_boundary(self):
        result = invoke('open-order', {'record_id': 'o2', 'edition_id': 'e1', 'missing': '2', 'requested': 2, 'location': 'west'}, 'operator', self.database)
        contains(self, result, {'revision': 1})
        result = invoke('history-order', {'record_id': 'o2', 'limit': 1}, 'operator', self.database)
        contains(self, result, {'next_revision': None})
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-order', {'record_id': 'o2', 'after_revision': 2}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')

    def test_source_id_cannot_be_reassigned(self):
        result = invoke('open-order', {'record_id': 'o2', 'edition_id': 'e1', 'missing': '2', 'requested': 2, 'location': 'west'}, 'operator', self.database)
        contains(self, result, {'revision': 1})
        with self.assertRaises(BusinessError) as rejected:
            invoke('open-order', {'record_id': 'o2', 'edition_id': 'e1', 'missing': '2x', 'requested': 2, 'location': 'west'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 409)
        self.assertEqual(rejected.exception.code, 'duplicate')

