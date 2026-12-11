"""Evaluate the pinned independent 01B labels; never train on the predictions."""
import json
from collections import Counter
from pathlib import Path
import sys
E = Path(__file__).resolve().parent
ROOT = E.parents[1]
sys.path.insert(0,str(ROOT))
from restaurant.filters import classify_detail,is_restaurant,EXCLUDED_FNB_KEYWORDS
from restaurant.identity import extract_title_from_url

def evaluate(rows):
    results={}
    details=[]
    for row in rows:
        title,cat,url=row["title"],row["category"],row["url"]
        previous="ACCEPTED" if is_restaurant(title,cat) else "REJECTED"
        early=any(k in extract_title_from_url(url).lower() for k in EXCLUDED_FNB_KEYWORDS)
        current,reason=classify_detail(title,cat)
        details.append(dict(**row,legacy="REJECTED" if early else previous,I=previous,J=current,reason=reason))
    for model in ("legacy","I","J"):
        c=Counter((x["gold"],x[model]) for x in details)
        tp,fp=c["positive","ACCEPTED"],c["negative","ACCEPTED"]
        fn=sum(v for (g,s),v in c.items() if g=="positive" and s!="ACCEPTED")
        p,r=tp/(tp+fp),tp/(tp+fn)
        results[model]=dict(tp=tp,fp=fp,fn=fn,precision=p,recall=r,f1=2*p*r/(p+r),
            review=sum(v for (g,s),v in c.items() if s=="REVIEW_REQUIRED"),
            matrix={f"{g}/{s}":v for (g,s),v in sorted(c.items())})
    return dict(scores=results,rows=details)

if __name__=="__main__":
    print(json.dumps(evaluate(json.loads((E/"labels.json").read_text())),ensure_ascii=False,indent=2))
