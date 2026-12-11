"""Search-stage adapter. One fresh page per fenced lease; no detail navigation."""
import argparse
import math
from dataclasses import dataclass
from pathlib import Path
import time
from urllib.parse import parse_qs, urlencode, urlsplit

from playwright.sync_api import Error, sync_playwright

from . import query_queue as queue
from .queries import build_full_query_list

INIT = Path(__file__).with_name("maps_dom.js")
ORIGIN = "https://www.google.com"


@dataclass(frozen=True)
class Limits:
    seconds: float = 90
    rounds: int = 180
    links: int = 10000
    poll_ms: int = 350
    settle: float = 1.5

    def __post_init__(self):
        if not all(math.isfinite(x) for x in (self.seconds,self.settle,self.rounds,self.links,self.poll_ms)):
            raise ValueError("Search limits must be finite")
        if min(self.seconds, self.rounds, self.links, self.poll_ms, self.settle) <= 0:
            raise ValueError("Search limits must be positive")


def discover(db, context, lease, limits=None, trace=None):
    if not queue.is_search(db) or queue.identity(lease.query) != lease.id:
        raise ValueError("Expected a bound lease from a search trial")
    policy = None
    if lease.partition is not None:
        from . import recovery
        policy = recovery.session_policy(db)
    if limits is None:
        limits = Limits(seconds=policy.query_seconds) if policy else Limits()
    query = lease.query
    target = ORIGIN + "/maps/search/?" + urlencode({"api": 1, "query": query})
    seen = set()
    sent = []
    restricted = []
    failures = []
    pending = set()
    deadline = time.monotonic() + limits.seconds
    previous = None
    since = 0
    had_feed = False
    page = None
    evidence = {"query": query, "verified": False}
    ttl = max(30, limits.poll_ms / 1000 + 15)

    navigation = 10
    if policy:
        deadline = min(deadline, time.monotonic() + policy.query_seconds)
        navigation = policy.navigation_seconds
        ttl = max(ttl, min(policy.query_seconds, navigation) + policy.storage_seconds + 2)

    def record(state, reason, links=()):
        batch = tuple(links)
        proof = dict(evidence, reason=reason)
        def commit():
            return queue.search_batch(db, lease, batch, state, proof)
        return recovery.write_cached(commit, policy.storage_seconds) if policy else commit()

    def heartbeat():
        if policy:
            return recovery.write_cached(lambda: queue.renew(db, lease, ttl),policy.storage_seconds)
        return queue.renew(db, lease, ttl)

    def request(req):
        if req.is_navigation_request() and req.frame == page.main_frame:
            sent.append(req.url)
        if req.resource_type in ("fetch", "xhr"):
            pending.add(req)

    def response(res):
        if (res.status in (401, 403, 429, 451) or (res.request.is_navigation_request() and
                (urlsplit(res.url).hostname == "consent.google.com" or urlsplit(res.url).path.startswith("/sorry/")))):
            restricted.append(f"HTTP {res.status} {urlsplit(res.url).hostname}{urlsplit(res.url).path}")
        elif res.status >= 400 and res.request.resource_type in ("document", "xhr", "fetch"):
            failures.append(f"HTTP {res.status}")

    def failed(req):
        pending.discard(req)
        if req.resource_type in ("document", "xhr", "fetch"):
            failures.append(req.failure or "request failed")

    try:
        if queue.search_paused(db):
            return record("INCOMPLETE", "session paused")
        heartbeat()
        next_renewal = time.monotonic() + ttl / 3
        page = context.new_page()
        page.add_init_script(path=INIT)
        page.on("request", request)
        page.on("response", response)
        page.on("requestfailed", failed)
        page.on("requestfinished", lambda req: pending.discard(req))
        page.goto(target, wait_until="commit", timeout=max(1, min(navigation, deadline-time.monotonic())*1000))
        for step in range(1, limits.rounds + 1):
            if time.monotonic() >= next_renewal:
                heartbeat()
                next_renewal = time.monotonic() + ttl / 3
            s = page.evaluate("() => window.mapsSample?.() || null")
            urls = []
            terminal = None
            if s:
                raw = s.pop("urls")
                current = urlsplit(s["url"])
                original = urlsplit(sent[0]) if sent else None
                bound = bool(original and original.netloc == "www.google.com" and
                             parse_qs(original.query).get("query") == [query] and
                             s["echo"] in (None, query) and current.scheme == "https" and
                             current.netloc == "www.google.com" and current.path.startswith("/maps/"))
                # A different search document needs fresh proof of its query.
                if bound and s["url"] != target:
                    bound = s["echo"] == query
                urls = raw if bound else []
                new = set(urls) - seen
                seen.update(new)
                evidence.update(s, verified=bound, step=step, observed=len(seen),
                                sent=sent[0] if sent else None, pending=len(pending))
                if s["restricted"] or current.path.startswith("/sorry/"):
                    restricted.append(s["restricted"] or "access challenge")
                if s["feed"] and s["end"] and s["top"] + s["viewport"] >= s["height"] - 2 and seen:
                    terminal = "feed-end"
                elif s["empty"] and not seen and not s["feed"]:
                    terminal = "explicit-empty"
                elif s["single"] and not s["feed"] and not had_feed:
                    terminal = "single-place"
                if not bound or s["loading"] or pending:
                    terminal = None
                signature = (terminal, s["url"], s["end"], s["top"], s["height"], s["feedRevision"], len(seen))
                if signature != previous:
                    since = time.monotonic()
                    previous = signature
                evidence["settled_seconds"] = round(time.monotonic() - since, 4)
                if trace:
                    trace(dict(evidence, links=sorted(set(urls)), new=sorted(new)))
            if restricted:
                return record("RESTRICTED", restricted[0], urls)
            if failures:
                return record("INCOMPLETE", failures[0], urls)
            if s and had_feed and not s["feed"]:
                return record("INCOMPLETE", "feed disappeared", urls)
            if s and s["echo"] is not None and s["echo"] != query:
                return record("INCOMPLETE", "query mismatch", urls)
            if terminal and time.monotonic()-since >= limits.settle:
                return record("DISCOVERED", terminal, urls)
            if time.monotonic() >= deadline or step == limits.rounds or len(seen) >= limits.links:
                reason = "technical limit"
                if policy and time.monotonic() >= deadline:
                    if not s or s["loading"] or pending:
                        reason = "loading deadline"
                    elif not terminal:
                        reason = "unknown feed at deadline"
                return record("INCOMPLETE", reason, urls)
            if record("RUNNING", "sample", new if s else ()) != "RUNNING":
                return "INCOMPLETE"
            if s and s["feed"]:
                had_feed = True
                page.evaluate("window.mapsScroll()")
            page.wait_for_timeout(min(limits.poll_ms, max(1,(deadline-time.monotonic())*1000)))
    except Error as exc:
        return record("RESTRICTED" if restricted else "INCOMPLETE",
                      restricted[0] if restricted else str(exc)[:500])
    finally:
        if page and not page.is_closed():
            page.close()


