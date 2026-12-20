# Copyright 2026 Specfuse Contributors
# Licensed under the Apache License, Version 2.0. See LICENSE.
"""`specfuse authoring upgrade --migrate-dossiers`: older dossiers gain the
template's newer fields, empty, and nothing present changes."""

from __future__ import annotations

import yaml

from specfuse.authoring import cli, migrate

OLD = """---
idea_id: IDEA-003
slug: payroll
state: minted         # idea | shaping | ready | minted | parked | dropped
target_repos: [acme/api]
autonomy_guess: review   # auto | review | supervised
bundles: []
bundled_into: null
minted_init: INIT-2026-0023    # set on graduation
---

# IDEA-003 — Payroll

## Decision log

- 2026-07-01 — minted.
"""


def _fm(text):
    return yaml.safe_load(text.split("---\n")[1])


def _backlog(root, name="IDEA-003-payroll.md", text=OLD):
    b = root / "docs" / "product" / "backlog"
    b.mkdir(parents=True, exist_ok=True)
    (b / name).write_text(text, encoding="utf-8")
    return b / name


def test_adds_only_empty_template_fields_and_keeps_the_rest(tmp_path):
    path = _backlog(tmp_path)
    res = migrate.migrate(tmp_path, dry_run=False)
    new = path.read_text(encoding="utf-8")
    added = res.migrated[0][1]
    assert "state_changed" in added and "graduated_to" in added and "handoff" in added
    fm, old = _fm(new), _fm(OLD)
    assert {k: fm[k] for k in old} == old, "an existing value changed"
    assert all(fm[k] in (None, []) for k in added), "a migrated field is not empty"
    assert fm["state_changed"] is None, "state_changed must never be guessed"
    # Comments, body and the existing lines survive byte for byte.
    for line in OLD.splitlines():
        assert line in new.splitlines()
    # In the template's order: state_changed right after state.
    keys = list(fm)
    assert keys.index("state_changed") == keys.index("state") + 1


def test_is_idempotent(tmp_path):
    path = _backlog(tmp_path)
    migrate.migrate(tmp_path, dry_run=False)
    once = path.read_text(encoding="utf-8")
    res = migrate.migrate(tmp_path, dry_run=False)
    assert res.migrated == [] and path.read_text(encoding="utf-8") == once


def test_never_invents_a_decided_value(tmp_path):
    _backlog(tmp_path, text="---\nidea_id: IDEA-009\nslug: x\nstate: idea\n---\n\n# IDEA-009 — X\n")
    res = migrate.migrate(tmp_path, dry_run=False)
    fm = _fm((tmp_path / "docs/product/backlog/IDEA-003-payroll.md").read_text(encoding="utf-8"))
    assert "autonomy_guess" not in fm, "a key with a real template default was filled in"
    assert any("autonomy_guess" in keys for _, keys in res.needs_hand)


def test_dry_run_and_unreadable_write_nothing(tmp_path):
    path = _backlog(tmp_path)
    bad = _backlog(tmp_path, "IDEA-004-bad.md", "# no front matter\n")
    res = migrate.migrate(tmp_path, dry_run=True)
    assert path.read_text(encoding="utf-8") == OLD and res.migrated
    assert bad.read_text(encoding="utf-8") == "# no front matter\n"
    assert [r for r, _ in res.unreadable] == ["docs/product/backlog/IDEA-004-bad.md"]


def test_upgrade_touches_dossiers_only_when_asked(tmp_path, capsys):
    proj = tmp_path / "proj"
    assert cli.main(["init", str(proj), "--name", "demo-shop", "--token", "demo", "--domain", "catalog", "-y"]) == 0
    path = _backlog(proj)
    assert cli.main(["upgrade", str(proj)]) == 0
    assert path.read_text(encoding="utf-8") == OLD
    assert "--migrate-dossiers" in capsys.readouterr().out
    assert cli.main(["upgrade", str(proj), "--migrate-dossiers", "--dry-run"]) == 0
    assert path.read_text(encoding="utf-8") == OLD
    assert cli.main(["upgrade", str(proj), "--migrate-dossiers"]) == 0
    assert "state_changed" in _fm(path.read_text(encoding="utf-8"))
