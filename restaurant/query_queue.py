"""Isolated SQLite scheduler. One database per experimental session."""
from contextlib import closing, contextmanager
from dataclasses import dataclass
import json
import math
from pathlib import Path
import sqlite3
import time
import uuid

from .run_store import APP_ID, QUEUE_VERSION, SEARCH_VERSION, RELATION_VERSION, RECOVERY_VERSION, VERSION, SCHEMA, transaction
from .identity import DETAIL_PROFILE, QUALITY_PROFILE
from .storage_io import digest, encoded

STATES = ("PENDING", "RUNNING", "DISCOVERED", "RETRY_PENDING", "INCOMPLETE",
          "RESTRICTED", "COMPLETED", "REVIEW_REQUIRED")
SEARCH_BUSINESS = "maps-search-trial-v1"


def schema(version):
    lease_states = "('RUNNING','DISCOVERED')" if version == QUEUE_VERSION else "('RUNNING')"
    return (
        f"""CREATE TABLE task (
            id TEXT PRIMARY KEY, ordinal INTEGER NOT NULL UNIQUE, query TEXT NOT NULL UNIQUE,
            state TEXT NOT NULL DEFAULT 'PENDING' CHECK(state IN {STATES}),
            owner TEXT, token TEXT UNIQUE, expires REAL, attempts INTEGER NOT NULL DEFAULT 0,
            end_proof TEXT,
            CHECK ((state IN {lease_states}) = (token IS NOT NULL)),
            CHECK ((owner IS NULL) = (token IS NULL) AND (expires IS NULL) = (token IS NULL)))""",
        "CREATE INDEX task_ready ON task(ordinal) WHERE state IN ('PENDING','RETRY_PENDING')",
        "CREATE INDEX task_expiry ON task(expires) WHERE token IS NOT NULL",
        """CREATE TABLE observation (
            task_id TEXT REFERENCES task(id), link TEXT NOT NULL, outcome TEXT,
            PRIMARY KEY(task_id,link))""",
        """CREATE TABLE task_event (
            seq INTEGER PRIMARY KEY, task_id TEXT NOT NULL REFERENCES task(id),
            at REAL NOT NULL, state TEXT NOT NULL, owner TEXT, token TEXT, reason TEXT NOT NULL)""",
    )


def identity(query):
    return digest(query.encode("utf-8"))


def configuration(queries, output, business):
    return dict(query_count=len(queries), query_sha256=digest(encoded(queries)),
                output=str(Path(output).resolve()), business=business)


@contextmanager
def connection(path, *, create=False):
    uri = Path(path).resolve().as_uri() + ("?mode=rwc" if create else "?mode=rw")
    with closing(sqlite3.connect(uri, uri=True, isolation_level=None, timeout=5)) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=FULL")
        if not create and (db.execute("PRAGMA application_id").fetchone()[0] != APP_ID
                           or db.execute("PRAGMA user_version").fetchone()[0] not in (QUEUE_VERSION, SEARCH_VERSION, RELATION_VERSION, RECOVERY_VERSION)):
            raise ValueError("Expected initialized query queue")
        if not create and db.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
            raise RuntimeError("WAL unavailable")
        if not create and db.execute("PRAGMA user_version").fetchone()[0] == RECOVERY_VERSION:
            db.execute("PRAGMA busy_timeout=30")
        yield db


def initialize(path, queries, output, business, *, migrate_copy=False, detail_profile=None, partitions=None, policy=None):
    expected = SEARCH_VERSION if business == SEARCH_BUSINESS else QUEUE_VERSION
    if detail_profile is not None:
        if business != SEARCH_BUSINESS or not isinstance(detail_profile, str) or not detail_profile.strip():
            raise ValueError("Expected a versioned detail profile in a search session")
        expected = RELATION_VERSION
    if partitions is not None:
        if expected != RELATION_VERSION or type(partitions) is not int or partitions < 1:
            raise ValueError("Recovery requires a detail profile and positive partition count")
        expected = RECOVERY_VERSION
    elif policy is not None:
        raise ValueError("Retry policy requires a partitioned session")
    config = configuration(queries, output, business)
    manifest = [(identity(q), i, q) for i, q in enumerate(queries)]
    with connection(path, create=True) as db:
        if db.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
            raise RuntimeError("WAL unavailable")
        with transaction(db):
            app = db.execute("PRAGMA application_id").fetchone()[0]
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if app == version == 0 and not db.execute("SELECT 1 FROM sqlite_master").fetchone():
                for stmt in SCHEMA:
                    db.execute(stmt)
                db.execute(f"PRAGMA application_id={APP_ID}")
                db.execute("INSERT INTO session VALUES(1,?)", (encoded(config),))
            elif app != APP_ID or (version not in (VERSION, expected) and
                                   not (version == SEARCH_VERSION and expected == RELATION_VERSION) and
                                   not (version == RELATION_VERSION and expected == RECOVERY_VERSION)):
                raise ValueError("Unknown database")
            elif version != expected and not migrate_copy:
                raise ValueError("Migration requires explicit consent on a copy")
            previous = json.loads(db.execute("SELECT config FROM session WHERE id=1").fetchone()[0])
            previous.pop("workers", None)  # v1 operational metadata retained verbatim in session
            if previous != config:
                raise ValueError("Query manifest, business configuration or output differs")
            if version in (expected, SEARCH_VERSION, RELATION_VERSION):
                if db.execute("SELECT id,ordinal,query FROM task ORDER BY ordinal").fetchall() != manifest:
                    raise ValueError("Stored query manifest differs")
            else:
                for stmt in schema(expected):
                    db.execute(stmt)
                db.executemany("INSERT INTO task(id,ordinal,query) VALUES(?,?,?)", manifest)
            if expected in (RELATION_VERSION, RECOVERY_VERSION):
                from .link_store import install, check_profile
                if version not in (RELATION_VERSION, RECOVERY_VERSION):
                    install(db, detail_profile)
                check_profile(db, detail_profile)
            if expected == RECOVERY_VERSION:
                from .recovery import configure
                configure(db, partitions, policy, existing=version == expected)
            if detail_profile in (QUALITY_PROFILE, DETAIL_PROFILE):
                from .quality import install as install_quality
                if expected != RECOVERY_VERSION:
                    raise ValueError("Quality profile requires a partitioned v5 session")
                install_quality(db, existing=version==expected, migrate_copy=migrate_copy)
            if version == expected:
                return
            db.execute(f"PRAGMA user_version={expected}")


