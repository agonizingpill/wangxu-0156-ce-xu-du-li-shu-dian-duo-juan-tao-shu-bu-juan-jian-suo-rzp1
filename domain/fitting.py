"""试配会逐席领样.

每场试配会固定席数，店员按席号逐席领取样书。可配版次来自跨版许可图，
领样时实时复核版次与许可状态；许可在开场后被撤回时，余席只发仍获准的
版次，已领席位保留当时的版次。轮询取舍保证每种获准版次均衡到场，而不
是总把排在最前的版次发给所有人。

每个席位只流式读取候选版次（每次一行），额外内存占用与登记的替版总数
无关，保持在很小的常量范围内。
"""
import json

from runtime.errors import BusinessError


def get(conn, record_id):
    if type(record_id) is not str or not record_id:
        raise BusinessError("Missing record ID", 400, code="input")
    row = conn.execute(
        "SELECT * FROM fitting_sessions WHERE record_id=?",
        (record_id,),
    ).fetchone()
    if row is None:
        raise BusinessError("Unknown 试配会", 404, code="not_found")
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
        rows = conn.execute('SELECT * FROM fitting_sessions WHERE "series_id"=? AND record_id>? ORDER BY record_id LIMIT ?', (criterion, after, limit + 1)).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM fitting_sessions WHERE record_id>? ORDER BY record_id LIMIT ?",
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
        raise BusinessError("History limit must be an integer in 1–100", 400, code="input")
    rows = conn.execute(
        "SELECT revision,snapshot,recorded_at FROM fitting_sessions_revisions "
        "WHERE record_id=? AND revision>? ORDER BY revision LIMIT ?",
        (current["record_id"], since, limit + 1),
    ).fetchall()
    return {
        "record_id": current["record_id"], "revision": current["revision"],
        "history": [{"revision": row["revision"], "recorded_at": row["recorded_at"],
                      "snapshot": json.loads(row["snapshot"])} for row in rows[:limit]],
        "next_revision": rows[limit - 1]["revision"] if len(rows) > limit else None,
    }


from domain import compat, edition, series


def validate(conn, value):
    base = edition.get(conn, value['base_edition_id'])
    parent = series.get(conn, base['series_id'])
    if parent['record_id'] != value['series_id']:
        raise BusinessError('Edition belongs outside the named series', 422, code='series')
    if not edition.inspect(conn, {'record_id': base['record_id']}, 'viewer')['available']:
        raise BusinessError('Base edition is not available', 422, code='edition')
    # 开场时必须至少有一种获准且可到场的版次。
    if not allowed_editions(conn, base['record_id']):
        raise BusinessError('No permitted edition for the fitting', 422, code='compat')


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
    base_edition_id = body.get('base_edition_id')
    if type(base_edition_id) is not str or not conn.execute(
        "SELECT 1 FROM editions WHERE record_id=?", (base_edition_id,),
    ).fetchone():
        raise BusinessError("Unknown base_edition_id", 422, code="reference")
    seats = body.get('seats')
    if type(seats) is not int or not 1 <= seats <= 50:
        raise BusinessError("seats must be an integer in 1–50", 400, code="input")
    values = dict(series_id=series_id, base_edition_id=base_edition_id, seats=seats)
    previous = conn.execute("SELECT * FROM fitting_sessions WHERE record_id=?", (record_id,)).fetchone()
    if previous:
        if any(previous[key] != value for key, value in values.items()):
            raise BusinessError("Record ID already identifies different data", code="duplicate")
        return dict(previous)
    validate(conn, values)
    conn.execute(
        'INSERT INTO fitting_sessions ("record_id", "series_id", "base_edition_id", "seats") VALUES (?, ?, ?, ?)',
        (record_id, series_id, base_edition_id, seats),
    )
    return get(conn, record_id)


def allowed_editions(conn, base_edition_id):
    """当前仍获准且可到场的版次，按候选 ID 确定性排序。

    复用跨版许可图：基准版次自身始终在首位，其后是 condition='matching'、
    status='allowed' 且版次仍可到场的替版。逐行流式产出，不把全部候选载入
    内存，因此单席处理的额外内存不随登记替版数量（上限 96 种）增长。
    """
    if not edition.inspect(conn, {'record_id': base_edition_id}, 'viewer')['available']:
        return
    yield base_edition_id
    rows = conn.execute(
        "SELECT c.candidate_id AS candidate_id FROM compatibilities c "
        "JOIN editions e ON e.record_id = c.candidate_id "
        "WHERE c.base_id=? AND c.condition='matching' AND c.status='allowed' "
        "AND e.status='active' ORDER BY c.candidate_id",
        (base_edition_id,),
    )
    for row in rows:
        candidate_id = row['candidate_id']
        if candidate_id == base_edition_id:
            continue
        if edition.inspect(conn, {'record_id': candidate_id}, 'viewer')['available']:
            yield candidate_id


def pick_edition(conn, base_edition_id, served):
    """轮询选择下一个版次：已服务次数最少者优先，平手取排序靠前的。

    served 只统计本场实际发出的版次计数，规模受席数（上限 50）约束。
    """
    chosen = None
    least = None
    for candidate_id in allowed_editions(conn, base_edition_id):
        count = served.get(candidate_id, 0)
        if least is None or count < least:
            chosen, least = candidate_id, count
            if least == 0:
                break
    if chosen is None:
        raise BusinessError('No permitted edition remains for this seat', 422, code='compat')
    return chosen


def claim(conn, body, role):
    session = get(conn, body.get('session_id'))
    seat = body.get('seat')
    if type(seat) is not int or not 1 <= seat <= session['seats']:
        raise BusinessError("seat is outside this session", 400, code="input")
    # 重试不重复占席：同席号直接回放当时领到的版次。
    existing = conn.execute(
        "SELECT * FROM fitting_seat_claims WHERE session_id=? AND seat=?",
        (session['record_id'], seat),
    ).fetchone()
    if existing is not None:
        return {'session_id': session['record_id'], 'seat': seat,
                'edition_id': existing['edition_id'], 'table_no': existing['table_no'],
                'replayed': True}
    # 只读取本场已发出的计数，逐行累加，不缓存全部候选或全部席位。
    served = {}
    counts = conn.execute(
        "SELECT edition_id, COUNT(*) AS times FROM fitting_seat_claims WHERE session_id=? GROUP BY edition_id",
        (session['record_id'],),
    )
    for row in counts:
        served[row['edition_id']] = row['times']
    edition_id = pick_edition(conn, session['base_edition_id'], served)
    table_no = (seat - 1) // 2 + 1
    conn.execute(
        'INSERT INTO fitting_seat_claims ("session_id", "seat", "edition_id", "table_no") VALUES (?, ?, ?, ?)',
        (session['record_id'], seat, edition_id, table_no),
    )
    return {'session_id': session['record_id'], 'seat': seat,
            'edition_id': edition_id, 'table_no': table_no, 'replayed': False}


def results(conn, body, role):
    session = get(conn, body.get('session_id'))
    rows = conn.execute(
        "SELECT seat, edition_id, table_no FROM fitting_seat_claims WHERE session_id=? ORDER BY seat",
        (session['record_id'],),
    )
    seats = [{'seat': row['seat'], 'edition_id': row['edition_id'], 'table_no': row['table_no']}
             for row in rows]
    totals = {}
    for item in seats:
        totals[item['edition_id']] = totals.get(item['edition_id'], 0) + 1
    return {'session_id': session['record_id'], 'seats': session['seats'],
            'claimed': len(seats), 'claims': seats,
            'per_edition': [{'edition_id': key, 'count': totals[key]} for key in sorted(totals)]}
