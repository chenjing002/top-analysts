#!/usr/bin/env python3
"""Deterministic gate for one round: numbers, units, confidence caps, chat discipline, stall signals.

Usage:  python3 scripts/check_round.py sessions/<ts>/<sid>/rounds/round-NN.json [--json] [--quiet]
Exit 1 on errors. `scripts/validate.py` runs this for every round; rounds in sessions started on
or after GATE_FROM fail validation on errors, older rounds are reported only.

Checks (errors are listed in skills/analyze/CHECKLIST.md; the advisory D/R/T warnings in
skills/observe/references/round-checks.md):
  N1 direct S1/S2 evidence values must exist in the session's local data (1% tolerance);
     a source that starts with a stored query id (`q07`, from scripts/data.py) is verified against
     that result only — exact provenance — and counted in `evidence_exact`; from EXACT_FROM on, a
     bare S1/S2 source that only bag-matches the data files is a warning
     an item with `ref` (filled by scripts/round.py) re-resolves the reference and its `values`
     must equal the cells
  N2 `derived:` evidence with `formula` + `inputs` is recomputed (1% tolerance); an item with
     `calc` (from calc.py --emit) re-resolves every bound input, reruns the calc.py function and
     verifies any stored calc it chains through; it has exact provenance when every input is
     bound or a stated choice (calc.PARAMS); a typed input found in the local data is a warning
  N3 `derived:` evidence without formula/inputs is a warning
  N4 every 亿 / % / × / 元 figure in the spoken text appears in that turn's evidence (or an earlier
     turn's); before EXACT_FROM a figure found only by searching the data files is a warning
  U1 no "billion"/"million"/"trillion" in spoken text (house unit is 亿)
  C1 statement or conclusion at `high` confidence while resting on a model default
     (r = 8%, g = 3%, tax = 25%) or an unverified estimate is an error
  C2 fact-kind knowledge candidates need every figure verified by N1/N2, a 3-significant-figure
     match in local data, or an observer `verify` log line (else they enter as hypotheses)
  R1 the required return appears at a single rate; show two others (reverse curve)
  D1 turn longer than 110 words; D2 non-closing turn without exactly one question;
  D3 round one conclusion must carry the scorecard (great/good/gruesome + floor)
  D4 round one workpaper must carry the paired-line divergence scan (question menu)
  D5 round one must estimate what the main assets are worth (workpaper `calc.revalued_book` or an
     asset-worth section; conclusion says what they are worth against the price)
  T1 open disagreement, T2 unexplained S1/S2 cross-check mismatch on a cited series,
  T3 conclusion repeats the previous round, T4 single-quarter evidence under a high-confidence
     conclusion — stall signals, printed as INFO and recorded in the summary (`stall_signals`),
     never a warning: the panel may consult a Thinker or not, and the Observer judges the result
"""
from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import calc  # noqa: E402  (formulas and reference binding: one definition for the chat and the gate)
import data as dataq  # noqa: E402  (stored results and references)

