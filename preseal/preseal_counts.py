# -*- coding: utf-8 -*-
"""
M39 pre-seal structural/lexical counts over the accepted bulk-ZIP source.

Implements ONLY the Section 9 whitelist:
- acquisition integrity (unique NCT count, duplicate/conflict counts, parse
  errors; member CRC + per-member SHA-256 live in the manifest)
- cohort flow after each categorical/presence filter -> M, L, NCTs in L/M,
  distinct-NCT count after every stage, all-reasons + first-fail counts
- fixed-label counts: 13 active aliases (per-alias + per-family), 8 hypothesis
  enums + missing/unknown/unlisted, CI sidedness / nominal-level categories,
  testedNonInferiority presence, fixed method-filter membership
- group structure: groupIds length/duplicate/unresolved counts,
  within-outcome duplicate group definitions
- per-field availability: absent/null/blank/unavailable/non-string/
  lexical-supported/lexical-unsupported (four numerical fields)
- format-only counts: leading-dot, scientific, validated grouping, integer,
  decimal, comparator forms (no magnitudes/cutoffs/signs)
- planned sensitivity subsets: t-test-2-sided subset (sens3) and
  superiority-or-other extension (sens4), metadata/lexical counts only
- sponsor structure: presence/missing, normalized-name counts,
  NCT-specific missing-key count, per-name row/NCT distribution + max cluster

Fixes vs R1 (see INDEPENDENT_REVIEW_R1.md):
- H1: field_state() separates absent vs JSON null; whitespace collapsed
- H2: norm_sponsor() preserves hyphens; sponsor_missing counted over L only
- H4: lex_state() has NO NFKC; ciPctValue uses decimal.Decimal, string only
- M1: format_flags() labels grouped integers as integer
- M2: stage order = nonInferiorityType BEFORE testedNonInferiority
- M3: regexes anchored with \\Z (full-string, no trailing-newline bypass)
- M4: param_unmapped split absent-key vs present-unmapped
- C3: bad-NCT / dup-conflict / dup-group-def / non-bool-tni records EXCLUDED
      from M/L/Sens4 (structural reason codes), not admitted; Sens4 pass
      re-applies NCT format + transport-dedup
- H3: per-stage distinct-NCT, all-reasons counts, per-alias counts, sens3 M
      rows/NCTs, sens4 M-NCTs, sponsor present-NCT/row counts

FORBIDDEN here: converting the four numerical strings to magnitudes,
rounding sets, endpoint/domain comparisons, p cutoffs, D/C/U, or any
sponsor/param/method x numerical-outcome cross. This script never prints
raw field values.

Input: bulk_r2/ctgov_studies_r2.json.zip members (one study JSON each)
Output: PRESEAL_COUNTS.json under bulk_r2/ (counts only).
"""
import json, os, re, sys, zipfile, unicodedata, datetime, hashlib, collections
from decimal import Decimal, InvalidOperation

DATA_DIR = os.environ.get("M39_DATA_DIR",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "bulk_r2"))
ZIP_PATH = os.environ.get("M39_ZIP",
    os.path.join(DATA_DIR, "ctgov_studies_r2.json.zip"))
OUT = os.path.join(DATA_DIR, os.environ.get("M39_OUT_NAME", "PRESEAL_COUNTS.json"))
MANIFEST_PATH = os.environ.get("M39_MANIFEST",
    os.path.join(DATA_DIR, "SOURCE_MANIFEST.json"))
PROTOCOL_PATH = os.environ.get("M39_PROTOCOL",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plan", "PREREG_v2_9fafa2875604.md"))

# ---- frozen lexical grammar (Section 5). \\Z anchors, not $.
_U = r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)"
_G = r"(?:[1-9][0-9]{0,2}(?:,[0-9]{3})+\.[0-9]+|[1-9][0-9]{0,2}(?:,[0-9]{3}){2,})"
NUM = r"[+-]?(?:" + _U + r"|" + _G + r")(?:[eE][+-]?[0-9]+)?"
PV  = r"(?:(?:[pP]\s*)?(?:<=|>=|=|<|>)\s*)?" + NUM
NUM_RE = re.compile(r"(?:" + NUM + r")\Z")
PV_RE  = re.compile(r"(?:" + PV + r")\Z")

