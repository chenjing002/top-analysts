# Top Analysts

This repository runs multi-expert equity research on Chinese A-share companies, one question per
round. Expert statements use English, with Chinese accounting terms in parentheses on first use.
Answer the user in their language.

## Start here

Open the relevant workflow from the repository root. Plain-language requests work on any host
with access to the files.

| Request | Workflow |
|---|---|
| Start, continue, or close a company analysis | [Analyze](skills/analyze/SKILL.md) |
| Audit a completed round or review expert proposals | [Observe](skills/observe/SKILL.md) |

| Path | Contents |
|---|---|
| [`experts/`](experts/) | Eight source-based role cards. See the [expert directory](README.md#the-experts) and [role template](experts/_TEMPLATE.md). |
| [`Thinkers/`](Thinkers/README.md) | Reasoning methods to consult when analysis stalls. |
| [`knowledge/`](knowledge/README.md) | Shared facts, methods, hypotheses and the panel [playbook](knowledge/playbook.md), with provenance. |
| [`observer/`](observer/OBSERVER.md) | Review protocol, [tag vocabulary](observer/TAGS.md), the cross-session log and metrics, and versioned proposals for changes to role cards. |
| [`data/`](data/DATA_DICTIONARY.md) | Fact-sheet generator and S1/S2 definitions. |
| [`sessions/`](sessions/SCHEMA.md) | Session and round schema. `sessions/index.json` feeds the site. |
| `site/`, `scripts/` | Static viewer, renderer, index builder, validator, and publishing script. `scripts/data.py` is the query layer over a session's data (`describe`, `concepts`, `get`, `sql`, `duck`, `peek`; results stored as `data/q/<qid>.json` and cited by id), `scripts/calc.py` holds the shared formulas (inputs bound to stored cells; `--emit` stores the evidence item), `scripts/round.py` writes a round turn by turn and checks each turn on write, `scripts/check_round.py` the round gate, `scripts/improve.py` the improvement loop. |
| `source-files/` | Expert source material. Treat it as read-only. |

## Shared rules

- Ground every discussion in the company's long financial record — the full 10-year S1 annual
  blocks and the S2 series over the same recent 10 years (older S2 history back to FY2008 is
  queried only when a live question needs it). A recent quarter is read against the decade that
  produced it, never as the default subject on its own.
- Business before news. A new session's first round judges the business as a whole before any
  recent event: great, good or gruesome; ten-year free cash flow against profit, capex and
  depreciation; DuPont; price against market value, book value, what the book holds, what its
  main assets are worth and the downside floor. The latest quarter is read against that picture, not instead of it.
- Ask, then answer. Discussion turns are short (a few sentences), carry one idea, and end with one
  concrete question to a colleague or the user; rounds stay on one topic.
- Big picture first. Every round and every conclusion leads with the insight that matters for the
  investment judgment — what the business is, what the decade shows, what the price assumes — and
  backs it with a few anchor numbers. Detailed calculations and reconciliations support that story
  in the workpaper; they do not become the discussion unless they change the conclusion.
- Discussion turns read as a group chat: plain, conversational, in clear accessible language.
  Keep them short — a one-line question or concession is a whole turn; a worked argument runs
  longer only when it cannot be split. Explain what each number means in plain words;
  calculations, SQL and source detail go in the round's workpaper, not in the spoken text.
- Any expert may initiate a topic, and the discussion follows the reasoning wherever it leads.
  Record where it went; do not force it back to the opening topic.
- Use expert cards as analytical lenses. Attribute new judgments to the panel or its simulated
  roles. Quote the original writers only when the wording can be verified at a source anchor.
- Separate company evidence, calculations, assumptions, and hypotheses. Label every reported
  number with a source — the stored query id from `scripts/data.py` for anything read from the
  data layer — and cite the inputs to derived numbers. For annual reports, cite the year
  and section actually read. Put missing evidence and unverified channel checks in `open_questions`.
- State the period, tax basis, capital basis, and ownership scope when comparing returns. Penman’s
  RNOA, Mauboussin’s ROIC, and Greenblatt’s tangible-capital return use different definitions.
- S2 amounts are in yuan and the fact sheet converts them to 亿元. S1 amounts are already in 亿元.
  S1 revenue is 营业收入. S2 uses 营业总收入 in ratios and valuation tables and 营业收入 in
  `working_capital` and `reformulated_is`. State which definition you used.
- State the S1 quote date in price claims. Use S2 year-end prices for historical work.
  Treat S2 point values such as `v_per_share` and `v_to_p` as scenarios with fixed inputs.
  For valuation, use the reverse curve (implied growth across required returns) and justify the inputs.
- Use the [proposal process](observer/OBSERVER.md#3-proposals-to-change-an-expert-file) for changes
  to expert role cards. Keep the scope of changes tied to the research or maintenance request.
- Every computed figure comes from a named function in `scripts/calc.py`, its inputs bound to stored
  results (`calc.py --dir <session> … --emit`), or states its formula and inputs in the evidence
  item, so the same formula and the same numbers are used in the chat, the workpaper and the
  checker. `skills/analyze/CHECKLIST.md` lists the rules `scripts/check_round.py` enforces as
  errors; its advisory warnings and the Observer's method checks are in
  `skills/observe/references/round-checks.md`. Method lives in `skills/analyze/references/`, read
  when the question needs it, not as a mandated sequence.
- The system improves itself one round at a time: the Observer tags what it finds, the ingest step
  files it in `observer/log.jsonl`, and recurrence drafts card proposals or playbook entries. Do not
  skip the ingest; a round without it leaves no memory.
- Run `python3 scripts/validate.py` after changing structured project files. Publish only when
  authorized for the session. `scripts/sync.sh` stages the entire working tree and pushes `main`.
