# Response to Reviewers — AIBDCC 2026-C060

> E-mail text (sent as one e-mail answering both reviewers). Canonical plain-text copy: `paper/response_to_reviewers_email.txt`. Only changes made in the revised manuscript are described (D059).

Dear AIBDCC 2026 Program Committee,

Please find attached the revised version of our paper C060, "Chunk Recomputation under Real Document Revisions: Measuring Update Cost and Retrieval Quality of Fixed, Recursive, and Content-Defined Chunking", in two versions: AIBDCC2026-C060-revised-marked.pdf, in which added or revised text is shown in blue, and AIBDCC2026-C060-revised-clean.pdf, the clean final version.

We thank both reviewers for their positive assessment and constructive comments. Our responses to the individual points follow; section numbers refer to the revised manuscript.

## Reviewer 1

(a) Retrieval recall evaluated only at the frozen setting.
We followed the reviewer's suggested alternative. Section V (RQ3) now states that the recall figures, and hence the cost–quality comparison, refer only to the frozen chunk-length targets and that the parameter grid measures cost alone. The abstract, the conclusion and the Limitations are qualified in the same way.

(b) Exact splitting rules for Chinese and English.
Section IV (Chunkers) now specifies the rules. All chunkers partition the same canonical text, in which each paragraph, heading and list item is one whitespace-normalised block and blocks are separated by a blank line. Fixed-size chunking cuts greedy, non-overlapping windows of at most 304 tokens at token start offsets. Recursive chunking keeps a span within its 400-token target and otherwise splits it, in order, at blank lines, line breaks, and Latin or full-width sentence terminators followed by whitespace, falling back to fixed-size token windows; the units are then packed greedily while they fit the target. The rules are the same for both languages; because Chinese terminators are rarely followed by whitespace, oversized Chinese blocks usually fall back to token windows. Such blocks are rare: in a fixed 24-article development subset, 555 of 566 recursive chunks end at a block boundary. This also corrects the submitted description, which named character boundaries as the last fallback.

(c) Visibility of the four CDC failures.
Table I now reports the number of successfully chunked articles per method (CDC 58/62 Chinese and 58/58 English; the baselines never failed), and the abstract mentions the failures. A new paragraph in Section V ("CDC failure sensitivity") reports the success rates together with an imputation analysis (see Reviewer 2, comment 2). Section VI now discusses the failures as an operational property of CDC: it fingerprints whitespace-delimited units, so unsegmented Chinese text needs word segmentation or a fallback splitter, which would change its boundaries and was not evaluated.

(d) Non-overlapping fixed-size chunking.
The abstract, contribution (iii), the RQ1 results, the "Cost in practice" and grid paragraphs of Section V, the caption of Table I and the conclusion now say "non-overlapping fixed-size". In addition, we evaluated fixed-size windows that share 32 or 64 tokens (about 10% and 20% of the window) with the previous window, with recursive chunking and CDC at their frozen settings. These windows recompute within 1.3 percentage points of the non-overlapping windows but embed 10–26% more input; English recall is 3.0 and 3.9 points lower (95% intervals [−7.8, +0.7] and [−7.2, −1.1]), consistent with duplicated text consuming the fixed retrieval budget, and Chinese recall changes by −0.9 and +0.0 points (Section V, RQ3). The Limitations state that overlap was varied only for fixed-size windows.

## Reviewer 2

Table IV.
We removed Table IV and give its three means (94.5%, 81.4% and 80.2%) in the text of Section V.

Comment 1 (median chunk-length ratio of 1.17).
Section IV now explains that the ratio arises mainly because recursive chunks are the longest, or tied for longest, in 101 of 116 articles; the parameters were chosen on separate calibration articles and were not retuned on the evaluation cohort. As a sensitivity analysis, Section V now repeats the cost measurement for all primary articles at six targets per chunker (256–496 tokens; for CDC, the maximum chunk length), using the 47 Chinese articles on which CDC never failed. In all 14 English and 15 Chinese length-matched settings (median-length ratio at most 1.15 in both versions), non-overlapping fixed-size chunking has the highest recomputation cost, by 13.7–16.4 (English) and 6.6–16.6 (Chinese) points against CDC; 57 of the 58 per-setting intervals of its two contrasts lie below zero, and all do under stricter gates of 1.10 and 1.05. The order of recursive chunking and CDC, by contrast, changes sign across settings, so we make no claim about it. The last column of Table II now reports the ranges of this full-cohort grid, and the abstract and conclusion state the result for both languages.

Comment 2 (selection bias from excluding the CDC failures).
The new Section V paragraph "CDC failure sensitivity" imputes the four failed Chinese articles under six rules: full re-embedding; the overall or size-band mean of successful Chinese CDC runs; and the article's fixed-size, recursive or larger baseline value. Chinese CDC minus fixed stays between −13.5 and −10.1 points with every interval below zero (full re-embedding: [−17.9, −2.7]), and CDC minus recursive between −1.6 and +1.9 with every interval including zero. On the direction of bias, the failed articles were cheaper than average for the baselines (fixed-size 48.3% vs. 68.4%), and both baselines retrieved all labelled evidence in them.

Comment 3 (label adjudication).
The labels were not annotated by multiple annotators, so inter-annotator agreement is unavailable; the Limitations now state this and report an author's audit of 60 seeded, stratified labels, of which 57 agreed. All three disagreements were versions labelled unanswerable that did contain relevant information, which removes a label from every chunker's denominator. Section V (RQ3) now adds how residual errors could affect the recall differences: all three chunkers retrieved every scorable label in 105 of 116 articles, and one label carries 0.4–1.7 points of a language mean, so one or two errors could shift a difference by as much as observed; we therefore do not rank the chunkers by recall.

To stay within six pages, a few sentences and caption details that repeated information given elsewhere were removed and Figures 1–3 were reduced in height; no result was removed.

Thank you again for the reviewers' time and helpful comments.

Best regards,
[Name], on behalf of all authors
[Affiliation]
[E-mail]
