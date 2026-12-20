# Copyright 2026 Specfuse Contributors
# Licensed under the Apache License, Version 2.0. See LICENSE.
"""`specfuse authoring status` — where product definition stands, read only.

Reads the idea dossiers under docs/product/backlog/ through the reference reader
(dossier.py) and, when it resolves, the orchestration repo's registry and event
logs. Writes nothing and needs no network. The JSON shape is documented in
docs/coordinator-contract.md, "`specfuse authoring status`", and
tests/test_coordinator_contract.py holds the two together.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

from . import __version__, dossier

CONTRACT_VERSION = 1
BACKLOG_DIR = Path("docs/product/backlog")
CONFIG = Path(".specfuse/authoring/config.yml")
IDEA_FILE = re.compile(r"^IDEA-\d+.*\.md$")

STATES = ("idea", "shaping", "ready", "specified", "minted", "delivered", "parked", "dropped")
IN_FLIGHT = ("idea", "shaping", "ready", "specified")
INITIATIVE_STATES = ("drafting", "validating")
DEFAULT_STALE_DAYS = 90


# --------------------------------------------------------------------------- #
# Time


def _utc(value: object) -> datetime | None:
    """A `state_changed`-style UTC time, or None when absent or unreadable."""
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _git_last_commit(path: Path) -> datetime | None:
    try:
        out = subprocess.run(
            ["git", "log", "-1", "--format=%cI", "--", path.name],
            cwd=path.parent, capture_output=True, text=True, timeout=10,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return _utc(out) if out else None


def _since(fm: dict, d: dossier.Dossier, path: Path) -> tuple[datetime | None, str | None]:
    """When the idea reached its state, and where that time came from."""
    if (t := _utc(fm.get("state_changed"))) is not None:
        return t, "state_changed"
    if d.last_decision:
        return _utc(d.last_decision + "T00:00:00Z"), "decision_log"  # a date: shown and emitted as one
    if (t := _git_last_commit(path)) is not None:
        return t, "git"
    return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc), "mtime"


# --------------------------------------------------------------------------- #
# Ideas


def _decision_owed(state: str, fm: dict, blocking: list[str], age_days: float | None, stale_days: int) -> str | None:
    if fm.get("bundled_into"):
        return None  # a follower; its lead carries the decision
    if state in ("idea", "shaping"):
        if blocking:
            return "answer"
        if age_days is not None and age_days >= stale_days:
            return "park"
        return None
    if state == "specified" or (state == "ready" and not fm.get("graduated_to")):
        return "mint"
    return None


def read_ideas(root: Path, now: datetime, stale_days: int) -> tuple[dict, list[dict], list[dict]]:
    funnel = {s: 0 for s in STATES}
    ideas: list[dict] = []
    problems: list[dict] = []
    folder = root / BACKLOG_DIR
    if not folder.is_dir():
        return funnel, ideas, problems
    for path in sorted(p for p in folder.iterdir() if p.is_file() and IDEA_FILE.match(p.name)):
        rel = path.relative_to(root).as_posix()
        try:
            d = dossier.parse(path.read_text(encoding="utf-8"), rel)
        except (dossier.DossierError, OSError, UnicodeDecodeError) as exc:
            problems.append({"path": rel, "message": str(exc).removeprefix(f"{rel}: ")})
            continue
        fm = d.frontmatter
        state = str(fm.get("state") or "")
        if state not in STATES:
            problems.append({"path": rel, "message": f"unknown state {state!r}"})
            continue
        funnel[state] += 1
        if state not in IN_FLIGHT:
            continue
        since, source = _since(fm, d, path)
        age = (now - since).total_seconds() / 86400 if since else None
        ideas.append({
            "idea_id": str(fm.get("idea_id") or re.match(r"IDEA-\d+", path.name).group(0)),
            "title": d.title,
            "path": rel,
            "state": state,
            "state_changed": _iso(t) if (t := _utc(fm.get("state_changed"))) else None,
            "since": (since.strftime("%Y-%m-%d") if source == "decision_log" else _iso(since)) if since else None,
            "since_source": source,
            "age_days": int(age) if age is not None else None,
            "blocking_questions": d.blocking,
            "readiness": {"done": d.readiness_done, "total": len(d.readiness)},
            "decision_owed": _decision_owed(state, fm, d.blocking, age, stale_days),
            "graduated_to": fm.get("graduated_to") or None,
            "handoff": fm.get("handoff") or None,
            "bundled_into": fm.get("bundled_into") or None,
            "track": fm.get("track") or None,
            "theme": fm.get("theme") or None,
        })
    return funnel, ideas, problems


# --------------------------------------------------------------------------- #
# Initiatives (orchestration repo, read only)


def resolve_orchestrator(root: Path, flag: Path | None) -> Path:
    """`--orchestrator`, else `repos.orchestrator` in config.yml, else ../orchestrator."""
    if flag is not None:
        return (flag if flag.is_absolute() else Path.cwd() / flag).resolve()
    value = None
    cfg = root / CONFIG
    if cfg.is_file():
        try:
            data = yaml.safe_load(cfg.read_text(encoding="utf-8")) or {}
            value = ((data.get("repos") or {}) if isinstance(data, dict) else {}).get("orchestrator")
        except yaml.YAMLError:
            value = None
    return (root / (value or "../orchestrator")).resolve()


def _last_spec_validated(log: Path) -> dict | None:
    if not log.is_file():
        return None
    last = None
    for line in log.read_text(encoding="utf-8").splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(ev, dict) and ev.get("event_type") == "spec_validated":
            last = ev
    if last is None:
        return None
    payload = last.get("payload") or {}
    return {
        "at": last.get("timestamp"),
        "pass": payload.get("pass"),
        "errors": len(payload.get("errors") or []),
    }


def read_initiatives(orch: Path) -> dict:
    features = orch / "features"
    if not features.is_dir():
        return {"available": False, "orchestrator": str(orch),
                "reason": f"orchestration repo not found at {orch} (set repos.orchestrator or pass --orchestrator)",
                "items": []}
    items = []
    for path in sorted(features.glob("*.md")):
        try:
            d = dossier.parse(path.read_text(encoding="utf-8"), path.name)
        except (dossier.DossierError, OSError, UnicodeDecodeError):
            continue
        fm = d.frontmatter
        state = str(fm.get("state") or "")
        if state not in INITIATIVE_STATES:
            continue
        cid = str(fm.get("correlation_id") or path.stem)
        items.append({
            "correlation_id": cid,
            "title": d.title,
            "state": state,
            "last_spec_validated": _last_spec_validated(orch / "events" / f"{cid}.jsonl"),
        })
    return {"available": True, "orchestrator": str(orch), "reason": None, "items": items}


# --------------------------------------------------------------------------- #
# Report


def build(root: Path, *, orchestrator: Path | None = None, stale_days: int = DEFAULT_STALE_DAYS,
          now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    funnel, ideas, problems = read_ideas(root, now, stale_days)
    return {
        "contract_version": CONTRACT_VERSION,
        "kit_version": __version__,
        "generated_at": _iso(now),
        "stale_days": stale_days,
        "funnel": funnel,
        "ideas": ideas,
        "initiatives": read_initiatives(resolve_orchestrator(root, orchestrator)),
        "problems": problems,
    }


def _local(iso: str | None) -> str:
    """A stored UTC time, shown in the reader's local time zone. A bare date stays a date."""
    if not iso:
        return "—"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", iso):
        return iso
    dt = _utc(iso)
    return dt.astimezone().strftime("%Y-%m-%d %H:%M %Z") if dt else iso


