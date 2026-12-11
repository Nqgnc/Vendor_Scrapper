"""Multiprocess coordinator for the opt-in v5 restaurant session."""
import argparse
from collections import Counter
from contextlib import ExitStack
import json
import math
import signal
import multiprocessing as mp
import os
from pathlib import Path
import sys
import sqlite3
import tempfile
import time

from playwright.sync_api import Error as BrowserError, sync_playwright
from config import paths
from . import detail, detail_export, maps_access, query_queue as queue, recovery, supervisor
from .queries import build_full_query_list
from .storage_io import digest, lock, records, sync_dir, write_json

OK, INCOMPLETE, RESTRICTED, CONFIG, PROCESS, EXPORT = range(6)


class StatusWriteError(OSError):
    """The coordinator could not publish its run metadata."""


class TimedConnection:
    """Measure actual writer acquisition, including unsuccessful busy attempts."""
    def __init__(self, db):
        self.db = db
        self.lock_seconds = 0.

    def __getattr__(self, key):
        return getattr(self.db, key)

    def execute(self, sql, *args):
        if sql != "BEGIN IMMEDIATE":
            return self.db.execute(sql, *args)
        start = time.monotonic()
        try:
            return self.db.execute(sql, *args)
        finally:
            self.lock_seconds += time.monotonic() - start


def offline_routes(context, fixture):
    from urllib.parse import urlsplit, parse_qs
    def serve(route):
        url = route.request.url
        parsed = urlsplit(url)
        if parsed.netloc == "www.google.com" and parsed.path == "/maps/search/":
            page = fixture["search"].get(parse_qs(parsed.query).get("query", [""])[0])
        else:
            page = fixture["details"].get(url)
        if page is None or route.request.resource_type != "document":
            route.abort()
        else:
            route.fulfill(body=page, content_type="text/html; charset=utf-8")
    context.route("**/*", serve)


