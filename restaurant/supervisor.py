"""Linux lifecycle ownership and durable recovery decisions for the v5 coordinator."""
from contextlib import contextmanager
import ctypes
import os
from queue import Empty, Queue
from pathlib import Path
import signal
import threading
import time
import uuid

from . import query_queue as q, recovery
from .link_store import LinkLease
from .run_store import transaction

TAG = "VENDOR_SCRAPER_GENERATION"


class StopFlag:
    """Single coordinator writer; killing a reader cannot strand a mutex."""
    def __init__(self,ctx):
        self.value=ctx.RawValue("b",0)

    def set(self):
        self.value.value=1

    def is_set(self):
        return bool(self.value.value)


class BudgetExceeded(RuntimeError):
    pass


class Pulse:
    """Independent liveness clock. Only the main loop can report a new task/deadline."""
    def __init__(self, beat, pipe):
        self.beat = beat
        self.pipe = pipe
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._tick, daemon=True)

    def _tick(self):
        while not self.stop.wait(.5):
            self.beat.value = time.monotonic()

    def __enter__(self):
        self.beat.value = time.monotonic()
        self.thread.start()
        return self

    def __exit__(self,*exc):
        self.stop.set()
        self.thread.join(1)

    def action(self, stage, seconds, lease=None, browser=None):
        now=time.monotonic()
        self.pipe.send(("activity",dict(stage=stage,at=now,deadline=now+seconds,
            task=getattr(lease,"query",getattr(lease,"url",None)),token=getattr(lease,"token",None),browser=browser)))


def setup(db):
    with transaction(db):
        db.execute("""CREATE TABLE IF NOT EXISTS supervisor_generation(
            id TEXT PRIMARY KEY, part INTEGER NOT NULL, pid INTEGER, owner TEXT, active INTEGER NOT NULL,
            blocked INTEGER NOT NULL DEFAULT 0, due REAL NOT NULL DEFAULT 0)""")
        db.execute("""CREATE TABLE IF NOT EXISTS supervisor_event(
            part INTEGER NOT NULL,scope TEXT NOT NULL,reason TEXT NOT NULL,at REAL NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS supervisor_browser(
            generation TEXT NOT NULL REFERENCES supervisor_generation(id),
            pid INTEGER NOT NULL,birth INTEGER NOT NULL,sid INTEGER NOT NULL,
            PRIMARY KEY(generation,pid,birth))""")
        db.execute("CREATE INDEX IF NOT EXISTS supervisor_budget ON supervisor_event(part,scope)")


def reserve(db,part,scope,reason,limit):
    """Caller holds the SQLite writer fence. Count a recovery action, not a task retry."""
    count=db.execute("SELECT count(*) FROM supervisor_event WHERE part=? AND scope=?",(part,scope)).fetchone()[0]
    if count>=limit:
        return None
    db.execute("INSERT INTO supervisor_event VALUES(?,?,?,?)",(part,scope,reason,time.time()))
    return count+1


def local_repair(db,part,scope,reason,settings):
    def charge():
        with transaction(db):
            if q.search_paused(db):
                return False
            count=reserve(db,part,scope,reason,settings[scope])
            if count is None:
                db.execute("UPDATE supervisor_generation SET blocked=1 WHERE part=? AND active=1",(part,))
                return None
            return count
    allowed=recovery.write_cached(charge)
    if allowed is None:
        raise BudgetExceeded(f"{scope} recovery budget exhausted")
    if allowed:
        time.sleep(min(settings["limit"]/2,settings["backoff"]*2**min(20,allowed-1)))
    return allowed and not q.search_paused(db)


def retire(db,generation,reason,restart,settings):
    """Only called after death/cleanup. Revoke exactly this incarnation's surviving leases."""
    return recovery.write_cached(lambda: _retire(db,generation,reason,restart,settings))


