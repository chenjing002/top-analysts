#!/usr/bin/env python3
"""Shared financial formulas for the panel and the round checker.

One definition per formula, with the basis stated, so the discussion, the workpaper and
`scripts/check_round.py` all compute the same number. Every function carries a doctest;
run `python3 scripts/calc.py --test`.

Command line
  python3 scripts/calc.py <fn> k=v ...                         typed inputs (exploring)
  python3 scripts/calc.py --dir SESSION <fn> k=q07:raw:cfo@2025 ...   inputs bound to stored cells
  python3 scripts/calc.py --dir SESSION --from q07 fcf cfo=raw:cfo@2025 capex=raw:capex_paid@2025
  python3 scripts/calc.py --dir SESSION expr "c / rev" c=q07:… rev=q07:…   ad-hoc arithmetic
  … --pick KEY        keep one output of a function that returns several
  … --emit [--claim "…"]   store the result as q/<qid>.json (kind calc) and print the evidence item

An input is a number, a list `[a,b]`, or a reference to a stored result from scripts/data.py
(`qNN:COLUMN@ROW`; with `--from qNN` the `qNN:` may be left off; a list parameter takes a whole
column or range, `q07:raw:ni@2016-2025`). `--emit` writes the evidence item a turn cites with
`{"ref": "<qid>"}` (scripts/round.py) or pastes as is: `calc` (function and the references, as
written), `inputs` (resolved values), `result`. The checker re-resolves every reference and
recomputes the function, so a typed number cannot pass for a bound one. A stored calc result is
itself a reference (`ev=q13`), so calculations chain. Typed inputs other than the stated choices
in PARAMS (r, g, tax …) leave the item without exact provenance.

Conventions
- Money in 亿元 unless the function says otherwise (`yi()` converts yuan).
- Rates as decimals: 8% is 0.08. Percent is a display concern.
- "begin" means the opening balance of the period (Penman); "avg" means the average of
  opening and closing. Say which one you used — S2 `ratios_annual` uses `basis=average`.
"""
from __future__ import annotations

import ast
import inspect
import json
import math
import operator
import statistics
import sys
import typing
from pathlib import Path

# Inputs that are the analyst's stated choices, not data: typing them keeps exact provenance.
PARAMS = {"r", "r_f", "g", "tax", "pretax_yield", "years"}


# ---------- arithmetic for figures no named function covers ----------

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}


def expr(formula: str, **inputs) -> float:
    """Plain arithmetic over named inputs: `+ - * / **`, parentheses, `sum`, `min`, `max`, `abs`
    (× − ÷ accepted). The round checker evaluates every evidence `formula` with this function,
    so the chat, the workpaper and the gate compute the same number. An input may be a list,
    for `sum(x)`.

    >>> round(expr("(c25 - r25) - (c20 - r20)", c25=34.7478, r25=22.2839, c20=21.9206, r20=18.2103), 4)
    8.7536
    >>> expr("sum(x) / n", x=[1, 2, 3], n=2)
    3.0
    """
    node = ast.parse(formula.replace("×", "*").replace("−", "-").replace("÷", "/"), mode="eval")

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return float(n.value)
        if isinstance(n, ast.Name):
            if n.id not in inputs:
                raise KeyError(n.id)
            v = inputs[n.id]
            return [float(x) for x in v] if isinstance(v, list) else float(v)
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("sum", "min", "max", "abs"):
            args = [ev(a) for a in n.args]
            if n.func.id == "sum":
                return float(sum(args if len(args) > 1 else args[0] if isinstance(args[0], list) else args))
            return float({"min": min, "max": max, "abs": abs}[n.func.id](*args))
        raise ValueError(f"unsupported expression: {ast.dump(n)}")

    return ev(node)


# ---------- units and growth ----------

def yi(x_yuan: float) -> float:
    """Yuan to 亿元 (1亿 = 1e8 yuan; 1 billion = 10亿).

    >>> yi(600_429_400_000)
    6004.294
    """
    return x_yuan / 1e8


