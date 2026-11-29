# M39 — Preregistration

> v2（封存版）：本文件与 `PREREG_DRAFT_PRO_v2.md` 逐字相同，仅本行封存说明与下方 Status 行两处改动；逐行对照表见 `PREREG_MERGE_MAP.md`。

**Project directory:** `36-ctgov-stat-consistency`  
**Title:** Rounding-robust p-value–confidence-interval decision discordance in ClinicalTrials.gov primary-outcome statistical analyses  
**Protocol version:** 2.0, revised 2026-11-28, America/Los_Angeles  
**Design:** Cross-sectional meta-research audit of a complete, frozen public registry extract.  
**Status:** Sealed after all Section 9 pre-seal gates passed; the sealing receipt is `prereg_seal.json`.

## 1. Scope, prior knowledge, and the claim being tested

中文注释：本研究审计的是公开记录中的名义决策不一致，不能把筛查标记直接称为统计错误、假阳性或研究不端。

The study will measure a reproducible reporting-screen outcome: whether a reported p value and a reported two-sided 95% confidence interval (CI), located in the same analysis object, give opposite nominal decisions after allowing for displayed precision. It will not estimate treatment effectiveness, the prevalence of false-positive findings, or the prevalence of confirmed mathematical errors.

ClinicalTrials.gov separates the hypothesis-test reporting block from the parameter-estimation block. A shared analysis object does not establish identical hypotheses, sidedness, contrasts, adjustment, populations, or inferential constructions [R1–R3]. Valid statistical procedures can produce discordant p-value and CI decisions; exact-test examples demonstrate this directly [R4]. Therefore, universal reconstruction of p values from CI widths, a universal Wald assumption, and a “false-positive bias ratio” are excluded from this protocol.

The supplied feasibility materials report 520,348 recoverable study records, 282,453 analysis objects, and 23,540 primary-outcome analyses with eight nonempty fields after the feasibility script's original exclusion filter. These are structural findings, not results of this audit [A1–A3]. The author reports no prior calculation or review of the target discordance outcomes. The drafting evidence comprises the supplied feasibility summaries, official schema and blank reporting forms, methodological literature, and publisher policies. The exposure log will distinguish the author's prior exposure from drafting-source exposure; any incidental real-record information encountered must be recorded rather than silently certified as unseen.

The 23,540 count does not establish the v2 cohort size. `REVIEW_36.md` reports that `count_stream.py` excluded only three noninferiority/equivalence codes, missing the observed `NON_INFERIORITY_OR_EQUIVALENCE_LEGACY`, and retained mixed/other hypothesis labels; it also did not apply all v2 CI-level, sidedness, group-reference, and parameter filters [A5]. The user reports independent checks of the review's structural facts. These findings are accepted as supplied evidence; the underlying `analysis_counts.json`, `count_stream.py`, and `probe36_37.py` were not supplied for this revision. The original table supports five categories above 1,000, because Slope has 606 [A2, A5]. No real-data numerical audit was performed to prepare v2.

## 2. Research questions and estimands

中文注释：只设一个主问题和三个描述性次要问题，主分母保留舍入后无法判定的记录，并单独报告其数量。

**Primary question.** Among the numerically interpretable analysis objects satisfying Sections 3–5, what fraction receive a rounding-robust nominal p–CI discordance flag?

| Estimand component | Prespecified definition |
| --- | --- |
| Population | Publicly posted results analyses designated PRIMARY in the results section; explicitly coded SUPERIORITY; two valid comparison groups; a recognized parameter type; an explicitly two-sided 95% CI; and the required interpretable numerical fields. |
| Exposure/comparison | No exposure or causal contrast. The within-record comparison is the reported p-value decision at nominal alpha 0.05 versus CI exclusion of the conventional null, 0 for differences and 1 for untransformed ratios. |
| Outcome | A definite discordance flag under Section 5, in either direction. |
| Time window | All eligible current public results in the first complete acquisition accepted by Section 3, irrespective of registration or results-posting year. Each study contributes one frozen public record, not its version history. |
| Unit and weighting | One retained analysis object; equal weight per object. Multiple objects from the same NCT remain clustered. |
| Summary measure | q_flag = D/N, where D is the number definitely discordant and N includes all numerically interpretable eligible objects, including rounding-indeterminate objects. |

Every object in N receives one of three mutually exclusive states: definitely discordant (D), definitely concordant (C), or indeterminate (U), so N = D + C + U. The binary flag is 1 for D and 0 otherwise; 0 means **no definite flag**, not necessarily concordance. Report all three counts and proportions together. Also report [D/N, (D+U)/N], the conservative rounding-compatibility range for nominal discordance in these N objects. This is not a confidence interval or a bound on confirmed errors.

The target is conditional on the stated reporting requirements. It excludes missing and uninterpretable reports and cannot be generalized to all registered studies, all primary analyses, unpublished analyses, or analyses never submitted to the registry.

**Secondary questions, limited to three:**

1. How are definite flags distributed between the two directions and across the seven prespecified parameter families? Report both directional counts divided by N, plus family-specific flag proportions; do not call their ratio false-positive bias.
2. What proportion of the N objects have a point estimate outside every CI compatible with displayed precision, as defined in Section 5? This is a containment flag, not automatically an invalid interval.
3. What proportion of represented NCTs have at least one definite p–CI flag? Report the distribution of the number of eligible analyses per NCT because this study-level screen depends on reporting volume.

## 3. Data source, acquisition, and mandatory pre-seal order

中文注释：完整下载、版本与 CRC 核验、清单冻结、结构和词法闸门都必须先于正式封存，旧截断包不得进入正式分析。

**Source.** Use only the official anonymous ClinicalTrials.gov API v2. The bulk route in the supplied acquisition log is `https://clinicaltrials.gov/api/v2/studies/download?format=json.zip`. The documented fallback is complete pagination of `https://clinicaltrials.gov/api/v2/studies`, with `format=json`, `pageSize=1000`, `countTotal=true` initially, and subsequent `pageToken` copied from `nextPageToken` while preserving other search/filter settings [A3, R1]. Use no study-selection query. Stop pagination only when the next token is absent, not because one page is empty.

The formal source must be available without a login, DUA, access approval, payment, or SSN. Do not use AACT credentials or merge in the incomplete Zenodo substitute described in A3. Archive the public schema, metadata, enums, and version responses in R1. API version 2.0.5 was checked during v1 drafting; the actual formal-acquisition version and `dataTimestamp` remain **需核实** until acquisition and must be recorded rather than assumed.

**Known partial file.** `ctg-studies.json.zip` stopped at 2,338,635,027 bytes. The supplied download interval is 2026-11-28 19:02:12–20:02:32 -08:00, and the reported SHA-256 is `c0d065c529f08ccbf6efe50e3abae8d4e9f8d007350ff5d55776212f9f30e200`. The reported recoverable count is 520,348 of 613,799 studies, approximately 84.8%; the reported interruption boundary is `NCT01495494` [A2–A3, A5]. These facts were reconfirmed in the supplied review; the original archive was not uploaded here. Nonrandom truncation makes this file unsuitable for formal prevalence estimation. Successful parsing of its recoverable members does not establish completeness.

