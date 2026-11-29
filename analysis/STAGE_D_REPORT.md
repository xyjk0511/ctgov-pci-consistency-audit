# 36-ctgov-stat-consistency Stage D 执行报告（任务 ID：36-stage-d，第 1 轮）

### 1. Outcome

**`complete`**

逐条验收项完成情况：
1. **必读文档与封存规范核阅**：已全文阅读 `ORIGINAL_REQUEST.md`、`PREREG.md`（§1–§13）、`DEVIATIONS.md`（D1–D4）、`prereg_seal.json`、`preseal/STRUCTURE_REPORT_R2.md`、`preseal/STRUCTURE_REPORT.md`、`preseal/KNOWN_LIMITATIONS_PRESEAL.md`、`OPEN_ISSUES.json`，以及复用的封存实现 `preseal/preseal_counts.py`、`preseal/lexical_fixtures.py`。
2. **输入哈希核对与 M/L 队列复现**：在读取任何真实数据做数值转换之前，核对了 `prereg_seal.json` 登记的全部 36 个文件（36/36 匹配）以及 `SOURCE_MANIFEST.json` 中 2.80 GB 原始 bulk ZIP 的字节数与 SHA-256（`40fa68e1d90f54a4bf616e631503462bd67777ba269b76efa14bc7b3afc791e6` 精确匹配）；通过 `analysis/run_preseal_repro.py`（纯元数据/词法流式读取，零数值转换）精确复现了封存计数 `M = 7,096`、`L = 7,087`、`distinct_nct_in_L = 3,155`、`Sens3 L = 394 (183 NCTs)`、`Sens4 L = 12,797 (5,176 NCTs)` 与阶段递减 `[86905, 29594, 10544, 8450, 7814, 7233]`。
3. **新代码与依赖约束**：全部新代码写入 `analysis/`、测试写入 `analysis/tests/`，直接 import 复用 `preseal/preseal_counts.py`，未修改 `preseal/` 及任何封存文件一个字节；核心数值解析与方差计算严格使用 Python 标准库 `decimal` / `fractions`（无 float 渲染字符串）加已装 `numpy 2.3.5` / `scipy 1.17.1`（`scipy.stats.t.ppf`）。
4. **首次数值访问时间戳**：在首次对真实数据执行数值转换之前，已将带时区时间戳 `first_numerical_outcome_access: 2026-11-29T05:14:35-08:00`（America/Los_Angeles）写入 `analysis/RUN_RECORD.md`。
5. **先合成、后真实及负对照**：`analysis/tests/test_synthetic_controls.py` 完整覆盖 §7 全部合成负对照、正对照（含 Fay 2010 精确检验不一致示例）、必需不变性、§6 方差/logit 区间/`t_{G-1}`/20-20 簇条件与全部不可用分支、§7 五项敏感性（S1–S5）、§2 三个次要问题与 §8 审计抽样，在默认编码与 `-X utf8` 下均 11/11 全过（0 警告）；`analysis/tests/neg_control_ablation.py` 故意去掉 `G/(G-1)` 及用正态分位数替换 `t_{G-1}`，两项负对照均按预期失败（退出码 1）。
6. **唯一一次正式执行与全部产物**：低优先级（`BelowNormal`）、单遍流式读取执行 `py -3.12 -X utf8 analysis/run_official.py` 一次（峰值内存 `654.24 MB`，远低于 3 GB 上限），生成 `analysis/out/RESULTS.json`、`analysis/out/RESULTS.md`（含 §6 主结果句模板与中文逐项说明）、`analysis/out/AUDIT_SAMPLE.csv`（A/B/C/U 各 50 条共 200 条，仅含键与冻结原始字段）、`analysis/out/AUDIT_TABLE_RECEIPT.json` 以及 `results/AUDIT_TABLE.csv`（7,087 行）。看到结果后未改动任何分析选择，未发现代码缺陷，无额外探索、图或申办方排行。
7. **封存文件零篡改验证**：运行结束后端到端 `sha256sum -c` 核验 `prereg_seal.json` 登记的全部 36 个文件，36/36 `OK`。未改 `OPEN_ISSUES.json`，未执行 git commit/push。

