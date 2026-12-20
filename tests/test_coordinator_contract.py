# Copyright 2026 Specfuse Contributors
# Licensed under the Apache License, Version 2.0. See LICENSE.
"""docs/coordinator-contract.md against the template and skills it describes.

Tools outside a project (the hub's Needs-you and Ideas panels) read idea
dossiers by this contract, so a kit change that silently breaks it must fail
here rather than in a reader.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = (ROOT / "docs" / "coordinator-contract.md").read_text(encoding="utf-8")
TEMPLATE = (ROOT / "templates" / "initiative-idea-dossier.template.md").read_text(encoding="utf-8")
SKILLS = ROOT / "plugins" / "specfuse-authoring" / "skills"


def section(heading: str) -> str:
    m = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", CONTRACT, re.S | re.M)
    assert m, f"coordinator-contract.md has no '## {heading}' section"
    return m.group(1)


def template_frontmatter() -> dict:
    m = re.match(r"^---\n(.*?)\n---\n", TEMPLATE, re.S)
    assert m, "dossier template has no front matter"
    return yaml.safe_load(m.group(1))


def state_writers() -> set[str]:
    table = section("When an idea reached its state: `state_changed`")
    rows = [r for r in table.splitlines() if r.startswith("| ") and not r.startswith("| Transition")]
    # The "Written by" cell opens with the skill; later backticks are fields or classes.
    return {m.group(1) for r in rows if (m := re.match(r"\s*`([a-z]+(?:-[a-z]+)+)`", r.split("|")[2]))}


def test_template_carries_state_changed_next_to_state():
    fm = template_frontmatter()
    keys = list(fm)
    assert "state_changed" in fm, "dossier template lost `state_changed`"
    assert keys.index("state_changed") == keys.index("state") + 1
    assert fm["state_changed"] is None


def test_writer_table_names_real_skills():
    writers = state_writers()
    assert writers >= {"ideation-capture", "ideation-shape", "prepare-handoff", "initiative-intake", "ideation-groom"}
    for skill in writers:
        assert (SKILLS / skill / "SKILL.md").is_file(), f"contract names unknown skill {skill!r}"


@pytest.mark.parametrize("skill", sorted(state_writers()))
def test_every_state_writer_sets_state_changed(skill):
    text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
    assert "state_changed" in text, f"{skill} changes `state` but never mentions `state_changed`"


def test_documented_format_is_what_skills_write():
    # The contract's example and the command every writer cites must agree.
    assert re.search(r'state_changed: "\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z"', CONTRACT)
    for skill in state_writers() - {"initiative-intake"}:
        text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
        assert "date -u +%Y-%m-%dT%H:%M:%SZ" in text, f"{skill} does not say how to take the UTC time"


# --------------------------------------------------------------------------- #
# Body markers: the template and the reference reader agree with the contract.

from specfuse.authoring import dossier  # noqa: E402

SAMPLE = """---
idea_id: IDEA-007
slug: supplier-export
state: shaping
state_changed: "2026-12-19T14:05:00Z"
---

# IDEA-007 — Supplier export

## Open questions

<Guidance that mentions **[blocking]** is not a question.>

- **[blocking]** Does the supplier API allow
  per-site credentials?
- **[carry]** Which reports need the new field.
- **[resolved]** Who owns the export? Finance, confirmed 2026-12-02.
- A remark with no marker.

## Readiness (all four → `ready`)

- [x] Problem stated
- [X] Value clear
- [ ] Rough scope + boundary
- [ ] Target repos named

## Decision log

<e.g. `- 2020-01-01 — example`>

