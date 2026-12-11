CREATE INDEX audit_subject ON audit(subject,time);

CREATE UNIQUE INDEX doctor_slot ON appointments(doctor,slot)
 WHERE doctor IS NOT NULL AND status IN ('requested','approved');

CREATE INDEX entries_owner_kind ON entries(owner,kind,created);

CREATE INDEX grant_lookup ON grants(doctor,patient,category,expires);

CREATE UNIQUE INDEX patient_slot ON appointments(patient,slot)
 WHERE status IN ('requested','approved','scheduled');

CREATE TABLE appointments (
 id TEXT PRIMARY KEY, patient TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 doctor TEXT REFERENCES users(id) ON DELETE SET NULL, slot INTEGER NOT NULL,
 status TEXT NOT NULL, payload BLOB NOT NULL
);

CREATE TABLE audit (
 id INTEGER PRIMARY KEY, time INTEGER NOT NULL, actor TEXT, subject TEXT,
 action TEXT NOT NULL, category TEXT NOT NULL
);

CREATE TABLE documents (
 id TEXT PRIMARY KEY REFERENCES entries(id) ON DELETE CASCADE, body BLOB NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('queued','running','done')), lease INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE email_verifications (
 hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires INTEGER NOT NULL
);

CREATE TABLE entries (
 id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 kind TEXT NOT NULL, created INTEGER NOT NULL, payload BLOB NOT NULL
);

CREATE TABLE grants (
 id TEXT PRIMARY KEY, patient TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 doctor TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 category TEXT NOT NULL, expires INTEGER NOT NULL, revoked INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE knowledge (
 id TEXT PRIMARY KEY, title TEXT NOT NULL, publisher TEXT NOT NULL, url TEXT NOT NULL,
 license TEXT NOT NULL, summary TEXT NOT NULL, approver TEXT NOT NULL
);

CREATE TABLE limits (
 key TEXT PRIMARY KEY, expires INTEGER NOT NULL, count INTEGER NOT NULL
);

CREATE TABLE refresh (
 hash TEXT PRIMARY KEY, family TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
 used INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE resets (
 hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires INTEGER NOT NULL
);

CREATE TABLE schema_migrations (
 version INTEGER PRIMARY KEY, applied_at INTEGER NOT NULL, description TEXT NOT NULL
);

CREATE TABLE sessions (
 id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 expires INTEGER NOT NULL, revoked INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE users (
 id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
 role TEXT NOT NULL CHECK(role IN ('patient','doctor','admin')), password TEXT NOT NULL,
 registration BLOB, verified INTEGER NOT NULL DEFAULT 0, totp BLOB,
 pending_totp BLOB, totp_step INTEGER NOT NULL DEFAULT -1,
 failures INTEGER NOT NULL DEFAULT 0, locked INTEGER NOT NULL DEFAULT 0
, email_verified INTEGER NOT NULL DEFAULT 0);

CREATE TRIGGER audit_anonymize AFTER DELETE ON users
 BEGIN
   UPDATE audit SET actor=NULL WHERE actor=OLD.id;
   UPDATE audit SET subject=NULL WHERE subject=OLD.id;
 END;

CREATE TRIGGER audit_protect_delete BEFORE DELETE ON audit
 WHEN OLD.time >= unixepoch() - 15552000
 BEGIN SELECT RAISE(ABORT, 'Audit retention window'); END;

CREATE TRIGGER audit_protect_update BEFORE UPDATE ON audit
 WHEN NEW.id IS NOT OLD.id OR NEW.time IS NOT OLD.time OR NEW.action IS NOT OLD.action OR NEW.category IS NOT OLD.category
 OR (NEW.actor IS NOT OLD.actor AND (NEW.actor IS NOT NULL OR EXISTS(SELECT 1 FROM users WHERE id=OLD.actor)))
 OR (NEW.subject IS NOT OLD.subject AND (NEW.subject IS NOT NULL OR EXISTS(SELECT 1 FROM users WHERE id=OLD.subject)))
 BEGIN SELECT RAISE(ABORT, 'Audit entries are immutable'); END;
