<!--
Copyright 2026 Specfuse Contributors
Licensed under the Apache License, Version 2.0. See LICENSE.
-->

# Decision — Backlog themes and the scoring model

**Status:** Accepted, by the product owner, 2026-12-04.
**Amended:** 2026-12-04. Weights change per planning period chosen by the
project, not per quarter; see §3 "Cadence".
**Supersedes:** specfuse/loop ADR-0002 ("Ratify the roadmap feature-scoring
model", Proposed since 2026-07-22) and the scope of specfuse/loop
FEAT-LOOP-2026-0011 ("Scoring framework for roadmap features").

## Context

Two things are missing when a product owner plans or reviews an initiative
backlog:

1. **A way to group ideas by subject.** Projects improvise one. RestoManager's
   backlog index has a "Tier" column that mixes dependency position (T0
   foundations, T1 ingestion) with subject (T2 supplier cost chain, T3
   workforce, T4 compliance) and adds ad-hoc badges on top.
2. **An objective ranking.** Ideas are ordered by hand. FEAT-LOOP-2026-0011
   designed a scoring model (stable per-item criteria, quarterly weights) but
   placed it in the loop, which works one repo's features. Priorities are set
   across repos, at project level, before anything is minted. The loop sees
   neither the other repos nor the ideas.

Core already gives projects a coarse split: `track` (specfuse/specfuse#258,
specfuse/orchestrator#137), declared per project in the orchestration repo's
`project/tracks.yml`. The ideation backlog is owned by authoring
(specfuse/specfuse#261).

## Decision

### 1. Ownership

- **Authoring** owns themes and scoring for the backlog: the dossier fields, the
  ideation skills that fill them, the scoring files and the rank command.
- **Core** carries the shapes: optional `theme` and `scores` on the feature-mint
  schema, so a minted initiative keeps what the idea had.
- **Orchestrator** validates theme membership on registries, exactly as it does
  for tracks.
- **Loop** has no scoring. FEAT-LOOP-2026-0011 is abandoned and points here.

### 2. Theme

- A **theme** is a project-defined, kebab-case subject (for example
  `workforce`, `supplier-cost`, `compliance`). No theme name is built in.
- Projects declare themes in `project/themes.yml` in the orchestration repo,
  next to `tracks.yml`, with the same entry shape: `id`, `title`, optional
  `description`. Without the file, any kebab-case theme is accepted.
- **One theme per idea.** Multi-tagging double-counts an idea in every grouped
  view and every rollup. Cross-subject links stay in the dossier's "Related
  ideas" section.
- Track and theme are independent: a theme can hold ideas from several tracks.
- Dossier frontmatter carries `track` and `theme`; `initiative-intake` copies
  both into the registry.
- Theme is a grouping for planning and review. It is **not** a scoring input
  (see §3, "What the formula does not include").

### 3. The scoring model

**Subject.** Any roadmap item: a backlog idea, or a minted initiative not yet
started. The model does not care which.

**Criteria** (stable per item, each an integer 1–10):

| Code | Criterion | Direction |
|---|---|---|
| CI | Customer impact | higher is better |
| BV | Business value | higher is better |
| TF | Strategic fit | higher is better |
| COI | Cost of implementation | higher is worse |
| R | Risk | higher is worse |

**Formula.**

```
raw   = WCI·CI + WBV·BV + WTF·TF − WCOI·COI − WR·R
min   = (WCI + WBV + WTF)·1  − (WCOI + WR)·10
max   = (WCI + WBV + WTF)·10 − (WCOI + WR)·1
score = round(100 · (raw − min) / (max − min))
```

Weights are non-negative and at least one is positive.

**Decisions on loop ADR-0002's open questions:**

- **Sub-criteria: no separate sub-scores.** Each criterion gets one score. The
  project's criteria file describes, per criterion, what a 1, a 5 and a 10 look
  like for that project (anchors), which is where project-specific meaning goes.
- **Normalization: linear 0–100 against the fixed bounds above.** A percentile
  against the current backlog would move every score whenever an item is added
  or removed, which breaks the comparability across periods this model exists
  for.

**Changes from the loop proposal:**

- **The subject is generalized** from a loop feature to any roadmap item.
- **COI buckets are project-defined.** The loop's fixed mapping from agent cost
  (`<$5 → 1, $5–25 → 4, $25–100 → 7, >$100 → 10`) fits a single loop feature,
  not a multi-repo initiative. Each project states its own COI buckets in its
  criteria file (for example by repos touched and size).

**What changes, and how:**

- **Criterion definitions and anchors** evolve through a revision log in the
  criteria file.
- **Weights** change per planning period, in a new priorities file. Old files
  are kept.
- **The formula shape and the criteria set** change only by a superseding
  decision. Theme multipliers ("this quarter, push workforce") would change the
  shape; they are deliberately left out. A period's focus is expressed through
  the weights.

**Cadence** (amendment). The project picks how often weights change; the model
does not depend on it, because estimates never do and the score is never stored.
A priorities file is named for the date it takes effect, in one of four forms:
a quarter (`2027-Q1`, from 1 January), a month (`2027-03`), an ISO week
(`2027-W05`, from its Monday) or a day (`2027-03-17`). The active file is the
one with the latest start date, so a project can move from quarterly to monthly
without renaming anything; two files starting the same day are refused. A
change of weights, not a calendar slot, is what warrants a new file: a team
that reviews priorities weekly commits a file only in the weeks the weights
move. Cadences shorter than the time it takes to act on a ranking mostly add
churn.

### 4. Files

In the **product-specs repo**, next to the backlog:

| File | Content |
|---|---|
| `docs/product/scoring/criteria.md` | Per criterion: meaning for this project, 1/5/10 anchors, COI buckets; a `revision:` field and a `## Revision log` |
| `docs/product/scoring/priorities/<period>.yml` | The period's strategic objective and the five weights. Named `YYYY-QN`, `YYYY-MM`, `YYYY-Www` or `YYYY-MM-DD` for the date it takes effect; the latest start date is active; never overwritten |
| `docs/product/BACKLOG_RANKED.md` | Generated ranking (period, weights and timestamp in its header). Never hand-edited |

In the **dossier frontmatter**:

```yaml
track: product            # one of project/tracks.yml
theme: workforce          # one of project/themes.yml
scores:                   # absent until estimated
  ci: 7
  bv: 6
  tf: 8
  coi: 4
  r: 3
  criteria_revision: 1    # criteria.md revision the estimate was made under
  estimated: "2026-12-04" # quoted: the registry schema takes a string
```

A re-estimate of an idea in `shaping` or later appends a dated line with the
reason to the dossier's decision log.

At mint, `initiative-intake` copies `track`, `theme` and `scores` into the
registry. The registry keeps the estimate the initiative was minted on.

### 5. Skills and tooling

- `ideation-capture`: asks for track and theme (both optional).
- `ideation-shape`: fills `scores` against `criteria.md` before `ready`.
- `ideation-groom`: shows the ranking grouped by track and theme, and flags
  unscored `ready` ideas, unknown themes and estimates made under an older
  criteria revision.
- `initiative-intake`: carries the three fields into the registry.
- A `rank` command in the authoring CLI computes scores from the active
  priorities file and writes `BACKLOG_RANKED.md`. It is deterministic: same
  inputs, same file.
- Templates for `criteria.md` and a starter priorities file ship with the kit.

## Implementation

- Authoring: specfuse/authoring#215 (dossier fields, skills, `rank`, templates).
- Core: specfuse/specfuse#265 (`theme` and `scores` on the feature-mint schema).
- Orchestrator: specfuse/orchestrator#141 (`project/themes.yml`, membership check).

## Consequences

- Estimates stay comparable across periods: only weights move.
- A project that never adopts themes or scores sees no change; every field is
  optional.
- The loop's `groom-backlog` keeps ordering the loop queue by hand and points
  here for scoring.
- Single-repo loop projects without an orchestrator have no scoring until
  someone needs it; they could later read the same files.