def render_text(report: dict) -> str:
    out = []
    f = report["funnel"]
    out.append("Funnel: " + "  ".join(f"{s} {f[s]}" for s in STATES))
    owed = [i for i in report["ideas"] if i["decision_owed"]]
    out.append("")
    out.append(f"In flight ({len(report['ideas'])}), {len(owed)} owing a decision:")
    for i in report["ideas"]:
        estimate = "" if i["since_source"] == "state_changed" else f" (estimated from {i['since_source'].replace('_', ' ')})"
        line = (f"  {i['idea_id']:<9} {i['state']:<9} since {_local(i['since'])}{estimate}, "
                f"{i['age_days']} d  readiness {i['readiness']['done']}/{i['readiness']['total']}")
        if i["decision_owed"]:
            line += f"  → {i['decision_owed']}"
        out.append(line + (f"  {i['title']}" if i["title"] else ""))
        for q in i["blocking_questions"]:
            out.append(f"      [blocking] {q}")
    ini = report["initiatives"]
    out.append("")
    if not ini["available"]:
        out.append(f"Initiatives: not assessed — {ini['reason']}")
    else:
        out.append(f"Initiatives in drafting or validating ({len(ini['items'])}):")
        for it in ini["items"]:
            v = it["last_spec_validated"]
            if not v:
                val = "never validated"
            else:
                outcome = "passed" if v["pass"] else "failed ({} errors)".format(v["errors"])
                val = f"last validation {outcome} at {_local(v['at'])}"
            out.append(f"  {it['correlation_id']}  {it['state']:<10} {val}  {it['title']}")
    for p in report["problems"]:
        out.append(f"! {p['path']}: {p['message']}")
    return "\n".join(out)


def run(root: Path, *, as_json: bool = False, orchestrator: Path | None = None,
        stale_days: int = DEFAULT_STALE_DAYS) -> int:
    report = build(root.resolve(), orchestrator=orchestrator, stale_days=stale_days)
    if as_json:
        json.dump(report, sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
    else:
        print(render_text(report))
    return 0
