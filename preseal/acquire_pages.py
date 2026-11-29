# -*- coding: utf-8 -*-
"""
M39 pre-seal acquisition v2: paginate /api/v2/studies with requests.Session
(keep-alive), field-subset pages. Resumes from existing state file.
"""
import json, hashlib, os, sys, time, datetime
import requests

BASE = "https://clinicaltrials.gov/api/v2/studies"
DATA_DIR = os.environ.get(
    "M39_DATA_DIR",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"),
)
PAGES_DIR = os.path.join(DATA_DIR, "pages")
MANIFEST = os.path.join(DATA_DIR, "acquisition_pages_manifest.jsonl")
STATE = os.path.join(DATA_DIR, "acquisition_state.json")
VERSION_URL = "https://clinicaltrials.gov/api/v2/version"
PAGE_SIZE = 1000
FIELDS = "NCTId,LeadSponsorName,OutcomeMeasure,OutcomeAnalysis,OutcomeGroup"

def utcnow():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def sha256(b):
    return hashlib.sha256(b).hexdigest()

def main():
    os.makedirs(PAGES_DIR, exist_ok=True)
    sess = requests.Session()
    sess.headers.update({"User-Agent": "m39-preseal-acquisition/1.0"})

    state = {"page_index": 0, "token": None, "done": False,
             "first_total_count": None, "start_utc": None,
             "api_version_pre": None, "data_timestamp_pre": None,
             "studies_seen": 0}
    if os.path.exists(STATE):
        state.update(json.load(open(STATE, encoding="utf-8")))

    if state["start_utc"] is None:
        v = sess.get(VERSION_URL, timeout=60).json()
        state["api_version_pre"] = v.get("apiVersion")
        state["data_timestamp_pre"] = v.get("dataTimestamp")
        state["start_utc"] = utcnow()

    manifest_f = open(MANIFEST, "a", encoding="utf-8")
    print(json.dumps({"event": "start", "resume_from_page": state["page_index"],
                      "start_utc": state["start_utc"]}), flush=True)

    while not state["done"]:
        params = {"format": "json", "pageSize": PAGE_SIZE, "fields": FIELDS}
        if state["token"]:
            params["pageToken"] = state["token"]
        if state["page_index"] == 0 and state["first_total_count"] is None:
            params["countTotal"] = "true"
        raw = None
        last = None
        for attempt in range(8):
            try:
                r = sess.get(BASE, params=params, timeout=300)
                r.raise_for_status()
                raw = r.content
                break
            except Exception as e:
                last = e
                time.sleep(min(2 ** attempt, 60))
        if raw is None:
            raise last
        page = json.loads(raw)
        studies = page.get("studies", [])
        next_tok = page.get("nextPageToken")
        if state["page_index"] == 0 and state["first_total_count"] is None:
            state["first_total_count"] = page.get("totalCount")

        fname = "page_%04d.json" % state["page_index"]
        open(os.path.join(PAGES_DIR, fname), "wb").write(raw)
        manifest_f.write(json.dumps({
            "page_index": state["page_index"], "file": fname,
            "bytes": len(raw), "sha256": sha256(raw),
            "n_studies": len(studies),
            "next_token_present": next_tok is not None,
            "fetched_utc": utcnow()}) + "\n")
        manifest_f.flush()
        state["studies_seen"] += len(studies)
        if state["page_index"] % 25 == 0:
            print(json.dumps({"event": "progress", "page": state["page_index"],
                              "studies_seen": state["studies_seen"],
                              "totalCount": state["first_total_count"]}), flush=True)
        state["token"] = next_tok
        if not next_tok:
            state["done"] = True
        state["page_index"] += 1
        json.dump(state, open(STATE, "w", encoding="utf-8"))

    manifest_f.close()
    v2 = sess.get(VERSION_URL, timeout=60).json()
    state["end_utc"] = utcnow()
    state["api_version_post"] = v2.get("apiVersion")
    state["data_timestamp_post"] = v2.get("dataTimestamp")
    state["version_stable"] = (state["api_version_pre"] == state["api_version_post"]
                             and state["data_timestamp_pre"] == state["data_timestamp_post"])
    json.dump(state, open(STATE, "w", encoding="utf-8"))
    print(json.dumps({"event": "done", "page_index": state["page_index"],
                      "studies_seen": state["studies_seen"],
                      "totalCount": state["first_total_count"],
                      "version_stable": state["version_stable"]}), flush=True)

if __name__ == "__main__":
    main()