**Required chronological order:** adopt the outcome-blind protocol; acquire a complete source; verify integrity and version; freeze the source manifest and its hash; run only the authorized pre-seal checks in Section 9; pass all structural gates; then formally register/seal; only then execute numerical-domain checks and audit classifications. Draft adoption is not formal sealing.

Accept the first complete source that passes these checks, without examining numerical audit results:

1. Record parameters, UTC start/end times, and API version plus registry `dataTimestamp` immediately before and after retrieval. Both observations must agree. A changing registry version invalidates the attempt; do not merge days.
2. For a ZIP, require its central directory, complete decompression, and successful member CRC checks. For pagination, require every page to the terminal token, a page manifest, and no unresolved requests.
3. Reconcile the unique canonical NCT count against the unfiltered API `totalCount` for the same unchanged registry version. Require complete reconciliation, not an assumed acceptable percentage shortfall.
4. Collapse only byte-identical or canonically identical transport duplicates. Different objects for one NCT are a source conflict; do not select one by numerical contents or silently choose the latest.
5. Freeze source bytes, SHA-256 hashes, timestamps, request parameters, unique-NCT totals, duplicate/conflict counts, and integrity results in `SOURCE_MANIFEST.json`; hash the manifest itself. Keep the accepted source immutable while preparing the pre-seal report.

`SOURCE_MANIFEST.json`, `PRESEAL_COUNTS.json`, and `DEVIATIONS.md` are **specified output artifacts to be generated**, not claims that these files already exist on the author's computer. The accepted full-source filename, byte size, hash, counts, and timestamps are **需核实** and will be supplied by the manifest; do not reuse the partial file's hash as the formal-source hash.

Do not combine partial and fresh downloads. After three failed complete attempts, or seven calendar days from the first formal acquisition attempt without success, return to design before sealing. A transport retry may preserve a verifiably unchanged export; it may not combine bytes from different exports. No snapshot choice may depend on audit results.

The accepted data form a census of public records at one version, not a probability sample of all clinical research. No unverified selection weights will be used.

## 4. Verified fields, fixed mappings, and cohort definitions

中文注释：采用 REVIEW 已实测的字段与同义词，但抽查存在不等于全库完整；M、L、N 分别表示元数据候选、词法合格和封存后的最终数值分母。

Define `O = resultsSection.outcomeMeasuresModule.outcomeMeasures[i]` and `A = O.analyses[j]`. Use zero-based array indices and preserve raw strings. The frozen-source analysis key is `(nctId, i, j)`. Group references resolve only inside their parent O, never across outcomes sharing an ID.

The review observed `nctId` in all 2,360 studies checked and the reported analysis-key collection in the first 300 studies with results [A5]. These are existence/type checks in the inspected subset, not proof of 100% coverage in the final corpus. Complete-source structural coverage must be counted before sealing. A field absent from both the review and original attachments remains **需核实** and cannot be introduced as an established input.

| Field | Observed evidence and fixed use |
| --- | --- |
| `protocolSection.identificationModule.nctId` | Review-confirmed; require `^NCT[0-9]{8}$`; identifier and primary cluster key. |
| `O.type` | Review-confirmed `PRIMARY`; require that exact value in the current results section, without claiming it was the originally prespecified primary outcome. |
| `O.groups[].id` | Review-confirmed; require unique group definitions within O. |
| `A.groupIds` | Review-confirmed; require exactly two distinct string entries, both resolving within O; no repeated or unresolved entries. |
| `A.nonInferiorityType` | All eight listed codes below were observed; primary cohort requires exact `SUPERIORITY`. |
| `A.testedNonInferiority` | Review-confirmed Boolean `True`/`False` in the probe, corresponding to JSON `true`/`false`; exclude true even if the enum says SUPERIORITY. False or absence never overrides the enum. Other types are a schema conflict. |
| `A.ciNumSides` | Observed `ONE_SIDED`, `TWO_SIDED`; require `TWO_SIDED`, without inferring it from endpoints. |
| `A.ciPctValue` | Observed string, including `'95'`; require exact decimal value 95. Equivalent decimal/scientific spelling is allowed; `0.95` is not silently rescaled. This is nominal-level metadata. |
| `A.paramType` | Review-confirmed free-text labels; use only the active dictionary below. |
| `A.statisticalMethod` | Review-confirmed; require nonmissing text and apply the fixed one-sided exclusion below. Its label does not establish CI–test duality. |
| `A.paramValue` | Review-confirmed; required point-estimate string; lexical checks before sealing, magnitude/domain checks afterward. |
| `A.ciLowerLimit`, `A.ciUpperLimit` | Review-confirmed; required endpoint strings. Preserve labels and precision; never swap/sort them. |
| `A.pValue` | Review-confirmed; value and inequality share one string. No separate API `pValueModifier` field is assumed. |
| `A.groupDescription` | Review-confirmed; optional contextual review after sealing only. |
| `A.pValueComment`, `A.statisticalComment`, `A.estimateComment`, `A.nonInferiorityComment`, `A.otherAnalysisDescription` | All observed in the review's key collection; optional post-seal interpretation only. Presence in some records does not imply universal coverage. |
| `protocolSection.sponsorCollaboratorsModule.leadSponsor.name` | The review identifies this available exact path; use only for recorded-sponsor-name clustering. Full-source coverage and usable string counts are **需核实** before sealing. |

The complete observed hypothesis-type codes are `SUPERIORITY`, `NON_INFERIORITY`, `EQUIVALENCE`, `NON_INFERIORITY_OR_EQUIVALENCE`, `NON_INFERIORITY_OR_EQUIVALENCE_LEGACY`, `SUPERIORITY_OR_OTHER`, `SUPERIORITY_OR_OTHER_LEGACY`, and `OTHER` [A5]. Primary eligibility is a positive test for `SUPERIORITY`, not merely exclusion of selected negative codes. The two `SUPERIORITY_OR_OTHER` codes enter only Sensitivity 4. Missing/unknown values and OTHER are excluded.

**Text normalization.** Apply Unicode NFKC, case folding, outer trimming, replacement of hyphen characters U+002D/U+2010/U+2011 by spaces, and collapse repeated whitespace. Preserve parentheses and other qualifiers. Do not remove “log” or other words to force a match.

**Active parameter dictionary.** The normalized aliases below are exhaustive and supported by the original materials or REVIEW. The four added LS variants are reproduced exactly in A5; its approximate frequencies are not treated as exact complete-source counts.

