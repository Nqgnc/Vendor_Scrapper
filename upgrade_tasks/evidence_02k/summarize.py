"""Aggregate five paired repeats. Each list is [median, minimum, maximum]."""
import json
from collections import defaultdict
from pathlib import Path
from statistics import median
E=Path(__file__).resolve().parent
def summarize(name):
    groups=defaultdict(list)
    for line in (E/name).read_text().splitlines():
        r=json.loads(line)
        groups[r.get("scenario","storage")+"/"+r["model"]].append(r)
    result={}
    for key,rows in groups.items():
        assert sorted(x["rep"] for x in rows)==list(range(5))
        metrics=defaultdict(list)
        for row in rows:
            if "calls" in row:
                metrics["api_calls"].append(sum(row["calls"].values())-row["calls"].get("fulfill",0))
            for metric,v in row.items():
                if metric not in ("rep","model","scenario") and isinstance(v,(float,int)):
                    metrics[metric].append(v)
            for metric,pair in row.get("times_ms",{}).items():
                for label,v in zip(("avg","p95"),pair):
                    if v is not None:metrics[metric+"_"+label+"_ms"].append(v)
        result[key]={k:[median(v),min(v),max(v)] for k,v in metrics.items()}
    return result
if __name__=="__main__":
    b=summarize("browser-official.jsonl")
    s=summarize("storage-official.jsonl")
    assert len(b)==6 and len(s)==2
    print(json.dumps(b|s,indent=2))
