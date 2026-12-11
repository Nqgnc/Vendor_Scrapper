"""Compare all pre-existing project files with the restored post-02E snapshot."""
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parents[2]
backup = root.parent / "Vendor_Scrapper_backup_02f"
def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()

changed = []
protected = {}
count = 0
for line in (backup/"before.sha256").read_text().splitlines():
    expected, name = line.split("  ", 1)
    name = str(Path(name))
    assert sha(backup/"restored"/name) == expected, name
    if name.startswith(".git/"):
        continue
    count += 1
    actual = sha(root/name)
    if actual != expected:
        changed.append(name)
    if name.startswith(("data/", "runtime/")):
        protected[name] = actual
assert changed == ["restaurant/orchestrator.py", "restaurant/run_store.py"], changed
print(json.dumps(dict(snapshot_files=len((backup/"restore.log").read_text().splitlines()),
                      project_files=count, changed=changed, protected=protected,
                      archive_sha256=sha(backup/"post_02e.tar.gz")),indent=2))
