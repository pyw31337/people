-- Let's People private API (Cloudflare D1). Private-tier facts are stored AES-GCM encrypted.
CREATE TABLE IF NOT EXISTS users (email TEXT PRIMARY KEY, created INTEGER NOT NULL, last_seen INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (th TEXT PRIMARY KEY, email TEXT NOT NULL, exp INTEGER NOT NULL, created INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS sessions_email ON sessions(email);
CREATE TABLE IF NOT EXISTS oauth_state (st TEXT PRIMARY KEY, exp INTEGER NOT NULL, ret TEXT);
-- key: 'id:<profile id>' or 'name:<exact name>'; kind: asset | crime | tax | family | note-free text
CREATE TABLE IF NOT EXISTS facts (key TEXT NOT NULL, kind TEXT NOT NULL, ord INTEGER NOT NULL, enc TEXT NOT NULL,
  src TEXT, updated INTEGER NOT NULL, PRIMARY KEY (key, kind, ord));
CREATE TABLE IF NOT EXISTS notes (email TEXT NOT NULL, pid TEXT NOT NULL, enc TEXT NOT NULL, updated INTEGER NOT NULL,
  PRIMARY KEY (email, pid));
CREATE TABLE IF NOT EXISTS audit (at INTEGER NOT NULL, email TEXT, action TEXT NOT NULL, target TEXT);
CREATE INDEX IF NOT EXISTS audit_at ON audit(at);
CREATE TABLE IF NOT EXISTS ingest_runs (at INTEGER PRIMARY KEY, keys INTEGER, facts INTEGER, via TEXT, note TEXT);
