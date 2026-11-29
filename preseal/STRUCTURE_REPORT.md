# M39 封存前结构报告（第 3 轮）

- 任务 ID：36-ctgov-stat-consistency-preseal-gate（第 2 轮，共最多 3 轮）
- 生成时间（UTC）：2026-11-29T12:28:35Z
- 数据源：ClinicalTrials.gov API v2 bulk ZIP pi/v2/studies/download?format=json.zip（无查询条件、无字段子集）
- ZIP：613799 成员，2799873712 字节，SHA-256 40fa68e1d90f54a4bf616e631503462bd67777ba269b76efa14bc7b3afc791e6
- API 版本：2.0.5（采集前）/ 2.0.5（采集后）/ 2.0.5（对账时）；dataTimestamp：2026-11-27T10:00:05 / 2026-11-27T10:00:05 / 2026-11-27T10:00:05
- SOURCE_MANIFEST 自报哈希：eb1014247545f6f64ffe2dcf6718397ef3080034e0a5ca4694b2e80e6dbdba9d；文件实际 SHA-256：05bbccc6a5062dc356031846a5c6de8ceea32f1d687bb1de0939183f97f97acc

## 一、闸门

| 闸门 | 值 | 判定 |
| --- | --- | --- |
| 完整来源验收（CRC+清单+对账+版本） | unique NCT=613799, expected totalCount=613799 | PASS |
| 哈希链一致（清单字段/清单文件/协议草稿） | manifest_field_hash_matches=True, manifest_file_hash_matches=True, protocol_draft_hash_matches=True | PASS |
| L_ge_5000 | 7087 | PASS |
| nct_in_L_ge_1000 | 3155 | PASS |
| M_minus_L_over_M_le_020 | 0.0012683201803833145 | PASS |
| M_nonzero | 7096 | PASS |
| no_duplicate_conflict | 0 | PASS |
| no_parse_errors | 0 | PASS |
| no_bad_nct | 0 | PASS |
| no_dup_group_defs | 0 | PASS |
| no_tni_schema_conflict | 0 | PASS |
| no_numfield_nonstring | 0 | PASS |
| **总判定** | | **PASS** |

## 二、队列流程（§4 顺序）

| 阶段后剩余分析对象 | 计数 | 该阶段后不同 NCT |
| --- | ---: | ---: |
| 全部分析对象 | 331290 | 27153 |
| PRIMARY | 86905 | 25466 |
| SUPERIORITY（且无 tni 冲突） | 29594 | 10069 |
| 可识别参数 | 10544 | 4396 |
| TWO_SIDED + 95 | 8450 | 3649 |
| 两个有效组 | 7814 | 3444 |
| 方法通过（非缺失、非单侧） | 7233 | 3223 |
| **M（四个数值 token 非缺失）** | **7096** | **3157** |
| **L（四 token 通过冻结词法）** | **7087** | **3155** |

口径说明：`valid_two_group_analyses` 与 `invalid_group_analyses` 以 PRIMARY 为分母（和 = primary_analyses）；`two_valid_groups` 是逐级过滤到“两个有效组”阶段后的剩余数，是其子集。`param_family_counts`/`param_alias_counts`/`param_unmapped_*` 同样以 PRIMARY 为分母：每个 PRIMARY 分析恰好落入“已映射别名 / paramType 键缺失 / 文本未映射”三类之一。
| (M−L)/M | 0.001268 | |

### 首失败原因（first-fail）

| 原因 | 计数 |
| --- | ---: |
| not_primary | 244385 |
| noninferiority_not_superiority | 57311 |
| param_absent | 11249 |
| param_unmapped | 7801 |
| ci_level_not_95 | 1826 |
| invalid_groups | 636 |
| method_missing | 528 |
| ci_not_two_sided | 268 |
| numfield_missing_or_unavailable | 137 |
| method_one_sided | 53 |
| lexical_unsupported | 9 |

## 三、固定标签（仅枚举计数）

| 类别 | 计数 |
| --- | ---: |
| 参数族 ls_mean_difference | 4768 |
| 参数族 odds_ratio | 3913 |
| 参数族 hazard_ratio | 3446 |
| 参数族 mean_difference_net | 4088 |
| 参数族 mean_difference_final | 8890 |
| 参数族 risk_difference | 996 |
| 参数族 risk_ratio | 900 |
| 参数未映射（键缺失） | 28740 |
| 参数未映射（文本不在 13 别名） | 31164 |
| 假设枚举 NON_INFERIORITY | 3528 |
| 假设枚举 SUPERIORITY | 29594 |
| 假设枚举 OTHER | 18249 |
| 假设枚举 SUPERIORITY_OR_OTHER | 23232 |
| 假设枚举 NON_INFERIORITY_OR_EQUIVALENCE | 4050 |
| 假设枚举 SUPERIORITY_OR_OTHER_LEGACY | 4100 |
| 假设枚举 NON_INFERIORITY_OR_EQUIVALENCE_LEGACY | 936 |
| 假设枚举 EQUIVALENCE | 3216 |
| CI 侧 __MISSING__ | 30400 |
| CI 侧 TWO_SIDED | 55652 |
| CI 侧 ONE_SIDED | 853 |
| CI 名义水平 absent | 30998 |
| CI 名义水平 other | 11720 |
| CI 名义水平 pct95 | 44187 |
| 方法过滤器 no_match | 67374 |
| 方法过滤器 missing | 18229 |
| 方法过滤器 one_sided_match | 1302 |

