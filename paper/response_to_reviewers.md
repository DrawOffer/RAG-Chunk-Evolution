# Response to Reviewers — AIBDCC 2026-C060

**Chunk Recomputation under Real Document Revisions: Measuring Update Cost and Retrieval Quality of Fixed, Recursive, and Content-Defined Chunking**

> Draft prepared for the authors on 2026-10-19, updated 2026-10-20; to be checked and edited by the authors before submission. Section numbers refer to the revised manuscript.

We thank both reviewers for their careful reading and constructive comments. We revised the paper only where a comment required it, plus the minimum needed to stay within six pages; every such page-budget change is listed at the end of this letter. Two versions of the revised manuscript are supplied, a clean version and a marked version. In the marked manuscript, added or revised text is shown in blue; deleted text is not shown, and the deletions are described in the replies below. Most new analyses use the frozen per-article results of the submitted version. For Reviewer 2's comment 1 and Reviewer 1's comment (c) we additionally repeated the cost measurement alone on the frozen texts of all 143 articles at six chunk-length targets per chunker. This run calls no embedding model and reads no labels; at the frozen targets it reproduces the recompute fraction and success status of all 429 article–chunker runs of the submitted version. For Reviewer 1's comment (d) we reran the frozen retrieval once, for fixed-size windows with 32- and 64-token overlap (recursive chunking and CDC at their frozen settings); these are the only new retrieval runs, and their recursive and CDC rows reproduce the frozen per-label recall exactly. No label was changed; the numbers in Tables I and III are unchanged, and in Table II only the last column changed (it now reports the full-cohort grid; Reviewer 2, comment 1). Detailed tables for every new analysis are in our supplementary material (Section S14, cited as "S14" below), which we will gladly provide on request.

---

## Reviewer 1

**General assessment.** *The paper investigates a significant aspect of RAG pipelines … the experimental protocol is well described.*

**Response.** Thank you. We address points (a)–(d) below.

**Comment (a).** *The parameter analysis shows that re-computation cost can change considerably with chunk length, while retrieval recall is evaluated only at the frozen setting. It would be useful to report recall for a few representative parameter configurations as well. If this is not feasible, the authors should simply clarify that the observed cost–quality relationship refers only to the frozen configuration.*

**Response.** We followed the reviewer's alternative and did not run retrieval at further chunk-length targets; the only new retrieval runs vary the overlap of the fixed-size windows (comment d). Section V (RQ3) now states that the recall figures, and hence the cost–quality comparison, refer only to the frozen chunk-length targets and that the parameter grid measures cost alone. The abstract ("at these parameters"; "a cost-only parameter grid") and the conclusion ("at the frozen parameters") are qualified in the same way, and the Limitations now state that retrieval quality was measured only at the frozen chunk-length targets and that overlap was varied only for fixed-size windows.

**Comment (b).** *Please specify the exact splitting rules or implementation used for paragraph, sentence, and character boundaries, especially for Chinese and English.*

**Response.** Section IV (Chunkers) now specifies the rules. All chunkers partition the same canonical text, in which each paragraph, heading, and list item is one whitespace-normalised block and blocks are separated by a blank line. Fixed-size chunking cuts greedy, non-overlapping windows of at most 304 tokens at token start offsets. Recursive chunking keeps a span within its 400-token target and otherwise splits it, in order, at blank lines, line breaks, and Latin or full-width sentence terminators followed by whitespace, falling back to fixed-size token windows; the resulting units are then packed greedily while they fit the target. The rules are identical for both languages. Because Chinese terminators are rarely followed by whitespace, an oversized Chinese block usually falls back to token windows. Such blocks are rare: in a fixed 24-article development subset, 10 of 3,307 blocks exceed the target and 555 of 566 recursive chunks end at a block boundary, so recursive chunking in practice packs whole blocks. In checking this we also corrected the original description: the last fallback is token windows, not character boundaries.

**Comment (c).** *The four CDC failures on Chinese documents deserve slightly more visibility … I suggest reporting the success & failure rate explicitly alongside the main results and briefly discussing this as an operational property of the method, not only as a technical limitation.*

