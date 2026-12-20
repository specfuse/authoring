<!--
Copyright 2026 Specfuse Contributors
Licensed under the Apache License, Version 2.0. See LICENSE.
-->

# Coordinator contract

This page lists what a tool reading an authoring project from outside may rely on. Examples of such tools are a coordinator, a dashboard, or a panel that shows what needs a person. Everything listed here is kept stable. A change is additive, or announced in the [changelog](#changelog) below before anything is removed or renamed. Anything this page does not list is an implementation detail, even when it happens to be readable.

A copy ships into every project at `.specfuse/authoring/docs/coordinator-contract.md`, so a reader can check the contract of the kit version a project actually has.

**Contract version:** `1`

## Links into `flows.html`

[`flows.html`](flows.html) is one page with one view per hash. A link to `flows.html#<view>` opens that view. These hashes are stable link targets:

| Hash | View |
|---|---|
| `#picture` | Big picture: where the kit sits |
| `#lifecycle` | Idea to specs: the initiative lifecycle |
| `#states` | State machine: every state and transition |
| `#structure` | Your project: what lives where |
| `#projectfile` | Project file: `<project>-project.json` |
| `#components` | Specs and components: where generated code goes |
| `#loop` | The loop: when and how to use it |
| `#skills` | Which skill? Find the right command |
| `#validation` | Validation: what catches what |
| `#upgrade` | Upgrades: what happens to a file |

A view that is renamed keeps answering to its old hash as an alias. An unknown hash opens the big picture. Link to the copy in the project (`.specfuse/authoring/docs/flows.html`) rather than to GitHub, so the link matches the installed kit. `scripts/check-flows-page.py` fails CI when a hash in this table no longer opens a view.

## When an idea reached its state: `state_changed`

Each idea dossier (`docs/product/backlog/IDEA-NNN-<slug>.md`) has a `state` in its front matter. Next to it, `state_changed` records when the idea reached that state:

```yaml
state: shaping
state_changed: "2026-12-19T14:05:00Z"
```

- **Format.** A UTC time to the second, in ISO 8601 with a `Z`, quoted so YAML keeps it a string. A reader converts it to local time for display.
- **Meaning.** The moment `state` was last changed. A write that leaves `state` as it was leaves `state_changed` alone, so the field ages the state, not the file.
- **Never guessed.** It is `null` or absent only on a dossier written before kit `0.38.0`, until a skill next changes its state. A reader then falls back to the newest dated `## Decision log` line, then the file's last commit, and should say that the time is an estimate.

Every change of `state` is written by one of these, which set `state_changed` in the same edit:

| Transition | Written by | `state_changed` is |
|---|---|---|
| new → `idea` | `ideation-capture` | the time of the capture |
| `idea` → `shaping`, `shaping` → `ready`, a revert to `shaping` | `ideation-shape` | the time of the write |
| `ready` → `specified` | `prepare-handoff`, with `handoff` | the time of the write |
| `ready` or `specified` → `minted` | `initiative-intake`, with `minted_init` | the `timestamp` of the `initiative_created` event |
| → `minted`, when the orchestrator minted from a manifest (`receive-handoff`) | `ideation-groom` (`minted-upstream`), with `minted_init` | the `timestamp` of the `initiative_created` event |
| → `parked`, → `dropped`, → `delivered` | `ideation-groom`, or a person | the time of the write |

A bundle's followers move with their lead and get the same `state_changed`.

## Markers in a dossier's body

Three sections of the dossier body are machine-read. Each is found by its `## ` heading and runs to the next `## ` heading. Text inside `<…>` placeholder blocks is template guidance, not content.

**`## Open questions`.** Each question is one list item (`- `) that carries exactly one marker, spelled as shown, with the bold:

| Marker | Meaning | Holds the idea back |
|---|---|---|
| `**[blocking]**` | must be answered before the idea can be `ready` | yes: the decision a person owes |
| `**[carry]**` | can ride into spec drafting | no |
| `**[resolved]**` | was blocking, and is answered; the answer follows, and the Decision log has a dated line | no |

The question's text is the item, without its marker, up to the next list item. A `ready` dossier has no `**[blocking]**` item. An item without a marker is prose, and readers ignore it.

```markdown
## Open questions

- **[blocking]** Does the supplier API allow per-site credentials?
- **[carry]** Which reports need the new field.
- **[resolved]** Who owns the export? Finance, confirmed 2026-12-02.
```

**`## Readiness`.** The heading starts with `Readiness` (the template's is `## Readiness (all four → \`ready\`)`). Each criterion is a checkbox list item, `- [ ]` or `- [x]`. Readiness is the number checked out of the number of boxes, four in the template.

**`## Decision log`.** Each entry is a line that starts with its date, `YYYY-MM-DD`, as a list item: `- 2026-12-02 — answered the export question: Finance.` Newest last. The newest date is when the idea was last decided on, which is not necessarily when its state changed; use `state_changed` for that.

[`specfuse/authoring/dossier.py`](https://github.com/specfuse/authoring/blob/main/specfuse/authoring/dossier.py) is the reference reader. A test parses the template with it, so a template change that drops or respells a marker fails CI.

## Changelog

| Contract | Kit | Change |
|---|---|---|
| `1` | `0.38.0` | First version: stable `flows.html` view hashes; `state_changed` on every idea dossier, and the skill that writes each transition; the `[blocking]` / `[carry]` / `[resolved]` question markers, the Readiness checkboxes and the dated Decision log lines. |
