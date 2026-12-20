# Copyright 2026 Specfuse Contributors
# Licensed under the Apache License, Version 2.0. See LICENSE.
"""Read an idea dossier the way docs/coordinator-contract.md says it may be read.

This is the reference reader of the contract's body markers: the `**[blocking]**`
and `**[carry]**` questions, the `## Readiness` checkboxes and the dated
`## Decision log` lines. `specfuse authoring status` reads dossiers through it,
and tests/test_coordinator_contract.py holds the template to it, so a template
change that would break a reader fails there first.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import yaml

FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)
TITLE = re.compile(r"^# (?:IDEA-\d+\s*[—-]\s*)?(.+)$", re.M)

# The three question markers. Only `blocking` holds an idea back.
MARKERS = ("blocking", "carry", "resolved")
_QUESTION = re.compile(r"^[-*]\s+(?P<body>.*?\*\*\[(?P<marker>[a-z]+)\]\*\*.*)$", re.M)
_CHECKBOX = re.compile(r"^[-*]\s+\[(?P<mark>[ xX])\]\s+(?P<text>.+)$", re.M)
_DECISION = re.compile(r"^\s*(?:[-*]\s+)?\**(?P<date>\d{4}-\d{2}-\d{2})\b", re.M)


class DossierError(ValueError):
    """The dossier cannot be read by the contract; the message says why."""


@dataclass
class Question:
    marker: str  # blocking | carry | resolved
    text: str


@dataclass
class Dossier:
    frontmatter: dict
    title: str
    questions: list[Question] = field(default_factory=list)
    readiness: list[tuple[bool, str]] = field(default_factory=list)
    decision_dates: list[str] = field(default_factory=list)

    @property
    def blocking(self) -> list[str]:
        return [q.text for q in self.questions if q.marker == "blocking"]

    @property
    def readiness_done(self) -> int:
        return sum(done for done, _ in self.readiness)

    @property
    def last_decision(self) -> str | None:
        return max(self.decision_dates) if self.decision_dates else None


def section(body: str, heading: str) -> str | None:
    """The text under the first `## <heading>…` line, up to the next `## `.

    Matches a heading that starts with `heading`, so `## Readiness (all four → ready)`
    is the Readiness section. None when the section is absent.
    """
    m = re.search(rf"^## {re.escape(heading)}[^\n]*\n(.*?)(?=^## |\Z)", body, re.S | re.M)
    return m.group(1) if m else None


def _strip_placeholders(text: str) -> str:
    # Template guidance sits in <…> blocks; it describes markers, it is not one.
    return re.sub(r"^<.*?>$", "", text, flags=re.S | re.M)


def _one_line(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def parse(text: str, where: str = "<dossier>") -> Dossier:
    m = FRONTMATTER.match(text)
    if not m:
        raise DossierError(f"{where}: no YAML front matter")
    try:
        fm = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError as exc:
        raise DossierError(f"{where}: front matter is not valid YAML: {exc}") from None
    if not isinstance(fm, dict):
        raise DossierError(f"{where}: front matter is not a mapping")
    body = text[m.end():]
    title = TITLE.search(body)
    d = Dossier(frontmatter=fm, title=title.group(1).strip() if title else "")

    questions = _strip_placeholders(section(body, "Open questions") or "")
    # A question is a list item carrying one marker; its text runs to the next item.
    items = re.split(r"(?m)^(?=[-*]\s)", questions)
    for item in items:
        q = _QUESTION.match(item.split("\n", 1)[0])
        if not q or q.group("marker") not in MARKERS:
            continue
        marker = q.group("marker")
        text = _one_line(re.sub(r"^[-*]\s+", "", item.replace(f"**[{marker}]**", "", 1)))
        if marker == "blocking" and text.startswith("~~"):
            marker = "resolved"  # the older way to close one: struck through
        d.questions.append(Question(marker, text))

    ready = section(body, "Readiness") or ""
    d.readiness = [(c.group("mark") != " ", c.group("text").strip()) for c in _CHECKBOX.finditer(ready)]

    log = _strip_placeholders(section(body, "Decision log") or "")
    d.decision_dates = [x.group("date") for x in _DECISION.finditer(log)]
    return d
