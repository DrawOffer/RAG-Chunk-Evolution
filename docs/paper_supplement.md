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

Two independent parameter grids on the 24 supplement articles: `reports/basic_validation_001.md` (byte-identical replay of the frozen texts, four targets per method, 288 runs, per-document length checks) and `reports/basic_experiments_001.md` (re-rendered snapshots, six targets per method, 432 runs, full list of length-matched conditions). Both show the CDC-versus-recursive order flipping with parameters while fixed-window remains worst in every length-matched English condition.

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

Run folders, manifest hashes and commands: `docs/paper_phases/phase0_freeze_record.md`, `docs/retrieval_diagnostic_001.md`, `docs/automatic_evaluation_002.md`. Current paper tables and Figure 1 regenerate from `reports/paper_summary_002.json` with `scripts/paper_summary.py` and `scripts/paper_figures.py`; Figure 2 remains bound to the frozen controlled-edit run. Full texts, source PDFs, model weights and bulk run products are not distributed with the repository.

## S13. Cost-only external check

The arXivEdits check uses the first numerically consecutive version pair per paper, the frozen tokenizer and chunker settings, and a seeded sample of 30 among 63 eligible development papers. Aggregate results, rejection reasons and limitations are in `reports/arxivedits_cost_check_001.md`; the local run contains per-paper rows and a byte-identical replay. It measures recompute fraction only and is not pooled with the Wikipedia benchmark.
