"""补卷订单."""
import json

from runtime.errors import BusinessError


def get(conn, record_id):
    if type(record_id) is not str or not record_id:
        raise BusinessError("Missing record ID", 400, code="input")
    row = conn.execute(
        "SELECT * FROM orders WHERE record_id=?",
        (record_id,),
    ).fetchone()
    if row is None:
        raise BusinessError("Unknown 补卷订单", 404, code="not_found")
    return dict(row)


def list_records(conn, body, role):
    limit = body.get("limit", 25)
    after = body.get("after", "")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise BusinessError("limit must be an integer between 1 and 100", 400, code="input")
    if type(after) is not str or len(after) > 64:
        raise BusinessError("after must be a record ID", 400, code="input")
    criterion = body.get('edition_id')
    if 'edition_id' in body:
        if type(criterion) is not str:
            raise BusinessError("edition_id has an invalid value for its filter", 400, code="input")
        rows = conn.execute('SELECT * FROM orders WHERE "edition_id"=? AND record_id>? ORDER BY record_id LIMIT ?', (criterion, after, limit + 1)).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM orders WHERE record_id>? ORDER BY record_id LIMIT ?",
            (after, limit + 1),
        ).fetchall()
    return {"items": [dict(row) for row in rows[:limit]],
            "next": rows[limit - 1]["record_id"] if len(rows) > limit else None}


def history(conn, body, role):
    current = get(conn, body.get("record_id"))
    since, limit = body.get("after_revision", 0), body.get("limit", 25)
    if type(since) is not int or not 0 <= since <= current["revision"]:
        raise BusinessError("Revision cursor is out of range", 400, code="input")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise BusinessError("History limit must be in 1–100", 400, code="input")
    rows = conn.execute(
        "SELECT revision,snapshot,recorded_at FROM orders_revisions "
        "WHERE record_id=? AND revision>? ORDER BY revision LIMIT ?",
        (current["record_id"], since, limit + 1),
    ).fetchall()
    return {
        "record_id": current["record_id"], "revision": current["revision"],
        "history": [{"revision": row["revision"], "recorded_at": row["recorded_at"],
                      "snapshot": json.loads(row["snapshot"])} for row in rows[:limit]],
        "next_revision": rows[limit - 1]["revision"] if len(rows) > limit else None,
    }


def create(conn, body, role):
    record_id = body.get("record_id")
    if type(record_id) is not str or not 1 <= len(record_id.strip()) <= 64:
        raise BusinessError("record_id must identify the source record", 400, code="input")
    record_id = record_id.strip()
    edition_id = body.get('edition_id')
    if type(edition_id) is not str or not conn.execute(
        "SELECT 1 FROM editions WHERE record_id=?", (edition_id,),
    ).fetchone():
        raise BusinessError("Unknown edition_id", 422, code="reference")
    if type(body.get('missing')) is not str:
        raise BusinessError("missing must be text", 400, code="input")
    missing = body['missing'].strip()
    if not 1 <= len(missing) <= 100:
        raise BusinessError("missing length outside 1–100", 400, code="input")
    requested = body.get('requested')
    if type(requested) is not int or not 1 <= requested <= 50:
        raise BusinessError("requested must be an integer in 1–50", 400, code="input")
    if type(body.get('location')) is not str:
        raise BusinessError("location must be text", 400, code="input")
    location = body['location'].strip()
    if not 2 <= len(location) <= 40:
        raise BusinessError("location length outside 2–40", 400, code="input")
    values = dict(edition_id=edition_id, missing=missing, requested=requested, location=location)
    previous = conn.execute("SELECT * FROM orders WHERE record_id=?", (record_id,)).fetchone()
    if previous:
        if any(previous[key] != value for key, value in values.items()):
            raise BusinessError("Record ID already identifies different data", code="duplicate")
        return dict(previous)
    validate(conn, values)
    conn.execute(
        'INSERT INTO orders ("record_id", "edition_id", "missing", "requested", "location") VALUES (?, ?, ?, ?, ?)',
        (record_id, edition_id, missing, requested, location),
    )
    return get(conn, record_id)


from domain import edition,series,compat,stock

def volume_set(text):
    try:
        pieces=text.split(',')
        values=[int(part) for part in pieces]
        if any(str(n)!=part for n,part in zip(values,pieces)) or len(set(values))!=len(values):
            raise ValueError
        return sorted(values)
    except ValueError:
        raise BusinessError('Use unique comma-separated volume numbers',422,code='missing') from None

def validate(conn,value):
    item=edition.get(conn,value['edition_id'])
    parent=series.get(conn,item['series_id'])
    if not all(1<=n<=parent['volumes'] for n in volume_set(value['missing'])):
        raise BusinessError('Missing volume outside book series',422,code='missing')

def plan(conn,body,role):
    order=get(conn,body.get('record_id'))
    allowed=compat.candidates(conn,{'record_id':order['edition_id']},role)['editions']
    batches=[item for key in allowed for item in stock.choices(conn,{'edition_id':key},role)['items']]
    chosen=[]; unsupplied=[]
    for number in volume_set(order['missing']):
        candidates=[row for row in batches if row['volume']==number]
        candidates.sort(key=lambda row:(row['edition_id']!=order['edition_id'],row['location']!=order['location'],-row['quantity'],row['record_id']))
        remaining=order['requested']
        for available in candidates:
            take=min(available['quantity'],remaining)
            chosen.append({'stock':available['record_id'],'volume':number,'quantity':take,'revision':available['revision']})
            remaining-=take
            if remaining==0:
                break
        if remaining:
            unsupplied.append({'volume':number,'quantity':remaining})
    return {'order':order['record_id'],'ready':not unsupplied,'lines':chosen,'unsupplied':unsupplied,'editions':allowed}
