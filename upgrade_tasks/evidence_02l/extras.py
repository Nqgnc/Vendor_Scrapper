import json
from pathlib import Path
import tempfile
from trial import E,ROOT,fixture,cmd
from faults import save,run,counts
from restaurant import coordinator as c, detail
from fixtures.detail_k import url,html
with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp)
    f,_=fixture(4)
    for i,query in enumerate(f["queries"]):
        u=url(0,i)
        f["search"][query]=f'<div role=feed><a href="{u}">Place</a><p>You have reached the end of the list.</p></div>'
        f["details"][u]=html(0).replace("<main ","<main aria-busy=true ")+"<script>setTimeout(()=>document.querySelector('main').removeAttribute('aria-busy'),900)</script>"
    save(d,f)
    s=run(d,4,extra=("--export-every","2"))
    assert counts(s,"navigation")>=6 and s["link_states"]==dict(ACCEPTED=1,DUPLICATE_VERIFIED=3)
    assert s["exports"][-1]["kind"]=="FINAL" and len(s["exports"])==1
    assert len(json.loads((d/"out.json").read_bytes()))==1
    print("racing aliases",json.dumps(s),flush=True)
    with c.queue.connection(d/"session/session.sqlite") as db:
        db.execute("DELETE FROM observation WHERE task_id=(SELECT id FROM task WHERE ordinal=0)")
    invalid=run(d,4,1,resume=True)
    assert invalid["state"]=="INCOMPLETE" and not invalid["exports"]
    print("missing edges refused",invalid["state"],flush=True)
with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp)
    f,_=fixture(1)
    save(d,f)
    master=ROOT/"data/data_restaurants.json"
    original=json.loads(master.read_bytes())
    s=run(d,1,extra=("--history",str(master),"--export-every","2"))
    rows=json.loads((d/"out.json").read_bytes())
    assert len(rows)==len(original)+2 and all(detail.json_row(r,i)==rows[i-1] for i,r in enumerate(original,1))
    assert [e["kind"] for e in s["exports"]]==["INTERMEDIATE","FINAL"]
    print("history merged",len(original),len(rows),s["exports"],flush=True)
    original_status=(d/"session/status.json").read_bytes()
    run(d,1,3,resume=True,extra=("--output",str(d/"elsewhere.json")))
    with c.queue.connection(d/"session/session.sqlite") as db:
        policy=db.execute("SELECT policy FROM recovery_config").fetchone()[0]
        db.execute("UPDATE recovery_config SET policy=?",(b'{}',))
    run(d,1,3,resume=True)
    with c.queue.connection(d/"session/session.sqlite") as db:
        db.execute("UPDATE recovery_config SET policy=?",(policy,))
        db.execute("UPDATE detail_config SET profile='restaurant-quality/1'")
    run(d,1,3,resume=True)
    assert (d/"session/status.json").read_bytes()==original_status
    print("destination, recovery policy and 02J profile refused",flush=True)
