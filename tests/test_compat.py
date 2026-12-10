from runtime.dispatch import invoke
from runtime.errors import BusinessError
from tests.support import ServiceCase, contains


class CompatTests(ServiceCase):
    def test_source_record_saved(self):
        result = invoke('bind-editions', {'record_id': 'c2', 'base_id': 'e2', 'candidate_id': 'e1', 'condition': 'matching', 'status': 'allowed'}, 'admin', self.database)
        contains(self, result, {'record_id': 'c2', 'base_id': 'e2', 'candidate_id': 'e1', 'condition': 'matching', 'status': 'allowed'})
        result = invoke('compatible-editions', {'record_id': 'e2'}, 'viewer', self.database)
        contains(self, result, {'editions': ['e2', 'e1']})

    def test_source_replay_is_idempotent(self):
        result = invoke('bind-editions', {'record_id': 'c2', 'base_id': 'e2', 'candidate_id': 'e1', 'condition': 'matching', 'status': 'allowed'}, 'admin', self.database)
        contains(self, result, {'revision': 1})
        result = invoke('bind-editions', {'record_id': 'c2', 'base_id': 'e2', 'candidate_id': 'e1', 'condition': 'matching', 'status': 'allowed'}, 'admin', self.database)
        contains(self, result, {'revision': 1})

    def test_invalid_source_value(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('bind-editions', {'record_id': 'c2', 'base_id': 'e2', 'candidate_id': 'e2', 'condition': 'matching', 'status': 'allowed'}, 'admin', self.database)
        self.assertEqual(rejected.exception.status, 422)
        self.assertEqual(rejected.exception.code, 'series')

    def test_source_write_requires_editor(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('bind-editions', {'record_id': 'c2-denied', 'base_id': 'e2', 'candidate_id': 'e1', 'condition': 'matching', 'status': 'allowed'}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 403)
        self.assertEqual(rejected.exception.code, 'forbidden')

    def test_revoked_relation_removed(self):
        result = invoke('revoke-relation', {'record_id': 'c1', 'expected': 1}, 'admin', self.database)
        contains(self, result, {'status': 'revoked'})
        result = invoke('compatible-editions', {'record_id': 'e1'}, 'viewer', self.database)
        contains(self, result, {'editions': ['e1']})

    def test_withdrawn_candidate_removed(self):
        result = invoke('withdraw-edition', {'record_id': 'e2', 'expected': 1}, 'admin', self.database)
        contains(self, result, {'status': 'withdrawn'})
        result = invoke('compatible-editions', {'record_id': 'e1'}, 'viewer', self.database)
        contains(self, result, {'editions': ['e1']})

    def test_history_requires_write_role(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-compat', {'record_id': 'c2'}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 403)
        self.assertEqual(rejected.exception.code, 'forbidden')

    def test_new_record_has_history(self):
        result = invoke('bind-editions', {'record_id': 'c2', 'base_id': 'e2', 'candidate_id': 'e1', 'condition': 'matching', 'status': 'allowed'}, 'admin', self.database)
        contains(self, result, {'record_id': 'c2', 'revision': 1})
        result = invoke('history-compat', {'record_id': 'c2'}, 'operator', self.database)
        contains(self, result, {'revision': 1, 'next_revision': None, 'history': [{'revision': 1, 'snapshot': {'base_id': 'e2', 'candidate_id': 'e1', 'condition': 'matching', 'status': 'allowed'}}]})
        result = invoke('history-compat', {'record_id': 'c2', 'after_revision': 1}, 'operator', self.database)
        contains(self, result, {'history': []})

    def test_partition_filter_rejects_non_value(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-compat', {'base_id': True}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')
        result = invoke('list-compat', {'base_id': 'e2', 'after': 'zzzz'}, 'viewer', self.database)
        contains(self, result, {'items': [], 'next': None})

    def test_query_cursor_rejects_boolean(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-compat', {'limit': True}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-compat', {'after': []}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')

    def test_read_missing_record_denied(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-compat', {'record_id': 'unregistered-id'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 404)
        self.assertEqual(rejected.exception.code, 'not_found')

    def test_history_page_boundary(self):
        result = invoke('bind-editions', {'record_id': 'c2', 'base_id': 'e2', 'candidate_id': 'e1', 'condition': 'matching', 'status': 'allowed'}, 'admin', self.database)
        contains(self, result, {'revision': 1})
        result = invoke('history-compat', {'record_id': 'c2', 'limit': 1}, 'operator', self.database)
        contains(self, result, {'next_revision': None})
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-compat', {'record_id': 'c2', 'after_revision': 2}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')

    def test_source_id_cannot_be_reassigned(self):
        result = invoke('bind-editions', {'record_id': 'c2', 'base_id': 'e2', 'candidate_id': 'e1', 'condition': 'matching', 'status': 'allowed'}, 'admin', self.database)
        contains(self, result, {'revision': 1})
        with self.assertRaises(BusinessError) as rejected:
            invoke('bind-editions', {'record_id': 'c2', 'base_id': 'e2', 'candidate_id': 'e1', 'condition': 'display_only', 'status': 'allowed'}, 'admin', self.database)
        self.assertEqual(rejected.exception.status, 409)
        self.assertEqual(rejected.exception.code, 'duplicate')

