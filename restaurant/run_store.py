"""Standalone SQLite store for isolated runs. No dependency from the production CLI."""
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time

from .storage_io import digest, encoded, lock, publish, records, sync_dir

VERSION = 1
APP_ID = 0x56535231
SCHEMA = (
    "CREATE TABLE session (id INTEGER PRIMARY KEY CHECK(id=1), config BLOB NOT NULL)",
    """CREATE TABLE receipt (
       worker TEXT NOT NULL, position INTEGER NOT NULL CHECK(position>=0), payload BLOB NOT NULL,
       session_id INTEGER NOT NULL DEFAULT 1 REFERENCES session(id), PRIMARY KEY(worker,position))""",
    """CREATE TABLE source (
       path TEXT PRIMARY KEY, role TEXT NOT NULL, sha256 TEXT NOT NULL, original BLOB NOT NULL,
       session_id INTEGER NOT NULL DEFAULT 1 REFERENCES session(id))""",
    """CREATE TABLE source_item (
       path TEXT NOT NULL REFERENCES source(path), ordinal INTEGER NOT NULL,
       payload BLOB NOT NULL, PRIMARY KEY(path,ordinal))""",
)


def configuration(queries, output, business, workers):
    return {"query_sha256": digest(encoded(queries)), "query_count": len(queries),
            "output": str(Path(output).resolve()), "business": business, "workers": workers}


@contextmanager
def transaction(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


QUEUE_VERSION = 2
SEARCH_VERSION = 3
RELATION_VERSION = 4
RECOVERY_VERSION = 5


def check(db):
    if (db.execute("PRAGMA application_id").fetchone()[0] != APP_ID
            or db.execute("PRAGMA user_version").fetchone()[0] not in (VERSION, QUEUE_VERSION, SEARCH_VERSION, RELATION_VERSION, RECOVERY_VERSION)):
        raise ValueError("Unrecognized database or schema version")
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)] or db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("SQLite integrity check failed")


@contextmanager
def open_store(path, config, timeout=5):
    path = Path(path)
    config_bytes = json.dumps(config, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()
    with closing(sqlite3.connect(path, timeout=timeout, isolation_level=None)) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=FULL")
        if db.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
            raise RuntimeError("WAL unavailable")
        with transaction(db):
            if db.execute("PRAGMA application_id").fetchone()[0] == 0 and not db.execute("SELECT 1 FROM sqlite_master").fetchone():
                for statement in SCHEMA:
                    db.execute(statement)
                db.execute(f"PRAGMA application_id={APP_ID}")
                db.execute(f"PRAGMA user_version={VERSION}")
                db.execute("INSERT INTO session VALUES(1,?)", (config_bytes,))
            if (db.execute("PRAGMA application_id").fetchone()[0] != APP_ID
                    or db.execute("PRAGMA user_version").fetchone()[0] != VERSION
                    or db.execute("SELECT config FROM session WHERE id=1").fetchone() != (config_bytes,)):
                raise ValueError("Incompatible database, destination or session configuration")
        yield db


def save_result(db, worker, position, record):
    """A committed receipt is both the row and its checkpoint; positions start at zero."""
    payload = encoded(records(encoded([record]))[0])
    with transaction(db):
        old = db.execute("SELECT payload FROM receipt WHERE worker=? AND position=?", (worker, position)).fetchone()
        if old is not None:
            if json.loads(old[0]) != record:
                raise ValueError("Conflicting replay of committed result")
            return
        last = db.execute("SELECT max(position) FROM receipt WHERE worker=?", (worker,)).fetchone()[0]
        if position != (0 if last is None else last+1):
            raise ValueError("Checkpoint gap")
        db.execute("INSERT INTO receipt(worker,position,payload) VALUES(?,?,?)", (worker, position, payload))


def import_history(db, root, sources):
    """Immutable source snapshots, including legacy flags as evidence only."""
    with transaction(db):
        for name, role in sources:
            raw = (Path(root)/name).read_bytes()
            sha = digest(raw)
            old = db.execute("SELECT role,sha256 FROM source WHERE path=?", (name,)).fetchone()
            if old:
                if old != (role, sha):
                    raise ValueError(f"Conflicting historical source: {name}")
                continue
            if role in ("master", "worker"):
                items = records(raw)
            elif role == "links":
                items = json.loads(raw)
                if not isinstance(items, list) or not all(isinstance(v, str) for v in items):
                    raise ValueError(f"Invalid links: {name}")
            elif role == "legacy_flag":
                flag = json.loads(raw)
                if not isinstance(flag, dict):
                    raise ValueError(f"Invalid flag: {name}")
                items = [flag]
            else:
                raise ValueError(role)
            db.execute("INSERT INTO source(path,role,sha256,original) VALUES(?,?,?,?)", (name,role,sha,raw))
            db.executemany("INSERT INTO source_item VALUES(?,?,?)",
                           ((name,i,encoded(item)) for i,item in enumerate(items)))


def export_history(db, name, output):
    """Export to the bound trial destination; require equality to the original rows."""
    target = Path(output).resolve()
    with lock(str(target)+".lock"), transaction(db):
        config = json.loads(db.execute("SELECT config FROM session WHERE id=1").fetchone()[0])
        if config["output"] != str(target):
            raise ValueError("Unbound export destination")
        source = db.execute("SELECT original,sha256 FROM source WHERE path=? AND role='master'", (name,)).fetchone()
        if source is None or digest(source[0]) != source[1]:
            raise ValueError("Invalid master provenance")
        items = [json.loads(row[0]) for row in db.execute(
            "SELECT payload FROM source_item WHERE path=? ORDER BY ordinal",(name,))]
        if items != records(source[0]):
            raise ValueError("Historical export differs from original")
        if target.exists():
            if target.read_bytes() != source[0]:
                raise FileExistsError(target)
        else:
            publish(target, source[0])


def backup(source, destination, timeout=10):
    """Consistent SQLite backup/restore to a NEW filename. Preserve any existing copy."""
    src, dst = Path(source).resolve(), Path(destination).resolve()
    if dst.exists() or any(Path(str(dst)+suffix).exists() for suffix in ("-wal","-shm","-journal")):
        raise FileExistsError(dst)
    fd, name = tempfile.mkstemp(dir=dst.parent, suffix=".tmp")
    os.close(fd)
    temp = Path(name)
    deadline = time.monotonic()+timeout
    def progress(status, remaining, total):
        if time.monotonic() > deadline:
            raise TimeoutError("SQLite backup timed out")
    try:
        with closing(sqlite3.connect(src.as_uri()+"?mode=ro",uri=True,timeout=timeout)) as reader:
            with closing(sqlite3.connect(temp)) as writer:
                reader.backup(writer,pages=128,progress=progress,sleep=.05)
                writer.execute("PRAGMA journal_mode=DELETE")
                check(writer)
        with temp.open("rb") as stream:
            os.fsync(stream.fileno())
        os.link(temp,dst)
        sync_dir(dst.parent)
    finally:
        temp.unlink(missing_ok=True)


def restore(snapshot, new_path):
    backup(snapshot, new_path)