### 13 个有效别名逐项

| 归一化别名 | 计数 |
| --- | ---: |
| difference in least squares means | 177 |
| difference in ls means | 198 |
| hazard ratio (hr) | 3446 |
| least square mean difference | 640 |
| least squares (ls) mean difference | 207 |
| least squares mean difference | 1339 |
| ls mean difference | 2037 |
| lsm difference | 170 |
| mean difference (final values) | 8890 |
| mean difference (net) | 4088 |
| odds ratio (or) | 3913 |
| risk difference (rd) | 996 |
| risk ratio (rr) | 900 |

## 四、组结构与字段可用性

| 量 | 计数 |
| --- | ---: |
| groupIds 长度=2 | 66689 |
| groupIds 长度=1 | 15432 |
| groupIds 长度=3 | 2339 |
| groupIds 长度=4 | 1709 |
| groupIds 长度=5 | 255 |
| groupIds 长度=10 | 3 |
| groupIds 长度=6 | 225 |
| groupIds 长度=8 | 121 |
| groupIds 长度=12 | 16 |
| groupIds 长度=7 | 37 |
| groupIds 长度=9 | 42 |
| groupIds 长度=15 | 10 |
| groupIds 长度=14 | 2 |
| groupIds 长度=16 | 11 |
| groupIds 长度=72 | 3 |
| groupIds 长度=13 | 7 |
| groupIds 长度=11 | 1 |
| groupIds 长度=39 | 3 |
| 有效双组分析 | 66689 |
| 非法 groupIds | 20216 |
| 含重复组定义的 outcome | 0 |

| 字段 | present | absent | null | blank | unavailable | non-string | lexical-ok | lexical-bad |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| paramValue | 58140 | 28765 | 0 | 0 | 0 | 0 | 7096 | 0 |
| ciLowerLimit | 51398 | 35507 | 0 | 0 | 0 | 0 | 7093 | 3 |
| ciUpperLimit | 51351 | 35554 | 0 | 0 | 0 | 0 | 7091 | 5 |
| pValue | 64459 | 22446 | 0 | 0 | 0 | 0 | 7094 | 2 |

### 纯形式计数（不含数值大小、阈值、符号）

| 形式 | 计数 |
| --- | ---: |
| decimal | 21112 |
| pv_leading_dot | 524 |
| pv_decimal | 7080 |
| leading_dot | 355 |
| integer | 149 |
| pv_integer | 7 |
| pValue 比较符形式 < | 1419 |
| pValue 比较符形式 bare | 5380 |
| pValue 比较符形式 = | 266 |
| pValue 比较符形式 > | 22 |

## 五、计划敏感性（仅元数据/词法）

| 敏感性 | M 行 | M NCT | L 行 | L NCT |
| --- | ---: | ---: | ---: | ---: |
| Sens3 	 test, 2 sided | 394 | 183 | 394 | 183 |
| Sens4 历史混合标签 | 12806 | 5178 | 12797 | 5176 |

## 六、Sponsor 结构（仅元数据，L 队列）

- 归一化后不同 leadSponsor.name：855
- L 中缺失 sponsor 的 NCT：0
- L 中有 sponsor 的 NCT / 行：3155 / 7087
- 最大单 sponsor 行数 / NCT 数：339 / 103

## 七、R1 值 vs 本轮值

| 量 | 第 1 轮（5 字段子集，作废） | 本轮（完整 ZIP） |
| --- | ---: | ---: |
| M | 7096 | 7096 |
| L | 7087 | 7087 |
| distinct_nct_in_M | 3157 | 3157 |
| distinct_nct_in_L | 3155 | 3155 |
| analysis_objects_total | 331290 | 331290 |
| primary_analyses | 86905 | 86905 |

差异原因：R1 是 5 字段子集 + 日期分桶查询（已作废），R2 是完整 bulk ZIP。数值差异来自记录字段完整性，不是方法漂移。

## 八、本轮未做（遵守 §9 禁止项）

- 未对四个数值字段做大小转换、舍入集构造、端点比较、p 阈值判断、D/C/U 分类。
- 未输出任何数值样例、原始 token 文本或 NCT 级诊断列表。
- 未在真实数据上做暴露×结局、参数×结局等交叉。

## 九、交付清单

- preseal/acquire_bulk_r2.py — bulk ZIP 采集（版本前后双查）
- preseal/build_manifest_bulk.py — 成员 CRC+SHA-256、NCT 对账、清单冻结
- preseal/preseal_counts.py — §9 白名单元数据/词法计数
- preseal/lexical_fixtures.py — 冻结语法合成夹具
- preseal/build_report.py — 本报告生成
- preseal/tests/test_gate.py — 合成单元测试（按问题 ID 命名）
- preseal/data/bulk_r2/（G: 盘）— ZIP、清单、JSON 中间产物
- preseal/STRUCTURE_REPORT.json / STRUCTURE_REPORT.md
