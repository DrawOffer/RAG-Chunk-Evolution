"""Deterministic exact-character correspondence, with explicit unresolved regions.

Released labels propose candidates; they never establish equality. This is an
auditable heuristic, not human ground truth or a semantic change detector.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass
from difflib import SequenceMatcher

from .model import Document, Span, mask_spans

ALIGNMENT_VERSION = "exact_anchors_v1"
MAX_DIFF_PRODUCT = 100_000_000


@dataclass(frozen=True)
class Anchor:
    old: Span
    new: Span
    kind: str


@dataclass
class Alignment:
    old_to_new: list[int | None]
    new_to_old: list[int | None]
    labels: list[str | None]
    moves: list[Anchor]
    ambiguous_old: list[Span]
    ambiguous_new: list[Span]
    diagnostics: dict

    def runs(self):
        result = []
        i = 0
        while i < len(self.old_to_new):
            j = self.old_to_new[i]
            if j is None:
                i += 1
                continue
            end = i + 1
            while (
                end < len(self.old_to_new)
                and self.old_to_new[end] == j + end - i
                and self.labels[end] == self.labels[i]
            ):
                end += 1
            result.append({"old": [i, end], "new": [j, j + end - i], "kind": self.labels[i]})
            i = end
        return result

    def comparable_gaps(self):
        return [
            (i, j)
            for i, j in enumerate(self.old_to_new[1:], 1)
            if j is not None and self.old_to_new[i - 1] == j - 1
        ]

    def trace(self):
        return {
            "version": ALIGNMENT_VERSION,
            "exact_runs": self.runs(),
            "unmatched_old": [vars(s) for s in mask_spans([j is None for j in self.old_to_new])],
            "unmatched_new": [vars(s) for s in mask_spans([i is None for i in self.new_to_old])],
            "moves": [{"old": vars(a.old), "new": vars(a.new), "kind": a.kind} for a in self.moves],
            "ambiguous_old": [vars(s) for s in self.ambiguous_old],
            "ambiguous_new": [vars(s) for s in self.ambiguous_new],
            "diagnostics": self.diagnostics,
        }


def _indexed(text, spans):
    result = defaultdict(list)
    for span in spans:
        if len(span):
            result[text[span.start : span.end]].append(span)
    return result


def _hint_anchors(old, new, hints):
    old_units, new_units = {u.id: u for u in old.sentences}, {u.id: u for u in new.sentences}
    graph = defaultdict(set)
    for a, b in hints:
        if a not in old_units or b not in new_units:
            raise ValueError("Alignment hint references missing unit")
        graph[(0, a)].add((1, b))
        graph[(1, b)].add((0, a))
    candidates, groups, visited = [], [], set()
    for root in sorted(graph):
        if root in visited:
            continue
        pending, component = [root], set()
        while pending:
            node = pending.pop()
            if node in component:
                continue
            component.add(node)
            pending.extend(sorted(graph[node] - component, reverse=True))
        visited |= component
        left = sorted((old_units[x] for side, x in component if side == 0), key=lambda u: u.span)
        right = sorted((new_units[x] for side, x in component if side == 1), key=lambda u: u.span)
        a = Span(left[0].span.start, left[-1].span.end)
        b = Span(right[0].span.start, right[-1].span.end)
        # Reject components whose bounding interval silently includes unrelated sentences.
        contiguous = all(u in left for u in old.sentences if a.start <= u.span.start < a.end)
        contiguous &= all(u in right for u in new.sentences if b.start <= u.span.start < b.end)
        exact = contiguous and len(a) > 0 and old.text[a.start : a.end] == new.text[b.start : b.end]
        groups.append(
            {
                "old_ids": [u.id for u in left],
                "new_ids": [u.id for u in right],
                "old_span": [a.start, a.end],
                "new_span": [b.start, b.end],
                "contiguous": contiguous,
                "exact_text": exact,
            }
        )
        if exact:
            candidates.append(Anchor(a, b, "hint_exact_group"))
    return candidates, groups


def _backbone(anchors):
    """Maximum-character noncrossing subsequence; deterministic earlier-position tie break."""
    ordered = sorted(anchors, key=lambda a: (a.old.start, a.new.start, a.kind))
    scores, parents = [], []
    for i, anchor in enumerate(ordered):
        score, parent = len(anchor.old), None
        for j in range(i):
            prior = ordered[j]
            if prior.old.end <= anchor.old.start and prior.new.end <= anchor.new.start:
                candidate = scores[j] + len(anchor.old)
                if candidate > score:
                    score, parent = candidate, j
        scores.append(score)
        parents.append(parent)
    if not ordered:
        return []
    cursor = max(range(len(ordered)), key=lambda i: scores[i])
    result = []
    while cursor is not None:
        result.append(ordered[cursor])
        cursor = parents[cursor]
    return list(reversed(result))


def align(old: Document, new: Document, hints=()) -> Alignment:
    a, b = old.text, new.text
    forward, reverse, labels = [None] * len(a), [None] * len(b), [None] * len(a)
    candidates, groups = _hint_anchors(old, new, hints)
    if a == b:
        return Alignment(
            list(range(len(a))),
            list(range(len(b))),
            ["identity"] * len(a),
            [],
            [],
            [],
            {
                "identity": True,
                "hint_groups": groups,
                "skipped_diff_regions": [],
                "auto_ground_truth": False,
            },
        )
    repeated_old, repeated_new = [], []
    for old_spans, new_spans, kind in [
        (old.paragraphs, new.paragraphs, "unique_paragraph"),
        ([u.span for u in old.sentences], [u.span for u in new.sentences], "unique_sentence"),
    ]:
        left, right = _indexed(a, old_spans), _indexed(b, new_spans)
        for value in sorted(left.keys() & right.keys()):
            if len(left[value]) == len(right[value]) == 1:
                candidates.append(Anchor(left[value][0], right[value][0], kind))
            else:
                repeated_old.extend(left[value])
                repeated_new.extend(right[value])

    def assign(x, y, length, kind):
        if a[x : x + length] != b[y : y + length]:
            raise AssertionError("Non-exact alignment candidate")
        for k in range(length):
            if forward[x + k] is not None or reverse[y + k] is not None:
                raise AssertionError("Alignment is not injective")
            forward[x + k], reverse[y + k], labels[x + k] = y + k, x + k, kind

    accepted = []
    priority = {"hint_exact_group": 0, "unique_paragraph": 1, "unique_sentence": 2}
    for candidate in sorted(
        candidates, key=lambda c: (-len(c.old), priority[c.kind], c.old.start, c.new.start)
    ):
        if all(x is None for x in forward[candidate.old.start : candidate.old.end]) and all(
            x is None for x in reverse[candidate.new.start : candidate.new.end]
        ):
            assign(candidate.old.start, candidate.new.start, len(candidate.old), candidate.kind)
            accepted.append(candidate)

    # Longer unique context or an exact released hint can resolve a repeated sentence.
    ambiguous_a = [False] * len(a)
    ambiguous_b = [False] * len(b)
    for span in repeated_old:
        for i in range(span.start, span.end):
            ambiguous_a[i] |= forward[i] is None
    for span in repeated_new:
        for j in range(span.start, span.end):
            ambiguous_b[j] |= reverse[j] is None
    backbone = _backbone(accepted)
    moves = [anchor for anchor in accepted if anchor not in backbone]
    skipped = []

    def diff_region(start_a, end_a, start_b, end_b, kind):
        if (end_a - start_a) * (end_b - start_b) > MAX_DIFF_PRODUCT:
            skipped.append(
                {
                    "old": [start_a, end_a],
                    "new": [start_b, end_b],
                    "reason": "character_diff_product_limit",
                }
            )
            for i in range(start_a, end_a):
                ambiguous_a[i] |= forward[i] is None
            for j in range(start_b, end_b):
                ambiguous_b[j] |= reverse[j] is None
        else:
            # Different-side sentinels prevent rematching anchors/ambiguous occurrences.
            left = [
                a[i] if forward[i] is None and not ambiguous_a[i] else ("old", i)
                for i in range(start_a, end_a)
            ]
            right = [
                b[j] if reverse[j] is None and not ambiguous_b[j] else ("new", j)
                for j in range(start_b, end_b)
            ]
            for match in SequenceMatcher(None, left, right, autojunk=False).get_matching_blocks():
                if match.size:
                    assign(start_a + match.a, start_b + match.b, match.size, kind)

    previous_a = previous_b = 0
    used_hint_regions = 0
    for anchor in [*backbone, Anchor(Span(len(a), len(a)), Span(len(b), len(b)), "end")]:
        end_a, end_b = anchor.old.start, anchor.new.start
        # Non-exact many-to-many groups only constrain local diff search. Retain
        # a monotonic subset inside each exact backbone gap, then compare actual
        # characters; a released hint itself never marks any character unchanged.
        local = []
        for group in groups:
            x, y = Span(*group["old_span"]), Span(*group["new_span"])
            if (
                group["contiguous"]
                and not group["exact_text"]
                and len(x)
                and len(y)
                and previous_a <= x.start < x.end <= end_a
                and previous_b <= y.start < y.end <= end_b
            ):
                local.append(Anchor(x, y, "hint_diff_region"))
        cursor_a, cursor_b = previous_a, previous_b
        for region in _backbone(local):
            diff_region(cursor_a, region.old.start, cursor_b, region.new.start, "char_diff")
            diff_region(
                region.old.start, region.old.end, region.new.start, region.new.end, "hint_char_diff"
            )
            cursor_a, cursor_b = region.old.end, region.new.end
            used_hint_regions += 1
        diff_region(cursor_a, end_a, cursor_b, end_b, "char_diff")
        previous_a, previous_b = anchor.old.end, anchor.new.end

    # Pure block permutations may relocate only generated/retained whitespace seams.
    # Apply solely when ALL remaining characters are whitespace, with equal multisets.
    rest_a = [i for i, j in enumerate(forward) if j is None]
    rest_b = [j for j, i in enumerate(reverse) if i is None]
    separator_pairs = 0
    if (
        moves
        and all(a[i].isspace() and not ambiguous_a[i] for i in rest_a)
        and all(b[j].isspace() and not ambiguous_b[j] for j in rest_b)
        and Counter(a[i] for i in rest_a) == Counter(b[j] for j in rest_b)
    ):
        locations = defaultdict(list)
        for j in reversed(rest_b):
            locations[b[j]].append(j)
        for i in rest_a:
            assign(i, locations[a[i]].pop(), 1, "move_whitespace_occurrence")
            separator_pairs += 1

    for i, j in enumerate(forward):
        if j is not None and (reverse[j] != i or a[i] != b[j]):
            raise AssertionError("Exact alignment invariant failed")
    return Alignment(
        forward,
        reverse,
        labels,
        moves,
        mask_spans(ambiguous_a),
        mask_spans(ambiguous_b),
        {
            "identity": False,
            "hint_groups": groups,
            "accepted_anchors": len(accepted),
            "backbone_anchors": len(backbone),
            "skipped_diff_regions": skipped,
            "move_whitespace_pairs": separator_pairs,
            "used_nonexact_hint_regions": used_hint_regions,
            "auto_ground_truth": False,
            "max_diff_product": MAX_DIFF_PRODUCT,
        },
    )
