import json
import statistics as st
from pathlib import Path
E=Path(__file__).resolve().parent
rows=[json.loads(s) for s in (E/"benchmark-release.jsonl").read_text().splitlines()]
def summary(v):
    return dict(n=len(v),median=round(st.median(v),4),low=round(min(v),4),high=round(max(v),4))
for mode in ("healthy","after"):
    for ver in ("L","M"):
        g=[r for r in rows if (r["mode"],r["version"])==(mode,ver)]
        assert len(g)==5
        print(ver,mode,{k:summary([r[k] for r in g]) for k in ("elapsed","cpu","rss","zombies","lock_s","revisits")})
        if mode=="after":
            print("phase 1",summary([r["times"][0] for r in g]))
            print("gap",summary([r["gap"][0] for r in g]))
            if ver=="M":print("detect+cleanup",summary([r["actions"][0][3]-r["injections"][0]["at"] for r in g]))
    ratios=[next(r["elapsed"] for r in rows if (r["mode"],r["version"],r["rep"])==(mode,"M",i))/next(r["elapsed"] for r in rows if (r["mode"],r["version"],r["rep"])==(mode,"L",i))-1 for i in range(5)]
    print("paired percent",summary([100*x for x in ratios]))