---

### 2. What changed

- `analysis/__init__.py` — **新增**：包初始化文件。
- `analysis/numeric_engine.py` — **新增**：基于 `decimal`/`fractions` 的精确十进制解析器、舍入/截断区间、p 值与比值域校验、p 分类、可行 CI 集合 `F` 分类、A/B/C/U 判定与点估计包含标记（§5）。
- `analysis/stats_engine.py` — **新增**：§6 截距模型点估计 `q̂`、精确有理数 NCT/申办方聚类方差 `V_hat`、SE、logit 95% 区间（`t_{G-1, 0.975}` 与 20/20 簇条件及全部不可用分支）、1% 阈值判定规则、§7 S5 等权 NCT 估计器（`q_T`, `V_T`）及负对照消融开关。
- `analysis/pipeline.py` — **新增**：复用 `preseal/preseal_counts.py` 的单遍流式 ZIP 读取与去重/冲突处理、64 位 Windows `BelowNormal` 优先级与 3 GB RSS 内存护栏、§2/§6/§7/§8 完整统计汇总与输出生成（`RESULTS.json`、`RESULTS.md`、`AUDIT_SAMPLE.csv`、`AUDIT_TABLE.csv`、`AUDIT_TABLE_RECEIPT.json`）。
- `analysis/run_preseal_repro.py` — **新增**：零数值转换的封存哈希校验与 M/L/Sens3/Sens4 队列复现入口脚本。
- `analysis/run_official.py` — **新增**：封存后正式分析单次执行入口脚本（强制检查 `RUN_RECORD.md` 已记录 `first_numerical_outcome_access`、校验哈希与 M/L 复现后再做数值转换）。
- `analysis/verify_outputs.py` — **新增**：执行后独立核验脚本（核验 `prereg_seal.json` 36 项哈希，独立交叉核对 `AUDIT_TABLE.csv`、`AUDIT_SAMPLE.csv` 与 `RESULTS.json`）。
- `analysis/tests/test_synthetic_controls.py` — **新增**：11 组合成单元测试（负对照、正对照含精确检验、不变性、§6 统计与不可用分支、S1–S5、次要问题 1–3、§8 抽样与输出写入）。
- `analysis/tests/neg_control_ablation.py` — **新增**：两项故意破坏 §6 公式（去掉 `G/(G-1)`、正态分位数替换 `t_{G-1}`）的必败负对照测试。
- `analysis/RUN_RECORD.md` — **新增**：在首次数值转换前记录 `first_numerical_outcome_access: 2026-11-29T05:14:35-08:00`，执行完毕后追加 Run #1 完成时间、峰值内存与全部产物 SHA-256。
- `analysis/out/RESULTS.json` — **新增**：正式分析完整机器可读结果（SHA-256 `1a3f328f3ed08684db7d391febbc833ddaf00307a81f9102c5116a4f1c06f6f8`）。
- `analysis/out/RESULTS.md` — **新增**：正式分析中文结果报告与 §6 主结果句（SHA-256 `cc793efd20b295821044350dbcb6407e248bddbc4fa06f59850eecd00d4725a0`）。
- `analysis/out/AUDIT_SAMPLE.csv` — **新增**：§8 人工核对抽样清单，A/B/C/U 各 50 条共 200 条，仅含键与冻结原始字段（SHA-256 `b399f2de52467e5c794b40c459d4ff5b887f720380eecdcc285ac04f72b2b716`）。
- `analysis/out/AUDIT_TABLE_RECEIPT.json` — **新增**：行级审计表哈希与行数回执（SHA-256 `0dc68ef961928d95bcf5c73c0a7f039f8365ae815f2d67420318b1e7e6557d9a`）。
- `results/AUDIT_TABLE.csv` — **新增**：L 队列 7,087 条行级派生审计表（629,317 字节，SHA-256 `6a8ebf97806dae10925ac06aa6832c9abf574cb937c743a51b262d3944570615`）。
- `analysis/STAGE_D_REPORT.md` — **新增**：本最终四段报告。

