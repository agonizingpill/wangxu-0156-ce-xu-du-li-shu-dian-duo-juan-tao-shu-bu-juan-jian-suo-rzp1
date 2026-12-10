"""Operations exposed to the HTTP and local CLI dispatchers."""
from domain import series, edition, stock, compat, order, fitting

OPERATIONS = {
    'adjust-volume': (stock.adjust, ("admin", "operator")),
    'bind-editions': (compat.create, ("admin",)),
    'calculate-replacement': (order.plan, ("admin", "operator", "viewer")),
    'claim-sample': (fitting.claim, ("admin", "operator")),
    'compatible-editions': (compat.candidates, ("admin", "operator", "viewer")),
    'edition-availability': (edition.inspect, ("admin", "operator", "viewer")),
    'fitting-results': (fitting.results, ("admin", "operator", "viewer")),
    'history-compat': (compat.history, ("admin", "operator")),
    'history-edition': (edition.history, ("admin", "operator")),
    'history-fitting': (fitting.history, ("admin", "operator")),
    'history-order': (order.history, ("admin", "operator")),
    'history-series': (series.history, ("admin", "operator")),
    'history-stock': (stock.history, ("admin", "operator")),
    'list-compat': (compat.list_records, ("admin", "operator", "viewer")),
    'list-edition': (edition.list_records, ("admin", "operator", "viewer")),
    'list-fitting': (fitting.list_records, ("admin", "operator", "viewer")),
    'list-order': (order.list_records, ("admin", "operator", "viewer")),
    'list-series': (series.list_records, ("admin", "operator", "viewer")),
    'list-stock': (stock.list_records, ("admin", "operator", "viewer")),
    'open-fitting': (fitting.create, ("admin", "operator")),
    'open-order': (order.create, ("admin", "operator")),
    'receive-volume': (stock.create, ("admin", "operator")),
    'register-edition': (edition.create, ("admin", "operator")),
    'register-series': (series.create, ("admin",)),
    'retire-series': (series.retire, ("admin",)),
    'revoke-relation': (compat.revoke, ("admin",)),
    'series-volumes': (series.catalogue, ("admin", "operator", "viewer")),
    'stock-options': (stock.choices, ("admin", "operator", "viewer")),
    'withdraw-edition': (edition.withdraw, ("admin",)),
}

NO_REPLAY = ('calculate-replacement', 'compatible-editions', 'edition-availability', 'fitting-results', 'history-compat', 'history-edition', 'history-fitting', 'history-order', 'history-series', 'history-stock', 'list-compat', 'list-edition', 'list-fitting', 'list-order', 'list-series', 'list-stock', 'series-volumes', 'stock-options')