@dataclass(frozen=True)
class Lease:
    id: str
    query: str
    owner: str
    token: str
    partition: int | None = None


class LeaseLost(ValueError):
    pass


def event(db, lease, state, reason, now):
    db.execute("INSERT INTO task_event(task_id,at,state,owner,token,reason) VALUES(?,?,?,?,?,?)",
               (lease.id, now, state, lease.owner, lease.token, reason))


def deadline(now, ttl):
    if not math.isfinite(ttl) or ttl <= 0 or not math.isfinite(now + ttl):
        raise ValueError("Invalid lease duration")
    return now + ttl


def claim(db, owner, ttl=60, *, partition=None):
    if not owner:
        raise ValueError("Missing worker identity")
    with transaction(db):
        now = time.time()
        if search_paused(db):
            return None
        if db.execute("PRAGMA user_version").fetchone()[0] == RECOVERY_VERSION:
            from .recovery import claim_locked
            return claim_locked(db, "query", partition, owner, ttl)
        expires = deadline(now, ttl)
        for task_id, query, old_owner, token in db.execute(
                "SELECT id,query,owner,token FROM task WHERE token IS NOT NULL AND expires<=?", (now,)).fetchall():
            _release(db, Lease(task_id, query, old_owner, token), "RETRY_PENDING", "lease expired", now)
        row = db.execute("""SELECT id,query FROM task WHERE state IN ('PENDING','RETRY_PENDING')
                          ORDER BY ordinal LIMIT 1""").fetchone()
        if row is None:
            return None
        lease = Lease(*row, owner, uuid.uuid4().hex)
        db.execute("""UPDATE task SET owner=?,token=?,expires=?,attempts=attempts+1,state='RUNNING'
                      WHERE id=?""", (owner, lease.token, expires, lease.id))
        event(db, lease, "RUNNING", "claim", now)
        return lease


def require(db, lease):
    now = time.time()
    row = db.execute("SELECT state FROM task WHERE id=? AND owner=? AND token=? AND expires>?",
                     (lease.id, lease.owner, lease.token, now)).fetchone()
    if row is None:
        raise LeaseLost("Expired or replaced lease")
    return row[0], now


def renew(db, lease, ttl=60):
    with transaction(db):
        state, now = require(db, lease)
        db.execute("UPDATE task SET expires=max(expires,?) WHERE id=?", (deadline(now, ttl), lease.id))
        event(db, lease, state, "renew", now)


def _release(db, lease, state, reason, now):
    # Internal to transactions that have checked expiry or current ownership.
    db.execute("UPDATE task SET state=?,owner=NULL,token=NULL,expires=NULL WHERE id=? AND token=?",
               (state, lease.id, lease.token))
    event(db, lease, state, reason, now)


def stop(db, lease, state, reason):
    if state not in ("RETRY_PENDING","INCOMPLETE","RESTRICTED","REVIEW_REQUIRED") or not reason.strip():
        raise ValueError("Invalid transition or missing reason")
    with transaction(db):
        _, now = require(db, lease)
        if lease.partition is not None and state in ("INCOMPLETE","RETRY_PENDING"):
            from .recovery import fail_locked, classify
            return fail_locked(db, lease, classify(reason), reason, now)
        _release(db, lease, state, reason, now)


