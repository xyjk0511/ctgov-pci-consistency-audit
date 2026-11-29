# DEVIATIONS.md — M39 封存前偏差日志（追加式）

## D1 — 第 1 次正式采集作废（2026-11-28）
- **时间**：2026-11-28（采集窗口 UTC 2026-11-28T08:04–08:26）
- **旧版本**：采集脚本 preseal/acquire_pages_v3.py + pages_v3/ 目录
- **偏差内容**：违反 PREREG_DRAFT_PRO_v2.md §3：
  1. 使用了 query.term = AREA[StudyFirstPostDate]RANGE[...] 做 6 桶日期分片（§3 要求 “Use no study-selection query”）；
  2. 只抓 ields=NCTId,LeadSponsorName,OutcomeMeasure,OutcomeAnalysis,OutcomeGroup 字段子集，非完整冻结公开记录（protocolSection 仅留 identificationModule + sponsorCollaboratorsModule）；
  3. 	otalCount 对账在采集结束后 22 分钟直接在线请求，未同时复查 /api/v2/version 的 dataTimestamp 是否与采集时一致。
- **发现途径**：独立只读复核 preseal/INDEPENDENT_REVIEW_R1.md C1。
- **已见数据**：该次采集只跑了 §9 白名单内元数据/词法计数（M、L、NCT 计数、字段可用性、形式计数），未做数值大小、阈值或 D/C/U 结局计算；未触发结局泄露。
- **影响范围**：pages_v3/、cquisition_v3_*、SOURCE_MANIFEST.json、PRESEAL_COUNTS.json、STRUCTURE_REPORT.*、WORKER_REPORT.md 全部作废，改名加 _R1 / _R1_invalid 后缀保留。
- **性质**：缺陷纠正（恢复原 §3 规范），非设计修订、非探索性工作。
- **纠正动作**：按 §3 进行第 2 次正式采集（preseal/data/bulk_r2/），版本前后双查，完整性核验后冻结新 SOURCE_MANIFEST.json。

## D2 — 第 2、3 轮封存前缺陷纠正（2026-11-28/29）
- **偏差内容**：R1、R2 两轮独立只读复核在封存前流水线中发现多组实现缺陷，随后的第 2、3 轮修复纠正了这些缺陷，包括 C2（清单/报告哈希链断裂、闸门顺序与缺失哈希、报告虚报）、C3（死代码哈希比对、终端 token 只查末行、无效记录混入 M/L）、H1–H4、M1–M5（缺失态、赞助方规范化、缺失交付物、NFKC/浮点、整数误判小数、阶段顺序、正则锚点、param 口径、报告清单不一致），以及第 3 轮的 N1（中间阶段计数只在全部通过时累加，各阶段=M）与 N2（build_report 未校验清单/计数/协议哈希一致并覆盖源验收证据块）。
- **发现途径**：`preseal/INDEPENDENT_REVIEW_R1.md`、`preseal/INDEPENDENT_REVIEW_R2.md`（agy 只读复审）。
- **修复证据**：`preseal/WORKER_REPORT.md`（第 3 轮）、主线程核验 `preseal/tests` 两种编码各 23 passed；阶段计数逐级递减 86,905→29,594→10,544→8,450→7,814→7,233；`STRUCTURE_REPORT.json` 的 `hash_checks` 三项 True、`all_gates_pass` True。
- **已接触的信息**：仅 §9 白名单内的结构、计数和词法信息；未做数值大小转换、点估计与区间比较、p<0.05 计数或 D/C/U 计算。
- **性质**：缺陷纠正（恢复既定 §3/§4/§7/§9 规范与声明的口径），非设计修订、非探索性工作；协议文本本身未因这些修复而改动。

## D3 — 已知限制登记（2026-11-29）
- **内容**：`preseal/KNOWN_LIMITATIONS_PRESEAL.md` 登记三条不修项（源自 R2 复核）：
  - N3（HIGH/C）：`build_manifest_bulk.py` 全量缓存 + 整块读 ZIP，重跑内存峰值远超 3 GB 上限；清单已冻结且验收通过、不重跑，不影响已冻结结果。
  - N4（MEDIUM/C）：坏 CRC 时该脚本崩溃不写失败态清单且硬编码 `crc_ok: True`；本次 ZIP `testzip` 返回 None、无坏成员，该路径未触发。
  - N5（MEDIUM/A）：冲突 NCT 未从 `unique_valid_nct` 移除且副本计数口径与 `preseal_counts.py` 不一致；实盘 `transport_duplicate_conflict=0`，该分支未触发。
- **已接触的信息**：仅 §9 白名单内的结构、计数和词法信息；未做数值大小转换、点估计与区间比较、p<0.05 计数或 D/C/U 计算。
- **性质**：已知限制登记，非设计修订；不按 HIGH 阻断封存（清单已冻结、`all_pass=true`），依据“目标优先于流程”只修影响结果的 A/B/C 项。

## D4 — 用户决定停掉不影响结果的复审（2026-11-29）
- **时间**：2026-11-29（America/Los_Angeles）。
- **内容**：第 3 轮修复完成后，用户决定论文流程停掉不影响结果的复审，不再追加更多轮复核；直接进入封存。
- **主线程核验证据**：`preseal/tests` 默认编码与 `-X utf8` 各 23 passed；`PRESEAL_COUNTS.json` 阶段计数逐级递减 86,905→29,594→10,544→8,450→7,814→7,233；`STRUCTURE_REPORT.json` 的 `hash_checks` 三项 True、`all_gates_pass` True；`OPEN_ISSUES.json` 中 14 条已销账、N3–N5 记为已知限制。
- **已接触的信息**：仅 §9 白名单内的结构、计数和词法信息；未做数值大小转换、点估计与区间比较、p<0.05 计数或 D/C/U 计算。
- **性质**：流程决定（复审轮数止于第 3 轮），非设计修订；协议既定内容与 §9 闸门不变。
