from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

from scripts import engineering_state as state


class CommitMutation:
    def __init__(self, connection, source: Path):
        self.connection = connection
        self.source = source

    def execute(self, sql: str, parameters=()):
        if sql == "COMMIT":
            self.source.write_text('{"schema_version":2,"tasks":[]}\n')
            print("DIRECT_WRITE: source changed after final signature check, before SQLite COMMIT")
        return self.connection.execute(sql, parameters)

    def __getattr__(self, name):
        return getattr(self.connection, name)


with tempfile.TemporaryDirectory(prefix="orch-snapshot-race-") as temp:
    root = Path(temp)
    tasks = root / "tasks.json"
    progress = root / "PROGRESS.md"
    db = root / "state.sqlite3"
    backups = root / "backups"
    original = json.dumps({"schema_version": 2, "tasks": [{"id": "T", "state": "READY"}]}) + "\n"
    tasks.write_text(original)
    progress.write_text("# test progress\n")
    original_bytes = tasks.read_bytes()
    old_digest = hashlib.sha256(original_bytes + b"\0" + progress.read_bytes()).hexdigest()
    real_connect = state.connect

    def connect_with_mutation(path: Path):
        return CommitMutation(real_connect(path), tasks)

    state.connect = connect_with_mutation
    try:
        state.import_state(db, tasks, progress, backups, root)
    finally:
        state.connect = real_connect

    actual = tasks.read_bytes()
    connection = real_connect(db)
    try:
        stored_digest = connection.execute("SELECT value FROM meta WHERE key='source_digest'").fetchone()[0]
        task_count = connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        authority = connection.execute("SELECT value FROM meta WHERE key='authority'").fetchone()[0]
    finally:
        connection.close()

    print(f"IMPORT_RESULT: succeeded")
    print(f"SOURCE_CHANGED: {actual != original_bytes}")
    print(f"DB_DIGEST_MATCHES_PREWRITE_SNAPSHOT: {stored_digest == old_digest}")
    print(f"DB_AUTHORITY: {authority}; imported_task_count={task_count}")
    if actual == original_bytes or stored_digest != old_digest or authority != "sqlite" or task_count != 1:
        raise SystemExit("probe did not reproduce expected race")
