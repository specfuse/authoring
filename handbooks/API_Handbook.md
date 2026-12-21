# API Handbook

This handbook defines authoritative rules for designing REST APIs and OpenAPI specs in a Specfuse project so they're consistent, code-gen friendly, and agent-friendly.

---

## 0) Conventions (global)

- **Casing**
  - **Models (schema names):** PascalCase (`Customer`). A name that is also a JS or DOM global (`Error`, `Event`, `Document`, `Location`) is legal, but from generator `0.15.0` its generated TypeScript type gains a `Model` suffix (`ErrorModel`). See `Project_File.md` §3.3.
  - **Paths, query params, JSON properties, enum values:** camelCase.
  - **Schema properties:** camelCase.
- **Paths & params**
  - Path parameters use `{resourceId}` form (e.g., `{customerId}`, `{orderId}`) even though the model field is `id`.
  - **Direct entity access omits the parent aggregate from the path.** Use `/{resource}/{resourceId}` — never `/parentResources/{parentId}/{resource}/{resourceId}`. The parent context is implied by the resource's own ID. This applies to GET, PATCH, DELETE on a specific resource, and to lifecycle action sub-paths.
    - ✅ `GET /orders/{orderId}`
    - ✅ `PATCH /orderLines/{orderLineId}`
    - ✅ `POST /orders/{orderId}/submit`
    - ❌ `GET /customers/{customerId}/orders/{orderId}`
    - ❌ `PATCH /orders/{orderId}/lines/{orderLineId}`
  - **Collection endpoints (list/create) use the parent path.** Use `/parentResources/{parentId}/{resource}` for scoped collections.
    - ✅ `GET /customers/{customerId}/orders`
    - ✅ `POST /customers/{customerId}/orders`
    - ✅ `POST /orders/{orderId}/lines`
  - **Lifecycle actions** use `POST /{resource}/{resourceId}/{action}` (slash, not colon).
    - ✅ `POST /orders/{orderId}/submit`
    - ✅ `POST /orders/{orderId}/cancel`
    - ❌ `POST /orders/{orderId}:submit`
- **Enums**
  - Never inline inside a model. Define as a separate schema named `{Resource}{EnumName}` (e.g., `OrderStatus`).
  - Enum values are **camelCase**.
  - Clients must tolerate new/unknown enum values.
  - **Reuse before you define.** Check the shared enum files (`common/enums.yaml`, and the enums of the domain you are in) before adding one. An enum that is identical across domains belongs in `common/` with `x-domain: common`, defined once. Identical values with a different meaning stay separate: a cost scale and a confidence scale can both be `low/medium/high` and are still two enums.
  - **Reading `ENUM_VALUE_SET_DUPLICATE`.** The generator compares every pair of enums and reports those whose value sets overlap with a Jaccard ratio of 0.5 or more, ranked higher when the two names share a word, and capped at 50 findings. The message shows the ratio, e.g. `(Jaccard 0.67, shared name token)`. **Jaccard 1.00** means identical value sets: consolidate, unless the meanings differ as above. **Below 1.00** is usually two different enums that share some values; leave them. It is a SUGGESTION, never a build failure. AsyncAPI's equivalent guidance is `AsyncAPI_Handbook.md` §6.5 *Shared Enums*.

---

## 0.1) OpenAPI File Structure (Domain-Driven Organization)

### Directory Structure

```
api/specs/v1/
├── openapi.yaml                    # Main spec file (references all domains)
├── common/                         # Shared components
│   ├── parameters/
│   │   ├── path.yaml              # Path parameters (tenantId, customerId, etc.)
│   │   ├── pagination.yaml        # Pagination parameters (page, pageSize, sort)
│   │   └── ai-integration.yaml    # AI-specific parameters
│   ├── responses/
│   │   └── errors.yaml            # Standard error responses
│   ├── headers/
│   │   └── common.yaml            # Common headers (ETag, API-Version, etc.)
│   ├── securitySchemes/
│   │   └── auth.yaml              # OAuth2 / OIDC configuration
│   ├── enums.yaml                 # Common enums (CurrencyCode, etc.)
│   └── common.yaml                # Other shared components
└── domains/                        # Domain-specific files
    └── {domain}/
        ├── models/                # Schema definitions
        │   ├── {Resource}.yaml
        │   ├── Basic{Resource}.yaml
        │   ├── New{Resource}.yaml
        │   └── ...
        └── operations/            # Operation definitions
            ├── list-{resources}.yaml
            ├── create-{resource}.yaml
            ├── get-{resource}.yaml
            └── ...
```

Domain folder names follow the project's domain naming convention (kebab-case, one folder per bounded context). The active domain list is the **domain registry** declared in `info.x-domains` on the OpenAPI root (see below).

### Domain registry (`info.x-domains`)

`info.x-domains` is the project's authoritative **closed universe** of domains. Every domain the project has must appear here exactly once, keyed by its kebab-case name; nothing outside this map is a valid domain.

```yaml
info:
  title: Acme API
  version: 1.0.0
  x-domains:
    order:
      title: Orders
      description: Order capture, fulfilment, and lifecycle.
    customer:
      title: Customers
      description: Customer accounts and profiles.
```

Every reference to a domain across the three specs resolves against this registry:

- `x-entity.domain` on each OpenAPI entity (`Vendor_Extensions.md §1.1`) — MUST be a registered key (`ENTITY_DOMAIN_UNREGISTERED`, ERROR otherwise).
- `x-domain` on every **non-entity OpenAPI schema** in `components.schemas` — enums, shared shapes, error bodies — MUST be a registered key or the reserved value `common` (`SCHEMA_DOMAIN_REQUIRED` / `SCHEMA_DOMAIN_UNREGISTERED`, ERROR, from generator 0.13.0). See `Vendor_Extensions.md §1.1`, *"Non-entity schemas declare `x-domain`"*.
- `x-domain` on every AsyncAPI channel and Arazzo workflow (`Vendor_Extensions.md §12.1`, `§13.1`) — same key set (plus the reserved `cross-domain` value for Arazzo files under `scenarios/cross-domain/`).
- The `domains/{domain}/` folder name and the entity's PascalCase OpenAPI tag.

A domain key's `title` is the PascalCase display/tag name; `description` is a one-line charter. Adding a domain is a single edit here first — then the folder, tag, and any `domain`/`x-domain` references may use it.

### File Naming Conventions

#### Model Files (in `domains/{domain}/models/`)
- **Full resource**: `{Resource}.yaml` (e.g., `Customer.yaml`)
- **Basic projection**: `Basic{Resource}.yaml` (e.g., `BasicCustomer.yaml`)
- **Create request**: `New{Resource}.yaml` (e.g., `NewCustomer.yaml`)
- **Update request**: `Update{Resource}.yaml` (e.g., `UpdateCustomer.yaml`)
- **Search request**: `{Resource}SearchRequest.yaml`
- **List wrapper**: `{Resource}List.yaml`
- **Enums**: `{EnumName}.yaml` (e.g., `CustomerStatus.yaml`)

#### Operation Files (in `domains/{domain}/operations/`)
- **ALWAYS** named after the `operationId` in **kebab-case**
- Examples:
  - `operationId: listCustomers` → `list-customers.yaml`
  - `operationId: getCustomer` → `get-customer.yaml`
  - `operationId: createCustomer` → `create-customer.yaml`
  - `operationId: updateCustomer` → `update-customer.yaml`
  - `operationId: archiveCustomer` → `archive-customer.yaml`

### OpenAPI Path References

**Direct operation references** (no intermediate resource files):

```yaml
paths:
  /customers/{customerId}:
    parameters:
      - $ref: './common/parameters/path.yaml#/customerId'
    get:
      $ref: './domains/customer/operations/get-customer.yaml#/get'
    patch:
      $ref: './domains/customer/operations/update-customer.yaml#/patch'
    delete:
      $ref: './domains/customer/operations/archive-customer.yaml#/delete'
```

### Operation File Structure

Each operation file contains:
1. **Parameters** (if needed at operation level)
2. **HTTP method** (get, post, patch, delete, put)
3. **Operation definition** (operationId, tags, summary, description, etc.)

Example (`get-customer.yaml`):
```yaml
parameters:
  - $ref: '../../../common/parameters/path.yaml#/customerId'

get:
  operationId: getCustomer
  tags: [Customers]
  summary: Get Customer
  description: |
    Returns a customer by ID with full details.
  x-roles: [Admin, Manager]
  x-scopes: [customer.Customer.read]
  responses:
    '200':
      description: OK
      content:
        application/json:
          schema:
            $ref: '../models/Customer.yaml'
    '404':
      $ref: '../../../common/responses/errors.yaml#/NotFoundError'
```

### Benefits of This Structure

1. **Domain isolation**: Each domain's models and operations are self-contained
2. **Discoverability**: Easy to find operations by operationId
3. **Maintainability**: Changes to one domain don't affect others
4. **Code generation**: Clear boundaries for generating domain-specific clients
5. **No duplication**: Direct references eliminate intermediate files
6. **Consistency**: Same pattern across all domains

### Rules for AI Assistants

When creating or modifying OpenAPI specs:

1. ✅ **DO** place model files in `domains/{domain}/models/`
2. ✅ **DO** name operation files after their operationId in kebab-case
3. ✅ **DO** reference operation files directly from `openapi.yaml`
4. ✅ **DO** use common parameters from `common/parameters/`
5. ❌ **DON'T** create intermediate "resource files" that group operations
6. ❌ **DON'T** use path-based naming for operation files
7. ❌ **DON'T** inline parameters that exist in `common/parameters/`

---

## 1) Resource models & derivatives (Phase #1)

Using **Customer** as an example; apply globally to any resource.

### 1.1 Main resource (full read)
- **Schema name:** `{Resource}` (e.g., `Customer`).
- **Must include:** `id`, `createdAt`, `updatedAt`.
- **Embedding subresources:** only when explicitly requested; default is not embedded.
- **Enums:** use separate schemas (e.g., `CustomerStatus`).

```yaml
components:
  schemas:
    Customer:
      type: object
      required: [id, createdAt, updatedAt]
      properties:
        id:        { type: string, format: uuid }
        createdAt: { type: string, format: date-time }
        updatedAt: { type: string, format: date-time }
        status:    { $ref: '#/components/schemas/CustomerStatus' }
```

### 1.2 Lightweight/list projection
- **Schema name:** `Basic{Resource}` (e.g., `BasicCustomer`).
- **Purpose:** used in list responses and when embedded under a parent; **never** includes subresources.
- **Fields:** subset of the main resource's existing fields. The assistant may suggest fields but must not invent ones that don't exist on `{Resource}`.

```yaml
BasicCustomer:
  type: object
  required: [id]
  properties:
    id:        { type: string, format: uuid }
    firstName: { type: string }
    lastName:  { type: string }
    status:    { $ref: '#/components/schemas/CustomerStatus' }
```

### 1.3 Create request (POST)
- **Schema name:** `New{Resource}` (e.g., `NewCustomer`).
- **Semantics:** client-settable fields only; no `id/createdAt/updatedAt`. Server always generates `id`.

```yaml
NewCustomer:
  type: object
  required: [firstName, lastName]
  properties:
    firstName: { type: string }
    lastName:  { type: string }
```

### 1.4 Full replace request (PUT)
- **Body schema:** **`New{Resource}`** (same as create).
- **Semantics:** full replacement; missing fields reset to defaults.

#### 1.4.1 Fields the client cannot read back

"Missing fields reset" is literal for every ordinary field. It is **not** literal, from generator `0.14.0`, for the fields a client **could not have echoed**: those a GET never returns (`writeOnly`) and those it returns masked (`Vendor_Extensions.md` §1.5, "Masking on the wire, and `x-unmask`").

**What the generated C# `Replace` service does at `0.14.0`.** It loads the stored row, captures the stored value of every **masked** property (a declared `x-protection.masking`, or the default mask an `atRest: encrypted` string gets) and every **`writeOnly`** property, maps the body over the entity, and restores each captured value **when the mapped value is `null`**. `id` and `createdAt` are carried over as before; every other property takes the body's value. Measured on a generated fixture, the emitted service says so in its own comment: *"a null in the body keeps the stored value instead of erasing it. To clear one, send a PATCH."*

| the PUT body carries, for a masked or `writeOnly` field | result |
|---|---|
| nothing (absent) | **keeps** the stored value |
| `null` | **keeps** the stored value — not "clears" |
| a value | sets it |
| the mask it read, e.g. `****6789` | **stores that literal string** — see below |

Through `0.13.0` the same replace erased all of these: an absent `writeOnly` property was reset to its default, and a project that masked responses by hand had the mask written over the real value.

> **A masked date sent back is kept, on PUT and on PATCH (generator `0.19.0`).** A date masked with `x-protection.masking.reveal`, or an `atRest: encrypted` date with no `masking` (masked as `reveal: []`), reads back as a valid date with fixed fills, such as `1990-01-01` for `reveal: [year]` (`Vendor_Extensions.md` §1.5, "Masking a date"). A `pattern` cannot tell it from a real date, so the generated C# replace and the generated PATCH compare the incoming value with **the masked form of the stored value**, on the aggregate path and the related-entity path:
>
> | the body carries, for a masked date | PUT | PATCH |
> |---|---|---|
> | exactly the masked form of the stored date | keeps | keeps |
> | any other date | sets it | sets it |
> | nothing (absent) | keeps | keeps |
> | `null` | keeps | clears, where `nullable: true` |
>
> **The known limit:** a genuine change to exactly the masked form, for example a birth date corrected to `1990-01-01` under `reveal: [year]`, is ignored on both verbs. The only way to store that value is a PATCH to `null` followed by a PATCH to the date, so **declare a `reveal`-masked date `nullable: true`**. Partial string masks still have no echo detection: the bullet below stands for them. The whole-value mask `{ first: 0, last: 0 }` is kept on echo from `0.28.0` (`Vendor_Extensions.md` §1.5).

Three things the write-back does **not** do, each of which a spec author still owns:

- **It does not detect an echoed partial string mask.** (A masked **date**, and from generator `0.28.0` a whole-value `****` mask, are the exceptions; see the note above and `Vendor_Extensions.md` §1.5.) A client that reads `****6789` and sends it back in the PUT body writes `****6789` into the column; the generator adds no echo check. Either give the field a `pattern` the mask cannot match (an SSN `pattern: '^[0-9]{9}$'` rejects `****6789` at the contract), or state in the property's `description` that clients omit unchanged masked fields. The first is enforceable; the second is not.
- **It cannot clear such a field.** `null` keeps, because the generated C# body class cannot tell an absent property from an explicit `null`. Clearing is a **PATCH**: §1.5's tri-state applies a masked or `writeOnly` field only when the body carries it, so absent keeps, a value sets, and `null` clears where the property is `nullable: true`.
- **It covers only the generated C# `Replace`.** Dart and TypeScript clients neither mask nor keep anything — they are clients, and the server decides. A hand-written replace (`x-manual`, or an overridden service method) gets none of this and must keep the values itself. Neither do other targets' generated servers.

`PATCH` has never had this problem: §1.5's tri-state leaves an absent property untouched. So, per resource:

1. **Prefer `PATCH` for edits** on a resource carrying a `writeOnly` or masked property, and set a secret through `POST` or a dedicated action. This is still the default recommendation: it is correct for every target, and it is the only way to clear such a field.
2. **Keep `PUT` on a C# server generated at `0.14.0` or later** and rely on the write-back. With a `New{Resource}` body, as §1.4 prescribes, that means generator `0.15.0` or later (see below). Add a `pattern` to each masked field a client might echo.
3. **Hand-write the replace** for any server that is not a generated C# `Replace`, keeping stored values for absent unreadable fields, and say so in the operation's `description`.

**Do not `require` a masked or `writeOnly` property in a `New{Resource}` a PUT takes as its body.** It makes "absent means keep" inexpressible: the contract would reject the very body the write-back exists for. The generator's rule for it is `MASKED_FIELD_WRITE_ONLY_REQUIRED` / `MASKED_FIELD_MASKING_REQUIRED` (ERROR, both) — the earlier advice to list a `writeOnly` field in `required` as a guard is withdrawn. A `New{Resource}` used only as a `POST` body is out of the rule's scope, since a create has nothing stored to keep.

> **The rule is enforced from generator `0.15.0`, and not at `0.14.0`** (`clabonte/generator#2369`). Through `0.14.0` it read each PUT body's `$ref`, which the validator had already resolved away, so it found no PUT body to check: a `New{Resource}` that a PUT takes by `$ref` and that requires a `writeOnly` field validates `PASSED`. `0.13.0` reported it as an ERROR on the same spec (and, before the rule was narrowed, on a POST-only `New{Resource}` too). Measured on a build of generator main, the same spec fails `validate` with both codes, one per required field. On `0.14.0`, keep such fields out of `required` yourself. See `compatibility.md` §42.

> **Which body a generated C# `Replace` accepts.** From generator `0.15.0`, §1.4's rule and the generator agree (`clabonte/generator#2371`): a PUT may take the `New{Resource}` of the entity it addresses, or, as before, a non-aggregate `x-entity` schema. Any other body is `OPERATION_REPLACE_BODY_UNSUPPORTED` (ERROR) at `validate`: the aggregate's own schema, an `Update*` or `Basic*` derivative, or another entity's `New*`. The finding names the `New{Target}` to use. With a `New{Resource}` body the generated replace applies the body to the stored row, and the server-owned fields — key, parent reference, audit stamps, concurrency token, child collections — stay as stored. Through `0.14.0`, every body but a non-aggregate entity schema passed `validate` and then aborted C# `service` generation with `OPERATION_REPLACE_NON_ENTITY` (*"only supports Entity body parameters"*), so §1.4's body and a generated C# replace could not meet. See `compatibility.md` §42. The write-back above applies wherever the replace is generated; measured on a `New{Resource}` body, it keeps a masked and a `writeOnly` field the same way.

Action requests (`*Request` bodies on `POST …:action`) are not replace bodies and are unaffected: a required `writeOnly` `pin` or `pairingCode` there is correct.

### 1.5 Partial update (PATCH)
- **Schema name:** `Update{Resource}` (e.g., `UpdateCustomer`).
- **Semantics:** partial update; all properties optional; unknown fields ignored per global rule.
- **Content-Type:** `application/json`.
- **Tri-state, decided per field:** a property **absent** from the body is untouched; a property **present** carries the field's new value. For collection-typed properties, "the new value" means the complete desired set — see §1.5.1.
- **A value-object member references the value object itself.** Where the entity's property is an `x-value-object` (`Review.draft: Draft`), the `Update{Resource}` member is `$ref: Draft`, never an API-model form such as `UpdateDraft`: nothing in the spec says how a partial form merges into the value object, so an update replaces it whole. From generator `0.26.0` the form is `UPDATE_MEMBER_VALUE_OBJECT_FORM` (ERROR) at `validate`. It reads a direct `$ref` and an `allOf: [$ref]` wrapper, not arrays. Before, it passed `validate` and broke only the C# build, so a spec generating only Dart, Python or TypeScript can start failing on this pin.

```yaml
UpdateCustomer:
  type: object
  additionalProperties: false
  properties:
    firstName: { type: string }
    lastName:  { type: string }
    status:    { $ref: '#/components/schemas/CustomerStatus' }
```

### 1.5.1 Collection properties in `Update{Resource}` — complete-set reconcile

PATCH decides at the **field** level: absent means untouched, present means "here is the new value". What that means for a collection is the part worth spelling out, because the intuitive reading — merge the incoming elements into the stored ones — is **not** the contract.

**A collection property present in the body is the complete desired set. There is no merge mode.**

| Collection kind | Semantics when present in the body |
|---|---|
| Value-object / scalar arrays (tags, metadata, …) | The stored array is **replaced entirely**, not merged. The property `description` must say so. |
| Child-entity collections (arrays of `Update{Child}` backing a `hasMany`) | Identity-based reconcile against the tracked children — see below. |

#### Child-entity reconcile

| Incoming element | Behaviour |
|---|---|
| Carries a **known `id`** | Update that child **in place**. The PK is preserved, so `x-references` FKs pointing at this child from other aggregates stay valid. |
| Carries **no `id`** | Create. The element is validated **as a create** — the child's client-settable required fields are enforced, and a violating element fails the whole PATCH with `400`. |
| Carries an **unknown `id`** | `404`. Never a silent create-with-client-supplied-id. |
| Tracked child **absent from the array** | **Delete, permanently.** |

**Deletion is a hard delete and is not recoverable.** Reconciled children are aggregate-internal state — the same category as the elements of a replaced value-object array — so a project-wide soft-delete convention for top-level resources does **not** extend to reconcile removals. Consumer-facing descriptions must state that omitted children are permanently removed. Getting this wrong in prose is worse than getting it wrong in code: a client that believes omission is recoverable will discover otherwise in production.

**What fences the accidental-deletion risk** is machinery the contract already mandates, not a special case:

- **`If-Match` is required on every PATCH** (§2). That forces read-modify-write, so a client cannot send a partial array without having first read the current one.
- **`?validateOnly=true`** gives a dry run before committing.

#### DTO shape rule

An `Update{Child}` DTO used as an array element inside a parent's `Update{Parent}` MUST expose an **optional** identity property:

```yaml
UpdateOrderLine:
  type: object
  additionalProperties: false
  properties:
    id:
      type: string
      format: uuid
      description: >-
        Identifies an existing line to update in place. Omit to create a new
        line. Lines omitted from the array are permanently deleted.
    quantity: { type: integer }
    note:     { type: string }
```

Omitting `id` from the DTO entirely leaves the server unable to tell an update from a create, and the only available fallback — delete every tracked child and re-add the incoming ones — recreates rows with new PKs on every PATCH. That breaks `x-references` FKs pointing at those children, audit trails, and concurrency tokens. **Delete-then-add is forbidden as a fallback.** Instead:

- **Spec validation raises a WARN** naming the spec file and property path: *child collection reconcile requires an optional `id` on `Update{Child}` — add it*.
- **Generation fails closed** rather than emitting the destructive fallback.

The rule fires **only** on the specific shape — an `Update*` DTO used as an array element inside another `Update*` DTO. A blunt "every `Update*` DTO needs an `id`" rule would be a false-positive storm, since most `Update*` DTOs are the body of a PATCH addressed by URL, where the identity is in the path.

#### Rejected alternatives

Recorded so the convention does not drift back:

| Alternative | Why it was rejected |
|---|---|
| **Upsert-only** — elements present are created/updated, absent children left untouched | Forks the semantics *inside a single PATCH body*: scalar fields would be "present = new value" while collections would be "present = partial merge". It is also inexpressible in OpenAPI, and it leaves no way to remove a child without adding child `DELETE` routes for every collection. |
| **Deletion markers** — `_delete: true` on an element | Violates the property naming rules, pollutes every child DTO with a field that is not part of the model, and has zero OpenAPI expressibility — nothing in the schema says what the flag does. |

### 1.6 Search
- **Schema name:** `{Resource}SearchRequest` (e.g., `CustomerSearchRequest`).
- **Response:** returns `{Resource}List` (below).

```yaml
CustomerSearchRequest:
  type: object
  properties:
    filters:  { type: array, items: { type: object } }
    sort:     { type: array, items: { type: string } }
    page:     { type: integer, minimum: 1 }
    pageSize: { type: integer }
```

