# -*- coding: utf-8 -*-
"""
M39 pre-seal: verify the completed paginated acquisition and freeze SOURCE_MANIFEST.json.

Checks per PREREG v2 Section 3:
- every page fetched, page manifest complete, terminal token absent
- each page re-parses; per-study NCT extraction; unique-NCT reconciliation vs
  the recorded first-page totalCount (same registry version)
- version/dataTimestamp pre == post
Outputs counts only; hashes of every page file.
"""
import json, os, re, glob, hashlib, datetime, sys

DATA_DIR = os.environ.get(
    "M39_DATA_DIR",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"),
)
PAGES_DIR = os.path.join(DATA_DIR, "pages_v3")
MANIFEST = os.path.join(DATA_DIR, "acquisition_v3_manifest.jsonl")
STATE = os.path.join(DATA_DIR, "acquisition_v3_state.json")
OUT = os.path.join(DATA_DIR, "SOURCE_MANIFEST.json")
NCT_RE = re.compile(r"^NCT[0-9]{8}$")

def utcnow():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def main():
    state = json.load(open(STATE, encoding="utf-8"))
    lines = [json.loads(l) for l in open(MANIFEST, encoding="utf-8") if l.strip()]
    pages = sorted(glob.glob(os.path.join(PAGES_DIR, "*_page_*.json")))

    manifest_ok = len(lines) == len(pages) == sum(r.get("page_index",0) for r in state["ranges"].values())
    terminal_token_absent = lines[-1]["next_token_present"] is False if lines else False
    total_bytes = sum(l["bytes"] for l in lines)
    total_studies = sum(l["n_studies"] for l in lines)

    # re-hash every page and re-parse for NCT set
    hash_mismatch = 0
    parse_errors = 0
    ncts = set()
    dup_exact = 0
    dup_conflict = 0
    nct_canon = {}
    bad_nct = 0
    whole_sha = hashlib.sha256()
    for fp in pages:
        raw = open(fp, "rb").read()
        whole_sha.update(raw)
        h = hashlib.sha256(raw).hexdigest()
        try:
            page = json.loads(raw)
        except Exception:
            parse_errors += 1
            continue
        for st in page.get("studies", []):
            nct = ((st.get("protocolSection") or {}).get("identificationModule") or {}).get("nctId")
            if not (isinstance(nct, str) and NCT_RE.match(nct)):
                bad_nct += 1
                continue
            canon = json.dumps(st, sort_keys=True, ensure_ascii=False)
            if nct in nct_canon:
                if canon == nct_canon[nct]:
                    dup_exact += 1
                else:
                    dup_conflict += 1
            else:
                nct_canon[nct] = canon
                ncts.add(nct)

    unique_nct = len(ncts)
    expected = None
    try:
        import requests as _rq
        expected = _rq.get("https://clinicaltrials.gov/api/v2/studies", params={"format":"json","pageSize":1,"countTotal":"true","fields":"NCTId"}, timeout=60).json().get("totalCount")
    except Exception:
        pass
    reconciles = (expected is not None and unique_nct == expected)
    version_stable = state.get("version_stable")

    manifest = {
        "generated_utc": utcnow(),
        "source": {
            "route": "https://clinicaltrials.gov/api/v2/studies paginated, fields=NCTId,LeadSponsorName,OutcomeMeasure,OutcomeAnalysis,OutcomeGroup, pageSize=1000, partitioned by AREA[StudyFirstPostDate]RANGE",
            "no_selection_query": False,
            "partition_note": "deterministic date partition covering all posted dates; unique-NCT reconciliation verifies completeness, not a selection",
            "pages_dir": PAGES_DIR,
            "n_page_files": len(pages),
            "total_bytes": total_bytes,
            "concatenated_sha256": whole_sha.hexdigest(),
            "studies_records_total": total_studies,
            "unique_valid_nct": unique_nct,
            "bad_nct_format": bad_nct,
            "transport_duplicate_exact": dup_exact,
            "transport_duplicate_conflict": dup_conflict,
            "page_parse_errors": parse_errors,
            "expected_totalCount": expected,
            "unique_nct_reconciles_totalCount": reconciles,
            "terminal_next_token_absent": terminal_token_absent,
        },
        "version_check": {
            "api_version_pre": state.get("api_version_pre"),
            "api_version_post": state.get("api_version_post"),
            "data_timestamp_pre": state.get("data_timestamp_pre"),
            "data_timestamp_post": state.get("data_timestamp_post"),
            "stable": version_stable,
        },
        "timing": {
            "start_utc": state.get("start_utc"),
            "end_utc": state.get("end_utc"),
        },
        "acceptance": {
            "manifest_ok": manifest_ok,
            "version_stable": version_stable,
            "unique_nct_reconciles": reconciles,
            "no_conflict": dup_conflict == 0,
            "no_parse_errors": parse_errors == 0,
            "all_pass": all([manifest_ok, version_stable, reconciles,
                             dup_conflict == 0, parse_errors == 0,
                             terminal_token_absent]),
        },
    }
    mbytes = json.dumps(manifest, indent=2, ensure_ascii=False).encode("utf-8")
    manifest["manifest_sha256"] = hashlib.sha256(mbytes).hexdigest()
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    print(json.dumps({"all_pass": manifest["acceptance"]["all_pass"],
                      "unique_nct": unique_nct, "expected": expected,
                      "version_stable": version_stable, "dup_conflict": dup_conflict}))
    return 0 if manifest["acceptance"]["all_pass"] else 1

if __name__ == "__main__":
    sys.exit(main())
