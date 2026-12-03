# Valuation: what the price assumes, what the assets are worth, where the floor is

Every figure here comes from a `scripts/calc.py` function with inputs bound to stored cells
(`--dir <session> --from qNN … --emit`), so the chat, the workpaper and the checker use the same
number. Named functions are given with each method.

## Separate operating from financing first

Take excess cash, trading financial assets, interest-bearing debt and their income out of
operations before any return or valuation (Penman §3.1; `calc.net_cash`,
`calc.enterprise_value`, `calc.leverage_equation`). Parked cash is worth about face value and its
carry is not core profit (playbook P-007). Tag when missed: `cash-split`.

## The reverse curve, not a point value

A required return is an input to argue, not a constant. State the hurdle, show the implied growth
(`calc.implied_growth_re`, equity basis; `calc.implied_growth_reoi`, operations basis) or the
implied return (`calc.implied_return_re`, `calc.zero_growth_return`) at two other rates, and say
which one the conclusion uses. S2 point values such as `v_per_share` and `v_to_p` are scenarios
with fixed inputs (r 8%, g 3%, tax 25%); a finding that rests on one of those defaults is at most
`medium` confidence, and the turn says which input would lift it. Tags: `required-return-unargued`,
`default-confidence`.

## Like for like

If cash leaves the price or the book, its after-tax income leaves the earnings
(`calc.like_for_like_earnings`, `calc.after_tax`). TTM against TTM, pre-raise against pre-raise,
parent against parent, pre-bonus shares against pre-bonus shares, 营业收入 against 营业收入. State
the scope on every comparison (`scope-mismatch`), and pair a figure only with the gap it was
computed from (P-012, P-017). 营业利润 is not EBIT: rebuild core EBIT or operating income before an
EBIT/EV yield (`calc.ebit_ev_yield`, `calc.greenblatt_roc`), or disclose the proxy and the gap in
the same evidence item (`ebit-proxy`).

## Cyclicals and windfalls

Never a trailing multiple alone. Bracket a normal band from the annual series
(`calc.normalized_band`) and test the low end against the hurdle (P-005). One quarter proves
nothing: read it against the same quarter of prior years and the seasonal base before inferring
(`single-quarter-read`), and keep sequential and year-on-year windows in separate sentences
(`window-conflation`).

## What the main assets are worth

Book is what the assets cost, not what they would fetch. Take the two or three assets that make up
most of it (the full balance sheet is in the data layer) and estimate each on its own terms, naming
the basis:

- listed stakes and trading assets at market price;
- investment property at its rent over a stated yield;
- land and inventory at current selling prices less the cost to finish and sell;
- an operating subsidiary or associate at a stated multiple of its own earnings;
- fixed assets at what they earn when that is below the hurdle.

Use the parent's share and take the tax due on a sale off any gain. `calc.revalued_book` turns the
list into a revalued book; set it against market value and say which asset the gap rests on. Each
worth is an estimate (medium confidence at most) spoken as one, with its basis in the same
sentence, and the note or price that would confirm it goes to `open_questions`. A write-down that
reaches the price is not a worth estimate: it says how wrong book must be, not how wrong it is
(`assumption-as-finding`, `asset-worth-missing`).

## The floor

Net cash plus tangible assets, with the haircut stated. A floor or write-down percentage names its
base and its end point: full book or tangible book, over which assets, and whether it reaches the
price or zero. A magnifier names its base (EV over market cap, assets over book, 1% of assets over
market cap); do not speak two in one round without saying which is which. Say whether the floor
protects the downside, then end with what the price assumes (the reverse curve above).

## Confidence

Use the lowest confidence of the evidence a conclusion depends on. `high` requires a direct
statement line or two independent sources and never rests on a default or an estimate; the checker
enforces this (C1 in `skills/analyze/CHECKLIST.md`).