| Family | Accepted normalized aliases | Null |
| --- | --- | ---: |
| Mean difference, final values | `mean difference (final values)` | 0 |
| Mean difference, net | `mean difference (net)` | 0 |
| Least-squares mean difference | `ls mean difference`; `least squares mean difference`; `lsm difference`; `least square mean difference`; `least squares (ls) mean difference`; `difference in least squares means`; `difference in ls means` | 0 |
| Odds ratio | `odds ratio (or)` | 1 |
| Hazard ratio | `hazard ratio (hr)` | 1 |
| Risk ratio | `risk ratio (rr)` | 1 |
| Risk difference | `risk difference (rd)` | 0 |

Unverified shorthand aliases from v1 are removed from the active map. Other labels, including log ratios, generic means, slopes, median differences, and “Cox Proportional Hazard,” remain unmapped/out of scope. No fuzzy matching or inference of scale from values is allowed. Further additions require a new documented pre-outcome protocol version; the implementation cannot add aliases to pass the sample-size gate.

After the same normalization, exclude methods matching the exhaustive whole-word pattern `\b(?:one|1)\s+(?:sided|tailed)\b`. The narrow two-sided t-test sensitivity uses the prespecified normalized label `t test, 2 sided`; its coverage in the full extract is **需核实**, with no invented minimum count. Unknown p-value sidedness is not converted to two-sidedness. The primary screen remains nominal rather than a claim of matched inference.

**Cohort stages and counts.** Apply the following order: unique study identity; results analysis existence; PRIMARY; SUPERIORITY/Boolean conflict check; recognized parameter; TWO_SIDED/95 level; two valid groups; required method/one-sided exclusion; required numerical-token presence; lexical qualification; then post-seal numerical validity. Record all reasons and one first-failing reason in that order.

- **M:** objects passing all categorical/group/method filters and having nonmissing string tokens in all four numerical fields (`paramValue`, both limits, `pValue`). “Nonmissing” uses Section 5's fixed missing-state rules. These tokens need not yet be lexically supported.
- **L:** objects in M whose four tokens all pass the frozen lexical grammar, without numerical conversion or domain/interval comparisons.
- **N:** objects in L passing the fixed post-seal numerical-domain and feasible-CI checks; these form the D/C/U denominator. N is not asserted to be known before sealing.

Before formal sealing, require **L >= 5,000**, **at least 1,000 distinct NCTs represented in L**, and **(M-L)/M <= 0.20**. M=0 fails. These gates use the complete source, the full combined filter, and the frozen dictionary, not the 23,540 old count or products of marginal coverage percentages. Section 9 defines exactly what may be observed. Their current values are **需核实**.

Do not retain v1's second, post-seal 5,000/1,000 or 20% redesign gate on N. Numerical-domain and CI-feasibility exclusions are registered analysis results. Report their counts and actual N even if N is much smaller than L. If N=0, the primary estimand is not estimable; a different study requires an explicit new design, not silent widening of this one.

Distinct analysis objects remain distinct even when their values match. Remove only study-level transport duplicates. Point-estimate containment is not an eligibility condition. No exclusion uses flag status, significance, condition, year, recruitment country, or sponsor identity.

There are no primary adjustment covariates or exposure regression. Parameter family, method label, hypothesis label, and analysis counts per NCT are descriptive. Sponsor names define only Sensitivity 2's clusters. Sponsor class, corporate-parent linkage, FDAAA-era contrasts, patient characteristics, and publication linkage are not adopted; additional fields or mappings would be **需核实**.

## 5. Lexical grammar, precision, and numerical outcome algorithm

中文注释：明确接受 `.04`、`<.001` 和有明确分组依据的千分位格式，裸整数 p 值 `0` 有意保守地记为不确定，数值比较仍只在封存后进行。

**Missing states.** Retain absent key, JSON null, empty/whitespace-only string, and explicit unavailability separately. After case folding/whitespace normalization, unavailable tokens are `na`, `n/a`, `not applicable`, `not available`, `not estimable`, `not calculated`, `ne`, `-`, and `--`. They are outside M and appear in the missingness flow. Numerical zero is not missing. A non-string value in one of the four numerical fields is a structural type failure; do not reconstruct display precision from a JSON floating-point value.

**Frozen lexical grammar.** Trim outer whitespace; normalize `≤` to `<=` and `≥` to `>=`. Apply full-string matching using the following macros, with U/G/NUM expanded rather than treated as literal letters:

```text
U   := (?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)
G   := (?:[1-9][0-9]{0,2}(?:,[0-9]{3})+\.[0-9]+|[1-9][0-9]{0,2}(?:,[0-9]{3}){2,})
NUM := [+-]?(?:U|G)(?:[eE][+-]?[0-9]+)?
PV  := (?:(?:[pP]\s*)?(?:<=|>=|=|<|>)\s*)?NUM
```

Use NUM for the estimate and CI endpoints, and PV for `pValue`. Leading-dot forms `.04`, `<.001`, and `p < .001` are supported; `p .001` and a lone `.` are not. Endpoint comparators are unsupported. Spaces may surround a p comparator but may not occur inside a numerical token.

G accepts valid three-digit comma grouping with an explicit decimal point and fractional digits, or at least two grouping commas in an integer: e.g., `1,250.4`, `1,250.40`, `1,234,567`. A single-comma integer such as `1,250` is deliberately unsupported because the string alone does not establish grouping rather than a decimal-comma convention. `1,25`, `1.250,4`, and irregular grouping are not guessed or repaired. This restriction resolves the review's `1,250.4` example without assuming an undocumented locale. Examples in this section are synthetic grammar illustrations, not inspected study results.

After a grouped token passes G, remove only its validated grouping commas. Preserve the original string and normalized token, including trailing zeros. Commas are never deleted blindly. Percentages, approximate signs, ranges, multiple values, infinities, and free text are unsupported. All lexical success/failure counting occurs before sealing under Section 9; numerical conversion and precision arithmetic occur afterward.

**Precision and domains after sealing.** Use exact base-10 arithmetic, never a float-rendered string. For a point token x, let e be its scientific exponent (zero when absent) and d the number of displayed fractional digits; h=10^(e-d). Define R(x)=[x-h/2,x+h/2], closed at both ends. Thus `.040` has h=0.001, `1,250.40` has h=0.01, and `-1,250.40e-2` has h=0.0001. Leading-zero insertion and validated comma removal do not change h.

A bare/equality-prefixed p value and every inequality cutoff must lie in [0,1]; a negative reported ratio estimate or limit is outside the registered parameter domain. Apply these checks only after sealing. Intersect p rounding sets with [0,1] and ratio rounding sets with [0,infinity). Integer tokens have unit-place precision unless a scientific exponent specifies otherwise.

| Reported p token | Admissible P after domain validation |
| --- | --- |
| bare x or `=x` | R(x) intersect [0,1] |
| `<c` | [0,c) |
| `<=c` | [0,c] |
| `>c` | (c,1] |
| `>=c` | [c,1] |

