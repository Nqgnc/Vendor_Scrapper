"""Run alone, with the project venv, PYTHONPATH=. and the installed Chromium cache."""
import ast
from collections import Counter, defaultdict
from contextlib import ExitStack
import json
import os
import math
from pathlib import Path
import resource
import statistics
import sys
import tempfile
import time
from unittest.mock import patch

E=Path(__file__).resolve().parent
ROOT=E.parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"tests")]
from fixtures.detail_k import url,expected,route
from playwright.sync_api import sync_playwright
from playwright._impl._sync_base import SyncBase
from restaurant import detail,detail_export,quality,recovery as r,query_queue as q,link_store as h
from restaurant import maps_scraper as legacy
from test_recovery import publish
from test_detail import init

# Execute the exact sequential extraction statements from the restored 02J worker.
source=(ROOT.parent/"Vendor_Scrapper_backup_02k/restored/restaurant/maps_scraper.py").read_text()
baseline_env=vars(legacy).copy()
category_func=next(node for node in ast.parse(source).body if isinstance(node,ast.FunctionDef) and node.name=="extract_category")
exec(compile(ast.Module(body=[category_func],type_ignores=[]),"post02j/category","exec"),baseline_env)
source=source[source.index("                try:\n                    page.wait_for_selector('h1,"):source.index("                # Lọc: chỉ lấy")]
import textwrap
legacy_code=compile(textwrap.dedent(source),"post02j/extraction","exec")

def stats(v):
    return [statistics.mean(v),sorted(v)[math.ceil(len(v)*.95)-1]] if v else [None,None]

class Meter:
    def __init__(self,db,times):
        self.db,self.times=db,times
    def __getattr__(self,name):return getattr(self.db,name)
    def commit(self):
        start=time.perf_counter()
        try:return self.db.commit()
        finally:self.times["commit"].append(1000*(time.perf_counter()-start))
    def execute(self,sql,*args):
        start=time.perf_counter()
        try:return self.db.execute(sql,*args)
        finally:
            key="lock" if sql=="BEGIN IMMEDIATE" else "sqlite"
            self.times[key].append(1000*(time.perf_counter()-start))

def process_tree():
    """Sample this Python process, Playwright driver and Chromium descendants on Linux."""
    children=defaultdict(list)
    samples={}
    for statfile in Path("/proc").glob("[0-9]*/stat"):
        try:
            stat=statfile.read_text().rsplit(")",1)[1].split()
        except (FileNotFoundError,ProcessLookupError):
            continue
        pid=int(statfile.parent.name)
        children[int(stat[1])].append(pid)
        samples[pid]=(int(stat[11])+int(stat[12]),int(stat[21]))
    pending=[os.getpid()]
    ticks=rss=0
    while pending:
        pid=pending.pop()
        proc_ticks,proc_rss=samples[pid]
        ticks+=proc_ticks
        rss+=proc_rss
        pending.extend(children[pid])
    return ticks/os.sysconf("SC_CLK_TCK"),rss*os.sysconf("SC_PAGE_SIZE")/2**20