GATE_FROM = "2026-11-24"  # sessions with session_id >= this date are hard-gated
EXACT_FROM = "2026-12-02"  # sessions from this date cite stored query ids; bag-matched S1/S2 sources warn
TOL = 0.01
UNIT_WORDS = re.compile(r"\b(billion|million|trillion|bn|mn)\b", re.I)
DEFAULTS = re.compile(r"(r\s*=\s*8\s*%|8\s*%\s*(hurdle|required|discount)|required return of 8|hurdle of 8|g\s*=\s*3\s*%|tax\s*(rate)?\s*(of|=)?\s*25\s*%|25\s*%\s*tax|\bdefault\b|\bestimate[sd]?\b|\bassum(e|ed|es|ption)\b)", re.I)
DEFAULT_PARAMS = re.compile(r"(r\s*=\s*8\s*%|8\s*%\s*(hurdle|required|discount)|required return of 8|hurdle of 8|g\s*=\s*3\s*%|tax\s*(rate)?\s*(of|=)?\s*25\s*%|25\s*%\s*tax|model default|\bestimate[sd]?\b|\bscenario\b)", re.I)
RATE_WORDS = re.compile(r"(\d{1,2}(?:\.\d)?)\s*%\s*(?:hurdle|required return|discount rate|cost of (?:equity|capital)|required)|(?:hurdle|required return|discount rate|r)\s*(?:=|of|at)\s*(\d{1,2}(?:\.\d)?)\s*%", re.I)
NUM_IN_TEXT = re.compile(r"(?<![\w.])(\d[\d,]*\.?\d*)\s*(亿|%|×|x\b|元|倍)")
DECIMAL_IN_TEXT = re.compile(r"(?<![\w.])(\d+\.\d+)(?![\d%亿×元倍])")
NUM_ANY = re.compile(r"-?\d[\d,]*\.?\d*")
LOCAL_SRC = re.compile(r"^\s*(S1|S2)\b", re.I)
QID_SRC = re.compile(r"^\s*(q\d{2,})\b")
QUARTERLY_SRC = re.compile(r"(raw_income|raw_balancesheet|raw_cashflow|raw_daily|duckdb|quarter|单季|Q[1-4]|\d{8}|TTM|9M|H1|H2)", re.I)
NONLOCAL_SRC = re.compile(r"^\s*(SRC|AR|KB|P-|user|panel|hypothesis|interpretation)", re.I)

class Report:
    def __init__(self):
        self.errors, self.warnings, self.info = [], [], []
        self.candidates = []

    def err(self, cid, msg): self.errors.append(f"[{cid}] {msg}")
    def warn(self, cid, msg): self.warnings.append(f"[{cid}] {msg}")
    def note(self, cid, msg): self.info.append(f"[{cid}] {msg}")

    def fired(self) -> dict[str, int]:
        """Rule id → times it fired as an error or warning (improve.py prune reads this)."""
        out: dict[str, int] = {}
        for line in self.errors + self.warnings:
            out[rule_id(line)] = out.get(rule_id(line), 0) + 1
        return dict(sorted(out.items()))


def rule_id(line: str) -> str:
    m = re.match(r"\[([A-Z]+\d*)\]", line)
    return m.group(1) if m else "?"


def rule_ids() -> list[str]:
    """Every rule id this module can emit, read from its own source (for improve.py prune)."""
    src = Path(__file__).read_text(encoding="utf-8")
    ids = set(re.findall(r'rep\.(?:err|warn|note)\(\s*"([A-Z]+\d*)"', src))
    return sorted(ids)


# ---------- numeric pool ----------

def _walk(o, out):
    if isinstance(o, bool):
        return
    if isinstance(o, (int, float)):
        if math.isfinite(o):
            out.append(float(o))
    elif isinstance(o, dict):
        for v in o.values():
            _walk(v, out)
    elif isinstance(o, list):
        for v in o:
            _walk(v, out)
    elif isinstance(o, str):
        s = o.replace(",", "")
        if re.fullmatch(r"-?\d+(\.\d+)?", s):
            out.append(float(s))


def numeric_pool(data_dir: Path) -> list[float]:
    pool = []
    for name in ("factsheet.json", "avl_raw.json", "bme_raw.json"):
        p = data_dir / name
        if p.exists():
            try:
                _walk(json.loads(p.read_text(encoding="utf-8")), pool)
            except json.JSONDecodeError:
                pass
    return sorted(set(pool))


def query_pool(data_dir: Path, qid: str, cache: dict) -> list[float] | None:
    """Numbers in one stored query result (data/q/<qid>.json written by scripts/data.py)."""
    if qid in cache:
        return cache[qid]
    p = data_dir / "q" / f"{qid}.json"
    pool = None
    if p.exists():
        try:
            rec = json.loads(p.read_text(encoding="utf-8"))
            nums: list[float] = []
            _walk(rec.get("rows", []), nums)
            pool = sorted(set(nums))
        except json.JSONDecodeError:
            pool = None
    cache[qid] = pool
    return pool