Inequality cutoffs are literal, not additionally rounded. Retain open/closed endpoints. An empty P, such as `<0`, is invalid after sealing. Do not replace bounds with midpoints, half-cutoffs, or arbitrary epsilons.

**Intentional bare-zero rule.** The integer string `0` produces P=[0,0.5]. Its p decision is therefore indeterminate and cannot generate definite discordance, even if its CI clearly contains or excludes the null. Such a numerically valid row stays in N and contributes to U. This is not a claim that a reporter actually rounded 0.49 to zero: it reflects unidentified precision and deliberately sacrifices sensitivity. Do not reinterpret it as exact mathematical zero, `<0.001`, or evidence of p<0.05. By contrast, `0.000` communicates h=0.001 and P=[0,0.0005]; `<0` is invalid, while `<=0` asserts the singleton {0}. A bare-zero frequency may be reported only after sealing, not as a pre-seal numerical category.

**P-value classification.** Let alpha=0.05. P is definitely significant if every admissible p is less than alpha; definitely nonsignificant if every admissible p is at least alpha; otherwise it is indeterminate. Thus `<0.05` is definitely significant, `<=0.05` and rounded `0.05` are indeterminate, and `>0.05` and `>=0.05` are definitely nonsignificant.

**CI classification.** Let the lower-limit rounding set be B_lo=[l_min,l_max], the upper-limit set B_hi=[u_min,u_max], and the conventional null be nu. Define the feasible set F={(l,u): l in B_lo, u in B_hi, l<=u}. If F is empty, the CI is uninterpretable for the primary denominator. Do not reorder endpoints. Otherwise:

- Definitely excludes the null: `l_min > nu` or `u_max < nu`.
- Definitely contains the null: `min(l_max,u_max) <= nu` and `max(u_min,l_min) >= nu`.
- Otherwise: indeterminate.

These conditions account for overlapping endpoint rounding sets. Equality at an admissible CI boundary counts as containing the null. A displayed endpoint equal to 0 or 1 is not automatically determinate because its rounding set may cross that null.

**Primary states.** Direction A is definitely significant p plus a CI definitely containing the null. Direction B is definitely nonsignificant p plus a CI definitely excluding the null. Their union is D. Matching definite decisions produce C. Every other numerically interpretable combination is U. Missing, unsupported, invalid-domain, or infeasible-CI records are outside N, with separate counts and reasons.

**Containment outcome.** Let the point-estimate rounding set be T=[t_min,t_max]. Among the same N objects, flag the point estimate as outside every compatible CI if `t_max < l_min` or `t_min > u_max`. This flag does not change D, C, U, or eligibility. No requirement of a CI centered on, symmetric about, or necessarily containing the point estimate is imposed.

No actual p value will be recalculated from a CI, standard error, confidence level, or sample size in the registered real-data analyses. Degrees of freedom, CI construction, and missing method details will not be guessed.

## 6. Main analysis, uncertainty, missingness, and decision rule

中文注释：主分析是按分析记录加权的筛查率，按 NCT 处理聚类，预先设定的 1% 只代表筛查负担阈值而不是统计错误率阈值。

**Point estimate and model.** For N>0, fit an intercept-only linear probability model to the binary definite-flag indicator; its intercept is exactly q_hat=D/N. For N=0, report the estimand as not estimable with the exclusion flow; do not fabricate a zero rate. There is no model selection, covariate adjustment, treatment contrast, or subgroup-dependent primary analysis.

Let G be the number of represented NCTs, n_g the number of eligible numerical objects in NCT g, and d_g its definite flags. Before evaluating any variance, require N>0 and G>=2. With N>0 but G<2, report counts and the point estimate, with variance/SE/CI unavailable for insufficient clusters; this is not an implementation failure. For eligible cluster counts, use:

`V_hat = [G/(G−1)] * sum_g (d_g − q_hat*n_g)^2 / N^2`.

Report `SE = sqrt(V_hat)`. For 0<q_hat<1 and V_hat>0, the prespecified model-based 95% interval is:

`expit(logit(q_hat) ± t_(G−1,0.975) * SE/[q_hat*(1−q_hat)])`.

Compute this interval only if at least 20 NCTs contain a definite flag and at least 20 contain a nonflagged eligible object. If this condition fails, q_hat is 0 or 1, or V_hat is zero, report the census rate and counts, mark this model-based interval unavailable, and classify the broader threshold claim as uncertain. A negative or nonfinite computed variance is an implementation failure requiring the deviation process, not a statistical finding. Do not substitute a row-independent binomial interval, add pseudo-events, or report a degenerate interval as assurance. A small/zero flag count is a result, not a reason to redesign. For a secondary binary outcome, apply the same rules to that outcome's event and nonevent counts.

**Meaning of uncertainty.** The proportion in a complete frozen corpus is a finite-population description. The cluster interval is a working-model summary for comparable reporting clusters, assuming independence across NCTs; it is not sampling uncertainty about the already enumerated corpus. The primary interval does not account for sponsor-level dependence; Sensitivity 2 examines dependence by recorded lead-sponsor name. Neither interval corrects missing registry results or method incompatibility, or establishes prevalence among all clinical trials. The rounding-compatibility range in Section 2 is reported separately from this interval.

**Prespecified interpretation.** The substantive screening threshold is delta=0.01, chosen before outcome inspection to represent at least one definite flag per 100 interpretable analysis objects. It is a design choice, not a clinically validated boundary or an expectation derived from the observed data. For the claim that detectable nominal discordance reaches this burden in a comparable reporting process:

- **Supports:** the model-based 95% lower limit is strictly greater than 0.01.
- **Does not support the threshold:** the upper limit is strictly less than 0.01.
- **Uncertain:** the interval includes/touches 0.01, the interval is unavailable under the fixed rule, or unresolved source/classifier validity problems prevent interpretation.

Always state the exact observed census rate even when broader inference is uncertain. “Does not support” does not establish the correctness of unflagged or missing reports. Neither a high flag rate nor a lower confidence bound above 1% establishes an error rate.

**Primary result sentence template:**

> In the frozen ClinicalTrials.gov extract acquired on [manifest acquisition interval; registry dataTimestamp], the pre-seal lexical cohort contained [L] analyses. Among the [N] numerically valid analyses from [G] represented studies, [D] had rounding-robust nominal p–95% CI decision discordance ([100*q_hat]%; NCT-cluster model-based 95% CI [lower, upper], or unavailable under the preregistered insufficient-cluster/sparse-event rule). An additional [U] analyses ([100*U/N]%) were indeterminate because of displayed precision or bounded p-value reporting; the rounding-compatibility range for nominal discordance was [100*D/N, 100*(D+U)/N]%. This [supported / did not support / left uncertain] the prespecified 1% detectable-screening-burden threshold. These flags do not by themselves demonstrate mathematical errors or false-positive trial conclusions.