def pct_change(new: float, old: float) -> float:
    """Simple growth (new/old − 1). Undefined when old ≤ 0.

    >>> round(pct_change(600.4, 416.7), 4)
    0.4408
    """
    if old <= 0:
        raise ValueError("pct_change needs a positive base")
    return new / old - 1


def cagr(begin: float, end: float, years: float) -> float:
    """Compound annual growth over `years` periods.

    >>> round(cagr(16, 31, 35), 4)
    0.0191
    """
    if begin <= 0 or end <= 0 or years <= 0:
        raise ValueError("cagr needs positive begin, end and years")
    return (end / begin) ** (1 / years) - 1


def growth_gap(a_new: float, a_old: float, b_new: float, b_old: float) -> dict:
    """Paired-line divergence: growth of line A minus growth of line B over the same period, in
    percentage points, with both absolute changes so a percentage never travels without its base.
    A is the line that should follow B (cost of sales follows revenue, receivables follow revenue,
    inventory follows cost of sales, capex follows D&A, CFO follows net income). A positive gap
    means A outgrew B. `excess_a` = a_old × (growth_a − growth_b) is the part of ΔA that following
    B would not explain, in A's own unit: rank divergences by it, not by the percentage, because a
    small base turns any move into a huge percentage. Undefined when either old value is not
    positive (sign change, zero base).

    >>> g = growth_gap(a_new=88.9, a_old=61.5, b_new=600.4, b_old=544.5)
    >>> round(g['gap_pp'], 1), round(g['delta_a'], 1), round(g['delta_b'], 1), round(g['excess_a'], 1)
    (34.3, 27.4, 55.9, 21.1)
    """
    if a_old <= 0 or b_old <= 0:
        raise ValueError("growth_gap needs positive bases for both lines")
    ga, gb = pct_change(a_new, a_old), pct_change(b_new, b_old)
    return {"growth_a": ga, "growth_b": gb, "gap_pp": 100 * (ga - gb),
            "delta_a": a_new - a_old, "delta_b": b_new - b_old, "excess_a": a_old * (ga - gb)}


# ---------- cash and owner earnings ----------

def fcf(cfo: float, capex: float) -> float:
    """Free cash flow = cash from operations − capital expenditure (capex as a positive outflow).

    >>> round(fcf(470.7, 209.9), 1)
    260.8
    """
    return cfo - capex


def fcf_conversion(sum_fcf: float, sum_net_income: float) -> float:
    """Decade test: cumulative FCF / cumulative net income. >1 means cash backed the profit.

    >>> round(fcf_conversion(260.8, 230.1), 2)
    1.13
    """
    return sum_fcf / sum_net_income


def owner_earnings(net_income: float, da: float, maintenance_capex: float) -> float:
    """Buffett (1986 Appendix): reported earnings + depreciation/amortisation − the capex needed
    to hold unit volume. Maintenance capex is an estimate; label it.

    >>> round(owner_earnings(60.5, 18.6, 18.6), 1)
    60.5
    """
    return net_income + da - maintenance_capex


def net_cash(cash: float, trading_financial_assets: float, debt_items: list[float]) -> float:
    """Cash + trading financial assets − interest-bearing debt (all items, same balance-sheet date).

    >>> round(net_cash(193.71, 38.07, [6.52, 13.34, 0.13]), 2)
    211.79
    """
    return cash + trading_financial_assets - sum(debt_items)


def enterprise_value(market_cap: float, debt: float, minority: float, cash: float,
                     trading_financial_assets: float = 0.0, operating_cash: float = 0.0) -> float:
    """EV = market cap + interest-bearing debt + minority interest − cash − trading financial assets
    + operating cash kept back. `operating_cash` is the part of cash the business needs (often
    1–2% of sales, an analyst assumption); default 0 strips all cash.

    >>> round(enterprise_value(728.62, 19.99, 48.67, 193.71, 38.07), 2)
    565.5
    """
    return market_cap + debt + minority - cash - trading_financial_assets + operating_cash