def _retire(db,generation,reason,restart,settings):
    with transaction(db):
        item=db.execute("SELECT part,owner,active,blocked FROM supervisor_generation WHERE id=?",(generation,)).fetchone()
        if not item or not item[2]:
            return None
        part,owner,_,already_blocked=item
        paused=q.search_paused(db)
        for table,key,cls in (("task","id",q.Lease),("link_task","url",LinkLease)):
            fields="id,query" if table=="task" else "url"
            for row in db.execute(f"SELECT {fields},token FROM {table} WHERE owner=? AND state='RUNNING' AND token IS NOT NULL",(owner,)).fetchall():
                lease=cls(*row[:-1],owner,row[-1],part)
                if restart or paused:
                    recovery.fail_locked(db,lease,"paused" if paused else "crash",reason,time.time())
                else:
                    # Voluntary shutdown or fatal storage/configuration failure:
                    # return the fenced item without charging a technical attempt.
                    db.execute(f"""UPDATE {table} SET state='RETRY_PENDING',owner=NULL,token=NULL,
                        expires=NULL,next_at=0 WHERE {key}=? AND owner=? AND token=?""",
                        (row[0],owner,row[-1]))
                    if table=="task":
                        q.event(db,lease,"RETRY_PENDING",reason,time.time())
        delay=None
        blocked=0
        if restart and not paused and not already_blocked:
            phase,_=recovery.phase(db,part)
            restart=phase in ("query","link")
        if restart and not paused and not already_blocked:
            count=reserve(db,part,"worker",reason,settings["worker"])
            if count is None:
                blocked=1
            else:
                delay=min(settings["limit"],settings["backoff"]*2**min(20,count-1))
        db.execute("UPDATE supervisor_generation SET active=0,blocked=max(blocked,?),due=? WHERE id=?",
                   (blocked,time.time()+delay if delay is not None else 0,generation))
        return delay


@contextmanager
def ownership_boundary():
    # Orphaned Chromium grandchildren can then be waited for by this coordinator.
    libc=ctypes.CDLL(None,use_errno=True)
    previous=ctypes.c_int()
    if libc.prctl(37,ctypes.byref(previous),0,0,0) or libc.prctl(36,1,0,0,0):
        raise OSError(ctypes.get_errno(),"Cannot establish child subreaper")
    try: yield
    finally: libc.prctl(36,previous.value,0,0,0)


def stat(pid):
    try:
        parts=Path(f"/proc/{pid}/stat").read_text().rsplit(")",1)[1].split()
        return parts[0],int(parts[1]),int(parts[19])
    except (FileNotFoundError,ProcessLookupError):
        return None


def members(generation):
    marker=f"{TAG}={generation}".encode()
    found={}
    for path in Path("/proc").glob("[0-9]*"):
        pid=int(path.name)
        try:
            if marker in (path/"environ").read_bytes().split(b"\0"):
                info=stat(pid)
                if info: found[pid]=info[2]
        except (FileNotFoundError,ProcessLookupError,PermissionError):
            continue
    return found


def stop_owned(generation,pid,birth,sig):
    """Pin the kernel process object before checking both incarnation and session cookie."""
    try:
        fd=os.pidfd_open(pid)
    except ProcessLookupError:
        return
    try:
        info=stat(pid)
        if not info or info[2]!=birth or info[0]=="Z":
            return
        if f"{TAG}={generation}".encode() not in Path(f"/proc/{pid}/environ").read_bytes().split(b"\0"):
            return
        signal.pidfd_send_signal(fd,sig)
    except (FileNotFoundError,ProcessLookupError):
        pass
    finally:
        os.close(fd)


