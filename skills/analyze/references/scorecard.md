# The business scorecard

A new company's first round judges the business as a whole before any recent event. The scorecard
is that judgment, written at the top of `data/workpaper-round-01.md` before anyone speaks: one line
per question, each with its few anchor numbers over the full ten years, each number read from a
stored query (`scripts/data.py`) or computed by `scripts/calc.py --emit`. It is what the panel
reads; the latest quarter enters round one only if it changes a verdict, otherwise it is queued
for round two.

1. **What kind of business?** Great, good or gruesome (`experts/warren-buffett.md` §3 Step 2):
   compare the ten-year rise in operating profit with the rise in capital it needed (fixed assets
   plus working capital), and whether cash was left for owners.
2. **Does cash back the profit?** Ten-year free cash flow (`calc.fcf`: operating cash flow less
   capex) against net profit (`calc.fcf_conversion`), capex against depreciation and amortization
   (折旧摊销). Say what part of capex looks like maintenance and what part like growth, labelled as
   an estimate (`calc.owner_earnings`).
3. **What drives the return?** DuPont over ten years (`calc.dupont`: net margin × asset turnover ×
   equity multiplier). Add Penman's RNOA, PM and ATO (`calc.rnoa_decomp`) when net operating assets
   are large enough to read; when the sheet suppresses RNOA (net operating assets near zero or
   negative, as with large customer advances), say so and rely on the three-factor DuPont plus the
   operating-margin and working-capital lines.
4. **Is it cheap, what are the main assets worth, and what is the floor?** Market value, book
   value, price to book, earnings yield and free-cash-flow yield at the S1 quote date. Then open
   the book and estimate what the two or three assets that dominate it are worth, on their own
   terms, with the floor and what the price assumes. The method is in
   [valuation.md](valuation.md).
5. **What did management do with the cash?** Ten-year payout, buybacks, issuance and share count.
6. **Where does the story bend or break trend?** About five headline numbers and a one-line
   verdict.
7. **Which paired lines diverged, and whose question is each?** The paired-line divergence scan
   ([divergence.md](divergence.md)) is the round's question menu.

Below the scorecard, keep the supporting series and calculations as a reference appendix. Compute
more only when a live question needs it: de-cumulate quarters, bridge balance-sheet or equity
movements, split growth into price, volume and mix, reconcile S1 to S2. Stop a calculation when
its answer cannot change the conclusion. A bridge that does not close is a finding only if it
affects the story; otherwise note it in the appendix. In later rounds, extend the workpaper with
what the live topic needs and correct earlier derived figures that used non-comparable share
counts or definitions.

After round one, the conclusion states the scorecard verdict in one line each: business type,
cash backing, return driver, cheap or not, what the main assets are worth against the price, and
the floor. The Observer looks for these lines (`scorecard-missing`, `asset-worth-missing` in
`observer/TAGS.md`), and the checker notes their absence as an advisory warning.
