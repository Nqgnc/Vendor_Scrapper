"""Offline retry and fault-injection acceptance, including actual Chromium and SQLite locks."""
import json
import multiprocessing as mp
import os
from pathlib import Path
import signal
import sqlite3
import tempfile
import time
import unittest

from playwright.sync_api import sync_playwright
from restaurant import query_queue as q, recovery as r, maps_access as maps, link_store as h
from restaurant.queries import build_full_query_list
from restaurant.run_store import backup, check
from test_link_store import PROFILE,record

A="https://www.google.com/maps/place/A"
B="https://www.google.com/maps/place/B"
C="https://www.google.com/maps/place/C"


def publish(db,lease,urls):
    return q.search_batch(db,lease,urls,"DISCOVERED",dict(query=lease.query,verified=True,reason="feed-end",
                          feed=True,end="end",observed=len(set(urls))))


def crash_child(path,pipe):
    with q.connection(path) as db:
        lease=q.claim(db,"dead-pid",partition=0,ttl=.16)
        q.search_batch(db,lease,[A],"RUNNING",{})
        pipe.send(lease)
        os.kill(os.getpid(),signal.SIGKILL)


class Recovery(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path=Path(d.name)/"db"
        self.policy=r.Policy(backoff=.04,cap=.4,selector_seconds=.12)
    def init(self,queries,n=1):
        q.initialize(self.path,queries,self.path.with_suffix(".json"),q.SEARCH_BUSINESS,
                     detail_profile=PROFILE,partitions=n,policy=self.policy)
    def test_I01(self):
        for text,kind in [("Page.goto timeout","navigation"),("loading deadline","slow_page"),
                          ("HTTP 503","network"),("feed disappeared","feed"),("Browser closed","browser"),
                          ("selector","selector"),("timeout with CAPTCHA","restricted"),("query mismatch","review")]:
            self.assertEqual(r.classify(text),kind)
        self.assertEqual(r.classify(q.LeaseLost()),"lease_lost")
    def test_I02_I07_chromium(self):
        self.init(["test"])
        with q.connection(self.path) as db, sync_playwright() as pw:
            browser=pw.chromium.launch()
            with browser.new_context(offline=True) as ctx:
                held=[]
                ctx.route("**/*",lambda route:held.append(route))
                lease=q.claim(db,"w",partition=0)
                state=maps.discover(db,ctx,lease,maps.Limits(.25,20,10,25,.1))
                for route in held:route.abort()
                self.assertEqual(state,"RETRY_PENDING")
                self.assertEqual(db.execute("SELECT kind FROM fault_event").fetchone(),("navigation",))
            browser.close()
    def test_I03_I11_detail(self):
        self.init(["q"])
        with q.connection(self.path) as db, sync_playwright() as pw:
            publish(db,q.claim(db,"w",partition=0),[A,B])
            browser=pw.chromium.launch()
            with browser.new_context(offline=True) as ctx:
                pg=ctx.new_page();pg.set_content("<h1>A</h1>")
                def missing(lease,budget):
                    pg.locator(".detail").wait_for(timeout=budget.selector_ms())
                first=h.claim_link(db,"w",PROFILE,partition=0)
                self.assertEqual(r.detail_attempt(db,first,PROFILE,missing,self.policy),("RETRY_PENDING",None))
                self.assertEqual(db.execute("SELECT state FROM task").fetchone(),("DISCOVERED",))
                other=h.claim_link(db,"w",PROFILE,partition=0)
                self.assertEqual(other.url,B)
                def present(lease,budget):
                    row=record(lease.url)
                    row["phone"]=r.optional_text(None,absence_verified=True)
                    row["website"]=r.optional_text(None,absence_verified=True)
                    return dict(state="ACCEPTED",reason="valid",record=row,evidence="loaded fixture")
                state,nxt=r.detail_attempt(db,other,PROFILE,present,self.policy)
                self.assertEqual(state,"ACCEPTED")
                with self.assertRaises(r.DetailFault):r.optional_text(None,absence_verified=False)
                if nxt is None:
                    _,wake=r.phase(db,0)
                    time.sleep(max(0,wake-time.time()))
                    nxt=h.claim_link(db,"new",PROFILE,partition=0)
                self.assertEqual(r.detail_attempt(db,nxt,PROFILE,present,self.policy),("ACCEPTED",None))
                self.assertEqual(db.execute("SELECT count(*) FROM fault_event").fetchone(),(1,))
            browser.close()
    def test_I04_I05_I06_I13(self):
        self.init(["bad","good"])
        with q.connection(self.path) as db:
            delays=[]
            for i in range(3):
                lease=q.claim(db,"p"+str(i),partition=0)
                self.assertEqual(lease.query,"bad")
                state=q.search_batch(db,lease,[A],"INCOMPLETE",{"reason":"navigation timeout"})
                row=db.execute("SELECT failures,next_at-at FROM fault_event ORDER BY id DESC LIMIT 1").fetchone()
                self.assertEqual(row[0],i+1)
                if state=="RETRY_PENDING":
                    delays.append(row[1])
                    if i==0:publish(db,q.claim(db,"w",partition=0),[B])
                    self.assertIsNone(q.claim(db,"w",partition=0))
                    self.assertIsNone(h.claim_link(db,"w",PROFILE,partition=0))
                    _,wake=r.phase(db,0)
                    time.sleep(max(0,wake-time.time())+.002)
            self.assertEqual(state,"REVIEW_REQUIRED")
            self.assertAlmostEqual(delays[1],delays[0]*2,places=4)
            self.assertEqual(r.phase(db,0),("query_blocked",None))
            self.assertEqual(set(db.execute("SELECT link FROM observation")),{(A,),(B,)})
    def test_I08(self):
        self.init(["q"])
        with q.connection(self.path) as db:
            publish(db,q.claim(db,"w",partition=0),[A])
            lease=h.claim_link(db,"w",PROFILE,partition=0)
            busy=sqlite3.connect(self.path,isolation_level=None)
            self.addCleanup(busy.close)
            reads=[]
            def read(lease,budget):
                reads.append(lease.url)
                busy.execute("BEGIN IMMEDIATE")
                return dict(state="ACCEPTED",reason="fixture",record=record(lease.url),evidence="valid")
            with self.assertRaises(r.PendingWrite) as held:
                r.detail_attempt(db,lease,PROFILE,read,r.Policy(storage_seconds=.06))
            busy.rollback()
            self.assertEqual(held.exception.resume(),("ACCEPTED",None))
            self.assertEqual(reads,[A])
            self.assertEqual(db.execute("SELECT attempts,failures FROM link_task").fetchone(),(1,0))
    def test_I09_I10(self):
        self.init(["q"])
        proc_ctx=mp.get_context("spawn")
        rd,wr=proc_ctx.Pipe(False)
        proc=proc_ctx.Process(target=crash_child,args=(self.path,wr));proc.start()
        try:
            self.assertTrue(rd.poll(10));old=rd.recv();proc.join(3)
            self.assertEqual(proc.exitcode,-signal.SIGKILL)
        finally:
            if proc.is_alive():proc.kill();proc.join()
            rd.close();wr.close()
        time.sleep(.17)
        with q.connection(self.path) as db:
            self.assertIsNone(q.claim(db,"replacement",partition=0))
            self.assertEqual(db.execute("SELECT attempts,failures,crashes FROM task").fetchone(),(1,0,1))
            with self.assertRaises(q.LeaseLost):publish(db,old,[C])
            _,wake=r.phase(db,0);time.sleep(max(0,wake-time.time())+.002)
            publish(db,q.claim(db,"replacement",partition=0),[B])
            self.assertEqual(set(db.execute("SELECT link FROM observation")),{(A,),(B,)})
    def test_I12_I14(self):
        self.init(["q0","q1","q2","q3"],2)
        with q.connection(self.path) as db:
            slow=q.claim(db,"workerA",partition=0)
            publish(db,q.claim(db,"workerB",partition=1),[A])
            publish(db,q.claim(db,"workerB",partition=1),[B])
            link=h.claim_link(db,"workerB",PROFILE,partition=1)
            self.assertIsNone(h.claim_link(db,"workerA",PROFILE,partition=0))
            self.assertEqual(link.url,A)
            self.assertEqual(r.fail(db,link,"network","HTTP 429"),"RESTRICTED")
            self.assertIsNone(q.claim(db,"any",partition=0))
            self.assertIsNone(h.claim_link(db,"any",PROFILE,partition=1))
            self.assertEqual(q.search_batch(db,slow,[C],"RUNNING",{}),"INCOMPLETE")
            self.assertEqual(r.phase(db,0),("RESTRICTED",None))
    def test_shared_url_retry(self):
        self.init(["q0","q1"],2)
        with q.connection(self.path) as db:
            for i in (0,1):publish(db,q.claim(db,"w",partition=i),[A])
            a=h.claim_link(db,"left",PROFILE,partition=0)
            self.assertIsNone(h.claim_link(db,"right",PROFILE,partition=1))
            r.fail(db,a,"network","connection lost")
            wake=r.phase(db,1)[1]
            time.sleep(max(0,wake-time.time())+.003)
            b=h.claim_link(db,"right",PROFILE,partition=1)
            with self.assertRaises(q.LeaseLost):h.renew_link(db,a)
            h.advance_link(db,b,"ACCEPTED",PROFILE,record=record(A),reason="valid",evidence="fixture")
            self.assertEqual(db.execute("SELECT count(*) FROM place").fetchone(),(1,))
            self.assertEqual(db.execute("SELECT count(*) FROM task WHERE state='COMPLETED'").fetchone(),(2,))
    def test_I08_I09_stale_cached_write(self):
        self.init(["q"])
        with q.connection(self.path) as db:
            publish(db,q.claim(db,"w",partition=0),[A])
            old=h.claim_link(db,"w",PROFILE,partition=0)
            blocker=sqlite3.connect(self.path,isolation_level=None)
            self.addCleanup(blocker.close)
            blocker.execute("BEGIN IMMEDIATE")
            with self.assertRaises(r.PendingWrite) as held:
                r.write_cached(lambda:h.advance_link(db,old,"ACCEPTED",PROFILE,record=record(A),
                               reason="valid",evidence="page"),.05)
            blocker.rollback()
            r.fail(db,old,"network","network")
            self.assertRaises(q.LeaseLost,held.exception.resume)
            self.assertFalse(db.execute("SELECT 1 FROM place").fetchone())

    def test_total_deadline(self):
        deadline=r.Deadline(.05)
        first=deadline.ms(1)
        time.sleep(.025)
        self.assertLess(deadline.ms(1),first)
        time.sleep(.035)
        self.assertRaises(TimeoutError,deadline.ms,1)

    def test_persistent_crash_budget(self):
        self.init(["q"])
        with q.connection(self.path) as db:
            for _ in range(3):
                self.assertIsNotNone(q.claim(db,"replacement",partition=0,ttl=.01))
                time.sleep(.02)
                self.assertIsNone(q.claim(db,"next",partition=0))
                phase,wake=r.phase(db,0)
                if wake is not None:time.sleep(max(0,wake-time.time())+.001)
            self.assertEqual(phase,"query_blocked")
            self.assertEqual(db.execute("SELECT failures,crashes,attempts FROM task").fetchone(),(0,3,3))

    def test_restricted_chromium_v5(self):
        self.init(["q","other"])
        with q.connection(self.path) as db, sync_playwright() as pw:
            browser=pw.chromium.launch()
            with browser.new_context(offline=True) as ctx:
                ctx.route("**/*",lambda route:route.fulfill(status=429,content_type="text/html",body="Limited view"))
                state=maps.discover(db,ctx,q.claim(db,"w",partition=0),maps.Limits(2,10,10,30,.1))
                self.assertEqual(state,"RESTRICTED")
                self.assertEqual(db.execute("SELECT kind,next_at FROM fault_event").fetchone(),("restricted",None))
            browser.close()
        with q.connection(self.path) as db:
            self.assertEqual(r.phase(db,0),("RESTRICTED",None))
            self.assertIsNone(q.claim(db,"new",partition=0))
            self.assertIsNone(h.claim_link(db,"new",PROFILE,partition=0))

    def test_retained_full_payload(self):
        self.init(["q"])
        with q.connection(self.path) as db:
            publish(db,q.claim(db,"w",partition=0),[A])
            lease=h.claim_link(db,"w",PROFILE,partition=0)
            pages=db.execute("PRAGMA page_count").fetchone()[0]
            db.execute(f"PRAGMA max_page_count={pages+2}")
            calls=[]
            def read(lease,budget):
                calls.append(lease.url)
                return dict(state="ACCEPTED",record=dict(record(A),address="A"*200000),
                            reason="valid",evidence="page")
            with self.assertRaises(r.PendingWrite) as held:
                r.detail_attempt(db,lease,PROFILE,read,self.policy)
            self.assertEqual(held.exception.__cause__.sqlite_errorcode,sqlite3.SQLITE_FULL)
            db.execute("PRAGMA max_page_count=100000")
            self.assertEqual(held.exception.resume(),("ACCEPTED",None))
            self.assertEqual(calls,[A])

    def test_detail_restriction_decision(self):
        self.init(["q"])
        with q.connection(self.path) as db:
            publish(db,q.claim(db,"w",partition=0),[A,B])
            lease=h.claim_link(db,"w",PROFILE,partition=0)
            def read(lease,budget):
                return dict(state="RESTRICTED",reason="Limited View")
            self.assertEqual(r.detail_attempt(db,lease,PROFILE,read,self.policy),("RESTRICTED",None))
            self.assertEqual(db.execute("SELECT kind FROM fault_event").fetchone(),("restricted",))
            self.assertIsNone(h.claim_link(db,"again",PROFILE,partition=0))

    def test_manifest_and_migrate_copy(self):
        queries=build_full_query_list()
        self.init(queries,4)
        with q.connection(self.path) as db:
            self.assertEqual(list(db.execute("SELECT part,count(*) FROM task GROUP BY part ORDER BY part")),
                             [(0,2328),(1,2328),(2,2327),(3,2327)])
        path=self.path.with_suffix(".copy")
        backup("/workspace/Vendor_Scrapper_backup_02h/integration.sqlite",path)
        with q.connection(path) as db:
            config=json.loads(db.execute("SELECT config FROM session").fetchone()[0])
            manifest=[v for v, in db.execute("SELECT query FROM task ORDER BY ordinal")]
            profile=db.execute("SELECT profile FROM detail_config").fetchone()[0]
            payloads=db.execute("SELECT * FROM place").fetchall()
            edges=db.execute("SELECT * FROM observation").fetchall()
        args=(path,manifest,config["output"],q.SEARCH_BUSINESS)
        with self.assertRaises(ValueError):
            q.initialize(*args,detail_profile=profile,partitions=4)
        q.initialize(*args,detail_profile=profile,partitions=4,migrate_copy=True)
        with q.connection(path) as db:
            check(db)
            self.assertEqual(db.execute("SELECT * FROM place").fetchall(),payloads)
            self.assertEqual(db.execute("SELECT * FROM observation").fetchall(),edges)
            self.assertEqual(r.phase(db,0),("done",None))


if __name__=="__main__":unittest.main(verbosity=2)
