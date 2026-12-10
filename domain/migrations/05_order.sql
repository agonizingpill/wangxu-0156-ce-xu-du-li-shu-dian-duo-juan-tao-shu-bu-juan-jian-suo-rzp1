CREATE TABLE orders (
    record_id TEXT PRIMARY KEY CHECK (length(trim(record_id)) BETWEEN 1 AND 64),
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
    "edition_id" TEXT REFERENCES editions(record_id) NOT NULL,
    "missing" TEXT CHECK (length(trim(missing)) BETWEEN 1 AND 100) NOT NULL,
    "requested" INTEGER CHECK ("requested" BETWEEN 1 AND 50) NOT NULL,
    "location" TEXT CHECK (length(trim(location)) BETWEEN 2 AND 40) NOT NULL
);
CREATE INDEX orders_by_edition_id
    ON orders ("edition_id", record_id);

CREATE TABLE orders_revisions (
    record_id TEXT NOT NULL REFERENCES orders(record_id),
    revision INTEGER NOT NULL CHECK(revision >= 1),
    snapshot TEXT NOT NULL CHECK(json_valid(snapshot)),
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(record_id, revision)
);
CREATE TRIGGER orders_capture_insert
AFTER INSERT ON orders
BEGIN
    INSERT INTO orders_revisions (record_id, revision, snapshot)
    VALUES (new.record_id, new.revision, json_object('edition_id', new."edition_id", 'missing', new."missing", 'requested', new."requested", 'location', new."location"));
END;
CREATE TRIGGER orders_capture_revision
AFTER UPDATE ON orders
BEGIN
    SELECT CASE WHEN old.record_id != new.record_id OR new.revision != old.revision + 1
                THEN RAISE(ABORT, 'A revised record must keep its identity and advance one revision') END;
    INSERT INTO orders_revisions (record_id, revision, snapshot)
    VALUES (new.record_id, new.revision, json_object('edition_id', new."edition_id", 'missing', new."missing", 'requested', new."requested", 'location', new."location"));
END;
