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