def worker(database, part, fixture, pipe, stop, checkpoints, signals, waiters, monitor):
    start = time.monotonic()
    timeline = []
    def mark(state):
        timeline.append([state, time.time()])
    counts = Counter()
    seconds = Counter()
    owner = f"{part}:{os.getpid()}"
    settings, pulse, generation = monitor
    owner += ":" + generation
    last_phase = None
    page = None
    browser_pid = None
    last_search_at = None
    first_detail_at = None
    with ExitStack() as resources:
        db = TimedConnection(resources.enter_context(queue.connection(database)))
        policy = recovery.session_policy(db)
        context = None
        recovery.write_cached(lambda: db.execute("UPDATE supervisor_generation SET pid=?,owner=? WHERE id=?",
                                                 (os.getpid(),owner,generation)),policy.storage_seconds)
        browser = None
        context_failed = False
        crashed_page = False
        search_crash = False
        stack = resources.enter_context(ExitStack())
        def close_browser_resource(resource):
            try:
                resource.close()
            except BrowserError as exc:
                if recovery.classify(exc)!="browser":
                    raise
        def prepare_once(lease):
            nonlocal browser, context, page, browser_pid, context_failed, crashed_page, search_crash
            limit = settings["limit"]
            if browser is None or not browser.is_connected() or context_failed:
                pulse.action("browser_start",limit,lease,browser_pid)
                if browser is not None or context_failed:
                    if not supervisor.local_repair(db,part,"browser","context closed or browser disconnected",settings):
                        raise supervisor.Paused()
                    stack.close()
                if queue.search_paused(db):
                    raise supervisor.Paused()
                before=time.monotonic()
                pw=stack.enter_context(sync_playwright())
                try:
                    browser=pw.chromium.launch()
                except BrowserError as exc:
                    if "executable doesn't exist" in str(exc).lower():
                        raise supervisor.ConfigurationError(str(exc)) from exc
                    raise
                stack.callback(close_browser_resource,browser)
                context=browser.new_context(offline=fixture is not None,service_workers="block")
                stack.callback(close_browser_resource,context)
                context_failed = False
                page = None
                crashed_page = False
                def closed(*_):
                    nonlocal context_failed
                    context_failed=True
                context.on("close",closed)
                search_crash=False
                def watch_page(opened):
                    if last_phase=="query":
                        def on_crash(*_):
                            nonlocal search_crash
                            search_crash=True
                        opened.on("crash",on_crash)
                context.on("page",watch_page)
                if fixture is not None:
                    offline_routes(context,fixture)
                def navigation(req):
                    nonlocal first_detail_at
                    if req.is_navigation_request():
                        counts["navigation"]+=1
                        if last_phase=="link" and first_detail_at is None:
                            first_detail_at=time.time()
                context.on("request",navigation)
                cdp=browser.new_browser_cdp_session()
                browser_pid=next(p["id"] for p in cdp.send("SystemInfo.getProcessInfo")["processInfo"] if p["type"]=="browser")
                if browser_pid:
                    info=supervisor.stat(browser_pid)
                    if info is None:
                        context_failed=True
                        raise BrowserError("Browser closed during startup")
                    try:
                        sid=os.getsid(browser_pid)
                    except ProcessLookupError as exc:
                        raise BrowserError("Browser closed during startup") from exc
                    if sid==browser_pid:
                        pipe.send(("browser",sid))
                    recovery.write_cached(lambda: db.execute("INSERT INTO supervisor_browser VALUES(?,?,?,?)",
                                          (generation,browser_pid,info[2],sid)),policy.storage_seconds)
                cdp.detach()
                seconds["browser"]+=time.monotonic()-before
            if search_crash:
                pulse.action("page_repair",limit,lease,browser_pid)
                if not supervisor.local_repair(db,part,"page","search renderer crashed",settings):
                    raise supervisor.Paused()
                search_crash=False
            if last_phase=="link":
                pulse.action("page_setup",limit,lease,browser_pid)
                if page is not None and (crashed_page or page.is_closed()):
                    if not supervisor.local_repair(db,part,"page","detail page closed or crashed",settings):
                        raise supervisor.Paused()
                    close_browser_resource(page)
                    page=None
                if page is None:
                    page=context.new_page()
                    crashed_page=False
                    def crashed(*_):
                        nonlocal crashed_page
                        crashed_page=True
                    page.on("crash",crashed)
            deadline = policy.detail_seconds if last_phase=="link" else (3 if fixture is not None else policy.query_seconds)
            pulse.action(last_phase,deadline+policy.storage_seconds,lease,browser_pid)
            return page
        def prepare(lease):
            nonlocal context_failed
            while True:
                try:
                    return prepare_once(lease)
                except BrowserError as exc:
                    if recovery.classify(exc)!="browser" and "connection closed" not in str(exc).lower():
                        raise
                    context_failed=True
        def wake_peers():
            for index, waiting in enumerate(waiters):
                if waiting:
                    signals[index].release()
        def result(state):
            wake_peers()
            counts[state] += 1
            if checkpoints and state=="ACCEPTED":
                totals, notified, threshold = checkpoints
                totals[part] += 1
                if not notified[part] and sum(totals) >= threshold.value:
                    notified[part] = 1
                    pipe.send(("progress",None))
            if stop.is_set() or not mp.parent_process().is_alive():
                raise InterruptedError("Coordinator stopped")
        while not stop.is_set() and mp.parent_process().is_alive():
            pulse.action("phase",settings["limit"],browser=browser_pid)
            stage, due = recovery.phase(db, part)
            if stage != last_phase:
                mark(stage)
                last_phase = stage
            if stage not in ("query","link"):
                break
            remaining = due - time.time()
            if remaining > 0:
                if stage == "link":
                    waiting = db.execute("""SELECT l.state,l.owner FROM part_link m JOIN link_task l ON l.url=m.url
                        WHERE m.part=? AND m.wake=? LIMIT 1""",(part,due)).fetchone()
                else:
                    waiting = db.execute("SELECT state,owner FROM task WHERE part=? AND wake=? LIMIT 1",(part,due)).fetchone()
                reason = "wait_lease" if waiting and waiting[0]=="RUNNING" else "wait_retry"
                if reason=="wait_lease" and stage=="link" and not (waiting[1] or "").startswith(f"{part}:"):
                    reason="wait_shared"
                if not timeline or timeline[-1][0]!=reason:
                    mark(reason)
                pulse.action(reason,settings["limit"]+1,browser=browser_pid)
                before=time.monotonic()
                # Register before rechecking to avoid a missed commit. Kernel
                # semaphores have no mutex owner that a killed worker can strand.
                waiters[part]=1
                try:
                    if recovery.phase(db,part)==(stage,due):
                        signals[part].acquire(timeout=min(remaining,1.0))
                finally:
                    waiters[part]=0
                seconds[reason]+=time.monotonic()-before
                continue
            if timeline[-1][0].startswith("wait_"):
                mark(stage)
            before=time.monotonic()
            if stage=="query":
                lease=recovery.write_cached(lambda:queue.claim(db,owner,partition=part),policy.storage_seconds)
                if lease:
                    limits=maps_access.Limits(3,150,10000,30,.06) if fixture is not None else None
                    prepare(lease)
                    state=maps_access.discover(db,context,lease,limits)
                    last_search_at=time.time()
                    wake_peers()
                    counts["queries"]+=1
                    counts["search_"+state]+=1
            else:
                detail.process_ready(database,page,owner,part,publish_at_end=False,
                                     on_result=result,connection_override=db,prepare_page=prepare)
            seconds[stage]+=time.monotonic()-before
        else:
            stage="interrupted"
        seconds["lock"]=db.lock_seconds
        pulse.action("closing",settings["limit"],browser=browser_pid)
    pipe.send(("exit",dict(part=part,pid=os.getpid(),browser_pid=browser_pid,state=stage,timeline=timeline,
                           last_search_at=last_search_at,first_detail_at=first_detail_at,
                           seconds=seconds,counts=counts,elapsed=time.monotonic()-start)))
    pipe.close()