**Response.** Table I now has a success column: CDC succeeded on 58/62 Chinese and 58/58 English primary articles, and fixed-size and recursive chunking on all of them. The abstract now mentions the four failures. A new paragraph in Section V, "CDC failure sensitivity", reports the rates (CDC also succeeded on all 23 diagnostic articles) together with an imputation analysis (see Reviewer 2, comment 2). The "CDC failures" paragraph of Section VI now discusses the failures as an operational property of the method: the pinned CDC fingerprints whitespace-delimited units, so unsegmented Chinese text can yield units longer than its maximum chunk. Deploying it on Chinese therefore requires word segmentation or a fallback splitter, which would change its boundaries and which we did not evaluate. The two baselines fall back to token windows and cannot fail this way. The new cost grid (see Reviewer 2, comment 1) shows how the failure rate depends on the maximum chunk size: on the 62 Chinese primary articles, CDC fails on 2 at a 496-token maximum, 3 at 448, 4 at 400 and at the frozen 352, 6 at 304, and 15 at 256; on the 16 Chinese diagnostic articles it fails on 3, all at 256. No English article and no fixed-size or recursive run failed. Smaller maxima thus reject more unsegmented Chinese text, which is the same operational property (S14).

**Comment (d).** *The fixed-size baseline uses non-overlapping chunks. … I suggest making "non-overlapping fixed-size chunking" explicit whenever conclusions are drawn about this baseline.*

**Response.** Done. The abstract, contribution (iii), the RQ1 results, the "Cost in practice" and grid paragraphs of Section V, the caption of Table I, and the conclusion now say "non-overlapping fixed-size". Because overlap affects both quantities, we also measured fixed-size windows with 32- and 64-token overlap, about 10% and 20% of the 304-token window, close to the overlap fractions of common framework defaults and examples (for instance 200 of 1024 tokens in LlamaIndex's SentenceSplitter and 50 of 500 characters in Chroma's chunking guide); we report two values because the literature gives no agreed optimum. Recursive chunking and CDC stay at their frozen settings, and the encoder, pools, labels, candidate cap and 2048-token budget are unchanged (overlapping text is counted each time it is packed). On the 58 common-success articles per language, the recompute fraction stays within 1.3 points of the non-overlapping windows (Chinese +0.0 and +1.3, English −0.2 and −0.4 points; all intervals include zero), the full and the recomputed embedding input (summed over all 62 Chinese and 58 English articles) grow by 10–11% (32 tokens) and 24–26% (64 tokens), and evidence recall changes by −0.9 [−4.3, +1.7] and +0.0 [−2.6, +2.6] points in Chinese but is lower in English by 3.0 [−7.8, +0.7] and 3.9 [−7.2, −1.1] points, which is consistent with duplicated text consuming the fixed budget. Against the overlapping windows, recursive chunking and CDC still recompute 12.7–19.4 points less, and their recall differences against them lie between +0.9 and +4.0 points (recursive minus overlapping fixed-size in English: +3.2 [+0.0, +7.8] and +4.0 [+0.9, +8.0]). Section V (RQ3) reports this in one sentence, the Limitations state that overlap was varied only for fixed-size windows, and S14 gives the full tables. Overlap therefore does not change the cost ranking and does not raise the fixed-size baseline's recall under a fixed budget.

---

## Reviewer 2

**Originality.** *Measure the cost of block recalculation under real revision, and compare three types of block dividers based on retrieval quality to construct a bilingual benchmark that is both novel and practically relevant.*

**Response.** Thank you. No change was needed.

**Motivation.** *The RAG knowledge base is constantly being revised, and static snapshot evaluations cannot reflect update costs. The problem has clear scientific interest and engineering value.*

**Response.** Thank you. No change was needed.

**Length.** *The content is substantial, and the experiments and analysis are sufficient to support the length of the conference paper.*

**Response.** Thank you. The revised manuscript stays within six pages.

**Title.** *The title accurately reflects the research content, including the main comparative objects and measurement objectives.*

**Response.** Thank you. The title is unchanged.

**Abstract.** *The abstract includes the research questions, methods, main results, and conclusions, providing complete information.*

**Response.** Thank you. We kept the structure of the abstract; it changes only by the qualifiers requested by Reviewer 1 (non-overlapping fixed-size chunking, the four CDC failures, recall at the frozen parameters) and by describing the new full-cohort cost grid (Reviewer 2, comment 1).

**Diagrams, figures, tables and captions.** *The charts are generally clear. Is Table IV necessary since it only contain one line?*

**Response.** No. We removed Table IV and give the three arXivEdits means (94.5%, 81.4%, 80.2%) directly in the text of Section V.