UNAVAILABLE = {"na", "n/a", "not applicable", "not available",
               "not estimable", "not calculated", "ne", "-", "--"}

PARAM_DICT = {
    "mean difference (final values)": "mean_difference_final",
    "mean difference (net)": "mean_difference_net",
    "ls mean difference": "ls_mean_difference",
    "least squares mean difference": "ls_mean_difference",
    "lsm difference": "ls_mean_difference",
    "least square mean difference": "ls_mean_difference",
    "least squares (ls) mean difference": "ls_mean_difference",
    "difference in least squares means": "ls_mean_difference",
    "difference in ls means": "ls_mean_difference",
    "odds ratio (or)": "odds_ratio",
    "hazard ratio (hr)": "hazard_ratio",
    "risk ratio (rr)": "risk_ratio",
    "risk difference (rd)": "risk_difference",
}
FAMILIES = ["mean_difference_final", "mean_difference_net", "ls_mean_difference",
            "odds_ratio", "hazard_ratio", "risk_ratio", "risk_difference"]

HYP_ENUMS = ["SUPERIORITY", "NON_INFERIORITY", "EQUIVALENCE",
             "NON_INFERIORITY_OR_EQUIVALENCE", "NON_INFERIORITY_OR_EQUIVALENCE_LEGACY",
             "SUPERIORITY_OR_OTHER", "SUPERIORITY_OR_OTHER_LEGACY", "OTHER"]

ONESIDED_RE = re.compile(r"\b(?:one|1)\s+(?:sided|tailed)\b")
NUM_FIELDS = ["paramValue", "ciLowerLimit", "ciUpperLimit", "pValue"]
NCT_RE = re.compile(r"^NCT[0-9]{8}$")

# Section 4 stage order (after PRIMARY, which is handled in the main loop):
#   0 SUPERIORITY/Boolean-conflict -> 1 recognized parameter -> 2 TWO_SIDED/95
#   3 two valid groups -> 4 method present & not one-sided -> 5 four numerical
#   tokens present (=M) -> 6 lexical qualification (=L).
# An analysis is counted in every stage it passes; its FIRST failing reason
# (in stage_reasons order) marks the stage where it stops.
STAGE_ORDER = ["superiority", "param", "sided95", "groups", "method", "M", "L"]
_REASON_STAGE = {
    "noninferiority_not_superiority": 0,
    "tested_noninferiority_true": 0,
    "tested_noninferiority_nonbool_schema_conflict": 0,
    "param_absent": 1,
    "param_unmapped": 1,
    "ci_not_two_sided": 2,
    "ci_level_not_95": 2,
    "invalid_groups": 3,
    "method_missing": 4,
    "method_one_sided": 4,
    "numfield_missing_or_unavailable": 5,
    "lexical_unsupported": 6,
}

def _sha256_file(path):
    try:
        return hashlib.sha256(open(path, "rb").read()).hexdigest()
    except OSError:
        return None

def lexical_grammar_sha256():
    """SHA-256 over the frozen grammar + dictionary (validator hash)."""
    src = (NUM + "|" + PV + "|" + ",".join(sorted(UNAVAILABLE))
           + "|" + json.dumps(PARAM_DICT, sort_keys=True))
    return hashlib.sha256(src.encode("utf-8")).hexdigest()

def load_manifest_info(path=None):
    """Return (manifest_sha256_field, file_sha256, acceptance_all_pass) or None."""
    p = path or MANIFEST_PATH
    try:
        man = json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError):
        return None
    acc = man.get("acceptance") or {}
    return {
        "manifest_sha256": man.get("manifest_sha256"),
        "file_sha256": _sha256_file(p),
        "acceptance_all_pass": bool(acc.get("all_pass")),
    }

