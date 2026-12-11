"""Offline fault entry point. Selected source tree is inherited by spawned children."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import signal
import sqlite3
import sys
import time
from unittest.mock import patch

sys.path.insert(0,os.environ["TRIAL_ROOT"])
from restaurant import coordinator as c

def injected(database,part,fixture,*args):
    mode=os.environ["TRIAL_MODE"]
    directory=Path(database).parent
    search=c.maps_access.discover
    attempt=c.detail.attempt
    routes=c.offline_routes
    def log(event,**kw):
        with (directory/f"events-{part}.jsonl").open("a") as f:
            print(json.dumps(dict(event=event,at=time.time(),pid=os.getpid(),**kw)),file=f)
    def hit():
        if part not in ((0,1) if mode=="double" else (0,)):return False
        try:(directory/f"once-{part}").touch(exist_ok=False)
        except FileExistsError:return mode in ("budget","pagebudget","browserbudget")
        log("fault",mode=mode)
        return True
    def fence(db,lease):
        from restaurant import link_store
        from restaurant import query_queue as q
        path=directory/"fence.json"
        if part==0 and hit():
            path.write_text(json.dumps(vars(lease)))
            os.kill(os.getpid(),signal.SIGKILL)
        if not path.exists():return
        saved=json.loads(path.read_text())
        field="id" if mode=="fence" else "url"
        if getattr(lease,field)!=saved[field] or lease.token==saved["token"]:return
        try:
            if mode=="fence":
                q.search_batch(db,q.Lease(**saved),[],"INCOMPLETE",dict(reason="late worker payload"))
            else:
                link_store.finish_link(db,link_store.LinkLease(**saved),"INCOMPLETE",reason="late worker payload")
        except q.LeaseLost:
            (q.require if mode=="fence" else link_store.require_link)(db,lease)
            log("live_fence",old=saved["token"],new=lease.token)
        else:raise AssertionError("stale payload committed while replacement was active")
    def search_probe(db,ctx,lease,limits):
        log("query",key=lease.query,token=lease.token)
        if mode=="fence":fence(db,lease)
        if mode in ("before","double","budget","during","hang","restriction","storage") and hit():
            if mode=="hang": time.sleep(60)
            if mode=="storage": raise sqlite3.OperationalError("database or disk is full")
            if mode=="during":
                db.execute("BEGIN IMMEDIATE")
                db.execute("UPDATE task SET query='uncommitted' WHERE id=?",(lease.id,))
            os.kill(os.getpid(),signal.SIGKILL)
        if mode=="restriction" and part==1:
            time.sleep(.8)
        if mode=="lock" and hit():
            db.execute("BEGIN IMMEDIATE")
            time.sleep(.4)
            db.commit()
        state=search(db,ctx,lease,limits)
        if mode=="after" and hit(): os.kill(os.getpid(),signal.SIGKILL)
        return state
    def detail_probe(db,page,lease,policy):
        log("link",key=lease.url,token=lease.token)
        if mode=="fence-link":fence(db,lease)
        if mode in ("browser","browserbudget","repairhang","renderer","pagebudget","detail","heartbeat") and hit():
            if mode=="heartbeat":
                args[-1][1].stop.set()
                time.sleep(10)
            if mode=="detail": os.kill(os.getpid(),signal.SIGKILL)
            if mode in ("browser","browserbudget","repairhang"):
                cdp=page.context.browser.new_browser_cdp_session()
                pid=next(p["id"] for p in cdp.send("SystemInfo.getProcessInfo")["processInfo"] if p["type"]=="browser")
                os.kill(pid,signal.SIGKILL)
            else:
                # Register before invoking Page.crash: CDP command may itself never return.
                cdp=page.context.new_cdp_session(page)
                cdp.detach()
                # chrome://crash is Chromium's internal renderer crash fixture.
                try: page.goto("chrome://crash",timeout=2000)
                except Exception: pass
        if mode=="link-tx" and part==0:
            from restaurant import link_store
            transaction=link_store.transaction
            @contextmanager
            def interrupted(conn):
                with transaction(conn):
                    yield
                    if hit():os.kill(os.getpid(),signal.SIGKILL)
            with patch.object(link_store,"transaction",interrupted):
                return attempt(db,page,lease,policy)
        outcome=attempt(db,page,lease,policy)
        if mode=="terminal" and c.recovery.phase(db,part)[0]=="done" and hit():os.kill(os.getpid(),signal.SIGKILL)
        if mode=="link-after" and hit():os.kill(os.getpid(),signal.SIGKILL)
        return outcome
    if mode=="repairhang":
        repair=c.supervisor.local_repair
        def stuck(*a):
            value=repair(*a)
            if part==0: time.sleep(60)
            return value
        c.supervisor.local_repair=stuck
    def offline(ctx,fixture):
        routes(ctx,fixture)
        def req(r):
            if r.is_navigation_request():
                log("navigation",url=r.url)
                if mode=="callback" and hit():time.sleep(60)
        ctx.on("request",req)
    with patch.object(c.maps_access,"discover",search_probe),patch.object(c.detail,"attempt",detail_probe),patch.object(c,"offline_routes",offline):
        c.worker(database,part,fixture,*args)

if __name__=="__main__":
    with patch.object(c,"worker",injected):
        sys.exit(c.cli(sys.argv[1:]))