def run(browser,model,scenario):
    times=defaultdict(list)
    calls=Counter()
    accurate=Counter()
    seen=[]
    def mode(i):
        return ("missing" if i%2 else "late") if scenario=="mixed" else "full"
    n=6
    entities=n//2 if scenario=="duplicates" else n
    profile=detail.PROFILE if model=="K" else quality.QUALITY_PROFILE
    with tempfile.TemporaryDirectory() as temp, browser.new_context() as ctx, ExitStack() as stack:
        path=Path(temp)/"db";out=Path(temp)/"export.json"
        q.initialize(path,["q"],out,q.SEARCH_BUSINESS,detail_profile=profile,partitions=1)
        raw=stack.enter_context(q.connection(path)); db=Meter(raw,times)
        publish(db,q.claim(db,"w",partition=0),[url(i%entities,i//entities) for i in range(n)])
        route(ctx,mode,seen)
        pg=ctx.new_page()
        measuring=False
        original=SyncBase._sync
        def sync(self,coro):
            if not measuring:return original(self,coro)
            name=coro.__qualname__.split(".")[-1]
            calls[name]+=1
            start=time.perf_counter()
            try:return original(self,coro)
            finally:times[name].append(1000*(time.perf_counter()-start))
        stack.enter_context(patch.object(SyncBase,"_sync",sync))
        def measure(obj,key):
            original=getattr(obj,key)
            def f(*a,**kw):
                start=time.perf_counter()
                try:return original(*a,**kw)
                finally:times[key].append(1000*(time.perf_counter()-start))
            stack.enter_context(patch.object(obj,key,f))
        for obj,key in ((quality,"classify_detail"),(quality,"target"),(quality,"maps_key"),(detail,"phones"),(detail,"json_row")):
            measure(obj,key)
        def read(lease,deadline):
            nonlocal measuring
            prior={key:sum(values) for key,values in times.items()}
            measuring=True
            start=time.perf_counter()
            try:
                if model=="K":
                    decision=detail.read(pg,lease,deadline)
                else:
                    pg.goto(lease.url,wait_until="domcontentloaded",timeout=deadline.navigation_ms())
                    env=baseline_env.copy()|dict(page=pg)
                    exec(legacy_code,env)
                    row=dict.fromkeys(detail.ORDER,"")|dict(stt=1,title=env["title"],phone=env["phone"],website=env["website"],
                        address=env["address"],cuisineType=env["category"],url=lease.url)
                    decision=dict(record=row,page_url=pg.url,detail_verified=True)
                i=int(lease.url.split("cid=")[1].split("&")[0])-1000
                for k,v in (expected(i,mode(i))|dict(url=lease.url)).items():
                    accurate[k]+=int(decision["record"][k]==v)
                return decision
            finally:
                measuring=False
                def elapsed(key):
                    return sum(times[key])-prior.get(key,0)
                # The K readiness predicate also reads the fields in the renderer.
                # Measure its successful renderer pass independently from protocol waits.
                if model=="K":
                    dom_ms=decision["field_evidence"]["bench_dom_ms"]
                    times["read_six"].append(dom_ms+elapsed("json_value"))
                    times["ready"].append(max(0,elapsed("wait_for_function")-dom_ms))
                else:
                    times["read_six"].append(sum(elapsed(k) for k in ("count","all","inner_text","get_attribute")))
                    times["ready"].append(300+elapsed("wait_for_selector"))
                times["extract_total"].append(1000*(time.perf_counter()-start))
        instrument=detail.DOM.replace("  const visible =", "  const begin=performance.now();const visible =").replace("return {title:head","return {bench_dom_ms:performance.now()-begin,title:head")
        stack.enter_context(patch.object(detail,"DOM",instrument))
        tree_start,_=process_tree()
        cpu=time.process_time()
        start=time.perf_counter()
        lease=h.claim_link(db,"w",profile,partition=0)
        while lease:
            before=time.perf_counter()
            state,lease=r.detail_attempt(db,lease,profile,read)
            times["url"].append(1000*(time.perf_counter()-before))
            assert state in ("ACCEPTED","DUPLICATE_VERIFIED"),state
        wall=time.perf_counter()-start
        tree_end,tree_rss=process_tree()
        export_ms=None
        if model=="K":
            t=time.perf_counter()
            assert detail_export.export(path)==entities
            export_ms=(time.perf_counter()-t)*1000
        assert len(seen)==entities
        return dict(model=model,scenario=scenario,seconds=wall,places_s=entities/wall,opens=len(seen),
                    avoided=n-len(seen),calls=dict(calls),correct=dict(accurate),sample_size=len(seen),
                    export_ms=export_ms,times_ms={k:stats(v) for k,v in times.items()},
                    tree_cpu_s=tree_end-tree_start,tree_rss_sample_mib=tree_rss,
                    cpu_s=time.process_time()-cpu,rss_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024)

if __name__=="__main__":
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        for rep in range(5):
            for scenario in ("full","mixed","duplicates"):
                for model in ("JK" if rep%2==0 else "KJ"):
                    print(json.dumps(dict(rep=rep,**run(browser,model,scenario))),flush=True)
        browser.close()
