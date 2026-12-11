"""Deferred retry for an explicitly partitioned, two-stage SQLite trial."""
from dataclasses import asdict, dataclass
import json
import math
import sqlite3
import time
import uuid

from . import query_queue as q
from . import link_store as h
from .run_store import transaction
from .identity import DETAIL_PROFILE, QUALITY_PROFILE
from .storage_io import encoded


@dataclass(frozen=True)
class Policy:
    backoff: float = 1
    cap: float = 30
    query_seconds: float = 90
    detail_seconds: float = 35
    navigation_seconds: float = 10
    selector_seconds: float = 6
    storage_seconds: float = 1

    def __post_init__(self):
        if any(not math.isfinite(x) or x <= 0 for x in asdict(self).values()):
            raise ValueError("Policy limits must be finite and positive")


# Maximum total failed attempts (including the first); exponential delay factor.
RULES = {"navigation": (3,1), "slow_page": (3,2), "network": (4,1),
         "feed": (2,2), "browser": (2,1), "selector": (2,2), "crash": (3,1)}


def classify(error):
    if isinstance(error,q.LeaseLost):
        return "lease_lost"
    if isinstance(error,sqlite3.Error):
        return "sqlite_busy" if busy(error) else "storage"
    msg=str(error).lower()
    for kind, signals in (
        ("restricted",("limited view","captcha","http 429","http 403","http 401","http 451","session paused")),
        ("browser",("browser has been closed","target closed","page has been closed","target page","browser closed","page crashed")),
        ("selector",("selector","locator.","waiting for locator","missing required","field not verified")),
        ("feed",("feed disappeared","unknown feed")),
        ("slow_page",("slow page","loading deadline","load timeout","detail deadline")),
        ("navigation",("navigation","goto","timeout","timed out")),
        ("network",("net::","request failed","connection","http 5","network"))):
        if any(signal in msg for signal in signals):
            return kind
    return "review"


def busy(error):
    return getattr(error,"sqlite_errorcode",0) & 255 in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)


class PendingWrite(Exception):
    """Payload and fenced write remain in memory while the caller handles contention."""
    def __init__(self, write):
        self.write=write
        super().__init__("SQLite write pending; retry the retained payload after storage recovers")

    def resume(self, seconds=1):
        return write_cached(self.write, seconds)


def write_cached(write, seconds=1):
    """Replay only the SQLite callable, including its fence. Never repeats a network call."""
    end=time.monotonic()+seconds
    delay=.005
    while True:
        try:
            return write()
        except sqlite3.OperationalError as exc:
            left=end-time.monotonic()
            if not busy(exc):
                if getattr(exc, "sqlite_errorcode", 0) & 255 in (
                        sqlite3.SQLITE_FULL, sqlite3.SQLITE_IOERR, sqlite3.SQLITE_READONLY):
                    raise PendingWrite(write) from exc
                raise
            if left <= 0:
                raise PendingWrite(write) from exc
            time.sleep(min(left,delay))
            delay=min(.05,delay*2)


class Deadline:
    def __init__(self, seconds, *, navigation=10, selector=6):
        self.end=time.monotonic()+seconds
        self.navigation=navigation
        self.selector=selector

    def navigation_ms(self):
        return self.ms(self.navigation)

    def selector_ms(self):
        return self.ms(self.selector)

    def ms(self, stage_seconds):
        """Pass this remaining timeout to each blocking browser action."""
        left=min(stage_seconds,self.end-time.monotonic())
        if left<=0:
            raise TimeoutError("detail deadline")
        return max(1,int(left*1000))


