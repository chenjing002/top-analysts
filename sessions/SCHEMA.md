# Session storage schema

```
sessions/
  index.json                         built by scripts/build_index.py — the site reads this
  <ts_code>/                         e.g. 600519.SH
    <session_id>/                    e.g. 2026-11-23-01  (date + sequence)
      session.json                   metadata (below)
      data/factsheet.md              evidence sheet from data/fetch.py (S1 + S2, cross-checked)
      data/factsheet.json
      data/facts.sqlite              query layer built by scripts/data.py (not committed; rebuilt on demand)
      data/q/q01.json …              stored query and calc results, cited by id in evidence (committed)
      data/avl_raw.json
      data/workpaper-round-01.md     SQL, series and bridges behind round 1 (not shown in the chat view)
      rounds/round-01.json           one file per round (schema below), written by scripts/round.py
      rounds/round-01.md             rendered by scripts/render_round.py — never hand-edit
      observer/round-01.md           Observer notes on that round, with a ```jsonl log block (observer/TAGS.md)
      summary.md                     written when the session closes
```

## session.json

```json
{
  "session_id": "2026-11-23-01",
  "company": {"ts_code": "600519.SH", "name": "贵州茅台", "industry": "白酒"},
  "started_at": "2026-11-23T10:00:00+08:00",
  "status": "open | closed",
  "user_request": "the user's original request, verbatim",
  "experts": ["stephen-penman", "warren-buffett", "michael-mauboussin"],
  "expert_versions": {"stephen-penman": "1.0", "warren-buffett": "1.0", "michael-mauboussin": "1.0"},
  "expert_selection_reason": {
    "stephen-penman": "accounting and implied expectations",
    "warren-buffett": "durability of pricing power",
    "michael-mauboussin": "comparability of returns on invested capital"
  },
  "data": {"avl_version": "20261121_201610", "duckdb_last_end": "20251231", "factsheet_generated_at": "..."},
  "question_queue": ["candidate questions not yet taken up"],
  "run_purpose": "optional: why this run exists, e.g. a re-run to test workflow changes",
  "run_notes": ["optional: what this run showed about the system, not about the company"],
  "rounds": 1
}
```

## rounds/round-NN.json

One round starts from one opening topic — raised by whichever expert saw it — and the discussion
may evolve from there; `question` records where it started, `where_it_went` records where it led.
Write turns in spoken order. Each number a speaker reports needs an entry in that turn's
`evidence`, with a source and, for a calculation, the formula and inputs. Keep the spoken text
conversational and in plain language, with the working in `data/workpaper-round-NN.md`; turn
length follows the content. A question or reply introducing no new figures can carry an empty
evidence list. Earlier rounds use `opening`, `rebuttal` and `closing` as phase labels. Readers
render all turns in array order.

`scripts/round.py` writes the file: `new` opens it, `turn` appends or replaces one statement and
checks it on write (a turn with checker errors is not written), `close` merges the conclusion
fields and runs the whole-round gate, and each write re-renders `round-NN.md`. A hand-written
file follows the same schema and the same gate.

```json
{
  "round": 1,
  "session_id": "2026-11-23-01",
  "ts_code": "600519.SH",
  "started_at": "...", "ended_at": "...",
  "question": "The opening topic, as the initiating expert put it.",
  "initiated_by": "stephen-penman",
  "why_this_question": "One or two sentences: why it matters now and what raised it — a prior round, or something in the 10-year record.",
  "where_it_went": "Optional: one or two sentences on how the discussion moved beyond the opening topic.",
  "participants": ["stephen-penman", "warren-buffett"],
  "statements": [
    {
      "expert": "stephen-penman",
      "phase": "discussion",
      "timestamp": "...",
      "text": "The statement, in the expert's voice. Markdown allowed.",
      "evidence": [
        {"claim": "RNOA fell from 183% to 123% between FY2023 and FY2025",
         "source": "q03 get rnoa --years 2023-2025", "ref": "q03:rnoa@2023,2025",
         "values": {"2023": 1.83, "2025": 1.228}},
        {"claim": "Implied growth 1.1% at r = 8% on normalized E = 55",
         "source": "derived: calc.implied_growth_re from q04, q05", "id": "q09",
         "calc": {"fn": "implied_growth_re", "args": {"price": "q04:total_mv", "book": "q05:raw:equity_parent@2025",
                  "earnings_next": "q08", "r": 0.08}},
         "formula": "calc.implied_growth_re(price, book, earnings_next, r)",
         "inputs": {"price": 728.62, "book": 420.9, "earnings_next": 55, "r": 0.08}, "result": 0.0107},
        {"claim": "Alumina spot price fell about 40% in 2025",
         "source": "hypothesis (labelled in text)", "unverifiable": "no local commodity price series"}
      ],
      "challenges": [{"to": "warren-buffett", "point": "..."}],
      "concessions": [{"to": "warren-buffett", "point": "..."}],
      "confidence": "high | medium | low",
      "thinker_used": null
    }
  ],
  "disagreements": [
    {"topic": "...", "positions": {"stephen-penman": "...", "warren-buffett": "..."},
     "status": "open | resolved | narrowed", "resolution": "..."}
  ],
  "conclusion": {
    "answer": "The panel's answer to the round question, with the confidence stated.",
    "confidence": "high | medium | low",
    "what_would_change_our_mind": ["..."],
    "open_questions": ["..."]
  },
  "next_question_candidates": ["..."],
  "thinkers_consulted": [
    {"thinker": "richard-hamming", "method": "2.5", "used_for": "..."},
    {"thinker": null, "declined_because": "the open disagreement needs a document, not a method"}
  ],
  "knowledge_candidates": [
    {"kind": "fact | method | hypothesis", "text": "...", "source": "...", "confidence": "high | medium | low"}
  ]
}
```

### Evidence fields and the gate

`scripts/check_round.py` reads every round (see `skills/analyze/CHECKLIST.md`). An item with
`ref` is re-resolved and its `values` must equal the cells it names; an item with `calc` has every
bound input re-resolved and the `scripts/calc.py` function rerun against `inputs` and `result`. Both
count as exact provenance. Without them, the checker verifies `values` (or the figures in `claim`)
against the stored result when the source starts with a query id, and against the session's data
files for bare `S1`/`S2` sources (a warning from 2026-12-02: found, not traced to a row); it
recomputes other `derived:` items from `formula` + `inputs` against `result`. Every 亿, %, × or 元
figure spoken in `text` needs an evidence item in the same turn (or an earlier turn of the round
when quoting a colleague). Fields:

- `ref` — a reference to stored cells, `qNN:COLUMN@ROW` (rows `2016,2025`, a range `2016-2025`,
  `#3`, or keys joined with `+`), or a list of them. Write `{"ref": …, "claim": …}` in the turn
  given to `round.py`; it fills `values` and `source` from the stored result. `{"ref": "qNN"}` for a
  stored calc expands to that calc's whole item. In a `ref` or `calc` item the checked figures
  are `values`, `inputs` and `result`; the claim is a label.
