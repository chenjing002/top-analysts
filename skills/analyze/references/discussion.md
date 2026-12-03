# Running the discussion

The round reads as a group chat: plain, conversational, one idea per turn, and it makes progress
by questions. What follows is how the panel has learned to run it (see also `knowledge/playbook.md`).

## Opening

Give the panel the `describe` output, the workpaper, the data dictionary, relevant company
knowledge and prior rounds; each expert pulls further series with `scripts/data.py` and cites the
stored id. Each speaker has their full role card. When delegation is available, each expert gets
one subagent for an independent first read of the record, returning a short opening note in
parallel; the turn-by-turn exchange then runs in the main thread from those notes and the cards.
Never spawn an agent per turn.

Whoever saw the most consequential thing opens with it: a puzzle, a break in a long series, an
assumption the record contradicts, a question to a specific colleague. Prefer a question about
what the business is and where it is heading over one about how a figure was computed. In later
rounds an expert may pick up a `next_question_candidates` thread, answer a standing objection or
open something new the record justifies, unless the user redirects. Open the round file with
`python3 scripts/round.py new <session> --question "…" --by <opener>`.

## Turn by turn

Share the conversation so far, including the latest turn, before generating the next one. Follow
the inference that matters most to the investment judgment and that someone can test. Keep the
group at the level of business and valuation insight: when a dispute is only about arithmetic, a
definition or a data detail, one speaker states which way it was settled and what it does to the
conclusion (usually nothing), the detail goes to the workpaper, and the chat moves on. Do not
spend more than a turn or two on a point that cannot move the conclusion.

Any panelist can enter, return or sit a point out. Give the person whose premise was challenged
room to answer, drawing on the part of their card that changes how they read this fact. Two
experts may accept the same number and disagree about its cause; let them work out which
observation would distinguish their explanations and check it if the data are available. A
speaker may introduce a hypothesis the card never mentions; keep it provisional until a test
separates it from the alternatives. The discussion may move to an adjacent topic when the
reasoning leads there; follow it and record the move in `where_it_went`. Move on when a point has
a result or further progress depends on a named missing fact.

Write each turn in spoken order with `python3 scripts/round.py turn <session>` (statement JSON on
stdin, or `--expert … --text … --ev REF::CLAIM`). It checks the turn as it is written and refuses
one with errors; resend the fix, or `--replace K` to amend turn K.

## Chat register

Two to four sentences, about 40 to 90 words. A one-line question or concession is a whole turn; a
turn runs longer only when a worked argument cannot be split. Each turn answers the previous one
first, then adds one point with at most one to three rounded numbers and their period. No tables,
formulas, SQL, field names or source codes in `text`; name accounting terms in plain words.
Intermediate arithmetic stays in the workpaper. The turn's `evidence[]` carries one short item per
figure and names what it cites instead of copying it: `{"ref": "q07:raw:cfo@2016,2025", "claim":
"…"}` for stored cells, `{"ref": "q13"}` for a calc stored by `calc.py --emit`. A figure that
cannot be checked locally carries `unverifiable` with the reason. An estimate carries its
assumption in the same sentence as the number: a floor names its haircut, a cause read from one
line item says so, an annualized yield names the part that is fair-value marks. A multiplier word
(doubled, tripled) is a figure and needs an evidence item with the matching ratio.

## Disclose sources progressively

Speakers begin from the role card and the data. When an inference turns on a specific method,
definition or example (Buffett's owner-earnings test, Penman's NOA/NFO split, Li Lu's bear-case
procedure, Bezos's float and free-cash-flow-per-share argument), the speaker opens the matching
file under `source-files/<expert folder>/` listed in the card's source basis, reads the section,
and says in the turn what it changed in the reading of this company. Retrieve only what the point
needs. Cite it as `SRC <file> <section or locator>`. Quote wording only when the passage was read
this turn; otherwise paraphrase and mark it as from the card. If the source does not support the
move, say so and downgrade the claim (P-010; tag `source-not-opened`).

## Keep asking

Every turn except a closing one ends with one question, to a named colleague or to the user when
the answer depends on their horizon, risk tolerance or knowledge, and the next speaker answers it
before adding anything. A good question is single, concrete and answerable from the data or from a
named missing fact ("Is the 2023 rise in fixed assets growth capex or catch-up?", not "What about
capital allocation?"). The sharpest ones name a diverged pair with the gap in percent and 亿 and go
to the owner ([divergence.md](divergence.md)). Each turn should leave something testable: a
prediction, a ratio, the series that would separate two explanations; the next speaker runs the
test or says why it cannot be run locally. Eight to twelve turns per round, one topic at a time;
a new topic is recorded in `where_it_went` or queued for the next round, not run in parallel.

## Stalls and Thinkers

If reasoning stalls despite usable evidence, consult one method in `Thinkers/README.md`, attach its
label in the turn record, and return to verification. The checker prints four stall signals as
information (open disagreement, unexplained S1/S2 mismatch on a cited series, a conclusion
repeating the last round, single-quarter evidence under high confidence). A signal is a prompt,
not an obligation: use a method when it would move the round, record it in `thinkers_consulted`,
and otherwise carry on; a `declined_because` note is optional. The Observer judges the result,
not the ritual.

## Closing

If the conclusion relies on an objection raised in the last turn, give the affected speaker a
chance to answer it or record how the unresolved point limits the answer. Record disagreements as
open, narrowed or resolved with the evidence that shifted them, and challenges and concessions in
`challenges[]` / `concessions[]`. Every consequential point raised in the round is used, answered
or carried to `open_questions` / `next_question_candidates` (P-020). The conclusion covers where
the discussion went, not only the opening topic, and starts with the big picture in two or three
plain sentences: what the business is, what the decade says, what the price implies, the insight
to remember. Then the handful of numbers that anchor it, what would change it, open questions,
ranked next questions (at most three, each single and answerable, the first being what to ask next
round or what the user should tell us), Thinkers consulted and knowledge candidates. Confidence is
the lowest of the evidence the conclusion depends on. Close with `python3 scripts/round.py close
<session>` (conclusion fields as JSON on stdin); it runs the whole-round gate, renders
`round-NN.md` and updates the session. Then update the session's `question_queue`.
