"""Matched workloads, process per stable partition. No Chromium or remote requests."""
import argparse
import hashlib
import json
import math
import multiprocessing as mp
import os
from pathlib import Path
import resource
import statistics
import sys
import tempfile
import time
import uuid

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"tests")]
from restaurant import recovery as r, query_queue as q, link_store as h
from restaurant.run_store import transaction
from restaurant.queries import build_full_query_list
from test_link_store import PROFILE,record

POLICY=r.Policy(backoff=.025,cap=1)
QUERIES=build_full_query_list()[:int(os.environ.get("RETRY_BENCH_QUERIES", "240"))]


class Meter:
    def __init__(self,db):
        self.db=db
        self.wait=[]
    def __getattr__(self,key):return getattr(self.db,key)
    def execute(self,sql,*args):
        if sql!="BEGIN IMMEDIATE":return self.db.execute(sql,*args)
        t=time.perf_counter()
        try:return self.db.execute(sql,*args)
        finally:self.wait.append((time.perf_counter()-t)*1000)


def urls(i,n):
    # A repeated URL every two queries in each partition.
    return [f"https://www.google.com/maps/place/{i}",f"https://www.google.com/maps/place/shared-{i%n}-{i//(2*n)}"]


def publish(db,lease,links):
    return q.search_batch(db,lease,links,"DISCOVERED",dict(query=lease.query,verified=True,reason="feed-end",
                          feed=True,end=True,observed=len(links)))


def exact_retry(db,old):
    # In-place comparison ONLY: resume exactly the failing item, with a fresh fenced lease.
    query=isinstance(old,q.Lease)
    table,key,value=("task","id",old.id) if query else ("link_task","url",old.url)
    with transaction(db):
        token=uuid.uuid4().hex
        now=time.time()
        change=db.execute(f"""UPDATE {table} SET state='RUNNING',owner=?,token=?,expires=?,attempts=attempts+1
             WHERE {key}=? AND state='RETRY_PENDING' AND next_at<=?""",(old.owner,token,now+60,value,now))
        assert change.rowcount==1
        if query:
            lease=q.Lease(old.id,old.query,old.owner,token,old.partition)
            q.event(db,lease,"RUNNING","claim",now)
            return lease
        return h.LinkLease(old.url,old.owner,token,old.partition)


def worker(job):
    path,part,n,mode,bad_query,bad_link=job
    owner=str(os.getpid())
    lat=[];timeout_s=inline_s=idle_s=0
    visits=retries=0
    cpu=time.process_time()
    order={s:i for i,s in enumerate(QUERIES)}
    with q.connection(path) as raw:
        db=Meter(raw)
        def safe(fn):return r.write_cached(fn,2)
        def search(lease):
            nonlocal visits
            visits+=1
            return safe(lambda:publish(db,lease,urls(order[lease.query],n)))
        def finish(lease):
            nonlocal visits
            visits+=1
            return safe(lambda:h.advance_link(db,lease,"ACCEPTED",PROFILE,reason="fixture",record=record(lease.url),
                                             evidence="fixture valid page"))[1]
        done=set()
        if mode=="v4":
            assert n==1
            while (lease:=q.claim(db,owner)):
                start=time.perf_counter();search(lease);lat.append(time.perf_counter()-start)
            lease=h.claim_link(db,owner,PROFILE)
            while lease:
                start=time.perf_counter();lease=finish(lease);lat.append(time.perf_counter()-start)
        else:
            for stage in ("query","link"):
                lease=None
                while True:
                    start=time.perf_counter()
                    if lease is None:
                        lease=safe(lambda:q.claim(db,owner,partition=part) if stage=="query" else
                                   h.claim_link(db,owner,PROFILE,partition=part))
                    if lease is None:
                        phase,wake=r.phase(db,part)
                        if phase!=stage:
                            assert phase in ("link","done"),phase
                            break
                        delay=max(0,wake-time.time())
                        if delay:
                            time.sleep(delay)
                            idle_s+=delay
                        continue
                    item=lease.query if stage=="query" else lease.url
                    if item in (bad_query if stage=="query" else bad_link) and item not in done:
                        done.add(item)
                        visits+=1;retries+=1
                        tick=time.perf_counter()
                        time.sleep(.004)  # identical bounded technical failure cost
                        timeout_s+=time.perf_counter()-tick
                        if stage=="query":
                            safe(lambda:q.search_batch(db,lease,urls(order[item],n)[:1],"INCOMPLETE",{"reason":"network"}))
                        else:
                            safe(lambda:r.fail(db,lease,"network","network"))
                        if mode=="inline":
                            table,pk,key=("task","id",lease.id) if stage=="query" else ("link_task","url",lease.url)
                            due=db.execute(f"SELECT next_at FROM {table} WHERE {pk}=?",(key,)).fetchone()[0]
                            tick=time.perf_counter()
                            time.sleep(max(0,due-time.time()))
                            inline_s+=time.perf_counter()-tick
                            lease=safe(lambda:exact_retry(db,lease))
                        else:lease=None
                    elif stage=="query":
                        search(lease);lease=None
                    else:
                        lease=finish(lease)
                    lat.append(time.perf_counter()-start)
        return dict(lat=lat,wait=db.wait,visits=visits,retries=retries,timeout=timeout_s,inline=inline_s,idle=idle_s,
                    cpu=time.process_time()-cpu,rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024)