def revalued_book(book: float, carrying: list[float], worth: list[float], tax: float = 0.0,
                  market_cap: float = 0.0) -> dict:
    """Book restated for the few assets that dominate it: book + (Σ worth − Σ carrying) × (1 − tax).
    Pass each asset's carrying value and estimated worth on the scope of `book` (the parent's share
    for 归母净资产). `tax` falls on the net gain, a loss shielding it; land appreciation tax
    (土地增值税) or a different rate for one asset goes into that asset's `worth` instead. With
    `market_cap`, also returns price to revalued book. Evidence formula:
    `book + (w1 - c1 + w2 - c2) * (1 - tax)`.

    >>> r = revalued_book(100, [60, 30], [45, 50], tax=0.25, market_cap=80)
    >>> r['uplift'], r['revalued_book'], round(r['price_to_revalued'], 3)
    (3.75, 103.75, 0.771)
    """
    if len(carrying) != len(worth):
        raise ValueError("carrying and worth need one entry per asset")
    uplift = (sum(worth) - sum(carrying)) * (1 - tax)
    out = {"revalued_book": book + uplift, "uplift": uplift}
    if market_cap:
        out["price_to_revalued"] = market_cap / (book + uplift)
    return out


def like_for_like_earnings(earnings: float, excess_cash: float, pretax_yield: float, tax: float) -> float:
    """Earnings with the after-tax interest on `excess_cash` removed, for use when the price
    or EV also has that cash stripped. Stripping cash from P without stripping its income from E
    overstates the earnings yield.

    >>> round(like_for_like_earnings(47.99, 98.85, 0.03, 0.15), 2)
    45.47
    """
    return earnings - excess_cash * pretax_yield * (1 - tax)


def after_tax(x: float, tax: float) -> float:
    """x × (1 − tax). S2 defaults tax to 25%; a company-specific rate changes the answer.

    >>> after_tax(70, 0.25)
    52.5
    """
    return x * (1 - tax)


# ---------- returns and decomposition ----------

def dupont(net_income: float, revenue: float, assets: float, equity: float) -> dict:
    """ROE = margin × turnover × multiplier. Pass the same basis (begin or avg) for assets and
    equity and say which.

    >>> d = dupont(60.55, 600.4, 609.6, 441.76)
    >>> round(d['margin'], 4), round(d['turnover'], 3), round(d['multiplier'], 3), round(d['roe'], 4)
    (0.1008, 0.985, 1.38, 0.1371)
    """
    margin = net_income / revenue
    turnover = revenue / assets
    multiplier = assets / equity
    return {"margin": margin, "turnover": turnover, "multiplier": multiplier, "roe": margin * turnover * multiplier}


def rnoa_decomp(oi_after_tax: float, sales: float, noa: float) -> dict:
    """Penman: RNOA = PM × ATO with PM = OI/Sales and ATO = Sales/NOA. `noa` is beginning NOA in
    Penman's text; S2 ratios use average NOA. State the basis.

    >>> d = rnoa_decomp(72.9, 600.4, 254.3)
    >>> round(d['pm'], 4), round(d['ato'], 3), round(d['rnoa'], 4)
    (0.1214, 2.361, 0.2867)
    """
    pm = oi_after_tax / sales
    ato = sales / noa
    return {"pm": pm, "ato": ato, "rnoa": pm * ato}


def leverage_equation(rnoa: float, flev: float, nbc: float) -> float:
    """Penman: ROCE = RNOA + FLEV × (RNOA − NBC). The second term is leverage-made return.

    >>> round(leverage_equation(0.20, 0.5, 0.04), 3)
    0.28
    """
    return rnoa + flev * (rnoa - nbc)


def greenblatt_roc(ebit: float, net_working_capital: float, net_fixed_assets: float) -> float:
    """Greenblatt return on tangible capital = EBIT / (net working capital + net fixed assets).
    Pre-tax, excludes goodwill and excess cash. Not comparable to RNOA or ROE.

    >>> round(greenblatt_roc(70, 30, 200), 4)
    0.3043
    """
    return ebit / (net_working_capital + net_fixed_assets)


