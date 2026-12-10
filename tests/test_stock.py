from runtime.dispatch import invoke
from runtime.errors import BusinessError
from tests.support import ServiceCase, contains


class StockTests(ServiceCase):
    def test_source_record_saved(self):
        result = invoke('receive-volume', {'record_id': 'b3', 'edition_id': 'e1', 'volume': 3, 'location': 'west', 'quantity': 3, 'status': 'sellable'}, 'operator', self.database)
        contains(self, result, {'record_id': 'b3', 'edition_id': 'e1', 'volume': 3, 'location': 'west', 'quantity': 3, 'status': 'sellable'})

    def test_source_replay_is_idempotent(self):
        result = invoke('receive-volume', {'record_id': 'b3', 'edition_id': 'e1', 'volume': 3, 'location': 'west', 'quantity': 3, 'status': 'sellable'}, 'operator', self.database)
        contains(self, result, {'revision': 1})
        result = invoke('receive-volume', {'record_id': 'b3', 'edition_id': 'e1', 'volume': 3, 'location': 'west', 'quantity': 3, 'status': 'sellable'}, 'operator', self.database)
        contains(self, result, {'revision': 1})

    def test_invalid_source_value(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('receive-volume', {'record_id': 'b3', 'edition_id': 'e1', 'volume': 29, 'location': 'west', 'quantity': 3, 'status': 'sellable'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 422)
        self.assertEqual(rejected.exception.code, 'volume')

    def test_source_write_requires_editor(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('receive-volume', {'record_id': 'b3-denied', 'edition_id': 'e1', 'volume': 3, 'location': 'west', 'quantity': 3, 'status': 'sellable'}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 403)
        self.assertEqual(rejected.exception.code, 'forbidden')

    def test_held_stock_not_visible(self):
        result = invoke('adjust-volume', {'record_id': 'b1', 'expected': 1, 'quantity': 3, 'status': 'held'}, 'operator', self.database)
        contains(self, result, {'revision': 2})
        result = invoke('stock-options', {'edition_id': 'e1'}, 'viewer', self.database)
        contains(self, result, {'items': []})

    def test_rejects_stale_quantity(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('adjust-volume', {'record_id': 'b1', 'expected': 2, 'quantity': 0, 'status': 'held'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 409)
        self.assertEqual(rejected.exception.code, 'stale')

    def test_history_requires_write_role(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-stock', {'record_id': 'b3'}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 403)
        self.assertEqual(rejected.exception.code, 'forbidden')

    def test_new_record_has_history(self):
        result = invoke('receive-volume', {'record_id': 'b3', 'edition_id': 'e1', 'volume': 3, 'location': 'west', 'quantity': 3, 'status': 'sellable'}, 'operator', self.database)
        contains(self, result, {'record_id': 'b3', 'revision': 1})
        result = invoke('history-stock', {'record_id': 'b3'}, 'operator', self.database)
        contains(self, result, {'revision': 1, 'next_revision': None, 'history': [{'revision': 1, 'snapshot': {'edition_id': 'e1', 'volume': 3, 'location': 'west', 'quantity': 3, 'status': 'sellable'}}]})
        result = invoke('history-stock', {'record_id': 'b3', 'after_revision': 1}, 'operator', self.database)
        contains(self, result, {'history': []})

    def test_partition_filter_rejects_non_value(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-stock', {'edition_id': True}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')
        result = invoke('list-stock', {'edition_id': 'e1', 'after': 'zzzz'}, 'viewer', self.database)
        contains(self, result, {'items': [], 'next': None})

    def test_query_cursor_rejects_boolean(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-stock', {'limit': True}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-stock', {'after': []}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')

    def test_read_missing_record_denied(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-stock', {'record_id': 'unregistered-id'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 404)
        self.assertEqual(rejected.exception.code, 'not_found')

    def test_history_page_boundary(self):
        result = invoke('receive-volume', {'record_id': 'b3', 'edition_id': 'e1', 'volume': 3, 'location': 'west', 'quantity': 3, 'status': 'sellable'}, 'operator', self.database)
        contains(self, result, {'revision': 1})
        result = invoke('history-stock', {'record_id': 'b3', 'limit': 1}, 'operator', self.database)
        contains(self, result, {'next_revision': None})
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-stock', {'record_id': 'b3', 'after_revision': 2}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')

    def test_source_id_cannot_be_reassigned(self):
        result = invoke('receive-volume', {'record_id': 'b3', 'edition_id': 'e1', 'volume': 3, 'location': 'west', 'quantity': 3, 'status': 'sellable'}, 'operator', self.database)
        contains(self, result, {'revision': 1})
        with self.assertRaises(BusinessError) as rejected:
            invoke('receive-volume', {'record_id': 'b3', 'edition_id': 'e1', 'volume': 4, 'location': 'west', 'quantity': 3, 'status': 'sellable'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 409)
        self.assertEqual(rejected.exception.code, 'duplicate')

