"""卷册货位."""
import json

from runtime.errors import BusinessError


def get(conn, record_id):
    if type(record_id) is not str or not record_id:
        raise BusinessError("Missing record ID", 400, code="input")
    row = conn.execute(
        "SELECT * FROM stocks WHERE record_id=?",
        (record_id,),
    ).fetchone()
    if row is None:
        raise BusinessError("Unknown 卷册货位", 404, code="not_found")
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
        rows = conn.execute('SELECT * FROM stocks WHERE "edition_id"=? AND record_id>? ORDER BY record_id LIMIT ?', (criterion, after, limit + 1)).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM stocks WHERE record_id>? ORDER BY record_id LIMIT ?",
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
        "SELECT revision,snapshot,recorded_at FROM stocks_revisions "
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
    volume = body.get('volume')
    if type(volume) is not int or not 1 <= volume <= 30:
        raise BusinessError("volume must be an integer in 1–30", 400, code="input")
    if type(body.get('location')) is not str:
        raise BusinessError("location must be text", 400, code="input")
    location = body['location'].strip()
    if not 2 <= len(location) <= 40:
        raise BusinessError("location length outside 2–40", 400, code="input")
    quantity = body.get('quantity')
    if type(quantity) is not int or not 0 <= quantity <= 999:
        raise BusinessError("quantity must be an integer in 0–999", 400, code="input")
    status = body.get('status')
    if status not in ('sellable', 'held'):
        raise BusinessError("status is outside its supported vocabulary", 400, code="input")
    values = dict(edition_id=edition_id, volume=volume, location=location, quantity=quantity, status=status)
    previous = conn.execute("SELECT * FROM stocks WHERE record_id=?", (record_id,)).fetchone()
    if previous:
        if any(previous[key] != value for key, value in values.items()):
            raise BusinessError("Record ID already identifies different data", code="duplicate")
        return dict(previous)
    validate(conn, values)
    conn.execute(
        'INSERT INTO stocks ("record_id", "edition_id", "volume", "location", "quantity", "status") VALUES (?, ?, ?, ?, ?, ?)',
        (record_id, edition_id, volume, location, quantity, status),
    )
    return get(conn, record_id)


from domain import edition,series

def validate(conn,value):
    item=edition.get(conn,value['edition_id'])
    parent=series.get(conn,item['series_id'])
    if value['volume']>parent['volumes'] or not edition.inspect(conn,{'record_id':item['record_id']},'viewer')['available']:
        raise BusinessError('Volume belongs outside current series',422,code='volume')
    if conn.execute('SELECT 1 FROM stocks WHERE edition_id=? AND volume=? AND location=?',
                    (value['edition_id'],value['volume'],value['location'])).fetchone():
        raise BusinessError('Update existing stock location',code='location')

def adjust(conn,body,role):
    row=get(conn,body.get('record_id'))
    count,state=body.get('quantity'),body.get('status')
    if type(count) is not int or not 0<=count<=999 or state not in ('held','sellable'):
        raise BusinessError('Invalid stock state',400,code='input')
    if row['revision']!=body.get('expected'):
        raise BusinessError('Stock row changed',code='stale')
    conn.execute('UPDATE stocks SET quantity=?,status=?,revision=revision+1 WHERE record_id=?',(count,state,row['record_id']))
    return get(conn,row['record_id'])

def choices(conn,body,role):
    key=body.get('edition_id')
    edition.get(conn,key)
    if not edition.inspect(conn,{'record_id':key},role)['available']:
        return {'items':[]}
    rows=conn.execute("SELECT * FROM stocks WHERE edition_id=? AND status='sellable' AND quantity>0 ORDER BY volume,location",(key,))
    return {'items':[dict(row) for row in rows]}