def cleanup(generation,proc,timeout,sessions=()):
    """No system-wide kill. Scan on lifecycle transitions only, including new orphan descendants."""
    end=time.monotonic()+timeout
    known={}
    sessions=set(sessions)
    while True:
        if proc: proc.join(0)
        live=members(generation)
        known.update(live)
        for pid in live:
            try:
                # Only associate a session when its leader is also positively tagged.
                sid=os.getsid(pid)
                if sid in live: sessions.add(sid)
            except ProcessLookupError: pass
        for pid,birth in known.items():
            info=stat(pid)
            if info and info[2]==birth and info[:2]==("Z",os.getpid()) and (not proc or pid!=proc.pid):
                try: os.waitpid(pid,os.WNOHANG)
                except ChildProcessError: pass
        if not live and (not proc or not proc.is_alive()):
            # Linux keeps the session ID reserved while any member exists.
            # Only wait for dead, adopted children of our verified sessions.
            for path in Path("/proc").glob("[0-9]*"):
                pid=int(path.name)
                info=stat(pid)
                if info and info[:2]==("Z",os.getpid()):
                    try:
                        if os.getsid(pid) in sessions: os.waitpid(pid,os.WNOHANG)
                    except (ChildProcessError,ProcessLookupError): pass
            return
        if time.monotonic()>=end:
            raise RuntimeError("Owned generation did not stop within cleanup deadline")
        for pid,birth in live.items():
            stop_owned(generation,pid,birth,signal.SIGKILL)
        time.sleep(.04)


@contextmanager
def spawn_tag(generation):
    old=os.environ.get(TAG)
    os.environ[TAG]=generation
    try: yield
    finally:
        if old is None: os.environ.pop(TAG,None)
        else: os.environ[TAG]=old


class Paused(Exception):
    pass


class ConfigurationError(ValueError):
    pass


class PublishError(RuntimeError):
    pass


def entry(target, args, beat, settings, generation):
    pipe = args[3]
    try:
        os.setsid()
        with Pulse(beat,pipe) as pulse:
            target(*args,(settings,pulse,generation))
    except Paused:
        pipe.send(("paused",None))
    except Exception as exc:
        # Only an unexplained process death or a watchdog expiry warrants respawn.
        pipe.send(("fatal",f"{type(exc).__name__}: {exc}"))
    finally:
        pipe.close()