**Missingness.** Do not impute any p value, estimate, CI, confidence level, hypothesis type, sidedness, or method. Do not transfer values from another analysis object, later record version, journal article, or registry webpage. Provide a complete study/analysis flow and missing/unsupported counts, overall and by the seven parameter families. N and its relation to all primary analyses must be visible in the main results. The attachments establish no formal cell-suppression mechanism; unavailable values will not be assigned a guessed suppression interval. There is no inverse-probability weighting or missing-at-random assumption. Failure to classify a record cannot be counted as concordance.

**Multiplicity.** There is one confirmatory endpoint and one threshold rule; no adjustment is needed for that single prespecified claim. Secondary questions and sensitivity estimates are descriptive, with no significance declarations or subgroup p values. Their intervals, where reported using the same cluster rule, are labeled descriptive and not simultaneous. No sponsor, year, method, or parameter subgroup will replace the primary result because it is more striking.

## 7. Five sensitivity analyses and synthetic controls

中文注释：新增按实测申办方名称聚类的区间对照，替换 v1 的“仅精确 p 值”敏感性，仍严格限制为五项。

Each analysis reports its denominator, NCT count, D/C/U counts, flag proportion, and the appropriate rounding-compatibility range. All are descriptive; none replaces the primary estimand or supplies an additional confirmatory claim.

| No. | Threat | Fixed sensitivity |
| --- | --- | --- |
| 1 | Display truncation instead of nearest rounding | In the unchanged primary N, replace half-place bands by [x-h,x+h]; keep inequality cutoffs literal. No previously excluded object enters. |
| 2 | Dependence among studies with the same lead sponsor | Keep exactly the primary N and q_hat; compare recorded-sponsor-name clustering against NCT clustering under the rule below. |
| 3 | Heterogeneous inferential constructions | Restrict to final-value/net mean differences with normalized method exactly `t test, 2 sided`; do not infer matched CI construction or reconstruct p values. |
| 4 | Historical mixed hypothesis codes | Add `SUPERIORITY_OR_OTHER` and `SUPERIORITY_OR_OTHER_LEGACY`, retaining every other rule and the testedNonInferiority conflict exclusion. Label this population superiority-or-other. |
| 5 | Disproportionate contribution of prolific studies | Use equal NCT weighting, q_T=mean_g(d_g/n_g). For r_g=d_g/n_g, variance is sum_g(r_g-q_T)^2/[G*(G-1)]. The compatible range is [mean_g(d_g/n_g), mean_g((d_g+u_g)/n_g)], not the row-weighted range. |

**Sponsor-key rule.** Read the exact `protocolSection.sponsorCollaboratorsModule.leadSponsor.name` path reported in REVIEW. For a nonempty string, apply NFKC, case folding, trimming, and whitespace collapse; preserve punctuation and legal suffixes. Use the tagged key `('named', normalized_name)`. Missing, null, blank, unavailable, or non-string names get `('missing', nctId)`, a distinct missing key for each NCT, not one pooled Unknown sponsor. Do not infer corporate parents, subsidiaries, mergers, historical aliases, or shared statistical teams. Unobserved entity-resolution mappings are **需核实** and are not used.

Let K be the number of these sponsor-derived clusters, with n_s eligible objects and d_s definite flags in cluster s. If N=0, the estimate is not estimable; if N>0 but K<2, retain the point estimate but do not evaluate a variance/SE/CI. Otherwise compute:

`V_sponsor = [K/(K-1)] * sum_s(d_s-q_hat*n_s)^2/N^2`.

Use the same logit interval with t_(K-1), requiring at least 20 clusters with flags and 20 with nonflags, an interior proportion, and positive variance. Sparse/zero-variance cases are reporting limitations, not opportunities to change clusters or redesign. Primary and sponsor-based intervals use the same point estimate and denominator. Report their widths and whether their positions relative to 1% agree; do not select the more favorable interval. If the primary threshold statement depends on choosing NCT rather than sponsor clustering, explicitly say it is not robust to this dependence specification.

Before sealing, report sponsor-name presence, normalized-name counts, numbers of NCT-specific missing keys, and cluster-size summaries using only metadata/lexical cohorts. After sealing, report the corresponding counts for N. Names are proxies: unmerged aliases and unidentified sponsors can retain dependence, and name matching does not establish true corporate ownership. No sponsor-specific flag league table or sponsor-effect regression is registered.

Empty sensitivity subsets are reported as not estimable; no alternative label or family is substituted. Apply the N>0 and at-least-two-clusters guards to every secondary/sensitivity interval before evaluating its formula, including G>=2 for Sensitivity 5. The former exact-p-only sensitivity is dropped because the primary set-valued parser already handles inequalities explicitly and the review identifies dependence as a more consequential precision threat. Do not add a sixth sensitivity.

**Synthetic negative controls.** Before sealing, generate internally matched two-sided normal and t-based difference estimates and matched log-scale ratio examples, serialize them at varied precisions, and verify no definite discordance when the generating values remain compatible. Include boundary strings `0.05`, `<0.05`, `<=0.05`, `>=0.05`, CI limits displayed at 0/1, scientific notation, integer zero, missing keys, explicit nulls, and unavailable tokens. Add `.04`, `<.001`, `p < .001`, `1,250.40`, and `-1,250.40e-2` as accepted lexical fixtures; `p .001`, `.`, `1,250`, `1,25`, and `1.250,4` as unsupported fixtures. Verify that bare p=`0` remains U with both clearly containing and clearly excluding CIs. Verify `<0` and `2.0` pass syntax yet fail their later p-domain checks, so the pre-seal validator cannot be mistaken for a numerical-validity check.

**Synthetic positive controls.** Independently insert both discordance directions well away from rounding boundaries. For example, null 0 with CI [-0.20,0.40] and p=0.001 must receive Direction A; CI [0.20,0.80] and p=0.20 must receive Direction B. Empty p sets, impossible domains, and infeasible endpoint pairs must reach their exclusion categories, not become flags.

Also use a wholly synthetic exact-test example in which different legitimate test and CI constructions disagree. It is a positive control for the nominal screen and a negative control against interpreting every screen flag as an error; the methodological rationale follows R4.

**Required invariances.** Processing order and transport retries must not change counts. Absent and explicitly null required values must give the same eligibility decision while retaining distinct missingness reasons. Local group IDs reused in different outcomes must never create cross-outcome joins. All four added LS aliases must map to the same family/null as the existing LS label; log-ratio labels must remain excluded. Widening compatible value sets on a fixed valid cohort must not create a new definite discordance. Changing the point estimate within its permitted domain must not change the primary p–CI decision.

There is no clinical negative-control population known a priori to be free of reporting discrepancies. Real-record controls will not be invented.

## 8. Post-seal validation and reporting

中文注释：人工核对采用事先固定的抽样和分类，只解释筛查结果；单人复核不能写成独立双人裁决，也不能反向修改主结局。

