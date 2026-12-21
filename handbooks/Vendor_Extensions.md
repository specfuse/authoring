# Vendor Extensions

> **Status:** Canonical reference. This document is the authoritative specification of all vendor extensions consumed by the Specfuse generator across OpenAPI, AsyncAPI, and Arazzo specs. The generator's own `docs/VENDOR-EXTENSIONS.md` is a short summary that points back here. The authoritative parser source of truth lives in the generator's `ExtensionConstants.java` and `VendorExtensionParser`.

This document provides a comprehensive specification of all vendor extensions (`x-*`) used in Specfuse projects. These extensions provide metadata for code generation, database modeling, authorization, AI agent integration, async event modeling, and behavioral scenario testing. They are consumed by:

- **Code generation engines** — template-driven code generation for multiple target languages
- **Database schema generators** — entity relationship modeling and storage optimization
- **Authorization systems** — role-based access control and OAuth scope validation
- **AI agents** — autonomous system integration and workflow automation
- **Documentation tools** — enhanced API documentation with implementation details
- **Test generators** — happy-path and negative functional test scaffolding
- **Scenario runners** — Arazzo workflow execution and assertions

> **Adopting a key documented here is two edits, not one.** Several of these
> extensions are validated by a Spectral rule that closes the schema
> (`additionalProperties: false`) — a closed schema over a vocabulary the
> *generator* owns. If the key is not also listed in that guard, the spec that
> declares it fails lint with an `additionalProperties` error naming your spec,
> not the ruleset, and the natural fix — deleting the key — abandons the
> generator feature you were adopting. Three keys on `x-entity` reached exactly
> that state (`domain`, across 78 entities, undetected for months;
> `concurrency`; `delete`).
>
> Before adopting a key the project has not used: check the guard covering that
> surface in `.specfuse/authoring/schemas/spectral/`, and run
> `./scripts/specfuse/check-extension-vocabulary.py`, which compares every closed guard
> against the pinned generator's vocabulary and names any key the generator
> knows and the rulesets reject. Kit maintainers run the same check at generator
> pin time — see `bump-generator-pin` — so the drift is caught where it is born
> rather than by the first spec author to trip over it.

---

## 1. Entity Modeling Extensions

### 1.1 x-entity

**Purpose**: Defines entity types, relationships, and shape characteristics for domain modeling.

**Scope**: Applied to main resource schemas (entities and aggregates)

**Schema**:
```yaml
x-entity:
  domain: string                  # Required: owning domain (kebab-case; MUST be a key in info.x-domains)
  type: string                    # Required: "aggregate" | "entity"
  belongsTo: object | string[]   # Optional: Parent aggregate relationships with cardinality
  hasOne: string[]               # Optional: One-to-one child relationships
  hasMany: string[]              # Optional: One-to-many child relationships
  filterableProperties: string[] # Optional: Fields usable in OData filter expressions
  searchableProperties: string[] # Optional: Fields available for free-text search
  requiresPagination: boolean    # RETIRED, read by nothing: pagination follows the list operation's 2xx response (see below)
  mutability: string             # Optional: "mutable" | "immutable" | "appendOnly" (default: "mutable")
  concurrency: string | object   # Required, NO default: "optimistic" | "none", or { mode, reason } / { mode: delegated, to }
  delete: string | object        # Optional: "hard" | "soft", or { mode, retention, reason, archiveVisibility } (default: "hard")
  uniqueBy: object[]             # Optional: uniqueness constraints, each { name?, properties[], nullsDistinct?, where[]? }
  visibility: string | object    # Optional: "tenantWide" | "subTenant", or { mode, scope, unscopedRows } (generator 0.21.0)
  valueObjects: object           # Optional: Value object storage configuration
  fieldSets: object              # Optional: named property lists for a read, inside aiAccess (generator 0.24.0)
  aiAccess: object               # Required from generator 0.24.0: AI agent access policy (see 1.1.1). Absent is ENTITY_AIACCESS_MISSING (ERROR)
```

**`domain` (required, leads the block).** Every entity is assigned to exactly one domain. The value is a kebab-case name that **MUST** be a key in the project's domain registry `info.x-domains` (see `API_Handbook.md §0.1` and the new-project scaffold's `openapi.yaml`). The registry is a **closed universe**: an entity may only name a registered domain, and the validator rejects an `x-entity.domain` that has no matching `info.x-domains` key (`ENTITY_DOMAIN_UNREGISTERED`, ERROR). The value also matches the entity's `domains/{domain}/` folder and lines up 1:1 with the AsyncAPI channel `x-domain` (§12.1) and Arazzo workflow `x-domain` (§13.1) — one domain vocabulary shared across all three specs. Author it first so the entity's home is unambiguous before any relationship or access metadata is read.

**Non-entity schemas declare `x-domain` (generator 0.13.0).** An entity carries its domain in `x-entity.domain`; every *other* schema in `components.schemas` — an enum, a shared value shape, an error body — declares it as a top-level `x-domain`. Missing is `SCHEMA_DOMAIN_REQUIRED` (ERROR); a value that is neither an `info.x-domains` key nor `common` is `SCHEMA_DOMAIN_UNREGISTERED` (ERROR).

```yaml
OrderStatus:            # domain-owned enum
  type: string
  x-domain: order
Error:                  # shared shape, no owning domain
  type: object
  x-domain: common
```

- **Exempt:** `x-entity` schemas, pure `$ref` aliases, and the derived shapes of an entity (`New{E}`, `Basic{E}`, `Update{E}`, `{E}List`) — the generator resolves those to their main model's domain.
- **`common` is reserved.** It means *shared, no owning domain*, and it MUST NOT itself be registered in `info.x-domains` — registering it is `SCHEMA_DOMAIN_UNREGISTERED` against the registry.
- **What counts is `components.schemas` after bundling.** A shape you only `$ref` from an operation file is hoisted there by `redocly bundle`, so it needs the key in its source file even though no hand-written `components` block names it. The bundle is the contract: folder layout does not survive bundling, so a schema's `domains/{domain}/` location says nothing to the generator, and the key is the only record of its owner that does.
- A schema that references a schema owned by **another** domain is reported as `SCHEMA_DOMAIN_CROSS_REFERENCED` (WARNING) — a boundary hint, not a failure; `common` is never a cross-reference. **Entity projections are exempt**: a `Basic{E}` (or other derived shape of a registered entity) embedded in another domain's schema — a work item holding a `BasicUser` summary — is normal DDD and is not reported. Referencing the full entity, or a domain-owned enum or value shape, across the boundary is. **`validate` reports it from generator `0.16.0`** (`clabonte/generator#2565`). Through `0.15.0` it reported nothing on a bundled spec, because the rule read each property's `$ref` after the validator's parse had already resolved it. Measured on a copy of `hello-orders` with an `order` entity property referencing the `customer` domain's status enum, directly, through `items`, and through a bundler alias (`CrmStatus: {$ref: …/CustomerStatus}`): `0.15.0` is silent, and `0.16.0` gives one WARNING. The WARNING is located on the **owning** schema (`components.schemas.CustomerStatus`) and names the referencing domains. An alias is reported under its target, never under its own name. Expect new warnings on a spec that validated clean at `0.15.0`.

**Spec-author action on the `0.13.0` pin.** Run `validate` on a fresh bundle and add `x-domain` to every schema it names. This rule shipped in `0.13.0` and the kit missed it at that pin bump (`compatibility.md`, `v0.20.0` row); the kit's own example and new-project scaffold both failed it until the fix that added this paragraph. No kit Spectral mirror yet — the derived-shape exemption needs the entity set, which a schema-local rule does not have.

> **Storage technology choices are not declared on `x-entity`.** Database engine, connection, schema name, and container name are designed to live in `project.json.persistence` — see `Project_File.md` §6, **which the generator does not yet read** (`compatibility.md` §27).
>
> That changes what to do about `x-entity.schema`, which this handbook calls **deprecated** in favour of `persistence.entities.<EntityName>.schema`. The replacement is not live: the jar parses `x-entity.schema` and ignores `persistence` entirely, so migrating today moves a working declaration onto a key nothing reads — and silently, since the block raises no diagnostic. **Keep `x-entity.schema` where it is.** It remains deprecated in direction and supported in fact; migrate when §6 is implemented, and take the `specfuse-xentity-schema-deprecated` WARNING as a marker of that future move rather than a task for today.
>
> Deprecated, not removed: the generator still parses `schema`, so a spec that carries it keeps generating. Lint reports it as a **warning** (`specfuse-xentity-schema-deprecated`), never an error — migrate on your own schedule, and expect the warning until you do. Kit `0.7.1` and earlier rejected the key outright at error severity, which forced the migration rather than inviting it; if you are on one of those, that finding is the kit's defect and not your spec's.

**Entity Types**:
- **`aggregate`**: Domain aggregate root
  - Has independent lifecycle
  - Can be directly queried and modified
  - Usually requires pagination for lists
  - Examples: `Tenant`, `Customer`, `Order`, `Catalog`

- **`entity`**: Domain entity within an aggregate
  - Has identity but belongs to an aggregate
  - Managed through aggregate operations
  - Examples: `OrderLine`, `CustomerPreferences`, `CatalogItem`

**`mutability` (optional, default `mutable`).** Declares the write policy for the entity's rows after insert.

| Value | Meaning | Typical entities |
|---|---|---|
| `mutable` | Rows are updated in place. The default; omitting the property means this. | Most entities |
| `immutable` | Rows are never modified after insert. | Audit trails, ledger transactions |
| `appendOnly` | New rows are added; existing rows are never modified. | Event logs, append-only histories |

Declare it when the entity's write policy is a real constraint rather than an
accident of the current implementation. The reason to bother is that it turns a
narrative claim into a machine-readable one: an entity whose description says
*"there is no separate `updatedAt` because audit rows are immutable"* is stating
a constraint no tool can act on. Declaring `mutability` makes it checkable.

**What consumes it today:** `specfuse-main-resource-has-updatedAt`. That rule
requires every entity to expose `updatedAt`, which silently assumes every entity
mutates. For an immutable or append-only entity, an `updatedAt` column
permanently equals `createdAt` — a field asserting something untrue — so a
declared non-mutable write policy exempts the entity from the requirement. `id`
and `createdAt` remain required regardless; only `updatedAt` is meaningless for
rows that never change.

The generator agrees, from `0.19.0`. From generator `0.16.0`, an `x-entity`
with no `id` or `{Entity}Id` (including through `allOf`) is `ENTITY_MISSING_ID`
(ERROR), and a missing `createdAt` or `updatedAt` is
`ENTITY_MISSING_AUDIT_FIELD` (WARNING). Through `0.18.0` that WARNING also
fired on an `appendOnly` or `immutable` entity without `updatedAt`. From
`0.19.0` the generator reads `mutability` for this check and stays silent
there (measured on a `hello-orders` copy with an `immutable` `OrderLine`). The
generated C# entity still carries a nullable `UpdatedAt`, inherited from
`BaseEntity`.

This is not an escape hatch from the `updatedAt` requirement. The value is
validated against the closed set above by `specfuse-xentity-shape`, so
mislabelling a mutable entity to dodge the rule is a visible, reviewable edit
rather than a silent suppression.

> **Runtime enforcement is not implemented.** Nothing currently prevents an
> update to a row on an entity declared `immutable` — the property drives lint
> behaviour, not generated persistence code. Treat it as a declared and
> lint-checked intent, not an enforced guarantee. Generator-side enforcement is
> tracked in `compatibility.md`.

```yaml
AuditEntry:
  type: object
  x-entity:
    domain: compliance
    type: entity
    mutability: immutable       # audit rows are never modified; no updatedAt
  properties:
    id: { type: string, format: uuid }
    createdAt: { type: string, format: date-time }
    actorId: { type: string, format: uuid }
    action: { $ref: './AuditAction.yaml' }
```

**`delete` (optional, default `hard`).** Declares what an HTTP `DELETE` on this
entity does to its own row: destroy it, or mark it archived and keep it.

Before this key existed, the answer was invisible from the spec. The generator's
delete template branched on whether a linked AsyncAPI message carried
`x-trigger-when` — if one did, the generated service updated the entity; if not,
it removed the row. An operation description could say *"stays in the database"*
while the generated code hard-deleted it, and nothing anywhere disagreed.
`delete` is that decision moved into the contract.

Three authored forms:

```yaml
delete: hard                # shorthand — destroy the row
delete: soft                # shorthand — stamp deletedAt, keep the row

delete:                     # long form
  mode: soft
  retention: P30D           # ISO-8601 duration, or `none` = keep forever
  archiveVisibility: operational   # generator 0.8.0 — see below
```

| Value | Meaning |
|---|---|
| `hard` | The row is removed. The default; omitting the property means this. |
| `soft` | The row is retained and stamped `deletedAt`; reads exclude it by default. |
| `retention` | How long a soft-deleted row is kept before it may be destroyed. `none` means forever. Only meaningful with `mode: soft`. |
| `archiveVisibility` | Whether an archived row is still readable. `operational` \| `restricted`. Only meaningful with `mode: soft`. |

Absent `delete` resolves to `hard`, which is the pre-FEAT-2026-0080 generator
behaviour — adding this key to the vocabulary changes the meaning of no existing
entity. **Note that this default is the opposite of the `API_Handbook.md`
project-wide soft-delete convention.** If your project follows that convention,
undeclared entities are silently hard-deleting today; see §"Deletion" in the API
Handbook.

**`delete` also decides the cascade, and there is no second key for it.**
Earlier revisions described `cascadeDelete` and `children` as scoping what
happens to an aggregate's children, independently of `delete`. **Both keys are
read by nothing** (`compatibility.md` §23, §30) — `specfuse-xentity-shape`
accepts them, so declaring them lints clean and cascades nothing. Do not use
them.

What actually happens follows `delete` alone: **`hard` cascades** to the
aggregate's descendant set (FK-ordered, nulling optional inbound `x-references`
FKs and refusing with `409` on required ones), and **`soft` does not** — one row
is stamped and the children stay live and individually addressable. See
`API_Handbook.md` §"Cascade Deletion".

**The `deletedAt` shape contract.** A soft-delete entity declares the property
itself, following the `createdAt`/`updatedAt` convention, so that it lands in
read DTOs and clients can see when a record was archived. It must be:

```yaml
deletedAt:
  type: string
  format: date-time
  nullable: true
```

`deletedByUserId` is optional. When present, the generated service stamps it
from the caller context, and it is legal only on a soft-delete entity.

### `delete.archiveVisibility` — is an archived row still readable (generator 0.8.0)

`soft` keeps the row. It does not say whether anyone may still see it, and those
are separate decisions: a cancelled order that support staff must still be able
to open is not the same as a deleted account that must disappear from every
read.

```yaml
delete:
  mode: soft
  archiveVisibility: operational
```

| Value | Meaning |
|---|---|
| `operational` | Archived rows stay readable. The row is withdrawn from normal use but remains part of the operational record. |
| `restricted` | Archived rows are filtered out of the generated read surface. |

**Absent resolves to `restricted`, which is fail-closed** — so adding the key to
the vocabulary changes the meaning of no existing entity, and getting it wrong
by omission hides data rather than leaking it. Because the safe default is also
the silent one, the generator nudges every soft-delete entity that has not
decided: `ARCHIVE_VISIBILITY_UNDECLARED` (WARNING) asks you to declare
`operational` or to confirm today's `restricted` explicitly.

**Enforced on the generated read surface** (measured on generator `0.18.0`).
Every read filters archived rows out by default, whichever value you declare,
and so does every read of a row under an archived owning ancestor
(`API_Handbook.md` §Deletion Policy). The key decides whether a GET-by-id or
LIST may declare the `deletionState` query parameter (`live` | `all` |
`archived`) and return archived rows on request. That is legal only on an
`operational` entity: `ARCHIVE_DELETION_STATE_TARGET_NOT_OPERATIONAL` (ERROR)
on a `restricted` one, `ARCHIVE_DELETION_STATE_HARD_TARGET` (ERROR) on a hard one. See
`API_Handbook.md` §Querying Deleted Resources.

The key is legal only where there is an archive to govern. On `mode: hard` —
declared, shorthand, or defaulted — the row is destroyed and there is nothing to
make visible, so `ARCHIVE_VISIBILITY_ON_HARD_DELETE` (ERROR) rejects it.
`specfuse-xentity-shape` mirrors that for the long form, which is the only form
that can carry the key at all.

**What consumes it today:** `specfuse-xentity-shape` validates the shape — the
closed value sets, the long-form sub-keys, and that `retention` is `none` or an
ISO-8601 duration with at least one component. Generator-side, gate 1 of
FEAT-2026-0080 adds six ERROR and two WARNING coherence rules:

| Rule | Severity | Fires when |
|---|---|---|
| `DELETE_SOFT_REQUIRES_DELETED_AT` | ERROR | `soft`, but no `deletedAt` property |
| `DELETE_SOFT_DELETED_AT_SHAPE` | ERROR | `deletedAt` is not string / date-time / nullable |
| `DELETE_HARD_DECLARES_DELETED_AT` | ERROR | `hard` (declared or defaulted) but `deletedAt` present |
| `DELETE_AUDIT_REQUIRES_SOFT` | ERROR | `deletedByUserId` on a non-soft entity |
| `DELETE_RETENTION_REQUIRES_SOFT` | ERROR | `retention` alongside `mode: hard` |
| `DELETE_RETENTION_INVALID` | ERROR | `retention` is neither `none` nor a valid ISO-8601 duration |
| `DELETE_SEMANTICS_UNDECLARED` | WARNING | the entity is the target of a DELETE operation and declares no `delete` |
| `DELETE_SOFT_CLASSIFIED_NO_RETENTION` | WARNING | a soft-delete entity with no `retention` has a property whose `x-classification` is anything but `exposed`, so the archived row keeps that data forever (in the jar since `0.11.0` at the latest). It reads `delete.retention` only: `x-compliance.retention` (§8.2) does not silence it |
| `DELETE_SOFT_STATUS_ENUM_OVERLAP` | WARNING | a soft-delete entity whose status enum also carries a `deleted`/`archived` member |
| `DELETE_SOFT_BOOLEAN_FLAG_OVERLAP` | WARNING | a soft-delete entity also carrying a boolean `isArchived` / `isDeleted` property (generator 0.7.0) |
| `DELETE_SOFT_TIMESTAMP_OVERLAP` | WARNING | a soft-delete entity also carrying a date-time property named `revokedAt` or `removedAt` (generator 0.8.0; `leftAt` too, through `0.14.0`). **Read the caveat below before acting on this one** |
| `DELETE_REASON_INVALID` | ERROR | `reason` outside the closed set |
| `DELETE_REASON_REQUIRES_HARD` | ERROR | `reason` alongside `mode: soft` |
| `DELETE_REASON_TEXT_REQUIRED` | ERROR | `reason: other` without `reasonText`, **or** `reasonText` beside any other reason |
| `DELETE_REASON_CONTRADICTED` | ERROR | the declared reason is refuted by the spec — e.g. `no-delete-surface` on an entity that *is* a DELETE target, or `patch-reconciled` where no parent `Update{Parent}` DTO carries a collection of it. The `patch-reconciled` arm over-fired on the canonical shape through `0.7.0`; fixed in `0.8.0` |
| `DELETE_REASON_MISSING` | WARNING | `delete` resolves to `hard` and declares no `reason`. This row read "reserved; not raised by default" — measured against both the `0.7.0` and `0.8.0` jars it fires, so the entry was stale rather than the behaviour new |
| `ARCHIVE_VISIBILITY_ON_HARD_DELETE` | ERROR | `archiveVisibility` where `delete` resolves to `hard` — a destroyed row is never archived (generator 0.8.0) |
| `ARCHIVE_VISIBILITY_UNDECLARED` | WARNING | `mode: soft` with no `archiveVisibility`; it resolves to the fail-closed `restricted` (generator 0.8.0) |

#### The three overlap rules, and why one of them needs judgement

All three fire on the same shape: a soft-delete entity carrying a **second**
record of deletion beside `deletedAt`. Two of them are reliable — a `deleted`
status member and an `isDeleted` boolean really are duplicates, and the drift
argument holds: they can disagree with `deletedAt`, and because each overwrites
whatever preceded it, a restore cannot recover the prior state.

`DELETE_SOFT_TIMESTAMP_OVERLAP` is different, and its fix text is wrong about
half the time. **It matches on the property name and nothing else** — the literal
set is `revokedAt`, `removedAt` (plus `leftAt` through `0.14.0`), compared
case-insensitively. It does
not ask whether anything else in the specification reads the field. Its fix text
offers *"remove 'X' and rely on `deletedAt`, or — if it records something other
than removal — rename it to say so"*, and following that on a true positive is
right while following it on a false one deletes load-bearing behaviour.

**The distinguishing question is not the field's name.** A field can be named
`revokedAt` and be named accurately. It is whether **the row is still expected to
be read after the event**:

- **Yes → it is a domain fact, and `deletedAt` stays null.** `deletedAt` means
  archived-and-invisible. A timestamp recording *"this ended, and the row stays
  readable"* cannot be folded into it without losing the difference. A departed
  channel member who keeps access to messages up to their removal time; a revoked
  invitation that stays listable; a `revokedAt` that is a trigger predicate or the
  filter of a partial unique index. Fold any of those into `deletedAt` and the
  behaviour goes with it.
- **No → it is a duplicate, and it should go.** The counter-example is a kiosk
  whose `revokedAt` sits beside a `status: revoked` that already carries the
  state, whose event triggers on `status`, and which nothing else reads. That one
  is a true positive and removing it is correct.

Reported by a consumer whose bundle ran the rule at 1-of-4 precision: one true
positive, three fields the row is deliberately meant to outlive. The narrowing
filed as `clabonte/generator#1441` asked the rule to check whether the timestamp
is referenced anywhere else in the specification, since a field nothing else
reads is a plausible duplicate while one other machinery depends on is not.
Generator `0.15.0` takes a smaller step: it drops `leftAt` from the name set, as
a membership ending on a row kept readable afterwards, and defers the reference
check. Measured on a soft-delete copy of `hello-orders` carrying `leftAt` and
`revokedAt`: two findings on `0.14.0`, one (`revokedAt`) on a build of generator
main. `revokedAt` and `removedAt` still need a human on every hit.

### `delete.reason` — why an entity is `hard` (generator 0.6.0)

`hard` is also what an **absent** `delete` declaration resolves to, so a bare `hard` cannot distinguish a decision from an oversight. `reason` records which it is:

```yaml
x-entity:
  delete:
    mode: hard
    reason: no-delete-surface      # | reordered-rows | patch-reconciled | other
```

| Value | Means |
|---|---|
| `no-delete-surface` | Nothing can delete this entity through the API; the `hard` default is never exercised. |
| `reordered-rows` | Rows are removed and re-added as a normal flow (ordered collections). |
| `patch-reconciled` | The collection is reconciled inside a parent's `PATCH` body, so children are removed there rather than through a DELETE route. **Usable from generator `0.8.0` — see the note below.** |
| `other` | Anything else. **Requires `reasonText`.** |

Three constraints, all enforced in both directions:

- `reasonText` is **required** by `other` and **forbidden** by every other value.
- `reason` is meaningful only on `mode: hard`. On `soft` it is an error.
- `patch-reconciled` is checked against the spec, not taken on trust: the generator looks for a parent `Update{Parent}` DTO carrying a collection of the entity, and errors if there is none.

> **`patch-reconciled` is usable from generator `0.8.0`.** Through `0.7.0` the
> check resolved the parent's collection `items.$ref` only to the entity itself,
> while the PATCH-reconcile pattern this contract mandates puts the child's
> `Update{Child}` DTO there instead — so a spec that followed the pattern
> correctly was exactly the spec the check refused (`clabonte/generator#1219`).
>
> `0.8.0` resolves the indirection. Re-probed against
> `specfuse-generator-0.8.0.jar` on the same probe whose only variable is what
> the parent's collection names: `Update{Child}`, the child entity itself, and
> the `Basic{Child}` read DTO all satisfy the check now, and an entity with no
> parent collection at all still draws the ERROR the rule exists for:
>
> ```
> [ERROR] DELETE_REASON_CONTRADICTED: Schema 'Tenant' declares
> `x-entity.delete.reason: patch-reconciled`, but no parent Update{Parent} DTO
> carries a collection of 'Tenant'.
> ```
>
> **If you worked around this with `reason: other`, you can migrate.** The
> workaround was:
>
> ```yaml
> x-entity:
>   delete:
>     mode: hard
>     reason: other
>     reasonText: >-
>       Aggregate-internal child reconciled by the parent PATCH collection.
>       Should be `patch-reconciled`; blocked by clabonte/generator#1219.
> ```
>
> Replace both keys with `reason: patch-reconciled` — `reasonText` is forbidden
> beside any reason but `other`, so it has to go in the same edit. Nothing
> forces the migration: `other` with a `reasonText` stays valid, it just stops
> being the truth about why the entity is `hard`.

**The key is optional in the kit, deliberately.** Whether a project *requires* a reason on every `hard` is a project convention, not a universal contract — a soft-delete-only project wants it mandatory; a project where `delete` is rarely declared does not. This is the same split `concurrency` already has. Projects that want it required add an overlay rule; see `schemas/README.md` §"What the project must provide".

Kebab-case is the spelling used throughout. The generator lower-cases before matching, so `SCREAMING_SNAKE` also parses, but the kit pins one spelling so a codebase does not drift between two.

> **Gate 1 is validation only.** No stamping, no column, no read filtering is
> generated yet — that lands in gate 2. An entity that declares `delete: soft`
> and adds `deletedAt` before gate 2 ships has a real property in the contract
> that nothing writes: an archived row reads back `deletedAt: null`. Sequence
> the declaration accordingly.
>
> `retention` is declared-but-not-enforced in both gates. The cleanup worker
> that acts on it is `FEAT-2026-0081`, which is blocked on this feature.
>
> `DELETE_SEMANTICS_UNDECLARED` ships at WARNING deliberately, so that adopting
> the vocabulary does not turn `validate` red across a project mid-migration. It
> tightens to ERROR in gate 2.

```yaml
Customer:
  type: object
  x-entity:
    domain: crm
    type: aggregate
    delete:
      mode: soft
      retention: none         # kept until a manual privacy-request deletion
  properties:
    id: { type: string, format: uuid }
    createdAt: { type: string, format: date-time }
    updatedAt: { type: string, format: date-time }
    deletedAt: { type: string, format: date-time, nullable: true }
    deletedByUserId: { type: string, format: uuid, nullable: true }
```

**`concurrency` (required, no default).** Declares whether writes to this
entity's rows are protected against lost updates.

```yaml
concurrency: optimistic     # protected — writes require If-Match

concurrency:                # deliberately unprotected — owes a justification
  mode: none
  reason: reference-data

concurrency:                # protected by an ancestor's version (generator 0.8.0)
  mode: delegated
  to: Order
```

| Value | Meaning |
|---|---|
| `optimistic` | Reads return an `ETag`; unsafe writes require `If-Match` and a stale one is rejected with `412`. See `API_Handbook.md` §"Concurrency Control". |
| `none` | No lost-update protection. A second writer silently overwrites the first. |
| `delegated` | The entity has no version of its own; its rows are only ever written under an ancestor's `If-Match`, and that ancestor's version is the guarantee. |
| `reason` | Why `none` is safe for this entity. Required when the entity declares `none` *and* exposes an unsafe write (`PUT`/`PATCH`/`DELETE`); omitted otherwise. |
| `to` | The ancestor whose version protects this entity. Required by `delegated`, and legal on nothing else. |

**Absent is not `none`.** This key has no default, and that is the whole point
of it. An entity that declares nothing is **undeclared** — a third state, and
one the generator's census counts separately from a declared `none`. Reading
absence as "defaults to unprotected" collapses "we decided this row has one
writer" into "nobody has looked yet", which are the two facts the key exists to
tell apart. Every entity is expected to carry a declaration.

**Choosing a mode is the part authors get wrong.** The reflex is to reach for
`optimistic` only where an AI agent writes, and `none` everywhere else. That
systematically under-declares, because *two writers* is not an AI-vs-human
question:

- **Approval workflows.** An employee submits and cancels their own time-off
  request while a manager approves or rejects the same row. Two roles, two
  operations, one record, no AI anywhere.
- **Shift swaps and roster edits.** Two managers editing one schedule.
- **Any row reachable from more than one operation** whose callers are not
  serialised by something outside the API.

Treat the set of entities an AI agent can write — `aiAccess.operations`
containing `create`, `update` or `delete`, intersected with the entity's unsafe
write surface — as a **floor, not the answer**. In one consumer's 86-entity
audit that floor was 17 entities, and the human-vs-human contended set was
strictly larger.

**The `reason` vocabulary — a closed set as of generator 0.5.7.** It was a
recommendation until then and is now enforced: anything outside the set is
refused at parse time, and the kit's `specfuse-xentity-shape` guard rejects it
at lint. The parse-time code is `ENTITY_INVALID_CONFIG` through generator
`0.14.0` (measured; this paragraph used to name the later code) and
`INVALID_EXTENSION_VALUE` from `0.15.0`. The same move covers an unknown
`concurrency` mode, `delete` mode and `archiveVisibility`; an unknown `type` and
the retired `encryptedProperties` keep `ENTITY_INVALID_CONFIG` (all measured).
Both codes are ERROR. The point of closing it is that the declarations are
auditable in aggregate — *"find every `none` whose claim is not true"* — which
80 near-identical sentences cannot support:

| Value | Claim |
|---|---|
| `append-only` | Rows are never modified after insert, so there is no update to lose. |
| `single-writer` | Exactly one role/process writes this row. |
| `reference-data` | Administrative configuration, written rarely by one administrative caller. |
| `rare-write` | Contention is possible but the write rate makes a race implausible. |
| `not-assessed` | **Deferred work, not a justification** — see below. |
| `other` | None of the above. **Requires `reasonText`** — free text saying why the set does not fit. |

> **`not-assessed` is a status, not a justification.** It means the entity is
> genuinely contended-or-not-yet-known and the analysis has not been done. It
> exists so that an adoption sweep can be honest, and so `reason: not-assessed`
> becomes a work queue you can query. Without it, the cheapest path for an
> author under time pressure is to claim `rare-write` — and one false
> `rare-write` poisons the queue for everyone, because the audit that makes the
> vocabulary worth having is *"find every `none` whose claim is not true"*.
>
> `not-assessed` is the one value that is not a defensible end state. Expect it
> to be refused when the key hardens to ERROR.

**`reasonText` rides with `other` and nothing else.** Both directions are errors
in the generator and in the kit's guard: `reason: other` without `reasonText`,
and `reasonText` alongside any other member. If a justification needs a sentence,
it is `other`; if it fits a member, the member says it more precisely than prose
and stays queryable.

```yaml
x-entity:
  concurrency:
    mode: none
    reason: other
    reasonText: "Written only by the nightly reconciliation job."
```

### `concurrency: delegated` — the guarantee comes from the parent (generator 0.8.0)

An aggregate-internal child is usually not written on its own: it is written as
part of a `PATCH` of its parent, under the parent's `If-Match`. Before `0.8.0`
the only honest declaration for such a child was `none` with a `reason`, which
says *"unprotected, and here is why that is survivable"* — while the row is in
fact protected, just not by a version of its own. `delegated` says the true
thing:

```yaml
x-entity:
  domain: orders
  type: entity
  belongsTo:
    allOf: [Order]
  concurrency:
    mode: delegated
    to: Order
```

Three constraints, each an ERROR in the generator and mirrored by
`specfuse-xentity-shape`:

- **`delegated` has no shorthand.** `concurrency: delegated` as a bare string is
  refused — there is nowhere to put `to`, and a delegation that does not name
  its target is not a claim about anything.
- **`to` is required by `delegated` and legal on nothing else.** On `optimistic`
  or `none` it is `x-entity.concurrency.to is only valid when mode: delegated`.
- **`reason` and `reasonText` do not ride with it.** The delegation *is* the
  justification; the generator says so in the error.

**`delegated` is not only for children that carry an `If-Match` write of their
own.** It is for any child whose write conflicts are governed by its root,
including one reachable only through the parent aggregate's `PATCH` reconcile.
Such a child draws no `CONCURRENCY_PRECONDITION_*` diagnostic either way, so
nothing pushes you off `mode: none` — but `none` claims the row is unprotected,
and that claim is what an audit goes looking for. `delegated` is the better
declaration wherever it is true, not only where a warning made you look.

Five further checks are generator-side, because none is visible from inside one
`x-entity` block — `to` naming a real, non-self, `optimistic` root that exposes a
single-instance read carrying an `ETag`, plus the `belongsTo` cross-check. All
five are listed with their severities under §1.1's *Delegation validity* table.
Three of them are ERRORs on purpose: the mode must not become a way to launder a
warning, and in particular a delegation chain may not bottom out on an ungated
root.

Declare `belongsTo` and `to` consistently and both stay quiet.

**Do not try to derive this from `mutability`.** `appendOnly` looks like it
implies `concurrency: none, reason: append-only`, and it does not carry enough
population to be a source: in the same 86-entity audit, `mutability` was
declared on 10 entities. An optional key with a permissive default cannot supply
a required one.

**What consumes it today:** `specfuse-xentity-shape` validates the shape — the
closed value sets, the object form's sub-keys, and the `reasonText`/`other`
coupling in both directions.

`specfuse-xentity-concurrency-unprotected-needs-reason` (WARNING) fires on
`concurrency: none` and on `{ mode: none }` with no `reason`. It fires
unconditionally, including on entities with no unsafe write, because the write
surface is not visible from inside the `x-entity` block — declaring the reason
anyway is never wrong. The generator's equivalent is narrower (see
`ENTITY_CONCURRENCY_REASON_REQUIRED` below), so a read-only entity can draw this
warning without a matching one from `validate`.

Generator-side, this key is read by four rule families. Severities below were
read off the **pinned** jar (`generator.lock`), not off a release note — the
version column says which release each family first shipped in.

**Entity-level shape and census** — FEAT-2026-0088, generator **0.5.7**:

| Rule | Severity | Fires when |
|---|---|---|
| `ENTITY_CONCURRENCY_INVALID` | ERROR | a value outside `{ optimistic, none, delegated }`, a malformed object form, or a sub-key that reads as a misspelling of `concurrency` |
| `ENTITY_CONCURRENCY_UNDECLARED` | **ERROR** | an `x-entity` schema declares no `concurrency` at all |
| `ENTITY_CONCURRENCY_REASON_REQUIRED` | **ERROR** | `mode: none` on an entity that exposes an unsafe write (`PATCH`/`PUT`/`DELETE`), with no `reason`. Through `0.14.0` a write naming the entity only by its request body (no entity in the path) was not counted; from generator `0.15.0` it is |
| `ENTITY_CONCURRENCY_WRITER_ROLE_UNREADABLE` | WARNING | the entity's unsafe-write roles are not a subset of the roles that can read it from a safe operation. Skipped for `mode: none`. Same body-only gap through `0.14.0`, closed from generator `0.15.0` |
| `ENTITY_CONCURRENCY_CENSUS` | SUGGESTION | always — reports `optimistic` / `none` / `delegated` / undeclared counts with a `reason` breakdown, in one `validate` run |

**Operation-level preconditions** — generator **0.7.0**, extended in **0.8.0** and **0.12.0**.
These read the operation, not the entity, and they are what an adoption sweep
actually spends its time on:

| Rule | Severity | Fires when |
|---|---|---|
| `CONCURRENCY_PRECONDITION_UNENFORCED` | WARNING | an operation declares a required `If-Match` or a `412`, and no gate is generated for it |
| `CONCURRENCY_PRECONDITION_UNENFORCEABLE` | WARNING | the write target declares `optimistic`, so a gate **is** generated, but **no safe operation returns that entity as its own 2xx body** — the ETag cannot be obtained and every call is a `412` wall |
| `CONCURRENCY_PRECONDITION_UNROUTED` | WARNING (0.12.0) | the operation declares an `If-Match` or a `412`, and its `optimistic` target is named **only** by `x-operation.target` (neither the path nor the body resolves it), and `x-operation.category` is not `resource`. `target` is resolution- and diagnostic-only: it does not route the operation to an aggregate, so no gate is generated. Fix by addressing the entity with an `{xId}` path segment, or drop the `If-Match` and `412`. A keyless singleton write (`/me/...`) cannot be gated today. Through `0.11.0` this was silent **and counted as gated** in the census |
| `CONCURRENCY_PRECONDITION_DELEGATED` | SUGGESTION (0.8.0) | the write target declares `{mode: delegated, to: X}` — informational, and explicitly **not** counted as gated |
| `CONCURRENCY_REASON_OTHER_NUDGE` | SUGGESTION (0.8.0) | `{mode: none, reason: other}` — `other` is unfalsifiable, which is why `reason` was closed to a vocabulary at all |
| `CONCURRENCY_PRECONDITION_CENSUS` | SUGGESTION | always — counts operations declaring a required `If-Match` or a `412`, how many get a generated gate, and how many delegate |

`CONCURRENCY_PRECONDITION_UNENFORCED` is one code covering four distinct causes,
and the message names which. Worth knowing before reading a wall of them:

1. **No addressed entity.** Neither `x-operation.target`, nor a `{xId}` key
   segment, nor a collection segment in the path names a schema carrying
   `x-entity`, so there is nothing to load a token from.
2. **The entity is not `optimistic`.** *"The client is required to send a
   validator that nothing checks: any value passes, including a stale one."*
3. **`optimistic`, but no repository is generated.** The entity is neither
   `x-entity.type: aggregate` nor declares `belongsTo`, so nothing reads the
   current token. Opting the entity in was necessary and not sufficient.
4. **`optimistic` and reachable, but no by-own-id read accessor.** No safe read
   carries the entity's own `{xId}` key (or a declared `x-entity.hasOne`), so the
   generated wrapper cannot resolve which repository method to call.

**Delegation validity** — generator **0.8.0**, all reported under
`CONCURRENCY_DELEGATION_INVALID` with a sub-reason. `delegated` cannot be used to
launder a warning; three of these four fail `validate` outright:

| Sub-reason | Severity | Fires when |
|---|---|---|
| `DELEGATION_TO_UNRESOLVABLE` | ERROR | `to:` names no known entity, or names the delegating entity itself |
| `DELEGATION_ROOT_NOT_OPTIMISTIC` | ERROR | the named root does not itself declare `optimistic` — a delegation chain may not bottom out on an ungated root |
| `DELEGATION_ROOT_NO_SINGLE_READ` | ERROR | the root exposes no single-instance safe read, so its token is unobtainable |
| `DELEGATION_ROOT_ETAG_UNDECLARED` | ERROR | the root's read declares no `ETag` header |
| `TO_NOT_IN_BELONGS_TO` | WARNING | `to:` is absent from the delegating entity's `belongsTo`. Soft on purpose — `belongsTo` is a cross-check, not a source |

**ETag declaration** — generator **0.8.0**, extended in **0.12.0**. This family is why the kit no longer
ships `specfuse-etag-on-get`; see `compatibility.md` §35:

| Rule | Severity | Fires when |
|---|---|---|
| `ENTITY_TAG_DECLARED_UNGATED` | **ERROR** | a single-instance 2xx response declares an `ETag` header but its entity does not declare `optimistic`. The generated controller never writes that header |
| `ENTITY_TAG_UNDECLARED_GATED` | **ERROR** | the converse — an `optimistic` entity's safe read declares no `ETag`. *"Dart and TypeScript, which read the declaration rather than the runtime behaviour, emit no accessor for it at all"* |
| `ENTITY_TAG_DECLARED_COLLECTION` | WARNING | an `ETag` on a collection response. No single row backs a list body, so no caller can echo it as an `If-Match` |
| `ENTITY_TAG_UNOBTAINABLE_PROJECTION` | WARNING (0.12.0) | a `GET`/`HEAD` declares no `ETag`, its 2xx body is **not** an entity (a projection), and `x-operation.target` names an `optimistic` entity. The generated controller writes the `ETag` only when the response type **is** the gated entity, so this read publishes no validator. Declaring an `ETag` header here, or adding a token property to the projection, changes nothing: the emitter tests the response type. Return the entity itself from some safe read, or accept that writes addressed this way cannot be gated today |
| `ENTITY_TAG_CENSUS` | SUGGESTION | always — the four populations above, counted separately |
| `ENTITY_TAG_UNDECLARED_PUBLISHED` | WARNING (0.17.0) | the other direction of `ENTITY_TAG_UNOBTAINABLE_PROJECTION`: a single-instance safe read whose 2xx body is **not** the entity, whose generated C# controller **does** send an `ETag` (an application-service wrapper records the row's token, so the projection of a child that delegates its concurrency is enough), and whose response declares no `ETag` header. Dart and TypeScript emit the `…WithResult` accessor only from a declared header, so the token is on the wire and no generated client can read it. One fix: **declare the `ETag` response header on that read**; the controller already sends it. A WARNING while RestoManager's eight such reads are fixed, then an ERROR (`clabonte/generator#2641`). `ENTITY_TAG_CENSUS` does not count it |

**The rule this replaces, stated as prose:** the `ETag` header belongs on a safe
read **if and only if** the response entity declares `concurrency: optimistic`.
Not "if the resource is mutable" — that was true only while the two sets were the
same, and `none` / `delegated` separated them.

**Do not silence `ENTITY_TAG_DECLARED_UNGATED` by declaring `optimistic`.** The
generator's own fix text says so, and nothing enforces it: *"Do NOT declare
x-entity.concurrency: optimistic on 'X' to silence this — that would claim a
per-row validator this entity does not have."* Since 0.8.0 the lie is no longer
even cheaper — `CONCURRENCY_PRECONDITION_UNENFORCEABLE` fires on an `optimistic`
entity no safe read returns, so the false declaration and the truthful
`delegated` one now carry the same finding count.

The two role/read rules are the ones adoption trips over, because neither is
about this key's syntax. **Pair every `concurrency: optimistic` with a
single-resource `GET`** returning that entity, and check that whoever may `PATCH`
it may also read it — optimistic concurrency is a round trip, so a caller that
can write but never read can never legally hold the validator its write is gated
against.

**Severity guidance for a first adoption sweep.** On a mature bundle these
produce a large day-one population — a 102-entity consumer reported 289 warnings
across three of these codes before touching anything. That is expected and is not
a reason to promote or suppress: the census lines exist so a severity decision
reads a population rather than a warning count, and `ENTITY_TAG_CENSUS` says so
in its own text. Adopt entity by entity and watch the census move.

`ENTITY_CONCURRENCY_UNDECLARED` shipped as a WARNING so that adopting the key
across an existing project would not turn `validate` red mid-migration.
FEAT-2026-0092 has since promoted it, and `ENTITY_CONCURRENCY_REASON_REQUIRED`
with it: both are ERRORs on the `0.14.0` jar (measured on a copy of
`hello-orders` with one entity's `concurrency` removed and another set to
`none`). An entity with no `concurrency` now fails `validate`; use
`ENTITY_CONCURRENCY_CENSUS` to find the rest before regenerating.

> **Both `concurrency: none` and `{ mode: none }` pass lint.** The shorthand is
> accepted because the generator accepts it, and a lint rule that rejects a form
> which generates fine blocks the adoption rather than the bad spec. Prefer the
> object form: it is the only one with somewhere to put the reason, which is why
> the shorthand draws the warning above.

```yaml
EmployeeTimeOffRequest:
  type: object
  x-entity:
    domain: scheduling
    type: aggregate
    # Employee runs update/cancel; Manager runs approve/reject. Same row,
    # two roles, no AI involved.
    concurrency: optimistic
  properties:
    id: { type: string, format: uuid }

TaxRate:
  type: object
  x-entity:
    domain: billing
    type: aggregate
    concurrency:
      mode: none
      reason: reference-data    # one administrative writer, changed a few times a year
  properties:
    id: { type: string, format: uuid }
```

**Relationship Cardinality**:

The `belongsTo` property supports explicit cardinality constraints to eliminate ambiguity for code generation:

**Cardinality Keywords**:
- `allOf: [aggregates]` - MUST belong to ALL listed aggregates (required)
- `oneOf: [aggregates]` - MUST belong to EXACTLY ONE from list (mutually exclusive)
- `oneOrMore: [aggregates]` - MUST belong to AT LEAST ONE from list
- `optional: {...}` - Wraps nested cardinality that is optional
- `zeroOrMore: [aggregates]` - MAY belong to zero or more (fully optional)
- `optionalLinks: {...}` - Named optional relationship group

**Cardinality Examples**:

```yaml
# Required base + optional exclusive context
OrderAttachment:
  x-entity:
    type: entity
    belongsTo:
      allOf: [Tenant]  # Always required
      optional:
        oneOf: [Order, Customer, Refund]  # May belong to exactly one

# Multiple required relationships
OrderLine:
  x-entity:
    type: entity
    belongsTo:
      allOf: [Tenant, Order]  # Both always required

# Required + optional flexible
ActivityLogEntry:
  x-entity:
    type: aggregate
    belongsTo:
      allOf: [Tenant]  # Always required
      optional:
        zeroOrMore: [Order, Customer]  # May belong to none, one, or both

# Single required relationship
Order:
  x-entity:
    type: aggregate
    belongsTo:
      allOf: [Tenant]  # Always required

# Deprecated array syntax (still supported, generates warning)
Customer:
  x-entity:
    type: aggregate
    belongsTo: [Tenant, Order]  # ⚠️ Ambiguous - use explicit cardinality instead
```

**Custom DDD Interpretation**:
- Aggregates CAN have `belongsTo` to express tenant hierarchy (e.g., Customer belongs to Tenant)
- Entities MUST have `belongsTo` to specify their aggregate context
- This enables proper multi-tenant data isolation and relationship modeling

**Validator-enforced relationship rules**:

The generator enforces six rules on entity relationships. See `API_Handbook.md §9.4` → "REST Route Patterns by Cardinality", "Entity type by polymorphic shape", and "M:M Junction Navigation" for the full reference, worked examples, and anti-pattern table.

- **M:M junctions** — when an entity declares `belongsTo.allOf: [A, B]` as a junction, both parents must list the junction in `hasMany`, never each other directly. A direct `hasMany: [OtherParent]` triggers `REDUNDANT_JUNCTION_HASMANY` (ERROR) because the generator back-projects a non-nullable FK onto the other parent's table. The rule only fires when neither parent declares the other under `belongsTo` (so parent/child tenancy tiers like `Tenant → Customer` are unaffected).
- **Polymorphic parents (`oneOf` / `optional.oneOf`)** — each parent in the list requires a parent-scoped create route (`POST /{parent-plural}/{parentId}/{entity-plural}`); the URL is the single source of truth for the parent FK. The `New{Entity}` DTO MUST NOT declare the polymorphic parent FK fields. A flat `POST /{entity-plural}` is **forbidden** under required `oneOf` (no valid input under the polymorphic CHECK) and **required** under pure `optional.oneOf` (the orphan case). Compound shapes (`allOf: [Tenant] + optional.oneOf: [...]`) do not need a fully-flat route — the tenant-scoped route serves "no sub-parent within tenant". Rule codes: `MISSING_PARENT_SCOPED_CREATE`, `FORBIDDEN_FLAT_CREATE_ON_REQUIRED_ONEOF`, `MISSING_FLAT_CREATE_ON_OPTIONAL_ONEOF`, `PARENT_FK_LEAK_IN_NEW_DTO` (all ERROR).
- **Entity classification vs polymorphic shape** — if `belongsTo` admits a fully-null parent FK state at insert (absent, or pure `optional.*` / `zeroOrMore` with no `allOf` clause), `type` MUST be `aggregate`, not `entity`. Child entities (`type: entity`) "cannot be accessed without going through their aggregate root" (§9.1); an orphan-allowing shape contradicts that invariant, and the generator emits a service body calling `repository.Add(entity)` against the wrong repository (no per-entity repo exists), producing non-compiling code. Resolution: promote to `type: aggregate`, or add `belongsTo.allOf` with at least one required parent. Rule code: `ENTITY_MUST_BE_AGGREGATE_WHEN_ORPHAN_ALLOWED` (ERROR). This is the entity-side counterpart of the four polymorphic-create rules above — together they guarantee no path leads to a non-compiling regen.

**Complete Example**:
```yaml
Customer:
  type: object
  x-entity:
    domain: customer
    type: aggregate
    hasMany: [Order, CustomerPreference]
    belongsTo:
      allOf: [Tenant]
    searchableProperties: [firstName, lastName, email, phone]
    valueObjects:
      homeAddress:
        storage: 'single_json'
        queryable: false
      emergencyContact:
        storage: 'flatten'
        propertyPrefix: 'emergency_'
```

### `uniqueBy` — uniqueness constraints on the entity's rows (generator 0.8.0)

Which combinations of properties may not repeat. A **list**, because an entity
can carry several, and each constraint names a **tuple**, because most real
constraints are composite — the limitation that retired its predecessor
`x-unique` (`FEAT-2026-0148`; the kit never documented that key, so there is
nothing to migrate).

```yaml
x-entity:
  domain: orders
  type: aggregate
  uniqueBy:
    - properties: [tenantId, reference]     # composite: unique within a tenant
    - name: uq_order_externalId             # named, so the index is greppable
      properties: [externalId]
```

| Member | Meaning |
|---|---|
| `properties` | **Required, non-empty.** The tuple of property names that must be unique together. |
| `name` | Optional index name. Must be unique across the entity's constraints. |
| `nullsDistinct` | Optional boolean, default `true` (generator `0.20.0`). `false` makes NULL one value of the tuple. See below. |
| `where` | Optional, non-empty list of conditions (generator `0.20.0`). Makes the index partial: only rows that satisfy every condition must be unique. See below. |

**Each member must name a property of this schema, spelled exactly.** The
generator resolves the tuple against the schema's own properties and raises
`UNIQUE_BY_UNKNOWN_PROPERTY` otherwise. Dotted paths are **not** walked:
`address.city` is reported as an unknown property, not resolved into the value
object. This is the opposite of `filterableProperties` and `searchableProperties`,
which do accept dotted paths — a difference worth knowing before you copy a line
from one key to the other.

#### `nullsDistinct` and `where` — partial and NULL-equal unique indexes (generator `0.20.0`)

The generated unique index is **filtered**. Without either key, the filter is
derived: one `[Col] IS NOT NULL` per **optional** member (optional means absent
from `required`), then `[DeletedAt] IS NULL` when the entity declares
`delete: soft`. That is the SQL-standard reading, where two rows with a NULL
member never collide. Two common rules do not fit it, and these keys declare
them:

```yaml
x-entity:
  uniqueBy:
    # One role assignment per user, role, company and restaurant. A
    # company-level role has no restaurantId, and it must still be unique.
    - properties: [userId, role, companyId, restaurantId]
      nullsDistinct: false
    # One active authorization per employee and shift.
    - properties: [employeeId, shiftId]
      where:
        - property: revokedAt
          is: null
    # One primary location per organization.
    - name: UX_Location_OrganizationId_Primary
      properties: [organizationId]
      where:
        - { property: isPrimary, equals: true }
```

**`nullsDistinct: false`** drops the `IS NOT NULL` conjunct of every optional
member, so two rows that agree everywhere, NULLs included, collide. The
soft-delete conjunct stays. With no other conjunct left, the C# configuration
emits `.HasFilter(null)` explicitly, because EF's SQL Server convention would
otherwise add `IS NOT NULL` back. The value must be a boolean; anything else,
`null` included, is `INVALID_EXTENSION_VALUE`. An entry without the key
generates exactly what it did at `0.19.0`.

**`where`** is a closed grammar. Each condition is a map with `property` and
exactly one of:

| Form | Meaning |
|---|---|
| `is: null` | the column is NULL. A YAML null value; the quoted string `"null"` is read the same way. |
| `is: notNull` | the column is not NULL |
| `equals: <literal>` | the column equals a boolean, an integer or a string, or for an enum property one of its values |

Conditions are ANDed. There is no OR, no negation and no comparison operator.
`equals: null` is refused (write `is: null`), and so is a fraction, a list, a
map, an empty `where`, both `is` and `equals`, neither, and any other key
(`INVALID_EXTENSION_VALUE`). A `belongsTo` foreign key resolves as a `where`
property exactly as it does as a tuple member.

**The filter's order is fixed, not yours.** The generated filter is always
`[member] IS NOT NULL`… (one per optional member, none under
`nullsDistinct: false`), then `[DeletedAt] IS NULL`, then your conditions in the
order you declared them. The soft-delete entity above with `revokedAt is null`
is filtered by exactly `[DeletedAt] IS NULL AND [RevokedAt] IS NULL`. If you are
moving a hand-written index into the spec, compare its filter text with this
order: EF compares filters as text, so the same conjuncts in another order show
up as a change in your next migration. Give the entry the hand-written index's
`name` as well, so the migration compares filters instead of dropping and
recreating the index.

**Where it is enforced.** The C# configuration (`HasFilter`), the Python model
(`mssql_where`), the generated C# pre-check `FindUniqueConstraintConflict`, and
the TypeScript and Dart fakes all apply the same rule. The pre-check evaluates
the conditions on the candidate and on the stored rows, so it agrees with the
index, and a raced write still gets the generated `409`. Under
`nullsDistinct: false` the pre-check and the fakes treat two NULLs as equal.

**Limits, from the generator's own notes:**

- **SQL Server is the supported target.** SQLite never enforces
  `nullsDistinct: false` at the index (only the pre-check rejects the
  duplicate), and it rejects the `N'…'` prefix, so a string or enum `where` entity
  cannot be created on SQLite. On Postgres the Python model's `mssql_where` is
  ignored and the index is **unfiltered**, which is stricter than your rule. A
  Python group on Postgres must not declare `where`.
- **A string or enum literal may not contain `"`, `\`, `:` or a control
  character**, and a condition on an `atRest: encrypted` property is refused (the
  column holds ciphertext). These fail at build time
  (`PROPERTY_UNIQUE_BY_WHERE_LITERAL_CHARS`, `PROPERTY_UNIQUE_BY_WHERE_ENCRYPTED`,
  `PROPERTY_UNIQUE_BY_WHERE_LITERAL_TYPE`), not as `validate` findings of the
  rule below. `validate` reports the character and type cases as
  `UNIQUE_BY_WHERE_LITERAL_TYPE_MISMATCH`, but not the encrypted case.
- **Adopting either key on a populated table is a schema change.** The new
  index fails to create when existing rows already collide under it. Query for
  them before you apply the migration: duplicate NULL-member rows for
  `nullsDistinct: false`, and rows that collide under the new filter for
  `where`.
- **A column the application never writes** makes an `is: null` condition true
  for every row, so the index is stricter than you meant. The generator cannot
  detect it.

> **On a jar older than `0.20.0` both keys are dropped without a word.** The
> generator ignores an unknown `uniqueBy` member, so a `where` you copy from
> here into a project pinned to `0.19.0` generates a unique index over **all**
> rows: one location per organization instead of one primary location per
> organization. `nullsDistinct: false` is dropped the same way, so the optional
> members are filtered out again. Check the pin (`generator.lock`) before you
> rely on either key: lint does not catch this, because the kit's ruleset
> accepts both keys whatever jar the project pins. The jar still ignores an
> unknown member at `0.21.0`, so a typo such as `filter:` is caught by
> `specfuse-xentity-shape` and never by `validate`.

| Rule | Severity | Fires when |
|---|---|---|
| `UNIQUE_BY_UNKNOWN_PROPERTY` | ERROR | a tuple member or a `where` property is not a property of the entity |
| `UNIQUE_BY_NOT_A_COLUMN` | ERROR | a tuple member or a `where` property is a value object, a collection or a navigation, or is declared only on an ancestor (an index cannot span tables) |
| `UNIQUE_BY_DUPLICATE_INDEX_NAME` | ERROR | two constraints on one entity share a `name` |
| `UNIQUE_BY_NULLABLE_MEMBER` | WARNING | a member declares `nullable: true` and the entry keeps the default `nullsDistinct`: rows with no value are outside the constraint. Silent for a `nullsDistinct: false` entry. |
| `UNIQUE_BY_NULLS_DISTINCT_NO_EFFECT` | WARNING | `nullsDistinct: false` on an entry whose members are all `required` (generator `0.20.0`) |
| `UNIQUE_BY_WHERE_NULL_ON_REQUIRED` | ERROR | `is: null` on a `required` property: the index would hold no row (generator `0.20.0`) |
| `UNIQUE_BY_WHERE_NOT_NULL_REDUNDANT` | WARNING | `is: notNull` on a `required` property, or on an optional member of an entry that keeps the default `nullsDistinct` (the derived conjunct already says it) (generator `0.20.0`) |
| `UNIQUE_BY_WHERE_LITERAL_TYPE_MISMATCH` | ERROR | an `equals` literal of another kind than its property, `equals` on a `date`, `date-time`, `uuid`, `byte` or `binary` string, a value that is not in the enum, or a forbidden character (generator `0.20.0`) |
| `UNIQUE_BY_WHERE_DUPLICATE_PROPERTY` | ERROR | one `where` names the same property twice: with no OR, that is redundant or contradictory (generator `0.20.0`) |
| `UNIQUE_BY_NO_CONFLICT_RESPONSE` | WARNING | a write operation of the entity declares no `409`, so a generated Dart client has no typed conflict to catch |
| `UNIQUE_BY_CENSUS` | SUGGESTION | always — how many entities declare constraints, and how many of those are composite |

None of the `UNIQUE_BY_WHERE_*` codes can fire on a spec that declares no
`where`.

Malformed shapes are refused at parse time, before those rules run: a constraint
with no `properties`, an empty `properties` list, a `properties` that is not a
list, and a non-string `name` are each an `ENTITY_INVALID_CONFIG` through
`0.14.0`, and an `INVALID_EXTENSION_VALUE` from generator `0.15.0` (both
ERROR; measured on all four). A CI filter or findings baseline keyed on
`ENTITY_INVALID_CONFIG` should match both codes. The new finding's location is
`x-entity.uniqueBy` (or `x-entity.uniqueBy.name`) **without the schema name**
through `0.15.0`. From `0.16.0` it is `components.schemas.<Name>.x-entity.uniqueBy`
(`clabonte/generator#2567`; measured). The message still does not name the schema. A retired `x-entity` key such as
`encryptedProperties` keeps `ENTITY_INVALID_CONFIG`.
`specfuse-xentity-shape` catches the same four at lint, and additionally rejects
a repeated member within one tuple and an unknown member on a constraint — both
of which the jar takes silently. The key is new in `0.8.0`, so no spec predates
that tightening.

**What lint checks on `nullsDistinct` and `where`, and what it leaves to the
generator.** `specfuse-xentity-shape` checks the shape only: `nullsDistinct` is a
boolean; `where` is a non-empty list of closed maps; each names a camelCase
`property`; `is` is `null`, `"null"` or `notNull`; `equals` is a boolean, an
integer or a string; a condition does not carry both, and no condition repeats
verbatim. It does **not** check that a condition carries `is` or `equals` at all.
The kit's `validate-spectral.sh` strips YAML nulls before linting, so a correct
`is: null` reaches Spectral as a bare `{ property: revokedAt }`, and requiring
one of the two keys would fail every such condition. The jar still refuses a
bare `{ property }` you write by hand. Everything that needs the schema's
properties or its `required` list, which is every code in the table above, is
`validate`'s.

### `visibility` — which rows of a tenant a caller sees (generator 0.21.0)

From generator `0.21.0`, a C# project that declares `tenancy` (`Project_File.md`
§4.1) keeps every caller inside their own tenant with a generated `Tenant` query
filter. `visibility` narrows further, **inside** the tenant: to the caller's
sub-tenant, or to the values of a grant the caller holds. It is enforced by
generated C# query filters only. Python readers enforce neither filter
(`VISIBILITY_NOT_ENFORCED`, below).

```yaml
x-entity:
  visibility: subTenant                                   # shorthand
  # or
  visibility: { mode: subTenant, unscopedRows: tenantWide }
  # or
  visibility: { mode: grantFiltered, scope: departmentId }
```

| Mode | Who sees a row | Needs |
|---|---|---|
| `tenantWide` | every caller of the row's tenant. An entity without the key is already this; writing it records that the question was answered. | nothing |
| `subTenant` | a caller of the row's sub-tenant, or one with a tenant-wide grant | a `subTenant` tier in `tenancy`, and the sub-tenant column on the entity or a `belongsTo` chain to the sub-tenant entity |
| `grantFiltered` | a caller holding the value of `scope` the row carries | `scope`: a `format: uuid` property of the entity with a local `x-references`. Object form only. |

**`unscopedRows: tenantWide | restricted`** says who sees a `subTenant` row whose
sub-tenant is NULL (a nullable column, or an optional `belongsTo` hop whose key
is NULL): every caller of the tenant, or only an unrestricted or tenant-wide
caller. It is **required** wherever such a row can exist, so the shorthand works
only where none can (`VISIBILITY_UNSCOPED_ROWS_UNDECLARED`). It means nothing on
`grantFiltered`: a row with a NULL `scope` is seen by unrestricted callers only.

**`scope`** names the property a `grantFiltered` entity is filtered by. Each
distinct entity a `scope` references becomes a grant dimension: the generated C#
`RecordVisibility` gains an `init` member for it (a `Department` dimension gives
`Departments`), empty by default. A resolver written before the dimension
existed still compiles and sees nothing through it. The tenant root and the
sub-tenant are not valid scopes; use `subTenant` for the second.

**Inheritance.** An entity with no `visibility` of its own follows the
strictest narrowing among the nearest declaring ancestors on each `belongsTo`
route. An entity under both a `subTenant` and a `grantFiltered` ancestor must
satisfy both. An entity that carries the sub-tenant column itself filters on its
own column, whatever its ancestors say. A child may not declare `tenantWide`
under a narrowed ancestor (`VISIBILITY_WIDER_THAN_ANCESTOR`).

#### A hidden row answers 404, not 403

**This is a behaviour change at `0.21.0` for every entity that declares or
inherits a narrowing.** A row the `Visibility` filter hides is not found: the
generated get, update and delete of another sub-tenant's row (or a row outside
the caller's grant) answer `404`, and a list's `TotalItems` counts only the rows
the caller can see. Before, a sub-tenant miss could answer `403`. Update any
client, contract or scenario that asserts `403` for a row outside the caller's
sub-tenant. A hand-written `ITenantResourceCheck` that answers `403` for a
sub-tenant mismatch keeps answering `403`, because that is your code, not the
generated path.

**What else stops seeing rows, and what does not.** The generated uniqueness
pre-check and the outbox lookup ignore `Visibility`, so a duplicate in another
sub-tenant is still a `409`. `DeleteWithCascade` deletes nothing when the caller
cannot see the root. A held `Read{Entity}` replica of a narrowed entity is
**not** filtered. `tenancy.enforcement: route` suppresses `Tenant` only;
`Visibility` stays on.

#### What lint checks, and what only the generator can

`specfuse-xentity-shape` checks the shape and mirrors the spec-level ERRORs: the
mode set, `mode` present in the object form, `scope` present and not blank on
`grantFiltered` (so the scalar `visibility: grantFiltered` is rejected), the
`unscopedRows` set, and no other key. It accepts `scope` on `tenantWide` or
`subTenant` and `unscopedRows` on `grantFiltered`, because the jar only warns on
those. Everything that needs `tenancy` or the ownership graph is generator-only;
run `validate` on the project file, not a bare bundle, to see it.

| Code | Severity | Fires when |
|---|---|---|
| `VISIBILITY_UNKNOWN_MODE` | ERROR | the mode is absent or not `tenantWide` / `subTenant` / `grantFiltered`. Spec-level. |
| `VISIBILITY_SCOPE_MISSING` | ERROR | `grantFiltered` with no `scope`, or a blank one; the scalar form always. Spec-level. |
| `VISIBILITY_UNKNOWN_UNSCOPED_ROWS` | ERROR | `unscopedRows` is not `tenantWide` / `restricted`. Spec-level. |
| `VISIBILITY_SCOPE_INVALID` | ERROR | a `grantFiltered` `scope` is not a property of the entity, is not a uuid, has no local `x-references` (absent, `none` or `resolve: remote`), or references the tenant root or the sub-tenant |
| `VISIBILITY_ON_GLOBAL_ENTITY` | ERROR | a narrowing on an entity no ownership path ties to the tenant, or in a project with no `tenancy` |
| `VISIBILITY_SUBTENANT_NOT_SCOPED` | ERROR | `subTenant` on an entity with neither the sub-tenant column nor a `belongsTo` chain to the sub-tenant |
| `VISIBILITY_UNSCOPED_ROWS_UNDECLARED` | ERROR | `subTenant` reaches the sub-tenant through a nullable column or an optional hop and states no `unscopedRows` |
| `VISIBILITY_WIDER_THAN_ANCESTOR` | ERROR | `tenantWide` declared under a `subTenant` or `grantFiltered` ancestor. Compares `mode` only. |
| `VISIBILITY_UNSCOPED_ROWS_UNUSED` | WARNING | a key with no effect: `unscopedRows` where no row can be unscoped or on `grantFiltered`, or `scope` on a mode other than `grantFiltered` |
| `VISIBILITY_NOT_ENFORCED` | WARNING | a Python group reads a tenant-owned table through `repository` or `aiRepository`. Its readers return rows the C# filters hide. |

An unknown key under `visibility` is `INVALID_EXTENSION_VALUE` (ERROR). The
generator matches the object's keys case-insensitively; the kit accepts the
documented spelling only, as it does for `delete` and `concurrency`.

> **On a jar older than `0.21.0` the key does nothing.** `0.20.0` and `0.19.0` do
> not know `visibility`: they report `ENTITY_SHAPE_UNKNOWN_PROPERTY` (a WARNING)
> and generate no narrowing, so every caller of the tenant sees every row. Lint
> accepts the key whatever the pin, so check `generator.lock` before you rely on
> it.

### `fieldSets` — named reads of an entity (generator `0.24.0`)

`x-entity.fieldSets` maps a set name to the properties a read returns. An MCP tool names one with `fieldSet` (`Project_File.md` §1.5).

```yaml
x-entity:
  fieldSets:
    summary: [id, status, title.en]
  aiAccess:
    operations: [read]
    readableProperties: [id, status, title]
    reason: Agents list these to pick one to open.
```

An entry may be dotted. Each segment is checked: the first against the entity's own properties, each later one against the schema the previous one resolves to, through a `$ref` where there is one.

**A field set cannot widen `aiAccess`.** An entry must be inside the effective `readableProperties`: the explicit list verbatim, or, when that is omitted, every top-level property minus the `atRest: encrypted` ones. A dotted entry is readable when it or a parent path is. A **sensitive** entry has to be listed explicitly, so the implicit expansion is not enough for it. Sensitive means `x-protection.atRest: encrypted` or any `x-classification` token except `exposed` and `untrusted`, so `pii` counts, and a dotted entry is sensitive when any segment is. Measured on `0.24.0`: `fieldSets: {summary: [id, firstName]}` with a `pii` `firstName` and no `readableProperties` fails, and passes once `readableProperties` lists `firstName`.

| Code (all ERROR) | Fires when |
|---|---|
| `ENTITY_FIELDSETS_SHAPE_INVALID` | `fieldSets` is not a mapping, or is empty |
| `ENTITY_FIELDSET_NAME_INVALID` | A set name is outside `^[a-z][A-Za-z0-9]*$` |
| `ENTITY_FIELDSET_VALUE_INVALID` | A set is not a list of strings |
| `ENTITY_FIELDSET_EMPTY` | A set lists nothing |
| `ENTITY_FIELDSET_PROPERTY_DUPLICATE` | A set lists a property twice |
| `ENTITY_FIELDSET_PROPERTY_NAME_INVALID` | An entry is not a valid property name or path |
| `ENTITY_FIELDSET_PROPERTY_UNKNOWN` | A segment names no property |
| `ENTITY_FIELDSET_PROPERTY_NOT_READABLE` | An entry is outside the effective `readableProperties` |
| `ENTITY_FIELDSET_PROPERTY_SENSITIVE_UNLISTED` | A sensitive entry is not listed explicitly in `readableProperties` |

An entity with `fieldSets` and no `aiAccess` reports the single `ENTITY_AIACCESS_MISSING`; the older `ENTITY_FIELDSETS_AI_ACCESS_MISSING` no longer exists.

### 1.1.1 aiAccess (within x-entity)

**Purpose**: Declares the access policy that generated repositories and service layers must enforce for AI agents interacting with this entity. Consumed by the code generator to emit AI-scoped repository methods, field allow-lists, and audit hooks.

**Scope**: Required on every `x-entity` block (main resource schemas — aggregates and entities). Tier 0 entities (those the AI must not touch) use the explicit empty-operations form (see below) rather than omitting the block.

**Semantic default when absent**: No AI access — agents cannot read, create, update, or delete the entity through any generated AI-facing surface. However, **absence is a validator error from generator `0.24.0`** (`ENTITY_AIACCESS_MISSING`, a warning before that), because it cannot be distinguished from authoring oversight: `validate` and `generate` both fail. Every entity must make the AI-access decision explicit by declaring an `aiAccess` block. For entities the AI must not touch, use the canonical Tier 0 form: `operations: []` with `reason`.

**Schema**:
```yaml
aiAccess:
  operations: string[]          # Required. Subset of [read, create, update, delete]. Empty array signals deliberate Tier 0 (no AI access).
  readableProperties: string[]  # Optional when 'read' in operations. Absent = all non-encrypted top-level properties.
  writableProperties: string[]  # Required when operations contains create, update, or delete.
  immutableOnUpdate: string[]   # Optional subset of writableProperties. Fields set on create but not modifiable on update.
  ownedBy: string               # Optional: shared | ai | backend (default: shared). Conflict-resolution authority.
  reason: string                # Required when operations is empty (Tier 0 justification) OR contains any write verb. Free-text audit justification.
```

**Field semantics**:

- **`operations`** — authoritative list of what the AI can do. Presence is the single source of truth; there is no separate `mode` flag. An **empty array** (`[]`) is the canonical Tier 0 declaration — explicit, reviewable, distinguishable from "author forgot." Absence is also semantically "no access" but triggers an authoring warning (`ENTITY_AIACCESS_MISSING`).
- **`readableProperties`** — when omitted and `read` is granted, the agent may read every top-level property **except** those declaring `x-protection: {atRest: encrypted}`. To grant read access to an encrypted field, list it explicitly. This enforces a safe-by-default read surface.
- **`writableProperties`** — must reference top-level properties of the entity. Write access is always an explicit allow-list; there is no "all fields" shortcut for writes. Required whenever `operations` includes any of `create`, `update`, `delete`.
- **`immutableOnUpdate`** — subset of `writableProperties`. Fields the agent may supply on create but never modify on update (e.g., foreign keys, tenant scope).
- **`ownedBy`** — records the system of record when both AI and backend can write:
  - `shared` (default): either side may write; last-writer-wins with audit. From generator `0.24.0` (C#), an entity that is the subject of an event and is not `concurrency: optimistic` carries `AggregateVersion` as its concurrency token, so a generated write that loses a race answers `409` instead of winning last, with no ETag and no `If-Match`
  - `ai`: the AI agent is authoritative; backend writes are reconciled against AI state
  - `backend`: the backend is authoritative; AI writes are advisory and may be overridden
- **`reason`** — required in two cases: (a) `operations` is empty (the Tier 0 justification — why this entity is intentionally outside the AI surface), and (b) `operations` contains any write verb (the audit justification for granting writes). Free-text surfaced in generated doc-comments and the AI manifest. Should not reference the target programming language — describe the business need.

**Validation rules** (enforced by Spectral + DDD validator):

1. `aiAccess` is required on every `x-entity` block. Absence is an ERROR from generator `0.24.0` (`ENTITY_AIACCESS_MISSING`) — present-but-empty `operations` is the canonical Tier 0 declaration.
2. `operations` must be present. An empty array (`[]`) is valid and signals deliberate Tier 0 / explicit no-access. When `operations` is empty, `reason` is required.
3. If `operations` contains any of `create`/`update`/`delete`, then `writableProperties` (non-empty) and `reason` (non-empty) are required.
4. `readableProperties`, `writableProperties`, and `immutableOnUpdate` must reference top-level properties that exist on the entity schema (BilingualText subfields like `title.en` allowed).
5. `immutableOnUpdate` must be a subset of `writableProperties`.
6. Encrypted fields (those declaring `x-protection: {atRest: encrypted}`) are **not** included in the "absent = all properties" expansion of `readableProperties`. To grant AI read access to an encrypted field, list it explicitly in `readableProperties`.
7. `aiAccess` may only appear on schemas that carry `x-entity` (same placement rules as other entity metadata — never on derivatives like `Basic*`, `New*`, `Update*`).

**Examples**:

```yaml
# Read-only access to every non-encrypted field
Customer:
  x-entity:
    type: aggregate
    aiAccess:
      operations: [read]
      # readableProperties omitted → every top-level field except taxId,
      # which is excluded by its own x-protection.atRest below.
  properties:
    taxId:
      type: string
      x-classification: [pii]
      x-protection: { atRest: encrypted }

# Full CRUD with explicit write surface and immutable scope
Order:
  x-entity:
    type: aggregate
    aiAccess:
      operations: [read, create, update]
      writableProperties:
        - status
        - priority
        - notes
        - shippingAddress
        - currency
        - customerId
      immutableOnUpdate:
        - customerId
      ownedBy: ai
      reason: |
        The order-triage agent owns intake-to-acceptance end-to-end,
        including status promotion. Backend writes are reconciled against
        agent state for audit and conflict resolution.

# Read-only with explicit access to one encrypted field
Customer:
  x-entity:
    type: aggregate
    aiAccess:
      operations: [read]
      readableProperties:
        - firstName
        - lastName
        - email
        - phone
        - taxId   # Explicitly granted — not auto-included
      reason: |
        Tax-reconciliation agent needs the tax ID to match external
        accounting system records.

# Tier 0 — explicit no AI access (canonical form)
PaymentMethod:
  x-entity:
    type: entity
    belongsTo:
      allOf: [Tenant]
    aiAccess:
      operations: []
      reason: |
        Financial credentials and payment tokens. AI agents must never
        read or modify these — handled by a dedicated PCI-scoped service.
```

**Interaction with other extensions**:
- **`x-protection.atRest: encrypted`**: AI read of encrypted fields requires explicit listing in `readableProperties`. Masking rules still apply on the wire.
- **`filterableProperties` / `searchableProperties`**: these govern HTTP query surfaces, not AI repository methods. AI filtering/search allow-lists may be derived separately by the generator from `readableProperties`.
- **`x-ai-safe` (operations, §4.1)**: intended to operate at the HTTP operation level — whether an AI agent may invoke a specific endpoint without approval — where `aiAccess` operates at the entity/repository level. **`x-ai-safe` is read by nothing, so this complementarity is aspirational**; `aiAccess` is enforced and it is not. See §4.1 and `compatibility.md` §25.
- **Future per-agent scoping**: the single `aiAccess` block treats "AI" as monolithic. When multiple agents with different trust levels emerge, this will be extended to allow `aiAccess` keyed by agent role without breaking the single-block form. Until then, keep access blocks conservative.

### 1.2 x-value-object

**Purpose**: Marks schemas as value objects and defines default storage and code generation behavior.

**Scope**: Applied to value object schemas (immutable data structures without identity)

**Schema**:
```yaml
x-value-object:
  defaultStorage: string           # Required: Default storage pattern when embedded
  defaultQueryable: boolean | string[]  # Optional: Default queryable fields
  defaultPropertyPrefix: string    # Optional: Default prefix for flattened storage
  immutable: boolean              # Optional: Generate immutable classes (default: true)
  comparable: boolean             # Optional: Generate equality/comparison (default: true)
  validationRules: object[]       # Optional: Value object validation rules
  generateBuilder: boolean        # Optional: Generate builder pattern (default: false)
  customSerializers: string[]     # Optional: Custom serialization formats
```

> **Naming note:** the generator's internal extension constant uses the camelCase form `x-valueObject` as an alias. The kit's canonical kebab-case form is `x-value-object`. Either form is accepted by the parser; new specs should use the kebab-case form.

> **`validationRules` is a value-object sub-key and nothing else.** It is scoped
> to `x-value-object`, and it expresses **self-contained invariants** — rules
> decidable from the value object's own properties alone, such as `min <= max`.
> There is no entity-level `validationRules`; `x-entity` does not accept the key.
>
> The name invites a specific confusion, so it is worth stating the boundary
> explicitly. A rule that queries other rows, reads request context, or depends
> on which operation is being performed is **not** an invariant — it is an entity
> business rule, and it belongs in the HTTP contract as a `409 Conflict` response
> on the operations that can violate it (see `API_Handbook.md`). Signs you have
> crossed the line: the rule needs fields like `appliesTo`, `autoResolve`, or a
> resolution policy, or it cannot be evaluated without a second database read.
>
> The two views are the same gap seen from opposite ends. An entity declaring a
> business rule this way is usually paired with an operation missing its `409` —
> `specfuse-409-on-put-patch` and `specfuse-409-on-delete` flag that end
> independently.

**Value Object Characteristics**:
- **Immutable**: Value objects represent immutable data without identity
- **Comparable**: Equality based on property values, not object identity
- **Embeddable**: Designed to be embedded within entities as properties
- **Reusable**: Same value object can be used across multiple entities

**Storage Integration**:
When a value object is used within an entity's `valueObjects` configuration, the defaults from `x-value-object` are applied unless explicitly overridden:

```yaml
# Value Object Definition
PriceRange:
  type: object
  x-value-object:
    defaultStorage: 'single_json'
    defaultQueryable: false
    immutable: true
    comparable: true
    validationRules:
      - rule: "min <= max"
        message: "Minimum price cannot exceed maximum price"
        severity: "error"

# Entity Usage (inherits defaults)
CatalogItem:
  x-entity:
    type: entity
    valueObjects:
      priceBand: {}              # Uses all defaults from PriceRange

      # OR override specific settings:
      customPriceBand:
        storage: 'flatten'        # Override defaultStorage
        propertyPrefix: 'price_'  # Override defaultPropertyPrefix
        # queryable inherits defaultQueryable (false)
```

**Code Generation Benefits**:
- **C#**: Generate immutable record types with proper equality and validation
- **TypeScript**: Generate readonly interfaces with type guards
- **Java**: Generate value objects with equals/hashCode and validation
- **Python**: Generate dataclasses with frozen=True and validation

### 1.3 x-internal-only

**Purpose**: Marks an entity property as **server-internal** — persisted on the domain entity and its storage column, but excluded from every generated DTO (request *and* response) and from the test-support builder. Use for fields the system stores and reasons over but must never accept from or return to a client (e.g. a `passwordHash`, an internal `riskScore`, a computed `dedupeKey`).

**Scope**: Applied to a property schema inside an `x-entity` main resource. Ignored on value-object schemas and on derivatives (`Basic*`, `New*`, `Update*`) — the derivatives simply never receive the property.

**Optional**: Yes. Default = the property flows into DTOs per the normal rules.

**Schema**:

```yaml
x-internal-only: true
```

**Semantics**:

- The property **is** generated on the domain entity and its persistence column (unlike a spec field that is simply omitted — the value is stored).
- The property is **excluded from every DTO layer**: request DTOs (`New*`/`Update*`/`*Request`), response DTOs, and the paginated `Basic{Entity}` projection. A client can neither set nor read it.
- The property is **excluded from the generated test-support builder** — tests construct it through domain logic, not the builder surface.
- Because it never reaches a response, an `x-internal-only` property with a secret-shaped name satisfies the `SENSITIVE_FIELD_IN_RESPONSE` rule (see §1.5).

**Relationship with `writeOnly`**: `writeOnly: true` (OpenAPI-native) keeps a property in **request** DTOs but drops it from **response** DTOs — the client sets it, never reads it (e.g. a plaintext `password` on `New*`). `x-internal-only` is stricter: the property leaves **both** directions. Choose `writeOnly` when the client supplies the value; choose `x-internal-only` when only the server ever touches it. A `writeOnly` property on a `New{Resource}` that is also a `PUT` body is **cleared by every replace that omits it**, and a client that reads the resource back never has it to send. See `API_Handbook.md` §1.4.1.

**Validation rules**:

1. `x-internal-only: true` may only appear on property schemas inside an `x-entity` main resource. Enforced at spec validation (`INTERNAL_ONLY_*` guards).
2. `x-internal-only` and `writeOnly` MUST NOT co-occur on the same property — they express conflicting request-DTO intent (internal-only removes it, writeOnly keeps it).
3. A property carrying `x-internal-only: true` MUST NOT be `required: true` on any client-facing operation — a required field a client can never supply is unsatisfiable.

**Example**:

```yaml
User:
  type: object
  x-entity:
    type: aggregate
  properties:
    id:
      type: string
      format: uuid
    email:
      type: string
      format: email
      x-classification: [pii]
      x-protection: { atRest: none, rationale: Read in plaintext to send mail. }
    passwordHash:
      type: string
      x-internal-only: true        # stored + queried server-side; never in any DTO
      x-classification: [credential]
      x-protection: { atRest: hashed }   # required on a *Hash / *Digest name from generator 0.15.0
    password:
      type: string
      writeOnly: true              # client SETS on New*/Update*; never returned
```

`x-internal-only` says where a value goes, not how it is protected. From generator `0.15.0` a `*Hash` / `*Digest` string property on an entity that declares no `x-protection` is an ERROR (`PROTECTION_DIGEST_UNDECLARED`, §1.5), and `x-internal-only` alone does not satisfy it. Measured: a `passwordHash` carrying `x-internal-only` alone is clean on `0.14.0` and an ERROR on `0.15.0`.

### 1.4 x-enum-case

**Purpose**: Sets how the code generator cases one enum's serialized wire values, overriding the project-wide `namingOverrides.enumValue` (`Project_File.md` §3.1) for that enum. The typical use is industry-standard codes that must be preserved as-is.

> **⚠ Corrected (generator `0.15.0` pin).** This section used to say the generator
> applies camelCase to enum values when `x-enum-case` is absent, and that a
> domain enum should be written in camelCase so the generator's "default
> transformation" applies. **There is no such transformation.** With no
> `x-enum-case` and no `namingOverrides.enumValue`, the C#, Python and Dart
> profiles `Preserve` the value (`Project_File.md` §3.2), and so does
> TypeScript. Measured on `0.14.0` and the `0.15.0` candidate: an enum value
> written `placedOrder` is emitted as `placedOrder` in all four. Write domain
> enum values in camelCase because that *is* the wire value (and
> `specfuse-enum-camel` holds you to it), not because the generator
> converts them.

**Scope**: Applied to enum schemas only (schemas with `type: string` and `enum` values)

**Optional**: Yes — omit when the default camelCase formatting is appropriate.

**Schema**:
```yaml
x-enum-case: string  # One of: preserve | PascalCase | camelCase | snake_case | kebab-case | SCREAMING_SNAKE_CASE
```

> **Naming note:** the generator also accepts the camelCase alias `x-enumCase`. The kit's canonical form is `x-enum-case`.

> **Listed by `extensions` from generator `0.15.0`.** `extensions --format json` gains an `enum` section naming the two enum-level keys, `x-enum-case` (*"member naming case; overrides namingOverrides.enumValue"*) and `x-extensible` (§1.4.1). It lists the kebab-case spelling, which is the kit's. Through `0.14.0` neither key appeared in the output. The kit's vocabulary check reads the section, but no kit guard on enum schemas is closed, so it compares nothing there.

**Allowed Values**:
- `preserve` — emit enum values exactly as written in the spec, no transformation
- `PascalCase` — transform values to PascalCase
- `camelCase` — transform values to camelCase
- `snake_case` — transform values to snake_case
- `kebab-case` — transform values to kebab-case
- `SCREAMING_SNAKE_CASE` — transform values to SCREAMING_SNAKE_CASE

**When to use**:

Use `x-enum-case: preserve` **only** when the enum represents externally-defined standard codes where the exact casing is part of the specification:
- ISO 4217 currency codes (e.g., `CAD`, `USD`, `EUR`)
- ISO 3166-1 alpha-2 country codes (e.g., `CA`, `US`, `FR`)
- ISO 3166-2 subdivision/region codes (e.g., `US-CA`, `CA-QC`)
- BCP 47 language codes (e.g., `en`, `fr`, `en-CA`)
- IANA timezone identifiers (e.g., `America/New_York`)
- Other industry-standard identifiers where casing is normative

Do **not** use `x-enum-case` for regular domain enums — define values in camelCase, which the generator then preserves as written.

Measured on the `0.15.0` candidate with `x-enum-case: SCREAMING_SNAKE_CASE` on an enum of `draft` / `placedOrder`: the wire values become `DRAFT` / `PLACED_ORDER` in C# (`[EnumMember(Value = …)]`), Python, Dart (`@JsonValue`) and TypeScript, while each language keeps its own member-name convention (C# and TypeScript `PlacedOrder`, Python `PLACED_ORDER`, Dart `placedOrder`). The key re-cases what goes on the wire, so changing it on a live enum is a contract change.

**Example**:
```yaml
# Currency codes — values must be preserved exactly (ISO 4217)
CurrencyCode:
  type: string
  x-enum-case: preserve
  enum:
    - USD
    - EUR
    - GBP
    - JPY

# Region codes — values must be preserved exactly (ISO 3166-2)
RegionCode:
  type: string
  x-enum-case: preserve
  enum:
    - US-CA
    - US-NY
    - CA-ON
    - CA-QC

# Regular domain enum — no x-enum-case needed, values are emitted as written
OrderStatus:
  type: string
  enum:
    - placed
    - submitted
    - fulfilled
    - cancelled
```

### 1.4.1 x-extensible — decode an unknown value instead of throwing (generator `0.15.0`)

**Purpose**: Lets a generated client survive an enum value the server added after the client was built. A marked enum decodes a wire value it does not recognise to a generated `unknown` member instead of failing the whole payload (`clabonte/generator#1865`).

**Scope**: An enum schema (`type: string` + `enum:`). **Opt-in**: an enum without the key generates byte-identical output, and that is the right default for an enum whose value set is a contract — a client that does not know a value should fail loudly.

> **The C# server stops sending an undeclared `unknown` from generator `0.27.0`.** Every generated C# enum keeps `UNKNOWN = 0` as its default, so a row whose value was never set used to answer `"unknown"`, a value the spec does not declare. Generated controllers now carry `[DeclaredEnumResponse]`: a required enum property holding `UNKNOWN` fails the request with `UndeclaredEnumValueException` (a 500 naming the type, property and row id), and an optional one is written as `null`. An enum that is `x-extensible` or declares `unknown` itself passes unchanged. Event bodies and JSON columns still carry `UNKNOWN`.

**Schema**:
```yaml
x-extensible: true   # boolean; absent or false means "an unknown value is an error"
```

**Example**:
```yaml
# A value set the server is expected to grow: an older client must keep
# decoding the payload around it.
ShipmentCarrier:
  type: string
  x-extensible: true
  enum: [postal, courier, freight]
```

**What each language emits** — measured on the `0.15.0` candidate with `x-extensible: true` on `hello-orders`' `OrderStatus`:

| Language | Marked enum | Unmarked enum |
|---|---|---|
| C# | `[ExtensibleEnum]` on the enum; `EnumMemberJsonConverter<T>` returns `UNKNOWN` for an unrecognised value | `UNKNOWN = 0` exists here too, but the JSON converter throws on an unrecognised value |
| Python | `UNKNOWN = "unknown"` plus a `_missing_` that returns `UNKNOWN` for an unrecognised **string**; a non-string still raises `ValueError` | `UNKNOWN` is a member, but there is no `_missing_`, so `OrderStatus("bogus")` raises |
| Dart | an `unknown` member (`@JsonValue('unknown')`, in `wireNames`); `fromWire` falls back to it; every DTO field typed by the enum carries `@JsonKey(unknownEnumValue: …unknown)` | no `unknown` member |
| TypeScript | the type widens to `X \| (string & {})`; there is **no** `unknown` constant, the runtime object is unchanged | the literal union only |

**What it does not do.**

- **Persistence decodes, and writes the sentinel back.** From generator `0.16.0` the C# column converters (`EnumValueConverter`, `EnumListValueConverter`) store the `[EnumMember]` wire value. On read they try the wire value first, then the member name case-insensitively, so rows written by `0.15.0` and earlier, which stored the C# member name, still load. Anything else falls back to the JSON converter, which returns `UNKNOWN` on a marked enum and throws on an unmarked one. A row read as `UNKNOWN` and saved back writes `"unknown"` into the column. A renamed stored value is still a data migration.
- **C# enum columns change stored form at `0.16.0` (breaking for stored data, `clabonte/generator#2584`).** Every enum column whose wire value differs from its member name, even by letter case alone, now gets new rows in the wire form beside legacy rows in the member form. With the kit's lower-case wire values, `CustomerStatus.Active` is now stored as `active` next to legacy `Active` rows. On SQL Server's default case-insensitive collation, filters still match a case-only difference, but not a difference beyond case (`_10to20` vs `10to20`). On a case-sensitive collation or PostgreSQL, filters, unique indexes and `GROUP BY` all treat the two forms as different values. Before relying on them, run a one-off `UPDATE` per enum column and member that rewrites the member name to the wire value.
- **`unknown` is decode-only.** The original string is not kept, and sending `unknown` back to the server is undefined. A client must not echo it.
- **A spec member literally named `unknown` folds into the sentinel** rather than producing a second one. Test support (fixtures, builders, fakes) never seeds the sentinel.
- **A Dart `switch` over a marked enum gains an arm, and a TypeScript `Record<X, …>` over it widens.** Marking an existing enum is a source change for every consumer that does either.

**Validation** — both ERROR, measured on the `0.15.0` candidate:

| Code | Fires when |
|---|---|
| `EXTENSIBLE_ON_NON_ENUM` | the key is on a schema that declares no `enum:` list |
| `EXTENSIBLE_NOT_BOOLEAN` | the value is not a YAML/JSON boolean (`"yes"`, `1`) |

`x-extensible: false` is accepted and means the same as omitting the key. Generator `0.14.0` ignores the key entirely, so a spec that sets it validates there too and gets no `unknown` member. **No kit Spectral rule**: both mistakes are refused by `validate`, and an author reaches for this key deliberately, one enum at a time.

### 1.5 x-classification

**Purpose**: Marks an entity property as carrying data of a particular sensitivity class. Drives downstream policy: encryption-at-rest, snapshot inclusion review (PII acknowledgement), audit logging, and AI access shaping.

**Scope**: Applied to a property schema inside an entity (`x-entity`) main resource. May appear on any scalar property; not used on relationship properties.

**Optional**: **Conditionally.** Unclassified is the default for an ordinary property — but on a property the validator reads as PII, `x-classification` is **required**, and omitting it is an ERROR (`PII_FIELD_MISSING_CLASSIFICATION`) that fails generation. See "Where it is required" below before treating this key as opt-in.

**Where it is required**

`PiiClassificationValidationRule` errors on any property of an **entity** schema that matches either trigger and carries no `x-classification`:

| trigger | matches |
|---|---|
| string `format` | `email`, `tel` |
| property name (case-insensitive, **exact match**) | `firstName`, `lastName`, `fullName`, `middleName`, `preferredName`, `emailPrimary`, `emailSecondary`, `phonePrimary`, `phoneSecondary`, `linkedInUrl`, `personalUrl`, `addressLine1`, `addressLine2`, `dateOfBirth`, `birthDate`, `dob`, `sin`, `ssn`, `ipAddress` |

Two things about that list are deliberate and worth knowing before you argue with it:

- **It is exact-match, not substring.** An `emails` array on an `Inbox` schema does not trigger it. The narrowness is the point — a substring heuristic flags collections and unrelated fields, and a rule that fires on those gets switched off.
- **The check is presence, not correctness.** Any non-empty classification satisfies it, including `[exposed]`, but not `[untrusted]` alone from generator `0.24.0`. Choosing the *right* member is your judgement; the validator only refuses silence. (`[exposed]` on a `dateOfBirth` therefore passes — see `compatibility.md` §26.)

**Derivatives are exempt.** The rule runs on `x-entity` schemas only; `New*` / `Update*` / `Basic*` project the same fields and would double-flag every PII property.

**Schema**:
```yaml
x-classification:
  - pii          # personally identifying — name, email, phone, address, government IDs
  - sensitive    # business-confidential — financial details, internal evaluations, disciplinary records
  - encrypted    # MUST be encrypted at rest (also implies sensitive)
  - exposed      # secret-shaped name, human-reviewed, safe to expose (grants no access)
```

**Allowed values** (closed set):

| Value | Meaning | Implications |
|-------|---------|--------------|
| `pii` | Personally identifying information | Snapshot inclusion requires `x-snapshot-pii-acknowledged` justification (see §11.2). AI read access requires explicit listing in `aiAccess.readableProperties`. |
| `sensitive` | Business-confidential data | Same snapshot/AI-access rules as `pii`. Triggers heightened audit logging on read. |
| `confidential` | Business-confidential, not personally identifying | Same snapshot/AI-access rules as `sensitive`. May co-occur with `exposed` when shown to an entitled viewer. |
| `financial` | Monetary amounts, balances, settlement data | Heightened audit logging. May co-occur with `exposed` — a customer seeing their own invoice total is exactly that. |
| `credential` | Secrets that authenticate a principal | Never safe to return. MUST NOT co-occur with `exposed`. Requires `writeOnly` or `x-internal-only` (`PROTECTION_CREDENTIAL_REQUIRES_WRITE_ONLY`, ERROR, still so at generator `0.31.0`; `clabonte/generator#3616`), so it does not fit a **third-party secret the tenant stores in order to read it back**, such as the password for a supplier's website. Classify that one `confidential`, and declare its protection yourself, because `confidential` carries no `law25` floor that forces it: `atRest: encrypted`, a whole-value mask `masking: { first: 0, last: 0 }`, and an `unmask` rule naming who may read it. |
| `cardholder` | Cardholder data (PAN and equivalents) | Never safe to return. MUST NOT co-occur with `exposed`. |
| `sad` | PCI Sensitive Authentication Data (CVV, track, PIN block) | Never safe to return, and MUST NOT be retained after authorisation. MUST NOT co-occur with `exposed`. |
| `untrusted` | **From generator `0.24.0`.** Authored outside the tenant's authenticated principals, such as free text a customer typed | **Mark a field when ANY ingestion path can fill it with text written outside the tenant's signed-in users**: an inbound email's subject, an uploaded file's name. Text your own staff type does not qualify, even free text. Most entities have a `notes` field, so that reading would make every write tool confirm, and a gate that always fires gets switched off. States provenance, nothing about protection. It does not satisfy `PII_FIELD_MISSING_CLASSIFICATION`: an `email` classified only `[untrusted]` is still reported, so write `[pii, untrusted]`. `PROTECTION_ATREST_REQUIRED` still applies, so declare `x-protection.atRest` beside it. It triggers no snapshot acknowledgement and no retention requirement on its own (`[pii, untrusted]` still does). Inherited by a derived DTO like any token, and also accepted at `x-entity.valueObjects.<p>.classification`. |
| ~~`encrypted`~~ | **RETIRED — generator 0.7.0.** | Rejected with `INVALID_EXTENSION_VALUE` at both the property level and the `x-value-object.classification` usage site. Declare `x-protection: {atRest: encrypted}` on the property instead; that is the axis the generator reads, and it is REQUIRED on every classified property regardless. The closed set is now the eight values above. |
| `exposed` | Secret-shaped name, human-reviewed, safe to expose | Escape hatch for the `SENSITIVE_FIELD_IN_RESPONSE` validator (see below). Asserts a reviewer confirmed the field is safe on a response despite a secret-shaped name. **Grants no access** on its own; carries no encryption/masking obligation. Contradictory with `sensitive` and `confidential`, and with an `x-protection.atRest` of `encrypted` or `hashed` — MUST NOT co-occur with any of them (`PROTECTION_EXPOSED_MUTEX`). May co-occur with `pii`, `financial` or `cardholder`, which the generator accepts. Requires a `description` justifying why exposure is safe. |

**Multiple classifications** are allowed (e.g., `[pii, financial]` for a settlement reference). The generator unions the implications. A tax ID, which this example used to show as `[pii, encrypted]`, is now `[pii]` plus `x-protection: {atRest: encrypted}` — the class says what the data *is*, the protection axis says how it is *handled*.

**Relationship with `x-protection.atRest`**: `x-protection.atRest` is the **only** declaration the generator reads for the at-rest decision. Nothing is derived from `x-classification`. `x-entity.encryptedProperties`, which used to hold this role, was retired outright in generator 0.7.0 — an entity still declaring it fails with `ENTITY_INVALID_CONFIG` naming the replacement.

> **⚠ Corrected 2026-08-21 (authoring #76).** This paragraph previously said the
> `encryptedProperties` set is "computed automatically by the generator" when a field
> carries `x-classification: [encrypted]`, and told authors to prefer the per-field form
> on new entities. **That behaviour does not exist**, and the advice failed in the
> permissive direction: a field classified `encrypted` but absent from the array was
> never excluded from the implicit AI read surface, so an author who followed this
> handbook granted AI read access to a field they believed was protected.
>
> Verified two ways against the pinned `0.5.8` jar. A consumer's runtime probe added
> `x-classification: [encrypted]` to a property outside the array and re-ran: the
> `AI_ACCESS_ENCRYPTED_EXCLUDED` finding count did not move. Statically, **no class in
> the jar references both `encryptedProperties` and `x-classification`** —
> `AiAccessValidationRule` reads the array, `PiiClassificationValidationRule` reads the
> classification, and the two never meet.

> **⚠ Superseded 2026-08-25 (generator 0.7.0).** The paragraph above records how
> this worked up to generator 0.6.0 and is kept because the permissive failure it
> describes is worth remembering, not because it is current. **Both declarations it
> names are gone.**

**As of generator 0.7.0 there is one axis, and it is `x-protection.atRest`.** To exclude a field from the implicit AI read surface, to have it carried into the data-protection audit, or to record an at-rest decision at all, declare `x-protection: {atRest: encrypted}` on the property. Earlier revisions of this sentence also promised "encryption converters emitted"; see *"What `atRest: encrypted` emits, measured"* below for what the pinned generator actually produces, which is not that. `x-entity.encryptedProperties` is retired outright — an entity still declaring it fails with `ENTITY_INVALID_CONFIG` naming the replacement — and `x-classification: [encrypted]` is rejected with `INVALID_EXTENSION_VALUE`.

The migration is mechanical and both halves land in the same release, which is what makes it safe: 0.7.0 also taught `SENSITIVE_FIELD_IN_RESPONSE` to accept `atRest: encrypted` as a satisfier, so a `portalPassword`-shaped property does not start failing as you move it. `specfuse-classification-encrypted-superseded` is now an **error** carrying the replacement text. See `compatibility.md`.

**Example**:

```yaml
Customer:
  type: object
  x-entity:
    type: aggregate
  properties:
    id:
      type: string
      format: uuid
    unavailableProperties:            # required once anything here is encrypted (rule 15)
      type: array
      readOnly: true
      items: { type: string }
    email:
      type: string
      format: email
      x-classification: [pii]
      x-protection:
        atRest: none
        rationale: The application must read it in plaintext to send notifications.
    taxId:
      type: string
      maxLength: 11
      writeOnly: true
      x-classification: [pii]          # what it is
      x-protection: { atRest: encrypted }   # how it is handled — not [pii, encrypted]
    creditScore:
      type: number
      x-classification: [sensitive]
      x-protection:
        atRest: none
        rationale: Recomputed from the bureau on every read; a `number` is outside the encryptable set anyway.
    avatarHash:
      type: string
      description: Content-address of the public avatar image; not a credential. Safe on responses despite the secret-shaped name.
      x-classification: [exposed]   # override SENSITIVE_FIELD_IN_RESPONSE — reviewed, public
      x-protection:                 # required by rule 9, and by rule 16 for any *Hash name
        atRest: none
        rationale: A public content address; nothing to protect.
    avatarUrl:
      type: string
      # no classification — unclassified
```

### The two axes (generator 0.6.0)

`x-classification` says **what the data is**. `x-protection` says **how it is handled**. They are independent, and from generator `0.6.0` the second is mandatory wherever the first appears.

```yaml
email:
  type: string
  format: email
  x-classification: [pii]          # what it is
  x-protection:                     # how it is handled
    atRest: none
    rationale: The application must read it in plaintext to send notifications.
    reviewedOn: '2026-08-21'
    reviewedBy: platform team
```

**`x-protection` sub-keys.** The guard is closed (`additionalProperties: false`); an unknown key is `UNKNOWN_PROTECTION_SUBKEY`.

| Key | Type | Notes |
|---|---|---|
| `atRest` | `none` \| `encrypted` \| `hashed` \| `never_persist` (or `never-persist`) | **Required on every classified property.** Either separator works — the generator normalises them to one value, and `specfuse-generator extensions` prints the hyphen form. `neverPersist` (camelCase) is not accepted: the normalisation collapses separators, not case boundaries. |
| `mode` | `randomized` \| `deterministic` | `deterministic` parses and is then refused: `PROTECTION_MODE_UNSUPPORTED` ("declared but unsupported in v1"). Only `randomized` is implemented. |
| `blindIndex` | `{ equality, prefix, normalization[], scope }` | `scope` is `tenant` \| `global`. How an encrypted value stays searchable. |
| `masking` | `{ first, last }` on a plain string, or `{ reveal: [...] }` on a `format: date` string (generator `0.19.0`) | `first` / `last`: how many leading and trailing characters survive masking. `reveal`: which of `year`, `month`, `day` stay visible on a date. **Applied on the wire from generator `0.14.0`** by a C# API group registering `apiMapper`; an `atRest: encrypted` string or date declaring none gets a default. Any other target is `MASKING_NON_STRING` (ERROR). See "Masking on the wire, and `x-unmask`" and "Masking a date" below. |
| `unmask` | `{ roles, holder }` (generator `0.20.0`) | **Who may read this masked field in the clear** when an operation's `x-unmask` parameter asks for it. `roles`: a role name or a list; any caller holding one, **on the row's own tenant**, is granted. `holder: { property, caller }`: the caller whose `caller.userId` (or `caller.<name>`, the same sources as `x-populate-from`) equals the row's `property` is granted. The two are OR-ed. No other key is accepted, `scopes` included. Only on a masked field (`UNMASK_WITHOUT_MASKING`). See "`x-protection.unmask` — who may unmask" below. |
| `unbounded` | boolean | **The property has no `maxLength`, and that is deliberate.** It asserts that the value's length is genuinely unbounded, so no bounded ciphertext column can be sized for it and the storage falls back to the target's large-object form. Treat it as a review signal rather than a storage switch: at generator `0.12.0` its only consumer is the data-protection audit's protection matrix (`Project_File.md` §11.5, section 2), where `unbounded: true` on an encrypted property is the row an assessor is meant to question. Wherever the value does have a real bound, declare `maxLength` instead — and note that **a `pattern` is not a bound**: `pattern: '^[0-9]{5}$'` pins the length exactly and still leaves the property unbounded as far as any sizing is concerned. |
| `rationale` | string | **Required when `atRest: none`.** |
| `reviewedOn` / `reviewedBy` | date / string | Who signed the decision off, and when. From generator 0.9.0 a `reviewedOn` older than **18 months** is reported as a stale review in the data-protection audit — a finding, never a build failure. |

**Two places an author standing here needs to know about.** `x-protection` is also declarable at a **value-object usage site**, in a scalar and a per-member form — §2.1. And the floors these declarations are measured against are not built in: they come from the project file's `encryption.profiles`, and **a project that declares no profiles has no floors at all** — `Project_File.md` §15.

> **These declarations have a deliverable, from generator 0.9.0.** The
> `dataProtectionAudit` markdown artifact (`Project_File.md` §11.5) renders
> `x-classification` and `x-protection` into `DATA_PROTECTION_AUDIT.md` and a
> JSON companion: inventory, protection matrix, exceptions register, key
> management, egress map, and erasure capability. It is the reason `rationale`,
> `reviewedBy` and `reviewedOn` are worth filling in properly rather than
> minimally — they are columns an assessor reads, and the document is diffable,
> so `git blame` answers *"when did this field start being encrypted, and who
> approved it"*.
>
> It is **not emitted unless registered** in a group's `artifacts[]`, and
> nothing warns you at generation time. Register it, or the evidence quietly
> does not exist.

#### Masking on the wire, and `x-unmask` (generator `0.14.0`)

**Through `0.13.0`, `masking` reached the data-protection audit and nothing else; no generated response was masked.** From `0.14.0` it is a wire contract, and it arrives without an opt-in: any C# API group that registers `apiMapper` masks on its next regeneration.

**What is masked.** A property is masked when it is a plain string (`type: string` with no `format: date` / `date-time` / `time`, not a value object) and either:

- declares `x-protection.masking: { first, last }`, whatever its `atRest`; or
- declares `atRest: encrypted` and no `masking` — it gets the **default**, the last four characters.

From generator `0.19.0` a `type: string, format: date` is masked too, through `reveal` or, when it is `atRest: encrypted` and declares no `masking`, as `reveal: []`. See "Masking a date" below. `date-time` and `time` stay unmaskable.

A `writeOnly` property is never returned, so it is never masked.

**Where.** Every response the generated C# controller builds through the mapper: single-resource GET, list, create / update / delete returning a body, a parent DTO embedding a masked child, and an action routed through an application service (its controller masks what the service returns). Measured on a generated fixture: each mapper gains a `{Entity}To{Entity}Response` that applies the mask, and every controller response goes through it.

**The mask.** One implementation, the generated `FieldMask`: `value[0..first] + "****" + value[len-last..]`. The fill is a fixed four asterisks, so it does not encode the length. The revealed total is clamped to at most `min(4, floor(len / 2))`, taken from `first` before `last`, so a short value cannot be shown in full. `null` stays `null` and `""` stays `""`. Measured against the generated `FieldMask`:

| declared | value | on the wire |
|---|---|---|
| none (`atRest: encrypted`) | `123456789` | `****6789` |
| none (`atRest: encrypted`) | `12345` | `****45` |
| `{ first: 2, last: 2 }` | `123456789` | `12****89` |
| `{ first: 2, last: 2 }` | `12345` | `****45` |
| `{ first: 0, last: 0 }` | any non-empty value | `****` |

**A whole-value mask is `{ first: 0, last: 0 }`.** Use it for anything password-like, which the default would show the last four characters of. Its masked form is the constant `****`, so an echo is detectable exactly. **From generator `0.28.0` the generated C# server keeps the stored value when a PUT or PATCH body carries `****`** for such a field: the replace, the entity's `Update(...)` and the service's PATCH all compare with the fill (`DateMask.StringFill`), the way a masked date's echo is kept, and a caller granted the field through `unmask` still writes what it sends (`clabonte/generator#3617`). Measured on `0.28.0`: the generated `Update(...)` reads `dto.X != DateMask.StringFill`. Consequence: `****` itself cannot be stored through the field. Through `0.27.0` the echo was stored; the workaround was `pattern: '^(?!\*{4}$).*$'` on the write DTOs, which answers `400` instead. That pattern can be dropped once every server writing the field is generated at `0.28.0`. A partial mask such as `****6789` still has no echo detection.

**Who masks.** Only the generated **C#** API. Dart and TypeScript clients mask nothing — the server decides, and a client receives what it was sent. Measured: no Dart, TypeScript or Python template at `0.14.0` references the mask.

**What breaks.** A client that read such a field verbatim now reads `****` and a suffix. A client that writes a read value back into a PUT body stores the mask unless something stops it — `API_Handbook.md` §1.4.1 covers what the generated replace keeps and the `pattern` that rejects an echo.

**Diagnostics:**

| code | severity | fires on |
|---|---|---|
| `MASKING_NON_STRING` | **ERROR** | `first` / `last` on a non-string, a value object, or a `date` / `date-time` / `time` string (a character window over a date is not a date); `reveal` on anything but a `type: string, format: date` |
| `MASKING_REVEAL_SHAPE` | **ERROR** | `reveal` naming all three parts (it masks nothing), or `reveal` beside `first` / `last` (generator `0.19.0`) |
| `PROTECTION_HASHED_MASKING_MUTEX` | **ERROR** | any `masking` beside `atRest: hashed` (generator `0.19.0`) |
| `MASKING_DEFAULT_NOT_APPLICABLE` | INFO (printed as `SUGGESTION`) | an `atRest: encrypted` target that is neither a plain string nor a `format: date` and declares no `masking` — the default cannot reach it, so it is **not masked** on the wire. From `0.19.0` it no longer fires for an encrypted date. |

All three ERRORs read one property, so the kit mirrors them at lint time: `specfuse-xprotection-masking-target` and the `reveal` shape in `specfuse-xprotection-shape`.

##### Masking a date: `reveal` (generator `0.19.0`)

A date masked by a character window (`1990****`) is not a valid date, and every typed client fails to parse it. `reveal` keeps the response a valid `format: date` instead: it names the parts that stay visible, and each hidden part is returned as a fixed fill: year `0004`, month `01`, day `01`.

```yaml
dateOfBirth:
  type: string
  format: date
  nullable: true                 # see the write-back limit below
  x-classification: [pii]
  x-protection:
    atRest: encrypted
    masking:
      reveal: [year]             # subset of [year, month, day]; [] hides all three
```

| declared | stored | on the wire |
|---|---|---|
| `reveal: [year]` | `1990-03-20` | `1990-01-01` |
| `reveal: [year, month]` | `1990-03-20` | `1990-03-01` |
| `reveal: [month, day]` | `1992-02-29` | `0004-02-29` |
| `reveal: []`, or `atRest: encrypted` with no `masking` | `1990-03-20` | `0004-01-01` |
| any | `null` | `null` |

- **A stored `null` reads back as `null`**, never as `0004-01-01`. `0004-01-01` means "hidden", never "no date recorded".
- **Why `0004`.** It is the first leap year of the proleptic Gregorian calendar, so `reveal: [month, day]` on 29 February is still a real date. Year `0001` would give `0001-02-29`, which C# `DateOnly` rejects, Dart rolls over to 1 March, and JavaScript reads as `Invalid Date`. `0004` is also distinct from C#'s `default(DateOnly)`, `0001-01-01`.
- **JavaScript two-digit years.** `new Date(4, 1, 29)` and `Date.UTC(4, 1, 29)` map years 0–99 to 1900–1999, which gives 1904. Build a fill or a test vector from the ISO string, or with `setUTCFullYear(4)`.
- **Day `01`, not end of month.** A client-side minimum-age check on a masked date can be wrong by up to 30 days, while a maximum-age check stays safe. Decide age server-side, or unmask.
- **The default changed at `0.19.0`.** An `atRest: encrypted` `format: date` that declares no `masking` used to be returned in full (`MASKING_DEFAULT_NOT_APPLICABLE`). It now leaves the API as `0004-01-01` until it declares a `reveal`. A client that displayed it is affected on its next regeneration.
- **Write-back.** A PUT or PATCH that sends back exactly the masked form keeps the stored date. With the whole-value string mask (`****`, from `0.28.0`), this is one of the two exceptions to "the server does not detect an echoed mask". A genuine change to exactly the masked form is therefore ignored, so a `reveal` date should be `nullable: true` (`API_Handbook.md` §1.4.1).
- `x-unmask` accepts a masked date like a masked string. The data-protection audit reports the revealed parts (`reveals year, month`, `reveals nothing (default)`), and its JSON gains `masking.kind: "date"`. A reader of `data-protection-audit.json` that takes `masking.first` / `masking.last` must branch on `kind`.

##### `maskedProperties` — telling the client which fields are masked (generator `0.19.0`)

A masked date looks like a real one, and Dart and TypeScript clients mask nothing (they see only what they are sent). `maskedProperties` tells them which fields of **this response object** are masked, so a client knows which fields it must leave out of a write.

```yaml
Customer:
  type: object
  x-entity: { domain: customer, type: aggregate }
  properties:
    maskedProperties:            # authored, like unavailableProperties
      type: array
      readOnly: true
      items: { type: string }
```

- The generated C# mapper fills it on every response DTO that declares it, on every exit that masks. It lists the wire name of each field masked in that object: a non-null date or a non-null, non-empty string. It is an empty array when nothing is masked, and a field granted through `?unmask=` drops out.
- It is a body member, not a header, because the generated Dart and TypeScript repositories drop headers when they map a response.
- It is never persisted: the entity marks it `[NotMapped]`.

| code | severity | fires on |
|---|---|---|
| `MASKED_PROPERTIES_NOT_DECLARED` | WARNING | an entity that masks a field (a declared `masking` of either shape, or an encrypted string's or date's default) and declares no `maskedProperties` |
| `MASKED_PROPERTIES_WRONG_SHAPE` | **ERROR** | `maskedProperties` that is not a `readOnly` `string[]` |
| `MASKED_PROPERTIES_NO_MASKED_FIELD` | **ERROR** | `maskedProperties` on an entity that masks nothing |
| `MASKED_PROPERTIES_ON_INPUT_MODEL` | **ERROR** | `maskedProperties` on a `New*` or `Update*` schema |

**Every entity that already encrypts a string draws the WARNING on `0.19.0`.** It is a WARNING so that this does not break those specs. Add the member when you next touch the entity.

##### `x-unmask` — asking for a masked field in the clear

`x-unmask: true` on a **query parameter** of a **single-resource GET** lets a caller ask for named masked fields unmasked. From generator `0.20.0` it may also sit on a **PUT or PATCH** whose success response is not a list, where it means something else: see "`x-unmask` on a PUT or PATCH" below. It is a parameter extension, not an `x-entity` key, so `extensions --format json` does not list it.

```yaml
/customers/{customerId}:
  get:
    parameters:
      - $ref: '#/components/parameters/customerId'
      - name: unmask
        in: query
        required: false
        x-unmask: true
        schema:
          type: array
          items:
            type: string
            enum: [taxId, nickname]   # wire names of masked top-level fields
```

What the generated C# controller does, measured on a generated fixture:

1. **Normalises** the values — each split on commas, trimmed, empties and duplicates dropped. An empty `unmask` is the same as none: every field stays masked.
2. **Refuses an unknown name with `400`** *before* the service call. Names are the wire names in the enum, matched case-sensitively.
3. **Under `authorization.mode: scopes`, checks the entity's `unmask` scope** (generator `0.31.0`): a caller without `<domain>.<Entity>.unmask` gets the `403` of step 4 before the resource is loaded. See "The `unmask` scope" below. Then it loads the resource and asks who may see which field: a host-registered `IFieldUnmaskDecision` if there is one, otherwise the decision generated from `x-protection.unmask`. See "Deny by default" below.
4. **If any requested field is denied, the whole request is a `403`** — there is no partial grant. The error's `type` is `unmaskForbidden` when the spec's `ErrorType` enum declares that value, otherwise the generic forbidden type (`insufficientPrivileges`).
5. On a full grant, records it through **`IUnmaskAuditSink`** with the granted fields, sets **`Cache-Control: no-store`**, and maps the response with only those fields in the clear.

**Deny by default, unless the spec says who may unmask.** The decision is resolved in this order, from generator `0.31.0`:

1. A host-registered `IFieldUnmaskDecision` wins.
2. Otherwise the generated `SpecFieldUnmaskDecision`, which grants what the `x-protection.unmask` declarations say. A field whose property declares no rule is denied to everyone.

**Both types exist only in a project where some property declares `x-protection.unmask`.** Measured at `0.31.0`: an API whose GET declares `x-unmask` over a field with no rule generates neither type, and its controller refuses every unmask request.

> **`IFieldUnmaskPolicy` and `DenyAllFieldUnmaskPolicy` are removed in generator `0.31.0` (breaking).** Through `0.30.0` a host-registered `IFieldUnmaskPolicy` won over both decisions, and deny-all was the last resort. To migrate:
>
> 1. **Declare `x-protection.unmask` on each field the policy granted**, if the spec does not already. Without at least one declaration there is no `IFieldUnmaskDecision` to implement. When `roles` / `holder` can say what the policy said, stop here and delete the policy.
> 2. Otherwise move the logic into an `IFieldUnmaskDecision`: `Decide(CallerContext, object entity, IReadOnlyCollection<string> fields)` returns the granted wire names. It is synchronous and takes the domain `CallerContext`, not a `ClaimsPrincipal`.
> 3. Move the body of `RecordUnmaskAsync` into an `IUnmaskAuditSink`.
>
> A host decision also answers writes, which the policy never did.

A read grant, whoever decided it, is audited through the generated `IUnmaskAuditSink`; its default, `LoggingUnmaskAuditSink`, writes one log line naming the caller, the entity and the field names, never a value. Register your own sink to write a real audit trail. The parameter never reaches a service signature, and a create, update or list response never unmasks.

**Generated with every `apiMapper` group, `x-unmask` or not:** `FieldMask` (in `{apiPackage}.Mappers`). A hand-written type of that name collides. Dart and TypeScript clients send the values comma-separated and omit the key when empty; TypeScript types it as a literal union of the enum.

**Diagnostics** (category *Privacy / Law 25*):

| code | severity | fires on |
|---|---|---|
| `UNMASK_PARAMETER_ON_LIST` | **ERROR** | `x-unmask` on a POST, a DELETE or another verb, on a GET whose response is a bare `type: array` or, from generator `0.15.0`, a `{Resource}List` wrapper, or on a PUT/PATCH whose success response is a list. Through `0.19.0` it fired on **every** non-GET, PUT and PATCH included. |
| `UNMASK_VALUE_NOT_MASKED` | **ERROR** | an enum value that is not a **top-level** masked field of the response entity — a field masked only inside a nested DTO counts as not masked. From generator `0.31.0` a masked value-object member is named by its dotted path, `bankingInfo.accountNumber` (§2.1) |
| `UNMASK_FORBIDDEN_TYPE_NOT_DECLARED` | WARNING | the spec declares `x-unmask`, its `Error.type` is typed by an `ErrorType` enum, and that enum lacks `unmaskForbidden` |
| `UNMASK_UNDECLARED` | INFO (printed as `SUGGESTION`) | a single-resource GET returns masked fields and declares no `x-unmask` — legitimate when the fields must never be revealed there |

The parameter is exempt from `OPERATION_NON_SEARCHABLE_QUERY_PARAM`.

> **On a list GET returning `{Resource}List`, `0.14.0` reports the wrong code.** `x-unmask` on `GET /tenants/{tenantId}/customers` returning `CustomerList` is not `UNMASK_PARAMETER_ON_LIST` but `UNMASK_VALUE_NOT_MASKED` for every enum value (*"masked: []"*), because the validator sees the response with its `$ref` already resolved and cannot recognise the paginated wrapper. From generator `0.15.0` it is `UNMASK_PARAMETER_ON_LIST` (`clabonte/generator#2370`), measured on a build of generator main. Either way the spec is refused, and the fix is the same — move the parameter to the single-resource GET. See `compatibility.md` §42.

##### `x-protection.unmask` — who may unmask (generator `0.20.0`)

`x-unmask` lets a caller **ask**. `x-protection.unmask`, on the masked property,
says **who is granted**. Without it, a field listed in an `x-unmask` enum is
denied to everyone, which is easy to ship by accident: the generated tests check
the masked default, the `400` and the `403`, and deny-all satisfies all three.

```yaml
Employee:
  type: object
  x-entity: { domain: staff, type: aggregate, concurrency: optimistic }
  properties:                       # createdAt, unavailableProperties, maskedProperties… omitted
    id: { type: string, format: uuid }
    dateOfBirth:
      type: string
      format: date
      x-classification: [pii]
      x-protection:
        atRest: encrypted
        masking: { reveal: [year] }
        unmask:
          roles: [Admin]                                 # any of these roles, on this row's tenant
          holder: { property: id, caller: caller.userId } # or the employee themselves
```

- **`roles`** grants a caller holding a listed role **on the row's own tenant**.
  A role declared `superuser: true` in `info.x-roles` (§3.1) grants whenever the caller claims it. Any
  other role grants only when the generated controller verified it against the
  request's own resource, through `RoleAuthorizationHandler.VerifyRolesAsync`
  and your `ITenantResourceCheck`. A role held at another tenant grants nothing.
  A caller with no such verification (a worker, a non-HTTP caller, a group with
  no `ITenantResourceCheck`) is denied every non-superuser role rule.
- **`holder`** grants the caller whose identity equals the row's `property`.
  `caller` is `caller.userId`, or `caller.<name>` resolved through
  `ICallerFieldResolver`, the same sources as `x-populate-from` (§1.11).
  `property` must be a uuid or plain-string property of the same schema. A NULL
  holder value denies. A holder rule still grants when there is no tenant
  verification.
- The two are **OR-ed**. `unmask: {}` declares a rule that grants nobody.
- `scopes` is **not** accepted; it is `UNKNOWN_PROTECTION_SUBKEY`. The scope that
  goes with a rule is implicit and per entity: see "The `unmask` scope" below.

##### The `unmask` scope (generator `0.31.0`)

Every entity that carries a masked field has the implicit scope
`<domain>.<Entity>.unmask`. Nothing declares it: masking a field creates it, and
an entity with no masked field has none. It is **AND-ed** with the field's
`unmask` rule and never replaces it. The scope answers whether this caller may
reveal anything on the entity; `roles` / `holder` still answer which field, on
which row. So a `holder` caller needs the grant too.

```yaml
info:
  x-roles:
    HrManager: { grants: [staff.Employee.read, staff.Employee.unmask] }
    Employee:  { grants: [staff.Employee.unmask] }    # unmask covers read
```

**Grant it in the mapping form of `info.x-roles`** (§3.1), as
`<domain>.<Entity>.unmask` or `<domain>.unmask`. `all` does not cover it, on
purpose: a role holding `staff.all` stops revealing until someone grants
`unmask`. Only `"*"` covers it. `unmask` itself covers `read` (§3.2), so granting
it to a role that could not read the entity gives it that read.

**When it is checked.** Only when `?unmask=` names at least one field; a request
without it needs `read` alone. A PUT or PATCH with `?unmask=` needs `write` **and**
`unmask`. A missing scope answers the same `403` a denied field does.

| `authorization.mode` (`Project_File.md` §16) | At run time |
|---|---|
| `roles` (default) | No check. The missing grant is only a WARNING from `validate` |
| `scopes` with `shadow: true` | Refuses nothing. A read on which the scope and the rule disagree adds one to the counter `authorization.unmask_divergence` and logs `Unmask divergence for operation …` |
| `scopes` | `403` without the grant |

`authorization.unmask_divergence` is separate from `authorization.divergence`, so
a scope cut-over that watches the second is not held up by missing `unmask`
grants. Read both before you turn `shadow` off.

| code | severity | fires on |
|---|---|---|
| `UNMASK_ROLE_LACKS_SCOPE_GRANT` | WARNING; **ERROR** under `scopes` without `shadow` | a role in `unmask.roles` whose grants do not cover the scope, or a `holder` rule when neither a role reaching the field (the `x-roles` of the operations whose `x-unmask` lists it) nor an implicit role covers it |
| `OPERATION_SCOPE_UNMASK_DECLARED` | **ERROR** | an operation's `x-scopes` names an `unmask` scope |

`UNMASK_ROLE_LACKS_SCOPE_GRANT` is silent when `info.x-roles` is a plain list,
which grants nothing. Measured at `0.31.0` on a `hello-orders` copy with a masked
`Customer.email`: no grant gives the WARNING in `roles` mode and with `shadow`,
and the ERROR in `scopes`; `customer.Customer.unmask` or `customer.unmask` clears it.

> **Pin before you grant.** On a jar older than `0.31.0` an `unmask` grant is
> `ROLE_GRANT_INVALID` (ERROR), so `validate` fails. Measured on `0.30.0`.

**A masked field in no `x-unmask` enum** cannot be revealed by any request, and
no diagnostic says so: `UNMASK_RULE_UNDECLARED` only judges fields an enum lists.
Whether that is by design or an omission shows only in the data-protection
audit, which from `0.20.0` reports each masked field's rule (`roles`, `holder`,
or `denied`).

**What the C# Domain group gains** when any property declares a rule:
`IFieldUnmaskDecision`, `SpecFieldUnmaskDecision`, `IUnmaskAuditSink` and
`LoggingUnmaskAuditSink`, in `Models/` beside `CallerContext`. A spec that
declares no rule generates exactly what it did before. The generated functional
tests gain a grant case (a listed role reads the clear value) and a deny case
for a role the operation admits but the rule omits. A holder-only rule gets no
generated grant case.

| code | severity | fires on |
|---|---|---|
| `UNMASK_RULE_UNDECLARED` | WARNING | a field an `x-unmask` enum lists whose property declares no `unmask`: nobody can reveal it. Legitimate when it must never be revealed; then remove it from the enum. |
| `UNMASK_ROLE_UNREACHABLE` | WARNING | a role in `unmask.roles` that is in none of the `x-roles` of the operations listing the field, that is missing from `info.x-roles` when that registry exists, or whose field no `x-unmask` enum lists. An operation with no `x-roles` admits any role and is not judged. |
| `UNMASK_HOLDER_INVALID` | **ERROR** | `holder` missing `property` or `caller`, a `property` that is not a uuid or plain-string property of the schema, a `caller` that is not `caller.userId` / `caller.<identifier>`, or a `caller.<name>` already typed the other way by an `x-populate-from` |
| `UNMASK_WITHOUT_MASKING` | **ERROR** | `unmask` on a property that is not masked (a plain string with no mask, a `writeOnly` field, a non-string) |

**Lint checks the shape only.** `specfuse-xprotection-shape` accepts `unmask`
with `roles` (a string or a list) and `holder`, rejects any other key at either
level, and requires `holder` to carry both members with a `caller` of the form
`caller.<identifier>`. Those mirror `UNKNOWN_PROTECTION_SUBKEY` and the shape half
of `UNMASK_HOLDER_INVALID`. Whether the field is masked, whether `holder.property`
exists with the right type, and both WARNINGs need the schema and the operations,
so they are `validate`'s. From generator `0.31.0` `unmask` also works inside a value
object's usage-site `protection`, on a member that declares `masking` (§2.1).

> **Pin before you declare.** A jar older than `0.20.0` does not know `unmask`:
> it reports `UNKNOWN_PROTECTION_SUBKEY` (ERROR), so `validate` fails on every
> property that declares it. At `0.19.0` the rest of the block still parses. Lint
> accepts the key whatever the pin.

##### `x-unmask` on a PUT or PATCH (generator `0.20.0`)

On a write, `?unmask=<field>` means **"the value I send for this field is
real"**, not "return it in the clear". It exists for masked dates: from `0.19.0`
a PUT or PATCH whose body carries exactly the masked rendering of the stored
date keeps the stored date (`API_Handbook.md` §1.4.1), so a caller who
genuinely means that value has to say so.

- The controller normalises the names and answers `400` for an unknown one, as
  on a GET.
- The service loads the row and calls `UnmaskGrant.Require(context, entity)`
  **before anything changes**. If the caller may not unmask a named field, the
  request is `403` (`unmaskForbidden` when the spec's `ErrorType` declares it),
  whether or not the body carries the field, and nothing is written.
- For a granted masked date, the echo guard is skipped and the value is stored
  as sent. Every other field keeps the guard. The same holds from `0.28.0` for a
  whole-value string mask (`****`). A partial string mask has no echo guard, so
  on such a field the parameter is checked and changes nothing else.
- **The response stays masked**, carries no `Cache-Control: no-store`, and no
  audit record is written: the request discloses nothing.
- **The same decision answers a write**: a host `IFieldUnmaskDecision`, else
  `SpecFieldUnmaskDecision`. Under `authorization.mode: scopes` the caller needs
  the entity's `write` and `unmask` scopes (generator `0.31.0`). With `shadow`, a
  write logs the scope decision and counts nothing.
- **An application operation** (`x-operation: category: coordination`) gets the
  normalisation, the `400` and the request carried on `CallerContext`, but **your
  application service must call `UnmaskGrant.Require` itself**, and then
  `Entity.Update(dto, unmasked)`. The generator writes no `403` for code it does
  not generate, and nothing reports a missing call.

#### `unavailableProperties` — every encrypting entity owes a poisoned-read surface

**New in generator `0.13.0`, and it breaks specs that validated on `0.12.0`.** An entity declaring `x-protection: {atRest: encrypted}` on one of its own properties MUST also expose a `readOnly` string array named `unavailableProperties`, or generation aborts with `UNAVAILABLE_PROPERTIES_NOT_DECLARED` (ERROR).

```yaml
Person:
  type: object
  x-entity:
    domain: people
    type: aggregate
  properties:
    id: { type: string, format: uuid }
    unavailableProperties:            # required once anything here is encrypted
      type: array
      readOnly: true
      items: { type: string }
    taxId:
      type: string
      maxLength: 11
      writeOnly: true
      x-classification: [pii]
      x-protection: { atRest: encrypted, rationale: ..., reviewedOn: ..., reviewedBy: ... }
```

**Why the generator insists.** In the jar's own words: *"A poisoned read must have somewhere to surface which properties it could not decrypt."* A field whose decryption failed has to be distinguishable from a field that legitimately holds nothing — otherwise the only available outcomes are an exception, or an empty value materialised in its place. The second is the dangerous one: an empty value is written back by the save path as fresh, valid ciphertext, and the original is unrecoverable. This member is where that failure surfaces instead.

**Spec-author action on upgrading to the `0.13.0` pin.** Search for `atRest: encrypted` and add the member to every entity that declares it. Kit Spectral mirrors the rule as `specfuse-xprotection-unavailable-properties-required` (error), so lint names the schema before a generate run does.

> **A flattened value object counts too, from generator `0.14.0`.** An entity whose only encrypted target is a value-object usage site stored `flatten` also needs the member (`clabonte/generator#2097`; on `0.13.0` it was asked for nothing). Both `protection` shapes trigger it. Through `0.15.0` the storage had to be declared at the usage site; from `0.16.0` a `flatten` inherited from the value object's `defaultStorage` counts too (`#2566`). A `single_json` usage site does not trigger it. Measured on `0.13.0` through `0.16.0`. The kit's mirror covers the usage site that declares `storage: flatten` itself. It cannot see an inherited default, so `validate` is the check for that case.

#### What `atRest: encrypted` emits, measured against generator `0.13.0`

`0.13.0` is the release where this declaration started producing storage. Through `0.12.0` the C# encryption library was emitted **unconditionally by `infrastructureProject`** and no entity, EF-configuration, repository or converter template read `x-protection` at all: the declaration drove validation, the data-protection audit and the `aiAccess` read surface, and produced no ciphertext column anywhere.

At this pin it drives all of that **plus** the persistence path — a ciphertext column per encrypted property, a `FieldEncryptionSaveChangesInterceptor` on the write side, a `FieldDecryptionMaterializationInterceptor` on the read side, and the runtime contracts a host must satisfy.

**If you adopted `atRest: encrypted` on an earlier pin, this bump gives you columns you have never had, and a schema migration with them.**

**`0.14.0` adds the response side.** An encrypted plain string declaring no `masking` now leaves a generated C# API masked by default (`****` plus the last four characters) — see "Masking on the wire, and `x-unmask`" above.

The runtime obligations that come with it — what to register, which failure absorbs and which rethrows, and why an empty value must never stand in for a failed decrypt — are their own page: **`Field_Encryption_Runtime.md`**.

#### Ciphertext column sizing, and why a `pattern` will not do

An encrypted string's column is sized from its declared `maxLength`:

```
column bytes = maxLength × 4 + 46
```

`× 4` is the UTF-8 worst case per character. `46` is the envelope, exactly — `FieldEnvelope` is `[ver:1][alg:1][keyId:16][nonce:12][ciphertext:n][tag:16]`, and the cipher does not pad, so the ciphertext length equals the plaintext's byte count. `fieldEncryptionConformanceTest` pins the format with known-answer vectors.

Two thresholds follow, both constants in the generator:

| `maxLength` | Column |
|---|---|
| ≤ **1988** | a bounded binary column — `floor((8000 − 46) ÷ 4)` |
| above that, or undeclared | the large-object form (`varbinary(max)`) |

**A `pattern` is not a bound.** This is the rule that costs real columns:

```yaml
transitNumber:
  type: string
  pattern: '^[0-9]{5}$'     # pins the length exactly...
  x-protection: { atRest: encrypted }
```

…and still has no `maxLength`, so it sizes to the large-object form. Declaring `maxLength: 5` alongside the pattern takes the column to 66 bytes — large enough for five four-byte characters and no larger. The redundancy is the point.

**Both paths warn when the bound is missing**, scalar and value-object member alike:

> `encrypted string has no usable bound for its ciphertext column (declared maxLength={}), falling back to varbinary(max). Declare x-protection.unbounded: true to silence this warning, or set maxLength to {} or less.`

The value-object path was silent through `0.12.0` (`clabonte/generator#1993`); it is not any more, so `unbounded: true` now means *"I have read the warning and the large object is deliberate"* rather than being the only way to say anything at all.

#### Which targets can actually be encrypted

`atRest: encrypted` is honoured only where a value has a sound canonical round-trip. The set is closed:

| Encrypted | Refused — warns `PROTECTION_ENCRYPTED_NON_STRING_TARGET`, column stays plaintext |
|---|---|
| `string`, `boolean`, any integer width, `format: uuid`, `format: date`, an enum (from generator `0.16.0`) | `double`, `float` (binary round-trip through a canonical string is not guaranteed), `decimal` (no canonical string form), a bare `format: date-time` (ambiguous between a calendar date and an instant — declare `format: date` if you mean a date), arrays, multi-branch composites |

**An encrypted enum was silently plaintext through `0.15.0`.** The declaration was dropped with no finding (`clabonte/generator#2560`). From `0.16.0` the value is encrypted under its `[EnumMember]` wire value into a `<Name>Ciphertext` column, and the property carries `[Sensitive]`. Adopting the pin needs an EF migration and a backfill for each encrypted enum. The regenerated entity no longer reads the plaintext column, so the backfill must read it directly, before the column is dropped.

**A value object is all-or-nothing.** The rule refuses *"a value object carrying a member in one of those categories"*, so one `decimal` member leaves **every** member of that value object in plaintext, including the sound ones. Worth knowing before adding a price to an encrypted address.

#### Renaming an encrypted property is a data migration, not a rename

This is the one edit that looks ordinary and is not. Renaming a property that declares `atRest: encrypted` makes every value already stored for it permanently unreadable, in one deploy.

The generated cipher binds the property's **own name** into the additional authenticated data of every value it writes. Measured against the pinned jar's `EncryptionContext`, the tuple is:

```
AAD = envelopeVersion + tenantId + entityName + propertyName + entityId
```

Both the write path and the read path derive that AAD from the current model, so the moment the name changes, every stored row authenticates against a string that no longer matches and decryption fails for the whole column at once. Rolling the code back recovers the data only because the old name comes back with it. **The same applies to renaming the entity, and to any migration that rewrites the primary key of a row carrying an encrypted field** — both are AAD segments too.

Do it as a migration instead, in four separately deployable steps:

1. **Add** the new property alongside the old one. Both get their own storage; nothing is removed yet.
2. **Backfill** out of band — read under the old name, write under the new one — in a batched, resumable job. Never in a migration's forward step: a migration that decrypts and re-encrypts every row has no safe failure mode halfway through.
3. **Verify**, then move readers to the new property.
4. **Drop** the old property in a separate, later release.

The gap between steps 3 and 4 is your entire rollback window; collapsing them into one release removes it.

**A flattened value object binds different names, and they are not the ones you would guess.** It is persisted as an owned type in its own right, so the AAD segments come from the *value object*, not from the entity that embeds it:

| AAD segment | Value | **Not** |
|---|---|---|
| entity name | the **value object's** name | the owning entity's |
| property name | the **member's** name | the embed property's name on the entity |
| row identity | the owning row's key, reached through the owned type's key | — |
| tenant | empty, when the owned type carries no tenant foreign key of its own | the owner's tenant id |

Measured against `0.13.0`: the read path takes `EntityType.ClrType.Name`, which for an owned type is the value object's CLR type, and the member's own name for the property segment.

Three consequences, none of which a spec author would predict:

1. **Renaming a shared value object breaks every member's ciphertext at every site that embeds it** — not just the entity you were editing. One rename becomes a multi-entity data migration.
2. **Renaming a single member** breaks that member's column, exactly as renaming a scalar encrypted property does.
3. **Moving a member between value objects is both at once**, since it changes the bound entity name and may change the bound property name.

Run the four steps **per member**.

> **A row with no usable primary key refuses rather than guessing.** `EncryptedRowIdentityException` is raised instead of decrypting under an empty key, and the write path refuses to encrypt under one for the same reason — the row identity is an AAD segment, so a missing key would silently bind ciphertext to the wrong string.

**`atRest: none` is a decision, not a default.** It is the only value that requires a `rationale`, because it is the only one that leaves a classified value in plaintext. An unreviewed escape hatch is how a classified field quietly ends up unprotected; the rationale is what makes it reviewable by the next person.

**Two values carry constraints beyond their own axis**, and the generator reports them separately rather than folding them into the classification rules:

- `credential` must be `writeOnly` — `PROTECTION_CREDENTIAL_REQUIRES_WRITE_ONLY`.
- `sad` (PCI Sensitive Authentication Data) may not be an `x-entity` property at all — `PROTECTION_SAD_MAPPED` — because entity properties are persisted by construction and SAD may not be retained after authorisation. It belongs on a request DTO.

Likewise `atRest: hashed` may not be response-bound (`PROTECTION_HASHED_RESPONSE_BOUND`) and `atRest: never_persist` / `never-persist` may not be mapped to a persisted property (`PROTECTION_NEVER_PERSIST_MAPPED`) — the kit's mirror matches both separators, because a guard that covered only one would report clean on the other.

All four are mirrored kit-side. "Response-bound" sounds like it needs the operation graph and does not: the generator's own test is exactly *"neither `writeOnly` nor `x-internal-only`"*, which is local to the property. "Persisted" is equally local — an `x-entity` property is mapped to a column by construction. Both remedies are modelling changes (mark it write-only, or move it to a request DTO), which is much cheaper to hear while authoring than at generate time.

**Validation rules**

The two sides split cleanly, and the split is the generator's own: `PiiClassificationValidationRule` states that it enforces **presence** only and that "the classification value itself … is a structural concern handled by Spectral". Everything decidable from the property schema alone is therefore a kit rule.

| # | rule | enforced by |
|---|---|---|
| 1 | Values must come from the closed set `[pii, sensitive, confidential, exposed, financial, credential, cardholder, sad]`, as a non-empty array with no duplicates. Widened from four values on 2026-08-21 (authoring #76); `encrypted` left the set with generator 0.7.0 and is rule 8's to reject. | kit — `specfuse-classification-values` (error) |
| 2 | `x-protection.atRest: encrypted` is honoured only on a target with a sound canonical round-trip — see *"Which targets can actually be encrypted"* above. A refused target warns and keeps a plaintext column. | generator — `PROTECTION_ENCRYPTED_NON_STRING_TARGET` (warning) |
| 3 | A snapshot referencing a property whose source entity carries `pii`, `sensitive`, `confidential` or `financial`, or stores it `atRest: encrypted`, MUST declare `x-snapshot-pii-acknowledged.{propertyName}` with a justification ≥ 20 chars. A `credential` or `cardholder` property may not appear in a snapshot at all (`AsyncAPI_Handbook.md` §2.3). | generator — `ASYNC_SNAPSHOT_PII_UNACKNOWLEDGED` (warning), `ASYNC_SNAPSHOT_ENCRYPTED_FIELD_UNACKNOWLEDGED` (error), `CLASSIFIED_FIELD_IN_SNAPSHOT` (error). The kit's `specfuse-async-snapshot-guardrails` checks the acknowledgement's shape only: it cannot see the source entity |
| 4 | When `aiAccess.readableProperties` is omitted, properties declaring **`x-protection: {atRest: encrypted}`** are excluded from the implicit allow-set (§1.1.1 rule 5). Generator 0.7.0 resolves this set from the protection axis; `x-entity.encryptedProperties`, which held this role through 0.6.0, is retired. `atRest` values `hashed`, `none` and `never-persist` do **not** exclude. | generator |
| 5 | `x-classification: [exposed]` MUST NOT co-occur with `sensitive` or `confidential`, nor with an `x-protection.atRest` of `encrypted` or `hashed`. `pii`, `financial` and `cardholder` may pair with `exposed` — data legitimately shown to the person it concerns is both. **Corrected against generator 0.6.0**; the earlier set was reasoned rather than measured and had `cardholder` and `confidential` the wrong way round. | generator — `PROTECTION_EXPOSED_MUTEX` (error); mirrored by kit `specfuse-classification-exposed-contradiction` |
| 8 | `x-classification: [encrypted]` is **retired** (generator 0.7.0). Declare `x-protection: {atRest: encrypted}` instead. | generator — `INVALID_EXTENSION_VALUE` (error); mirrored by kit `specfuse-classification-encrypted-superseded` (error) |
| 9 | Every property carrying `x-classification` MUST declare `x-protection.atRest`. | generator — `PROTECTION_ATREST_REQUIRED` (error); mirrored by kit `specfuse-xprotection-atrest-required` |
| 10 | `x-protection.atRest: none` MUST carry a `rationale`. | generator — `PROTECTION_NONE_REQUIRES_RATIONALE` (error); mirrored by kit `specfuse-xprotection-none-requires-rationale` |
| 11 | `x-protection` sub-keys and values must come from the closed set in §"The two axes". | generator — `UNKNOWN_PROTECTION_SUBKEY` / `INVALID_EXTENSION_VALUE`; mirrored by kit `specfuse-xprotection-shape` (error) |
| 12 | `x-protection.mode: deterministic` is declared but unsupported in v1. | generator — `PROTECTION_MODE_UNSUPPORTED` (error); mirrored by kit `specfuse-xprotection-mode-deterministic-unsupported` |
| 13 | `credential`, and `atRest: hashed`, require `writeOnly` or `x-internal-only`. | generator — `PROTECTION_CREDENTIAL_REQUIRES_WRITE_ONLY` / `PROTECTION_HASHED_RESPONSE_BOUND`; mirrored by kit `specfuse-xprotection-credential-write-only` / `-hashed-not-response-bound` |
| 14 | `sad`, and `atRest: never_persist` / `never-persist`, MUST NOT appear on an `x-entity` property — those are persisted by construction. | generator — `PROTECTION_SAD_MAPPED` / `PROTECTION_NEVER_PERSIST_MAPPED`; mirrored by kit `specfuse-xprotection-sad-not-persisted` / `-never-persist-not-mapped` |
| 6 | A property carrying `x-classification: [exposed]` MUST carry a non-empty `description` justifying why exposure is safe. | kit — `specfuse-classification-exposed-needs-description` (error) |
| 7 | A property the validator reads as PII MUST declare `x-classification` (see "Where it is required" above). | generator — `PII_FIELD_MISSING_CLASSIFICATION` (error); mirrored in the editor by kit `specfuse-classification-pii-required` |
| 15 | An entity declaring `x-protection.atRest: encrypted` on one of its own properties MUST expose a `readOnly` string array `unavailableProperties`. Generator `0.13.0`; **breaks specs that validated on `0.12.0`**. From generator `0.14.0` this includes an encrypted value-object usage site stored `flatten`; from `0.16.0`, also when `flatten` is inherited from `defaultStorage`. `single_json` is exempt. | generator — `UNAVAILABLE_PROPERTIES_NOT_DECLARED` (error); mirrored by kit `specfuse-xprotection-unavailable-properties-required` |
| 16 | A `type: string` property of an `x-entity` schema whose name ends in `hash` or `digest` (case-insensitive; `api_key_hash` counts) MUST declare `x-protection`, whether or not it is classified. `atRest: hashed` is the expected answer for a stored digest (with `x-internal-only`, rule 13), `atRest: none` with a rationale for a public content digest. Presence only — any `x-protection` silences it. Out of scope: a `$ref`-typed or `allOf`-wrapped property, a non-string, and a non-entity schema. **No temporal exclusion**, unlike `SENSITIVE_FIELD_IN_RESPONSE`: a `format: date-time` property named `*Hash` fires. Generator `0.15.0`; **opens at ERROR, so it can break a spec that validated on `0.14.0`** — `x-internal-only` or `writeOnly` alone used to be enough for such a property. | generator — `PROTECTION_DIGEST_UNDECLARED` (error); mirrored by kit `specfuse-xprotection-digest-undeclared` |
| 17 | `x-protection.unmask` (generator `0.20.0`) sits only on a masked field, and its `holder` names a uuid or plain-string property of the schema and a `caller.userId` / `caller.<identifier>` source. A listed field with no rule, and a rule role no operation listing the field admits, are WARNINGs. See "`x-protection.unmask` — who may unmask". | generator — `UNMASK_WITHOUT_MASKING` / `UNMASK_HOLDER_INVALID` (error), `UNMASK_RULE_UNDECLARED` / `UNMASK_ROLE_UNREACHABLE` (warning); the shape (closed keys, both `holder` members, the `caller` form) mirrored by kit `specfuse-xprotection-shape` (error) |

Rules 5 and 6 were documented here for some time and enforced by **nothing** on either side — rule 5 even named a finding id (`CLASSIFICATION_EXPOSED_CONTRADICTION`) that exists in neither the kit nor the jar. They are kit Spectral rules now. Rule 2 warns rather than fails: a refused target generates, in plaintext, so read the warning as a protection decision that did not happen.

**`SENSITIVE_FIELD_IN_RESPONSE` — the `exposed` escape hatch**

The generator's `SENSITIVE_FIELD_IN_RESPONSE` rule flags any **response-bound** entity property whose name is *secret-shaped* — a **string**-typed property whose name ends in `hash`, `secret`, `salt` or `password` (case-insensitive) — because such a field reaching a response is a likely credential leak.

> **The rule only sees `x-entity` schemas, and that is where the guarantee stops.** A secret-shaped property on a plain response DTO — one with no `x-entity` — is outside the rule entirely, whatever it is named and whatever it returns. Measured against generator `0.7.0`: `Account.accountSecret` on an entity schema is flagged; `TokenResponse.deviceSecret` on an ordinary response schema is not, in the same document, in the same run.
>
> That limit is not obvious from the rule's name, and it is the shape a leak actually takes — a response DTO that returns a freshly minted bearer token has no entity behind it to be checked. **Nothing in the kit or the generator guards it.** If you mint credentials into response DTOs, review them by hand or add a project overlay rule; do not read a clean validation run as coverage. Reported by a consumer against three such flows (`clabonte/generator#1233`).

> **`*Token` is not in the heuristic**, and earlier revisions of this section wrongly said it was. The generator excludes plain `*token` deliberately: a one-time or public token is not a persisted credential, and including the suffix flagged enough legitimate fields to make the rule noise. Do not reach for `x-classification: [exposed]` to "clear" a `shareToken` — nothing was ever flagging it, and an `exposed` that overrides nothing is an assertion in the spec with no reviewer behind it.
>
> Two structural exclusions come before the name match: a **non-string** property can never be the secret itself, and a **temporal** one (`format: date` / `date-time`) is a timestamp whose name happens to end in a secret word (`passwordChangedAt`). Neither is a candidate.

A secret-shaped, response-bound property **passes** the rule only if it carries exactly one of:

- `writeOnly: true` — the field is never serialized onto responses, so there is nothing to leak; or
- `x-internal-only: true` — the field is stripped from all external response layers (see §1.3); or
- `x-protection: {atRest: encrypted}` — the column holds ciphertext. On the wire it is the **decrypted** value, masked by a generated C# `apiMapper` from `0.14.0` (`****` plus the last four, unless `masking` says otherwise — "Masking on the wire, and `x-unmask`" above), and in the clear from any server that does not mask. So this exits the rule without keeping the secret off the response: for a true secret, prefer `writeOnly`. **Not `x-classification: [encrypted]`**, which `0.7.0` rejects outright (`INVALID_EXTENSION_VALUE`): it stops the rule firing only because the document no longer validates at all; or
- `x-classification: [exposed]` — a reviewer has confirmed the field is safe to return as-is.

`x-classification: [sensitive]` alone does **not** satisfy the rule: `sensitive` means *must be masked*, not *may be exposed*. Using `exposed` is an explicit, reviewed override — reach for it only when the secret-shaped name is a false positive, e.g. a public `avatarHash` content-address. Not for a `*Token`: that suffix is not in the heuristic at all, so there is nothing to override.

**Two rules read a `*Hash` name, and they ask different questions.** `SENSITIVE_FIELD_IN_RESPONSE` asks whether the value may reach a response; `PROTECTION_DIGEST_UNDECLARED` (rule 16, generator `0.15.0`) asks how it is protected at rest. Each exit above answers only the first: `writeOnly`, `x-internal-only` and `[exposed]` without an `x-protection` all fail rule 16 from `0.15.0`. The public `avatarHash` therefore carries `[exposed]` **and** `x-protection: {atRest: none, rationale: …}`, as in the §1.5 example; a stored credential digest carries `x-internal-only` **and** `atRest: hashed`. Rule 16 also reads `*Digest`, which `SENSITIVE_FIELD_IN_RESPONSE` does not.

### 1.6 x-content

> **⚠ Read by nothing today.** `x-content` does not appear in the generator at any spelling — not the key, not a constant, not a derived accessor — on the pinned `0.5.8` or on `main`. Neither does `PERSISTENCE_HYBRID_NO_CONTENT`, the code both this section and `Project_File.md` §6.6 cite as the load failure for a hybrid entity with no content property. The `kind: hybrid` backend it exists to drive is part of the unimplemented persistence design (`Project_File.md` §6, `compatibility.md` §27).
>
> **None of the validation rules below fire, and none of the emission semantics happen.** A property marked `x-content: true` is generated as an ordinary property: it appears in `Basic*` list DTOs, it is auto-included in the `aiAccess.readableProperties` expansion, and a `required` one is not rejected. Declaring the key is harmless and forward-looking; **relying on it to keep a payload out of a list response is not**.

**Purpose**: Marks an entity property as **opaque payload** — data the system carries but does not query, filter, project, or paginate over. The persistence layer decides where to store it; the API may stream it, lazy-load it, or omit it from metadata reads.

**Scope**: Applied to a property schema inside a main resource (`x-entity`). May appear on any property — scalars (typically `type: string` with `format: binary` or `format: byte`), structured payloads (free-form objects), or arrays of either.

**Optional**: Yes. Default = the property is treated as queryable metadata.

**Schema**:

```yaml
x-content: true
```

**Semantics**:

- The property is **not** included in default list/projection DTOs (e.g., the generated `Basic{Entity}` shape used by paginated list endpoints).
- The property is **not** auto-included in `aiAccess.readableProperties` when the latter is omitted (same safe-by-default treatment as `x-protection: {atRest: encrypted}` — §1.5 rule 4).
- The persistence layer chooses storage based on the resolved `kind` in `project.json` — typically a JSON/JSONB column for `relational` entities, the document body itself for `document` entities, a separate blob for `hybrid` entities. The spec does not encode the choice.

**Required for `kind: hybrid` entities**: a hybrid backend descriptor splits an entity into a queryable metadata side and an opaque content side. The split is driven by `x-content`: every property carrying `x-content: true` lands on the content side; every other property lands on the metadata side. A hybrid entity with no `x-content` property fails project-file load (`PERSISTENCE_HYBRID_NO_CONTENT` — see `Project_File.md` §6.6).

**Validation rules**:

1. A property marked `x-content: true` MUST NOT be `required: true`. Metadata reads must be allowed to omit the payload; a required-and-omitted field is a contract violation. Enforced at spec validation.
2. `x-content` may only appear on property schemas inside an `x-entity` main resource. It is ignored on derivatives (`Basic*`, `New*`, `Update*`) and on value-object schemas.
3. `x-content` and `x-protection: {atRest: encrypted}` may co-occur. Encryption applies to the opaque payload at rest.

**Examples**:

```yaml
# Document entity with a binary body
Document:
  type: object
  x-entity:
    type: aggregate
  properties:
    id:
      type: string
      format: uuid
    title:
      type: string
    contentType:
      type: string
    sizeBytes:
      type: integer
    body:
      type: string
      format: binary
      x-content: true        # Lives on the content side under hybrid kind
  required: [id, title, contentType, sizeBytes]
                              # body is intentionally not required

# Embedding vector — opaque to the system, large, not queryable
Article:
  type: object
  x-entity:
    type: aggregate
  properties:
    id:
      type: string
    summary:
      type: string
    embedding:
      type: array
      items: { type: number }
      x-content: true
```

**Interactions**:

- **`persistence` (`Project_File.md` §6)**: drives whether `x-content` becomes a separate column, a blob, or stays inline.
- **`aiAccess` (§1.1.1)**: AI agents must explicitly list `x-content` properties in `readableProperties` to read them — they are excluded from the implicit allow-set.
- **`Basic*` / list-projection DTOs**: the generator omits `x-content` properties from these shapes automatically. Authors do not need to duplicate the exclusion.

---

### 1.7 x-references

**Purpose**: Declares a `format: uuid` property to be a **non-owning association FK** — a pointer to another entity that does **not** make this entity part of that entity's aggregate.

**Scope**: Applied to a `type: string, format: uuid` property inside a main resource (`x-entity`).

**Optional**: Yes, but see "Every FK-shaped property must be classified" below — in practice an unclassified uuid property is a spec defect, not a default.

> **A client-writable reference to a global entity gets no tenant check.** From generator `0.24.0` the save-time write guard resolves a reference to a tenant-owned entity, and `TENANT_REFERENCE_NOT_WRITE_CHECKED` warns on one it cannot check. From `0.25.0` it refuses a reference into another tenant for every caller, including one under `RecordVisibility.All`, so a column meant to cross tenants must declare `x-references: none`. A pillar-bound group compares a reference against a held `Read{Entity}` replica only when the replica keeps the tenant column or replicates the tenant root; from `0.26.0`, a key into a replica that keeps neither is `TENANT_REFERENCE_NOT_WRITE_CHECKED` too, so keep the tenant column on the replica and its snapshot. None of this covers a target with no `belongsTo` path to a tenancy root, such as a global `User`. A request body carrying any existing id of that entity passes, so a task can be assigned to a stranger, and the difference between an error and success reveals that the record exists. Until the generator has a way to declare the membership that scopes such an entity, check it in hand-written code on every write path, and answer the same way whether the record is unknown or foreign. Fields the server fills from the caller (`x-populate-from`) are not exposed to this.

**Schema**:

```yaml
x-references: Customer      # target entity name (PascalCase), or the literal `none`

# Object form (generator 0.15.0):
x-references: { entity: Customer, resolve: remote }   # resolve: local | remote, default local
```

**Semantics**:

- **Association only.** The referencing entity is *not* a member of the target's aggregate. Contrast `belongsTo`, which declares composition and aggregate membership.
- **Delete behaviour is `NoAction`.** Deleting the target does not cascade to the referencing rows, because they are not owned. An association FK never cascades; whether a composition FK (`belongsTo`) does depends on its parent and is not a sign of ownership (`API_Handbook.md`, "Never infer ownership from `OnDelete`").
- **Nullability follows `required`.** The property is nullable unless listed in the schema's `required` array. There is no separate nullability marker.
- Test-seed naming for the FK follows `TestSeed.<Entity>Id`.

**`x-references: none`** marks a `format: uuid` property that is **not a foreign key at all** — a correlation id, an idempotency token, an externally-minted identifier. Because this suppresses relationship classification entirely, it MUST be accompanied by a `description` justifying why the value is opaque. An unjustified `none` is indistinguishable from an author who did not want to think about the relationship.

At generator `0.14.0`, `none` on a property named after an entity (`customerId`) still bound it to that entity by name, and a pillar-bound group that did not own the entity failed. Generator `0.15.0` fixes this (`clabonte/generator#2400`): `none` is a plain uuid column whatever the property is called.

**From generator `0.28.0` a name binds only when the types agree** (`clabonte/generator#3627`). A property named `<entity>Id` is that entity's foreign key by its name only when its type is the type of the entity's key: a `format: uuid` property binds to a uuid key, an `integer` to an integer key. A plain `string` such as `gadgetId` (an identifier an external system mints, `maxLength: 200`) beside a uuid-keyed `Gadget` used to be bound, typed `Guid` in C#, given a navigation, a cascading foreign key and a write-guard lookup, and lost its `HasMaxLength`, so any non-GUID value failed on create. It is now a plain column of its declared length. `x-references`, `x-fk-for` and `belongsTo` bind as before; a spec that relied on a mismatched name binding regenerates it as a column, and should declare `x-references` to keep it a reference.

**The object form, `{ entity, resolve }` (generator `0.15.0`, `clabonte/generator#2397`).** `resolve` is `local` or `remote` and defaults to `local`.

- **`resolve: local`** is the string form written out. `x-references: { entity: Customer, resolve: local }` and `x-references: Customer` generate the same thing.
- **`resolve: remote`** declares a reference to an entity **another pillar owns, which this pillar neither holds nor replicates**. It reads the target through the owner's API. The value is a real foreign key in the business sense, but it cannot be a database FK across pillar databases. The generator emits a plain uuid column: no FK, no navigation, no EF configuration, no `Read{Entity}` rebinding. Unlike `none`, it records the target, so the entity diagram still shows the edge. It is the declaration §14.11 describes, and it carries tenancy when it targets the tenant root (§14.11).

The object form is only for a property. A `belongsTo` entry written as an object (`belongsTo: { allOf: [{ entity: Tenant, resolve: remote }] }`) is `INVALID_EXTENSION_VALUE`, because `belongsTo` stays a composition edge inside one database. `none` has no object form: `{ entity: none }` is refused, so write the opt-out as the plain string. A `description` is not required on a remote reference, unlike `none`, but naming the owner pillar and how the value is read is good practice.

**Every FK-shaped property must be classified.** Since the retirement of implicit `{Entity}Id` → `belongsTo` inference (kit `0.5.4`), a `format: uuid` property named after an entity carries no relationship meaning on its own. Exactly one classification applies:

| Intent | Declaration |
|---|---|
| This entity is part of the target's aggregate | `belongsTo: <Target>` on `x-entity` (composition, aggregate membership) |
| This entity merely points at the target | `x-references: <Target>` on the property (association, NoAction, no membership) |
| The target is owned by another pillar and read through its API, with no local copy | `x-references: { entity: <Target>, resolve: remote }` on the property (plain uuid column; generator `0.15.0`, §14.11) |
| The uuid is not a foreign key | `x-references: none` on the property + a justifying `description` |

Leaving an FK-shaped property unclassified is a spec defect.

**Validation rules**:

1. `x-references: <Target>` and a `belongsTo` naming the same target are **mutually exclusive for the same FK** — an *unbound* `belongsTo <Target>` and an `x-references: <Target>` on the same entity is an error. There is no precedence between them and no "degrades to a hint" fallback; if the entity is owned, use `belongsTo`, and if it merely points, use `x-references`. Enforced by the generator as **`DDD_DUAL_RELATIONSHIP_DECLARATION`** (error). Its message names both declarations and states that it refuses to pick silently; its suggested fix is the other half of rule 2 below — if the property *is* the composition's FK under a name the convention does not recognise, replace `x-references` with `x-fk-for: <Target>` rather than dropping either declaration.
2. **Binding exception.** A `belongsTo <Target>` is *consumed* by whichever property satisfies it — a conventionally-named `{target}Id`, or a property carrying `x-fk-for: <Target>` (§1.8). Once consumed, a **sibling** property may carry `x-references: <Target>` without conflict, because the two properties are different FKs expressing different relationships to the same entity. This mixed owning-plus-associating shape is legal and not uncommon: a `WorkItem` may `belongsTo Employee` through its owning FK while separately holding `reviewerEmployeeId` and `approvedByEmployeeId` as role associations. Rule 1 is about an unclaimed `belongsTo`, not about the target name appearing twice.

   The generator draws the same line, and it is worth knowing which side a shape falls on before authoring it. `DDD_DUAL_RELATIONSHIP_DECLARATION` fires on the property that *implements* the `belongsTo` and also declares `x-references` to that target — one edge cannot be both owned composition and non-owning association. It does **not** fire on sibling properties naming the same target, because those are different edges. Measured against the pinned `0.5.8` jar: `LegalEntity.organisationId` with both declarations errors, while `Associate.managerId` and `Associate.approverId` both pass on an `Associate` that declares `belongsTo: Person`. So **"points at another instance of my own owner's type" is expressed as an ordinary sibling `x-references`** — a self-referencing `Person.managerId -> Person` on an owned entity is legal, and wants a `description` saying which instance it points at.
3. `x-references` and `x-fk-for` (§1.8) MUST NOT appear on the same property. They declare opposite ownership.
4. `x-references: none` requires a non-empty `description`.
5. The value MUST be `none`, a PascalCase entity name, or an object `{ entity: <PascalCase entity>, resolve: local | remote }` with no other key. The generator refuses a malformed object as `INVALID_EXTENSION_VALUE`. Measured at generator `0.15.0`: `resolve: cached` was refused as "Invalid resolve 'cached' in x-references". The kit's `specfuse-x-references-shape` lints both forms.

**Examples**:

```yaml
# Association: a note points at the customer it concerns, but the note is not
# part of the Customer aggregate — deleting the customer must not cascade.
Note:
  type: object
  x-entity:
    domain: support
    type: entity
    belongsTo: { allOf: [Tenant] }
  required: [id, tenantId, body]
  properties:
    id:         { type: string, format: uuid }
    tenantId:   { type: string, format: uuid }
    customerId:
      type: string
      format: uuid
      x-references: Customer          # association, nullable (not in `required`)
    body:       { type: string }

# Opaque uuid: not a foreign key, so classification is suppressed — and justified.
    correlationId:
      type: string
      format: uuid
      x-references: none
      description: >-
        Client-generated correlation id echoed back on the response. Not a
        foreign key — no entity is identified by this value.
```

**Interactions**:

- **`belongsTo` (§1.1)**: the owning counterpart. Mutually exclusive per target.
- **`x-fk-for` (§1.8)**: for an *owning* FK whose column name does not follow the `{Entity}Id` convention.
- **`info.x-pillars` / `holds` (§14.2, §14.3)**: `resolve: remote` is the alternative to a hold. Declaring both for one target is `PILLAR_REMOTE_REFERENCE_ALSO_HELD` (WARNING); see §14.11.

---

### 1.8 x-fk-for

**Purpose**: Binds an **owning** FK property to its target entity when the property name does not follow the `{Entity}Id` convention — typically a legacy or deliberately-differently-named column that must nevertheless keep composition semantics.

**Scope**: Applied to a `type: string, format: uuid` property inside a main resource (`x-entity`) whose `x-entity.belongsTo` already declares the target.

**Optional**: Yes. Needed only when the property name does not resolve to the target on its own.

**Schema**:

```yaml
x-fk-for: Order          # target entity name (PascalCase)
```

**Semantics**:

- Composition is **preserved**: ownership, aggregate membership, delete behaviour and every other consequence of `belongsTo` apply exactly as if the property had been named `orderId`.
- It is a *binding*, not a declaration. `x-fk-for` does not create a relationship; it names which declared `belongsTo` a misnamed column satisfies.
- Binding **consumes** the `belongsTo`. Once `x-fk-for: <Target>` has claimed it, a sibling property may carry `x-references: <Target>` as a role association without tripping the mutual-exclusion rule — see §1.7 validation rule 2.

**Validation rules**:

1. The target named by `x-fk-for` MUST appear in the same entity's `x-entity.belongsTo`. An `x-fk-for` with no matching `belongsTo` is an error — it looks like a relationship declaration but declares nothing.
2. `x-fk-for` and `x-references` MUST NOT appear on the same property (§1.7).
3. The value MUST be a PascalCase entity name. `none` is not valid here — an owning FK always has a target.

**Example**:

```yaml
# The column is `parentTicketRef` for historical reasons, but it is the owning
# FK to Ticket and must stay part of its aggregate.
TicketComment:
  type: object
  x-entity:
    domain: support
    type: entity
    belongsTo: { allOf: [Ticket] }
  required: [id, parentTicketRef, body]
  properties:
    id: { type: string, format: uuid }
    parentTicketRef:
      type: string
      format: uuid
      x-fk-for: Ticket
    body: { type: string }
```

> Prefer renaming the property to `{Entity}Id` when you control the schema. `x-fk-for` exists so that a name you cannot change does not force you to give up composition semantics — not as a general alternative to the naming convention.

---

### 1.9 x-expand-of and x-projection

**Purpose**: Mark **read-only projections** — properties that surface data belonging to another entity for read convenience, and which must never be treated as owned state.

**Scope**: Property schemas inside a main resource (`x-entity`).

**Optional**: Yes, but an unmarked projection embed is a spec defect (see below).

**Schema**:

```yaml
x-expand-of: customerId     # scalar projection: names the twin property it expands
x-projection: true          # collection projection: array of $ref, read-only
```

**Semantics**:

- **`x-expand-of: <twin>`** marks a **scalar** projection embed. The named twin MUST be a sibling property in the same schema, and MUST be either a `format: uuid` FK or a `type: string` natural key. The twin may be optional — an optional FK models a genuinely optional relationship, and the projection is itself forbidden from `required` for the same reason. The projection is excluded from persistence (EF-Ignored) — it is computed on read, never written.
- **`x-projection: true`** marks a **collection** projection: a non-owned array of `$ref`. It is read-only and MUST NOT be `required`, because a projection is a convenience the server may decline to populate.

**Validation rules**:

1. An embed that projects another entity's data MUST carry one of the two markers. An unmarked projection embed is indistinguishable from owned state and will be persisted as such.
2. `x-expand-of` MUST name an existing sibling property, and that property must be a uuid FK or a string natural key. The twin's `required` status is not checked.
3. `x-projection: true` MUST be applied to an array-of-`$ref` property, and that property MUST NOT appear in `required`.
4. Both markers are read-only: the properties they mark MUST NOT appear in `New*` or `Update*` derivatives.

**Example**:

```yaml
Note:
  type: object
  x-entity: { domain: support, type: entity }
  required: [id, customerId]
  properties:
    id:         { type: string, format: uuid }
    customerId: { type: string, format: uuid, x-references: Customer }
    customer:
      # Scalar projection of the entity identified by `customerId`.
      allOf: [{ $ref: './BasicCustomer.yaml' }]
      x-expand-of: customerId
    recentOrders:
      # Collection projection — not owned, never required.
      type: array
      items: { $ref: './BasicOrder.yaml' }
      x-projection: true
```

**Interactions**:

- **`x-references` (§1.7)**: a scalar projection almost always expands an association FK. The FK carries the relationship; the projection carries the convenience copy.
- **`Basic*` derivatives**: projections typically reference the lightweight shape of the target, not its full read model.

---

### 1.10 x-copied-from — a value copied from a related row at creation (generator `0.15.0`)

**Purpose**: Declares that a property's value is **copied once, at create time**, from a field of the row a foreign key in the create body names. The value is then the entity's own: it is not kept in step with the source afterwards. Contrast `x-expand-of` (§1.9), which is a read-time display projection and is never stored (`clabonte/generator#2348`).

**Scope**: A property of a main resource (`x-entity`). It belongs on a property the client does not send, so mark it `readOnly` — the generator does not check that, but a client-supplied value would contradict the declaration.

**Schema**:
```yaml
x-copied-from:
  via: <property>        # a property of New{Entity} that is a declared reference
  property: <property>   # a property of the entity that reference resolves to
```

It is an object, not two sibling keys. Generator `0.14.0` ignores it outright (measured: none of the findings below fire there), so a spec using it validates on the old pin and simply gets nothing.

**Example**:
```yaml
Customer:
  type: object
  x-entity: { domain: customer, type: aggregate, concurrency: none }
  properties:
    id: { type: string, format: uuid }
    preferredCurrency: { $ref: './Currency.yaml' }

Order:
  type: object
  x-entity: { domain: order, type: aggregate, concurrency: none }
  properties:
    id: { type: string, format: uuid }
    customerId: { type: string, format: uuid, x-references: Customer }
    currency:
      # Fixed when the order is placed; a later change to the customer's
      # preference does not reach existing orders.
      readOnly: true
      allOf: [{ $ref: './Currency.yaml' }]
      x-copied-from: { via: customerId, property: preferredCurrency }

NewOrder:
  type: object
  required: [customerId]
  properties:
    customerId: { type: string, format: uuid, x-references: Customer }
```

**`via` is resolved against `New{Entity}`, not the entity.** It must name a property of the create body that is a declared reference — `x-references: <Target>`, or a `{target}Id` name that resolves to a modelled entity (measured: `NewOrder.customerId` with no `x-references` still resolves to `Customer`). An entity with no `New{Entity}` schema has nothing for `via` to name, and the declaration fails.

**Validation** — measured on the `0.15.0` candidate, all ERROR, all at `validate <spec>`:

| Code | Fires when |
|---|---|
| `DDD_COPIED_FROM_VIA_NOT_REFERENCE` | `via` is not a property of `New{Entity}`, or is one that is not a declared reference (a plain `note: string` fails) |
| `DDD_COPIED_FROM_UNKNOWN_PROPERTY` | `property` is not a property of the referenced entity |
| `DDD_COPIED_FROM_TYPE_MISMATCH` | the two properties resolve to different types (compared by `$ref` / `allOf` schema name, else `type[:format]`); `Currency` against `string` fails |
| `INVALID_EXTENSION_VALUE` | the value is not an object (`customerId.preferredCurrency` as a string), or `via` / `property` is missing or not a string |

**What it generates.** Only the TypeScript repository fake (`typescriptRepositoryFake`) reads it. Its `create` copies the field from the referenced row in the shared `RepositoryFakeStores`, where it would otherwise invent a value (for an enum, its first member). If that row is absent, it throws instead of falling back. Measured on a `hello-orders` copy with a required `Order.billingFirstName` copied from `Customer.firstName` via `NewOrder.billingCustomerId`. The generated `createOrder` reads `this.stores.customer.get(newOrder.billingCustomerId)?.firstName`, and otherwise throws *"Order: billingFirstName is x-copied-from Customer.firstName via billingCustomerId, but no Customer row with id … is in the shared store. Seed it first."* A test that creates through the fake must seed the source row first. The copy applies only to a property the fake has to seed: in the same run, a non-required, nullable copied property got no copy. Server code, the C# and Dart fakes and the database are unchanged, per the generator's CHANGELOG.

**It does not satisfy `REQUIRED_ENUM_MISSING_DEFAULT`.** Measured: a `required` enum property declared by `$ref` with `x-copied-from` and no default still fails that rule. Keep `x-skip-default-validation: true` beside it (§4.6) — the declaration now records the source the marker used to leave to `description`.

**No kit Spectral rule.** All three cross-schema checks need `New{Entity}` and the referenced entity resolved together, which is the generator's job, and the generator refuses a malformed value itself. The kit has no closed guard on property-level keys, so nothing rejects the key either.


### 1.11 x-populate-from — a required field the server fills at create time (generator `0.19.0`)

**Purpose**: Declares that a required property the client does not send is **filled by the server when the row is created**: from the authenticated caller, or from the clock. The generated create assigns it after the body is mapped, so a value in the body never wins. An update or replace never fills it again.

**Scope**: A property of an `x-entity`. The property must **not** appear in `New{Entity}`.

| Source | Fills | Property type |
|---|---|---|
| `caller.userId` | the authenticated caller's own id | `uuid` or plain `string` |
| `caller.<name>` | a value the host resolves through the generated `ICallerFieldResolver`, with one method per distinct `<name>` | `uuid` or plain `string` |
| `server.now` | `DateTime.UtcNow` | `date-time` |

```yaml
WorkItemComment:
  type: object
  x-entity: { domain: work, type: entity }
  required: [id, workItemId, authorUserId, body]
  properties:
    authorUserId:
      type: string
      format: uuid
      x-populate-from: caller.userId
      x-references: none
      description: The caller who wrote the comment. Users are an identity-provider concept here, not a modeled entity.
```

**What it generates (C#).**
- The create fills the property on the root, related-entity and related-aggregate paths.
- A caller that cannot be resolved is a **`403`** (`ForbiddenException`). The create is refused and nothing is written: never a 500, never a `null` write.
- `caller.<name>` adds `ICallerFieldResolver` (the host implements it), a throwing `CallerFieldResolverNotConfiguredException` default, and the `AddCallerFieldResolver()` registration the host calls. These are emitted only when a spec declares a `caller.<name>`, and no service constructor changes.
- The TypeScript repository fake fills the same fields from an overridable `fakeCaller` and `fakeClock`.

The object form `{ from: <source> }` is the same as the scalar. `{ from, on }` is reserved and fills nothing.

**Validation**, all ERROR:

| Code | Fires when |
|---|---|
| `POPULATE_FROM_UNKNOWN_SOURCE` | the source is not one of the three above, or the object form is malformed |
| `POPULATE_FROM_TYPE_MISMATCH` | the property cannot hold the source's value (`server.now` on a `uuid`) |
| `POPULATE_FROM_ON_NOT_SUPPORTED` | the object form carries `on:` |
| `POPULATE_FROM_ALSO_IN_NEW_DTO` | the property is also in `New{Entity}`, so the client could send a value the server overwrites |
| `POPULATE_FROM_CALLER_FIELD_TYPE_CONFLICT` | one `caller.<name>` declared on a `uuid` property and on a plain `string` property |

No kit Spectral rule. The generator validates the value itself, and a copy would drift.

#### Choosing how a required create-time field gets its value

From `0.19.0` a create that cannot fill a required, non-nullable, non-`readOnly` property fails `validate`: `CREATE_REQUIRED_PROPERTY_UNPOPULATED` (ERROR, a WARNING through `0.18.0`), and `CREATE_REQUIRED_FK_UNPOPULATED` (ERROR) for a foreign key. The finding says *that* a field is unfilled. Which route is right depends on where the value comes from:

| The value comes from | Declare |
|---|---|
| the client | the property in `New{Entity}` |
| who is calling | `x-populate-from: caller.userId` or `caller.<name>` |
| when the row is created | `x-populate-from: server.now` |
| a related row, fixed at creation | `x-copied-from` (§1.10) |
| a constant that is right for every create | `default:` / `x-default` |
| the server, after creation (a workflow stamp, a computed value) | `readOnly: true` |
| nowhere: the field is genuinely optional | drop it from `required`, or make it `nullable` |

Generator-managed fields (`id`, the audit pair, `version`) and the parent key bound from the URL are filled already.

**A constant `default:` is wrong when the field is derived from another field the client sends.** `isActive: { type: boolean, default: true }` on an entity whose `New*` body carries `status` passes the population rule and stores `true` for a create with `status: pending`. Derive it in the service, and mark it `readOnly`.

**`caller.<name>` and a broad `x-roles`.** `caller.userId` resolves for every authenticated caller. A `caller.<name>` such as `caller.employeeId` does not: a caller without that row gets `403`. The generated happy-path test theory still runs every `x-roles` role and expects `201`. Narrow it with `x-self-scoped: <Role>` (§7.6). Here `x-self-scoped` describes a 403 failure, not its usual 404. Nothing checks this pairing.

**Projections move with the source.** Turning a nullable property into a `required` one filled by `x-populate-from` must make the matching `Basic*` projection and event snapshot non-nullable in the same change. Otherwise `PROJECTION_NARROWS_NULLABILITY` / `PROJECTION_STRICTER_THAN_SOURCE` fire.

**Migration.** A NOT NULL constraint on a column that was nullable fails on any existing row that holds `null`. Backfill those rows first.

### 1.12 String length and format: `x-unbounded`, `info.x-defaults` (generator `0.29.0`)

**Purpose**: Makes every string's length an explicit decision, and makes a declared `format` a contract the server enforces.

**Length.** A string with no `maxLength` is limited to 255 characters, as before. From `0.29.0` `validate` says so, once per schema (`STRING_MAX_LENGTH_DEFAULTED`, WARNING). Three ways to answer it:

```yaml
info:
  x-defaults:
    stringMaxLength: 500        # the limit for every string with no maxLength
```

```yaml
notes:
  type: string
  x-unbounded: true             # no limit: nvarchar(max) / Text
```

or a `maxLength` on the property itself, which always wins. `info.x-defaults` and `x-unbounded` apply to C#, Python and Dart. **No column changes unless the spec opts in**: the default stays 255 until you set `stringMaxLength`. `x-unbounded` is not `x-protection.unbounded` (§1.5): that one is a review signal on an encrypted property, this one sets the column.

**Indexes.** SQL Server cannot index a key over 850 `nvarchar` characters or an `nvarchar(max)` column. From `0.29.0` a string the generator indexes that is unbounded or longer than 850 is an ERROR: measured at `0.30.0` on a `uniqueBy` member and a `filterableProperties` member. A string that is only searchable, or a value-object member indexed only through `defaultQueryable`, `queryable` or search, raises nothing and loses its index instead (measured: a searchable-only `maxLength: 900` passes `validate`), so author the EF migration that drops it.

**Formats.** A C# request DTO string declaring `email`, `idn-email`, `hostname`, `idn-hostname`, `ipv4`, `ipv6`, `uri` (or `url`), `iri`, `uri-reference`, `iri-reference`, `uri-template`, `time`, `duration`, `json-pointer`, `relative-json-pointer`, `regex`, `char`, `date-time-local`, `time-local`, `http-date`, `media-range`, `bcp47`, `iso3166-alpha2`, `iso3166-alpha3`, `iso4217` or `e164` carries a generated validation attribute, so a value that breaks it answers 400, keyed by the field. **A value that used to be stored is now refused**: check what clients send before regenerating. The attributes come from `domainModel`, so a group registering `apiModel` needs a Domain group that registers it. Generated test data seeds a valid value for each format. Any other format is accepted as any string and reported (`STRING_FORMAT_NOT_ENFORCED`); constrain such a value with `pattern`.

| Code | Severity | Fires when |
|---|---|---|
| `STRING_MAX_LENGTH_DEFAULTED` | WARNING | A schema has strings with no `maxLength`, no `x-unbounded` and no `info.x-defaults.stringMaxLength`. One finding per schema, naming the members |
| `STRING_FORMAT_NOT_ENFORCED` | WARNING | A string declares a `format` the generated code does not enforce |
| `STRING_UNBOUNDED_WITH_MAX_LENGTH` | ERROR | A property declares both `x-unbounded: true` and `maxLength`. Remove one |
| `STRING_INDEX_KEY_UNBOUNDED` | ERROR | An indexed string declares `x-unbounded: true`. Replace it with a `maxLength` of at most 850 |
| `STRING_INDEX_KEY_TOO_LONG` | ERROR | An indexed string's length is over 850 |
| `X_DEFAULTS_INVALID` | ERROR | `info.x-defaults.stringMaxLength` is not a positive integer |

Measured at `0.30.0`: the kit's `hello-orders` reports `STRING_MAX_LENGTH_DEFAULTED` on 14 schemas and a fresh `init` scaffold on one. The kit's Spectral rulesets accept both keys. See the generator's `docs/STRING-CONSTRAINTS.md`.

### 1.13 x-tenant-timezone and x-time — local time in MCP results (generator `0.30.0`)

**Purpose**: Names where a tenant's time zone lives, so MCP tools can answer in the tenant's local time beside UTC.

**Scope**: `x-tenant-timezone: true` goes on **one** string property of the tenant or sub-tenant entity that holds an IANA zone id (`America/Toronto`). `x-time: floating` goes on a `date-time` property that is a wall-clock value with no zone.

```yaml
Restaurant:
  x-entity: { type: aggregate }
  properties:
    timezone:
      type: string
      maxLength: 64
      example: America/Toronto
      x-tenant-timezone: true
```

With the marker, a tool scoped to that tenant keeps each `date-time` in UTC and adds a `<name>Local` twin plus one `localTimeZone: { id, status }` at the result root. `x-time: floating` keeps a property out of the twins. REST is unchanged, and a spec with no marker generates byte-identical tools.

**A floating value is also a wall clock on the way in (generator `0.31.0`, C#).** An MCP tool input marked `x-time: floating` keeps the clock digits the caller sent and drops any offset: `17:00-05:00`, `17:00Z` and `17:00` all reach the service as 17:00. Through `0.30.0` the offset was applied, so on a UTC host `17:00-05:00` arrived as 22:00 (`clabonte/generator#3802`). The advertised input is a plain string that asks for no offset. A floating **query or path parameter**, and a **list** of floating times, are still read as instants. REST request models are unchanged. So mark every wall-clock `date-time` that an MCP write takes.

 The MCP behaviour, the `status` values and the `MCP_TENANT_TIMEZONE_*` findings are in `Project_File.md` §1.5. The marker on a non-string or on an entity that is neither tier is `MCP_TENANT_TIMEZONE_MISPLACED`; on two properties of one tier, `MCP_TENANT_TIMEZONE_AMBIGUOUS`.

---

## 2. Value Object Storage Extensions

> **`storage` patterns are hints, not directives.** The patterns below (`single_json`, `flatten`, `serialized`, `separate_table`, `collection_json`) were originally designed against a relational target. Under the multi-backend persistence model (`Project_File.md` §6), each backend kind honors the hints it can and reinterprets the rest: a `document` adapter typically ignores `flatten` (the whole entity is one document anyway); a pure-`blob` adapter accepts only `serialized`; a `relational` adapter honors every pattern. Authors should pick the hint that matches the *semantic intent* (one blob vs. flat columns vs. side table) and let the resolved backend decide the physical realisation.

### 2.1 valueObjects (within x-entity)

**Purpose**: Defines how value objects are stored within their parent entity. Works in conjunction with `x-value-object` defaults.

**Scope**: Property of `x-entity` metadata

**Integration with x-value-object**: When a property references a schema marked with `x-value-object`, the entity-level configuration inherits defaults and allows overrides:

```yaml
# If PriceRange has x-value-object with defaultStorage: 'single_json'
valueObjects:
  priceBand: {}                        # Inherits: storage: 'single_json'
  customPriceBand:
    storage: 'flatten'                 # Overrides: storage: 'flatten'
    # Other properties inherit from x-value-object defaults
```

**Schema**:
```yaml
valueObjects:
  {propertyName}:
    storage: string        # Required: Storage pattern
    queryable: string[]    # Optional: Queryable fields within value object
    indexHints: string[]   # Optional: Fields that should be indexed
    propertyPrefix: string # Optional: Prefix for flattened properties
    serializer: string     # Optional: Serialization format
    classification: string[]  # Optional (generator 0.6.0): x-classification tokens
    protection: object        # Optional (generator 0.6.0): x-protection, in one of two shapes
```

#### `classification` and `protection` — sensitivity belongs to the usage site

Both keys land in `ValueObjectConfiguration` alongside `storage` and `queryable`, and both have been accepted by the guard since the generator `0.6.0` pin. They took until kit `0.19.0` to reach this schema, so a spec written against an earlier revision of this section will have declared neither.

**Why they belong here and not on the value object's own definition.** A shared value object — an address, a contact, a money range — is embedded at many sites, and its sensitivity is a property of the site, not of the shape. The same address definition can be a natural person's home address at one usage site and a business location at twenty-six others; a classification written on the definition would be wrong at twenty-six of twenty-seven. The usage site is the only place the true statement can be written, which is why the keys exist at both levels and why this one is the one to reach for by default.

**`protection` has two shapes, told apart by their keys.** If any top-level key of the object is a known `x-protection` sub-key (`atRest`, `mode`, `blindIndex`, `masking`, `unbounded`, `rationale`, `reviewedOn`, `reviewedBy`), the whole object is read as **one declaration covering every member** of the value object:

```yaml
x-entity:
  valueObjects:
    residenceAddress:
      storage: 'flatten'
      queryable: []
      classification: [pii]
      protection:
        atRest: encrypted
        rationale: "Residential address of a natural person."
```

If none of them is, it is read as a **per-member map**, keyed by member name — the form for a value object whose members do not share one protection class:

```yaml
valueObjects:
  deviceReading:
    storage: 'flatten'
    queryable: []
    protection:
      preciseLocation: { atRest: encrypted }
      secretDigest:    { atRest: hashed, rationale: "Never read back in plaintext." }
      # capturedAt is not listed, and inherits the default: none
```

> **⚠ The per-member form silently left members in plaintext before generator `0.31.0`.** The generator looked each member up by its C# or Python name (`TransitNumber`, `transit_number`) instead of its spec name (`transitNumber`), missed it, and mapped **plaintext columns** (`clabonte/generator#3863`). Measured with `accountNumber: { atRest: encrypted }`: `0.30.0` maps `BankingInfoAccountNumber` and reports nothing; `0.31.0` maps `BankingInfoAccountNumberCiphertext`. The scalar form was never affected. If you regenerated from a per-member declaration on an older jar, **do not apply an EF migration scaffolded from that output**: it drops the ciphertext columns and destroys the stored data. Regenerate at `0.31.0` and scaffold again.

**A member can be masked, too (generator `0.31.0`, C#).** `masking` on a member of the per-member form hides that member at this usage site only; another entity embedding the same value object still returns it in clear:

```yaml
valueObjects:
  bankingInfo:
    storage: 'flatten'
    queryable: []
    protection:
      accountNumber:
        atRest: encrypted
        masking: { first: 0, last: 4 }
        unmask: { roles: [PayrollManager] }
```

- The member is named by its dotted path, `bankingInfo.accountNumber`, in `maskedProperties`, in an `x-unmask` enum and in the unmask decision. Masking it draws `MASKED_PROPERTIES_NOT_DECLARED` on an entity that declares no `maskedProperties`.
- **A write keeps the stored member** when the body leaves it empty or carries exactly the masked form a read returned, so a client can send back what it read. A granted `?unmask=` does not lift that check.
- **Only a declared `masking` masks.** An encrypted member with none reads in clear; the default mask of a top-level encrypted string does not apply here.
- **A list of value objects is still not masked**: `VALUE_OBJECT_MEMBER_MASKING_UNSUPPORTED` (WARNING). Embed one value object, or move the member to a top-level property.

Through `0.30.0` a member's `masking` was ignored, and measured on that jar nothing reported it. **Clients that displayed the full member start receiving the masked form after the regen.**

The disambiguation is the generator's own (`ProtectionDefinition.isSubKey` over the map's key set), and it has one sharp edge worth knowing: a value object with a **member actually named** `masking`, `rationale` or any other sub-key cannot use the per-member form, because that member's name makes the object parse as the scalar shape instead. Rename the member or declare the scalar form deliberately.

**Encrypting a flattened value object is an error while any column stays queryable.** This is a build failure, not a silent trade-off: `VALUE_OBJECT_ENCRYPTED_QUERYABLE` (FE-G28) fires when an encrypted usage site has a non-empty **effective** queryable set, because encryption turns those flattened columns into unfilterable ciphertext. The remedy the generator names is *set `queryable: []` at this usage site, or declare a blind index for the columns that must stay searchable.*

The trap is the word *effective*: the set is the usage site's `queryable` **if it declares one**, and the definition's `defaultQueryable` otherwise. So a usage site that declares no `queryable` at all inherits one and fails, and the fix is to declare `queryable: []` explicitly rather than to remove the key.

> **`validate` catches the inherited case from generator `0.16.0`.** Measured on a copy of `hello-orders`: a usage site declaring a non-empty `queryable` itself is reported on `0.14.0` and after it. An inherited `defaultQueryable` is not reported on `0.14.0`. Generator `0.15.0` reports it through a direct `$ref` embed only. `0.16.0` also reports it through a one-item `allOf` embed, the form this section uses (`clabonte/generator#2566`; measured on both). Still declare `queryable: []` at every encrypted usage site: it states what you meant instead of relying on the rule.

**The embed property is a second declaration site, and the usage site wins outright.** From generator `0.13.0` an `x-protection` on the entity's own embed property — `components.schemas.<Entity>.properties.<prop>`, where `x-classification` already sits — emits the same columns the usage-site form does. (A `protection` key under `x-value-object` on the value object's own schema is not one of the sites: the generator does not read it.) Where both declare, **the embed's block is discarded in full — not layered underneath**:

```yaml
Person:
  x-entity:
    valueObjects:
      residenceAddress:
        protection: { atRest: encrypted, rationale: ... }   # usage site — this one wins
  properties:
    residenceAddress:                 # embed — second declaration site
      allOf: [ { $ref: '#/components/schemas/PostalAddress' } ]
      x-classification: [pii]
      x-protection:
        line1: { atRest: hashed, rationale: ... }
        city:  { atRest: none,  rationale: ... }
```

Every member is `encrypted`; the embed's per-member map does not survive. So a usage site declaring a scalar over an embed that declared per-member nuance discards it — and can *weaken* protection at a site whose author believed they were inheriting. From generator `0.13.0` this is reported as `VALUE_OBJECT_PROTECTION_DECLARED_TWICE` (WARNING): declare protection at one site. The precedence itself is settled and intentional.

**Prefer the usage site even when it is the only declaration.** The embed form alone — `x-classification` plus `x-protection: { atRest: encrypted }` on an `allOf` embed of a value object whose members all have a sound canonical round-trip — **is** encrypted per member at generator `0.14.0`. Through `0.14.0` it was missing from `DATA_PROTECTION_AUDIT.md` whenever `x-entity.valueObjects` also listed the property with no `protection` of its own (for its `storage`, say); measured, the same embed with no `valueObjects` entry was audited. From generator `0.15.0` the audit lists it either way (`clabonte/generator#2417`). On `0.14.0`, `x-entity.valueObjects.<prop>.protection` is the form to use: it is the one the audit always sees.

> **The audit is coarser than the storage, deliberately.** A value object protected by a scalar usage-site declaration appears as **one row keyed by the embed property name** in both section 1 and the section 2 matrix of `DATA_PROTECTION_AUDIT.md`, while `0.13.0` encrypts **per member**. An assessor reading `residenceAddress | encrypted` is seeing a summary of several columns, not one.

**Storage Patterns**:

#### `collection_json`
- **Use**: Array of value objects stored as JSON
- **Database**: JSON/JSONB column containing array
- **Query Support**: Can query individual array elements
- **Example**: `tags: [{type: "loyalty", value: "gold"}]`

#### `single_json`
- **Use**: Single value object stored as JSON
- **Database**: JSON/JSONB column containing object
- **Query Support**: Limited, mainly for retrieval
- **Example**: `shippingPreferences: {method: "expedited", insurance: true}`

#### `flatten`
- **Use**: Value object properties as direct columns
- **Database**: Individual columns in parent table
- **Query Support**: Full SQL query capabilities
- **Example**: `effectiveDate`, `expirationDate` columns
- **Depth**: one nested value object at most. A value object at the third level (`Location.Geo.Point`) is `FLATTEN_NESTING_TOO_DEEP` (ERROR) from generator `0.19.0`. Through `0.18.0` it generated a mapping EF rejects at runtime. Store the outer value object as `single_json`, or move the third level's members onto the second.

#### `serialized`
- **Use**: Value object serialized as string/blob
- **Database**: TEXT/BLOB column
- **Query Support**: None (opaque storage)
- **Example**: JSON string, XML, binary data

#### `separate_table`
- **Use**: Value object in its own table
- **Database**: Separate table with foreign key
- **Query Support**: Full relational capabilities
- **Example**: Complex value objects with their own relationships

**Example**:
```yaml
Order:
  x-entity:
    type: aggregate
    valueObjects:
      tags:
        storage: 'collection_json'
        queryable: ['type', 'value']
        indexHints: ['type']
      validityWindow:
        storage: 'flatten'
        propertyPrefix: ''
      shippingPreferences:
        storage: 'single_json'
        queryable: false
      pricingDetails:
        storage: 'serialized'
        serializer: 'json'
```

### 2.2 x-legacy-names

**Purpose**: Lists a property's former names so that JSON already written under an old name still deserialises after a rename.

**Scope**: Applied to a **property** of a value object that is persisted as JSON — the `single_json`, `serialized` and `collection_json` storage modes (§2.1). A value object stored with `flatten` maps to real columns, where a rename is a database migration rather than a read-time concern.

**Optional**: Yes. Add it at the moment of the rename; it has no effect on a property that was never renamed.

**Schema**:

```yaml
deliveryWindow:
  type: string
  x-legacy-names: [deliverySlot, delivery_window]   # newest former name first
```

**Semantics**:

- The generated converter reads the **current** key first, then each legacy name **in the order listed**, then falls back to the type default. First hit wins, so a document carrying both an old and a new key resolves to the new one.
- The legacy hop is emitted **only** for a property that declares the extension. An un-renamed property's generated read is byte-identical to what it was before the extension existed.
- This is a read-path concern only. Writes always emit the current name, so a rewritten document drops the legacy key naturally.

**Validation rules**:

1. A legacy name MUST NOT match a **sibling property's current name** (`LEGACY_NAME_COLLIDES`). Two properties competing for one key makes the read order decide which wins, which is a coin flip dressed as a contract. Rename one of the two, or drop the entry.
2. A legacy name MUST NOT be the property's **own current name**, and MUST NOT repeat within the list (`LEGACY_NAME_REDUNDANT`). Both are no-ops that read as intent.

**Why the list is ordered**: successive renames accumulate. A property renamed twice carries both former names, and listing the most recent first means the common case — documents written since the last rename — resolves on the first legacy hop rather than the last.

> **Keep the entry after the data is migrated?** Only if old documents can still exist. Once every stored document has been rewritten under the current name, the entry is dead weight and its removal is safe; until then, removing it silently turns those properties into type defaults on read. There is no validation for this, because nothing in the spec knows what is in the database.

---

## 3. Authorization Extensions

### 3.1 x-roles

**Purpose**: Specifies which user roles can access an operation.

**Scope**: Applied to OpenAPI operations

**Schema**:
```yaml
x-roles: string[]  # Role names, each registered in info.x-roles
```

**Valid Roles**: The role values are **project-defined**, and the registry that
closes the set is **`info.x-roles`** — not a schema enum. Earlier revisions of
this section sent authors to `common/enums.yaml` and claimed the Spectral
validator enforced membership against it. Both halves were wrong, and following
them **disables** the enforcement; see `compatibility.md` §37.

```yaml
info:
  title: Hello Orders API
  version: "1.0.0"
  x-domains: { order: { title: Orders } }
  x-roles: [Admin, Manager, Customer, Authenticated]
```

**Who enforces what:**

| | Checks | Severity |
|---|---|---|
| generator `OPERATION_UNKNOWN_ROLE` | an `x-roles` member is not in `info.x-roles` | **ERROR** |
| generator `OPERATION_ROLE_REGISTRY_MISSING` | no `info.x-roles` at all — *"role membership validation disabled"* | WARNING |
| generator `OPERATION_MISSING_ROLES` | a secured operation declares neither `x-roles` nor `x-public`. From generator `0.15.0`, not under `authorization.mode: scopes` without `shadow` | **ERROR** |
| generator `OPERATION_MISSING_SCOPES` | from generator `0.15.0`, under `authorization.mode: scopes` without `shadow`: a secured operation declares no `x-scopes`, even if it declares `x-roles` | **ERROR** |
| generator `OPERATION_EMPTY_ROLES` / `OPERATION_INVALID_ROLE` / `OPERATION_INVALID_ROLES_FORMAT` | an empty list, an empty member, or a non-array | — |
| kit `specfuse-auth-roles-pascal` | the **shape** only: PascalCase identifiers | error |

The kit's Spectral deliberately does **not** bake in the closed value set — it
cannot know your roles. That is the one half a project may add as an overlay
(`rule-renames.yaml` records the pairing under `retained`). Membership itself is
the generator's job and needs no overlay, because `info.x-roles` lives in the
spec: same argument as `x-scopes` in §3.2, where both registries the grammar
references are in the document.

**Absence is not safety.** With no `info.x-roles` the membership rule turns
itself off and reports a WARNING; a typo'd or invented role then passes
`validate` silently. A schema enum named `Role` does **not** substitute for the
registry — nothing reads it for this purpose, and if no property is typed by it
the generator additionally reports it as `SCHEMA_UNREFERENCED` dead code.

**Registry family.** `info.x-roles` is one of three `info`-level registries, all
closed universes checked against by name: `info.x-domains` (§1.1, entity
domains), `info.x-roles` (here), and `info.x-pillars` (§14.2, pillar
ownership). `info.x-domains` and `info.x-roles` are separate vocabularies —
naming a role after a domain does not relate them.

**Recommended convention:** projects that distinguish pre-business-role flows (e.g., self-service signup, invitation acceptance, where the user has a valid auth token but no assigned role yet) should include an `Authenticated` role for that case.

**Anonymous operations do not declare roles at all** — that is `x-public`
(**§4.4**), which the generator reads, and which lives in §4 rather than here
because it is grouped with the AI-agent integration keys. An operation declaring
`x-public: true` must declare neither `x-roles` nor `x-scopes`. Look there before
inventing a `mode: public` of your own.

**Example**:
```yaml
paths:
  /customers:
    get:
      x-roles: [Admin, Manager]
    post:
      x-roles: [Admin]
```

#### The mapping form — roles that declare their grants

**From generator `0.14.0`**, `info.x-roles` has two authored shapes. The
sequence above names the roles and nothing else. A **mapping** of role name to
metadata names them *and* says which grants each one holds, so an operation's
`x-roles` can be checked against its `x-scopes` (§3.2):

```yaml
info:
  x-roles:
    Admin:         { superuser: true, grants: ["*"], description: Platform operator }
    Manager:       { grants: [customer.all, order.all] }
    Customer:      { grants: [order.read, customer.Customer.read, order.OrderLine.write] }
    Authenticated: { implicit: true, grants: [] }
```

| Key | Type | Meaning |
|---|---|---|
| `grants` | string[] | Scopes this role holds, in §3.2's grammar, or `"*"`. |
| `implicit` | boolean | Every authenticated principal holds this role without a claim. The scope-model counterpart of the `Authenticated` convention below. |
| `superuser` | boolean | Passes every coherence and runtime check regardless of its grants — a declared fact, replacing an `Admin`-by-name short-circuit. A role that is both `superuser` and `implicit` is `ROLE_IMPLICIT_SUPERUSER` (ERROR): every authenticated principal would pass every gate. From generator `0.15.0` it also decides who may send `If-Match: *`: a superuser role and a system caller only, every other caller gets `412` (`API_Handbook.md` §"Concurrency Control"). This applies whether or not the project generates an authorization runtime. |
| `delegable` | boolean | A role another role may grant. **Declared, not enforced** at `0.14.0`: it is published per role in the `role-grants.json` companion of `authorizationMatrix` (`Project_File.md` §11.5), and read by no validation rule and none of the generated C# `Authorization/` runtime files. Enforcement is planned generator-side (`FEAT-2026-0203`, `clabonte/generator#2180`). |
| `description` | string | Free text. Read by nothing. |

Every key is optional. **Membership validation is identical in both shapes**:
measured on a mapping-form copy of `hello-orders`, an operation listing an
undeclared `Ghost` is still `OPERATION_UNKNOWN_ROLE` (ERROR). The two shapes
differ only in what the mapping can additionally be checked for. A sequence is
not an error and is not deprecated; it simply declares no grants, so there is
nothing to compare.

> **Before `0.14.0`, do not author the mapping form.** Generator `0.13.0` and
> earlier read a map as *no registry at all*: `OPERATION_ROLE_REGISTRY_MISSING`
> (WARNING), and `OPERATION_UNKNOWN_ROLE` switches off — the "absence is not
> safety" failure above, reached by writing *more* configuration. See
> `compatibility.md` §43.

**How a grant covers a scope.** One shared `GrantMatcher` decides it, in
validation and in every generated runtime:

- a **domain** grant (`order.read`) covers every entity in that domain, including `order.Order.read`;
- an **entity** grant (`order.Order.read`) covers only that entity — never the domain-level scope `order.read`;
- `all` covers `read`, `write` and `delete`; **`delete` is disjoint from `write`**, as in §3.2;
- `unmask` covers `unmask` and `read`, and nothing but `"*"` or another `unmask` grant covers it: not `all`, `write` or `delete` (generator `0.31.0`, §1.5 "The `unmask` scope");
- `"*"` is the only wildcard and covers everything. `<domain>.*` is **not** a second spelling of `<domain>.all` — it is refused as `ROLE_GRANT_INVALID` (ERROR);
- segments match **case-insensitively**, because identity providers normalise scope case at introspection.

A principal's effective roles at runtime are its claimed roles plus every
`implicit: true` role.

**The coherence rules.** Ten codes, all category `DDD`, plus two for the `unmask` scope from generator `0.31.0` (§1.5). Their severity is set
by the project file's `authorization.mode` (`Project_File.md` §16): `scopes`
raises every WARNING row except the last two to ERROR.

| Code | Fires when | `roles` (default) | `scopes` |
|---|---|---|---|
| `ROLE_REGISTRY_SHAPE_INVALID` | `info.x-roles` is neither a sequence nor a mapping of role objects | ERROR | ERROR |
| `ROLE_IMPLICIT_SUPERUSER` | a role declares both `implicit: true` and `superuser: true`: every authenticated principal would pass every gate | ERROR | ERROR |
| `ROLE_GRANT_INVALID` | a grant is not `"*"` and not a well-shaped scope — `<domain>.*` included | ERROR | ERROR |
| `ROLE_GRANT_UNBOUND` | a grant's domain is not in `info.x-domains`, or its entity segment is not an `x-entity` of that domain | WARNING | ERROR |
| `OPERATION_SCOPE_UNBOUND` | the same, for an operation's `x-scopes` entry | WARNING | ERROR |
| `OPERATION_ROLE_LACKS_SCOPE` | a role in an operation's `x-roles` does not cover every scope that operation requires | WARNING | ERROR |
| `OPERATION_SCOPE_NOT_GRANTED` | an operation's scope that no role in its `x-roles` covers | WARNING | ERROR |
| `OPERATION_ROLE_UNLISTED` | a role **not** in an operation's `x-roles` (and neither superuser nor implicit) whose grants cover every scope the operation requires — admitted under `scopes`, refused under `roles`. Skipped when the operation's `x-roles` lists an implicit role | WARNING | ERROR |
| `ROLE_DEAD_GRANT` | a grant that covers no scope any operation requires, nor the `unmask` scope of an entity with a masked field. **A useless `unmask` grant is usually not reported**: `unmask` covers `read`, so on an entity with no masked field it still counts as live when some operation requires that entity's `read`. Measured at `0.31.0`: `order.OrderLine.unmask` is silent, `tenant.Tenant.unmask` (no operation reads `Tenant`) is reported | WARNING | WARNING |
| `SCOPE_UNHELD` | a required scope no non-superuser role covers (a superuser's `"*"` does not count; an operation listing only superuser roles is exempt) | WARNING | WARNING |

Every rule except `OPERATION_SCOPE_UNBOUND` is **inert on a sequence-form
registry** — no grants declared, nothing to compare — so adopting `0.14.0` adds
no coherence diagnostic to a sequence-form spec. Measured on `hello-orders`
(sequence form): no new authorization diagnostic, before or after the pin bump.
`OPERATION_SCOPE_UNBOUND` reads only `x-scopes` and `info.x-domains`, so it runs
on either shape, and it overlaps the kit's `specfuse-auth-scopes-registry`
(§3.2). Arazzo carries the same check for actors: `ARAZZO_ACTOR_LACKS_SCOPE`
mirrors `OPERATION_ROLE_LACKS_SCOPE`, under `authorization.mode: scopes` only
(`Arazzo_Handbook.md` §4.6 records its limits). It fires from generator
`0.15.0`, and it is **not** inert on a sequence-form registry: a role with no
grants covers no scope, so under `scopes` every scenario step whose operation
declares `x-scopes` fails. Measured: unmodified `hello-orders` with
`"authorization": {"mode": "scopes"}` passes on `0.14.0` and fails with three
`ARAZZO_ACTOR_LACKS_SCOPE` ERRORs on a build of generator main.

`OPERATION_ROLE_UNLISTED` is the one to read twice. The coherence target is
that an operation's `x-roles` **equals** the set of roles whose grants cover its
`x-scopes`. A listed role lacking a scope is one half of that; a role that holds
every scope but is not listed is the other, and it is exactly the divergence
switching to `mode: scopes` would turn into a behaviour change — under `roles`
the role is refused, under `scopes` it is admitted.

**Adopting it.** Author the mapping, keep `authorization.mode` at its default,
and work the WARNINGs down. Mark the operator role `superuser: true` and the
pre-business-role `implicit: true` before you regenerate an authorization
runtime: the generated handler passes a superuser — and an implicit role the
operation lists — **without** the tenant-resource check, which is what a
hand-written `Admin` short-circuit did. Skip it and the operator loses that
pass-through on regeneration, as a behaviour change rather than a build failure.
The generated `authorizationMatrix` Markdown artifact (`Project_File.md` §11.5)
renders, per operation, the declared roles beside the roles the grants say may
call it — the diff to read before turning `scopes` on.

The kit's Spectral says nothing about the mapping form; every check above is
the generator's, because each needs both registries and every operation at
once.

### 3.2 x-scopes

**Purpose**: Declares the OAuth scopes an operation requires.

**Scope**: Applied to OpenAPI operations.

**Schema**:
```yaml
x-scopes: string[]  # Array of scope names, each matching the grammar below
```

> **What reads it.** The kit's Spectral rules below own the grammar. The generator reads `x-scopes` in three ways, and all three are **WARNING-first unless the project opts into `authorization.mode: scopes`** (`Project_File.md` §16):
>
> 1. **Shape**, from generator `0.11.0`: `OPERATION_SCOPE_SHAPE_INVALID` (WARNING in either mode) checks segment count and the closed operation set, parsed right to left. It deliberately does **not** check casing.
> 2. **Registry binding and role coherence**, from `0.14.0`: `OPERATION_SCOPE_UNBOUND` (a domain outside `info.x-domains`, or an entity segment that is not an `x-entity` of that domain), and — when `info.x-roles` is in the mapping form — the coherence rules of §3.1, which check an operation's `x-roles` against the roles whose grants cover its scopes.
> 3. **Runtime**, from `0.14.0`: under `authorization.mode: scopes` a generated C# controller carries `[ScopesRequired("<scope>", …)]` instead of `[RoleRequired(…)]`. Under the default `roles` mode `x-scopes` changes no generated code. From generator `0.15.0`, `scopes` without `shadow` also makes `x-scopes` the key a secured operation must declare: `OPERATION_MISSING_SCOPES` (ERROR) replaces `OPERATION_MISSING_ROLES` there (§3.1), so the generator no longer requires `x-roles`. Through `0.14.0`, `OPERATION_MISSING_ROLES` fired in every mode, so a scopes-mode spec kept a role list on every operation that decided nothing at runtime.
>
> Through `0.13.0` only (1) existed, and `compatibility.md` §28's *"read by nothing"* was measured on `0.5.8` and `0.9.0`, before it. The kit is **stricter than the jar** on two points and that is deliberate: `specfuse-auth-scopes-shape` is an `error` and checks casing; `specfuse-auth-scopes-registry` is an `error` where `OPERATION_SCOPE_UNBOUND` is a WARNING under the default mode. See `compatibility.md` §43.

#### The grammar

```
<domain>[.<Entity>].<operation>
```

| segment | casing | drawn from | required |
|---|---|---|---|
| `<domain>` | kebab-case | a key of `info.x-domains` | yes |
| `<Entity>` | PascalCase | a schema carrying `x-entity` | no |
| `<operation>` | lowercase | `read` \| `write` \| `delete` \| `all`; in a role's grants also `unmask` (generator `0.31.0`) | yes |

```yaml
order.read                    # domain-level  — every entity in `order`
order.Order.read              # entity-level  — the Order aggregate only
work-orders.WorkOrder.write   # kebab domain, PascalCase entity
```

A scope grants at **domain level** (two segments) or **entity level** (three). Use entity level when the operation acts on one entity, and domain level when it spans several — a cross-entity search, a report, a domain-wide administrative action.

**Parse from the right, and count segments.** The last segment is always the operation, drawn from a closed set; two segments is domain-level, three is entity-level. The casing convention is enforced and worth keeping — each segment announces which registry it came from — but it is **not** what distinguishes the two forms. Some identity providers normalise scope case at token introspection; where that happens, `order.Order.read` and `order.order.read` collapse into one string, and anything that resolved on case would then resolve the collapsed form differently from the authored one. Segment counting survives it.

#### The operations

| operation | means |
|---|---|
| `read` | retrieve |
| `write` | create and modify |
| `delete` | remove |
| `all` | `read` + `write` + `delete` |
| `unmask` | reveal the entity's masked fields, and `read`. **Granted to a role, never required by an operation** (generator `0.31.0`) |

**`delete` is disjoint from `write`, not a subset of it.** That is the point of separating them: destruction is not modification, and edit-without-delete is the split projects most often want. If `write` implied `delete` there would be no way to express it.

**`all` is a scope worth *granting*; it is almost never a scope worth *requiring*.** An operation performs one action, so `x-scopes: [order.all]` on a `GET` demands delete rights in order to read. Declare the operation's actual action. Requiring `all` at an endpoint is a WARNING (`specfuse-auth-scopes-all-on-operation`), not an error — a deliberately broad administrative endpoint is a real if rare case — and declaring `all` alongside a narrower sibling on the same operation is reported more sharply, because the narrower entry grants nothing extra and a later attempt to narrow that operation will silently fail to narrow it.

**`unmask` is a grant, not a requirement (generator `0.31.0`).** Every entity with a masked field has the scope `<domain>.<Entity>.unmask` without anyone declaring it, and the generated server checks it only when `?unmask=` names a field. So it goes in a role's `grants`, and naming it in an operation's `x-scopes` is an error twice over: `OPERATION_SCOPE_UNMASK_DECLARED` from `validate` and `specfuse-auth-scopes-shape` from the lint. `all` leaves it out deliberately. Who needs it, what each authorization mode does and the findings are in §1.5, "The `unmask` scope".

#### There is no `admin.*` prefix

Earlier revisions documented `admin.{resource}.{action}`. It is **removed**. A scope answers *what*, and a prefix naming a principal answers *who* — mixing them gives two half-answers to authorization with no defined precedence between them. "Who" already has a home: `x-roles` (§3.1), which is generator-enforced and validated against `info.x-roles`.

An operation that used `admin.templates.write` declares:

```yaml
x-roles:  [Admin]
x-scopes: [template.Template.write]
```

#### Validation rules

| rule | severity | enforces |
|---|---|---|
| `specfuse-auth-scopes-shape` | error | segment count, the closed operation set (`unmask` is refused, with its own message), kebab-case domain, PascalCase entity, and that a domain is not named for an operation |
| `specfuse-auth-scopes-registry` | error | the domain segment is a member of `info.x-domains`; the entity segment names an `x-entity` schema **whose `x-entity.domain` equals the domain segment** |
| `specfuse-auth-scopes-all-on-operation` | warn | `all` required at an endpoint, and `all` declared alongside a narrower sibling |

The second half of the registry rule is the one that pays. A scope that keeps naming the domain an entity used to live in stays syntactically perfect and silently wrong. From generator `0.14.0`, `OPERATION_SCOPE_UNBOUND` reports the same case at generate time, as a WARNING unless the project runs `authorization.mode: scopes`; the lint is the one that fails the build in the editor.

Unlike `x-roles`, this needs **no project overlay**: both registries the grammar references — `info.x-domains` and `components.schemas` — live in the spec, so the kit can enforce the whole contract on its own.

**Example**:
```yaml
paths:
  /customers:
    get:
      x-roles:  [Admin, Manager]
      x-scopes: [customer.Customer.read]
    post:
      x-roles:  [Admin]
      x-scopes: [customer.Customer.write]
  /orders/{orderId}:
    delete:
      x-roles:  [Admin]
      x-scopes: [order.Order.delete]
  /orders:search:
    post:
      # Spans several entities in the domain, so it grants at domain level.
      x-roles:  [Admin, Manager]
      x-scopes: [order.read]
```

**Migrating an existing project.** Every value changes: the old convention keyed the first segment on a **tag** (`customers.read`), and tags are many-to-one against domains, so an old scope cannot be mechanically resolved to an owner — `customers.read` does not tell you whether the domain is `customer` or `crm`. Rewrite them against `info.x-domains` rather than by find-and-replace. For a large corpus, turn the rules on with `scripts/spectral-ratchet.py` (see `schemas/README.md`) so inherited violations do not block every PR while the sweep runs.

### 3.3 x-kiosk-session

**Purpose**: Declares that an operation is reachable by a **kiosk-session principal** — a shared device signed in under its own authentication scheme rather than as a person.

**Scope**: Applied to OpenAPI operations. Read by the generated C# authorization runtime (`authorizationRuntime`, `Project_File.md` §11.1), from generator `0.14.0`, and validated from generator `0.15.0` (below). `extensions --format json` does not list it; it publishes `x-entity`, `info`-level and, from `0.15.0`, enum-level keys only.

**Schema**:
```yaml
x-kiosk-session: true   # boolean; absent means false
```

**What it does.** The generated `KioskSessionPolicy` is an allowlist of every operation declaring `x-kiosk-session: true`. `RoleAuthorizationFilter` (and, in `scopes` mode, `ScopeAuthorizationFilter`) checks it **before** the role or scope check: a principal whose `ClaimsIdentity.AuthenticationType` equals `authorization.kioskSession.scheme` (`Project_File.md` §16), calling an operation outside the allowlist, gets `403`, fail-closed.

**Flag each operation, not each path (generator `0.22.0`, security fix).** From `0.22.0` the filters ask `IsAllowed(httpMethod, routeTemplate)` and `IOperationAuthorizer` asks `IsOperationAllowed(operationId)`, so the decision is per operation. Through `0.21.0` the allowlist held route templates: flagging `GET /messages/{messageId}` also admitted `PATCH` and `DELETE` on the same path. Now a method that shares a flagged operation's path is refused unless it is flagged itself, and a `HEAD` on a flagged `GET` route is refused. Flag every operation the kiosk app calls. A host that implements `IKioskSessionPolicy` by hand must add the two new members; `IsAllowed(routeTemplate)` remains, template-level and unused by generated code.

**It is inert until the scheme is declared.** With no `authorization.kioskSession.scheme`, no principal is ever recognised as a kiosk session, and the generated policy allows every route. Measured on a `hello-orders` copy with `x-kiosk-session: true` on `getCustomer`: without the scheme `KioskSessionPolicy.IsAllowed` returns `true` unconditionally; with `scheme: KioskSession` the filter tests `AuthenticationType == "KioskSession"` and the allowlist holds exactly that operation's route.

**Not a role.** It narrows what a kiosk session can reach; it grants nothing. The operation still needs `x-roles` (and `x-scopes`) that admit the kiosk principal's role. A kiosk-status check (a deactivated device) belongs in a host-implemented `IPrincipalPolicy`, which the generated runtime evaluates before any role logic.

**Validation** (generator `0.15.0`, `clabonte/generator#782`). Two ERRORs, both measured on a `hello-orders` copy; neither changes a generated byte.

| Code | Fires when | Seen by |
|---|---|---|
| `KIOSK_SESSION_INVALID_VALUE` | the value is anything but the literal boolean `true` — `"true"`, `1`, **and `false`**. The runtime reads the flag as exactly `true`, so any other value silently leaves the operation off the allowlist. To exclude an operation, omit the key. | `validate <spec>`, `validate <project.json>`, `generate` |
| `KIOSK_SESSION_ROLE_UNSATISFIABLE` | an operation flagged `true` whose `x-roles` does not list the kiosk principal's role, compared ignoring case — including an operation with no `x-roles` at all. The kiosk check runs before the role gate, not instead of it, so every kiosk call to that operation would be `403`. | `validate <project.json>` and `generate` only |

The second rule is **armed by `authorization.kioskSession.role`** in the project file (`Project_File.md` §16), the role the kiosk principal carries. A project that declares no role gets only the value rule, and `validate <spec.yaml>` never sees the role, because it reads no project file. The role arms the rule with or without `kioskSession.scheme`. Measured with `role: customer` against operations whose `x-roles` list `Customer`: silent. Generator `0.14.0` reports neither code, and its project loader drops the unknown `role` key without complaint.

**No kit Spectral rule.** The value rule is a one-line check, but the generator makes it on the spec itself, and the role rule needs the project file, which lint never reads.

---

## 4. AI Agent Integration Extensions

### 4.1 x-ai-safe

> **⚠ Nothing reads this extension. Do not gate anything on it.**
>
> `x-ai-safe` appears nowhere in the generator: zero occurrences of the key and zero of any `aiSafe` identifier across the source, against controls in the same search that find `x-public` and `x-manual` in three files each. No kit Spectral rule enforces it either. **An operation marked `x-ai-safe: true` is not gated by anything** — declaring it produces a document that reads like a safety control and is not one, which is worse than declaring nothing.
>
> The live mechanism for the same question is **`x-effects`** (§4.7), from generator `0.24.0`. It sits on the operation, and the generator derives from it whether a call needs a human's confirmation. It replaces `x-mcp.safeForAutoInvoke`, which is retired (`Arazzo_Handbook.md` §4.8).
>
> The key is documented here rather than deleted because retiring an extension is the generator's call, not the kit's (`compatibility.md` §23). Until that answer arrives, treat this section as a record of what the key was meant to mean.

**Purpose**: Marks operations as safe for autonomous AI agent execution.

**Scope**: Applied to OpenAPI operations

**Schema**:
```yaml
x-ai-safe: boolean  # Default: false for write operations, true for read operations
```

**Usage**: AI agents can execute operations marked as `x-ai-safe: true` without human approval — **as an intent expressed to human readers only**. No generated code and no lint rule enforces it.

### 4.2 x-batch-operation

**Purpose**: Identifies operations that support batch processing.

**Scope**: Applied to OpenAPI operations

**Schema**:
```yaml
x-batch-operation:
  maxItems: number     # Maximum items per batch
  atomicity: string    # "all-or-nothing" | "partial-success"
  supports: string[]   # Supported batch features
```

**Example**:
```yaml
paths:
  /customers:batch:
    post:
      x-batch-operation:
        maxItems: 100
        atomicity: "all-or-nothing"
        supports: ["validateOnly", "dryRun"]
```

### 4.3 x-idempotency-support

**Purpose**: Indicates operations that support idempotency keys.

**Scope**: Applied to OpenAPI operations (typically POST)

**Schema**:
```yaml
x-idempotency-support:
  required: boolean    # Whether idempotency key is required
  keyHeader: string    # Header name (default: "Idempotency-Key")
  ttl: string         # Time-to-live for idempotency keys
```

### 4.4 x-public

**Purpose**: Marks an endpoint as anonymous-access (no authentication required). Opt-in opposite of the default authenticated-by-default policy.

**Scope**: Applied to OpenAPI operations

**Schema**:
```yaml
x-public: boolean   # true = anonymous; default: false (authenticated)
```

**Rules**:
- When `true`, the endpoint must NOT declare `x-roles` or `x-scopes` (the role/scope checks are bypassed).
- Use sparingly — typical cases are health probes, public discovery endpoints, and invitation-acceptance flows where a magic-link token (not a session) is the entry credential.

### 4.5 x-manual

**Purpose**: Skips automatic service-implementation emission for an operation. The generator still emits the controller, route, and DTO bindings, but the service layer is hand-written by the consumer.

**Scope**: Applied to OpenAPI operations

**Schema**:
```yaml
x-manual: boolean   # true = consumer provides the service implementation; default: false
```

**Use cases**: operations whose business logic is too custom for template-driven scaffolding (e.g., complex aggregation queries, third-party integration handlers, legacy code-path wrappers).

### 4.6 x-default

**Purpose**: Declares default values for properties or enum entries that the generator uses when emitting fakes, fixtures, or initial values.

**Scope**: Applied to OpenAPI schema properties or enum values

**Schema**:
```yaml
x-default: <any>   # Literal default value matching the property's type
```

**Relationship with OpenAPI `default` — on an enum schema, declare both.** OpenAPI Generator does not reliably pick up `default` alone on an enum, so the two keywords must appear together and carry the same value. Declaring `default` without `x-default` is an error (`ENUM_MISSING_X_DEFAULT`):

```yaml
# CustomerStatus.yaml
type: string
description: Lifecycle status of a Customer.
default: active
x-default: active      # must match `default`
enum: [active, inactive, suspended]
```

**A required enum property needs one.** An entity with a required enum property and no default has no defined state at creation, which is an error (`REQUIRED_ENUM_MISSING_DEFAULT`). Either give the enum a default as above, or make the property required in the `New{Entity}` schema so the client must supply it. Suppress deliberately with `x-skip-default-validation: true` on the property. That marker is also the only exit for a value copied from a related row at creation. From generator `0.15.0`, declare where the value comes from with `x-copied-from` (§1.10) as well — measured, `x-copied-from` alone does not satisfy `REQUIRED_ENUM_MISSING_DEFAULT`. See `compatibility.md` §40.

**Where it goes.** On the **enum schema**, not beside the `$ref` that points at it — OpenAPI 3.0 ignores keywords declared as siblings of `$ref`, so a default written next to the reference is silently dropped. **Nothing reports it, so check it by eye:** move the `default` to the enum schema and add a matching `x-default` there. Earlier versions of this section named `ENUM_PROPERTY_LEVEL_DEFAULT_IGNORED` (WARNING) as the check. It never fired on a spec file, because `validate` resolves every `$ref` before the rule runs, and generator `0.15.0` removes it. A suppression keyed on the code is inert. If the two keywords on the enum schema are present but disagree, that is `ENUM_DEFAULT_MISMATCH`.

Outside enum schemas, prefer the standard `default` keyword on its own. Use `x-default` alone for cases the standard keyword does not cover — e.g. a value the generator should use for test data without declaring it as a schema-level default.

**What `default` means next to `required`** — including the `readOnly` case, where it becomes a persistence default rather than a client-side suggestion — is `API_Handbook.md` §1.9. The three diagnostics above are the enum-specific enforcement of that rule.


### 4.7 x-effects

**Purpose**: Declares what a write does beyond its own row, so the generator can derive whether a call needs a human's confirmation and how far it reaches. From generator `0.24.0`.

**Scope**: A write operation. On a GET it is an error (`X_EFFECTS_ON_READ`): a read has no effects to declare.

**Required**: No, but a write declaring none fails closed: it requires confirmation and is `destructiveHint: true`.

```yaml
patch:
  operationId: cancelBooking
  x-effects:
    reversibility: compensable
    externalEffects: [email]
    compensatedBy: reinstateBooking
```

| Key | Required | Values |
|---|---|---|
| `reversibility` | Yes | `reversible`, `compensable`, `irreversible` |
| `externalEffects` | Yes, `[]` when there are none | `dataExport`, `email`, `inAppNotification`, `payment`, `physicalDevice`, `push`, `sms`, `thirdParty` |
| `compensatedBy` | On `compensable` only | The `operationId` that undoes this one |
| `requiresConfirmation` | No | Only `true`. It can add a confirmation, never remove one. |

**These facts hold for any caller**, whether an agent, a worker or a person in the app. That is why they live on the operation and not in the MCP manifest: enforcement inputs belong on the operation, presentation inputs in the manifest.

**Getting the values right:**

- **`reversibility` describes the business effect, not the database row.** A soft-deleted row that already sent notifications is `irreversible`. An update that changes one row and notifies every assignee is not low risk, whatever its structure suggests.
- **For an operation that starts an asynchronous job (a `202`), classify the job's eventual effect**, not the acknowledgment. Authors often get this case wrong.
- **`compensatedBy` is caller-relative.** It says an inverse exists in the system, not that this caller may invoke it. Where the caller cannot, the operation counts as `irreversible` for them. This only ever escalates.
- **`externalEffects: []` is a statement; leaving the key out is not.** The empty list is the reviewable "no effects" declaration, like `aiAccess: { operations: [] }`. `inAppNotification` stays inside your system. Everything else cannot be recalled, including `physicalDevice`: a corrective push may never reach an offline device.
- **Do not recompute the derivation in another consumer.** That is how an advertised hint and an enforced gate drift apart. Spectral does not check `x-effects` either; the generator owns it.

**What the generator derives** (C#, rendered on each `OperationDescriptor` when a group registers `authorizationRuntime`):

- `RequiresConfirmation`: `requiresConfirmation: true`, or `irreversible`, or any external effect other than `inAppNotification`, or `compensable` beyond `self`, or a write with no `x-effects`.
- `BlastRadius`: `self` for a `/me/` segment or `x-self-scoped`; otherwise the `tenancy` tier the target entity is or reaches through `belongsTo`, the widest when it reaches both; otherwise `platform`, including when the project declares no `tenancy`.
- `ReadOnlyHint` (GET), `DestructiveHint` (false for a GET and for a `reversible` write with `externalEffects: []`, true for every other write) and `IdempotentHint` (GET, PUT, DELETE).

| Code (all ERROR) | Fires when |
|---|---|
| `X_EFFECTS_UNKNOWN_KEY` | A key outside the table above |
| `X_EFFECTS_REVERSIBILITY_INVALID` | Absent, or outside the three values |
| `X_EFFECTS_EXTERNAL_EFFECTS_MISSING` | `externalEffects` is absent |
| `X_EFFECTS_EXTERNAL_EFFECT_UNKNOWN` / `X_EFFECTS_EXTERNAL_EFFECT_DUPLICATE` | A value outside the set, or listed twice |
| `X_EFFECTS_COMPENSATED_BY_MISSING` | `compensable` without `compensatedBy` |
| `X_EFFECTS_COMPENSATED_BY_FORBIDDEN` | `compensatedBy` on an operation that is not `compensable` |
| `X_EFFECTS_COMPENSATED_BY_UNRESOLVED` | It names no `operationId` in the spec |
| `X_EFFECTS_REVERSIBLE_ESCAPING_EFFECT` | `reversible` with an effect other than `inAppNotification` |
| `X_EFFECTS_REQUIRES_CONFIRMATION_NOT_TRUE` | `requiresConfirmation` is anything but `true` |
| `X_EFFECTS_ON_READ` | Declared on a GET |

---

## 5. Operation Categorization Extensions

### 5.1 x-operation

**Purpose**: Defines operation categories and code generation hints for proper service pattern selection.

**Scope**: Applied to operation objects (GET, POST, PUT, PATCH, DELETE)

> **⚠ `codeGenHints` is read by nothing. Do not rely on it.**
>
> The generator parses all four hints — `cacheable`, `auditRequired`, `eventEmission`, `transactional` (plus the undocumented `async`) — into fields on its operation definition, and the category defaults below are applied the same way, but **no generator code or template reads those fields**. Declaring `cacheable: true` caches nothing, `auditRequired: true` logs nothing, `eventEmission: true` emits nothing and `transactional: true` opens no transaction; the spec lints and validates clean either way. Treat the block as a note to human readers. Caching design is tracked in `clabonte/generator#2173`.
>
> **Only four categories exist**: `aggregate`, `coordination`, `resource`, `query`. `reference`, `admin` and `discovery` were removed in generator `0.5.4` and are now a hard error (`compatibility.md`, kit `v0.5.4` row); they are kept below, struck through, only so older specs can be read. The "Code Generation" and "Patterns" lists describe design intent, not generated artifacts: what the category actually drives is operation resolution, whether an application service is generated, and the `QUERY_MUST_BE_GET` / `COORDINATION_NOT_GET` checks.

**Schema**:
```yaml
x-operation:
  type: object
  required: [category]
  properties:
    category:
      type: string
      enum: [aggregate, coordination, resource, query]  # reference, admin, discovery: removed in generator 0.5.4
      description: Operation category for code generation patterns
    webhook:        # generator 0.31.0
      type: boolean
      default: false
      description: An external provider calls this operation; leave it out of every generated client
    codeGenHints:   # read by nothing — see the banner above
      type: object
      properties:
        cacheable:
          type: boolean
          default: false
          description: Whether this operation should be cached
        auditRequired:
          type: boolean
          default: false
          description: Whether this operation requires audit logging
        eventEmission:
          type: boolean
          default: false
          description: Whether this operation should emit domain events
        transactional:
          type: boolean
          default: false
          description: Whether this operation requires transaction management
```

**`webhook: true` — an operation only an external provider calls (generator `0.31.0`).** Set it on a receiver that Stripe, SendGrid or another provider posts to. Every generated client then leaves the operation out: the Dart package, the TypeScript package and the C# `apiClient` / `apiClientFake` (logged as `csharp-client-webhook-receiver`). A tag holding only webhook receivers gets no client file. **The server is unchanged**: controller, service, functional tests and Markdown docs still generate, and the body's schema is still a DTO.

```yaml
/webhooks/stripe:
  post:
    x-operation: { category: coordination, webhook: true }
```

- **Nothing changes until you mark an operation.** The generator never guesses: `x-public: true` with `security: []` describes a public endpoint as well as a webhook.
- After marking one, delete any call site, override or fake of it in client code; it no longer compiles against the regenerated client.
- It declares who calls the operation, not how the call is authenticated. There is still no vocabulary for the provider's signature (`clabonte/generator#2169`).
- **Pin first.** `0.30.0` refuses the key with `INVALID_EXTENSION_KEY` (ERROR). Measured. `extensions --format json` does not list it.

**Operation Categories**:

- **`aggregate`**: Standard CRUD operations within aggregate boundaries
  - Code Generation: AggregateService, DomainEvents, ValidationRules, BusinessLogic
  - Patterns: CommandHandler, EventSourcing, UnitOfWork
  - Examples: `POST /tenants/{tenantId}/customers`, `PATCH /tenants/{tenantId}/settings`

- ~~**`reference`**: Read-only operations on system-wide reference data~~ — **removed in generator `0.5.4`; use `query` (a GET).** No cache layer or read-through pattern was ever generated for it.
  - Examples: `GET /catalogs`, `GET /catalogs/{catalogId}`

- **`coordination`**: Operations that coordinate across multiple aggregates
  - Code Generation: ApplicationService, Orchestrator, Saga
  - Patterns: ProcessManager, Workflow, CrossAggregateQueries
  - Examples: `GET /templates/preview`, `POST /onboarding/setup`

- **`resource`**: Direct access to individual resources regardless of aggregate context
  - Code Generation: ResourceService, DirectAccess, SimpleValidation
  - Patterns: CRUD, ResourceManager, AccessControl
  - Examples: `GET /attachments/{attachmentId}`, `PATCH /attachments/{attachmentId}`

- ~~**`admin`**: Administrative operations with elevated permissions~~ — **removed in generator `0.5.4`**; gate the operation with `x-roles`/`x-scopes` instead
  - Code Generation: AdminService, AuditLogger, ElevatedPermissions
  - Patterns: AdminCommand, SystemOperation, ComplianceTracking
  - Examples: `POST /admin/templates`, `DELETE /admin/templates/{templateId}`

- ~~**`discovery`**: Public-facing discovery and search operations~~ — **removed in generator `0.5.4`; use `query`**
  - Code Generation: QueryService, SearchEngine, PublicAPI
  - Patterns: ReadModel, SearchIndex, PublicEndpoint
  - Examples: `GET /catalogs/items?category=foo`, `GET /tenants?region=us-east`

- **`query`**: Computational operations that process input parameters to generate derived data
  - Code Generation: QueryProcessor, ComputationEngine (nothing is cached — see the banner)
  - Patterns: QueryHandler, Calculator, Preview, Projection
  - Examples: `GET /templates/preview`, `GET /reports/analytics`, `GET /calculations/pricing`

**Default Values by Category** (applied to fields nothing reads — see the banner):
```yaml
aggregate:
  cacheable: false, auditRequired: true, eventEmission: true, transactional: true
coordination:
  cacheable: false, auditRequired: true, eventEmission: true, transactional: true
resource:
  cacheable: false, auditRequired: true, eventEmission: false, transactional: true
query:
  cacheable: true, auditRequired: false, eventEmission: false, transactional: false
```

**Automatic Categorization (when x-operation is not present)**:

The code generator will automatically categorize operations using the following logic:

1. **Aggregate Category**: If an aggregate can be derived from the HTTP verb + path parameters + response schemas combination
   - Derivation: Path structure analysis (`/tenants/{tenantId}/customers` → Tenant aggregate)
   - Response schema analysis (schemas with `x-entity.type: aggregate`)
   - Examples: Most CRUD operations within aggregate boundaries

2. **Resource Category**: If an entity can be derived from the HTTP verb + path parameters + response schemas combination
   - Derivation: Individual resource access patterns (`/attachments/{attachmentId}`)
   - Response schema analysis (schemas with `x-entity.type: entity`)
   - Examples: Direct resource access operations

3. **Error**: If neither aggregate nor entity can be derived, the code generator will throw an error requiring explicit categorization

**Usage Examples**:

```yaml
# Minimal specification (uses defaults)
get:
  x-operation:
    category: query
  # Defaults recorded: cacheable=true, auditRequired=false, eventEmission=false, transactional=false (read by nothing)

# Override specific hints
post:
  x-operation:
    category: coordination
    codeGenHints:
      cacheable: true  # Accepted, read by nothing — this caches nothing

# Automatic categorization (no x-operation specified)
patch:
  # Code generator will:
  # 1. Analyze path: /tenants/{tenantId}/settings
  # 2. Detect Tenant aggregate from path structure
  # 3. Automatically assign category: aggregate
  # 4. Apply aggregate defaults
```

**Integration with Existing Extensions**:
- Works with `x-entity` metadata for aggregate/entity detection
- Leverages HTTP verb semantics for read-only operation detection

### 5.2 x-stream — a streamed response (generator `0.19.0`)

**Purpose**: Marks a response as a stream of items (Server-Sent Events or JSON Lines) rather than one body. `schema` then describes **one item**.

**Scope**: A response **Media Type Object**, under `text/event-stream` or `application/jsonl`, on a 2xx response, alone in that response's `content`.

```yaml
content:
  application/jsonl:
    x-stream: {}                 # exactly {}: no options exist yet
    schema: { $ref: "#/components/schemas/ReportRowItem" }   # one object item, not an x-entity
```

It is a media-type extension, so `extensions --format json` lists it under a top-level `media-type` key, not under `x-entity`. Validated at `0.19.0`, not generated yet: a correct declaration draws one `STREAM_NOT_YET_GENERATED` (WARNING). Rules, the seven ERRORs and caveats: `API_Handbook.md` §1.10. Kit lint: `specfuse-xstream-declaration`.

---

## 6. Event Emission Extensions

### 6.1 x-emits

**Purpose**: Declares which events a write operation publishes on success. Creates a bidirectional link with AsyncAPI message specifications.

**Scope**: All write operations (POST, PUT, PATCH, DELETE)

**Required**: Yes — every write operation declares `x-emits`. A write that deliberately publishes nothing declares `x-emits: []`, with a YAML comment saying why (below).

```yaml
post:
  operationId: submitOrder
  x-emits:
    - event: Order.Submitted
      description: Emitted when the order is successfully submitted
```

**Schema**:

| Field | Required | Type | Description |
|-------|----------|------|-------------|
| `event` | Yes | string | Event identifier in `{Entity}.{Action}` format. Must match the `x-label` of an AsyncAPI message. |
| `description` | No | string | Human-readable description of when/why this event is emitted |

**Format**: The `event` value uses the same `{Entity}.{Action}` format as the AsyncAPI message `x-label`. The link is **one-directional** OpenAPI → AsyncAPI:
- **OpenAPI** → `x-emits: [{event: Order.Submitted}]` on the write operation declares what events it publishes
- **AsyncAPI** → the matching message file declares `x-label: {entity: Order, action: Submitted}`. The AsyncAPI side carries no reverse pointer; the cross-spec validator computes it.

**Multiple events**: An operation may emit multiple events:
```yaml
x-emits:
  - event: Order.Submitted
    description: Order status changed to submitted
  - event: Order.ItemsLocked
    description: All line items in the order are locked from edits
```

**Deliberately silent writes**: An empty list declares that the write publishes nothing, on purpose:
```yaml
post:
  operationId: logCallNote
  # Deliberately silent: recorded in the in-transaction audit table, not published.
  x-emits: []
```
- `x-emits: []` is a decision; an absent `x-emits` is an undeclared write. They are not interchangeable.
- The accompanying YAML comment is mandatory: it documents why the write is silent so a reviewer can verify the declaration, as for `x-self-scoped` (§7.6). Nothing enforces its presence.
- Kit Spectral `specfuse-emits-required-on-writes` is an `error` using `truthy` on the field: an empty list passes, and `x-manual: true` is not exempt.
- Generator `WRITE_OPERATION_MISSING_X_EMITS` (`0.14.0`) is a WARNING that checks only that the key is present, so `[]` passes; it skips `x-manual: true` operations. It has no exemption by `x-operation.category` or path, and it does not report how many writes are declared silent (requested: `clabonte/generator#2415`).
- See `AsyncAPI_Handbook.md` §6.3 for the open question on read-only `POST`s such as `:search`.

**Code generation impact**:
- The code generator wires up event publishing in the API layer (outbox pattern)
- Each event in `x-emits` generates a publish call at the end of the successful operation
- The Label is set to `{Entity}.{Action}` per the AsyncAPI Label convention (two segments only — tenancy lives in envelope ApplicationProperties)

**The first label also decides the response type of a child create.** When a write's request body is an `x-entity`'s `New*`, its **first** `x-emits` label names that body entity, and the URL's aggregate is a different entity, the generator treats the operation as acting on the body entity. Its domain service returns the child, and every generated surface — controller, mapper, every client — returns the child too, whatever the spec's 2xx says. `hello-orders`' `addOrderLine` is that shape: `POST /orders/{orderId}/lines`, body `NewOrderLine`, first label `OrderLine.Created`, `201` → `OrderLine`.

From generator `0.15.0`, a 2xx that declares the **URL aggregate** instead is `OPERATION_RESPONSE_TYPE_OVERRIDDEN` (ERROR), on `validate <spec>`, `validate <project.json>` and `generate`. Measured on a `hello-orders` copy with `addOrderLine`'s `201` changed to `Order`: `0.14.0` validates it clean; the `0.15.0` candidate refuses it, at `validate` and at `generate` (*"declares its 201 response as 'Order', but every generated surface returns 'OrderLine'"*). With the first label changed to `Order.Updated`, the same `201: Order` is not reported, because the operation is no longer re-pointed. **Fix: declare the emitted type as the response schema.** Generated output does not change; only the spec stops contradicting it. A re-pointed operation whose 2xx declares no schema is not reported. `API_Handbook.md` §1.8 states the same rule from the endpoint side.

**Cross-spec validation**:
- The structure validator checks that every `x-emits.event` has a matching AsyncAPI message with the same `x-label`
- The validator computes the reverse lookup (AsyncAPI message → OpenAPI emitters) from the same `x-emits` declarations — informational only, since events may also be published by `on-*`/`run-*` workers

**Arazzo cross-reference**: Arazzo scenarios use a related but structurally different mechanism — `x-async.emit` (nested under the step-level `x-async` extension) — to assert that a step publishes events. Both use the same `{Entity}.{Action}` event identity format, but they serve different purposes: `x-emits` on an OpenAPI operation is a **declaration** ("this operation publishes these events"), while `x-async.emit` on an Arazzo step is an **assertion** ("this step should produce these events during test execution"). Do not use top-level `x-emits` in Arazzo files. See §13.2 `x-async`.

### 6.2 x-aggregate-id

**Purpose**: Overrides the aggregate-ID property derivation when the payload's first required scalar isn't the right field. Maps to `aggregateIdProperty` + `aggregateIdType` in the rewritten event record.

**Scope**: AsyncAPI message payloads (or OpenAPI request DTOs feeding event emission)

**Schema**:
```yaml
x-aggregate-id: <propertyName>   # Name of the payload property to use as the aggregate ID
```

**When to use**: when the default derivation (first required scalar) picks the wrong property. For most events, the default is correct (the first required field is the aggregate ID). Use this extension only to override.

### 6.3 x-context-justification

**Purpose**: Required free-text rationale on operations that include a `Context` block in their event payload (per the project's event contract). Documents why transient metadata is being attached.

**Scope**: Applied to OpenAPI operations whose `x-emits` event payloads carry a `context` property

**Schema**:
```yaml
x-context-justification: string   # Free-text rationale; ≥ 40 chars
```

**Rules**:
- Required whenever the operation emits an event whose payload includes `context`.
- Validator group H rules enforce both presence and minimum length.
- The justification is preserved in generated doc-comments and the event audit trail.

---

## 7. Documentation and Test-Seed Extensions

### 7.1 x-business-rules

**Purpose**: Documents business rules and constraints.

**Scope**: Applied to schemas or properties

**Schema**:
```yaml
x-business-rules:
  - rule: string        # Rule description
    enforcement: string  # "database" | "application" | "manual"
    severity: string     # "error" | "warning" | "info"
```

### 7.2 x-examples

**Purpose**: Provides comprehensive examples for different scenarios.

**Scope**: Applied to schemas

**Schema**:
```yaml
x-examples:
  {scenarioName}:
    summary: string     # Example summary
    description: string # Detailed description
    value: object      # Example data
```

### 7.3 x-sample

**Purpose**: Annotates OpenAPI schema properties with realistic data-generation instructions. Consumed by Arazzo setup recipes (seed data), OpenAPI documentation renderers (realistic examples), mock servers, and dev/demo fixture seeding.

**Scope**: OpenAPI schema properties

**Required**: No — opt-in per property

**Schema**: `schemas/arazzo-extensions/x-sample.schema.json`

**Shape**:
```yaml
properties:
  firstName:
    type: string
    x-sample:
      provider: faker
      path: person.firstName

  status:
    type: string
    x-sample:
      provider: fixed
      format: active          # Literal value (for enums, weighted pick)

  email:
    type: string
    x-sample:
      provider: template
      format: "{person.firstName}.{person.lastName}@example.com"
```

| Field | Required | Type | Description |
|-------|----------|------|-------------|
| `provider` | Yes | string | Data generation strategy: `faker`, `fixed`, or `template` |
| `path` | When `faker` | string | Faker method path (e.g., `person.firstName`, `location.city`) |
| `locale` | No | string | Locale for data generation (e.g., `en-US`). Defaults to tenant locale when omitted. |
| `format` | No | string | Template string for the `template` provider (supports interpolation of faker paths), or literal value for `fixed` |

**Providers**:
- **`faker`** — generates data via faker library paths. The `path` field is required and maps to a faker method (e.g., `person.firstName`, `company.name`).
- **`fixed`** — returns a literal value from `format`. Useful for enums (weighted pick) and known constants. From generator `0.25.0`, `format: "null"` on a `nullable: true` scalar seeds null; on a property that is not nullable it stays the text.
- **`template`** — builds a string from a format template that interpolates faker paths in `{path}` placeholders.

**Rules**:
- `x-sample` may only appear on schema properties, not on the schema itself
- When `provider` is `faker`, the `path` field is required
- The `locale` field, when omitted, defers to the tenant's locale at generation time
- Do not place `x-sample` on properties that are server-generated (`id`, `createdAt`, `updatedAt`)
- **MUST place a DTO-local `x-sample` on any request-DTO property that `$ref`s an enum whose first literal is a sentinel** the handler will reject (`unknown`, `unspecified`, `none`, or any domain-specific auto sentinel like `accrual` for a transaction-type enum, `pending` when the DTO's flow transitions out of pending, etc.). The C# generator emits the enum's first literal as the field default; without the override the happy-path test 400s. See `API_Handbook.md §10.2` for the full checklist.

**Rationale**: Recipes need realistic, locale-aware test data without hardcoding values. `x-sample` provides a declarative, schema-adjacent annotation that multiple consumers (recipes, docs, mocks) can interpret independently. Without it, every recipe would embed ad-hoc data, leading to inconsistency and maintenance burden.

**See also**: `API_Handbook.md §10` (comprehensive authoring guide — scoping rules, canonical faker paths, locale handling, examples), `Arazzo_Handbook.md §7.7` (recipe data source), `schemas/arazzo-extensions/x-sample.schema.json`

---

### 7.4 x-test-seed-value

**Purpose**: Opts a specific non-`*Id`, non-enum string **path parameter** into a deterministic, seed-aligned literal in the generator's happy-path functional test. Replaces the default `Guid.NewGuid()` substitution that otherwise causes endpoints with backend-side value transformation (hashing, normalizing, slugifying) to 404.

**Scope**: OpenAPI path-parameter declarations only (not schema properties, not query/header params)

**Required**: No — opt-in per qualifying path parameter

**Introduced**: see `provenance.md` for the reference generator's PR history and the originating bug.

**Shape**:
```yaml
- name: token
  in: path
  required: true
  schema:
    type: string
  description: |
    Invitation token. Backend looks up by hash (column
    `Invitation.tokenHash`); consumer fixture must seed
    `tokenHash` with the backend's hash of the literal below.
  x-test-seed-value: "test-invitation-token-fixed"
```

| Field | Required | Type | Description |
|-------|----------|------|-------------|
| value | Yes | string | Literal substituted into the generated happy-path test in place of `Guid.NewGuid()`. Embedded quotes auto-escaped. Empty string falls back to the legacy `Guid.NewGuid()` behavior. |

**Rules**:
- Apply ONLY when ALL of: `in: path`, `required: true`, `schema.type: string`, name does NOT end in `Id`, schema is NOT an enum, AND the backend transforms the value before lookup (hash / normalize / slugify / etc.)
- Do NOT apply to `*Id` path params — they already resolve via `TestSeed.<EntityName>Id`
- Do NOT apply to enum-typed path params — they already resolve via enum-literal substitution
- Do NOT apply when the param maps one-to-one to a directly-stored, case-sensitive spec property — use the entity's `x-sample` instead
- Recommended literal shape: `test-<entity>-<param>-fixed` (lowercase, hyphen-separated, `-fixed` suffix). Commit to ONE literal per `(entity, param)` tuple so the consumer fixture can mirror it exactly.
- The literal MUST satisfy the path param's own schema constraints (`minLength`, `maxLength`, `pattern`) — ASP.NET model binding runs first and 400s on violations before the handler ever queries the seeded entity. Pad the literal if needed (e.g. `test-invitation-token-fixture-aaaaa` for a `minLength: 32` token).
- The path-param `description` MUST document what transformation the backend applies and the storage column name (e.g. "Backend looks up by hash, column `Invitation.tokenHash`"). This note is what tells the consumer fixture how to wire the seed.

**Paired Backend work**: Adding the extension to a spec is necessary but not sufficient. The consumer backend fixture must seed an entity whose lookup column equals the backend's transformation of the literal. Open a tracking task on the backend repo when adopting this extension on a new endpoint — without the fixture, the generated test compiles but still 404s.

**Generator behavior**:
- Happy-path functional test → emits `var <param> = "<literal>";` instead of `var <param> = Guid.NewGuid();`
- Negative tests (401/Forbidden) → keep `Guid.NewGuid()`; no seed alignment needed
- Generated tests remain compile-clean whether the extension is present or absent

**Rationale**: Primary-key (`*Id`) and enum-typed path params have unambiguous seed sources the generator can infer. Opaque transformed lookup keys (magic-link tokens, share codes, slugs, normalized usernames) do not — the plaintext in the URL is never the value stored in the database. Without a declarative opt-in, every such endpoint produces a happy-path test that 404s, masking real coverage gaps.

**See also**: `API_Handbook.md §10.5` (authoring guide and qualification checklist), `provenance.md` (reference generator PR history)

---

### 7.5 x-membership-gated

**Purpose**: Test-emission-only opt-in on an OpenAPI operation declaring that the handler runs a runtime membership lookup (channel member, group participant, thread participant, project collaborator, etc.) *after* the role gate. Tells the generator to strip the highest-privilege role (typically `Admin`) from the `[InlineData]` rows of the happy-path test theory, because that role is a global unscoped principal with no membership row in the seed fixture.

**Scope**: OpenAPI operation objects (not schemas, not parameters)

**Required**: No — opt-in per qualifying operation

**Introduced**: see `provenance.md` for the reference generator's PR history and the originating bug.

**Shape**:
```yaml
post:
  operationId: sendMessage
  x-roles: [Admin, Manager, Member]
  # Handler verifies caller is an active ChannelMember of {channelId};
  # Admin has no ChannelMember row in the seed fixture.
  x-membership-gated: true
```

| Field | Required | Type | Description |
|-------|----------|------|-------------|
| value | Yes | boolean | `true` strips the privileged role from the test theory's `[InlineData]` rows. `false` is equivalent to omitting the extension. |

**Rules**:
- Apply ONLY when the handler runs a membership lookup (`IsActiveMemberAsync`, `HasParticipantAsync`, `IsCollaboratorAsync`, …) after `[RoleRequired]` and returns 403 when missing.
- Do NOT apply when the role gate alone decides (no membership check).
- Do NOT apply when the principal is identity-resolved (per-user lookup with a 404 failure mode) — that's `x-self-scoped`.
- Do NOT apply when multiple non-privileged roles also lack the membership row — use `x-self-scoped` to whitelist seeded roles instead.
- Do NOT apply when the privileged role isn't in `x-roles` to begin with — nothing to strip.
- The accompanying YAML comment is mandatory: it documents what the handler dereferences so a reviewer can verify the opt-in.
- `x-roles` MUST stay complete — the privileged role remains in the production auth list. The extension only narrows the test theory, not the `[RoleRequired]` attribute.

**Test-emission-only**: This extension changes only the generator's emitted `[InlineData]` rows for the happy-path test theory. It does NOT change:
- `x-roles` (still the full authoritative list of permitted roles)
- The generated `[RoleRequired]` attribute on the controller
- The handler's runtime checks (consumer-written service code)

**No paired Backend work**: The seed fixture already populates membership rows for the non-privileged roles; the bug is purely that the privileged role can't be wired in.

**Rationale**: The privileged "global" role is unscoped with no natural per-org row. Channel/group/thread/project membership checks are correct in production (they keep the privileged role out unless explicitly added as a member), but they break the test theory's assumption that every role in `x-roles` succeeds in the happy path. The extension declaratively signals this runtime-data constraint so the generator can narrow the theory without authors hand-maintaining `[InlineData]` overrides.

**See also**: `API_Handbook.md §10.6` (authoring guide), `provenance.md` (reference generator PR history)

---

### 7.6 x-self-scoped

**Purpose**: Test-emission-only opt-in on an OpenAPI operation declaring that the handler resolves the caller to a per-principal runtime row (`Customer`, `Profile`, `Member`, etc.) and 404s when missing. Tells the generator to narrow the happy-path test theory to the role(s) for which the seed fixture pre-populates the row.

**Scope**: OpenAPI operation objects (not schemas, not parameters)

**Required**: No — opt-in per qualifying operation

**Introduced**: see `provenance.md` for the reference generator's PR history and the originating bug.

**Shape — single seeded role**:
```yaml
post:
  operationId: cancelMyOrder
  x-roles: [Admin, Manager, Customer]
  # Handler resolves caller → Customer via auth provider user id and 404s
  # if no row exists.
  x-self-scoped: Customer
```

**Shape — multiple seeded roles**:
```yaml
x-self-scoped: [Customer, GuestCustomer]
```

| Field | Required | Type | Description |
|-------|----------|------|-------------|
| value | Yes | string \| string[] | Role(s) for which the seed fixture pre-populates the per-principal runtime row. Matching is case-insensitive. The intersection with `x-roles` wins; roles not in `x-roles` are silently dropped (typo guard). |

**Rules**:
- Apply ONLY when the handler resolves the caller to a per-principal row and 404s when missing, or when a create fills a property from `x-populate-from: caller.<name>` and 403s for a caller without that value (§1.11). The canonical shape is `/me/*`, but the pattern applies anywhere "do something on behalf of the caller's `<entity>`" is in play.
- Do NOT apply when any authenticated user works (e.g. `/me/logout`) — the existing path-based privileged-role strip is sufficient.
- Do NOT apply when the endpoint is membership-gated rather than identity-resolved — use `x-membership-gated`.
- Do NOT apply when all roles in `x-roles` have the runtime row seeded — no narrowing needed.
- Do NOT apply when `x-roles` already lists only the self-scoped role (e.g. `[Customer]`) — nothing to narrow.
- The accompanying YAML comment is mandatory: it documents what the handler resolves so a reviewer can verify the opt-in.
- `x-roles` MUST stay complete — production auth list is untouched.

**Test-emission-only**: Same properties as `x-membership-gated` — narrows only the `[InlineData]` rows of the happy-path test theory; production auth, `[RoleRequired]`, and handler runtime checks are unchanged.

**No paired Backend work**: The seed fixture already populates the per-principal row for the named role(s); the bug was the test theory exercising other roles that don't get the row.

**Combines with `x-membership-gated`**: Orthogonal. Apply both when both conditions hold (e.g. a `/me/channels/{channelId}/markRead` endpoint that both resolves the caller's `Customer` row AND verifies channel membership). Narrowing applies sequentially.

**Role values are project-specific**: The runtime row may be `Customer`, `Profile`, `Member`, etc. Pick whichever role(s) the seed fixture pre-populates the runtime row for in your project.

**See also**: `API_Handbook.md §10.7` (authoring guide), `provenance.md` (reference generator PR history)

---

### 7.7 x-test-seed

**Purpose**: Overrides the C# expression used to resolve a **primary-key path parameter** in the generator's happy-path functional test, replacing the default `TestSeed.<Entity>Id` substitution with a consumer-provided seed-helper expression. Solves the case where several happy-path tests on the same primary-key path parameter have **mutually-exclusive entity-state preconditions** that one shared seed row cannot satisfy simultaneously.

**Scope**: OpenAPI operation objects (sibling of `operationId`, `x-roles`, `x-self-scoped`, …) — not on path parameters.

**Required**: No — opt-in per qualifying operation.

**Introduced**: see `provenance.md` for the reference generator's PR history and the originating bug.

**Shape**:
```yaml
post:
  operationId: submitMyOrder
  summary: Submit Placed Order
  x-test-seed:
    orderId: SeedOrderForSubmit()
  x-roles: [Admin, Manager, Customer]
  x-self-scoped: Customer
  # ...
```

| Field | Required | Type | Description |
|-------|----------|------|-------------|
| `<pathParameterName>` | At least one | string | C# expression emitted **verbatim** into the happy-path test body in place of `TestSeed.<Entity>Id`. Must be syntactically valid C# and return the path param's runtime type (typically `Guid`). Convention is a helper-method call (`SeedOrderForSubmit()`), but any expression resolving to the right type is accepted. |

**Rules**:
- Apply ONLY when multiple happy-path tests on the same primary-key path parameter have mutually-exclusive preconditions on entity fields (e.g. `Status`, `Priority`, `OwnerId`). The default `TestSeed.<Entity>Id` row can satisfy at most one set of preconditions; the others fail at runtime without an override.
- Do NOT apply when a single happy-path test exists on the path param — `TestSeed.<Entity>Id` is sufficient.
- Do NOT apply when the action only requires the row to exist (no precondition on column values) — no override needed.
- Do NOT apply to non-primary-key path params (tokens, slugs, codes) — use `x-test-seed-value` instead (§7.4).
- Each key MUST match an actual path-parameter name declared on the operation. A misspelled key produces an undefined-variable compile error in the generated test rather than silent fallthrough.
- The C# expression is emitted verbatim — pick a helper name the consumer can recognize and implement.

**Scope of the override** — applies ONLY to the `AsAllowedRole_ShouldReturn200` happy-path theory:
- `AsAnonymous_ShouldReturn401` → keeps `TestSeed.<Entity>Id` (auth gate fires before the row is loaded)
- `WithForbiddenRole_*_ShouldReturn403` → keeps `TestSeed.<Entity>Id` (role gate fires before the row is loaded)

Precondition state is irrelevant for the negative theories, so the shared seed row remains correct for them.

**Consumer contract**: The spec author and the consumer (backend test fixture) coordinate on the helper name. The consumer is responsible for providing the helper — typically a `protected` method on `ApiTestBase` (or whichever base class exposes seeding utilities) that:

1. **Inserts a fresh row** with the action's required preconditions.
2. **Returns the new row's primary key** for the generated test to use.
3. **Does NOT mutate the shared `TestSeed.<Entity>` row** — that row remains the generic GET/list reference for all other tests.

If the helper does not yet exist, the generated test fails to compile (the C# expression refers to an undefined symbol). This is intentional and explicit: the spec declares a contract; the consumer fulfills it.

**Distinction from `x-test-seed-value` (§7.4)**:

| | `x-test-seed` (this extension) | `x-test-seed-value` (§7.4) |
|---|---|---|
| Placement | Operation object | Path parameter object |
| Target path-param shape | Primary key (`*Id`) — `Guid`-typed | Non-`*Id` string (token, slug, code) |
| Override target | C# expression for the test sample | URL literal substituted into the request |
| Consumer responsibility | Provide a helper method that inserts a precondition-shaped row | Seed the entity's lookup column with the backend's transformation of the literal |
| Failure mode if absent | Precondition assertion fails at runtime | 404 on lookup (transformed key doesn't resolve) |

The two extensions are independent and may coexist on the same operation if both conditions hold (e.g. an opaque transformed-lookup key AND action-specific preconditions on a sibling `*Id` param).

**Canonical example**:

```yaml
# api/specs/v1/domains/order/operations/submit-my-order.yaml
post:
  operationId: submitMyOrder
  summary: Submit Placed Order
  x-test-seed:
    orderId: SeedOrderForSubmit()
  x-roles: [Admin, Manager, Customer]
  x-self-scoped: Customer
```

Generated (in `OrdersTest.g.cs`):

```csharp
public async Task SubmitMyOrder_AsAllowedRole_ShouldReturn200() {
    EnsureFakeData();
    var orderId = SeedOrderForSubmit();   // <-- was: TestSeed.OrderId
    // ...
}
```

Consumer side (test fixture):

```csharp
protected Guid SeedOrderForSubmit() => SeedOrder(o =>
{
    o.Status = OrderStatus.Placed;
});
```

Lifecycle-action endpoints are the canonical case: `submit`, `fulfill`, `cancel`, and `refund` on the same `/orders/{orderId}/*` family each require a different `Status` (plus other field constraints), so each action gets its own seed helper.

**Rationale**: `TestSeed.<Entity>Id` is a single shared row populated once per test fixture. It works for any read or list endpoint, and for write endpoints whose only precondition is "row exists." It breaks down when several happy-path tests on the same primary-key path param need different field values on the row (one needs `Status=Placed`, another needs `Status=Submitted`, etc.). Mutating the shared row to satisfy one test would break every other test that depends on it. `x-test-seed` lets each operation declare its own seed source without polluting the shared fixture row.

**See also**: `API_Handbook.md §10.8` (authoring guide), `provenance.md` (reference generator PR history)

---

## 8. Validation and Compliance

### 8.1 x-validation-rules

**Purpose**: Defines custom validation rules beyond OpenAPI schema validation.

**Scope**: Applied to schemas or properties

**Schema**:
```yaml
x-validation-rules:
  - rule: string        # Validation rule expression
    message: string     # Error message
    severity: string    # "error" | "warning"
```

### 8.2 x-compliance

**Purpose**: Documents regulatory compliance requirements.

**Scope**: Applied to schemas or properties

**Schema**:
```yaml
x-compliance:
  regulations: string[]  # Applicable regulations (e.g., ["GDPR", "PIPEDA"])
  dataClass: string     # Data classification level
  retention: string     # Data retention requirements
```

**Read by nothing.** No key of `x-compliance` appears in the generator (checked on the `0.15.0` jar) and no Spectral rule checks it. It is documentation for reviewers.

**`retention` here is business retention, not `x-entity.delete.retention`.** The two answer different questions:

| | `x-entity.delete.retention` (§1.1) | `x-compliance.retention` |
|---|---|---|
| Question | How long does an *archived* row wait before it is destroyed? | How long may the data live at all? |
| Clock starts | When the row is soft-deleted | At a business date: a message is sent, a shift is worked, employment ends |
| Shape | ISO-8601 duration, or `none`; validated | Free string; not validated |
| Acts on it | The cleanup worker (`FEAT-2026-0081`, not shipped) | A sweep you write (API_Handbook §2, "Business retention") |

`delete.retention` cannot express "24 months after the message was sent", and a project with a privacy policy needs exactly that. Until the kit has a structured shape, write the string so a reviewer can check it against code: name the period, the business date it counts from, and the sweep that enforces it.

```yaml
Message:
  x-compliance:
    retention: "24 months after sentAt; deleted by run-purge-expired-messages"
```

Retention can differ **per property**. A legal duty to keep some fields does not license keeping all of them for the same span. When one row carries two clocks, declare `x-compliance.retention` on each property whose clock differs from the entity's, and have the sweep clear those fields in place.

Nothing checks any of this. Nothing verifies that the named sweep exists, and nothing requires an entity holding classified data to declare a period. `DELETE_SOFT_CLASSIFIED_NO_RETENTION` reads `delete.retention` only. A structured form the generator could turn into a sweep is tracked in `compatibility.md` §51.

---

## 9. Extension Usage Guidelines

### 9.1 Mandatory Extensions

**All main resource schemas MUST include**:
- `x-entity` with appropriate type and relationships

**All secured operations MUST include**:
- `x-roles` with appropriate role restrictions
- `x-scopes` with appropriate OAuth scopes

**All write operations MUST include**:
- `x-emits` declaring the events the operation publishes

### 9.2 Optional Extensions

**Use when applicable**:
- `valueObjects` for entities containing value objects
- ~~`x-ai-safe` for operations safe for autonomous execution~~ — **read by nothing; do not gate on it** (§4.1)
- `x-business-rules` for complex domain constraints

### 9.3 Extension Validation

Extensions are validated using Spectral rules defined in the project's Spectral ruleset (typically `schemas/spectral/specfuse.yaml`). Key validation rules:

**Entity and Relationship Validation**:
- Entity relationships must reference valid schemas (PascalCase aggregate names)
- Entities (type: entity) MUST have `belongsTo` defined
- `belongsTo` cardinality structure must use valid keywords (allOf, oneOf, oneOrMore, optional, zeroOrMore, optionalLinks)
- Deprecated array syntax for `belongsTo` generates warnings

**Storage and Security Validation**:
- Storage patterns must be from approved vocabulary (collection_json, single_json, flatten, serialized, separate_table)
- Role names must be registered in `info.x-roles` (§3.1)
- Scope names must follow the `<domain>[.<Entity>].<operation>` grammar (§3.2)

**Cardinality Validation Examples**:
```yaml
# ✅ Valid - Explicit cardinality
belongsTo:
  allOf: [Tenant]
  optional:
    oneOf: [Order, Customer]

# ⚠️ Warning - Deprecated array syntax
belongsTo: [Tenant, Order]

# ❌ Error - Invalid cardinality keyword
belongsTo:
  exactlyOne: [Tenant]  # Should be 'oneOf'

# ❌ Error - Entity missing belongsTo
x-entity:
  type: entity
  # Missing belongsTo - required for entities
```

---

## 10. Code Generation Integration

### 10.1 Template Data Structure

Code generation templates receive a normalized data structure derived from these extensions:

```json
{
  "entity": {
    "name": "Customer",
    "type": "aggregate",
    "relationships": {
      "belongsTo": {
        "required": ["Tenant"],
        "optional": {}
      },
      "hasMany": ["Order", "CustomerPreference"]
    },
    "properties": [],
    "valueObjects": [
      {
        "propertyName": "homeAddress",
        "schema": "Address",
        "storage": "single_json",
        "nullable": true,
        "queryable": false,
        "valueObjectMetadata": {
          "immutable": true,
          "comparable": true,
          "generateBuilder": false,
          "validationRules": [],
          "customSerializers": []
        }
      }
    ],
    "security": {
      "readRoles": ["Admin", "Manager"],
      "writeRoles": ["Admin"],
      "readScopes": ["customer.Customer.read"],
      "writeScopes": ["customer.Customer.write"]
    }
  }
}
```

### 10.2 Database Schema Generation

The cardinality constraints in `belongsTo` directly influence database schema generation:

**For `allOf` (Required Relationships)**:
```sql
-- Foreign key is NOT NULL
ALTER TABLE Customers
ADD CONSTRAINT FK_Customers_Tenant
FOREIGN KEY (TenantId) REFERENCES Tenants(Id) NOT NULL;
```

**For `optional.oneOf` (Optional Exclusive Relationships)**:
```sql
-- Foreign keys are nullable
ALTER TABLE OrderAttachments
ADD CONSTRAINT FK_OrderAttachments_Order
FOREIGN KEY (OrderId) REFERENCES Orders(Id);

-- Check constraint: at most one populated
ALTER TABLE OrderAttachments
ADD CONSTRAINT CHK_OrderAttachment_OptionalOwner
CHECK (
    (CASE WHEN OrderId IS NOT NULL THEN 1 ELSE 0 END +
     CASE WHEN CustomerId IS NOT NULL THEN 1 ELSE 0 END +
     CASE WHEN RefundId IS NOT NULL THEN 1 ELSE 0 END) <= 1
);
```

**For `optional.zeroOrMore` (Flexible Optional Relationships)**:
```sql
-- Foreign keys are nullable, no exclusivity constraint
ALTER TABLE ActivityLogEntries
ADD CONSTRAINT FK_ActivityLogEntries_Order
FOREIGN KEY (OrderId) REFERENCES Orders(Id);

ALTER TABLE ActivityLogEntries
ADD CONSTRAINT FK_ActivityLogEntries_Customer
FOREIGN KEY (CustomerId) REFERENCES Customers(Id);
-- Both can be populated simultaneously
```

### 10.3 Multi-Language Support

The same extension metadata generates appropriate code for different target languages:

- **C# EF Core**: Entity configurations, DbContext, repositories, immutable record types for value objects, nullable/non-nullable FK properties based on cardinality
- **TypeScript Prisma**: Schema definitions, client types, readonly interfaces for value objects, optional/required relations
- **Java JPA**: Entity classes, repository interfaces, value objects with equals/hashCode, @Column(nullable) based on cardinality
- **Python SQLAlchemy**: Model classes, relationship definitions, frozen dataclasses for value objects, nullable ForeignKey columns

---

## 11. Evolution and Versioning

### 11.1 Extension Versioning

Extensions follow semantic versioning principles:
- **Major**: Breaking changes to extension schema
- **Minor**: New optional properties or values
- **Patch**: Documentation updates, clarifications

### 11.2 Backward Compatibility

- New extension properties are always optional
- Deprecated properties are marked but remain functional
- Breaking changes require major version increment

### 11.3 Migration Path

When extensions evolve:
1. Update specification documentation
2. Update Spectral validation rules
3. Update code generation templates
4. Provide migration tools for existing specs

---

## 12. AsyncAPI Extensions (v2.1 — Pub-Sub + Snapshots)

The v2 async model is deliberately minimal: only two message categories (`event`, `scheduledJob`), only two channel types (`event-topic`, `scheduled-trigger`), and the entire architecture is pub-sub. Commands, sagas, point-to-point queues, and the thin-dispatcher-of-commands pattern have been removed.

For the full rules, rationale, and patterns, see the [AsyncAPI Handbook](./AsyncAPI_Handbook.md). This section is the extension reference.

### 12.1 Channel Extensions

#### x-domain
**Purpose**: Identifies the owning domain of a channel.
**Scope**: All channels
**Required**: Yes

```yaml
x-domain: order    # kebab-case domain name
```

The domain value must be drawn from the project's active domain list (defined in the project's overlay; location is project-specific).

**Arazzo cross-reference**: `x-domain` is also required on Arazzo workflow documents, where it identifies the owning domain of a scenario or recipe. The value set is the same project-defined domain list plus the reserved value `cross-domain` (valid only for files under `scenarios/cross-domain/`). See §13.1 `x-domain`.

#### x-channel-type
**Purpose**: Classifies the channel for code generation and infrastructure routing.
**Scope**: All channels
**Required**: Yes
**Values**: `event-topic`, `scheduled-trigger`

- `event-topic` — pub-sub topic; fan-out to N subscribers (e.g., Azure Service Bus topic, Kafka topic)
- `scheduled-trigger` — cron-triggered jobs, modelled as a logical channel (no real transport)

### 12.2 Message Extensions

#### x-message-category
**Purpose**: Classifies the message type.
**Scope**: All messages
**Required**: Yes
**Values**: `event`, `scheduledJob`

#### x-label
**Purpose**: Declares the message-routing Label segments AND the aggregate link.
**Scope**: All messages
**Required**: Yes

```yaml
x-label:
  entity: Order        # PascalCase aggregate/entity name — MUST match a schema with x-entity in OpenAPI
  action: Submitted    # PascalCase past-tense action verb
```

The runtime Label is exactly two segments: `{entity}.{action}` (e.g., `Order.Submitted`). **Tenancy never appears in the label** — `tenantId`, and any other tenant routing fields live in envelope ApplicationProperties. Subscription filters use `sys.Label = '{Entity}.{Action}'` for single-action subscribers, `sys.Label LIKE '{Entity}.%'` for wildcard-on-entity, or AND-merge `user.tenantId = '<guid>'` for tenant-scoped subscribers (see `x-subscription.requiredHeaders`).

**Action must be past-tense PascalCase.** `Created`, `Approved`, `Submitted`, `Archived`, `LinkedToNewTenant`, `QueuedForEmail`. Imperative verbs (`Create`, `Approve`) are not events — they are commands, which v2 architecture does not support.

`x-label.entity` IS the aggregate link — there is no separate `x-source-aggregate` or `x-target-aggregate`. The validator confirms `entity` matches a PascalCase schema with `x-entity` in OpenAPI specs.

**Labels are public contract.** Once a label has been published to a topic that has live consumers, it cannot be renamed. To change label semantics, mark the existing message `x-version.status: deprecated` with `replacedBy`, author the new message with the new label, and run both in parallel for the deprecation window.

**Arazzo cross-reference**: `x-label`'s `{Entity}.{Action}` format is the canonical event identity referenced by the Arazzo step-level `x-async` extension. When an Arazzo step declares `x-async.emit: [{event: Order.Submitted}]` or `x-async.await: {event: Order.Validated}`, the validator resolves the event name against AsyncAPI messages via their `x-label`. See §13.2 `x-async`.

#### x-version
**Purpose**: Schema versioning for backward-compatible message evolution.
**Scope**: All messages
**Required**: Yes

```yaml
x-version:
  current: 1              # Integer version number (>= 1)
  status: stable           # draft | stable | deprecated
  deprecatedAt: 2026-06-01 # ISO date — required when status == deprecated
  replacedBy: OrderSubmittedV2  # Successor message name — required when status == deprecated
  removalDate: 2026-12-01  # ISO date — optional target date for removing the deprecated version
```

**Evolution rules**: Within a version, only additive non-breaking changes (new optional fields, new enum values, relaxed constraints). Bump version for breaking changes (remove/rename fields, change types, make optional fields required).

**Snapshot version cascade**: when a snapshot referenced by an event message changes in a breaking way (renamed field, type change, removed required field, new required field), `x-version.current` MUST be bumped on every event message that `$ref`s that snapshot. Non-breaking snapshot changes (new optional field) require no bump anywhere. The Specfuse generator emits the impact graph at build time so cascades are visible at PR review.

**Snapshot dual-version coexistence**: when a breaking snapshot change forces a bump, the previous snapshot shape must remain available so deprecated event messages can still deserialize. The convention:

1. **Steady state (one live version):** snapshot file has no version suffix — `CustomerSnapshot.yaml` (the current shape).
2. **Breaking change lands:** rename the existing file to a versioned form (`CustomerSnapshotV1.yaml`), then author the new shape under the canonical name (`CustomerSnapshot.yaml`, now v2).
3. **Update event-message `$ref` paths:** existing event messages flip their `x-version.status` to `deprecated` with `replacedBy` pointing at the new-version event message, and rewrite their snapshot `$ref` from `CustomerSnapshot.yaml` → `CustomerSnapshotV1.yaml`. `x-version.current` on the deprecated message stays unchanged (it was always v1; only the `$ref` target moved).
4. **Author new event messages** at `x-version.current: 2` referencing `CustomerSnapshot.yaml`.
5. **After deprecation window expires** and `removalDate` passes: delete `CustomerSnapshotV1.yaml` and the deprecated event messages together.

The Spectral rule `specfuse-async-snapshot-version-coexistence` enforces both directions — deprecated event messages with a `replacedBy` pointing at a different version must `$ref` a versioned snapshot file (`*V{N}.yaml`); orphan versioned snapshot files with no deprecated referrer must be removed.

**Deprecation shape is unified across all three spec pillars** (OpenAPI, AsyncAPI, Arazzo). The same fields — `deprecatedAt`, `replacedBy`, `removalDate` — are used wherever `x-version` appears. There is no separate `x-deprecated` extension.

#### x-scheduled-job
**Purpose**: Cron schedule configuration for scheduled job messages.
**Scope**: Messages with `x-message-category: scheduledJob`
**Required**: Yes

```yaml
x-scheduled-job:
  cron: '0 2 * * 1'             # Standard cron expression (required)
  timezone: America/New_York     # IANA timezone (default: UTC)
  overlap: skip                  # skip | queue | cancelPrevious (default: skip)
  scope: perTenant               # global | perTenant | perCustomer (default: perTenant)
```

The `scope` enum values are project-tunable — define the scope levels that match your tenancy model. Generator accepts arbitrary kebab/camelCase values and emits one job instance per scope row.

#### x-partition-key
**Purpose**: Declares the session/partition key for ordered delivery on the transport.
**Scope**: Events requiring in-order processing
**Required**: No

```yaml
x-partition-key:
  property: orderId              # camelCase payload property
  scope: aggregate               # aggregate | tenant | customer (default: aggregate)
```

When present, the receiving operation's `x-subscription` should set `requiresSession: true`.

#### x-trigger-when
**Purpose**: Pure boolean predicate over `Before`/`After` snapshot fields that determines when a state-transition event fires.
**Scope**: State-transition messages (action suffix is NOT `Created`/`Updated`/`Deleted`)
**Required**: Yes on state-transition messages; **forbidden** on `*Created`/`*Updated`/`*Deleted`

```yaml
x-trigger-when: "After.status == 'archived' && Before.status != 'archived'"
```

**Why**: The action class of an event is inferred from its name suffix. State-transition events (anything not `*Created`/`*Updated`/`*Deleted`) need a declarative predicate so the generator-emitted service code knows *when* to emit the event during a save. On the generated C# update and replace paths, the predicate is evaluated against `EntityEntry.OriginalValues` (Before) and `EntityEntry.CurrentValues` (After) before `SaveChangesAsync`; on an explicit or hand-written path it is the caller's precondition (`AsyncAPI_Handbook.md`, `x-trigger-when`). When matched, the transition event fires AND the corresponding `*Updated` is suppressed (mutual exclusivity).

**Predicate grammar (authoritative):**

| Construct | Allowed | Notes |
|---|---|---|
| `Before.<field>` / `After.<field>` references | ✅ | Top-level snapshot fields |
| Nested paths via dot (`After.address.city`) | ✅ | Owned value-object subfields only. Use the spec's names at every level. Through generator `0.30.0` a nested name had to be PascalCase (`After.address.City`), or it failed with `TRIGGER_WHEN_UNKNOWN_FIELD`; from `0.31.0` both spellings pass and generate the same code (`clabonte/generator#3858`) |
| Field-to-field comparisons (`After.startDate > After.endDate`) | ✅ | Both sides must be snapshot fields |
| Comparison operators (`==`, `!=`, `<`, `<=`, `>`, `>=`) | ✅ | |
| Boolean composition (`&&`, `||`, parens) | ✅ | |
| Primitive literals (int, string, bool) | ✅ | |
| `null` literal | ✅ | For nullable fields |
| Enum literals as strings (`'archived'`) | ✅ | Validated against the referenced enum schema |
| Function calls (`After.email.contains('@')`) | ❌ | Predicate must be pure |
| Time / `@now` arithmetic | ❌ | Predicate must be deterministic over the (Before, After) snapshot pair. If wall-clock matters, model it as a snapshot field. |
| Repository or DB lookups | ❌ | |
| Anything not pure over `(Before, After)` | ❌ | |

**Two enforcement surfaces**:
- **Spectral** (`specfuse-async-trigger-when-coherence`) catches authoring-time violations: required-on-transition / forbidden-on-CRUD / syntactic grammar parse.
- **Specfuse generator** type-checks the predicate against the snapshot schema at build time: unknown fields, type mismatches (e.g. comparing a `DateTimeOffset?` to `0`), invalid enum literals. Errors are emitted as `Specfuse-Build-Error` blocks with field suggestions.

**Mutual exclusivity & sibling-event semantics**: when one save satisfies multiple state-transition predicates, all matching transition events fire (siblings) and the `*Updated` is suppressed. Siblings share `correlationId`, `causationId`, `aggregateVersion`, and `producedAt`; each has its own `eventId`. Consumers MUST NOT depend on emit order.

**Context-bearing transitions**: when a state-transition event includes a `context` payload property (transient metadata that does not live on the entity, e.g., a cancellation reason), the auto-emission path cannot populate it. The author MUST declare `x-trigger-mode: explicit` (see below) so the Specfuse generator emits an explicit service method that takes the context as a parameter; the auto-emission path is suppressed for that event. `x-trigger-when` is still required on context-bearing events — it documents the semantic transition AND prevents the auto-path from emitting `*Updated`. The operation MUST also declare `x-context-justification` (see §6.3).

#### x-trigger-mode
**Purpose**: Selects how a state-transition event is emitted — `auto` (the generator-emitted dispatcher fires the event during `SaveChangesAsync` when `x-trigger-when` matches) or `explicit` (the generator emits a typed service method the handler calls, passing the `context`; the auto-dispatcher is suppressed).
**Scope**: State-transition messages.
**Required**: REQUIRED with value `explicit` whenever the payload carries a `context` field. Omit otherwise (defaults to `auto`).
**Valid values**: `auto | explicit`

```yaml
x-trigger-when: "After.status == 'cancelled' && Before.status != 'cancelled'"
x-trigger-mode: explicit          # payload carries `context`
payload:
  properties:
    context:
      allOf:
        - $ref: '../events/OrderCancelledContext.yaml'
      description: >-          # ≥ 40 chars justifying the transient metadata
        Transient per-cancellation metadata (reason, actor) not persisted
        on the order snapshot.
```

**Enforcement**: `specfuse-async-context-coherence` (context present ⇒ `x-trigger-mode: explicit` + `context.description` ≥ 40 chars) and `specfuse-async-subscription-trigger-mode-values` (enum check); the Specfuse generator's AsyncAPI validator errors identically.

#### x-method-name
**Purpose**: The imperative-verb name of the generated service method for a context-bearing explicit-mode transition. The generator cannot derive the imperative form from the past-tense action label (e.g. `OrderCancelled` → `CancelOrder`), so it must be declared.
**Scope**: State-transition messages with `x-trigger-mode: explicit`.
**Required**: REQUIRED on every context-bearing explicit transition. Generator-enforced (`MISSING_METHOD_NAME`); not a Spectral rule.
**Value**: PascalCase imperative verb phrase (e.g. `CancelOrder`, `Archive`, `Approve`).

```yaml
x-trigger-mode: explicit
x-method-name: CancelOrder        # imperative form of OrderCancelled
```

#### x-envelope

**Purpose**: Binds a message header to an event-envelope role, so the generated runtime reads and writes that role under the name your trait declares. From generator `0.24.0`.

**Scope**: A header property in a message's `headers`, usually through a trait. Traits apply in order, and the message's own `headers` win.

**Roles** (closed): `eventId`, `eventVersion`, `messageType`, `correlationId`, `causationId`, `traceparent`, `userId`, `agentId`, `changeReason`, `tenant`, `subTenant`, `aggregateId`, `aggregateType`, `aggregateVersion`, `producedAt`. `agentId` and `changeReason` are from generator `0.29.0`: they carry a write's `X-Agent-Id` / `X-Change-Reason` (`API_Handbook.md` §16, "Change Descriptions") onto the event, and a generated C# worker handler passes them on to the events it raises in turn. Through `0.28.0` either value is `ASYNC_ENVELOPE_ROLE_UNKNOWN`.

```yaml
headers:
  type: object
  required: [eventId, accountId]   # plus the rest of the envelope, AsyncAPI_Handbook.md §2.1
  properties:
    eventId: { type: string, format: uuid }
    accountId:
      type: string
      format: uuid
      x-envelope: tenant
```

A header with no marker binds a role when its name is the role's canonical name, which for `tenant` and `subTenant` is the camelCased `tenancy.*.foreignKey`. The findings and the migration for an older trait are in `AsyncAPI_Handbook.md` §2.1.

#### x-envelope-promote
**Purpose**: Marks a snapshot field that should also be stamped as an envelope ApplicationProperty so subscription filters can target it without inspecting the payload.
**Scope**: A property schema inside a snapshot file (e.g., `events/NotificationJobSnapshot.yaml`)
**Required**: No

```yaml
# In NotificationJobSnapshot.yaml
properties:
  channel:
    type: string
    enum: [email, sms, push]
    x-envelope-promote: true
```

**Why**: Filter granularity benefits from a small set of indexable headers (e.g., `channel` for `NotificationJob.*` events lets one channel-specific worker subscribe with `sys.Label = 'NotificationJob.Created' AND user.channel = 'email'`). Without `x-envelope-promote`, the dispatcher would need entity-specific code to know which fields to promote — a leaky abstraction. With it, the generator emits generic stamping logic from the declaration.

**Rules:**
- Only scalar properties may be promoted (string, int, bool, enum, UUID). Objects and arrays are forbidden.
- Promoted values appear in the consumer's `EventEnvelope.AdditionalHeaders` dictionary keyed by the property name (camelCase).
- `requiredHeaders` on `x-subscription` (see §12.3) may reference any promoted header.
- Total promoted-header bytes per message MUST stay ≤ 1 KB (Spectral / generator enforces).
- Snapshot field and promoted header are guaranteed identical by the producer flow.

#### x-snapshot-size-acknowledged
**Purpose**: Acknowledgement opt-in on snapshot files that exceed the soft size cap (default 25 scalar fields).
**Scope**: Snapshot file root (`events/{Entity}Snapshot.yaml`)
**Required**: No (only when waiving the size warning)

```yaml
# At the root of CustomerSnapshot.yaml
x-snapshot-size-acknowledged: true
```

**Why**: Snapshots that grow large indicate the entity is doing too much, but some legitimate aggregates (settings bundles, configuration roots) genuinely have many scalar fields. Spectral warns above the cap; setting this flag silences the warning by recording an explicit team decision.

#### x-snapshot-pii-acknowledged
**Purpose**: Per-field justification block on snapshot files that intentionally include PII or sensitive entity properties.
**Scope**: Snapshot file root
**Required**: When a snapshot includes a property whose source entity field carries `x-classification: [pii]` or `x-classification: [sensitive]`

```yaml
# At the root of CustomerSnapshot.yaml
x-snapshot-pii-acknowledged:
  taxId: "downstream tax-reconciliation consumer needs decrypted tax ID; routed only to encrypted-channel subscribers"
  email: "invitation worker needs recipient address"
```

**Rules:**
- Each entry is a `propertyName: justification` pair. Bare lists (without justification) are rejected — Spectral requires the justification string ≥ 20 chars.
- Without an entry, a snapshot field whose source entity property carries a PII/sensitive classification fails Spectral validation.
- The acknowledgement is reviewed at PR time; the justification appears in generated audit logs.

### 12.3 Operation Extensions

#### x-worker
**Purpose**: Behavioral contract and runtime configuration for the handler.
**Scope**: All async operations
**Required**: Yes

```yaml
x-worker:
  name: order-enrichment         # Optional, kebab-case. Overrides the worker identity stem derived from the operation key.
  idempotent: true               # Default: true. Same input → same outcome.
  inboxDedup: true               # Default: true. Generator emits inbox-claim before the handler runs; set false for side-effect-free handlers.
  concurrency: 5                 # Default: 1. Max concurrent handler instances.
  timeout: 30s                   # Hard execution cap.
  settingsPrefix: OE             # Optional. Overrides the auto-derived env-var prefix for the settings class.
  tunables:                      # Optional. Worker-specific config fields emitted on the settings class.
    - name: enrichment_batch_size  # snake_case
      type: int                    # int | float | bool | str (default: str)
      default: 10                  # omit for a required field (no default)
```

**`name` (optional, kebab-case):** overrides the worker identity stem that the generator derives from the operation key. Affects the folder name, handler class name, worker class name, settings class name, and module/package name. Use when the operation key describes the triggering event but the worker's purpose is different — e.g., `on-customer-created` triggers the `customer-profile-setup` worker. When absent, the stem is derived by stripping the operation prefix (`on-`/`run-`/`emit-`) from the operation key.

**`inboxDedup` (optional boolean, default `true`):** controls whether the generated handler base inserts an inbox-claim row keyed on `(eventId, handlerName)` before invoking the handler's typed `Handle<Event>Async` method (the raw-body `HandleCoreAsync` hook was removed in generator 0.20.0). Default `true` is the safe choice: at-least-once delivery + inbox dedup gives effectively-once *processing*. Set `false` only for handlers with no DB writes and no externally-visible side effects (cache invalidator, metrics emitter) where the cost of the inbox row outweighs the safety. Coherence with `idempotent` and the operation's delivery-trait `guarantee` is enforced by Spectral rule `specfuse-async-worker-inbox-dedup-coherence`.

**`settingsPrefix` (optional, string):** overrides the auto-derived environment-variable prefix for the worker's generated settings class. By default, the generator takes the first letter of each kebab segment of `x-worker.name` (or the derived stem) and uppercases it (e.g., `order-enrichment` → `OE_`). Tunables are emitted as env vars under this prefix (e.g., `OE_ENRICHMENT_BATCH_SIZE=10`). Only set this when the auto-derived prefix would collide with another worker's prefix.

**`tunables` (optional, array of objects):** worker-specific configuration fields emitted as typed fields on the generated settings class. Each field becomes an environment-variable-configurable setting prefixed with the worker's env prefix. Each entry:

| Field | Required | Type | Description |
|-------|----------|------|-------------|
| `name` | Yes | snake_case string | Field name on the generated settings class (e.g., `enrichment_batch_size`). |
| `type` | No | string | One of `int`, `float`, `bool`, `str`. Default: `str`. |
| `default` | No | any | Default value. Omit to declare the field as required (must be supplied via environment). |

> **This `default`/required relationship is specific to tunables.** A tunable is an environment-supplied setting, so omitting its `default` is what makes it mandatory — the two keywords are alternatives. That is **not** how OpenAPI properties work, where a `default` sits alongside `required` rather than replacing it. See `API_Handbook.md` §1.9 for the four-case rule there. The same word means opposite things on the two surfaces, and a reader who meets one first will guess the other wrong.

Use `tunables` for runtime knobs that are not part of the event payload — thresholds, limits, feature toggles, external-service parameters — and that operations may want to tune per environment without a code change.

**What's intentionally not here:** `type`, `handlerName`, `namespace`. These are derived by the code generator from the operation's `action`, the channel's `x-channel-type`, the operation key (or `name` when set), and the target language's conventions. Putting language-specific names in the spec would violate the "specs do not dictate language" rule. `name` is NOT a replacement for these — it only controls the identity stem.

#### x-subscription
**Purpose**: Subscription configuration for event topic consumers.
**Scope**: `receive` operations on `event-topic` channels
**Required**: Yes (on event topic receivers). NOT used on `scheduled-trigger` channels.

```yaml
x-subscription:
  name: on-order-submitted            # MUST equal the operation file stem
  requiredHeaders:                    # Optional. Declarative envelope-header equality, AND-merged into the derived label filter.
    channel: email
  maxDeliveryCount: 10                # Default: 10
  lockDuration: 30s                   # Default: 30s
  requiresSession: false              # Default: false (set true when referenced message has x-partition-key)
```

| Field | Required | Type | Description |
|---|---|---|---|
| `name` | Yes | kebab-case string | MUST equal the operation file name minus `.yaml` (e.g., file `on-order-submitted.yaml` → name `on-order-submitted`). Validated by Spectral. |
| `requiredHeaders` | No | object | Declarative envelope-header equality map. Each `(key, value)` pair becomes `AND user.{key} = '{value}'` in the generated filter. Keys must be camelCase ApplicationProperty names that the universal envelope or `x-envelope-promote` declarations actually publish. |
| `filterOverride` | No | string | Raw SQL filter string. Mutually exclusive with `requiredHeaders`. Requires a `description` justification ≥ 40 chars on the operation explaining why derivation is insufficient. |
| `maxDeliveryCount` | No | integer | Max delivery attempts before dead-lettering. Default: 10. |
| `lockDuration` | No | duration | Lock duration during processing. Default: 30s. |
| `requiresSession` | No | boolean | Set `true` when the referenced message has `x-partition-key`. Default: false. |

**Filters are derived, not authored.** The generator computes the SQL filter from the operation's `messages:` list as an OR-chain over `sys.Label` equality (or `LIKE` for wildcard-on-entity patterns). The legacy `filter` field is **forbidden** — Spectral rejects it. Three modes:

| Mode | Author writes | Generator emits |
|---|---|---|
| **Derived (default)** | `messages: [E1.Created.yaml, E2.Updated.yaml]` only | `sys.Label = 'E1.Created' OR sys.Label = 'E2.Updated'` |
| **`requiredHeaders`** | `messages:` list + `requiredHeaders: { channel: email }` | `<derived> AND user.channel = 'email'` |
| **`filterOverride`** | Raw SQL + mandatory `description` justification | The override verbatim |

`requiredHeaders` and `filterOverride` are mutually exclusive — Spectral rejects both on one operation.

**A `filterOverride` must write the label as `sys.Label`**, never a bare `Label`: a bare identifier is `user.` scope and silently matches nothing. See the scope rule in `AsyncAPI_Handbook.md §0.8`; Spectral rule `specfuse-subscription-filter-sys-label` warns.

**Filter cap**: a single filter may reference at most 10 distinct entity patterns (counting derived `sys.Label = 'X.Y'` clauses or `LIKE 'X.` prefixes in an override). More than 10 is a smell; the worker likely needs splitting along a natural seam. Enforced by `asyncapi-subscription-filter-entity-cap` at error severity.

**Subscription name = operation file stem.** Spectral rule `specfuse-async-subscription-name-mismatch` validates this. Free-form kebab-case naming is no longer permitted.

#### x-observability
**Purpose**: Monitoring expectations, SLA thresholds, and alerting configuration.
**Scope**: All async operations
**Required**: Recommended (criticality required when present)

```yaml
x-observability:
  criticality: high              # low | medium | high | critical
  sla:
    maxProcessingTime: 5s        # Soft warning target
    maxAge: 60s                  # Alert if message queued too long
  metrics:
    - orderEnrichmentDuration    # Custom business metrics
  alertOnDlq: true               # Default: true
  tracing: full                  # full | minimal | none (default: full)
```

**Criticality enum** (standard four-level severity matching alerting infrastructure conventions):

| Level | Meaning | Alerting |
|---|---|---|
| `critical` | System unusable if this worker fails | Page on-call immediately |
| `high` | Core feature degraded | Alert within 5 minutes |
| `medium` | Non-core feature affected | Alert within 30 minutes |
| `low` | Cosmetic or deferrable impact | Daily digest |

The legacy value `normal` (used in early v2 specs) is no longer accepted — migrate to `medium`.

`sla.maxProcessingTime` is the soft warning; `x-worker.timeout` is the hard cap. Timeout should always be >= SLA.

#### x-ai
**Purpose**: Identifies workers requiring AI/LLM capabilities.
**Scope**: Operations that use AI/LLM for processing
**Required**: No

```yaml
x-ai:
  enabled: true
  task: recommendation           # generation | classification | extraction | summarization | analysis | translation | validation | recommendation
  model: claude-sonnet           # Informational — runtime configurable
  promptTemplate: order/enrich-order
  capabilities: [structuredOutput, toolUse]
  estimatedTokens: { input: 8000, output: 3000 }
  maxLatency: 30s
  fallback: queue                # skip | queue | default (default: queue)
  entities:                      # Required when enabled: true. Declares every entity the worker touches.
    reads: [Order, Customer]     # Entities the worker reads for context (must have aiAccess with 'read')
    creates: [OrderRecommendation] # Entities the worker creates (must have aiAccess with 'create')
    updates: [Order]             # Entities the worker updates (must have aiAccess with 'update')
    deletes: []                  # Entities the worker deletes (must have aiAccess with 'delete')
```

Valid `capabilities`: `structuredOutput`, `toolUse`, `rag`, `vision`, `streaming`, `multiTurn`, `batchProcessing`. **Informational only — `capabilities` is read by nothing**: no generator code reads the array and no kit rule checks it. In particular `streaming` and `multiTurn` generate no streaming transport and no conversation state; the worker is generated the same with or without them.

**`entities` field** (required when `enabled: true`):

Declares the complete set of entities the AI worker reads from and writes to. This makes the worker's data surface machine-readable for cross-spec validation and audit. Each entity name must be PascalCase and match a schema with `x-entity` in OpenAPI.

- **`reads`** — entities the worker reads for context or decision-making. Each must have `aiAccess` with `read` in `operations`.
- **`creates`** — entities the worker creates as part of its processing. Each must have `aiAccess` with `create` in `operations`.
- **`updates`** — entities the worker modifies. Each must have `aiAccess` with `update` in `operations`.
- **`deletes`** — entities the worker deletes. Each must have `aiAccess` with `delete` in `operations`. Empty in most cases (soft-delete is handled via `update`).

All four arrays are optional individually, but at least `reads` or one write array must be non-empty. The trigger entity (from the incoming message's `x-label.entity`) should appear in `reads` at minimum.

**Cross-spec validation rules** (enforced by the code generator):
1. Every entity in `reads` must have `aiAccess.operations` containing `read` in OpenAPI.
2. Every entity in `creates` must have `aiAccess.operations` containing `create`.
3. Every entity in `updates` must have `aiAccess.operations` containing `update`.
4. Every entity in `deletes` must have `aiAccess.operations` containing `delete`.
5. The trigger entity (incoming message's `x-label.entity`) must appear in at least `reads`.
6. Write-side entities (`creates`/`updates`/`deletes`) — each writable property the worker intends to set must be present in the entity's `aiAccess.writableProperties`. This is a design-time check (CLAUDE.md), not an automated validation, since the spec doesn't enumerate per-worker field usage.
7. Entity names must resolve to schemas with `x-entity` in the OpenAPI spec.
8. If `x-ai.entities` is absent but `x-ai.enabled` is `true`, emit an error.

The code generator chooses the target language using its own project configuration — the spec does not dictate it.

### 12.4 Delivery Trait Extensions

#### x-delivery
**Purpose**: Delivery guarantee and retry configuration, applied via operation traits.
**Scope**: Operation traits in `async-common/operation-traits/`

```yaml
x-delivery:
  guarantee: atLeastOnce         # atLeastOnce | atMostOnce | exactlyOnce
  maxRetries: 5                  # Default: 3
  retryBackoff: exponential      # linear | exponential
  deadLetterOnFailure: true      # Default: true
```

### 12.5 Removed and Forbidden Extensions

The following extensions existed in v1 (or were considered during v2 design) and have been **removed** or are **intentionally not introduced**. Specs referencing them will fail validation:

| Extension | Status | Replacement / Rationale |
|-----------|--------|-------------------------|
| `x-source-aggregate` | Removed | Use `x-label.entity` |
| `x-target-aggregate` | Removed | Commands removed — reframe as an event |
| `x-event` (type, aggregateType, triggerOperation) | Removed | Category is `event`; aggregate comes from `x-label.entity`; trigger is derived from OpenAPI `x-emits` |
| `x-command` | Removed | Commands removed — reframe as an event |
| `x-saga` | Removed | Sagas deferred to a future phase |
| `x-dispatches` | Removed | Use native AsyncAPI `send` operations instead |
| `x-worker.type` | Removed | Derived from `action` + `x-channel-type` |
| `x-worker.handlerName` | Removed | Derived from operation file name |
| `x-worker.namespace` | Removed | Derived from `x-domain` + target language convention |
| `x-channel-type: command-queue` | Removed | Use `event-topic` instead |
| `x-channel-type: job-queue` | Removed | Renamed to `scheduled-trigger` |
| `x-channel-type: saga` | Removed | Sagas deferred |
| `x-message-category: command` | Removed | Reframe as an event |
| `x-message-category: sagaStep` | Removed | Sagas deferred |
| `x-subscription.filter` (raw SQL author-written) | Forbidden | Filters are derived from the operation's `messages:` list; use `x-subscription.requiredHeaders` for header-equality and `x-subscription.filterOverride` only as a justified escape hatch. |
| `x-action-class` | Not introduced | Action class is inferred from the message-name suffix (`*Created` → created, `*Updated` → updated, `*Deleted` → deleted, anything else → state transition). |
| `x-pii` / `x-sensitive` (boolean per-field flags) | Not introduced as separate extensions | Use `x-classification` with values from the closed set `[pii, sensitive, confidential, exposed, financial, credential, cardholder, sad]` on the entity property schema, plus `x-protection.atRest` for how the value is stored. See §1.5. |
| Three-segment `Label` (`{Entity}.{Action}.{tenantId}`) | Removed (v1 routing) | Labels are exactly two segments: `{Entity}.{Action}`. Tenant routing moves to envelope `tenantId` ApplicationProperty; tenant-scoped subscribers AND-merge `user.tenantId = '<guid>'` via `requiredHeaders`. |

### 12.6 OpenAPI ↔ AsyncAPI Cross-Spec Link

The link is **one-directional**: OpenAPI → AsyncAPI, via `x-emits` on write operations (see §6.1 `x-emits`). The AsyncAPI side carries no reverse pointer — the validator computes it.

- For every OpenAPI `x-emits.event`, the validator finds the matching AsyncAPI event message (same `x-label.entity` + `x-label.action`). Missing match → error.
- For every AsyncAPI event message, the validator may locate OpenAPI emitters (informational only — events can also be published by workers).

---

## 13. Arazzo Scenario and Recipe Extensions

Arazzo is the third pillar of the spec-first architecture (alongside OpenAPI and AsyncAPI). It describes multi-step behavioral scenarios — how actors interact with the API across operations, with assertions on responses and asynchronous outcomes. Arazzo vendor extensions provide actor binding, async modeling, documentation metadata, lifecycle management, and UI automation hints.

For the full rules, rationale, and patterns, see the [Arazzo Handbook](./Arazzo_Handbook.md). This section is the extension reference catalog.

**Eliminated extensions:** Three extensions originally considered during Arazzo design were eliminated before finalization:
- `x-category` — replaced by `x-recipe` presence as the discriminator (see Arazzo Handbook §7.1)
- `x-deprecated` — deprecation metadata lives inside `x-version` (see Arazzo Handbook §4.2)
- `x-tags` — uses native Arazzo `tags` array instead (see Arazzo Handbook §4.4)

### 13.1 Workflow-Level Extensions

#### x-actors

**Purpose**: Declares the actors who perform steps in a scenario. Each actor is bound to a role registered in the project's `info.x-roles` (§3.1) and optionally to an entity seeded by a setup recipe.

**Scope**: Arazzo workflow

**Required**: Yes on scenario workflows; forbidden on recipe workflows

**Schema**: `schemas/arazzo-extensions/x-actors.schema.json`

**Shape**:
```yaml
x-actors:
  customer:
    role: Customer
    description: "The customer who placed the order"
    ref: $setup.outputs.customerId
  agent:
    role: SupportAgent
    description: "The support agent reviewing the request"
    ref: $setup.outputs.agentId
  manager:
    role: SupportManager
    description: "The support manager who oversees escalations"
    ref: $setup.outputs.managerId
```

| Field | Required | Type | Description |
|-------|----------|------|-------------|
| `<actorKey>` | — | object | Unique key within the workflow (camelCase) |
| `.role` | Yes | string | Role registered in `info.x-roles` (the same set OpenAPI `x-roles` draws from) |
| `.description` | No | string | Human-readable description of the actor's purpose |
| `.ref` | No | expression | Binds the actor to a recipe-seeded entity via `$setup.outputs.X` |

**Rules**:
- At least one actor must be declared (object must have `minProperties: 1`)
- Actor keys must be camelCase identifiers
- The `role` value must be registered in `info.x-roles` (the same set as OpenAPI `x-roles`)
- The `ref` expression must follow the pattern `$setup.outputs.<name>`
- Recipes execute as an implicit `$system` actor mapped to the project's highest-privileged role — they must not declare `x-actors`

**Rationale**: Scenarios involve multiple users with different permissions acting on the same resources. Without explicit actor declarations, test generators cannot provision authentication contexts or enforce role-based access during execution.

**See also**: `Arazzo_Handbook.md §4.6`, §3.1 `x-roles` (role set), §13.1 `x-setup` (recipe binding)

#### x-doc (workflow level)

**Purpose**: Documentation metadata consumed by the doc generator and tutorial renderer. Provides a PM-facing summary, persona list, and business outcome for a workflow.

**Scope**: Arazzo workflow

**Required**: No (recommended on all scenario workflows)

**Schema**: `schemas/arazzo-extensions/x-doc.schema.json` (variant: `workflowDoc`)

**Shape**:
```yaml
x-doc:
  summary: "Customers can request a refund on a completed order, subject to agent approval."
  personas: [customer, support-agent]
  businessOutcome: "Self-service refund initiation reduces support burden."
```

| Field | Required | Type | Description |
|-------|----------|------|-------------|
| `summary` | Yes | string | One-paragraph PM-facing description |
| `personas` | No | string[] | User personas involved (informational) |
| `businessOutcome` | No | string | Why this workflow matters to the business |

**Rules**:
- When present, `summary` is required
- The workflow-level and step-level variants are mutually exclusive shapes within the same schema (JSON Schema `oneOf`)
- Do not duplicate the Arazzo `info.title` — the summary should add context beyond the title

**Rationale**: Generated documentation needs structured metadata to produce tutorial prose, persona-filtered views, and business-impact summaries. Without `x-doc`, the doc generator can only echo the workflow title.

**See also**: `Arazzo_Handbook.md §4.5`, §13.2 `x-doc (step level)` for the step-level variant

#### x-domain

**Purpose**: Identifies the owning domain of an Arazzo workflow document. Reuses the same domain vocabulary as AsyncAPI channels.

**Scope**: Arazzo workflow (document level)

**Required**: Yes

**Shape**:
```yaml
x-domain: order
```

**Valid values**: A kebab-case domain name drawn from the project's active domain list, or the reserved value `cross-domain`. The active domain list is defined by the project's overlay; the validator loads that list at lint time.

**Rules**:
- The `cross-domain` value is only valid for files under `scenarios/cross-domain/`; the validator enforces this path constraint
- The value determines the file's placement in the directory structure (`domains/{domain}/scenarios/`)

**Rationale**: Domain assignment drives file organization, documentation grouping, and CI impact analysis (which scenarios to run when a domain's OpenAPI operations change).

**See also**: `Arazzo_Handbook.md §4.3`, §12.1 `x-domain` (AsyncAPI channel usage)

#### x-mcp

**Retired, generator `0.24.0`. Delete the block.** Nothing reads it, and a document that still declares it gets one `X_MCP_RETIRED` warning (`specfuse-arazzo-x-mcp-retired` in the kit's Spectral). Tool exposure moves to the MCP manifest (`Project_File.md` §1.5), `safeForAutoInvoke` to `x-effects` (§4.7), and `requiresActorAuth` is derived from `x-actors`.

**See also**: `Arazzo_Handbook.md §4.8`, `Arazzo_Handbook.md §11`

#### x-recipe

**Purpose**: Marks an Arazzo workflow as a setup recipe (test fixture provisioner) rather than a business scenario. Its presence is the recipe/scenario discriminator — there is no separate `x-category` field.

**Scope**: Arazzo workflow

**Required**: Conditional — required on recipe workflows; absent on scenario workflows

**Schema**: `schemas/arazzo-extensions/x-recipe.schema.json`

**Shape**:
```yaml
x-recipe:
  purpose: test-fixture
  extends: [minimal-customer]
  idempotent: true
  estimatedDurationMs: 800
  scope: scenario
```

| Field | Required | Type | Values | Description |
|-------|----------|------|--------|-------------|
| `purpose` | Yes | string | `test-fixture`, `demo-fixture`, `dev-fixture` | What the recipe provisions fixtures for |
| `extends` | No | string[] | Recipe file stems | Single-inheritance composition chain (max depth: 6) |
| `idempotent` | No | boolean | — | Whether running twice produces the same result. Default: `true` |
| `estimatedDurationMs` | No | integer | — | Estimated execution time (informational, for test scheduling) |
| `scope` | No | string | `scenario`, `session` | Lifetime of the fixture. Default: `scenario`. Session scope deferred to Phase 5+. |

**Rules**:
- All workflows in a file must share the same category (all recipes or all scenarios). Mixing is a validator error.
- Recipe composition via `extends` has a max chain depth of 6
- No cycles in the `extends` chain
- No output namespace collisions between parent and child recipes
- Recipes must not declare `x-actors`, `x-as`, or `x-setup`

**Rationale**: Recipes provide the foundation for reproducible test execution — they provision the entities, relationships, and state that scenarios exercise. The discriminator-by-presence pattern avoids a separate `x-category` enum and lets file paths confirm classification visually.

**See also**: `Arazzo_Handbook.md §7`, §13.1 `x-setup` (how scenarios reference recipes)

#### x-setup

**Purpose**: Declares which setup recipe must run before a scenario workflow to provision required test fixtures. The recipe's outputs become available via the `$setup.outputs.X` expression root.

**Scope**: Arazzo workflow (scenario only)

**Required**: No (optional on scenario workflows; forbidden on recipes)

**Schema**: `schemas/arazzo-extensions/x-setup.schema.json`

**Shape**:
```yaml
x-setup:
  recipe: completed-order-with-customer
  inputs:
    orderPlacedDate: "@today-7d"
    customerName: "Acme Co."
```

| Field | Required | Type | Description |
|-------|----------|------|-------------|
| `recipe` | Yes | string | File stem of the recipe (e.g., `completed-order-with-customer` resolves to `completed-order-with-customer.recipe.yaml`) |
| `inputs` | No | object | Values passed to the recipe's workflow `inputs`. Supports date tokens (`@today+3d`, `@now-1h`). |

**Rules**:
- The `recipe` value must resolve to an existing recipe file
- Recipes cannot reference `$setup` — only scenarios may. Recipes compose via `extends`.
- Date tokens in `inputs` values follow the grammar in Arazzo Handbook §8.3
- The recipe's `outputs` become available as `$setup.outputs.X` in the scenario

**Rationale**: Decoupling fixture provisioning (recipes) from business scenario logic (scenarios) enables reuse — the same recipe can back multiple scenarios — and keeps scenario files focused on the behavioral flow under test.

**See also**: `Arazzo_Handbook.md §4.7`, §13.1 `x-recipe` (recipe definition), `Arazzo_Handbook.md §8` (expression reference)

#### x-version

**Purpose**: Lifecycle and status metadata for Arazzo workflows. Unified shape shared across all three spec pillars (OpenAPI, AsyncAPI, Arazzo). Deprecation metadata lives inside this extension — there is no standalone `x-deprecated`.

**Scope**: Arazzo workflow (document level)

**Required**: Yes

**Schema**: `schemas/arazzo-extensions/x-version.schema.json`

**Shape**:
```yaml
x-version:
  current: 1
  status: stable

# Deprecated example:
x-version:
  current: 1
  status: deprecated
  deprecatedAt: "2026-06-01"
  replacedBy: request-refund-v2
  removalDate: "2026-12-01"
```

| Field | Required | Type | Description |
|-------|----------|------|-------------|
| `current` | Yes | integer | Schema version number (>= 1), monotonically increasing |
| `status` | Yes | string | `draft`, `stable`, or `deprecated` |
| `deprecatedAt` | When deprecated | string | ISO date when this version was deprecated |
| `replacedBy` | When deprecated | string | Successor scenario or recipe file stem |
| `removalDate` | No | string | Target date for removing the deprecated version |

**Rules**:
- Both `current` and `status` are always required
- When `status` is `deprecated`, `deprecatedAt` and `replacedBy` become required
- Within the same version, only non-breaking changes are allowed (add steps, add outputs, relax assertions)
- Breaking changes (remove/rename workflows, steps, or outputs; change required inputs) require bumping `current`

**Rationale**: A unified lifecycle extension across all three pillars provides consistent tooling for deprecation tracking, version-gated test generation, and CI enforcement. Embedding deprecation metadata inside `x-version` (rather than a separate `x-deprecated`) keeps lifecycle concerns in one place.

**See also**: `Arazzo_Handbook.md §4.2`, `Arazzo_Handbook.md §10`, §12.2 `x-version` (AsyncAPI usage)

### 13.2 Step-Level Extensions

#### x-as

**Purpose**: Identifies which actor performs a scenario step. The value must reference an actor defined in the workflow's `x-actors`.

**Scope**: Arazzo step

**Required**: Yes on all scenario steps; forbidden on recipe steps

**Schema**: `schemas/arazzo-extensions/x-as.schema.json`

**Shape**:
```yaml
steps:
  - stepId: create-refund-request
    x-as: $customer
    operationId: requestRefund
    requestBody:
      payload:
        orderId: $setup.outputs.orderId
    successCriteria:
      - condition: $statusCode == 201
```

**Rules**:
- The value is a string matching the pattern `$<actorKey>` (e.g., `$customer`, `$agent`)
- The actor key (after the `$` prefix) must resolve to an entry in the workflow's `x-actors`
- Recipe steps execute as the implicit `$system` actor and must not use `x-as`

**Rationale**: Multi-actor scenarios require explicit attribution of each step to a specific user — test generators need to switch authentication contexts, and documentation generators need to show who does what in sequence diagrams.

**See also**: `Arazzo_Handbook.md §5.1`, §13.1 `x-actors`

#### x-async

**Purpose**: Models event-driven interactions within a scenario step. Provides three verbs — `emit` (assert event publication), `await` (wait for an event), and `poll` (poll a REST endpoint) — to bridge the gap between Arazzo's REST-native step model and Specfuse's event-driven architecture.

**Scope**: Arazzo step

**Required**: No (used on steps involving asynchronous behavior)

**Schema**: `schemas/arazzo-extensions/x-async.schema.json`

**Shape**:
```yaml
# emit — assert that the step publishes events
x-async:
  emit:
    - event: Refund.Requested
      expect:
        customerId: $setup.outputs.customerId
      timeout: PT10S

# await — passively wait for an event
x-async:
  await:
    event: CustomerProfile.Enriched
    match:
      customerId: $steps.create-customer.outputs.customerId
    timeout: PT60S
    outputs:
      enrichmentStatus: $message.payload.status

# poll — poll a REST endpoint until a condition is met
x-async:
  poll:
    operationId: getRefund
    parameters:
      refundId: $steps.create-refund-request.outputs.refundId
    until: $response.body#/status == 'validated'
    interval: PT2S
    timeout: PT30S
```

**Verb reference**:

| Verb | Purpose | Key Fields |
|------|---------|------------|
| `emit` | Assert event publication | `event` (required), `expect` (partial payload match), `timeout` (default: `PT10S`) |
| `await` | Wait for an asynchronous event | `event` (required), `match` (payload filter), `timeout` (required), `outputs` (extracted values via `$message.*`) |
| `poll` | Poll a REST endpoint | `operationId` (required), `parameters`, `until` (required condition), `interval` (default: `PT2S`), `timeout` (required) |

**Rules**:
- At least one verb must be present (`emit`, `await`, or `poll`)
- A step may combine `emit` with either `await` or `poll`
- `await` and `poll` are mutually exclusive within the same `x-async` block
- Event names use `{Entity}.{Action}` PascalCase format matching AsyncAPI `x-label`
- Authors never write channel addresses — the validator derives channels from the resolved message
- `await` steps do not declare `operationId` (they are purely event-driven)
- For AI worker flows, assert observable outcomes only (terminal events or REST state), never internal worker details
- **Poll limitation (same-status transitions):** When async processing leaves the status unchanged (e.g., entity stays `draft` after regeneration), the `until` condition is trivially true. Pair `poll` with a preceding `await`, or document the limitation with `x-doc.tutorialNote`. See handbook §6.2.

**Rationale**: Arazzo 1.0.1 has no native async/event primitives. `x-async` bridges this gap with a minimal, self-contained extension that models the three interaction patterns needed for event-driven scenario testing. When Arazzo 1.1.0 ships with native AsyncAPI support, the migration from `x-async.emit`/`x-async.await` to native syntax is mechanical because the extension is nested and self-contained.

**See also**: `Arazzo_Handbook.md §6`, §6.1 `x-emits` (related OpenAPI declaration), §12.2 `x-label` (event identity format)

#### x-doc (step level)

**Purpose**: Step-level documentation metadata for tutorial generation. Provides contextual notes rendered in generated tutorial documentation.

**Scope**: Arazzo step

**Required**: No

**Schema**: `schemas/arazzo-extensions/x-doc.schema.json` (variant: `stepDoc`)

**Shape**:
```yaml
steps:
  - stepId: approve-refund
    x-as: $agent
    operationId: approveRefund
    x-doc:
      tutorialNote: "This step is visible only to support agents with pending refund requests."
```

| Field | Required | Type | Description |
|-------|----------|------|-------------|
| `tutorialNote` | No | string | Contextual note rendered in generated tutorial documentation |

**Rules**:
- The step-level variant has a different shape from the workflow-level variant (JSON Schema `oneOf` discriminates)
- At least one property must be present when `x-doc` is used at step level (`minProperties: 1`)

**Rationale**: Individual steps often need contextual notes that don't fit in the workflow summary — visibility conditions, prerequisite state, or domain-specific caveats. Without step-level `x-doc`, these notes would be lost or embedded in step descriptions that serve a different purpose.

**See also**: `Arazzo_Handbook.md §5.4`, §13.1 `x-doc (workflow level)` for the workflow-level variant

#### x-ui

**Purpose**: Provides UI automation hints consumed by the LLM-driven exploratory runner and the Playwright test generator. Each step may declare user-facing actions, expected visual outcomes, and optional Playwright selectors.

**Scope**: Arazzo step

**Required**: No (optional on steps with user-facing interactions)

**Schema**: `schemas/arazzo-extensions/x-ui.schema.json`

**Shape**:
```yaml
x-ui:
  platform: web
  page: /orders/history
  actions:
    - id: open-order
      text: "Click the order from last week"
    - id: open-refund-dialog
      text: "Click 'Request refund' button"
    - id: confirm-request
      text: "Click 'Confirm' to submit the refund request"
  expect:
    - "A toast confirms the request was submitted"
    - "The order tile shows a 'Refund pending' badge"
  selectors:
    - for: open-order
      playwright: "[data-testid='order-tile-recent']"
    - for: confirm-request
      playwright: "button:has-text('Confirm')"
  captureScreenshot: true
```

| Field | Required | Type | Description |
|-------|----------|------|-------------|
| `platform` | No | string | `web`, `mobile`, or `any`. Default: `any` |
| `page` | No | string | The page or route where this step takes place |
| `actions` | Yes | array | Ordered list of user-facing actions |
| `actions[].id` | Yes | string | Stable identifier (kebab-case) |
| `actions[].text` | Yes | string | Natural-language description for LLM agent and tutorial prose |
| `expect` | No | string[] | Expected visual outcomes after the step completes |
| `selectors` | No | array | Optional Playwright selector hints |
| `selectors[].for` | Yes | string | Must reference an `actions[].id` in the same step |
| `selectors[].playwright` | Yes | string | Playwright selector string |
| `captureScreenshot` | No | boolean | Whether to capture a screenshot after this step. Default: `false` |

**Rules**:
- `actions` is required and must contain at least one item
- Every `selectors[].for` value must match an `actions[].id` in the same step (dangling references are a Spectral error)
- Action `id` values must be kebab-case
- Two consumption modes: LLM-driven (reads `actions[].text` + `expect`) and Playwright (reads `selectors[].playwright`, falls back to LLM-derived selectors)

**Rationale**: Bridging API-level scenarios to UI-level test automation requires structured hints about where actions happen and what the user sees. `x-ui` enables both deterministic Playwright tests (via selectors) and adaptive LLM-driven exploratory testing (via natural-language action descriptions) from a single source of truth.

**See also**: `Arazzo_Handbook.md §5.3`

---

## 14. Pillar Topology Extensions

> **Availability.** The registry shipped in generator `0.6.0` as `info.x-services`, with `holds` and `Read{Entity}`. Generator `0.14.0` renamed it `info.x-pillars`, outright and with no alias (authoring#136); the entry shape, `domains` and `holds`, is unchanged. `extensions --format json` has published the `info`-level surface (`x-domains`, `x-pillars`, `x-roles`) since `0.11.0` (as `x-services` before `0.14.0`). Generator `0.15.0` adds `x-references: { entity, resolve: remote }`, a cross-pillar reference with no replica (§14.11). Nothing here is retroactive: a spec that declares none of it is unaffected in every generator version. See `compatibility.md` §24 and §41.

> **Renamed from `info.x-services`.** A leftover `info.x-services` is never read. It is refused by name — `PILLAR_REGISTRY_LEGACY_KEY` (ERROR) in the generator, `specfuse-pillars-legacy-key` in the kit — whether or not `info.x-pillars` is also present, so a half-finished rename cannot pass for a finished one. Every `SERVICE_*` finding id is now `PILLAR_*` at the same severity, the kit's `specfuse-services-*` rules are now `specfuse-pillars-*`, and `groups[].service` is now `groups[].pillar` (`Project_File.md` §8.13.2). Migrating is a key rename: `x-services:` becomes `x-pillars:`, and any CI filter, suppression list or Spectral baseline keyed on an old id is re-keyed.

### 14.0 What this solves

A **pillar** is a group of whole domains that deploys as one unit and owns one database:

```
pillar      commerce
 └ domain    billing
    └ entity  Invoice
```

The name is deliberately not "service", which reads as a single API, class or endpoint and usually already means something in a codebase — the legacy system a project is migrating off, most often.

A Specfuse spec describes a whole business, and the generator's model of a backend was one project implementing all of it. Splitting that along domain lines was blocked twice over:

1. **Nothing declared which pillar owned which domain**, so nothing could detect two pillars claiming the same one. That check cannot live in `project.json` — a project file is per-generation-run and legitimately exists once per pillar repository, so it can never see two pillars at once.
2. **A pillar that legitimately needed to *read* a neighbour's entity hit a hard failure** (`CROSS_DOMAIN_ENTITY_REFERENCE`) with no supported alternative, so the read side got hand-written outside the generator.

`info.x-pillars` answers the first. `holds` + `Read{Entity}` answer the second.

### 14.1 The two-halves rule — read this before the syntax

**`holds` and `Read{Entity}` are two halves of one declaration, and neither implies the other.** This is the part authors get wrong, and getting it wrong produces a spec that lints clean and generates the wrong thing.

- The **owner** of an entity authors a **`Read{Entity}` schema**, declaring *what slice of my entity may be replicated at all*.
- The **holder** declares **`holds: [{Entity}]`** on its own pillar entry, declaring *and I keep a copy of it*.

Neither half alone is a complete statement:

| you author | what is missing | why it is refused |
|---|---|---|
| `Read{Entity}` only | no holder | it would make **every** group that references `{Entity}` legal, including one whose author never considered keeping a copy |
| `holds` only | no slice | there is nothing to generate — the holder has not been told which fields it may keep |

Both sides are therefore checked, in both directions.

### 14.2 `info.x-pillars`

**Purpose**: declare which pillar owns which domain, and which entities each pillar keeps a replica of.

**Scope**: OpenAPI `info` object. The third registry of the same family as `info.x-domains` and `info.x-roles`.

**Optional**: Yes. A spec that omits it gets one WARNING and every ownership check disables itself. Adoption is entirely opt-in.

**Schema**:

```yaml
info:
  x-domains: [scheduling, roster, user, employee]
  x-pillars:
    scheduling-pillar:
      domains: [scheduling, roster]
      holds:   [User, Employee]        # optional
    identity-pillar:
      domains: [user, employee]
```

| Field | Required | Type | Description |
|-------|----------|------|-------------|
| `<pillar-name>` | — | object | kebab-case pillar name. **Mapping shape only.** |
| `<pillar-name>.domains` | Yes | string[] | Domains this pillar owns. Each **MUST** be a member of `info.x-domains`. |
| `<pillar-name>.holds` | No | string[] | Entity names this pillar keeps a **read-only replica** of. Omit it entirely when the pillar holds nothing. |

**Rules**:

1. **Mapping shape only.** A bare sequence of pillar names is refused — unlike `info.x-domains`, which accepts both forms. A sequence carries no domains and so expresses nothing, and it is reported as a present-but-unreadable registry rather than read as absent.
2. **`domains` is required with no default.** A pillar entry declaring no domains is a typo, not a decision.
3. **A domain has exactly one owner.** Two claimants is an error naming every claimant, because the fix is a choice between them. This is the check the registry exists for.
4. **A claimed domain must be registered** in `info.x-domains`.
5. A registered domain that **no** pillar claims is reported as a gap, not an error — a topology may legitimately be mid-migration.
6. The two registries **degrade independently**: with `info.x-domains` absent, membership and unowned checks are skipped while duplicate-owner and empty-pillar still run.

### 14.3 `holds`

**Purpose**: declare that this pillar keeps a read-only replica of an entity **another** pillar owns.

**Rules**:

1. Every name in `holds` **MUST** be an entity in the spec (a schema carrying `x-entity`).
2. Every name in `holds` **MUST** have a corresponding `Read{Entity}` schema authored by the owner — see §14.1.
3. Holding an entity in a domain the pillar **already owns** is redundant, not wrong: it is a warning, not an error.
4. **`holds` does not silence the cross-boundary census on its own.** What it does is make the crossing *resolvable*: a reference whose target the consuming pillar declared under `holds` resolves to that target's `Read{Entity}` replica instead of failing. An **undeclared** foreign edge still fails with the same code and the same remediation as before.

**A hold means a persisted, event-fed replica, and it changes the holder's generated code.** It is not only a validation declaration. In a group bound with `groups[].pillar`, every reference to a held entity is rebound to its `Read{Entity}` replica. That applies to an `x-references` FK and to the FK column of a `belongsTo`. The holder's EF model then carries a non-owning relationship to a replica **table in the holder's own database**, kept current by the owner's snapshot events (§14.5). The group has to register the artifacts that emit that table and its feed: `heldEntity` and `heldEntityConfiguration`, and `heldEntityHydration` and `heldEntityHydrationTrigger` wherever the events are consumed (`Project_File.md` §11.1). Otherwise the rebound navigation is typed against a class nothing emits. From generator `0.18.0` a missing `heldEntity` is reported as `PROJECT_HELD_ENTITY_MISSING` (warn). `heldEntityConfiguration` belongs in the group that registers `infrastructureProject`: a replica that maps a scalar enum calls `EnumValueConverter<T>`, which only `infrastructureProject` emits, and from `0.18.0` the split is reported as `PROJECT_CONFIGURATION_CONVERTERS_MISSING` (warn). A group with no `pillar` holds nothing and rebinds nothing.

So `holds` is the right declaration only when the holder really keeps a copy. A pillar that reads a neighbour's entity through the owner's API and keeps no copy should not declare a hold. It declares the reference `resolve: remote` instead (§14.11). A `resolve: remote` reference is never rebound, even to a held target.

### 14.4 `Read{Entity}`

**Purpose**: declare exactly what slice of `{Entity}` a foreign pillar may keep as a persisted replica.

**Scope**: `components.schemas`, named `Read` + the source entity's name. It is the **fourth member** of the `New*` / `Update*` / `Basic*` derived-model family.

> **A `Read{Entity}` is not "a read model".** That phrase already means two other things in Specfuse, and conflating them is how the store/wire distinction gets lost:
>
> | term | what it is |
> |---|---|
> | `x-operation.category: query` | a **read-side operation** — the CQRS sense |
> | `Basic*` | a **lightweight response projection** — a wire shape in the Api layer |
> | **`Read{Entity}`** | a **store shape** — the replica table a foreign pillar persists |
>
> Say "replica" or "`Read{Entity}`". `Basic*` was deliberately **not** reused: it carries expandable refs and lives in the Api layer, and reusing it would weld a consuming pillar's database table to another team's response DTO.

**Rules**:

1. **It MUST carry the source's primary key** — a property named `id`, or `{Entity}Id`. A replica row with no key has nothing for an inbox handler to upsert on.
2. **It MUST NOT embed another entity or a `Basic*`.** Flatten to the foreign key instead. Enum- and value-object-typed properties are fine and are the intended way to carry structured values.
3. **It MUST NOT appear as a request body, a response, or a projection embed** (`x-expand-of` / `x-projection`). It is a store shape, not a wire shape. Put the entity or its `Basic*` on the wire.
4. **The source entity MUST declare `x-entity.delete`.** Absent resolves to `hard` by fallback, and a replica's removal semantics derive from that value — silence is not a fact a replica can be built on. See §1.1.
5. **Under `delete: soft`, the `Read{Entity}` MUST carry the deletion-state property** (`deletedAt`). Without it the replica can never represent an archived row, and every holding pillar serves data the owner considers gone.
6. A `Read{Entity}` **should carry the tenant foreign key** on a multi-tenant entity. A replica the holder cannot scope by tenant is a cross-tenant read waiting to happen, and the column cannot be added later without a migration in every holding pillar.

**Example** — `booking-pillar` holds `Restaurant`, which `catalog-pillar` owns and authors the replicable slice for:

```yaml
info:
  x-domains: [catalog, booking]
  x-pillars:
    catalog-pillar:
      domains: [catalog]
    booking-pillar:
      domains: [booking]
      holds: [Restaurant]

components:
  schemas:
    ReadRestaurant:
      type: object
      required: [id, companyId, name]
      properties:
        id:        { type: string, format: uuid }   # the source's primary key
        companyId: { type: string, format: uuid }   # the tenant FK — scope the replica
        name:      { type: string }
        cuisine:   { $ref: './CuisineType.yaml' }   # an enum is fine
        # `Restaurant` declares x-entity.delete: soft, so the replica must be
        # able to represent an archived row.
        deletedAt: { type: string, format: date-time, nullable: true }
```

### 14.5 Keeping a replica in step — the event surface the owner owes

A replica is fed by the owner's events, so declaring one puts requirements on the owner's **AsyncAPI** surface. The owner must publish create-, update- and removal-class events for the held entity, and:

1. **The payload must be a `{Entity}Snapshot`.** An event whose payload is not a snapshot has nothing to fill the replica's columns with.
2. **The snapshot must carry the entity's *own* primary key.** The event envelope's `AggregateId` is the aggregate **root's** id, so for a non-root entity a handler keying on it would upsert the wrong row. This is not a rare case — on a real 24-domain bundle, roughly **two in five** replication targets were not aggregate roots.
3. **Removal-class events are identified from the structured `x-label.action` read against the declared delete mode** (§12.2) — **not** by matching a literal `Created` / `Updated` / `Deleted` triple. `Archived`, `Deactivated` and `Anonymized` are all correct removal-class actions, and on a real bundle fewer than half of the publishing entities used the literal triple.
4. **Under `delete: soft` there is no removal event to look for** — an archive is an update. The removal-event requirement applies only to a `delete: hard` source.
5. **A hand-authored async worker that already consumes the same channel** is reported rather than left to compete silently with the generated one. Delete the hand-written consumer when adopting `holds`.

### 14.6 Binding a generation group to a pillar

`project.json` gains `groups[].pillar`, which binds a group to a pillar name in `info.x-pillars`; the pillar's owned domains expand into the ordinary include-filter that `groups[].domains` writes by hand. `pillar` and `domains` are **mutually exclusive**. See `Project_File.md` §8.13.2.

A pillar-bound C# group that renders `service` for an operation whose `x-emits` links to an AsyncAPI message needs `eventRuntime` registered in the project, like any other C# group: without it, `validate` and `generate` fail with `PROJECT_EVENT_RUNTIME_REQUIRED`. From generator `0.17.0` the finding counts only the operations the group's pillar keeps, so a pillar with no event-emitting entity is not flagged. At `0.16.0` every pillar-bound group was flagged once per `x-emits` operation in the whole spec (`clabonte/generator#2651`; `Project_File.md` §10).

Only a pillar-bound group applies holds (§14.3). At generator `0.17.0`, as at `0.15.0` and `0.16.0`, a cross-pillar `belongsTo` or `x-references` with a hold, or a `resolve: remote` reference with none, generates in both pillars' groups. A cross-pillar reverse `hasMany`/`hasOne` and a child route nested under another pillar's parent still fail. See §14.10.

### 14.7 One bundle or many — the choice this vocabulary does *not* make for you

**The generator does not subset one spec per pillar.** It reads the spec it is given. `info.x-pillars` is a *declaration*, not a build step, and it leaves two viable topologies:

| topology | how it works | cost |
|---|---|---|
| **Single bundle, many groups** | one master spec, one `project.json` per pillar repo (or one file with N groups), each group bound with `groups[].pillar` | no new tooling; every pillar repo resolves the whole spec |
| **Split bundles** | a specs-side splitter derives a per-pillar bundle from the master spec, using `info.x-pillars` as its manifest; each pillar repo runs the generator against its own bundle | needs a splitter you own; each repo sees only its own surface |

Both need `info.x-pillars`; neither needs a generator change, since N `project.json` files already work. Start with the single bundle — it is the cheaper of the two and it is what proves the topology is right before you build tooling around it.

### 14.8 Adoption order

Adoption is opt-in and the checks are gated on a declaration, so there is no forced migration. When you do adopt:

1. **Declare `x-entity.delete` on every entity you intend to replicate, first.** It is a prerequisite for every replica rule, and it is independently valuable — it is what makes soft-delete semantics explicit rather than inferred (§1.1). Expect this to be the largest single piece of work; the key is commonly declared nowhere.
2. **Declare `info.x-pillars` for the topology you actually intend to deploy** — not one pillar per domain. A mechanical one-pillar-per-domain registry produces a `holds` count nobody would ship.

   **Measure the cost in `holds` pairs, not in crossing references — the two move very differently.** On a real 24-domain bundle, moving from one-pillar-per-domain to a five-pillar split cut crossings only **168 → 138** (18%) while cutting `holds` pairs **99 → 36** (64%) and `Read{Entity}` schemas 29 → 22. Consolidating the hot entities into one pillar does not remove the crossings, because every *other* pillar still reaches them — but it collapses the number of distinct (pillar, entity) pairs you have to author, which is the work. Quote the pairs.
3. **Rank replication targets by how many domains reference them**, and author the `Read{Entity}` schemas for the top handful first. Reference graphs are heavily concentrated: on that same bundle four target entities carried **127 of 168** crossing edges between them, each referenced from nearly every domain. Re-derive the ranking rather than inheriting one — it has already shifted once between two measurements two days apart.
4. **Then declare `holds`** on the pillars that need each target, and fix what the pairing rules report.
5. **Re-run validation and use its output as the work list.** Do not plan from a count someone measured against an older bundle — the ranking moves.
6. **Validate the project file, then generate every pillar.** `validate` on a bundled spec runs the pillar rules in §14.9. Some failures only appear when a group's context is built for one pillar: `validate <project>.json` builds it, while spec-level `validate` and the Spectral layers do not. A spec can be green at the spec level and still fail to generate for every pillar. Give the project file one group per pillar, each with `groups[].pillar`, and validate that file.

   Even that is not the whole bar. At generator `0.17.0`, as at `0.15.0` and `0.16.0`, a child-create operation nested under a held parent's path still passes project-level `validate` and fails `generate`, in both pillars' groups (§14.10). A nested **list** is caught by `validate` from `0.17.0`. Run `generate` for each pillar-bound group before calling the topology done. §14.10 lists the shapes that fail at generator `0.17.0`.

### 14.9 Kit Spectral rules and their generator counterparts

The kit lints this vocabulary in the editor; the generator validates it at generate time. Each kit rule mirrors a generator finding id at the same severity, with one deliberate exception. `PILLAR_REGISTRY_UNREADABLE` is a WARNING in the jar, but `specfuse-pillars-registry-shape` is an `error` and is also stricter: it rejects an unknown key inside a pillar entry (a `hold:` typo for `holds:`), which the jar ignores. A misspelt `holds` means no hold is declared, so every reference it was meant to cover turns into a `PILLAR_CROSS_BOUNDARY_REFERENCE` ERROR somewhere else. The lint names the typo instead. Severities re-verified against generator `0.12.0`; ids re-verified against `0.14.0`, which renamed every `SERVICE_*` id to `PILLAR_*` without changing a severity.

| kit Spectral rule | severity | generator finding id(s) |
|---|---|---|
| `specfuse-pillars-legacy-key` | error | `PILLAR_REGISTRY_LEGACY_KEY` |
| `specfuse-pillars-registry-shape` | error | `PILLAR_REGISTRY_UNREADABLE`, `PILLAR_ENTRY_UNREADABLE`, `PILLAR_DOMAINS_MISSING` |
| `specfuse-pillars-domain-single-owner` | error | `PILLAR_DOMAIN_DUPLICATE_OWNER` |
| `specfuse-pillars-domain-registered` | error | `PILLAR_DOMAIN_UNREGISTERED` |
| `specfuse-pillars-holds-pairing` | error | `PILLAR_HOLDS_UNKNOWN_ENTITY`, `PILLAR_HOLDS_NO_READ_MODEL` |
| `specfuse-read-model-unheld` | warn | `READ_MODEL_UNHELD` |
| `specfuse-read-model-primary-key` | error | `READ_MODEL_NO_PRIMARY_KEY` |
| `specfuse-read-model-nested-entity` | error | `READ_MODEL_NESTED_ENTITY` |
| `specfuse-read-model-not-a-wire-type` | error | `READ_MODEL_NOT_A_WIRE_TYPE` |
| `specfuse-read-model-source-delete` | error | `READ_MODEL_SOURCE_DELETE_UNDECLARED`, `READ_MODEL_MISSING_DELETION_STATE` |

**Generator-only, with no kit rule** — each needs the AsyncAPI surface, the OpenAPI surface, or both at once, which no single Spectral run has:

`PILLAR_REGISTRY_MISSING` (warn) · `PILLAR_DOMAIN_UNOWNED` (warn) · `PILLAR_HOLDS_OWNED_ENTITY` (warn) · `PILLAR_CROSS_BOUNDARY_REFERENCE` · `PILLAR_BOUNDARY_OWNER_UNKNOWN` (warn) · `PILLAR_REMOTE_REFERENCE_ALSO_HELD` (warn, `0.15.0`) · `PILLAR_REMOTE_REFERENCE_SAME_PILLAR` (warn, `0.15.0`) · `READ_MODEL_MISSING_TENANT_KEY` · `READ_MODEL_NOT_HYDRATABLE` · `READ_MODEL_SNAPSHOT_MISSING_KEY` · `READ_MODEL_NO_SNAPSHOT` (warn) · `READ_MODEL_NO_CREATE_EVENT` · `READ_MODEL_NO_UPDATE_EVENT` · `READ_MODEL_NO_REMOVAL_EVENT` · `READ_MODEL_EVENT_PAYLOAD_NOT_SNAPSHOT` · `READ_MODEL_SNAPSHOT_VERSION_DRIFT` (ERROR when the read model's field survives only in a deprecated snapshot version; warn when the canonical snapshot still carries it) · `READ_MODEL_NO_ORDERING_KEY` (warn) · `READ_MODEL_DUPLICATE_CONSUMER`

**`PILLAR_CROSS_BOUNDARY_REFERENCE` is the one finding that can turn a green `validate` red.** It reports every reference whose target is owned by a different pillar and is not covered by a `Read{Entity}` + `holds` pair. It fires **only** on a spec that declares `info.x-pillars`, so it cannot affect a project that has not adopted the vocabulary — but once you do adopt, it is an ERROR, not a warning. It is satisfiable by authoring the pairs, by declaring the reference `x-references: { entity: <Target>, resolve: remote }` (generator `0.15.0`, §14.11), or by declaring it opaque with `x-references: none` (§1.7). The census accepts the first two and skips the third. Since generator `0.15.0` it also reports a cross-pillar `hasMany`/`hasOne` **even when the target is held**: the child's `belongsTo` is the crossing, and the reverse edge must go (§14.10).

**Passing this census does not mean every pillar generates.** At generator `0.18.0`, as at `0.15.0` through `0.17.0`, the census and pillar-bound generation agree on every edge kind measured in §14.10. A route nested under another pillar's parent passes the census and fails `validate`: a nested list from `0.17.0` (`OPERATION_NESTED_LIST_NO_RELATIONSHIP`), a nested create, update, replace or delete from `0.18.0` (`OPERATION_NESTED_CROSS_PILLAR`). See §14.10.

### 14.10 Cross-pillar edges at generator `0.18.0`: what generates

Everything below was measured at generator `0.15.0` and re-measured at `0.16.0`, `0.17.0` and `0.18.0`, on a copy of `examples/hello-orders` split into two pillars. Every row of the table gave the same verdict on all four jars. Every generating row produced byte-identical C# at `0.16.0` and `0.17.0`, and at `0.18.0` differed from `0.17.0` in one file, `ConfigureServices.g.cs`, whose service registrations are now fully qualified (`clabonte/generator#2678`). The `0.16.0` and `0.17.0` re-measures held `Customer` only and reached `Tenant` through `resolve: remote`:

- `core` owns `tenant` and `customer`;
- `sales` owns `order`;
- `Order` refers to `Tenant` and `Customer`;
- a row that says "held" means `sales` holds `Tenant` and `Customer`, with flat `ReadTenant` and `ReadCustomer` schemas and the owner's create, update and removal events;
- the nested `/customers/{customerId}/orders` routes were flattened to `/orders` (see the routes bullet below).

"Holder" is `sales`, the child's pillar. "Owner" is `core`, the parent's pillar. Each verdict is `generate` for one C# group bound to that pillar, with `entity`, `valueObject`, `enum`, `domainModel`, `domainProject`, `heldEntity` and `heldEntityConfiguration` registered. That set is for measuring generation, not a project layout: a project registers `heldEntityConfiguration` beside `infrastructureProject` (§14.3), and none of the measured replicas maps an enum, so `PROJECT_CONFIGURATION_CONVERTERS_MISSING` does not fire on it. The project-level `validate` gave the same verdict as `generate` on every row. The same spec run through the `0.14.0` jar reproduced the `0.14.0` column, the verdicts this section recorded at that pin.

| how `Order` refers to its parent | holder's group | owner's group | at `0.14.0` |
|---|---|---|---|
| `belongsTo`, parent held, **and** the owner declares the reverse `hasMany: [Order]` | **fails**, `PILLAR_CROSS_BOUNDARY_REFERENCE` on the `hasMany` | **fails**, the same finding | with `core` holding `Order`: holder `PROPERTY_DUPLICATE` (`clabonte/generator#2393`), owner `CROSS_DOMAIN_ENTITY_REFERENCE` (`#2394`); without, as now |
| `belongsTo`, parent held, **no** reverse edge | generates; the FK binds to `Read{Parent}` | generates; the parent has no navigation to `Order` | owner failed, `CROSS_DOMAIN_ENTITY_REFERENCE` (`#2394`) |
| `x-references: <Parent>`, parent held | generates; the FK binds to `Read{Parent}` | generates | same |
| `x-references: { entity: <Parent>, resolve: remote }`, no hold | generates; plain uuid column | generates | not available (`#2397`) |
| `x-references: none` on a property named `{parent}Id` (`tenantId`), no hold | generates; plain uuid column | generates | holder failed, `CROSS_DOMAIN_ENTITY_REFERENCE` (`#2400`) |
| `x-references: none` on a property named otherwise (`tenantRef`), no hold | generates; plain uuid column | generates | same |

The `resolve: remote` row was measured twice: once with `Customer` remote and `Tenant` still held through `x-references: Tenant`, and once with both remote and no `holds` at all. Both generated in both groups.

What follows from the table:

- **Never declare a reverse `hasMany`/`hasOne` across a pillar boundary.** A parent cannot navigate to children stored in another pillar's database. `PILLAR_CROSS_BOUNDARY_REFERENCE` now reports the reverse edge even when the child is held. Its fix says to drop the reverse edge, because the child's `belongsTo` is the crossing. It is a spec-level finding: the spec-level `validate` reported it too. Holding `Order` in `core` made no difference. `RELATIONSHIP_SYMMETRY` does not require the reverse edge when the child's pillar holds the parent, so dropping it is legal.
- **A cross-pillar `belongsTo` with a hold now generates on both sides.** The owner's group builds no inverse navigation from another pillar's child. In the holder's group the child's FK binds to the `Read{Parent}` replica. A child declared `type: entity` can keep its `belongsTo`. Measured with a parent in one pillar and a child in another, each pillar holding the other's entity: the child stayed an `entity` with `belongsTo`, and both groups generated (authoring#146). At `0.14.0` the owner's group failed this way, and the workaround was `x-references: <Parent>` with the child retyped as an `aggregate`. That form still generates, but it is no longer needed.
- **Replacing a `belongsTo` still needs the retype.** An `entity` with no `belongsTo` is `ENTITY_ORPHAN`, whatever its `x-references` say. Measured with `resolve: remote` in place of the `belongsTo` above: the child as an `entity` failed both groups with `ENTITY_ORPHAN`, and as an `aggregate` it generated both.
- **Do not nest a child's routes under a parent owned by another pillar.** Neither group builds the cross-pillar edge as ownership: the holder sees a replica, the owner sees no inverse. Measured at `0.18.0` with `belongsTo` in place:
  - **A nested create** (`POST /customers/{customerId}/orders`) fails spec-level and project-level `validate` from `0.18.0` with `OPERATION_NESTED_CROSS_PILLAR` (ERROR), naming both pillars and the fix: move the operation to the entity's own path (`clabonte/generator#2680`). The same applies to a nested update, replace or delete. Through `0.17.0` both `validate` levels passed and `generate` failed in **both** groups with `OPERATION_PARENT_NOT_OWNER`. A pillar-bound group that owns no entity the operation names no longer fails on it at `generate`, but the spec-level ERROR still stops `generate` unless it runs with `--skip-validation`.
  - **A nested list** (`GET /customers/{customerId}/orders`) fails spec-level and project-level `validate` from `0.17.0` with `OPERATION_NESTED_LIST_NO_RELATIONSHIP` (ERROR), naming both pillars and the fix (`clabonte/generator#2652`). Because it is a spec-level ERROR, it stops `generate` in **every** pillar-bound group, including a pillar that owns neither entity. Generating that pillar anyway needs `--skip-validation`. At `0.16.0` both `validate` levels passed and `generate` failed in every group with `OPERATION_LIST_UNRESOLVED_RELATIONSHIP`, whose message wrongly said the child declares no `belongsTo`. The message now says the edge crosses a pillar boundary.
  - With `resolve: remote` instead of `belongsTo`, the spec-level `validate` already fails, with `OPERATION_PARENT_NOT_OWNER`.

  Put the child's create and list operations at the child's own path, served by the child's pillar.
- **Flattening moves parent and tenant scoping to code you own.** A nested list gets its parent scope from the URL. A flat `/orders` list does not:
  - **A parent-id query parameter narrows the list from generator `0.17.0`.** `customerId` declared on `GET /orders` and listed in `Order`'s `filterableProperties` binds as an equals filter (`API_Handbook.md` §10.3). Through `0.16.0` the generated service ignored it, and only the generic `filter` narrowed a list.
  - **Neither is access control.** The generated query applies the value the caller sends and checks nothing about it. Every generated `HasQueryFilter` tests soft deletion only, and `I{Tenant}Scoped` stamps event envelopes and picks the per-tenant encryption key; it adds no query predicate. Row isolation between tenants is consumer code under either route shape. *(True at `0.18.0`, when this was measured. From generator `0.21.0` a C# project that declares `tenancy` gets a generated `Tenant` query filter, and `x-entity.visibility` a `Visibility` one: `Project_File.md` §4.1 and §1.1 "`visibility`".)*
  - **The archived-parent cascade is lost under `resolve: remote`.** A child's soft-delete filter that also hides it when its parent is archived (`e.Parent!.DeletedAt == null`) needs the navigation. Without `belongsTo`, an archived parent's children still appear in lists.
- **The tenancy root has two working forms** for the `I{Tenant}Scoped` marker, which is not row isolation (see the routes bullet). `belongsTo` to the tenant with a hold generates on both sides (second row), and the child carries the `I{Tenant}Scoped` marker. A `resolve: remote` reference to the tenant carries the marker with no `belongsTo` and no hold (§14.11). Measured with a `tenancy` block: under `belongsTo` and under `resolve: remote`, `Order` implemented the tenant marker. Under `x-references: Tenant` and under `x-references: none`, it did not. The generated `Order` events carried the marker in all four cases.
- **The C# Domain no longer maps `Read{Entity}`** (`clabonte/generator#2392`). At `0.15.0` the generated C# maps through Mapperly, and no group emits an `AutoMapperProfile.g.cs`. In the measured groups, no generated file names a `Read{Entity}` except the replica's own entity and configuration and the holder's entity whose FK binds to it. Dart and TypeScript `dto` groups no longer emit a `Read{Entity}` client type. Checked with `dotnet build` on an unbound C# group of the held spec, with the domain artifacts it needs to compile (`domainValidation`, `domainExceptions`, `serviceInterface`, `service`, `repositoryInterface`, `event`, `eventRuntime`, `tenancyMarker`, `snapshot`, and a `tenancy` block). At `0.15.0` it built with 0 errors. At `0.14.0` it failed with `CS0246` on `ReadTenant`, `ReadOrder` and `ReadCustomer` in `AutoMapperProfile.g.cs`.
- **`snapshot` follows the pillar from generator `0.16.0`** (`clabonte/generator#2568`). A pillar-bound group emits only the `{Entity}Snapshot` and `{Entity}SnapshotChanges` of the entities it owns: `core` gets `CustomerSnapshot`, `sales` gets `OrderSnapshot` and `OrderLineSnapshot`. At `0.15.0` and `0.14.0` every group emitted every snapshot, and each foreign one failed `CS0246` on the entity it maps from. An unbound group emits exactly what it did before.
- **A pillar-bound C# group with `event` and `service` compiles from generator `0.17.0`** (`clabonte/generator#2639`). Each filtered group, under `pillar` or `groups[].domains`, emits the `{Message}Event` classes of the entities it owns: an event is scoped by the domain of its `x-label.entity`. Measured with `dotnet build`: `core` gets the `Customer*Event` classes, `sales` the `Order*Event` and `OrderLine*Event` classes, and the event and service files of both groups build. At `0.16.0` and `0.15.0`, `event` emitted no `{Message}Event` class in a filtered group while `Default{Entity}Service` constructed them, so every such group failed `CS0246`. Consequences: an event on an in-scope channel whose labelled entity another group owns is dropped from that group, and the Markdown event catalog, the data-protection audit and the Python per-message events of a filtered group list its own events instead of none.

These verdicts are tied to `0.18.0`; re-measure them at every pin bump (`compatibility.md` §44).

### 14.11 A pillar that reads without keeping a copy

`holds` describes one consistency model: the owner publishes, and the holder keeps an eventually-consistent replica. A topology where each pillar owns one database and no pillar stores another's data is the opposite model. There, a pillar reads a neighbour's entity through the owner's API, often behind a cache filled on a miss. The owner then owes a published API contract, not an event feed.

**Do not declare a hold for that.** A hold brings the replica table, the FK rebinding (§14.3), the hydration artifacts and the event-feed rules in §14.5. `READ_MODEL_NO_ORDERING_KEY` and its siblings would then describe hazards of a table that does not exist.

**Declare the reference `resolve: remote`** (generator `0.15.0`, `clabonte/generator#2397`):

```yaml
customerId:
  type: string
  format: uuid
  description: >
    Customer id, owned by the core pillar. Read through the owner's
    getCustomer operation and cached; there is no local foreign key.
  x-references: { entity: Customer, resolve: remote }
```

Measured at `0.15.0` on the two-pillar `hello-orders` split in §14.10, with `Order.customerId` and `Order.tenantId` both `resolve: remote` and no `holds`:

- **Both groups generate.** `PILLAR_CROSS_BOUNDARY_REFERENCE` accepts `resolve: remote` with no `holds` and no `Read{Entity}`. The holder's `Order` has `public Guid CustomerId { get; set; } = Guid.Empty;` and no navigation, FK configuration or replica.
- **The relationship stays visible.** The `entityDiagram` Markdown artifact lists the column as ``→ `Customer` (remote)`` and draws a dashed edge to `Customer`. `x-references: none` records no target, so it cannot do this.
- **It carries the tenancy marker.** This means the marker, not row isolation: no generated query filters by tenant (§14.10, routes bullet). With a `tenancy` block naming `Tenant` (`Project_File.md` §4.1), a `resolve: remote` reference to `Tenant` makes `Order` implement the `I{Tenant}Scoped` marker with no `belongsTo`. `TenancyDerivationValidationRule` accepts it as the tenant chain. `Order`'s events carried the marker too. Checked with `dotnet build` on an unbound group: 0 errors. This is the case `x-references: none` could not express (§14.10 tenancy bullet).
  - **Name the column after `tenancy.tenant.foreignKey`.** The marker's property is the tenancy block's `foreignKey`, not the column that carries the remote reference. From generator `0.16.0` (`clabonte/generator#2569`), a reference on any other column is `TENANT_REMOTE_REFERENCE_FOREIGN_KEY_MISMATCH` (ERROR) at project-level `validate` and at `generate`. The finding names the entity, the column and the expected name; case, `_` and `-` are ignored. Spec-level `validate` does not report it, because it cannot see the `tenancy` block. Rename the column; no alias is generated. At `0.15.0`, `tenantRef` generated, gained the marker, and failed `dotnet build` with `CS0535`.
  - Only the tenant tier is read from a remote reference. In the generator source, a `subTenant` tier still needs `belongsTo`.
- **Two warnings catch a contradictory topology.** Measured, both WARNING:
  - `PILLAR_REMOTE_REFERENCE_ALSO_HELD`: the referencing pillar also `holds` the target, so one edge has two strategies. The column stays a plain uuid; the hold does not rebind it.
  - `PILLAR_REMOTE_REFERENCE_SAME_PILLAR`: the referencing pillar owns the target itself, so there is nothing to resolve remotely.
- **It is declaration only.** No cache-aside reader or API client is generated for the reference. A test builder seeds the column with `Guid.NewGuid()` rather than a `TestSeed` constant the group does not declare (generator CHANGELOG, `#2438`; not measured here).

Rules for the form:

- Drop any cross-pillar `belongsTo`, `hasMany` or `hasOne` for the same link; under this model none of them can exist. If the child is an `entity`, retype it as an `aggregate` (§14.10).
- The `description` is optional, unlike for `none`. It is still the place to name the owner pillar and the operation that resolves the value.
- `x-references: none` is no longer the form for this model. Keep `none` for a uuid that identifies no entity at all (§1.7). Since `#2400` it generates on a property named after an entity, so an existing `none` keeps working. Moving it to `resolve: remote` restores the diagram edge and, for the tenant, the marker.
- A `resolve: remote` reference cannot appear in `belongsTo`. An object entry there is `INVALID_EXTENSION_VALUE`.

**See also**: §1.1 (`x-entity.delete`), §1.7 (`x-references`), §1.9 (`x-expand-of` / `x-projection`), §12.2 (`x-label`), `Project_File.md` §4.1 (`tenancy`) and §8.13 (`groups[].domains` / `groups[].pillar`), `compatibility.md` §24 and §44.

---

This specification ensures consistent, predictable, and maintainable use of vendor extensions across all Specfuse OpenAPI, AsyncAPI, and Arazzo specifications, enabling robust code generation, test generation, and system integration.
