# Copyright 2026 Specfuse Contributors
# Licensed under the Apache License, Version 2.0. See LICENSE.
"""Bring older idea dossiers to the template's front-matter shape.

`specfuse authoring upgrade --migrate-dossiers` runs this. Dossiers are the
project's own files, not the kit's, so an ordinary upgrade never touches them;
it only says how many would change.

The migration only adds. For each front-matter key the dossier template
declares and a dossier lacks, it inserts `key: <template default>` when that
default is empty (null or []), so a reader sees one shape. A key whose template
default is a real value (`state: idea`, `autonomy_guess: review`) is never
added: that would assert something nobody decided, and the dossier is
reported instead. `state_changed` is added as null, never as a guessed time.
Nothing that is present is changed, reordered or reformatted.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from . import kit_root

BACKLOG_DIR = Path("docs/product/backlog")
IDEA_FILE = re.compile(r"^IDEA-\d+.*\.md$")
_FM = re.compile(r"\A---\n(.*?\n)---\n", re.S)
_TOP_KEY = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*):", re.M)


def template_defaults() -> list[tuple[str, object]]:
    """The template's front-matter keys in order, with their defaults."""
    text = (kit_root() / "templates" / "initiative-idea-dossier.template.md").read_text(encoding="utf-8")
    m = _FM.match(text)
    data = yaml.safe_load(m.group(1)) if m else {}
    return list(data.items())


@dataclass
class Result:
    migrated: list[tuple[str, list[str]]] = field(default_factory=list)  # path, keys added
    needs_hand: list[tuple[str, list[str]]] = field(default_factory=list)  # path, keys with a real default
    unreadable: list[tuple[str, str]] = field(default_factory=list)


def _empty(value: object) -> bool:
    return value is None or value == [] or value == {}


def _render(value: object) -> str:
    return "[]" if value == [] else "{}" if value == {} else "null"


def plan(text: str, defaults: list[tuple[str, object]]) -> tuple[str | None, list[str], list[str]]:
    """(new text or None when unchanged, keys added, keys that need a person)."""
    m = _FM.match(text)
    if not m:
        raise ValueError("no YAML front matter")
    block = m.group(1)
    data = yaml.safe_load(block)
    if not isinstance(data, dict):
        raise ValueError("front matter is not a mapping")
    present = set(_TOP_KEY.findall(block)) | set(data)
    add = [(k, v) for k, v in defaults if k not in present and _empty(v)]
    hand = [k for k, v in defaults if k not in present and not _empty(v)]
    if not add:
        return None, [], hand
    order = [k for k, _ in defaults]
    lines = block.splitlines(keepends=True)
    for key, value in add:
        # Insert after the nearest preceding template key the dossier has; else at the end.
        idx = len(lines)
        for prev in reversed(order[: order.index(key)]):
            pos = [i for i, ln in enumerate(lines) if re.match(rf"^{re.escape(prev)}:", ln)]
            if pos:
                idx = pos[0] + 1
                # Keep a key's continuation lines (indented, or `#` comment lines under it) with it.
                while idx < len(lines) and (lines[idx].startswith((" ", "\t")) and lines[idx].strip()):
                    idx += 1
                break
        lines.insert(idx, f"{key}: {_render(value)}\n")
    new_block = "".join(lines)
    if yaml.safe_load(new_block) != {**data, **{k: v for k, v in add}}:
        raise ValueError("migration would change existing values; left as is")
    return "---\n" + new_block + "---\n" + text[m.end():], [k for k, _ in add], hand


def migrate(root: Path, *, dry_run: bool) -> Result:
    res = Result()
    folder = root / BACKLOG_DIR
    if not folder.is_dir():
        return res
    defaults = template_defaults()
    for path in sorted(p for p in folder.iterdir() if p.is_file() and IDEA_FILE.match(p.name)):
        rel = path.relative_to(root).as_posix()
        try:
            text = path.read_text(encoding="utf-8")
            new, added, hand = plan(text, defaults)
        except (ValueError, yaml.YAMLError, UnicodeDecodeError) as exc:
            res.unreadable.append((rel, str(exc).splitlines()[0]))
            continue
        if hand:
            res.needs_hand.append((rel, hand))
        if new is not None:
            res.migrated.append((rel, added))
            if not dry_run:
                path.write_text(new, encoding="utf-8")
    return res


def report(res: Result, *, dry_run: bool, applied: bool) -> list[str]:
    out = []
    verb = "would add" if (dry_run or not applied) else "added"
    if res.migrated:
        keys = sorted({k for _, ks in res.migrated for k in ks})
        out.append(f"  idea dossiers: {len(res.migrated)} {verb} missing fields ({', '.join(keys)})")
        if not applied:
            out.append("    Dossiers are your files: run `specfuse authoring upgrade --migrate-dossiers` to add them,")
            out.append("    as empty values. Nothing present is changed.")
    for rel, keys in res.needs_hand:
        out.append(f"  idea dossier {rel}: lacks {', '.join(keys)}, which have no empty default; set by hand")
    for rel, msg in res.unreadable:
        out.append(f"  idea dossier {rel}: not migrated ({msg})")
    return out
