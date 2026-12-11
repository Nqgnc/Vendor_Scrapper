"""Session-local detail work. The URL itself is the binary-collated alias key."""
from dataclasses import dataclass
import json
import time
import uuid

from .query_queue import Lease, LeaseLost, _release, deadline, search_paused, valid_end_proof
from .run_store import transaction, RECOVERY_VERSION
from .storage_io import encoded, records

RESOLVED = ("ACCEPTED", "REJECTED", "DUPLICATE_VERIFIED")
UNRESOLVED = ("RETRY_PENDING", "INCOMPLETE", "RESTRICTED", "REVIEW_REQUIRED")
STATES = ("PENDING", "RUNNING") + RESOLVED + UNRESOLVED

DDL = (
    "CREATE TABLE detail_config(id INTEGER PRIMARY KEY CHECK(id=1), profile TEXT NOT NULL)",
    """CREATE TABLE place(id INTEGER PRIMARY KEY, accepted_url TEXT NOT NULL UNIQUE
           REFERENCES link_task(url), payload BLOB NOT NULL)""",
    f"""CREATE TABLE link_task(url TEXT PRIMARY KEY NOT NULL CHECK(length(url)>0),
        state TEXT NOT NULL DEFAULT 'PENDING' CHECK(state IN {STATES}),
        owner TEXT, token TEXT UNIQUE, expires REAL, attempts INTEGER NOT NULL DEFAULT 0,
        place_id INTEGER REFERENCES place(id), evidence BLOB,
        CHECK((state='RUNNING')=(token IS NOT NULL)),
        CHECK((token IS NULL)=(expires IS NULL) AND (token IS NULL)=(owner IS NULL)),
        CHECK((state IN ('ACCEPTED','DUPLICATE_VERIFIED'))=(place_id IS NOT NULL)),
        CHECK(state NOT IN {RESOLVED} OR evidence IS NOT NULL))""",
    "CREATE INDEX link_ready ON link_task(url) WHERE state IN ('PENDING','RETRY_PENDING')",
    "CREATE INDEX link_expiry ON link_task(expires) WHERE token IS NOT NULL",
    "CREATE INDEX link_restricted ON link_task(state) WHERE state='RESTRICTED'",
    "CREATE INDEX query_restricted ON task(state) WHERE state='RESTRICTED'",
    "CREATE INDEX observation_by_url ON observation(link,task_id)",
    "CREATE INDEX unresolved_by_query ON observation(task_id) WHERE outcome IS NULL",
    """CREATE TRIGGER query_completion_event AFTER UPDATE OF state ON task
        WHEN new.state='COMPLETED' AND old.state='DISCOVERED' BEGIN
        INSERT INTO task_event(task_id,at,state,reason) VALUES(new.id,
            (julianday('now')-2440587.5)*86400,'COMPLETED','all observed links resolved');
        END""",
    """CREATE TRIGGER observation_enqueue AFTER INSERT ON observation BEGIN
        INSERT INTO link_task(url) VALUES(new.link) ON CONFLICT(url) DO NOTHING;
        UPDATE observation SET outcome=(SELECT state FROM link_task WHERE url=new.link)
        WHERE task_id=new.task_id AND link=new.link AND EXISTS (
            SELECT 1 FROM link_task WHERE url=new.link AND state IN ('ACCEPTED','REJECTED','DUPLICATE_VERIFIED'));
        END""",
)


def complete_discovered(db, selection, params):
    """Caller owns the write transaction; selection is internal SQL over affected query IDs."""
    return db.execute(f"""UPDATE task SET state='COMPLETED' WHERE {selection} AND state='DISCOVERED'
        AND end_proof IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM observation WHERE task_id=task.id AND outcome IS NULL)""", params).rowcount


