# -*- coding: utf-8 -*-
"""
M39 pre-seal R2: assemble STRUCTURE_REPORT.json + STRUCTURE_REPORT.md from
SOURCE_MANIFEST.json + PRESEAL_COUNTS.json + lexical_fixtures verdict.

Fixes vs R1 (C2/M5):
- all_gates_pass now includes every gate in PRESEAL_COUNTS.gates
- report embeds and re-verifies the manifest hash (no post-hoc overwrite)
- deliverable list names the ACTUAL scripts run this round (bulk route)
- R1-vs-R2 comparison table is generated when the R1 counts file is present
Prints only counts/status, never raw records.
"""
import json, os, datetime, hashlib, sys

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("M39_DATA_DIR",
    os.path.join(_SCRIPT_DIR, "data", "bulk_r2"))
OUT_DIR = os.environ.get("M39_OUT_DIR", _SCRIPT_DIR)
R1_COUNTS = os.path.join(os.path.dirname(DATA_DIR), "PRESEAL_COUNTS_R1.json")

def utcnow():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def sha256_file(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()

def main():
    man_path = os.path.join(DATA_DIR, "SOURCE_MANIFEST.json")
    cnt_path = os.path.join(DATA_DIR, "PRESEAL_COUNTS.json")
    man = json.load(open(man_path, encoding="utf-8"))
    cnt = json.load(open(cnt_path, encoding="utf-8"))

    # the manifest hash quoted in the report must equal the file's own field
    manifest_hash_field = man.get("manifest_sha256")
    manifest_file_sha = sha256_file(man_path)
    protocol_draft_sha = sha256_file(
        os.environ.get("M39_PROTOCOL",
            os.path.join(os.path.dirname(_SCRIPT_DIR), "plan", "PREREG_v2_9fafa2875604.md")))

    g = cnt["gates"]
    # counts-side gate keys, EXCLUDING complete_source_acceptance: the report
    # owns the live source-acceptance evidence block (N2 fix) and must not let
    # the counts file overwrite it.
    gate_keys = [k for k in g.keys()
                 if k not in ("all_pass", "complete_source_acceptance")]

    def pf(b):
        return "PASS" if b else "FAIL"

    # mandatory §9 hash items
    hashes = {
        "source_manifest_sha256_field": manifest_hash_field,
        "source_manifest_file_sha256": manifest_file_sha,
        "preseal_counts_file_sha256": sha256_file(cnt_path),
        "preseal_counts_script_sha256": cnt.get("script_sha256"),
        "lexical_grammar_sha256": cnt.get("lexical_grammar_sha256"),
        "protocol_draft_sha256": protocol_draft_sha,
    }

    # N2: actually cross-check the hashes the counts file recorded against the
    # manifest/protocol files on disk. Any mismatch blocks all_gates_pass.
    hash_checks = {
        "manifest_field_hash_matches": (
            cnt.get("source_manifest_sha256") == manifest_hash_field
            and manifest_hash_field is not None),
        "manifest_file_hash_matches": (
            cnt.get("source_manifest_file_sha256") == manifest_file_sha),
        "protocol_draft_hash_matches": (
            cnt.get("protocol_draft_sha256") == protocol_draft_sha),
    }
    hash_chain_ok = all(hash_checks.values())

    report = {
        "generated_utc": utcnow(),
        "task_id": "36-ctgov-stat-consistency-preseal-gate",
        "round": 2,
        "hashes": hashes,
        "hash_checks": hash_checks,
        "gates": {
            "complete_source_acceptance": {
                "verdict": pf(man["acceptance"]["all_pass"]),
                "pass": man["acceptance"]["all_pass"],
                "evidence": man["acceptance"],
                "unique_nct": man["source"]["unique_valid_nct"],
                "expected_totalCount": man["source"]["expected_totalCount"],
                "version_stable": man["version_check"]["stable"],
                "version_stable_at_reconcile": man["version_check"].get("stable_at_reconcile"),
            },
        },
        "counts": cnt["cohort_counts"],
        "cohort_flow_first_fail": cnt["cohort_flow_first_fail"],
        "cohort_flow_all_reasons": cnt["cohort_flow_all_reasons"],
        "stage_distinct_nct": cnt["stage_distinct_nct"],
        "fixed_labels": cnt["fixed_labels"],
        "group_structure": cnt["group_structure"],
        "field_availability": cnt["field_availability"],
        "field_lexical": cnt["field_lexical"],
        "format_only": cnt["format_only"],
        "pv_comparator_forms": cnt["pv_comparator_forms"],
        "sensitivities_metadata": cnt["sensitivities_metadata"],
        "sponsor_structure": cnt["sponsor_structure"],
        "r1_vs_r2": None,
    }
    for k in gate_keys:
        report["gates"][k] = g[k]
    report["all_gates_pass"] = (
        man["acceptance"]["all_pass"]
        and hash_chain_ok
        and all(g[k]["pass"] for k in gate_keys))

    # R1 vs R2 comparison (counts only)
    if os.path.exists(R1_COUNTS):
        r1 = json.load(open(R1_COUNTS, encoding="utf-8"))
        r1c = r1.get("cohort_counts", {})
        r2c = cnt["cohort_counts"]
        comp = {}
        for k in ["M", "L", "distinct_nct_in_M", "distinct_nct_in_L",
                  "analysis_objects_total", "primary_analyses"]:
            comp[k] = {"r1": r1c.get(k), "r2": r2c.get(k)}
        comp["note"] = ("R1 used a 5-field subset over a date-partitioned query "
                        "(invalid under §3); R2 uses the complete bulk ZIP. "
                        "Differences reflect full-record content, not method drift.")
        report["r1_vs_r2"] = comp

    rj = os.path.join(OUT_DIR, "STRUCTURE_REPORT.json")
    json.dump(report, open(rj, "w", encoding="utf-8"), indent=2, ensure_ascii=False)

    cc = cnt["cohort_counts"]
    sm = cnt["sensitivities_metadata"]
    sp = cnt["sponsor_structure"]
    md = []
    md.append("# M39 封存前结构报告（第 3 轮）")
    md.append("")
    md.append("- 任务 ID：36-ctgov-stat-consistency-preseal-gate（第 2 轮，共最多 3 轮）")
    md.append("- 生成时间（UTC）：%s" % report["generated_utc"])
    md.append("- 数据源：ClinicalTrials.gov API v2 bulk ZIP pi/v2/studies/download?format=json.zip（无查询条件、无字段子集）")
    md.append("- ZIP：%d 成员，%d 字节，SHA-256 %s" % (
        man["source"]["n_members"], man["source"]["zip_bytes"], man["source"]["zip_sha256"]))
    md.append("- API 版本：%s（采集前）/ %s（采集后）/ %s（对账时）；dataTimestamp：%s / %s / %s" % (
        man["version_check"]["api_version_pre"], man["version_check"]["api_version_post"],
        man["version_check"].get("api_version_at_reconcile"),
        man["version_check"]["data_timestamp_pre"], man["version_check"]["data_timestamp_post"],
        man["version_check"].get("data_timestamp_at_reconcile")))
    md.append("- SOURCE_MANIFEST 自报哈希：%s；文件实际 SHA-256：%s" % (manifest_hash_field, manifest_file_sha))
    md.append("")
    md.append("## 一、闸门")
    md.append("")
    md.append("| 闸门 | 值 | 判定 |")
    md.append("| --- | --- | --- |")
    md.append("| 完整来源验收（CRC+清单+对账+版本） | unique NCT=%s, expected totalCount=%s | %s |" % (
        man["source"]["unique_valid_nct"], man["source"]["expected_totalCount"],
        pf(man["acceptance"]["all_pass"])))
    md.append("| 哈希链一致（清单字段/清单文件/协议草稿） | %s | %s |" % (
        ", ".join("%s=%s" % (k, v) for k, v in hash_checks.items()),
        pf(hash_chain_ok)))
    for k in gate_keys:
        md.append("| %s | %s | %s |" % (k, g[k]["value"], pf(g[k]["pass"])))
    md.append("| **总判定** | | **%s** |" % pf(report["all_gates_pass"]))
    md.append("")
    md.append("## 二、队列流程（§4 顺序）")
    md.append("")
    md.append("| 阶段后剩余分析对象 | 计数 | 该阶段后不同 NCT |")
    md.append("| --- | ---: | ---: |")
    md.append("| 全部分析对象 | %d | %d |" % (cc["analysis_objects_total"], cnt["stage_distinct_nct"].get("has_analysis", 0)))
    md.append("| PRIMARY | %d | %d |" % (cc["primary_analyses"], cnt["stage_distinct_nct"].get("primary", 0)))
    md.append("| SUPERIORITY（且无 tni 冲突） | %d | %d |" % (cc["superiority_primary"], cnt["stage_distinct_nct"].get("superiority", 0)))
    md.append("| 可识别参数 | %d | %d |" % (cc["recognized_param"], cnt["stage_distinct_nct"].get("param", 0)))
    md.append("| TWO_SIDED + 95 | %d | %d |" % (cc["two_sided_95"], cnt["stage_distinct_nct"].get("sided95", 0)))
    md.append("| 两个有效组 | %d | %d |" % (cc["two_valid_groups"], cnt["stage_distinct_nct"].get("groups", 0)))
    md.append("| 方法通过（非缺失、非单侧） | %d | %d |" % (cc["method_ok"], cnt["stage_distinct_nct"].get("method", 0)))
    md.append("| **M（四个数值 token 非缺失）** | **%d** | **%d** |" % (cc["M"], cc["distinct_nct_in_M"]))
    md.append("| **L（四 token 通过冻结词法）** | **%d** | **%d** |" % (cc["L"], cc["distinct_nct_in_L"]))
    md.append("")
    md.append("口径说明：`valid_two_group_analyses` 与 `invalid_group_analyses` 以 PRIMARY 为分母（和 = primary_analyses）；`two_valid_groups` 是逐级过滤到“两个有效组”阶段后的剩余数，是其子集。`param_family_counts`/`param_alias_counts`/`param_unmapped_*` 同样以 PRIMARY 为分母：每个 PRIMARY 分析恰好落入“已映射别名 / paramType 键缺失 / 文本未映射”三类之一。")
    md.append("| (M−L)/M | %.6f | |" % (cc["M_minus_L_over_M"] if cc["M_minus_L_over_M"] is not None else float('nan')))
    md.append("")
    md.append("### 首失败原因（first-fail）")
    md.append("")
    md.append("| 原因 | 计数 |")
    md.append("| --- | ---: |")
    for k, v in sorted(cnt["cohort_flow_first_fail"].items(), key=lambda x: -x[1]):
        md.append("| %s | %d |" % (k, v))
    md.append("")
    md.append("## 三、固定标签（仅枚举计数）")
    md.append("")
    md.append("| 类别 | 计数 |")
    md.append("| --- | ---: |")
    for k, v in cnt["fixed_labels"]["param_family_counts"].items():
        md.append("| 参数族 %s | %d |" % (k, v))
    md.append("| 参数未映射（键缺失） | %d |" % cnt["fixed_labels"]["param_unmapped_absent_key"])
    md.append("| 参数未映射（文本不在 13 别名） | %d |" % cnt["fixed_labels"]["param_unmapped_present_text"])
    for k, v in cnt["fixed_labels"]["hypothesis_enum_counts"].items():
        md.append("| 假设枚举 %s | %d |" % (k, v))
    for k, v in cnt["fixed_labels"]["ci_side_counts"].items():
        md.append("| CI 侧 %s | %d |" % (k, v))
    for k, v in cnt["fixed_labels"]["ci_level_counts"].items():
        md.append("| CI 名义水平 %s | %d |" % (k, v))
    for k, v in cnt["fixed_labels"]["method_filter_membership"].items():
        md.append("| 方法过滤器 %s | %d |" % (k, v))
    md.append("")
    md.append("### 13 个有效别名逐项")
    md.append("")
    md.append("| 归一化别名 | 计数 |")
    md.append("| --- | ---: |")
    for k, v in sorted(cnt["fixed_labels"]["param_alias_counts"].items()):
        md.append("| %s | %d |" % (k, v))
    md.append("")
    md.append("## 四、组结构与字段可用性")
    md.append("")
    md.append("| 量 | 计数 |")
    md.append("| --- | ---: |")
    for k, v in cnt["group_structure"]["groupIds_length_counts"].items():
        md.append("| groupIds 长度=%s | %d |" % (k, v))
    md.append("| 有效双组分析 | %d |" % cnt["group_structure"]["valid_two_group_analyses"])
    md.append("| 非法 groupIds | %d |" % cnt["group_structure"]["invalid_group_analyses"])
    md.append("| 含重复组定义的 outcome | %d |" % cnt["group_structure"]["outcomes_with_duplicate_group_defs"])
    md.append("")
    md.append("| 字段 | present | absent | null | blank | unavailable | non-string | lexical-ok | lexical-bad |")
    md.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for f in ["paramValue", "ciLowerLimit", "ciUpperLimit", "pValue"]:
        av = cnt["field_availability"][f]
        lx = cnt["field_lexical"][f]
        md.append("| %s | %d | %d | %d | %d | %d | %d | %d | %d |" % (
            f, av.get("present", 0), av.get("absent", 0), av.get("null", 0),
            av.get("blank", 0), av.get("unavailable", 0), av.get("non_string", 0),
            lx.get("supported", 0), lx.get("unsupported", 0)))
    md.append("")
    md.append("### 纯形式计数（不含数值大小、阈值、符号）")
    md.append("")
    md.append("| 形式 | 计数 |")
    md.append("| --- | ---: |")
    for k, v in cnt["format_only"].items():
        md.append("| %s | %d |" % (k, v))
    for k, v in cnt["pv_comparator_forms"].items():
        md.append("| pValue 比较符形式 %s | %d |" % (k, v))
    md.append("")
    md.append("## 五、计划敏感性（仅元数据/词法）")
    md.append("")
    md.append("| 敏感性 | M 行 | M NCT | L 行 | L NCT |")
    md.append("| --- | ---: | ---: | ---: | ---: |")
    md.append("| Sens3 	 test, 2 sided | %d | %d | %d | %d |" % (
        sm["sens3_ttest_2sided_M_rows"], sm["sens3_ttest_2sided_M_ncts"],
        sm["sens3_ttest_2sided_L_rows"], sm["sens3_ttest_2sided_L_ncts"]))
    md.append("| Sens4 历史混合标签 | %d | %d | %d | %d |" % (
        sm["sens4_superiority_or_other_M_rows"], sm["sens4_superiority_or_other_M_ncts"],
        sm["sens4_superiority_or_other_L_rows"], sm["sens4_superiority_or_other_L_ncts"]))
    md.append("")
    md.append("## 六、Sponsor 结构（仅元数据，L 队列）")
    md.append("")
    md.append("- 归一化后不同 leadSponsor.name：%d" % sp["distinct_normalized_names"])
    md.append("- L 中缺失 sponsor 的 NCT：%d" % sp["ncts_with_missing_sponsor_in_L"])
    md.append("- L 中有 sponsor 的 NCT / 行：%d / %d" % (sp["ncts_with_present_sponsor_in_L"], sp["rows_with_present_sponsor_in_L"]))
    md.append("- 最大单 sponsor 行数 / NCT 数：%d / %d" % (sp["top_cluster_max_rows"], sp["top_cluster_max_ncts"]))
    md.append("")
    md.append("## 七、R1 值 vs 本轮值")
    md.append("")
    if report["r1_vs_r2"]:
        md.append("| 量 | 第 1 轮（5 字段子集，作废） | 本轮（完整 ZIP） |")
        md.append("| --- | ---: | ---: |")
        for k, v in report["r1_vs_r2"].items():
            if k == "note":
                continue
            md.append("| %s | %s | %s |" % (k, v["r1"], v["r2"]))
        md.append("")
        md.append("差异原因：R1 是 5 字段子集 + 日期分桶查询（已作废），R2 是完整 bulk ZIP。数值差异来自记录字段完整性，不是方法漂移。")
    else:
        md.append("未找到 R1 计数文件，跳过对照。")
    md.append("")
    md.append("## 八、本轮未做（遵守 §9 禁止项）")
    md.append("")
    md.append("- 未对四个数值字段做大小转换、舍入集构造、端点比较、p 阈值判断、D/C/U 分类。")
    md.append("- 未输出任何数值样例、原始 token 文本或 NCT 级诊断列表。")
    md.append("- 未在真实数据上做暴露×结局、参数×结局等交叉。")
    md.append("")
    md.append("## 九、交付清单")
    md.append("")
    md.append("- preseal/acquire_bulk_r2.py — bulk ZIP 采集（版本前后双查）")
    md.append("- preseal/build_manifest_bulk.py — 成员 CRC+SHA-256、NCT 对账、清单冻结")
    md.append("- preseal/preseal_counts.py — §9 白名单元数据/词法计数")
    md.append("- preseal/lexical_fixtures.py — 冻结语法合成夹具")
    md.append("- preseal/build_report.py — 本报告生成")
    md.append("- preseal/tests/test_gate.py — 合成单元测试（按问题 ID 命名）")
    md.append("- preseal/data/bulk_r2/ — ZIP、清单、JSON 中间产物")
    md.append("- preseal/STRUCTURE_REPORT.json / STRUCTURE_REPORT.md")

    rm = os.path.join(OUT_DIR, "STRUCTURE_REPORT.md")
    open(rm, "w", encoding="utf-8").write("\n".join(md) + "\n")
    print(json.dumps({"all_gates_pass": report["all_gates_pass"], "json": rj, "md": rm}))
    return 0 if report["all_gates_pass"] else 1

if __name__ == "__main__":
    sys.exit(main())
