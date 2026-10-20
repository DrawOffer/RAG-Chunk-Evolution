# Supplementary Material (not part of the six-page PDF)

Companion to the AIBDCC 2026 submission. Everything here is derived from files already in this repository; the six-page paper cites this document by URL (anonymised during review). Sections are filled in during phase 4 (see `docs/paper_phases/phase4_writing.md`).

## S1. Metric definitions (v0.2)

Full definitions of ER, RER_compute, RER_coverage, UAF, URBC and propagation radius, and which of them are reported as NA and why: `docs/metric_definitions.md`. Hand-computed contract results: `reports/core_metric_contracts_001.md`.

The current public benchmark identity list is `reports/paper_benchmark_ids_002.md/json`: 149 revision pairs (120 primary, 23 source-diagnostic and 6 calibration), with revision URLs and frozen canonical-text hashes but no article text.

## S2. Source selection and contamination handling

Selection rules, size bands, isolation between comparison, calibration and earlier exposed articles: `docs/revision_dataset_requirements.md`, `reports/comparison_001.md` (§样本与参数), `docs/decision_log.md` D030–D032 (source contamination timeline) and D036 (supplement acquisition).

## S3. Chunker configuration and length calibration

Parameters chosen on six independent calibration articles (fixed 304, recursive 400, CDC 176/352, cap 512, no overlap); calibration and comparison-cohort median chunk-length ratios: `reports/comparison_001.md`, `reports/supplement_experiment_001.md`.

## S3b. Chunk-length sensitivity

Two independent parameter grids on the 24 supplement articles: `reports/basic_validation_001.md` (byte-identical replay of the frozen texts, four targets per method, 288 runs, per-document length checks) and `reports/basic_experiments_001.md` (re-rendered snapshots, six targets per method, 432 runs, full list of length-matched conditions). Both show the CDC-versus-recursive order flipping with parameters while fixed-window remains worst in every length-matched English condition. The camera-ready revision adds a cost-only grid with six targets per chunker on all 143 paper articles (S14, `reports/review_sensitivity_001.md`); these two grids remain development-sample results.

## S4. Full-cohort results including CDC failures

Table 1 with all documents (failed CDC rows as NA) and the four CDC failure cases (whitespace-free units of 403--550 tokenizer units exceeding the 352 internal cap): generated from `reports/paper_summary_002.json` (`primary.table1_full`, `primary.chunk_failures`).

## S5. Source-uncertain diagnostic cohort

Twenty-three articles (16 Chinese, 7 English) with unresolved source reservations, kept in a separate retrieval pool: `reports/paper_summary_002.json` (`diagnostic`) and `reports/supplement_experiment_002.md` (§来源疑点组).

## S6. Size-band strata

Language × band × method recompute fractions with document counts (descriptive only): `reports/paper_summary_002.json` (`primary.by_size_band`).

## S7. Controlled edits (402 cases)

Design of the 384 controlled edits and 6 no-op controls on six articles; per-position and per-size results behind Figure 2: `reports/revision_coverage_001.md`; calibrated rerun recorded in `reports/comparison_001.md` (§方法运行与失败).

## S8. Mechanism evidence

Literal-existence check (whole new chunks found verbatim in the old text but absent from the old chunk cache): `reports/basic_experiments_001.md` §5. Three arXiv revision pairs audited chunk by chunk (boundary propagation, deletion seams, extraction loss): `reports/revision_case_1309_7626_001.md`, `reports/revision_followup_002.md`, `reports/update_amplification_pilot_001.md`.

## S9. Retrieval miss diagnosis

The 11 misses in the common pool mapped to 4 question versions with budget and rank explanations: `reports/supplement_experiment_001.md` (§检索漏检检查) and its JSON.

## S10. KARA integration probes

Six native-behaviour probes and the integration blockers: `docs/kara_integration_assessment_001.md`, `manifests/kara_assessment_001.json`.

