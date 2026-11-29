# -*- coding: utf-8 -*-
"""
M39 pre-seal acquisition v3: partition the full registry by StudyFirstPostDate
ranges and paginate each range in parallel. Every page uses the same field
subset; unique-NCT reconciliation vs unfiltered totalCount is done downstream.

Deterministic partition (not a selection): every posted study has a
StudyFirstPostDate; the union of our 6 ranges covers [1900-01-01, 2100-01-01).
"""
import json, hashlib, os, sys, time, datetime, urllib.parse, threading
import requests

DATA_DIR = os.environ.get(
    "M39_DATA_DIR",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"),
)
PAGES_DIR = os.path.join(DATA_DIR, "pages_v3")
STATE = os.path.join(DATA_DIR, "acquisition_v3_state.json")
VERSION_URL = "https://clinicaltrials.gov/api/v2/version"
BASE = "https://clinicaltrials.gov/api/v2/studies"
PAGE_SIZE = 1000
FIELDS = "NCTId,LeadSponsorName,OutcomeMeasure,OutcomeAnalysis,OutcomeGroup"

# Partition covers all posted dates; boundaries chosen to balance ~100k each.
RANGES = [
    ("1900-01-01", "2010-12-31"),
    ("2011-01-01", "2013-12-31"),
    ("2014-01-01", "2016-12-31"),
    ("2017-01-01", "2019-12-31"),
    ("2020-01-01", "2022-12-31"),
    ("2023-01-01", "2100-01-01"),
]

def utcnow():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def sha256(b): return hashlib.sha256(b).hexdigest()

def worker(range_idx, rng, state, state_lock):
    tag = "r%d" % range_idx
    os.makedirs(PAGES_DIR, exist_ok=True)
    sess = requests.Session()
    sess.headers.update({"User-Agent": "m39-preseal-acquisition/1.0"})
    term = "AREA[StudyFirstPostDate]RANGE[%s,%s]" % rng
    token = state["ranges"][tag].get("token")
    page_i = state["ranges"][tag].get("page_index", 0)
    first_total = state["ranges"][tag].get("first_total_count")
    done = state["ranges"][tag].get("done", False)

    while not done:
        params = {"format": "json", "pageSize": PAGE_SIZE,
                  "fields": FIELDS, "query.term": term}
        if token:
            params["pageToken"] = token
        if page_i == 0 and first_total is None:
            params["countTotal"] = "true"
        raw = None; last = None
        for attempt in range(10):
            try:
                r = sess.get(BASE, params=params, timeout=300)
                r.raise_for_status()
                raw = r.content
                break
            except Exception as e:
                last = e
                time.sleep(min(2 ** attempt, 60))
        if raw is None:
            with state_lock:
                state["ranges"][tag]["error"] = str(last)
                json.dump(state, open(STATE, "w", encoding="utf-8"))
            return
        page = json.loads(raw)
        studies = page.get("studies", [])
        next_tok = page.get("nextPageToken")
        if page_i == 0 and first_total is None:
            first_total = page.get("totalCount")
            state["ranges"][tag]["first_total_count"] = first_total

        fname = "%s_page_%04d.json" % (tag, page_i)
        with state_lock:
            open(os.path.join(PAGES_DIR, fname), "wb").write(raw)
            with open(os.path.join(DATA_DIR, "acquisition_v3_manifest.jsonl"), "a", encoding="utf-8") as mf:
                mf.write(json.dumps({"range": tag, "page_index": page_i, "file": fname,
                    "bytes": len(raw), "sha256": sha256(raw),
                    "n_studies": len(studies),
                    "next_token_present": next_tok is not None,
                    "fetched_utc": utcnow()}) + "\n")
            state["ranges"][tag]["studies_seen"] = state["ranges"][tag].get("studies_seen", 0) + len(studies)
            state["ranges"][tag]["page_index"] = page_i + 1
            state["ranges"][tag]["token"] = next_tok
            if not next_tok:
                state["ranges"][tag]["done"] = True
            json.dump(state, open(STATE, "w", encoding="utf-8"))
        token = next_tok
        page_i += 1
        if not next_tok:
            done = True

def main():
    state = {"start_utc": None, "api_version_pre": None, "data_timestamp_pre": None,
             "end_utc": None, "api_version_post": None, "data_timestamp_post": None,
             "version_stable": None, "done": False, "ranges": {}}
    if os.path.exists(STATE):
        state.update(json.load(open(STATE, encoding="utf-8")))
    for i, rng in enumerate(RANGES):
        tag = "r%d" % i
        state["ranges"].setdefault(tag, {"range": list(rng), "page_index": 0,
                                       "token": None, "done": False,
                                       "first_total_count": None,
                                       "studies_seen": 0})

    if state["start_utc"] is None:
        v = requests.get(VERSION_URL, timeout=60).json()
        state["api_version_pre"] = v.get("apiVersion")
        state["data_timestamp_pre"] = v.get("dataTimestamp")
        state["start_utc"] = utcnow()
        json.dump(state, open(STATE, "w", encoding="utf-8"))

    state_lock = threading.Lock()
    threads = []
    for i, rng in enumerate(RANGES):
        t = threading.Thread(target=worker, args=(i, rng, state, state_lock), daemon=True)
        t.start(); threads.append(t)
    for t in threads:
        t.join()

    v2 = requests.get(VERSION_URL, timeout=60).json()
    state["end_utc"] = utcnow()
    state["api_version_post"] = v2.get("apiVersion")
    state["data_timestamp_post"] = v2.get("dataTimestamp")
    state["version_stable"] = (state["api_version_pre"] == state["api_version_post"]
                             and state["data_timestamp_pre"] == state["data_timestamp_post"])
    state["done"] = all(state["ranges"]["r%d" % i]["done"] for i in range(len(RANGES)))
    json.dump(state, open(STATE, "w", encoding="utf-8"))
    print(json.dumps({"event": "done", "done": state["done"],
                      "version_stable": state["version_stable"],
                      "ranges": {k: {"seen": v["studies_seen"], "done": v["done"],
                                     "total": v.get("first_total_count")}
                                 for k, v in state["ranges"].items()}}), flush=True)

if __name__ == "__main__":
    main()
