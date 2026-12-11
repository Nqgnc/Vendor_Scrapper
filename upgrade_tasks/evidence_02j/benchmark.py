"""Paired offline 02I/02J runs. Compare the same queries, raw URLs and known place labels."""
import hashlib
import json
import math
import multiprocessing as mp
import os
from pathlib import Path
import resource
import subprocess
import statistics
import sys
import tempfile
import time
ROOT=Path(__file__).resolve().parents[2]
if "--run" in sys.argv and sys.argv[2]=="I":
    ROOT=ROOT.parent/"Vendor_Scrapper_backup_02j/restored"
sys.path[:0]=[str(ROOT),str(ROOT/"tests")]
from restaurant import recovery as r, query_queue as q, link_store as h, filters
if "--run" in sys.argv and sys.argv[2]=="J":
    from restaurant import quality
from restaurant.queries import build_full_query_list
from test_link_store import record
from test_recovery import publish

def link(i,unique):
    return f"https://www.google.com/maps/?cid={1+i%unique}&hl=en&entry={i}"

class Meter:
    def __init__(self,db):
        self.db=db;self.wait=[]
    def __getattr__(self,key):return getattr(self.db,key)
    def execute(self,sql,*args):
        if sql!="BEGIN IMMEDIATE":return self.db.execute(sql,*args)
        t=time.perf_counter_ns()
        try:return self.db.execute(sql,*args)
        finally:self.wait.append((time.perf_counter_ns()-t)/1e6)

def measure(fn,times):
    def call(*args,**kw):
        t=time.perf_counter_ns()
        try:return fn(*args,**kw)
        finally:times.append((time.perf_counter_ns()-t)/1000)
    return call

def retained(call):
    until=time.monotonic()+20
    while True:
        try:return call()
        except r.PendingWrite as pending:
            if time.monotonic()>=until:raise RuntimeError("storage retry deadline") from pending
            call=pending.resume


def worker(job):
    path,part,queries,unique,model=job
    owner=str(os.getpid());class_us=[];lookup_us=[];visits=0
    if model=="J":
        quality.classify_detail=measure(quality.classify_detail,class_us)
        quality.target=measure(quality.target,lookup_us)
    old_filter=measure(filters.is_restaurant,class_us)
    profile=quality.QUALITY_PROFILE if model=="J" else "benchmark-I"
    index={v:i for i,v in enumerate(queries)}
    cpu=time.process_time()
    with q.connection(path) as raw:
        db=Meter(raw)
        policy=r.session_policy(db)
        def read(lease,budget):
            nonlocal visits
            visits+=1
            entity=lease.url.split("cid=")[1].split("&")[0]
            title="Nhà hàng "+hashlib.pbkdf2_hmac("sha256",entity.encode(),b"fixture",1800).hex()
            row=dict(record(lease.url),title=title,cuisineType="Restaurant")
            if model=="I":
                assert old_filter(title,"Restaurant")
                return dict(state="ACCEPTED",record=row,reason="fixture",evidence="verified fixture")
            return dict(record=row,page_url=lease.url,detail_verified=True)
        while (lease:=retained(lambda:r.write_cached(lambda:q.claim(db,owner,partition=part)))):
            retained(lambda:r.write_cached(lambda:publish(db,lease,[link(index[lease.query],unique)])))
        lease=retained(lambda:r.write_cached(lambda:h.claim_link(db,owner,profile,partition=part)))
        while lease:
            _,lease=retained(lambda:r.detail_attempt(db,lease,profile,read,policy))
        return visits,class_us,lookup_us,db.wait,time.process_time()-cpu,resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024

def stats(arr):
    if not arr:return [None,None]
    return [statistics.mean(arr), sorted(arr)[math.ceil(.95*len(arr))-1]]

def run(size,ratio,model):
    queries=build_full_query_list()[:size];unique=max(1,round(size*(1-ratio)))
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/"bench"
        start=time.perf_counter();cpu=time.process_time()
        q.initialize(p,queries,Path(d)/"out",q.SEARCH_BUSINESS,
                     detail_profile=quality.QUALITY_PROFILE if model=="J" else "benchmark-I",partitions=4)
        with mp.get_context("spawn").Pool(4) as pool:
            parts=pool.map(worker,[(p,i,queries,unique,model) for i in range(4)])
        total=time.perf_counter()-start
        cpu=time.process_time()-cpu+sum(x[4] for x in parts)
        visits=sum(x[0] for x in parts)
        with q.connection(p) as db:
            rows=db.execute("""SELECT task_id,link,accepted_url,task.state FROM observation JOIN task
                ON task.id=task_id JOIN link_task ON url=link JOIN place ON place.id=place_id""")
            expected={q.identity(query):link(i,unique) for i,query in enumerate(queries)}
            groups={}
            for task,u,canonical,state in rows:
                assert expected.pop(task)==u and state=="COMPLETED"
                assert u.split("&")[0]==canonical.split("&")[0]
                groups.setdefault(u.split("&")[0],set()).add(canonical)
            assert not expected and len(groups)==unique
            places=sum(map(len,groups.values()))
            assert places==(size if model=="I" else unique)
        flatten=lambda col:[v for part in parts for v in part[col]]
        return dict(model=model,queries=size,ratio=ratio,seconds=total,urls_s=size/total,entities_s=unique/total,
                    visits=visits,required=unique,redundant=visits-unique,avoided=size-visits,places=places,
                    correct_aliases=size-places,false_aliases=0,lost_edges=0,class_us=stats(flatten(1)),
                    lookup_us=stats(flatten(2)),lock_ms=stats(flatten(3)),lock_s=sum(flatten(3))/1000,
                    cpu_s=cpu,worker_rss_mib=max(x[5] for x in parts))
if __name__=="__main__":
    if "--run" in sys.argv:
        _,_,model,size,ratio,rep=sys.argv
        print(json.dumps(dict(rep=int(rep),**run(int(size),float(ratio),model))),flush=True)
        sys.exit(0)
    for size,ratio in ((400,0),(400,.5),(400,.9),(9310,.5)):
        for rep in range(5):
            for model in ("IJ" if rep%2==0 else "JI"):
                subprocess.run([sys.executable,__file__,"--run",model,str(size),str(ratio),str(rep)],check=True)