def close(a: float, b: float, tol: float = TOL) -> bool:
    if a == b:
        return True
    scale = max(abs(a), abs(b))
    if scale < 1:
        return abs(a - b) <= 0.005
    return abs(a - b) / scale <= tol


def in_pool(v: float, pool: list[float]) -> bool:
    # try the value, percent↔decimal, 亿↔yuan, and sign
    for cand in (v, v / 100, v * 100, v * 1e8, v / 1e8, -v):
        if cand == 0:
            continue
        for p in pool:
            if close(cand, p):
                return True
    return False


# ---------- derived evidence ----------

def safe_eval(expr: str, env: dict) -> float:
    """Evaluate an evidence `formula`; the arithmetic lives in calc.expr."""
    return calc.expr(expr, **env)


# ---------- text numbers ----------

def text_numbers(text: str) -> list[tuple[float, str, str]]:
    """(value, unit, as-written) for each unit-bearing or decimal figure in spoken text."""
    out = []
    for m in NUM_IN_TEXT.finditer(text):
        s = m.group(1).replace(",", "")
        try:
            out.append((float(s), m.group(2), m.group(1)))
        except ValueError:
            pass
    for m in DECIMAL_IN_TEXT.finditer(text):
        out.append((float(m.group(1)), "", m.group(1)))
    return out


def sig_figs(written: str) -> int:
    digits = written.replace(",", "").replace(".", "").lstrip("0")
    return len(digits.rstrip("0")) if "." not in written else len(digits)


def evidence_numbers(ev: dict) -> list[float]:
    nums = []
    vals = ev.get("values")
    if isinstance(vals, dict):
        _walk(vals, nums)
    elif isinstance(vals, list):
        _walk(vals, nums)
    for m in NUM_ANY.finditer(ev.get("claim", "") or ""):
        s = m.group(0).replace(",", "")
        try:
            nums.append(float(s))
        except ValueError:
            pass
    return nums


def matches_any(v: float, nums: list[float], text_repr: str = "") -> bool:
    # displayed precision: "182亿" vs 181.9 → |Δ| ≤ 0.5 ok; "28.6%" vs 0.286 ok
    decimals = len(text_repr.split(".")[1]) if "." in text_repr else 0
    half_unit = 0.5 * 10 ** (-decimals)
    for n in nums:
        for cand in (n, n * 100, n / 100):
            if abs(cand - v) <= half_unit + 1e-9 or close(cand, v, 0.02):
                return True
    return False


# ---------- main checks ----------

class Ctx:
    """What one round's checks carry from turn to turn."""

    def __init__(self, r: dict, data_dir: Path):
        self.data_dir = data_dir
        self.pool = numeric_pool(data_dir)
        self.exact_mode = str(r.get("session_id", "")) >= EXACT_FROM
        self.qpool: dict = {}   # qid → numbers in that stored result
        self.qrec: dict = {}    # qid → stored record (reference resolution)
        self.calc_memo: dict = {}  # qid of a stored calc → "" if it recomputes, else the problem
        self.ev_total = self.ev_exact = 0
        self.verified_numbers: list[float] = []
        self.round_nums: list[float] = []


def _flat(x) -> list:
    if isinstance(x, dict):
        return [v for y in x.values() for v in _flat(y)]
    if isinstance(x, list):
        return [v for y in x for v in _flat(y)]
    return [x]


def _nums(x) -> list[float]:
    return [float(v) for v in _flat(x) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)]


def _scalars(inputs) -> list[float]:
    """Scalar inputs only: a series bound to a list parameter is not something a turn speaks."""
    return _nums([v for v in (inputs or {}).values() if not isinstance(v, list)]) if isinstance(inputs, dict) else []


def _same(stated, got) -> bool:
    if isinstance(got, dict):
        return isinstance(stated, dict) and all(k in got and _same(v, got[k]) for k, v in stated.items())
    if isinstance(got, list):
        return isinstance(stated, list) and len(stated) == len(got) and all(_same(a, b) for a, b in zip(stated, got))
    try:
        return close(float(stated), float(got))
    except (TypeError, ValueError):
        return False


