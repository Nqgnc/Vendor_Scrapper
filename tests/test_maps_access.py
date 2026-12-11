"""Chromium only sees routed offline fixture responses. Run with PYTHONPATH=."""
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

from restaurant import maps_access as maps, query_queue as q
from restaurant.queries import build_full_query_list

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT/'tests/fixtures/maps_search.html').read_text()
Q = "bistro xã Phước Trung Bác Ái Ninh Thuận"
URLS = ["https://www.google.com/maps/place/" + v for v in
        ["A/?cid=1", "Hon+Co+Resort/?cid=2", "Branch/?cid=3", "Branch/?cid=4"]]
FAST = maps.Limits(seconds=4, rounds=90, links=100, poll_ms=35, settle=.12)
OUT = os.environ.get("MAPS_TEST_EVIDENCE")


def html(mode, urls):
    return HTML.replace("FIXTURE_CONFIG", json.dumps(dict(mode=mode, urls=urls)).replace("<","\\u003c"))


def context(browser, mode, urls):
    ctx = browser.new_context(offline=True, service_workers="block")
    def route(r):
        if r.request.resource_type == "document":
            r.fulfill(content_type="text/html; charset=utf-8",body=html(mode,urls))
        elif mode == "429":
            r.fulfill(status=429,body="rate limited")
        else:
            r.abort()
    ctx.route("**/*",route)
    return ctx


def independent(path, barrier, crash=False):
    with sync_playwright() as pw, q.connection(path) as db:
        browser=pw.chromium.launch()
        with context(browser, "noend" if crash else "list", URLS[:1]) as ctx:
            lease=q.claim(db,str(os.getpid()))
            if barrier:
                barrier.wait(15)
            def trace(sample):
                if crash and db.execute("SELECT count(*) FROM observation").fetchone()[0]:
                    os.kill(os.getpid(), signal.SIGKILL)
            maps.discover(db,ctx,lease,FAST,trace)
        browser.close()


class SearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw=sync_playwright().start()
        cls.browser=cls.pw.chromium.launch()
    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path=Path(d.name)/'search.db'
    def init(self,queries):
        q.initialize(self.path,queries,self.path.with_suffix('.json'),q.SEARCH_BUSINESS)
    def run_case(self,mode,expected,urls=URLS,limits=FAST,queries=None):
        self.init(queries or [Q])
        with q.connection(self.path) as db, context(self.browser,mode,urls) as ctx:
            lease=q.claim(db,'test')
            samples=[]
            def capture(sample):
                samples.append(sample)
                if OUT and mode == "limited" and sample["restricted"]:
                    ctx.pages[0].screenshot(path=Path(OUT)/"limited.png", timeout=2000)
            state=maps.discover(db,ctx,lease,limits,capture)
            self.assertEqual(state,expected,samples[-1:] or mode)
            saved={r[0] for r in db.execute("SELECT link FROM observation")}
            observed={u for s in samples for u in s['links']}
            self.assertEqual(saved,observed)
            self.assertEqual(saved,set(urls) if mode not in ('mismatch','loading','empty') else set())
            self.assertEqual(db.execute("SELECT state,token FROM task WHERE id=?",(lease.id,)).fetchone(),(expected,None))
            self.assertFalse(db.execute("SELECT 1 FROM observation WHERE outcome IS NOT NULL").fetchone())
            self.assertEqual(bool(db.execute("SELECT end_proof FROM task WHERE id=?",(lease.id,)).fetchone()[0]),
                             state=='DISCOVERED')
            if expected=='RESTRICTED':
                self.assertIsNone(q.claim(db,'restart'))
            reason=json.loads(db.execute("SELECT reason FROM task_event ORDER BY seq DESC LIMIT 1").fetchone()[0])['reason']
            print(mode,state,reason,'samples',len(samples),'urls',len(saved),flush=True)
            if OUT:
                (Path(OUT)/(mode+'.json')).write_text(json.dumps(dict(state=state,reason=reason,samples=samples,
                          saved=sorted(saved)),ensure_ascii=False,indent=1))
            return samples

    def test_G01_G02_G08(self):
        samples=self.run_case("list","DISCOVERED",queries=["  Cơm + bún / A&B? #1  "])
        self.assertTrue(all(s['verified'] and s['feed'] for s in samples))
    def test_G01_mismatch(self):
        self.run_case("mismatch","INCOMPLETE")
    def test_G03(self):
        self.run_case("single","DISCOVERED",URLS[:1])
    def test_G04_empty(self):
        s=self.run_case("empty","DISCOVERED",[])
        self.assertTrue(any(x['loading'] for x in s))
    def test_G04_loading(self):
        self.run_case("loading","INCOMPLETE",[],maps.Limits(.55,40,20,30,.1))
    def test_G05_G06_G07(self):
        s=self.run_case("late","DISCOVERED")
        self.assertGreater(sum(x['observed']==1 for x in s),4)
        self.assertGreater(max(x.get('top',0) for x in s),0)
    def test_G09(self):
        self.run_case("vanish","INCOMPLETE")
    def test_G10_limited(self):
        events=[json.loads(line) for line in (ROOT/'upgrade_tasks/evidence_01d/events.jsonl').read_text().splitlines()]
        observed={url for event in events for url in event.get('links',[]) if isinstance(url,str)}
        old=set(json.loads((ROOT/'upgrade_tasks/evidence_01d/links_workers/links_restaurant_worker1.json').read_text()))
        self.assertEqual((len(observed),len(old),len(observed-old)),(23,22,1))
        s=self.run_case("limited","RESTRICTED",sorted(observed),queries=[Q,'another'])
        self.assertTrue(s[-1]['end'] and s[-1]['restricted'])
    def test_G10_captcha(self):
        self.run_case("captcha","RESTRICTED",queries=[Q,'another'])
    def test_G10_429(self):
        self.run_case("429","RESTRICTED",queries=[Q,'another'])
    def test_G11_max(self):
        self.run_case("noend","INCOMPLETE",limits=maps.Limits(2,50,2,30,.1))
    def test_G11_network(self):
        self.run_case("network","INCOMPLETE")
    def test_G10_other_active_worker(self):
        self.init(["first","second","pending"])
        with q.connection(self.path) as db, context(self.browser,"list",URLS) as ctx:
            first=q.claim(db,"r")
            second=q.claim(db,"other")
            def pause(sample):
                if not q.search_paused(db):
                    q.search_batch(db,first,[],"RESTRICTED",{"reason":"HTTP 429"})
            self.assertEqual(maps.discover(db,ctx,second,FAST,pause),"INCOMPLETE")
            self.assertEqual(set(db.execute("SELECT link FROM observation")),{(u,) for u in URLS})
        with q.connection(self.path) as restarted:
            self.assertIsNone(q.claim(restarted,"reopened"))

    def test_G11_browser_failure(self):
        self.init([Q])
        with q.connection(self.path) as db, context(self.browser,"noend",URLS) as ctx:
            def interrupt(sample):
                if db.execute("SELECT 1 FROM observation LIMIT 1").fetchone():
                    ctx.pages[0].close()
            state=maps.discover(db,ctx,q.claim(db,"w"),FAST,interrupt)
            self.assertEqual(state,"INCOMPLETE")
            self.assertEqual(set(db.execute("SELECT link FROM observation")),{(u,) for u in URLS})

    def test_G11_navigation_timeout(self):
        self.init([Q])
        with q.connection(self.path) as db, self.browser.new_context(offline=True) as ctx:
            held=[]
            ctx.route("**/*",lambda route: held.append(route))  # Hold the routed request locally.
            result=maps.discover(db,ctx,q.claim(db,"w"),maps.Limits(.35,10,10,25,.1))
            for route in held:
                route.abort()
            self.assertEqual(result,"INCOMPLETE")
            reason=json.loads(db.execute("SELECT reason FROM task_event ORDER BY seq DESC LIMIT 1").fetchone()[0])
            self.assertIn("Timeout",reason["reason"])
            self.assertEqual(db.execute("SELECT count(*) FROM observation").fetchone(),(0,))

    def test_G12_renewal(self):
        self.init([Q])
        with q.connection(self.path) as db, context(self.browser,"late",URLS) as ctx:
            lease=q.claim(db,"w",ttl=.25)
            before=db.execute("SELECT expires FROM task").fetchone()[0]
            self.assertEqual(maps.discover(db,ctx,lease,FAST),"DISCOVERED")
            self.assertGreater(time.time(),before)
            self.assertEqual(db.execute("SELECT count(*) FROM task_event WHERE reason='renew'").fetchone(),(1,))

    def test_G12(self):
        self.init([Q])
        with q.connection(self.path) as db, context(self.browser,"list",URLS) as ctx:
            lease=q.claim(db,'one')
            def revoke(sample):
                q.stop(db,lease,'RETRY_PENDING','fixture revoke')
                q.claim(db,'two')
            with self.assertRaises(q.LeaseLost):
                maps.discover(db,ctx,lease,FAST,revoke)
            self.assertEqual(db.execute("SELECT count(*) FROM observation").fetchone(),(0,))
            self.assertFalse(db.execute("SELECT end_proof FROM task").fetchone()[0])
    def test_G12_write_failure(self):
        self.init([Q])
        with q.connection(self.path) as db, context(self.browser,"list",URLS) as ctx:
            db.execute("""CREATE TRIGGER fail_end BEFORE UPDATE OF end_proof ON task
                          BEGIN SELECT raise(ABORT,'fixture write error'); END""")
            with self.assertRaises(sqlite3.IntegrityError):
                maps.discover(db,ctx,q.claim(db,'w'),FAST)
            self.assertEqual(db.execute("SELECT state,end_proof FROM task").fetchone(),('RUNNING',None))
            self.assertEqual(set(db.execute("SELECT link FROM observation")),{(u,) for u in URLS})
    def test_G13(self):
        self.init([Q])
        proc=mp.get_context('spawn').Process(target=independent,args=(self.path,None,True))
        proc.start();proc.join(15)
        if proc.is_alive():
            proc.kill();proc.join();self.fail("Crash fixture timed out")
        self.assertEqual(proc.exitcode,-signal.SIGKILL)
        with q.connection(self.path) as db, context(self.browser,"list",URLS[1:]) as ctx:
            self.assertEqual(db.execute("SELECT link FROM observation").fetchall(),[(URLS[0],)])
            # Advance only this isolated database's lease clock to exercise expiry immediately.
            db.execute("UPDATE task SET expires=expires-120")
            self.assertEqual(maps.discover(db,ctx,q.claim(db,'replacement'),FAST),'DISCOVERED')
            self.assertEqual(set(db.execute("SELECT link FROM observation")),{(u,) for u in URLS})
    def test_G14(self):
        ctx=mp.get_context('spawn')
        for n in (1,2,4):
            path=self.path.with_name(f'{n}.db')
            queries=build_full_query_list()[:n]
            q.initialize(path,queries,path.with_suffix('.json'),q.SEARCH_BUSINESS)
            barrier=ctx.Barrier(n)
            processes=[ctx.Process(target=independent,args=(path,barrier)) for _ in queries]
            try:
                for p in processes:p.start()
                for p in processes:p.join(30)
                self.assertEqual([p.exitcode for p in processes],[0]*n)
            finally:
                for p in processes:
                    if p.is_alive():p.kill()
                    p.join()
            with q.connection(path) as db:
                self.assertEqual(set(db.execute("SELECT query,link,state FROM task JOIN observation ON task.id=observation.task_id")),
                                 {(qtext,URLS[0],'DISCOVERED') for qtext in queries})
            print('workers',n,'query-link pairs',n)


if __name__=='__main__':
    unittest.main(verbosity=2)