（说明：`preseal/`、`PREREG.md`、`DEVIATIONS.md`、`prereg_seal.json`、`OPEN_ISSUES.json`、`sealed/` 等原有文件均**未修改**。）

---

### 3. Verification

| 对应验收项 / 问题 ID | 状态 | 命令和工作目录 | 预期 / 实际 | 退出码 | 关键输出 |
|---|---|---|---|---:|---|
| 验收 2：输入与原始 ZIP 哈希核对 + 环境版本 | `ran` | cwd: `<WORK>`<br>`py -3.12 -X utf8 -c "..."`（校验 36 个封存文件与 2.80 GB bulk ZIP SHA-256） | 预期：36/36 封存文件匹配，ZIP SHA-256 与 `SOURCE_MANIFEST.json` 一致<br>实际：36/36 匹配；ZIP `2,799,873,712` 字节，SHA-256 `40fa68e1...3afc791e6` 与 `source.zip_sha256` 完全一致 | 0 | `Python: 3.12.10 ... numpy: 2.3.5 scipy: 1.17.1 pytest: 9.1.1`<br>`Sealed files checked: 36, passed: 36, failed: 0`<br>`ZIP actual sha256: 40fa68e1d90f54a4bf616e631503462bd67777ba269b76efa14bc7b3afc791e6` |
| 验收 2：真实数据零数值转换复现 M、L 与 NCT 数 | `ran` | cwd: `<WORK>`<br>`py -3.12 -X utf8 analysis/run_preseal_repro.py` | 预期：`M=7096, L=7087, distinct_nct_in_L=3155`，Sens3/Sens4 与阶段递减全匹配<br>实际：全部 8 项复现检查 `match: true`，`stage_counts: [86905, 29594, 10544, 8450, 7814, 7233]`（运行期内存 ~562.5 MB） | 0 | `"seal_and_zip_hashes_ok": true, "sealed_checks_passed": 36, "repro_all_match": true, "M": 7096, "L": 7087, "distinct_nct_in_M": 3157, "distinct_nct_in_L": 3155, "sens3_L_rows": 394, "sens3_L_ncts": 183, "sens4_L_rows": 12797, "sens4_L_ncts": 5176` |
| 资源约束：`BelowNormal` 优先级与 RSS 监测句柄修正验证 | `ran` | cwd: `<WORK>`<br>`py -3.12 -X utf8 -c "from analysis.pipeline import set_low_priority, get_memory_mb; import datetime; print('low_prio:', set_low_priority()); print('mem_mb:', get_memory_mb()); print('la_now:', datetime.datetime.now().astimezone().isoformat(timespec='seconds'))"` | 预期：`low_prio: True` 且 `mem_mb` 返回真实正值<br>实际：`low_prio: True`，`mem_mb: (91.24609375, 91.24609375)` | 0 | `low_prio: True`<br>`mem_mb: (91.24609375, 91.24609375)`<br>`la_now: 2026-11-29T05:14:25-08:00` |
| 验收 5：合成测试（默认编码） | `ran` | cwd: `<WORK>`<br>`py -3.12 -m pytest analysis/tests -v` | 预期：11 passed, 0 failed, 0 warnings<br>实际：11 passed in 1.94s | 0 | `analysis/tests/test_synthetic_controls.py` 11/11 PASSED；`11 passed in 1.94s` |
| 验收 5：合成测试（`-X utf8` 编码） | `ran` | cwd: `<WORK>`<br>`py -3.12 -X utf8 -m pytest analysis/tests -v` | 预期：11 passed, 0 failed, 0 warnings<br>实际：11 passed in 1.95s | 0 | `analysis/tests/test_synthetic_controls.py` 11/11 PASSED；`11 passed in 1.95s` |
| 验收 5：故意破坏公式的负对照（去 `G/(G-1)`、用正态分位数替换 `t_{G-1}`） | `ran` | cwd: `<WORK>`<br>`py -3.12 -X utf8 -m pytest analysis/tests/neg_control_ablation.py -v` | 预期：**必须失败**（2 failed，退出码 1）<br>实际：2 failed in 2.06s，退出码 1（见下方原样节选） | 1 | `FAILED test_negative_control_drop_G_over_G_minus_1_must_fail` (`AssertionError: Expected §6 V_hat=0.00177178135256, got broken V_hat (no G/(G-1))=0.00173151359455`)<br>`FAILED test_negative_control_normal_quantile_instead_of_t_must_fail` (`AssertionError: Expected §6 t_{G-1} CI=[0.17760542552087538, 0.3465964687119754], got broken normal-z CI=[0.1794590021158434, 0.34373976449689303]`)<br>`2 failed in 2.06s` |
| 验收 4 & 6：真实数据唯一一次正式分析执行 | `ran` | cwd: `<WORK>`<br>`py -3.12 -X utf8 analysis/run_official.py` | 预期：退出码 0，峰值内存 < 3 GB，输出 `RESULTS.json`、`RESULTS.md`、`AUDIT_SAMPLE.csv`、`AUDIT_TABLE.csv`<br>实际：退出码 0，耗时 6m40s（`05:15:01-08:00` → `05:21:41-08:00`），`peak_rss_mb: 654.24`，全部产物写出 | 0 | `"status": "OK", "peak_rss_mb": 654.24, "M": 7096, "L": 7087, "N": 7068, "G_ncts": 3146, "D": 174, "D_A": 123, "D_B": 51, "C": 6798, "U": 96, "q_hat": 0.02461799660441426, "se": 0.006283406331832584, "ci_95": [0.014884640063939492, 0.04045480632546168], "threshold_decision": "supports"`（详见 `analysis/out/RESULTS.json`） |
| 验收 6：产物独立交叉核对（`AUDIT_TABLE.csv`、`AUDIT_SAMPLE.csv` vs `RESULTS.json`） | `ran` | cwd: `<WORK>`<br>`py -3.12 -X utf8 analysis/verify_outputs.py` | 预期：36/36 封存哈希匹配，7,087 行审计表与 200 行抽样表和 `RESULTS.json` 完全一致<br>实际：`SEALED_SUMMARY: 36/36 matched`，`rows: 7087`，`raw_inverted: 0`，`raw_outside: 0`，`strata: {'A': 50, 'B': 50, 'C': 50, 'U': 50}`，`matches_RESULTS_json: True` | 0 | `SEALED_SUMMARY: 36/36 matched`<br>`primary_states: {'C': 6798, 'U': 96, 'A': 123, 'B': 51, 'EXCLUDED': 19}`<br>`s1_states: {'U': 204, 'C': 6694, 'A': 121, 'B': 49}`<br>`exclusions_first_reason: {'ratio_out_of_domain': 14, 'p_out_of_domain': 4, 'empty_p_set': 1}`<br>`raw_inverted (lo > hi): 0`, `raw_outside (pe < lo or pe > hi): 0`<br>`hashes_and_strata_match: True sorted_ok: True matches_RESULTS_json: True` |
| 完成标准：`sha256sum` 核对 `prereg_seal.json` 全部 36 个封存文件 | `ran` | cwd: `<WORK>`<br>`py -3.12 -X utf8 -c "..." \| sha256sum -c -`（以二进制 LF 向 GNU `sha256sum -c` 输入 `prereg_seal.json` 登记的 36 条哈希清单） | 预期：全部 36 项 `: OK`，退出码 0<br>实际：全部 36 项 `: OK`，退出码 0（全量输出贴在下方） | 0 | 见下方完整 `sha256sum -c` 原样输出 |