def ebit_ev_yield(ebit: float, ev: float) -> float:
    """Greenblatt earnings yield = EBIT / EV (pre-tax). Use normalized EBIT for cyclicals.

    >>> round(ebit_ev_yield(70, 565.5), 4)
    0.1238
    """
    return ebit / ev


# ---------- Penman residual earnings and reverse engineering ----------

def residual_earnings(earnings: float, book_begin: float, r: float) -> float:
    """RE = earnings − r × beginning book value.

    >>> round(residual_earnings(55, 420.9, 0.08), 3)
    21.328
    """
    return earnings - r * book_begin


def implied_growth_re(price: float, book: float, earnings_next: float, r: float) -> float:
    """Penman reverse engineering, equity basis: with RE growing at g forever after year 1,
    P = B + RE1/(r − g)  ⇒  g = r − RE1/(P − B). Requires P > B. Inputs: today's price (market cap), today's book,
    next-year earnings (or normalized), hurdle r.

    >>> round(implied_growth_re(728.62, 420.9, 55, 0.08), 4)
    0.0107
    """
    if price <= book:
        raise ValueError("price must exceed book for a positive RE premium")
    re1 = residual_earnings(earnings_next, book, r)
    return r - re1 / (price - book)


def implied_growth_reoi(ev: float, noa: float, oi_next: float, r_f: float) -> float:
    """Operations basis: EV (= P + NFO) against NOA with ReOI1 = OI1 − r_F × NOA.
    g = r_F − ReOI1/(EV − NOA).

    >>> round(implied_growth_reoi(693, 6.4, 46.2, 0.08), 4)
    0.0135
    """
    if ev <= noa:
        raise ValueError("EV must exceed NOA")
    reoi1 = oi_next - r_f * noa
    return r_f - reoi1 / (ev - noa)


def implied_return_re(price: float, book: float, earnings_next: float, g: float) -> float:
    """The r that solves P = B + (E1 − rB)/(r − g): r = E1/P + g × (P − B)/P.
    With g = 0 this is the zero-growth return E/P.

    >>> round(implied_return_re(728.62, 420.9, 55, 0.0), 4)
    0.0755
    >>> round(implied_return_re(728.62, 420.9, 55, 0.0107), 4)
    0.08
    """
    return earnings_next / price + g * (price - book) / price


def implied_earnings_re(price: float, book: float, r: float, g: float = 0.0) -> float:
    """The next-year earnings the price implies, given r and g: E1 = rB + (r − g)(P − B).
    Use it when the price is below book (implied_growth_re needs P > B): with g = 0 it is r × P,
    the steady profit a below-book price asks the business to earn on the current book.

    >>> round(implied_earnings_re(336.45, 930.94, 0.08), 3)
    26.916
    >>> round(implied_earnings_re(728.62, 420.9, 0.08, 0.0107), 1)
    55.0
    """
    return r * book + (r - g) * (price - book)


def zero_growth_return(earnings: float, price: float) -> float:
    """E/P: the return earned if residual earnings never grow. Same as implied_return_re(g=0).

    >>> round(zero_growth_return(60, 728.62), 4)
    0.0823
    """
    return earnings / price


def value_re_constant_growth(book: float, earnings_next: float, r: float, g: float) -> float:
    """V = B + RE1/(r − g), the scenario value for fixed r and g (S2 `v_per_share` style).

    >>> round(value_re_constant_growth(420.9, 55, 0.08, 0.0107), 1)
    728.7
    """
    if r <= g:
        raise ValueError("r must exceed g")
    return book + residual_earnings(earnings_next, book, r) / (r - g)


# ---------- cyclicals ----------

def normalized_band(series: list[float]) -> dict:
    """Mid-cycle band from an annual series: low = min, mid = median, high = max, mean. Use a
    full cycle (both a trough and a peak year) or say the window is truncated.

    >>> b = normalized_band([55, 60, 45, 90, 50])
    >>> b['low'], b['mid'], b['high'], round(b['mean'], 1)
    (45, 55, 90, 60)
    """
    return {"low": min(series), "mid": statistics.median(series), "high": max(series),
            "mean": statistics.mean(series)}


