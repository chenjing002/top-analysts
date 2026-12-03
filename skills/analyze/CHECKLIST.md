# Round gate

The deterministic rules every round must meet. `scripts/round.py turn` runs them on each statement
as it is written and refuses one with errors; `scripts/round.py close` runs the whole round;
`scripts/check_round.py <round.json>` checks a hand-written file; `scripts/validate.py` runs it for
every round and `scripts/sync.sh` refuses to publish a round with errors. Every rule here is a
truth check about provenance, computation, units, confidence or schema. Method and style are not
gated: the checker also prints advisory warnings (D, R and T ids) that the Observer reads, listed
in `skills/observe/references/round-checks.md`.

## Provenance

- **N1** (error) A figure whose source is a stored query id (`q07 …`, from `scripts/data.py`) is in
  that result (`data/q/q07.json`) within 1%; a missing id or an absent figure is an error. An item
  with `ref` (filled by `scripts/round.py`) is re-resolved and its `values` equal the cells the
  reference names. A figure with a bare `S1`/`S2` source must exist in the session's
  `factsheet.json`, `avl_raw.json` or `bme_raw.json` within 1%; from sessions dated 2026-12-02 that
  bag match is a warning, because it proves existence, not provenance: cite the id. The checker
  reports the share of evidence items with exact provenance.
- **N4** (error) Every 亿, %, ×, 元 or decimal figure spoken in `text` has an evidence item in that
  turn, or in an earlier turn of the round when quoting a colleague. Round in speech, not in
  evidence. From 2026-12-02 a spoken figure found only by searching the data files is an error.

## Computation

- **N2** (error) A `calc` item (`scripts/calc.py --dir SESSION … --emit`) recomputes: each bound
  input re-resolves to its stored cell, the function reruns to `result` within 1%, and a stored
  calc it chains through recomputes too. It has exact provenance when every input is bound or a
  stated choice (r, g, tax …); a typed input that is in the local data is a warning: bind it. Any
  other `derived:` figure carries `formula` + `inputs` and recomputes to `result` within 1%.
- **N3** (warning) A derived figure without formula and inputs. Add them or mark `unverifiable`
  with the reason.

## Units and confidence

- **U1** (error) Amounts are written in 亿 in English text. "billion" and "million" are errors
  unless they are dollar figures quoted from a source.
- **C1** (error) A turn or conclusion at `high` must not rest on a default or an estimate: r = 8%,
  g = 3%, tax = 25%, "assume", "estimate". Cap at `medium` and say which input would lift it.
- **C2** (warning) A `fact` knowledge candidate at `high` has every figure verified locally;
  otherwise `improve.py` files it as a hypothesis at `low`.

## Schema

`scripts/validate.py` checks every round and session against `sessions/SCHEMA.md`, the playbook
format, the observer log tags and the expert cards. Run it after changing structured files.

## Before the Observer runs

```
python3 scripts/check_round.py sessions/<ts>/<sid>/rounds/round-NN.json
```

Fix every error. Fix the warnings you can and mark the rest `unverifiable` with a reason. Then run
the Observe workflow, then `python3 scripts/improve.py ingest <round.json>` and
`python3 scripts/improve.py proposals`. A recurring observer tag becomes a new rule here only when
its `route` in `observer/TAGS.md` is `gate`, a deterministic truth check of the kinds above; a
method or style lesson goes to the playbook and the matching reference under
`skills/analyze/references/`. `python3 scripts/improve.py prune` lists rules that have stopped
firing so this file can shrink as well as grow.