## S11. Label review and spot check

All three batches now have independent model review. The retrospective review of the original 52 questions used the same validation contract as the later batches and accepted 102/104 version labels; the two revise judgments are listed in `reports/comparison_label_review_001.md/json`. In accordance with the frozen protocol, this review records acceptance only: no label is modified and retrieval is not rerun.

Sampling and summary script: `scripts/label_spot_check.py`. The scale-up check (`reports/label_spot_check_002.md`, seed 20260925) sampled 20 version labels per language from 304 labels in the added primary cohort, stratified by answer state and answerability. The author agreed with 39/40 (en 20/20, zh 19/20); all 26 answerable labels agreed and 1 of 14 unanswerable labels disagreed because relevant information was present. This check also reports agreement only; labels are not modified and no experiment is rerun. The earlier 20-item check remains in `reports/label_spot_check_001.md`.

## S12. Reproduction

Run folders, manifest hashes and commands: `docs/paper_phases/phase0_freeze_record.md`, `docs/retrieval_diagnostic_001.md`, `docs/automatic_evaluation_002.md`. Current paper tables and Figure 1 regenerate from `reports/paper_summary_002.json` with `scripts/paper_summary.py` and `scripts/paper_figures.py`; Figure 2 remains bound to the frozen controlled-edit run. The reviewer-requested checks in S14 regenerate with `scripts/review_response_analysis.py`, and the full-cohort cost grid with `scripts/review_sensitivity.py grid` followed by `scripts/review_sensitivity_report.py` (see `docs/paper_reproduction.md`). Full texts, source PDFs, model weights and bulk run products are not distributed with the repository.

## S13. Cost-only external check

The arXivEdits check uses the first numerically consecutive version pair per paper, the frozen tokenizer and chunker settings, and a seeded sample of 30 among 63 eligible development papers. Aggregate results, rejection reasons and limitations are in `reports/arxivedits_cost_check_001.md`; the local run contains per-paper rows and a byte-identical replay. It measures recompute fraction only and is not pooled with the Wikipedia benchmark.

## S14. Reviewer-requested sensitivity checks (camera-ready revision)

Numbers come from two reports. `reports/review_response_001.md/json` reads only frozen outputs (no model call, no new chunking or retrieval run, no label change); imputed values there are scenarios, not measurements. `reports/review_overlap_002.md/json` renders the overlap retrieval rerun (plan `configs/review_sensitivity_002.json`; the only new retrieval). `reports/review_sensitivity_001.md/json` renders the full-cohort cost grid `runs/review_sensitivity_grid_001` (plan `configs/review_sensitivity_001.json`), which re-chunks the frozen texts of all 143 articles at new settings and measures recompute fraction only: no embedding model, retrieval or label is used, and at the frozen targets it reproduces all 429 per-article results of `paper_summary_002`. Its section 9 lists every grid number cited in the paper or the response letter with its JSON key.

**Recursive rules in practice.** On re-rendered snapshots of the 24 sensitivity-set revision pairs (48 versions; 46 match the frozen text hash), canonical texts contain no single line breaks, so the line-break level never fires. Inside blocks, 144 of 1,316 Chinese sentence terminators and 2,399 of 2,722 English terminators are followed by whitespace. Only 10 of 3,307 blocks exceed the 400-token recursive target, and 555 of 566 recursive chunks end at a block boundary.

**CDC success and imputation (paper Sec. V, "CDC failure sensitivity").** CDC succeeded on 58/62 Chinese and 58/58 English primary articles and on all 16 Chinese and 7 English diagnostic articles; fixed-size and recursive chunking succeeded everywhere. For the 62 Chinese primary articles (paired bootstrap over articles, 2,000 resamples, seed 20260911):

