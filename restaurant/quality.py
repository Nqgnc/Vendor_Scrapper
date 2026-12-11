"""Detail decisions for the opt-in v5 quality profile; one index per verified ID."""
import json
from .identity import maps_key, maps_page, QUALITY_PROFILE
from .filters import classify_detail
from .storage_io import encoded


def install(db, *, existing, migrate_copy):
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='maps_identifier'").fetchone():
        return
    if existing and not migrate_copy:
        raise ValueError("Install the quality index explicitly on a database copy")
    db.execute("""CREATE TABLE maps_identifier(kind TEXT NOT NULL,value TEXT NOT NULL,
        place_id INTEGER NOT NULL REFERENCES place(id), proof TEXT NOT NULL,
        PRIMARY KEY(kind,value), UNIQUE(place_id,kind))""")


def target(db, key):
    if key is not None:
        return db.execute("SELECT place_id FROM maps_identifier WHERE kind=? AND value=?",key).fetchone()


def cached(db, lease):
    key = maps_key(lease.url)
    if not target(db,key):
        return None
    return dict(state="DUPLICATE_VERIFIED",reason="indexed Maps identifier",evidence="verified same typed ID",
                identity_proof=(key,),page_url=None)


def decision(lease, page):
    from .recovery import DetailFault
    if page.get("state") in ("RESTRICTED","RETRY_PENDING","INCOMPLETE"):
        return page
    if page.get("state") == "REVIEW_REQUIRED" and page.get("reason") and page.get("evidence"):
        return page
    row = page.get("record") or {}
    if (page.get("detail_verified") is not True or not row.get("title")
            or row.get("url") != lease.url or not maps_page(page.get("page_url"))):
        raise DetailFault("selector","missing required bound detail evidence")
    status,reason = classify_detail(row["title"],row.get("cuisineType",""),page.get("description",""))
    proof = json.dumps(dict(title=row["title"],category=row.get("cuisineType"),description=page.get("description",""),
                            same_place_reference=page.get("same_place_reference"),
                            rule=reason,page_url=page["page_url"],
                            **({"field_evidence":page["field_evidence"]} if "field_evidence" in page else {})),ensure_ascii=False)
    raw,final = maps_key(lease.url),maps_key(page["page_url"])
    if raw and final and raw[0]==final[0] and raw!=final:
        return dict(state="REVIEW_REQUIRED",reason="conflicting Maps identifiers",evidence=encoded(page).decode())
    if raw and final and raw[0]!=final[0] and maps_key(page.get("same_place_reference") or "")!=raw:
        return dict(state="REVIEW_REQUIRED",reason="unconfirmed cross-family redirect",evidence=encoded(page).decode())
    if status!="ACCEPTED":
        return dict(state=status,reason="out of scope" if status=="REJECTED" else reason,evidence=proof)
    # same_place_reference is identity metadata for this place, not a nearby-result link.
    keys = tuple(dict.fromkeys(k for k in (final,raw) if final and k))
    return dict(state=status,reason=reason,record=row,evidence=proof,identity_proof=keys,page_url=page["page_url"])


def reconcile(db, keys, payload, *, normalize=False):
    """Inside the caller's fenced writer transaction. Retain incoming evidence on disagreement."""
    candidates={row[0] for k in keys if (row:=target(db,k))}
    if not candidates:
        if payload is None:
            raise ValueError("Unverified cache entry")
        return "ACCEPTED",None
    if len(candidates)!=1:
        return "REVIEW_REQUIRED",None
    place_id=candidates.pop()
    known=dict(db.execute("SELECT kind,value FROM maps_identifier WHERE place_id=?",(place_id,)))
    if any(kind in known and known[kind]!=value for kind,value in keys):
        return "REVIEW_REQUIRED",None
    if payload is not None:
        current=json.loads(db.execute("SELECT payload FROM place WHERE id=?",(place_id,)).fetchone()[0])
        incoming=json.loads(payload)
        fields=("title","address","phone","website","cuisineType")
        additions={k:incoming[k] for k in fields if incoming[k] and not current[k]}
        if normalize:
            from .detail import comparison, phones
            fields=("title","address","website","cuisineType")
            old=phones([current["phone"]])
            new=phones([incoming["phone"]])
            # A number's explicit international prefix can be compared with 00;
            # a national trunk prefix alone does not establish its country.
            def number_key(n):
                return "+" + n[2:] if n.startswith("00") else n
            known_numbers={number_key(n) for n in old}
            extra=[n for n in new if number_key(n) not in known_numbers]
            if extra:
                additions["phone"]=" - ".join(old+extra)
            equal=lambda k: current[k]==incoming[k] if k=="website" else comparison(current[k])==comparison(incoming[k])
        else:
            equal=lambda k: current[k]==incoming[k]
        if any(current[k] and incoming[k] and not equal(k) for k in fields):
            return "REVIEW_REQUIRED",None
        if additions:
            db.execute("UPDATE place SET payload=? WHERE id=?",(encoded(current|additions),place_id))
    return "DUPLICATE_VERIFIED",place_id