def norm_label(v):
    """Section 4 label normalization: NFKC + casefold + hyphen->space + ws."""
    if not isinstance(v, str):
        return None
    t = unicodedata.normalize("NFKC", v).casefold()
    t = re.sub(r"[-\u2010\u2011]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t

def norm_sponsor(v):
    """Section 7 sponsor normalization: NFKC + casefold + trim + ws collapse.
    Punctuation (incl. hyphens) is preserved."""
    if not isinstance(v, str):
        return None
    t = unicodedata.normalize("NFKC", v).casefold()
    t = re.sub(r"\s+", " ", t).strip()
    return t

def missing_state(v):
    """Section 5: null/non_string/blank/unavailable/present.
    'absent' is decided by field_state() before this is called."""
    if v is None:
        return "null"
    if not isinstance(v, str):
        return "non_string"
    t = re.sub(r"\s+", " ", v).strip()
    if t == "":
        return "blank"
    if t.casefold() in UNAVAILABLE:
        return "unavailable"
    return "present"

def field_state(obj, field):
    """One of absent/null/non_string/blank/unavailable/present."""
    if field not in obj:
        return "absent"
    return missing_state(obj.get(field))

def lex_state(field, v):
    """Grammar-level support check only; no NFKC, no magnitude conversion."""
    s = v.strip()
    s = s.replace("\u2264", "<=").replace("\u2265", ">=")
    if field == "pValue":
        return "supported" if PV_RE.match(s) else "unsupported"
    return "supported" if NUM_RE.match(s) else "unsupported"

def format_flags(s):
    """Format-only indicators; may overlap; no magnitude info."""
    f = set()
    t = s.lstrip("+-")
    if t.startswith("."):
        f.add("leading_dot")
    if "," in t:
        f.add("validated_grouping")
    if "e" in t.lower():
        f.add("scientific")
    if re.match(r"\A[+-]?(?:[0-9]+|[1-9][0-9]{0,2}(?:,[0-9]{3})+)(?:[eE][+-]?[0-9]+)?\Z", t):
        f.add("integer")
    if re.match(r"\A[+-]?(?:[0-9]+\.[0-9]*|\.[0-9]+|[1-9][0-9]{0,2}(?:,[0-9]{3})+\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z", t):
        f.add("decimal")
    return f

def pv_comparator(s):
    t = s.strip()
    m = re.match(r"(?:[pP]\s*)?(<=|>=|=|<|>)", t)
    return m.group(1) if m else "bare"

def pct_is_95(v):
    """ciPctValue must be the exact decimal 95, string form only.
    '0.95' is not rescaled; non-strings are schema/type failures. Only plain
    decimal/scientific spellings are accepted (Decimal() alone would silently
    accept digit separators like '9_5')."""
    if not isinstance(v, str):
        return False
    s = v.strip()
    if not re.match(r"\A[+-]?[0-9]+(?:\.[0-9]*)?(?:[eE][+-]?[0-9]+)?\Z", s):
        return False
    try:
        return Decimal(s) == Decimal(95)
    except (InvalidOperation, ValueError):
        return False

def iter_studies():
    """Yield (study_dict or None, member_name) for each ZIP member."""
    zf = zipfile.ZipFile(ZIP_PATH)
    for info in zf.infolist():
        if info.is_dir():
            continue
        raw = zf.read(info)
        try:
            yield json.loads(raw), info.filename
        except Exception:
            yield None, info.filename

def stage_reasons(a, gids, mode="primary"):
    """§4 filter chain on one analysis -> (passed, reasons, fam, mnorm, ms).
    All failing reason codes returned (non-short-circuit)."""
    reasons = []
    ni = a.get("nonInferiorityType")
    if mode == "primary":
        if ni != "SUPERIORITY":
            reasons.append("noninferiority_not_superiority")
    else:
        if ni not in ("SUPERIORITY", "SUPERIORITY_OR_OTHER", "SUPERIORITY_OR_OTHER_LEGACY"):
            reasons.append("noninferiority_not_in_soo_set")
    tni = a.get("testedNonInferiority")
    if tni is True:
        reasons.append("tested_noninferiority_true")
    elif tni is not None and not isinstance(tni, bool):
        reasons.append("tested_noninferiority_nonbool_schema_conflict")

    pnorm = norm_label(a.get("paramType"))
    fam = PARAM_DICT.get(pnorm)
    if fam is None:
        reasons.append("param_absent" if "paramType" not in a else "param_unmapped")

    if a.get("ciNumSides") != "TWO_SIDED":
        reasons.append("ci_not_two_sided")
    if not pct_is_95(a.get("ciPctValue")):
        reasons.append("ci_level_not_95")

    ag = a.get("groupIds")
    if not (isinstance(ag, list) and len(ag) == 2
            and all(isinstance(x, str) for x in ag)
            and len(set(ag)) == 2 and all(x in gids for x in ag)):
        reasons.append("invalid_groups")

    meth = a.get("statisticalMethod")
    mnorm = None
    if missing_state(meth) != "present":
        reasons.append("method_missing")
    else:
        mnorm = norm_label(meth)
        if ONESIDED_RE.search(mnorm):
            reasons.append("method_one_sided")

    ms = {f: field_state(a, f) for f in NUM_FIELDS}
    if any(ms[f] != "present" for f in NUM_FIELDS):
        reasons.append("numfield_missing_or_unavailable")

    return (len(reasons) == 0), reasons, fam, mnorm, ms

def main():
    counts = collections.Counter()
    nct_bytes = {}
    alias_counts = collections.Counter()
    family_counts = collections.Counter()
    hyp_counts = collections.Counter()
    side_counts = collections.Counter()
    level_counts = collections.Counter()
    method_filter = collections.Counter()
    field_avail = {f: collections.Counter() for f in NUM_FIELDS}
    field_lex = {f: collections.Counter() for f in NUM_FIELDS}
    fmt_counts = collections.Counter()
    cmp_counts = collections.Counter()
    group_len = collections.Counter()
    gid_stats = collections.Counter()
    ogroup_dup_n = 0
    flow = collections.Counter()
    all_reasons = collections.Counter()
    stage_ncts = collections.defaultdict(set)
    l_ncts = set()
    m_ncts = set()
    sens3 = {"M_rows": 0, "L_rows": 0, "M_ncts": set(), "L_ncts": set()}
    nct_sponsor_rows = collections.Counter()
    nct_sponsor_ncts = {}
    sponsor_present_nct_L = set()
    schema_key_presence = collections.Counter()
    studies_total = 0
    studies_with_results = 0
    parse_errors = 0
    dup_exact = 0
    dup_conflict = 0
    nct_bad_format = 0
    excluded_structural = collections.Counter()

    # Pre-pass: canonicalize every record to decide transport status per NCT.
    # status: 'ok' (seen once or identical dups), 'exact_dup' (extra copy),
    # 'conflict' (two different records for one NCT -> whole NCT excluded).
    nct_status = {}
    nct_canon_seen = {}
    for st, member_name in iter_studies():
        if st is None:
            parse_errors += 1
            continue
        nct0 = ((st.get("protocolSection") or {}).get("identificationModule") or {}).get("nctId")
        if not (isinstance(nct0, str) and NCT_RE.match(nct0)):
            nct_bad_format += 1
            continue
        # memfix 2026-11-29: keep only a SHA-256 digest of the canonical record (full strings exhausted RAM)
        canon0 = hashlib.sha256(json.dumps(st, sort_keys=True, ensure_ascii=False).encode("utf-8")).digest()
        if nct0 in nct_canon_seen:
            if nct_canon_seen[nct0] is None:
                continue
            if canon0 == nct_canon_seen[nct0]:
                nct_status[nct0] = "exact_dup_pending"   # extra identical copy
            else:
                nct_canon_seen[nct0] = None
                nct_status[nct0] = "conflict"
                dup_conflict += 1
        else:
            nct_canon_seen[nct0] = canon0
            nct_status[nct0] = "ok"
    # recount exact dups (records beyond the first for ok NCTs)
    _seen_once = set()
    for st, member_name in iter_studies():
        if st is None:
            continue
        nct0 = ((st.get("protocolSection") or {}).get("identificationModule") or {}).get("nctId")
        if not (isinstance(nct0, str) and NCT_RE.match(nct0)):
            continue
        if nct_status.get(nct0) == "conflict":
            continue
        if nct0 in _seen_once:
            dup_exact += 1
        else:
            _seen_once.add(nct0)

    for st, member_name in iter_studies():
        if st is None:
            continue
        studies_total += 1
        ps = st.get("protocolSection") or {}
        nct = (ps.get("identificationModule") or {}).get("nctId")
        if not (isinstance(nct, str) and NCT_RE.match(nct)):
            excluded_structural["bad_nct_format"] += 1
            continue
        if nct_status.get(nct) == "conflict":
            excluded_structural["dup_conflict"] += 1
            continue
        if nct in nct_bytes:
            continue                    # exact transport dup already counted
        nct_bytes[nct] = True              # memfix: membership only; content not needed

        rs = st.get("resultsSection") or {}
        oms = (rs.get("outcomeMeasuresModule") or {}).get("outcomeMeasures") or []
        if oms:
            studies_with_results += 1

        sp = (((ps.get("sponsorCollaboratorsModule") or {}).get("leadSponsor") or {}).get("name"))
        snorm = norm_sponsor(sp) if missing_state(sp) == "present" else None

        for o in oms:
            counts["outcome_measures_total"] += 1
            gids = [g.get("id") for g in (o.get("groups") or []) if isinstance(g, dict)]
            if len(gids) != len(set(gids)):
                ogroup_dup_n += 1
                excluded_structural["outcome_dup_group_defs"] += 1
                continue
            otype = o.get("type")
            for a in o.get("analyses") or []:
                counts["analysis_objects_total"] += 1
                stage_ncts["has_analysis"].add(nct)
                if otype != "PRIMARY":
                    flow["not_primary"] += 1
                    all_reasons["not_primary"] += 1
                    continue
                counts["primary_analyses"] += 1
                stage_ncts["primary"].add(nct)

                ni = a.get("nonInferiorityType")
                ni_key = ni if isinstance(ni, str) else ("__MISSING__" if ni is None else "__NONSTRING__")
                hyp_counts[ni_key if ni_key in HYP_ENUMS or ni_key.startswith("__") else "__UNLISTED__"] += 1
                tni = a.get("testedNonInferiority")
                if isinstance(tni, bool):
                    schema_key_presence["testedNonInferiority_bool"] += 1
                elif tni is None:
                    schema_key_presence["testedNonInferiority_absent"] += 1
                else:
                    schema_key_presence["testedNonInferiority_nonstr"] += 1

                side = a.get("ciNumSides")
                side_counts[side if isinstance(side, str) else "__MISSING__"] += 1
                level_counts["pct95" if pct_is_95(a.get("ciPctValue"))
                              else ("absent" if a.get("ciPctValue") is None else "other")] += 1
                ag = a.get("groupIds")
                group_len[str(len(ag) if isinstance(ag, list) else -1)] += 1
                # valid_two_group_analyses counts every PRIMARY analysis whose
                # groupIds are legal (PRIMARY denominator, per §4 group rule);
                # cohort_counts.two_valid_groups counts objects that survived to
                # that stage (a strict subset).
                if (isinstance(ag, list) and len(ag) == 2
                        and all(isinstance(x, str) for x in ag)
                        and len(set(ag)) == 2 and all(x in gids for x in ag)):
                    gid_stats["group_valid"] += 1
                meth = a.get("statisticalMethod")
                if missing_state(meth) == "present":
                    method_filter["one_sided_match" if ONESIDED_RE.search(norm_label(meth)) else "no_match"] += 1
                else:
                    method_filter["missing"] += 1

                # Fixed-label table uses the PRIMARY denominator uniformly:
                # every PRIMARY analysis is exactly one of mapped-alias /
                # param_absent / param_unmapped. (unmapped counters themselves
                # are added inside stage_reasons' all_reasons below.)
                _pnorm = norm_label(a.get("paramType"))
                if _pnorm in PARAM_DICT:
                    alias_counts[_pnorm] += 1
                    family_counts[PARAM_DICT[_pnorm]] += 1

                passed, reasons, fam, mnorm, ms = stage_reasons(a, gids, "primary")
                for f in NUM_FIELDS:
                    field_avail[f][ms[f]] += 1
                if not passed:
                    for r in reasons:
                        all_reasons[r] += 1
                    flow[reasons[0]] += 1
                    # counted in every stage it passed (0..first_fail-1)
                    first_fail = min(_REASON_STAGE[r] for r in reasons)
                    _stages_passed = first_fail
                else:
                    _stages_passed = 6   # reached M (stage 5) -> lexical checked below

                # ---- per-stage accumulation (Section 4 order) ----
                if _stages_passed >= 1:
                    counts["superiority_primary"] += 1
                    stage_ncts["superiority"].add(nct)
                if _stages_passed >= 2:
                    counts["recognized_param"] += 1
                    stage_ncts["param"].add(nct)
                if _stages_passed >= 3:
                    counts["two_sided_95"] += 1
                    stage_ncts["sided95"].add(nct)
                if _stages_passed >= 4:
                    counts["two_valid_groups"] += 1
                    stage_ncts["groups"].add(nct)
                if _stages_passed >= 5:
                    counts["method_ok"] += 1
                    stage_ncts["method"].add(nct)

                if not passed:
                    continue

                counts["M_objects"] += 1
                m_ncts.add(nct)
                stage_ncts["M"].add(nct)
                if mnorm == "t test, 2 sided" and fam in ("mean_difference_final", "mean_difference_net"):
                    sens3["M_rows"] += 1
                    sens3["M_ncts"].add(nct)

                lex_ok = True
                for f in NUM_FIELDS:
                    ls = lex_state(f, a.get(f))
                    field_lex[f][ls] += 1
                    if ls != "supported":
                        lex_ok = False
                if not lex_ok:
                    flow["lexical_unsupported"] += 1
                    all_reasons["lexical_unsupported"] += 1
                    continue
                counts["L_objects"] += 1
                l_ncts.add(nct)
                stage_ncts["L"].add(nct)

                for f in ("paramValue", "ciLowerLimit", "ciUpperLimit"):
                    for fl in format_flags(a.get(f).strip()):
                        fmt_counts[fl] += 1
                ps_ = a.get("pValue").strip().replace("\u2264", "<=").replace("\u2265", ">=")
                cmp_counts[pv_comparator(ps_)] += 1
                for fl in format_flags(re.sub(r"(?:[pP]\s*)?(?:<=|>=|=|<|>)\s*", "", ps_, count=1)):
                    fmt_counts["pv_" + fl] += 1

                if snorm is not None:
                    nct_sponsor_rows[snorm] += 1
                    nct_sponsor_ncts.setdefault(snorm, set()).add(nct)
                    sponsor_present_nct_L.add(nct)
                if mnorm == "t test, 2 sided" and fam in ("mean_difference_final", "mean_difference_net"):
                    sens3["L_rows"] += 1
                    sens3["L_ncts"].add(nct)

    # ---- Sensitivity 4: superiority-or-other extension, full re-pass with
    # NCT format + transport-dedup + structural exclusion applied.
    sens4 = {"M_rows": 0, "L_rows": 0, "M_ncts": set(), "L_ncts": set()}
    nct_seen2 = {}
    for st, member_name in iter_studies():
        if st is None:
            continue
        ps = st.get("protocolSection") or {}
        nct = (ps.get("identificationModule") or {}).get("nctId")
        if not (isinstance(nct, str) and NCT_RE.match(nct)):
            continue
        if nct_status.get(nct) == "conflict":
            continue
        if nct in nct_seen2:
            continue                    # exact transport dup already counted
        nct_seen2[nct] = True
        rs = st.get("resultsSection") or {}
        for o in (rs.get("outcomeMeasuresModule") or {}).get("outcomeMeasures") or []:
            gids = [g.get("id") for g in (o.get("groups") or []) if isinstance(g, dict)]
            if len(gids) != len(set(gids)) or o.get("type") != "PRIMARY":
                continue
            for a in o.get("analyses") or []:
                passed, reasons, fam, mnorm, ms = stage_reasons(a, gids, "soo")
                if not passed:
                    continue
                sens4["M_rows"] += 1
                sens4["M_ncts"].add(nct)
                if all(lex_state(f, a.get(f)) == "supported" for f in NUM_FIELDS):
                    sens4["L_rows"] += 1
                    sens4["L_ncts"].add(nct)

    sponsor_missing_nct_L = len(l_ncts - sponsor_present_nct_L)
    vals = sorted(nct_sponsor_rows.values())
    sponsor_summary = {
        "distinct_normalized_names": len(nct_sponsor_rows),
        "ncts_with_missing_sponsor_in_L": sponsor_missing_nct_L,
        "ncts_with_present_sponsor_in_L": len(sponsor_present_nct_L),
        "rows_with_present_sponsor_in_L": sum(nct_sponsor_rows.values()),
        "top_cluster_max_rows": max(nct_sponsor_rows.values()) if nct_sponsor_rows else 0,
        "top_cluster_max_ncts": max((len(s) for s in nct_sponsor_ncts.values()), default=0),
        "name_row_distribution": {"min": vals[0] if vals else 0,
                                  "median_rows": vals[len(vals)//2] if vals else 0,
                                  "max": vals[-1] if vals else 0},
    }

    M = counts["M_objects"]
    L = counts["L_objects"]
    script_sha = hashlib.sha256(open(os.path.abspath(__file__), "rb").read()).hexdigest()

    # Section 9 mandatory hash items: frozen manifest hash, protocol hash,
    # lexical-grammar/validator hash. The manifest is read (never written) so
    # the counts are anchored to the already-frozen SOURCE_MANIFEST.json.
    minfo = load_manifest_info() or {}
    manifest_hash = minfo.get("manifest_sha256")
    manifest_file_sha = minfo.get("file_sha256")
    source_acceptance_pass = minfo.get("acceptance_all_pass", False)

    out = {
        "generated_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "script_sha256": script_sha,
        "source_manifest_sha256": manifest_hash,
        "source_manifest_file_sha256": manifest_file_sha,
        "protocol_draft_sha256": _sha256_file(PROTOCOL_PATH),
        "lexical_grammar_sha256": lexical_grammar_sha256(),
        "acquisition": {
            "zip_file": ZIP_PATH,
            "studies_total": studies_total,
            "studies_with_results": studies_with_results,
            "unique_valid_nct": sum(1 for k,v in nct_status.items() if v != "conflict"),
            "nct_bad_format": nct_bad_format,
            "member_parse_errors": parse_errors,
            "duplicate_exact_collapsed": dup_exact,
            "duplicate_conflict": dup_conflict,
            "excluded_structural": dict(excluded_structural),
        },
        "cohort_flow_first_fail": dict(flow),
        "cohort_flow_all_reasons": dict(all_reasons),
        "stage_distinct_nct": {k: len(v) for k, v in stage_ncts.items()},
        "cohort_counts": {
            "analysis_objects_total": counts["analysis_objects_total"],
            "primary_analyses": counts["primary_analyses"],
            "superiority_primary": counts["superiority_primary"],
            "recognized_param": counts["recognized_param"],
            "two_sided_95": counts["two_sided_95"],
            "two_valid_groups": counts["two_valid_groups"],
            "method_ok": counts["method_ok"],
            "M": M, "L": L,
            "distinct_nct_in_M": len(m_ncts),
            "distinct_nct_in_L": len(l_ncts),
            "M_minus_L": M - L,
            "M_minus_L_over_M": (M - L) / M if M else None,
        },
        "fixed_labels": {
            "param_family_counts": dict(family_counts),
            "param_alias_counts": dict(alias_counts),
            "param_unmapped_absent_key": all_reasons.get("param_absent", 0),
            "param_unmapped_present_text": all_reasons.get("param_unmapped", 0),
            "hypothesis_enum_counts": dict(hyp_counts),
            "ci_side_counts": dict(side_counts),
            "ci_level_counts": dict(level_counts),
            "method_filter_membership": dict(method_filter),
            "testedNonInferiority_presence": dict(schema_key_presence),
        },
        "group_structure": {
            "groupIds_length_counts": dict(group_len),
            "valid_two_group_analyses": gid_stats["group_valid"],
            "invalid_group_analyses": all_reasons.get("invalid_groups", 0),
            "outcomes_with_duplicate_group_defs": ogroup_dup_n,
        },
        "field_availability": {f: dict(c) for f, c in field_avail.items()},
        "field_lexical": {f: dict(c) for f, c in field_lex.items()},
        "format_only": dict(fmt_counts),
        "pv_comparator_forms": dict(cmp_counts),
        "sensitivities_metadata": {
            "sens3_ttest_2sided_M_rows": sens3["M_rows"],
            "sens3_ttest_2sided_M_ncts": len(sens3["M_ncts"]),
            "sens3_ttest_2sided_L_rows": sens3["L_rows"],
            "sens3_ttest_2sided_L_ncts": len(sens3["L_ncts"]),
            "sens4_superiority_or_other_M_rows": sens4["M_rows"],
            "sens4_superiority_or_other_M_ncts": len(sens4["M_ncts"]),
            "sens4_superiority_or_other_L_rows": sens4["L_rows"],
            "sens4_superiority_or_other_L_ncts": len(sens4["L_ncts"]),
        },
        "sponsor_structure": sponsor_summary,
        "gates": {},
    }

    g = out["cohort_counts"]
    out["gates"] = {
        "complete_source_acceptance": {"value": source_acceptance_pass,
                                       "pass": source_acceptance_pass is True},
        "L_ge_5000": {"value": g["L"], "pass": g["L"] >= 5000},
        "nct_in_L_ge_1000": {"value": g["distinct_nct_in_L"], "pass": g["distinct_nct_in_L"] >= 1000},
        "M_minus_L_over_M_le_020": {"value": g["M_minus_L_over_M"],
                                    "pass": (g["M_minus_L_over_M"] is not None and g["M_minus_L_over_M"] <= 0.20)},
        "M_nonzero": {"value": g["M"], "pass": g["M"] > 0},
        "no_duplicate_conflict": {"value": dup_conflict, "pass": dup_conflict == 0},
        "no_parse_errors": {"value": parse_errors, "pass": parse_errors == 0},
        "no_bad_nct": {"value": nct_bad_format, "pass": nct_bad_format == 0},
        "no_dup_group_defs": {"value": ogroup_dup_n, "pass": ogroup_dup_n == 0},
        "no_tni_schema_conflict": {"value": schema_key_presence.get("testedNonInferiority_nonstr", 0),
                                   "pass": schema_key_presence.get("testedNonInferiority_nonstr", 0) == 0},
        "no_numfield_nonstring": {"value": sum(av.get("non_string", 0) for av in field_avail.values()),
                                    "pass": sum(av.get("non_string", 0) for av in field_avail.values()) == 0},
    }
    out["gates"]["all_pass"] = all(v["pass"] for k, v in out["gates"].items())

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    print(json.dumps({"done": True, "L": L, "M": M, "nct_L": len(l_ncts),
                      "gates": {k: (v["pass"] if isinstance(v, dict) else v) for k, v in out["gates"].items()}}))
    return 0 if out["gates"]["all_pass"] else 1

if __name__ == "__main__":
    sys.exit(main())