def _ref_qid(spec: str) -> str:
    return dataq.REF.match(spec.strip()).group(1)


def stored_calc_problem(qid: str, ctx: Ctx) -> str:
    """'' when stored result `qid` is data, or a calc whose item still recomputes; else the problem."""
    if qid in ctx.calc_memo:
        return ctx.calc_memo[qid]
    ctx.calc_memo[qid] = ""  # guards a malformed cycle
    try:
        rec = dataq.read_result(ctx.data_dir, qid, ctx.qrec)
    except dataq.RefError as ex:
        ctx.calc_memo[qid] = str(ex)
        return ctx.calc_memo[qid]
    if rec.get("kind") == "calc":
        ev = rec.get("evidence")
        if not isinstance(ev, dict) or not isinstance(ev.get("calc"), dict):
            problem = "stored calc has no evidence item"
        else:
            res, errs = recompute(ev, ctx)
            if not errs and rec.get("rows") and not _same(rec["rows"][0], list(res["out"].values()) if isinstance(res["out"], dict) else [res["out"]]):
                errs = [("N2", "stored rows differ from its own calculation")]
            problem = "; ".join(m for _, m in errs)
        ctx.calc_memo[qid] = problem
    return ctx.calc_memo[qid]


def recompute(e: dict, ctx: Ctx):
    """Re-resolve every reference in `calc.args`, rerun the calc.py function, and compare with the
    item's `inputs` and `result`. Returns (result of calc.compute or None, [(check id, problem)])."""
    c = e["calc"]
    fn = c.get("fn")
    args = c.get("args") or {}
    errs = []
    if fn not in calc._PUBLIC:
        return None, [("N2", f"unknown calc function {fn!r}")]
    for spec in _flat(args):
        if dataq.is_ref(spec):
            bad = stored_calc_problem(_ref_qid(spec), ctx)
            if bad:
                errs.append(("N2", f"input {spec} is a stored calc that does not recompute ({bad})"))
    try:
        res = calc.compute(fn, args, ctx.data_dir, ctx.qrec, None, c.get("formula"), c.get("pick"))
    except dataq.RefError as ex:
        return None, errs + [("N1", str(ex))]
    except Exception as ex:  # noqa: BLE001
        return None, errs + [("N2", f"cannot recompute calc.{fn} ({ex})")]
    stated = e.get("inputs") or {}
    for k, v in res["inputs"].items():
        if k in stated and not _same(stated[k], v):
            errs.append(("N2", f"inputs.{k} says {stated[k]} but {res['specs'][k]} gives {v}"))
    if e.get("result") is None:
        errs.append(("N2", "calc item without `result`"))
    elif not _same(e["result"], res["out"]):
        errs.append(("N2", f"calc.{fn} recomputes to {res['out']}, the item says {e['result']}"))
    return res, errs


def check_calc(where: str, e: dict, ctx: Ctx, rep: Report) -> None:
    res, errs = recompute(e, ctx)
    for cid, msg in errs:
        rep.err(cid, f"{where}: {msg}")
    if errs:
        return
    ctx.verified_numbers.extend(_scalars(res["inputs"]) + _nums(res["out"]))
    typed = []
    for k, spec in (e["calc"].get("args") or {}).items():
        lits = [s for s in _flat(spec) if not dataq.is_ref(s)]
        if lits and k not in calc.PARAMS:
            typed.append(k)
            for v in _nums(lits):
                if ctx.pool and sig_figs(f"{v:g}") >= 3 and in_pool(v, ctx.pool):
                    rep.warn("N2", f"{where}: input {k}={v:g} is typed but is in the local data; bind it to the stored result (qNN:COLUMN@ROW)")
    if typed:
        rep.note("N2", f"{where}: typed inputs {typed} — recomputed, but not traced to a stored result")
    else:
        ctx.ev_exact += 1


