CREATE TABLE compatibilities (
    record_id TEXT PRIMARY KEY CHECK (length(trim(record_id)) BETWEEN 1 AND 64),
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
    "base_id" TEXT REFERENCES editions(record_id) NOT NULL,
    "candidate_id" TEXT REFERENCES editions(record_id) NOT NULL,
    "condition" TEXT CHECK ("condition" IN ('matching', 'display_only')) NOT NULL,
    "status" TEXT CHECK ("status" IN ('allowed', 'revoked')) NOT NULL
);
CREATE INDEX compatibilities_by_base_id
    ON compatibilities ("base_id", record_id);

CREATE TABLE compatibilities_revisions (
    record_id TEXT NOT NULL REFERENCES compatibilities(record_id),
    revision INTEGER NOT NULL CHECK(revision >= 1),
    snapshot TEXT NOT NULL CHECK(json_valid(snapshot)),
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(record_id, revision)
);
CREATE TRIGGER compatibilities_capture_insert
AFTER INSERT ON compatibilities
BEGIN
    INSERT INTO compatibilities_revisions (record_id, revision, snapshot)
    VALUES (new.record_id, new.revision, json_object('base_id', new."base_id", 'candidate_id', new."candidate_id", 'condition', new."condition", 'status', new."status"));
END;
CREATE TRIGGER compatibilities_capture_revision
AFTER UPDATE ON compatibilities
BEGIN
    SELECT CASE WHEN old.record_id != new.record_id OR new.revision != old.revision + 1
                THEN RAISE(ABORT, 'A revised record must keep its identity and advance one revision') END;
    INSERT INTO compatibilities_revisions (record_id, revision, snapshot)
    VALUES (new.record_id, new.revision, json_object('base_id', new."base_id", 'candidate_id', new."candidate_id", 'condition', new."condition", 'status', new."status"));
END;
