"""Five-run median and range for every metric in the paired snapshot benchmark."""
import json
import statistics
from pathlib import Path
from collections import defaultdict
E=Path(__file__).resolve().parent
groups=defaultdict(list)
for line in (E/"paired.jsonl").read_text().splitlines():
    row=json.loads(line)
    groups[row["queries"],row["ratio"],row["model"]].append(row)
assert len(groups)==8
summary={}
for (size,ratio,model),rows in groups.items():
    assert sorted(r["rep"] for r in rows)==list(range(5))
    series=defaultdict(list)
    for r in rows:
        for key,value in r.items():
            if key in ("rep","queries","ratio","model"):
                continue
            if isinstance(value,list):
                for suffix,item in zip(("avg","p95"),value):
                    if item is not None: series[key+"_"+suffix].append(item)
            else: series[key].append(value)
    summary[f"{size}/{ratio}/{model}"]={key:[statistics.median(v),min(v),max(v)] for key,v in series.items()}
print(json.dumps(summary,indent=2))