def main():
    parser = argparse.ArgumentParser(description="Offline SQLite search trial for one manifest query")
    parser.add_argument("database", type=Path)
    parser.add_argument("html", type=Path)
    parser.add_argument("--index", type=int, required=True, help="Zero-based manifest index")
    parser.add_argument("--detail-profile", help="Opt in to the relationship trial with this versioned detail policy")
    parser.add_argument("--retry-trial",action="store_true",help="Use the two-stage recovery policy for this offline query")
    args = parser.parse_args()
    if args.retry_trial and not args.detail_profile:
        parser.error("--retry-trial requires --detail-profile")
    queries = build_full_query_list()
    if not 0 <= args.index < len(queries):
        parser.error("Query index out of range")
    html = args.html.read_text(encoding="utf-8")
    queue.initialize(args.database, [queries[args.index]], args.database.with_suffix(".json"), queue.SEARCH_BUSINESS,
                     detail_profile=args.detail_profile, partitions=1 if args.retry_trial else None)
    with queue.connection(args.database) as db:
        lease = queue.claim(db, "offline-search",partition=0 if args.retry_trial else None)
        if lease is None:
            counts = dict(db.execute("SELECT state,count(*) FROM task GROUP BY state"))
            print(counts)
            return 0 if set(counts) <= {"DISCOVERED", "COMPLETED"} else 2
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            context = browser.new_context(offline=True, service_workers="block")
            context.route("**/*", lambda r: r.fulfill(content_type="text/html; charset=utf-8", body=html)
                          if r.request.resource_type == "document" else r.abort())
            state = discover(db, context, lease)
            print(state)
            browser.close()
            return 0 if state in ("DISCOVERED", "COMPLETED") else 2


if __name__ == "__main__":
    raise SystemExit(main())