def check_ref(where: str, e: dict, ctx: Ctx, rep: Report) -> None:
    refs = e["ref"] if isinstance(e["ref"], list) else [e["ref"]]
    cells = []
    try:
        for spec in refs:
            cells += [v for _, v in dataq.resolve_ref(ctx.data_dir, spec, ctx.qrec)["cells"]]
            bad = stored_calc_problem(_ref_qid(spec), ctx)
            if bad:
                rep.err("N2", f"{where}: {spec} is a stored calc that does not recompute ({bad})")
                return
    except dataq.RefError as ex:
        rep.err("N1", f"{where}: {ex}")
        return
    vals = e.get("values")
    stated = list(vals.values()) if isinstance(vals, dict) else vals if isinstance(vals, list) else None
    if stated is None:
        rep.err("N1", f"{where}: `ref` without `values` (scripts/round.py fills them from the reference)")
    elif len(stated) != len(cells):
        rep.err("N1", f"{where}: {len(stated)} values but the reference names {len(cells)} cells")
    elif not _same(stated, cells):
        bad = [(a, b) for a, b in zip(stated, cells) if not _same(a, b)]
        rep.err("N1", f"{where}: values {[a for a, _ in bad][:4]} but the reference gives {[round(b, 6) for _, b in bad][:4]}")
    else:
        ctx.verified_numbers.extend(cells)
        ctx.ev_exact += 1


def check_evidence(tag: str, j: int, e: dict, ctx: Ctx, rep: Report) -> list[float]:
    """Check one evidence item; return the numbers it lets the turn speak (N4)."""
    src = (e.get("source") or "").strip()
    where = f"{tag} evidence {j + 1}"
    data_dir, pool = ctx.data_dir, ctx.pool
    ctx.ev_total += 1
    # bound items: the figures are `inputs`/`result` or `values`, verified exactly; the claim is a label
    if isinstance(e.get("calc"), dict):
        check_calc(where, e, ctx, rep)
        return _scalars(e.get("inputs")) + _nums(e.get("result"))
    if e.get("ref") and not e.get("unverifiable"):
        check_ref(where, e, ctx, rep)
        return _nums(e.get("values"))
    nums = evidence_numbers(e)
    qm = QID_SRC.match(src)
    if qm and not e.get("unverifiable"):
        qp = query_pool(data_dir, qm.group(1), ctx.qpool)
        if qp is None:
            rep.err("N1", f"{where}: stored result {qm.group(1)} not found under {data_dir / 'q'}")
            return nums
        missing = [n for n in nums if abs(n) >= 0.001 and not (1900 <= n <= 2100 and float(n).is_integer()) and not in_pool(n, qp)]
        if missing:
            rep.err("N1", f"{where}: {missing[:4]} not in stored result {qm.group(1)}")
        else:
            ctx.verified_numbers.extend(nums)
            ctx.ev_exact += 1
        return nums
    if e.get("unverifiable"):
        rep.note("N1", f"{where} marked unverifiable: {e.get('unverifiable')}")
        return nums
    if src.lower().startswith("derived"):
        if e.get("formula") and isinstance(e.get("inputs"), dict):
            try:
                got = safe_eval(e["formula"], e["inputs"])
                claimed = e.get("result")
                if claimed is None and isinstance(e.get("values"), dict) and len(e["values"]) == 1:
                    claimed = list(e["values"].values())[0]
                if claimed is None:
                    rep.warn("N2", f"{where}: formula given but no `result` (or single `values`) to compare")
                elif not close(got, float(claimed)):
                    rep.err("N2", f"{where}: formula {e['formula']!r} = {got:.6g}, claimed {claimed}")
                else:
                    ctx.verified_numbers.append(float(claimed))
                for v in e["inputs"].values():
                    if pool and isinstance(v, (int, float)) and not in_pool(float(v), pool):
                        rep.warn("N2", f"{where}: input {v} not found in local data")
            except Exception as ex:  # noqa: BLE001
                rep.err("N2", f"{where}: cannot evaluate formula ({ex})")
        else:
            rep.warn("N3", f"{where}: derived figure without `formula` + `inputs` — add them or mark `unverifiable`")
        return nums
    if NONLOCAL_SRC.match(src):
        return nums
    if LOCAL_SRC.match(src) and pool:
        missing = [n for n in nums if abs(n) >= 0.001 and not (1900 <= n <= 2100 and float(n).is_integer()) and not in_pool(n, pool)]
        if missing:
            if QUARTERLY_SRC.search(src):
                rep.warn("N1", f"{where}: {missing[:4]} not in fact sheet (quarterly/duckdb source {src!r}); workpaper must show the query")
            else:
                rep.err("N1", f"{where}: {missing[:4]} not found in local data for source {src!r}")
        else:
            ctx.verified_numbers.extend(nums)
            if ctx.exact_mode and nums:
                rep.warn("N1", f"{where}: source {src!r} matched by searching the data files; cite the stored query id (scripts/data.py get/sql/duck) so the figure is traced to its row")
    return nums


