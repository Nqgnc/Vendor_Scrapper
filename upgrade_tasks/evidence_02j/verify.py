"""Compare originals, manifest bytes and all protected artifacts."""
import csv
import hashlib
import json
from pathlib import Path
import sys

EVIDENCE = Path(__file__).resolve().parent
ROOT = EVIDENCE.parents[1]
sys.path.insert(0, str(ROOT))
from restaurant.queries import build_full_query_list
from restaurant.storage_io import encoded

backup = ROOT.parent / "Vendor_Scrapper_backup_02j"
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
changed = []
protected = {}
files = 0
for row in (backup/"before.sha256").read_text().splitlines():
    expected, name = row.split("  ", 1)
    name = str(Path(name))
    assert sha(backup/"restored"/name) == expected
    if name.startswith(".git/"):
        continue
    files += 1
    if sha(ROOT/name) != expected:
        changed.append(name)
    if name.startswith(("data/", "runtime/")):
        protected[name] = expected
assert changed == ["restaurant/"+f+".py" for f in ("filters","identity","link_store","maps_scraper","orchestrator","query_queue","recovery")], changed
raw = encoded(build_full_query_list())
h = hashlib.sha256(raw).hexdigest()
assert raw == (ROOT/"upgrade_tasks/evidence_02a/query_baseline.json").read_bytes()
assert len(json.loads(raw)) == 9310 and h == "05dcfebfbd68505b83fa5c025075230096cdcb2636581d4c3c3102cf231cb699"
with (ROOT/"upgrade_tasks/evidence_02a/file_inventory.csv").open() as f:
    unknown = [row for row in csv.DictReader(f) if row["Phân loại"]=="UNKNOWN"]
assert len(unknown)==8 and all(sha(ROOT/r["Đường dẫn"])==r["SHA256 trước Task"] for r in unknown)
assert len(protected)==7 and len(json.loads((ROOT/"data/data_restaurants.json").read_bytes()))==14711
print(json.dumps(dict(snapshot=sha(backup/"post_02i.tar.gz"), restored=len((backup/"restore.log").read_text().splitlines()),
                      originals=files, unknown=len(unknown), changed=changed, protected=protected, queries=len(json.loads(raw)),
                      query_sha256=h),indent=2))
