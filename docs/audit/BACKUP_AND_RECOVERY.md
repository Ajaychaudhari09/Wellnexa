# Backup and Recovery Procedures

1. **Encrypted Database Backup:** `backend/backup.py` creates an AES-GCM encrypted snapshot of `wellnexa.db` using a 32-byte key (`backup(source, archive, key)`).
2. **Restore Verification:** `restore(archive, destination, key)` verifies the AES-GCM tag (rejecting wrong keys or tampered archives with `InvalidTag`) and refuses to overwrite an existing file (`FileExistsError`).
3. **Schema Migrations:** `backend/store.py` tracks additive migrations in `schema_migrations` (`v1` baseline, `v2` `email_verified` + `email_verifications`). Always run `backup()` before applying a migration in production.