def check_statement(i: int, s: dict, ctx: Ctx, rep: Report, is_last: bool | None) -> None:
    """One turn. `is_last` None means the turn was just written and may or may not close the round."""
    who = s.get("expert", "?")
    tag = f"t{i + 1} {who}"
    text = s.get("text", "") or ""
    turn_nums: list[float] = []
    for j, e in enumerate(s.get("evidence", []) or []):
        turn_nums.extend(check_evidence(tag, j, e, ctx, rep))

    # N4 spoken numbers need evidence (this turn, or an earlier turn of the round when quoting a colleague)
    for v, unit, written in text_numbers(text):
        if unit == "" and 1900 <= v <= 2100:
            continue
        if matches_any(v, turn_nums, written):
            continue
        if matches_any(v, ctx.round_nums, written):
            rep.note("N4", f"{tag}: {written}{unit} relies on an earlier turn's evidence")
            continue
        if ctx.pool and sig_figs(written) >= 3 and in_pool(v, ctx.pool) and not ctx.exact_mode:
            rep.warn("N4", f"{tag}: spoken figure {written}{unit} is in the local data but this turn cites no evidence item for it")
        else:
            rep.err("N4", f"{tag}: spoken figure {written}{unit} has no matching evidence item")
    ctx.round_nums.extend(turn_nums)

    # U1 units (dollar amounts quoted from a source are allowed)
    m = next((m for m in UNIT_WORDS.finditer(text)
              if not re.search(r"(\$|usd|dollar)", text[max(0, m.start() - 40): m.end() + 12], re.I)), None)
    if m:
        rep.err("U1", f"{tag}: unit word {m.group(0)!r} in spoken text; write 亿")

    # C1 confidence vs defaults
    ev_blob = " ".join(json.dumps(e, ensure_ascii=False) for e in s.get("evidence", []) or [])
    if s.get("confidence") == "high" and DEFAULTS.search(text + " " + ev_blob):
        rep.err("C1", f"{tag}: confidence high while the turn rests on a default/estimate/assumption ({DEFAULTS.search(text + ' ' + ev_blob).group(0)!r})")

    # D1/D2 chat discipline
    words = len(re.findall(r"[A-Za-z]+(?:[-'][A-Za-z]+)?|[一-鿿]", text))
    if words > 110:
        rep.warn("D1", f"{tag}: {words} words (cap 110)")
    q = text.count("?") + text.count("？")
    if is_last is False and q == 0:
        rep.warn("D2", f"{tag}: non-closing turn ends without a question")
    elif q > 1:
        rep.warn("D2", f"{tag}: {q} questions in one turn (ask one)")


