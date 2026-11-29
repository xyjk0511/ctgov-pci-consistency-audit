# -*- coding: utf-8 -*-
"""
Synthetic unit tests for M39 pre-seal gate R2. Each test targets one review
issue ID (C2, C3, H1, H2, H4, M1-M5). Synthetic ZIPs are built in-memory;
no real registry data is touched.
"""
import json, os, re, sys, zipfile, io, hashlib, importlib, collections
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import preseal_counts as pc


def _study(nct="NCT00000001", analyses=None, outcomes=None, sponsor="Test Sponsor"):
    if outcomes is None:
        outcomes = [{
            "type": "PRIMARY",
            "groups": [{"id": "G1"}, {"id": "G2"}],
            "analyses": analyses if analyses is not None else [_good_analysis()],
        }]
    return {
        "protocolSection": {
            "identificationModule": {"nctId": nct},
            "sponsorCollaboratorsModule": {"leadSponsor": {"name": sponsor}},
        },
        "resultsSection": {"outcomeMeasuresModule": {"outcomeMeasures": outcomes}},
    }


def _good_analysis(**over):
    a = {
        "nonInferiorityType": "SUPERIORITY",
        "paramType": "Mean Difference (Final Values)",
        "ciNumSides": "TWO_SIDED",
        "ciPctValue": "95",
        "groupIds": ["G1", "G2"],
        "statisticalMethod": "t test, 2 sided",
        "paramValue": "1.5",
        "ciLowerLimit": "0.2",
        "ciUpperLimit": "2.8",
        "pValue": "0.03",
    }
    a.update(over)
    return a


