---
name: analyze
description: Start, continue, or close a multi-expert research session on a Chinese A-share company. Use when asked to analyze a company or run another round of an existing panel.
---

# Analyze an A-share company

Read `AGENTS.md` for the shared evidence rules and `sessions/SCHEMA.md` for the output format.
Requests look like `analyze 600519`, `分析 美的集团`, `analyze 600519 --rounds 2`, `analyze continue`.

## Session and round

A **session** is one company, a panel of three to five experts and a run of rounds under
`sessions/<ts_code>/<session_id>/`: fetched data and stored query results in `data/`, a workpaper
per round, the round files, the Observer's notes. A **round** is one question worked as a group
chat: an expert opens with the most consequential thing in the ten-year record, colleagues test it
turn by turn, and the round closes with a conclusion, disagreements, open questions and the next
questions. Round one of a new session judges the business as a whole before any recent event;
later rounds pick up a queued question or whatever the record justifies.

## Tools

| Tool | Use |
|---|---|
| `data/fetch.py <code\|name> --out <session>/data` | raw S1, S2 and DuckDB extras, the one-page fact sheet, `facts.sqlite` |
| `scripts/data.py describe\|concepts\|get\|sql\|duck\|peek <session>` | query the data layer; each result is stored as `data/q/<qid>.json` and cited by id |
| `scripts/calc.py --dir <session> [--from qNN] <fn> k=REF … --emit` | one named formula on bound cells, stored as an evidence item |
| `scripts/round.py new\|turn\|close\|render <session>` | write the round turn by turn, each turn checked on write |
| `scripts/check_round.py <round.json>` | the gate on a hand-written round |
| `scripts/improve.py report\|ingest\|proposals\|prune` | trend table at session start; file the Observer's findings after; list idle rules and playbook entries |
| `scripts/validate.py` · `scripts/sync.sh "<msg>"` | validate; publish when authorized |

Start from `describe` (about 300 tokens) and pull the series the question needs; `factsheet.md` is
an overview, not the input. No web search or filings unless asked; a gap only outside material can
fill goes to `open_questions`.

## Three safeguards the code enforces

1. **Provenance.** Every figure spoken in a turn has an evidence item naming where it lives: a
   stored cell (`q07:raw:cfo@2025`), a stored calc (`q13`), a source locator (`SRC …`), or
   `unverifiable` with the reason. The checker re-resolves references.
2. **Computation.** A derived number comes from a named `scripts/calc.py` function with bound
   inputs, or states formula and inputs; the checker recomputes it.
3. **Confidence and units.** Amounts in 亿. `high` cannot rest on a default (r 8%, g 3%, tax 25%)
   or an estimate.

[CHECKLIST.md](CHECKLIST.md) has the exact rules. A turn or round with errors is not written and
cannot be published. Everything below is method, chosen for the question at hand.

## Method references

Open the one the moment needs.

| Reference | When |
|---|---|
| [session.md](references/session.md) | preparing, continuing, rerunning to test the workflow, publishing, closing |
| [panel.md](references/panel.md) | picking experts from what the record shows |
| [scorecard.md](references/scorecard.md) | a company's first round: business type, cash backing, return driver, price against book and asset worth, cash use, breaks in trend |
| [divergence.md](references/divergence.md) | finding questions: paired lines that should move together and did not, and whose lens owns each |
| [valuation.md](references/valuation.md) | reverse curve, required return, like-for-like, asset worth, floor, cyclicals |
| [discussion.md](references/discussion.md) | chat register, source disclosure, questions, stalls and Thinkers, closing |

A new company's first round usually needs the scorecard and the divergence scan written before
anyone speaks, because the panel reads the decade, not the quarter.

## Defaults

- `stephen-penman` sits on every panel; a new session also seats `warren-buffett` for the great,
  good or gruesome verdict. Pick the others from the record.
- Whoever saw the most consequential thing opens. An unexplained S1/S2 mismatch over 1% on a
  series the story rests on opens round one instead.
- With delegation, one subagent per expert for an independent first read; the exchange runs in
  the main thread. Never an agent per turn. Without delegation, simulate the roles and say so.
- One topic per round; follow the reasoning where it leads and record the move in `where_it_went`.

## After the round

`round.py close`, then the Observe workflow on the exact round inputs, fix what it finds, then
`improve.py ingest` and `improve.py proposals`. A pitfall promoted to the playbook becomes a
`check_round.py` rule only when it is a deterministic truth check about provenance, units,
confidence or scope; method and style lessons go into the matching reference. Report question,
conclusion and confidence, open disagreements, review verdict, next question and the trend line.
Stop after one round unless more were requested.
