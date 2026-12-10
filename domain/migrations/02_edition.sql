CREATE TABLE editions (
    record_id TEXT PRIMARY KEY CHECK (length(trim(record_id)) BETWEEN 1 AND 64),
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
    "series_id" TEXT REFERENCES series(record_id) NOT NULL,
    "binding" TEXT CHECK ("binding" IN ('cloth', 'paper', 'leather')) NOT NULL,
    "height" INTEGER CHECK ("height" BETWEEN 100 AND 400) NOT NULL,
    "print_year" INTEGER CHECK ("print_year" BETWEEN 1900 AND 2100) NOT NULL,
    "status" TEXT CHECK ("status" IN ('active', 'withdrawn')) NOT NULL
);
CREATE INDEX editions_by_series_id
    ON editions ("series_id", record_id);

CREATE TABLE editions_revisions (
    record_id TEXT NOT NULL REFERENCES editions(record_id),
    revision INTEGER NOT NULL CHECK(revision >= 1),
    snapshot TEXT NOT NULL CHECK(json_valid(snapshot)),
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(record_id, revision)
);
CREATE TRIGGER editions_capture_insert
AFTER INSERT ON editions
BEGIN
    INSERT INTO editions_revisions (record_id, revision, snapshot)
    VALUES (new.record_id, new.revision, json_object('series_id', new."series_id", 'binding', new."binding", 'height', new."height", 'print_year', new."print_year", 'status', new."status"));
END;
CREATE TRIGGER editions_capture_revision
AFTER UPDATE ON editions
BEGIN
    SELECT CASE WHEN old.record_id != new.record_id OR new.revision != old.revision + 1
                THEN RAISE(ABORT, 'A revised record must keep its identity and advance one revision') END;
    INSERT INTO editions_revisions (record_id, revision, snapshot)
    VALUES (new.record_id, new.revision, json_object('series_id', new."series_id", 'binding', new."binding", 'height', new."height", 'print_year', new."print_year", 'status', new."status"));
END;
