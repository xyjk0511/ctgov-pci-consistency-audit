# M39 pre-seal — known limitations (round 3)

下面三条来自 `INDEPENDENT_REVIEW_R2.md`，定位在 `build_manifest_bulk.py`。任务书明确本轮**不修**：清单 `bulk_r2/SOURCE_MANIFEST.json` 已冻结且 `acceptance.all_pass=true`，按 §3 “之后不准再改清单”，本仓库不再重跑 `build_manifest_bulk.py`。逐条说明现象与为何不影响本次结果。

## N3（HIGH/C）：`build_manifest_bulk.py` 内存放大

- **现象**：`L85` 把 613,799 条规范化 JSON 全量缓存在 `nct_canon` 字典；`L96` 又整块 `open(ZIP_PATH,"rb").read()` 读入 2.80 GB。若在真实 ZIP 上重跑，内存将远超任务 3 GB 上限（同类实现曾飙至 14 GB 触发停机）。
- **为何不影响本次结果**：`SOURCE_MANIFEST.json` 由上一轮在清单生成时一次性写出，已含全部逐成员 SHA-256、CRC、`unique_valid_nct=613799 == expected_totalCount`、版本三点一致且 `all_pass=true`；本轮不重跑该脚本、不重生成清单。该缺陷只影响“将来重跑清单构建”的内存安全，不改变已冻结清单或计数结果。

## N4（MEDIUM/C）：坏 CRC 时 `build_manifest_bulk.py` 崩溃

- **现象**：`zf.testzip()` 发现坏成员后，循环在 `L68` 无保护执行 `zf.read(info)`，抛 `BadZipFile`，不写失败态清单；`L73` 还硬编码 `"crc_ok": True`。
- **为何不影响本次结果**：本次 ZIP 的 `testzip` 已返回 `None`（`crc_all_ok: true`），无坏成员，该代码路径未触发；清单验收也记录 `first_bad_member: null`。这只影响“假如 ZIP 有坏成员”的拦截路径，不改变已验证通过的源。

## N5（MEDIUM/A）：冲突 NCT 未从 `unique_valid_nct` 移除

- **现象**：同一 NCT 出现“副本1、冲突副本2、相同副本3”时，`build_manifest_bulk.py` 未把冲突 NCT 移出 `ncts`，并把副本3误计为 `transport_duplicate_exact`（与 `preseal_counts.py` 口径 `unique_valid_nct=0, dup_exact=0, dup_conflict=1` 不一致）。
- **为何不影响本次结果**：实盘 `transport_duplicate_conflict=0`（清单与 `preseal_counts.py` 均为 0），该分支未触发；且 `no_conflict` 本就会在 `all_pass` 中拦截冲突源。口径不一致只在“存在冲突”时出现，本次无冲突，计数不受影响。

---

说明：以上三条作为已知限制登记，不按 HIGH 阻断本轮封存流程（见“目标优先于流程”：研究/原型项目只修 A/B/C 中改变结果或跑不通的项；N3/N4 是“正常运行时不触发”的路径缺陷，N5 在 `dup_conflict=0` 的实盘上不影响计数）。是否封存仍由主线程按 §9 闸门与 §13 Re-plan 条款决定。