def observe(db, lease, links, *, end_marker=None):
    """Persist each observed link. Only the offline adapter has a recognized end marker."""
    if end_marker not in (None, "fixture:end-of-list"):
        raise ValueError("Unknown end evidence")
    if isinstance(links, str):
        raise ValueError("Expected a collection of links")
    links = tuple(links)
    if any(not isinstance(link, str) or not link.strip() for link in links):
        raise ValueError("Invalid observed link")
    with transaction(db):
        state, now = require(db, lease)
        if state != "RUNNING":
            raise ValueError("Discovery closed")
        for link in links:
            db.execute("INSERT INTO observation(task_id,link) VALUES(?,?) ON CONFLICT DO NOTHING",
                       (lease.id, link))
        if end_marker:
            if is_search(db):
                raise ValueError("Search adapter evidence required")
            db.execute("UPDATE task SET end_proof=?,state='DISCOVERED' WHERE id=?", (end_marker, lease.id))
            event(db, lease, "DISCOVERED", end_marker, now)


def resolve(db, lease, link, outcome):
    if outcome not in ("fixture:saved","fixture:excluded"):
        raise ValueError("Missing fixture resolution")
    with transaction(db):
        state, _ = require(db, lease)
        if state != "DISCOVERED" or db.execute("""UPDATE observation SET outcome=? WHERE task_id=?
                AND link=? AND (outcome IS NULL OR outcome=?)""", (outcome,lease.id,link,outcome)).rowcount != 1:
            raise ValueError("Unknown link, conflicting outcome or discovery still open")


def complete(db, lease):
    with transaction(db):
        state, now = require(db, lease)
        if state != "DISCOVERED" or not db.execute("""SELECT 1 FROM task WHERE id=? AND end_proof IS NOT NULL
                AND NOT EXISTS(SELECT 1 FROM observation WHERE task_id=task.id AND outcome IS NULL)""",
                (lease.id,)).fetchone():
            raise ValueError("Missing end evidence or unresolved links")
        _release(db, lease, "COMPLETED", "end evidence and all observations reconciled", now)


def is_search(db):
    return db.execute("PRAGMA user_version").fetchone()[0] in (SEARCH_VERSION, RELATION_VERSION, RECOVERY_VERSION)


def search_paused(db):
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version >= RELATION_VERSION and db.execute(
            "SELECT 1 FROM link_task WHERE state='RESTRICTED' LIMIT 1").fetchone():
        return True
    return version in (SEARCH_VERSION, RELATION_VERSION, RECOVERY_VERSION) and db.execute(
        "SELECT 1 FROM task WHERE state='RESTRICTED' LIMIT 1").fetchone() is not None


def valid_end_proof(query, evidence):
    reason = evidence.get("reason")
    terminal = (
        (reason == "feed-end" and evidence.get("feed") and evidence.get("end")
         and evidence.get("observed", 0) > 0)
        or (reason == "explicit-empty" and evidence.get("empty") and not evidence.get("feed"))
        or (reason == "single-place" and evidence.get("single") and not evidence.get("feed"))
    )
    return (terminal and evidence.get("query") == query and evidence.get("verified")
            and not any(evidence.get(k) for k in ("loading", "restricted", "pending")))


def search_batch(db, lease, links, state, evidence):
    """One fenced commit for every DOM batch, including the final proof or restriction."""
    if state not in ("RUNNING", "INCOMPLETE", "RESTRICTED", "DISCOVERED"):
        raise ValueError("Invalid search transition")
    with transaction(db):
        current, now = require(db, lease)
        if not is_search(db) or current != "RUNNING" or identity(lease.query) != lease.id:
            raise ValueError("Expected active search trial")
        db.executemany("INSERT INTO observation(task_id,link) VALUES(?,?) ON CONFLICT DO NOTHING",
                       ((lease.id, link) for link in links))
        if search_paused(db) and state != "RESTRICTED":
            state = "INCOMPLETE"
            evidence = dict(evidence, reason="session paused")
        if state == "DISCOVERED" and evidence.get("reason") == "explicit-empty" and db.execute(
                "SELECT 1 FROM observation WHERE task_id=? LIMIT 1", (lease.id,)).fetchone():
            state = "INCOMPLETE"
            evidence = dict(evidence, reason="empty conflicts with previously observed links")
        if state == "DISCOVERED":
            if not valid_end_proof(lease.query, evidence):
                raise ValueError("Search end proof missing")
            if db.execute("PRAGMA user_version").fetchone()[0] >= RELATION_VERSION:
                count = db.execute("SELECT count(*) FROM observation WHERE task_id=?", (lease.id,)).fetchone()[0]
                if (count == 0) != (evidence["reason"] == "explicit-empty") or evidence.get("observed", 0) > count:
                    raise ValueError("Search end proof conflicts with stored observations")
            db.execute("UPDATE task SET end_proof=? WHERE id=?", (encoded(evidence), lease.id))
        if state in ("INCOMPLETE","RESTRICTED") and lease.partition is not None:
            from .recovery import fail_locked, classify
            reason = evidence.get("reason", "unknown")
            return fail_locked(db, lease, "restricted" if state=="RESTRICTED" else classify(reason), reason, now)
        if state != "RUNNING":
            _release(db, lease, state, encoded(evidence).decode(), now)
        if state == "DISCOVERED" and db.execute("PRAGMA user_version").fetchone()[0] >= RELATION_VERSION:
            from .link_store import complete_discovered
            if complete_discovered(db, "id=?", (lease.id,)):
                return "COMPLETED"
        return state