After the primary output has been generated and preserved, select up to 50 objects from each of four strata: Direction A, Direction B, C, and U. Within each stratum sort by SHA-256 of `M39-v2-audit-20261128|nctId|i|j` and select the first min(50,stratum size). Do not refill an undersized stratum from another stratum. The maximum manual workload is 200 objects.

First compare extraction and classification with the frozen raw JSON. All explanatory tags about the frozen analysis must derive from comments and group context present in that frozen record. A current public webpage may be consulted after sealing, but information available only in a later/current version belongs in separately labeled version notes; it cannot resolve the frozen record's comparability, even when the numerical values agree. A current webpage never overwrites the frozen source. No paid paper or restricted participant dataset is required.

Use a fixed review form recording: extraction matches source (yes/no/unresolved); classification follows the registered rule (yes/no/unresolved); explicit one-sided testing; differing test/CI constructions; differing comparisons or populations; multiplicity adjustment; nonstandard null; insufficient documentation; and public-record version mismatch. Context tags may coexist. Leave explanations unresolved when documentation is insufficient.

Manual explanations do not delete correctly computed nominal flags or reclassify primary outcomes. A demonstrable parser or implementation defect triggers the deviation process, synthetic regression fixtures, and complete rerunning of the unchanged cohort; never patch only the reviewed cases. Report extraction/rule concordance within the fixed validation sample, not a “true statistical error confirmation rate.” No 90% confirmation target is imposed.

This is single-author review, not independent dual adjudication. AI-assisted implementation or checks, if used, will be disclosed and will not be described as independent human review. Publish the cohort flow, three-state counts, directional and parameter summaries, all five sensitivities, a versioned validator, synthetic fixtures, and a row-level derived audit table keyed to the frozen source. Do not add allegations about named investigators or institutions.

## 9. Pre-seal whitelist, gates, execution, and deviations

中文注释：封存前仅输出列明的结构与词法计数，程序可识别数值字符串的语法但不得计算其大小、显著性或任何 D/C/U 结局。

**Separate entry points.** Use acquisition/integrity, metadata-plus-restricted-lexical, and post-seal numerical-audit entry points. Before sealing, only the first two may access the formal source. A lexical checker may mechanically inspect characters in numerical-field strings solely for the frozen grammar and missingness categories. It may not convert them to magnitudes, construct rounding sets, compare endpoints, or emit tokens or record-level numerical/lexical status. This is an explicit limited exception to v1's blanket wording about numeric-field access, not permission for numerical auditing.

Only the following real-data outputs are authorized before sealing:

| Area | Allowed outputs |
| --- | --- |
| Acquisition | File/page bytes and hashes, timestamps/version responses, totalCount, retrieved/unique NCT counts, duplicate/conflict counts, CRC/parse/missing-page failure counts. |
| Cohort flow | Analysis and distinct-NCT counts after each categorical/presence filter; M, L, distinct NCTs in L, M-L, and (M-L)/M. |
| Fixed labels | Counts for the seven mapped parameter families and their active aliases; total unmapped count; counts for the eight hypothesis enums and missing/unknown; CI side/nominal-level categories; fixed method-filter membership. |
| Group structure | Counts of group-ID lengths, duplicates, unresolved references, and within-outcome duplicate group definitions. |
| Field availability | Per-field absent, null, blank, unavailable, non-string, lexical-supported, and lexical-unsupported counts. |
| Format only | Counts of leading-dot, scientific-notation, validated-grouping, integer, decimal, and comparator forms without cutoffs, signs, magnitudes, or raw examples; these format indicators may overlap. |
| Planned sensitivities | Metadata/lexical row and NCT counts for the fixed t-test subset and historical-label extension; no numerical-validity or flag counts. |
| Sponsor structure | Name presence/missing counts, normalized-name count, NCT-specific missing-key count, per-name NCT/row-count distribution and maximum cluster contribution in the metadata/lexical cohort; no sponsor-by-outcome tabulation. |

Do not export unrecognized free-text parameter/method examples or comments for outcome interpretation; retain only the frozen-map counts and total unmapped/unknown counts. Raw source files remain immutable inputs, not researcher-facing pre-seal diagnostic examples. Error logs must use reason codes and aggregate counts, without raw numerical tokens or failed-record NCT lists.

**Prohibited before sealing:** p-value distributions or cutoffs; counts of p<0.05 or bare p=`0`; estimate/limit values, signs or quantiles; domain-validity counts; empty p-set counts; CI endpoint-order/feasibility counts; null containment; point containment; D/C/U or either discordance direction; any sponsor, parameter, method, year, or other variable crossed with a numerical audit outcome. Nominal CI level 95 is explicitly permitted metadata. No individual study page is opened to interpret results.

Numerical conversion and domain checking of the four audit fields, rounding, CI feasibility, D/C/U, containment, uncertainty calculations, and full numerical audit pipelines may run only on synthetic inputs before sealing. Conversion of `ciPctValue` solely to check the nominal level 95 is an explicit permitted metadata operation, as are the listed aggregate counts. Synthetic generation may use normal/t formulas; real statistics may not be reconstructed. The lexical checker is validated on synthetic cases before it is applied to the real source. Expected outcomes of synthetic controls are locked in advance.

**Mandatory pre-seal report.** Generate `PRESEAL_COUNTS.json` using only the whitelist. It must demonstrate: complete source acceptance; resolved required schema/group semantics; L>=5,000; at least 1,000 NCTs in L; and (M-L)/M<=0.20. Include the source-manifest hash, protocol/dictionary/validator hashes, allowed counts, and pass/fail for each gate. All gates must pass before formal registration. Current complete-source gate values are **需核实**; the supplied review did not calculate the entire combined v2 cohort.

**Seal package.** Preserve this protocol, immutable `SOURCE_MANIFEST.json` and its hash, `PRESEAL_COUNTS.json`, exposure log, exact maps/grammar, schema evidence, synthetic fixtures and expected outcomes, code commit/hash, pinned dependencies, review form, and journal-source evidence. Then record the registration receipt/timestamp. Do not backdate the seal. Journal HTML checks still requiring a human browser stay labeled as such; the verified official PDF fee evidence in Section 10 may be archived without claiming manual browsing occurred.

**After sealing.** Apply the already fixed numerical exclusions to L, compute actual N, and execute the registered main/secondary/sensitivity analyses. Preserve the first outputs and hashes before manual validation. There is no new sample-size or invalid-percentage feasibility test after this numerical processing. Large registered exclusion counts, sparse events, N=0, or unavailable intervals are reported; they do not authorize relaxing inclusion or changing the source. A verified code/source defect still requires correction through the deviation process.

**Deviations.** Maintain append-only `DEVIATIONS.md`: timestamp; old/new versions; exact change and reason; data/outputs already seen; affected scope; and defect correction versus design amendment versus exploratory work. Preserve the original protocol, counts, cohort, and outputs. A bug fix restoring a specified rule requires synthetic regression checks and a whole-cohort rerun, retaining both outputs. Any altered source, grammar, dictionary, eligibility, null, rounding rule, threshold, estimand, or cluster definition requires explicit versioning; changes made after numerical exposure cannot be relabeled as prospective. V1 and this structural review remain in the study record.