- `calc`, `id` — from `python3 scripts/calc.py --dir SESSION … --emit`: the function, its
  arguments as written (references or numbers) and an optional `formula` (for `expr`) and `pick`;
  `id` is the stored result the item came from, itself a reference for later calcs.
- `values` — the figures as numbers, keyed by anything readable; in 亿 for amounts, decimals for rates.
- `formula`, `inputs`, `result` — for `derived:` sources; the formula is plain arithmetic over the
  input names (`+ - * / ** ( )`, `sum`, `min`, `max`, `abs`), evaluated by `calc.expr`. Prefer
  `calc.py … --emit`, which binds the inputs instead of copying them.
- `unverifiable` — a short reason when the figure cannot be checked locally (an estimate, outside
  data, a document not in the data layer). It must also be labelled in the spoken text.

`thinkers_consulted` carries each method used. The checker's stall signals (open disagreement,
unexplained S1/S2 mismatch, a conclusion repeating the previous round, single-quarter evidence at
high confidence) are information recorded in the metrics, not an obligation; a
`{"thinker": null, "declined_because": …}` entry is optional and says why a signal was set aside.

### Source labels
- `qNN <description>` — a stored query result from `scripts/data.py` (`get`, `sql`, `duck`), in
  `data/q/qNN.json`; the description names the source and series (e.g. `q07 S2 raw:revenue
  FY2016–FY2025`, `q12 duck raw_income single quarters 2025–2026`). Preferred for every figure
  read from the data layer.
- `S1 <block>` — AshareValueLine (e.g. `S1 annual.归母净利润`, `S1 main_business.P`)
- `S2 <table>` — bme.duckdb (e.g. `S2 ratios_annual basis=average`, `S2 reformulated_bs`)
- `AR <year> <section>` — the company's annual report (年度报告), when an expert reads it directly
- `SRC <file> <locator>` — a passage read from `source-files/` in that turn (section, letter year, page or heading)
- `KB <id>` — an entry in `knowledge/`
- `derived: calc.<fn> from qNN` — written by `calc.py --emit` with the `calc` field
- `derived: <formula>` — computed from the above by hand; state the formula

Phrase judgments and hypotheses as the speaker's interpretation. Give verifiable claims a
corresponding source in the same turn's evidence notes.
