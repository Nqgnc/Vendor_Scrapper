"""Paired SQLite fixture; starts workers with spawn. No browser, no live network."""
import argparse
import hashlib
import json
import math
import multiprocessing as mp
from pathlib import Path
import resource
import statistics
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"tests")]
from restaurant import link_store as h, query_queue as q
from restaurant.queries import build_full_query_list
from restaurant.run_store import transaction,check
from restaurant.storage_io import encoded
from test_link_store import PROFILE,discover,record


class Meter:
    """Latency of acquiring the BEGIN IMMEDIATE writer lock incl. statement overhead."""
    def __init__(self, db):
        self.db=db
        self.wait=[]
    def execute(self, sql, *args):
        if sql!="BEGIN IMMEDIATE":
            return self.db.execute(sql,*args)
        start=time.perf_counter()
        cursor=self.db.execute(sql)
        self.wait.append((time.perf_counter()-start)*1000)
        return cursor
    def __getattr__(self,name):
        return getattr(self.db,name)


def measure(samples):
    ordered=sorted(samples)
    return [round(statistics.mean(ordered),4),round(ordered[math.ceil(.95*len(ordered))-1],4)] if ordered else [0,0]


def process_job(job):
    path,mode,worker,n,effort,advance=job
    t=time.process_time()
    samples=[]
    with q.connection(path) as raw:
        db=Meter(raw)
        if mode=="v3":
            # Simulate independent processing per query; no central link task existed in 02G.
            edges=iter(db.execute("""SELECT task_id,link FROM task JOIN observation ON task_id=id
                                  WHERE ordinal % ?=? ORDER BY ordinal""",(n,worker)).fetchall())
        lease = None
        if mode == "v4":
            lease=h.claim_link(db,str(worker),PROFILE)
        while True:
            start=time.perf_counter()
            if mode=="v4":
                if lease is None:break
                url=lease.url
            else:
                edge=next(edges,None)
                if edge is None:break
                task,url=edge
            title=hashlib.pbkdf2_hmac("sha256",url.encode(),b"offline",effort).hex()
            payload=dict(record(url), title=title)
            if mode=="v4":
                decision=dict(record=payload,reason="valid fixture",evidence="offline manifest")
                if advance:
                    _,lease=h.advance_link(db,lease,"ACCEPTED",PROFILE,**decision)
                else:
                    h.finish_link(db,lease,"ACCEPTED",**decision)
                    lease=h.claim_link(db,str(worker),PROFILE)
            else:
                with transaction(db):
                    db.execute("UPDATE observation SET outcome=? WHERE task_id=? AND link=?",
                               (encoded(payload),task,url))
            samples.append((time.perf_counter()-start)*1000)
        return samples,db.wait,time.process_time()-t,resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024


def run(mode,queries,edges,unique,n,effort,advance):
    with tempfile.TemporaryDirectory() as temp:
        dbfile=Path(temp)/"trial"
        t=time.perf_counter()
        cpu=time.process_time()
        q.initialize(dbfile,queries,Path(temp)/"out",q.SEARCH_BUSINESS,detail_profile=PROFILE if mode=="v4" else None)
        with q.connection(dbfile) as raw:
            db=Meter(raw)
            for urls in edges:discover(db,urls)
            search_wait=db.wait
        search_s=time.perf_counter()-t
        with mp.get_context("spawn").Pool(n) as pool:
            parts=pool.map(process_job,[(dbfile,mode,i,n,effort,advance) for i in range(n)])
        total=time.perf_counter()-t
        cpu=time.process_time()-cpu+sum(p[2] for p in parts)
        latencies=[s for p in parts for s in p[0]]
        waits=search_wait+[s for p in parts for s in p[1]]
        with q.connection(dbfile) as db:
            check(db)
            expected={(q.identity(query),url) for query,urls in zip(queries,edges) for url in urls}
            if mode=="v4":
                rows=db.execute("""SELECT task_id,link,place.accepted_url FROM observation
                                JOIN link_task ON link_task.url=link JOIN place ON place.id=place_id
                                WHERE outcome='ACCEPTED'""")
                assert {(i,u,p) for i,u,p in rows}=={(i,u,u) for i,u in expected}
                assert db.execute("SELECT count(*) FROM task WHERE state='COMPLETED'").fetchone()[0]==len(queries)
            else:
                assert {(i,u,json.loads(p)["url"]) for i,u,p in db.execute("SELECT * FROM observation")}=={
                    (i,u,u) for i,u in expected}
        attempts=len(latencies)
        assert attempts==(unique if mode=="v4" else len(expected))
        return dict(mode=mode,workers=n,queries=len(queries),edges=len(expected),unique=unique,details=attempts,
                    saved=len(expected)-attempts,total_s=round(total,3),search_s=round(search_s,3),
                    queries_s=round(len(queries)/total,2),unique_urls_s=round(unique/total,2),
                    ms_detail_mean_p95=measure(latencies),ms_begin_mean_p95=measure(waits),
                    begin_sum_s=round(sum(waits)/1000,3),cpu_s=round(cpu,3),
                    max_worker_rss_mib=round(max(p[3] for p in parts),1))


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--queries",type=int,default=1000)
    p.add_argument("--ratios",type=float,nargs="+",default=[0,.5,.9])
    p.add_argument("--workers",type=int,nargs="+",default=[1,2,4])
    p.add_argument("--effort",type=int,default=1800)
    p.add_argument("--separate-commits",action="store_true")
    args=p.parse_args()
    queries=build_full_query_list()[:args.queries]
    for ratio in args.ratios:
        total=len(queries)*4
        unique=max(4,round(total*(1-ratio)))
        urls=[f"https://www.google.com/maps/place/fixture?cid={i}" for i in range(unique)]
        edges=[[urls[(i*4+j)%unique] for j in range(4)] for i in range(len(queries))]
        for n in args.workers:
            for mode in ("v3","v4"):
                print(json.dumps(run(mode,queries,edges,unique,n,args.effort,not args.separate_commits)),flush=True)


if __name__=="__main__":main()