**Resources.** Plan a study-by-study streaming implementation with on-disk manifests and NCT/sponsor aggregation, preserving decimal strings. Python 3.12 and ordinary JSON/ZIP/decimal/numerical tools suffice for the planned implementation; versions are pinned at sealing. No GPU, paid API, participant data, or external database server is required. HPC may be used without changing the plan. Do not treat the review's estimated minutes-to-parse as a measured performance result in this environment. Manual validation remains capped at 200 objects.

## 10. Confirmed zero-fee publication routes

中文注释：只保留官方 PDF 可确认普通发表零费用的两刊，403 的 HTML 入口仍标“需人工浏览器核实”，不把未完成的人工核验写成已完成。

Use the ordinary subscription/non-OA route, decline optional paid OA and print color, and prepare grayscale print figures. Official Sage author-guideline PDFs for both journals were retrieved with actual curl HTTP 200 during this revision; both state no fees to submit or publish [R5–R6]. This confirms the standard route described in those documents, not future fee-policy stability or editorial acceptance.

| Priority | Journal | Fee evidence and fit |
| --- | --- | --- |
| 1 | **Clinical Trials** | Official PDF: HTTP 200, no submission/publication fees, optional OA; paid print color is avoidable. Strongest fit for a registry-reporting audit plus a reproducible validator and practical reporting improvements [R5]. |
| 2 | **Statistical Methods in Medical Research** | Official PDF: HTTP 200; explicitly “Access: Subscription,” no submission/publication fees, optional paid OA. Its stated scope includes methodological developments or applications. Fit depends on the rounding-aware audit method, validation, and useful medical-research application, rather than prevalence counting alone; acceptance is uncertain [R6]. |

**Access-status distinction.** The Clinical Trials HTML author-instructions URL returned 403 in REVIEW: **需人工浏览器核实**. The Statistical Methods in Medical Research HTML author-instructions entry also returned 403 during checking: **需人工浏览器核实**. These access failures are not silently treated as successful manual checks. Fee confirmation above rests independently on the accessible official PDF copies. Record the PDF retrieval date/hash in the seal materials and recheck current instructions before submission.

**Removed candidates.** JCE is removed from the submission sequence. Its scope excludes papers primarily for a statistical audience and single-author work where multidisciplinary conduct would have been more appropriate, except exceptional circumstances [R7]; this protocol does not claim an editorial exemption. Accountability in Research is removed because total mandatory charges have not been confirmed; its blocked page remains **需人工浏览器核实** [A5]. Neither is counted as a confirmed route in v2.

If a mandatory fee is introduced, choose another verified zero-fee subscription route rather than assume a waiver. Venue changes must not change the registered estimand or depend on obtaining a dramatic effect. No “first study” novelty claim is established by the candidate memo.

## 11. Evidence and references

中文注释：REVIEW 是本轮结构事实依据，未提供的本机脚本和计数文件仅按报告引用，不能声称已在本环境重新运行。

**Supplied/project evidence:**

- **A1.** `KILLTEST_SPEC.md` (uploaded as `KILLTEST_SPEC(2).md`): feasibility scope and prohibited numerical auditing.
- **A2.** `KILLTEST.md` and `REPORT.md` (uploaded with `(2)` suffixes): original counts, partial download, and conditional feasibility.
- **A3.** `DATA_SOURCES.md` (uploaded as `DATA_SOURCES(2).md`): source route, partial-file timestamps/bytes/hash, and mappings.
- **A4.** `CANDIDATE_M39.md`: motivation only; unverified novelty, effect expectations, and error-rate interpretation are not adopted.
- **A5.** `REVIEW_36.md`: structural review of `PREREG_DRAFT_PRO_v1.md`, including reported checks from `analysis_counts.json`, `count_stream.py`, and `probe36_37.py`. Those three underlying files were not supplied here; their reported observations are accepted as review evidence, not claimed as new local executions. The v1 full text is available from the preceding response.

**Official/methodological evidence:**

