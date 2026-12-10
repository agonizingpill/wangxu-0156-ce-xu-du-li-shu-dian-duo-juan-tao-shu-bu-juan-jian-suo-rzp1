from runtime.dispatch import invoke
from runtime.errors import BusinessError
from tests.support import ServiceCase, contains


class WorkflowTests(ServiceCase):
    def test_series_retirement_propagates(self):
        result = invoke('retire-series', {'record_id': 's1', 'expected': 1}, 'admin', self.database)
        contains(self, result, {'status': 'retired'})
        result = invoke('edition-availability', {'record_id': 'e1'}, 'viewer', self.database)
        contains(self, result, {'available': False})
        result = invoke('stock-options', {'edition_id': 'e1'}, 'viewer', self.database)
        contains(self, result, {'items': []})
        result = invoke('calculate-replacement', {'record_id': 'o1'}, 'viewer', self.database)
        contains(self, result, {'ready': False, 'lines': []})