def per_share(x: float, shares: float) -> float:
    """Amount per share with both in the same unit (e.g. 亿元 and 亿 shares → 元).

    >>> round(per_share(151.5, 34.68), 2)
    4.37
    """
    return x / shares


# ---------- cli ----------

_PUBLIC = {k: v for k, v in list(globals().items())
           if inspect.isfunction(v) and not k.startswith("_") and v.__module__ == __name__}


def _data():
    """scripts/data.py, which owns stored results and references (one module copy for all callers)."""
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    import data
    return data


def list_params(fn) -> set[str]:
    """Parameters annotated as lists: a reference bound to one of them yields every cell it names."""
    hints = typing.get_type_hints(fn)
    return {k for k, h in hints.items() if k != "return" and typing.get_origin(h) is list}


def bind(spec, as_list: bool | None, d, cache: dict, default_qid: str | None = None):
    """A number, a list, or a reference → its value. `as_list` None (for `expr`) gives a scalar for
    one cell and a list for several. Returns (value, spec as written with its qid, qids used)."""
    if isinstance(spec, (int, float)):
        return float(spec), spec, set()
    if isinstance(spec, list):
        vals, specs, qids = [], [], set()
        for x in spec:
            v, s, q = bind(x, False, d, cache, default_qid)
            vals.append(v)
            specs.append(s)
            qids |= q
        return vals, specs, qids
    D = _data()
    if d is None:
        raise D.RefError(f"{spec!r} is a reference; pass --dir SESSION so it can be resolved")
    full = D.full_ref(spec, default_qid)
    res = D.resolve_ref(d, full, cache)
    vals = [v for _, v in res["cells"]]
    if as_list:
        return vals, full, {res["qid"]}
    if len(vals) == 1:
        return vals[0], full, {res["qid"]}
    if as_list is None:
        return vals, full, {res["qid"]}
    raise D.RefError(f"{full} names {len(vals)} cells ({[lab for lab, _ in res['cells']][:8]}); name one row with @ROW")


def compute(fn_name: str, args: dict, d=None, cache: dict | None = None, default_qid: str | None = None,
            formula: str | None = None, pick: str | None = None) -> dict:
    """Bind `args` (numbers, lists or references), run the function and return
    {"inputs", "specs", "qids", "out"}; `out` is the picked or whole result. The checker calls this
    with the specs stored in an evidence item's `calc`."""
    fn = _PUBLIC.get(fn_name)
    if fn is None:
        raise KeyError(f"unknown function {fn_name!r}")
    cache = {} if cache is None else cache
    lists = list_params(fn)
    inputs, specs, qids = {}, {}, set()
    for k, spec in args.items():
        as_list = None if fn_name == "expr" else (k in lists)
        inputs[k], specs[k], q = bind(spec, as_list, d, cache, default_qid)
        qids |= q
    out = expr(formula, **inputs) if fn_name == "expr" else fn(**inputs)
    if pick:
        if not isinstance(out, dict) or pick not in out:
            raise KeyError(f"--pick {pick}: {fn_name} returns {list(out) if isinstance(out, dict) else 'one value'}")
        out = out[pick]
    return {"inputs": inputs, "specs": specs, "qids": qids, "out": out}


def _fmt(v) -> str:
    return f"{v:.6g}" if isinstance(v, float) else str(v)


def evidence_item(fn_name: str, res: dict, claim: str | None, formula: str | None, pick: str | None) -> dict:
    out, inputs = res["out"], res["inputs"]
    shown = ", ".join(f"{k} {_fmt(v) if not isinstance(v, list) else '[' + ', '.join(_fmt(x) for x in v) + ']'}" for k, v in inputs.items())
    if isinstance(out, dict):
        auto = f"{fn_name}: " + ", ".join(f"{k} {_fmt(v)}" for k, v in out.items()) + f" ({shown})"
    else:
        auto = f"{fn_name}{'.' + pick if pick else ''} = {_fmt(out)} ({shown})"
    r6 = lambda x: {k: r6(v) for k, v in x.items()} if isinstance(x, dict) else [r6(v) for v in x] if isinstance(x, list) else float(f"{x:.6g}")
    out, inputs = r6(out), r6(inputs)
    calc_rec = {"fn": fn_name, "args": res["specs"]}
    if formula:
        calc_rec["formula"] = formula
    if pick:
        calc_rec["pick"] = pick
    qids = sorted(res["qids"])
    return {"claim": claim or auto,
            "source": f"derived: calc.{fn_name}" + (f" from {', '.join(qids)}" if qids else ""),
            "calc": calc_rec,
            "formula": formula or f"calc.{fn_name}({', '.join(inputs)})" + (f"[{pick!r}]" if pick else ""),
            "inputs": inputs, "result": out}