#### 附：`sha256sum -c` 核对 `prereg_seal.json` 全部 36 个登记文件原样输出

```text
PREREG.md: OK
PREREG_DRAFT_PRO_v2.md: OK
PREREG_MERGE_MAP.md: OK
DEVIATIONS.md: OK
sealed/PREREG_v2_9fafa2875604.md: OK
preseal/acquire_bulk_r2.py: OK
preseal/acquire_pages.py: OK
preseal/acquire_pages_v3.py: OK
preseal/build_manifest.py: OK
preseal/build_manifest_bulk.py: OK
preseal/build_report.py: OK
preseal/fetch_schema.py: OK
preseal/lexical_fixtures.py: OK
preseal/preseal_counts.py: OK
preseal/tests/test_gate.py: OK
<DATA_ROOT>/bulk_r2/SOURCE_MANIFEST.json: OK
<DATA_ROOT>/bulk_r2/PRESEAL_COUNTS.json: OK
preseal/STRUCTURE_REPORT.json: OK
preseal/STRUCTURE_REPORT_R1.json: OK
preseal/STRUCTURE_REPORT_R2.json: OK
preseal/WORKER_REPORT.md: OK
preseal/WORKER_REPORT_R1.md: OK
preseal/WORKER_REPORT_R2.md: OK
preseal/INDEPENDENT_REVIEW_R1.md: OK
preseal/INDEPENDENT_REVIEW_R1_SUMMARY.md: OK
preseal/INDEPENDENT_REVIEW_R2.md: OK
preseal/STRUCTURE_REPORT.md: OK
preseal/STRUCTURE_REPORT_R1.md: OK
preseal/STRUCTURE_REPORT_R2.md: OK
preseal/STRUCTURE_REPORT.json: OK
preseal/KNOWN_LIMITATIONS_PRESEAL.md: OK
OPEN_ISSUES.json: OK
preseal/STRUCTURE_REPORT_R1.json: OK
preseal/STRUCTURE_REPORT_R2.json: OK
preseal/TEST_OUTPUT_seal_default.txt: OK
preseal/TEST_OUTPUT_seal_utf8.txt: OK
```

