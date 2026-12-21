<!--
Copyright 2026 Specfuse Contributors
Licensed under the Apache License, Version 2.0. See LICENSE.
-->

# Generator releases

The kit pins one generator release at a time (`generator.lock`). This page is the readable account of each pin bump: what the new generator changes for **spec authors** and **component repos**, what to do before you regenerate, which of the generator issues the kit was tracking it fixes, and what the kit changed to match.

The other two places release information lives:

- [`compatibility.md`](https://github.com/specfuse/authoring/blob/main/compatibility.md) is the authoritative pin table: the kit version, the jar, its SHA-256 and the full verification record for each release. This page summarises it and does not repeat the evidence.
- The generator's own `CHANGELOG.md` is the complete list. It lives in the generator repository, which not every kit user can read, so this page is where its kit-facing content is restated.

Newest first. An entry is **pending** until the kit release that pins it is published. A copy of this page ships into every project at `.specfuse/authoring/docs/generator-releases.md`, so the notes for the pin you just upgraded to are already in your repo.

## How to read an entry

| Part | Read it if |
|---|---|
| **Before you regenerate** | always: the changes that make a spec stop validating, or change what generated code does |
| **New in the spec** | you want to use what the release adds |
| **Component repos** | you own a repo that receives generated code |
| **Tracked issues** | you were waiting on a fix |
| **Kit changes** | you want to know what moved in the handbooks, rules and tooling |

## 0.31.0

**Status: published.** Pinned by kit `v0.38.0` (released 2026-12-21) (jar sha256 `a7bad1ca…207b33184`; full record in [`compatibility.md`](https://github.com/specfuse/authoring/blob/main/compatibility.md) §66). Generator release date: 2026-12-21.

### Adopt it in this order

1. **Spec repo: upgrade the kit, commit nothing new yet.** `pipx upgrade specfuse`, then `specfuse authoring upgrade <project>`, then `validate`. The new spec keys fail on an older jar, so everyone who runs the generator has to be on this pin before a spec uses one.
2. **Spec repo: the changes your components depend on.** Grant `unmask` to the roles that reveal masked fields, and declare `x-protection.unmask` where a host decided it in code. Mark webhook receivers. Merge.
3. **Each component: prepare, regenerate, one PR.** The lists below say what to do in the same PR as the regen.
4. **C# only: migrate, deploy, then run `AncestorArchiveReconciler.ReconcileAsync` once**, if the regen adds an `AncestorArchivedAt` column.

### Before you regenerate

**Spec authors.** `hello-orders` and a fresh scaffold validate with 0 errors and the same findings as on `0.30.0`. What can change on yours:

- **Revealing a masked field needs its own scope.** Every entity with a masked field has an implicit scope `<domain>.<Entity>.unmask`. Under `authorization.mode: scopes` an `?unmask=` request without it is a `403`, and `all` does not cover it. `UNMASK_ROLE_LACKS_SCOPE_GRANT` names each role to fix: an ERROR under `scopes`, a WARNING under `roles` and `shadow`. An operation's `x-scopes` may not name it (`OPERATION_SCOPE_UNMASK_DECLARED`, ERROR). See `Vendor_Extensions.md` §1.5.
- **The error responses you declare are now what C# sends.** Check that each `4xx` / `5xx` response declares the shape clients expect: a single `Error` where you declared one, a list where you declared a list. `ERROR_RESPONSE_MEMBER_UNFILLED` (WARNING) names a required envelope member the server cannot fill (`API_Handbook.md` §5).
- **`minItems`, `maxItems` and `uniqueItems` are enforced in C#.** Check that every bound you declare is one you mean.
- **A Service Bus subscription name over 50 characters fails `validate`** (`SERVICE_BUS_SUBSCRIPTION_NAME_TOO_LONG`); it used to fail at generation.
- **⚠ A value-object member declared `atRest: encrypted` in the per-member form was stored in plaintext before this release**, with nothing reported. The kit measured it on `0.30.0`. The scalar form was not affected. If you declared a per-member form, read `Vendor_Extensions.md` §2.1 before anyone applies a migration, and treat data already written that way as unencrypted.

**API clients (C# server)**

- **Error bodies change shape** wherever the spec declares anything but a list. In `hello-orders`, `401`, `403`, `404` and `409` become a single `Error` object, and `412` becomes `{ errors, currentResource }` with an `ETag`.
- **A failed model validation answers the declared `400`**, not ASP.NET's `ValidationProblemDetails`.
- **More `412`s and `404`s:** actions on an optimistic child check `If-Match`; `DELETE` and `PUT` under the wrong parent answer `404`; a duplicate child answers `409`, not `500`.
- **A masked value-object member arrives masked** (`****6789`) and may be sent back as received.
- **MCP:** enum values in tool schemas are the wire values, matched exactly; a refusal for a missing scope names it.

**C# component repos.** [`csharp-component-guide.md`](csharp-component-guide.md) §9.8 has the ordered list. The ones that break a build, a gate or production:

- **Your starter contract fails** on the new `gen-src/specfuse-stamp.<group>.json` until `gen-contract.yml` admits it: one line.
- **Your own exception filter hides the generated one, or is hidden by it.** Delete the seeded `ExceptionFilter`, register `DeclaredErrorResponseFilter`, and move your cases to an `IExceptionResponseMapper`.
- **`IFieldUnmaskPolicy` and `DenyAllFieldUnmaskPolicy` are removed.**
- **Migration:** `AncestorArchivedAt` on some `hasOne` children, with a one-off reconciler after the deploy.
- **MCP hosts with more than one replica must register a persistent approval store.** The default now works, but in one process.

**Dart/Flutter apps**

- **Typed-error names for seven statuses change:** `<Op>_412` is `<Op>PreconditionFailed`, and likewise for 405 (`MethodNotAllowed`), 408 (`RequestTimeout`), 410 (`Gone`), 413 (`PayloadTooLarge`), 415 (`UnsupportedMediaType`) and 429 (`TooManyRequests`). The factories and `maybeMap` keys follow (`code412` is `preconditionFailed`). Any other `<Op>_<N>` is `<Op>Code<N>`.
- A `format: byte` member is a `Uint8List` that travels as base64; it did not compile before.
- `build_runner` moves to `^2.17.2`.
- A use of a deprecated operation or property is reported by the analyzer. If infos fail your build, expect one finding per use.

**TypeScript apps**

- **A `format: byte` member is a `string` holding base64, not a `Blob`.** Encode a real `Blob` first; drop a cast. A multipart `format: binary` part stays a `Blob`.
- **`axios` moves to `^1.22.0`.** Raise it if your workspace locks an older one.
- Operations on an entity that belongs to two aggregates are back on the client.

**Python components.** A value-object member with per-member `atRest: encrypted` is now encrypted (see the warning above), which changes its column. Each group writes a provenance stamp into `_generated/`; commit it.

### Known issues

- **A child that is its own aggregate ignores the parent in the path** on `GET`, `PATCH` and `DELETE` (`clabonte/generator#3937`). Keep your parent check in the `…Core` override.
- **The `If-Match` check on `{Tag}ApplicationServiceBase` can answer with another parent's child's ETag** (`#3938`).
- **C# list responses send a renamed property under its C# name** (`varVersion` for `version`) (`#3924`).
- **A useless `unmask` grant is usually not reported** as `ROLE_DEAD_GRANT`, although the generator's notes say it is (`#3949`). Measured by the kit; see `Vendor_Extensions.md` §3.1.
- **C#: no `IFieldUnmaskDecision` is generated until some property declares `x-protection.unmask`** (`#3950`), so a host moving off `IFieldUnmaskPolicy` needs that spec change first.
- Unchanged from `0.30.0`: chain-owned events carry no tenant header (`#3295`), tenant-scoped encryption needs a direct tenant parent (`#3372`), a `draft` scenario still gets its test (`#3613`).

### New in the spec

- **The `unmask` grant**, in `info.x-roles` (`Vendor_Extensions.md` §1.5 and §3.2).
- **`x-operation.webhook: true`** leaves a provider-called operation out of every generated client (`Vendor_Extensions.md` §5.1).
- **`masking` and `unmask` on one member of a value object**, at its usage site (`Vendor_Extensions.md` §2.1).
- **MCP manifests:** `summary`, `title` per language, `languages`, `defaultLanguage` and `requires` (`Project_File.md` §1.5).
- **`x-time: floating` on an MCP input** keeps the clock digits the caller sent (`Vendor_Extensions.md` §1.13).
- **`x-trigger-when`** takes spec names inside a value object, `After.settings.overtimeModel`.
- **`encoding.<part>.contentType`** on a multipart upload makes the generated tests send that type.

`0.30.0` refuses the `unmask` grant, `x-operation.webhook` and the new manifest keys with an ERROR, and ignores a value-object member's `masking` without a word. Pin before you declare any of them.

### New in the generated code

- **`specfuse-stamp.<group>.json`** in every group's generated folder: the specs commit and generator version it was built from (`Project_File.md` §8.9).
- **C#:** `IExceptionResponseMapper`; `Arrange{OperationId}` hooks in functional tests; `QuerySpecification.IgnoreAutoIncludes`; approval links and per-caller toolsets for MCP hosts; a liveness check for in-process schedules.

### Tracked issues

Fixed: `clabonte/generator#3573` in full (a refused MCP tool names the missing scope) and `#3856` (the `unmask` scope; kit issue [#231](https://github.com/specfuse/authoring/issues/231)). `#3779` and `#3783` are closed. Still open: `#3295`, `#3372`, `#3613`, `#3615`, `#3616`, `#3618`, `#3619`, `#3782`, `#3784`.

### Kit changes

- **`add-component csharp` seeds the generated `DeclaredErrorResponseFilter`** and no longer writes an `ExceptionFilter`. Existing repos are not touched.
- **The C# starter contract admits the provenance stamp.** A seeded copy is yours to update.
- **Lint:** an operation that requires an `unmask` scope gets its own message from `specfuse-auth-scopes-shape`.
- Handbooks and `csharp-component-guide.md` §9.8 cover everything above.
- Ships with the coordinator contract (#226 to #230): `specfuse authoring status [--json]`, `state_changed` on every idea, `upgrade --migrate-dossiers`, and stable links into `flows.html`. See [`coordinator-contract.md`](coordinator-contract.md).

## 0.30.0

**Status: published.** Pinned by kit `v0.37.0` (released 2026-12-13) (jar sha256 `5899aa2c…5872931737c`; full record in [`compatibility.md`](https://github.com/specfuse/authoring/blob/main/compatibility.md) §65). Generator release date: 2026-12-13. This entry also covers `0.28.1` and `0.29.0`, which the kit did not pin.

### Before you regenerate

**Spec authors.** `hello-orders` and a fresh scaffold validate with 0 errors. What can change:

- **New WARNING `STRING_MAX_LENGTH_DEFAULTED`**, once per schema whose strings declare no `maxLength`; such a string is limited to 255 characters, as before. Set `info.x-defaults.stringMaxLength`, declare `maxLength`, or mark a string `x-unbounded: true` (`Vendor_Extensions.md` §1.12). Four new ERRORs guard those keys (`STRING_UNBOUNDED_WITH_MAX_LENGTH`, `STRING_INDEX_KEY_UNBOUNDED`, `STRING_INDEX_KEY_TOO_LONG`, `X_DEFAULTS_INVALID`), and `STRING_FORMAT_NOT_ENFORCED` warns about a format the generator does not check.
- **Declared string formats are enforced in C#.** A member declaring `email`, `uri`, `e164`, `iso4217` or one of twenty other formats answers 400 on an invalid value that used to be stored. Check that every `format` you declare is the one you mean.
- **MCP manifests: `MCP_RESPONSE_FIELD_NOT_ON_RESULT` (ERROR).** A `fieldSet` or `responseFields` member the entity has but the bound operation's result type lacks (a `Basic*` list item) used to validate and always return null. Add the member to the returned type, drop it from the selection, or bind an operation that returns the entity (`Project_File.md` §1.5).
- **Enum members inside a flattened value object are stored as strings.** Reordering such an enum no longer changes stored rows, but the regen needs a migration (below).

**API clients (C#)**

- **`Idempotency-Key` is honoured** where the component registers the idempotency runtime: a retry returns the original result with `Idempotency-Replayed: true`; the same key with a different request answers 422 (`API_Handbook.md` §2).
- **A transient database failure answers 503 with `Retry-After`** (MCP: `service_unavailable`). Retry with the same idempotency key.
- **An optional request body may be omitted** without a 415, and a weakened `W/"…"` ETag passes `If-Match`; `If-None-Match: *` answers 304 for an existing resource.
- **MCP:** a value object inside a tool result uses REST's camelCase names; `tools/list` shows a caller only the tools its scopes allow; a tool over an application read model now returns it, less the members the read policy keeps unreadable.

**C# component repos.** [`csharp-component-guide.md`](csharp-component-guide.md) §9.7 has the list. Read it before regenerating; two changes need a migration and a deploy order:

- **The write path is asynchronous.** Generated callers use `…Async`; a hand-written implementer of `IBaseRepository`, `I{Entity}Repository` or `IUnitOfWorkTransaction` must add the async members; a hand-written `SaveChangesAsync` now hides the generated one (CS0108). Sync members are deprecated in doc comments only: `[Obsolete]` arrives in `0.32.0`, removal in `0.34.0`. Retry-on-failure is on by default.
- **Enum columns of a flattened value object move from `int` to `nvarchar(32)`.** Use `ConvertEnumOrdinalColumnToWireString` in place of the scaffolded `AlterColumn`, then `ConvertEnumOrdinalStringsToWireString` once the rollout ends. Not additive.
- **`ScheduledJobRun` gains three nullable columns.** Migrate first, then deploy.
- **`ScenarioPrincipals.TenantAwareFactory` takes a `ScenarioPrincipalEnvelope`**; a host assigning its own factory must change.
- **Many compile fixes** (CS0246, CS0738, CS0234, CS0826). Re-run `apply-gen-patches.sh` and retire each patch that reports `already present`.

**Python components.** A Tier 0 aggregate root (`aiAccess.operations: []`) no longer gets read methods on its AI repository; hand-written calls to `get_<root>` there stop resolving. Enum members of a flattened value object map as `String(32)`.

**Dart/Flutter apps.** A form with an optional field gets an `accepts every optional field empty` test; the unreachable `minLength: 1` check is gone. Regenerate.

### Known issues

- **A `draft` Arazzo scenario still gets its test (`clabonte/generator#3613`).** See `Arazzo_Handbook.md` §10.2.
- **Chain-owned events carry no tenant header (`#3295`).** Unchanged; see `AsyncAPI_Handbook.md`.
- **Under `encryption.keyScope: tenant`, a field two or more `belongsTo` hops below the tenant cannot be encrypted (`#3372`).** Unchanged; see `Project_File.md` §15.
- **MCP local-time twins are verified on fixtures only,** not on a real consumer (`#3779`, `#3782`, `#3783`, `#3784`).

### New in the spec

- **Strings:** `info.x-defaults.stringMaxLength` and `x-unbounded: true` (`Vendor_Extensions.md` §1.12).
- **MCP local time:** `x-tenant-timezone: true` on a string property of the tenant or sub-tenant names its IANA zone; tools scoped to that tenant add a `<name>Local` twin to each `date-time` and a `localTimeZone` member. `x-time: floating` opts a wall-clock `date-time` out (`Vendor_Extensions.md` §1.13). New findings `MCP_TENANT_TIMEZONE_MISPLACED`, `MCP_TENANT_TIMEZONE_AMBIGUOUS`, and the WARNINGs `MCP_TENANT_TIMEZONE_SOURCE_MISSING` and `MCP_TENANT_TIMEZONE_EXAMPLE_NOT_IANA` (`Project_File.md` §1.5).
- **Scenario subjects:** `authorization.claims.subjects` in the project file and Arazzo `x-actors.<actor>.subjects` let an `Employee` actor carry its employee id. New ERRORs `ARAZZO_ACTOR_SUBJECT_UNDECLARED`, `ARAZZO_ACTOR_SUBJECT_UNRESOLVED`, `AUTHORIZATION_SUBJECT_ENTITY_UNKNOWN` and `AUTHORIZATION_SUBJECT_KEY_COLLISION` (`Project_File.md` §16, `Arazzo_Handbook.md` §4.6).
- **Event envelope:** `x-envelope` gains the roles `agentId` and `changeReason`; a write's `X-Agent-Id` and `X-Change-Reason` travel with its events once the trait binds them (`Vendor_Extensions.md` §12.2, `AsyncAPI_Handbook.md`).

The vendor-extension vocabulary gains `x-unbounded` and the two `x-envelope` roles. `x-tenant-timezone`, `x-time` and `info.x-defaults` are read by the jar but not listed by its `extensions` command. The kit's rulesets accept all of them unchanged.

### Tracked issues

Fixed: `clabonte/generator#3677` (read-model MCP tool returned no data), `#3689` (scenario `Employee` actor had no employee id) and `#3743` (field set member missing from the result type), plus the `tools/list` half of `#3573`. Still open: `#3295`, `#3372`, `#3613`, `#3615`, `#3616`, `#3618`, `#3619`, and the refusal half of `#3573`.

### Kit changes

- Handbooks: the new string, local-time, subject and envelope keys; the read-model gap closed; pin-tied notes carried to `0.30.0`.
- `csharp-component-guide.md`: the 0.29/0.30 upgrade (§9.7) and the narrower `TestParentScope` (§4).
- Ships with the backlog scoring work (#215): `specfuse authoring rank`, and `track`, `theme` and `scores` in ideation and intake. Validating that front matter needs `specfuse-orchestrator` ≥ `0.11.0`.

## 0.28.0

**Status: published.** Pinned by kit `v0.36.0` (released 2026-12-02) (jar sha256 `b00d3043…1250a40e`; full record in [`compatibility.md`](https://github.com/specfuse/authoring/blob/main/compatibility.md) §64). Generator release date: 2026-12-02.

### Before you regenerate

**Spec authors.** No new ERROR fires on a spec that does not use the new MCP `output:` key. Two behaviour changes can move generated code:

- **A property named `<entity>Id` binds by name only when its type matches the entity's key.** A plain `string` `gadgetId` beside a uuid-keyed `Gadget` is now a column of its declared length, not a foreign key. Declare `x-references` to keep it a reference (`Vendor_Extensions.md` §1.7).
- **New WARNING `MCP_RESULT_UNREADABLE_FIELD`:** a tool whose result is returned whole carries a member named like a field the read policy excludes (`Project_File.md` §1.5).

**API clients (C#)**

- **An echoed `****` keeps the stored value.** A PUT or PATCH carrying the fill of a whole-value mask (`masking: { first: 0, last: 0 }`) no longer overwrites the field; `****` itself is no longer storable through it. The `pattern: '^(?!\*{4}$).*$'` guard the kit recommended can go (`Vendor_Extensions.md` §1.5).
- **Value objects no longer send `isEmpty` / `isFrozen`** in responses.
- **A uuid query array declared `style: form, explode: false` binds `?ids=a,b`** and answers 400 naming the parameter on an item that is not a uuid.
- **MCP:** a successful preview's summary opens with `Preview only, nothing was saved.` and carries `_meta["dev.specfuse/preview"] = true`.

**C# component repos.** [`csharp-component-guide.md`](csharp-component-guide.md) §9.6 has the list. No migration. The notable items:

- **`TestParentScope`:** have `CreateHttpClient` read `TestParentScope.IdOf(...)` so spare-parent create tests stop answering 403 (§4). Opt-in.
- **`DeclaredEnumResponseConformanceTests`** is generated under `authMatrixTest`, and the hand-off to stacked exception filters now follows MVC's rule.
- **Many compile fixes** (CS0118, CS9035, CS0219, CS1002, CS1503, CS0664, CS0246, and the MCP conformance suite on multi-service servers). Re-run `apply-gen-patches.sh` and retire each patch that reports `already present`.
- **`TestSeed` rows all name the seeded tenant;** required enum query parameters get a real value.

**Python components.** A `type: number` value keeps every digit on the wire through `model_dump_json`. Regenerate; nothing to edit.

**Dart/Flutter apps.** An optional form field with `pattern`, `minLength` or `maxLength` accepts an empty value. Regenerate.

**Scenario docs.** An apostrophe renders as `'`, not `&#39;`. Regenerate the docs.

### Known issues

- **A `draft` Arazzo scenario still gets its test, with no `Skip` (`clabonte/generator#3613`).** Measured on this jar; see `Arazzo_Handbook.md` §10.2.
- **An MCP tool backed by an application read model returns no data (`#3677`),** planned for `0.29.0`.
- **Chain-owned events carry no tenant header (`#3295`).** Unchanged; see `AsyncAPI_Handbook.md`.
- **Under `encryption.keyScope: tenant`, a field two or more `belongsTo` hops below the tenant cannot be encrypted (`#3372`).** Unchanged; see `Project_File.md` §15.

### New in the spec

- **Arazzo:** a date token as a workflow input `default` is resolved when the C# scenario test runs (`Arazzo_Handbook.md` §8.4).
- **MCP manifests:** a composite declares its result with `output: { $ref: ... }`; lists in it are cut at `maxItems` and the result says so. New findings `MCP_OUTPUT_NOT_COMPOSITE`, `MCP_OUTPUT_SCHEMA_UNRESOLVED`, `MCP_OUTPUT_NO_API_MODEL`, `MCP_OUTPUT_RESERVED_PROPERTY`, and the WARNING `MCP_OUTPUT_LIST_UNBOUNDED` (`Project_File.md` §1.5).

The vendor-extension vocabulary is unchanged. The MCP manifest vocabulary gains `output`.

### Tracked issues

Fixed: `clabonte/generator#3614` (`@now` workflow-input default) and `#3617` (whole-value mask echo), both from the 2026-12-01 consumer handoffs, plus `#3509` and `#3626`. Still open: `#3295`, `#3372`, `#3613`, `#3615`, `#3616`, `#3618`, `#3619`, `#3677`.

### Kit changes

- `Arazzo_Handbook.md` §8.4: the workflow-input default workaround is retired; §10.2 re-measured.
- `Vendor_Extensions.md` §1.5 and `API_Handbook.md` §1.4.1: the whole-value mask echo is kept by the server; the `pattern` guard is optional. §1.7: name binding needs a matching key type.
- `Project_File.md` §1.5: composite `output:`, truncation, preview marking, the new findings and the read-model gap.
- `csharp-component-guide.md`: `TestParentScope` (§4) and the 0.28 upgrade (§9.6).
- `AsyncAPI_Handbook.md`: the chain and legacy-header notes carried to this pin.

## 0.27.0

**Status: published.** Pinned by kit `v0.35.0` (released 2026-12-01) (jar sha256 `2ac2fce2…810d84eb7`; full record in [`compatibility.md`](https://github.com/specfuse/authoring/blob/main/compatibility.md) §63). Generator release date: 2026-12-01.

### Now usable

**`mcpHost` on a real manifest.** The warning carried since `0.24.0` is lifted: a real manifest generated, built and passed its conformance tests, and a real client read, previewed and confirmed a write on a local stack. `mcpEvalHarness` is still unverified with a real model. See `Project_File.md` §1.5.

### Before you regenerate

**Spec authors.** These new ERRORs report what used to be dropped silently or break only the build:

- `REQUIRED_PROPERTY_MISSING`: a `required` name with no property (`API_Handbook.md` §1.9).
- `ENTITY_FILTERABLE_PROPERTY_MISSING`, `ENTITY_SEARCHABLE_PROPERTY_UNSEARCHABLE_STORAGE`, and `PROTECTION_ENCRYPTED_SEARCHABLE` on a dotted encrypted entry (`API_Handbook.md` §9). `ENTITY_FILTERABLE_PROPERTY_UNSUPPORTED` is a WARNING.
- `OPERATION_PAGINATED_WITHOUT_PAGE_PARAMETERS`: a paginated list without `page` and `pageSize`, when `apiController` is registered (§1.7).
- `ARTIFACT_SCHEMA_DEPENDENCY` now checks every `Error` member the exceptions fill (§11). The kit's `Error` passes.
- MCP manifests: `MCP_HOST_WITHOUT_MANIFESTS`, `MCP_READ_TOOL_NO_RESULT`, `MCP_COMPOSITE_NO_TENANT_ANCHOR`, and `MCP_INPUT_NOT_PRODUCIBLE` on declared composite inputs. `MCP_CLIENT_TRUST_UNMARKED` is a WARNING.

**API clients (C#)**

- **A list applies `search`.** A caller that sends `search` and expects every row must stop sending it.
- **No undeclared `"unknown"` in a response.** A required enum still at `UNKNOWN` now answers 500, naming the row; an optional one is `null` (`Vendor_Extensions.md` §1.4.1).

**C# component repos.** [`csharp-component-guide.md`](csharp-component-guide.md) §9.5 has the steps.

- **Repository finder signatures gain `string? search = null`** for entities searching owned-type members. Pass the `CancellationToken` by name before the regen; fix Moq lambdas in the regen PR.
- **Under a renaming `dbColumn` override**, encrypted ciphertext and blind-index columns are renamed. Make sure the migration renames rather than drops them.
- **MCP hosts** default to `Stateless`, need a token naming its user, and share a replay guard across replicas.

**Dart/Flutter apps.** Three corrections to the `0.26.0` recipe below:

1. After dropping `custom_lint`, enable `riverpod_lint` as a native analyzer plugin under the top-level `plugins:` key of `analysis_options.yaml` (`riverpod_lint:` with `version: ^3.2.0`), and prefix every existing `// ignore:` for one of its rules as `riverpod_lint/<rule>`.
2. On Flutter 3.50.1, `flutter analyze` drops analyzer-plugin diagnostics for the root package. Run analyze steps and gates as `dart analyze` (for example `dart analyze --fatal-warnings`).
3. The `material.dart` deprecation is an `info`. It fails only a gate that treats infos as fatal, which `flutter analyze` does by default.

### Known issues

- **Chain-owned events carry no tenant header (`clabonte/generator#3295`).** Unchanged; see `AsyncAPI_Handbook.md`.
- **Under `encryption.keyScope: tenant`, a field two or more `belongsTo` hops below the tenant cannot be encrypted (`#3372`).** Unchanged; see `Project_File.md` §15.

### New in the spec

- **MCP manifests:** `server` is any lowercase kebab-case name; a composite declares `inputs:`; `confirmation: server` keeps a tool for the server's own question once a host trusts a client's approval prompt (`Project_File.md` §1.5).

The vendor-extension vocabulary is unchanged. The MCP manifest vocabulary gains `confirmation` and `inputs`.

### Tracked issues

`clabonte/generator#3271` and `#3289` are fixed. Still open: `#3295` and `#3372`.

### Kit changes

- `Project_File.md` §1.5 lifts the MCP host warning and documents the new manifest keys and findings.
- `API_Handbook.md`, `Vendor_Extensions.md` and `AsyncAPI_Handbook.md` document the new findings and behaviour above.
- The C# component guide adds §9.5.
- Also in this kit release: `Project_File.md` §15 states that the `pci` profile floors `pii` project-wide (#204), and four consumer handoffs are adopted (#208): when an AI may write to an entity with `untrusted` fields (`AI_Access_Policy_Framework.md` §3.7), a retrievable third-party secret and the whole-value mask (`Vendor_Extensions.md`), and corrections to the Arazzo `draft` lifecycle and input-default tokens. The generator-side asks are `compatibility.md` follow-up 17 (`clabonte/generator#3613`–`#3619`).

## 0.26.0

**Status: published.** Pinned by kit `v0.34.0` (released 2026-11-27) (jar sha256 `82ed3138…5faf4416`; full record in [`compatibility.md`](https://github.com/specfuse/authoring/blob/main/compatibility.md) §62). Generator release date: 2026-11-27.

### Do not use yet

**Still do not register `mcpHost` or `mcpEvalHarness` on a real manifest.** The preview tool no longer commits, and two other defects are fixed, but on a real manifest the operation-backed tools still fail to compile against the service signatures, and a list tool returns only a success text (`clabonte/generator#3271`). See `Project_File.md` §1.5.

### Before you regenerate

**Spec authors**

- **An `Update*` member typed as a value object's API-model form fails `validate` (ERROR).** `UpdateReview.draft: UpdateDraft` beside `Review.draft: Draft` is `UPDATE_MEMBER_VALUE_OBJECT_FORM`. Reference the value object itself; an update replaces it whole (`API_Handbook.md` §1.5). It never compiled in C#, but a spec generating only Dart, Python or TypeScript passed on `0.25.0`.
- **Two new warnings.** `AI_ACCESS_CREATE_REQUIRED_UNFILLABLE` names a required column an AI worker's create cannot fill (`API_Handbook.md` §1.9). `TENANT_REFERENCE_NOT_WRITE_CHECKED` now also covers a key into a held replica that keeps no tenant column (`Vendor_Extensions.md`, `x-references`).

**Dart/Flutter apps.** The generated `pubspec.yaml` moves to the analyzer-14 line, so the app must move with it. In this order:

1. Raise the app's `environment.sdk` to `>=3.13.0` and `environment.flutter` to `>=3.47.0`.
2. Bump the app's own pins to overlap the generated ones: `flutter_riverpod ^3.5.0`, `riverpod_annotation ^4.0.8`, `riverpod_generator ^4.0.10`, `freezed ^4.0.1`, `build_runner ^2.15.3`, `json_annotation ^4.12.0`, `json_serializable ^6.14.1`.
3. Remove `custom_lint` from `dev_dependencies` and its plugin entry from `analysis_options.yaml`, and move `riverpod_lint` to `>=3.1.9`; generator `0.27.0` corrected this step, see its entry. A lint package of your own built on `custom_lint_builder` must go too; if it lives inside the app's tree, delete it or add it to `analyzer: exclude:`.
4. Run `flutter pub get`, then `dart run build_runner build --delete-conflicting-outputs`, then `dart format .`. The new language version reformats files you did not touch, generated ones included; review that diff on its own.
5. Remove `const` wherever it reaches a generated provider: providers are now `final xProvider = X._();`. Drop `const` from a list literal holding them, and make a `const` variable `final`.
6. Replace any test use of a Riverpod internal API with `ProviderContainer` / `ProviderScope`, and delete the imports that leaves unused.

Your own widgets importing `material.dart` may need the same `// ignore: deprecated_member_use` the generated ones now carry.

**C# component repos.** [`csharp-component-guide.md`](csharp-component-guide.md) §9.4 has the steps.

- **Clean up ordinal outbox `Status` rows before deploying the hosts.** The drainers no longer rewrite `'0'`..`'3'`, so such a row is never sent.
- **One hand-edited migration for `TenantDataKeys`.** Its string columns get bounds, and SQL Server refuses to narrow `State` unless the migration drops and recreates the filtered index around it.
- **A rolled-back unit of work no longer publishes its buffered events.**

**TypeScript test support**

- **A parent-scoped list on a fake serves only that parent's rows** when several parents share a store. A test that seeds children straight into the store must also list them on the parent row, or create them through the fake.

### Known issues

- **Chain-owned events carry no tenant header (`clabonte/generator#3295`).** Unchanged from `0.25.0`; see `AsyncAPI_Handbook.md`.
- **Under `encryption.keyScope: tenant`, a field two or more `belongsTo` hops below the tenant cannot be encrypted (`#3372`).** Declare the tenant as a direct parent, or use `keyScope: global` (`Project_File.md` §15).

### New in the spec

- **A typed C# API client**, `apiClient` with `dto` and `updateDto`, and a test fake, `apiClientFake`, for a service calling another Specfuse service (`Project_File.md` §11.1). Opt-in; nothing changes for a group that does not register them.
- **Arazzo `x-async` may key on the step's own outputs on every step**, not only the first, as the handbook recommends.
- **Encryption under `keyScope: tenant`** accepts an entity whose tenant key is a `resolve: remote` `x-references` to the tenant root.

The vendor-extension vocabulary is unchanged.

### Tracked issues

`clabonte/generator#3365` and `#3366` are fixed: `TestSeed.SeedSpareParents` inserts on SQL Server, and generated create tests no longer route tenant-scoped roles to a spare they cannot reach. Drop the workarounds (`csharp-component-guide.md` §4.4). Still open: `#3271`, `#3289` (closed MCP `server` list), `#3295` and `#3372`.

### Kit changes

- `Project_File.md` documents the C# client artifacts and the `keyScope: tenant` limits, and moves the MCP warning to this pin.
- `API_Handbook.md`, `Vendor_Extensions.md`, `Arazzo_Handbook.md` and `AsyncAPI_Handbook.md` document the new findings and fixes above.
- The C# component guide adds §9.4 and retires the `SeedSpareParents` known failures; `component-repos.md` points Dart apps at the migration recipe.

## 0.25.0

**Status: published.** Pinned by kit `v0.33.0` (released 2026-11-04) (jar sha256 `a8649a70…5df1cc9`; full record in [`compatibility.md`](https://github.com/specfuse/authoring/blob/main/compatibility.md) §61). Generator release date: 2026-11-04.

### Do not use yet

**Still do not register `mcpHost` or `mcpEvalHarness` on a real manifest.** This is unchanged from `0.24.0`: **a preview tool commits instead of rolling back.** FEAT-GEN-2026-0259 tracks the repair.

### Before you regenerate

**Spec authors**

- **A tenant-scoped event must require the tenant header (ERROR).** An event under the tenant, on a trait that leaves the header optional, fails with `ASYNC_TENANT_HEADER_NOT_REQUIRED`. Move it to the tenant-required trait. A nullable tenant foreign key and the sub-tenant are not reported. An event below the tenant through a `belongsTo` chain still has to stay on the global trait: see the known issue below.

**C# component repos.** No migration is required. [`csharp-component-guide.md`](csharp-component-guide.md) §9.3 has the steps.

- **Domain exceptions are no longer wrapped.** A 401, 403, 409, 412 or 422 raised below a service stops answering 500. A test asserting `InternalException` must assert the exception itself. A group with its own exception classes must declare all ten that `domainExceptions` emits.
- **The write guard covers unrestricted callers and tenant crossings.** Under `RecordVisibility.All`, a missing target answers 404, and a reference into another tenant is refused for every caller, including a held `Read{Entity}` replica. A column meant to cross declares `x-references: none`.
- **A bad `filter` value answers 400** for every type, not 500.
- **`BlastRadius` values move.** `RequiresConfirmation` does not.

**TypeScript test support**

- **A generated fake's child create refuses a missing or archived parent.** Seed a live parent into `RepositoryFakeStores` first. Your next regen reports every guarded create as breaking once, because the stored baseline never recorded the guard.

### Known issues

- **An event on an entity below the tenant through a `belongsTo` chain carries no tenant header (`clabonte/generator#3295`).** `validate` treats the entity as global, so requiring the header fails. Validation does not report the missing header, and a subscriber filtering on it misses these events. When this is fixed, those events must move to the tenant-required trait in that upgrade.
- **C#: `TestSeed.SeedSpareParents` can fail the whole seed on a relational provider (`#3366`),** and **some generated create tests answer 403 for a tenant-scoped role (`#3365`).** Both are unchanged from `0.24.0`. See `csharp-component-guide.md` §4.4.

### New in the spec

- **`x-sample: { provider: fixed, format: "null" }`** seeds null on a `nullable: true` scalar (C#, Dart, TypeScript).
- **C# list responses fill the `links` their envelope declares.** Additive on the wire.
- **C# controllers set `Location`, `API-Version` and `ETag`** where the spec declares them. A create with several reads that spell its key sets no `Location`.
- **`deletionState` works on reads below an aggregate root (C#).** It used to be ignored there.

The vendor-extension vocabulary is unchanged.

### Tracked issues

`clabonte/generator#3296` is fixed. `#3295` is open (FEAT-GEN-2026-0269), and `#3289` (the closed MCP `server` list) is planned for `0.26.0`.

### Kit changes

- `AsyncAPI_Handbook.md` adds `ASYNC_TENANT_HEADER_NOT_REQUIRED`, rewrites the tenant-gap warning, and corrects the legacy header window: the `0.24.0` notes said those names were written for that release only, and `0.25.0` still writes them.
- Handbooks and the C# component guide document the changes above.

## 0.24.0

**Status: published.** Pinned by kit `v0.32.0` (released 2026-11-02) (jar sha256 `85d1496e…c088902e7`; full record in [`compatibility.md`](https://github.com/specfuse/authoring/blob/main/compatibility.md) §60). Generator release date: 2026-11-02.

### Do not use yet

**Do not register `mcpHost` or `mcpEvalHarness` on a real manifest at this pin.** They are verified on fixtures only. On a real manifest the generated tools fail to compile, some composite tools advertise required ids a caller cannot obtain, and **a preview tool commits instead of rolling back, so a preview performs the real action with no confirmation.** A group that does not register these artifacts is unaffected. `mcpServerResources`, `validate` and the `MCP_*` findings work as documented.

### Before you regenerate

**Spec authors**

- **`aiAccess` is required (ERROR).** An `x-entity` without it fails `validate` and `generate` with `ENTITY_AIACCESS_MISSING`. To grant nothing, add `aiAccess: { operations: [], reason: "Tier 0 — no AI access" }`. `ENTITY_FIELDSETS_AI_ACCESS_MISSING` no longer exists.
- **A soft-delete parent's foreign keys stop cascading (clabonte/generator#3103).** They are `NoAction` from `0.24.0`, and a migration follows. Code that read ownership from `OnDelete` breaks without a validation error: read `belongsTo` instead (`API_Handbook.md`, "Never infer ownership from `OnDelete`").
- **Event headers must bind the envelope (ERROR).** A message that declares headers and binds no `eventId`, or no tenant or sub-tenant on a scoped event, fails with `ASYNC_ENVELOPE_HEADER_MISSING`. A global event whose headers require the tenant fails with `ASYNC_TENANT_HEADER_ON_GLOBAL_EVENT`. Mark the headers with `x-envelope`, and split a shared trait into a tenant-scoped trait and a tenant-optional one. Neither may layer on the other.
- **Only `application/json` events (ERROR).** Any other resolved content type fails with `ASYNC_CONTENT_TYPE_UNSUPPORTED`. A message declaring none is unaffected.
- **`outboxDialect: postgres` is removed.** It fails the load, and the message names the removal. Remove the key.
- **Arazzo `x-mcp` is retired.** Each document declaring it gets the warning `X_MCP_RETIRED`, and nothing reads the block. Delete it. Tool exposure moves to the MCP manifest, and `safeForAutoInvoke` to `x-effects`.
- **`MCP_OPERATION_CLOSURE_NOT_READABLE` is an ERROR** for a project that sets `mcpManifests`.

**API clients (C#)**

- **`filter` accepts only what the spec lists.** That means `filterableProperties`, plus `Id`, `CreatedAt` and `UpdatedAt`. Searchable properties, foreign keys and properties named `status` are no longer implicitly filterable, and a clause on one answers 400. Add the property to `filterableProperties` to keep it.
- **Enum values match exactly.** A wrong-case value, or `unknown` on an enum that neither declares it nor is `x-extensible`, answers 400.
- **Writes outside the caller's visibility are refused.** In a project declaring `tenancy`, a write outside it answers 403, and a body reference outside it answers 404.

**C# component repos**

Author the EF migrations before you deploy. [`csharp-component-guide.md`](csharp-component-guide.md) has the steps and the order.

- **`AggregateVersion`** is a new column on every entity that is the subject of an event. On an entity without optimistic concurrency it is also the concurrency token, so hand-written writes can now see `DbUpdateConcurrencyException`, and two concurrent child creates can answer 409.
- **`EventOutbox.Status` holds names, not ordinals.** Write this migration by hand, because the scaffolded `AlterColumn` leaves existing rows holding `'0'`. Raw SQL and dashboards reading `Status = 0` must change.
- **`ScheduledJobRun` is a new table.** Without its migration, every timer tick fails.
- **Other migrations:** `EventOutbox` tenancy columns follow `tenancy` when your names are not `CompanyId` / `RestaurantId`. Under a `dbColumn` override, optional scalars, audit columns and the concurrency token are renamed: check that EF renames them rather than dropping and re-adding.
- **Compile breaks:** the runtime functions' constructors gain `heartbeatLogger` and `guard` (CS7036 in a test that builds one). `I{Tag}ApplicationService` gains `filter`, `sort`, `page` or `pageSize` on a non-queryable operation that declares them (CS0535, CS0115).
- **Events:** a tenancy member the payload does not declare leaves the outbox body, so read the envelope header. `BufferedEventCollector.Add` throws on a tenant-scoped body with no tenant. The legacy `companyId` / `restaurantId` / `producedAt` headers are written for this release only.

**Python components**

- A tenant-scoped `emit_*` requires `company_id`; omitting it is a `TypeError` and `None` is a `ValueError`. Grep your call sites.
- A Tier 0 aggregate no longer gets an AI repository. Delete the stale file if a hand-written module used it.
- `EventOutbox.Status` needs its migration first: Python from this release must not run before it is applied. The legacy header names are read for this release only.

### New in the spec

- **`x-entity.fieldSets`:** named subsets of an entity's properties, checked against `aiAccess`.
- **`x-classification: untrusted`:** states provenance, not protection. `x-protection.atRest` is still required beside it.
- **`x-envelope`:** binds an AsyncAPI message header to an envelope role.
- **`x-effects`:** an operation's reversibility, external effects and compensation.
- **`mcpManifests`:** MCP server manifests as a validated input. See the warning above before registering the host artifacts. `server` is a closed list at this pin: `admin`, `compliance`, `inbound`, `ops`, `scheduling`, `workforce`.
- **`workerPlacement.schedules` and `workerPlacement.runtime`:** place scheduled jobs and the event runtime on the generic host, through the new `hostedScheduledJob` and `eventRuntimeHosted` artifacts. A job placed `inProcess` needs the `Cronos` package.

### Tracked issues

FEAT-2026-0243 shipped, so [`Project_File.md`](../handbooks/Project_File.md) §17.2 point 4 (one database per pillar) now applies. MCP repair is open as FEAT-GEN-2026-0259.

### Kit changes

- The OpenAPI ruleset accepts `fieldSets` and `untrusted`. The Arazzo ruleset warns on `x-mcp` instead of checking its shape; `validate-arazzo.sh` drops its `toolName` uniqueness check.
- `hello-orders`, the samples and the scenario agents and skills no longer write `x-mcp`. The agents used to call it required and add it automatically; they now delete it.
- `AsyncAPI_Handbook.md` states where `x-trigger-when` gates emission: not on explicit or hand-written paths.
- `Vendor_Extensions.md` adds author guidance for `x-effects`, the rule for marking a field `untrusted`, and a warning that a client-writable reference to a global entity gets no tenant check.
- `check-extension-vocabulary.py` reads the jar's vocabulary correctly when a surface has no keyed entries.
- Handbooks and the C# component guide document the changes above.

## 0.23.0 (with 0.22.0)

**Status: published.** Pinned by kit `v0.31.0` (jar sha256 `b906ed3f…5ffacc6`; full record in [`compatibility.md`](https://github.com/specfuse/authoring/blob/main/compatibility.md) §59). Generator release dates: 0.22.0 on 2026-10-28, 0.23.0 on 2026-10-29.

The kit goes from **0.21.0 to 0.23.0**; everything below covers both releases.

### Before you regenerate

**Spec authors**

- **Kiosk sessions are admitted per operation (0.22.0, security fix).** Flagging `GET /messages/{messageId}` with `x-kiosk-session: true` used to admit `PATCH` and `DELETE` on the same path. Now only flagged operations are reachable: flag every operation the kiosk app calls. See [`Vendor_Extensions.md`](../handbooks/Vendor_Extensions.md) §3.3.
- **`AMBIGUOUS_LAYER_OWNER` (load failure, 0.23.0).** Two C# groups that emit the same layer (`domainProject`, `infrastructureProject` or `apiProject`) and share no `pillar` now stop the load. Give them distinct `pillar`s, or register the layer's project artifact on one group. See [`Project_File.md`](../handbooks/Project_File.md) §9.
- **Nested `emit.expect` leaves are checked (0.22.0).** A nested leaf naming no payload member is an `ARAZZO_CROSS_SPEC_ERROR`, and an unbindable runtime expression fails generation with `ARAZZO_MATCH_EXPRESSION_UNBOUND`. See [`Arazzo_Handbook.md`](../handbooks/Arazzo_Handbook.md).

**C# component repos**

- **Cross-group namespaces follow each group's `basePackage` (0.23.0).** A project whose `name` differs from its groups' root used to generate `using <name>.Domain…;` and fail to build; it now names the owning group's namespace. If you wrote `using <name>.<Layer>…;` by hand, change it. Nothing moves when `name` already equals the groups' root. See [`Project_File.md`](../handbooks/Project_File.md) §8.5.
- **Call `TestSeed.SeedSpareParents(context)` from `EnsureFakeData()` (0.22.0).** Without it, generated create tests for a reference-only `uniqueBy` answer 404. See [`csharp-component-guide.md`](csharp-component-guide.md) §4.4.
- **Generated service tests assert events (0.22.0).** They check what each event carries and the exact set an update emits. A red test after regen means the service emits the wrong thing: fix the service.
- **`[ScopesRequired]` needs `OperationId` (0.22.0).** In `scopes` mode the filter decides through `IOperationAuthorizer`; a hand-written `[ScopesRequired]` without a catalogued `OperationId` answers 403.
- **`IKioskSessionPolicy` gains two members (0.22.0).** Only a hand-written implementation has to add them.
- **Overrides with optional value-type parameters (0.23.0).** A `{Op}Core` or `manualMethod` delete override with an optional `int`/`Guid` parameter changes it to `int?`/`Guid?`.

### New in the spec

- **Named worker pools (0.22.0).** `workerPlacement.messages.genericHost` can be an object of pools, each its own Deployment. See [`Project_File.md`](../handbooks/Project_File.md) §17.1, and §17.2 for projects with several pillars.
- **`IOperationAuthorizer` (0.22.0).** `authorizationRuntime` emits a transport-neutral check, so a worker or agent tool gets the decision REST makes for an `operationId`.
- **Denial scenarios under `scopes` (0.22.0).** `ARAZZO_ACTOR_LACKS_SCOPE` skips a step asserting `$statusCode == 403`.
- **Nested `emit.expect` maps compile (0.22.0)** under `emitAssertions: strict`, and `$setup.outputs.*` leaves bind.

### Component repos

- Events now name their user: generated controllers and worker handler bases enter `EventActorScope`, so `EventEnvelope.UserId`, the outbox `UserId` and the Service Bus `userId` property are filled. Code emitting on a user's behalf elsewhere wraps it in `EventActorScope.Enter(userId)`.
- Worth knowing from the fixes: optional headers are nullable on controller actions (a GET without `If-None-Match` no longer answers 400); the outbox drainer tags `outbox.claimed` so empty runs can be dropped before export; a `null` in an Arazzo request body compiles; `WithForbiddenRole` no longer fails with "No data found" when there is no role registry.

### Tracked issues

None of the kit's tracked generator issues closed in this pair. Still open for the kit: FEAT-2026-0243 (one database per pillar, `workerPlacement.schedules` / `runtime`), which [`Project_File.md`](../handbooks/Project_File.md) §17.2 marks "next generator release".

### Kit changes

- `specfuse authoring generate` honours a project's own `.specfuse/generator.lock` (version + SHA-256), and `SPECFUSE_GENERATOR_JAR` runs a local jar as unpinned ([#169](https://github.com/specfuse/authoring/issues/169)).
- `generate-scenario-docs.sh` runs the Markdown groups your project file declares, instead of two fixed names ([#191](https://github.com/specfuse/authoring/issues/191)).
- Handbooks document the changes above; the C# component guide adds the new consumer steps. No Spectral change.

## 0.21.0 (with 0.20.0)

**Status: published.** Pinned by kit `v0.29.0` (released 2026-10-28) (jar sha256 `a78b5ea7…27f08a94`; full record in [`compatibility.md`](https://github.com/specfuse/authoring/blob/main/compatibility.md) §58). Generator release date: 2026-10-28.

The kit goes straight from **0.19.0 to 0.21.0**. Generator 0.20.0 (2026-10-25) was never published to the release channel, so its changes reach kit users for the first time with this pin; everything below covers both releases.

### Before you regenerate

Things that validated or behaved one way on 0.19.0 and do not on 0.21.0.

**Spec authors**

- **`OPERATION_EMITS_FOREIGN_ENTITY` (ERROR, 0.21.0).** A generated operation whose `x-emits` names another entity's event now fails `validate` and `generate`. The event belongs to the operation of the entity it is about; move the `x-emits` entry there. See [`API_Handbook.md`](../handbooks/API_Handbook.md).
- **`TRIGGER_REQUIRES_EVENT_RUNTIME_IMPL` (load failure, 0.20.0).** A project that registers `azureFunctionTopicTrigger`, `heldEntityHydrationTrigger` or `hostedTopicConsumer` must also register `eventRuntimeImpl` in some C# group.
- **`ASYNC_SUBSCRIPTION_FILTER_TOO_LONG` (ERROR, 0.21.0).** A topic worker's `filterOverride` longer than the 1024 characters Service Bus accepts on one rule fails `validate`; shorten it or drop it. Filters the generator builds itself are split across rules instead.
- **Scenario `emit.expect` keys are checked (0.21.0)**, whatever `functionalTests.emitAssertions` says: an unknown key is an `ARAZZO_CROSS_SPEC_ERROR`. See [`Arazzo_Handbook.md`](../handbooks/Arazzo_Handbook.md).
- **Hidden rows answer 404, not 403 (0.21.0).** A request for a row the caller's visibility hides now returns 404, so its existence is not disclosed. Scenarios and tests that expected 403 for such a row change.
- **Python AI workers need `primary_model` (0.20.0).** The generated per-worker settings no longer name a model; set `<PREFIX>PRIMARY_MODEL`.
- **`VISIBILITY_NOT_ENFORCED` warnings on Python groups (0.21.0).** A Python group that reads a tenant-filtered table now gets this warning, so a project with Python groups will see new warnings on a spec that has not changed.

**C# component repos**

- **A generated `Tenant` query filter (0.21.0).** In a project that declares `tenancy`, every entity whose `belongsTo` chain reaches the tenant root is filtered by a named `Tenant` query filter in the generated `DbContext`, and the host **must register an `IRecordVisibilityResolver`**. Three consequences to check in hand-written code:
  - a hand-built `new <Context>(options)` (a design-time factory, a CLI tool, a test) throws `RecordVisibilityNotResolvedException` at its first filtered query;
  - a hand-written `ITransactionScopeFactory` that is not an `IRecordVisibilitySource` leaves the visibility unset inside generated handler and job bases, with the same result;
  - a hand-written, unnamed `HasQueryFilter(...)` on a generated entity that carries a generated filter now throws at model build. Generated `IgnoreQueryFilters` calls name the filters they drop (`QueryFilterNames`).

  `tenancy.enforcement: route` (below) is the transition switch for a project that cannot take the filter yet.
- **`Handle<Event>Async` is abstract and `HandleCoreAsync` is gone (0.20.0).** Every typed handler method on a generated event-handler base must be overridden; the deprecated raw-body hook is removed. A handler that only overrode `HandleCoreAsync` no longer compiles.
- **Authorization filters are registered for you (0.20.0).** `AddSpecfuseAuthorization()` now adds the role and scope filters to MVC, so a host that never added them starts answering 401/403 where it answered 200, and a host with **no authentication scheme answers every role-gated request with a 500** (the challenge has nowhere to go). Register one; the `add-component` seed now uses JWT bearer with `MapInboundClaims = false`, since the generated reader looks for the `sub` and `roles` claims ([`csharp-component-guide.md`](csharp-component-guide.md) §4.1).
- **No `tenancy`: the tenant check allows (0.20.0).** Without a `tenancy` block, `ITenantResourceCheck` is the generated `RoleSufficientTenantResourceCheck` (the role gate is the whole decision) instead of a placeholder that threw. Register your own if you relied on the throw.
- **A required event `Context` (0.20.0).** When a payload lists `context` in `required`, the generated write sites set it through a `Supply<Event>Context` hook you override.
- **Timeouts retry (0.21.0).** A handler or job that runs past its spec `timeout` now throws `TimeoutException` and is retried instead of dead-lettered on its first attempt.
- **Python AI workers (0.20.0):** a delivery's inbox claim, its writes and its completion outbox row commit in one transaction, and state-transition workers return `TransitionResult`.

### New in the spec

- **`x-entity.uniqueBy` `where:` and `nullsDistinct: false` (0.20.0).** A unique index can be conditional ("one active per parent") and can treat NULL as a value. See [`Vendor_Extensions.md`](../handbooks/Vendor_Extensions.md).
- **`x-protection.unmask` (0.20.0).** A masked property declares who may unmask it: roles, or the holder of the row (`holder: { property, caller }`). `x-unmask` is now allowed on PUT and PATCH, so a granted field is written instead of dropped as a mask echo. Four new validation codes check the declaration. Kit issue [#182](https://github.com/specfuse/authoring/issues/182).
- **`x-entity.visibility` (0.21.0).** `subTenant`, `tenantWide` or `grantFiltered` (with a `scope` property), and `unscopedRows`, narrow which rows a caller sees inside a tenant. A declaration the generator cannot enforce is a `validate` finding, never a silent no-op.
- **`tenancy.enforcement: route` (0.21.0).** Deprecated on arrival: suppresses the `Tenant` query filter for a project whose list routes do not yet carry the tenant path parameter.
- **`workerPlacement` (0.20.0)** in the project file says whether each topic worker runs on Azure Functions or in a generic host; the new `hostedTopicConsumer` artifact renders the generic-host consumers.
- **`functionalTests.emitAssertions: "strict"` (0.21.0)** makes a generated scenario test fail when a step's declared `x-async.emit` event is never published.
- **`generateUserHelper` (0.20.0)** makes `authorizationRuntime` emit a default `UserHelper.GetUser(ClaimsPrincipal)`; `PROJECT_AUTHORIZATION_RUNTIME_MISSING` warns when role-gated controllers have no authorization runtime.
- **New opt-in Test-group artifacts (0.21.0):** `tenantIsolationTest` (isolation tests over a seeded foreign tenant) and `bareIgnoreSourceScanTest` (fails when hand-written C# calls `IgnoreQueryFilters()` with no argument).
- **Single-tenant C# projects compile services (0.20.0).** `tenancy` is no longer required to register `service` or the event runtime; the three `PROJECT_*_TENANCY_REQUIRED` codes are removed.

### Component repos

- The generator publishes [`CONSUMER-CONTRACT.md`](https://github.com/clabonte/generator/blob/main/docs/CONSUMER-CONTRACT.md) (0.20.0): what its consumer verification harness reads from a component repo, declared a stable interface. The kit's C# starter contract follows it ([`csharp-component-guide.md`](csharp-component-guide.md) §6).
- Worth knowing from the fixes: the generated inbox treats only a key violation as a duplicate; `validate` warns `WORKER_TIMEOUT_EXCEEDS_FUNCTIONS_LOCK_RENEWAL` when a Functions worker can outlive its message lock; `x-manual` operations on an aggregate service compile; OpenAPI specs over 3 MB parse.
- New C# facts for the host: a hand-built `DbContext` needs `UseRecordVisibility(...)`; a `generateUserHelper` project must delete any hand-written `UserHelper` (CS0101); `tenantIsolationTest` needs the Test project to reference Infrastructure; generic-host workers need a `ServiceBusClient` and `AzureServiceBus:TopicName`. Details in [`csharp-component-guide.md`](csharp-component-guide.md) §4 and [`Project_File.md`](../handbooks/Project_File.md) §17.

### Tracked issues

| Issue | What it was | Status |
|---|---|---|
| [clabonte/generator#2882](https://github.com/clabonte/generator/issues/2882) | a kebab-case project name gave an invalid Python package root | fixed in 0.20.0 (`hello-orders` gives `hello_orders_*`) |
| [clabonte/generator#2883](https://github.com/clabonte/generator/issues/2883) | single-tenant C# projects could not compile services | fixed in 0.20.0 |
| [clabonte/generator#2884](https://github.com/clabonte/generator/issues/2884) | names from another project leaked into every project's output | fixed in 0.20.0 |
| [clabonte/generator#2885](https://github.com/clabonte/generator/issues/2885) | publish the consumer contract the QA harness reads | fixed in 0.20.0 (`CONSUMER-CONTRACT.md`) |
| [clabonte/generator#2768](https://github.com/clabonte/generator/issues/2768) | declare in the spec who may unmask a field | fixed in 0.20.0 (`x-protection.unmask`) |

The kit's hold on releases for #2882 to #2884 ends with this pin.

### Kit changes

- `add-component` no longer refuses single-tenant C# projects or kebab-case Python project names, and derives Python package roots exactly as the generator now does.
- Handbooks document the new extensions, project-file keys, artifacts and validation codes above; Spectral checks the shape of `uniqueBy` `where` / `nullsDistinct`, `x-protection.unmask` and `x-entity.visibility`.
- The C# component guide drops the "tenancy is required" workaround and documents the `Tenant` query filter and the resolver the host must register.
- Full record: the `compatibility.md` row for this kit release.

## Earlier releases

Pin bumps before this page existed are recorded only in [`compatibility.md`](https://github.com/specfuse/authoring/blob/main/compatibility.md), one row per kit release:

| Generator | Pinned by kit |
|---|---|
| 0.20.0 | never published; folded into 0.21.0 above |
| 0.19.0 | `v0.28.0` |
| 0.18.0 | `v0.27.0` |
| 0.17.0 | `v0.26.0` |
| 0.16.0 | `v0.25.0` |
| 0.15.0 | `v0.24.0` |
| 0.14.0 | `v0.23.0` |
| 0.13.0 | `v0.20.0` to `v0.22.0` |
| 0.12.0 | `v0.18.0`, `v0.19.0` |
| 0.11.0 | `v0.17.0` |
| 0.9.0 | `v0.15.0`, `v0.16.0` |
| 0.8.0 | `v0.14.0` |
| 0.7.0 | `v0.12.0` to `v0.13.1` |
| 0.6.0 | `v0.11.0` |
| 0.5.8 | `v0.8.0` to `v0.10.0` |

## Adding an entry

At every pin bump (the `bump-generator-pin` skill), add an entry at the top in the shape above, marked **pending**, in the same PR as the `generator.lock` change; flip it to the kit version when that release is published. Write it for the reader who regenerates tomorrow: what breaks first, then what is new, then the issue table. Link the handbook section that explains each item rather than restating it.
