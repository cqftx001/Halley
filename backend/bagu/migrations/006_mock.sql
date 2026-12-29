CREATE TABLE mock (
 sid INTEGER PRIMARY KEY REFERENCES session,
 started INTEGER NOT NULL,
 deadline INTEGER NOT NULL,
 ended INTEGER,
 state TEXT NOT NULL
);
CREATE TABLE mock_seen (
 sid INTEGER REFERENCES mock,
 uid INTEGER REFERENCES question,
 day TEXT NOT NULL,
 PRIMARY KEY (sid,uid)
);
CREATE INDEX mock_seen_day ON mock_seen(day);