def reconcile(db, queries, workers):
    tasks=db.execute("SELECT id,ordinal,query,part,state,end_proof FROM task ORDER BY ordinal").fetchall()
    if len(tasks)!=len(queries):
        raise ValueError("Manifest length changed")
    nlinks=dict(db.execute("SELECT task_id,count(*) FROM observation GROUP BY task_id"))
    for i,(key,ordinal,query,part,state,raw) in enumerate(tasks):
        if (key,ordinal,query,part)!=(queue.identity(queries[i]),i,queries[i],i%workers):
            raise ValueError("Manifest or partition changed")
        proof=json.loads(raw or "{}")
        count=nlinks.get(key,0)
        if (state!="COMPLETED" or not queue.valid_end_proof(query,proof)
                or (count==0)!=(proof.get("reason")=="explicit-empty") or proof.get("observed",0)>count):
            return False
    bad_links=db.execute("""SELECT 1 FROM link_task l WHERE token IS NOT NULL OR state NOT IN
        ('ACCEPTED','DUPLICATE_VERIFIED','REJECTED') OR NOT EXISTS
        (SELECT 1 FROM observation WHERE link=l.url) LIMIT 1""").fetchone()
    bad_edges=db.execute("""SELECT 1 FROM observation o LEFT JOIN link_task l ON l.url=o.link
        WHERE l.url IS NULL OR o.outcome IS NOT l.state LIMIT 1""").fetchone()
    bad_member=db.execute("""SELECT t.part,o.link FROM observation o JOIN task t ON t.id=o.task_id
        EXCEPT SELECT part,url FROM part_link LIMIT 1""").fetchone()
    bad_place=db.execute("""SELECT 1 FROM place p LEFT JOIN link_task l ON l.url=p.accepted_url
        WHERE l.state IS NOT 'ACCEPTED' OR l.place_id IS NOT p.id LIMIT 1""").fetchone()
    return not (bad_place or bad_member or bad_links or bad_edges or db.execute("PRAGMA foreign_key_check").fetchone()
                or db.execute("SELECT 1 FROM task WHERE token IS NOT NULL LIMIT 1").fetchone())