def check_round_level(r: dict, round_path: Path, ctx: Ctx, rep: Report) -> None:
    data_dir, pool = ctx.data_dir, ctx.pool
    concl = r.get("conclusion", {}) or {}
    answer = concl.get("answer", "") or ""
    all_blob = json.dumps(r, ensure_ascii=False)
    concl_blob = json.dumps(concl, ensure_ascii=False)
    hit = DEFAULT_PARAMS.search(all_blob) or DEFAULTS.search(concl_blob)
    if concl.get("confidence") == "high" and hit:
        rep.err("C1", f"conclusion confidence high while the round rests on a default or an estimate ({hit.group(0)!r}); cap at medium")
    # R1 required return shown at one rate only
    rates = {m.group(1) or m.group(2) for m in RATE_WORDS.finditer(all_blob)}
    if len(rates) == 1:
        rep.warn("R1", f"required return appears at one rate only ({rates.pop()}%); show the reverse curve at two other rates and argue the hurdle")
    if UNIT_WORDS.search(answer):
        rep.err("U1", "conclusion uses billion/million; write 亿")
    if r.get("round") == 1:
        low = answer.lower()
        if not any(k in low for k in ("great", "good", "gruesome")) or "floor" not in low:
            rep.warn("D3", "round one conclusion lacks the scorecard verdict (great/good/gruesome) and/or the downside floor")
        wp = data_dir / "workpaper-round-01.md"
        if wp.exists():
            wtxt = wp.read_text(encoding="utf-8").lower()
            if "divergence" not in wtxt or "growth_gap" not in wtxt:
                rep.warn("D4", "round one workpaper has no paired-line divergence scan (section naming the pairs and calc.growth_gap); see skills/analyze/references/divergence.md")
            if "revalued_book" not in wtxt and "asset worth" not in wtxt:
                rep.warn("D5", "round one workpaper does not estimate what the main assets are worth (calc.revalued_book or an asset-worth section with each basis); see skills/analyze/references/valuation.md")
        else:
            rep.warn("D4", f"no {wp.name} under {data_dir}; the divergence scan cannot be checked")
        if "worth" not in low:
            rep.warn("D5", "round one conclusion does not say what the main assets are worth against the price")

    # knowledge candidates
    for k, c in enumerate(r.get("knowledge_candidates", []) or []):
        text = c.get("text", "") or ""
        nums = [float(m.group(0).replace(",", "")) for m in NUM_ANY.finditer(text) if m.group(0).replace(",", "") not in ("", "-")]
        nums = [n for n in nums if not (1900 <= n <= 2100 and n.is_integer()) and abs(n) >= 0.01]
        unverified = [n for n in nums if not matches_any(n, ctx.verified_numbers, f"{n:g}")
                      and not (pool and sig_figs(f"{n:g}") >= 3 and in_pool(n, pool))]
        status = "verified" if not unverified else "unverified"
        rep.candidates.append({"index": k, "kind": c.get("kind"), "confidence": c.get("confidence"), "status": status, "unverified": unverified[:6]})
        if c.get("kind") == "fact" and c.get("confidence") == "high" and unverified:
            rep.warn("C2", f"knowledge candidate {k + 1} (fact, high) has figures not verifiable locally {unverified[:4]}; improve.py will demote it")

    # stall signals: information about the round, not defects. The panel may consult a Thinker
    # (recorded in thinkers_consulted) or not; the Observer judges whether the stall was worked through.
    thinkers = [t.get("thinker") or "declined" for t in (r.get("thinkers_consulted") or []) if isinstance(t, dict)]
    used = f"; thinkers_consulted: {', '.join(thinkers)}" if thinkers else "; no Thinker consulted"
    open_dis = [d for d in r.get("disagreements", []) or [] if d.get("status") == "open"]
    if open_dis:
        rep.note("T1", f"stall signal: {len(open_dis)} disagreement(s) left open (Hamming 2.3 invert / Tukey 2.5 bounding){used}")
    fs = data_dir / "factsheet.json"
    if fs.exists():
        try:
            checks = json.loads(fs.read_text(encoding="utf-8")).get("cross_check", [])
            bad = {c.get("concept") for c in checks if c.get("flag") not in ("ok", None) and abs(c.get("pct_diff") or 0) > 1}
            cited = {c for c in bad if c and c in all_blob}
            if cited:
                rep.note("T2", f"stall signal: S1/S2 cross-check differs >1% on cited series {sorted(cited)} (Hamming 2.5 consistency first){used}")
        except json.JSONDecodeError:
            pass
    prev = round_path.parent / f"round-{int(r.get('round', 1)) - 1:02d}.json"
    if prev.exists():
        pa = (json.loads(prev.read_text(encoding="utf-8")).get("conclusion", {}) or {}).get("answer", "") or ""
        a, b = set(re.findall(r"\w+", answer.lower())), set(re.findall(r"\w+", pa.lower()))
        if a and b:
            jac = len(a & b) / len(a | b)
            if jac > 0.6:
                rep.note("T3", f"stall signal: conclusion overlaps previous round {jac:.0%}; the same answer is returning (Hamming 2.2){used}")
    if concl.get("confidence") == "high" and re.search(r"single quarter|single-quarter|单季", all_blob, re.I):
        rep.note("T4", f"stall signal: high-confidence conclusion with single-quarter evidence in the round (Tukey 2.4 resistant estimate){used}")


