#!/usr/bin/env python3
"""Write a round one turn at a time, each turn checked as it is written.

`new` opens rounds/round-NN.json, `turn` appends (or replaces) one statement after running the
round checker on it, `close` merges the conclusion and runs the whole-round gate, and every write
re-renders round-NN.md. A turn or close with checker errors is not written (exit 1) unless
--force; warnings and notes are printed. Evidence items can name what they cite instead of
copying it:
  {"ref": "q07:raw:cfo@2016,2025", "claim": "…"}   cells of a stored result (scripts/data.py);
                                                   `values` are filled from the reference
  {"ref": ["q07:raw:cfo@2025", "q09:capex@2025"]}  several references in one item
  {"ref": "q13", "claim": "…"}                     a calc stored by `calc.py --emit`; expands to
                                                   its full item (calc, inputs, result)
Anything else (SRC, AR, KB, a hypothesis with `unverifiable`) passes through as written.

Usage (SESSION is sessions/<ts_code>/<session_id>, holding session.json):
  python3 scripts/round.py new SESSION --question "…" --by EXPERT [--why "…"] [--participants a,b]
  python3 scripts/round.py turn SESSION [--round N] [--replace K] [--dry-run] [--force] < turn.json
  python3 scripts/round.py turn SESSION --expert EXPERT --confidence medium --text "…" [--ev REF[::CLAIM]] …
  python3 scripts/round.py close SESSION [--round N] [--dry-run] [--force] < close.json
  python3 scripts/round.py render SESSION [--round N]

turn.json   {"expert", "text", "confidence", "evidence": [...], "challenges", "concessions", "thinker_used"}
close.json  any of {"conclusion": {"answer", "confidence", "what_would_change_our_mind",
            "open_questions"}, "disagreements", "next_question_candidates", "thinkers_consulted",
            "knowledge_candidates", "where_it_went"}; keys left out keep their current value
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_round  # noqa: E402
import data as dataq  # noqa: E402
import render_round  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EXPERTS = {p.stem for p in (ROOT / "experts").glob("*.md") if not p.name.startswith("_")}
CLOSE_KEYS = ("conclusion", "disagreements", "next_question_candidates", "thinkers_consulted",
              "knowledge_candidates", "where_it_went")
TURN_KEYS = ("expert", "phase", "timestamp", "text", "evidence", "challenges", "concessions",
             "confidence", "thinker_used")


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def session(arg: str) -> tuple[Path, dict]:
    d = Path(arg).resolve()
    sj = d / "session.json"
    if not sj.exists():
        sys.exit(f"no session.json in {d}; create the session first (skills/analyze/SKILL.md)")
    return d, json.loads(sj.read_text(encoding="utf-8"))


def round_path(d: Path, n: int | None) -> Path:
    if n is None:
        have = sorted((d / "rounds").glob("round-*.json"))
        if not have:
            sys.exit(f"no round in {d / 'rounds'}; start one with `round.py new`")
        return have[-1]
    p = d / "rounds" / f"round-{n:02d}.json"
    if not p.exists():
        sys.exit(f"no {p.relative_to(d)}")
    return p


def write(p: Path, r: dict) -> None:
    p.write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    p.with_suffix(".md").write_text(render_round.render(r), encoding="utf-8")


def report(rep: check_round.Report, quiet_info: bool = False) -> None:
    if not quiet_info:
        for n in rep.info:
            print("INFO ", n)
    for w in rep.warnings:
        print("WARN ", w)
    for e in rep.errors:
        print("ERROR", e)


def read_stdin_json(what: str) -> dict:
    if sys.stdin.isatty():
        sys.exit(f"{what}: pass the JSON on stdin (heredoc or < file), or use the flags")
    try:
        return json.loads(sys.stdin.read())
    except json.JSONDecodeError as e:
        sys.exit(f"{what}: stdin is not JSON ({e})")


# ---------- evidence references ----------

def sig6(v: float) -> float:
    """Six significant figures: well inside the checker's 1% tolerance, readable in the rendered round."""
    return float(f"{v:.6g}")


def _value_keys(refs: list[str], resolved: list[dict]) -> list[str]:
    """Readable keys for `values`: the row label for one reference, column and row for several."""
    one_col = len({r["column"] for r in resolved}) == 1
    one_cell = sum(len(r["cells"]) for r in resolved) == 1
    keys = []
    for spec, res in zip(refs, resolved):
        written = spec.rsplit("@", 1)[1].split(",") if "@" in spec else []
        for k, (label, _) in enumerate(res["cells"]):
            row = written[k] if len(written) == len(res["cells"]) else label
            keys.append(row if one_col and not one_cell else f"{res['column']} {row}".strip())
    seen: dict[str, int] = {}
    out = []
    for k in keys:
        seen[k] = seen.get(k, 0) + 1
        out.append(k if seen[k] == 1 else f"{k} ({seen[k]})")
    return out