def install(db, profile):
    # A v3 search database has no trusted detail results; refuse ambiguous imports.
    if db.execute("SELECT 1 FROM observation WHERE outcome IS NOT NULL LIMIT 1").fetchone():
        raise ValueError("Unverified historical outcomes require review")
    if db.execute("SELECT 1 FROM task WHERE state='COMPLETED' LIMIT 1").fetchone():
        raise ValueError("Unexpected completed search-only query")
    for query, proof, count in db.execute("""SELECT query,end_proof,
            (SELECT count(*) FROM observation WHERE task_id=task.id) FROM task WHERE state='DISCOVERED'"""):
        evidence = json.loads(proof or "{}")
        if (not valid_end_proof(query, evidence) or (count == 0) != (evidence["reason"] == "explicit-empty")
                or evidence.get("observed", 0) > count):
            raise ValueError("Cannot migrate discovery without matching evidence")
    # A copied search lease belongs to the old worker, even if its timestamp is still valid.
    for task_id, query, owner, token in db.execute(
            "SELECT id,query,owner,token FROM task WHERE token IS NOT NULL").fetchall():
        _release(db, Lease(task_id,query,owner,token), "RETRY_PENDING", "migration of search copy", time.time())
    for statement in DDL:
        db.execute(statement)
    db.execute("INSERT INTO detail_config VALUES(1,?)", (profile,))
    db.execute("INSERT INTO link_task(url) SELECT DISTINCT link FROM observation")
    complete_discovered(db, "1", ())


def check_profile(db, profile):
    if db.execute("SELECT profile FROM detail_config WHERE id=1").fetchone() != (profile,):
        raise ValueError("Incompatible detail profile")


@dataclass(frozen=True)
class LinkLease:
    url: str
    owner: str
    token: str
    partition: int | None = None


def claim_link(db, owner, profile, ttl=60, *, partition=None):
    if not owner:
        raise ValueError("Missing worker")
    with transaction(db):
        return _claim_locked(db, owner, profile, ttl, partition)


def _claim_locked(db, owner, profile, ttl, partition=None):
    check_profile(db, profile)
    if search_paused(db):
        return None
    if db.execute("PRAGMA user_version").fetchone()[0] == RECOVERY_VERSION:
        from .recovery import claim_locked
        return claim_locked(db, "link", partition, owner, ttl)
    now = time.time()
    until = deadline(now, ttl)
    db.execute("""UPDATE link_task SET state='RETRY_PENDING', token=NULL, owner=NULL, expires=NULL
                  WHERE expires<=? AND token IS NOT NULL""", (now,))
    row = db.execute("""SELECT url FROM link_task WHERE state IN ('PENDING','RETRY_PENDING')
                        ORDER BY url LIMIT 1""").fetchone()
    if row is None:
        return None
    lease = LinkLease(row[0], owner, uuid.uuid4().hex)
    db.execute("""UPDATE link_task SET state='RUNNING',owner=?,token=?,expires=?,attempts=attempts+1
                  WHERE url=?""", (owner,lease.token,until,lease.url))
    return lease


def require_link(db, lease):
    now = time.time()
    if not db.execute("""SELECT 1 FROM link_task WHERE url=? AND owner=? AND token=? AND expires>?""",
                      (lease.url,lease.owner,lease.token,now)).fetchone():
        raise LeaseLost("Link lease expired or replaced")
    return now


def renew_link(db, lease, ttl=60):
    with transaction(db):
        now = require_link(db,lease)
        if search_paused(db):
            raise ValueError("Session paused")
        db.execute("UPDATE link_task SET expires=max(expires,?) WHERE url=?",
                   (deadline(now,ttl),lease.url))


def finish_link(db, lease, state, **decision):
    outcome, _ = _finish(db, lease, state, None, 0, **decision)
    return outcome


def advance_link(db, lease, state, profile, *, ttl=60, **decision):
    """Commit this result and claim the next URL using a single durable transaction."""
    if state not in RESOLVED:
        raise ValueError("Use finish_link to release unresolved work")
    return _finish(db, lease, state, profile, ttl, **decision)


