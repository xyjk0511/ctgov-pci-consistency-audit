# -*- coding: utf-8 -*-
"""
M39 pre-seal R2 acquisition attempt 1: bulk ZIP download.
PREREG v2 Section 3 bulk route:
  https://clinicaltrials.gov/api/v2/studies/download?format=json.zip
Records api/v2/version immediately before and after; both must agree.
Streams to disk; computes SHA-256 on the fly. Prints only sizes/hashes/status.
"""
import json, os, sys, time, hashlib, datetime
import urllib.request

DATA_DIR = os.environ.get(
    "M39_DATA_DIR",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "bulk_r2"),
)
STATE = os.path.join(DATA_DIR, "acquire_bulk_state.json")
ZIP_PATH = os.path.join(DATA_DIR, "ctgov_studies_r2.json.zip")
VERSION_URL = "https://clinicaltrials.gov/api/v2/version"
URL = "https://clinicaltrials.gov/api/v2/studies/download?format=json.zip"
UA = {"User-Agent": "m39-preseal-acquisition-r2/1.0 (anonymous research; contact via registry help)"}
CHUNK = 1 << 20

def utcnow():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def get_version():
    req = urllib.request.Request(VERSION_URL, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())

def log(state, event, **kw):
    rec = {"utc": utcnow(), "event": event}
    rec.update(kw)
    state.setdefault("log", []).append(rec)
    print(json.dumps(rec, ensure_ascii=False), flush=True)

def save(state):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)

def main():
    os.makedirs(DATA_DIR, exist_ok=True)
    state = {"attempt": "bulk_zip", "version_pre": None, "version_post": None,
             "version_stable": None, "zip_path": ZIP_PATH, "zip_bytes": None,
             "zip_sha256": None, "done": False, "error": None, "log": []}
    if os.path.exists(STATE):
        try:
            prev = json.load(open(STATE, encoding="utf-8"))
            if prev.get("done"):
                print(json.dumps({"event": "already_done", "state": STATE}))
                return 0
            state.update(prev)
        except Exception:
            pass

    if state["version_pre"] is None:
        try:
            v = get_version()
        except Exception as e:
            state["error"] = "version_pre_failed: %r" % e
            save(state)
            return 1
        state["version_pre"] = v
        log(state, "version_pre", **v)
        save(state)

    # fresh download (no resume across attempts: partial bytes from a different
    # export cannot be mixed; a new attempt overwrites the file)
    h = hashlib.sha256()
    nbytes = 0
    log(state, "download_start")
    save(state)
    try:
        req = urllib.request.Request(URL, headers=UA)
        with urllib.request.urlopen(req, timeout=300) as r, open(ZIP_PATH, "wb") as out:
            while True:
                buf = r.read(CHUNK)
                if not buf:
                    break
                out.write(buf)
                h.update(buf)
                nbytes += len(buf)
    except Exception as e:
        state["error"] = "download_failed: %r" % e
        log(state, "download_failed", error=repr(e), bytes_so_far=nbytes)
        save(state)
        return 1

    state["zip_bytes"] = nbytes
    state["zip_sha256"] = h.hexdigest()
    log(state, "download_done", bytes=nbytes, sha256=h.hexdigest())

    try:
        v2 = get_version()
    except Exception as e:
        state["error"] = "version_post_failed: %r" % e
        save(state)
        return 1
    state["version_post"] = v2
    log(state, "version_post", **v2)
    state["version_stable"] = (
        state["version_pre"].get("apiVersion") == v2.get("apiVersion")
        and state["version_pre"].get("dataTimestamp") == v2.get("dataTimestamp"))
    state["done"] = True
    log(state, "attempt_done", version_stable=state["version_stable"])
    save(state)
    return 0 if state["version_stable"] else 2

if __name__ == "__main__":
    sys.exit(main())
