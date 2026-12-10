from runtime.dispatch import invoke
from runtime.errors import BusinessError
from tests.support import ServiceCase, contains


class SeriesTests(ServiceCase):
    def test_source_record_saved(self):
        result = invoke('register-series', {'record_id': 's2', 'name': '城北地景', 'volumes': 4, 'language': 'zh', 'status': 'active'}, 'admin', self.database)
        contains(self, result, {'record_id': 's2', 'name': '城北地景', 'volumes': 4, 'language': 'zh', 'status': 'active'})
        result = invoke('series-volumes', {'record_id': 's2'}, 'viewer', self.database)
        contains(self, result, {'volumes': [1, 2, 3, 4]})

    def test_source_replay_is_idempotent(self):
        result = invoke('register-series', {'record_id': 's2', 'name': '城北地景', 'volumes': 4, 'language': 'zh', 'status': 'active'}, 'admin', self.database)
        contains(self, result, {'revision': 1})
        result = invoke('register-series', {'record_id': 's2', 'name': '城北地景', 'volumes': 4, 'language': 'zh', 'status': 'active'}, 'admin', self.database)
        contains(self, result, {'revision': 1})

    def test_invalid_source_value(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('register-series', {'record_id': 's2', 'name': '城北地景', 'volumes': 1, 'language': 'zh', 'status': 'active'}, 'admin', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')

    def test_source_write_requires_editor(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('register-series', {'record_id': 's2-denied', 'name': '城北地景', 'volumes': 4, 'language': 'zh', 'status': 'active'}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 403)
        self.assertEqual(rejected.exception.code, 'forbidden')

    def test_retirement_empties_coverage(self):
        result = invoke('retire-series', {'record_id': 's1', 'expected': 1}, 'admin', self.database)
        contains(self, result, {'status': 'retired'})
        result = invoke('series-volumes', {'record_id': 's1'}, 'viewer', self.database)
        contains(self, result, {'volumes': []})

    def test_duplicate_catalogue(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('register-series', {'record_id': 'dup', 'name': '城南地景', 'volumes': 4, 'language': 'zh', 'status': 'active'}, 'admin', self.database)
        self.assertEqual(rejected.exception.status, 409)
        self.assertEqual(rejected.exception.code, 'duplicate_series')

    def test_history_requires_write_role(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-series', {'record_id': 's2'}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 403)
        self.assertEqual(rejected.exception.code, 'forbidden')

    def test_new_record_has_history(self):
        result = invoke('register-series', {'record_id': 's2', 'name': '城北地景', 'volumes': 4, 'language': 'zh', 'status': 'active'}, 'admin', self.database)
        contains(self, result, {'record_id': 's2', 'revision': 1})
        result = invoke('history-series', {'record_id': 's2'}, 'operator', self.database)
        contains(self, result, {'revision': 1, 'next_revision': None, 'history': [{'revision': 1, 'snapshot': {'name': '城北地景', 'volumes': 4, 'language': 'zh', 'status': 'active'}}]})
        result = invoke('history-series', {'record_id': 's2', 'after_revision': 1}, 'operator', self.database)
        contains(self, result, {'history': []})

    def test_partition_filter_rejects_non_value(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-series', {'name': True}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')
        result = invoke('list-series', {'name': '城北地景', 'after': 'zzzz'}, 'viewer', self.database)
        contains(self, result, {'items': [], 'next': None})

    def test_query_cursor_rejects_boolean(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-series', {'limit': True}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-series', {'after': []}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')

    def test_read_missing_record_denied(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-series', {'record_id': 'unregistered-id'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 404)
        self.assertEqual(rejected.exception.code, 'not_found')

    def test_history_page_boundary(self):
        result = invoke('register-series', {'record_id': 's2', 'name': '城北地景', 'volumes': 4, 'language': 'zh', 'status': 'active'}, 'admin', self.database)
        contains(self, result, {'revision': 1})
        result = invoke('history-series', {'record_id': 's2', 'limit': 1}, 'operator', self.database)
        contains(self, result, {'next_revision': None})
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-series', {'record_id': 's2', 'after_revision': 2}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')

    def test_source_id_cannot_be_reassigned(self):
        result = invoke('register-series', {'record_id': 's2', 'name': '城北地景', 'volumes': 4, 'language': 'zh', 'status': 'active'}, 'admin', self.database)
        contains(self, result, {'revision': 1})
        with self.assertRaises(BusinessError) as rejected:
            invoke('register-series', {'record_id': 's2', 'name': '城北地景x', 'volumes': 4, 'language': 'zh', 'status': 'active'}, 'admin', self.database)
        self.assertEqual(rejected.exception.status, 409)
        self.assertEqual(rejected.exception.code, 'duplicate')