| Rule for the 4 failures | Articles | CDC mean (%) | CDC − fixed [95% CI] | CDC − recursive [95% CI] |
| --- | ---: | ---: | ---: | ---: |
| Exclude (frozen Table II) | 58 | 54.0 | −14.4 [−21.5, −7.9] | −1.7 [−6.8, +3.7] |
| Full re-embedding (R = 1) | 62 | 57.0 | −10.1 [−17.9, −2.7] | +1.9 [−4.1, +8.1] |
| Mean of successful Chinese CDC | 62 | 54.0 | −13.1 [−19.8, −6.8] | −1.1 [−6.6, +4.2] |
| Size-band mean of successful Chinese CDC | 62 | 54.3 | −12.8 [−19.4, −6.6] | −0.8 [−6.1, +4.4] |
| Same article's recursive value | 62 | 53.6 | −13.5 [−19.9, −7.4] | −1.6 [−6.7, +3.5] |
| Same article's fixed-size value | 62 | 53.7 | −13.4 [−19.8, −7.3] | −1.5 [−6.7, +3.6] |
| Same article's larger baseline value | 62 | 53.8 | −13.3 [−19.6, −7.2] | −1.3 [−6.5, +3.8] |

The four failed articles averaged 48.3% (fixed-size) and 46.8% (recursive) recomputation versus 68.4% and 55.7% on the other 58, and both baselines scored recall 1 on them.

**Full-cohort cost grid (paper Sec. V, "The content-aware ranking is parameter-dependent").** Six targets per chunker (256–496 tokens; for CDC the maximum chunk length, minimum half of it), all 6×6×6 = 216 target triples per group, on every primary and diagnostic article; no retuning. A group's grid keeps only the articles that succeeded for every chunker at every target, so 15 primary and 3 diagnostic Chinese articles on which CDC failed at one or more targets are excluded (failures stay NA). Gates apply to the larger of the old- and new-version document-balanced median-length ratios. Paired bootstrap over articles (2,000 resamples, seed 20260911) is computed per condition; conditions share articles and are not independent, and no multiplicity correction is applied, so these are sensitivity conditions, not significance tests.

Recompute fraction over the six targets (range of the per-target means):

| Group | Articles (all targets / attempted) | Fixed (%) | Recursive (%) | CDC (%) | Fixed minimum above both maxima |
| --- | ---: | --- | --- | --- | --- |
| Primary Chinese | 47/62 | 65.2–70.8 | 46.6–61.3 | 47.8–62.6 | yes |
| Primary English | 58/58 | 56.5–60.2 | 33.0–46.6 | 41.1–44.5 | yes |
| Diagnostic Chinese | 13/16 | 65.6–70.7 | 48.2–63.2 | 52.2–66.8 | no (CDC maximum 66.8) |
| Diagnostic English | 7/7 | 45.0–51.9 | 22.0–37.4 | 25.7–44.1 | yes |