def drive(args, queries, fixture, database, output):
    ctx=mp.get_context("spawn")
    stop=supervisor.StopFlag(ctx)
    signals=[ctx.Semaphore(0) for _ in range(args.workers)]
    waiters=ctx.RawArray("b",args.workers)
    checkpoints = None
    if args.export_every:
        checkpoints = (ctx.RawArray("q",args.workers), ctx.RawArray("b",args.workers),
                       ctx.RawValue("q",args.export_every))
    children=[]
    summaries={}
    meta=database.parent/"status.json"
    status=dict(state="RUNNING",output=str(output),workers={},exports=[])
    def save_status():
        try:
            write_json(meta,status)
        except OSError as exc:
            raise StatusWriteError(str(exc)) from exc
    save_status()
    result=PROCESS
    def publish(kind,expected=None):
        before=time.monotonic()
        size=detail_export.export(database, skip_unchanged=bool(status["exports"]))
        entry=dict(kind=kind,rows=size)
        if kind=="FINAL":
            raw=output.read_bytes()
            items=records(raw)
            if size!=expected or len(items)!=size or any(row["stt"]!=i or tuple(row)!=detail.ORDER or
                    any(row[k] for k in detail.EMPTY) for i,row in enumerate(items,1)):
                raise ValueError("Published JSON did not verify")
            entry["sha256"]=digest(raw)
        entry["seconds"]=time.monotonic()-before
        status["exports"].append(entry)
        save_status()
    try:
        settings = dict(worker=args.worker_restarts, browser=args.browser_restarts, page=args.page_restarts,
                        limit=args.recovery_timeout, backoff=args.restart_backoff, grace=args.watchdog_grace)
        with supervisor.ownership_boundary(), queue.connection(database) as db:
            supervisor.run(ctx,db,database,fixture,worker,stop,checkpoints,signals,waiters,
                           settings,children,summaries,status,publish,args.export_every)
        with queue.connection(database) as db:
            status["query_states"]=dict(db.execute("SELECT state,count(*) FROM task GROUP BY state"))
            status["link_states"]=dict(db.execute("SELECT state,count(*) FROM link_task GROUP BY state"))
            if queue.search_paused(db):
                result=RESTRICTED
            elif len(summaries)!=args.workers:
                result=PROCESS
            elif all(s["state"]=="done" for s in summaries.values()) and reconcile(db,queries,args.workers):
                try:
                    expected=db.execute("SELECT count(*) FROM place").fetchone()[0]
                    expected+=db.execute("""SELECT count(*) FROM source_item i JOIN source s ON s.path=i.path
                        WHERE s.role='master'""").fetchone()[0]
                    publish("FINAL",expected)
                except Exception as exc:
                    status["error"]=str(exc)
                    result=EXPORT
                else:
                    result=OK
            else:
                result=INCOMPLETE
        return result
    except supervisor.ConfigurationError as exc:
        status["error"]=str(exc)
        result=CONFIG
        return result
    except supervisor.PublishError as exc:
        status["error"]=str(exc)
        result=EXPORT
        return result
    except (recovery.PendingWrite,sqlite3.Error,RuntimeError,OSError) as exc:
        status["error"]=str(exc)
        result=PROCESS
        return result
    except KeyboardInterrupt:
        result=INCOMPLETE
        return result
    finally:
        stop.set()
        for proc in children:
            proc.join(2)
            if proc.is_alive():
                proc.terminate()
                proc.join(1)
                if proc.is_alive():
                    proc.kill()
                    proc.join(1)
        for proc in children:
            part=getattr(proc,"partition",0)
            summaries.setdefault(part,dict(part=part,pid=proc.pid,exit_code=proc.exitcode,
                                           state="interrupted" if result in (INCOMPLETE,EXPORT) else "process_error"))
        status.update(state=("DONE","INCOMPLETE","RESTRICTED","CONFIG_ERROR","PROCESS_ERROR","EXPORT_ERROR")[result],
                      workers=summaries,exit_codes=[p.exitcode for p in children])
        save_status()


