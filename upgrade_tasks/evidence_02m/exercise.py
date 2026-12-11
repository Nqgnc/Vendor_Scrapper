"""Run with project venv, PYTHONDONTWRITEBYTECODE=1 and PLAYWRIGHT_BROWSERS_PATH set."""
import ctypes
import gzip
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
from collections import Counter,defaultdict

E=Path(__file__).resolve().parent
ROOT=E.parents[1]
BASE=ROOT.parent/"Vendor_Scrapper_backup_02m/restored"
sys.path.insert(0,str(ROOT/"upgrade_tasks/evidence_02l"))
from trial import fixture,expected_row,ORDER,tree
from restaurant.coordinator import reconcile
from restaurant import query_queue as q

def children():
    pids=[]
    for path in Path("/proc").glob("[0-9]*"):
        try: ppid=int((path/"stat").read_text().rsplit(")",1)[1].split()[1])
        except (ProcessLookupError,FileNotFoundError): continue
        if ppid==os.getpid():pids.append(int(path.name))
    return pids

def run(root,mode,n=64,rep=0):
    ctypes.CDLL(None).prctl(36,1,0,0,0)
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        f,pairs=fixture(n)
        if mode=="restriction":
            f["search"][f["queries"][1]]="<p>Limited view of Google Maps</p>"
        (d/"fixture.json").write_text(json.dumps(f))
        session=d/"session"
        dbfile=session/"session.sqlite"
        argv=[sys.executable,str(E/"inject.py"),"--new","--session",str(session),"--output",str(d/"out.json"),"--workers","4","--offline",str(d/"fixture.json")]
        if mode in ("heartbeat","repairhang"):argv+=["--recovery-timeout","3","--watchdog-grace","1"]
        if mode in ("budget","pagebudget","browserbudget"):
            scope={"budget":"worker","pagebudget":"page","browserbudget":"browser"}[mode]
            argv+=["--"+scope+"-restarts","1"]
        if mode=="restriction":argv+=["--restart-backoff","4"]
        codes=[]; times=[]; statuses=[]; rss=0; cpu=0; orphan=[]; killed=False
        for resume in range(2):
            if resume:argv[2]="--resume"
            start=time.monotonic()
            with (d/"log").open("a") as out:
                env=dict(os.environ,TRIAL_ROOT=str(root),TRIAL_MODE=mode)
                if mode=="config":env["PLAYWRIGHT_BROWSERS_PATH"]=str(d/"missing")
                proc=subprocess.Popen(argv,env=env,stdout=out,stderr=out)
                ticks={}
                contender=None
                while proc.poll() is None:
                    sample,mem=tree(proc.pid)
                    ticks.update(sample);rss=max(rss,mem)
                    if mode=="dual" and contender is None and list(session.glob("events-*.jsonl")):
                        other=list(argv)
                        other[2]="--resume"
                        contender=subprocess.run(other,env=env,stdout=out,stderr=out,timeout=10).returncode
                        assert contender==3
                    if mode in ("coordinator","term") and not killed and list(session.glob("events-*.jsonl")):
                        proc.send_signal(signal.SIGTERM if mode=="term" else signal.SIGKILL);killed=True
                    if time.monotonic()-start>150:
                        proc.kill();raise AssertionError("trial timeout")
                    time.sleep(.1)
            cpu+=sum(ticks.values())/os.sysconf("SC_CLK_TCK")
            times.append(time.monotonic()-start)
            codes.append(proc.returncode)
            statuses.append(json.loads((session/"status.json").read_bytes()))
            if not resume and ((root==BASE and mode=="after") or mode in ("budget","pagebudget","browserbudget","coordinator","term")):continue
            break
        # All children reparented here belong to this dedicated test harness.
        for _ in range(10):
            if not children():break
            time.sleep(.05)
            for pid in children():
                try:
                    state=Path(f"/proc/{pid}/stat").read_text().rsplit(")",1)[1].split()[0]
                    if state=="Z":
                        orphan.append([pid,state])
                        os.waitpid(pid,os.WNOHANG)
                except (FileNotFoundError,ChildProcessError):pass
        live=children()
        events={i:[json.loads(line) for line in p.read_text().splitlines()] for i in range(4) if (p:=session/f"events-{i}.jsonl").exists()}
        nav=Counter(e["url"] for group in events.values() for e in group if e["event"]=="navigation")
        expected={"budget":4,"pagebudget":4,"browserbudget":4,"restriction":2,"storage":4,"config":3}.get(mode,0)
        result=dict(version="L" if root==BASE else "M",mode=mode,rep=rep,codes=codes,times=times,elapsed=sum(times),cpu=cpu,rss=rss,zombies=len(orphan),live=live,
                    navigation=sum(nav.values()),revisits=sum(i-1 for i in nav.values()),states=[s["state"] for s in statuses],
                    lock_s=sum(w.get("seconds",{}).get("lock",0) for s in statuses for w in s["workers"].values()))
        if mode=="dual":result["contender_code"]=contender
        if mode in ("fence","fence-link"):
            result["live_fences"]=sum(e["event"]=="live_fence" for group in events.values() for e in group)
            assert result["live_fences"]==1
        with q.connection(dbfile) as db:
            result["faults"]=db.execute("SELECT stage,kind,state FROM fault_event").fetchall()
            if root!=BASE and mode in ("before","during","detail","double","after","hang","heartbeat","link-after","link-tx"):
                from restaurant.link_store import LinkLease,renew_link
                for part,group in events.items():
                    for index,e in enumerate(group):
                        if e["event"]!="fault":continue
                        old=next(x for x in reversed(group[:index]) if x["event"] in ("link","query"))
                        owner=db.execute("SELECT owner FROM supervisor_generation WHERE pid=?",(e["pid"],)).fetchone()[0]
                        try:
                            if old["event"]=="query":q.renew(db,q.Lease(q.identity(old["key"]),old["key"],owner,old["token"],part),60)
                            else:renew_link(db,LinkLease(old["key"],owner,old["token"],part))
                        except q.LeaseLost:result["stale_refused"]=result.get("stale_refused",0)+1
                        else:raise AssertionError("late token accepted")
            if root!=BASE:result["actions"]=db.execute("SELECT part,scope,reason,at FROM supervisor_event ORDER BY rowid").fetchall()
            if expected==0:
                assert reconcile(db,f["queries"],4)
                actual=defaultdict(list)
                for query,u in db.execute("SELECT query,link FROM task JOIN observation ON task.id=task_id ORDER BY link"):
                    actual[query].append(u)
                assert actual==pairs
                rows=json.loads((d/"out.json").read_bytes())
                assert len(rows)==n+2 and len({r["title"] for r in rows})==n+2
                for i,row in enumerate(rows,1):
                    key=int(row["url"].split("cid=")[1].split("&")[0])-1000
                    assert tuple(row)==ORDER and row==dict.fromkeys(ORDER,"")|expected_row(key)|dict(url=row["url"],stt=i)
                result.update(queries=n,edges=sum(map(len,pairs.values())),places=len(rows))
            for group in events.values():
                for e in group:
                    if e["event"]=="fault":
                        result.setdefault("injections",[]).append(e)
                        next_work=next((x["at"] for x in group if x["event"] in ("query","link") and x["at"]>e["at"]),None)
                        if next_work:result.setdefault("gap",[]).append(next_work-e["at"])
            result["per_part_max_gap_s"]={}
            for i,group in events.items():
                starts=[e["at"] for e in group if e["event"] in ("query","link")]
                if len(starts)>1:result["per_part_max_gap_s"][i]=max(b-a for a,b in zip(starts,starts[1:]))
            # A successful post-commit injection must not claim the same URL/query again.
            if mode in ("after","link-after"):
                group=events[0]
                i=next(i for i,e in enumerate(group) if e["event"]=="fault")
                old=next(e for e in reversed(group[:i]) if e["event"] in ("query","link"))
                result["committed_replays"]=sum(e.get("key")==old["key"] for e in group[i+1:])
                assert result["committed_replays"]==0
            if mode in ("healthy","after"):
                full=json.dumps(dict(status=statuses,events=events,log=(d/"log").read_text())).encode()
                (E/f'{result["version"]}-{mode}-{rep}.json.gz').write_bytes(gzip.compress(full,mtime=0))
            if mode not in ("healthy","after") or rep==0:
                (E/f'{result["version"]}-{mode}-timeline.json').write_text(json.dumps(dict(status=statuses,events=events,log=(d/"log").read_text()),indent=2))
        assert codes[-1]==expected and not live,(result,(d/"log").read_text())
        if root!=BASE and mode in ("browser","renderer","before","double","hang","after","detail","during"):
            scope={"renderer":"page","browser":"browser"}.get(mode,"worker")
            assert [a[1] for a in result["actions"]]==[scope]*(2 if mode=="double" else 1),result
        return result

if __name__=="__main__":
    if sys.argv[1]=="bench":
        for rep in ([int(x) for x in sys.argv[2:]] or range(5)):
            for mode in ("healthy","after"):
                for root in ((BASE,ROOT) if rep%2==0 else (ROOT,BASE)):
                    print(json.dumps(run(root,mode,64,rep)),flush=True)
    else:
        for mode in sys.argv[1:]:
            print(json.dumps(run(ROOT,mode,16)),flush=True)
