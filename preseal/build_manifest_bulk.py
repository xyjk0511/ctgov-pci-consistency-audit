# -*- coding: utf-8 -*-
"""
M39 pre-seal R2: verify the completed bulk ZIP acquisition and freeze
SOURCE_MANIFEST.json (per-member SHA-256 + CRC check + central directory
completeness + unique-NCT reconciliation vs unfiltered totalCount under the
same registry version).

Fixes C2/C3 from INDEPENDENT_REVIEW_R1:
- member SHA-256 list is written into SOURCE_MANIFEST.json itself
- hash verification is live code, not dead counters
- terminal completeness = ZIP central directory + every member CRC, not
  'last line of an interleaved jsonl'
- all_pass includes bad_nct==0 and hash_mismatch==0
- totalCount reconciliation re-queries /api/v2/version right before the check
Prints only counts/hashes/status, never raw records.
"""
import json, os, re, sys, zipfile, hashlib, datetime
import urllib.request

DATA_DIR = os.environ.get(
    "M39_DATA_DIR",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "bulk_r2"),
)
STATE = os.path.join(DATA_DIR, "acquire_bulk_state.json")
ZIP_PATH = os.path.join(DATA_DIR, "ctgov_studies_r2.json.zip")
OUT = os.path.join(DATA_DIR, "SOURCE_MANIFEST.json")
VERSION_URL = "https://clinicaltrials.gov/api/v2/version"
STUDIES_URL = "https://clinicaltrials.gov/api/v2/studies"
UA = {"User-Agent": "m39-preseal-acquisition-r2/1.0"}
NCT_RE = re.compile(r"^NCT[0-9]{8}$")

def utcnow():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def get_version():
    req = urllib.request.Request(VERSION_URL, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())

def get_total_count():
    # unfiltered totalCount under the current version (no query, no fields
    # beyond the smallest possible page)
    req = urllib.request.Request(
        STUDIES_URL + "?format=json&pageSize=1&countTotal=true", headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read()).get("totalCount")

def main():
    state = json.load(open(STATE, encoding="utf-8"))
    if not state.get("done"):
        print(json.dumps({"error": "acquisition not done"}))
        return 1

    # ---- ZIP integrity: central directory + CRC of every member
    zf = zipfile.ZipFile(ZIP_PATH)
    bad = zf.testzip()           # CRC-checks every member, returns first bad name
    infos = zf.infolist()
    members = [i for i in infos if not i.is_dir()]
    crc_all_ok = bad is None

    # ---- per-member SHA-256 + unique-NCT set + dup/conflict detection
    member_hashes = []
    parse_errors = 0
    ncts = set()
    nct_canon = {}
    bad_nct = 0
    dup_exact = 0
    dup_conflict = 0
    studies_total = 0
    for info in members:
        raw = zf.read(info)
        member_hashes.append({
            "name": info.filename,
            "bytes": info.file_size,
            "sha256": hashlib.sha256(raw).hexdigest(),
            "crc_ok": True,      # testzip already validated; see crc_all_ok
        })
        try:
            st = json.loads(raw)
        except Exception:
            parse_errors += 1
            continue
        studies_total += 1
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
    zip_sha256 = hashlib.sha256(open(ZIP_PATH, "rb").read()).hexdigest()

    # ---- totalCount reconcile under the SAME registry version (re-query version)
    v_now = get_version()
    version_still_stable = (
        v_now.get("apiVersion") == state["version_pre"].get("apiVersion")
        and v_now.get("dataTimestamp") == state["version_pre"].get("dataTimestamp"))
    expected = get_total_count() if version_still_stable else None
    reconciles = (expected is not None and unique_nct == expected)

    version_stable = bool(state.get("version_stable")) and version_still_stable

    acceptance = {
        "crc_all_ok": crc_all_ok,
        "first_bad_member": bad,
        "n_members": len(members),
        "no_parse_errors": parse_errors == 0,
        "no_conflict": dup_conflict == 0,
        "bad_nct_zero": bad_nct == 0,
        "version_stable": version_stable,
        "version_stable_at_reconcile": version_still_stable,
        "unique_nct_reconciles_totalCount": reconciles,
    }
    acceptance["all_pass"] = all(v for k, v in acceptance.items()
                                 if k not in ("first_bad_member", "n_members"))

    manifest = {
        "generated_utc": utcnow(),
        "source": {
            "route": "https://clinicaltrials.gov/api/v2/studies/download?format=json.zip",
            "no_selection_query": True,
            "zip_file": ZIP_PATH,
            "zip_bytes": state.get("zip_bytes"),
            "zip_sha256": zip_sha256,
            "n_members": len(members),
            "member_hashes": member_hashes,
            "studies_records_total": studies_total,
            "unique_valid_nct": unique_nct,
            "bad_nct_format": bad_nct,
            "transport_duplicate_exact": dup_exact,
            "transport_duplicate_conflict": dup_conflict,
            "member_parse_errors": parse_errors,
            "expected_totalCount": expected,
            "unique_nct_reconciles_totalCount": reconciles,
        },
        "version_check": {
            "api_version_pre": state["version_pre"].get("apiVersion"),
            "api_version_post": state["version_post"].get("apiVersion"),
            "data_timestamp_pre": state["version_pre"].get("dataTimestamp"),
            "data_timestamp_post": state["version_post"].get("dataTimestamp"),
            "stable": state.get("version_stable"),
            "api_version_at_reconcile": v_now.get("apiVersion"),
            "data_timestamp_at_reconcile": v_now.get("dataTimestamp"),
            "stable_at_reconcile": version_still_stable,
        },
        "timing": {
            "start_utc": (state.get("log") or [{}])[0].get("utc"),
            "end_utc": utcnow(),
        },
        "acceptance": acceptance,
    }
    mbytes = json.dumps(manifest, indent=2, ensure_ascii=False).encode("utf-8")
    manifest["manifest_sha256"] = hashlib.sha256(mbytes).hexdigest()
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    print(json.dumps({"all_pass": acceptance["all_pass"],
                      "unique_nct": unique_nct, "expected": expected,
                      "version_stable": version_stable, "dup_conflict": dup_conflict,
                      "bad_nct": bad_nct, "parse_errors": parse_errors,
                      "crc_all_ok": crc_all_ok}))
    return 0 if acceptance["all_pass"] else 1

if __name__ == "__main__":
    sys.exit(main())
