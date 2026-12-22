# Copyright 2026 Specfuse Contributors
# Licensed under the Apache License, Version 2.0. See LICENSE.
"""prepare-handoff and handoff-composer against the orchestrator's seam contracts.

specfuse-orchestrator (>= 0.13.0) ships `project/specs-handoff-contract.md` and
`project/coordination-conventions.md` from its templates (template version 1).
The producer cites the conventions by section number and composes the
manifest under the contract's headings, so a renumbered citation or a renamed
heading here makes the producer apply the wrong rule or publish a manifest the
consumer rejects. The expected values below mirror the orchestrator's
`shared/templates/`; update them together with a template revision.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "specfuse-authoring"
SKILL = (PLUGIN / "skills" / "prepare-handoff" / "SKILL.md").read_text(encoding="utf-8")
COMPOSER = (PLUGIN / "agents" / "handoff-composer.md").read_text(encoding="utf-8")
FILES = {"prepare-handoff": SKILL, "handoff-composer": COMPOSER}

# coordination-conventions.md, template version 1: the sections the producer applies.
CONVENTIONS = {
    2: "Operation classification",
    4: "Spec-level blockers",
    7: "Async classification",
    10: "Direction of reference",
}

# specs-handoff-contract.md, template version 1: the manifest headings, in order.
MANIFEST_HEADINGS = [
    "1. Feature header",
    "2. Scenarios in scope",
    "3. Operations affected — pre-classified",
    "4. Async surface affected — pre-classified",
    "5. Entities affected — with AI access tier",
    "6. Cross-domain dependencies",
    "7. Open spec issues blocking planning",
    "8. Validation and generation status",
    "9. Suggested Tier-B targeting (advisory)",
    "10. References — design notes and implementation prompts",
    "11. Design notes (feature-scoped)",
]


@pytest.mark.parametrize("name", sorted(FILES))
def test_conventions_citations_use_sections_the_producer_applies(name):
    cited = {int(n) for n in re.findall(r"coordination-conventions(?:\.md)?`?\s*§(\d+)", FILES[name])}
    assert cited, f"{name} cites no coordination-conventions section"
    assert cited <= set(CONVENTIONS), f"{name} cites conventions §{sorted(cited - set(CONVENTIONS))}"


@pytest.mark.parametrize("name", sorted(FILES))
def test_conventions_titles_match_the_template(name):
    text = FILES[name]
    for n, title in CONVENTIONS.items():
        assert f"§{n} {title}" in text or f"§{n} ({title}" in text, f"{name} does not name conventions §{n} {title!r}"


def test_composer_emits_the_contract_headings_in_order():
    positions = []
    for heading in MANIFEST_HEADINGS:
        line = f"## {heading}\n"
        assert line in COMPOSER, f"composer lacks manifest heading {heading!r}"
        positions.append(COMPOSER.index(line))
    assert positions == sorted(positions), "composer's manifest headings are out of contract order"


@pytest.mark.parametrize("name", sorted(FILES))
def test_missing_contract_remedy_is_pm_upgrade_then_onboard(name):
    text = FILES[name]
    assert "specfuse pm upgrade" in text and "/onboard" in text, f"{name} lost the missing-contract remedy"
    assert "TODO(project):" in text, f"{name} does not mention unfilled TODO(project): markers"
    for stale in ("ships neither", "with a README and nothing else"):
        assert stale not in text, f"{name} still says Specfuse does not ship the contracts ({stale!r})"


@pytest.mark.parametrize("name", sorted(FILES))
def test_producer_mints_nothing(name):
    for stale in ("freshly minted", "autonomously minted", "Registry-schema validation"):
        assert stale not in FILES[name], f"{name} still describes a producer-side mint or registry write ({stale!r})"


@pytest.mark.parametrize("name", sorted(FILES))
def test_async_without_worker_is_flagged(name):
    assert re.search(r"`on-`/`run-` (?:file )?without `x-worker`|`on-` or `run-` file (?:has no|without) `x-worker`", FILES[name]), (
        f"{name} does not flag an on-/run- file without x-worker (conventions §7)"
    )


def test_prepare_handoff_reading_list_is_numbered_consecutively():
    block = SKILL.split("**Before doing anything**", 1)[1].split("\n\n", 2)[1]
    numbers = [int(n) for n in re.findall(r"^(\d+)\. ", block, re.M)]
    assert numbers == list(range(1, len(numbers) + 1)), f"reading list is numbered {numbers}"