def percentile(arr,p):
    return sorted(arr)[math.ceil(p*len(arr))-1]


def workload(mode,rate,n):
    queries=QUERIES
    expected={(q.identity(query),u,u) for i,query in enumerate(queries) for u in urls(i,n)}
    unique={u for _,u,_ in expected}
    def inject(pool):
        return set(sorted(pool,key=lambda x:hashlib.sha256(x.encode()).digest())[:round(len(pool)*rate/100)])
    bq,bl=inject(queries),inject(unique)
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"db"
        t=time.perf_counter();cpu=time.process_time()
        q.initialize(path,queries,Path(tmp)/"out",q.SEARCH_BUSINESS,detail_profile=PROFILE,
                     **({} if mode=="v4" else dict(partitions=n,policy=POLICY)))
        setup=time.perf_counter()-t
        with mp.get_context("spawn").Pool(n) as pool:
            parts=pool.map(worker,[(path,i,n,mode,bq,bl) for i in range(n)])
        total=time.perf_counter()-t
        cpu=time.process_time()-cpu+sum(p["cpu"] for p in parts)
        with q.connection(path) as db:
            rows=set(db.execute("""SELECT task_id,link,accepted_url FROM observation JOIN link_task ON url=link
                JOIN place ON place.id=place_id WHERE outcome='ACCEPTED'"""))
            assert rows==expected
            unresolved=db.execute("SELECT count(*) FROM task WHERE state!='COMPLETED'").fetchone()[0]
            assert unresolved==0
        def sums(key):return sum(p[key] for p in parts)
        wait=[v for p in parts for v in p["wait"]]
        lat=[v*1000 for p in parts for v in p["lat"]]
        retries=sums("retries")
        assert retries==len(bq)+len(bl)
        extra=sums("visits")-len(unique)-len(queries)-retries
        assert extra==0
        return dict(mode=mode,rate=rate,n=n,total_s=total,init_s=setup,work_s=total-setup,q_s=len(queries)/total,url_s=len(unique)/total,
                    mean_ms=statistics.mean(lat),p95_ms=percentile(lat,.95),timeout_s=sums("timeout"),
                    inline_wait_s=sums("inline"),idle_due_s=sums("idle"),retry=retries,recovered=retries,
                    redundant=extra,unresolved=unresolved,cpu_s=cpu,rss_mib=max(p["rss"] for p in parts),
                    lock_s=sum(wait)/1000,p95_lock_ms=percentile(wait,.95),edges=len(expected),urls=len(unique))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--repeats",type=int,default=5)
    parser.add_argument("--full-smoke",action="store_true")
    args=parser.parse_args()
    if args.full_smoke:
        print(json.dumps(workload("deferred",1,4)),flush=True)
        sys.exit(0)
    for rep in range(args.repeats):
        for frac in (0,1,5,10,20):
            for model in (("inline","deferred") if rep%2==0 else ("deferred","inline")):
                print(json.dumps(dict(rep=rep,**workload(model,frac,4))),flush=True)
        for model in ("v4","deferred"):
            print(json.dumps(dict(rep=rep,**workload(model,0,1))),flush=True)
    for n in (1,2):
        print(json.dumps(dict(rep=0,**workload("deferred",10,n))),flush=True)