- **R1. ClinicalTrials.gov:** [OpenAPI](https://clinicaltrials.gov/api/oas/v2), [metadata](https://clinicaltrials.gov/api/v2/studies/metadata), [enums](https://clinicaltrials.gov/api/v2/studies/enums), [version](https://clinicaltrials.gov/api/v2/version), [API documentation](https://clinicaltrials.gov/data-api/api). Schema existence does not establish full-corpus coverage.
- **R2. ClinicalTrials.gov:** [Statistical Analysis Template](https://cdn.clinicaltrials.gov/documents/results_table_layout/DataEntryTable_StatAnalysisForm.pdf).
- **R3. ClinicalTrials.gov:** [Outcome Measure Data Preparation Checklist](https://cdn.clinicaltrials.gov/documents/data-prep-checklist-om-sa.pdf).
- **R4. Fay MP.** Confidence intervals that match Fisher's exact or Blaker's exact tests. *Biostatistics*. 2010;11:373–374. [DOI](https://doi.org/10.1093/biostatistics/kxp050), [open text](https://pmc.ncbi.nlm.nih.gov/articles/PMC2852239/); also [Two-sided Exact Tests and Matching Confidence Intervals for Discrete Data](https://journal.r-project.org/articles/RJ-2010-008/).
- **R5. Clinical Trials:** [official Sage author-guideline PDF](https://www.sagepub.com/docs/default-source/msg/submission-guidelines_-clinical-trials_-sage-journals.pdf), retrieved with curl HTTP 200; fees on PDF page 1, scope on page 3, color policy on pages 10–11. [HTML entry](https://journals.sagepub.com/author-instructions/ctj): **需人工浏览器核实** after 403.
- **R6. Statistical Methods in Medical Research:** [official Sage author-guideline PDF](https://www.sagepub.com/docs/default-source/msg/submission-guidelines_-statistical-methods-in-medical-research_-sage-journals.pdf), retrieved with curl HTTP 200; subscription/fees on PDF page 2, scope on page 3. [HTML entry](https://journals.sagepub.com/author-instructions/smm): **需人工浏览器核实** after 403.
- **R7. JCE:** [official scope](https://shop.elsevier.com/journals/journal-of-clinical-epidemiology/0895-4356), supporting the reasons for removal, not a v2 journal recommendation.

## 12. Changes from v1

中文注释：下表逐项处置 REVIEW 的问题和子问题，行号沿用报告所引 v1 行号，保留未采纳推断的理由。

Line numbers below are the references used in `REVIEW_36.md` for `PREREG_DRAFT_PRO_v1.md`; they are not v2 line numbers. All four review problem rows are addressed, with their subissues separated. The table distinguishes new evidence from completed full-source checks.

| Review/v1 location | Issue | Decision and concrete v2 treatment |
| --- | --- | --- |
| L56, L240, L288 | Complete acquisition was not unambiguously before sealing | **Accepted.** Section 3 gives a mandatory one-way sequence: complete anonymous source, CRC/page and totalCount checks, frozen manifest/hash, pre-seal report, then registration and numerical auditing. |
| L94–L106, L116, L291 | Old 23,540 count used a weaker filter and missed a legacy noninferiority code | **Accepted.** Section 1 records the flaw; Section 4 uses exact SUPERIORITY and all observed enum semantics. The old count is feasibility evidence only. |
| L94–L106 | Four observed LS-mean-difference aliases were omitted | **Accepted.** Add `Least square mean difference`, `Least Squares (LS) Mean Difference`, `Difference in Least Squares Means`, and `Difference in LS Means` to the fixed normalized map, before numerical access. Approximate review frequencies are not invented as exact counts. |
| L94–L106; user's field-evidence requirement | Some v1 bare ratio aliases were not empirically established | **Tightened.** Keep the seven observed main labels and attested LS variants; remove unverified shorthand from the active map. Unknowns stay unmapped, not fuzzily inferred. |
| L116, L234, L242, L291 | Combined restrictions might fail only after sealing | **Accepted.** Count complete-source M/L and distinct NCTs under all combined rules before sealing. Require L>=5,000 and at least 1,000 NCTs then; do not pretend final numerical N is already known. |
| L124, L140, L292 | Leading-dot decimal syntax was ambiguous | **Accepted.** Explicit full-string grammar accepts `.04`, `<.001`, and `p < .001`; synthetic fixtures lock the behavior. |
| L124, L292 | All comma-containing numbers were rejected | **Accepted with a fixed ambiguity limit.** Accept validated three-digit grouping with an explicit decimal or at least two integer separators, including `1,250.4`; preserve precision. Reject ambiguous single-comma integers and decimal-comma guessing. |
| L126, L140 | Bare p=`0` yields [0,0.5] and cannot generate a definite flag | **Conservative rule retained and made explicit.** Section 5 states that the row contributes to U, even with a clearly containing/excluding CI. No supplied evidence justifies inventing a reporting threshold or exact zero. |
| L238, L242, L292 | The >20% numerical-uninterpretability gate occurred after sealing | **Replaced and moved before sealing.** Gate (M-L)/M<=20% tests only lexical support. A restricted character-only validator emits approved aggregates. Post-seal domain/CI-feasibility losses are registered exclusions, not new feasibility gates. |
| L162, L256–L258 | NCT-only clustering ignores shared-sponsor dependence | **Accepted.** Add recorded-lead-sponsor-name clustered intervals on the same N/q, using the reviewed field and a fixed missing-key policy. Replace the old exact-p-only sensitivity so the total remains five. |
| Field verification table; v1 L74–L88 | Several fields were marked unverified although the review observed them | **Evidence updated.** Distinguish verified subset existence/types from unmeasured full-source coverage, including the six Boolean/comment fields and within-outcome group IDs. No full-corpus 100% claim is made. |
| L256–L258, L279–L282 | Blocked journal HTML pages were treated too confidently | **Accepted; new official evidence obtained.** Keep blocked entries labeled **需人工浏览器核实**. Confirm Clinical Trials and its replacement SMMR from curl-readable HTTP-200 official PDFs; remove unconfirmed Accountability in Research. |
| L257, L279–L282 | JCE's exclusions undermine the proposed single-author/statistical-audit fit | **Accepted.** Remove JCE from the planned sequence instead of claiming exemption; replace with SMMR, whose scope and subscription fees are documented. |
| Other findings: counts/formulas/controls/200-record cap | Review confirmed the core arithmetic and several safeguards | **Retained.** Keep D/N with U in N, F-based CI logic, containment flag, NCT variance, 1% threshold, sparse-event reporting rule, and maximum 200 manual cases. Do not adopt unmeasured parsing-speed claims as benchmarks. |
| L284–L299 | Re-plan list included deferred structural feasibility tests | **Updated.** Section 13 moves structural failures to pre-seal; separates genuine defects from outcome-dependent attrition, sparse events, and modest results that do not permit redesign. |

## 13. Re-plan if:

中文注释：结构性失败必须在封存前处理，封存后的既定排除、稀疏事件和低不一致率按原方案报告，不得借此更换样本或阈值。

**Before sealing, return to design if:**

- A complete anonymous source cannot be obtained within three complete attempts/seven days from the first attempt, or access would require payment, a DUA, account approval, or SSN; the 84.8% prefix is not an alternative formal sample.
- Version observations disagree, acquisition integrity fails, unique-NCT totals do not reconcile, or differing records for one NCT cannot be resolved as exact transport duplication.
- Required field semantics, within-outcome group references, enum handling, or source lexical precision cannot be established from the accepted source and frozen rules.
- The full combined pre-seal lexical cohort has L<5,000, fewer than 1,000 NCTs, M=0, or (M-L)/M>20%. Do not relax the dictionary, grammar, hypothesis labels, sidedness, or thresholds merely to pass.
- The pre-seal program cannot restrict its output to the Section 9 whitelist, or any real numerical audit result/relationship has already been exposed. Document that exposure and redesign transparently before proceeding; do not certify an unexposed seal.
- Completion requires inaccessible data, substantially more manual review than the 200-case cap, or resources outside the single-author workstation/HPC plan.

**At any stage, stop and document a defect or proposed redesign if:**

- Synthetic controls or source validation identify an implementation/source defect. A source defect here means corruption, incomplete/version-inconsistent acquisition, identity conflict, or extraction failure; correctly extracted out-of-domain values or infeasible CIs are registered exclusions, not this trigger. Preserve outputs, establish whether the correction restores a registered rule, and use the Section 9 correction/versioning procedure.
- The project is changed from a nominal-discordance screen into a confirmed-error study requiring undocumented p sidedness, null hypotheses, CI construction, adjustments, or degrees of freedom.
- An investigator proposes changing the source, primary denominator/outcome, grammar, dictionary, null mapping, threshold, rounding rule, or cluster definition after viewing numerical results. Preserve the registered analysis and identify subsequent work as amended or exploratory.
- Both retained venues cease to offer a confirmed zero-fee ordinary route. Re-plan only the publication route; do not revise the analytical result to suit a journal.

**Not a re-planning trigger:** post-seal numerical-domain/CI-feasibility exclusions exceeding 20%; final N falling below 5,000 or represented NCTs below 1,000 after the pre-seal gates passed; N=0; insufficient flagged/nonflagged clusters for an interval; a low or zero flag rate; an interval crossing 1%; no directional imbalance; sponsor clustering changing precision; legitimate explanations for flags; or a result too modest for the preferred journal. Report the actual denominator, exclusions, unavailable estimates/intervals, and registered conclusions. None permits silent cohort expansion or relabeling a post-outcome redesign as preregistered.
