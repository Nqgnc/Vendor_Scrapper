"""Single-navigation reader and restaurant JSON contract for the SQLite detail trial."""
from pathlib import Path
import re
import unicodedata
from urllib.parse import parse_qs, unquote_plus, urljoin, urlsplit

from playwright.sync_api import TimeoutError as BrowserTimeout
from .identity import DETAIL_PROFILE as PROFILE, maps_key, maps_page
from .recovery import DetailFault
from .storage_io import encoded

ORDER = ("stt", "title", "cuisineType", "email", "phone", "address", "url",
         "totalScore", "website", "facebook", "instagram", "source")
EMPTY = ("email", "totalScore", "facebook", "instagram", "source")
DOM = Path(__file__).with_name("detail_dom.js").read_text(encoding="utf8")


def text(value):
    if not isinstance(value, str):
        raise ValueError("Expected text")
    value = " ".join(value.split())
    return "" if value.casefold() in {"n/a", "undefined", "null"} else value


def comparison(value):
    return unicodedata.normalize("NFC", text(value)).casefold()


def phones(values):
    numbers = []
    for value in values:
        parts = []
        for group in re.split(r"[,;/|\n]", value):
            # A hyphen inside a single formatted number stays intact.
            pieces = re.split(r"\s+-\s+|(?<=\d)-(?=\+?\d{9,15}(?:$|\s))", group)
            current = pieces[0]
            for piece in pieces[1:]:
                if len(re.sub(r"\D", "", current)) >= 7 and len(re.sub(r"\D", "", piece)) >= 7:
                    parts.append(current)
                    current = piece
                else:
                    current += "-" + piece
            parts.append(current)
        for part in parts:
            part = re.sub(r"^(?:phone|điện thoại|số điện thoại)\s*:\s*", "", part.strip(), flags=re.I)
            if not text(part):
                continue
            compact = re.sub(r"[\s().-]", "", part)
            if not re.fullmatch(r"\+?[0-9]{3,15}", compact):
                raise ValueError("Unrecognized displayed telephone")
            if compact not in numbers:
                numbers.append(compact)
    return numbers


def json_row(row, index):
    if set(row) != set(ORDER) or type(index) is not int or index < 1:
        raise ValueError("Invalid restaurant JSON shape or ordinal")
    result = {k: index if k=="stt" else "" if k in EMPTY else text(row[k]) for k in ORDER}
    if not result["title"] or not maps_page(result["url"]):
        raise ValueError("Missing title or Maps URL")
    return result