- 2026-11-30 — shaped from the capture.
- **2026-12-02** — export owner is Finance.
"""


def test_reference_reader_follows_the_contract():
    d = dossier.parse(SAMPLE)
    assert d.title == "Supplier export"
    assert d.blocking == ["Does the supplier API allow per-site credentials?"]
    assert [q.marker for q in d.questions] == ["blocking", "carry", "resolved"]
    assert (d.readiness_done, len(d.readiness)) == (2, 4)
    assert d.decision_dates == ["2026-11-30", "2026-12-02"]
    assert d.frontmatter["state_changed"] == "2026-12-19T14:05:00Z"


def test_template_sections_and_markers_survive():
    raw = dossier.FRONTMATTER.sub("", TEMPLATE, count=1)
    for heading in ("Open questions", "Readiness", "Decision log"):
        assert dossier.section(raw, heading) is not None, f"template lost '## {heading}'"
    guidance = dossier.section(raw, "Open questions")
    for marker in ("**[blocking]**", "**[carry]**", "**[resolved]**"):
        assert marker in guidance, f"template's Open questions no longer names {marker}"
    d = dossier.parse(TEMPLATE)
    assert len(d.readiness) == 4 and d.readiness_done == 0, "template Readiness must be four unchecked boxes"
    assert d.questions == [] and d.decision_dates == [], "template guidance parsed as content"


def test_template_examples_parse_as_markers():
    # The examples the template shows authors must be what the reader accepts.
    raw = dossier.FRONTMATTER.sub("", TEMPLATE, count=1)
    q = re.search(r"`(- \*\*\[blocking\]\*\*[^`]+)`", dossier.section(raw, "Open questions"))
    assert q, "template shows no blocking-question example"
    assert dossier.parse(f"---\n{{}}\n---\n## Open questions\n\n{q.group(1)}\n").blocking
    log = re.findall(r"`(- \d{4}-\d{2}-\d{2} [^`]+)`", dossier.section(raw, "Decision log"))
    assert log, "template shows no Decision log example as a list item"
    assert all(dossier.parse(f"---\n{{}}\n---\n## Decision log\n\n{e}\n").decision_dates for e in log)


def test_contract_documents_every_marker_the_reader_knows():
    body = section("Markers in a dossier's body")
    for marker in dossier.MARKERS:
        assert f"`**[{marker}]**`" in body, f"contract does not document **[{marker}]**"


def test_struck_through_blocking_counts_as_resolved():
    d = dossier.parse("---\n{}\n---\n## Open questions\n\n- **[blocking]** ~~Bundle or not?~~ Resolved: standalone.\n")
    assert d.blocking == [] and d.questions[0].marker == "resolved"


# --------------------------------------------------------------------------- #
# `specfuse authoring status`: read only, offline, and shaped as documented.

import hashlib  # noqa: E402
import json  # noqa: E402
import socket  # noqa: E402
from datetime import datetime, timezone  # noqa: E402

from specfuse.authoring import cli, status  # noqa: E402

NOW = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)


def _idea(n, state, body="", **fm):
    head = {"idea_id": f"IDEA-{n:03d}", "slug": f"i{n}", "state": state, **fm}
    return "---\n" + yaml.safe_dump(head, sort_keys=False) + f"---\n\n# IDEA-{n:03d} — Idea {n}\n\n" + body


def _project(tmp_path):
    proj, orch = tmp_path / "specs", tmp_path / "orchestrator"
    b = proj / "docs" / "product" / "backlog"
    b.mkdir(parents=True)
    files = {
        1: _idea(1, "shaping", "## Open questions\n\n- **[blocking]** Who signs off?\n", state_changed="2026-12-01T10:00:00Z"),
        2: _idea(2, "idea", "## Decision log\n\n- 2026-06-01 — captured.\n"),
        3: _idea(3, "ready", "## Readiness\n\n- [x] a\n- [x] b\n- [x] c\n- [ ] d\n", state_changed="2026-12-18T09:00:00Z"),
        4: _idea(4, "ready", graduated_to="FEAT-2026-0001", state_changed="2026-12-18T09:00:00Z"),
        5: _idea(5, "specified", state_changed="2026-12-10T09:00:00Z"),
        6: _idea(6, "shaping", bundled_into="IDEA-005", state_changed="2026-01-01T00:00:00Z"),
        7: _idea(7, "minted", minted_init="INIT-2026-0001"),
        8: _idea(8, "bogus"),
    }
    for n, text in files.items():
        (b / f"IDEA-{n:03d}-i{n}.md").write_text(text, encoding="utf-8")
    (orch / "features").mkdir(parents=True)
    (orch / "events").mkdir()
    (orch / "features" / "INIT-2026-0002.md").write_text(
        "---\ncorrelation_id: INIT-2026-0002\nstate: validating\n---\n\n# INIT-2026-0002 — Rosters\n", encoding="utf-8")
    (orch / "features" / "INIT-2026-0003.md").write_text(
        "---\ncorrelation_id: INIT-2026-0003\nstate: planning\n---\n", encoding="utf-8")
    (orch / "events" / "INIT-2026-0002.jsonl").write_text("\n".join(json.dumps(e) for e in [
        {"timestamp": "2026-12-17T08:00:00Z", "event_type": "spec_validated", "payload": {"pass": False, "errors": [{}, {}]}},
        {"timestamp": "2026-12-18T08:00:00Z", "event_type": "feature_state_changed", "payload": {}},
        {"timestamp": "2026-12-18T09:00:00Z", "event_type": "spec_validated", "payload": {"pass": True, "errors": []}},
    ]) + "\n", encoding="utf-8")
    return proj, orch


def _snapshot(root):
    return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.rglob("*")) if p.is_file()}


def test_status_reports_the_documented_decisions(tmp_path):
    proj, orch = _project(tmp_path)
    r = status.build(proj, orchestrator=orch, now=NOW)
    ideas = {i["idea_id"]: i for i in r["ideas"]}
    assert r["funnel"] == {"idea": 1, "shaping": 2, "ready": 2, "specified": 1, "minted": 1,
                           "delivered": 0, "parked": 0, "dropped": 0}
    assert [p["path"].rsplit("/", 1)[1] for p in r["problems"]] == ["IDEA-008-i8.md"]
    assert {k: v["decision_owed"] for k, v in ideas.items()} == {
        "IDEA-001": "answer", "IDEA-002": "park", "IDEA-003": "mint",
        "IDEA-004": None, "IDEA-005": "mint", "IDEA-006": None}
    assert ideas["IDEA-001"]["blocking_questions"] == ["Who signs off?"]
    assert ideas["IDEA-001"]["since"] == "2026-12-01T10:00:00Z" and ideas["IDEA-001"]["age_days"] == 18
    assert (ideas["IDEA-002"]["since"], ideas["IDEA-002"]["since_source"]) == ("2026-06-01", "decision_log")
    assert ideas["IDEA-003"]["readiness"] == {"done": 3, "total": 4}
    ini = r["initiatives"]
    assert ini["available"] and [i["correlation_id"] for i in ini["items"]] == ["INIT-2026-0002"]
    assert ini["items"][0]["last_spec_validated"] == {"at": "2026-12-18T09:00:00Z", "pass": True, "errors": 0}


def test_status_without_an_orchestration_repo(tmp_path):
    proj, _ = _project(tmp_path)
    r = status.build(proj, orchestrator=tmp_path / "nowhere", now=NOW)
    assert r["initiatives"]["available"] is False and r["initiatives"]["reason"]
    assert r["ideas"], "ideas are still reported"


def test_status_writes_nothing_and_needs_no_network(tmp_path, monkeypatch, capsys):
    proj, orch = _project(tmp_path)
    before = _snapshot(tmp_path)

    def no_network(*a, **kw):
        raise AssertionError("status opened a network socket")
    monkeypatch.setattr(socket, "socket", no_network)
    monkeypatch.setattr(socket, "create_connection", no_network)
    assert cli.main(["status", str(proj), "--json", "--orchestrator", str(orch)]) == 0
    assert cli.main(["status", str(proj), "--orchestrator", str(orch)]) == 0
    assert _snapshot(tmp_path) == before
    out = capsys.readouterr().out
    json.loads(out[: out.rindex("}") + 1])


def _documented_keys(table_heading: str) -> set[str]:
    body = section("`specfuse authoring status`")
    m = re.search(rf"\*\*{re.escape(table_heading)}\*\*\n\n(.*?)(?=\n\n)", body, re.S)
    assert m, f"contract has no '{table_heading}' table"
    keys = set()
    for row in m.group(1).splitlines()[2:]:
        keys |= set(re.findall(r"`([a-z_]+)`", row.split("|")[1]))
    return keys


def test_documented_shape_matches_output(tmp_path):
    proj, orch = _project(tmp_path)
    r = status.build(proj, orchestrator=orch, now=NOW)
    assert _documented_keys("Top level") == set(r)
    assert _documented_keys("Each entry of `ideas`") == set(r["ideas"][0])
    assert _documented_keys("`initiatives`") == set(r["initiatives"])
    assert set(r["funnel"]) == set(status.STATES)
    m = re.search(r"\*\*Contract version:\*\* `(\d+)`", CONTRACT)
    assert m and int(m.group(1)) == r["contract_version"] == status.CONTRACT_VERSION
    owed = section("`specfuse authoring status`")
    for value in ("answer", "mint", "park"):
        assert f"| `{value}` |" in owed, f"decision_owed `{value}` is undocumented"