def cli(argv):
    parser=argparse.ArgumentParser(prog="run.py --sqlite")
    parser.add_argument("--session",required=True,type=Path)
    parser.add_argument("--output",required=True,type=Path)
    parser.add_argument("--workers",type=int,choices=(1,2,4),default=4)
    parser.add_argument("--history",type=Path,help="Optional read-only historical master for the new session")
    parser.add_argument("--offline",type=Path,metavar="FIXTURE")
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--new",action="store_true")
    mode.add_argument("--resume",action="store_true")
    parser.add_argument("--export-every",type=int,default=0)
    for key,default in (("worker",2),("browser",2),("page",3)):
        parser.add_argument("--"+key+"-restarts",type=int,default=default)
    for key,default in (("restart-backoff",.25),("watchdog-grace",3.),("recovery-timeout",15.)):
        parser.add_argument("--"+key,type=float,default=default)
    try:
        args=parser.parse_args(argv)
    except SystemExit as exc:
        return CONFIG if exc.code else OK
    try:
        if min(args.worker_restarts,args.browser_restarts,args.page_restarts)<0 or not all(math.isfinite(x) and x>0 for x in (args.restart_backoff,args.watchdog_grace,args.recovery_timeout)):
            raise ValueError("Invalid recovery limits")
        session=args.session.resolve()
        output=args.output.resolve()
        database=session/"session.sqlite"
        if any(p.is_relative_to(root) for root in (paths.DATA,paths.RUNTIME) for p in (session,output)):
            raise ValueError("Use isolated session and output paths")
        if output.suffix.lower()!=".json" or output in (session/"status.json",session/"mode.json") or args.export_every<0 or args.export_every==1:
            raise ValueError("Invalid destination or export interval")
        fixture=None
        queries=build_full_query_list()
        fingerprint=None
        if args.offline:
            raw=args.offline.read_bytes()
            fixture=json.loads(raw)
            fingerprint=digest(raw)
            selected=fixture["queries"]
            if not isinstance(selected,list) or not all(isinstance(q,str) for q in selected):
                raise ValueError("Invalid offline manifest")
            if not all(isinstance(fixture.get(k),dict) for k in ("search","details")):
                raise ValueError("Expected fixture search and details mappings")
            chosen=set(selected)
            if not selected or [q for q in queries if q in chosen]!=selected:
                raise ValueError("Fixture queries must be an ordered subset of the manifest")
            queries=selected
        binding=dict(fixture=fingerprint,profile=detail.PROFILE)
        if args.new:
            session.mkdir(parents=True,exist_ok=True)
        if not session.is_dir():
            raise ValueError("Session missing")
        with lock(session/"coordinator.lock",timeout=.1):
            if args.new==database.exists():
                raise ValueError("Choose --new for a fresh session or --resume for an existing one")
            if args.new and (output.exists() or (session/"status.json").exists()):
                raise ValueError("Destination or session already in use")
            if not output.parent.is_dir():
                raise ValueError("Output directory missing")
            def initialize(path):
                queue.initialize(path,queries,output,queue.SEARCH_BUSINESS,detail_profile=detail.PROFILE,partitions=args.workers)
            if args.new:
                # Publish only after the complete initial database and source binding are durable.
                with tempfile.TemporaryDirectory(dir=session) as tmp:
                    staged=Path(tmp)/"session.sqlite"
                    initialize(staged)
                    with queue.connection(staged) as db:
                        if args.history:
                            from .run_store import import_history
                            history=args.history.resolve()
                            import_history(db,history.parent,[(history.name,"master")])
                        value=json.dumps(binding,sort_keys=True).encode()
                        db.execute("INSERT INTO source(path,role,sha256,original) VALUES(?,?,?,?)",
                                   ("coordinator-source","configuration",digest(value),value))
                    os.replace(staged,database)
                    sync_dir(session)
            else:
                with queue.connection(database) as db:
                    row=db.execute("SELECT original FROM source WHERE path='coordinator-source' AND role='configuration'").fetchone()
                    if args.history:
                        prior=db.execute("SELECT sha256 FROM source WHERE role='master'").fetchall()
                        if prior!=[(digest(args.history.read_bytes()),)]:
                            raise ValueError("Historical master differs from the session")
                    if not row or json.loads(row[0])!=binding:
                        raise ValueError("Session source or fixture changed")
                initialize(database)
            try:
                def interrupt(signum,frame):
                    raise KeyboardInterrupt
                previous=signal.signal(signal.SIGTERM,interrupt)
                try:
                    rc=drive(args,queries,fixture,database,output)
                finally:
                    signal.signal(signal.SIGTERM,previous)
            except StatusWriteError as exc:
                print(exc,file=sys.stderr)
                return EXPORT
            except (sqlite3.Error,ValueError,OSError,RuntimeError) as exc:
                print(exc,file=sys.stderr)
                return PROCESS
            print(f"SQLite {session}: {rc}; {session / 'status.json'}")
            return rc
    except (sqlite3.Error,ValueError,OSError,KeyError,TypeError) as exc:
        print(exc,file=sys.stderr)
        return CONFIG
