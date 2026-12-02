-- Password Strength Checker – database schema.
-- Safe to run many times (IF NOT EXISTS).
-- RULE: no table ever holds a user's password or a hash of it.

-- 1) Public breach list: SHA-256 of well-known leaked passwords (SecLists).
--    Public data, not user data.
CREATE TABLE IF NOT EXISTS breached_hashes (
    sha256  CHAR(64) PRIMARY KEY,
    prefix  CHAR(5)  GENERATED ALWAYS AS (substr(sha256, 1, 5)) STORED
);
CREATE INDEX IF NOT EXISTS breached_hashes_prefix_idx ON breached_hashes (prefix);

-- 2) Anonymous results: one row per check, nothing that identifies the password.
CREATE TABLE IF NOT EXISTS check_results (
    id          BIGSERIAL   PRIMARY KEY,
    checked_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    pw_length   SMALLINT    NOT NULL CHECK (pw_length BETWEEN 0 AND 128),
    score       SMALLINT    NOT NULL CHECK (score BETWEEN 0 AND 100),
    label       TEXT        NOT NULL,
    breached    BOOLEAN     NOT NULL,
    served_by   TEXT        NOT NULL
);
