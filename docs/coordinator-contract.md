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

## Changelog

| Contract | Kit | Change |
|---|---|---|
| `1` | `0.38.0` | First version: stable `flows.html` view hashes. |