def check(round_path: Path, rep: Report, r: dict | None = None) -> dict:
    """The whole round. Pass `r` to check a round that is not yet written at `round_path`."""
    if r is None:
        r = json.loads(round_path.read_text(encoding="utf-8"))
    data_dir = round_path.parent.parent / "data"
    ctx = Ctx(r, data_dir)
    if not ctx.pool:
        rep.warn("N0", f"no local data under {data_dir}; numeric checks skipped")
    stmts = r.get("statements", [])
    for i, s in enumerate(stmts):
        check_statement(i, s, ctx, rep, is_last=(i == len(stmts) - 1))
    check_round_level(r, round_path, ctx, rep)

    gated = str(r.get("session_id", "")) >= GATE_FROM
    try:
        shown = str(round_path.relative_to(ROOT))
    except ValueError:
        shown = str(round_path)
    return {"round": shown, "gated": gated, "errors": len(rep.errors),
            "warnings": len(rep.warnings), "candidates": rep.candidates,
            "evidence_total": ctx.ev_total, "evidence_exact": ctx.ev_exact,
            "exact_share": round(ctx.ev_exact / ctx.ev_total, 3) if ctx.ev_total else None,
            "fired": rep.fired(), "stall_signals": sorted({rule_id(n) for n in rep.info if rule_id(n).startswith("T")})}


def check_turn(r: dict, round_path: Path, index: int) -> tuple[Report, dict]:
    """Statement `index` of round `r`, with the earlier turns as context (for quoting a colleague).
    Used by scripts/round.py on every write; round-level rules wait for `close`."""
    ctx = Ctx(r, round_path.parent.parent / "data")
    stmts = r.get("statements", [])
    for i in range(index):
        check_statement(i, stmts[i], ctx, Report(), is_last=False)
    t0, x0 = ctx.ev_total, ctx.ev_exact
    rep = Report()
    if not ctx.pool:
        rep.warn("N0", f"no local data under {ctx.data_dir}; numeric checks skipped")
    check_statement(index, stmts[index], ctx, rep, is_last=None)
    return rep, {"evidence_total": ctx.ev_total - t0, "evidence_exact": ctx.ev_exact - x0}


def run(path: Path) -> tuple[Report, dict]:
    rep = Report()
    summary = check(path, rep)
    return rep, summary


def main(argv):
    if not argv or argv[0].startswith("-"):
        print(__doc__)
        return 2
    path = Path(argv[0]).resolve()
    rep, summary = run(path)
    if "--json" in argv:
        out = dict(summary)
        out.update({"error_list": rep.errors, "warning_list": rep.warnings, "info": rep.info})
        print(json.dumps(out, ensure_ascii=False, indent=1))
    else:
        if "--quiet" not in argv:
            for n in rep.info:
                print("INFO ", n)
        for w in rep.warnings:
            print("WARN ", w)
        for e in rep.errors:
            print("ERROR", e)
        print(f"check_round {summary['round']}: {summary['errors']} errors, {summary['warnings']} warnings, "
              f"exact provenance {summary['evidence_exact']}/{summary['evidence_total']} evidence items"
              f"{' (gated)' if summary['gated'] else ' (report only, pre-' + GATE_FROM + ')'}")
    return 1 if rep.errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