| Group | Gate | Settings | Fixed highest | CDC − fixed (pp) | Recursive − fixed (pp) | Fixed contrasts with CI < 0 | CDC − recursive (pp) | CDC − recursive CI > 0 / < 0 |
| --- | --- | ---: | ---: | --- | --- | ---: | --- | --- |
| Primary Chinese | ≤1.15 | 15 | 15 | −16.6 to −6.6 | −16.4 to −5.9 | 29/30 | −0.7 to +5.5 | 6 / 0 |
| Primary Chinese | ≤1.10 | 7 | 7 | −14.7 to −6.6 | −16.4 to −8.3 | 14/14 | −0.7 to +5.5 | 3 / 0 |
| Primary Chinese | ≤1.05 | 4 | 4 | −14.7 to −7.1 | −16.4 to −8.3 | 8/8 | +0.3 to +5.5 | 2 / 0 |
| Primary English | ≤1.15 | 14 | 14 | −16.4 to −13.7 | −20.8 to −12.5 | 28/28 | −2.4 to +6.2 | 7 / 0 |
| Primary English | ≤1.10 | 6 | 6 | −15.7 to −14.2 | −20.8 to −13.6 | 12/12 | −2.2 to +6.0 | 4 / 0 |
| Primary English | ≤1.05 | 3 | 3 | −15.7 to −14.9 | −20.8 to −14.0 | 6/6 | −1.8 to +6.0 | 2 / 0 |
| Diagnostic Chinese | ≤1.15 | 14 | 14 | −13.9 to −1.8 | −17.9 to −5.1 | 7/28 | −4.6 to +6.9 | 1 / 0 |
| Diagnostic Chinese | ≤1.10 | 8 | 8 | −11.1 to −1.8 | −17.3 to −5.1 | 2/16 | −4.6 to +6.9 | 1 / 0 |
| Diagnostic Chinese | ≤1.05 | 4 | 4 | −11.1 to −1.8 | −17.3 to −5.1 | 2/8 | −4.6 to +6.9 | 1 / 0 |
| Diagnostic English | ≤1.15 | 10 | 10 | −15.7 to −1.3 | −18.8 to −7.7 | 7/20 | −3.4 to +8.8 | 0 / 0 |
| Diagnostic English | ≤1.10 | 2 | 2 | −15.7 to −15.7 | −13.7 to −12.3 | 3/4 | −3.4 to −2.1 | 0 / 0 |
| Diagnostic English | ≤1.05 | 1 | 1 | −15.7 to −15.7 | −13.7 to −13.7 | 1/2 | −2.1 to −2.1 | 0 / 0 |

In the primary cohort the only fixed-size contrast whose interval does not lie below zero is Chinese recursive − fixed at targets 352/448/400 (fixed/recursive/CDC): −5.9 [−13.6, +0.8]; it drops out at the 1.10 gate. Summed over the two primary languages, 57 of 58 fixed-size contrasts at ≤1.15 and all at ≤1.10 (26) and ≤1.05 (14) have intervals below zero; for CDC − recursive, 13 of 29 intervals at ≤1.15 lie above zero and none below. Per-condition rows are in `reports/review_sensitivity_001.md` §4.

CDC failures (whitespace-delimited unit longer than the maximum; fixed-size, recursive and the overlap variant never failed; no English article failed):

| CDC failures by maximum chunk length | 256 | 304 | 352 | 400 | 448 | 496 | Articles excluded from the grid |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Primary Chinese | 15 | 6 | 4 | 4 | 3 | 2 | 15 |
| Diagnostic Chinese | 3 | 0 | 0 | 0 | 0 | 0 | 3 |

**Overlapping fixed-size windows, cost from the grid (64-token overlap; response R1-d).** Fixed-size 304-token windows with up to 64 tokens shared with the previous window; recursive and CDC at their frozen settings. Overlap − fixed and the two input ratios use all articles; recursive / CDC − overlap use the frozen common-success articles. Ratios are overlap over non-overlapping fixed-size totals of full new-version and of recomputed input tokens.

| Group | Articles | Fixed 304 (%) | Fixed 304 + overlap 64 (%) | Overlap − fixed [95% CI] | Full input ratio | Recomputed input ratio | Recursive − overlap [95% CI] | CDC − overlap [95% CI] |
| --- | ---: | ---: | ---: | --- | ---: | ---: | --- | --- |
| Primary Chinese | 62 | 67.1 | 68.1 | +1.0 [−0.5, +2.5] | 1.242 | 1.256 | −14.0 [−20.8, −7.6] (n = 58) | −15.7 [−22.4, −9.4] (n = 58) |
| Primary English | 58 | 57.4 | 57.0 | −0.4 [−2.1, +1.1] | 1.255 | 1.238 | −19.2 [−25.9, −12.5] (n = 58) | −14.2 [−20.3, −8.7] (n = 58) |
| Diagnostic Chinese | 16 | 70.8 | 72.3 | +1.4 [−1.8, +5.0] | 1.247 | 1.253 | −9.9 [−20.4, −2.0] (n = 16) | −11.6 [−20.7, −3.6] (n = 16) |
| Diagnostic English | 7 | 45.0 | 46.4 | +1.3 [−2.3, +5.4] | 1.249 | 1.271 | −11.1 [−36.2, +6.1] (n = 7) | −10.5 [−26.4, +1.5] (n = 7) |

