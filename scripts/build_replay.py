#!/usr/bin/env python3
"""Build a self-contained replay page for one analysis session.

The page shows how a round was actually executed: every orchestrator tool call, each
subagent, the artifacts each step read and wrote, the eleven discussion turns with their
evidence provenance, the Observer's findings and the improve-loop outputs, laid against the
workflow the skill prescribed at the session's git revision.

Inputs
  --session   sessions/<ts_code>/<session_id>
  --transcript  the Claude Code transcript (.jsonl) of the run; its sibling directory
                <id>/subagents/*.jsonl holds the subagent traces
  --stages    a JSON file with the stage boundaries and findings for this run (hand-curated;
              see sessions/000915.SZ/2026-11-25-01/replay-stages.json)
  --out       the HTML file to write (default site/replay/<ts_code>-<session_id>.html)

The template lives next to this script (replay_template.html); the page embeds all data as
one JSON object and needs no server.
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH_RE = re.compile(
    r"(?<![\w/])((?:sessions|scripts|experts|knowledge|observer|skills|source-files|data|Thinkers|site)/[\w\-./ ·—–()一-鿿]*?\.(?:md|json|jsonl|py|sh|pdf|html|sqlite|duckdb))"
)
WRITE_HINTS = (
    "cat >", ">>", "sed -i", "'w')", '"w")', "json.dump(", "sync.sh", "improve.py ingest",
    "improve.py proposals", "fetch.py", "render_round.py", "open(p,'w')", "write_text(",
)


def parse_ts(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def load_jsonl(path: str) -> list[dict]:
    out = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out


def text_of(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return ""


def classify_tool(tool: str, inp: dict) -> str:
    if tool == "Agent":
        return "delegate"
    if tool in ("Write", "Edit", "NotebookEdit"):
        return "write"
    if tool == "Skill":
        return "skill"
    if tool == "Monitor":
        return "wait"
    if tool == "Bash":
        cmd = inp.get("command", "")
        return "mutate" if any(h in cmd for h in WRITE_HINTS) else "query"
    return "read"


def artifacts_in(text: str) -> list[str]:
    seen = []
    for m in PATH_RE.findall(text or ""):
        p = m.strip()
        p = p.replace("/Users/lin/Desktop/top-analysts/", "")
        if p not in seen:
            seen.append(p)
    return seen


WRITE_LINE = re.compile(r"(cat\s*>>?|>>|sed -i|--out\b|json\.dump\(|write_text\(|\.write\(|open\([^)]*['\"]w['\"]|^\s*\w+\s*=\s*['\"](?:sessions|scripts|experts|knowledge|observer|skills)/)")
IMPLIED_WRITES = [
    (re.compile(r"fetch\.py .*--out (\S+)"), lambda m: [m.group(1).rstrip("/") + "/factsheet.md", m.group(1).rstrip("/") + "/factsheet.json"]),
    (re.compile(r"render_round\.py (\S+round-\d+)\.json"), lambda m: [m.group(1).replace("/rounds/", "/rounds/") + ".md"]),
    (re.compile(r"improve\.py ingest"), lambda m: ["observer/log.jsonl", "observer/metrics.jsonl", "knowledge/playbook.md", "knowledge/facts/", "knowledge/hypotheses/"]),
    (re.compile(r"improve\.py proposals"), lambda m: ["observer/proposals/"]),
    (re.compile(r"sync\.sh\s+[\"']"), lambda m: ["sessions/index.json", "git commit + push"]),
]


def written_paths(tool: str, inp: dict, paths: list[str]) -> list[str]:
    """Which of the paths a call touches look written, by line context (heuristic)."""
    if tool in ("Write", "Edit", "NotebookEdit"):
        return [inp.get("file_path", "").replace("/Users/lin/Desktop/top-analysts/", "")]
    if tool != "Bash":
        return []
    cmd = inp.get("command", "")
    out = []
    mutating_script = bool(re.search(r"json\.dump\(|open\([^)]*['\"]w['\"]|write_text\(|\.write\(", cmd))
    for line in cmd.splitlines():
        for p in paths:
            if p.endswith((".py", ".sh")):
                continue  # scripts are run, not written, from Bash
            if p in line:
                if WRITE_LINE.search(line) and (mutating_script or not re.match(r"^\s*\w+\s*=", line)):
                    if p not in out:
                        out.append(p)
    for rx, fn in IMPLIED_WRITES:
        m = rx.search(cmd)
        if m:
            for p in fn(m):
                if p not in out:
                    out.append(p)
    return [p for p in out if p.endswith("/") or " " in p or os.path.exists(os.path.join(ROOT, p))]


def extract_events(entries: list[dict]) -> list[dict]:
    events: list[dict] = []
    usage_seen: set[str] = set()
    for d in entries:
        t = d.get("type")
        ts = d.get("timestamp")
        if t == "queue-operation":
            c = d.get("content", "")
            if "Subagent hand-back" in c:
                m = re.search(r'from="([^"]+)"', c)
                body = c.split("The report follows:", 1)[-1].strip()
                events.append({"kind": "handback", "ts": ts, "agent": m.group(1) if m else None, "text": body})
            continue
        if t not in ("user", "assistant"):
            continue
        msg = d.get("message") or {}
        content = msg.get("content")
        usage = msg.get("usage") or {}
        msgid = msg.get("id")
        base = {"ts": ts, "model": msg.get("model"), "msgid": msgid}
        if t == "user":
            if isinstance(content, str):
                if d.get("isMeta"):
                    continue
                events.append({**base, "kind": "user", "text": content})
                continue
            for b in content or []:
                if b.get("type") == "tool_result":
                    rc = b.get("content")
                    txt = rc if isinstance(rc, str) else text_of(rc)
                    events.append({**base, "kind": "tool_result", "tool_use_id": b.get("tool_use_id"),
                                   "text": txt, "is_error": bool(b.get("is_error"))})
                elif b.get("type") == "text":
                    txt = b["text"]
                    kind = "user"
                    if txt.startswith("Base directory for this skill"):
                        kind = "skill_content"
                    elif txt.startswith("<task-notification>"):
                        kind = "notification"
                    elif txt.startswith("<system-reminder>") or txt.startswith("<local-command"):
                        kind = "system"
                    elif "Subagent hand-back" in txt or txt.startswith("<agent-message"):
                        kind = "handback_delivered"
                    if d.get("isMeta") and kind == "user":
                        kind = "system"
                    events.append({**base, "kind": kind, "text": txt})
        else:
            first = msgid not in usage_seen
            usage_seen.add(msgid)
            u = {k: usage.get(k, 0) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens",
                                                "cache_creation_input_tokens")} if first else None
            for b in content or []:
                bt = b.get("type")
                if bt == "thinking":
                    events.append({**base, "kind": "thinking", "text": b.get("thinking", ""), "usage": u}); u = None
                elif bt == "text":
                    events.append({**base, "kind": "say", "text": b["text"], "usage": u}); u = None
                elif bt == "tool_use":
                    inp = b.get("input") or {}
                    paths = artifacts_in(json.dumps(inp, ensure_ascii=False))
                    events.append({**base, "kind": "tool_use", "tool": b.get("name"), "tool_use_id": b.get("id"),
                                   "input": inp, "cls": classify_tool(b.get("name"), inp),
                                   "artifacts": paths, "writes": written_paths(b.get("name"), inp, paths), "usage": u}); u = None
    starts = {e["tool_use_id"]: e for e in events if e["kind"] == "tool_use"}
    for e in events:
        if e["kind"] == "tool_result" and e.get("tool_use_id") in starts:
            s = starts[e["tool_use_id"]]
            try:
                dt = (parse_ts(e["ts"]) - parse_ts(s["ts"])).total_seconds()
                s["duration_s"] = round(dt, 3)
                e["duration_s"] = round(dt, 3)
            except (TypeError, ValueError):
                pass
            s["result_idx"] = None  # filled after indexing
    return events


def git_show(rev: str, path: str) -> str | None:
    try:
        return subprocess.run(["git", "show", f"{rev}:{path}"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    except subprocess.CalledProcessError:
        return None


def read(path: str) -> str:
    with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
        return fh.read()


def evidence_provenance(item: dict) -> str:
    src = (item.get("source") or "").strip()
    if "unverifiable" in item:
        return "unverifiable"
    if src.startswith("SRC") or src.startswith("source-files"):
        return "source"
    if src.startswith("derived") or "formula" in item:
        return "derived"
    if src.lower().startswith(("s1", "s2", "duckdb", "knowledge", "kb", "experts/", "role card", "thinkers")):
        return "data" if src.lower().startswith(("s1", "s2", "duckdb")) else "card"
    return "data" if "values" in item else "other"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--session", required=True)
    ap.add_argument("--transcript", required=True)
    ap.add_argument("--stages", required=True)
    ap.add_argument("--out")
    args = ap.parse_args()

    sess_dir = os.path.join(ROOT, args.session)
    session = json.load(open(os.path.join(sess_dir, "session.json"), encoding="utf-8"))
    ts_code = session["company"]["ts_code"]
    sid = session["session_id"]
    curated = json.load(open(args.stages, encoding="utf-8"))

    # ---- main transcript -------------------------------------------------------------
    main_entries = load_jsonl(args.transcript)
    events = extract_events(main_entries)
    cost = next((d for d in main_entries if d.get("type") == "cost-state"), None)
    t0 = parse_ts(next(e["ts"] for e in events if e.get("ts")))
    t_end = parse_ts(max(e["ts"] for e in events if e.get("ts")))
    idx_by_tool_use = {}
    for i, e in enumerate(events):
        e["i"] = i
        if e.get("ts"):
            e["t"] = round((parse_ts(e["ts"]) - t0).total_seconds(), 3)
        if e["kind"] == "tool_use":
            idx_by_tool_use[e["tool_use_id"]] = i
    for e in events:
        if e["kind"] == "tool_result" and e.get("tool_use_id") in idx_by_tool_use:
            e["call_idx"] = idx_by_tool_use[e["tool_use_id"]]
            events[e["call_idx"]]["result_idx"] = e["i"]
            events[e["call_idx"]]["is_error"] = e.get("is_error", False)

    # stage assignment from curated boundaries (event index ranges, inclusive)
    stages = curated["stages"]
    bounds = [parse_ts(st["start_ts"]) for st in stages]
    for k, st in enumerate(stages):
        lo = bounds[k]
        hi = bounds[k + 1] if k + 1 < len(bounds) else None
        idx = [e["i"] for e in events if e.get("ts") and parse_ts(e["ts"]) >= lo and (hi is None or parse_ts(e["ts"]) < hi)]
        a, b = (idx[0], idx[-1]) if idx else (0, -1)
        st["events"] = [a, b]
        st["start_t"] = events[a].get("t")
        st["end_t"] = events[b].get("t")
        st["start_ts"] = events[a].get("ts")
        st["end_ts"] = events[b].get("ts")
        calls = [e for e in events[a:b + 1] if e["kind"] == "tool_use"]
        st["tool_calls"] = len(calls)
        st["tools"] = dict(collections.Counter(e["tool"] for e in calls))
        st["classes"] = dict(collections.Counter(e["cls"] for e in calls))
        st["errors"] = sum(1 for e in calls if e.get("is_error"))
        written, readp = [], []
        for e in calls:
            written.extend(e.get("writes", []))
            readp.extend(p for p in e.get("artifacts", []) if p not in e.get("writes", []))
        st["artifacts_written"] = sorted(set(written))
        st["artifacts_read"] = sorted(set(readp) - set(written))
        out_tok = 0
        for e in events[a:b + 1]:
            if e.get("usage"):
                out_tok += e["usage"].get("output_tokens", 0)
        st["output_tokens"] = out_tok
        for e in events[a:b + 1]:
            e["stage"] = st["id"]

    # ---- subagents --------------------------------------------------------------------
    sub_dir = args.transcript[:-6]  # strip .jsonl
    agents = {}
    for mp in sorted(glob.glob(os.path.join(sub_dir, "subagents", "*.meta.json"))):
        aid = os.path.basename(mp).split(".")[0].replace("agent-", "")
        meta = json.load(open(mp, encoding="utf-8"))
        ents = load_jsonl(mp.replace(".meta.json", ".jsonl"))
        evs = extract_events(ents)
        usage = collections.Counter()
        for d in ents:
            u = (d.get("message") or {}).get("usage") or {}
            for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"):
                usage[k] += u.get(k, 0)
        tss = [e["ts"] for e in evs if e.get("ts")]
        prompt = next((e["text"] for e in evs if e["kind"] == "user"), "")
        report = ""
        for e in reversed(evs):
            if e["kind"] == "tool_use" and e.get("tool") == "SubagentHandback":
                report = json.dumps(e["input"], ensure_ascii=False, indent=1)
                break
        if not report:
            report = next((e["text"] for e in events if e["kind"] == "handback" and e.get("agent") == aid), "")
        for i, e in enumerate(evs):
            e["i"] = i
            if e.get("ts"):
                e["t"] = round((parse_ts(e["ts"]) - t0).total_seconds(), 3)
        spawn = next((e for e in events if e["kind"] == "tool_use" and e.get("tool") == "Agent"
                      and e["tool_use_id"] == meta.get("toolUseId")), None)
        agents[aid] = {
            "id": aid,
            "description": meta.get("description"),
            "agent_type": meta.get("agentType"),
            "spawn_idx": spawn["i"] if spawn else None,
            "model": next((e.get("model") for e in evs if e.get("model")), None),
            "start_ts": min(tss) if tss else None,
            "end_ts": max(tss) if tss else None,
            "start_t": round((parse_ts(min(tss)) - t0).total_seconds(), 3) if tss else None,
            "end_t": round((parse_ts(max(tss)) - t0).total_seconds(), 3) if tss else None,
            "usage": dict(usage),
            "tools": dict(collections.Counter(e["tool"] for e in evs if e["kind"] == "tool_use")),
            "prompt": prompt,
            "report": report,
            "events": evs,
            "handback_idx": [e["i"] for e in events if e["kind"] == "handback" and e.get("agent") == aid],
        }
        if spawn:
            spawn["agent_id"] = aid

    # ---- round, observer, improve outputs ---------------------------------------------
    rnd = json.load(open(os.path.join(sess_dir, "rounds", "round-01.json"), encoding="utf-8"))
    for n, s in enumerate(rnd["statements"], 1):
        s["n"] = n
        for ev in s.get("evidence", []):
            ev["prov"] = evidence_provenance(ev)
        sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z\"'“])", s["text"])
        qs = [x.strip() for x in sentences if x.strip().endswith("?")]
        s["question"] = qs[-1] if qs else None
    log_lines = [json.loads(l) for l in open(os.path.join(ROOT, "observer", "log.jsonl"), encoding="utf-8")
                 if f'"{ts_code}/{sid}"' in l]
    metrics = [json.loads(l) for l in open(os.path.join(ROOT, "observer", "metrics.jsonl"), encoding="utf-8")
               if f'"{ts_code}/{sid}"' in l]
    weaknesses = [l for l in log_lines if l.get("kind") == "weakness"]
    for k, w in enumerate(weaknesses, 1):
        w["label"] = f"W{k}"
        w["resolution"] = curated.get("weakness_resolution", {}).get(f"W{k}")
    patterns = [l for l in log_lines if l.get("kind") == "pattern"]

    def opt(path):
        p = os.path.join(ROOT, path)
        return open(p, encoding="utf-8").read() if os.path.exists(p) else None

    rev = session.get("workflow_git_revision")
    docs = {
        "workpaper": read(f"{args.session}/data/workpaper-round-01.md"),
        "observer_note": read(f"{args.session}/observer/round-01.md"),
        "round_md": read(f"{args.session}/rounds/round-01.md"),
        "factsheet": read(f"{args.session}/data/factsheet.md"),
        "skill_at_revision": git_show(rev, "skills/analyze/SKILL.md") if rev else None,
        "observe_skill_at_revision": git_show(rev, "skills/observe/SKILL.md") if rev else None,
        "knowledge_facts": opt(f"knowledge/facts/{ts_code.split('.')[0]}.md"),
        "knowledge_hypotheses": opt(f"knowledge/hypotheses/{ts_code.split('.')[0]}.md"),
        "proposals": {os.path.basename(p): open(p, encoding="utf-8").read()
                      for p in sorted(glob.glob(os.path.join(ROOT, "observer", "proposals", "2026-11-25-*.md")))},
    }
    commit = curated.get("commit")
    card_diff = None
    if commit:
        try:
            card_diff = subprocess.run(["git", "show", commit, "--", "experts/stephen-penman.md", "knowledge/playbook.md",
                                        "skills/analyze/CHECKLIST.md"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
        except subprocess.CalledProcessError:
            pass

    # ---- totals -----------------------------------------------------------------------
    calls = [e for e in events if e["kind"] == "tool_use"]
    totals = {
        "duration_s": round((t_end - t0).total_seconds(), 1),
        "tool_calls": len(calls),
        "by_tool": dict(collections.Counter(e["tool"] for e in calls)),
        "by_class": dict(collections.Counter(e["cls"] for e in calls)),
        "errors": sum(1 for e in calls if e.get("is_error")),
        "model_messages": len({e["msgid"] for e in events if e.get("msgid") and e["kind"] in ("thinking", "say", "tool_use")}),
        "thinking_blocks": sum(1 for e in events if e["kind"] == "thinking"),
        "thinking_visible": sum(1 for e in events if e["kind"] == "thinking" and e.get("text")),
        "say": sum(1 for e in events if e["kind"] == "say"),
        "handbacks_queued": sum(1 for e in events if e["kind"] == "handback"),
        "subagents": len(agents),
        "files_written": sorted({p for e in calls for p in e.get("writes", [])}),
        "cost": cost,
    }

    data = {
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "session": session,
        "transcript_id": os.path.basename(args.transcript)[:-6],
        "t0": t0.isoformat(),
        "tz_note": "Clock times are shown in the machine's local time (UTC−8); the round file's own timestamps are the panel's narrative times, not the wall clock.",
        "totals": totals,
        "stages": stages,
        "designed": curated["designed"],
        "events": events,
        "agents": agents,
        "round": rnd,
        "observer": {"weaknesses": weaknesses, "patterns": patterns, "log": log_lines, "metrics": metrics},
        "docs": docs,
        "card_diff": card_diff,
        "flow": curated["flow"],
        "findings": curated["findings"],
        "commit": commit,
        "live_link": curated.get("live_link"),
    }

    tpl = open(os.path.join(ROOT, "scripts", "replay_template.html"), encoding="utf-8").read()
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = tpl.replace("/*__TITLE__*/", f"{session['company']['name']} {ts_code} · replay {sid}")
    html = html.replace("/*__DATA__*/", payload)
    out = args.out or os.path.join(ROOT, "site", "replay", f"{ts_code}-{sid}.html")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(html)
    print(f"{out}: {len(events)} events, {len(agents)} subagents, {len(stages)} stages, {os.path.getsize(out)/1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
