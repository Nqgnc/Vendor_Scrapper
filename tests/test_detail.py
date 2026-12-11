import json
import multiprocessing as mp
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from restaurant import detail,detail_export,quality,query_queue as q,link_store as h,recovery as r,run_store
from restaurant.storage_io import encoded
from fixtures.detail_k import url,route,expected,html
from test_recovery import publish

def init(p,n):
    q.initialize(p,[f"q{i}" for i in range(n)],p.with_suffix(".json"),q.SEARCH_BUSINESS,
                 detail_profile=detail.PROFILE,partitions=n)

def worker(p,i,barrier):
    with q.connection(p) as db,sync_playwright() as pw:
        browser=pw.chromium.launch()
        try:
            with browser.new_context() as ctx:
                seen=[]
                route(ctx,lambda _: "full",seen)
                page=ctx.new_page()
                publish(db,q.claim(db,str(i),partition=i),[url(i),url(i,1)])
                barrier.wait(timeout=15)
                assert detail.process_ready(p,page,str(i),i,export_every=2)==2
                assert len(seen)==1,seen
        finally: browser.close()

class Details(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.p=Path(folder.name)/"run.sqlite"
    def test_K01_to_K10(self):
        modes=["full","full","full","missing","late","stale","broken","conflict","noheading","restricted"]
        with sync_playwright() as pw:
            browser=pw.chromium.launch()
            with browser.new_context() as ctx:
                seen=[]
                route(ctx,lambda i:modes[i],seen)
                page=ctx.new_page()
                for i,mode in enumerate(modes):
                    lease=h.LinkLease(url(i),"w","token")
                    budget=r.Deadline(2,selector=.5)
                    if mode in ("broken","noheading"):
                        with self.assertRaises(r.DetailFault) as caught:detail.read(page,lease,budget)
                        self.assertEqual(caught.exception.kind,"selector")
                    else:
                        result=detail.read(page,lease,budget)
                        if mode=="conflict":
                            self.assertEqual(result["state"],"REVIEW_REQUIRED")
                            self.assertEqual(json.loads(result["evidence"])["reference"],url(i+1))
                        elif mode=="restricted":self.assertEqual(result["state"],"RESTRICTED")
                        else:
                            row=result["record"]
                            self.assertEqual(tuple(row),detail.ORDER)
                            self.assertEqual(row,dict.fromkeys(detail.ORDER,"")|expected(i,mode)|dict(stt=1,url=url(i)))
                            self.assertEqual(result["page_url"],url(i))
                self.assertEqual(seen,[url(i) for i in range(len(modes))])
            browser.close()

    def test_K11_K12_K13(self):
        init(self.p,1)
        out=self.p.with_suffix(".json")
        fixture=self.p.parent/"master-original.json"
        shutil.copyfile(Path(__file__).resolve().parents[1]/"data/data_restaurants.json",fixture)
        orig=fixture.read_bytes()
        old=json.loads(orig)
        with q.connection(self.p) as db:
            run_store.import_history(db,self.p.parent,[(fixture.name,"master")])
            links=[url(0),url(0,1),url(0,2)]
            publish(db,q.claim(db,"w",partition=0),links)
            for n in range(3):
                lease=h.claim_link(db,"w",detail.PROFILE,partition=0)
                row=dict.fromkeys(detail.ORDER,"")|expected(0)|dict(stt=1,url=lease.url)
                row["phone"]=["+84912345678","0084912345678 - 0907654321","0900000000"][n]
                row["title"]=["An 0","An  0","An 0"][n]
                if n==2:row["address"]="different branch"
                decision=quality.decision(lease,dict(record=row,detail_verified=True,page_url=url(0)))
                self.assertEqual(h.finish_link(db,lease,**decision),["ACCEPTED","DUPLICATE_VERIFIED","REVIEW_REQUIRED"][n])
            self.assertIn("0900000000",str(db.execute("SELECT evidence FROM link_task WHERE state='REVIEW_REQUIRED'").fetchone()))
        self.assertEqual(detail_export.export(self.p),14712)
        raw=out.read_bytes()
        rows=json.loads(raw)
        for i,(before,after) in enumerate(zip(old,rows),1):
            self.assertEqual(after,detail.json_row(before,i))
        self.assertEqual(rows[-1]["phone"],"+84912345678 - 0907654321")
        self.assertEqual(rows[-1]["url"],url(0))
        self.assertTrue(all(tuple(v)==detail.ORDER and v["stt"]==i for i,v in enumerate(rows,1)))
        with patch("restaurant.storage_io.os.replace",side_effect=OSError("simulated write failure")):
            with self.assertRaises(OSError): detail_export.export(self.p)
        self.assertEqual(raw,out.read_bytes())
        self.assertEqual(detail_export.export(self.p),14712)
        self.assertEqual(raw,out.read_bytes())
        self.assertEqual(orig,fixture.read_bytes())

    def test_publisher_snapshot_and_binding(self):
        init(self.p,1)
        out=self.p.with_suffix(".json")
        base=dict.fromkeys(detail.ORDER,"")|expected(0)|dict(stt=1,url=url(0))
        hist=self.p.parent/"history.json"
        hist.write_bytes(encoded([base]))
        with q.connection(self.p) as db:
            run_store.import_history(db,self.p.parent,[(hist.name,"master")])
            publish(db,q.claim(db,"w",partition=0),[url(1)])
            lease=h.claim_link(db,"w",detail.PROFILE,partition=0)
            row=base|dict(url=lease.url,title="Second")
            def write_during_export(row_to_export,ordinal):
                if ordinal==1:
                    result=quality.decision(lease,dict(record=row,page_url=url(1,2),detail_verified=True))
                    h.finish_link(db,lease,**result)
                return detail.json_row(row_to_export,ordinal)
            with patch.object(detail_export,"json_row",write_during_export):
                self.assertEqual(detail_export.export(self.p),1)
            self.assertEqual(detail_export.export(self.p),2)
            self.assertEqual(json.loads(out.read_bytes())[1]["url"],url(1,2))
            self.assertEqual(db.execute("SELECT accepted_url FROM place").fetchone(),(url(1),))
        other=self.p.with_name("other.db")
        q.initialize(other,["q0"],out,q.SEARCH_BUSINESS,detail_profile=detail.PROFILE,partitions=1)
        with self.assertRaises(ValueError):detail_export.export(other)
        with self.assertRaises(ValueError):
            q.initialize(self.p,["q0"],out,q.SEARCH_BUSINESS,detail_profile=quality.QUALITY_PROFILE,partitions=1)

    def test_restriction_and_required_field_retry(self):
        for mode,status in (("restricted","RESTRICTED"),("broken","RETRY_PENDING")):
            path=self.p.with_name(mode+".sqlite")
            init(path,1)
            with q.connection(path) as db,sync_playwright() as pw:
                browser=pw.chromium.launch()
                with browser.new_context() as ctx:
                    seen=[]
                    route(ctx,lambda _:mode,seen)
                    publish(db,q.claim(db,"w",partition=0),[url(1),url(2)])
                    lease=h.claim_link(db,"w",detail.PROFILE,partition=0)
                    self.assertEqual(detail.attempt(db,ctx.new_page(),lease,r.Policy(selector_seconds=.3)),(status,None))
                    self.assertEqual(q.search_paused(db),mode=="restricted")
                    self.assertEqual(db.execute("SELECT count(*) FROM place").fetchone(),(0,))
                    self.assertEqual(len(seen),1)
                browser.close()

    def test_K14(self):
        ctx=mp.get_context("spawn")
        for n in (1,2,4):
            p=self.p.with_name(f"{n}.sqlite")
            init(p,n)
            barrier=ctx.Barrier(n)
            procs=[ctx.Process(target=worker,args=(p,i,barrier)) for i in range(n)]
            for proc in procs:proc.start()
            for proc in procs:
                proc.join(40)
                self.assertEqual(proc.exitcode,0)
            self.assertEqual(detail_export.export(p),n)
            with q.connection(p) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM observation").fetchone(),(2*n,))
                self.assertEqual(db.execute("SELECT count(*) FROM task WHERE state='COMPLETED'").fetchone(),(n,))