def configure(db, partitions, policy, *, existing):
    policy=policy or Policy()
    config=encoded(asdict(policy))
    if existing:
        if db.execute("SELECT parts,policy FROM recovery_config").fetchone()!=(partitions,config):
            raise ValueError("Incompatible partition manifest or retry policy")
        return
    db.execute("CREATE TABLE recovery_config(parts INTEGER NOT NULL,policy BLOB NOT NULL)")
    db.execute("INSERT INTO recovery_config VALUES(?,?)",(partitions,config))
    db.execute("""CREATE TABLE fault_event(id INTEGER PRIMARY KEY,stage TEXT NOT NULL,item TEXT NOT NULL,
        kind TEXT NOT NULL,reason TEXT NOT NULL,at REAL NOT NULL,failures INTEGER NOT NULL,
        crashes INTEGER NOT NULL,next_at REAL,state TEXT NOT NULL)""")
    for table in ("task","link_task"):
        # A lease copied from another database must not authorize writes here.
        db.execute(f"""UPDATE {table} SET owner=NULL,token=NULL,expires=NULL,state='RETRY_PENDING'
                      WHERE token IS NOT NULL""")
        for col in ("failures INTEGER NOT NULL DEFAULT 0","crashes INTEGER NOT NULL DEFAULT 0",
                    "next_at REAL NOT NULL DEFAULT 0"):
            db.execute(f"ALTER TABLE {table} ADD COLUMN {col}")
        db.execute(f"""ALTER TABLE {table} ADD COLUMN wake REAL GENERATED ALWAYS AS
            (CASE WHEN state='RUNNING' THEN expires WHEN state IN ('PENDING','RETRY_PENDING') THEN next_at END) VIRTUAL""")
    db.execute("ALTER TABLE task ADD COLUMN part INTEGER NOT NULL DEFAULT 0")
    db.execute("UPDATE task SET part=ordinal % ?",(partitions,))
    db.execute("CREATE INDEX partition_ready ON task(part,wake,ordinal) WHERE wake IS NOT NULL")
    db.execute("""CREATE INDEX partition_open ON task(part) WHERE state NOT IN ('DISCOVERED','COMPLETED')""")
    db.execute("""CREATE TABLE part_link(part INTEGER NOT NULL,url TEXT NOT NULL REFERENCES link_task(url)
        DEFERRABLE INITIALLY DEFERRED,wake REAL,blocked INTEGER NOT NULL,PRIMARY KEY(part,url))""")
    db.execute("CREATE INDEX member_url ON part_link(url)")
    db.execute("CREATE INDEX member_ready ON part_link(part,wake,url) WHERE wake IS NOT NULL")
    db.execute("CREATE INDEX member_blocked ON part_link(part) WHERE blocked=1")
    blocked="state IN ('INCOMPLETE','RESTRICTED','REVIEW_REQUIRED')"
    db.execute(f"""INSERT INTO part_link SELECT DISTINCT task.part,link,l.wake,l.{blocked} FROM observation
        JOIN task ON task.id=task_id JOIN link_task l ON l.url=link""")
    # Handle either AFTER INSERT trigger order, including a not-yet-created URL.
    db.execute(f"""CREATE TRIGGER assign_member AFTER INSERT ON observation BEGIN
        INSERT INTO part_link(part,url,wake,blocked) SELECT part,new.link,
          CASE WHEN l.url IS NULL THEN 0 ELSE l.wake END,coalesce(l.{blocked},0)
          FROM task LEFT JOIN link_task l ON l.url=new.link
          WHERE task.id=new.task_id ON CONFLICT(part,url) DO NOTHING; END""")
    db.execute(f"""CREATE TRIGGER member_status AFTER UPDATE OF state,expires,next_at ON link_task BEGIN
        UPDATE part_link SET wake=new.wake,blocked=new.{blocked} WHERE url=new.url; END""")


def session_policy(db):
    return Policy(**json.loads(db.execute("SELECT policy FROM recovery_config").fetchone()[0]))


def phase(db, part):
    """Return the next stage and its earliest wake time; no sleeping under a transaction."""
    if type(part) is not int:
        raise ValueError("Integer partition required")
    if db.in_transaction:
        return _phase(db, part)
    db.execute("BEGIN")
    try:
        return _phase(db, part)
    finally:
        db.rollback()


def _phase(db, part):
    if q.search_paused(db):
        return "RESTRICTED",None
    if db.execute("SELECT 1 FROM recovery_config WHERE ? >= 0 AND ? < parts",(part,part)).fetchone() is None:
        raise ValueError("Unknown partition")
    for stage,table in (("query","task"),("link","part_link")):
        row=db.execute(f"""SELECT wake FROM {table} WHERE part=? AND wake IS NOT NULL
                            ORDER BY wake LIMIT 1""",(part,)).fetchone()
        if row:
            return stage,row[0]
        condition="state NOT IN ('DISCOVERED','COMPLETED')" if stage=="query" else "blocked=1"
        if db.execute(f"SELECT 1 FROM {table} WHERE part=? AND {condition} LIMIT 1",(part,)).fetchone():
            return stage+"_blocked",None
    return "done",None


def claim_locked(db, stage, part, owner, ttl):
    if type(part) is not int:
        raise ValueError("Partition identity required")
    if stage=="link" and db.execute("""SELECT 1 FROM task WHERE part=? AND state NOT IN
            ('DISCOVERED','COMPLETED') LIMIT 1""",(part,)).fetchone():
        return None
    query=stage=="query"
    while True:
        now=time.time()
        if query:
            row=db.execute("""SELECT id,query,state,owner,token FROM task WHERE part=? AND wake<=?
                ORDER BY wake,ordinal LIMIT 1""",(part,now)).fetchone()
        else:
            row=db.execute("""SELECT l.url,l.url,l.state,l.owner,l.token FROM part_link m
                JOIN link_task l ON l.url=m.url WHERE m.part=? AND m.wake<=?
                ORDER BY m.wake,m.url LIMIT 1""",(part,now)).fetchone()
        if row is None:
            return None
        key,value,state,prior,old=row
        if state!="RUNNING":
            break
        lost=q.Lease(key,value,prior,old,part) if query else h.LinkLease(key,prior,old,part)
        fail_locked(db,lost,"crash","lease expired",now)
    table,pk=("task","id") if query else ("link_task","url")
    token=uuid.uuid4().hex
    db.execute(f"""UPDATE {table} SET state='RUNNING',owner=?,token=?,expires=?,attempts=attempts+1
                   WHERE {pk}=?""",(owner,token,q.deadline(now,ttl),key))
    if query:
        lease=q.Lease(key,value,owner,token,part)
        q.event(db,lease,"RUNNING","claim",now)
        return lease
    return h.LinkLease(key,owner,token,part)


