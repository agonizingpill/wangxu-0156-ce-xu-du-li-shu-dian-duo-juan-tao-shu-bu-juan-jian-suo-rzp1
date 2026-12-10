CREATE TABLE stocks (
    record_id TEXT PRIMARY KEY CHECK (length(trim(record_id)) BETWEEN 1 AND 64),
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
    "edition_id" TEXT REFERENCES editions(record_id) NOT NULL,
    "volume" INTEGER CHECK ("volume" BETWEEN 1 AND 30) NOT NULL,
    "location" TEXT CHECK (length(trim(location)) BETWEEN 2 AND 40) NOT NULL,
    "quantity" INTEGER CHECK ("quantity" BETWEEN 0 AND 999) NOT NULL,
    "status" TEXT CHECK ("status" IN ('sellable', 'held')) NOT NULL
);
CREATE INDEX stocks_by_edition_id
    ON stocks ("edition_id", record_id);

CREATE TABLE stocks_revisions (
    record_id TEXT NOT NULL REFERENCES stocks(record_id),
    revision INTEGER NOT NULL CHECK(revision >= 1),
    snapshot TEXT NOT NULL CHECK(json_valid(snapshot)),
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(record_id, revision)
);
CREATE TRIGGER stocks_capture_insert
AFTER INSERT ON stocks
BEGIN
    INSERT INTO stocks_revisions (record_id, revision, snapshot)
    VALUES (new.record_id, new.revision, json_object('edition_id', new."edition_id", 'volume', new."volume", 'location', new."location", 'quantity', new."quantity", 'status', new."status"));
END;
CREATE TRIGGER stocks_capture_revision
AFTER UPDATE ON stocks
BEGIN
    SELECT CASE WHEN old.record_id != new.record_id OR new.revision != old.revision + 1
                THEN RAISE(ABORT, 'A revised record must keep its identity and advance one revision') END;
    INSERT INTO stocks_revisions (record_id, revision, snapshot)
    VALUES (new.record_id, new.revision, json_object('edition_id', new."edition_id", 'volume', new."volume", 'location', new."location", 'quantity', new."quantity", 'status', new."status"));
END;
