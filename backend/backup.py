"""Create or restore a sealed SQLite backup from an operator shell."""

import argparse
import base64
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

CONTEXT = b"wellnexa-sqlite-backup-v1"


def write_new(path, value):
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(value)


def backup(database, output, key):
    if not database.is_file():
        raise ValueError("The source database does not exist.")
    with tempfile.TemporaryDirectory() as folder:
        snapshot = Path(folder) / "snapshot.db"
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as original, closing(sqlite3.connect(snapshot)) as target:
            original.backup(target)
            target.execute("PRAGMA journal_mode=DELETE")
        nonce = os.urandom(12)
        write_new(output, nonce + AESGCM(key).encrypt(nonce, snapshot.read_bytes(), CONTEXT))


def restore(archive, output, key):
    raw = archive.read_bytes()
    data = AESGCM(key).decrypt(raw[:12], raw[12:], CONTEXT)
    with closing(sqlite3.connect(":memory:")) as database:
        database.deserialize(data)
        if database.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ValueError("Database integrity validation failed.")
    write_new(output, data)


def main():
    from cryptography.exceptions import InvalidTag

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["backup", "restore"])
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        key = base64.b64decode(os.environ.get("WELLNEXA_BACKUP_KEY", ""), altchars=b"-_", validate=True)
        if len(key) != 32:
            raise ValueError("WELLNEXA_BACKUP_KEY must encode 32 bytes.")
        task = backup if args.operation == "backup" else restore
        task(args.source.resolve(), args.destination.resolve(), key)
    except (ValueError, OSError, InvalidTag, sqlite3.Error) as error:
        parser.exit(1, "Backup operation failed: " + (str(error) or "archive authentication failed") + "\n")


if __name__ == "__main__":
    main()
