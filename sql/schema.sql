-- Tables for storing the catalogue, incoming usage lines and match results.
-- Written in plain SQL that runs on SQLite (tests) and PostgreSQL.

CREATE TABLE works (
    iswc        TEXT PRIMARY KEY,              -- T-123.456.789-C
    title       TEXT NOT NULL
);

CREATE TABLE work_writers (
    iswc        TEXT NOT NULL REFERENCES works(iswc),
    writer      TEXT NOT NULL,
    PRIMARY KEY (iswc, writer)
);

CREATE TABLE recordings (
    isrc        TEXT PRIMARY KEY,              -- stored without hyphens
    iswc        TEXT NOT NULL REFERENCES works(iswc),
    title       TEXT NOT NULL,
    artist      TEXT NOT NULL,
    duration_s  INTEGER
);

CREATE TABLE usage_lines (
    usage_id    TEXT PRIMARY KEY,
    report_id   TEXT NOT NULL,                 -- which radio log / setlist / DSP file it came from
    source      TEXT NOT NULL,                 -- radio, dsp, setlist
    title       TEXT NOT NULL,
    artist      TEXT,
    isrc_raw    TEXT,                          -- exactly as reported, typos included
    duration_s  INTEGER
);

CREATE TABLE matches (
    usage_id    TEXT PRIMARY KEY REFERENCES usage_lines(usage_id),
    decision    TEXT NOT NULL CHECK (decision IN ('auto', 'review', 'none', 'confirmed', 'rejected')),
    iswc        TEXT REFERENCES works(iswc),
    isrc        TEXT REFERENCES recordings(isrc),
    score       REAL,
    note        TEXT,
    model_version TEXT NOT NULL,
    decided_at  TEXT NOT NULL
);

-- What a reviewer works through, oldest report first.
CREATE VIEW review_queue AS
SELECT m.usage_id, u.report_id, u.source, u.title AS reported_title, u.artist AS reported_artist,
       w.title AS suggested_work, m.iswc, m.score, m.note
FROM matches m
JOIN usage_lines u ON u.usage_id = m.usage_id
LEFT JOIN works w ON w.iswc = m.iswc
WHERE m.decision = 'review'
ORDER BY u.report_id, m.score DESC;

-- Plays per work, counting only matches that are safe to pay on.
CREATE VIEW plays_per_work AS
SELECT w.iswc, w.title, COUNT(*) AS plays
FROM matches m
JOIN works w ON w.iswc = m.iswc
WHERE m.decision IN ('auto', 'confirmed')
GROUP BY w.iswc, w.title;