def expand(item: dict, data_dir: Path, cache: dict) -> dict:
    """A `ref` item → a full evidence item with its values (or its stored calc) bound."""
    if not isinstance(item, dict) or "ref" not in item or item.get("calc"):
        return item
    ref = item["ref"]
    extra = {k: v for k, v in item.items() if k not in ("ref", "values")}
    if isinstance(ref, str) and re.fullmatch(r"q\d{2,}", ref.strip()):
        rec = dataq.read_result(data_dir, ref.strip(), cache)
        if rec.get("kind") == "calc" and isinstance(rec.get("evidence"), dict):
            ev = dict(rec["evidence"])
            ev["id"] = rec["qid"]
            ev.update(extra)
            return ev
    refs = ref if isinstance(ref, list) else [ref]
    resolved = [dataq.resolve_ref(data_dir, s, cache) for s in refs]
    keys = _value_keys(refs, resolved)
    values = dict(zip(keys, [sig6(v) for r in resolved for _, v in r["cells"]]))
    qid = resolved[0]["qid"]
    rec = dataq.read_result(data_dir, qid, cache)
    stmt = rec.get("statement", "")
    src = extra.pop("source", None) or f"{qid} {stmt if stmt.startswith(rec.get('kind', '')) else rec.get('kind', '') + ' ' + stmt}"
    if not src.startswith(qid):
        src = f"{qid} {src}"
    claim = extra.pop("claim", None) or "; ".join(f"{k}: {v:.4g}" for k, v in values.items())
    return {"claim": claim, "source": src[:140], "ref": ref, "values": values, **extra}


# ---------- commands ----------

def cmd_new(a) -> int:
    d, s = session(a.session)
    have = sorted((d / "rounds").glob("round-*.json"))
    n = (int(re.search(r"(\d+)", have[-1].stem).group(1)) + 1) if have else 1
    if have:
        last = json.loads(have[-1].read_text(encoding="utf-8"))
        if not last.get("ended_at"):
            print(f"WARN  {have[-1].name} is not closed (`round.py close`)")
    parts = [p.strip() for p in a.participants.split(",")] if a.participants else list(s.get("experts") or [])
    unknown = [p for p in parts + [a.by] if p not in EXPERTS]
    if unknown:
        sys.exit(f"unknown expert(s) {unknown}; known: {sorted(EXPERTS)}")
    if a.by not in parts:
        parts.append(a.by)
    r = {"round": n, "session_id": s["session_id"], "ts_code": (s.get("company") or {}).get("ts_code") or d.parent.name,
         "started_at": now(), "question": a.question, "initiated_by": a.by,
         "why_this_question": a.why or "", "participants": parts, "statements": [], "disagreements": [],
         "conclusion": {}, "next_question_candidates": [], "thinkers_consulted": [], "knowledge_candidates": []}
    (d / "rounds").mkdir(exist_ok=True)
    p = d / "rounds" / f"round-{n:02d}.json"
    write(p, r)
    print(f"opened {p.relative_to(ROOT) if p.is_relative_to(ROOT) else p} · participants {', '.join(parts)}")
    print(f"next: python3 scripts/round.py turn {a.session} < turn.json")
    return 0


def build_turn(a, data_dir: Path) -> dict:
    if a.expert:
        t = {"expert": a.expert, "text": a.text or "", "confidence": a.confidence, "evidence": []}
        for ev in a.ev or []:
            ref, _, claim = ev.partition("::")
            t["evidence"].append({"ref": ref.strip(), **({"claim": claim.strip()} if claim.strip() else {})})
    else:
        t = read_stdin_json("turn")
    missing = [k for k in ("expert", "text", "confidence") if not t.get(k)]
    if missing:
        sys.exit(f"turn needs {missing}")
    if t["confidence"] not in ("high", "medium", "low"):
        sys.exit("confidence must be high, medium or low")
    if t["expert"] not in EXPERTS:
        sys.exit(f"unknown expert {t['expert']!r}; known: {sorted(EXPERTS)}")
    unknown = [k for k in t if k not in TURN_KEYS]
    if unknown:
        sys.exit(f"turn has unknown keys {unknown}; allowed: {list(TURN_KEYS)}")
    cache: dict = {}
    ev = []
    for j, item in enumerate(t.get("evidence") or []):
        try:
            ev.append(expand(item, data_dir, cache))
        except dataq.RefError as e:
            sys.exit(f"evidence {j + 1}: {e}")
    return {"expert": t["expert"], "phase": t.get("phase", "discussion"), "timestamp": t.get("timestamp") or now(),
            "text": t["text"], "evidence": ev, "challenges": t.get("challenges") or [],
            "concessions": t.get("concessions") or [], "confidence": t["confidence"],
            "thinker_used": t.get("thinker_used")}


