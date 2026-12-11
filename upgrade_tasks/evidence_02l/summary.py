"""Five repeats per configuration. Values are median, minimum, maximum."""
from pathlib import Path
import json
from statistics import median
E=Path(__file__).resolve().parent
rows=[json.loads(l) for l in (E/"performance.jsonl").read_text().splitlines()]
assert len(rows)==15
summary={}
for n in (1,2,4):
    group=[r for r in rows if r["workers"]==n]
    assert sorted(r["rep"] for r in group)==list(range(5))
    values={k:[r[k] for r in group] for k in ("seconds","cpu_s","rss_mib","query_min","url_min","place_min","export_s","navigation","required","unresolved")}
    for key in ("browser","query","link","wait_lease","wait_retry","wait_shared","lock"):
        values[key+"_worker_mean"]=[sum(p["seconds"].get(key,0) for p in r["parts"])/n for r in group]
    summary[n]={k:[median(v),min(v),max(v)] for k,v in values.items()}
    summary[n]["speedup"]=summary[1]["seconds"][0]/summary[n]["seconds"][0]
    summary[n]["efficiency"]=summary[n]["speedup"]/n
print(json.dumps(summary,indent=2))