def run(ctx,db,database,fixture,target,stop,checkpoints,signals,waiters,settings,
        children,summaries,status,publish,export_every):
    recovery.write_cached(lambda: setup(db))
    pending={}
    current={}
    inbox=Queue()
    def receive(reader,slot):
        # A process can freeze midway through a large Pipe frame. Never let
        # recv() on that frame block the coordinator's watchdog or other parts.
        try:
            while True:
                kind,data=reader.recv()
                if kind=="browser":
                    slot["sessions"].add(data)
                if kind=="activity":
                    slot["latest"]=data
                inbox.put((reader,kind,data))
        except (EOFError,OSError):
            inbox.put((reader,"eof",None))
    history=status["recovery"]=[]
    def log(part,kind,**data):
        history.append(dict(part=part,event=kind,at=time.time(),**data))
    def launch(part):
        generation=uuid.uuid4().hex
        reader,writer=ctx.Pipe(duplex=False)
        beat=ctx.RawValue("d",time.monotonic())
        recovery.write_cached(lambda: db.execute("INSERT INTO supervisor_generation(id,part,active) VALUES(?,?,1)",(generation,part)))
        args=(database,part,fixture,writer,stop,checkpoints,signals,waiters)
        proc=ctx.Process(target=entry,args=(target,args,beat,settings,generation))
        proc.partition=part
        try:
            with spawn_tag(generation):
                proc.start()
        finally:
            writer.close()
        children.append(proc)
        current[reader]=dict(proc=proc,part=part,generation=generation,beat=beat,
                             sessions={proc.pid},activity=dict(stage="starting",deadline=time.monotonic()+settings["limit"]))
        receiver=threading.Thread(target=receive,args=(reader,current[reader]),daemon=True)
        current[reader]["receiver"]=receiver
        receiver.start()
        log(part,"launch",pid=proc.pid,generation=generation)
    def finish(reader,reason):
        slot=current[reader]
        proc=slot["proc"]
        part=slot["part"]
        detected=time.time()
        proc.join(.2)
        cleanup(slot["generation"],proc,settings["limit"],slot["sessions"])
        slot["receiver"].join(1)
        reader.close()
        del current[reader]
        waiters[part]=0
        for index,waiting in enumerate(waiters):
            if waiting:
                signals[index].release()
        summary=slot.get("summary")
        clean=proc.exitcode==0 and summary and not reason
        fatal=slot.get("fatal")
        why=reason or fatal or ("exit" if clean else f"unexpected exit {proc.exitcode}")
        delay=retire(db,slot["generation"],why,not (clean or fatal or slot.get("paused")),settings)
        log(part,"retired",reason=why,detected=detected,activity=slot["activity"],heartbeat=slot["beat"].value,delay=delay,code=proc.exitcode)
        if clean:
            summaries[part]=summary
        elif fatal:
            status["error"]=fatal
            if fatal.startswith("ConfigurationError:"):
                raise ConfigurationError(fatal)
            if not fatal.startswith("BudgetExceeded:"):
                raise RuntimeError(fatal)
        elif delay is not None:
            pending[part]=time.monotonic()+delay
        else:
            phase,_=recovery.phase(db,part)
            if phase in ("done","query_blocked","link_blocked"):
                summaries[part]=dict(part=part,pid=proc.pid,state=phase,counts={},seconds={},
                                     restored_from_sqlite=True,exit_code=proc.exitcode)
    try:
        for generation, in db.execute("SELECT id FROM supervisor_generation WHERE active=1").fetchall():
            cleanup(generation,None,settings["limit"])
            retire(db,generation,"previous coordinator interrupted",True,settings)
        for part in range(len(waiters)):
            last=db.execute("SELECT blocked,due FROM supervisor_generation WHERE part=? ORDER BY rowid DESC LIMIT 1",(part,)).fetchone()
            if not last or not last[0]:
                remaining=min(settings["limit"],max(0,last[1]-time.time())) if last else 0
                pending[part]=time.monotonic()+remaining
        while current or pending:
            now=time.monotonic()
            for part,due in list(pending.items()):
                if now>=due:
                    del pending[part]
                    if not q.search_paused(db):
                        launch(part)
            timeout=min([.5]+[max(0,due-time.monotonic()) for due in pending.values()])
            if not current:
                if pending: time.sleep(timeout)
                continue
            try:
                messages=[inbox.get(timeout=timeout)]
            except Empty:
                messages=[]
            while not inbox.empty() and len(messages)<256:
                messages.append(inbox.get_nowait())
            for reader,kind,data in messages:
                slot=current.get(reader)
                if slot is None:
                    continue
                if kind=="eof":
                    finish(reader,None)
                    continue
                if kind=="activity":
                    slot["activity"]=data
                elif kind=="exit":
                    slot["summary"]=data
                    if data["state"]=="RESTRICTED":
                        pending.clear()
                elif kind=="fatal":
                    slot["fatal"]=data
                elif kind=="paused":
                    slot["paused"]=True
                    pending.clear()
                elif kind=="progress":
                    totals,notified,threshold=checkpoints
                    notified[slot["part"]]=0
                    progress=sum(totals)
                    if progress>=threshold.value:
                        threshold.value=(progress//export_every+1)*export_every
                        try: publish("INTERMEDIATE")
                        except Exception as exc: raise PublishError(str(exc)) from exc
            now=time.monotonic()
            for reader,slot in list(current.items()):
                activity=slot.get("latest",slot["activity"])
                if now>activity["deadline"]+settings["grace"]:
                    finish(reader,"main deadline exceeded")
                elif now-max(slot["beat"].value,activity.get("at",0))>settings["limit"]+settings["grace"]:
                    finish(reader,"heartbeat expired")
    finally:
        stop.set()
        errors=[]
        for reader,slot in current.items():
            proc=slot["proc"]
            try:
                proc.join(.5)
                cleanup(slot["generation"],proc,settings["limit"],slot["sessions"])
                retire(db,slot["generation"],"coordinator stopped",False,settings)
            except Exception as exc:
                errors.append(exc)
            finally:
                slot["receiver"].join(1)
                reader.close()
        if errors:
            raise RuntimeError(f"Session cleanup failed: {errors[0]}") from errors[0]
