from collections import Counter
from pathlib import Path
import csv
import hashlib
import json
import sys
E=Path(__file__).resolve().parent
ROOT=E.parents[1]
sys.path.insert(0,str(ROOT))
from restaurant.detail import json_row
from restaurant.queries import build_full_query_list
from restaurant.storage_io import encoded,digest
backup=ROOT.parent/"Vendor_Scrapper_backup_02l"
changed=[]
protected={}
count=0
for line in (backup/"before.sha256").read_text().splitlines():
    sha,name=line.split("  ",1)
    path=Path(name)
    assert digest((backup/"restored"/path).read_bytes())==sha
    if path.parts[0]==".git":continue
    count+=1
    if digest((ROOT/path).read_bytes())!=sha:changed.append(str(path))
    if path.parts[0] in ("data","runtime"):protected[str(path)]=sha
assert sorted(changed)==sorted("restaurant/"+n+".py" for n in ("detail","detail_export","orchestrator")),changed
qs=encoded(build_full_query_list())
assert qs==(ROOT/"upgrade_tasks/evidence_02a/query_baseline.json").read_bytes()
assert digest(qs)=="05dcfebfbd68505b83fa5c025075230096cdcb2636581d4c3c3102cf231cb699"
with (ROOT/"upgrade_tasks/evidence_02a/file_inventory.csv").open() as f:
    unknown=[r for r in csv.DictReader(f) if r["Phân loại"]=="UNKNOWN"]
assert all(digest((ROOT/r["Đường dẫn"]).read_bytes())==r["SHA256 trước Task"] for r in unknown)
original=json.loads((ROOT/"data/data_restaurants.json").read_bytes())
counts=Counter()
addresses=[]
for i,row in enumerate(original,1):
    final=json_row(row,i)
    counts.update(k for k in row if final[k]!=row[k])
    if final["address"]!=row["address"]:
        addresses.append(dict(stt=i,before=row["address"],after=final["address"]))
assert len(addresses)==37 and all(r["before"]=="N/A" and r["after"]=="" for r in addresses)
(E/"addresses.json").write_text(json.dumps(addresses,indent=2))
print(json.dumps(dict(snapshot=(backup/"archive.sha256").read_text().strip(),original_files=count,restored=len((backup/"restore.log").read_text().splitlines()),
   changed=changed,protected=protected,unknown=len(unknown),history=len(original),converted_fields=counts,
   query_count=len(json.loads(qs)),query_sha=digest(qs)),ensure_ascii=False,indent=2))