**Overlapping fixed-size windows, retrieval (paper Sec. V, RQ3; response R1-d; plan `configs/review_sensitivity_002.json`, report `reports/review_overlap_002.md`).** Frozen BGE-M3 retrieval rerun on the primary cohort for fixed-size 304-token windows sharing up to 32 or 64 tokens (about 10% and 20% of the window) with the previous window; recursive chunking and CDC at their frozen settings; same pools, labels, candidate cap and 2048-token budget, with overlapping text counted each time it is packed. The recursive and CDC rows reproduce the frozen recall exactly, per label (1,888 label rows over both retrieval pools per condition) and per article–chunker (236 rows, recall and recompute fraction), with 0 mismatches, which checks the execution environment (Apple M4, MPS, float32). Paired over the 58 common-success articles per language (2,000 resamples, seed 20260911); input ratios over all fixed-size articles (62 Chinese, 58 English).

| Overlap | Language | Recall overlap / non-overlap (%) | Δ recall [95% CI] | Articles down / up | Recompute overlap / non-overlap (%) | Δ recompute [95% CI] | Full input ratio | Recomputed input ratio |
| --- | --- | --- | --- | --- | --- | --- | ---: | ---: |
| 32 | Chinese | 96.6 / 97.4 | −0.9 [−4.3, +1.7] | 2 / 1 | 68.4 / 68.4 | +0.0 [−1.4, +1.4] | 1.106 | 1.104 |
| 32 | English | 93.7 / 96.7 | −3.0 [−7.8, +0.7] | 5 / 1 | 57.3 / 57.4 | −0.2 [−1.3, +0.9] | 1.112 | 1.107 |
| 64 | Chinese | 97.4 / 97.4 | +0.0 [−2.6, +2.6] | 1 / 1 | 69.7 / 68.4 | +1.3 [−0.4, +2.9] | 1.242 | 1.256 |
| 64 | English | 92.8 / 96.7 | −3.9 [−7.2, −1.1] | 6 / 0 | 57.0 / 57.4 | −0.4 [−2.1, +1.1] | 1.255 | 1.238 |

Within each overlap condition (paired, percentage points):

| Overlap | Language | Contrast | Δ recompute [95% CI] | Δ recall [95% CI] |
| --- | --- | --- | --- | --- |
| 32 | Chinese | Recursive minus fixed+overlap | −12.7 [−19.7, −6.4] | +1.7 [−1.7, +5.2] |
| 32 | Chinese | CDC minus fixed+overlap | −14.4 [−21.4, −7.8] | +1.7 [−1.7, +5.2] |
| 32 | English | Recursive minus fixed+overlap | −19.4 [−26.2, −13.0] | +3.2 [+0.0, +7.8] |
| 32 | English | CDC minus fixed+overlap | −14.5 [−20.5, −9.0] | +1.3 [−2.4, +6.2] |
| 64 | Chinese | Recursive minus fixed+overlap | −14.0 [−20.8, −7.6] | +0.9 [−1.7, +4.3] |
| 64 | Chinese | CDC minus fixed+overlap | −15.7 [−22.4, −9.4] | +0.9 [−1.7, +4.3] |
| 64 | English | Recursive minus fixed+overlap | −19.2 [−25.9, −12.5] | +4.0 [+0.9, +8.0] |
| 64 | English | CDC minus fixed+overlap | −14.2 [−20.3, −8.7] | +2.2 [−0.6, +5.3] |

