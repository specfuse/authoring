# AsyncAPI Handbook

> **Version:** 2.1.0
> **Spec Format:** AsyncAPI 3.0.0
> **Reference Transport:** Azure Service Bus (AMQP 1.0) — the patterns generalize to any pub-sub transport with topic/subscription semantics (Kafka, NATS, Google Pub/Sub, RabbitMQ). Examples use ASB terminology; consult the Specfuse generator's runtime adapter docs for transport-specific bindings.
> **Status:** Authoritative — all async specifications in a Specfuse project MUST comply with this handbook.

This handbook defines the rules, conventions, and patterns for designing asynchronous process specifications in a Specfuse project. It is the async counterpart to the [API Handbook](./API_Handbook.md) and shares the same philosophy: spec-driven, code-generated, strictly validated.

**The v2.1 model is deliberately minimal.** Only two message categories exist (`event` and `scheduledJob`), only two channel types (`event-topic` and `scheduled-trigger`), and the entire architecture is pub-sub. v2.1 adds snapshot-based event payloads, suffix-driven action classes, and derived subscription filters on top of the v2 baseline (see §0.9 for the v2 → v2.1 design summary). Read [Section 1: Architectural Principles](#1-architectural-principles) before adding anything that doesn't fit — deviations require explicit user approval.

---

## Table of Contents

0. [Conventions](#0-conventions)
1. [Architectural Principles](#1-architectural-principles)
2. [Message Categories](#2-message-categories)
3. [Channel Design](#3-channel-design)
4. [Vendor Extensions Reference](#4-vendor-extensions-reference)
5. [Patterns Catalog](#5-patterns-catalog)
6. [Cross-Reference Rules](#6-cross-reference-rules)
7. [Code Generation Contract](#7-code-generation-contract)
8. [Do NOT](#8-do-not)
9. [Flow Documentation](#9-flow-documentation)
10. [Future Phases](#10-future-phases)

---

## 0) Conventions

### 0.1 Spec Version

All async specifications use **AsyncAPI 3.0.0**. The root entry point is `api/specs/v1/asyncapi.yaml`.

### 0.2 File Organization

```
api/specs/v1/
├── asyncapi.yaml                    # Root entry (references all domains)
├── async-common/                    # Shared async components
│   ├── message-traits/
│   │   └── common.yaml              # Correlation, tenant, timestamp headers
│   ├── operation-traits/
│   │   └── common.yaml              # Delivery guarantees, retry policies
│   └── bindings/
│       └── transport.yaml           # Protocol-specific bindings (e.g., azure-service-bus.yaml)
└── domains/
    └── {domain}/
        ├── models/                  # API-shaped resources — SHARED with OpenAPI (do not duplicate)
        ├── events/                  # Event-shaped resources — snapshots, contexts (see §2.3)
        ├── channels/                # Channel definitions
        ├── async-operations/        # Operation definitions
        └── messages/                # Message (event) definitions
```

**Rules:**
- One channel per file under `domains/{domain}/channels/`
- One message per file under `domains/{domain}/messages/`
- One async operation per file under `domains/{domain}/async-operations/`
- One snapshot per event-emitting entity under `domains/{domain}/events/{Entity}Snapshot.yaml`; one Context shape per state-transition that needs transient metadata (`{Entity}{Action}Context.yaml`). See §2.3.
- The root `asyncapi.yaml` uses ONLY `$ref` to point to domain files — no inline definitions

### 0.3 File Naming

| File Type | Folder | Convention | Example |
|-----------|--------|------------|---------|
| Channel | `channels/` | kebab-case, descriptive topic name | `order-events.yaml` |
| Message | `messages/` | PascalCase, matching the message `name` | `OrderSubmitted.yaml` |
| Async Operation | `async-operations/` | kebab-case with verb prefix | `on-order-submitted.yaml` |

### 0.4 Verb Prefixes for Async Operations

| Prefix | Action | `x-worker` | Use Case |
|--------|--------|------------|----------|
| `on-` | `receive` | **Required** | Event handlers — reacting to a domain event on a topic. These are workers. |
| `run-` | `send` | **Required** | Scheduled job dispatchers — triggered by a cron timer, publish events to a topic. These are workers. |
| `emit-` | `send` | **Forbidden** | Event publishing declarations — declares that an event exists on the bus and binds it to its channel. These are NOT workers. |

**What an `emit-*` does and does not say.** It declares the event and binds it to a channel. It does **not** name the producer, and it does not imply a worker. A producer may be an `on-*` worker, a `run-*` scheduled job, **or an OpenAPI write operation**, and one event may legitimately have several — which is how a manual REST path and a scheduled path converge on one event and one downstream handler instead of growing two implementations of the same algorithm. Producers are found by reverse lookup on the `{Entity}.{Action}` label: `on-*` operations and OpenAPI write operations declare the event in their own `x-emits`, and `run-*` jobs publish through their channel reference (§6.3).

Reading `emit-*` as a worker-side artifact is the common mistake, and it is costly in a specific direction: the three prefixes exist to answer *"what is deployed here?"*, and only `on-*` and `run-*` answer it with a class. An `emit-*` deploys nothing.

**How to distinguish `run-*` from `emit-*`:** both are `action: send`, but `run-*` is an independently triggered worker (cron schedule via `x-scheduled-job` on its message) with `x-worker`, while `emit-*` is a publishing declaration with no `x-worker` and no producer of its own.

**How producers link to their `emit-*` declarations:** the producing operation declares `x-emits` listing the event(s) it publishes on completion. Each `x-emits` entry uses the `{Entity}.{Action}` format matching the emitted message's `x-label`. The same extension and the same format are used on `on-*` operations and on OpenAPI write operations — one link mechanism across both. See §6.3 for the full cross-reference rules, including why `run-*` is the exception.

The legacy `execute-*` and `dispatch-*` prefixes no longer exist. Commands and point-to-point dispatch are not part of the v2 architecture.

### 0.5 Tags (Domain Grouping on Operations)

Async operations MUST declare exactly **one tag** identifying their domain — consistent with the OpenAPI convention.

```yaml
tags:
  - name: Order
```

Tags must be PascalCase and match the domain name. All tags used in operations must be declared in the root `asyncapi.yaml` under `info.tags`.

Channels do not support tags in AsyncAPI 3.0 — use `x-domain` instead.

### 0.6 Naming & Casing

| Element | Convention | Example |
|---------|-----------|---------|
| Event message names | Past tense PascalCase | `OrderSubmitted`, `CustomerCreated` |
| Scheduled job message names | Verb phrase + `Job` suffix | `AutoArchiveStaleOrdersJob` |
| Channel addresses | Dot-separated lowercase | `{project}.order.events` |
| Payload properties | camelCase | `orderId`, `submittedAt` |
| Subscription names | kebab-case | `on-order-submitted` |

The spec **does not** dictate generated class names, namespaces, file layout, or target language. Those are the code generator's concern, derived from `x-domain` plus language-specific conventions.

### 0.7 Channel Address Convention

**Event topics share a single address across the entire system:**

```
{project}.events
```

Where `{project}` is a short literal token chosen per project (e.g., `acme`, `hello-orders`) and configured once in the project's overlay. All domain event messages are published to this one topic. Routing between consumers is done by subscription filters over the Label property (see §0.8), not by topic splitting. The shared topic is defined in `api/specs/v1/async-common/channels/application-events.yaml` and referenced by every event-publishing operation and every event-receiving operation.

**Scheduled-trigger addresses remain per-domain:**

```
{project}.{domain}.jobs
```

Where `{domain}` is the kebab-case domain name (e.g., `order`, `customer`). Scheduled-trigger channels are logical identifiers (the real trigger is the cron expression on the message); per-domain grouping keeps the file tree tidy and does not impact the transport.

Examples (with `{project}` = `acme`):
```
acme.events                  # every event message, all domains
acme.order.jobs              # cron-triggered jobs for the order domain
acme.notification.jobs       # cron-triggered jobs for the notification domain
```

The rationale for the single shared event topic is documented in §1.5 and §3.2. Splitting events across multiple topics is forbidden without explicit user approval (§8, item 14).

### 0.8 Message Label Convention

Every message sent to the message bus sets the `Label` property (Azure Service Bus terminology; Kafka uses headers, NATS uses subjects — the generator's transport adapter handles the mapping) using exactly two segments:

```
{Entity}.{Action}
```

Examples:
```
Order.Submitted
Customer.Created
NotificationJob.Created
```

Where:
- `{Entity}` is the PascalCase aggregate/entity name from `x-label.entity` — MUST match a schema with `x-entity` in OpenAPI
- `{Action}` is the PascalCase past-tense action verb from `x-label.action`

**Tenancy lives in the envelope, not the label.** `tenantId` and any other tenant routing fields are stamped as ApplicationProperties (headers) on every event by the producer pipeline (see the universal envelope contract documented in the project's event-contract overlay; defaults emit `eventId`, `correlationId`, `aggregateId`, `aggregateType`, `eventVersion`, `producedAt`, and, on a tenant-scoped event, `tenantId`; §2.1 covers global events and a tenant header with another name). Tenant-scoped subscribers AND-merge `user.tenantId = '<guid>'` into the derived label filter via `x-subscription.requiredHeaders` (see §4.3).

**The envelope travels in broker metadata, never in the body, in every runtime.** The spec already says so: the `auditableEvent` trait declares the envelope as message `headers`, and the message body is the `payload`, nothing else. The rule binds both sides:
- a producer never wraps the payload in an `{eventType, envelope, body}` object, not even on a direct send that skips the outbox;
- a consumer rebuilds the envelope from the message's metadata (the broker's subject/label, correlation and message-id members, and its application properties), never from the body.

Which broker member carries which envelope field is the runtime's mapping, documented in the project's event-contract overlay, not here. Breaking this rule fails silently: a consumer that expects the envelope in the body cannot resolve the event type, and a worker that completes unresolvable messages drops every event without a retry or a dead-letter. A runtime that disagrees with the others passes any smoke test that goes through its own send path. Through generator `0.14.0`, the generated **Python** `deserialize_event` reads `eventType` and the envelope from the body, so a Python consumer generated from `0.14.0` will not read events sent by the C# outbox. From generator `0.15.0` it rebuilds the envelope from broker metadata (`clabonte/generator#2477`): `deserialize_event` takes the body plus the message's `subject`, `correlation_id`, `message_id` and `application_properties`, and a new `deserialize_message(message)` takes a received message whole. Called without metadata it still falls back to the in-body shape, so a hand-written dispatcher must be changed to pass the metadata, or to call `deserialize_message`, before it reads outbox-delivered events. (Read from the generator's Python templates; not run against a broker.)

**From generator `0.15.0`, a generated Python consumer tells a malformed message apart from an event it does not handle** (`clabonte/generator#2139`). The legacy flat shape, with envelope fields mixed into the payload and no `envelope` object, is no longer read. When there is no broker metadata, `deserialize_event` and the generated handler base accept only `eventType` + `envelope` + `body`. A message that cannot be an event (no subject, no `eventType`, no `envelope`, a body that is not a UTF-8 JSON object, or an envelope missing `eventId` or `producedAt`, which a reader never invents) raises `MalformedEventMessageError`, exported from the generated `events` package, which is deliberately **not** a `ValueError`. A well-formed event of an unregistered type still raises `ValueError`. A receive loop that completes a message on `ValueError`, the usual way to drain event types a worker does not subscribe to, therefore no longer drops a malformed message silently. The message takes the receiver's failure path and is dead-lettered once its delivery count is exhausted. Catch `MalformedEventMessageError` to dead-letter it on the first delivery. An event class is registered only through its `event_label` class variable, no longer through an `event_type` field.

**Why two-segment labels:**

1. **Stable public contract.** Labels never carry tenant identity, so a message published in 2026 still routes correctly when the tenant is migrated, deleted, or merged.
2. **Filters become predicates over `sys.Label = '<E.A>'`** (or `sys.Label LIKE '<E>.%'` for entity-wildcard) — no `LIKE 'X.%.%'` traps, no SQL-LIKE-vs-dots confusion.
3. **Per-tenant subscribers are header-based**, not label-based — easier to add, remove, or deactivate without changing message metadata.

**Subscription filter patterns:**

```sql
-- Standard: single-action subscriber
sys.Label = 'Order.Submitted'

-- All actions for one entity
sys.Label LIKE 'Order.%'

-- Multi-action subscriber (subset of one entity's actions)
sys.Label = 'Order.Submitted' OR sys.Label = 'Order.Cancelled'

-- Multi-entity subscriber (one worker covering several aggregates)
sys.Label LIKE 'Customer.%' OR sys.Label LIKE 'Order.%' OR sys.Label LIKE 'Refund.%'

-- Tenant-scoped subscriber (header-driven, AND-merged with derived label filter)
sys.Label = 'Order.Submitted' AND user.tenantId = '550e8400-e29b-41d4-a716-446655440000'

-- Channel-aware subscriber for promoted-header values (see x-envelope-promote)
sys.Label = 'NotificationJob.Created' AND user.channel = 'email'
```

**Filter scope: the label is `sys.Label`, headers are `user.<name>`.** The event label travels as the broker's system property (the native `Subject`), which a Service Bus SQL filter reads as `sys.Label`. Envelope headers (`tenantId`, promoted fields) are application properties, read as `user.<name>`. A bare identifier defaults to `user.` scope, so a bare `Label = 'Order.Submitted'` asks for an application property named `Label` that no producer sets: the filter is accepted, raises no error, and the subscription silently receives nothing. The generator has always emitted `sys.Label`; write it the same way anywhere you hand-author a filter (`x-subscription.filterOverride`, provisioning scripts, IaC topology). The kit Spectral rule `specfuse-subscription-filter-sys-label` warns on an unqualified `Label` in `filterOverride`.

**Authors do not write filters.** The generator derives the filter from the operation's `messages:` list as an OR-chain over `sys.Label =` (or `LIKE '<E>.%'` for entity-wildcard patterns), then AND-merges any `requiredHeaders` declared on `x-subscription`. The legacy authored `filter` field is forbidden — see `Vendor_Extensions.md §12.3`.

### 0.9 v2.1 Design Summary

v2.1 settled three design questions that earlier v2 specs left open. The handbook reflects all three:

| # | Question | Resolution |
|---|---|---|
| 1 | **Snapshot embedding** on `*Updated` and state-transition events | **Full snapshots.** Every `*Updated` and state-transition event ships full `before` + `after` snapshots `$ref`-ed from `domains/{domain}/events/{Entity}Snapshot.yaml`. Bandwidth is managed via the snapshot guardrails (size cap + PII acknowledgement, see §2.3). The earlier "events carry only what consumers need" rule is superseded. |
| 2 | **First-appearance naming** vs domain-specific creation verbs | **`*Created` is the default** for any event that marks an entity's first appearance. The "manner of creation" moves to a snapshot field (e.g., `creationSource: 'imported' \| 'manual'`). The Spectral rule `specfuse-async-first-appearance-uses-created` enforces this at error severity. Outcome events of cross-aggregate state transitions (e.g., a worker processing `Tenant.OnboardingRequested` creates Customer aggregates) emit standard `Customer.Created` events per child entity. |
| 3 | **Fan-out collapse** for multi-channel notifications | **One event per business action, multiplexed via `x-envelope-promote`.** Channel-specific dispatchers (email, SMS, push) subscribe to a single `NotificationJob.Created` event and discriminate via `requiredHeaders: { channel: <X> }`. Avoids `*QueuedFor{Email,Sms,Push}` proliferation. |

These choices favor consumer self-sufficiency (snapshots), naming uniformity (`*Created`), and small event surface area (header-based fan-out) over per-handler payload minimization. The size and PII guardrails (§2.3) catch the bandwidth/privacy edge cases.

---

## 1) Architectural Principles

The v2 async architecture follows **five hard rules**. They exist to keep the system simple, predictable, and easy to reason about. Deviations require explicit user approval (Rule 1.4).

### 1.1 Pub-Sub Is the Only Transport Model

Every message is published to a topic. Every consumer subscribes to the messages it cares about. There are no direct command queues, no point-to-point sends, no request/reply semantics.

If handler A needs handler B to do something, A publishes an event; B subscribes to that event. The event/command distinction is conceptual, not structural — on the wire both are just messages with routing metadata. Eliminating the distinction collapses several layers of ceremony (command messages, dispatcher operations, `x-dispatches` metadata, thin-dispatcher-of-commands pattern) without losing any real capability.

**Implication:** the handler that reacts to an event does the actual work directly. It does NOT dispatch a command to another handler for the same domain.

### 1.2 Event Payloads Use Snapshots — Shaped by Action Class

Event payload shape is determined by **action class**, which is inferred from the message-name suffix (see §2.2 for the full table):

- `*Created` events carry the aggregate ID + an `after` snapshot of the just-created entity.
- `*Updated` events carry the aggregate ID + `before` + `after` snapshots so consumers can compute deltas.
- `*Deleted` events carry the aggregate ID + a `before` snapshot of the entity at the moment of removal.
- State-transition events (anything else, e.g., `*Approved`, `*Archived`, `*Submitted`) carry the aggregate ID + `before` + `after` snapshots, plus an optional `context` for transient transition metadata that does not live on the entity.

A snapshot is a frozen, versioned record of the entity's scalar columns and owned value objects (NOT navigation properties, NOT child collections). One snapshot per entity, reused across all events for that entity (see §2.3 for snapshot rules and the `events/` folder convention).

**This is a deliberate choice over the earlier "events carry only what consumers need, never the full aggregate" stance.** The rationale for embedding full snapshots:

1. **Consumer self-sufficiency** — downstream handlers compute deltas, build projections, and emit notifications without round-tripping back to the source service. Round-trips couple consumers to the producer's REST availability and add latency to every event.
2. **Schema evolution clarity** — the snapshot is the public schema; entities are not. Breaking entity changes that don't affect the snapshot stay private to the producer.
3. **Generator-friendly typing** — typed snapshot records (`CustomerSnapshot`, etc.) eliminate the "what does this event payload actually look like" guesswork on every consumer.

**Bandwidth and cost are managed via**:

- **Snapshot size cap** (default 25 scalar fields, soft Spectral warning) — bloat indicates an entity doing too much; explicit waiver via `x-snapshot-size-acknowledged: true`.
- **PII acknowledgement** (generator rule) — fields classified `pii`, `sensitive`, `confidential` or `financial`, and fields stored `atRest: encrypted` (see `Vendor_Extensions.md §1.5`), require per-field justification in `x-snapshot-pii-acknowledged` before they may appear in a snapshot. `credential` and `cardholder` fields may never appear, acknowledged or not (§2.3).
- **Optional `context` field** (state-transition only) for transient metadata that should not be persisted on the entity (e.g., a cancellation reason, an external trigger source).

### 1.3 Scheduled Jobs Are Thin Fan-Out Dispatchers

A scheduled job (cron-triggered worker) MUST:

1. Query the database to identify work items matching its criteria
2. Publish one **event** per work item to a topic — one that other subscribers already handle (or that you are adding a subscriber for)

The job itself does NO heavy processing. Separate subscribers handle each event independently with proper isolation, retry, and DLQ support.

**Rationale:** if a job archives 200 stale records and record #47 fails, you don't want the whole batch to die or retry from the beginning. Per-item events mean per-item failure isolation, retry, DLQ visibility, and independent observability.

**Narrow exception:** jobs that produce a single output (e.g., "nightly metrics snapshot published as one event") or jobs where there are no per-item semantics (e.g., "regenerate a materialized view") can do the work directly. The exception must be obvious from context; when in doubt, default to fan-out and ask.

**Retention sweeps are a named exception.** A sweep that enforces business retention (`API_Handbook.md` §2, "Business Retention") deletes due rows directly and publishes one `{Entity}Deleted` per row. If it clears expired fields in place, it publishes one `{Entity}Updated` per row instead. Fanning out would mean inventing a state transition over a field that has not changed. Per-row events still give subscribers per-item visibility.

### 1.4 When to Deviate

If, while designing async specs, you want to do any of the following, **stop and escalate**:

- Define a command message (single-consumer semantics, request/reply, imperative naming)
- Introduce a point-to-point queue
- Define a saga or multi-step orchestration
- Have a scheduled job do heavy processing directly (beyond the narrow exception in 1.3)
- Use a message category or channel type not listed in this handbook

Explain to the user *why* the simpler model is insufficient for the specific scenario. Wait for explicit approval before proceeding. Do not silently introduce new extensions, new message categories, or new patterns.

### 1.5 All Domain Events Share One Topic

Every event message is published to the single shared topic `{project}.events` (§0.7). There is no per-aggregate or per-domain event topic. Consumers subscribe with SQL-like filters over the `Label` property (§0.8) to receive only the events they care about.

**Multi-entity subscribers are a first-class pattern.** A single `on-*` operation can list multiple message `$ref`s and compose an OR-chain SQL filter (e.g., `sys.Label LIKE 'Customer.%' OR sys.Label LIKE 'Order.%' OR sys.Label LIKE 'Refund.%'`). This is preferred over splitting the same logical worker into multiple sibling operations; it keeps cross-aggregate logic (projection rebuilds, sync workers) in one cohesive handler with one subscription, one DLQ, and one retry budget. Notifications are the exception: a subscriber that every new feature joins grows without bound, so it is split by business area from the start (§4.5.2).

**Rationale:**

- The two-segment `Label` convention (`{Entity}.{Action}`) plus envelope ApplicationProperties (`tenantId`, plus `x-envelope-promote` opt-ins) plus the transport's SQL-style filters already provide all the routing fidelity needed — down to the individual tenant or channel if required. Adding a second axis of routing (topic splitting) duplicates that capability at the broker level without adding any expressiveness.
- One topic means one publishing endpoint, one client configuration, one set of permissions. New event types cost a message file and a one-line entry on the shared channel's `messages` map — no new infrastructure resources, no IaC changes, no deployment coordination.
- Cross-aggregate handlers (which routinely touch several aggregates) would otherwise need to subscribe to N topics or hold N client connections. With the shared topic they subscribe once.
- Splitting topics later is non-breaking. Payload shape and label format are transport-agnostic, so moving a subset of events onto their own topic is a pure infrastructure change if throughput or blast-radius isolation ever demands it. See §3.2 (sharding escape hatch).

**Scope limit:** this rule applies to event topics only. Scheduled-trigger channels remain per-domain logical identifiers (§3.3) because they carry no transport semantics — the cron is the trigger.

If a specific flow seems to need event topic splitting (e.g., a high-cardinality projection flood, a compliance isolation boundary), **stop and escalate per Rule 1.4.** The sharding escape hatch is available, but it is not a default.

---

## 2) Message Categories

Every message MUST declare `x-message-category`. Only two values are valid:

- `event` — a domain event published to a topic
- `scheduledJob` — a cron-triggered job parameter payload

### 2.1 Domain Events (`event`)

Domain events signal that something has already happened. They are facts — immutable notifications of state changes.

**Naming:** Past tense, PascalCase. Examples: `OrderSubmitted`, `CustomerCreated`, `RefundApproved`.

**Required extensions:**
- `x-message-category: event`
- `x-label` with `entity` (PascalCase aggregate name) and `action` (PascalCase past-tense verb)
- `x-version` with `current` and `status`
- Message `traits` referencing `auditableEvent` from `async-common/message-traits/common.yaml` — supplies the canonical envelope (eventId, correlationId, aggregateId, aggregateType, eventVersion, producedAt, etc.)

**Required when applicable:**
- `x-trigger-when` on state-transition events (anything not `*Created`/`*Updated`/`*Deleted`) — see §2.2 and `Vendor_Extensions.md §12.2`

**Optional extensions:**
- `x-partition-key` when ordered delivery is required for the same aggregate

**Payload rules** (see §2.2 for the full action-class table):
- Always include the aggregate ID (e.g., `orderId`) as a required scalar
- Include `before` / `after` snapshot references per the action class
- Snapshots are `$ref`-ed from `domains/{domain}/events/{Entity}Snapshot.yaml` (see §2.3)
- Tenant routing fields (`tenantId`) belong in the snapshot, not as separate required payload fields — the envelope ApplicationProperties carry them for routing

**Example** (`*Updated`, the most common shape):
```yaml
name: OrderUpdated
title: Order Updated
summary: Emitted when an order's tracked fields change without a state transition.
contentType: application/json
traits:
  - $ref: '../../../async-common/message-traits/common.yaml#/auditableEvent'
x-message-category: event
x-label:
  entity: Order
  action: Updated
x-version:
  current: 1
  status: stable
x-partition-key:
  property: orderId
  scope: aggregate
payload:
  type: object
  required: [orderId, before, after]
  properties:
    orderId:
      type: string
      format: uuid
    before:
      $ref: '../events/OrderSnapshot.yaml'
    after:
      $ref: '../events/OrderSnapshot.yaml'
```

**Example** (state transition, e.g., `Submitted`):
```yaml
name: OrderSubmitted
x-message-category: event
x-label: { entity: Order, action: Submitted }
x-version: { current: 1, status: stable }
x-trigger-when: "After.status == 'submitted' && Before.status != 'submitted'"
payload:
  type: object
  required: [orderId, before, after]
  properties:
    orderId: { type: string, format: uuid }
    before: { $ref: '../events/OrderSnapshot.yaml' }
    after:  { $ref: '../events/OrderSnapshot.yaml' }
```

#### Binding the envelope to headers (generator `0.24.0`)

The generator reads each message's merged `traits[]` headers and works out which header carries which envelope role. A header binds a role by its canonical name, or explicitly with `x-envelope: <role>` (`Vendor_Extensions.md` §12.2). What the C# runtime writes and the C# and Python readers look up follows from that binding.

| Code | Severity | Fires when |
|---|---|---|
| `ASYNC_ENVELOPE_HEADER_MISSING` | ERROR | A message declares headers but binds no header to `eventId`, or, on a scoped event, to the `tenant` / `subTenant` the project declares |
| `ASYNC_TENANT_HEADER_ON_GLOBAL_EVENT` | ERROR | An event not under the tenant has headers that require the tenant header |
| `ASYNC_TENANT_HEADER_NOT_REQUIRED` | ERROR | From generator `0.25.0`. An event under the tenant has headers that do not require the tenant header. A nullable tenant foreign key and the sub-tenant are not reported |
| `ASYNC_ENVELOPE_ROLE_UNKNOWN` | ERROR | An `x-envelope` value outside the role vocabulary. `agentId` and `changeReason` are roles from generator `0.29.0` (`Vendor_Extensions.md` §12.2) |
| `ASYNC_ENVELOPE_ROLE_DUPLICATE` | ERROR | Two headers of one message mark the same role |
| `ASYNC_ENVELOPE_HEADER_RECOMMENDED` | WARNING | `eventVersion`, `aggregateId`, `aggregateType`, `producedAt` or `correlationId` is unbound |
| `ASYNC_ENVELOPE_HEADERS_UNDECLARED` | SUGGESTION | Once per spec whose messages declare no headers |

**Migrating a trait that requires the tenant header: split it.** A single trait that lists the tenant in `required` cannot serve both a tenant-scoped event and a global one, and making the tenant optional would drop the missing-tenant guarantee. Write two self-contained traits, and point each tenant-less message at the second:

```yaml
auditableEvent:            # tenant-scoped: the tenant is required
  headers:
    type: object
    required: [eventId, correlationId, aggregateId, aggregateType, eventVersion, producedAt, accountId]
    properties: &envelopeHeaders
      eventId: { type: string, format: uuid }
      correlationId: { type: string, format: uuid }
      aggregateId: { type: string, format: uuid }
      aggregateType: { type: string }
      eventVersion: { type: integer }
      producedAt: { type: string, format: date-time }
      accountId: { type: string, format: uuid, x-envelope: tenant }

globalAuditableEvent:      # no tenant: declared and marked, not required
  headers:
    type: object
    required: [eventId, correlationId, aggregateId, aggregateType, eventVersion, producedAt]
    properties: *envelopeHeaders
```

Neither trait layers on the other: AsyncAPI applies traits as JSON Merge Patch and replaces `required` arrays, while the generator unions them, so a layered pair means different things to the two readers. Measured on `0.24.0`, adding a `tenancy` block to a project whose one trait requires the tenant reports `ASYNC_TENANT_HEADER_ON_GLOBAL_EVENT` on the events of an entity not under the tenant. Dropping the tenant header instead reports `ASYNC_ENVELOPE_HEADER_MISSING` on the scoped ones.

The Spectral rule `specfuse-async-auditable-event-envelope-shape` accepts both traits. It requires every envelope field above except the tenant, finds each by `x-envelope` or canonical name, and leaves the tenant to the generator, which knows the aggregates.

**An event below the tenant through a `belongsTo` chain still counts as global (through generator `0.31.0`).** The tenant checks look only at the aggregate's direct links to the tenant. They do not follow a `belongsTo` chain, although the generated tenant query filter does. Measured: with `OrderLine` under `Order` and `Order` under the tenant, `OrderLineCreated` on the tenant-required trait reports `ASYNC_TENANT_HEADER_ON_GLOBAL_EVENT`, and on the global trait it passes. So an event on a chain-owned entity has to use the global trait for now.

- **Its producer leaves the tenant header out.** Per the generator's release notes, the C# producer does not resolve the tenant through the chain, and the Python template leaves it optional. Validation does not report this, so a subscriber filtering on the tenant header misses these events. Check any subscriber that filters that way.
- **This will change.** When the generator follows the chain (`clabonte/generator#3295`), these events count as tenant-scoped, so they fail `ASYNC_TENANT_HEADER_NOT_REQUIRED` on the global trait and have to move to the tenant-required trait in that upgrade.

An event directly under the tenant cannot make this mistake from `0.25.0`: on the global trait it fails `ASYNC_TENANT_HEADER_NOT_REQUIRED`.

**The legacy header names are still written at `0.31.0`.** (Re-read in the `0.31.0` C# and Python event templates: the legacy tenant, sub-tenant and `producedAt` window is unchanged.) A bound name replaces `companyId`, `restaurantId` and `producedAt` on the wire, but the C# and Python producers also write those literals when the bound name differs, and the readers try the bound name and then the literal. The `0.24.0` notes said this would end with that release; it did not, and no release since has named a removal. A subscriber outside the generated code that reads `companyId` off the application properties should still move to the bound name. A message that declares no headers is unchanged.

**`aggregateVersion` travels on every event of a C# entity.** It is written as an `aggregateVersion` application property even when a message's headers do not bind it, and it moves once per save of the record. Handler bases do not drop stale events. To compare, treat a version equal to or lower than the last one you applied for that record as stale, and treat `null` as no ordering information. Two events raised in one save share a version, so compare per label if a handler treats them as distinct work. A property that maps to the C# member `AggregateVersion` is reported as `ENTITY_AGGREGATE_VERSION_RESERVED`: an error on an event's subject, a warning otherwise.

**Who made the change travels with the event (generator `0.29.0`).** A write's `X-Agent-Id` and `X-Change-Reason` (`API_Handbook.md` §16, "Change Descriptions") are stored on the outbox row of each event it raises. They reach the wire only under headers that bind the `agentId` and `changeReason` roles, so add both to the shared trait as optional headers to publish them. A generated C# worker handler re-enters them from the inbound envelope, so follow-up events carry the originating write's values. Python reads them but does not yet write or propagate them.

**An event with a nullable tenant key is not tenant-scoped (generator `0.29.0`).** An aggregate whose tenant foreign key is nullable no longer implements the tenant marker, and neither do its events, so the generated C# handler and the Python AI worker base accept such an event with no tenant instead of refusing it (`clabonte/generator#3706`).

**The body no longer carries an undeclared tenant (C#).** A tenancy member the payload schema does not declare is left out of the outbox body, so a reader of the wire body that looked for that key must read the envelope header. A tenant-scoped event with no tenant now fails: `BufferedEventCollector.Add` throws, and a generated handler dead-letters it. On Python, `emit_*` requires `company_id` for a tenant-scoped event, raising `TypeError` when omitted and `ValueError` on `None`.

**`contentType` must be JSON.** The generated runtime only serializes JSON, so a resolved content type (message, else last trait, else `defaultContentType`) other than `application/json` is `ASYNC_CONTENT_TYPE_UNSUPPORTED` (ERROR). The comparison ignores case and allows `charset=utf-8`; a message that declares none is unaffected. Measured on `0.24.0`: `application/avro` fails, and `application/json; charset=utf-8` and `APPLICATION/JSON` pass.

### 2.2 Event Action Classes (Suffix-Driven Inference)

The action class of an event is **inferred from its message-name suffix** — there is no `x-action-class` extension, and authors do not declare it. The Spectral rule `specfuse-async-event-name-action-class` validates that the suffix and payload shape align.

| Suffix | Action class | Required payload fields | `x-trigger-when` |
|---|---|---|---|
| `*Created` | created | `<aggregateId>`, `after` | Forbidden |
| `*Updated` | updated | `<aggregateId>`, `before`, `after` | Forbidden |
| `*Deleted` | deleted | `<aggregateId>`, `before` | Forbidden |
| **anything else** (e.g., `*Approved`, `*Archived`, `*Submitted`, `*Published`) | stateTransition | `<aggregateId>`, `before`, `after`, optional `context` | **Required** |

Where `<aggregateId>` is a required scalar payload field whose name matches the entity's primary-key field (e.g., `orderId` for `Order.*` events). The Specfuse rule `ASYNC_PAYLOAD_AGGREGATE_ID_MISSING` enforces it.

**State-transition events require `x-trigger-when`** — a pure boolean predicate over `Before.*`/`After.*` snapshot fields that determines when the event fires. See `Vendor_Extensions.md §12.2` for the full grammar; in short:

```yaml
x-trigger-when: "After.status == 'archived' && Before.status != 'archived'"
```

The predicate is evaluated by generator-emitted service code against `EntityEntry.OriginalValues` (Before) and `EntityEntry.CurrentValues` (After) before `SaveChangesAsync`. When matched, the transition event fires AND the corresponding `*Updated` is suppressed (mutual exclusivity rule). Multiple matching transitions on one save fire as siblings — same `correlationId`/`causationId`/`aggregateVersion`, distinct `eventId`s, no guaranteed emit order.

**First-appearance events use `*Created`**: events that mark an entity's first appearance MUST use the `*Created` suffix even when the domain has its own creation verb. The "manner of creation" moves to a snapshot field (e.g., `creationSource: 'imported' | 'manual'`). The Spectral rule `specfuse-async-first-appearance-uses-created` flags non-`*Created` events whose `x-trigger-when` references no `Before.*` fields. **Exception:** events that fire as the *outcome* of a state transition on a different aggregate (e.g., a worker that processes `Tenant.OnboardingRequested` creates Customer aggregates) emit standard `Customer.Created` events per child aggregate — the parent state transition is a separate concern from the per-aggregate creation.

**Optional `context` field** (state-transition only): for transitions whose metadata genuinely should not persist on the entity (cancellation reason, external trigger source), a `context: { $ref: '../events/{Entity}{Action}Context.yaml' }` field may appear in the payload. When `context` is present, the message MUST declare `x-trigger-mode: explicit` and an `x-method-name` (the imperative verb for the generated service method); the generator then emits that explicit service method taking the context as a parameter and suppresses the auto-emission path for the event (see `Vendor_Extensions.md §12.2` for both extensions). `x-trigger-when` is still required — it documents the semantic transition AND prevents the auto-path from emitting `*Updated` per the mutual-exclusivity rule. The owning OpenAPI operation MUST also declare `x-context-justification` (see `Vendor_Extensions.md §6.3`).

**Listing `context` in the payload's `required` has a C# cost from generator `0.20.0` (breaking).** The generated event record's member becomes `required <Context> Context`, and each generated create, update, replace and delete site that emits the event fills it by calling a protected virtual `Supply<Event>Context` hook on the `Default<Aggregate>Service`, which throws `InvalidOperationException` until the component overrides it. Through `0.19.0` the member was `<Context>? Context` and the generated site left it `null`. Leave `context` out of `required` unless every emission really carries one. An event whose `context` is optional generates as before.

### 2.3 Snapshots — One Per Entity, Reused Across All Events

Each event-emitting entity has exactly one `{Entity}Snapshot` definition, **reused across all of its events** (Created/Updated/Deleted/state transitions). Snapshots live in a dedicated `events/` folder peer to `models/`:

```
api/specs/v1/domains/{domain}/
├── models/                                # API-shaped resources
├── events/                                # event-shaped resources (snapshots, contexts)
│   ├── {Entity}Snapshot.yaml              # one per event-emitting entity
│   └── {Entity}{Action}Context.yaml       # opt-in per state transition (§2.3 context field)
├── messages/                              # event message declarations
├── channels/
└── async-operations/
```

**Why `events/` not `models/`:** snapshots are the public schema of the event stream; OpenAPI models are the public schema of REST surfaces. The folder boundary makes the distinction explicit and leaves room for other event-only types (e.g., `Context` shapes).

**The snapshot contains:**
- All scalar columns of the entity
- All owned value objects (serialized via the same converter as on the entity)
- Foreign-key scalars to parent entities (`tenantId`, etc.)

**The snapshot does NOT contain:**
- Navigation properties
- Child collections (children have their own events and snapshots)
- Computed/non-stored fields
- Audit fields already present on the envelope (`producedAt`, `userId`, `correlationId`, etc.)

**Change detection diffs the tracked entity, never the snapshot.**

The snapshot is the wire payload. It is not the diff source. Because it deliberately omits navigation properties, child collections, and computed fields, a snapshot-level diff reports "identical" for a write that mutated only an omitted field — and, combined with the no-op suppression rule (`API_Handbook.md` §Concurrency Control → No-Op Writes), silently swallows a real persisted change while publishing nothing and raising no error. Data moves, the event stream stays quiet, nothing fails. That is the expensive shape to debug.

Diff `EntityEntry.OriginalValues` against `EntityEntry.CurrentValues` before `SaveChangesAsync` — the same source `x-trigger-when` predicates evaluate against (`Vendor_Extensions.md` §12.2).

Accepted consequence: a write touching only snapshot-omitted fields emits an `*Updated` whose `before` and `after` are byte-identical, so subscribers cannot tell what moved. The intended remedy is to add the field to the snapshot if consumers need it; a `changedFields` map on the envelope was considered and rejected (§5.3 — consumers compute deltas from `(before, after)`).

**Array-valued properties compare as sets.**

For change detection, scalar-array properties compare order-insensitively: `[a, b]` → `[b, a]` is not a change and MUST NOT trigger a write or an event. Sorting or hashing members before comparison is fine. Where authored sequence carries meaning, declare an explicit ordering property and sort on it — array position in a JSON column MUST NOT carry semantics implicitly. (This concerns scalar arrays only; child collections are excluded from snapshots and have their own events.)

**Snapshot guardrails:**

| Rule | Severity | Override |
|---|---|---|
| Snapshot has > 25 scalar fields | warn | `x-snapshot-size-acknowledged: true` on the snapshot file |
| Snapshot includes a property whose source entity field carries `x-classification` `pii`, `sensitive`, `confidential` or `financial` | warn — generator `ASYNC_SNAPSHOT_PII_UNACKNOWLEDGED` | `x-snapshot-pii-acknowledged: { propertyName: "justification ≥ 20 chars" }` on the snapshot file |
| Snapshot includes a property stored `x-protection.atRest: encrypted`, or an encrypted value object | error — generator `ASYNC_SNAPSHOT_ENCRYPTED_FIELD_UNACKNOWLEDGED` | `x-snapshot-pii-acknowledged` entry, as above. Or leave the field out and declare `redactedChanges` (below) |
| Snapshot includes a property classified `credential` or `cardholder` | error — generator `CLASSIFIED_FIELD_IN_SNAPSHOT` | none: an acknowledgement does not exempt it. Remove the field |
| Snapshot field name does not exist on the source entity | error — generator `ASYNC_SNAPSHOT_FIELD_NOT_ON_ENTITY` | (no override — fix the snapshot or the entity) |

All four checks compare the snapshot with its source entity in the OpenAPI document, so they run in the generator's `validate`, not in the kit's AsyncAPI Spectral ruleset. The kit's `specfuse-async-snapshot-guardrails` checks the size cap and the **shape** of both acknowledgements: map form, justification length, and that each entry names a field the snapshot has. Measured on generator `0.18.0`. Unclassified, `exposed` and `sad` fields trigger nothing here. A `sad` field cannot reach a snapshot anyway, since `PROTECTION_SAD_MAPPED` refuses it on every `x-entity` property (`Vendor_Extensions.md` §1.5, rule 14).

**`redactedChanges` — saying that an omitted encrypted field changed.** Leaving an encrypted field out of a snapshot is the usual way to keep it off the event stream. The cost is the accepted consequence above: a write that changes only that field publishes an `*Updated` whose `before` and `after` are identical. `redactedChanges` lists the omitted fields that changed, by name, never by value:

```yaml
# messages/EmployeePayrollProfileUpdated.yaml — payload
payload:
  type: object
  required: [before, after]
  properties:
    before:          { $ref: '../events/EmployeePayrollProfileSnapshot.yaml' }
    after:           { $ref: '../events/EmployeePayrollProfileSnapshot.yaml' }
    redactedChanges: { type: array, items: { type: string } }   # e.g. ["socialInsuranceNumber"]
```

- Declare it on the **message payload**, beside `before`/`after`, never inside the shared snapshot. A snapshot change cascades to every message that `$ref`s it (§2.3, snapshot version cascade).
- Only on `*Updated` and state-transition payloads. On `*Created` or `*Deleted`, `validate` fails with `ASYNC_REDACTED_CHANGES_INVALID_ON_CREATE_DELETE` (ERROR).
- The shape is fixed: an `array` of `string`. Do not make it `required`.
- An encrypted value object is named by the property that holds it, not by its members.
- The generator warns when an entity's snapshot omits an encrypted field and one of its `*Updated` or transition payloads declares no `redactedChanges`: `ASYNC_REDACTED_CHANGES_UNDECLARED` (WARNING, generator `0.18.0`). It fires on transitions too, for example on a `UserDeactivated`.

Choosing between the two is a project policy. The generator allows an acknowledged encrypted field in a snapshot. A project can instead decide that an encrypted field never enters a snapshot and always goes through `redactedChanges`; the kit does not require either.

**Snapshot version cascade:** breaking changes to a snapshot (renamed/typed/new-required field, removed required field) bump `x-version.current` on every event message that `$ref`s that snapshot. Non-breaking changes (new optional field) require no bump anywhere. The Specfuse generator emits the impact graph at build time so cascades are visible at PR review.

**Snapshot dual-version coexistence:** when a breaking change forces a bump, the previous snapshot shape stays available so deprecated event messages can still deserialize. The convention (rename existing → `*V1.yaml`, author new under canonical name; deprecated event messages flip `$ref` to the versioned file; delete both after `removalDate`) is documented in `Vendor_Extensions.md §12.2 x-version`.

**Example** (`api/specs/v1/domains/customer/events/CustomerSnapshot.yaml`):

```yaml
type: object
description: Frozen snapshot of a Customer at the moment of an event.
required: [id, tenantId, status]
properties:
  id:           { type: string, format: uuid }
  tenantId:     { type: string, format: uuid }
  userId:       { type: string, format: uuid, nullable: true }
  firstName:    { type: string }
  lastName:     { type: string }
  email:        { type: string, format: email, nullable: true }
  phone:        { $ref: '../models/PhoneNumber.yaml' }
  status:       { $ref: '../models/CustomerStatus.yaml' }
  tier:         { $ref: '../models/CustomerTier.yaml' }
  archivedAt:   { type: string, format: date-time, nullable: true }
```

### 2.4 Scheduled Jobs (`scheduledJob`)

Scheduled jobs are time-triggered background tasks. They follow the **thin fan-out dispatcher** pattern (Rule 1.3) by default.

**Naming:** Verb phrase + `Job` suffix, PascalCase. Examples: `AutoArchiveStaleOrdersJob`, `RecomputeCustomerTiersJob`.

**Required extensions:**
- `x-message-category: scheduledJob`
- `x-label` with `entity` and `action`
- `x-version` with `current` and `status`
- `x-scheduled-job` with `cron`, optional `timezone`, `overlap`, `scope`

**Payload rules:**
- For `perTenant` scope: include `tenantId` (the dispatcher runs once per tenant)
- For project-specific narrower scopes (e.g., `perCustomer`): include the matching scoping field(s)
- For `global` scope: payload may be empty or carry only config parameters (e.g., thresholds)

**Overlap strategies:**
- `skip` (default): if a previous run is still executing, skip the new trigger
- `queue`: queue the new trigger to run after the current one completes
- `cancelPrevious`: cancel the running instance and start fresh

**Example:**
```yaml
name: AutoArchiveStaleOrdersJob
title: Auto-Archive Stale Orders Job
summary: Runs weekly to fan out archive events for stale draft orders
contentType: application/json
traits:
  - $ref: '../../../async-common/message-traits/common.yaml#/commonHeaders'
x-message-category: scheduledJob
x-label:
  entity: Order
  action: AutoArchiveStale
x-version:
  current: 1
  status: stable
x-scheduled-job:
  cron: '0 2 * * 1'
  timezone: America/New_York
  overlap: skip
  scope: perTenant
payload:
  type: object
  required: [tenantId]
  properties:
    tenantId:
      type: string
      format: uuid
    staleThresholdDays:
      type: integer
      default: 30
```

### 2.5 The Closed Universe: No Open Maps in Event Payloads

Event payloads live in a **closed universe** — the same principle that governs the domain registry (`API_Handbook.md §0.1`) applies to the *shape* of every payload. Each field of a snapshot, a `context` object, or a job payload MUST resolve to a **named, typed schema**: a scalar with a declared `format`, an enum, a snapshot `$ref`, or a value object (`x-value-object`, `Vendor_Extensions.md §1.2`). What is forbidden is the **open map** — a free-form `object` with `additionalProperties: true` (or `additionalProperties: { }`) standing in for "some set of keys we don't want to enumerate."

**Why open maps are banned:**

- **No generated types.** An open map generates as `Dictionary<string, object>` / `Map<String, Object>` / `dict[str, Any]` — the consumer self-sufficiency and typed-payload guarantees of §1.2 evaporate. Every consumer re-invents parsing and re-guesses the value type.
- **No validation, no evolution signal.** Nothing constrains the keys, so nothing flags a producer that renames one. The snapshot-version cascade (§2.3) cannot see inside an open map, so a breaking change ships silently.
- **No audit surface.** PII/classification rules (§2.3, `Vendor_Extensions.md §1.5`) key off declared fields. Data hidden in an open map bypasses `x-snapshot-pii-acknowledged` entirely.

**The remodel:** when the data is genuinely heterogeneous (a variable set of extracted values, per-line annotations, arbitrary tags), do not reach for a map keyed by strings. Model it as an **array of self-describing value objects** — each element names its own kind via a discriminator and carries a typed value. The set of kinds is itself a closed enum, so the universe stays closed.

#### Worked example: `DocumentExtractedContext`

A `Document.Extracted` state-transition event (`x-trigger-when: "After.status == 'extracted' && Before.status != 'extracted'"`) carries a `context` describing the fields an extraction worker pulled out of the document. The first cut modeled that context as an open map of field-name → value.

**Before — open map (rejected):**

```yaml
# events/DocumentExtractedContext.yaml  ❌
type: object
description: Fields extracted from the document, keyed by field name.
additionalProperties: true        # <-- open map: any string key, any value
# e.g. { "invoiceNumber": "INV-42", "total": 128.5, "issuedOn": "2026-07-01" }
```

Problems: the key set is unbounded, the value type is `object`, and neither `total` (a money amount) nor `invoiceNumber` (an identifier) carries type, confidence, or provenance. Generated consumers get `Dictionary<string, object>`.

**After — array of self-describing value objects (correct):**

```yaml
# events/DocumentExtractedContext.yaml  ✅
type: object
required: [fields]
description: Fields extracted from the document, as a closed set of typed value objects.
properties:
  fields:
    type: array
    items:
      $ref: './ExtractedField.yaml'
```

```yaml
# events/ExtractedField.yaml  ✅  (self-describing value object)
type: object
x-value-object:
  defaultStorage: 'single_json'
  immutable: true
required: [kind, value, confidence]
properties:
  kind:                            # discriminator — the closed set of extractable fields
    $ref: './ExtractedFieldKind.yaml'
  value:                           # typed, normalized value
    type: string
  confidence:
    type: number
    minimum: 0
    maximum: 1
  source:                          # provenance: where on the document it was found
    type: string
    nullable: true
    description: e.g. page/region locator; null when the extractor cannot attribute it.
```

```yaml
# models/ExtractedFieldKind.yaml  ✅  (closed enum — the universe of kinds)
type: string
enum: [invoiceNumber, total, issuedOn, vendorName, currency]
```

Now every extracted field is a first-class, typed, versioned VO drawn from a closed enum of `kind`s. Adding a new extractable field is a one-line enum edit that the version cascade and Spectral rules can see — the universe stays closed. `additionalProperties: true` anywhere in an event payload is an ERROR; the escape hatch (a genuinely opaque blob) is a single scalar `type: string, format: byte` field with a documented content type, never a keyed map.

---

## 3) Channel Design

### 3.1 Channel Types

Every channel MUST declare `x-channel-type`:

| Type | Protocol Mechanism | Fan-out | Use Case |
|------|-------------------|---------|----------|
| `event-topic` | Pub-sub topic (e.g., ASB Topic, Kafka topic, NATS subject) | Yes (subscriptions) | Domain events — multiple consumers can subscribe |
| `scheduled-trigger` | Timer (not a real transport) | N/A | Scheduled jobs — triggered by cron, modelled as a channel for structural parallelism |

### 3.2 Topic Design

**Core rule:** All event messages are published to the single shared topic `{project}.events`. Consumers subscribe with SQL filters over the `Label` property (see §0.8). Per-aggregate topic splitting is an optional sharding escape hatch if throughput or blast-radius isolation ever demands it — payload and label formats are transport-agnostic so splitting later is non-breaking.

**Rules:**

- Every event-publishing operation (`on-*` with `x-emits`, `run-*` scheduled-trigger publishers that produce events, and every `emit-*` sibling) binds to the shared channel `async-common/channels/application-events.yaml`.
- Every event-receiving `on-*` operation binds to that same shared channel.
- Consumers isolate themselves with the derived subscription filter — one subscription per `on-*` operation, generated from the operation's `messages:` list and any `requiredHeaders` / `filterOverride` (authors never write the filter directly; see §4.3).
- The shared channel's `messages` map must list every event message referenced by any operation bound to it. This is an authoring-time invariant enforced by the Spectral rule `asyncapi-channel-message-completeness`.
- Multi-entity workers list multiple message `$ref`s in `messages:`; the generator composes the OR-chain over `Label` equality. See §4.3 for filter modes and §4.5 for the per-filter entity-pattern cap.

**Sharding escape hatch (not a default):**

If operational evidence later shows that a specific subset of events needs its own topic (e.g., very high throughput swamping unrelated subscribers, or a compliance isolation boundary that cannot be expressed as a filter), the migration is purely infrastructure-side:

1. Add a new channel file for the split topic.
2. Move the subset of message `$ref`s from `application-events.yaml` to the new channel's `messages` map.
3. Repoint the relevant operations' channel reference.

No message payload, no `x-label`, no consumer filter logic needs to change. Do NOT split topics preemptively — wait for concrete evidence and escalate per Rule 1.4.

**Scheduled-trigger exemption:** scheduled-trigger channels are per-domain (§3.3). The single-topic rule applies to event messages only.

### 3.3 Scheduled-Trigger Channels

Scheduled-trigger channels group all cron-triggered jobs for a domain. One channel per domain, e.g., `{project}.order.jobs`.

A scheduled-trigger channel has no transport semantics — its `address` is purely a logical identifier. The actual trigger is the cron expression declared on each message's `x-scheduled-job`. Modeling it as a channel keeps the spec structurally parallel with event topics so the generator can walk the same tree.

### 3.4 Dead-Letter Channels

Dead-letter channels are NOT explicitly defined in the spec — they are infrastructure concerns handled by the transport's configuration. The spec focuses on the happy path.

### 3.5 Channel File Structure

**Shared event channel** — the one channel every event-topic operation binds to:

`api/specs/v1/async-common/channels/application-events.yaml`:

```yaml
address: '{project}.events'
description: |
  Single shared topic for every domain event. Consumers subscribe with
  SQL filters over the Label property. See handbook §1.5 and §3.2 for
  the rationale.
messages:
  orderSubmitted:
    $ref: '../../domains/order/messages/OrderSubmitted.yaml'
  customerCreated:
    $ref: '../../domains/customer/messages/CustomerCreated.yaml'
  notificationJobCreated:
    $ref: '../../domains/notification/messages/NotificationJobCreated.yaml'
  # ...one entry per event message file in the repo
x-domain: shared
x-channel-type: event-topic
```

The `messages` map MUST list every event message referenced by any operation bound to this channel. When authoring a new event message, add a one-line `$ref` here at the same time. This completeness invariant is enforced at authoring time by the Spectral rule `asyncapi-channel-message-completeness` (no generator magic, no implicit discovery).

**Scheduled-trigger channel** — one per domain, under `domains/{domain}/channels/`:

```yaml
address: '{project}.{domain}.jobs'
description: |
  Scheduled-trigger channel for the {domain} domain
messages:
  autoArchiveStaleOrdersJob:
    $ref: '../messages/AutoArchiveStaleOrdersJob.yaml'
x-domain: {domain}
x-channel-type: scheduled-trigger
```

---

## 4) Vendor Extensions Reference

### 4.1 Channel Extensions

#### `x-domain` (required on all channels)

The domain this channel belongs to. Must match the domain folder name. The active domain list is defined by the project's overlay (location is project-specific; the validator loads it at lint time).

```yaml
x-domain: order
```

**Type:** kebab-case string

#### `x-channel-type` (required on all channels)

```yaml
x-channel-type: event-topic
```

**Valid values:** `event-topic`, `scheduled-trigger`

### 4.2 Message Extensions

#### `x-message-category` (required on all messages)

```yaml
x-message-category: event
```

**Valid values:** `event`, `scheduledJob`

#### `x-label` (required on all messages)

Declares the Label segments used for message-bus routing. The runtime Label is exactly two segments: `{entity}.{action}` — tenancy moves to envelope ApplicationProperties (see §0.8).

```yaml
x-label:
  entity: Order
  action: Submitted
```

| Field | Required | Type | Description |
|-------|----------|------|-------------|
| `entity` | Yes | PascalCase string | Aggregate/entity name. MUST match a schema with `x-entity` in OpenAPI specs. |
| `action` | Yes | PascalCase past-tense verb | Action verb (e.g., `Created`, `Submitted`, `Archived`). Imperative verbs (`Create`, `Submit`) are not events — they are commands, which v2 architecture does not support. |

**Deriving entity and action from the message name:**
- Events: `OrderSubmitted` → entity: `Order`, action: `Submitted`
- Jobs: `AutoArchiveStaleOrdersJob` → entity: `Order`, action: `AutoArchiveStale`

The `x-label.entity` field **is** the aggregate link. There is no separate `x-source-aggregate` or `x-event.aggregateType` — the validator reads `x-label.entity` and confirms it matches a PascalCase aggregate schema in OpenAPI.

**Labels are public contract.** Once a label has been published to a topic that has live consumers, it cannot be renamed. To change semantics, mark the existing message `x-version.status: deprecated` with `replacedBy`, author the new message under the new label, and run both in parallel for the deprecation window.

#### `x-version` (required on all messages)

```yaml
x-version:
  current: 1
  status: stable
```

| Field | Required | Type | Values | Description |
|-------|----------|------|--------|-------------|
| `current` | Yes | integer | >= 1 | Current schema version number |
| `status` | Yes | string | `draft`, `stable`, `deprecated` | Lifecycle status |
| `deprecatedAt` | When `status: deprecated` | string | ISO date | When this version was deprecated |
| `replacedBy` | When `status: deprecated` | string | PascalCase | Successor message name |
| `removalDate` | No | string | ISO date | Optional target date for removing the deprecated version |

The same `x-version` shape is used across all three spec pillars (OpenAPI, AsyncAPI, Arazzo). Deprecation metadata lives inside `x-version`; there is no separate `x-deprecated` extension.

**Evolution rules:**

Within the same version (non-breaking):
- Add new **optional** properties
- Add new enum values (consumers must handle unknown values gracefully)
- Relax a constraint (e.g., increase maxLength)

Requires a **new version** (breaking):
- Remove or rename a property
- Change a property's type
- Make an optional property required
- Change the meaning of an existing property or enum value
- **Add a state-transition event whose `x-trigger-when` can match a write that today emits the entity's `*Updated`.** Bump `x-version.current` on that `*Updated` message (see below).

**A new transition event is a break on `*Updated`, not an addition.** Adding a message looks additive — consumers that don't want it won't subscribe. But under the mutual-exclusivity rule (§2.2, and *"`x-trigger-when`"* below), a write that matches the new event's predicate emits the transition event **instead of** `*Updated`. Any existing `*Updated` consumer that detects that transition itself — filtering on `before.status` / `after.status`, say, to catch `proposed → verified` — silently stops seeing it from that release on. Nothing errors, and `*Updated`'s schema and version are unchanged, so no tooling flags it; the gap surfaces in reconciliation, if at all.

So the version bump belongs on the message whose **emission set shrank** — `*Updated` — not only on the new event. While the entity's messages are still `x-version.status: draft`, adding the transition event is free; nothing is consuming them yet.

**Version lifecycle:**
1. `draft` — Schema is under development, not yet consumed in production
2. `stable` — Schema is in production; evolution rules apply
3. `deprecated` — Schema is being phased out; `replacedBy` must point to the successor

#### `x-scheduled-job` (required on `scheduledJob` messages)

```yaml
x-scheduled-job:
  cron: '0 2 * * 1'
  timezone: America/New_York
  overlap: skip
  scope: perTenant
```

| Field | Required | Type | Values | Description |
|-------|----------|------|--------|-------------|
| `cron` | Yes | string | Standard cron | Cron schedule expression |
| `timezone` | No | string | IANA timezone | Default: UTC |
| `overlap` | No | string | `skip`, `queue`, `cancelPrevious` | Default: `skip` |
| `scope` | No | string | `global`, `perTenant`, project-defined narrower scopes | Default: `perTenant` |

`host`, `placement` and `pool` are not keys of this block: from generator `0.24.0` they fail the parse with `ASYNC_FORBIDDEN_SCHEDULED_JOB_PLACEMENT`. Where a job runs is `workerPlacement.schedules` in the project file (`Project_File.md` §17.3).

The `scope` enum is project-tunable. Generator accepts arbitrary kebab/camelCase values and emits one job instance per scope row.

#### `x-partition-key` (optional, on events requiring ordered delivery)

```yaml
x-partition-key:
  property: orderId
  scope: aggregate
```

| Field | Required | Type | Values | Description |
|-------|----------|------|--------|-------------|
| `property` | Yes | camelCase string | — | Payload property used as partition key |
| `scope` | No | string | `aggregate`, `tenant`, project-defined narrower scopes | Default: `aggregate` |

**When to use ordered delivery:**
- State-change events for the same aggregate that must be applied in sequence
- Per-tenant batch operations with sequential guarantees

**When NOT to use:**
- Events consumed by idempotent, order-independent handlers
- Scheduled jobs (always dispatched in parallel)

**Impact on consumers:**
- The receiving operation's `x-subscription` should set `requiresSession: true`
- The transport uses the partition key as the session ID, guaranteeing FIFO within a session
- Concurrency is limited to one message per session (multiple sessions process in parallel)

#### `x-trigger-when` (required on state-transition messages, forbidden on `*Created`/`*Updated`/`*Deleted`)

Pure boolean predicate over `Before`/`After` snapshot fields. On the generated C# update and replace paths, the service evaluates it against `EntityEntry.OriginalValues` and `EntityEntry.CurrentValues` before `SaveChangesAsync`; on a match, the transition event fires AND the corresponding `*Updated` is suppressed (mutual exclusivity).

**The predicate gates emission only where generated code evaluates it:**

| How the event is triggered | Is the predicate enforced? |
|---|---|
| Auto mode, generated C# update or replace | Yes |
| `x-trigger-mode: explicit` (C#) | No. The generated method persists and emits; satisfying the predicate is the caller's precondition |
| Hand-written lifecycle action | No. The generator emits nothing, so your code decides |
| Generated Python `emit_<event>` | Yes. It returns `None` when the predicate is false |

So do not read a predicate as a guarantee on a hand-written or explicit path. **Do not write a predicate over `updatedAt` or `createdAt`:** an audit stamp moves on nearly every write, so it says nothing about the transition. `validate` warns with `ASYNC_TRIGGER_WHEN_AUDIT_FIELD`.

```yaml
x-trigger-when: "After.status == 'archived' && Before.status != 'archived'"
```

See `Vendor_Extensions.md §12.2` for the full predicate grammar (allowed constructs, forbidden constructs, error message format from the Specfuse type-checker).

**Two enforcement surfaces:** Spectral catches authoring-time syntax violations (`specfuse-async-trigger-when-coherence`); Specfuse type-checks against the snapshot at build time (unknown fields, type mismatches, invalid enum literals).

#### `x-envelope-promote` (optional on snapshot field schemas)

Marks a snapshot scalar property that should also be stamped as an envelope ApplicationProperty so subscription filters can target it without inspecting the payload.

```yaml
# In NotificationJobSnapshot.yaml
properties:
  channel:
    type: string
    enum: [email, sms, push]
    x-envelope-promote: true
```

The dispatcher reads the promoted value from the snapshot and stamps `message.ApplicationProperties[channel] = "email"` on the outbound message. Subscribers reference the promoted header via `x-subscription.requiredHeaders` (see §4.3). Total promoted-header bytes per message MUST stay ≤ 1 KB.

#### `x-snapshot-size-acknowledged` (opt-in, on snapshot files only)

Boolean. Waives the soft size warning when a snapshot exceeds the cap (default 25 scalar fields). Records an explicit team decision that the size is intentional.

```yaml
# At the root of TenantSettingsSnapshot.yaml
x-snapshot-size-acknowledged: true
```

#### `x-snapshot-pii-acknowledged` (required on snapshot files that include classified or encrypted fields)

Per-field justification block listing properties the snapshot intentionally retains whose source entity field carries `x-classification` `pii`, `sensitive`, `confidential` or `financial`, or is stored `x-protection.atRest: encrypted`. Without an entry, the generator's `validate` reports `ASYNC_SNAPSHOT_PII_UNACKNOWLEDGED` (WARNING) for a classified field and `ASYNC_SNAPSHOT_ENCRYPTED_FIELD_UNACKNOWLEDGED` (ERROR) for an encrypted one. `credential` and `cardholder` fields cannot be acknowledged into a snapshot at all (§2.3).

```yaml
# At the root of CustomerSnapshot.yaml
x-snapshot-pii-acknowledged:
  email: "invitation worker needs recipient address"
  phone: "SMS notification worker dispatches via the SMS provider"
```

Each entry must carry a justification ≥ 20 chars. The acknowledgement is reviewed at PR time; the justification surfaces in generated audit logs.

**Use the map form. A bare list is not an acknowledgement.** `x-snapshot-pii-acknowledged: [email, phone]` records *that* a field was acknowledged and nothing about *why*, and the kit's `specfuse-async-snapshot-guardrails` reports it — at WARNING, so it does not block generation, but the justification is the point of the declaration.

From generator 0.9.0 the difference shows up in a document somebody reads. The `dataProtectionAudit` artifact (`Project_File.md` §11.5) builds its *"why each acknowledged disclosure was accepted"* list from the map form only. A field acknowledged in list form appears in the egress table as acknowledged and is then **missing from the justification list** — which is the shape of a decision nobody wrote down. A classified field reaching a snapshot with no acknowledgement at all is reported as a finding in the same section.

> **Which tool checks what (measured on generator `0.18.0`).** Whether a classified field is acknowledged depends on the source entity in the OpenAPI document, so only the generator checks it. On a copy of `examples/hello-orders` with `CustomerSnapshot`'s acknowledgement removed, `validate` reports `ASYNC_SNAPSHOT_PII_UNACKNOWLEDGED` for `firstName`, `lastName` and `email`. It is a WARNING, so `validate` still reports `PASSED`. The kit's Spectral `specfuse-async-snapshot-guardrails` checks only the acknowledgement's shape and targets (§2.3). On `0.9.0` the generator reported nothing in the same experiment; read a pre-`0.18.0` clean `validate` with that in mind. CI's `example-regen` repeats the experiment on every run.

### 4.3 Operation Extensions

#### `x-worker` (required on `receive` operations and `run-*` scheduled jobs)

Behavioral contract and runtime configuration for the handler. Language-specific details (class name, namespace, file location) are NOT part of the spec — the generator derives them.

**`x-worker` is required on operations that ARE workers — i.e., operations that the code generator scaffolds as standalone handler classes:**
- `on-*` operations (`action: receive`) — event handlers
- `run-*` operations (`action: send`) — cron-triggered scheduled job dispatchers

**`x-worker` is FORBIDDEN on `emit-*` operations.** An `emit-*` operation is a publishing declaration, not a worker. It declares that a message exists on the bus and binds it to its channel; it names no producer. The generator wires the publish call into each operation that declares the event in its own `x-emits` — an `on-*` worker, a `run-*` job, or an OpenAPI write operation — and does not create a separate class for the `emit-*` itself. See §0.4.

```yaml
x-worker:
  name: order-enrichment
  idempotent: true
  inboxDedup: true
  concurrency: 5
  timeout: 30s
  settingsPrefix: OE
  tunables:
    - name: enrichment_batch_size
      type: int
      default: 10
```

| Field | Required | Type | Description |
|-------|----------|------|-------------|
| `name` | No | kebab-case string | Overrides the worker identity stem derived from the operation key. Controls folder name, handler class name, worker class name, settings class name, and module/package name. Default: when absent, the stem is derived by stripping the operation prefix (`on-`/`run-`/`emit-`) from the operation key. |
| `idempotent` | No | boolean | Default: `true`. Whether processing the same message twice produces the same outcome. |
| `inboxDedup` | No | boolean | Default: `true`. When `true`, the generated handler base inserts an inbox-claim row keyed on `(eventId, handlerName)` before invoking the handler's typed `Handle<Event>Async` method. From generator `0.20.0` the Python AI workers honour it too: an `x-ai` worker with `inboxDedup` true (the default) claims `(eventId, "ai-worker:<operationId>")` in `EventInbox` and skips a redelivered event. Set `false` only for handlers with no DB writes and no externally-visible side effects (cache invalidator, metrics emitter). Coherence with `idempotent` and the operation's delivery-trait `guarantee` is enforced by `specfuse-async-worker-inbox-dedup-coherence`. |
| `concurrency` | No | integer | Default: `1`. Max concurrent handler instances. |
| `timeout` | No | string (duration) | Hard execution cap (e.g., `30s`, `5m`). Default: `30s`. From generator `0.21.0`, a C# handler or scheduled job that runs past it throws `TimeoutException`, so the message is retried instead of dead-lettered on its first attempt. On Azure Functions, keep it at 240 s or less (`WORKER_TIMEOUT_EXCEEDS_FUNCTIONS_LOCK_RENEWAL`, below). |
| `settingsPrefix` | No | string | Overrides the auto-derived environment-variable prefix for the worker's generated settings class. Default: first letter of each kebab segment of `x-worker.name` (or the derived stem), uppercased (e.g., `order-enrichment` → `OE`). Only set when the auto-derived prefix conflicts with another worker. |
| `tunables` | No | array of objects | Worker-specific configuration fields emitted as typed fields on the generated settings class. Each field becomes an environment-variable-configurable setting prefixed with the worker's env prefix (e.g., `OE_ENRICHMENT_BATCH_SIZE=10`). See schema below. |

**A C# worker receives its event as the generated record.** The generated handler base has one `Handle<Event>Async(EventEnvelope, <Event>, CancellationToken)` method per subscribed message. It deserializes the body into the event record and dispatches by label. An unsubscribed label, a subscribed label whose body has no generated type, and a malformed body are each dead-lettered as a `NonTransientException`. A dead-lettered message carries a `DeadLetterReason` and `DeadLetterErrorDescription`. A worker write that supplies no `If-Match` throws `IfMatchRequiredException` (a `PreconditionFailedException`, so HTTP still answers `412`), which is dead-lettered on the first attempt instead of being retried up to `MaxDeliveryCount`.

**From generator `0.20.0` every typed `Handle<Event>Async` is `abstract`, and `HandleCoreAsync` is removed (breaking, `clabonte/generator#2831`).** At `0.19.0` a typed method left un-overridden dead-lettered every delivery of that event at run time, and the raw-body `HandleCoreAsync(EventEnvelope, JsonElement, CancellationToken)` override still compiled and worked. Now a handler that leaves a subscribed event unhandled fails to compile (CS0534), and an `override` of `HandleCoreAsync` fails with CS0115. **Migration:** override `Handle<Event>Async` for every message in the operation's `messages:` list, and move a raw-body override's logic into those typed overrides, which receive the body already deserialized. The spec side follows: list in `messages:` only the events the worker really handles, because each one is now a method the component must write. The `TestableHandleCore(EventEnvelope, JsonElement, CancellationToken)` test seam stays and runs the same typed dispatch.

**Lock renewal on Azure Functions (generator `0.21.0`).** The Functions host renews a message lock for five minutes whatever `timeout` says, and the lock lapses 60 s after its last renewal. A topic worker kept on Functions with a `timeout` above 240 s can lose its lock while its handler still runs, and the broker redelivers a message that is still being handled. Project-level `validate` reports each such worker as `WORKER_TIMEOUT_EXCEEDS_FUNCTIONS_LOCK_RENEWAL` (WARNING) whenever a C# group registers `azureFunctionTopicTrigger`. Fix it in the project file, not the spec: place the worker on `genericHost` (`Project_File.md` §17), which renews for `timeout` + 130 s, or lower the `timeout`.

**`tunables[]` entry schema:**

| Field | Required | Type | Description |
|-------|----------|------|-------------|
| `name` | Yes | snake_case string | Field name on the generated settings class (e.g., `enrichment_batch_size`). |
| `type` | No | string | One of `int`, `float`, `bool`, `str`. Default: `str`. |
| `default` | No | any | Default value. Omit to declare the field as required (no default; must be supplied via environment). |

**When to use `name`:** the operation key describes *what event triggers the worker* (e.g., `on-customer-created`), while `x-worker.name` describes *what the worker does* (e.g., `customer-profile-setup`). Set `name` when the two diverge — for example, when a single trigger event fans out to a worker whose purpose is better expressed by its downstream responsibility.

**When to use `settingsPrefix`:** only when the auto-derived prefix would collide with another worker's prefix (for example, two workers whose kebab-segment initials produce the same acronym). Otherwise leave it unset — the generator's derivation rule keeps prefixes predictable.

**When to use `tunables`:** declare configuration knobs the worker needs at runtime that are not part of the event payload — thresholds, limits, feature toggles, external-service parameters. They appear on the generated settings class and are overridable via environment variables at deploy time.

**What's NOT here and why:**
- `type` — derived from the operation's `action` (`send`/`receive`) and the channel's `x-channel-type`
- `handlerName` — derived from the operation key (or `name` when set) by the generator
- `namespace` — language-specific; derived from `x-domain` using the generator's convention

`name` is NOT a replacement for the forbidden subfields above. It only controls the identity stem; `type`, `handlerName`, and `namespace` remain fully derived by the generator.

#### `x-emits` (on `on-*` receive operations that publish events)

Links a receive operation to the `emit-*` send operations it publishes on completion. Uses the same `{Entity}.{Action}` format as OpenAPI `x-emits`, matching the emitted message's `x-label`.

```yaml
# on-customer-created.yaml (receive operation)
x-emits:
  - event: CustomerProfile.Enriched
    description: Published when AI-driven profile enrichment finishes
```

| Field | Required | Type | Description |
|-------|----------|------|-------------|
| `event` | Yes | string | `{Entity}.{Action}` matching the emitted message's `x-label` |
| `description` | No | string | Brief explanation of when/why this event is published |

**Rules:**
- Required on every `on-*` receive operation that publishes events via `emit-*` send operations
- The generator uses `x-emits` to wire publish calls into the handler class
- The cross-spec validator resolves `x-emits` entries to their matching `emit-*` operations via `x-label` matching
- `run-*` scheduled jobs declare `x-emits` only for events they publish besides their trigger message (§6.3)
- An `on-*` worker whose `x-emits` names an event it also subscribes to is `ASYNC_WORKER_SELF_TRIGGER` (WARNING, generator `0.16.0`). On a shared topic it is handed its own output and runs again. A deliberate converging loop is legitimate; say in the operation's `description` what makes it terminate.

#### `x-subscription` (required on `receive` operations from `event-topic` channels)

```yaml
x-subscription:
  name: on-order-submitted           # MUST equal the operation file stem
  requiredHeaders:                   # Optional: declarative header equality, AND-merged with the derived label filter
    channel: email
  maxDeliveryCount: 10
  lockDuration: 30s
  requiresSession: false
```

| Field | Required | Type | Description |
|-------|----------|------|-------------|
| `name` | Yes | kebab-case string, at most 50 characters | MUST equal the operation file name minus `.yaml`. Validated by `specfuse-async-subscription-name-mismatch`. Service Bus refuses a longer name; from generator `0.31.0` `validate` reports it as `SERVICE_BUS_SUBSCRIPTION_NAME_TOO_LONG` (ERROR), where only generation did before (`clabonte/generator#3859`). Shorten the file stem and the name together. |
| `requiredHeaders` | No | object | Declarative envelope-header equality map. Each `(key, value)` becomes `AND user.{key} = '{value}'` in the generated filter. Keys must be camelCase ApplicationProperty names that the universal envelope (`tenantId`, `aggregateType`, `eventId`, etc.) or `x-envelope-promote` declarations actually publish. |
| `filterOverride` | No | string | Raw SQL filter string. Mutually exclusive with `requiredHeaders`. Requires a `description` justification ≥ 40 chars on the operation explaining why derivation is insufficient. At most 1024 characters: from generator `0.21.0` a longer one is `ASYNC_SUBSCRIPTION_FILTER_TOO_LONG` (ERROR), below. |
| `maxDeliveryCount` | No | integer | Max delivery attempts before dead-lettering. Default: `10`. **Parsed, not applied** by the generated C# runtime (below). |
| `lockDuration` | No | string (duration) | Lock duration during processing. Default: `30s`. **Parsed, not applied** by the generated C# runtime (below). |
| `requiresSession` | No | boolean | Set to `true` when the referenced message has `x-partition-key`. Default: `false` |

**The legacy authored `filter` field is forbidden.** Filters are derived from the operation's `messages:` list — Spectral rejects any operation declaring `filter` directly.

**Rules:**
- `x-subscription` is required on all `receive` operations from `event-topic` channels
- `x-subscription` is NOT used on scheduled-trigger channels (no transport subscription)
- The subscription name MUST equal the operation's file stem (renaming is the only remediation)
- `requiredHeaders` and `filterOverride` are mutually exclusive

**The generated C# runtime sets the delivery settings itself.** From generator `0.20.0` the generated provisioning (`ServiceBusSubscriptionProvisioner`, called by the Functions boot path and by the generic host's `provision` command) sets `MaxDeliveryCount` to 13 and `LockDuration` to 1 minute on every subscription it provisions, new or existing, whatever `maxDeliveryCount` and `lockDuration` say. The code, not the broker, dead-letters a message that exhausts its retries, after waiting its backoff (1 s up to 120 s) between attempts. Neither `0.19.0` nor `0.21.0` reads the two spec keys into generated code. Treat them as documentation of intent.

**A filter longer than 1024 characters (generator `0.21.0`).** Service Bus rejects a rule whose SQL is longer than 1024 characters. A derived label filter that long is now split, in label order, into as few rules as fit (`<filterName>`, `<filterName>-2`, …), each AND-merged with `requiredHeaders`; provisioning creates, updates and deletes the split rules. A filter that fits emits exactly what it did before. A `filterOverride` is emitted verbatim and cannot be split, so one over 1024 characters is `ASYNC_SUBSCRIPTION_FILTER_TOO_LONG` (ERROR) at `validate`, and generation fails with the same code. **Fix:** shorten the override, or drop it and let the filter derive from `messages:`. Through `0.20.0` such a filter generated, and `provision` failed with "The argument 'sqlExpression' cannot exceed 1024 characters", leaving the worker on its previous rule.

**Three filter modes:**

| Mode | Author writes | Generator emits |
|---|---|---|
| **Derived (default)** | `messages: [E1.Created.yaml, E2.Updated.yaml]` only | `sys.Label = 'E1.Created' OR sys.Label = 'E2.Updated'` |
| **`requiredHeaders`** | `messages:` list + `requiredHeaders: { channel: email }` | `<derived> AND user.channel = 'email'` |
| **`filterOverride`** | Raw SQL + `description` justification | The override verbatim |

**Filter patterns the generator will produce:**

| Subscriber shape | What you write | Resulting filter |
|---|---|---|
| Single-action subscriber | `messages: [OrderSubmitted.yaml]` | `sys.Label = 'Order.Submitted'` |
| Wildcard-all-actions on one entity | `messages: [*.yaml for that entity]` (or `filterOverride: "sys.Label LIKE 'Order.%'"`) | `sys.Label LIKE 'Order.%'` |
| Multi-entity subscriber | `messages:` list spanning entities | `sys.Label LIKE 'Customer.%' OR sys.Label LIKE 'Order.%' OR ...` |
| Tenant-scoped subscriber | `messages:` list + `requiredHeaders: { tenantId: '<guid>' }` | `<derived> AND user.tenantId = '<guid>'` |
| Channel-aware subscriber (uses `x-envelope-promote`) | `messages: [NotificationJobCreated.yaml]` + `requiredHeaders: { channel: email }` | `sys.Label = 'NotificationJob.Created' AND user.channel = 'email'` |

**Multi-entity subscribers compose an OR chain** — there is no shorter form. Keep under the cap in §4.5.

#### `x-observability` (recommended on all async operations)

```yaml
x-observability:
  criticality: high
  sla:
    maxProcessingTime: 5s
    maxAge: 60s
  metrics:
    - orderEnrichmentDuration
  alertOnDlq: true
  tracing: full
```

| Field | Required | Type | Values | Description |
|-------|----------|------|--------|-------------|
| `criticality` | Yes | string | `low`, `medium`, `high`, `critical` | Business impact if this worker fails |
| `sla` | No | object | See below | Processing SLA thresholds |
| `sla.maxProcessingTime` | No | string (duration) | — | Alert if a single message takes longer |
| `sla.maxAge` | No | string (duration) | — | Alert if a message sits in the queue longer than this before pickup |
| `metrics` | No | array | camelCase strings | Custom business metrics to emit |
| `alertOnDlq` | No | boolean | Default: `true` | Whether DLQ arrivals trigger alerts |
| `tracing` | No | string | `full`, `minimal`, `none` | OpenTelemetry span detail. Default: `full` |

**Criticality levels** (standard four-level severity matching alerting infrastructure conventions):

| Level | Meaning | Alerting |
|-------|---------|----------|
| `critical` | System unusable if this worker fails | Page on-call immediately |
| `high` | Core feature degraded | Alert within 5 minutes |
| `medium` | Non-core feature affected | Alert within 30 minutes |
| `low` | Cosmetic or deferrable impact | Daily digest |

The legacy value `normal` (used in early v2 specs) is no longer accepted — migrate to `medium`.

**Relationship with `x-worker.timeout`:** `timeout` is the hard cap (kill the handler); `sla.maxProcessingTime` is the soft warning target. The timeout should always be >= the SLA.

#### `x-ai` (on operations requiring AI/LLM capabilities)

Identifies workers that use AI/LLM functionality. Determines which code generation template is used and what AI infrastructure is wired up.

```yaml
x-ai:
  enabled: true
  task: recommendation
  model: claude-sonnet
  promptTemplate: order/enrich-order
  capabilities:
    - structuredOutput
    - toolUse
  estimatedTokens:
    input: 8000
    output: 3000
  maxLatency: 30s
  fallback: queue
  entities:
    reads: [Order, Customer]
    creates: [OrderRecommendation]
    updates: [Order]
  dataHandling:
    personalData: true
    providerRegion: CA
```

| Field | Required | Type | Description |
|-------|----------|------|-------------|
| `enabled` | Yes | boolean | `true` to mark as AI-powered |
| `task` | Yes | string | One of: `generation`, `classification`, `extraction`, `summarization`, `analysis`, `translation`, `validation`, `recommendation` |
| `entities` | When `enabled: true` | object | Declares every entity the worker reads/writes (see below) |
| `dataHandling` | Recommended when the worker reads or creates personal data | object | Whether the worker processes personal data, and where its LLM provider must run (see below). Generator `0.16.0` |
| `model` | No | string | Preferred model (informational) |
| `promptTemplate` | No | string | Path relative to `prompts/` |
| `capabilities` | No | array | One or more of: `structuredOutput`, `toolUse`, `rag`, `vision`, `streaming`, `multiTurn`, `batchProcessing`. **Informational, read by nothing** — `streaming` and `multiTurn` generate no streaming transport or conversation state |
| `estimatedTokens` | No | object | `{input, output}` |
| `maxLatency` | No | string (duration) | Max acceptable latency for the AI call |
| `fallback` | No | string | `skip`, `queue`, `default`. Default: `queue` |

**`entities` field:**

Declares the complete data surface of the AI worker for cross-spec validation and audit. Each entity name must be PascalCase and match a schema with `x-entity` in OpenAPI.

| Sub-field | Type | Description |
|-----------|------|-------------|
| `reads` | string[] | Entities the worker reads for context. Each must have `aiAccess.operations` containing `read`. |
| `creates` | string[] | Entities the worker creates. Each must have `aiAccess.operations` containing `create`. |
| `updates` | string[] | Entities the worker modifies. Each must have `aiAccess.operations` containing `update`. |
| `deletes` | string[] | Entities the worker deletes. Each must have `aiAccess.operations` containing `delete`. |

At least one of the four arrays must be non-empty. The trigger entity (from the incoming message's `x-label.entity`) must appear in at least `reads`. The code generator validates each entity against its `aiAccess` in the OpenAPI spec and fails the build on mismatches.

**`dataHandling` field** (generator `0.16.0`):

Declares whether the worker sends personal data to an LLM provider, and the country that provider must run in. Set it on every worker that reads or creates an entity holding personal data, for example any entity with a classified property (`Vendor_Extensions.md` §1.5).

| Sub-field | Type | Description |
|-----------|------|-------------|
| `personalData` | boolean | `true` when the worker processes personal information. |
| `providerRegion` | string | ISO 3166-1 alpha-2 country code (`CA`, `US`, `FR`) the LLM provider must run in. Write it in upper case. The generator accepts lower case and upper-cases it; anything other than two letters is `INVALID_EXTENSION_VALUE` (ERROR). |

What the generator does with it:

- **`validate`** warns `AI_PERSONAL_DATA_REGION_MISSING` when `personalData: true` is declared without `providerRegion`.
- **The generated Python worker** carries the declaration as `ClassVar`s on its `*Settings` class (`personal_data`, `required_provider_region`), which no environment variable can override. `BaseWorkerSettings` gains `primary_provider_region` and `fallback_provider_region`, set at deploy time through `<PREFIX>_PRIMARY_PROVIDER_REGION` and `<PREFIX>_FALLBACK_PROVIDER_REGION`.
- **The model is a deploy-time setting, and it is required (generator `0.20.0`, breaking at run time).** `x-ai.model` is informational, so the generated settings name no model: `primary_model` has no default and is read from `<PREFIX>_PRIMARY_MODEL`, where `<PREFIX>` is `x-worker.settingsPrefix` or its derived default. Through `0.19.0` it defaulted to `claude-sonnet-4-6`, so a deploy that forgot the variable ran a model nobody chose. A worker started without it now fails at settings construction with pydantic's `primary_model Field required`. Set it in every environment that runs the worker, local `.env.local` included.
- **When a region is declared, the worker refuses to start** if the configured primary region is unset or differs. The same applies to the fallback region when a `fallback_model` is configured. **Set the deploy-time variables before you regenerate with a region.** Otherwise the worker that declares it stops starting.

> **What this does not check.** The generator compares the configured region with the declared one. It cannot see where an endpoint actually runs, so a provider configured as `CA` that runs elsewhere passes. The declaration is evidence for a residency promise, not proof of it.

Whether `dataHandling` is *required* is a project decision. The kit's `specfuse-async-ai-personal-data-region` (warn) catches the missing region, and `specfuse-async-ai-data-handling-shape` (error) checks the shape. Neither requires the block itself. A project that has made a residency promise, for example in a published privacy policy, should require it on every `enabled: true` worker in its overlay, at error.

**Only the four keys above are read by the generator.** `enabled`, `task`, `entities` and `dataHandling` are the keys `extensions --format json` lists. `model`, `promptTemplate`, `capabilities`, `estimatedTokens`, `maxLatency` and `fallback` are informational: the parser ignores them. The kit's `specfuse-async-ai-shape` (warn) accepts these ten keys and flags any other key. A misspelt `datahandling` would otherwise lint clean, and the worker would start with no region check.

The code generator uses `x-ai` to decide whether the worker needs AI infrastructure (prompt management, structured-output validation, token budgeting). The target language is chosen by the generator, not the spec.

**`entities` also shapes the generated Python worker's Repository Protocol** (`_generated/protocols.py`): one async method per entity the worker creates, updates or deletes. From generator `0.15.0` those methods have the same shapes as the generated aggregate repository's (`clabonte/generator#2480`), so a worker whose writes all land on one aggregate can pass that repository where the Protocol is expected, with no adapter. A create is `add_<entity>(entity) -> <Entity>` (was `create_<entity>(*, entity_id, **fields) -> None`). An update is `update_<entity>(entity_id, **changes) -> <Entity>`, with `entity_id` positional and snake_case attribute names (was keyword-only `entity_id` and camelCase fields, returning `None`). A delete takes `entity_id` positionally. `protocols.py` now imports the ORM row class of each created or updated entity, and the `InMemory<Worker>Repository` test stub follows the same shapes. **Python migration:** a hand-written adapter that implements `create_*` or keyword-only `update_*`, and every handler call site, moves to the new names and signatures.

### 4.4 Delivery Traits

#### `x-delivery` (on operation traits)

Applied via operation traits in `async-common/operation-traits/common.yaml`. Workers reference a trait to pick up delivery guarantees.

```yaml
x-delivery:
  guarantee: atLeastOnce
  maxRetries: 5
  retryBackoff: exponential
  deadLetterOnFailure: true
```

| Field | Required | Type | Values | Description |
|-------|----------|------|--------|-------------|
| `guarantee` | Yes | string | `atLeastOnce`, `atMostOnce`, `exactlyOnce` | Delivery guarantee |
| `maxRetries` | No | integer | — | Default: `3` |
| `retryBackoff` | No | string | `linear`, `exponential` | Retry strategy |
| `deadLetterOnFailure` | No | boolean | — | Default: `true` |

---

### 4.5 Mitigation Rules (Single Shared Topic)

The single shared event topic (§1.5, §3.2) is the system's default. It concentrates routing into the `Label` convention + subscription filters. The following rules guard the corners that concentration would otherwise expose. They are mandatory; each has a specific enforcement surface (handbook, Spectral, cross-spec validator, generator, runtime).

| # | Rule | Enforcement |
|---|------|-------------|
| 1 | Session-ID namespacing | Generator (Specfuse) |
| 2 | Subscription filter entity-pattern cap (≤10) | Spectral + Specfuse |
| 3 | Per-subscription DLQ alerting | Handbook + runtime config |
| 4 | `x-label.entity` ↔ OpenAPI `x-entity` 1:1 | Cross-spec validator (blocking) |
| 5 | Sharding escape hatch documented | Handbook (§3.2) |
| 6 | Scheduled-trigger exemption | Handbook (§0.7, §3.2, §3.3) |
| 7 | Post-bundle reference validation | Bundle step + Specfuse |
| 8 | Telemetry dimension tagging | Generator (Specfuse) |

#### 4.5.1 Session-ID namespacing under `x-partition-key`

Pub-sub transport sessions are scoped to a topic. With every aggregate publishing to the one shared topic, two messages with the same raw partition-key value but different entities (e.g., an `Order` whose `orderId` happens to collide with a `Refund`'s `refundId` — unlikely with UUIDs, guaranteed with any integer-like key) would serialize into the same session and tank throughput.

When a message declares `x-partition-key`, the generator MUST prefix the runtime session ID with `{x-label.entity}:`. For example, a message with `x-label.entity: Order` and `x-partition-key.property: orderId` publishes with:

```
SessionId = "Order:{orderId}"
```

Consumers using `requiresSession: true` see the same prefixed session IDs. Authors do not write the prefix in the spec — it is an artifact of the generator and documented here for contract clarity.

#### 4.5.2 Subscription filter entity-pattern cap

The effective filter on a subscription (derived from the operation's `messages:` list, plus any `requiredHeaders` / `filterOverride`) may reference **at most 10 distinct entity patterns** — counted as distinct `sys.Label = '<Entity>.'` clauses in the derived OR-chain or distinct `LIKE '<Entity>.` prefixes inside a `filterOverride`. More than 10 is a smell: the worker is probably doing too much and should be split along a natural seam. The cap also keeps filters short. Service Bus accepts at most 1024 characters per rule; from generator `0.21.0` a longer derived filter is split across rules, and a longer `filterOverride` is an ERROR (§4.3, `x-subscription`).

Recall that authors do NOT write a raw `filter` field directly (forbidden — see §4.3); the rule operates on the derived filter the generator produces.

Enforced by Spectral rule `asyncapi-subscription-filter-entity-cap` (error severity) and mirrored in the Specfuse validator.

**Notification fan-in has two stages, and stage 1 is split by area.** A project with a notification domain gains a notifiable event with almost every feature, so a single `on-notifiable-event` worker reaches this cap sooner or later. Splitting it then, around the one event that tipped it over, gives a series of one-off workers. Plan the seam from the start:

- **Stage 1: one notify worker per business area** (`on-{area}-notify`). It subscribes to that area's notifiable events and turns each into `NotificationJob` rows. A new notifiable event joins its area's worker, or a new area gets a new `on-{area}-notify`. Never add a catch-all worker.
- **Stage 2: one dispatcher per channel**, unchanged: each subscribes to `NotificationJob.Created` with `requiredHeaders: { channel: <X> }` (§0.8, decision 3).
- Rules that apply to every notification, such as recipient fan-out, rendering or expiry, are repeated in each stage-1 worker's description, since no shared handler holds them.

Area workers are worth having even below the cap: each gets its own DLQ, retry budget and owner.

**Moving a message between workers, or renaming a worker, leaves the old subscription running.** The generated C# Service Bus provisioning creates a subscription only when it is missing and never deletes one. After a split, the old subscription keeps matching its messages with no handler left to read them, so they pile up until they expire or fill the subscription's quota. Someone has to delete it by hand. Plan every split together with that operations step. `clabonte/generator#2790` (open) proposes one correlation-filter rule per label instead of a single OR-ed SQL filter. That would change how the cap is counted, not this advice.

#### 4.5.3 Per-subscription DLQ alerting

Because every topic has only one address (`{project}.events`), topic-level DLQ alerts are meaningless — every failure across every worker would fire the same alert. Alerting MUST be configured per-subscription.

- `x-observability.alertOnDlq: true` (the default) applies to the subscription named on `x-subscription.name`.
- Dashboards and runbooks must key on subscription name, not topic name.
- A DLQ alert for subscription `on-notification-job-dispatch-push` is meaningful; a DLQ alert for topic `{project}.events` is noise.

#### 4.5.4 `x-label.entity` ↔ OpenAPI `x-entity` 1:1 (blocking)

With the `Label` as the only router, entity-name collisions silently misroute messages. The cross-spec validator treats the following as a **blocking error** (not a warning):

- An `x-label.entity` that has zero matching `x-entity` schemas in OpenAPI
- An `x-label.entity` that matches more than one `x-entity` schema (two domains defining the same aggregate name)

This check runs on every validation invocation and fails the build. Renaming is the only remediation; there is no allowlist.

#### 4.5.5 Sharding escape hatch

The single-topic decision is deliberate and reversible. Payload shape, `x-label` format, subscription filter syntax, and operation structure are all transport-agnostic. If operational evidence (throughput, blast-radius isolation, regulatory boundary) justifies splitting, see §3.2 for the migration recipe. Splitting MUST NOT be done preemptively.

#### 4.5.6 Scheduled-trigger exemption

§0.7, §3.2, and §3.3 exempt `scheduled-trigger` channels from the single-topic rule. Cron-triggered channels carry no transport semantics — their address is a logical identifier. Grouping them per domain keeps the file tree ergonomic without changing runtime behavior.

#### 4.5.7 Post-bundle reference validation

In addition to the authoring-time Spectral rule, the bundled AsyncAPI document (output of the project's `bundle-async-spec` step) is re-validated by Specfuse: every `messages: [$ref: ...]` entry on every operation MUST resolve to a message declared in that operation's bound channel's `messages` map. A dangling reference fails the code generation build. This belt-and-suspenders catches the case where Spectral is skipped, misconfigured, or an authored workaround slips past it.

#### 4.5.8 Telemetry dimension tagging

Per-topic observability is useless when everyone shares one topic. The generator MUST tag every publish and receive span with OpenTelemetry attributes derived from the message's `x-label`:

- `event.entity` — the `x-label.entity` value
- `event.action` — the `x-label.action` value

Metrics emitted by the generator (publish count, receive count, handler duration, DLQ rate) MUST carry the same two labels as Prometheus dimensions. Dashboards slice on these dimensions, not on topic name. Projects may apply a custom prefix to the attribute names (e.g., `{project}.event.entity`) via the generator's configuration; the unprefixed form is the default. This is a generator-side contract; authors do not configure it per operation.

---

## 5) Patterns Catalog

### 5.1 Event Notification Pattern

The default pattern. An API operation changes state and emits a domain event. One or more handlers react asynchronously. Each handler does its own work directly — no intermediate dispatch layer.

```
[API] POST /orders/{id}/submit
  └─ emits → Order.Submitted (event-topic)
       ├─ handler 1 → reserves inventory (does the work)
       ├─ handler 2 → sends confirmation notifications
       └─ handler 3 → updates dashboard metrics
```

Each handler is an `on-*` operation with `action: receive` and `x-subscription` on the topic.

**When to use:** whenever an API operation has side effects that can happen asynchronously.

### 5.2 Scheduled Job Fan-Out (Default for All Scheduled Work)

A cron timer triggers a **thin dispatcher**. The dispatcher queries for work items and publishes one event per item. Separate subscribers handle each event independently with their own retry and DLQ.

```
CRON: '0 2 * * 1' (weekly Monday 2 AM)
  └─ triggers → AutoArchiveStaleOrdersJob (thin dispatcher, action: send)
       ├─ queries DB → finds N stale orders
       └─ publishes N × Order.ArchiveRequested (one per order)
            └─ each → subscriber that archives the order (action: receive)
                 ├─ success → order archived (optionally emits Order.Archived)
                 └─ failure → DLQ (isolated, individually retryable)
```

**Scheduled jobs use `action: send`** because they are not receiving messages — they are independently triggered by a cron timer and their primary purpose is publishing events to a topic. The `x-scheduled-job` extension on their message carries the cron expression. Unlike `emit-*` declarations, `run-*` operations ARE workers and require `x-worker`.

**The job handler MUST:**
1. Query the database to identify work items matching its criteria
2. Publish one event per work item to its channel
3. Complete quickly (its timeout should reflect query + publish, not processing)

**The subscriber MUST:**
1. Process exactly one work item per event
2. Be idempotent
3. Have its own retry policy, DLQ, and observability

**Benefits over inline processing:**
- Failure archiving order #47 doesn't block orders #48–#200
- Failed items are individually visible in the DLQ with full context
- Subscribers can run with high concurrency (e.g., `concurrency: 10`)
- Each work item has its own retry cycle and metrics

**When the narrow exception applies:** jobs producing a single output (snapshot, view refresh, aggregate recompute) that have no per-item semantics may do the work directly. When in doubt, default to fan-out and ask.

### 5.3 Event-Carried State Transfer

An event carries enough state for consumers to update their local projections without querying the source service. In v2.1 this is realized via the snapshot model (§2.3): every event carries the appropriate `before`/`after` snapshot for its action class, and consumers compute deltas locally.

```
CustomerUpdated event payload:
  - customerId
  - before: CustomerSnapshot   # entity state before the save
  - after:  CustomerSnapshot   # entity state after the save
```

Consumers compute deltas from `(before, after)` rather than receiving a hand-curated `changedFields` map.

**When to use:** when consumers maintain read models of data from other domains. The snapshot model gives them everything they need without round-trips. Bandwidth is managed via snapshot guardrails (size cap, PII acknowledgement) — see §2.3.

> **Note**: earlier v2 guidance recommended hand-curated payloads with `changedFields`/`currentValues` and explicitly warned against embedding the full aggregate. v2.1 supersedes that policy in favor of snapshots — see §0.9.

### 5.4 Outbox Pattern (Infrastructure)

The outbox pattern ensures reliable event publishing alongside database transactions. This is an **infrastructure concern** not explicitly defined in specs, but the design supports it:

- Event payloads are serializable to JSON
- Each event includes aggregate ID for outbox deduplication
- `x-emits` on OpenAPI operations links events to their source API call, enabling the generator to wire up outbox publishing at the REST layer

---

## 6) Cross-Reference Rules

### 6.1 Reuse OpenAPI Models

**ALWAYS reference existing OpenAPI models** for types shared between sync and async specs. Never duplicate a schema.

```yaml
# CORRECT — reference existing model
status:
  $ref: '../models/OrderStatus.yaml'

# WRONG — duplicated definition
status:
  type: string
  enum: [placed, submitted, fulfilled, cancelled]
```

### 6.2 When to Define New Schemas in Messages

Define a new schema inside a message file ONLY when the payload property is unique to the async context:
- Event envelope properties (`eventId`, `occurredAt`)
- Job configuration parameters (`staleThresholdDays`) — unique to job triggers

Everything else should `$ref` into `domains/{domain}/models/`.

### 6.3 Linking Events via `x-emits`

`x-emits` is used in two contexts to create machine-readable links between event producers and the events they publish:

#### OpenAPI → AsyncAPI (REST write operations)

Every OpenAPI write operation (POST/PUT/PATCH/DELETE) declares `x-emits` with the events it publishes on success:

```yaml
# api/specs/v1/domains/order/operations/submit-order.yaml
post:
  operationId: submitOrder
  x-emits:
    - event: Order.Submitted
      description: Emitted when the order is submitted
```

**A generated write emits only its own entity's events (generator `0.21.0`, breaking).** Each `x-emits` label's `x-label.entity` must be the entity the operation's generated service method writes: the aggregate for a root write, the child for a related-entity write. A label naming any other entity is `OPERATION_EMITS_FOREIGN_ENTITY` (ERROR) at `validate` and `generate`. `x-manual` operations and custom `x-operation`s are exempt, because their method is hand-written. The rule, its message and the fix are in `API_Handbook.md` §2, "`x-emits` on a write".

**Order matters on a child create.** The generator reads the **first** label's entity. On a write whose body is a child entity's `New*` under a different URL aggregate, a first label naming the child makes every generated surface return the child. From generator `0.15.0`, a 2xx that declares the URL aggregate there is `OPERATION_RESPONSE_TYPE_OVERRIDDEN` (ERROR). See `Vendor_Extensions.md` §6.1.

##### Deliberately silent writes: `x-emits: []`

A write that publishes nothing **by design** declares an empty list, with a YAML comment saying why:

```yaml
post:
  operationId: logCallNote
  # Deliberately silent: CRM writes are recorded in the in-transaction audit
  # table, not published (see the crm domain's architecture decision).
  x-emits: []
```

`x-emits: []` and an absent `x-emits` mean different things. `[]` is a decision: this write publishes no event, and a reviewer has seen it. Absence is an authoring gap: nobody has said what the write publishes. The accompanying YAML comment is mandatory, as for `x-self-scoped` (`API_Handbook.md` §10.7): it is the only record of why the write is silent, so a reviewer can verify the declaration is warranted. Nothing checks that the comment is there.

What reads it today:

| | absent `x-emits` | `x-emits: []` | `x-manual: true` |
|---|---|---|---|
| Kit Spectral `specfuse-emits-required-on-writes` (`error`, `truthy` on the field) | error | passes (an empty list is truthy) | still checked — no exemption |
| Generator `WRITE_OPERATION_MISSING_X_EMITS` (`0.14.0`) | WARNING | passes (it checks the key is present, not its length) | skipped |

Neither side lists or counts the `[]` declarations, so a silent write is visible only in review. A generator-side census of declared-silent writes is requested in `clabonte/generator#2415`. A project that wants `[]` confined to a known set of operations can add its own rule; see `schemas/README.md` → "What the project must provide".

**Read-only `POST`s are an open question.** A `:search` `POST` is a write to both checks above, so it needs `x-emits` — `[]` is the honest value for one that publishes nothing. It cannot be exempted by declaring `x-operation.category: query`: a `query` on anything but `GET` is `QUERY_MUST_BE_GET` (ERROR). Whether the kit or the generator should exempt such operations, and how, is undecided.

#### AsyncAPI → AsyncAPI (async receive operations)

Every `on-*` receive operation that publishes events via `emit-*` send operations declares `x-emits` to link them:

```yaml
# api/specs/v1/domains/customer/async-operations/on-customer-created.yaml
x-emits:
  - event: CustomerProfile.Enriched
    description: Published when AI-driven profile enrichment finishes
```

This tells the code generator to wire the publish call for `CustomerProfileEnriched` into the `on-customer-created` handler class.

#### Common rules

The `event` value (`{Entity}.{Action}`) must match an AsyncAPI event message's `x-label` (`{entity}.{action}`).

**The cross-spec validator:**
1. For every `x-emits.event` in OpenAPI, finds the matching AsyncAPI message — fails if missing
2. For every `x-emits.event` on an `on-*` async operation, finds the matching `emit-*` send operation via `x-label` — fails if missing
3. For every AsyncAPI event message, identifies the OpenAPI operations that emit it (reverse lookup) — informational only. Events can also be published by scheduled jobs or other workers, so having no OpenAPI emitter is valid.

> **`emit-*` coverage covers every producer kind from generator `0.16.0`.** Check 2 used to run only over `on-*` producers (`ASYNC_ON_EMITS_UNMATCHED`, ERROR). An OpenAPI write operation or a `run-*` job declaring `x-emits: X.Y` with no `emit-*` for `X.Y` is now `ASYNC_EMITS_NO_EMIT_OPERATION` (WARNING), so the `emit-*` set can be trusted as the index of what is on the bus. It starts at WARNING because existing bundles carry a backlog. Treat it as an authoring rule anyway. `compatibility.md` follow-up 19.

**There is no `triggerOperation` field on the AsyncAPI side.** The link is computed from `x-emits`, not duplicated.

**A `run-*` job declares `x-emits` for the events it publishes besides its own trigger message**, for example a retention sweep that publishes `{Entity}Deleted` per row (`API_Handbook.md` §2, "Business Retention"). The trigger message is not listed: the generator already knows the job publishes it from the `action: send` + `x-worker` + `x-scheduled-job` combination. From generator `0.16.0`, `validate --producers` lists such a job among the event's `emit-*/run-*` producers, and `ASYNC_EMIT_OPERATION_NO_PRODUCER` no longer fires for an event whose only producer is a `run-*` job's `x-emits`.

### 6.4 Aggregate References

Every message's `x-label.entity` MUST correspond to a PascalCase schema with `x-entity` defined in the OpenAPI specs. The validator enforces this link. There is no separate `x-source-aggregate` or `x-target-aggregate` — `x-label.entity` is authoritative.

### 6.5 Shared Enums

Reference enums from `common/enums.yaml` or domain-specific model files:

```yaml
currency:
  $ref: '../../../common/enums.yaml#/CurrencyCode'
```

---

## 7) Code Generation Contract

### 7.1 Generated Artifacts

| Source | Artifact |
|--------|----------|
| Event message | Typed event record/class |
| Scheduled job message | Typed job parameter record/class |
| `on-*` operation (`action: receive`, has `x-worker`) | Event handler skeleton + subscription wiring |
| `run-*` operation (`action: send`, has `x-worker`) | Scheduled worker skeleton + cron registration + publish wiring |
| `emit-*` operation (`action: send`, no `x-worker`) | No class of its own. A publish method wired into each producer that declares the event in its `x-emits` — an `on-*` worker or an OpenAPI write operation (see §7.3) |
| Per-domain | Worker registration (DI wiring) |
| Global | Worker service collection / startup |

### 7.2 What the Generator Derives (Not in the Spec)

- **Handler/class name** — from the operation file name (e.g., `on-order-submitted.yaml` → `OrderSubmittedHandler` in C#, equivalent in other languages)
- **Namespace / package** — from `x-domain` plus the target language's convention
- **Worker type classification** — from verb prefix, `action`, and `x-worker` presence:
  - `on-*` (`action: receive`, has `x-worker`) → event subscriber worker
  - `run-*` (`action: send`, has `x-worker`, message has `x-scheduled-job`) → scheduled job worker
  - `emit-*` (`action: send`, no `x-worker`) → not a worker; a publish method wired into each declared producer
- **Linking `emit-*` to its producers** — the generator resolves `x-emits` (on `on-*` async operations, on `run-*` jobs from generator `0.16.0`, and on OpenAPI write operations) to find which producers publish which declared event. The relationship is many-to-one and computed by reverse lookup on `{Entity}.{Action}`; an `emit-*` belongs to no single operation. For `run-*` operations, the publish target is the channel referenced directly on the operation.
- **Project layout** — decided by the generator config per language

### 7.3 Cross-Spec Wiring

- Every OpenAPI write operation with `x-emits` → publish call generated at the end of the REST handler (outbox-compatible)
- Every `on-*` async operation with `x-emits` → publish call wired into the handler class (resolved via matching `emit-*` operations)
- Every `run-*` async operation → publish call wired directly from the channel reference
- Every AsyncAPI event message → subscribe binding in the worker project
- The `x-label` drives the message-bus Label at send time and the subscription filter at receive time

### 7.4 Project Configuration

The Workers group in the project's generator configuration file (a JSON file at the project root, consumed by the Specfuse generator) specifies the target language and output directory. The spec itself remains language-agnostic.

Which host runs each C# topic worker is project configuration too, not spec: `workerPlacement` (generator `0.20.0`) puts each `on-*` worker on Azure Functions (the default) or a generic host, and the spec does not change when a worker moves (`Project_File.md` §17). From generator `0.20.0` a project that registers `azureFunctionTopicTrigger`, `hostedTopicConsumer` or `heldEntityHydrationTrigger` must also register `eventRuntimeImpl`, or the load fails with `TRIGGER_REQUIRES_EVENT_RUNTIME_IMPL` (`Project_File.md` §10).

---

## 8) Do NOT

1. **Do NOT duplicate OpenAPI models.** If a type exists in `models/`, use `$ref`. Never copy enum values, value objects, or entity schemas into message files.

2. **Do NOT use `publish`/`subscribe` terminology.** AsyncAPI 3.0 uses `send` and `receive` via the `action` property. The old terms are from AsyncAPI 2.x.

3. **Do NOT put multiple unrelated message types on one channel.** A channel should carry messages from the same aggregate or bounded context (with the documented exception of the shared event topic — see §3.2).

4. **Do NOT embed raw entity types in event payloads.** Use snapshots (`$ref` to `events/{Entity}Snapshot.yaml`). Snapshots include scalar columns and owned value objects only — never navigation properties or child collections. See §2.3.

5. **Do NOT define inline objects or enums in message payloads.** Same rule as OpenAPI: use `$ref` to separate schema files.

6. **Do NOT define path variables or parameters as global components.** Channel parameters, if any, are defined inline on the channel.

7. **Do NOT mix sync (REST) and async (worker) operations in the same file.** REST operations go in `operations/`, async operations go in `async-operations/`.

8. **Do NOT create a message without a corresponding async operation.** Every message must be consumed by at least one `receive` operation (or produced by a `send` operation).

9. **Do NOT introduce commands, sagas, point-to-point queues, or other patterns outside the v2 architecture** without explicit user approval. See Rule 1.4.

10. **Do NOT declare any of these removed extensions:**
    - `x-source-aggregate`, `x-target-aggregate` (use `x-label.entity`)
    - `x-event` (derived from `x-message-category` + `x-label` + OpenAPI `x-emits`)
    - `x-command`, `x-target-aggregate` (commands removed)
    - `x-saga` (sagas removed)
    - `x-dispatches` (replaced by native `send` operations)
    - `x-worker.type`, `x-worker.handlerName`, `x-worker.namespace` (derived by generator)

11. **Do NOT put language-specific fields in specs** (class names, namespaces, package paths, file paths). The code generator owns all language decisions.

12. **Do NOT make breaking changes within the same `x-version.current`** — bump the version and keep the old one alive until all consumers migrate.

13. **Do NOT have scheduled jobs do heavy work directly.** They must be thin fan-out dispatchers (Rule 1.3). The narrow exception (single-output jobs with no per-item semantics) must be obvious from context; when in doubt, ask.

14. **Do NOT split events across multiple topics.** The single shared event topic `{project}.events` is deliberate (see §1.5 and §3.2). Do not introduce per-domain or per-aggregate event topics as a convenience. The sharding escape hatch exists but requires explicit approval per Rule 1.4 and concrete operational evidence, not stylistic preference.

15. **Do NOT author raw `x-subscription.filter` strings.** Filters are derived from the operation's `messages:` list. Use `x-subscription.requiredHeaders` for declarative header equality (e.g., tenant scoping, channel filtering). Use `x-subscription.filterOverride` only as a justified escape hatch with a `description` ≥ 40 chars explaining why derivation is insufficient. See §4.3.

16. **Do NOT include a three-segment `Label` (`{Entity}.{Action}.{tenantId}`).** Labels are exactly two segments — tenancy lives in envelope ApplicationProperties. AND-merge `user.tenantId = '<guid>'` via `requiredHeaders` for tenant-scoped subscribers. See §0.8.

17. **Do NOT declare `x-trigger-when` on `*Created`/`*Updated`/`*Deleted` events.** It is required only on state-transition events (anything else). See §2.2.

18. **Do NOT declare `x-action-class`.** Action class is inferred from the message-name suffix. See `Vendor_Extensions.md §12.5`.

    **DO declare `x-trigger-mode: explicit` when (and only when) the payload carries a `context` field.** It is REQUIRED there — the message also needs a `description` ≥ 40 chars on the `context` property AND an `x-method-name` (PascalCase imperative verb for the generated service method, e.g. `CancelOrder`; generator-enforced via `MISSING_METHOD_NAME`). Enforced by Spectral `specfuse-async-context-coherence` and the generator's AsyncAPI validator. `explicit` makes the generator emit a typed service method and suppress the auto-dispatcher. Omit `x-trigger-mode` on messages with no `context` (defaults to `auto`). Valid values: `auto | explicit`.

19. **Do NOT use the legacy `criticality: normal` value on `x-observability`.** The four-level enum is `low | medium | high | critical`. Migrate `normal` → `medium`.

20. **Do NOT use the per-field `x-pii: true` / `x-sensitive: true` flags.** Use `x-classification` on the entity property schema instead. The value set is `pii | sensitive | confidential | exposed | financial | credential | cardholder | sad | encrypted` — widened from four values on 2026-08-21, authoring #76. See `Vendor_Extensions.md §1.5`.

---

## 9) Flow Documentation

Every domain with async specifications SHOULD have corresponding flow documentation. Flow docs are the primary resource for product managers and developers to understand how the system works end-to-end.

**Rules:**
- When adding or modifying async specs, the corresponding flow doc should be created or updated
- Each flow doc covers one end-to-end process (trigger → final outcome)
- Flow docs use Mermaid sequence diagrams for visual clarity
- The `/specfuse-authoring:design-async` skill (from the `specfuse-authoring` plugin) enforces flow doc creation as part of the design process

Project-specific location and template are decided by the project — typical layout is `api/docs/flows/{domain}/`.

---

## 10) Future Phases

The v2 model covers current needs. The following are explicitly **not** part of v2 but may be reintroduced if concrete use cases emerge. Each requires a design discussion and handbook update before use.

### 10.1 Commands / Point-to-Point Messaging
Reintroduced only if a scenario genuinely requires single-consumer semantics or request/reply that pub-sub can't express. Until then, every message is an event.

### 10.2 Sagas and Multi-Step Orchestration
Multi-step distributed workflows with compensation logic (`x-saga`, saga channels, saga step messages). Not currently needed — current flows are simple pub-sub chains.

### 10.3 Dead-Letter Queue Handling
Standardized DLQ processing: operations that consume dead-lettered messages, automated retry/replay, manual review queue, DLQ monitoring dashboards.

### 10.4 Resilience Patterns
Circuit breakers, bulkhead isolation, per-dependency fallback strategies beyond `x-ai.fallback`.
