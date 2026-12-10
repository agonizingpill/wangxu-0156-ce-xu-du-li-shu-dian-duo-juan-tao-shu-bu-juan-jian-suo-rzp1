"""装帧版次."""
import json

from runtime.errors import BusinessError


def get(conn, record_id):
    if type(record_id) is not str or not record_id:
        raise BusinessError("Missing record ID", 400, code="input")
    row = conn.execute(
        "SELECT * FROM editions WHERE record_id=?",
        (record_id,),
    ).fetchone()
    if row is None:
        raise BusinessError("Unknown 装帧版次", 404, code="not_found")
    return dict(row)


def list_records(conn, body, role):
    limit = body.get("limit", 25)
    after = body.get("after", "")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise BusinessError("limit must be an integer between 1 and 100", 400, code="input")
    if type(after) is not str or len(after) > 64:
        raise BusinessError("after must be a record ID", 400, code="input")
    criterion = body.get('series_id')
    if 'series_id' in body:
        if type(criterion) is not str:
            raise BusinessError("series_id has an invalid value for its filter", 400, code="input")
        rows = conn.execute('SELECT * FROM editions WHERE "series_id"=? AND record_id>? ORDER BY record_id LIMIT ?', (criterion, after, limit + 1)).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM editions WHERE record_id>? ORDER BY record_id LIMIT ?",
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
        "SELECT revision,snapshot,recorded_at FROM editions_revisions "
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
    series_id = body.get('series_id')
    if type(series_id) is not str or not conn.execute(
        "SELECT 1 FROM series WHERE record_id=?", (series_id,),
    ).fetchone():
        raise BusinessError("Unknown series_id", 422, code="reference")
    binding = body.get('binding')
    if binding not in ('cloth', 'paper', 'leather'):
        raise BusinessError("binding is outside its supported vocabulary", 400, code="input")
    height = body.get('height')
    if type(height) is not int or not 100 <= height <= 400:
        raise BusinessError("height must be an integer in 100–400", 400, code="input")
    print_year = body.get('print_year')
    if type(print_year) is not int or not 1900 <= print_year <= 2100:
        raise BusinessError("print_year must be an integer in 1900–2100", 400, code="input")
    status = body.get('status')
    if status not in ('active', 'withdrawn'):
        raise BusinessError("status is outside its supported vocabulary", 400, code="input")
    values = dict(series_id=series_id, binding=binding, height=height, print_year=print_year, status=status)
    previous = conn.execute("SELECT * FROM editions WHERE record_id=?", (record_id,)).fetchone()
    if previous:
        if any(previous[key] != value for key, value in values.items()):
            raise BusinessError("Record ID already identifies different data", code="duplicate")
        return dict(previous)
    validate(conn, values)
    conn.execute(
        'INSERT INTO editions ("record_id", "series_id", "binding", "height", "print_year", "status") VALUES (?, ?, ?, ?, ?, ?)',
        (record_id, series_id, binding, height, print_year, status),
    )
    return get(conn, record_id)


from domain import series

def validate(conn,value):
    parent=series.get(conn,value['series_id'])
    if parent['status']!='active' or value['status']!='active':
        raise BusinessError('Edition needs an active series',422,code='edition')
    if conn.execute('SELECT 1 FROM editions WHERE series_id=? AND binding=? AND height=? AND print_year=?',
                    (value['series_id'],value['binding'],value['height'],value['print_year'])).fetchone():
        raise BusinessError('Duplicate edition fingerprint',code='fingerprint')

def inspect(conn,body,role):
    row=get(conn,body.get('record_id'))
    parent=series.get(conn,row['series_id'])
    return {'available':row['status']=='active' and parent['status']=='active', 'series_revision':parent['revision'],'revision':row['revision']}

def withdraw(conn,body,role):
    row=get(conn,body.get('record_id'))
    if row['revision']!=body.get('expected'):
        raise BusinessError('Edition changed',code='stale')
    if row['status']=='active':
        conn.execute("UPDATE editions SET status='withdrawn',revision=revision+1 WHERE record_id=?",(row['record_id'],))
    return get(conn,row['record_id'])