**Text and mathematics.** *The mathematical expression is concise.*

**Response.** Thank you. The notation is unchanged.

**Conclusion.** *The conclusion is carefully summarize the main findings, point out the practical significance and limitations, and avoid excessive extrapolation.*

**Response.** Thank you. The conclusion keeps its wording except for the qualifiers requested by Reviewer 1 and the extension of the grid statement from English to both languages, which the full-cohort grid now supports.

**Comment 1.** *The realized median chunk-length ratio is 1.17 across methods … please add a short discussion or sensitivity analysis showing whether the main ranking remains robust under stricter length matching. At minimum, clarify why a 1.17 ratio is acceptable for the frozen comparison and how it may influence the fixed versus content-aware contrast.*

**Response.** We added both a short explanation and a sensitivity analysis. Parameters were frozen on separate calibration articles, where the 15% criterion was met; we did not retune on the evaluation cohort, to avoid using evaluation data for parameter choice. Section IV now explains, in place of "which we treat as a limitation", that the 1.17 new-version ratio arises mainly because recursive chunks are the longest of the three, or tied for longest, in 101 of 116 articles. In Section V, the paragraph "The content-aware ranking is parameter-dependent" now rests on a full-cohort cost grid instead of the earlier development-sample grid: we repeated the cost measurement (no retrieval) for all primary articles at six targets per chunker (256–496 tokens; for CDC, the maximum chunk length), i.e. 216 target triples per language. At the frozen targets this run reproduces every per-article result of the submitted version. CDC failed at one or more targets on 15 Chinese primary articles (see Reviewer 1, comment c); because each language's grid keeps the same articles at every target, the Chinese grid uses the remaining 47 of 62 articles and the English grid all 58.

1. Length-matched conditions (summarised in the paper; per-condition values in S14). With the median-length ratio at most 1.15 in both versions, 14 English and 15 Chinese target triples remain, and fixed-size chunking recomputes most in all of them: CDC minus fixed spans −16.4 to −13.7 points in English and −16.6 to −6.6 in Chinese, and recursive minus fixed −20.8 to −12.5 and −16.4 to −5.9. The paired interval lies below zero for 57 of the 58 fixed-size contrasts; the exception is Chinese recursive minus fixed at targets 352/448/400 (fixed/recursive/CDC), −5.9 [−13.6, +0.8]. Tightening the gate to 1.10 (6 English and 7 Chinese triples) or 1.05 (3 and 4) leaves every fixed-size interval below zero; at 1.05, CDC minus fixed spans −15.7 to −14.9 (English) and −14.7 to −7.1 (Chinese), and recursive minus fixed −20.8 to −14.0 and −16.4 to −8.3.
2. Across all targets (S14). Fixed-size recomputation varies by less than 4 points in English and 6 in Chinese with its own target (56.5–60.2% and 65.2–70.8%), above the highest value of recursive chunking (46.6% and 61.3%) and of CDC (44.5% and 62.6%) at any target, so no tested length choice reverses the fixed-versus-content-aware contrast in either language.
3. Post hoc per-article subsets (S14). Restricting the frozen primary pool to articles whose own median-length ratio is at most 1.15 (22 Chinese, 23 English) keeps all four fixed-size contrasts negative with intervals excluding zero; for example, CDC minus fixed is −20.3 [−33.4, −7.3] in Chinese and −10.8 [−17.8, −4.6] in English. At 1.10 (10 and 12 articles) all point estimates keep their sign, but three of four intervals include zero.

The same grid gives no setting-independent order of recursive chunking and CDC: among the length-matched triples, CDC minus recursive spans −2.4 to +6.2 points in English and −0.7 to +5.5 in Chinese; no interval lies below zero and 13 of 29 lie above it. We therefore continue to make no claim about recursive versus CDC. In the source-diagnostic cohort (7 English articles; 13 of 16 Chinese articles succeed at every target), fixed-size chunking also recomputes most in every length-matched triple (10 English, 14 Chinese), but most intervals include zero (7 of 20 and 7 of 28 lie below zero; S14).

