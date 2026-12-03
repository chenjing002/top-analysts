#!/usr/bin/env python3
"""Query handle over one session's local data: a long facts table plus stored, id-addressable results.

The raw JSON that data/fetch.py writes (avl_raw.json = S1, bme_raw.json = S2, factsheet.json =
cross-check and the optional DuckDB extras) is the storage layer. This tool turns it into one
SQLite table, `facts.sqlite`, and answers questions against it. Every `get`, `sql` and `duck`
result is written to `<data>/q/<qid>.json` and the reply carries the id, the shape and the head,
so the panel reads what it asked for and cites the id (`"source": "q07"`); scripts/check_round.py
then verifies the figures against that stored result, not against a bag of every number.

Usage (DIR is a session dir, its data/ dir, or a ts_code under data/cache/):
  python3 scripts/data.py build DIR                       (re)build facts.sqlite; fetch.py calls this
  python3 scripts/data.py describe DIR                    sources, coverage, cross-check, blocks (~300 tokens)
  python3 scripts/data.py concepts DIR [PATTERN]          find concept ids by id or Chinese label
  python3 scripts/data.py get DIR C1[,C2..] [--years A-B] [--quarters] [--native] [--full]
  python3 scripts/data.py sql DIR "SELECT ..."  [--full]  read-only SQL over facts.sqlite
  python3 scripts/data.py duck DIR "SELECT ..." [--full]  read-only SQL over bme.duckdb (quarterly, std_facts …)
  python3 scripts/data.py peek DIR qNN [--rows N] [--full]
  python3 scripts/data.py selftest DIR                    build into a scratch copy and check known cells

facts columns: source (S1|S2|S2Q), block, concept, label, end_date YYYYMMDD, period_kind
(annual|point|cumulative|single_quarter|quote|curve|segment), value (native unit), unit, value_yi
(value / 1e8 for CNY_yuan and shares, else NULL), segment, provenance (file and JSON path).
Units are native: S1 percent is 15 for 15%, S2 pct is 0.15, S2 `price` is 元/股. `get` shows money
in 亿 unless --native.

A reference such as `q07:raw:cfo@2025` names cells of a stored result (grammar at `resolve_ref`).
scripts/calc.py binds its inputs to references (`--from`, `--emit`), scripts/round.py expands
`{"ref": ...}` evidence items from them, and scripts/check_round.py re-resolves them.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DUCKDB_PATH = os.environ.get("BME_DUCKDB", "/Users/lin/Desktop/business-model-explorer/data/bme.duckdb")
BME_PY = os.environ.get("BME_PY", "/Users/lin/Desktop/business-model-explorer/.venv/bin/python")
YI = 1e8
HEAD_ROWS = 12
MONEY_UNITS = {"CNY_yuan", "shares"}
QSUFFIX = {"Q1": "0331", "Q2": "0630", "Q3": "0930", "Q4": "1231"}
SELECT_ONLY = re.compile(r"^\s*(with|select)\b", re.I)

SCHEMA = """
CREATE TABLE facts (
  source TEXT NOT NULL, block TEXT NOT NULL, concept TEXT NOT NULL, label TEXT,
  end_date TEXT NOT NULL, period_kind TEXT NOT NULL, value REAL, unit TEXT,
  value_yi REAL, segment TEXT, provenance TEXT NOT NULL);
CREATE INDEX facts_concept ON facts(concept, end_date);
CREATE INDEX facts_block ON facts(source, block);
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE queries (qid TEXT PRIMARY KEY, created_at TEXT, kind TEXT, statement TEXT,
  row_count INTEGER, columns TEXT, path TEXT);
