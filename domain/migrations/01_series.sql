CREATE TABLE series (
    record_id TEXT PRIMARY KEY CHECK (length(trim(record_id)) BETWEEN 1 AND 64),
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
    "name" TEXT CHECK (length(trim(name)) BETWEEN 2 AND 80) NOT NULL,
    "volumes" INTEGER CHECK ("volumes" BETWEEN 2 AND 30) NOT NULL,
    "language" TEXT CHECK ("language" IN ('zh', 'en', 'fr')) NOT NULL,
    "status" TEXT CHECK ("status" IN ('active', 'retired')) NOT NULL
);
CREATE INDEX series_by_name
    ON series ("name", record_id);

CREATE TABLE series_revisions (
    record_id TEXT NOT NULL REFERENCES series(record_id),
    revision INTEGER NOT NULL CHECK(revision >= 1),
    snapshot TEXT NOT NULL CHECK(json_valid(snapshot)),
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(record_id, revision)
);
CREATE TRIGGER series_capture_insert
AFTER INSERT ON series
BEGIN
    INSERT INTO series_revisions (record_id, revision, snapshot)
    VALUES (new.record_id, new.revision, json_object('name', new."name", 'volumes', new."volumes", 'language', new."language", 'status', new."status"));
END;
CREATE TRIGGER series_capture_revision
AFTER UPDATE ON series
BEGIN
    SELECT CASE WHEN old.record_id != new.record_id OR new.revision != old.revision + 1
                THEN RAISE(ABORT, 'A revised record must keep its identity and advance one revision') END;
    INSERT INTO series_revisions (record_id, revision, snapshot)
    VALUES (new.record_id, new.revision, json_object('name', new."name", 'volumes', new."volumes", 'language', new."language", 'status', new."status"));
END;