def fail_locked(db,lease,kind,reason,now):
    query=isinstance(lease,q.Lease)
    table,pk,key=("task","id",lease.id) if query else ("link_task","url",lease.url)
    failed,crashed=db.execute(f"SELECT failures,crashes FROM {table} WHERE {pk}=?",(key,)).fetchone()
    if reason == "session paused":
        kind = "paused"
    elif classify(reason) == "restricted":
        kind = "restricted"
    failed+=int(kind not in ("crash","paused"))
    crashed+=int(kind=="crash")
    state="REVIEW_REQUIRED"
    due=None
    if kind=="paused":
        state="INCOMPLETE"
    elif kind=="restricted":
        state="RESTRICTED"
    elif kind in RULES:
        budget,factor=RULES[kind]
        count=crashed if kind=="crash" else failed
        if count<budget:
            policy=session_policy(db)
            due=now+min(policy.cap,policy.backoff*factor*2**(count-1))
            state="RETRY_PENDING"
    db.execute(f"""UPDATE {table} SET state=?,owner=NULL,expires=NULL,token=NULL,next_at=?,
        failures=?,crashes=? WHERE {pk}=?""",(state,due or 0,failed,crashed,key))
    db.execute("INSERT INTO fault_event(stage,item,kind,reason,at,failures,crashes,next_at,state) VALUES(?,?,?,?,?,?,?,?,?)",
               ("query" if query else "link",key,kind,str(reason)[:1000],now,failed,crashed,due,state))
    if query:
        q.event(db,lease,state,str(reason)[:1000],now)
    return state


def fail(db, lease, kind, reason):
    with transaction(db):
        if isinstance(lease,q.Lease):
            _,now=q.require(db,lease)
        else:
            now=h.require_link(db,lease)
        if lease.partition is None:
            raise ValueError("Expected recovery lease")
        if q.search_paused(db) and kind != "restricted":
            kind,reason="paused","session paused"
        return fail_locked(db,lease,kind,reason,now)


class DetailFault(Exception):
    def __init__(self,kind,reason):
        self.kind=kind
        super().__init__(reason)


def optional_text(value, *, absence_verified):
    if value is None or not value.strip():
        if not absence_verified:
            raise DetailFault("selector","field not verified")
        return ""
    return value


def _readable_lease(db, lease):
    row = db.execute("""SELECT owner,expires FROM link_task WHERE url=? AND token=? AND owner=?
                        AND expires>?""",(lease.url,lease.token,lease.owner,time.time())).fetchone()
    if row is None:
        raise q.LeaseLost("Link lease expired or replaced")
    if q.search_paused(db):
        raise DetailFault("restricted","session paused")
    return row


def detail_attempt(db,lease,profile,read,policy=None):
    """read(lease, deadline) returns finish_link decision kwargs; it runs outside SQLite."""
    if policy is None:
        policy = session_policy(db)
    limit=Deadline(policy.detail_seconds,navigation=policy.navigation_seconds,selector=policy.selector_seconds)
    # The usual 60-second lease already covers a 35-second detail attempt.
    try:
        _, expiry = _readable_lease(db, lease)
    except DetailFault as exc:
        return write_cached(lambda reason=str(exc): fail(db,lease,"paused",reason),policy.storage_seconds),None
    required = policy.detail_seconds + policy.storage_seconds + 1
    if expiry - time.time() < required:
        write_cached(lambda: h.renew_link(db,lease,required),policy.storage_seconds)
    try:
        if profile in (QUALITY_PROFILE, DETAIL_PROFILE):
            from .quality import cached, decision as classify_page
            decision = cached(db,lease) or classify_page(lease,read(lease,limit))
        else:
            decision=read(lease,limit)
        limit.ms(policy.detail_seconds)
        if decision.get("state") == "ACCEPTED":
            row = decision.get("record") or {}
            if not isinstance(row,dict) or not row.get("title") or row.get("url") != lease.url:
                raise DetailFault("selector","missing required title or bound URL")
    except (q.LeaseLost,sqlite3.Error):
        raise
    except Exception as exc:
        kind=exc.kind if isinstance(exc,DetailFault) else classify(exc)
        return write_cached(lambda reason=str(exc): fail(db,lease,kind,reason),policy.storage_seconds),None
    if decision["state"] not in h.RESOLVED:
        return write_cached(lambda: h.finish_link(db,lease,**decision),policy.storage_seconds),None
    return write_cached(lambda: h.advance_link(db,lease,profile=profile,**decision),policy.storage_seconds)