"""


# ---------------------------------------------------------------- locating a session

def resolve_dir(arg: str) -> Path:
    """Session dir, data dir or ts_code → the data dir holding the raw JSON."""
    p = Path(arg)
    if p.is_dir():
        if (p / "data").is_dir() and not (p / "bme_raw.json").exists():
            return (p / "data").resolve()
        return p.resolve()
    cache = ROOT / "data" / "cache" / arg.upper()
    if cache.is_dir():
        return cache
    sys.exit(f"not a session dir, data dir or cached ts_code: {arg}")


def db_path(d: Path) -> Path:
    return d / "facts.sqlite"


def _load(p: Path):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _num(x):
    if isinstance(x, bool) or x is None:
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v else None


def _yi(v, unit):
    return v / YI if (v is not None and unit in MONEY_UNITS) else None


# ---------------------------------------------------------------- build

def rows_from_s1(a: dict) -> list[tuple]:
    out = []
    F = "avl_raw.json"
    fields = a.get("annual_fields") or {}

    def add(block, concept, label, end_date, kind, value, unit, prov, segment=None):
        v = _num(value)
        out.append(("S1", block, concept, label, end_date, kind, v, unit, _yi(v, unit), segment, f"{F} {prov}"))

    for k, series in (a.get("annual") or {}).items():
        meta = fields.get(k, {})
        unit = meta.get("unit", "CNY_yuan")
        for y, v in series.items():
            add("annual", k, meta.get("label_zh", k), f"{y}1231", "annual", v, unit, f"annual.{k}.{y}")
    q = a.get("quote") or {}
    if q.get("trade_date"):
        units = {"price": "price", "pe": "x", "pe_ttm": "x", "pb": "x", "total_mv": "CNY_yuan", "circ_mv": "CNY_yuan", "total_share": "shares"}
        for k, u in units.items():
            if q.get(k) is not None:
                add("quote", k, k, q["trade_date"], "quote", q[k], u, f"quote.{k}")
    qr = a.get("quarterly_revenue") or {}
    for y, d in (qr.get("data") or {}).items():
        for qk, suf in QSUFFIX.items():
            if d.get(qk) is not None:
                add("quarterly_revenue", "营业收入单季", f"营业收入 单季 {qk}", f"{y}{suf}", "single_quarter", d[qk], "CNY_yuan", f"quarterly_revenue.data.{y}.{qk}")
        if d.get("FY") is not None:
            add("quarterly_revenue", "营业收入FY", "营业收入 全年", f"{y}1231", "annual", d["FY"], "CNY_yuan", f"quarterly_revenue.data.{y}.FY")
    for p, d in (a.get("period_trend") or {}).items():
        for k, v in d.items():
            kind = "cumulative" if k == "营业收入" else "point"
            add("period_trend", k, k, p, kind, v, "CNY_yuan", f"period_trend.{p}.{k}")
    bs = a.get("balance_sheet") or {}
    labels = {f["key"]: f for f in bs.get("fields", [])}
    for key, series in (bs.get("data") or {}).items():
        f = labels.get(key, {})
        for y, v in series.items():
            if v is None:
                continue
            add("balance_sheet", key, f.get("label", key), f"{y}1231", "point", v, f.get("unit", "CNY_yuan"), f"balance_sheet.data.{key}.{y}")
    for p, d in ((a.get("main_business") or {}).get("P") or {}).items():
        kind = "annual" if p.endswith("1231") else "cumulative"
        add("main_business", "segment_revenue_total", "主营业务收入合计", p, kind, d.get("total"), "CNY_yuan", f"main_business.P.{p}.total")
        for i, item in enumerate(d.get("items", [])):
            name, rev, gp = (item + [None, None, None])[:3]
            add("main_business", "segment_revenue", f"主营收入 {name}", p, kind, rev, "CNY_yuan", f"main_business.P.{p}.items[{i}][1]", segment=name)
            if gp is not None:
                add("main_business", "segment_gross_profit", f"主营毛利 {name}", p, kind, gp, "CNY_yuan", f"main_business.P.{p}.items[{i}][2]", segment=name)
    ev = a.get("ev_items") or {}
    if ev.get("报告期"):
        for k, v in ev.items():
            if k != "报告期":
                add("ev_items", k, k, ev["报告期"], "point", v, "CNY_yuan", f"ev_items.{k}")
    return out


def rows_from_s2(h: dict) -> list[tuple]:
    out = []
    years = h.get("years") or []
    for key, met in (h.get("metrics") or {}).items():
        unit = met.get("unit") or "CNY_yuan"
        label = met.get("label") or key
        vals = met.get("values") or []
        for i, y in enumerate(years):
            v = _num(vals[i]) if i < len(vals) else None
            if v is None:
                continue
            kind = "point" if unit == "price" else "annual"
            out.append(("S2", "metric", key, label, y, kind, v, unit, _yi(v, unit), None, f"bme_raw.json metrics.{key}.values[{i}]"))
    return out


def rows_from_extras(f: dict) -> list[tuple]:
    """DuckDB supplement captured in factsheet.json (only when fetch.py ran with --duckdb)."""
    out = []
    b = (f or {}).get("bme") or {}
    if not b.get("extras"):
        return out
    kinds = {"ytd": "cumulative", "sq": "single_quarter"}
    for i, r in enumerate(b.get("latest_quarters") or []):
        ed = r.get("end_date")
        for k, v in r.items():
            if k in ("end_date", "f_ann_date", "update_flag") or _num(v) is None:
                continue
            base = k[:-3] if k.endswith("_yi") else k
            kind = next((kinds[s] for s in kinds if base.endswith("_" + s)), "point")
            unit = "shares" if "share" in base else "CNY_yuan"
            val = _num(v) * YI if k.endswith("_yi") else _num(v)
            out.append(("S2Q", "latest_quarters", base, base, ed, kind, val, unit, _yi(val, unit), None, f"factsheet.json bme.latest_quarters[{i}].{k}"))
    for i, r in enumerate(b.get("market_latest") or []):
        td = r.get("trade_date")
        units = {"close": "price", "total_share": "wan_shares", "float_share": "wan_shares", "total_mv": "wan_yuan", "circ_mv": "wan_yuan", "pe": "x", "pe_ttm": "x", "pb": "x", "dv_ttm": "percent"}
        for k, u in units.items():
            if _num(r.get(k)) is not None:
                out.append(("S2Q", "market_latest", k, f"daily_basic {k}", td, "quote", _num(r[k]), u, None, None, f"factsheet.json bme.market_latest[{i}].{k}"))
    ed = b.get("reverse_curve_end_date")
    for i, r in enumerate(b.get("reverse_curve") or []):
        for k in ("implied_g_reoi", "implied_g_fcf", "implied_g_equity"):
            if _num(r.get(k)) is not None:
                out.append(("S2Q", "reverse_curve", k, f"{k} at r", ed or "", "curve", _num(r[k]), "pct", None, f"r={r.get('r')}", f"factsheet.json bme.reverse_curve[{i}].{k}"))
    return out


def rows_from_peers(f: dict) -> list[tuple]:
    out = []
    for i, r in enumerate(((f or {}).get("bme") or {}).get("peers") or []):
        ed = r.get("end_date", "")
        for k, u in (("revenue_yi", "CNY_yuan"), ("rnoa", "pct"), ("opm", "pct"), ("ato", "x"), ("flev", "x"), ("gross_margin", "pct"), ("market_cap_yi", "CNY_yuan")):
            v = _num(r.get(k))
            if v is None:
                continue
            base = k[:-3] if k.endswith("_yi") else k
            val = v * YI if k.endswith("_yi") else v
            out.append(("S2", "peers", f"peer_{base}", f"peer {r.get('name')} {base}", ed, "annual", val, u, _yi(val, u), r.get("ts_code"), f"factsheet.json bme.peers[{i}].{k}"))
    return out


def build(d: Path, quiet: bool = False) -> dict:
    a, h, f = _load(d / "avl_raw.json"), _load(d / "bme_raw.json"), _load(d / "factsheet.json")
    if not a and not h:
        sys.exit(f"no avl_raw.json or bme_raw.json under {d}; run data/fetch.py first")
    rows = []
    if a:
        rows += rows_from_s1(a)
    if h:
        rows += rows_from_s2(h)
    rows += rows_from_extras(f) + rows_from_peers(f)
    db = db_path(d)
    tmp = db.with_suffix(".sqlite.tmp")
    if tmp.exists():
        tmp.unlink()
    con = sqlite3.connect(tmp)
    con.executescript(SCHEMA)
    con.executemany("INSERT INTO facts VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
    meta = (f or {}).get("meta") or {}
    checks = (f or {}).get("cross_check") or []
    bad = [c for c in checks if c.get("flag") == "MISMATCH"]
    m = {
        "ts_code": meta.get("ts_code") or (h or {}).get("ts_code") or (a or {}).get("code"),
        "name": meta.get("name") or (a or {}).get("name"), "industry": meta.get("industry") or (a or {}).get("industry"),
        "built_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "s1_version": (a or {}).get("version"), "s1_quote_date": ((a or {}).get("quote") or {}).get("trade_date"),
        "s1_fetched_at": (a or {}).get("fetched_at"),
        "s2_exported_at": (h or {}).get("exported_at"), "s2_years": ",".join((h or {}).get("years") or []),
        "duckdb_extras": "yes" if ((f or {}).get("bme") or {}).get("extras") else "no",
        "cross_check_n": str(len(checks)), "cross_check_mismatches": json.dumps(
            [f"{c['concept']} {c['year']}: S1 {c['avl']} vs S2 {c['bme']} ({(c['pct_diff'] or 0):+.1%})" for c in bad], ensure_ascii=False),
        "quarter_coverage": json.dumps((((f or {}).get("bme") or {}).get("coverage") or [{}])[0], ensure_ascii=False),
    }
    con.executemany("INSERT INTO meta VALUES (?,?)", [(k, "" if v is None else str(v)) for k, v in m.items()])
    # carry forward the query log of an earlier build
    qdir = d / "q"
    if qdir.is_dir():
        for p in sorted(qdir.glob("q*.json")):
            try:
                r = json.loads(p.read_text(encoding="utf-8"))
                con.execute("INSERT OR REPLACE INTO queries VALUES (?,?,?,?,?,?,?)",
                            (r["qid"], r.get("created_at"), r.get("kind"), r.get("statement"), r.get("row_count"), json.dumps(r.get("columns"), ensure_ascii=False), str(p.relative_to(d))))
            except (json.JSONDecodeError, KeyError):
                pass
    con.commit()
    con.close()
    tmp.replace(db)
    if not quiet:
        print(f"{m['ts_code']} {m['name']}: {len(rows)} facts → {db}")
    return {"rows": len(rows), "db": str(db), **m}


# ---------------------------------------------------------------- stored results

def connect(d: Path) -> sqlite3.Connection:
    db = db_path(d)
    if not db.exists():
        build(d, quiet=True)
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def next_qid(d: Path) -> str:
    qdir = d / "q"
    qdir.mkdir(exist_ok=True)
    n = 0
    for p in qdir.glob("q*.json"):
        m = re.fullmatch(r"q(\d+)", p.stem)
        if m:
            n = max(n, int(m.group(1)))
    return f"q{n + 1:02d}"


def store(d: Path, kind: str, statement: str, columns: list[str], rows: list[list], extra=None) -> dict:
    """Write a result as q/<qid>.json. `extra(qid)` returns fields to add (calc.py stores its
    evidence item this way)."""
    qid = next_qid(d)
    rec = {"qid": qid, "kind": kind, "statement": statement,
           "created_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
           "columns": columns, "row_count": len(rows), "rows": rows}
    if extra:
        rec.update(extra(qid))
    path = d / "q" / f"{qid}.json"
    path.write_text(json.dumps(rec, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    db = db_path(d)
    if db.exists():
        con = sqlite3.connect(db)
        con.execute("INSERT OR REPLACE INTO queries VALUES (?,?,?,?,?,?,?)",
                    (qid, rec["created_at"], kind, statement, len(rows), json.dumps(columns, ensure_ascii=False), f"q/{qid}.json"))
        con.commit()
        con.close()
    return rec


def load_result(d: Path, qid: str) -> dict:
    p = d / "q" / f"{qid}.json"
    if not p.exists():
        sys.exit(f"no stored result {qid} under {d / 'q'}")
    return json.loads(p.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- references to stored cells
#
# A reference names cells of a stored result, so a number is bound to its row instead of copied:
#   q07:raw:cfo@2025          column raw:cfo (the " [亿]" suffix may be left off), the FY2025 row
#   q07:raw:cfo@2016,2025     two rows;  q07:raw:cfo@2016-2025  every row in those years
#   q07:revenue@20250630+医药产品   a row matching every key;  q07:x@#3  the third row
#   q13                       a result with one value column and one row (a stored calc result)
# Row keys match a row's text cells (end_date, source, segment …) and year-like integers: exact
# first, then YYYY → YYYY1231, then a unique prefix (202509 → 20250930). A key matching several
# rows is an error that lists them.
# calc.py, round.py and check_round.py all resolve references here.

REF = re.compile(r"^(q\d{2,})(?::(.*?))?(?:@([^@]*))?$")
KEY_COLS = {"end_date", "source", "segment", "concept", "label", "unit", "block", "period_kind",
            "ts_code", "trade_date", "ann_date", "f_ann_date", "year", "y", "fy", "period", "quarter", "name"}


class RefError(ValueError):
    """A reference that does not resolve to the cells it names."""


def read_result(d: Path, qid: str, cache: dict | None = None) -> dict:
    if cache is not None and qid in cache:
        return cache[qid]
    p = d / "q" / f"{qid}.json"
    if not p.exists():
        raise RefError(f"no stored result {qid} under {d / 'q'}")
    try:
        rec = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise RefError(f"{qid}: unreadable ({e})") from e
    if cache is not None:
        cache[qid] = rec
    return rec


def is_ref(spec) -> bool:
    return isinstance(spec, str) and REF.match(spec.strip()) is not None


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _periodish(v) -> bool:
    return _is_number(v) and float(v).is_integer() and (1900 <= v <= 2100 or 19000101 <= v <= 21001231)


def _keys(row: list) -> list[str]:
    return [v for v in row if isinstance(v, str)] + [str(int(v)) for v in row if _periodish(v)]


def _year(cell: str) -> int | None:
    return int(cell[:4]) if re.fullmatch(r"(19|20)\d{2}(\d{4})?", cell) else None


def _rank(key: str, keys: list[str]) -> int:
    k = key.strip()
    if k[:2].upper() == "FY":
        k = k[2:]
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", k):
        k = k.replace("-", "")
    if k in keys:
        return 3
    if re.fullmatch(r"\d{4}", k) and k + "1231" in keys:
        return 2
    if k.isdigit() and any(c.startswith(k) for c in keys):
        return 1
    return 0


def _column(rec: dict, name: str | None) -> int:
    cols, rows = rec["columns"], rec["rows"]
    if not name:
        vals = [i for i, c in enumerate(cols) if c.lower() not in KEY_COLS
                and any(_is_number(r[i]) for r in rows) and not all(_periodish(r[i]) or r[i] is None for r in rows)]
        if len(vals) == 1:
            return vals[0]
        raise RefError(f"{rec['qid']} has several value columns {[cols[i] for i in vals]}; name one ({rec['qid']}:COLUMN@ROW)")
    for test in (lambda c: c == name, lambda c: c.split(" [")[0] == name, lambda c: c.split(" [")[0].lower() == name.lower()):
        hit = [i for i, c in enumerate(cols) if test(c)]
        if len(hit) == 1:
            return hit[0]
    raise RefError(f"{rec['qid']} has no column {name!r}; columns: {cols}")


def full_ref(spec: str, default_qid: str | None = None) -> str:
    """`raw:cfo@2025` with default q07 → `q07:raw:cfo@2025`; a full reference is returned as is."""
    spec = spec.strip()
    if default_qid and not REF.match(spec):
        spec = f"{default_qid}{spec}" if spec.startswith("@") else f"{default_qid}:{spec}"
    return spec


def resolve_ref(d: Path, spec: str, cache: dict | None = None, default_qid: str | None = None) -> dict:
    """Resolve a reference to {"qid", "column", "cells": [(label, value), ...]}, in row order for a
    range and in the order written for a comma list. Raises RefError naming what to fix."""
    spec = full_ref(spec, default_qid)
    m = REF.match(spec)
    if not m:
        raise RefError(f"not a reference: {spec!r} (expected qNN[:COLUMN][@ROW])")
    qid, col, rows_spec = m.group(1), m.group(2), m.group(3)
    rec = read_result(d, qid, cache)
    ci = _column(rec, col)
    rows = rec["rows"]
    cname = rec["columns"][ci].split(" [")[0]

    def label(r):
        ks = _keys(r)
        return ks[0] if ks else ""

    def pick_one(key: str) -> list:
        if key.startswith("#"):
            n = int(key[1:])
            if not 1 <= n <= len(rows):
                raise RefError(f"{qid} has {len(rows)} rows; {key} is out of range")
            return rows[n - 1]
        parts = key.split("+")
        scored = []
        for r in rows:
            if r[ci] is None:
                continue
            ks = _keys(r)
            ranks = [_rank(p, ks) for p in parts]
            if min(ranks) > 0:
                scored.append((sum(ranks), r))
        if not scored:
            raise RefError(f"{qid}: no row with a value in {cname!r} matches {key!r}; rows: {[label(r) for r in rows][:12]}")
        best = max(s for s, _ in scored)
        top = [r for s, r in scored if s == best]
        if len(top) > 1:
            raise RefError(f"{qid}: {key!r} matches {len(top)} rows ({[' '.join(_keys(r)) for r in top][:6]}); add a key with '+' or use #N")
        return top[0]

    if rows_spec is None or rows_spec == "":
        chosen = [(label(r), r) for r in rows if r[ci] is not None]
    elif re.fullmatch(r"(FY)?\d{4}-(FY)?\d{4}", rows_spec, re.I):
        a, b = (int(x[-4:]) for x in rows_spec.split("-"))
        chosen = [(label(r), r) for r in rows if r[ci] is not None
                  and any(y is not None and a <= y <= b for y in map(_year, _keys(r)))]
        if not chosen:
            raise RefError(f"{qid}: no row with a value in {cname!r} in {rows_spec}")
    else:
        chosen = [(k, pick_one(k)) for k in rows_spec.split(",")]
    cells = []
    for lab, r in chosen:
        v = r[ci]
        if not _is_number(v):
            raise RefError(f"{qid}: {cname!r} at {lab!r} is {v!r}, not a number")
        cells.append((lab, float(v)))
    if not cells:
        raise RefError(f"{qid}: {cname!r} has no values")
    return {"qid": qid, "column": cname, "cells": cells}


def _fmt(v):
    if v is None:
        return "—"
    if isinstance(v, float):
        if abs(v) >= 1e6:
            return f"{v:,.0f}"
        if abs(v) >= 100:
            return f"{v:,.1f}"
        return f"{v:.4g}" if abs(v) < 1 else f"{v:,.2f}"
    return str(v)


def show(rec: dict, full: bool = False, rows: int = HEAD_ROWS) -> str:
    cols = rec["columns"]
    data = rec["rows"] if full else rec["rows"][:rows]
    L = [f"{rec['qid']} · {rec['row_count']} rows × {len(cols)} cols · {rec.get('kind')}: {rec.get('statement', '')[:160]}"]
    L.append("| " + " | ".join(cols) + " |")
    L.append("|" + "---|" * len(cols))
    for r in data:
        L.append("| " + " | ".join(_fmt(v) for v in r) + " |")
    if not full and rec["row_count"] > rows:
        L.append(f"… {rec['row_count'] - rows} more rows; `peek {rec['qid']} --full` shows all. Cite as \"source\": \"{rec['qid']}\".")
    else:
        L.append(f"Cite as \"source\": \"{rec['qid']}\".")
    return "\n".join(L)


# ---------------------------------------------------------------- what a reader loaded
#
# An estimate of the data-layer text one reader took into context, so improve.py can record
# `data_tokens` per round: about one token per CJK character and one per four other characters.

def est_tokens(text: str) -> int:
    cjk = len(re.findall(r"[\u3000-\u9fff\uff00-\uffef]", text))
    return cjk + (len(text) - cjk + 3) // 4


def loaded_tokens(d: Path, since: str | None = None, until: str | None = None,
                  qids: set[str] | None = None, factsheet: bool = False) -> dict:
    """Tokens of the replies for the stored results created in [since, until] (ISO timestamps,
    compared on the UTC instant) or named in `qids`, plus factsheet.md when `factsheet` is set.
    Returns {"tokens": n, "queries": k, "factsheet_tokens": f}."""
    def instant(ts: str | None):
        if not ts:
            return None
        try:
            t = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except ValueError:
            return None
        return t.astimezone(timezone.utc) if t.tzinfo else t.replace(tzinfo=timezone.utc)
    lo, hi = instant(since), instant(until)
    qids = set(qids or ())
    tokens = n = 0
    for p in sorted((d / "q").glob("q*.json")) if (d / "q").is_dir() else []:
        try:
            rec = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        at = instant(rec.get("created_at"))
        in_window = at is not None and (lo is None or at >= lo) and (hi is None or at <= hi)
        if in_window or rec.get("qid") in qids:
            n += 1
            tokens += est_tokens(show(rec))
    fs = d / "factsheet.md"
    ft = est_tokens(fs.read_text(encoding="utf-8")) if factsheet and fs.exists() else 0
    return {"tokens": tokens + ft, "queries": n, "factsheet_tokens": ft}


# ---------------------------------------------------------------- commands

def cmd_describe(d: Path) -> str:
    con = connect(d)
    m = {r["key"]: r["value"] for r in con.execute("SELECT key, value FROM meta")}
    L = [f"# {m.get('ts_code')} {m.get('name')} · {m.get('industry')} · facts.sqlite built {m.get('built_at')}"]
    L.append(f"- S1 AshareValueLine version {m.get('s1_version')}, quote {m.get('s1_quote_date')}; S2 BME exported {m.get('s2_exported_at')}, annual {m.get('s2_years', '')[:4]}–{m.get('s2_years', '')[-8:-4]}; DuckDB extras: {m.get('duckdb_extras')}")
    cov = json.loads(m.get("quarter_coverage") or "{}")
    if cov:
        L.append(f"- quarterly filings through income {cov.get('income_last_end')}, BS {cov.get('bs_last_end')}, CF {cov.get('cf_last_end')}; daily_basic {cov.get('daily_basic_last_trade')}")
    else:
        L.append(f"- quarterly filings: not loaded (fetch.py --duckdb); `duck` queries bme.duckdb directly{' (reachable)' if duck_available() else ' (NOT reachable on this host)'}")
    mism = json.loads(m.get("cross_check_mismatches") or "[]")
    L.append(f"- cross-check S1 vs S2: {m.get('cross_check_n')} comparisons, {len(mism)} mismatches >1%" + (": " + "; ".join(mism[:6]) if mism else ""))
    L.append("- blocks (source · block · concepts · rows · periods):")
    for r in con.execute("""SELECT source, block, count(DISTINCT concept) c, count(*) n, min(end_date) lo, max(end_date) hi
                             FROM facts GROUP BY source, block ORDER BY source, block"""):
        L.append(f"  - {r['source']} · {r['block']} · {r['c']} · {r['n']} · {r['lo']}–{r['hi']}")
    groups = {}
    for r in con.execute("SELECT concept FROM facts WHERE source='S2' AND block='metric' GROUP BY concept"):
        g = r["concept"].split(":")[0] if ":" in r["concept"] else re.split(r"[_]", r["concept"])[0]
        groups[g] = groups.get(g, 0) + 1
    top = sorted(groups.items(), key=lambda kv: -kv[1])[:14]
    L.append("- S2 concept families: " + ", ".join(f"{g} ({n})" for g, n in top) + " — `concepts DIR PATTERN` to search ids and 中文 labels")
    nq = con.execute("SELECT count(*) FROM queries").fetchone()[0]
    L.append(f"- stored results: {nq} (`peek DIR qNN`). Units native: S1 percent 15 = 15%, S2 pct 0.15; `get` shows money in 亿.")
    L.append("- next: `get DIR raw:revenue,raw:cfo,raw:capex_paid --years 2016-2025` · `sql DIR \"SELECT …\"` · `duck DIR \"SELECT … FROM raw_income …\"`")
    return "\n".join(L)


def cmd_concepts(d: Path, pattern: str | None) -> str:
    con = connect(d)
    like = f"%{pattern}%" if pattern else "%"
    rows = con.execute("""SELECT source, block, concept, label, unit, count(*) n, min(end_date) lo, max(end_date) hi
                          FROM facts WHERE concept LIKE ? OR label LIKE ?
                          GROUP BY source, block, concept, label, unit ORDER BY source, block, concept LIMIT 200""", (like, like)).fetchall()
    if not rows:
        return f"no concept matches {pattern!r}"
    L = ["| source | block | concept | label | unit | n | periods |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r['source']} | {r['block']} | {r['concept']} | {r['label']} | {r['unit']} | {r['n']} | {r['lo'][:4]}–{r['hi'][:4]} |")
    if len(rows) == 200:
        L.append("(200 shown; narrow the pattern)")
    return "\n".join(L)


def resolve_concepts(con, names: list[str]) -> list[str]:
    have = {r[0] for r in con.execute("SELECT DISTINCT concept FROM facts")}
    out = []
    for n in names:
        n = n.strip()
        if n in have:
            out.append(n)
        elif f"raw:{n}" in have:
            out.append(f"raw:{n}")
        else:
            cands = [r[0] for r in con.execute("SELECT DISTINCT concept FROM facts WHERE label LIKE ? OR concept LIKE ? LIMIT 8", (f"%{n}%", f"%{n}%"))]
            if len(cands) == 1:
                out.append(cands[0])
            else:
                hint = ", ".join(cands) if cands else "none"
                sys.exit(f"unknown concept {n!r}; candidates: {hint}. Use `concepts DIR {n}`.")
    return out


def cmd_get(d: Path, names: str, years: str | None, quarters: bool, native: bool, full: bool) -> str:
    con = connect(d)
    concepts = resolve_concepts(con, names.split(","))
    where = ["concept IN (%s)" % ",".join("?" * len(concepts))]
    params: list = list(concepts)
    if years:
        a, _, b = years.partition("-")
        where.append("substr(end_date,1,4) BETWEEN ? AND ?")
        params += [a, b or a]
    if not quarters:
        where.append("period_kind IN ('annual','quote','curve','segment') OR (period_kind='point' AND substr(end_date,5,4)='1231')")
    vcol = "value" if native else "COALESCE(value_yi, value)"
    sql = f"""SELECT end_date, source, concept, {vcol} AS v, unit, period_kind, segment FROM facts
              WHERE {' AND '.join(f'({w})' for w in where)} ORDER BY end_date, source, concept"""
    rows = con.execute(sql, params).fetchall()
    if not rows:
        return "no rows; check --years, --quarters or the concept ids"
    # pivot: one row per (end_date, source, segment), one column per concept
    keyed: dict[tuple, dict] = {}
    units = {}
    for r in rows:
        k = (r["end_date"], r["source"], r["segment"] or "")
        keyed.setdefault(k, {})[r["concept"]] = r["v"]
        units[r["concept"]] = ("亿" if (r["unit"] in MONEY_UNITS and not native) else r["unit"])
    cols = ["end_date", "source"] + (["segment"] if any(k[2] for k in keyed) else []) + [f"{c} [{units[c]}]" for c in concepts]
    out_rows = []
    for (ed, src, seg), vals in sorted(keyed.items()):
        base = [ed, src] + ([seg] if "segment" in cols else [])
        out_rows.append(base + [vals.get(c) for c in concepts])
    rec = store(d, "get", f"get {names}{' --years ' + years if years else ''}{' --quarters' if quarters else ''}{' --native' if native else ''}", cols, out_rows)
    return show(rec, full=full, rows=max(HEAD_ROWS, 14))


def cmd_sql(d: Path, statement: str, full: bool) -> str:
    if not SELECT_ONLY.match(statement):
        sys.exit("sql: SELECT/WITH statements only (facts.sqlite is opened read-only)")
    con = connect(d)
    try:
        cur = con.execute(statement)
    except sqlite3.Error as e:
        sys.exit(f"sql error: {e}\n(tables: facts, meta, queries; see `python3 scripts/data.py --help`)")
    cols = [c[0] for c in cur.description]
    rows = [list(r) for r in cur.fetchall()]
    rec = store(d, "sql", statement, cols, rows)
    return show(rec, full=full)


def duck_python() -> str | None:
    cands = [BME_PY, sys.executable]
    for py in cands:
        if not py or not Path(py).exists():
            continue
        try:
            r = subprocess.run([py, "-c", "import duckdb"], capture_output=True, timeout=20)
            if r.returncode == 0:
                return py
        except (OSError, subprocess.TimeoutExpired):
            pass
    return None


def duck_available() -> bool:
    return Path(DUCKDB_PATH).exists() and duck_python() is not None


DUCK_RUNNER = r"""
import duckdb, json, sys
sql = sys.stdin.read()
con = duckdb.connect(sys.argv[1], read_only=True)
cur = con.execute(sql)
cols = [d[0] for d in cur.description]
rows = cur.fetchall()
print(json.dumps({"columns": cols, "rows": rows}, ensure_ascii=False, default=str))
"""


def cmd_duck(d: Path, statement: str, full: bool) -> str:
    if not SELECT_ONLY.match(statement):
        sys.exit("duck: SELECT/WITH statements only (bme.duckdb is opened read-only)")
    if not Path(DUCKDB_PATH).exists():
        sys.exit(f"bme.duckdb not found at {DUCKDB_PATH} (set BME_DUCKDB)")
    py = duck_python()
    if not py:
        sys.exit(f"no Python with the duckdb module found (tried BME_PY={BME_PY} and {sys.executable})")
    r = subprocess.run([py, "-c", DUCK_RUNNER, DUCKDB_PATH], input=statement, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        sys.exit("duck error: " + r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "duck error")
    res = json.loads(r.stdout)
    rec = store(d, "duck", statement, res["columns"], res["rows"])
    return show(rec, full=full)


def cmd_peek(d: Path, qid: str, rows: int, full: bool) -> str:
    return show(load_result(d, qid), full=full, rows=rows)


def cmd_selftest(d: Path) -> str:
    tmp = Path(tempfile.mkdtemp(prefix="facts-selftest-"))
    try:
        for n in ("avl_raw.json", "bme_raw.json", "factsheet.json"):
            if (d / n).exists():
                shutil.copy(d / n, tmp / n)
        info = build(tmp, quiet=True)
        con = connect(tmp)
        h = _load(d / "bme_raw.json")
        a = _load(d / "avl_raw.json")
        checks = []
        if h:
            y = h["years"][-1]
            want = h["metrics"]["raw:revenue"]["values"][-1]
            got = con.execute("SELECT value FROM facts WHERE source='S2' AND concept='raw:revenue' AND end_date=?", (y,)).fetchone()[0]
            checks.append(("S2 raw:revenue " + y, want, got))
        if a and a.get("annual", {}).get("营业收入"):
            y, want = sorted(a["annual"]["营业收入"].items())[-1]
            got = con.execute("SELECT value FROM facts WHERE source='S1' AND concept='营业收入' AND end_date=?", (y + "1231",)).fetchone()[0]
            checks.append(("S1 营业收入 " + y, want, got))
            qd = a.get("quote", {}).get("trade_date")
            if qd:
                got = con.execute("SELECT value FROM facts WHERE block='quote' AND concept='price'").fetchone()[0]
                checks.append(("S1 quote price", a["quote"]["price"], got))
        bad = [c for c in checks if c[1] is None or c[2] is None or abs(c[1] - c[2]) > 1e-6]
        L = [f"selftest {info['ts_code']}: {info['rows']} facts"] + [f"  {'ok ' if c not in bad else 'BAD'} {c[0]}: {c[1]} vs {c[2]}" for c in checks]
        if bad:
            L.append("FAILED")
        return "\n".join(L)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd, rest = argv[0], argv[1:]
    flags = {a for a in rest if a.startswith("--") and "=" not in a and a not in ("--years", "--rows")}
    full = "--full" in flags
    pos = []
    years = None
    nrows = HEAD_ROWS
    i = 0
    while i < len(rest):
        a = rest[i]
        if a == "--years":
            years = rest[i + 1]; i += 2; continue
        if a == "--rows":
            nrows = int(rest[i + 1]); i += 2; continue
        if a.startswith("--"):
            i += 1; continue
        pos.append(a); i += 1
    if not pos:
        print(f"{cmd}: needs DIR (session dir, data dir or ts_code)")
        return 2
    d = resolve_dir(pos[0])
    if cmd == "build":
        build(d)
    elif cmd == "describe":
        print(cmd_describe(d))
    elif cmd == "concepts":
        print(cmd_concepts(d, pos[1] if len(pos) > 1 else None))
    elif cmd == "get":
        if len(pos) < 2:
            print("get: needs DIR and a comma-separated concept list"); return 2
        print(cmd_get(d, pos[1], years, "--quarters" in flags, "--native" in flags, full))
    elif cmd == "sql":
        if len(pos) < 2:
            print("sql: needs DIR and a SELECT statement"); return 2
        print(cmd_sql(d, " ".join(pos[1:]), full))
    elif cmd == "duck":
        if len(pos) < 2:
            print("duck: needs DIR and a SELECT statement"); return 2
        print(cmd_duck(d, " ".join(pos[1:]), full))
    elif cmd == "peek":
        if len(pos) < 2:
            print("peek: needs DIR and a qid"); return 2
        print(cmd_peek(d, pos[1], nrows, full))
    elif cmd == "selftest":
        out = cmd_selftest(d)
        print(out)
        return 1 if "FAILED" in out else 0
    else:
        print(f"unknown command {cmd}"); return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