def _parse_value(raw: str):
    s = raw.strip()
    if s.startswith("[") and s.endswith("]"):
        return [_parse_value(x) for x in s[1:-1].split(",") if x.strip()]
    try:
        return float(s)
    except ValueError:
        return s


def _main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        for name, fn in sorted(_PUBLIC.items()):
            if fn.__doc__:
                print(f"  {name:28s} {fn.__doc__.strip().splitlines()[0]}")
        return 0
    if argv[0] == "--test":
        import doctest
        failed, total = doctest.testmod(sys.modules[__name__])
        print(f"calc: {total - failed}/{total} doctests passed")
        return 1 if failed else 0
    opts, pos, i = {}, [], 0
    while i < len(argv):
        a = argv[i]
        if a in ("--dir", "--from", "--pick", "--claim"):
            if i + 1 >= len(argv):
                print(f"{a} needs a value")
                return 2
            opts[a[2:]] = argv[i + 1]
            i += 2
        elif a == "--emit":
            opts["emit"] = True
            i += 1
        else:
            pos.append(a)
            i += 1
    if not pos or pos[0] not in _PUBLIC:
        print(f"unknown function {pos[0] if pos else ''}; `python3 scripts/calc.py --help` lists them")
        return 2
    fn_name, rest = pos[0], pos[1:]
    formula = None
    if fn_name == "expr":
        if not rest or "=" in rest[0]:
            print('expr needs a formula first: expr "a / b" a=… b=…')
            return 2
        formula, rest = rest[0], rest[1:]
    args = {}
    for kv in rest:
        if "=" not in kv:
            print(f"expected name=value, got {kv!r}")
            return 2
        k, v = kv.split("=", 1)
        args[k] = _parse_value(v)
    d = _data().resolve_dir(opts["dir"]) if opts.get("dir") else None
    try:
        res = compute(fn_name, args, d, {}, opts.get("from"), formula, opts.get("pick"))
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as e:
        print(f"calc {fn_name}: {e.args[0] if isinstance(e, KeyError) and e.args else e}")
        return 2
    out = res["out"]
    if isinstance(out, dict):
        for k, v in out.items():
            print(f"{k} = {_fmt(v)}")
    else:
        print(_fmt(out))
    for k, s in res["specs"].items():
        if s != res["inputs"][k]:
            v = res["inputs"][k]
            print(f"  {k} = {_fmt(v) if not isinstance(v, list) else [round(x, 6) for x in v]} ← {s}")
    if opts.get("emit"):
        item = evidence_item(fn_name, res, opts.get("claim"), formula, opts.get("pick"))
        if d is not None:
            cols = list(out) if isinstance(out, dict) else [opts.get("pick") or "result"]
            row = list(out.values()) if isinstance(out, dict) else [out]
            stmt = f"calc {fn_name}" + (f" {formula!r}" if formula else "") + "".join(f" {k}={s}" for k, s in res["specs"].items()) + (f" --pick {opts['pick']}" if opts.get("pick") else "")
            rec = _data().store(d, "calc", stmt, cols, [row], extra=lambda q: {"evidence": {**item, "id": q}})
            item = rec["evidence"]
        print(json.dumps(item, ensure_ascii=False, indent=1))
        if d is not None:
            print(f'stored as {item["id"]}: cite it in a turn as {{"ref": "{item["id"]}"}} (scripts/round.py), or bind it in another calc as {item["id"]}')
        else:
            print("not stored (no --dir): paste the item into the turn's evidence")
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
