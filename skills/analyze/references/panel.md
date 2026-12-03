# Picking the panel

Three to five experts. `stephen-penman` is always there for accounting, residual income and
implied expectations; a new session also seats `warren-buffett`, whose great, good or gruesome
verdict is round one's first job. Pick the others by what the ten-year record shows: the series
that moved, broke trend or diverged from each other are the signals.

| Signal in the record or the question | Expert |
|---|---|
| Pricing power, durability of returns, maintenance capital, insurance float | `warren-buffett` |
| Goodwill, acquisitions, excess cash, leases or R&D complicate comparable ROIC | `michael-mauboussin` |
| Cash trails earnings, working capital expands, capex rises or shares dilute | `jeff-bezos` |
| Capitalized content, software, development costs or other judgmentally amortized assets | `rockwood` |
| Normalized EBIT/EV, retail unit economics, cyclicality or special situations | `joel-greenblatt` |
| Governance, related parties, an untested bear case or a need for primary verification | `li-lu` |
| Micro-cap discounts, hidden assets, controlling holders or historical analogues | `joekray-mond` |

Each card in `experts/` is an analytical lens with a source basis under `source-files/`. Attribute
new judgments to the panel or its simulated roles; quote the original writers only when the
wording was read at a source anchor this turn (see [discussion.md](discussion.md)).

Record each pick, its role version and a one-line reason in `session.json`. Add an expert
mid-session only when `open_questions` names a gap that only that role covers, and record the
reason the same way.

Who opens is not fixed by role: whoever saw the most consequential thing in the record opens with
it. In a new session that is usually Buffett's verdict and the one scorecard line that most
surprised him, unless an unexplained S1/S2 mismatch has to be settled first.
