CREATE TABLE fitting_sessions (
    record_id TEXT PRIMARY KEY CHECK (length(trim(record_id)) BETWEEN 1 AND 64),
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
    "series_id" TEXT REFERENCES series(record_id) NOT NULL,
    "base_edition_id" TEXT REFERENCES editions(record_id) NOT NULL,
    "seats" INTEGER CHECK ("seats" BETWEEN 1 AND 50) NOT NULL
);
CREATE INDEX fitting_sessions_by_series_id
    ON fitting_sessions ("series_id", record_id);

CREATE TABLE fitting_seat_claims (
    "session_id" TEXT NOT NULL REFERENCES fitting_sessions(record_id),
    "seat" INTEGER NOT NULL CHECK ("seat" BETWEEN 1 AND 50),
    "edition_id" TEXT REFERENCES editions(record_id) NOT NULL,
    "table_no" INTEGER NOT NULL CHECK ("table_no" >= 1),
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY("session_id", "seat")
);
CREATE INDEX fitting_seat_claims_by_session
    ON fitting_seat_claims ("session_id", "seat");

CREATE TABLE fitting_sessions_revisions (
    record_id TEXT NOT NULL REFERENCES fitting_sessions(record_id),
    revision INTEGER NOT NULL CHECK(revision >= 1),
    snapshot TEXT NOT NULL CHECK(json_valid(snapshot)),
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(record_id, revision)
);
CREATE TRIGGER fitting_sessions_capture_insert
AFTER INSERT ON fitting_sessions
BEGIN
    INSERT INTO fitting_sessions_revisions (record_id, revision, snapshot)
    VALUES (new.record_id, new.revision, json_object('series_id', new."series_id", 'base_edition_id', new."base_edition_id", 'seats', new."seats"));
END;
CREATE TRIGGER fitting_sessions_capture_revision
AFTER UPDATE ON fitting_sessions
BEGIN
    SELECT CASE WHEN old.record_id != new.record_id OR new.revision != old.revision + 1
                THEN RAISE(ABORT, 'A revised record must keep its identity and advance one revision') END;
    INSERT INTO fitting_sessions_revisions (record_id, revision, snapshot)
    VALUES (new.record_id, new.revision, json_object('series_id', new."series_id", 'base_edition_id', new."base_edition_id", 'seats', new."seats"));
END;