def _run_on_zip(tmp_path, studies):
    """Write studies to a synthetic zip and run preseal_counts on it."""
    zpath = os.path.join(str(tmp_path), "syn.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as zf:
        for i, s in enumerate(studies):
            zf.writestr("NCT%08d.json" % i, json.dumps(s))
    out = os.path.join(str(tmp_path), "counts.json")
    old_zip, old_out, old_man = pc.ZIP_PATH, pc.OUT, pc.MANIFEST_PATH
    pc.ZIP_PATH, pc.OUT = zpath, out
    # point the manifest lookup at a non-existent path so source-acceptance
    # defaults to False unless a test supplies a manifest
    pc.MANIFEST_PATH = os.path.join(str(tmp_path), "no_manifest.json")
    try:
        rc = pc.main()
    finally:
        pc.ZIP_PATH, pc.OUT, pc.MANIFEST_PATH = old_zip, old_out, old_man
    return rc, json.load(open(out, encoding="utf-8"))


# ---------- C3: invalid/conflicting records must NOT enter M/L ----------
def test_C3_conflict_nct_excluded(tmp_path):
    st1 = _study("NCT00000001", analyses=[_good_analysis()])
    st2 = _study("NCT00000001", analyses=[_good_analysis(paramValue="9.9")])
    rc, res = _run_on_zip(tmp_path, [st1, st2])
    assert res["acquisition"]["duplicate_conflict"] == 1
    assert res["cohort_counts"]["M"] == 0
    assert res["cohort_counts"]["L"] == 0

def test_C3_bad_nct_excluded(tmp_path):
    st = _study("BADID", analyses=[_good_analysis()])
    rc, res = _run_on_zip(tmp_path, [st])
    assert res["acquisition"]["nct_bad_format"] == 1
    assert res["cohort_counts"]["M"] == 0

def test_C3_dup_group_defs_excluded(tmp_path):
    out = [{"type": "PRIMARY",
            "groups": [{"id": "G1"}, {"id": "G1"}],   # duplicate def
            "analyses": [_good_analysis()]}]
    st = _study("NCT00000002", outcomes=out)
    rc, res = _run_on_zip(tmp_path, [st])
    assert res["group_structure"]["outcomes_with_duplicate_group_defs"] == 1
    assert res["cohort_counts"]["M"] == 0

def test_C3_nonbool_tni_excluded(tmp_path):
    st = _study("NCT00000003", analyses=[_good_analysis(testedNonInferiority="yes")])
    rc, res = _run_on_zip(tmp_path, [st])
    assert res["fixed_labels"]["testedNonInferiority_presence"]["testedNonInferiority_nonstr"] == 1
    assert res["cohort_counts"]["M"] == 0
    assert res["gates"]["no_tni_schema_conflict"]["pass"] is False

def test_C3_conflict_excluded_from_sens4(tmp_path):
    st1 = _study("NCT00000004", analyses=[_good_analysis()])
    st2 = _study("NCT00000004", analyses=[_good_analysis(paramValue="9.9")])
    rc, res = _run_on_zip(tmp_path, [st1, st2])
    assert res["sensitivities_metadata"]["sens4_superiority_or_other_M_rows"] == 0


# ---------- H1: absent vs null separated; whitespace collapse ----------
def test_H1_absent_vs_null(tmp_path):
    a1 = _good_analysis()
    del a1["pValue"]                      # absent key
    a2 = _good_analysis(pValue=None)      # JSON null
    st = _study("NCT00000005", analyses=[a1])
    st2 = _study("NCT00000006", analyses=[a2])
    rc, res = _run_on_zip(tmp_path, [st, st2])
    fa = res["field_availability"]["pValue"]
    assert fa.get("absent", 0) >= 1
    assert fa.get("null", 0) >= 1

def test_H1_whitespace_collapse():
    assert pc.missing_state("Not  Available") == "unavailable"
    assert pc.missing_state("  n/a\t") == "unavailable"
    assert pc.field_state({}, "x") == "absent"
    assert pc.field_state({"x": None}, "x") == "null"


# ---------- H2: sponsor normalization keeps hyphens; L-cohort denominator ----------
def test_H2_sponsor_hyphen_preserved():
    assert pc.norm_sponsor("Bristol-Myers Squibb") == "bristol-myers squibb"
    assert pc.norm_sponsor("  A   B ") == "a b"

def test_H2_sponsor_missing_over_L(tmp_path):
    st1 = _study("NCT00000007", sponsor="Named Co")
    st2 = _study("NCT00000008", sponsor="")
    st2["protocolSection"]["sponsorCollaboratorsModule"]["leadSponsor"]["name"] = ""
    # give st2 a non-L analysis so it is outside the L cohort
    st2["resultsSection"]["outcomeMeasuresModule"]["outcomeMeasures"][0]["analyses"] = [
        _good_analysis(ciNumSides="ONE_SIDED")]
    rc, res = _run_on_zip(tmp_path, [st1, st2])
    sp = res["sponsor_structure"]
    # st2 is not in L, so missing-sponsor-in-L must be 0, not 1
    assert sp["ncts_with_missing_sponsor_in_L"] == 0


# ---------- H4: no NFKC in lex_state; ciPctValue via Decimal ----------
def test_H4_no_nfkc_in_lex():
    # superscript 2 must NOT be normalized to '102'
    assert pc.lex_state("paramValue", "10\u00b2") == "unsupported"

def test_H4_pct_decimal_exact():
    assert pc.pct_is_95("95") is True
    assert pc.pct_is_95("95.0") is True
    assert pc.pct_is_95("0.95") is False
    assert pc.pct_is_95("95.000000000000001") is False
    assert pc.pct_is_95("9_5") is False
    assert pc.pct_is_95(95) is False          # non-string = schema failure


# ---------- M1: grouped integer labelled integer, not decimal ----------
def test_M1_grouped_integer_flag():
    fl = pc.format_flags("1,234,567")
    assert "integer" in fl
    assert "decimal" not in fl
    assert "validated_grouping" in fl


# ---------- M2: nonInferiorityType checked before testedNonInferiority ----------
def test_M2_first_fail_is_noninferiority(tmp_path):
    a = _good_analysis(nonInferiorityType="NON_INFERIORITY_OR_EQUIVALENCE",
                       testedNonInferiority=True)
    st = _study("NCT00000009", analyses=[a])
    rc, res = _run_on_zip(tmp_path, [st])
    assert res["cohort_flow_first_fail"].get("noninferiority_not_superiority", 0) == 1
    assert res["cohort_flow_first_fail"].get("tested_noninferiority_true", 0) == 0


# ---------- M3: \\Z anchor rejects trailing newline ----------
def test_M3_anchor_is_Z_not_dollar():
    # outer trim is legal per SS5; the regex must still reject a token whose
    # inner content contains a newline (e.g. two tokens joined by \n). \Z
    # (not $) is what guarantees no trailing-newline bypass.
    assert pc.NUM_RE.match("1.5") is not None
    assert pc.NUM_RE.match("1.5\n") is None          # un-stripped raw input
    assert pc.NUM_RE.match("1.5\n0.4") is None       # embedded newline
    # and lex_state's strip only removes OUTER whitespace, not inner
    assert pc.lex_state("paramValue", "0.05\n0.04") == "unsupported"


# ---------- M4: param_unmapped split absent vs present ----------
def test_M4_param_absent_vs_unmapped(tmp_path):
    a1 = _good_analysis()
    del a1["paramType"]                    # absent
    a2 = _good_analysis(paramType="Median Difference")   # present, unmapped
    st = _study("NCT00000010", analyses=[a1])
    st2 = _study("NCT00000011", analyses=[a2])
    rc, res = _run_on_zip(tmp_path, [st, st2])
    fl = res["fixed_labels"]
    assert fl["param_unmapped_absent_key"] == 1
    assert fl["param_unmapped_present_text"] == 1


# ---------- C2: manifest hash chain + member hashes present ----------
def test_C2_manifest_member_hashes(tmp_path):
    """build_manifest_bulk writes member_hashes into SOURCE_MANIFEST."""
    import build_manifest_bulk as bm
    zpath = os.path.join(str(tmp_path), "syn.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("NCT00000001.json", json.dumps(_study()))
    # fake state
    state = {"done": True,
             "version_pre": {"apiVersion": "2.0.5", "dataTimestamp": "t"},
             "version_post": {"apiVersion": "2.0.5", "dataTimestamp": "t"},
             "version_stable": True,
             "zip_bytes": os.path.getsize(zpath)}
    old = (bm.ZIP_PATH, bm.STATE, bm.OUT)
    bm.ZIP_PATH = zpath
    bm.STATE = os.path.join(str(tmp_path), "state.json")
    bm.OUT = os.path.join(str(tmp_path), "SOURCE_MANIFEST.json")
    json.dump(state, open(bm.STATE, "w"))
    # stub network calls
    bm.get_version = lambda: {"apiVersion": "2.0.5", "dataTimestamp": "t"}
    bm.get_total_count = lambda: 1
    try:
        rc = bm.main()
    finally:
        bm.ZIP_PATH, bm.STATE, bm.OUT = old
    man = json.load(open(os.path.join(str(tmp_path), "SOURCE_MANIFEST.json"), encoding="utf-8"))
    assert rc == 0
    assert man["acceptance"]["all_pass"] is True
    assert len(man["source"]["member_hashes"]) == 1
    assert man["source"]["member_hashes"][0]["sha256"]
    assert man["manifest_sha256"]


# ---------- happy path: one clean record reaches L ----------
def test_happy_path_L(tmp_path):
    st = _study("NCT00000012", analyses=[_good_analysis()])
    rc, res = _run_on_zip(tmp_path, [st])
    assert res["cohort_counts"]["M"] == 1
    assert res["cohort_counts"]["L"] == 1
    assert res["cohort_counts"]["distinct_nct_in_L"] == 1


# ---------- memfix (2026-11-29): transport dedup over canonical digests ----------
# Two byte-different records for one NCT = conflict (whole NCT excluded);
# two byte-identical records = exact transport dup (collapsed, counted once).
def test_memfix_conflict_vs_exact_dup(tmp_path):
    a = _good_analysis()
    st_same = _study("NCT00000020", analyses=[a])
    st_dup  = _study("NCT00000020", analyses=[a])           # identical copy
    a_diff = _good_analysis(paramValue="7.7")
    st_c1   = _study("NCT00000021", analyses=[_good_analysis()])
    st_c2   = _study("NCT00000021", analyses=[a_diff])      # different content
    rc, res = _run_on_zip(tmp_path, [st_same, st_dup, st_c1, st_c2])
    acq = res["acquisition"]
    assert acq["duplicate_exact_collapsed"] == 1     # NCT00000020 collapsed
    assert acq["duplicate_conflict"] == 1            # NCT00000021 conflict
    # conflict NCT fully excluded; exact-dup NCT counted once -> M == 1
    assert res["cohort_counts"]["M"] == 1
    assert res["cohort_counts"]["distinct_nct_in_M"] == 1


# ---------- C2: source-acceptance gate wired from the frozen manifest ----------
def test_C2_source_acceptance_gate(tmp_path, monkeypatch):
    # manifest absent -> gate fails
    rc, res = _run_on_zip(tmp_path, [_study("NCT00000022")])
    assert res["gates"]["complete_source_acceptance"]["pass"] is False
    assert res["gates"]["all_pass"] is False
    assert res["source_manifest_sha256"] is None

    # supply a passing manifest -> gate passes and the field hash is quoted
    man = {"acceptance": {"all_pass": True}, "manifest_sha256": "f" * 64}
    mpath = os.path.join(str(tmp_path), "SOURCE_MANIFEST.json")
    json.dump(man, open(mpath, "w", encoding="utf-8"))
    monkeypatch.setattr(pc, "MANIFEST_PATH", mpath)
    zpath = os.path.join(str(tmp_path), "syn2.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("NCT00000022.json", json.dumps(_study("NCT00000022")))
    out = os.path.join(str(tmp_path), "counts2.json")
    monkeypatch.setattr(pc, "ZIP_PATH", zpath)
    monkeypatch.setattr(pc, "OUT", out)
    pc.main()
    res2 = json.load(open(out, encoding="utf-8"))
    assert res2["gates"]["complete_source_acceptance"]["pass"] is True
    assert res2["source_manifest_sha256"] == "f" * 64


# ---------- N1: per-stage accumulation (Section 4 order) ----------
# 6 PRIMARY analyses that stop at successive stages -> stage counts decay
# 6 (superiority) -> 5 (param) -> 4 (sided95) -> 3 (groups) -> 2 (method) -> M.
def test_N1_stage_decay(tmp_path):
    base = _good_analysis()
    analyses = [
        base,                                                        # reaches M
        _good_analysis(nonInferiorityType="NON_INFERIORITY"),        # fail stage0
        _good_analysis(paramType="Median Difference"),               # fail stage1
        _good_analysis(ciNumSides="ONE_SIDED"),                      # fail stage2
        _good_analysis(groupIds=["G1"]),                             # fail stage3
        _good_analysis(statisticalMethod="One-Sided Test"),          # fail stage4
    ]
    st = _study("NCT00000030", analyses=analyses)
    rc, res = _run_on_zip(tmp_path, [st])
    cc = res["cohort_counts"]
    assert cc["primary_analyses"] == 6
    assert cc["superiority_primary"] == 5   # all but the NON_INFERIORITY one
    assert cc["recognized_param"] == 4
    assert cc["two_sided_95"] == 3
    assert cc["two_valid_groups"] == 2
    assert cc["method_ok"] == 1
    assert cc["M"] == 1
    sn = res["stage_distinct_nct"]
    # the single NCT reaches every stage -> distinct-NCT == 1 at each stage
    for k in ("superiority", "param", "sided95", "groups", "method", "M"):
        assert sn[k] == 1
    # PRIMARY-denominator group validity: the bad-groupIds analysis is the
    # only invalid one of the 6 PRIMARY analyses
    assert res["group_structure"]["valid_two_group_analyses"] == 5
    assert (res["group_structure"]["valid_two_group_analyses"]
            + res["group_structure"]["invalid_group_analyses"]) == cc["primary_analyses"]


# ---------- N1: fixed-label table uses PRIMARY denominator ----------
def test_N1_alias_counts_primary_denominator(tmp_path):
    analyses = [
        _good_analysis(),                                  # mapped alias -> M
        _good_analysis(paramType="Odds Ratio (OR)",
                       nonInferiorityType="NON_INFERIORITY"),  # mapped, fails stage0
        _good_analysis(paramType="Median Difference"),     # present, unmapped
        _good_analysis(),                                  # mapped alias -> M
    ]
    del analyses[3]["paramType"]                           # absent key
    st = _study("NCT00000031", analyses=analyses)
    rc, res = _run_on_zip(tmp_path, [st])
    fl = res["fixed_labels"]
    # all 4 PRIMARY analyses accounted for: 2 aliases + 1 absent + 1 unmapped
    assert sum(fl["param_alias_counts"].values()) == 2
    assert fl["param_unmapped_absent_key"] == 1
    assert fl["param_unmapped_present_text"] == 1
    # family counts track the aliases, same PRIMARY denominator
    assert sum(fl["param_family_counts"].values()) == 2
    assert fl["param_family_counts"]["odds_ratio"] == 1


# ---------- N2: build_report actually cross-checks hashes ----------
def _write_manifest_counts(tmp_path, manifest_sha, file_sha, proto_sha, man_all=True):
    """Write a minimal SOURCE_MANIFEST + PRESEAL_COUNTS in tmp and wire paths."""
    import build_report as br
    man = {
        "acceptance": {"all_pass": man_all, "crc_all_ok": man_all},
        "source": {"unique_valid_nct": 1, "expected_totalCount": 1,
                   "n_members": 1, "zip_bytes": 1, "zip_sha256": "z"},
        "version_check": {"stable": man_all, "stable_at_reconcile": man_all,
                          "api_version_pre": "2.0.5", "api_version_post": "2.0.5",
                          "api_version_at_reconcile": "2.0.5",
                          "data_timestamp_pre": "t", "data_timestamp_post": "t",
                          "data_timestamp_at_reconcile": "t"},
    }
    if manifest_sha is not None:
        man["manifest_sha256"] = manifest_sha
    mdir = os.path.join(str(tmp_path), "data")
    os.makedirs(mdir, exist_ok=True)
    mpath = os.path.join(mdir, "SOURCE_MANIFEST.json")
    json.dump(man, open(mpath, "w", encoding="utf-8"))
    real_file_sha = __import__("hashlib").sha256(open(mpath, "rb").read()).hexdigest()
    cnt = {
        "script_sha256": "s" * 64,
        "source_manifest_sha256": manifest_sha,
        "source_manifest_file_sha256": file_sha if file_sha is not None else real_file_sha,
        "protocol_draft_sha256": proto_sha,
        "cohort_counts": {"M": 1, "L": 1, "distinct_nct_in_M": 1,
                          "distinct_nct_in_L": 1, "M_minus_L": 0,
                          "M_minus_L_over_M": 0.0, "analysis_objects_total": 1,
                          "primary_analyses": 1, "superiority_primary": 1,
                          "recognized_param": 1, "two_sided_95": 1,
                          "two_valid_groups": 1, "method_ok": 1},
        "cohort_flow_first_fail": {}, "cohort_flow_all_reasons": {},
        "stage_distinct_nct": {},
        "fixed_labels": {"param_family_counts": {}, "param_alias_counts": {},
                         "param_unmapped_absent_key": 0,
                         "param_unmapped_present_text": 0,
                         "hypothesis_enum_counts": {}, "ci_side_counts": {},
                         "ci_level_counts": {}, "method_filter_membership": {},
                         "testedNonInferiority_presence": {}},
        "group_structure": {"groupIds_length_counts": {},
                            "valid_two_group_analyses": 1,
                            "invalid_group_analyses": 0,
                            "outcomes_with_duplicate_group_defs": 0},
        "field_availability": {f: {} for f in
                               ("paramValue", "ciLowerLimit", "ciUpperLimit", "pValue")},
        "field_lexical": {f: {} for f in
                          ("paramValue", "ciLowerLimit", "ciUpperLimit", "pValue")},
        "format_only": {}, "pv_comparator_forms": {},
        "sensitivities_metadata": {"sens3_ttest_2sided_M_rows": 0,
                                   "sens3_ttest_2sided_M_ncts": 0,
                                   "sens3_ttest_2sided_L_rows": 0,
                                   "sens3_ttest_2sided_L_ncts": 0,
                                   "sens4_superiority_or_other_M_rows": 0,
                                   "sens4_superiority_or_other_M_ncts": 0,
                                   "sens4_superiority_or_other_L_rows": 0,
                                   "sens4_superiority_or_other_L_ncts": 0},
        "sponsor_structure": {"distinct_normalized_names": 0,
                              "ncts_with_missing_sponsor_in_L": 0,
                              "ncts_with_present_sponsor_in_L": 0,
                              "rows_with_present_sponsor_in_L": 0,
                              "top_cluster_max_rows": 0, "top_cluster_max_ncts": 0,
                              "name_row_distribution": {"min": 0, "median_rows": 0, "max": 0}},
        "gates": {"L_ge_5000": {"value": 1, "pass": True},
                  "complete_source_acceptance": {"value": True, "pass": True},
                  "all_pass": True},
    }
    cpath = os.path.join(mdir, "PRESEAL_COUNTS.json")
    json.dump(cnt, open(cpath, "w", encoding="utf-8"))
    return br, mdir, real_file_sha


def test_N2_hash_mismatch_blocks(tmp_path, monkeypatch):
    import build_report as br
    proto = os.path.join(str(tmp_path), "proto.md")
    open(proto, "w").write("x")
    br, mdir, real_file_sha = _write_manifest_counts(
        tmp_path, "a" * 64, None, "b" * 64)   # counts quotes wrong manifest hash
    monkeypatch.setattr(br, "DATA_DIR", mdir)
    monkeypatch.setattr(br, "R1_COUNTS", os.path.join(str(tmp_path), "no.json"))
    monkeypatch.setattr(br, "OUT_DIR", str(tmp_path))
    # patch the hard-coded protocol path inside main via sha256_file is not
    # trivial; instead we make proto mismatch on purpose and assert fail
    rc = br.main()
    rep = json.load(open(os.path.join(str(tmp_path), "STRUCTURE_REPORT.json"),
                         encoding="utf-8"))
    # manifest hash in counts ("aaaa...") != manifest field (also "aaaa...")?
    # both are "a"*64 so manifest_field passes, but protocol_draft mismatches
    assert rep["hash_checks"]["manifest_field_hash_matches"] is True
    assert rep["hash_checks"]["protocol_draft_hash_matches"] is False
    assert rep["all_gates_pass"] is False
    assert rc == 1


def test_N2_manifest_allpass_false_blocks(tmp_path, monkeypatch):
    import build_report as br
    br, mdir, real_file_sha = _write_manifest_counts(
        tmp_path, None, None, "b" * 64, man_all=False)
    monkeypatch.setattr(br, "DATA_DIR", mdir)
    monkeypatch.setattr(br, "R1_COUNTS", os.path.join(str(tmp_path), "no.json"))
    monkeypatch.setattr(br, "OUT_DIR", str(tmp_path))
    rc = br.main()
    rep = json.load(open(os.path.join(str(tmp_path), "STRUCTURE_REPORT.json"),
                         encoding="utf-8"))
    csa = rep["gates"]["complete_source_acceptance"]
    # report keeps the live manifest evidence and reports FAIL, not the
    # stale {"value": true, "pass": true} from the counts file
    assert csa["pass"] is False
    assert csa["verdict"] == "FAIL"
    assert csa["evidence"]["all_pass"] is False
    assert rep["all_gates_pass"] is False
    assert rc == 1
