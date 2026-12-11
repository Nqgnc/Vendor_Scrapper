"""Compare originals, manifest bytes and the two sets in the restricted replay."""
import hashlib
import json
from pathlib import Path
import sys

EVIDENCE = Path(__file__).resolve().parent
ROOT = EVIDENCE.parents[1]
sys.path.insert(0, str(ROOT))
from restaurant.queries import build_full_query_list
from restaurant.storage_io import encoded

backup = ROOT.parent / "Vendor_Scrapper_backup_02g"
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
assert changed == ["restaurant/query_queue.py", "restaurant/run_store.py"]
raw = encoded(build_full_query_list())
h = hashlib.sha256(raw).hexdigest()
assert raw == (ROOT/"upgrade_tasks/evidence_02a/query_baseline.json").read_bytes()
assert len(json.loads(raw)) == 9310 and h == "05dcfebfbd68505b83fa5c025075230096cdcb2636581d4c3c3102cf231cb699"
old_dir = ROOT/"upgrade_tasks/evidence_01d"
observed = {u for line in (old_dir/"events.jsonl").read_text().splitlines()
            for u in json.loads(line).get("links", [])}
old = set(json.loads((old_dir/"links_workers/links_restaurant_worker1.json").read_bytes()))
new = set(json.loads((EVIDENCE/"limited.json").read_bytes())["saved"])
assert new == observed and old < new and len(new-old) == 1
print(json.dumps(dict(snapshot=sha(backup/"post_02f.tar.gz"), originals=files, changed=changed,
                      protected=protected, queries=len(json.loads(raw)), query_sha256=h,
                      replay=dict(reference=len(observed), old=len(old), new=len(new),
                                  recovered=sorted(new-old), missing=sorted(observed-new),
                                  extra=sorted(new-observed))), ensure_ascii=False, indent=2))