CDC minus recursive is unchanged from Table II (both are frozen rows). The paper reports the recompute band (within 1.3 points), the input growth (10–26%: full input +10.6 to +25.5%, recomputed input +10.4 to +25.6%) and the English recall change (−3.0 and −3.9 points) in Sec. V; the lower English recall is consistent with duplicated text consuming the fixed budget, an interpretation rather than a measured mechanism. Overlap was varied for fixed-size windows only.

**Development-sample grids (earlier, 24-article second-round set; retained, not replaced).** Two earlier grids cover this set: the byte-identical replay with four targets per chunker (`reports/basic_validation_001`, the source of the submitted Table II's last column; the revision replaces that column with the full-cohort ranges above, and `paper/figures_data.json` keeps both under `table2_sensitivity_ranges_pp` and `development_grid_ranges_pp`) and the re-rendered six-target grid below (`reports/basic_experiments_001`). Recursive chunks are the longest of the three, or tied for longest, in 51/58 Chinese and 50/58 English common-success articles. In the 6×6×6 re-rendered grid (12 English, 5 Chinese primary articles; summary hash-bound to `reports/basic_experiments_001.json`), fixed-size recomputation over its six targets spans 67.4–75.1% (English) and 47.7–56.8% (Chinese); recursive spans 34.1–61.9% and 32.8–43.7%; CDC spans 46.4–56.5% and 27.8–50.7%. Gates apply to the larger of the old- and new-version median ratios:

| Group | Gate | Settings | CDC − fixed (pp) | Recursive − fixed (pp) | Fixed highest |
| --- | --- | ---: | --- | --- | ---: |
| English | ≤1.15 | 10 | −24.6 to −11.0 | −29.2 to −10.0 | 10 |
| English | ≤1.10 | 5 | −24.6 to −11.0 | −29.2 to −13.6 | 5 |
| English | ≤1.05 | 2 | −24.6 to −22.7 | −29.2 to −28.1 | 2 |
| Chinese | ≤1.15 | 18 | −12.3 to +3.0 | −13.1 to −3.9 | 14 |
| Chinese | ≤1.10 | 7 | −12.3 to +3.0 | −13.1 to −3.9 | 3 |
| Chinese | ≤1.05 | 1 | −3.9 | −13.1 | 1 |

**Post hoc per-article subsets (response R2-1, point 3; not in the paper).** Subsets of the frozen primary common-success pool, selected on each article's new-version median chunk-length ratio, not on outcomes:

| Language | Ratio limit | Articles | CDC − fixed [95% CI] | Recursive − fixed [95% CI] |
| --- | --- | ---: | --- | --- |
| Chinese | none | 58 | −14.4 [−21.5, −7.9] | −12.7 [−19.7, −6.2] |
| Chinese | ≤1.15 | 22 | −20.3 [−33.4, −7.3] | −17.4 [−31.0, −5.1] |
| Chinese | ≤1.10 | 10 | −9.8 [−29.1, +3.9] | −7.8 [−28.0, +7.4] |
| English | none | 58 | −14.7 [−20.5, −9.2] | −19.6 [−26.2, −13.2] |
| English | ≤1.15 | 23 | −10.8 [−17.8, −4.6] | −17.3 [−26.5, −8.7] |
| English | ≤1.10 | 12 | −5.1 [−12.4, +1.2] | −10.5 [−19.4, −2.8] |
| English | ≤1.05 | 4 | −11.3 [−22.5, −0.0] | −13.9 [−27.6, −0.1] |

**Label error.** All three chunkers retrieved every scorable label in 54/58 Chinese and 51/58 English common-success articles; recall differed between chunkers in 3 Chinese and 5 English articles. With m ≤ 4 scorable labels per article, one label weighs 1/(58m) of a language mean (0.43–1.72 points). The author audits in S11 cover 60 labels from the second and third rounds (57 agree); all three disagreements are unanswerable labels whose versions contain relevant information. No inter-annotator agreement exists because labels were not multiply annotated.

