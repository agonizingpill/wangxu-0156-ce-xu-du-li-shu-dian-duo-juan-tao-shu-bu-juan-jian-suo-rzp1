"""跨版许可."""
import json

from runtime.errors import BusinessError


def get(conn, record_id):
    if type(record_id) is not str or not record_id:
        raise BusinessError("Missing record ID", 400, code="input")
    row = conn.execute(
        "SELECT * FROM compatibilities WHERE record_id=?",
        (record_id,),
    ).fetchone()
    if row is None:
        raise BusinessError("Unknown 跨版许可", 404, code="not_found")
    return dict(row)


def list_records(conn, body, role):
    limit = body.get("limit", 25)
    after = body.get("after", "")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise BusinessError("limit must be an integer between 1 and 100", 400, code="input")
    if type(after) is not str or len(after) > 64:
        raise BusinessError("after must be a record ID", 400, code="input")
    criterion = body.get('base_id')
    if 'base_id' in body:
        if type(criterion) is not str:
            raise BusinessError("base_id has an invalid value for its filter", 400, code="input")
        rows = conn.execute('SELECT * FROM compatibilities WHERE "base_id"=? AND record_id>? ORDER BY record_id LIMIT ?', (criterion, after, limit + 1)).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM compatibilities WHERE record_id>? ORDER BY record_id LIMIT ?",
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
        "SELECT revision,snapshot,recorded_at FROM compatibilities_revisions "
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
    base_id = body.get('base_id')
    if type(base_id) is not str or not conn.execute(
        "SELECT 1 FROM editions WHERE record_id=?", (base_id,),
    ).fetchone():
        raise BusinessError("Unknown base_id", 422, code="reference")
    candidate_id = body.get('candidate_id')
    if type(candidate_id) is not str or not conn.execute(
        "SELECT 1 FROM editions WHERE record_id=?", (candidate_id,),
    ).fetchone():
        raise BusinessError("Unknown candidate_id", 422, code="reference")
    condition = body.get('condition')
    if condition not in ('matching', 'display_only'):
        raise BusinessError("condition is outside its supported vocabulary", 400, code="input")
    status = body.get('status')
    if status not in ('allowed', 'revoked'):
        raise BusinessError("status is outside its supported vocabulary", 400, code="input")
    values = dict(base_id=base_id, candidate_id=candidate_id, condition=condition, status=status)
    previous = conn.execute("SELECT * FROM compatibilities WHERE record_id=?", (record_id,)).fetchone()
    if previous:
        if any(previous[key] != value for key, value in values.items()):
            raise BusinessError("Record ID already identifies different data", code="duplicate")
        return dict(previous)
    validate(conn, values)
    conn.execute(
        'INSERT INTO compatibilities ("record_id", "base_id", "candidate_id", "condition", "status") VALUES (?, ?, ?, ?, ?)',
        (record_id, base_id, candidate_id, condition, status),
    )
    return get(conn, record_id)


from domain import edition

def validate(conn,value):
    left=edition.get(conn,value['base_id']); right=edition.get(conn,value['candidate_id'])
    if left['record_id']==right['record_id'] or left['series_id']!=right['series_id']:
        raise BusinessError('Different book series',422,code='series')
    if value['condition']=='matching' and (left['binding']!=right['binding'] or left['height']!=right['height']):
        raise BusinessError('Binding or height incompatible',422,code='binding')
    if value['status']!='allowed':
        raise BusinessError('New relation must be allowed',422,code='state')
    if conn.execute('SELECT 1 FROM compatibilities WHERE base_id=? AND candidate_id=?',(left['record_id'],right['record_id'])).fetchone():
        raise BusinessError('Relation exists',code='relation')

def candidates(conn,body,role):
    key=body.get('record_id')
    edition.get(conn,key)
    if not edition.inspect(conn,{'record_id':key},role)['available']:
        return {'editions':[]}
    ids=[key]
    rows=conn.execute("SELECT * FROM compatibilities WHERE base_id=? AND condition='matching' AND status='allowed' ORDER BY candidate_id",(key,))
    ids.extend(row['candidate_id'] for row in rows if edition.inspect(conn,{'record_id':row['candidate_id']},role)['available'])
    return {'editions':ids}

def revoke(conn,body,role):
    row=get(conn,body.get('record_id'))
    if row['revision']!=body.get('expected'):
        raise BusinessError('Relation changed',code='stale')
    if row['status']=='allowed':
        conn.execute("UPDATE compatibilities SET status='revoked',revision=revision+1 WHERE record_id=?",(row['record_id'],))
    return get(conn,row['record_id'])
