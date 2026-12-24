CREATE TABLE IF NOT EXISTS tutor_sessions (
 token TEXT PRIMARY KEY, ip TEXT NOT NULL, device TEXT NOT NULL, origin TEXT NOT NULL, legacy TEXT NOT NULL,
 created INTEGER NOT NULL, expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_by_ip ON tutor_sessions(ip,created);
CREATE TABLE IF NOT EXISTS tutor_requests (
 id TEXT PRIMARY KEY, stamp INTEGER NOT NULL, day TEXT NOT NULL,
 ip TEXT NOT NULL, device TEXT NOT NULL, paid INTEGER NOT NULL DEFAULT 0,
 busy INTEGER NOT NULL DEFAULT 0, budget INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS requests_by_ip ON tutor_requests(ip,stamp);
CREATE INDEX IF NOT EXISTS requests_by_device ON tutor_requests(device,stamp);
CREATE INDEX IF NOT EXISTS requests_by_day ON tutor_requests(day,paid);
CREATE INDEX IF NOT EXISTS requests_by_time ON tutor_requests(stamp);
