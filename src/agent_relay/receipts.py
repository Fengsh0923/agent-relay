"""One local SQLite database coordinates a single delivery attempt per logical key."""

import hashlib
import os
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path


def _digest(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("expected nonempty text")
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class ReceiptStore:
    """A callback returning True confirms delivery. Uncertainty requires reconciliation."""

    def __init__(self, path: str | Path):
        self.path = Path(path).absolute()
        if self.path.is_symlink():
            raise ValueError("use a regular file in a trusted directory")
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            if not self.path.is_file():
                raise ValueError("expected a regular file") from None
        else:
            os.close(fd)
        with closing(self._connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS relay_receipts (
                        key_hash TEXT PRIMARY KEY, body_hash TEXT NOT NULL,
                        status TEXT NOT NULL CHECK(status IN ('pending','committed','ambiguous')))""")

    def _connect(self):
        return sqlite3.connect(self.path, timeout=10)

    def status(self, key: str) -> str | None:
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT status FROM relay_receipts WHERE key_hash=?", (_digest(key),)
            ).fetchone()
        return row[0] if row else None

    def commit(self, key: str, body: str, send: Callable[[str, str], bool]) -> str:
        """Claim before I/O. An existing claim always prevents another automatic send."""
        if not callable(send):
            raise TypeError("send must be callable")
        key_hash, body_hash = _digest(key), _digest(body)
        with closing(self._connect()) as db, db:
            inserted = db.execute(
                "INSERT OR IGNORE INTO relay_receipts VALUES (?,?,'pending')",
                (key_hash, body_hash),
            ).rowcount
            if not inserted:
                prev, state = db.execute(
                    "SELECT body_hash,status FROM relay_receipts WHERE key_hash=?", (key_hash,)
                ).fetchone()
                return state if body_hash == prev else "conflict"
        # The claim is durable before the callback. Never retry on a lost acknowledgement.
        try:
            confirmed = send(key, body)
        except Exception:
            state = "ambiguous"
        else:
            state = "committed" if confirmed is True else "ambiguous"
        try:
            with closing(self._connect()) as db, db:
                changed = db.execute(
                    "UPDATE relay_receipts SET status=? WHERE key_hash=? AND status='pending'",
                    (state, key_hash),
                ).rowcount
                if changed != 1:
                    return "ambiguous"
        except sqlite3.Error:
            return "ambiguous"
        return state
