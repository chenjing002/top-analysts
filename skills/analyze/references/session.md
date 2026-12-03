# Session mechanics

How a session is prepared, continued, rerun, published and closed. The output format is in
`sessions/SCHEMA.md`.

## New session

- Run `python3 data/fetch.py <code|name> --out sessions/<ts_code>/<session_id>/data` with a new
  `YYYY-MM-DD-NN` session id. It reads the local JSON of the two data projects, with no network and
  no database: S1 is AshareValueLine
  (`/Users/lin/Desktop/AshareValueLine/_site/api/v1/a_share/companies/<ts_code>.json`), S2 is
  business-model-explorer (`/Users/lin/Desktop/business-model-explorer/build/pages/
  business-model-explorer[-data]/api/v1/companies/<ts_code>.json`; SZ companies sit in the `-data`
  site). Names and codes resolve through the BME `companies.json` index. Outputs: `factsheet.md`,
  `factsheet.json`, the raw copies `avl_raw.json` (S1) and `bme_raw.json` (S2) in yuan as
  published, and `facts.sqlite`, the query layer over all of them (rebuilt on demand, not
  committed). `--years 0` returns every S2 year in the JSON (FY2014 onward).
- Both source folders are build products. The sheet's Sources section states the S1 version and
  quote date and the S2 export time; if either looks stale, say so and rebuild the source project
  before relying on it. If a source file is missing the fetcher says so and the sheet carries that
  source as unavailable; an empty cross-check with one source unavailable is an unperformed check.
  Otherwise use a supplied or existing fact sheet for the same ticker and state its as-of date and
  any missing checks. If no usable sheet exists, ask for the sheet or the data needed.
- Query the data with `scripts/data.py`: `describe <session>` first (sources, coverage,
  cross-check, blocks), then `concepts <session> <pattern>` to find ids by id or Chinese label,
  `get <session> raw:revenue,raw:cfo --years 2016-2025` for series (`--quarters` adds S1 period
  rows and the DuckDB quarterly block), `sql` over the facts table, and `duck` over `bme.duckdb`
  for what the JSON lacks (quarterly 归母净利润, CFO, capex, OI; `std_facts`; `raw_daily_basic`;
  history before FY2014; cumulative within a year, `report_type='1'`, dedupe by `update_flag DESC,
  f_ann_date DESC, _fetched_at DESC`; see `data/DATA_DICTIONARY.md`). Every result is stored as
  `data/q/<qid>.json`; `peek` reopens one. Say so when a figure is not in the local data.
- Read the cross-check first. Resolve or explain any comparable S1/S2 mismatch over 1% that
  touches a series the story rests on, in the round-one workpaper, before the panel speaks. If it
  cannot be explained from the data it becomes the opening topic, because an unexplained mismatch
  taints every series built on it. A mismatch in a series nobody will use is a one-line note.
  Banks, insurers and brokers (`comp_type` 2/3/4/7) have raw S2 statements only: disclose that
  coverage and use S1 plus raw statements with sector-appropriate measures.
- Read `knowledge/playbook.md`, `knowledge/methods/` and the company's `knowledge/facts/` and
  `knowledge/hypotheses/` files if present; cite entries as `KB F-…`, `KB M-…`, `P-…`. Run
  `python3 scripts/improve.py report` and show the trend table to the user: it lists recurring
  weaknesses to avoid this round and any proposals waiting (`drafting` ones are yours to fill).
- Write `session.json` with the user's request verbatim, the selected expert slugs and versions,
  and a one-line reason for each pick.

## Rerun to test the workflow

When a company is analysed again after changes to the workflow or role cards, start a fresh
session id and delete the superseded session only when the user asks. Record `run_purpose` and the
git revision of the workflow files in `session.json`, and compare the new rounds with the old on
the dimensions the user named (Observer weaknesses, knowledge cited, exact-provenance share, data
tokens loaded, whether the panel reached the scorecard unprompted). Run-level notes on how the
system performed go in `run_notes`, not in the chat.

## Continue

Choose the most recent open session for the named company, or the only open session. Resolve
ambiguity when several companies have open sessions and none was named. Read the session and the
prior rounds. An open session with zero rounds follows the first-round pattern. A later round that
continues an earlier thread skips the experts' first reads; spawn them again only when the round
opens a new topic.

## Publish, report, close

- For an authorized publication, check that the changes to be staged are in scope, then run
  `scripts/sync.sh "<ts_code> <session_id> round NN: <question>"`. It renders, rebuilds the
  session index, validates, commits and pushes. The live link after deployment is
  `https://chenjing002.github.io/top-analysts/#/<ts_code>/<session_id>`.
- Report the question, conclusion and confidence, open disagreements, review verdict and next
  question. Stop after one round unless the user requested more; `--rounds N` requests N rounds.
- When the user closes a session, write `summary.md` with each round's result, remaining
  verification and any skipped steps. Capture supported knowledge using `knowledge/README.md`,
  set the session status to `closed`, and publish the closing changes if authorized. Review any
  pending proposals through the Observe workflow.
- If the host lacks a writable checkout, return the findings and review in the chat and name the
  artifact steps that could not run.
