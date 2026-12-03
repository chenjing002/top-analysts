# What the Observer checks beyond the gate

The gate (`skills/analyze/CHECKLIST.md`) blocks errors of provenance, computation, units and
confidence. Everything here is advisory: `scripts/check_round.py` prints the lettered items as
warnings, and the Observer judges the rest by reading the round. Each item carries the tag from
`observer/TAGS.md` that the `## Log` line uses; the method the panel should have applied is in the
reference named. Report a miss as a weakness only when it mattered to the round's result.

## Checker warnings

| id | warning | tag | method |
|---|---|---|---|
| D1 | a turn over 110 words | `multi-idea-turn` | discussion.md, chat register |
| D2 | a non-closing turn with no question, or several | `question-discipline` | discussion.md, keep asking |
| D3 | round one's conclusion lacks the great/good/gruesome verdict or the floor | `scorecard-missing` | scorecard.md |
| D4 | round one's workpaper has no paired-line divergence scan with owners | `divergence-unscanned` | divergence.md |
| D5 | round one does not estimate what the main assets are worth (workpaper `calc.revalued_book` or asset-worth section; conclusion sets worth against price) | `asset-worth-missing` | valuation.md |
| R1 | the required return appears at a single rate | `required-return-unargued` | valuation.md, reverse curve |
| T1 | a disagreement closes `open` | `thinker-missed` | Hamming 2.3 (invert) or Tukey 2.5 (bounding) |
| T2 | the S1/S2 cross-check differs over 1% on a series the round cites | `thinker-missed` | Hamming 2.5 (consistency first) |
| T3 | the conclusion overlaps the previous round's by more than 60% | `thinker-missed` | Hamming 2.2 |
| T4 | single-quarter evidence under a high-confidence conclusion | `thinker-missed` | Tukey 2.4 |

References are under `skills/analyze/references/`. The T lines are stall signals, printed as INFO
(not warnings) and recorded per round in `observer/metrics.jsonl` as `stall_signals`, with the
Thinkers the round consulted. They oblige nothing: the panel consults a method when it helps and
records it in `thinkers_consulted`; no decline entry is required. The Observer reads a signal
against the result: `thinker-missed` is logged only when the round stalled on that point (a
disagreement left without a named settling fact, a repeated answer, a one-quarter inference
carried at high confidence) and no method was tried.

Each tag's `route` column in `observer/TAGS.md` says where its lesson goes when it recurs: `gate`
rules are deterministic truth checks and become `check_round.py` errors; the others stay here and
in the reference named, with the playbook carrying the one-line rule. `scripts/improve.py prune`
lists the rules and playbook entries that have gone idle, for the user to retire.

## Discussion, read by the Observer

- A growth rate spoken for a line smaller than about a tenth of revenue, or for a pair whose two
  lines differ by an order of magnitude, carries its absolute change in the same sentence
  (`calc.growth_gap` `excess_a`). [percent-without-base]
- The round's questions span the statements the scan flagged: when a balance-sheet or cash-flow
  excess move ranks among the five largest and nobody asks about it, log the miss; an item the
  round could not reach is the first `next_question_candidates` entry with the pair named (P-021).
  [statement-blind-spot]
- A consequential point raised in a turn (a precedent in the data, a colleague's figure, a test
  someone proposed) is used, answered or carried to `open_questions` /
  `next_question_candidates` by the end of the round; before writing a test or threshold, check
  whether the record already ran it once and say what differs (P-020). [dropped-thread]
- Challenges and concessions made in the text are recorded in `challenges[]` / `concessions[]`.
  [challenge-unrecorded]
- A spoken estimate carries its assumption in the same sentence as the number: a floor names its
  haircut, a cause read from one line item says so, an annualized yield names the part that is
  fair-value marks. The workpaper label is not enough; the spoken figure is what gets quoted.
  [assumption-as-finding]
- A spoken multiplier word (doubled, tripled, quadrupled) is a figure: it needs an evidence item
  with the matching ratio within rounding ("tripled" for 2.66× is a miss). [unsourced-number]
- A role card quoted without the `source-files/` passage having been read in the turn.
  [source-not-opened]

## Financial definitions, read by the Observer

Method in `skills/analyze/references/valuation.md`.

- Operating and financial items separated before any return or valuation: excess cash, trading
  financial assets and their income are financing (Penman §3.1). [cash-split]
- Like for like: if cash leaves the price or the book, its after-tax income leaves the earnings
  (`calc.like_for_like_earnings`); TTM against TTM; pre-raise against pre-raise. [like-for-like]
- 营业利润 is not EBIT: core EBIT or OI rebuilt before an EBIT/EV yield, or the proxy and the gap
  disclosed in the same evidence item. [ebit-proxy]
- The hurdle stated, the answer shown at two other rates, and the one the conclusion uses named.
  [required-return-unargued]
- Cyclicals: a normalized band (`calc.normalized_band`) with the low end tested against the
  hurdle, never a trailing multiple alone. [peak-earnings-normalized]
- One quarter read against the same quarter of prior years and the seasonal base.
  [single-quarter-read]
- Scope stated on every comparison: parent vs total, pre- vs post-bonus shares, 营业收入 vs
  营业总收入, begin vs average basis. [scope-mismatch]
- A floor or write-down percentage names its base and end point (full or tangible book, which
  assets, reaching the price or zero); a magnifier names its base; a figure is paired only with
  the gap it was computed from (P-012, P-017). [like-for-like] [scope-mismatch]
- An asset's worth names its basis, the parent's share and the tax on a sale, and is spoken as an
  estimate; a write-down that reaches the price is not a worth estimate.
  [assumption-as-finding] [scope-mismatch]

## Round-one workflow

In a company's first round the Observer also checks that the scorecard (business type, ten-year
FCF against profit, capex against depreciation, DuPont, price against book and asset worth, floor)
was written before any news topic and that the divergence scan carries an owner per item. A miss is
a weakness with the D3 to D5 tags above; whether the panel reached it unprompted is recorded in the
verdict when the session is a workflow rerun (`run_purpose`).