def _finish(db, lease, state, next_profile, ttl, *, reason, record=None, verified_url=None, evidence=None, identity_proof=None, page_url=None):
    """Terminal outcomes require explicit source evidence from the detail adapter."""
    if state not in RESOLVED + UNRESOLVED or not isinstance(reason,str) or not reason.strip():
        raise ValueError("Invalid transition or missing reason")
    if state in RESOLVED and (not isinstance(evidence,str) or not evidence.strip()):
        raise ValueError("Missing decision evidence")
    if state == "REJECTED" and reason != "out of scope":
        raise ValueError("Rejection requires an evidenced business exclusion")
    payload = None
    if state == "ACCEPTED":
        payload = encoded(records(encoded([record]))[0])
        if (record["url"] != lease.url or record["stt"] < 1 or not record["title"].strip() or
                any(record[key] for key in ("email","totalScore","facebook","instagram","source"))):
            raise ValueError("Record violates restaurant contract or URL binding")
    elif record is not None:
        raise ValueError("Unexpected record")
    if identity_proof is None and (state == "DUPLICATE_VERIFIED") != (verified_url is not None):
        raise ValueError("Verified alias needs one accepted target")
    with transaction(db):
        require_link(db,lease)
        if search_paused(db) and state != "RESTRICTED":
            state, reason, evidence, verified_url = "INCOMPLETE", "session paused", None, None
        if lease.partition is not None and state in ("INCOMPLETE","RETRY_PENDING","RESTRICTED"):
            from .recovery import fail_locked, classify
            return fail_locked(db, lease, "restricted" if state=="RESTRICTED" else classify(reason), reason, time.time()), None
        place_id = None
        if identity_proof is not None:
            from .quality import reconcile, QUALITY_PROFILE
            from .identity import DETAIL_PROFILE
            profile = db.execute("SELECT profile FROM detail_config WHERE id=1").fetchone()[0]
            if profile not in (QUALITY_PROFILE, DETAIL_PROFILE):
                raise ValueError("Incompatible identity profile")
            if profile == DETAIL_PROFILE and payload is not None and page_url != lease.url:
                from .identity import maps_page
                if not maps_page(page_url):
                    raise ValueError("Missing verified Maps URL for detail payload")
                payload = encoded(record | {"url": page_url})
            state,place_id = reconcile(db,identity_proof,payload, normalize=profile == DETAIL_PROFILE)
            if state=="REVIEW_REQUIRED":
                reason="conflicting identity or nonempty place fields"
            evidence=encoded(dict(detail=evidence,keys=identity_proof,page_url=page_url,
                                  incoming=json.loads(payload) if payload and state!="ACCEPTED" else None)).decode()
        if state == "ACCEPTED":
            place_id = db.execute("INSERT INTO place(accepted_url,payload) VALUES(?,?)",
                                  (lease.url,payload)).lastrowid
        elif state == "DUPLICATE_VERIFIED" and place_id is None:
            target = db.execute("SELECT id FROM place WHERE accepted_url=?", (verified_url,)).fetchone()
            if target is None:
                raise ValueError("Missing verified place in this session")
            place_id = target[0]
        if identity_proof and place_id is not None:
            if page_url:
                db.executemany("INSERT INTO maps_identifier VALUES(?,?,?,?) ON CONFLICT(kind,value) DO NOTHING",
                               ((kind,value,place_id,page_url) for kind,value in identity_proof))
            if state=="DUPLICATE_VERIFIED":
                verified_url=db.execute("SELECT accepted_url FROM place WHERE id=?",(place_id,)).fetchone()[0]
        db.execute("""UPDATE link_task SET state=?,place_id=?,evidence=?,owner=NULL,token=NULL,expires=NULL
                      WHERE url=?""", (state,place_id,encoded(dict(reason=reason,evidence=evidence,
                                                                  verified_url=verified_url)),lease.url))
        if state in RESOLVED:
            db.execute("UPDATE observation SET outcome=? WHERE link=?", (state,lease.url))
            complete_discovered(db, "id IN (SELECT task_id FROM observation WHERE link=?)", (lease.url,))
        next_lease = _claim_locked(db, lease.owner, next_profile, ttl, lease.partition) if next_profile is not None else None
        return state, next_lease
