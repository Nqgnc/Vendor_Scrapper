"""Full coordinator with four subprocesses; replace only the browser and DOM inputs."""
from contextlib import nullcontext,redirect_stdout
import io
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
from trial import ROOT,E
from restaurant import coordinator as c,detail,query_queue as q
from restaurant.queries import build_full_query_list
from fixtures.detail_k import url,expected
from test_recovery import publish

class DummyBrowser:
    def is_connected(self):return True
    def is_closed(self):return False
    chromium=property(lambda self:self)
    def launch(self):return self
    def new_context(self,**kw):return self
    def new_page(self):return self
    def new_browser_cdp_session(self):return self
    def send(self,*a):return {"processInfo":[{"type":"browser","id":0}]}
    def close(self):pass
    def detach(self):pass
    def on(self,*args):pass
    def route(self,*args):pass

def model_worker(database,part,fixture,*args):
    ordinal={query:i for i,query in enumerate(fixture["queries"])}
    def discover(db,context,lease,limits):
        i=ordinal[lease.query]
        return c.recovery.write_cached(lambda:publish(db,lease,[url(i%4655,i//4655)]))
    def read(page,lease,budget):
        i=int(lease.url.split("cid=")[1].split("&")[0])-1000
        row=dict.fromkeys(detail.ORDER,"")|expected(i)|dict(stt=1,url=lease.url)
        return dict(record=row,detail_verified=True,page_url=lease.url)
    with patch.object(c,"sync_playwright",lambda:nullcontext(DummyBrowser())),patch.object(c.maps_access,"discover",discover),patch.object(detail,"read",read):
        c.worker(database,part,fixture,*args)

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as temp:
        d=Path(temp); queries=build_full_query_list()
        fixture=d/"fixture.json";fixture.write_text(json.dumps(dict(queries=queries,search={},details={})))
        with patch.object(c,"worker",model_worker),redirect_stdout(io.StringIO()):
            rc=c.cli(["--new","--session",str(d/"session"),"--output",str(d/"out.json"),"--offline",str(fixture)])
        assert rc==0,(d/"session/status.json").read_text()
        with q.connection(d/"session/session.sqlite") as db:
            sizes=[v for _,v in db.execute("SELECT part,count(*) FROM task GROUP BY part ORDER BY part")]
            assert sizes==[2328,2328,2327,2327]
            rows=db.execute("""SELECT ordinal,query,part,link,p.accepted_url FROM task t JOIN observation o ON t.id=o.task_id
                JOIN link_task l ON l.url=o.link JOIN place p ON p.id=l.place_id ORDER BY ordinal""").fetchall()
            assert len(rows)==9310
            for i,query,part,link,canonical in rows:
                assert query==queries[i] and part==i%4 and link==url(i%4655,i//4655)
                assert link.split("&")[0]==canonical.split("&")[0]
        output=json.loads((d/"out.json").read_bytes())
        assert len(output)==4655 and len(set(r['title'] for r in output))==4655
        print(json.dumps(dict(partitions=sizes,queries=len(rows),places=len(output),status=json.loads((d/"session/status.json").read_bytes())),indent=2))
