---
name: observe
description: Audit a completed Top Analysts research round or independently review pending proposals to change expert role cards.
---

# Observe a research round

Read `AGENTS.md` and `observer/OBSERVER.md`. Identify the round from the user's request, for
example `observe 600519.SH 2026-11-23-01 1`. Use `observe proposals` for pending role-card changes.

## Review a round

- Resolve the round JSON, the session fact sheet and the participating role cards. Give those inputs
  and `observer/OBSERVER.md` to an independent reviewer when the host supports and authorizes one.
- Run `python3 scripts/check_round.py <round.json>` first and read `observer/log.jsonl` for the
  participating experts' recurring tags: a weakness seen before is reported as recurring, with the
  earlier round named. Spot-check at least three figures the checker could not verify; reopen a
  cited result with `python3 scripts/data.py peek <session> qNN` and pull a series the round did
  not with `get` or `sql`. Note the checker's exact-provenance share in the verdict.
- Write the verdict, evidence spot checks, weaknesses, the tagged `## Log` block and suggested
  next question in `sessions/<ts_code>/<session_id>/observer/round-NN.md`. Every weakness and
  every pattern worth keeping gets one log line with a tag from `observer/TAGS.md`; the note
  says what happened in that turn, in one sentence. Withhold a knowledge candidate with a `drop` line. Do not
  file card proposals by hand: `scripts/improve.py proposals` drafts them when a tag recurs on an
  expert across rounds. Return the verdict, severity of weaknesses, tags logged, and next question.
- Read the advisory checks in [references/round-checks.md](references/round-checks.md): the
  checker's D, R and T warnings, the discussion rules and the financial definitions the gate does
  not compute, each with its tag. Report a miss as a weakness when it mattered to the round's
  result, with the tag; a stall-signal warning the panel declined with a stated reason is judged
  on that reason.
- If an independent reviewer is unavailable, do a self-review and label it as such. Leave any
  proposals pending independent validation. If the inputs are supplied in chat, return the review
  there when the host has no writable checkout.
- Publish a standalone review only when authorized, using `scripts/sync.sh` after checking the
  scope of the changes it will stage. The Analyze workflow handles publishing for reviews run within a round.

## Review proposals

- A `drafting` proposal (written by `scripts/improve.py`) is not reviewable: the orchestrator fills
  Change and Risk from the cited turns and sets `proposed` first.
- Give every `proposed` proposal in the session to one fresh reviewer (a subagent that has not
  read the discussion), with each proposal's target role card and cited rounds or source evidence.
  For each proposal it follows the four validation checks in `observer/OBSERVER.md` and records
  `validated` or `rejected` with the rationale. Leave the status pending if a fresh reviewer or
  the required evidence is unavailable.
- Apply validated edits at once, through the same protocol and its one-change-per-expert-per-session
  limit. Bump the version, record the proposal in the changelog, mark the proposal `applied`, and
  validate the repository. Record the commit hash when one exists. The user audits applied changes
  through the proposal files and `git log`; a change can be reverted by a `correction` proposal.
  Report the proposals filed, validated, rejected, or applied.
