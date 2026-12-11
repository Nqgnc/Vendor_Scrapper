"""Crash a real worker immediately after a chosen durable event, then resume via the CLI."""
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch
from trial import fixture,cmd
from faults import run,save,counts
from restaurant import coordinator as c

def interrupted(database,part,fixture,*args):
    stage=fixture["interrupt_at"]
    original=c.maps_access.discover
    def search(*a,**kw):
        state=original(*a,**kw)
        if stage in ("search","retry"):
            os._exit(74)
        return state
    original_phase=c.recovery.phase
    def phase(*a,**kw):
        state=original_phase(*a,**kw)
        if stage=="boundary" and state[0]=="link":
            os._exit(74)
        return state
    ready=c.detail.process_ready
    def drain(*a,on_result,**kw):
        def result(state):
            on_result(state)
            if stage=="detail" and state=="ACCEPTED":
                os._exit(74)
        return ready(*a,on_result=result,**kw)
    with patch.object(c.maps_access,"discover",search),patch.object(c.recovery,"phase",phase),patch.object(c.detail,"process_ready",drain):
        c.worker(database,part,fixture,*args)

def retry_interrupted(database,part,fixture,*args):
    fixture["search"][fixture["queries"][0]]="<div role=progressbar>Loading</div>"
    interrupted(database,part,fixture,*args)

if __name__=="__main__":
    for stage in ("search","boundary","retry","detail","pre-export"):
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp); f,_=fixture(3)
            f["interrupt_at"]=stage
            # Inject one technical failure only in the first worker process.
            save(d,f)
            argv=cmd(d,1)[3:]
            if stage=="pre-export":
                with patch.object(c.detail_export,"export",side_effect=OSError("disk unavailable after commit")):
                    assert c.cli(argv)==5
            else:
                target=interrupted
                if stage=="retry":target=retry_interrupted
                with patch.object(c,"worker",target):
                    assert c.cli(argv)==4
            dbpath=d/"session/session.sqlite"
            with c.queue.connection(dbpath) as db:
                resolved=dict(db.execute("SELECT url,attempts FROM link_task WHERE state IN ('ACCEPTED','DUPLICATE_VERIFIED')"))
                finished=dict(db.execute("SELECT query,attempts FROM task WHERE end_proof IS NOT NULL"))
            s=run(d,1,resume=True)
            assert s["state"]=="DONE"
            with c.queue.connection(dbpath) as db:
                attempts=dict(db.execute("SELECT url,attempts FROM link_task"))
                queries=dict(db.execute("SELECT query,attempts FROM task"))
            assert all(attempts[k]==v for k,v in resolved.items()) and all(queries[k]==v for k,v in finished.items())
            print(stage,"crash/resume OK",len(finished),len(resolved),counts(s,"navigation"),flush=True)
