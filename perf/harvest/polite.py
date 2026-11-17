"""Polite, sequential, logging HTTP client for read-only requests to production CMR.

Rules enforced here (from the project brief):
- GET only, one request at a time, >= 1.0 s between request starts (<= 1 req/s, limit is 2/s)
- generic User-Agent, no personal/company/project names in any header or URL
- back off 30 s (or Retry-After) on 429/5xx, at most 2 retries, abort after 6 consecutive errors
- hard request budget (BUDGET) counted from the request log, so re-runs cannot exceed it
"""
import gzip, http.client, json, os, ssl, sys, time, urllib.parse
from datetime import datetime, timezone

UA = "catalog-research/1.0"
MIN_INTERVAL = 1.0
BASE = "https://cmr.earthdata.nasa.gov"
BUDGET = 900
LOG = None  # set by caller

_conn = [None]
_last = [0.0]
_errs = [0]


def nreq():
    try:
        with open(LOG) as f:
            return sum(1 for _ in f)
    except FileNotFoundError:
        return 0


def get(path, tag=""):
    """GET BASE+path. Returns (status, headers(lowercase dict), body bytes)."""
    assert path.startswith("/search/"), path
    attempt = 0
    while True:
        if nreq() >= BUDGET:
            print("ABORT: request budget reached", file=sys.stderr)
            sys.exit(3)
        wait = MIN_INTERVAL - (time.monotonic() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.monotonic()
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        status, rh, data, err = None, {}, b"", None
        t0 = time.monotonic()
        try:
            if _conn[0] is None:
                _conn[0] = http.client.HTTPSConnection(
                    urllib.parse.urlsplit(BASE).netloc, timeout=180,
                    context=ssl.create_default_context())
            _conn[0].request("GET", path, headers={
                "User-Agent": UA, "Accept": "*/*", "Accept-Encoding": "gzip",
                "Client-Id": "catalog-research"})
            r = _conn[0].getresponse()
            data = r.read()
            status = r.status
            rh = {k.lower(): v for k, v in r.getheaders()}
            if rh.get("content-encoding") == "gzip":
                data = gzip.decompress(data)
        except Exception as e:
            err = repr(e)
            try:
                _conn[0].close()
            except Exception:
                pass
            _conn[0] = None
        with open(LOG, "a") as f:
            f.write(json.dumps({
                "ts_utc": ts, "tag": tag, "url": BASE + path, "status": status,
                "cmr_hits": rh.get("cmr-hits"), "cmr_took_ms": rh.get("cmr-took"),
                "wall_ms": round((time.monotonic() - t0) * 1000), "bytes": len(data),
                "attempt": attempt, "err": err}) + "\n")
        if status is None or status == 429 or status >= 500:
            _errs[0] += 1
            if _errs[0] >= 6:
                print("ABORT: persistent errors", file=sys.stderr)
                sys.exit(2)
            if attempt < 2:
                attempt += 1
                try:
                    sl = max(30, int(rh.get("retry-after", "30")))
                except ValueError:
                    sl = 30
                if status is None and attempt == 1:
                    sl = 2
                print(f"backoff {sl}s status={status} err={err}", file=sys.stderr)
                time.sleep(sl)
                continue
        else:
            _errs[0] = 0
        return status, rh, data