def cmd_turn(a) -> int:
    d, _ = session(a.session)
    p = round_path(d, a.round)
    r = json.loads(p.read_text(encoding="utf-8"))
    stmt = build_turn(a, d / "data")
    stmts = r.setdefault("statements", [])
    if a.replace:
        if not 1 <= a.replace <= len(stmts):
            sys.exit(f"--replace {a.replace}: the round has {len(stmts)} turns")
        idx = a.replace - 1
        stmts[idx] = stmt
    else:
        idx = len(stmts)
        stmts.append(stmt)
    if stmt["expert"] not in r.setdefault("participants", []):
        r["participants"].append(stmt["expert"])
        print(f"NOTE  {stmt['expert']} joins the participants")
    rep, counts = check_round.check_turn(r, p, idx)
    report(rep)
    tag = f"t{idx + 1} {stmt['expert']}"
    line = f"{tag}: {len(rep.errors)} errors, {len(rep.warnings)} warnings, exact provenance {counts['evidence_exact']}/{counts['evidence_total']}"
    if rep.errors and not a.force:
        print(f"{line} — not written; fix and resend" + (f" with --replace {idx + 1}" if a.replace else ""))
        return 1
    if a.dry_run:
        print(f"{line} — dry run, not written")
        return 1 if rep.errors else 0
    if r.get("ended_at"):
        print("NOTE  the round is closed; run `round.py close` again to re-check it whole")
    write(p, r)
    print(f"{line} — {'replaced' if a.replace else 'written'} ({len(stmts)} turns in {p.name}{', forced' if rep.errors else ''})")
    return 0


def cmd_close(a) -> int:
    d, s = session(a.session)
    p = round_path(d, a.round)
    r = json.loads(p.read_text(encoding="utf-8"))
    c = read_stdin_json("close")
    unknown = [k for k in c if k not in CLOSE_KEYS]
    if unknown:
        sys.exit(f"close has unknown keys {unknown}; allowed: {list(CLOSE_KEYS)}")
    for k in CLOSE_KEYS:
        if k in c:
            r[k] = c[k]
    concl = r.get("conclusion") or {}
    if not concl.get("answer") or concl.get("confidence") not in ("high", "medium", "low"):
        sys.exit("close needs conclusion.answer and conclusion.confidence (high, medium or low)")
    if not r.get("statements"):
        sys.exit("the round has no turns")
    r.setdefault("ended_at", now())
    rep = check_round.Report()
    summary = check_round.check(p, rep, r=r)
    report(rep, quiet_info=True)
    line = (f"{p.name}: {summary['errors']} errors, {summary['warnings']} warnings, exact provenance "
            f"{summary['evidence_exact']}/{summary['evidence_total']} evidence items")
    if rep.errors and not a.force:
        print(f"{line} — not closed; fix and resend")
        return 1
    if a.dry_run:
        print(f"{line} — dry run, not written")
        return 1 if rep.errors else 0
    write(p, r)
    s["rounds"] = max(int(s.get("rounds") or 0), int(r["round"]))
    (d / "session.json").write_text(json.dumps(s, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{line} — closed and rendered; session rounds = {s['rounds']}")
    print(f"next: Observe, then python3 scripts/improve.py ingest {p.relative_to(ROOT) if p.is_relative_to(ROOT) else p}")
    return 0


def cmd_render(a) -> int:
    d, _ = session(a.session)
    p = round_path(d, a.round)
    write(p, json.loads(p.read_text(encoding="utf-8")))
    print(f"rendered {p.with_suffix('.md').name}")
    return 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="round.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new", help="open the next round")
    n.add_argument("session")
    n.add_argument("--question", required=True)
    n.add_argument("--by", required=True, help="the expert who raised the opening topic")
    n.add_argument("--why", help="why this question now")
    n.add_argument("--participants", help="comma-separated expert slugs (default: session experts)")
    t = sub.add_parser("turn", help="append or replace one statement, checked on write")
    t.add_argument("session")
    t.add_argument("--round", type=int)
    t.add_argument("--replace", type=int, metavar="K", help="replace turn K (1-based) instead of appending")
    t.add_argument("--expert")
    t.add_argument("--text")
    t.add_argument("--confidence", choices=("high", "medium", "low"))
    t.add_argument("--ev", action="append", metavar="REF[::CLAIM]", help="a reference evidence item (repeatable)")
    t.add_argument("--dry-run", action="store_true")
    t.add_argument("--force", action="store_true", help="write despite checker errors")
    c = sub.add_parser("close", help="merge conclusion fields and run the whole-round gate")
    c.add_argument("session")
    c.add_argument("--round", type=int)
    c.add_argument("--dry-run", action="store_true")
    c.add_argument("--force", action="store_true")
    rr = sub.add_parser("render", help="re-render round-NN.md")
    rr.add_argument("session")
    rr.add_argument("--round", type=int)
    a = ap.parse_args(argv)
    return {"new": cmd_new, "turn": cmd_turn, "close": cmd_close, "render": cmd_render}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