def read(page, lease, budget):
    requested = urljoin("https://www.google.com/maps/", lease.url)
    if not maps_page(requested):
        raise DetailFault("selector", "Unsupported Maps detail route")
    restricted = []
    def inspect_response(response):
        parts = urlsplit(response.url)
        if (parts.hostname in ("www.google.com","maps.google.com","consent.google.com")
                and (response.status in (401,403,429,451) or parts.path.startswith("/sorry/")
                     or parts.hostname=="consent.google.com")):
            restricted.append(f"Limited view: HTTP {response.status} {parts.hostname}{parts.path}")
    page.on("response", inspect_response)
    try:
        response = page.goto(requested, wait_until="domcontentloaded", timeout=budget.navigation_ms())
        if restricted:
            return dict(state="RESTRICTED", reason=restricted[0])
        if response and response.status >= 400:
            raise DetailFault("network", f"HTTP {response.status}")
        try:
            handle = page.wait_for_function(DOM, timeout=budget.selector_ms())
            try:
                snap = handle.json_value()
            finally:
                handle.dispose()
        except BrowserTimeout as exc:
            if not restricted:
                raise DetailFault("selector", "Detail fields or absence not verified before deadline") from exc
        if restricted:
            return dict(state="RESTRICTED", reason=restricted[0])
    finally:
        page.remove_listener("response", inspect_response)
    if snap.get("restricted"):
        return dict(state="RESTRICTED",reason="Limited view or CAPTCHA")
    def review(reason):
        return dict(state="REVIEW_REQUIRED", reason=reason, evidence=encoded(snap).decode())

    final = snap["url"]
    if final != page.url:
        raise DetailFault("selector","Document changed during detail read")
    route = maps_page(final)
    if not route or not text(snap["title"]):
        raise DetailFault("selector","Missing Maps place or title")
    reference = snap["reference"]
    final_id = maps_key(final)
    ref_id = maps_key(reference)
    raw_id = maps_key(requested)
    slug = unquote_plus(route.path.split("/maps/place/",1)[-1].split("/")[0]) if "/maps/place/" in route.path else ""
    slug_matches = bool(slug and comparison(slug)==comparison(snap["title"]))
    if raw_id and final_id and raw_id != final_id and (raw_id[0]==final_id[0] or ref_id!=raw_id):
        return review("Unverified change of place identity during navigation")
    for address, identifier in ((requested,raw_id),(final,final_id)):
        if identifier is None and set(parse_qs(urlsplit(address).query)) & {"cid","ftid","query_place_id","place_id"}:
            return review("Ambiguous or unsupported explicit identifier")
    if ref_id and final_id and ref_id[0]==final_id[0] and ref_id!=final_id:
        return review("Panel and final URL identify different places")
    if not (slug_matches or (ref_id and ref_id in (final_id,raw_id))):
        raise DetailFault("selector","Panel has no matching place evidence")
    if raw_id and not final_id and ref_id != raw_id:
        return review("Destination lost the requested identifier without panel confirmation")
    if not raw_id and requested != final and reference != requested:
        return review("Unverified redirect of opaque URL")
    addresses = list(dict.fromkeys(map(text,snap["address"])))
    sites = list(dict.fromkeys(snap["website"]))
    if len(addresses)>1 or len(sites)>1:
        return review("Conflicting address or website in detail panel")
    website = next(iter(sites),"")
    if website:
        site = urlsplit(website)
        if site.hostname in ("www.google.com","www.google.com.vn","google.com") and site.path=="/url":
            params = parse_qs(site.query)
            destinations = params.get("q") or params.get("url") or []
            if len(destinations)!=1:
                raise DetailFault("selector","Ambiguous website redirect")
            website = destinations[0]
            site = urlsplit(website)
        if site.scheme not in ("https","http") or not site.hostname or maps_page(website):
            raise DetailFault("selector","Invalid website href")
    try:
        phone = " - ".join(phones(snap["phone"]))
    except ValueError as exc:
        raise DetailFault("selector",str(exc)) from exc
    row = json_row(dict.fromkeys(ORDER,"") | dict(title=snap["title"], cuisineType=snap["cuisineType"],
        phone=phone, address=next(iter(addresses),""),website=website,url=final),1)
    # Link Store fences the observation by its original href; publisher uses the
    # verified final URL recorded in the same committed evidence.
    row["url"]=lease.url
    return dict(record=row, page_url=final, same_place_reference=reference if ref_id and ref_id in (final_id,raw_id) else None,
                detail_verified=True, field_evidence=snap)


def attempt(db, page, lease, policy=None):
    """Process one leased URL; the caller retains any next lease from advance_link."""
    from .recovery import detail_attempt
    return detail_attempt(db, lease, PROFILE, lambda item, limit: read(page,item,limit),policy)


def process_ready(database, page, owner, partition, *, export_every=None,
                  publish_at_end=True, on_result=None, connection_override=None, prepare_page=None):
    """Drain this worker's currently eligible detail leases and publish committed results.

    A checkpoint export may be partial. The queue remains the source of completion
    status, including unresolved work, backoff and a session-wide access pause.
    """
    from contextlib import nullcontext
    from .detail_export import export
    from .link_store import claim_link
    from .query_queue import connection
    from .recovery import session_policy, write_cached
    if export_every is not None and (type(export_every) is not int or export_every < 2):
        raise ValueError("Use a multi-record export interval")
    committed = 0
    last_export = None
    with (connection(database) if connection_override is None else nullcontext(connection_override)) as db:
        policy = session_policy(db)
        def claim_ready():
            return write_cached(lambda: claim_link(db, owner, PROFILE, partition=partition), policy.storage_seconds)
        lease = claim_ready()
        while lease is not None:
            if prepare_page is not None:
                page = prepare_page(lease)
            state, lease = attempt(db, page, lease, policy)
            if on_result is not None:
                on_result(state)
            if state in ("ACCEPTED","DUPLICATE_VERIFIED"):
                committed += 1
                if export_every and committed % export_every == 0:
                    export(database)
                    last_export = committed
            if state == "RESTRICTED":
                break
            if lease is None and state in ("RETRY_PENDING","INCOMPLETE","REVIEW_REQUIRED"):
                lease = claim_ready()
    if publish_at_end and last_export != committed:
        export(database)
    return committed
