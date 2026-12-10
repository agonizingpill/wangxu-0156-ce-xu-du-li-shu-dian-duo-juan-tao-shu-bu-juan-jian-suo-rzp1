from runtime.dispatch import invoke
from runtime.errors import BusinessError
from tests.support import ServiceCase, contains


class EditionTests(ServiceCase):
    def test_source_record_saved(self):
        result = invoke('register-edition', {'record_id': 'e3', 'series_id': 's1', 'binding': 'cloth', 'height': 240, 'print_year': 2026, 'status': 'active'}, 'operator', self.database)
        contains(self, result, {'record_id': 'e3', 'series_id': 's1', 'binding': 'cloth', 'height': 240, 'print_year': 2026, 'status': 'active'})
        result = invoke('edition-availability', {'record_id': 'e3'}, 'viewer', self.database)
        contains(self, result, {'available': True})

    def test_source_replay_is_idempotent(self):
        result = invoke('register-edition', {'record_id': 'e3', 'series_id': 's1', 'binding': 'cloth', 'height': 240, 'print_year': 2026, 'status': 'active'}, 'operator', self.database)
        contains(self, result, {'revision': 1})
        result = invoke('register-edition', {'record_id': 'e3', 'series_id': 's1', 'binding': 'cloth', 'height': 240, 'print_year': 2026, 'status': 'active'}, 'operator', self.database)
        contains(self, result, {'revision': 1})

    def test_invalid_source_value(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('register-edition', {'record_id': 'e3', 'series_id': 's1', 'binding': 'cloth', 'height': 99, 'print_year': 2026, 'status': 'active'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')

    def test_source_write_requires_editor(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('register-edition', {'record_id': 'e3-denied', 'series_id': 's1', 'binding': 'cloth', 'height': 240, 'print_year': 2026, 'status': 'active'}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 403)
        self.assertEqual(rejected.exception.code, 'forbidden')

    def test_retired_series_voids_edition(self):
        result = invoke('retire-series', {'record_id': 's1', 'expected': 1}, 'admin', self.database)
        contains(self, result, {'status': 'retired'})
        result = invoke('edition-availability', {'record_id': 'e1'}, 'viewer', self.database)
        contains(self, result, {'available': False, 'series_revision': 2})

    def test_withdrawal_voids_edition(self):
        result = invoke('withdraw-edition', {'record_id': 'e1', 'expected': 1}, 'admin', self.database)
        contains(self, result, {'status': 'withdrawn'})
        result = invoke('edition-availability', {'record_id': 'e1'}, 'viewer', self.database)
        contains(self, result, {'available': False})

    def test_history_requires_write_role(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-edition', {'record_id': 'e3'}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 403)
        self.assertEqual(rejected.exception.code, 'forbidden')

    def test_new_record_has_history(self):
        result = invoke('register-edition', {'record_id': 'e3', 'series_id': 's1', 'binding': 'cloth', 'height': 240, 'print_year': 2026, 'status': 'active'}, 'operator', self.database)
        contains(self, result, {'record_id': 'e3', 'revision': 1})
        result = invoke('history-edition', {'record_id': 'e3'}, 'operator', self.database)
        contains(self, result, {'revision': 1, 'next_revision': None, 'history': [{'revision': 1, 'snapshot': {'series_id': 's1', 'binding': 'cloth', 'height': 240, 'print_year': 2026, 'status': 'active'}}]})
        result = invoke('history-edition', {'record_id': 'e3', 'after_revision': 1}, 'operator', self.database)
        contains(self, result, {'history': []})

    def test_partition_filter_rejects_non_value(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-edition', {'series_id': True}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')
        result = invoke('list-edition', {'series_id': 's1', 'after': 'zzzz'}, 'viewer', self.database)
        contains(self, result, {'items': [], 'next': None})

    def test_query_cursor_rejects_boolean(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-edition', {'limit': True}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-edition', {'after': []}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')

    def test_read_missing_record_denied(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-edition', {'record_id': 'unregistered-id'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 404)
        self.assertEqual(rejected.exception.code, 'not_found')

    def test_history_page_boundary(self):
        result = invoke('register-edition', {'record_id': 'e3', 'series_id': 's1', 'binding': 'cloth', 'height': 240, 'print_year': 2026, 'status': 'active'}, 'operator', self.database)
        contains(self, result, {'revision': 1})
        result = invoke('history-edition', {'record_id': 'e3', 'limit': 1}, 'operator', self.database)
        contains(self, result, {'next_revision': None})
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-edition', {'record_id': 'e3', 'after_revision': 2}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')

    def test_source_id_cannot_be_reassigned(self):
        result = invoke('register-edition', {'record_id': 'e3', 'series_id': 's1', 'binding': 'cloth', 'height': 240, 'print_year': 2026, 'status': 'active'}, 'operator', self.database)
        contains(self, result, {'revision': 1})
        with self.assertRaises(BusinessError) as rejected:
            invoke('register-edition', {'record_id': 'e3', 'series_id': 's1', 'binding': 'paper', 'height': 240, 'print_year': 2026, 'status': 'active'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 409)
        self.assertEqual(rejected.exception.code, 'duplicate')

