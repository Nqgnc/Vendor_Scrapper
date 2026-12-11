"""Offline migration of a frozen COPY into a fresh trial directory. No scraper launch."""
import json,sqlite3,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from restaurant.run_store import backup,restore,open_store,configuration,import_history,export_history,check
from restaurant.storage_io import digest
from restaurant.queries import build_full_query_list
from restaurant.identity import extract_unique_key

def migrate(source, trial):
    trial.mkdir(parents=True,exist_ok=False)
    name='data/data_restaurants.json'
    dbfile=trial/'trial.sqlite'
    output=trial/'export.json'
    cfg=configuration(build_full_query_list(),output,'restaurant-v1',2)
    sources=[(name,'master')]
    for folder,role in [('Flag_Worker','legacy_flag'),('links_workers','links'),('crawl_data','worker')]:
        files=sorted((source/'runtime'/folder).iterdir())
        assert len(files)==2
        sources.extend((str(p.relative_to(source)),role) for p in files)
    evidence=[]
    with open_store(dbfile,cfg) as db:
        for _ in range(2):
            import_history(db,source,sources)
            assert db.execute('select count(*) from source').fetchone()[0]==7
        keys=set()
        for n,role in sources:
            raw=(source/n).read_bytes()
            sha,original=db.execute('select sha256,original from source where path=?',(n,)).fetchone()
            assert raw==original and sha==digest(raw)
            expected=json.loads(raw)
            if role=='legacy_flag':expected=[expected]
            items=db.execute('select ordinal,payload from source_item where path=? order by ordinal',(n,)).fetchall()
            assert [(i,json.loads(v)) for i,v in items]==list(enumerate(expected))
            if role=='links':keys.update(map(extract_unique_key,expected))
            evidence.append(dict(path=n,role=role,items=len(items),sha256=sha))
        assert len(keys)==16878 and len(json.loads((source/name).read_bytes()))==14711
        assert db.execute('select count(*) from receipt').fetchone()==(0,)
        export_history(db,name,output);export_history(db,name,output)
        assert output.read_bytes()==(source/name).read_bytes()
        check(db)
        backup(dbfile,trial/'backup.sqlite')
    restore(trial/'backup.sqlite',trial/'restored.sqlite')
    with open_store(trial/'restored.sqlite',cfg) as restored:
        check(restored)
        for r in evidence:
            assert restored.execute('select count(*) from source_item where path=?',(r['path'],)).fetchone()[0]==r['items']
            assert digest(restored.execute('select original from source where path=?',(r['path'],)).fetchone()[0])==r['sha256']
        export_history(restored,name,output)
    print(json.dumps(dict(sources=evidence,union_keys=len(keys),receipts=0,restored=True,
                          export_sha256=digest(output.read_bytes()),trial=str(trial)),indent=2))
if __name__=='__main__':
    migrate(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