#### 附：负对照失败原样输出节选（`analysis/tests/neg_control_ablation.py`）

```text
analysis/tests/neg_control_ablation.py::test_negative_control_drop_G_over_G_minus_1_must_fail FAILED [ 50%]
analysis/tests/neg_control_ablation.py::test_negative_control_normal_quantile_instead_of_t_must_fail FAILED [100%]
E       AssertionError: Expected §6 V_hat=0.00177178135256, got broken V_hat (no G/(G-1))=0.00173151359455
E       AssertionError: Expected §6 t_{G-1} CI=[0.17760542552087538, 0.3465964687119754], got broken normal-z CI=[0.1794590021158434, 0.34373976449689303]
============================== 2 failed in 2.06s ==============================
```

---

### 4. Open items

1. **§8 人工核对（后续独立步骤，不在本轮代码执行范围内）**：本轮按任务书要求生成了 `analysis/out/AUDIT_SAMPLE.csv`（A/B/C/U 各 50 条共 200 条，仅含键与冻结原始字段、未做人工判断）；依据 `PREREG.md` §8 的单人固定核对表审阅留待后续人工核对阶段完成（如在抽样首 26 条的原始注释中可见若干显式 `"One-sided p-value"` 注释，按 §8 仅作解释标签、不改写主结局）。
2. **`OPEN_ISSUES.json` 旧已知限制（未触碰、保持原状）**：`N3`、`N4`、`N5` 为封存前 `preseal/build_manifest_bulk.py` 登记的 `known_limitation`（见 `DEVIATIONS.md` D3 与 `preseal/KNOWN_LIMITATIONS_PRESEAL.md`），本轮未修改 `preseal/` 或 `OPEN_ISSUES.json`，仍维持原状态。
3. **本轮正式执行本身无未完成项、无代码缺陷、无需重跑。**