### 1.7 Paginated list wrapper

> **A paginated list declares `page` and `pageSize`.** From generator `0.27.0`, a list the generator treats as paginated without those two query parameters is `OPERATION_PAGINATED_WITHOUT_PAGE_PARAMETERS` (ERROR) in a project that registers `apiController`. Before, `validate` passed and the Api project did not compile.

- **Schema name:** `{Resource}List` (e.g., `CustomerList`).
- **Data:** array of `Basic{Resource}` within the standard pagination envelope.
- **Required:** every envelope field except `links`. `hasPrev` and `hasNext` are required because clients page on them: the generated C# `PaginatedList` always serializes both, computed from `page` and `pageCount`, and the generated Dart client reads `hasNext` as the server's answer rather than guessing from the row count. A schema that leaves them optional lets a conformant server omit the one field a client needs to decide whether to render a "next" control. `links` stays optional. From generator `0.25.0` a generated C# list response fills the `links` its envelope declares: relative URLs that keep the request's query and change only `page`, with `prev` and `next` null where no such page exists, and `last` null when the total is unknown.

```yaml
CustomerList:
  type: object
  required: [totalItemsCount, pageCount, page, pageSize, hasPrev, hasNext, data]
  properties:
    totalItemsCount: { type: integer }
    pageCount:       { type: integer }
    page:            { type: integer }
    pageSize:        { type: integer }
    hasPrev:         { type: boolean }
    hasNext:         { type: boolean }
    links:
      type: object
      properties:
        self:  { type: string, format: uri }
        first: { type: string, format: uri }
        prev:  { type: string, format: uri }
        next:  { type: string, format: uri }
        last:  { type: string, format: uri }
    data:
      type: array
      items: { $ref: '#/components/schemas/BasicCustomer' }
```

### 1.8 Endpoint → model mapping
- `GET /{resources}` → `{Resource}List`
- `GET /{resources}/{resourceId}` → `{Resource}`
- `POST /{resources}` (body: `New{Resource}`) → `201` with body `{Resource}` + `Location`
- `PUT /{resources}/{resourceId}` (body: `New{Resource}`) → `200` with body `{Resource}` + `Location`
- `PATCH /{resources}/{resourceId}` (body: `Update{Resource}`) → `200` with body `{Resource}` + `Location`
- `POST /{resources}:search` (body: `{Resource}SearchRequest`) → `{Resource}List`
- `POST /{parents}/{parentId}/{children}` (body: `New{Child}`, first `x-emits` label `{Child}.*`) → `201` with body `{Child}`, **not** `{Parent}`. The generator returns the child on every surface whatever the spec declares, and from generator `0.15.0` a `201` (or any 2xx) declaring the parent is `OPERATION_RESPONSE_TYPE_OVERRIDDEN` (ERROR). See `Vendor_Extensions.md` §6.1.

### 1.9 `required`, `default`, and `readOnly` on a property

`required` and `default` look contradictory — if the caller must send a value, what is a default for? They are not. `required` says the property must be **present in the resource**; `default` says what value to use **when nobody supplied one**. Those are different questions, and `readOnly` changes who "nobody" is.

| Property is | What `default` means |
|---|---|
| `required`, no `default` | The caller must send a value, and nothing suggests one. |
| not `required`, has `default` | The backend applies it on omission, **and** it doubles as a client-side suggestion. |
| `required`, has `default` | **A client-side suggestion only** — prefill a form, seed a request builder. It is not permission to omit the property. |
| `required` + `readOnly`, has `default` | A **persistence** default. `readOnly` removes the property from the `New{Resource}` DTO and from `aiAccess.writableProperties`, so no caller can supply it and the database is the only remaining consumer. |

The last two rows are one rule seen from two sides: a `default` on a `required` property always addresses whoever is able to supply the value, and `readOnly` is what determines that nobody can.

**Do not add a rule forbidding `required` + `default`.** It reads like a contradiction and it is not. One consumer measured 66 such properties across 43 schemas in a single bundled spec — status enums, country codes, priority levels, numeric thresholds — all correct. A validate-time rule against the pair would fail every one of them.

**For enum properties, the default does not go on the property.** Write it on the enum schema, paired with `x-default`, not beside the `$ref` that points at it — OpenAPI 3.0 ignores keywords declared as siblings of a `$ref`, so the default is silently dropped. Nothing reports it: `ENUM_PROPERTY_LEVEL_DEFAULT_IGNORED` never fired on a spec file and is removed from generator `0.15.0`. See `Vendor_Extensions.md` §4.6, which is where this is specified.

**This is enforced, so it is worth knowing before the build tells you.** A required enum property with no default anywhere raises `REQUIRED_ENUM_MISSING_DEFAULT` — an entity whose state machine has no starting state. The fix is a default on the enum schema, or making the property required in `New{Resource}` so the client must supply it; `x-skip-default-validation: true` on the property suppresses it deliberately. Enforced since generator `0.5.7`. **There is still no third exit** for a value copied from a related row at creation, such as a role taken from the catalog entry a foreign key names. Such a property takes the suppression marker. From generator `0.15.0` its source is declared rather than left to `description`: `x-copied-from: { via, property }` (`Vendor_Extensions.md` §1.10) names the body FK and the source field, and the generator checks both. It does **not** satisfy `REQUIRED_ENUM_MISSING_DEFAULT` (measured), so the marker stays beside it. It covers the case the `x-derived-from` ask in `compatibility.md` §40 describes, under another name and a narrower shape. The generator does not cite that ask (`clabonte/generator#1644`), so do not read either as tracking the other.

> **Row four is intent, not yet behaviour.** No generated stack currently turns a `readOnly` + `required` property's `default` into a persistence default — not EF `HasDefaultValue`, not SQLAlchemy `default=`/`server_default=`, not a C# property initializer. The column lands `NOT NULL` with no database default and no writer able to fill it. A consumer hit both halves of that: the Python path raises on create because the property is correctly outside the writable whitelist, and the C# path silently inserts the CLR zero value — for an enum, a synthetic `UNKNOWN` that is not a literal of the declared enum. Note the asymmetry that makes it a generator bug rather than an authoring one: a *writable* sibling with the same `required` + `default` pair does receive its initializer. Adding `readOnly` loses it.
>
> Tracked in `compatibility.md`, follow-up 22. **If you already have such properties, sweep existing rows** — on the C# path the bad value inserts silently, so the damage predates the diagnosis.

**A `required` name with no matching property fails `validate` from generator `0.27.0`** (`REQUIRED_PROPERTY_MISSING`, ERROR). Names declared through `allOf` or `$ref`, by a schema composing this one, or naming a foreign key the generator synthesizes are not reported. Fix the typo or remove the entry.

**A required property no route fills fails `validate` from generator `0.19.0`.** `CREATE_REQUIRED_PROPERTY_UNPOPULATED` (ERROR, a WARNING through `0.18.0`) and `CREATE_REQUIRED_FK_UNPOPULATED` (ERROR) report a required, non-nullable, non-`readOnly` property that a generated create cannot fill: it is not in `New{Resource}`, has no `default:` / `x-default`, and declares neither `x-copied-from` nor `x-populate-from`. A value that comes from the caller or the clock is `x-populate-from` (`Vendor_Extensions.md` §1.11), which also has the table for choosing a route.

**The AI create path is judged separately, from generator `0.26.0`.** An AI worker's create (the generated Python `add_<entity>`) sets only the properties `aiAccess.writableProperties` names plus the generator-managed columns; it has no caller, request or URL parent to fill anything else from, and `x-populate-from`, `x-copied-from` and `readOnly` do not apply on that path. A required, non-nullable column outside that set is written as NULL, so every AI insert fails. `AI_ACCESS_CREATE_REQUIRED_UNFILLABLE` (WARNING) names the entity and the property, or the `belongsTo` parent whose key no property declares. Fix it by listing the property in `writableProperties`, giving it a `default:`, making it nullable, or dropping `create` from `aiAccess.operations`. An implicit parent key has to be declared as a property first.

### 1.10 Streamed responses (`x-stream`, generator `0.19.0`)

Some reads are better delivered a piece at a time than as one body: a large export, rows of a report as they are computed, progress of a long-running job, or results that arrive one by one from a slow source. Declare such a response with **`x-stream: {}` on its Media Type Object**. With the marker present, `schema` describes **one item** of the stream, not the whole body.

```yaml
# GET /reports/{reportId}/rows
responses:
  "200":
    description: >-
      Streams one ReportRowItem per line as the report is computed
      (x-stream: `schema` is one item, not the body).
    content:
      application/jsonl:                    # or text/event-stream (SSE)
        x-stream: {}
        schema:
          $ref: "#/components/schemas/ReportRowItem"
```

**Rules**, each a `validate` ERROR when broken:

| Rule | Code |
|---|---|
| The media type is `text/event-stream` (Server-Sent Events) or `application/jsonl` (JSON Lines) | `STREAM_UNKNOWN_MEDIA_TYPE` |
| `schema` is present and is an object | `STREAM_ITEM_NOT_OBJECT` |
| Declared on a 2xx response only | `STREAM_NON_SUCCESS_RESPONSE` |
| The streamed media type is the only entry in that response's `content`: no `application/json` beside it | `STREAM_MIXED_CONTENT` |
| The value is exactly `{}`. Not `true`, and no keys: the object form only reserves room for future SSE options | `STREAM_UNKNOWN_OPTION` |
| The item schema serves only the stream. It is not also an `application/json` request or response body anywhere in the spec | `STREAM_ITEM_SHARED_WITH_JSON_BODY` |
| The item is not an `x-entity`. It is a read model | `STREAM_ITEM_IS_ENTITY` |

**Give the stream its own item schema.** If a JSON endpoint returns the same shape, define a separate item schema (`ReportRowItem` beside `ReportRow`) rather than reusing it. The kit's `specfuse-xstream-declaration` reports every rule above at lint time except the shared-body one, which needs the whole document and stays with `validate`.

**Expect exactly one `STREAM_NOT_YET_GENERATED` (WARNING) per streamed operation.** At `0.19.0` the generator validates the declaration but does not generate a stream yet: the operation is emitted as an ordinary single-body action over the item model. The warning is correct, not a spec defect, so do not baseline or suppress it. It goes away when the generator ships the C# server path.

**The operation still resolves like any other read.** Until streams are generated, the rest of `validate` treats the operation like its JSON-array twin. `?unmask=` on it is `UNMASK_PARAMETER_ON_LIST`, and searchable-property and response-entity resolution see the item. Measured on a `hello-orders` copy, with a correct declaration each time:

| where the stream sits | extra finding |
|---|---|
| under an optimistic aggregate's path, or `x-operation.target` naming one | that aggregate's ETag warning (`ENTITY_TAG_UNDECLARED_PUBLISHED` or `ENTITY_TAG_UNOBTAINABLE_PROJECTION`), as a list there would draw |
| a path naming no entity, no `x-operation` | `OPERATION_MISSING_CATEGORY` (WARNING) |
| a path naming no entity, `x-operation: { category: query }` with no `target` | `OPERATION_AGGREGATE_UNRESOLVABLE` (WARNING) |

Treat these as warnings about the placeholder action the generator emits today. Re-check them when streams are generated.

