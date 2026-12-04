---
revision: 1          # bump on any change to a meaning, an anchor or a COI bucket; log it below
---

# Backlog scoring criteria

> What each scoring criterion means for **this project**, and what a 1, a 5 and a
> 10 look like. Copy to `docs/product/scoring/criteria.md` in the product-specs
> repo and replace every `<…>`. `ideation-shape` scores dossiers against this
> file; each estimate records the `revision` it was made under, so
> `ideation-groom` can flag estimates made under an older one.
>
> The model itself — five criteria, the formula, the fixed 0–100 bounds — is set
> by the kit's decision (`docs/decision-backlog-themes-and-scoring.md` in
> specfuse/authoring) and is not edited here. This file holds only what is
> project-specific: meanings, anchors and COI buckets. Weights live in
> `priorities/<period>.yml`, a new file whenever they change.

Each criterion gets one integer from 1 to 10. Score the idea as it is shaped
today; re-estimate when the shape changes, not when the weights do.

## CI — Customer impact (higher is better)

<What customer impact means for this product: who the customers are, which
outcomes count.>

| Score | Looks like |
|---|---|
| 1 | <barely noticed by any customer> |
| 5 | <a clear improvement for one customer segment> |
| 10 | <changes how most customers use the product every day> |

## BV — Business value (higher is better)

<What business value means here: revenue, retention, cost saved, a contract
won.>

| Score | Looks like |
|---|---|
| 1 | <no measurable effect on the business> |
| 5 | <a measurable gain in one business metric> |
| 10 | <a step change in revenue or a must-have for a key deal> |

## TF — Strategic fit (higher is better)

<How the idea lines up with the product's direction, independent of the
period's objective (the period's focus is expressed through the weights).>

| Score | Looks like |
|---|---|
| 1 | <off the product's direction> |
| 5 | <consistent with the direction, not central to it> |
| 10 | <the direction itself> |

## COI — Cost of implementation (higher is worse)

<How cost is judged for this project. Buckets below; pick the score of the
bucket the idea falls in, or interpolate between two.>

| Score | Bucket |
|---|---|
| 1 | <e.g. one repo, a few days> |
| 4 | <e.g. one or two repos, a few weeks> |
| 7 | <e.g. several repos, a quarter> |
| 10 | <e.g. most repos, more than a quarter> |

## R — Risk (higher is worse)

<Which risks count: technical unknowns, compliance, dependencies on others,
reversibility.>

| Score | Looks like |
|---|---|
| 1 | <well understood, easy to reverse> |
| 5 | <some unknowns, a fallback exists> |
| 10 | <untested ground, hard to reverse, outside dependencies> |

## Revision log

<Newest last. One line per revision: date, revision number, what changed and
why. e.g. `2027-01-10 — rev 2: COI buckets count repos touched, not weeks.`>

- <YYYY-MM-DD> — rev 1: initial criteria.