These are sensitivity conditions, not significance tests: each interval is computed per condition, the conditions share articles and are not independent, no multiplicity correction is applied, and the post hoc subsets select on chunk length rather than outcome. The last column of Table II, which in the submitted version summarised the earlier development-sample grid (12 English and 5 Chinese articles), now reports the ranges of the full-cohort grid over its 15 Chinese and 14 English length-matched settings, so that the table and the text rest on the same evidence; the development-sample ranges remain in S14. The other columns of Table II are unchanged. Because Section V no longer describes the earlier 24-article set, Sections IV and VI now refer to it as the 24-article development subset (Section VI previously said "second-round sensitivity set"). Because the full-cohort grid covers both languages, the abstract, the grid paragraph of Section V, and the conclusion now say that fixed-size chunking has the highest recomputation cost in every length-matched condition, where the submitted version said "every length-matched English condition" of the subset grid (the abstract also no longer says "on a fixed subset"); the Limitations no longer say that the grid covers only a 24-article subset.

**Comment 2.** *Excluding them as NA may introduce selection bias … Please expand this sensitivity check, e.g., report results under several imputation rules … or explicitly discuss the direction of bias.*

**Response.** The new Section V paragraph "CDC failure sensitivity" replaces the single worst-case sentence of the original Section IV. We imputed the four failed Chinese articles under six rules: full re-embedding; the mean, or the size-band mean, of successful Chinese CDC runs; and the same article's recursive, fixed-size, or larger baseline value (S14, paired bootstrap over the 62 articles).

- Chinese CDC minus fixed ranges from −13.5 to −10.1 points, and every interval excludes zero. The most pessimistic rule, full re-embedding, gives −10.1 [−17.9, −2.7].
- CDC minus recursive ranges from −1.6 to +1.9 points, and every interval includes zero.

On the direction of bias: the four failed articles were cheaper than average for the baselines (fixed-size 48.3% vs. 68.4% on the other 58; recursive 46.8% vs. 55.7%). Excluding them raises the fixed-size and recursive means (67.1%→68.4%, 55.2%→55.7%); CDC's values on them are unobserved, which the imputation rules above bracket. Both baselines retrieved all labelled evidence in these articles, so the recall comparison omits only articles on which they were perfect.

**Comment 3.** *The 480 version-level labels were assigned by human annotators but not independently adjudicated. Please report any available inter-annotator agreement, a sample audit, or a brief discussion of how residual annotation error could affect the few-percentage-point recall differences.*

**Response.** The labels were not independently annotated or adjudicated by multiple annotators, so no inter-annotator agreement is available; the Limitations now say so explicitly and report the available audit. An author audited seeded samples of 60 labels from the second and third collection rounds, stratified by language, answer state, and answerability; 57 agreed. All three disagreements were versions labelled unanswerable that did contain relevant information. Such an error removes the label from every chunker's denominator rather than mis-scoring one chunker.

Section V (RQ3) now also discusses how residual error could affect the recall differences. Because all chunkers are scored on the same labels, a label error moves a paired difference only if it changes whether the chunkers agree on that label. All three chunkers retrieved every scorable label in 105 of the 116 articles. One label carries 1/(58m) of a language mean, i.e. 0.4–1.7 points for m ≤ 4 scorable labels in its article, so one or two such errors could shift a difference by about as much as observed. For this reason we do not rank the chunkers by recall and do not claim equivalence.

---

## Changes made only to stay within six pages

No result was removed. Besides deleting Table IV (Reviewer 2), the following passages were shortened; the information remains in the paper unless stated otherwise.

- Figures 1–2: captions shortened (same content); height reduced from 2.9 to 2.4 inches (same data, labels and legend) to make room for the overlap sentence in Section V.
- Section IV (Retrieval): the evidence-recall definition and the phrase "in rank order, into a 2048-input-token budget", both already given in Section III, were removed; the packing rules (skip chunks that do not fit, at most 100 candidates) remain.
- Section IV (Chunkers): "Chunks do not overlap" is now part of the fixed-size rule, since recursive chunking and CDC partition the text losslessly (Reviewer 1, comment b); the sentence on how CDC fails is shortened, and Section VI keeps the mechanism.
- Section V: the sentence "The separate 23-article diagnostic cohort is excluded from the primary analysis" (RQ1) and the sentence "Unanswerable versions remain outside the denominator" (RQ3) were removed; Sections III and IV state both.
- Section VII: the Reproducibility paragraph was shortened (it now also lists the sensitivity analyses), and the two sentences on residual annotation error and equivalence were merged into the new audit sentence (RQ3 keeps "they do not establish equivalence").