**Readers and tools that do not know `x-stream`** (Redoc, Spectral's core rules, openapi-generator defaults) read `schema` as the entire body. Say in the operation's `description` that it streams one item per line or event, so a human reader is not misled.

**Keep declarations minimal.** When the generator moves to OpenAPI 3.2, `schema` becomes `itemSchema` and `x-stream` is dropped. A bare `x-stream: {}` keeps that rename mechanical.

**Not supported yet; do not author against these:** SSE `event:` / `id:` fields, resume through `Last-Event-ID`, entity items, Azure Functions streaming, and the generated server and clients (an `IAsyncEnumerable<Item>` C# use case with a per-item flush, Dart `Stream<T>` and TypeScript `AsyncIterable<T>` clients). `extensions --format json` lists the marker under a new top-level `media-type` key. A tool that reads that JSON strictly must accept the key.

---

## 2) HTTP contract

- **GET** → `200 OK`
- **POST** → `201 Created` (+ `Location` to canonical resource) — synchronous create
- **POST (long-running)** → `202 Accepted` (+ acknowledgment body with `requestId`) — asynchronous, see § "Long-Running Operations" below
- **PUT** → `200 OK` (+ `Location`, body `{Resource}`) — **always 200, never 204**
- **PATCH** → `200 OK` (+ `Location`, body `{Resource}`) — **always 200, never 204**
- **DELETE** → `204 No Content` — **always 204, no body**

### Response Code Policy
- **POST creating a resource synchronously** returns 201 with the canonical resource (or its key) in the body and a `Location` header.
- **POST that triggers a long-running async process** (multi-second algorithm, fan-out, batch) returns 202 with an acknowledgment body and publishes a domain event for the actual outcome — see § "Long-Running Operations".
- **PUT/PATCH operations must always return 200** with the updated resource in the response body and Location header pointing to the canonical resource URI.
- **DELETE operations must always return 204** with no response body.
- This ensures consistent behavior for code generation and client expectations.

### Long-Running Operations (202 Accepted pattern)

When a POST endpoint triggers a process that cannot complete inside a typical request window (multi-second algorithm, fan-out across many entities, batch operations), the operation MUST be exposed as **asynchronous** rather than blocking the client. The endpoint becomes a thin validator that publishes a domain event for the real work, and returns `202 Accepted` immediately.

#### When to use 202 instead of 201

Use 202 if any of these hold:
- The work routinely takes more than ~2 seconds
- The work involves cross-domain reads + writes
- The work fans out to many child entities (e.g., creating one record per line item, one notification per recipient)
- An async worker (`on-*` operation) already exists or is justified for the same work — keeping a synchronous duplicate path on REST creates two sources of truth for the algorithm

Use 201 (synchronous) for simple resource creation: a single insert, validation, no fan-out, no heavy computation.

#### Contract shape

```yaml
post:
  operationId: doSomethingHeavy
  x-emits:
    - event: Something.Requested            # Triggers the async worker
  requestBody: ...
  responses:
    '202':
      description: |
        Validation passed and a Something.Requested event was published.
        Processing runs asynchronously; clients await the resulting
        Something.Completed event or poll the resource list.
      content:
        application/json:
          schema:
            $ref: '../models/SomethingRequestAcknowledgment.yaml'
    '400': ...   # Synchronous validation errors still apply
    '404': ...
    '409': ...
```

#### Acknowledgment body

The 202 response body is a small `{Resource}RequestAcknowledgment` model with at minimum:

```yaml
type: object
required: [requestId, status]
properties:
  requestId:
    type: string
    format: uuid
    description: Correlation identifier echoed in the resulting domain event payload
  status:
    type: string
    enum: [accepted]
    description: Always `accepted` for successful 202 responses
```

The `requestId` MUST be echoed in the payload of the resulting domain event so the client can correlate the async outcome with the original request.

#### Synchronous validations are still required

The endpoint MUST still validate synchronously before publishing the event — referenced entities exist, the caller has permission, no obvious conflict. The async worker should never receive an event that would have failed validation. The endpoint also still emits `400`, `403`, `404`, `409` etc. as appropriate.

#### Cross-spec linkage

- The OpenAPI operation declares `x-emits` referencing the domain event(s) it publishes (handbook AsyncAPI rules apply)
- The corresponding AsyncAPI message describes the event payload, including the `requestId`
- The `on-*` worker that consumes the event is the actual algorithm owner; both REST manual paths and scheduled-job cron paths converge on the same event and the same worker

#### Example

An order-processing endpoint (`POST /tenants/{tenantId}/orders/process`) follows this pattern:
- Returns 202 with `OrderProcessingRequestAcknowledgment` containing `orderId`, `processingStatus`, and `processingRequestedAt`
- Transitions the target Order's `processingStatus` to `pending` (with `processingRequestSource: manualRest`); the predicate auto-emits `Order.ProcessingRequested`
- Cron path (`run-process-pending-orders`) performs the same transition for each eligible Order (with `processingRequestSource: scheduledJob`)
- Both consumed by `on-order-processing-requested` which owns the algorithm; on success the worker sets the status to `completed` (auto-emits `Order.ProcessingCompleted`); each generated artifact fires its own event independently

### `x-emits` on a write: only the written entity's events (generator `0.21.0`)

A generated service method builds each event it emits from the entity it writes and that entity's snapshot. It holds no instance of any other entity, so it cannot build another entity's event. From generator `0.21.0`, `validate` and `generate` fail with **`OPERATION_EMITS_FOREIGN_ENTITY` (ERROR)** when an operation whose service method is generated lists an `x-emits` label whose `x-label.entity` is not the entity that method writes.

**Breaking for existing specs.** A spec that validated on `0.19.0` and `0.20.0` can fail on `0.21.0`. Through `0.20.0` the C# for such an operation did not compile (`'RosterShiftSnapshot' does not contain a definition for 'Status'` and the like). The `0.21.0` generator keeps those entries off the generated method, so even a `--skip-validation` run compiles but never publishes the event.

The written entity is:

| Operation | Written entity |
|---|---|
| Create, update, replace or delete on the aggregate root | the aggregate |
| Create, update, replace or delete of a related (child) entity | that child |
| Create of a related aggregate | the created aggregate |

Exempt: an `x-manual` operation and a custom `x-operation` (an application operation), because their method is hand-written and emits what the author codes.

```yaml
# ❌ updateShift writes Shift; Assignment.Cancelled is another entity's event
patch:
  operationId: updateShift
  x-emits:
    - event: Shift.Updated
    - event: Assignment.Cancelled
```

The message names the operation, the label and the written entity: `Operation 'UpdateShift' declares x-emits 'Assignment.Cancelled', an event of 'Assignment', but its generated service method writes 'Shift' and holds no Assignment instance, so it cannot emit that event`.

**Fix, in order of preference:**

1. **Move the label to the operation that writes that entity.** If cancelling an assignment is a write of `Assignment`, the operation that writes it declares `Assignment.Cancelled`.
2. **Let a worker react.** When the other entity changes *because* this one did, declare only `Shift.Updated` here and have an `on-*` worker subscribe to it, write the `Assignment`, and declare `Assignment.Cancelled` in its own `x-emits` (`AsyncAPI_Handbook.md` §6.3).
3. **Make the operation consumer-written** (`x-manual: true`, or a custom `x-operation`) and emit the event in hand-written code, when the two writes must happen in one transaction.

### Concurrency Control (Optimistic Locking)

Every entity declares whether its writes are protected, via `x-entity.concurrency` (`Vendor_Extensions.md` §1.1). Optimistic concurrency control via ETags is the recommended default for any resource with more than one writer, and `concurrency: optimistic` is what makes it true of an entity — the key is **required with no default**, so an entity that declares nothing is undeclared, not protected.

`concurrency: none` is a legitimate declaration for a genuinely single-writer or append-only resource, and it owes a `reason` whenever the entity also exposes an unsafe write.

An aggregate-internal child written only through its parent's `PATCH` declares neither: `{ mode: delegated, to: <Parent> }` (generator 0.8.0) says the row is protected by the parent's version rather than one of its own. Use it instead of `none` where it is true — `none` claims the row is unprotected, and that claim is what the audits go looking for.

> **Two writers is not only an AI-vs-human question.** The rest of this section is written around agents because that is the case where the race is easiest to picture, but any two callers of the same row contend: an employee cancelling a request a manager is approving, two managers editing one roster, a retry racing its own original. Scoping ETags to the AI-reachable surface under-protects everything else — see `Vendor_Extensions.md` §1.1 for how to choose the mode.

#### Why This Matters

**Problem**: Without concurrency control, simultaneous updates cause lost changes:
```
Agent A reads order (status=confirmed)
Agent B reads order (status=confirmed)
Agent A updates to status=submitted
Agent B updates contact email
→ Agent B's update overwrites Agent A's status change (lost update!)
```

**Solution**: ETags ensure updates only succeed if resource hasn't changed:
```
Agent A reads order (ETag: "abc")
Agent B reads order (ETag: "abc")
Agent A updates with If-Match: "abc" → Success (ETag: "def")
Agent B updates with If-Match: "abc" → 412 Conflict (ETag changed to "def")
→ Agent B must fetch current state, merge changes, and retry
```

#### ETag Requirements

- **Format**: Strong validator, quoted hash (e.g., `"a1b2c3d4"`)
- **Generation**: Hash of resource state (implementation-specific: version number, timestamp hash, or content hash)
- **Mandatory, and only then**: a safe read declares the `ETag` header **if and only if** its response entity declares `concurrency: optimistic`. Not "if the resource is mutable" — that was the same set only until `none` and `delegated` existed, and it is not the same set now
- **Single rows only**: never on a collection response. No single row backs a list body, so no caller can echo the value as an `If-Match`
- **Validation**: on an `optimistic` entity, all PUT/PATCH requests MUST include the `If-Match` header
- **AI-Friendly**: Conflict responses include current state for intelligent merge

An entity declaring `concurrency: none` emits no `ETag` and requires no `If-Match` — that is what the declaration means. Declare it deliberately, with its `reason`; do not arrive at it by leaving the key off. An entity declaring `{ mode: delegated, to: <Root> }` likewise publishes no validator of its own: the token lives on the root, and callers send the root's `ETag`.

**Both directions are generator ERRORs**, so this is not style advice. An `ETag` on an entity that is not `optimistic` is `ENTITY_TAG_DECLARED_UNGATED`; its absence on one that is, is `ENTITY_TAG_UNDECLARED_GATED`; on a collection it is `ENTITY_TAG_DECLARED_COLLECTION` (WARNING). See `Vendor_Extensions.md` §1.1. Do **not** clear the first by declaring `optimistic` — that claims a per-row validator the entity does not have, and `CONCURRENCY_PRECONDITION_UNENFORCEABLE` will say so.

#### Behavior

**GET of an `optimistic` entity** → returns the `ETag` header
```http
GET /orders/123
Response: 200 OK
ETag: "a1b2c3d4"
Content-Type: application/json

{ "id": "123", "status": "confirmed", ... }
```

**PUT/PATCH requires If-Match** → Success
```http
PATCH /orders/123
If-Match: "a1b2c3d4"
Content-Type: application/json

{ "contactEmail": "new@example.com" }

Response: 200 OK
ETag: "e5f6g7h8"
Location: /orders/123

{ "id": "123", "contactEmail": "new@example.com", ... }
```

**Missing If-Match** → 400 Bad Request, from model validation
```http
PATCH /orders/123
Content-Type: application/json

{ "contactEmail": "new@example.com" }

Response: 400 Bad Request
Content-Type: application/json

[{
  "id": "0HNQVI9DDUQ86:00000001-1",
  "type": "validationError",
  "code": 400,
  "message": "The ifMatch field is required.",
  "field": "If-Match"
}]
```

This is the shape from generator `0.31.0`, for an operation whose `400` declares `Error` or a list of it (`clabonte/generator#3817`). Through `0.30.0`, and still for a `400` that declares neither, the body is ASP.NET's `ValidationProblemDetails` (`application/problem+json`, with an `errors` map keyed by field). See "The error body is the one the operation declares" in section 5.

**Do not declare a `428` response.** `If-Match` is `required: true`, so an absent
header is rejected by model validation — before the action method, before the
concurrency gate, before any handler code gets to run. There is no
generated path that can return `428`: the generator emits no
`PreconditionRequiredException` and carries no `428` in any template, and since
generator 0.8.0 it reports every declaration as an ERROR
(`PRECONDITION_REQUIRED_DECLARED_UNEMITTED`). `specfuse-no-428` and
`specfuse-no-428-in-prose` catch both the declaration and the sentence.

The alternative — optional `If-Match` plus a real `428` — is a coherent design,
and it is the wrong trade here. With `required: true` the generated typed clients
take the header as a required parameter, so a forgotten `If-Match` is a **compile
error** rather than a runtime status. A `428` would buy a diagnostic for a failure
the type system already prevents, at the cost of the property that prevents it. If
your consumers hand-roll their clients instead of generating them from this spec,
the trade reverses; make that choice deliberately, and know that the generator
does not implement the other half.

**Stale If-Match** → 412 Precondition Failed with recovery information
```http
PATCH /orders/123
If-Match: "old-etag"
Content-Type: application/json

{ "contactEmail": "new@example.com" }

Response: 412 Precondition Failed
ETag: "current-etag"
Content-Type: application/json

{
  "errors": [{
    "type": "preconditionFailed",
    "code": 412,
    "reason": "precondition_failed",
    "message": "Resource was modified by another request. Current state included for merge.",
    "field": null,
    "retryable": true,
    "retryStrategy": "fetch_and_merge",
    "currentETag": "current-etag"
  }],
  "currentResource": {
    "id": "123",
    "status": "submitted",
    "contactEmail": "existing@example.com",
    ...
  }
}
```

**`If-Match: *` from an ordinary caller** → 412 Precondition Failed. From generator `0.15.0`, the generated C# gate accepts RFC 7232's wildcard from two callers only: a system caller (`CallerContext.ForSystem(...)`, which is what a worker uses) and a caller holding a role that the mapping-form `info.x-roles` marks `superuser: true` (`Vendor_Extensions.md` §3.1). The role is matched by name, case-sensitive, against the caller's roles. Every other caller gets the gate's ordinary `412`, with a message saying the wildcard is reserved, and must send the `ETag` of its last read. If the registry marks no role `superuser`, which includes a list-form registry, only system callers may send the wildcard. This is a declared deviation from RFC 7232. Without it, one character would let any client opt out of lost-update protection, silently. It applies to every generated gate: the domain-service update, replace and delete, their related-entity forms, and `{Tag}ApplicationServiceBase`. Through `0.14.0` every authenticated caller could send `*`. The spec does not change. Do not describe `*` as a value clients may send in the `If-Match` parameter's `description`. The generated functional test `{Operation}_WithWildcardIfMatch_ShouldSucceed` is renamed `{Operation}_WithWildcardIfMatch_ShouldReturn412`, and asserts `412` unless its client role is a superuser.

**A weak `ETag` from an intermediary still matches** (generator `0.29.0`, C#). A CDN or proxy that compresses a response may turn `ETag: "abc"` into `W/"abc"`, and the client echoes what it received. The generated gates read `If-Match` as an RFC 9110 entity-tag list, ignore the `W/` prefix, and match when any listed tag is current; the conditional read answers `304` to a weakened tag, and `If-None-Match: *` answers `304` for an existing resource. A stale tag still answers `412` whatever its prefix, and `If-Match: *` keeps the rule above. Hand-written middleware that strips `W/` can go (`clabonte/generator#3734`).

**A `DELETE` that declares `If-Match` and `412` is gated like the `PATCH` on the same path.** From generator `0.15.0` this includes a `204` `DELETE` with no body on an `optimistic` child entity addressed by its own id, for example `DELETE /lines/{lineId}`, where the path carries no aggregate key. Through `0.14.0` nothing generated compared the header on that shape. The controller bound it, a stale or wildcard `If-Match` deleted the row, and `validate` reported nothing: measured on the generator's own regression fixture, the shape raises no `CONCURRENCY_PRECONDITION_UNENFORCED` on either version. The generated `{Tag}ApplicationServiceBase` now reads the child through its parent's repository and applies the missing, wildcard and stale checks before `Delete{X}Core`. **C# migration:** a hand-written class deriving from that base renames its `public void Delete{X}(...)` to `protected override void Delete{X}Core(...)` (`CS0534` names each one). A tag whose base gains a repository constructor parameter must forward it in its `base(...)` call.

#### AI Agent Recovery Pattern

When an AI agent encounters a 412 conflict, it should:

1. **Extract current state** from `currentResource` in the 412 response
2. **Merge changes intelligently**:
   - Keep the current state for fields it didn't intend to change
   - Apply its intended changes to the current state
   - Resolve conflicts based on business rules
3. **Retry with new ETag** from the 412 response
4. **Limit retries** to prevent infinite loops (max 3 attempts recommended)

Example agent logic:
```javascript
async function updateOrder(orderId, changes, maxRetries = 3) {
  for (let attempt = 0; attempt < maxRetries; attempt++) {
    // Get current state
    const current = await GET(`/orders/${orderId}`);
    const etag = current.headers.get('ETag');

    // Apply changes
    const updated = { ...current.body, ...changes };

    // Attempt update
    const response = await PATCH(`/orders/${orderId}`, updated, {
      headers: { 'If-Match': etag }
    });

    if (response.status === 200) return response.body;
    if (response.status === 412) {
      // Merge with current state from response and retry
      const currentState = response.body.currentResource;
      changes = mergeChanges(changes, currentState);
      continue;
    }
    throw new Error(`Update failed: ${response.status}`);
  }
  throw new Error('Max retries exceeded');
}
```

#### Exceptions

**Resources that do NOT require ETags:**
- **Immutable resources** (e.g., Offer, SearchResult): Cannot be modified, no ETag needed
- **Append-only resources** (e.g., AuditLog, Payment): Only support POST, no updates
- **POST operations**: Creating new resources, no If-Match required

#### Conditional GET — `If-None-Match` + `304 Not Modified`

`If-Match` is the **write** precondition. `If-None-Match` is the **read** precondition. They behave in opposite ways, and an author who reasons about the second from the first gets it wrong:

| | `If-Match` (writes) | `If-None-Match` (reads) |
|---|---|---|
| On mismatch | fails: `412` | succeeds: `200` with the current representation |
| On match | the write proceeds | `304 Not Modified`, no body |
| Required? | `required: true` | optional, or a first-ever fetch is impossible |
| Guards against | lost updates | nothing: it saves bandwidth, and a failed match is still a correct answer |

**When it is warranted.** The bar is a **polling client**, not merely a cacheable resource: the representation is large, the client re-fetches on a timer rather than on user action, and most fetches would return identical bytes. Examples are a device syncing an offline bundle hourly, or a dashboard auto-refreshing a heavy report. A screen a person refreshes by hand does not qualify: the saving is invisible, and the client-side ETag bookkeeping is not free. Expect this to be rare.

**How to declare it.** On a `GET` (or `HEAD`):

```yaml
parameters:
  - name: If-None-Match
    in: header
    required: false
    schema: { type: string }
    description: >-
      An ETag from a previous response. If it still matches, the server answers
      304 with no body. Unlike If-Match, a mismatch is not an error: it is a 200.
responses:
  '200':
    description: The current representation
    headers:
      ETag: { $ref: '#/components/headers/ETag' }
    content: { application/json: { schema: { $ref: '#/components/schemas/OfflineBundle' } } }
  '304':
    description: Not Modified. The caller's copy is current.
```

Put the parameter in the shared header-parameters file next to `If-Match`, if the project keeps one. It is a plain HTTP semantic header, not an integration-specific one.

**Do not:**

- **Pair `If-None-Match` or `304` with a write verb.** A write that wants a precondition wants `If-Match` and `412`.
- **Declare `304` without `If-None-Match`, or `If-None-Match` without `304`.** A `304` with no header is unreachable; a header with no `304` has nowhere to land. Either way the dead half still gets implemented.
- **Put a body (`content`) or a `412` on the `304` operation.** A `304` carries no body, and a stale `If-None-Match` is a `200`, never a failure.
- **Omit the `ETag` from the `200`.** A client can only send back a tag it was given.

**All but the `412` are generator ERRORs** as of generator `0.12.0` (`ConditionalReadDeclarationValidationRule`). Kit Spectral mirrors them, plus the `412`, at `warn` (`specfuse-conditional-read-pair`, `specfuse-conditional-read-shape`):

| Generator code | Fires when |
|---|---|
| `CONDITIONAL_READ_NOT_MODIFIED_WITHOUT_IF_NONE_MATCH` | a `GET`/`HEAD` declares `304` but accepts no `If-None-Match` |
| `CONDITIONAL_READ_IF_NONE_MATCH_WITHOUT_NOT_MODIFIED` | a `GET`/`HEAD` accepts `If-None-Match` but declares no `304` |
| `CONDITIONAL_READ_NOT_MODIFIED_ON_UNSAFE_METHOD` | any other method declares both |
| `CONDITIONAL_READ_NOT_MODIFIED_WITH_BODY` | a conditional read's `304` declares `content` |
| `CONDITIONAL_READ_ENTITY_TAG_UNDECLARED` | a conditional read declares no `ETag` header on any `2xx` |
| `CONDITIONAL_READ_CENSUS` | SUGGESTION: always, with the count of conditional reads and of each finding |

Header names match case-insensitively, path-level parameters count, and only the literal key `304` counts (`3XX` does not). **No operation is exempt**, `x-manual` included. The pair checks run on every operation, so a spec that already declares either half on its own **fails `validate` on `0.12.0`**. Check for strays before upgrading.

When the `200` body is an entity, the ordinary ETag rule above still applies: that entity must declare `concurrency: optimistic`, or `ENTITY_TAG_DECLARED_UNGATED` fires. A body that is not an entity, such as a composed bundle, only needs the `ETag` the conditional-read rule asks for. Generated clients get a conditional-read method (TypeScript and Dart as of `0.12.0`) that carries the tag for you.

#### No-Op Writes

A PUT/PATCH whose payload leaves every tracked field of the entity unchanged is a **semantic no-op**. It MUST:

- return `200` with the current representation
- return the **unchanged** ETag
- leave `updatedAt` untouched
- write no row
- emit no `x-emits` event

**Why `updatedAt` must not move:** where `updatedAt` backs the ETag, bumping it on a no-op invalidates every client's cached `If-Match` and produces spurious `412`s on the next genuine write. The rule at "same resource state = same ETag" (below) is only satisfiable if no-ops are inert.

**Why no event:** `*Created`/`*Updated`/`*Deleted` messages are forbidden from declaring `x-trigger-when` (`AsyncAPI_Handbook.md` §2.2, `Vendor_Extensions.md` §12.2), so subscribers have no declarative way to filter out a `Before == After` delivery. Suppression is producer-side or it does not happen. A no-change event costs every subscriber a full handler run — including metered AI workers.

What counts as "unchanged" is decided by the change-detection rules in `AsyncAPI_Handbook.md` §2.3 — diff the **tracked entity**, not the event snapshot.

#### Implementation Notes

**For API Implementers:**
- Generate ETags consistently (same resource state = same ETag)
- Detect no-op writes before persisting; return the current ETag unchanged (see No-Op Writes)
- Include the ETag in single-resource GET responses for entities declaring `concurrency: optimistic` — and only those; see "ETag Requirements" above
- Validate If-Match before processing PUT/PATCH
- Return current ETag in 412 responses
- Consider including `currentResource` in 412 to reduce round-trips. Declare it
  as an explicit open map (`type: object` **plus** `additionalProperties: true`),
  not a bare `type: object` — the 412 body is shared across endpoints so its
  shape differs per resource and no `$ref` can name it, and the generator
  rejects an anonymous inline object (`ANONYMOUS_OBJECT_PLACEHOLDER`) because it
  cannot be modelled into a DTO. The same applies to `Error.details`.

  These two are the **only** sanctioned open maps in the contract, and they do
  not soften the ban that governs event payloads (`AsyncAPI_Handbook.md`
  §"closed universe"). That ban exists because an open map hides fields from
  typing, from the snapshot-version cascade, and from the PII/classification
  rules. None of those apply to a 412 echo of a resource the caller already
  holds an ETag for: it discloses nothing the caller could not already read, and
  nothing downstream consumes it by shape. A client must still be able to
  proceed without it.

**For API Consumers:**
- Always store ETag when fetching resources
- Always send If-Match with PUT/PATCH
- Handle 412 by fetching current state and merging
- Implement exponential backoff for retries
- Log conflicts for monitoring concurrent access patterns

### Deletion Policy

Soft delete is the recommended default for DELETE operations: it simplifies error management and enables recovery without a database backup restore.

> **This is a convention, not a default.** Whether a given DELETE destroys a row or archives it is decided by `x-entity.delete` on the target entity (`Vendor_Extensions.md` §1.1), and an entity that declares nothing resolves to **`hard`**. Stating the convention here does not make it true of your entities — declaring `delete: soft` does. An entity whose operation description promises retention but carries no declaration is hard-deleting, and the generator's `DELETE_SEMANTICS_UNDECLARED` warning exists to surface exactly that gap.

#### Soft Delete Behavior

An entity that declares `delete: soft` is marked as deleted rather than removed from the database.

**Mechanism:**
- `deletedAt` timestamp recorded — this is the **sole owner** of deletion state
- `deletedByUserId` recorded when the entity declares it
- Returns `204 No Content`
- Resource no longer appears in list/search results by default

> **Whether an archived row stays readable is its own declaration**, made by `x-entity.delete.archiveVisibility` (generator 0.8.0): `operational` lets a generated read return archived rows on request, `restricted` never does, and an entity that says nothing resolves to `restricted`. The request is the `deletionState` query parameter (§Querying Deleted Resources). Measured on generator `0.18.0`, the generated C# read surface enforces this.
>
> **Archived rows are filtered out by default, and so are rows under an archived ancestor.** The generated EF Core configuration puts a query filter on every entity that is soft or has a soft owning ancestor through `belongsTo`. That filter covers the ancestor's `DeletedAt` too, for example `e.Order!.DeletedAt == null` on an `OrderLine`. Archiving a parent therefore hides its whole owned subtree from every query that uses the default filter: generated reads, navigations, and **hand-written queries**. `x-references` never adds a clause.

> **A server-side job that lists rows under an archived parent must choose; it must not inherit the filter by accident.** A worker, scheduled job or other hand-written query over `DbContext.Set<T>()` gets the default filter. If the work has to go ahead whatever the parent's archive state (erasure, retention, compliance sweeps), drop only the soft-delete filter, by name: `IgnoreQueryFilters([QueryFilterNames.SoftDelete])`, and state its scope explicitly in the `Where`. Every generated filter is named from generator `0.21.0` (`QueryFilterNames.SoftDelete`, `Tenant`, `Visibility`), and the generated bypasses drop only `SoftDelete`. An argument-less `IgnoreQueryFilters()` drops every filter on the entity, including the generated `Tenant` filter in a project that declares `tenancy`, so it reads every tenant's rows; the opt-in `bareIgnoreSourceScanTest` fails on one (`Project_File.md` §11.1). A filter your own code adds to a generated entity must be named too, `HasQueryFilter("<Name>", e => ...)`: from `0.21.0` an unnamed `HasQueryFilter` beside a generated named filter throws at model build. Every other read on that path needs the same decision, including the read of the parent's own row. If the work should stop when the parent is archived, the default filter is correct, and a comment at the query says that this was chosen. The generated by-id escape hatch, `IRepository<T>.GetByIdIncludingArchived`, does not cover list-shaped reads. A spec cannot see a hand-written query, so no `validate` or Spectral rule catches this. The failure is silent: an erasure request whose user is deactivated during the grace period drops out of a sweep that inherited the filter, and it is never fulfilled.

> **Do not also carry a `deleted` member in the entity's status enum.** It is a second, independent write of one fact: the two can disagree, and because `deleted` overwrites whatever status preceded it, restoring the record cannot recover the prior state. The generator flags the overlap as `DELETE_SOFT_STATUS_ENUM_OVERLAP` (WARNING). Filter on `deletedAt` instead. Removing an already-published `deleted` member is a breaking change for any client filtering on it — migrate deliberately.

> **The same applies to a boolean flag** — `isDeleted` / `isArchived` is `DELETE_SOFT_BOOLEAN_FLAG_OVERLAP` (WARNING, generator 0.7.0), for the same reason.

> **A removal timestamp is a third case, and it is the one that needs judgement.** `DELETE_SOFT_TIMESTAMP_OVERLAP` (WARNING, generator 0.8.0) fires on a soft-delete entity carrying a date-time property named `revokedAt` or `removedAt` — and `leftAt` through `0.14.0`; generator `0.15.0` drops that one (`clabonte/generator#1441`). It **matches the name and nothing else**, and does not ask whether anything else in the specification reads the field. Its fix text tells you to delete or rename it, which is right on a duplicate and destructive on a domain fact.
>
> The test is not the field's name; a `revokedAt` can be named accurately. It is **whether the row is still expected to be read after the event**. If yes, the timestamp is a domain fact and `deletedAt` stays null — a departed member who keeps access to messages up to their removal time, a revoked invitation that stays listable, a `revokedAt` that is a trigger predicate or the filter of a partial unique index. If no, it is a duplicate: a `revokedAt` beside a `status: revoked` that already carries the state, whose event triggers on `status` and which nothing else reads, should go. `Vendor_Extensions.md` §1.1 carries the longer form and the filed narrowing.

```http
DELETE /orders/123
If-Match: "etag"

Response: 204 No Content
```

**After deletion:**
```http
GET /orders/123
Response: 404 Not Found

GET /orders?filter=id eq '123' and deletedAt ne null
Response: 200 OK
{
  "data": [{
    "id": "123",
    "status": "confirmed",
    "deletedAt": "2024-01-15T10:30:00Z",
    ...
  }]
}
```

#### Retention and Cleanup

- **Retention period**: declared per entity as `x-entity.delete.retention` — an ISO-8601 duration, or `none` to keep the row forever. 30 days (`P30D`) is a reasonable project default; a domain under a legal retention obligation typically declares `none` and hard-deletes only through a manual, audited process.
- **Automatic cleanup**: hard delete after the retention period expires. **Not implemented yet** — `retention` is declared-but-not-enforced until the cleanup worker (`FEAT-2026-0081`) ships. Until then, no soft-deleted row is destroyed automatically, whatever it declares.
- **Audit logs**: Preserved indefinitely regardless of resource deletion

> There is no domain-level or project-level retention default that entities inherit. `retention` is per entity, so a policy such as *"30 days everywhere except `crm`"* is authored as a declaration on each entity, not as one default plus an override. Write the policy sentence once in the domain's documentation and keep the per-entity declarations consistent with it.

#### Business Retention

`delete.retention` only says how long an **archived** row waits. It says nothing about live data. A privacy policy usually promises more than that: messages are kept 24 months after they are sent, timesheets 3 years after the business date, payroll records 6 years after employment ends. That is **business retention**, and it is a separate declaration:

- **Declare it** per entity as `x-compliance.retention` (`Vendor_Extensions.md` §8.2). Name the period, the business date it counts from, and the sweep that enforces it. The key is free text and read by nothing.
- **Declare it per property** when one row carries two clocks. A duty to keep some fields does not license keeping all of them as long. Example: banking details cleared 90 days after employment ends, while the rest of the payroll profile is kept 6 years.
- **Enforce it with a scheduled sweep** that acts on due rows directly. This is a sanctioned exception to the thin fan-out dispatcher rule (`AsyncAPI_Handbook.md` §1.3). Fanning out would mean inventing a state transition over a field that has not changed, just to have an event to fan out on. The sweep has two actions:
  - **Delete the row**, and publish one `{Entity}Deleted` per row.
  - **Clear the field(s) in place** for a per-property clock, and publish one `{Entity}Updated` per row. Anonymisation takes the same shape.
- **Account deletion is not automatically the trigger.** Choose the business date the duty is attached to. Deleting a user account does not end their employment, and clearing payroll data on account deletion would break the pay of someone still employed.

Nothing checks business retention. The generator does not read `x-compliance`, and `DELETE_SOFT_CLASSIFIED_NO_RETENTION` reads `delete.retention` only. Keep the sweep and the declaration in the same change.

#### Cascade Deletion

> **⚠ `cascadeDelete` and `children` are read by nothing. Do not declare them.**
>
> Neither key appears in the generator at any version checked — see `compatibility.md` §23 and §30. `specfuse-xentity-shape` accepts both, so a spec declaring them lints clean, validates clean, and **cascades nothing**. That is the worst available failure mode and precisely the one `x-entity.delete` was introduced to fix: the contract says the children are archived with the parent, the runtime leaves them live, and nothing anywhere disagrees.
>
> Earlier revisions of this section documented a soft cascade driven by those keys. **The description was also inverted**, which is the more useful correction: it promised a cascade for the mode that does not cascade, and said nothing about the mode that does. What the generator actually does is below.

**Cascade follows `delete`, and only for `hard`.** There is no separate cascade declaration:

| `x-entity.delete` | what happens to the entity's own row | what happens to its children |
|---|---|---|
| `hard` | row deleted | **cascades** — `DeleteWithCascade` over the aggregate's descendant set, FK-ordered |
| `soft` | `deletedAt` stamped | **does not cascade.** Children stay live |

Under `delete: hard` the cascade also handles the two `x-references` cases: an **optional** inbound FK is nulled first, and a **required** inbound FK refuses the delete with `409`, naming each blocking type and its row count.

Under `delete: soft` a single row is stamped. Children remain live and remain individually addressable — they disappear only when *reached through the archived parent's navigation*, so a child fetched by its own id is still returned. If an aggregate needs its children archived alongside it, that is application logic today; the spec cannot express it.

```yaml
Order:
  x-entity:
    type: aggregate
    delete: hard          # the Order row, AND its OrderLines / Payments / Fulfillments
```

```yaml
Order:
  x-entity:
    type: aggregate
    delete: soft          # the Order row only — OrderLine rows stay live
```

#### Deletion Constraints

DELETE operations may fail if business rules prevent deletion:

```http
DELETE /orders/123
Response: 409 Conflict

{
  "errors": [{
    "type": "resourceConflict",
    "code": 409,
    "reason": "delete_not_allowed",
    "message": "Cannot delete order in 'submitted' status. Cancel order first.",
    "retryable": false,
    "requiredAction": "transition_to_cancelled"
  }]
}
```

#### Restore Operation

Soft-deleted resources can be restored within the retention period via **restricted internal APIs only** (not exposed in public API).

**Public API behavior:**
- Deleted resources return `404 Not Found`
- Cannot be modified via standard endpoints
- Readable only through a read that declares `deletionState`, and only on an `operational` entity (§Querying Deleted Resources). A `restricted` entity's archived row cannot be told apart from a missing one through the public API.

Restoring clears `deletedAt` and the record's prior state is intact, which is the practical reason deletion state lives in `deletedAt` alone: a status enum that was overwritten with `deleted` has no prior value left to restore.

**Internal API behavior** (implementation detail):
```http
POST /internal/orders/123:restore
Authorization: Bearer <internal-token>

Response: 200 OK
{ "id": "123", "status": "confirmed", "deletedAt": null, ... }
```

#### Querying Deleted Resources

A generated read returns archived rows only when its operation declares the `deletionState` query parameter (generator `0.18.0`, `clabonte/generator` FEAT-2026-0143):

```yaml
# On a GET-by-id or LIST operation whose x-operation.target is an operational soft entity
parameters:
  - name: deletionState
    in: query
    required: false
    schema:
      $ref: '#/components/schemas/DeletionState'   # type: string, enum: [live, all, archived]
x-operation:
  target: Order
```

```http
GET /orders                        # live rows only (absent = live)
GET /orders?deletionState=all      # live and archived
GET /orders?deletionState=archived # archived only
GET /orders/123?deletionState=archived   # 404 if 123 is live, so a caller can confirm it is archived
```

- `deletionState` is legal only on a read of an entity declaring `archiveVisibility: operational`. On a `restricted` entity `validate` fails with `ARCHIVE_DELETION_STATE_TARGET_NOT_OPERATIONAL`, and on a hard-delete entity with `ARCHIVE_DELETION_STATE_HARD_TARGET` (both ERROR). The operation must name its entity in `x-operation.target`.
- **`filter=deletedAt ne null` does not reach archived rows.** The `filter` runs inside the default query filter, which has already removed them, so it returns an empty page. `deletionState` is the only generated route to an archived row.
- `deletionState=all` or `archived` still does not return a row whose owning **ancestor** is archived. The generated read bypasses the filter for this entity's own archive state only.
- **Below an aggregate root, `deletionState` needs generator `0.25.0` (C#).** Before it, a generated service accepted the parameter on a child or related-aggregate read and ignored it, so `archived` returned live rows.
- Standard GET by ID (`GET /orders/123`) returns `404` for an archived row.

#### AI Agent Considerations

**When deleting:**
- Check the target entity's `x-entity.delete` before assuming anything is recoverable — `soft` is reversible within the retention window via internal APIs, `hard` (declared or defaulted) is not
- Check cascade implications (children will also be deleted)
- Verify business rules allow deletion in current state
- Include `If-Match` header for concurrency control

**When receiving 404:**
- Resource may be deleted (not necessarily non-existent)
- If the read declares `deletionState`, repeat it with `?deletionState=archived` to confirm. Otherwise (a `restricted` entity) an archived row cannot be told apart from a missing one.
- If deleted, cannot be modified via public API
- Contact system administrator for restoration if needed

**Error handling:**
- `404 Not Found`: Resource deleted or never existed
- `409 Conflict`: Business rules prevent deletion
- `400 Bad Request`: Missing `If-Match` header — model validation rejects it before the handler runs (see section 2). Not `428`; nothing emits `428`.
- `412 Precondition Failed`: Resource modified since last fetch

### Standard error responses (must be documented wherever applicable with predefined components)

Use these **predefined responses** from `components.responses`:

```yaml
components:
  responses:
    UnauthorizedError:   # 401
      description: The error is returned when the authentication token is missing or expired
      content:
        application/json:
          schema:
            $ref: '#/components/schemas/Error'

    ForbiddenError:      # 403
      description: >
        This error is returned when a user is trying to call an API endpoint for which she does not
        have the right privileges
      content:
        application/json:
          schema:
            $ref: '#/components/schemas/Error'

    NotFoundError:       # 404
      description: The error is returned when a specific element requested does not exist
      content:
        application/json:
          schema:
            $ref: '#/components/schemas/Error'

    BadRequestError:     # 400
      description: This error is returned when the user is passing invalid information to the API endpoint
      content:
        application/json:
          schema:
            type: array
            items:
              $ref: '#/components/schemas/Error'
```

**Apply them as follows:**

- **401 Unauthorized** → include `#/components/responses/UnauthorizedError` and set `WWW-Authenticate` header.
- **403 Forbidden** → include `#/components/responses/ForbiddenError` on **all secured operations** where the caller may lack required role/scope/tenant context.
- **404 Not Found** → include `#/components/responses/NotFoundError` on **all operations with `{...Id}` path parameters** (resource or parent not found).
- **400 Bad Request** → include `#/components/responses/BadRequestError` on endpoints with **request bodies** that can fail validation.

**403 vs 404 guidance**
- Use **403** when the caller lacks the role, scope or membership for the operation, or the route names a tenant the caller does not belong to.
- Use **404** when the resource truly doesn't exist **or** when you intentionally do not disclose existence (prefer 404 to prevent information leaks when ambiguous).
- **A row the caller may not see answers 404 in generated C# (generator `0.21.0`).** In a project that declares `tenancy` (`Project_File.md` §4.1), the generated `Tenant` query filter hides another tenant's rows, and an entity that declares `x-entity.visibility` hides rows outside the caller's sub-tenant or grant. The by-id query then finds nothing, so the generated get, update and delete answer `404`, and a list leaves those rows out. Through `0.20.0` the generated code filtered nothing by tenant: another tenant's id reached the generated service unless a hand-written check refused it first. A client or Arazzo scenario that asserted `403` for another tenant's row now sees `404`. A hand-written `ITenantResourceCheck` that answers `403` on a route's tenant parameter still answers `403`. Declare both responses where both can happen.
- **A child addressed under the wrong parent answers 404** in generated C# (generator `0.31.0` for `DELETE` and `PUT`; `GET` and `PATCH` already did). Through `0.30.0`, `DELETE /orders/{orderId}/notes/{noteId}` loaded the note by its own id and ignored the order, so a caller authorized for one order could delete another order's note (`clabonte/generator#3925`). **Not covered:** a child that is itself an aggregate is still loaded by its own id, whatever parent the path names (`#3937`). Until that is fixed, check the parent in the hand-written `…Core` override, or address the child directly (section 0).

Other errors still apply as per earlier guidance:
- **405 Method Not Allowed** (include `Allow`)
- **406 Not Acceptable**
- **409 Conflict** (business/state conflict, not ETag) — see section 2.1 below
- **422 Unprocessable Entity** (the request's own content cannot be acted on, whatever the stored state) — narrow; declare it only where a handler raises it, see section 2.2 below
- **412 Precondition Failed** (`If-Match` mismatch — a *missing* `If-Match` is a `400`, see section 2)
- **415 Unsupported Media Type**. From generator `0.29.0` an operation whose `requestBody` declares `required: false` binds a body-less call as `null` instead of answering `415` before the action runs (C#, `clabonte/generator#3728`). A required body is unchanged.
- **400 Bad Request** for a list that breaks its declared bounds. From generator `0.31.0` the C# request DTOs enforce `minItems`, `maxItems` and `uniqueItems`, keyed by the member; before, an empty, oversized or duplicated list reached the handler (`clabonte/generator#3776`). On an `Update*` body they are checked only when the member is sent. Lists inside a value object are not covered yet. Check the bounds you already declare against what clients send.
- **400 Bad Request** for a value that breaks a declared string `format`. From generator `0.29.0` the C# request DTOs enforce most formats, so a malformed `email`, `uri` or `e164` that used to be stored is refused, keyed by the field (`Vendor_Extensions.md` §1.12).

**Unknown fields in requests**: ignored at all nesting levels; on 2xx responses server may include `X-Ignored-Fields`/`X-Ignored-Params`.

**Idempotency-Key for POST** creates; replay prior result on retries.

> **The generated C# server honours the key from generator `0.29.0`, once you register the runtime.** Through `0.28.0` the header was bound and ignored. Register `idempotencyRuntime` (Domain group), `idempotencyRuntimeApi` (API), `idempotencyRuntimeImpl` (Infrastructure) and, for the purge timer, `idempotencyRuntimeFunctions`; call `AddIdempotencyStore()` and `AddIdempotency()`, and author the `IdempotencyRecords` migration (the generator's `docs/IDEMPOTENCY.md`). Then every operation declaring the header records its 2xx result in the write's transaction and replays it with `Idempotency-Replayed: true`. The same key on the same operation with a different request answers `422`; on another operation it is a miss and runs. Records are kept 24 hours. Without the artifacts nothing changes.

### 2.1) 409 Conflict - Business Rule Violations

**409 Conflict** is used for **business rule violations and state conflicts** — NOT for concurrency control (use 412 for ETag mismatches).

#### When to Use 409

**Purpose**: Indicate that a well-formed request cannot be completed due to the current state of the resource or business rules.

**Key distinction**:
- **400 Bad Request** → Request is malformed or has validation errors
- **409 Conflict** → Request is valid but conflicts with current resource state
- **422 Unprocessable Entity** → Request is valid against its schema, but its own content cannot be processed whatever the stored state (section 2.2). If the same request would succeed against different stored data, it is a 409, not a 422
- **412 Precondition Failed** → ETag mismatch (concurrency control)

#### Recommended Usage by HTTP Method

| Method | 409 Policy | Rationale |
|--------|-----------|-----------|
| **DELETE** | **Recommended** | Business rules commonly prevent deletion (dependencies, state constraints) |
| **PATCH** | **Recommended** | State transitions and business rules often apply |
| **PUT** | **Recommended** | Same as PATCH (full replacement with state constraints) |
| **POST** | **Conditional** | Include only if uniqueness constraints or parent state dependencies exist |
| **GET** | **Never** | Read-only operations cannot have state conflicts |

#### Common 409 Scenarios

**DELETE operations**:
- Resource has dependencies (e.g., template in use by tenants)
- Resource state prevents deletion (e.g., can't delete active order)
- Cascade constraints would violate business rules

**PATCH/PUT operations**:
- Invalid state transitions (e.g., can't cancel fulfilled order)
- Business rules prevent field changes (e.g., can't change tenant while customer has active orders)
- Relationship constraints violated (e.g., can't set status=inactive with pending orders)

**POST operations**:
- Uniqueness constraint violations (e.g., email already exists)
- Duplicate prevention (e.g., customer already enrolled in tenant)
- Parent state prevents creation (e.g., can't create order under suspended tenant)

#### Response Structure

```http
DELETE /templates/123
Response: 409 Conflict
Content-Type: application/json

{
  "errors": [{
    "type": "resourceConflict",
    "code": 409,
    "reason": "template_in_use",
    "message": "Cannot delete template - currently used by 5 tenants",
    "field": null,
    "retryable": false,
    "requiredAction": "remove_template_from_tenants"
  }]
}
```

**Required fields**:
- `code`: the HTTP status, an integer (`409`).
- `reason`: the snake_case name of the rule that failed (`template_in_use`). Clients branch on it. A rule name never goes in `code`: prose, examples and `409` descriptions say `error.reason = template_in_use`, never `error.code = template_in_use`. Spectral's `specfuse-error-rule-name-in-code` warns on the second form.
- `type`: the broad category, from the `ErrorType` enum. The generated C# `ConflictException` sets `resourceConflict`.
- `message`: Human-readable explanation
- `retryable`: Usually `false` for business rule violations
- `requiredAction`: Guidance on how to resolve (recommended)

#### Standard Response Patterns

**DELETE operations**:
```yaml
responses:
  '204':
    description: No Content
  '200':
    description: Resource deleted (when includeBody=true)
    content:
      application/json:
        schema:
          $ref: '../models/Resource.yaml'
  '401': { $ref: '#/components/responses/UnauthorizedError' }
  '403': { $ref: '#/components/responses/ForbiddenError' }
  '404': { $ref: '#/components/responses/NotFoundError' }
  '409': { $ref: '#/components/responses/ConflictError' }
  '412': { $ref: '#/components/responses/PreconditionFailedError' }
```

Neither template declares a `428`, and neither should — see section 2. `DELETE`
also declares no `400`, because it carries no request body: the only `400` it can
produce is model validation rejecting an absent `If-Match`, which the framework
returns whether or not the spec mentions it. Declare `'400'` on a `DELETE` if you
want that documented for your clients; it is a choice, not a requirement, and
`specfuse-400-required` scopes itself to operations with request bodies for the
same reason.

**PATCH/PUT operations**:
```yaml
responses:
  '200':
    description: OK
    headers:
      Location: { $ref: '#/components/headers/Location' }
      ETag: { $ref: '#/components/headers/ETag' }
    content:
      application/json:
        schema:
          $ref: '../models/Resource.yaml'
  '400': { $ref: '#/components/responses/BadRequestError' }
  '401': { $ref: '#/components/responses/UnauthorizedError' }
  '403': { $ref: '#/components/responses/ForbiddenError' }
  '404': { $ref: '#/components/responses/NotFoundError' }
  '409': { $ref: '#/components/responses/ConflictError' }
  '412': { $ref: '#/components/responses/PreconditionFailedError' }
```

**POST operations (with uniqueness constraints)**:
```yaml
responses:
  '201':
    description: Created
    headers:
      Location: { $ref: '#/components/headers/Location' }
    content:
      application/json:
        schema:
          $ref: '../models/Resource.yaml'
  '400': { $ref: '#/components/responses/BadRequestError' }
  '401': { $ref: '#/components/responses/UnauthorizedError' }
  '403': { $ref: '#/components/responses/ForbiddenError' }
  '409': { $ref: '#/components/responses/ConflictError' }
```

#### Validation Rules

The validation script enforces these rules:

**Rule: MISSING_409_ON_DELETE**
- **Type**: WARNING
- **Message**: "DELETE operations should include 409 response for business rule conflicts"
- **Applies to**: All DELETE operations
- **Rationale**: Most DELETE operations can fail due to dependencies or state constraints

**Rule: MISSING_409_ON_PATCH**
- **Type**: WARNING
- **Message**: "PATCH/PUT operations should include 409 if they involve state transitions or business rules"
- **Applies to**: All PATCH/PUT operations
- **Rationale**: State transitions and business rules commonly apply to updates

**Rule: MISSING_409_ON_POST**
- **Type**: SUGGESTION
- **Message**: "POST operations should include 409 if uniqueness constraints exist"
- **Applies to**: POST operations only
- **Rationale**: Only needed when uniqueness or parent state dependencies exist

#### AI Agent Considerations

**When encountering 409**:
1. **Parse the error** - Extract `reason`, `message`, and `requiredAction`
2. **Understand the conflict** - The request is valid but state prevents it
3. **Resolve the conflict** - Follow `requiredAction` guidance to change system state
4. **Retry after resolution** - Once state is corrected, retry the original operation
5. **Do not loop** - If conflict persists after resolution attempt, escalate to human

**Example recovery pattern**:
```javascript
async function deleteTemplate(templateId) {
  try {
    await DELETE(`/templates/${templateId}`);
  } catch (error) {
    if (error.status === 409) {
      const conflict = error.body.errors[0];

      if (conflict.reason === 'template_in_use') {
        // Resolve conflict: remove template from tenants
        await removeTemplateFromTenants(templateId);

        // Retry deletion
        await DELETE(`/templates/${templateId}`);
      }
    }
    throw error;
  }
}
```

#### Documentation Requirements

When including 409 in an operation spec, document the specific business rules that can cause conflicts:

```yaml
'409':
  description: |
    Business rule conflict prevents operation (`reason`):
    - `template_in_use`: Template is currently used by one or more tenants
    - `has_active_assignments`: Customer has active assignments
    - `pending_orders_exist`: Tenant has pending orders that must be completed first
  content:
    application/json:
      schema:
        $ref: '#/components/responses/ConflictError'
      examples:
        templateInUse:
          value:
            errors:
              - type: resourceConflict
                code: 409
                reason: template_in_use
                message: Cannot delete template - currently used by 5 tenants
                retryable: false
                requiredAction: remove_template_from_tenants
```

---

### 2.2) 400, 422 or 409 — and declare a status only where something raises it

Three statuses answer "the server will not do this", and they are easy to confuse. One test decides between 422 and 409: **would the same request succeed against different stored data?** If yes, it is a 409.

| Status | The problem is… | Example |
|---|---|---|
| **400** | the request breaks its schema | a required field is missing; a value has the wrong type or format |
| **422** | the request fits its schema, but its own content cannot be acted on, whatever is stored | an uploaded file whose bytes are not an allowed type, or contradict the declared MIME type; an omitted value the server cannot default for this caller |
| **409** | the request conflicts with what is stored | an invalid state transition; deleting a record that others depend on; editing a finalized record; a duplicate |

"Business rule violation" is not a reason to reach for 422. Nearly every business rule is a check against stored state, and those are 409s (section 2.1).

**Declare an error status only where a handler raises it.** 422 is not part of the standard write response set. A response declared on an operation is a promise: the generator emits `[ProducesResponseType]` and client error mappings for it, and clients write handling for it. A status no code path produces is dead contract, and it spreads by copy-paste. The kit cannot check this, because it cannot see handler code. When sweeping a spec for stale declarations, start from the code that raises the status, not from the spec that declares it. An operation that raises 422 but never declared it will not show up in a grep of the spec.

**Keep authoring rules out of a shared response's `description`.** The generator copies a response description verbatim into every controller's `<response code="…">` XML doc and into client docs. Guidance such as "declare only where raised" belongs in a YAML comment next to the shared response, not in its `description` or example.

Through generator `0.14.0`, the generated C# `UnprocessableEntityException` described 422 as "business rule violations, invalid state transitions, constraint violations", overlapping the 409 cases above. From `0.15.0` its doc comment, and those of `BadRequestException` (400) and `PreconditionFailedException` (412), state what the status means and agree with this section (`clabonte/generator#2502`).

---

## 3) Pagination (standard envelope)

- Query: `page` (default 1), `pageSize` (default 25, **hard max 2500**), `sort=field[:asc|desc][,field2...]`.
- Response envelope: `totalItemsCount`, `pageCount`, `page`, `pageSize`, `hasPrev`, `hasNext`, `links`, `data` (see 1.7).
- `links` should include `self`, `first`, `prev`, `next`, `last` when applicable.

---

## 4) Versioning & deprecation

- URL versioning: `/v{major}`; only current major served.
- The version goes in each path (`/v1/customers`), never in `servers[].url`. The generated C# controllers and functional tests prefix every route with the path part of the server URL, while the generated Dart and TypeScript clients use the path alone, so `/v1` in both gives the server `/v1/v1/customers` and the clients `/v1/customers`. Declare the host, plus any non-version base path, as the server URL (`specfuse-server-url-no-version`, WARNING).
- Mark a deprecated operation or property `deprecated: true`. From generator `0.31.0` the generated Dart and TypeScript code carries the mark, so editors strike the member through and a consumer's analyzer reports each use (`clabonte/generator#3897`).
- Deprecation headers during 180-day window: `Deprecation`, `Sunset`, `Link`(rel="deprecation").
- After sunset: **410 Gone** if it existed in this major; **404 Not Found** if it never existed.
- Discovery endpoints: `GET /versions`, `GET /changelogs` (path segments follow camelCase rule; here, lowercase is acceptable).

---

## 5) AuthN/AuthZ

- Bearer JWT (RS256). `iss` and `aud` are project-specific (e.g., `iss=https://<tenant>.auth0.com/`, `aud=https://api.{project-host}/`).
- Access token lifetime and rotating refresh window are project-defined (typical defaults: 60-minute access token, ≤ 30-day refresh).
- **Roles**: The project defines its closed role set (project-specific). Declare it in the **`info.x-roles`** registry — not a schema enum; the generator validates every `x-roles` member against it and reports a non-member as `OPERATION_UNKNOWN_ROLE` (ERROR). With no `info.x-roles` the check disables itself with a WARNING and a typo'd role passes silently. See `Vendor_Extensions.md` §3.1. All secured endpoints declare allowed roles via the `x-roles` vendor extension; anonymous ones declare `x-public` instead.
- **Scopes**: Use `<domain>[.<Entity>].<operation>` — a kebab-case domain from `info.x-domains`, an optional PascalCase entity, and one of `read` / `write` / `delete` / `all` (e.g. `customer.Customer.read`, `order.read`). A fifth verb, `unmask`, is granted to roles and never required by an operation (generator `0.31.0`). **Not keyed on the endpoint's tag**: tags are many-to-one against domains, so a tag-keyed scope cannot be resolved back to an owning domain. All secured endpoints declare required scopes via the `x-scopes` vendor extension. Full grammar and rules: `Vendor_Extensions.md` §3.2.
- ABAC with a project-specific custom claim namespace (e.g., `https://{project-host}/claims`):
  - Enforce tenant context first; optionally also narrower scope context.
  - Permit self-service flows with appropriate checks.
  - Step-up (MFA/privilege) hooks supported (implementation detail).

---

## 6) Data formats & localization

- Timestamps: ISO-8601 UTC with `Z` (e.g., `2025-09-15T16:05:23Z`). Inputs with offsets are normalized to `Z`.
- Strings: give every string a `maxLength`, or set a project default with `info.x-defaults.stringMaxLength`; mark a deliberately unlimited one `x-unbounded: true`. A declared `format` is enforced by the generated C# server from generator `0.29.0`, so pick it as a contract, not a hint. See `Vendor_Extensions.md` §1.12.
- Money: integers in minor units `{ amount: 1099, currency: "USD" }`.
- Arrays are never `null` (use `[]`). Omit optional fields when absent.
- `Accept-Language`: localizes human-readable messages; data remains language-agnostic.

---

## 7) Observability

- Echo `X-Request-Id` (generate if missing).
- Support W3C `traceparent` propagation.
- Rate limit headers on rate-limited routes: `RateLimit-Limit`, `RateLimit-Remaining`, `RateLimit-Reset`.
- Include `Retry-After` on `429`/`503`. From generator `0.30.0` the C# server answers a transient database failure that its retries could not absorb with `503` and `Retry-After` (MCP tools answer `service_unavailable`), instead of reaching the host's exception middleware. SQL Server retry-on-failure is on by default (`Database:RetryOnFailure`). A client retries with the same `Idempotency-Key` where the operation takes one.

---

## 8) Agent-friendly additions

- Return **`Location` on all successful writes** (POST/PUT/PATCH).
- Support **`?validateOnly=true`** on POST/PUT/PATCH/DELETE (full validation, no commit).
- Optional changes feed `/v1/changes` (cursor-based) or webhooks for reconciliation.

### validateOnly Parameter
All write operations (POST/PUT/PATCH/DELETE) must support the `validateOnly` query parameter:
- **Type**: `boolean`
- **Default**: `false`
- **Purpose**: Enables AI agents to test operations without side effects
- **Behavior**: When `true`, perform full validation but do not commit changes
- **Response**: Same as normal operation (200/201/204) but no actual changes made

---

## 9) Vendor extension (Phase #2): `x-entity`

**Where:** only on main, persisted resource schemas (identified by the presence of `x-entity`).

**Structure:**
```json
{
  "x-entity": {
    "domain": "order",
    "type": "aggregate",
    "hasMany": ["OrderLine","Payment"],
    "hasOne": ["ShippingAddress"],
    "belongsTo": ["Tenant","Customer"],
    "filterableProperties": ["status","priority","customerId","createdAt"],
    "searchableProperties": ["notes.en","notes.fr","reference"],
    "aiAccess": {
      "operations": ["read", "update"],
      "writableProperties": ["status", "priority"],
      "reason": "Triage agent adjusts status/priority from incoming signals."
    }
  }
}
```

**Behavior:**
- `domain` (string, required, leads the block): the kebab-case owning domain. MUST be a key in the project's domain registry `info.x-domains` (§0.1) — the closed universe of domains. An unregistered value is an ERROR (`ENTITY_DOMAIN_UNREGISTERED`). Matches the `domains/{domain}/` folder and the shared `x-domain` vocabulary in AsyncAPI/Arazzo. See `Vendor_Extensions.md §1.1`.
- `requiresPagination` is **retired and read by nothing**; remove it. Whether an entity's collection is paginated is decided by its list operation's declared 2xx response: a `{Resource}List` envelope (with `page`, `pageSize` and `sort`) paginates, a bare array does not. The generator reports the key as `ENTITY_SHAPE_UNKNOWN_PROPERTY` (WARNING) at every pin since `0.5.8`, and the kit's `specfuse-xentity-requires-pagination-retired` warns on it too.
- Assistant may infer cardinality from `hasOne` / `hasMany` / `belongsTo`, but asks if in doubt.
- One-sided declarations are allowed; assistants warn on likely mismatches.
- `filterableProperties` / `searchableProperties` must reference existing **top-level** fields (no nested paths, except for BilingualText subfields like `title.en`).
- **CRITICAL (filterableProperties)**: All fields usable in OData `filter` expressions MUST be declared in `filterableProperties` (except generic parameters: page, pageSize, sort, search, filter, expand, validateOnly). From generator `0.24.0` the generated C# enforces this: `filter` accepts only those properties plus `Id`, `CreatedAt` and `UpdatedAt`, and a clause on anything else answers `400`.
- **CRITICAL (searchableProperties)**: All fields included in free-text `search` MUST be declared in `searchableProperties`. For BilingualText fields, reference subfields (e.g., `title.en`, `title.fr`).
- **Both lists are checked from generator `0.27.0`.** Each of these used to be dropped silently:
  - `ENTITY_FILTERABLE_PROPERTY_MISSING` (ERROR): a `filterableProperties` name that matches no property.
  - `ENTITY_FILTERABLE_PROPERTY_UNSUPPORTED` (WARNING): an entry naming a collection, a value object or a value-object member, which no generated filter can address.
  - `ENTITY_SEARCHABLE_PROPERTY_UNSEARCHABLE_STORAGE` (ERROR): a `searchableProperties` entry no generated predicate can query, such as a single JSON object, an array of value objects, an enum list stored in a converted string column, or a reference to another entity. Search that entity through its own list, move the entry to `filterableProperties` if filtering is what you want, or store it as a string, an array of plain strings or a flattened value object.
  - `PROTECTION_ENCRYPTED_SEARCHABLE` (ERROR) now also covers a dotted entry on an encrypted member (`label.en`), as it already did the bare `label`.
- **The generated C# list applies `search` from `0.27.0`.** Through `0.26.0` it bound `search` and ignored it, so the endpoint answered with every row. A caller that sends `search` and expects every row must stop sending it.
- Encryption is declared **per property**, not in `x-entity`: `x-protection: {atRest: encrypted}` on the property schema, with `x-protection.masking: {first, last}` for how many characters survive masking on reads. `x-entity.encryptedProperties` was retired in generator 0.7.0 and fails with `ENTITY_INVALID_CONFIG`. See `Vendor_Extensions.md` §1.5.
- Writes accept plaintext. From generator `0.14.0` a C# API group registering `apiMapper` returns every masked field masked, on every response; an `atRest: encrypted` string with no declared `masking` reads back as `****` plus its last four characters, and, from `0.19.0`, an encrypted `format: date` with no `masking` reads back as `0004-01-01`. A read returns a field in the clear only through a declared `x-unmask` query parameter on the single-resource GET, behind a deny-by-default policy the host implements. See `Vendor_Extensions.md` §1.5, "Masking on the wire, and `x-unmask`", and §1.4.1 above for what a PUT does with a field it read masked.
- `aiAccess` (required on every `x-entity`): declares the AI agent access policy enforced by generated repositories. Absence is a validator ERROR from generator `0.24.0` (`ENTITY_AIACCESS_MISSING`), so `validate` and `generate` fail; for entities the AI must not touch, use the canonical Tier 0 form `operations: []` with `reason`. `operations` lists allowed verbs from `[read, create, update, delete]`; an empty array is the Tier 0 declaration. Write verbs require `writableProperties` and a `reason`. Fields declaring `x-protection: {atRest: encrypted}` are excluded from implicit read access and must be listed explicitly in `readableProperties` to be AI-readable. Full schema and examples: see `Vendor_Extensions.md` §1.1.1.

---

## 9.1) DDD Architecture & Aggregate Boundaries

Specfuse APIs follow **Domain-Driven Design (DDD)** principles to ensure proper entity relationships and aggregate boundaries.

### 9.1 Entity Classification Rules

**Every entity MUST be classified as either:**

1. **Aggregate Root** (`type: aggregate`):
   - Independent entities that define aggregate boundaries
   - Can be directly accessed and managed
   - Examples: `Tenant`, `Customer`, `Order`, `Catalog`

2. **Entity within Aggregate** (`type: entity` + `belongsTo`):
   - Entities that belong to and are managed by an aggregate root
   - Cannot be accessed without going through their aggregate root
   - Examples: `OrderLine`, `CustomerPreferences`, `CatalogItem`
   - Operationalized by the validator as `ENTITY_MUST_BE_AGGREGATE_WHEN_ORPHAN_ALLOWED`: a `type: entity` whose `belongsTo` admits a fully-null parent FK state at insert (no `belongsTo` block, or pure `optional.*` / `zeroOrMore` clauses) violates this invariant and must be promoted to `aggregate`. See §9.4 → "Entity type by polymorphic shape" for the full rule.

### 9.2 Aggregate Boundary Validation

**CRITICAL RULE**: No entity can exist without proper aggregate classification.

- **Aggregate roots** define consistency and transaction boundaries
- **Aggregates can belong to other aggregates** in this architecture (e.g., Customer belongs to Tenant) to express tenant hierarchy and data isolation
- **Child entities** must declare `belongsTo` to specify their aggregate context
- **Cross-aggregate references** use IDs only, never direct object references
- **Value objects** compose within aggregates using `x-value-object` extension

### 9.3 Aggregate Structure (Illustrative)

The aggregate structure is project-specific. Below is an illustrative shape using the kit's running example (Customer/Order); replace with your project's actual structure.

```yaml
# Independent Aggregates (type: aggregate)
Tenant         → TenantSettings, Customers[], Catalogs[]
Catalog        → CatalogItems[]
Customer       → CustomerPreferences

# Child Aggregates (type: aggregate + belongsTo - tenant hierarchy)
Customer       → belongsTo: Tenant
Order          → belongsTo: Tenant + Customer
Refund         → belongsTo: Tenant + Order

# Child Entities (type: entity + belongsTo)
OrderLine      → belongsTo: Order (required)
Payment        → belongsTo: Order (required)
OrderAttachment → belongsTo: Tenant + optional (Order | Customer | Refund)
```

The project's actual aggregate map lives in an overlay document (commonly `docs/aggregate-map.md` or generated from `x-entity` metadata).

---

## 9.4) Relationship Cardinality

Entities can express complex relationship requirements using nested cardinality constraints in the `belongsTo` property.

### Cardinality Keywords

| Keyword | Meaning | Use Case |
|---------|---------|----------|
| `allOf: [...]` | Entity MUST belong to ALL listed aggregates | Required relationships (e.g., always needs Tenant) |
| `oneOf: [...]` | Entity MUST belong to EXACTLY ONE from list | Mutually exclusive parent aggregates |
| `oneOrMore: [...]` | Entity MUST belong to AT LEAST ONE from list | Flexible but required relationships |
| `optional: {...}` | Wraps nested cardinality that is optional | Optional relationship groups |
| `zeroOrMore: [...]` | Entity MAY belong to zero or more | Fully optional relationships |

### Basic Cardinality Examples

#### Simple Required Relationship
```yaml
# Entity must belong to exactly one aggregate
x-entity:
  type: entity
  belongsTo:
    oneOf: [Tenant, Customer]
```

#### Multiple Required Relationships
```yaml
# Entity must belong to both aggregates
x-entity:
  type: entity
  belongsTo:
    allOf: [Tenant, Customer]
```

#### Fully Optional Relationship
```yaml
# Entity may belong to zero or more aggregates
x-entity:
  type: aggregate                       # ← aggregate, not entity (see
                                        #   "Entity type by polymorphic
                                        #   shape" below)
  belongsTo:
    zeroOrMore: [Order, Refund, Payment]
```

### Nested Cardinality for Complex Scenarios

Combine cardinality constraints to express complex requirements:

#### Required Base + Optional Exclusive Context
```yaml
# OrderAttachment always belongs to Tenant, optionally to one specific entity
OrderAttachment:
  x-entity:
    type: entity
    belongsTo:
      allOf: [Tenant]  # Always required
      optional:
        oneOf: [Order, Customer, Refund]  # May belong to exactly one
```

**Code Generation:**
```csharp
public class OrderAttachment : Entity
{
    // Required: Always populated
    public Guid TenantId { get; set; }  // NOT nullable
    public Tenant Tenant { get; set; } = null!;

    // Optional: Zero or one of these
    public Guid? OrderId { get; set; }
    public Guid? CustomerId { get; set; }
    public Guid? RefundId { get; set; }
}
```

**Validation:**
- `TenantId` must always be populated
- At most one of `OrderId`, `CustomerId`, or `RefundId` may be populated
- Database check constraint enforces this rule

#### Multiple Required + Optional Exclusive
```yaml
# Audit log requires both Tenant and UserAccount, optionally one context
AuditLog:
  x-entity:
    type: entity
    belongsTo:
      allOf: [Tenant, UserAccount]  # Both always required
      optional:
        oneOf: [Order, Customer, Refund]  # Optionally one context
```

#### Required + Multiple Optional Groups
```yaml
# Notification requires Tenant and UserAccount, has multiple optional links
Notification:
  x-entity:
    type: entity
    belongsTo:
      allOf: [Tenant, UserAccount]  # Both required
      optional:
        oneOf: [Order, Customer]  # Optional primary context (exactly one)
      optionalLinks:
        zeroOrMore: [Refund, OrderAttachment]  # Optional references (any number)
```

#### Flexible Optional Relationships
```yaml
# Comment can attach to multiple entities (at least one required)
Comment:
  x-entity:
    type: entity
    belongsTo:
      oneOrMore: [Order, Refund, OrderAttachment]  # Must attach to at least one
```

### Migration from Old Syntax

**Old Syntax (Ambiguous):**
```yaml
# ❌ Unclear: Does entity belong to ALL, ONE, or AT LEAST ONE?
belongsTo: [Tenant, Order, Refund, Customer]
```

**New Syntax (Explicit):**
```yaml
# ✅ Clear: Entity must belong to Tenant + optionally one other
belongsTo:
  allOf: [Tenant]
  optional:
    oneOf: [Order, Refund, Customer]
```

### Database Implementation

Code generators create appropriate database structures based on cardinality:

#### For `allOf` (Required)
```sql
-- Foreign key is NOT NULL
ALTER TABLE OrderAttachments
ADD CONSTRAINT FK_OrderAttachments_Tenant
FOREIGN KEY (TenantId) REFERENCES Tenants(Id);
```

#### For `optional.oneOf` (Optional Exclusive)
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

#### For `oneOf` (Exactly One Required)
```sql
-- Check constraint: exactly one populated
ALTER TABLE SomeEntity
ADD CONSTRAINT CHK_SomeEntity_ExactlyOneOwner
CHECK (
    (CASE WHEN TenantId IS NOT NULL THEN 1 ELSE 0 END +
     CASE WHEN CustomerId IS NOT NULL THEN 1 ELSE 0 END) = 1
);
```

### REST Route Patterns by Cardinality

The cardinality shape on `x-entity.belongsTo` determines the **shape and number of create routes** for the entity. The validator enforces this mapping with four rules: `MISSING_PARENT_SCOPED_CREATE`, `FORBIDDEN_FLAT_CREATE_ON_REQUIRED_ONEOF`, `MISSING_FLAT_CREATE_ON_OPTIONAL_ONEOF`, and `PARENT_FK_LEAK_IN_NEW_DTO`. A separate rule, `REDUNDANT_JUNCTION_HASMANY`, governs the M:M junction case below.

The governing principle: **the URL is the single source of truth for the parent FK.** The `New{Entity}` DTO never carries parent FK fields when `belongsTo` is polymorphic — the route handler reads `{parentId}` from the URL, asserts the route-auth scope against that parent, and inserts the entity with that exact FK populated. The entity itself keeps the N nullable polymorphic FK columns with a DB CHECK enforcing "exactly one" (`oneOf`) or "at most one" (`optional.oneOf`). This eliminates URL/body disagreement, makes the polymorphic CHECK enforceable deterministically, and lets the code generator route auth and FK assignment without inference.

#### Cardinality → routes table

| Shape on `belongsTo` | Required create routes | Forbidden | DTO carries parent FK? |
|---|---|---|---|
| `allOf: [A]` (single-required, e.g. tenant) | `POST /{As}/{aId}/{entity}s` | — | No |
| `allOf: [A, B]` on a junction (M:M) | Parents reach the entity via the **junction** in `hasMany` (see "M:M Junction Navigation" below) | Direct `hasMany: [OtherParent]` on either parent | N/A |
| `oneOf: [A, B]` (required polymorphic) | `POST /{As}/{aId}/{entity}s` AND `POST /{Bs}/{bId}/{entity}s` (one per parent) | `POST /{entity}s` (flat) | **No** |
| `optional.oneOf: [A, B]` (optional polymorphic) | Per-parent routes AND `POST /{entity}s` (orphan / no-parent) | — | **No** |
| `allOf: [Tenant] + optional.oneOf: [A, B]` (compound) | `POST /{tenants}/{tenantId}/{entity}s` (no sub-parent) AND per-sub-parent routes | Fully-flat `POST /{entity}s` (tenant is required; no true orphan possible) | **No** |

#### Required polymorphic — example: Note

```yaml
# Note.yaml — entity keeps the nullable polymorphic FK columns
x-entity:
  type: entity
  belongsTo:
    oneOf: [Customer, Vendor]   # required: exactly one parent

# NewNote.yaml — NO customerId, NO vendorId
type: object
required: [body]
properties:
  body: ...
  pinned: ...
```

Routes:

```
POST /customers/{customerId}/notes        # createCustomerNote
POST /vendors/{vendorId}/notes            # createVendorNote
# NO POST /notes — forbidden under required shape
# (a flat route has no valid input: the CHECK demands exactly one
# non-null parent FK, and there's no URL parent + no DTO parent)
```

#### Optional polymorphic — example: Attachment

```yaml
# Attachment.yaml
x-entity:
  type: aggregate                  # ← aggregate, not entity (see "Entity type
                                   #   by polymorphic shape" below)
  belongsTo:
    optional:
      oneOf: [Project, Task]       # zero or one parent
```

Routes:

```
POST /projects/{projectId}/attachments     # attach to a known Project
POST /tasks/{taskId}/attachments           # attach to a known Task
POST /attachments                          # orphan / unattached case
```

`NewAttachment` still does not carry `projectId` / `taskId`. The orphan route inserts with both FKs null; the parent-scoped routes set the corresponding FK from the URL.

#### Compound polymorphic (tenant + optional sub-parent) — example: Comment

```yaml
# Comment.yaml
x-entity:
  type: entity
  belongsTo:
    allOf: [Tenant]                          # required tenant
    optional:
      oneOf: [Project, Task, Milestone]      # optional sub-parent
```

Routes:

```
POST /tenants/{tenantId}/comments              # no sub-parent
POST /projects/{projectId}/comments            # sub-parent: Project
POST /tasks/{taskId}/comments                  # sub-parent: Task
POST /milestones/{milestoneId}/comments        # sub-parent: Milestone
# NO flat POST /comments — Tenant is required; no true orphan exists
```

The sub-parent URL carries enough information: the handler resolves the tenant `tenantId` from the sub-parent's own tenant relationship (e.g., `Project.tenantId`). Authoring a fully-flat `POST /comments` would either leave `Tenant` unset (violating `allOf: [Tenant]`) or force the FK back into the DTO (violating `PARENT_FK_LEAK_IN_NEW_DTO`). The `MISSING_FLAT_CREATE_ON_OPTIONAL_ONEOF` rule is gated on `belongsTo.allOf` being empty — compound shapes like this one do **not** need a fully-flat route because the tenant-scoped route already serves the "no sub-parent within tenant" case.

#### Operation IDs are free-form

The validator matches parent-scoped creates by **HTTP method + URL shape** (path-tail equals the entity plural). Operation IDs may use whichever verb fits the semantics — `createX`, `uploadX`, `attachX`, `submitX`, etc. — and binary/multipart payloads are recognized. Sub-action POSTs (e.g. `POST /notes/{noteId}/transcribe`) are correctly excluded because their terminal segment is not the entity plural.

#### Entity type by polymorphic shape

The polymorphic shape on `belongsTo` also constrains the entity's **classification** (`x-entity.type`). This is the entity-side counterpart to the route-side rules above.

**Rule:** if an entity's `belongsTo` admits a **fully-null parent FK state** at insert time — meaning every polymorphic FK column can be null simultaneously — the entity MUST be `type: aggregate`. Otherwise it may be `type: entity`.

`belongsTo` admits a fully-null parent FK state when:
- `belongsTo` is absent entirely (no parent declared), OR
- `belongsTo` has **no `allOf` clause** AND uses only `optional.*` or `zeroOrMore: [...]` constraints

`belongsTo` does NOT admit a fully-null state — and `type: entity` remains valid — when `belongsTo.allOf` declares at least one required parent. The optional sub-parent may be null, but the `allOf` parent FK is always populated at insert.

| `belongsTo` shape | Admits null-parent state? | Valid `type:` |
|---|---|---|
| Absent | yes — no parent at all | `aggregate` only |
| `oneOf: [A, B]` (required) | no — exactly one populated | either |
| `allOf: [A]` | no — A always populated | either |
| `allOf: [A, B]` | no — both populated | either |
| `allOf: [Tenant] + optional.oneOf: [A, B]` | no — tenant always populated | either |
| **`optional.oneOf: [A, B]` only (no allOf)** | **yes — both can be null** | **`aggregate` only** |
| **`zeroOrMore: [A, B]` only** | **yes — both can be null** | **`aggregate` only** |

**Why:** under §9.1, child entities (`type: entity`) "cannot be accessed without going through their aggregate root" — they must always insert under their parent. An entity declared `type: entity` whose `belongsTo` allows a null-parent state contradicts that invariant: the entity has no parent to insert through. At codegen time this manifests as a generated service body that calls `repository.Add(entity)` against the wrong repository (the first parent in `oneOf`), producing non-compiling code because no per-entity repository exists for child entities — they can only be persisted through their aggregate root's repository.

The canonical example is `Attachment` (from the "Optional polymorphic" example above): a file or note whose parent may be a known `Project`, a known `Task`, or neither (orphan upload). Because the "neither" case is reachable at insert, `Attachment` is `type: aggregate` even when it has no children of its own.

**Validator:** `ENTITY_MUST_BE_AGGREGATE_WHEN_ORPHAN_ALLOWED` (ERROR). Resolution: either promote to `type: aggregate`, or add a `belongsTo.allOf` clause with at least one required parent.

This rule is the entity-side counterpart to the four route-side rules above (`FORBIDDEN_FLAT_CREATE_ON_REQUIRED_ONEOF`, `MISSING_FLAT_CREATE_ON_OPTIONAL_ONEOF`, `MISSING_PARENT_SCOPED_CREATE`, `PARENT_FK_LEAK_IN_NEW_DTO`). Together they form a complete contract: the entity classification matches the polymorphic shape, the routes match the classification, and the DTO matches the routes — no path leads to a non-compiling regen.

### M:M Junction Navigation

When two aggregates have a many-to-many relationship through a junction entity, the parents' `hasMany` lists **must reference the junction**, not the other parent directly. This applies whenever a junction declares `belongsTo.allOf: [A, B]` AND neither `A` nor `B` declares the other under `belongsTo` (i.e., the pair is not a parent/child tenancy tier).

**Why:** declaring `hasMany: [OtherParent]` on a parent triggers the code generator's FK-projection rule, which stamps a non-nullable FK column on the other parent's table — producing SQL FK violations at insert time. The junction owns the link; `hasMany: [Junction]` is how consumers navigate (`team.memberships.user`).

```yaml
# ✅ CORRECT — Team ↔ User via Membership junction

# Team.yaml
x-entity:
  type: aggregate
  hasMany: [Membership, Project, ...]    # ← junction, NOT User

# User.yaml
x-entity:
  type: aggregate
  hasMany: [Membership, ApiKey, ...]     # ← junction, NOT Team

# Membership.yaml (the junction)
x-entity:
  type: entity
  belongsTo:
    allOf: [Team, User]                  # both parents
```

```yaml
# ❌ WRONG — direct hasMany on the other parent

# Team.yaml
x-entity:
  hasMany: [User, Project, ...]          # ← back-projects a phantom FK onto User
```

**Validator:** `REDUNDANT_JUNCTION_HASMANY` (ERROR). The discriminator (`neither parent declares the other under belongsTo`) correctly skips parent/child tenancy hierarchies — `Tenant → Customer` with `Customer.belongsTo.allOf: [Tenant]` is unaffected even if `Tenant.hasMany: [Customer]` is present, because there is no separate junction.

### Relationship symmetry, and the two cases exempt from it

`RELATIONSHIP_SYMMETRY` requires a child's `belongsTo Parent` to be matched by a reciprocal `Parent hasMany child`. Two cases are exempt, and in both the exemption is the *intended* shape — **do not add reciprocals to satisfy them.**

**1. Tenancy roots.** When the parent is a declared tenancy root (`tenancy` in the project file — see `Project_File.md` §4.1), no reciprocal `hasMany` is required. A `belongsTo Tenant` on thirty entities is row-level tenant **scoping**, not aggregate **containment**: you never load `tenant.WorkItems` as an aggregate graph, because access is always a query filter. Enumerating every tenant-scoped child under `Tenant.hasMany` turns the tenant root into a god-aggregate and makes the generator emit child collections nothing loads.

**2. `oneOf` and `optional` parents.** The reverse check skips ambiguous parentage by design. A polymorphic `belongsTo.oneOf: [Person, Organization]` requires neither `Person.hasMany` nor `Organization.hasMany` — the generator cannot know which parent a given row has. Only required (`allOf`) non-tenant parents demand the reciprocal.

> **Tooling caveat — validate the project, not a bare bundle.** The freestanding `validate <bundle.yaml>` path has no project context, so it cannot read `tenancy` and **exemption 1 is inactive there**. It reports phantom symmetry errors, one per tenant-scoped child, against a model that is correct. A consumer lost real time to this and briefly "fixed" it by adding reciprocals that then had to be reverted.
>
> Validate through `validate path/to/project.json` (`Project_File.md` §"File Location, Discovery, and CLI Invocation") — the path that carries the tenancy context, and the one code generation itself uses. Treat symmetry findings from a bare-bundle run as unverified until reproduced against the project file.

### Common anti-patterns (and what the rules say about them)

| Anti-pattern | Symptom | Rule that fires |
|---|---|---|
| Flat `POST /{entity}s` with `New{Entity}` carrying `aId` / `bId`, parent shape is `oneOf: [A, B]` (required) | DB CHECK violation at insert; URL/body mismatch impossible to enforce at the gateway | `FORBIDDEN_FLAT_CREATE_ON_REQUIRED_ONEOF` + `PARENT_FK_LEAK_IN_NEW_DTO` |
| Missing per-parent route under `oneOf` / `optional.oneOf` | Some parents have no way to attach the entity at create time | `MISSING_PARENT_SCOPED_CREATE` |
| Missing flat orphan route under pure `optional.oneOf` (no `allOf`) | The "no parent" case is unreachable | `MISSING_FLAT_CREATE_ON_OPTIONAL_ONEOF` |
| `New{Entity}` declares parent-FK fields under any polymorphic shape | Client can send a parent FK that disagrees with the URL; generator can't reconcile | `PARENT_FK_LEAK_IN_NEW_DTO` |
| Parent declares `hasMany: [OtherParent]` next to a junction | Generator stamps a phantom non-nullable FK on the other parent's table → runtime FK violation | `REDUNDANT_JUNCTION_HASMANY` |
| `type: entity` with `belongsTo` that admits a fully-null parent FK state (pure `optional.*` / `zeroOrMore` / absent) | Generated service body calls the wrong repository (no per-entity repo exists); non-compiling code | `ENTITY_MUST_BE_AGGREGATE_WHEN_ORPHAN_ALLOWED` |

---

## 9.5) Relationship classification: owning, association, opaque

`belongsTo` (§9.4) declares **composition** — the entity is a member of the target's aggregate and the parent owns the lifecycle. It states ownership, not a delete behaviour. Not every foreign key means that. An entity frequently points at another entity it does not belong to, and the two cases generate very different code.

Since implicit `{Entity}Id` → `belongsTo` inference was retired (kit `0.5.4`), a `format: uuid` property named after an entity carries **no relationship meaning on its own**. Every FK-shaped property is classified explicitly, exactly once:

| Intent | Declaration | Delete behaviour | Aggregate membership |
|---|---|---|---|
| Entity is part of the target's aggregate | `belongsTo: <Target>` on `x-entity` | Follows the rule below | Yes |
| Entity points at the target but is not owned | `x-references: <Target>` on the property | NoAction | No |
| Entity points at a target **another pillar owns**, with no local copy (from generator `0.15.0`) | `x-references: { entity: <Target>, resolve: remote }` on the property | n/a: plain uuid column, no FK | No |
| The uuid is not a foreign key at all | `x-references: none` + justifying `description` | n/a | n/a |
| Owning FK under a name that is not `{Entity}Id` | `x-fk-for: <Target>` on the property, bound to a declared `belongsTo` | Same as `belongsTo` | Yes |

**Never infer ownership from `OnDelete`.** An owning foreign key is generated as `Cascade` only when the child has one `belongsTo` parent, the parent is not `delete: soft`, and the two entities do not belong to each other. Otherwise it is `NoAction`, so most owning foreign keys in a project with soft-delete roots are `NoAction`. Measured on generator `0.24.0`: a child of a soft-delete parent is `NoAction`, a child of a hard or undeclared parent is `Cascade`, and a child with two parents is `NoAction`. Through `0.23.0` a child of a soft-delete parent was `Cascade`. Code that walks ownership, such as a tenant check, must read `belongsTo` and the inverse collection it generates: code that read `OnDelete` stopped at its first hop after this change, and users got `403` on rows with no tenant column of their own. What a generated delete does to children is a separate question, answered by `x-entity.delete` ("Cascade Deletion").

Full extension reference: `Vendor_Extensions.md` §1.7 (`x-references`), §1.8 (`x-fk-for`), §1.9 (`x-expand-of` / `x-projection`).

**The markers are mutually exclusive.** `x-references` and `x-fk-for` declare opposite ownership and must never appear on the same property. `x-references: <Target>` must never co-occur with a `belongsTo` naming that same target — there is no precedence rule and no "declaration wins, marker degrades to a hint" fallback. If the entity is owned, use `belongsTo`; if it merely points, use `x-references`; if it is owned under a legacy column name, use `x-fk-for`.

### Read-only projections

An embed that surfaces another entity's data for read convenience is **not owned state** and must say so, or it will be persisted as if it were:

- **`x-expand-of: <twin>`** — a scalar projection of the entity identified by a sibling property (a uuid FK, or a string natural key; either may be optional). Excluded from persistence.
- **`x-projection: true`** — a non-owned array-of-`$ref` collection. Read-only, and never `required`, because a projection is a convenience the server may decline to populate.

Neither marker may appear on `New*` or `Update*` derivatives — a client cannot write a projection.

### Nested routes require ownership

A nested route asserts a containment relationship in the URL:

```
POST /{parents}/{parentId}/{children}
GET  /{parents}/{parentId}/{children}
```

The child MUST declare `belongsTo <Parent>`. An `x-references` association is **not** sufficient: the route says the child lives inside the parent, while the association says it merely points at it, and the two cannot both be true. Model the association as a flat route with a filter (`GET /{children}?parentId=...`) instead.

This is the route-level counterpart of the classification table — the URL shape and the relationship declaration must agree.

### Anti-patterns

| Anti-pattern | Symptom | Why it is wrong |
|---|---|---|
| Unclassified `format: uuid` property named after an entity | No relationship generated; the FK silently becomes a plain column | Inference was retired — absence of a marker is not a default, it is an omission |
| `x-references: <T>` alongside `belongsTo: <T>` | Ambiguous ownership | Composition and association are mutually exclusive per target |
| `x-references` and `x-fk-for` on one property | Contradictory ownership | The two markers mean opposite things |
| `x-fk-for: <T>` with no `belongsTo: <T>` | Looks like a relationship declaration, declares nothing | `x-fk-for` binds an existing declaration; it cannot create one |
| Unmarked projection embed | Projection persisted as owned state | Nothing distinguishes it from real state without a marker |
| `x-projection` property listed in `required` | Client cannot rely on it anyway | The server may decline to populate a projection |
| Nested route whose child only declares `x-references` | Route asserts containment the model denies | Use a flat route with a filter |
| `x-references: none` with no description | Relationship classification suppressed for unstated reasons | Indistinguishable from an author who skipped the question |

---

## 9.2) Query Parameters & Filtering Standards

Specfuse APIs use **standardized query parameters** for consistent filtering, searching, and pagination. Two distinct mechanisms are supported:

1. **Structured Filtering** via `filter` parameter (OData-style) → Uses `filterableProperties`
2. **Free-Text Search** via `search` parameter → Uses `searchableProperties`

### 10.1 Generic Parameters (Excluded from x-entity)

These parameters are **generic** and do NOT need to be declared in `filterableProperties` or `searchableProperties`:

```yaml
genericParameters:
  - page          # Pagination: page number (1-based)
  - pageSize      # Pagination: items per page
  - sort          # Sorting: supports multiple fields and order
  - search        # General free-text search (USES searchableProperties)
  - filter        # OData-style filtering (USES filterableProperties)
  - expand        # Resource expansion (include related data)
  - validateOnly  # Validation-only mode (no side effects)
  - include       # Include specific related resources
```

### 10.2 filterableProperties vs searchableProperties

#### **filterableProperties**
Fields that support **structured OData filtering** via the `filter` query parameter.

> **The list is exact from generator `0.24.0` (C#).** `filter` accepts the properties listed here, plus `Id`, `CreatedAt` and `UpdatedAt`. Any other clause answers `400` ("Property '…' is not filterable"). Before `0.24.0` three implicit sources also made a property filterable: every `searchableProperties` entry, every property named `status`, and every foreign key. If a client filters on one of those, add it here. Sorting, lookup indexes, the named list parameters below and the Python finders did not change.

**Purpose**: Enable precise, field-specific queries with operators (`eq`, `ne`, `gt`, `lt`, `and`, `or`)

**Example**:
```yaml
x-entity:
  filterableProperties:
    - status
    - priority
    - category
    - assignedToUserId
    - tenantId
    - dueDate
    - systemGenerated
```

**Usage**:
```
GET /tasks?filter=status eq 'pending' and priority eq 'high'
GET /tasks?filter=dueDate lt 2024-02-01T00:00:00Z
GET /tasks?filter=systemGenerated eq true and category eq 'onboarding'
```

#### **searchableProperties**
Fields included in **free-text search** via the `search` query parameter.

**Purpose**: Enable users to search across multiple text fields with a single search term (like a Google search)

**Example**:
```yaml
x-entity:
  searchableProperties:
    - title.en          # For BilingualText fields, reference subfields
    - title.fr
    - description.en
    - description.fr
    - tags
```

**Usage**:
```
GET /tasks?search=inventory
  → Searches across title.en, title.fr, description.en, description.fr, tags
  → Matches tasks with "inventory" in any of those fields

GET /tasks?search=closing
  → Finds any task with "closing" in title or description (any language)
```

#### **Combined Usage**
Both mechanisms can be used together:

```
GET /tasks?search=inventory&filter=status eq 'pending' and priority eq 'high'
  → Free-text search for "inventory" + structured filters on status and priority
```

### 10.3 Entity-Specific Parameters (Legacy Individual Filters)

**DEPRECATED**: Individual query parameters (e.g., `?status=pending&priority=high`) should be avoided in favor of the `filter` parameter. If used for backward compatibility, they MUST be included in `filterableProperties`.

**Examples:**
- `status`, `tags`, `city`, `province` → Must be in `filterableProperties`
- `expiresAfter`, `expiresBefore` → Requires `expiresAt` in `filterableProperties`
- `capacityMin`, `capacityMax` → Requires `capacity` in `filterableProperties`

**What the generated C# list does with them (generator `0.17.0`).** Through `0.16.0` an accepted individual parameter reached the generated service and was dropped: `?status=pending` returned every row, and only `filter` narrowed a list. From `0.17.0` each accepted parameter binds into the list's query (`clabonte/generator#2648`):

| Parameter | Example | Binds as |
|---|---|---|
| primary key, foreign key, `filterableProperties` entry, enum | `?customerId=`, `?status=` | equals |
| `searchableProperties` string | `?reference=` | contains |
| `{field}After` / `{field}Before` | `?expiresAfter=` | `>` / `<` (boundary excluded) |
| `{field}From` / `{field}To`, `{field}Min` / `{field}Max` | `?capacityMin=` | `>=` / `<=` (boundary included) |
| repeated value on a scalar property | `?status=a&status=b` | any of the values |

This table is about **named** query parameters. The `filter` parameter is narrower and accepts only what §10.2 lists, so a foreign key can bind as `?customerId=` and still answer `400` in `filter=customerId eq '…'` unless `filterableProperties` lists it.
| repeated value on a plain array property (`array<string>`) | `?tags=a&tags=b` | the row's array holds any of them |

- An omitted parameter adds nothing. Parameters combine with `filter` and `search` (all apply).
- **Not bound:** a repeated value on an **enum array** or a **value-object array**. EF Core cannot translate that predicate, so the parameter stays in the service signature and filters nothing. `validate` reports it as `OPERATION_LIST_PARAMETER_NOT_BOUND` (WARNING). Use `filter`, or filter in the consumer's service.
- **C# only.** The generated TypeScript repository fake ignores them, as it ignores `filter`, `sort` and `search`.
- **A parent-id parameter is a filter, not tenant isolation.** `?organisationId=X` narrows the list to X's rows; nothing checks that the caller may see X. Tenant scoping stays the consumer's (see `Vendor_Extensions.md` §14.10).

The deprecation above stands: `filter` is the contract this handbook recommends. The binding means a parameter an older spec already declares now does what its name says. A client that sent one and relied on it being ignored receives fewer rows.

### 10.4 Parameter Naming Standards

- **General search**: Use `search` (NOT `q`)
- **OData filtering**: Use `filter`
- **Sorting**: Use `sort` (NOT `sortBy` or `sortOrder`)
- **Date ranges** (legacy): Use `{field}After` and `{field}Before` patterns
- **Numeric ranges** (legacy): Use `{field}Min` and `{field}Max` patterns
- **Boolean filters** (legacy): Use descriptive names (`active`, `archived`, `enabled`)

### 10.5 Validation Rules

1. **Structured Filtering**: All fields usable in `filter` expressions MUST be declared in `filterableProperties`
2. **Free-Text Search**: All fields searched by the `search` parameter MUST be declared in `searchableProperties`
3. **BilingualText Fields**: Reference subfields (e.g., `title.en`, `title.fr`) in `searchableProperties`
4. **Range Parameter Mapping**: Legacy range parameters (`*Min`, `*Max`, `*Before`, `*After`) map to base properties in `filterableProperties`
5. **Database Index Guidance**: Both `filterableProperties` and `searchableProperties` guide which fields need database indexes
6. **API Documentation**: Query parameters and entity properties must be synchronized

---

## 10) Vendor extension: `x-sample`

`x-sample` annotates OpenAPI schema properties with declarative data-generation instructions. It tells consumers *how* to produce realistic values for a given property — without hardcoding data or coupling to any runtime language.

### 10.1 Purpose and Consumers

Multiple consumers interpret `x-sample` annotations independently:

| Consumer | How it uses `x-sample` |
|----------|------------------------|
| **Arazzo setup recipes** | Seed realistic tenant data during scenario execution — recipes reference `x-sample` instead of hardcoding values |
| **OpenAPI doc renderers** | Generate realistic request/response examples instead of placeholder strings |
| **Mock servers** | Return locale-aware fake data that matches the schema's business intent |
| **Dev/demo fixture seeding** | Populate development and demo environments with representative data |

### 10.2 Scoping Rules

#### Schemas that SHOULD have `x-sample`

| Schema pattern | Rationale |
|----------------|-----------|
| `New{Resource}` | POST request bodies — the primary target for recipe seed data |
| Shared value objects in `common/common.yaml` | Inherited by all consumers (e.g., `Address`, `EmergencyContact`, `BilingualText`) |
| `{Resource}SearchRequest` | Search fixture generation |

#### Schemas that MUST NOT have `x-sample`

| Schema pattern | Rationale |
|----------------|-----------|
| `{Resource}` (main) | Server owns the full shape — includes server-generated fields |
| `Basic{Resource}` | Read-only projection — never used for data creation |
| `Update{Resource}` | Partial updates — recipes rarely use PATCH for seeding |
| `{Resource}List` | Response envelope — not a data-creation schema |

#### Properties that MUST NOT have `x-sample`

- **Server-generated fields**: `id`, `createdAt`, `updatedAt`, `etag`, or any field the server computes
- **`$ref` properties**: do not annotate — the referenced schema's own properties carry their own `x-sample` annotations. For example, if `NewCustomer` has `address: { $ref: 'Address' }`, do not put `x-sample` on the `address` property — the `Address` schema's `street`, `city`, etc. already have annotations.
- **Foreign key IDs** (e.g., `customerId`, `tenantId`): these are resolved at runtime from recipe step outputs, not generated from faker

#### Properties that MUST have a DTO-local `x-sample` (enum sentinel-first trap)

When a request DTO property `$ref`s an enum schema whose **first declared literal** is a sentinel value the handler will reject (`unknown`, `unspecified`, `none`, `undefined`, `default`, `notSet`, or any domain-specific auto sentinel like `accrual` for a transaction-type enum, `pending` for an update-to-revoke flow, etc.), the property MUST carry a **DTO-local** `x-sample` with `provider: fixed` set to a valid non-sentinel literal.

Why: the C# generator emits the enum's first literal as the field default in the generated request fake. If the handler validates against the sentinel, the happy-path functional test 400s before the work runs. The DTO-local `x-sample` overrides parent-entity inheritance for scalar enum fields (see `provenance.md`).

Canonical-shape examples:
- An enum `AssignmentType: [person, role]` — `AssignRequest.assignmentType` carries `x-sample: { provider: fixed, format: "person" }`.
- An enum whose first literal is an auto sentinel `accrual` (e.g., `TransactionType`) — `NewAccrualTransaction.transactionType` carries `x-sample: { provider: fixed, format: "manualAdjustment" }`.
- An enum `InvitationStatus` whose first literal is `pending`, but the update flow is "revoke" — `UpdateInvitation.status` carries `x-sample: { provider: fixed, format: "revoked" }`.

Authoring checklist for any new `New*`/`Update*`/`*Request` DTO with an enum property:
1. Open the referenced enum schema; check the **first** literal.
2. If the first literal is a sentinel a handler is likely to reject, add a DTO-local `x-sample` with a valid literal.
3. Pick the literal that matches the DTO's most common intent (look at the DTO's `description` for guidance — e.g. "Typically used to revoke" → use `revoked`).
4. Verify the chosen literal exists in the enum (otherwise the C# fake will emit a non-existent enum case; see `provenance.md`).

Sentinel name list to scan against (case-insensitive): `unknown`, `unspecified`, `none`, `undefined`, `default`, `notSet`, `unset`. Also flag domain-specific auto sentinels — the rule is "the value the handler treats as 'not really set,'" not the literal string `unknown`.

### 10.3 Provider Reference

| Provider | When to use | Required fields | Example |
|----------|-------------|-----------------|---------|
| `faker` | Realistic data — names, emails, addresses, dates, numbers | `path` (required), `locale` (optional) | `{ provider: faker, path: person.firstName, locale: en-US }` |
| `fixed` | Enum values, known constants, boolean defaults; from generator `0.25.0`, `format: "null"` seeds null on a `nullable: true` scalar | `format` (required — the literal value) | `{ provider: fixed, format: "premium" }` |
| `template` | Compound/derived values — formatted codes, composed strings | `format` (required — template with `{faker.path}` interpolation) | `{ provider: template, format: "ORD-{{string.numeric(6)}}" }` |

**JSON Schema**: `schemas/arazzo-extensions/x-sample.schema.json`

**Field summary**:

| Field | Required | Type | Description |
|-------|----------|------|-------------|
| `provider` | Yes | `faker` \| `fixed` \| `template` | Data generation strategy |
| `path` | When `provider: faker` | string | Faker method path (dot-notation) |
| `locale` | No | string | Locale override (e.g., `en-US`). Defaults to tenant locale when omitted |
| `format` | When `provider: fixed` or `template` | string | Literal value (`fixed`) or template string (`template`) |

### 10.4 Canonical Faker Path Library

Paths follow the Faker.js dot-notation convention. Code generators map these to their target platform's faker library.

#### Person
| Path | Produces |
|------|----------|
| `person.firstName` | First name |
| `person.lastName` | Last name |
| `person.fullName` | Full name (first + last) |
| `person.prefix` | Title prefix (Mr., Ms., Dr.) |

#### Contact
| Path | Produces |
|------|----------|
| `internet.email` | Email address |
| `internet.url` | Website URL |
| `phone.number` | Phone number |

#### Location
| Path | Produces |
|------|----------|
| `location.streetAddress` | Street address with number |
| `location.secondaryAddress` | Unit / suite / apartment |
| `location.city` | City name |
| `location.state` | State or province |
| `location.zipCode` | ZIP or postal code |
| `location.latitude` | Latitude (decimal degrees) |
| `location.longitude` | Longitude (decimal degrees) |

#### Company
| Path | Produces |
|------|----------|
| `company.name` | Company / business name |
| `company.catchPhrase` | Slogan or tagline |

#### Date/Time
| Path | Produces |
|------|----------|
| `date.past` | Date in the past |
| `date.future` | Date in the future |
| `date.recent` | Recent date |

#### Identifiers
| Path | Produces |
|------|----------|
| `string.uuid` | UUID v4 |
| `string.numeric` | Numeric string |
| `string.alphanumeric` | Alphanumeric string |

#### Text
| Path | Produces |
|------|----------|
| `lorem.sentence` | Single sentence |
| `lorem.paragraph` | Full paragraph |
| `lorem.words` | Space-separated words |

#### Number
| Path | Produces |
|------|----------|
| `number.int` | Integer |
| `number.float` | Floating-point number |

### 10.5 Locale Handling

- **When omitted**, the generator defers to the tenant's locale at generation time — this is the default and preferred behavior for most properties.
- **When present**, forces a specific locale (e.g., `fr-CA` for French-Canadian names and addresses).
- **Use explicit locale** for properties where locale-specific formatting matters: street addresses, phone numbers, postal codes, city names.
- **Omit locale** for properties where any locale works: UUIDs, emails, URLs, numeric values, enum constants.
- The `locale` field is valid on any provider, though it is most commonly used with `faker`.

### 10.6 Examples

#### NewCustomer — faker + fixed providers

```yaml
# domains/customer/models/NewCustomer.yaml
type: object
required: [firstName, lastName]
properties:
  firstName:
    type: string
    maxLength: 100
    description: Customer's first name
    x-sample:
      provider: faker
      path: person.firstName
  lastName:
    type: string
    maxLength: 100
    description: Customer's last name
    x-sample:
      provider: faker
      path: person.lastName
  email:
    type: string
    format: email
    maxLength: 200
    description: Customer's email address
    x-sample:
      provider: faker
      path: internet.email
  phone:
    type: string
    maxLength: 20
    description: Customer's phone number
    x-sample:
      provider: faker
      path: phone.number
  # tenantId — foreign key, no x-sample (resolved from recipe step outputs)
  tier:
    $ref: './CustomerTier.yaml'
    x-sample:
      provider: fixed
      format: "standard"
```

#### NewOrder — all three providers

```yaml
# domains/order/models/NewOrder.yaml (excerpt)
type: object
required: [customerId, currency]
properties:
  currency:
    type: string
    x-sample:
      provider: fixed
      format: "USD"
  reference:
    type: string
    maxLength: 50
    x-sample:
      provider: template
      format: "ORD-{{string.numeric(6)}}"
  placedAt:
    type: string
    format: date-time
    x-sample:
      provider: faker
      path: date.recent
  notes:
    type: string
    x-sample:
      provider: faker
      path: lorem.sentence
  # customerId — foreign key, no x-sample
  # shippingAddress — $ref property, no x-sample here (Address schema has its own annotations)
```

#### Shared value object — Address (in common/common.yaml)

```yaml
Address:
  type: object
  required: [street, city, region, postalCode, country]
  properties:
    street:
      type: string
      x-sample:
        provider: faker
        path: location.streetAddress
    unit:
      type: string
      x-sample:
        provider: faker
        path: location.secondaryAddress
    city:
      type: string
      x-sample:
        provider: faker
        path: location.city
    region:
      type: string
      x-sample:
        provider: faker
        path: location.state
    postalCode:
      type: string
      x-sample:
        provider: faker
        path: location.zipCode
    country:
      type: string
      x-sample:
        provider: fixed
        format: "US"
    # coordinates — $ref property, no x-sample (GeoCoordinates has its own annotations)
```

**See also**: `Vendor_Extensions.md §6.3` (extension contract and rationale), `Arazzo_Handbook.md §7.7` (recipe data source), `schemas/arazzo-extensions/x-sample.schema.json`

---

## 10.5) Vendor extension: `x-test-seed-value`

`x-test-seed-value` opts a specific **non-`*Id`, non-enum string path parameter** into a deterministic, seed-aligned literal in the generator's happy-path functional test. Without it, the generator substitutes `Guid.NewGuid()` for the path param, and any endpoint whose backend transforms the param before lookup (hashing, normalizing, slugifying) will 404 before reaching the resolution code path.

Introduced to fix happy-path tests 404'ing on non-`*Id` string path params whose backend transforms the value before lookup (hash, slugify, normalize). See `provenance.md` for the reference generator's PR history.

### When to add `x-test-seed-value`

Add the extension to a path parameter ONLY if ALL of the following hold:

1. `in: path` and `required: true`
2. `schema.type: string` (or a `$ref` to a string schema)
3. The parameter name does **not** end in `Id`
4. The schema is **not** an enum (no `enum:` field, no `$ref` to an enum schema)
5. The backend does **not** look up by direct equality on a spec-declared property — it transforms the value first (hash, lowercase, slug, etc.)

Typical names: `token`, `code`, `slug`, `inviteCode`, `shareKey`, `magicLink`, `signupCode`, `username` (when hashed or case-normalized).

### When NOT to add it

- `*Id` path params — already resolve via `TestSeed.<EntityName>Id`
- Enum-typed path params — already resolve via enum-literal substitution
- Path params that map one-to-one to a directly-stored, case-sensitive spec property — use the entity's existing `x-sample` instead
- Endpoints with no happy-path test (e.g., always-404 health probes)

### Authoring shape

```yaml
- name: token
  in: path
  required: true
  schema:
    type: string
  description: |
    Invitation token from the magic-link email.
    Backend looks up by hash (column `Invitation.tokenHash`);
    the consumer test fixture must seed `tokenHash` with the backend's
    hash of `x-test-seed-value` for the happy-path test to resolve.
  x-test-seed-value: "test-invitation-token-fixed"
```

### Literal shape convention

`test-<entity>-<param>-fixed` (or `-fixture-<padding>` when length matters — see constraint rule below) — lowercase, hyphen-separated, includes the entity and param name, suffixed with `-fixed` or `-fixture-...` to signal "deterministic test value, not a real production token." Commit to ONE literal per `(entity, param)` tuple so the consumer fixture can mirror it exactly. Embedded quotes are auto-escaped by the generator; an empty string falls back to the legacy `Guid.NewGuid()` behavior.

### Literal MUST satisfy the param's own schema constraints

The literal flows through the HTTP request and is validated by ASP.NET model binding **before** the handler runs. If the literal violates the param's `minLength`, `maxLength`, or `pattern`, the request 400s and the seeded entity is never queried.

**Always cross-check the chosen literal against the path-param schema.** Example: if `Invitation.token` declares `minLength: 32`, `"test-invitation-token-fixed"` (27 chars) fails model validation; a working literal is `"test-invitation-token-fixture-aaaaa"` (35 chars). Pad with repeated letters or a meaningful suffix if needed.

### Mandatory inline lookup-column note

Whenever you add `x-test-seed-value`, document on the same parameter what transformation the backend applies (hash algorithm if known, or just "hash"; lowercase; slug; etc.) and the storage column name. The consumer test fixture relies on this note to wire up the seeded entity so the test actually resolves rather than 404-ing.

### Paired Backend work

Adding `x-test-seed-value` to a spec is necessary but not sufficient. The consumer (backend repo) must seed an entity instance whose lookup column is set to the backend's transformation of the same literal. Open a paired tracking task on the backend repo whenever you add the extension — without the fixture, the generated test compiles but still 404s.

### Generator behavior summary

- Happy-path functional test: emits `var <param> = "<literal>";` instead of `var <param> = Guid.NewGuid();`
- Negative tests (401/Forbidden): keep `Guid.NewGuid()` — those don't need to resolve to seeded data
- Generated tests remain compile-clean whether the extension is present or absent

**See also**: `Vendor_Extensions.md §6.4` (extension contract), `provenance.md` (reference generator PR history)

---

## 10.6) Vendor extension: `x-membership-gated`

`x-membership-gated: true` narrows the generator's happy-path test theory by stripping the highest-privilege role (typically `Admin`) from the `[InlineData]` rows on endpoints whose handler runs a runtime **membership lookup** (channel member, group participant, thread participant, project collaborator, etc.) *after* the role gate. Without it, the privileged role passes `[RoleRequired]` in production but 403s in tests, because the seed fixture has no membership row for the global principal.

Introduced to fix happy-path tests that 403 when the test exercises a privileged role lacking a per-scope membership row in the seed fixture, even though `[RoleRequired]` would let it through in production. See `provenance.md`.

### When to add `x-membership-gated: true`

The handler dereferences a membership repository — `channelRepository.IsActiveMemberAsync`, `groupRepository.HasParticipantAsync`, `projectRepository.IsCollaboratorAsync`, or similar — and returns 403 when missing, *after* `[RoleRequired]` has passed.

Typical route shapes:
- `/channels/{channelId}/...`
- `/messages/{messageId}/...` (handler resolves message → channel → membership)
- `/threads/{threadId}/...`
- `/groups/{groupId}/participants/...`
- `/projects/{projectId}/collaborators/...`

Any operation where the handler asks **"is the caller a member of this thing?"** before doing the work.

### When NOT to add it

- The role gate alone decides — no membership check in the handler.
- Multiple non-privileged roles also lack the membership row in the seed fixture — use `x-self-scoped` to whitelist seeded roles instead of blacklisting the privileged role.
- The principal is identity-resolved (per-user lookup) rather than membership-table-driven — that's `x-self-scoped` (404 failure mode), not `x-membership-gated` (403). The one 403 case that does belong to `x-self-scoped` is a create filling a property from `x-populate-from: caller.<name>` (`Vendor_Extensions.md` §1.11).
- The privileged role isn't in `x-roles` to begin with — nothing to strip.

### Authoring shape

```yaml
post:
  operationId: sendMessage
  x-roles: [Admin, Manager, Member]
  # Handler verifies caller is an active ChannelMember of {channelId} after the role
  # gate; Admin has no ChannelMember row in the seed fixture, so the test theory
  # strips Admin to avoid a 403 in the happy-path test.
  x-membership-gated: true
  x-scopes: [messaging.Message.write]
```

The accompanying YAML comment is **mandatory** — it documents what the handler dereferences so a reviewer can verify the opt-in is warranted.

### Properties of the extension

- **Test-emission-only.** `x-roles` stays complete (the privileged role remains in the production auth list). The generated `[RoleRequired]` attribute is unchanged. Only the `[InlineData]` rows of the happy-path test theory are narrowed.
- **No paired Backend work.** The seed fixture already populates membership rows for the non-privileged roles; the bug is purely the privileged role's absence.
- **Boolean only.** Setting `x-membership-gated: false` is equivalent to omitting the extension. There's no "off" semantic to express.

**See also**: `Vendor_Extensions.md §6.5` (extension contract), `provenance.md` (reference generator PR history)

---

## 10.7) Vendor extension: `x-self-scoped`

`x-self-scoped: <role>` (or list of roles) narrows the generator's happy-path test theory to roles for which the seed fixture pre-populates a per-principal runtime row (typically the project's "end user" role row — `Customer`, `Member`, `Profile`, etc.; role names are project-specific). Without it, the test theory exercises roles that 404 because the handler calls `userRepository.FindByIdpUserId(...).Then(<RuntimeRow>).FirstOrDefault()` and the seeded user for those roles has no runtime row.

Introduced to fix happy-path tests 404'ing on `/me/*`-style endpoints when the exercised role has no per-principal runtime row in the seed fixture. See `provenance.md`.

### When to add `x-self-scoped`

The handler resolves the caller to a per-principal row (a `Customer`, `Profile`, `Member`, etc.) and throws `NotFoundException` when the principal has none. The canonical shape is `/me/*` endpoints, but the pattern can show up anywhere — "do something on behalf of the caller's `<entity>`."

Typical examples (replace role names with the project's actual seeded role):
- `/me/orders/*` → `x-self-scoped: Customer` (if Customer owns the order list)
- `/me/preferences/*` → `x-self-scoped: Customer` (if backed by a Customer-side preferences table)
- `/me/profile/*` → `x-self-scoped: Customer` (if Customer owns the profile)

The role values are project-specific — pick whichever role(s) the seed fixture pre-populates the runtime row for.

### When NOT to add it

- Endpoint is `/me/<global>` and any authenticated user works (e.g. `/me/logout`). The existing path-based privileged-role strip (automatic for `/me/*` in the reference generator; see `provenance.md`) is sufficient.
- Endpoint is membership-gated rather than identity-resolved — use `x-membership-gated`.
- All roles in `x-roles` have the runtime row seeded — no narrowing needed.
- `x-roles` already lists only the self-scoped role (e.g. `[Customer]`) — nothing to narrow.

### Authoring shape — single seeded role

```yaml
post:
  operationId: cancelMyOrder
  x-roles: [Admin, Manager, Customer]
  # Handler resolves the caller to their Customer row via auth provider's user id
  # and 404s if no row exists; only the Customer-role principal in the seed fixture
  # has a Customer row, so the test theory narrows to Customer.
  x-self-scoped: Customer
  x-scopes: [order.Order.write]
```

### Authoring shape — multiple seeded roles

```yaml
x-self-scoped: [Customer, GuestCustomer]
```

The intersection of `x-roles` and `x-self-scoped` wins. Roles named in `x-self-scoped` but missing from `x-roles` are silently dropped (typo guard). Matching is case-insensitive (`customer` matches `Customer`).

The accompanying YAML comment is **mandatory** — it documents what the handler resolves so a reviewer can verify the opt-in is warranted.

### Properties of the extension

- **Test-emission-only.** `x-roles` stays complete. The generated `[RoleRequired]` attribute is unchanged. Only the `[InlineData]` rows of the happy-path test theory are narrowed.
- **No paired Backend work.** The seed fixture already populates the runtime row for the named role(s); the bug was the test theory exercising other roles that don't get the row.

### Combining with `x-membership-gated`

The two extensions are orthogonal and compose. Apply both when both conditions hold — e.g. a `/me/channels/{channelId}/markRead` op that resolves the caller to a `Customer` AND verifies channel membership:

```yaml
post:
  operationId: markMyChannelRead
  x-roles: [Admin, Manager, Customer]
  x-self-scoped: Customer          # caller must have a Customer row
  x-membership-gated: true         # ...and be a ChannelMember
```

Narrowing applies sequentially: `x-membership-gated` strips the privileged role → `x-self-scoped` keeps only Customer from the rest. Result: theory exercises only Customer.

**See also**: `Vendor_Extensions.md §6.6` (extension contract), `provenance.md` (reference generator PR history)

---

## 10.8) Vendor extension: `x-test-seed`

`x-test-seed` overrides the C# expression used to resolve a **primary-key path parameter** in the generator's happy-path functional test, replacing the default `TestSeed.<Entity>Id` substitution with a consumer-provided seed-helper expression. Add it when several happy-path tests on the same primary-key path parameter have **mutually-exclusive preconditions** on entity fields — one needs `Status=Placed`, another needs `Status=Submitted`, another needs `Status=Cancelled`, etc. The shared `TestSeed.<Entity>` row cannot satisfy multiple incompatible preconditions at once, so the tests beyond the first fail at runtime without an override.

Introduced to support lifecycle-action endpoints on a domain aggregate with state-machine semantics (e.g., `/me/orders/{orderId}/{action}` for submit/cancel/fulfill), where multiple happy-path tests on the same `*Id` path param need mutually-exclusive entity-state preconditions that a single shared seed row cannot satisfy. See `provenance.md`.

### When to add `x-test-seed`

Add the extension on an operation ONLY if ALL of the following hold:

1. The path parameter is a primary key (`*Id`). For non-`*Id` opaque transformed-lookup keys (tokens, slugs, codes), use `x-test-seed-value` (§10.5) instead.
2. The operation has a happy-path test (i.e. at least one role in `x-roles` succeeds in the `AsAllowedRole_ShouldReturn200` theory after any `x-membership-gated` / `x-self-scoped` narrowing).
3. The happy path requires specific entity-field values to pass — not just "row exists."
4. Another operation on the same `*Id` path param requires a **different, mutually-exclusive** set of preconditions, so a single shared seed row cannot serve all of them.

Typical shape: multiple lifecycle actions on the same resource — `/orders/{orderId}/submit`, `/cancel`, `/fulfill`, `/refund` — where each action's handler asserts on `Status` or similar before doing the work.

### When NOT to add it

- A single happy-path test on the path param — `TestSeed.<Entity>Id` is sufficient.
- The action only requires the row to exist (any state works) — no override needed.
- The path param is not a primary key — use `x-test-seed-value` for transformed-lookup keys.
- The path param is an enum — already resolved via enum-literal substitution.

### Authoring shape

```yaml
post:
  operationId: submitMyOrder
  summary: Submit Placed Order
  x-test-seed:
    orderId: SeedOrderForSubmit()
  x-roles: [Admin, Manager, Customer]
  x-self-scoped: Customer
  x-scopes: [order.Order.write]
```

- The key (`orderId`) MUST match an actual path-parameter name declared on the operation. Misspelled keys produce an undefined-variable compile error in the generated test.
- The value (`SeedOrderForSubmit()`) is emitted **verbatim** into the generated test body. It MUST be a syntactically valid C# expression returning the path param's runtime type (typically `Guid`). Convention is a `()`-suffixed helper method call, but any valid expression is accepted.

### Scope of the override

`x-test-seed` applies ONLY to the `AsAllowedRole_ShouldReturn200` happy-path theory. The negative theories on the same operation continue to emit `TestSeed.<Entity>Id`:

- `AsAnonymous_ShouldReturn401` — auth gate fires before the row is loaded; precondition state is irrelevant.
- `WithForbiddenRole_*_ShouldReturn403` — role gate fires before the row is loaded; precondition state is irrelevant.

The shared `TestSeed.<Entity>` row therefore remains the generic reference for negative tests, GET/list reads, and any other endpoint that doesn't need a tailored row.

### Helper-name convention

`Seed<Entity>For<Action>()` — e.g. `SeedOrderForSubmit`, `SeedOrderForCancel`, `SeedOrderForFulfill`, `SeedOrderForRefund`. Commit to one helper per `(entity, action)` tuple so the consumer fixture can mirror the names exactly.

### Consumer contract

The consumer (backend test fixture) MUST provide the helper. It is typically a `protected` method on `ApiTestBase` (or whichever base class exposes seeding utilities) that:

1. **Inserts a fresh row** with the action's required preconditions.
2. **Returns the new row's primary key** so the generated test can use it as the path-param value.
3. **Does NOT mutate the shared `TestSeed.<Entity>` row** — that row stays the generic reference for everything else.

If the helper does not yet exist, the generated test fails to compile (the C# expression refers to an undefined symbol). This is intentional and explicit — the spec is declaring the contract; the consumer fulfills it.

Example helper:

```csharp
protected Guid SeedOrderForSubmit() => SeedOrder(o =>
{
    o.Status = OrderStatus.Placed;
});
```

### Distinction from `x-test-seed-value` (§10.5)

Both extensions belong to the test-seed family but address different problems:

- **`x-test-seed-value`** sits on a **path parameter** (non-`*Id` string — token, slug, code). It overrides the URL literal substituted into the request. The consumer seeds the entity's lookup column with the backend's transformation of the literal. Failure mode without it: 404 on lookup.
- **`x-test-seed`** (this extension) sits on the **operation** and maps primary-key (`*Id`) path params to C# seed-helper expressions. The consumer provides a helper that inserts a precondition-shaped row. Failure mode without it: the handler's precondition assertion fails at runtime.

The two extensions are independent and may coexist on a single operation if it has both a transformed-lookup key AND a primary key with action-specific preconditions.

### Generator behavior summary

- `AsAllowedRole_ShouldReturn200` test → emits `var <param> = <expression>;` instead of `var <param> = TestSeed.<Entity>Id;`
- `AsAnonymous_*` and `WithForbiddenRole_*` tests → keep `TestSeed.<Entity>Id`
- Generated tests remain compile-clean whether the extension is present or absent — but if present, the consumer helper must exist for the test to compile.

**See also**: `Vendor_Extensions.md §6.7` (extension contract), `provenance.md` (reference generator PR history)

---

## 11) Error model

All error responses use a consistent structure: the HTTP status in `code`, the failed rule's machine-readable name in `reason`, and a human-readable `message`.

### Error Response Structure

```yaml
ErrorResponse:
  type: object
  required: [errors]
  properties:
    errors:
      type: array
      items:
        $ref: '#/components/schemas/Error'

Error:
  type: object
  required: [code, message]
  properties:
    id:
      type: string
      description: Unique identifier for this error instance (for support correlation). Opaque.
    type:
      allOf:
        - $ref: '#/components/schemas/ErrorType'
      description: Broad category of the failure
    code:
      type: integer
      description: HTTP status of the response carrying this error
      example: 400
    reason:
      type: string
      maxLength: 64
      pattern: '^[a-z][a-z0-9_]*$'
      description: Stable snake_case name of the rule that failed. Absent when the error has no rule-level identity.
      example: invalid_page_size
    message:
      type: string
      description: Human-readable error message (localized via Accept-Language)
      example: pageSize exceeds maximum of 250
    field:
      type: string
      description: Field name that caused the error (for validation errors)
      example: pageSize
    retryable:
      type: boolean
      description: Whether this error can be retried
      example: true
    retryAfter:
      type: integer
      description: Seconds to wait before retrying (if retryable)
      example: 60
    details:
      type: object
      description: Additional context-specific error details
    requestId:
      type: string
      description: Request ID for correlation
    timestamp:
      type: string
      format: date-time
      description: When the error occurred

ErrorType:
  type: string
  x-extensible: true
  enum: [validationError, invalidToken, insufficientPrivileges, resourceNotFound,
         resourceConflict, preconditionFailed, businessRuleViolation, internalError]
```

The three identifying fields answer different questions:

| Field | Answers | Example | Clients use it to |
|---|---|---|---|
| `code` | Which HTTP status? | `409` | nothing the status line doesn't already say; it is in the body so each entry of `errors[]` is self-describing |
| `type` | What kind of failure? | `resourceConflict` | route the error to a generic handler (retry, re-authenticate, show a form error) |
| `reason` | Which rule failed? | `template_in_use` | handle one specific rule. **Branch on `reason`, never on `message`**, which is human text and may change |

`reason` is optional: a plain schema violation has no rule-level identity, and inventing one adds nothing. Where a handler refuses a request because of a named business rule, it sets `reason`, and the operation's response `description` lists the values it can take (section 2.1).

**Automated-decision notices (optional).** Some jurisdictions require telling a person when a refusal was made by automated rules alone, without human review: Quebec's Law 25 (s. 12.1), and GDPR art. 22 is the nearest analogue. The kit's default `Error` carries no such field, because the duty is jurisdictional. A project that has it adds an optional `automatedDecision` member to `Error`, a `$ref` to a value object of its own (for example `summary`, `mainFactors`, `reviewAvailable`). It does not go in `details`, which is untyped and which clients cannot rely on. The generated reason constructors accept it (below).

**Why `code` is the HTTP status.** The generated C# `domainExceptions` set `Error.Code` from the exception's status, and Google's JSON error mapping (AIP-193) uses the same split: an integer `code` for the status, a separate `reason` for the machine-readable cause. An earlier kit `Error` put the rule name in a string `code` and the status in `status`. It never compiled with `domainExceptions` (`compatibility.md` §54, which has the migration).

**`type` and `ErrorType` are required by `domainExceptions`.** The generator refuses to generate that artifact (`ARTIFACT_SCHEMA_DEPENDENCY`, ERROR) unless `Error.type` is typed by an `ErrorType` enum with at least the eight values above. From generator `0.27.0` the same finding also covers `id`, `code` and `message`, which the generated exceptions set, and any other member `Error` lists under `required`: a spec whose `Error` lacked one used to generate a Domain project that did not compile. The kit's `Error` above declares all of them. Add values as you need them (`rateLimitExceeded`; `unmaskForbidden` for a denied `?unmask=`, see `Vendor_Extensions.md` §1.5, `x-unmask`); `x-extensible: true` lets a client built before a new value ships still decode the body and fall back to the status.

**Setting `reason` from generated C#.** From generator `0.18.0`, when `Error` declares `reason` (the kit's does), `BadRequestException`, `ForbiddenException`, `NotFoundException`, `ConflictException`, `PreconditionFailedException` and `UnprocessableEntityException` each take `(string reason, string message)`. The constructor sets `Code` to the exception's HTTP status, `Type` to its `ErrorType` and `Reason` to the rule name:

```csharp
throw new ConflictException("template_in_use", "The template is used by an open order.");
```

The `type` each one sets is fixed: `validationError`, `insufficientPrivileges`, `resourceNotFound`, `resourceConflict`, `preconditionFailed` and `businessRuleViolation`, in that order. A 409 whose `type` should be `businessRuleViolation` therefore still builds its `Error` and uses the `(Error error)` constructor.

If `Error` also declares an `automatedDecision` property naming a schema, the constructor takes an optional `automatedDecision` of that type as a third argument. `InternalException` and `UnauthorizedException` get no reason constructor. Through `0.17.0` the exceptions took only an `int errorCode` or a message, so a project built the `Error` itself and passed it to the `(Error error)` constructor. That still works.

**A domain exception is never wrapped, from `0.25.0` (C#).** Every generated service method and application-service gate lets all ten classes `domainExceptions` emits through unchanged, and wraps only anything else in `InternalException`. A group that writes its own exception classes instead of registering `domainExceptions` must declare all ten.

**`id` follows the schema from `0.18.0`.** The exceptions set `Error.Id` to `Guid.NewGuid().ToString()` for the kit's plain-string `id`, and to `Guid.NewGuid()` for a `format: uuid` one. Through `0.17.0` it was `<entry assembly>-<UTC ticks>`, which two errors raised in the same tick shared. Treat `id` as opaque: it identifies one error occurrence in logs and support requests, and its format is not a contract.

### The error body is the one the operation declares (generator `0.31.0`, C#)

The generated C# API answers `400`, `401`, `403`, `404`, `409`, `412`, `422` and `500` with the schema the operation declares for that status. Through `0.30.0` it answered a list of `Error` whatever the spec said. So the response components are now a contract the server keeps, and **the shape on the wire changes at the regen** wherever a spec declares anything but a list:

| The operation declares | The body is |
|---|---|
| `Error` (the kit's `401`, `403`, `404`, `409`) | the first error, alone |
| an array of `Error` (the kit's `400`) | every error |
| an envelope, such as the `412` body in section 2 | the envelope, its recognised members filled |
| nothing for that status | the list of errors |

**Members the server can fill in an envelope:** one member typed `Error` or an array of `Error`, whatever its name; `currentVersion`, a string; and `currentResource`, an object or an open map. On a `412` the server fills the current resource with its GET model, protected fields masked, and sends the current `ETag`. A **required** member it cannot fill is `ERROR_RESPONSE_MEMBER_UNFILLED` (WARNING): make it optional or use one of those shapes.

Measured on `hello-orders` at `0.31.0`: a stale `If-Match` answers `412` with an `ETag` and `{ "errors": […], "currentResource": {…} }`, and an unknown id answers `404` with a single `Error` object.

- **An exception nobody maps** answers `500` with one generic error and no exception text.
- **A lost race in hand-written code** answers `412` when the request's `If-Match` named a tag, and `409` when it was `*` or absent. Before, it was a `500`.
- **A duplicate child saved through its parent** answers `409` instead of `500` when it breaks the child's `uniqueBy` (`clabonte/generator#3907`).
- **For a status, header or exception of your own**, such as a `429` with `Retry-After`, register an `IExceptionResponseMapper`.

This works only while no host exception filter answers first. A C# host that has its own must follow [`csharp-component-guide.md`](../docs/csharp-component-guide.md) §9.8.

### Error Types and Common Reasons

| HTTP status | `type` | Retryable | Common `reason` values |
|---|---|---|---|
| 400 | `validationError` | No | `invalid_request`, `invalid_field`, `missing_required_field`, `invalid_page_size`, `invalid_filter`, `invalid_sort` |
| 401 | `invalidToken` | Only `authentication_expired`, after a token refresh | `authentication_required`, `authentication_expired`, `invalid_token` |
| 403 | `insufficientPrivileges` | No | `forbidden`, `tenant_mismatch` |
| 404 | `resourceNotFound` | No | `not_found` |
| 409 | `resourceConflict`, `businessRuleViolation` | No | `delete_not_allowed`, and each operation's own rules (`template_in_use`) |
| 410 | `resourceNotFound` | No | `resource_expired` |
| 412 | `preconditionFailed` | Yes | `precondition_failed` |
| 429 | `rateLimitExceeded` (add it to `ErrorType`) | Yes | `rate_limit_exceeded` |
| 500 | `internalError` | Yes | `internal_error`, `timeout` |
| 503 | `internalError` | Yes | `service_unavailable` |

A `reason` that only restates the status (`not_found` on a 404) is optional; set one when a client could act on it differently from the status alone.

### Example Error Responses

**Validation Error:**
```json
{
  "errors": [{
    "id": "Orders.Api-638962560000000000",
    "type": "validationError",
    "code": 400,
    "reason": "invalid_page_size",
    "message": "pageSize exceeds maximum of 250",
    "field": "pageSize",
    "retryable": false,
    "details": {
      "maxAllowed": 250,
      "providedValue": 500
    },
    "requestId": "req_abc123",
    "timestamp": "2024-01-15T10:30:00Z"
  }]
}
```

**Conflict with Recovery Info:**
```json
{
  "errors": [{
    "type": "preconditionFailed",
    "code": 412,
    "reason": "precondition_failed",
    "message": "Resource was modified by another request",
    "retryable": true,
    "retryAfter": 0,
    "details": {
      "currentETag": "new-etag-value"
    }
  }],
  "currentResource": { /* current state for merge */ }
}
```

**Rate Limit:**
```json
{
  "errors": [{
    "type": "rateLimitExceeded",
    "code": 429,
    "reason": "rate_limit_exceeded",
    "message": "Rate limit exceeded. Try again in 60 seconds.",
    "retryable": true,
    "retryAfter": 60,
    "details": {
      "limit": 100,
      "remaining": 0,
      "resetAt": "2024-01-15T10:31:00Z"
    }
  }]
}
```

### AI Agent Error Handling

**For non-retryable errors:**
- Log error details
- Return error to caller or escalate
- Do not retry automatically

**For retryable errors:**
1. Check `retryAfter` field
2. Wait specified duration (or use exponential backoff)
3. Retry with same or updated request
4. Limit retry attempts (max 3 recommended)
5. Log retry attempts for monitoring

**Exponential Backoff Pattern:**
```javascript
async function retryWithBackoff(operation, maxRetries = 3) {
  for (let attempt = 0; attempt < maxRetries; attempt++) {
    try {
      return await operation();
    } catch (error) {
      if (!error.retryable || attempt === maxRetries - 1) {
        throw error;
      }

      const delay = error.retryAfter
        ? error.retryAfter * 1000
        : Math.min(1000 * Math.pow(2, attempt), 30000);

      await sleep(delay);
    }
  }
}
```

### Localization

- Error `message` is localized based on `Accept-Language` header
- Error `reason` and `type` are always in English (machine-readable)
- Default language: English (en)
- Supported languages: project-defined (declare in the project's overlay)

---

## 12) Do / Don't (assistant)

**Do**
- Use exact schema names/suffixes: `{Resource}`, `Basic{Resource}`, `New{Resource}`, `Update{Resource}`, `{Resource}List`, `{Resource}SearchRequest`.
- Keep `Basic{Resource}` as subset of `{Resource}` (no invented fields).
- Keep enums as separate schemas; camelCase values.
- Always include the `x-entity` vendor extension on main resources.
- When generating endpoints, always fully define path variables within the path.
- When generating endpoints, always include all error responses applicable to the endpoint.
- When generating endpoints, always include the `x-roles` vendor extension on secured endpoints.
- Always confirm the appropriate roles to include for secured endpoints.
- When generating endpoints, always include the `x-scopes` vendor extension on secured endpoints.
- When generating endpoints, **cross-check with `samples/endpoint-samples.yaml`** and follow its patterns (verbs, responses, parameters).
- Always define the summary for each endpoint based on the operationId, following this example: operationId `listCustomers` → summary `List Customers`.
- Always include one and only one tag for each endpoint.
- Always include a meaningful description of each endpoint, including relevant business rules and exceptions.
- **Always run the project's validation script after making changes** to ensure compliance with all validation rules.
- **DDD Architecture**: Ensure every entity is either an aggregate root (`type: aggregate`) or belongs to an aggregate (`type: entity` + `belongsTo`).
- **Query Parameters**: All fields usable in OData `filter` expressions MUST be declared in `filterableProperties`. All fields used in free-text `search` MUST be declared in `searchableProperties`.
- **BilingualText**: Reference subfields in `searchableProperties` (e.g., `title.en`, `title.fr`).
- **Parameter Naming**: Use `search` (not `q`) for free-text search, `filter` for OData filtering, `sort` (not `sortBy` or `sortOrder`) for sorting.
- **Relationship classification**: Classify every `format: uuid` FK-shaped property exactly once — `belongsTo` for composition, `x-references: <Entity>` for a non-owning association, `x-references: { entity: <Entity>, resolve: remote }` for a reference into another pillar with no replica (`Vendor_Extensions.md` §14.11), `x-references: none` (with a justifying description) for a uuid that is not a foreign key. Inference was retired; an unmarked property is an omission, not a default. See §9.5.
- **Legacy FK names**: When an owning FK cannot be named `{Entity}Id`, bind it with `x-fk-for: <Entity>` alongside the declared `belongsTo`, so composition survives the naming exception.
- **Projections**: Mark read-only embeds — `x-expand-of: <twin>` for a scalar projection, `x-projection: true` for a non-owned collection. An unmarked projection embed is persisted as owned state.
- **PATCH collections are complete sets**: a collection property present in an `Update{Resource}` body replaces the stored set — value-object arrays wholesale, child-entity arrays by identity reconcile (known `id` updates in place, no `id` creates, unknown `id` is `404`, omitted children are permanently deleted). Give `Update{Child}` an optional `id`, and say in the property description that omitted children are not recoverable. See §1.5.1.

**Don't**
- Don't inline enums, including one wrapped in a one-item `allOf` beside a `description`. Generator `0.16.0` reports that form as `INLINE_ENUM_SCHEMA`; through `0.15.0` it passed `validate` and failed `generate`. The kit's `specfuse-no-inline-enums` catches both.
- Don't embed subresources unless explicitly asked.
- Don't place `x-entity` on derivatives or simple types.
- Don't use anonymous objects within a resource.
- Don't define path variables as global components.
- **Don't create orphaned entities**: Every entity must be classified as either aggregate root or belong to an aggregate.
- **Don't classify an orphan-allowing entity as `type: entity`**: if `belongsTo` admits a fully-null parent FK state (absent, or pure `optional.*` / `zeroOrMore` with no `allOf`), `type` MUST be `aggregate`. Child entities (`type: entity`) must always insert under their aggregate root. Triggers `ENTITY_MUST_BE_AGGREGATE_WHEN_ORPHAN_ALLOWED` (ERROR). See §9.4 → "Entity type by polymorphic shape".
- **Don't use `q` parameter**: Use `search` for free-text search functionality.
- **Don't use `sortBy` or `sortOrder`**: Use the standardized `sort` parameter that supports multiple fields and order.
- **Don't add filterable fields without updating `filterableProperties`**: All fields usable in `filter` expressions must be declared.
- **Don't forget `searchableProperties` for text search**: All fields included in `search` must be declared.
- **Don't declare both `x-references: <T>` and `belongsTo: <T>`**: composition and association are mutually exclusive per target. There is no precedence rule and no "marker degrades to a hint" fallback. See §9.5.
- **Don't put `x-references` and `x-fk-for` on the same property**: they declare opposite ownership.
- **Don't use `x-fk-for` without a matching `belongsTo`**: it binds an existing declaration, it cannot create one.
- **Don't nest a route under a parent the child only references**: `POST`/`GET /{parents}/{parentId}/{children}` requires the child to `belongsTo <Parent>`. For an association, use a flat route with a filter.
- **Don't mark a projection `required`**: the server may decline to populate it.
- **Don't put projection markers on `New*`/`Update*` derivatives**: a client cannot write a projection.
- **Don't use deletion markers** (`_delete: true` and friends) to remove children in a PATCH: omission from the array is the removal signal. See §1.5.1.
- **Don't document a child collection as upsert-only or absent-means-untouched**: it contradicts the complete-set contract, and prose that disagrees with the server is worse than no prose.
- **Don't omit `id` from an `Update{Child}` used inside a parent collection**: without it the server cannot tell an update from a create, and delete-then-add is forbidden because it recreates rows with new PKs, breaking `x-references` FKs, audit trails, and concurrency tokens.

---

## 13) Example specification

For clarity and consistency, an example OpenAPI file is provided:

- `samples/endpoint-samples.yaml`

This file shows canonical implementations for all HTTP verbs (list, get one, create, search, replace, update, delete) with:

- Correct model usage (`New{Resource}`, `Update{Resource}`, `Basic{Resource}`, `{Resource}List`, `{Resource}SearchRequest`)
- Predefined error responses (400, 401, 403, 404)
- PUT/PATCH → 200 OK with `{Resource}` + Location
- DELETE → 204 No Content

When in doubt, use this file as the **authoritative template** for new resources and endpoints.

---

## 14) Authorization metadata

Every **secured** operation **must** declare:
- `x-roles`: array of allowed role names, each registered in `info.x-roles`.
- `x-scopes`: array of OAuth scopes matching `<domain>[.<Entity>].<operation>` (e.g. `customer.Customer.read`, `order.read`). See `Vendor_Extensions.md` §3.2.

The role set is project-defined; declare it in `info.x-roles` (see `Vendor_Extensions.md` §3.1). A schema enum named `Role` is not the registry — nothing validates `x-roles` against it.

**Default policy templates (may be narrowed per endpoint):**
- **Read ops** (GET list/search/get):
  - `x-roles`: privileged + manager-tier roles
  - `x-scopes`: `[<domain>.<Entity>.read]` (e.g. `customer.Customer.read`; drop the entity segment when the operation spans the domain)
- **Write ops** (POST/PUT/PATCH/DELETE):
  - `x-roles`: privileged + administrative roles
  - `x-scopes`: `[<domain>.<Entity>.write]`, or `[<domain>.<Entity>.delete]` for a DELETE — `delete` is a distinct action, not a subset of `write`

**Roles can declare their grants.** From generator `0.14.0`, `info.x-roles` may be a mapping of role name to `{ grants, implicit, superuser, delegable, description }` instead of a list of names (`Vendor_Extensions.md` §3.1). With grants declared, the templates above stop being a convention to remember: the generator checks each operation's `x-roles` against the roles whose grants cover its `x-scopes`, and the `authorizationMatrix` artifact shows where the two differ (`Project_File.md` §11.5). A list stays valid; it declares no grants, so there is nothing to compare.

**What is enforced, at generator `0.14.0`:**

- **`x-roles`** — membership in `info.x-roles` (`OPERATION_UNKNOWN_ROLE`, ERROR) in either shape; and, under the default `authorization.mode: roles`, the generated C# controller gate (`[RoleRequired(…)]`).
- **`x-scopes`** — the kit's Spectral rules own the grammar (`error`). The generator checks shape and registry binding, and, against a mapping-form registry, role/scope coherence: WARNING by default, ERROR under `authorization.mode: scopes` (`Vendor_Extensions.md` §3.2).
- **`authorization.mode: scopes`** (`Project_File.md` §16) moves the generated controller gate from roles to scopes (`[ScopesRequired(…)]`), and `shadow` runs both while the role decision still governs. The generated runtime is the opt-in `authorizationRuntime` artifact.
- **`delegable`** is declared and published, not enforced (`Vendor_Extensions.md` §3.1).

What the generator does not emit — gateway policy, an identity provider's role assignment, the tenant-resource check behind the generated `ITenantResourceCheck` seam — remains the implementation's.

---

## 15) Value Objects and Storage Patterns

Specfuse APIs use **value objects** to represent complex data structures that are embedded within entities. Value objects are immutable, have no identity of their own, and are stored as part of their parent entity.

### 15.1 Value Object Definition

A **value object** is a schema that:
- Represents a concept with multiple related properties (e.g., `Address`, `Money`, `ValidityWindow`)
- Has no `id`, `createdAt`, or `updatedAt` fields
- Is always used as a property within an entity
- Does NOT have `x-entity` metadata (entities have `x-entity`, value objects do not)

### 15.2 Storage Patterns

Value objects are stored using different strategies based on their complexity and query requirements. The storage pattern is defined in the parent entity's `x-entity.valueObjects` section.

#### Available Storage Patterns:

- **`collection_json`**: Array of value objects stored as JSON
- **`single_json`**: Single value object stored as JSON
- **`flatten`**: Value object properties flattened into parent entity columns
- **`serialized`**: Value object serialized as string/blob
- **`separate_table`**: Value object stored in separate table (for complex cases)

### 15.3 Entity Metadata for Value Objects

Entities that contain value objects must declare them in their `x-entity` metadata:

```yaml
Order:
  type: object
  required: [id, customerId, status]
  x-entity:
    type: aggregate
    belongsTo: [Tenant, Customer]
    hasMany: [OrderLine]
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
  properties:
    tags:
      type: array
      items:
        $ref: '#/OrderTag'
    validityWindow:
      $ref: '#/ValidityWindow'
    shippingPreferences:  # nullable inferred from not being in 'required'
      $ref: '#/ShippingPreferences'
```

#### Value Object Metadata Properties:

- **`storage`** (required): Storage pattern to use
- **`queryable`** (optional): Array of value object fields that need query support
- **`indexHints`** (optional): Array of fields that should be indexed for performance
- **`propertyPrefix`** (optional): Prefix for flattened properties (only for `flatten` storage)
- **`serializer`** (optional): Serialization format (only for `serialized` storage)

### 15.4 Storage Pattern Guidelines

#### Use `collection_json` when:
- Value object appears as an array
- Individual items need to be queryable
- Structure is moderately complex

#### Use `single_json` when:
- Value object appears as single instance
- Rarely queried directly
- Structure is complex with nested objects/arrays

#### Use `flatten` when:
- Value object has 2-4 simple properties
- Properties are frequently queried
- Want optimal query performance

#### Use `serialized` when:
- Value object is opaque to the database
- No query requirements
- Maximum flexibility needed

### 15.5 Implementation Notes

- **Nullability**: Inferred from OpenAPI `required` arrays, not specified in `valueObjects`
- **Schema References**: Already captured in property definitions, not duplicated
- **Column Naming**: Implementation-specific, follows database naming conventions
- **Code Generation**: Templates use `valueObjects` metadata to generate appropriate storage code

---

## 16) AI Agent Integration Framework

Specfuse projects are designed to be **agentic AI ready**, enabling autonomous AI agents to safely and efficiently interact with the API. This section defines patterns and requirements that make the API predictable, safe, and optimized for AI workflows.

### Core Principles for AI Integration

1. **Predictability**: Consistent patterns across all endpoints
2. **Safety**: Validation without side effects (`validateOnly`)
3. **Resilience**: Idempotency and retry mechanisms
4. **Efficiency**: Batch operations and selective responses
5. **Observability**: Comprehensive audit trails and change tracking

---

### Phase 1: Core AI Foundations (Required)

These patterns are **mandatory** for all endpoints and enable basic AI agent functionality:

#### 1. validateOnly Parameter ✅
**Purpose**: Enables AI agents to test operations without side effects.

```yaml
parameters:
  - name: validateOnly
    in: query
    required: false
    schema:
      type: boolean
      default: false
    description: "Run full validation without committing side effects"
```

**Behavior**:
- When `true`: Perform complete validation but make no changes
- Response: Same status code (200/201/204) as normal operation
- Required on: All write operations (POST/PUT/PATCH/DELETE)

#### 2. Idempotency Keys ✅
**Purpose**: Prevents duplicate operations during retries.

```yaml
parameters:
  - name: Idempotency-Key
    in: header
    required: false
    schema:
      type: string
      format: uuid
    description: "Prevents duplicate operations; replay same result on retry"
```

**Behavior**:
- Server stores key + result for 24 hours
- Identical key returns cached result
- Required on: POST operations (recommended on PUT/PATCH)
- Generated C# server: honoured from generator `0.29.0` once the idempotency runtime is registered; see the note in §2 under "Idempotency-Key for POST"

#### 3. Change Descriptions
**Purpose**: Enables audit trails and explainable AI actions.

```yaml
parameters:
  - name: X-Change-Reason
    in: header
    required: false
    schema:
      type: string
      maxLength: 500
    description: "Human-readable reason for this change"
  - name: X-Agent-Id
    in: header
    required: false
    schema:
      type: string
    description: "Identifier of the AI agent making this change"
```

From generator `0.29.0` a write's `X-Agent-Id` and `X-Change-Reason` land on the outbox row of every event it raises and in the `ILogger` scope (`AgentId`, `ChangeReason`) of the controller, MCP tool and worker handler. They reach the event on the wire only when the message trait binds the `agentId` and `changeReason` roles (`AsyncAPI_Handbook.md` §2.1). Python reads them from the envelope but does not yet write or propagate them.

#### 4. Enhanced Conflict Detection
**Purpose**: Provides detailed conflict information for intelligent resolution.

```yaml
responses:
  '409':
    description: "Conflict - resource was modified by another process"
    content:
      application/json:
        schema:
          type: object
          properties:
            error: { $ref: '#/components/schemas/Error' }
            currentVersion:
              type: string
              description: "Current ETag of the resource"
            conflictingFields:
              type: array
              items: { type: string }
              description: "Fields that have conflicting changes"
            currentResource:
              description: "Current state of the resource"
              # Reference to the actual resource schema
```

---

### Phase 2: Advanced AI Operations (Recommended)

These patterns enable sophisticated AI agent workflows:

#### 5. Batch Operations
**Purpose**: Reduces API calls and ensures atomic operations.

```yaml
paths:
  /{resources}:batch:
    post:
      summary: "Batch operations on {resources}"
      requestBody:
        content:
          application/json:
            schema:
              type: object
              properties:
                operations:
                  type: array
                  items:
                    oneOf:
                      - type: object  # Create
                        properties:
                          op: { const: "create" }
                          data: { $ref: '#/components/schemas/New{Resource}' }
                      - type: object  # Update
                        properties:
                          op: { const: "update" }
                          id: { type: string }
                          data: { $ref: '#/components/schemas/Update{Resource}' }
                      - type: object  # Delete
                        properties:
                          op: { const: "delete" }
                          id: { type: string }
                validateOnly: { type: boolean, default: false }
      responses:
        '200':
          content:
            application/json:
              schema:
                type: object
                properties:
                  results:
                    type: array
                    items:
                      type: object
                      properties:
                        op: { type: string }
                        id: { type: string }
                        status: { enum: ["success", "error"] }
                        resource: { } # The resulting resource
                        error: { $ref: '#/components/schemas/Error' }
```

#### 6. Change Feeds
**Purpose**: Enables AI agents to stay synchronized with data changes.

```yaml
paths:
  /changes:
    get:
      summary: "Get chronological changes across all resources"
      parameters:
        - name: cursor
          in: query
          schema: { type: string }
          description: "Resume from this position in the change stream"
        - name: limit
          in: query
          schema: { type: integer, maximum: 1000, default: 100 }
        - name: resourceTypes
          in: query
          schema:
            type: array
            items: { type: string }
          description: "Filter by resource types: ['Customer', 'Order']"
        - name: since
          in: query
          schema: { type: string, format: date-time }
          description: "Only changes after this timestamp"
      responses:
        '200':
          content:
            application/json:
              schema:
                type: object
                properties:
                  cursor: { type: string }
                  hasMore: { type: boolean }
                  changes:
                    type: array
                    items:
                      type: object
                      properties:
                        id: { type: string }
                        resourceType: { type: string }
                        operation: { enum: ["created", "updated", "deleted"] }
                        timestamp: { type: string, format: date-time }
                        resourceId: { type: string }
                        agentId: { type: string }
                        changeReason: { type: string }
                        data: { } # The resource state after change
```

#### 7. Partial Response/Field Selection
**Purpose**: Optimizes bandwidth and processing for AI agents.

```yaml
parameters:
  - name: fields
    in: query
    schema: { type: string }
    description: "Comma-separated field list: id,name,status"
    example: "id,name,status,createdAt"
  - name: expand
    in: query
    schema: { type: string }
    description: "Expand related resources: tenant,customer"
    example: "tenant,customer.preferences"
```

---

### Phase 3: Enterprise AI Features (Future)

Advanced patterns for enterprise-scale AI integration:

#### 8. Webhooks — receivers only

**An inbound receiver can be declared from generator `0.31.0`.** Mark the operation `x-operation.webhook: true` and every generated client leaves it out, while the server still generates it (`Vendor_Extensions.md` §5.1). That is all the vocabulary there is: nothing declares the provider's signature or its event id, so verify both in hand-written code (`clabonte/generator#2169`). Outbound webhooks have no vocabulary at all (`clabonte/generator#2170`); do not model them in the spec.

#### 9. Transaction Support
**Purpose**: Multi-step operations with rollback capability.

```yaml
paths:
  /transactions:
    post:
      summary: "Begin a new transaction"
      responses:
        '201':
          content:
            application/json:
              schema:
                type: object
                properties:
                  transactionId: { type: string }
                  expiresAt: { type: string, format: date-time }

  /transactions/{transactionId}:commit:
    post:
      summary: "Commit all operations in the transaction"

  /transactions/{transactionId}:rollback:
    post:
      summary: "Rollback all operations in the transaction"
```

---

### AI Agent Workflow Examples

#### Example 1: Safe Customer Creation
```
1. POST /customers?validateOnly=true (test creation)
2. Review validation results
3. POST /customers (actual creation with Idempotency-Key)
4. Handle conflicts with 409 response details
```

#### Example 2: Bulk Order Updates
```
1. POST /orders:batch?validateOnly=true (test all changes)
2. Review batch validation results
3. POST /orders:batch (commit all changes atomically)
4. Monitor /changes for confirmation
```

#### Example 3: Conflict Resolution
```
1. PUT /customers/123 (fails with 409)
2. Analyze conflictingFields from 409 response
3. GET /customers/123 (fetch current state)
4. Merge changes intelligently
5. PUT /customers/123 with new If-Match header
```

---

### Spectral Rules for AI Integration

The following Spectral rules enforce AI-friendly patterns:

- `specfuse-validate-only-on-writes`: All write operations must support validateOnly
- `specfuse-change-description-headers`: Recommended change tracking headers
- `specfuse-batch-operation-structure`: Validates batch operation schemas
- `specfuse-conflict-response-details`: Ensures 409 responses include conflict details
- `specfuse-idempotency-key-support`: POST operations should support Idempotency-Key

These rules ensure consistent AI integration patterns across all Specfuse APIs.
