<!--
Copyright 2026 Specfuse Contributors
Licensed under the Apache License, Version 2.0. See LICENSE.
-->

# Setting up a C# component repo

[Setting up component repos](component-repos.md) says what every component repo, in any language, has to get right. This guide is the C# version in full: the layout the generator writes into, the build wiring and host files the generator never writes, the seams generated code calls by name, how hand-written code extends generated code without ever editing it, the mechanical contract that keeps all of that true, and the regen flow. It ends in an **audit checklist** (§10) that a person or a coding agent can run against an existing repo and report on, check by check.

Every spec repo the kit sets up carries a copy at `.specfuse/authoring/docs/csharp-component-guide.md`, refreshed on `upgrade`, and the starter contract at `.specfuse/authoring/templates/component-contract/csharp/`; a component repo checked out beside it reads both from there. It is written to be handed to Claude. Every rule has a reason, a way to verify it from a shell, and a pointer to the section that explains the fix. The interactive companion, [`csharp-component.html`](csharp-component.html), is the same material as a map you click through.

Project names in this guide use `HelloOrders`, the root namespace of the kit's bundled example [`hello-orders`](https://github.com/specfuse/authoring/blob/main/examples/hello-orders/) (which itself generates only a Domain group): the solution is `HelloOrders`, the layered projects are `HelloOrders.Domain`, `HelloOrders.Infrastructure`, `HelloOrders.Api`, and so on. Substitute your own root namespace throughout.

> **New repo?** `specfuse authoring add-component csharp <Dir>` ([`add-component.md`](add-component.md)) seeds most of the host files in §2 and §4 once, with the package versions the kit's pinned generator compiles against: the solution, `Directory.Build.props`, the Domain, Infrastructure and Api projects, `Program.cs`, `UserHelper`, `.gitignore` and a `CLAUDE.md`. `global.json`, `.gitattributes`, the Application and Test projects and the §6 contract are yours to add. This guide is what the seed implements, and what to check when a repo was set up some other way.

## How to use this guide with Claude

Open a Claude Code session in the component repo and paste:

```
Read ../<spec-repo>/.specfuse/authoring/docs/csharp-component-guide.md (the Specfuse kit's C# guide).
Audit this repository against every check in §10, in order. For each check, run the
verification command, then report one line: the check ID, PASS or FAIL, and the
evidence (a path, a line, a command output). Do not fix anything yet. When the audit
is complete, list the FAILs grouped by the section that explains the fix, and
propose the smallest change for each. Wait for my approval before editing.
```

For a new repo, replace "Audit" with "Set up this repository so that every check in §10 passes, starting from §1", and keep the approval step: the host files in §2 and §4 are yours to own, so the first version deserves a look.

## 0. The model in one paragraph

Generation runs **from the spec repo**. The project file there names, for each C# group, a `destination` (`../Backend/`) and a `basePackage` (`HelloOrders.Domain`); the generator writes that group's files into `<destination>/<basePackage>/gen-src/` and, with `cleanGenerated: true`, wipes that folder first on every full-group regen. It writes **only** `gen-src/`, plus a `CHANGELOG.md` and a bookkeeping manifest beside it. Everything that makes the generated code compile and run (the solution, the project files, `Directory.Build.props`, `Program.cs`, the handful of classes generated code calls by name) is yours, written once and never regenerated. Everything that extends the generated code lives in `src/` beside `gen-src/`, through `partial` classes, generated `*Base` classes you derive from, and `partial` hook methods. A small mechanical contract (`gen-contract.yml`) keeps that split true on every pull request.

## 1. Layout

```
~/work/hello-orders/
├── hello-orders-specs/                 the spec repo: specs, hello-orders-project.json, .specfuse/state/
└── Backend/                            this repo
    ├── HelloOrders.slnx
    ├── Directory.Build.props           compiles src/ and gen-src/ in every project (§2)
    ├── global.json
    ├── gen-contract.yml                the mechanical contract (§6)
    ├── HelloOrders.Domain/
    │   ├── HelloOrders.Domain.csproj
    │   ├── CHANGELOG.md                written by the generator: the regen-over-regen surface diff
    │   ├── gen-src/                    generated; wiped and rewritten on every full-group regen
    │   │   ├── Entities/  ValueObjects/  Enums/  Models/  Events/  Snapshots/
    │   │   ├── Services/  Repositories/  Mappers/  Exceptions/  Validators/
    │   │   └── ConfigureServices.g.cs  AddServices()
    │   └── src/                        yours: partial classes, custom services, mapper hooks
    ├── HelloOrders.Infrastructure/
    │   ├── gen-src/                    DbContext, Configurations/, Repositories/, Converters/, Events/, Interceptors/
    │   └── src/                        yours: EF migrations, external services, the host-side contracts (§4)
    ├── HelloOrders.Application/        only with an Application group: handlers and jobs
    │   ├── gen-src/<Domain>/Handlers/  I{X}Handler + {X}HandlerBase
    │   ├── gen-src/<Domain>/Jobs/      I{X}JobHandler + {X}JobHandlerBase
    │   ├── gen-src/<Domain>/Registration/  Add{Domain}Workers()
    │   └── src/<Domain>/Handlers/      yours: the concrete handlers (§5)
    ├── HelloOrders.Api/
    │   ├── gen-src/                    Controllers/, Models/, Mappers/, Authorization/, Application/Interfaces/
    │   └── src/                        Program.cs, Utils/UserHelper.cs, exception mappers, your application services
    └── HelloOrders.Test/               only with a Test group
        ├── gen-src/                    Fakes/ (A.Order()), Fixtures/, Functional/Api/, Generated/Unit/
        └── src/                        yours: ApiTestFixture, ApiTestBase, InMemoryDbTestHelper, hand-written tests
```

The rules behind the picture:

- **Sibling checkouts.** The `../Backend/` destinations in the project file resolve only when the spec repo and the component sit next to each other. Write the layout into this repo's README.
- **One project folder per group `basePackage`.** `HelloOrders.Domain` is both the folder, the `.csproj` name and the namespace root; generated namespaces are `HelloOrders.Domain.Entities`, `HelloOrders.Domain.Services`, and so on. Several groups share one `destination`, each writing into its own `basePackage` subfolder ([`Project_File.md` §7.1](../handbooks/Project_File.md#71-groups)).
- **`gen-src/` is generated, `src/` is yours.** Every generated C# file is a `.g.cs`, opens with `#nullable enable`, and carries the `<auto-generated>` header block with the line `Generated by the Specfuse Generator`. No `.g.cs` is ever outside `gen-src/`. Two non-C# files can land there: `gen-src/specfuse-stamp.<group>.json`, which every group writes from generator 0.31.0 and which you commit, and `gen-src/workers.json`, from `hostedTopicConsumer`. The starter contract admits the stamp; its `gen_src_non_cs` fileset is where you admit `workers.json` (§6.1).
- **Two files land beside `gen-src/`, not in it.** `CHANGELOG.md` is the generator's own surface diff for the group and is committed. `<Group>.generated-paths.json` is the generator's manifest of every path the group emitted and every file that moved since the last regen; **commit it** too. Its `capturedAt` comes from the spec repo's `<stateDir>/<group>.paths.json` baseline, not the clock, so a regen that moved nothing leaves it byte-identical; ignoring it throws away the old-to-new path mapping a layout-changing release hands you.

## 2. Build wiring

The generator emits no `.sln`, no `.csproj`, no `Directory.Build.props` and no `Program.cs` ([specfuse/authoring#177](https://github.com/specfuse/authoring/issues/177)). These are the host, seeded once and owned here.

### 2.1 `Directory.Build.props` at the solution root

```xml
<Project>
  <PropertyGroup>
    <TargetFramework>net10.0</TargetFramework>
    <ImplicitUsings>enable</ImplicitUsings>
    <Nullable>enable</Nullable>
    <EnableDefaultCompileItems>false</EnableDefaultCompileItems>
    <!-- CS1591: generated code does not document every public member.
         CS8618: generated entities rely on EF Core to populate non-nullable members. -->
    <NoWarn>$(NoWarn);CS1591;CS8618</NoWarn>
  </PropertyGroup>
  <ItemGroup>
    <Compile Include="src\**\*.cs" />
    <Compile Include="gen-src\**\*.cs" />
  </ItemGroup>
</Project>
```

Default globbing is **off** on purpose: with it on, a `.cs` file anywhere in a project folder joins the build, so a stale file parked beside `gen-src/` compiles and shadows the generated one. With it off, the two `Compile` globs are the whole story, and a file is either generated or yours by where it sits. The same file is where `TreatWarningsAsErrors` goes once the build is clean.

### 2.2 One `.csproj` per layer, with the layering in the references

| Project | SDK | References | Packages the generated code needs (generator 0.21) |
|---|---|---|---|
| `HelloOrders.Domain` | `Microsoft.NET.Sdk` | none | `Riok.Mapperly`, `Microsoft.Extensions.Logging`, `Microsoft.AspNetCore.Http`, `Microsoft.Data.SqlClient`, `Newtonsoft.Json` |
| `HelloOrders.Infrastructure` | `Microsoft.NET.Sdk` | Domain | `Microsoft.EntityFrameworkCore` (+ `.Relational`, `.SqlServer`, `.InMemory`), `Azure.Messaging.ServiceBus`, `Azure.Storage.Blobs`, `Microsoft.Extensions.Http`, `Microsoft.Extensions.Configuration.EnvironmentVariables` |
| `HelloOrders.Application` | `Microsoft.NET.Sdk` | Domain | `Microsoft.Extensions.Logging` |
| `HelloOrders.Api` | `Microsoft.NET.Sdk.Web` | Domain, Application, Infrastructure | `Riok.Mapperly`, `Newtonsoft.Json` |
| `HelloOrders.Test` | `Microsoft.NET.Sdk` (`IsTestProject`) | all of the above | `xunit`, `xunit.runner.visualstudio`, `Microsoft.NET.Test.Sdk`, `Moq`, `AwesomeAssertions`, `Microsoft.AspNetCore.Mvc.Testing`, `Microsoft.EntityFrameworkCore.InMemory`, `coverlet.collector` |

The references are the Clean Architecture layering made compile-time: Domain references nothing in the solution; Infrastructure implements Domain's interfaces; Api talks to Domain and references Infrastructure **only** to wire it up in `Program.cs`. Infrastructure referencing Application is allowed when Application owns ports (interfaces its use cases need and Infrastructure implements), never for Application's behaviour. The exact versions are those the kit's pinned generator compiles against; `add-component` seeds them, [`compatibility.md`](https://github.com/specfuse/authoring/blob/main/compatibility.md) says when a generator release needs a new one, and `dotnet build` names the missing package when it does.

Two libraries are deliberately **not** on the list: AutoMapper and FluentAssertions. Both became commercially licensed; generated code maps through Mapperly and asserts through AwesomeAssertions (the Apache-2.0 fork with the same `.Should()` API). Referencing FluentAssertions beside AwesomeAssertions makes every assertion ambiguous.

Two more packages depend on what you register, from generator 0.24. Add `Cronos` to the generic-host project when it registers `hostedScheduledJob` for an `inProcess` job (a `cronJob`-only host does not need it). A host registering `mcpHost` references `ModelContextProtocol.AspNetCore` at 2.3.0, because concurrent first tool creation can build a wrong input schema on 2.1.0 and 2.2.0. Keep `mcpHost` off a real manifest at 0.24 ([`Project_File.md` §1.5](../handbooks/Project_File.md)).

### 2.3 Solution, SDK pin and git

- `HelloOrders.slnx` (or `.sln`) lists every project; `global.json` pins the SDK (`"version": "10.0.100", "rollForward": "feature"`).
- `.gitignore` carries `bin/`, `obj/` and `TestResults/`, and **not** `*.generated-paths.json` (§1). Generated code itself is **committed**: every regen is then a reviewable diff, CI and teammates build without Java or generator access, and a spec change and its effect are visible side by side.
- `.gitattributes` normalises `*.cs`, `*.csproj`, `*.json` and `*.md` to LF so a regen on another OS does not rewrite every line.

## 3. Project-file groups for C#

The spec repo's project file declares one group per project folder. This is the shape that compiles together ([`Project_File.md` §8](../handbooks/Project_File.md#8-group-fields), artifact catalogue in [§11.1](../handbooks/Project_File.md#111-c--csharp-artifacts)):

```json
{ "language": "C#", "name": "Domain", "basePackage": "HelloOrders.Domain", "destination": "../Backend/", "cleanGenerated": true,
  "artifacts": ["domainProject", "domainValidation", "domainExceptions", "entity", "valueObject", "enum", "domainModel",
                "serviceInterface", "repositoryInterface", "service", "event", "snapshot", "snapshotContext",
                "tenancyMarker", "eventRuntime"] },
{ "language": "C#", "name": "Infrastructure", "basePackage": "HelloOrders.Infrastructure", "destination": "../Backend/", "cleanGenerated": true,
  "artifacts": ["infrastructureProject", "entityTypeConfiguration", "valueObjectConverter", "dbContext", "repository", "eventRuntimeImpl"] },
{ "language": "C#", "name": "Api", "basePackage": "HelloOrders.Api", "destination": "../Backend/", "cleanGenerated": true,
  "artifacts": ["apiProject", "apiModel", "apiMapper", "apiController", "applicationServiceInterface", "authorizationRuntime"] }
```

Add as the project grows:

| Group | `basePackage` | Artifacts | Notes |
|---|---|---|---|
| `Application` | `HelloOrders.Application` | `asyncEventHandler`, `asyncJobInterface`, `asyncConsumerRegistration` | One `I{X}Handler` + `{X}HandlerBase` per consumed event, per-domain `Add{Domain}Workers()` registrations. |
| `AzureFunctions` / `Workers` | `HelloOrders.AzureFunctions` / `.Workers` | `azureFunctionTopicTrigger`, `azureFunctionTimerTrigger`, `eventRuntimeFunctions` / `hostedTopicConsumer` | Set `configs.applicationPackage` to the Application group's `basePackage`. |
| `Test` | `HelloOrders.Test` | `entityBuilder`, `newDtoBuilder`, `updateDtoBuilder`, `valueObjectFake`, `apiModelFake`, `testSeed`, `serviceUnitTest`, `mapperTest`, `valueObjectTest`, `efConfigTest`, `authMatrixTest`, `authorizationConformanceTest`, `apiFunctionalTest`, `eventBuilder`, `eventContractTest`, `recipeFixture`, `scenarioFunctionalTest` | Needs the hand-written fixtures in §4.4. |

Three things the project file must get right for C#:

- **`tenancy` only for a multi-tenant project.** Without it, `eventRuntime` emits a do-nothing `ITenantScoped` contract and `tenancyMarker` emits nothing, so a single-tenant project compiles the services that take an `IEventCollector` (from generator 0.20.0, [clabonte/generator#2883](https://github.com/clabonte/generator/issues/2883)). With it, the `Tenant` query filter asks a hand-written `IRecordVisibilityResolver` (§4.3; [`Project_File.md` §4.1](../handbooks/Project_File.md#41-tenancy-c-only-today)). `dbContextClassname` names the EF Core context (`HelloOrdersDbContext`); unset, it derives from `name`.
- **`cleanGenerated: true` on every C# group.** The wipe is gated on a full-group regen; a run filtered with `--artifact` skips it, so partial output never deletes a sibling artifact's files ([§8.9](../handbooks/Project_File.md#89-cleangenerated)). `cleanScope` is not needed for C#: the default wipe target is `gen-src/` under the group's folder.
- **`functionalTests`** decides which generated API functional tests run in parallel (`collectionNamePattern`, `collectionGroups`); unset, every generated test shares one xUnit collection and the suite is serial.

## 4. The composition root and the seams generated code calls by name

The generator emits registrations and contracts; the host calls the registrations and implements the contracts. Nothing generated calls `Program.cs`, and several generated types reference a hand-written class **by name** and compile only once you provide it.

### 4.1 `Program.cs`

```csharp
using HelloOrders.Api.Authorization;
using HelloOrders.Api.Filters;
using HelloOrders.Domain;
using HelloOrders.Infrastructure;
using HelloOrders.Infrastructure.Concurrency;
using HelloOrders.Infrastructure.Events;
using Microsoft.AspNetCore.Authentication.JwtBearer;

var builder = WebApplication.CreateBuilder(args);
builder.Services.AddControllers(options => options.Filters.Add<DeclaredErrorResponseFilter>());   // generated, 0.31.0

// Authentication: the generated [RoleRequired] filter challenges anonymous callers.
// JWT claim names are kept; the generated reader looks for `sub` and `roles`.
builder.Services.AddAuthentication(JwtBearerDefaults.AuthenticationScheme)
    .AddJwtBearer(options => options.MapInboundClaims = false);

// Generated registrations (gen-src/**/ConfigureServices.g.cs and friends).
builder.Services.AddServices();                 // Domain: I{Entity}Service -> Default{Entity}Service
builder.Services.AddRepositories();             // Infrastructure: I{Entity}Repository -> {Entity}Repository
builder.Services.AddSpecfuseAuthorization();    // Api: [RoleRequired] runtime, claims reader, placeholders
builder.Services.AddConcurrencyTokenSink();     // Infrastructure: ETag / If-Match plumbing

// Events are buffered per request and dispatched on commit. AddNullEventDispatcher drops
// them (local runs without a broker); production calls AddEventRuntime() for Azure Service Bus.
builder.Services.AddEventRuntimeCore().AddNullEventDispatcher();

var connectionString = builder.Configuration.GetConnectionString("Default");
if (string.IsNullOrEmpty(connectionString))
    builder.Services.AddInMemoryDatabase("HelloOrders");
else
    builder.Services.AddSqlServerDatabase(connectionString);

var app = builder.Build();
app.UseAuthentication();
app.UseAuthorization();
app.MapControllers();
app.Run();
```

With an Application group, add `builder.Services.Add{Domain}Workers()` per domain (or the aggregate `AddAllWorkers()`), which registers every concrete handler and job found by assembly scan. With field encryption declared in the spec, add `builder.Services.AddFieldEncryption()`; nothing generated calls it for you.

**An authentication scheme is required.** Since generator 0.20.0, `AddSpecfuseAuthorization()` registers the role and scope filters itself. They challenge an anonymous caller, and with no authentication scheme the challenge throws, so every role-gated request answers 500 instead of 401. The seed uses JWT bearer with `MapInboundClaims = false`, because the generated `ClaimsPrincipalReader` reads the `sub` and `roles` claims by those names; point `Authentication:Schemes:Bearer` at your identity provider, and use `dotnet user-jwts create --claim roles=<Role>` for a local token (the seeded README has the commands).

**One filter answers exceptions.** `DeclaredErrorResponseFilter` (generated with `apiProject` from generator 0.31.0) turns each domain exception into its status and the body the operation declares for it. Register it, or `ValidateOnlyTransactionFilter`, which applies it for you. For an exception of your own, or a status or header the generator does not know, register an `IExceptionResponseMapper`; mappers run before the generated mapping. Do not add a second exception filter: whichever runs first hides the other (§9.8).

**Register your own implementations after the generated calls.** `AddServices()` and `AddRepositories()` register with a plain `AddScoped`, so the last registration wins: a custom `I{Entity}Service` goes right after `AddServices()`, a decorator after both. The placeholder contracts in §4.3 are the exception: they are registered with `TryAdd`, so for them order does not matter.

### 4.2 The class the API's generated code names

| Type | Who calls it | What it must do |
|---|---|---|
| `HelloOrders.Api.Utils.UserHelper` | every generated controller: `new CallerContext(UserHelper.GetUser(User))` | A static `GetUser(ClaimsPrincipal)` returning the generated `AuthenticatedUser`: user id, roles, tenant memberships from your identity provider's claims. Alternatively, `"generateUserHelper": true` in the project file (generator 0.20.0) makes `authorizationRuntime` emit a default one, taking the user id from `sub` and the roles from the default claims reader; delete a hand-written one first, since two fail the build with CS0101. |

### 4.3 Contracts registered as throwing placeholders

Generated registrations install a placeholder for every contract that has no generated implementation. The placeholder keeps the container building and **fails by name on first use**, so a forgotten one is never silent. Implement the ones your spec needs, in `src/` of the layer that owns the knowledge, and register them anywhere (TryAdd means order does not matter):

| Contract | Needed when | Placeholder behaviour |
|---|---|---|
| `ITenantResourceCheck` | the project declares `tenancy` | throws on the first role-gated request that reaches the tenant check; single-tenant projects get a generated `RoleSufficientTenantResourceCheck` instead |
| `IRecordVisibilityResolver` | the project declares `tenancy`: from generator 0.21.0 every entity whose `belongsTo` chain reaches the tenant root carries the generated `Tenant` query filter, which asks the resolver which tenants the caller may see | `AddSqlServerDatabase` registers a placeholder whose `ResolveAsync` throws, naming the interface, at the first query that reads a `Tenant`-filtered entity; `AddInMemoryDatabase` registers a default that sees everything (`RecordVisibility.All`). A hand-written background path sets the visibility with `RecordVisibilityAccessor.Use(...)`, and a hand-written argument-less `IgnoreQueryFilters()` now drops `Tenant` too: name the filters it drops, `IgnoreQueryFilters([QueryFilterNames.SoftDelete])` |
| `IPrincipalKeyResolver` | optimistic concurrency with principal-keyed tokens | `AddPrincipalKeyResolver()` installs a factory that throws `PrincipalKeyResolverNotConfiguredException` |
| `ICallerFieldResolver` | `x-populate-from` caller fields | `AddCallerFieldResolver()` placeholder throws, naming the method |
| `IDataKeyProvider`, `IKeyWrapper`, the decryption-failure policy | field encryption declared in the spec | `AddFieldEncryption()` placeholders throw `FieldEncryptionNotConfiguredException` naming the contract |
| the event dispatcher | always, when `eventRuntime` is registered | `AddNullEventDispatcher()` drops events; `AddEventRuntime()` dispatches to Azure Service Bus through the outbox |

### 4.4 What the generated tests expect from `HelloOrders.Test/src`

With a Test group, the generated tests derive from and call three hand-written types, by name, in these namespaces:

| Type | Namespace | Used by | Must provide |
|---|---|---|---|
| `ApiTestFixture` | `HelloOrders.Test.Fixtures` | every generated functional test (`[Collection]` fixture) | a `WebApplicationFactory<Program>` over the test database, with fake authentication so `CreateHttpClient(role)` can mint a caller |
| `ApiTestBase` | `HelloOrders.Test.Functional.Api` | `class OrdersApiTests(ApiTestFixture fixture) : ApiTestBase(fixture)` | `CreateHttpClient(role)` and `EnsureFakeData()`; the generated `AsAllowedRole` / `AsAnonymous` theories call both |
| `InMemoryDbTestHelper` | `HelloOrders.Test.Helpers` (or as `using`s allow) | generated EF configuration tests: `new InMemoryDbTestHelper($"config-test-{Guid.NewGuid():N}")` | an isolated in-memory `DbContext` per test |

The generated `TestSeed` (stable GUIDs and a pre-wired entity graph) and the `A.{Entity}()` builders point at each other; `EnsureFakeData()` is where you seed that graph into the test database. A bare `A.Order()` is not a self-contained row: it carries foreign keys to `TestSeed` ancestors, and a read through the generated query filters joins them.

From generator 0.22.0, also call `TestSeed.SeedSpareParents(context)` from `EnsureFakeData()`, beside the rows you already add. It seeds a spare parent row for each `uniqueBy` tuple made only of references (one gadget per owner), so the generated create test does not collide with the seeded child and answer 409. It is emitted on every `TestSeed`, empty when no tuple needs it, so the call can stay put. Without it, the create test answers 404 on the parent lookup.

**Fixed in generator 0.26.0.** Through 0.25.0, on a relational provider the call could fail the whole seed, because a spare repeated its builder's values and hit a unique index on the parent itself (`clabonte/generator#3366`), and a create test naming `TestSeed.Spare<Parent>Id` could answer 403 for a tenant-scoped role whose token did not reach the spare (`clabonte/generator#3365`). From 0.26.0 each spare keeps its own `uniqueBy` tuples distinct, the creates keep their route on the seeded parent, and the spare set follows the spec's tuples. Regenerate the test project, then drop any parents you pre-added as a workaround and any 403 rows you baselined as known failures.

**From generator 0.28.0, `CreateHttpClient` can read the spare parent a test acts under** (`clabonte/generator#3509`). A create whose `uniqueBy` tuple holds only its owner key (one `TipPolicy` per restaurant) still runs under `TestSeed.Spare<Parent>Id`, and a token scoped to the seeded parent is refused with 403 before the create runs, whatever you seed. Each such test now opens `using var spareRestaurantScope = TestParentScope.Use("Restaurant", TestSeed.SpareRestaurantId);` before it creates its client. `TestParentScope` is a generated supporting file of `apiFunctionalTest`. Opt-in: have `CreateHttpClient` read `TestParentScope.IdOf("Restaurant")` (null outside a scope) and name that parent in the token it issues. A base that does not read it behaves as before, and those rows stay red. From `0.29.0` the scope is opened only in the tests whose request binds the spare parent; the anonymous and forbidden-role tests, which send to the seeded parent, no longer open it (`#3678`).

Also from 0.22.0, the generated service unit tests assert what each emitted event carries and the exact set of events an update emits, including `x-trigger-when` transitions. A red service test after a regen means the service emits something other than what the spec implies, not a flaky test: fix the service, there is no opt-out. Events now carry the acting user: generated controllers and worker handler bases enter `EventActorScope`, so `EventEnvelope.UserId` is filled. Hand-written code that emits on behalf of a user outside those entry points (a hand-written endpoint, a hub, a background service) wraps the work in `using var _ = EventActorScope.Enter(userId);` with the domain user id.

## 5. Extending generated code

Never edit a file under `gen-src/`. A wrong generated file is fixed in the spec or in the generator, then regenerated; an edit disappears on the next run. The one exception, a tracked patch while a generator fix is pending, is §9.1. Four patterns cover everything else, all in `src/`, all in the generated type's own namespace.

### 5.1 `partial` classes

Every generated entity, DTO, mapper and hook class is `partial`. A computed property, a domain method, an extra attribute: a `partial class` in `src/` with the same namespace.

```csharp
// HelloOrders.Domain/src/Entities/Order.cs
namespace HelloOrders.Domain.Entities;

public partial class Order
{
    public bool IsDraft => Status == OrderStatus.Draft;
}
```

### 5.2 Derive from the generated `*Base`

For every event handler, scheduled job and gated application service the generator emits an interface plus an abstract base. The base holds the operational contract: logging scope, the spec-declared timeout, inbox deduplication and the shared transaction for handlers, per-item scopes for jobs, the `If-Match` precondition for application services. **The concrete class is yours and must derive from the base.**

```csharp
// HelloOrders.Application/src/Orders/Handlers/OrderPlacedHandler.cs
public sealed class OrderPlacedHandler(
    ILogger<OrderPlacedHandlerBase> logger,
    IEventInboxStore inbox,
    ITransactionScopeFactory scopeFactory,
    IOrderRepository orders) : OrderPlacedHandlerBase(logger, inbox, scopeFactory)
{
    protected override Task HandleOrderPlacedAsync(EventEnvelope envelope, OrderPlacedEvent body, CancellationToken ct)
        => /* the business logic, nothing else */;
}
```

The trap, and the reason §6 has two rules for it: `class OrderPlacedHandler : IOrderPlacedHandler` **also compiles**, is picked up by the generated assembly scan, and is invoked by the trigger exactly as if it had adopted the base, with none of the contract in effect. Nothing reports it. The same shape applies to `OrdersApplicationService : IOrdersApplicationService` without `OrdersApplicationServiceBase`: the precondition gate is a non-virtual method on the base, so the service silently drops `If-Match` and every concurrent write becomes a blind overwrite. Watch for it when a regen introduces a base for a class that already existed.

### 5.3 Mapper hooks

Values a request does not carry (a status, a timestamp, a default) are set in a generated `partial` hook the generator declares and you implement:

```csharp
// HelloOrders.Domain/src/Mappers/OrderDomainMapperHooks.cs
namespace HelloOrders.Domain.Mappers;

public static partial class OrderDomainMapperHooks
{
    static partial void OnAfterToOrder(NewOrder source, Order target)
    {
        target.Status = OrderStatus.Draft;
    }
}
```

Mapperly makes every mapping a compile-time method: a missing or mistyped mapping is a build error, not a runtime one.

### 5.4 Replace a generated default

`AddServices()` registers `IOrderService -> DefaultOrderService` with a plain `AddScoped`. A custom service derives from the default (or implements the interface) in `src/` and is registered after `AddServices()`; the later registration is the one DI resolves. Custom business logic that does not fit a generated operation is a hand-written class beside it, never an edit to the default.

What stays hand-written by design: operations marked `x-manual` in the spec ([`Vendor_Extensions.md` §4.5](../handbooks/Vendor_Extensions.md)), EF Core migrations (derived from the generated configurations, owned here), and everything the generator does not know your domain needs.

## 6. The generated-code contract

The split in §1 and the patterns in §5 are only as true as something checks them. A component repo guards them mechanically with a **contract file** and keeps the judgement calls in a **prose bar** the generator's own QA harness reads. The ownership is settled ([specfuse/authoring#171](https://github.com/specfuse/authoring/issues/171)): the rules are the component's, the engine is the loop's, and what the generator reads is published as a stable interface ([`CONSUMER-CONTRACT.md`](https://github.com/clabonte/generator/blob/main/docs/CONSUMER-CONTRACT.md)).

### 6.1 Seed the starter contract

The kit ships a starter for C# in [`templates/component-contract/csharp/`](../templates/component-contract/csharp/): 16 rules, green on a fresh seed, each with a mutation case proving it bites. Seed it by hand (its README has the exact commands) or wait for `add-component` to do it ([#181](https://github.com/specfuse/authoring/issues/181)):

| Block | Rules | What breaks without them |
|---|---|---|
| Markers and layout | `GEN-001` to `GEN-005` | a hand-written file hides under `gen-src/` and is wiped; a stale `.g.cs` outside it shadows the current output; a file without the header is linted and "fixed" by hand |
| Layering | `GEN-010` to `GEN-014` | Domain grows a dependency on persistence; Api reaches the DbContext directly; a project reference inverts a layer |
| Host wiring | `GEN-020`, `GEN-021` | half the solution stops compiling; an ignored path manifest loses the move record a layout change hands over |
| Hand-written code | `GEN-030` | a generated file copied into `src/` and edited |
| Extension points | `GEN-040` to `GEN-042` | a declared handler nobody wrote dead-letters every delivery; a service drops `If-Match`; a handler bypasses inbox dedup |

**The filesets assume the layout of §1:** project folders at the repo root, named `<Prefix>.Domain`, `<Prefix>.Infrastructure` and `<Prefix>.Api`, test projects ending in `.Test` or `Tests`. A repo laid out differently (projects under `src/`, a layer named otherwise) edits the `filesets:` block once when seeding; a scope that matches nothing reports an error rather than passing, so a wrong glob is never silent.

The engine is `specfuse.loop.gen_contract` (specfuse-loop 0.30+, part of `pipx install specfuse` or `uv tool install specfuse`). The seeded `scripts/check-gen-contract.sh` runs it, finding the interpreter beside the `specfuse` command; a script seeded from kit 0.32.0 or earlier does not look there, so set `SPECFUSE_PYTHON` or copy the script from the template again; `scripts/test-gen-contract.sh` is the mutation test.

```bash
./scripts/check-gen-contract.sh            # every rule; 0 green, 1 violations, 2 cannot run
./scripts/check-gen-contract.sh --list     # what is enforced
./scripts/check-gen-contract.sh --explain GEN-040
./scripts/test-gen-contract.sh             # every rule bites
```

### 6.2 Grow it from review findings

A review finding that recurs becomes a rule, not a longer checklist. The bar for a new rule: green on the default branch the day it lands (or shipped with a `waived_until:` block that freezes today's count and names the event that ends it); a mutation case in `scripts/test-gen-contract.sh`; a `why:` that says what breaks in production. Project-specific shapes the generic checks cannot express (a tenancy marker on every entity, a value object's `Empty`, an event label's two segments) go in `scripts/gen_contract_checks.py` as `builtin` functions.

### 6.3 The prose bar

`docs/generated-code-expectations.md` (the starter ships a skeleton) is read by the generator's consumer-QA reviewer and by anyone reviewing a regen. Its five section names are the stable interface: **Standing expectations**, **Integration contract**, **Known failure modes**, **Accepted quirks**, **Do not report**. The last two are suppression lists; keep the do-not-report table pointing at the rule IDs, so the reviewer never re-judges what the gate decides.

### 6.4 Wire it as a gate

`.specfuse/verification.yml` (`specfuse init <repo>` creates it) carries a `code` gate set. That key is what the Specfuse loop runs as its exit oracle and what the generator's harness runs against every regen. The starter's `verification.snippet.yml` is the shape: `gen-contract` and `gen-patches` first (seconds, no toolchain), `build` with `needs: [gen-contract, gen-patches]`, `tests` with `needs: [build]`, so a structural breach never pays for the .NET chain. CI runs the same order: the starter's `.github/workflows/gen-contract.yml` runs the contract, its mutation test and the patch check on every PR with no SDK; the `dotnet build` / `dotnet test` job sits beside it.

## 7. Tests and coverage

- **Generated tests live in `gen-src/`, hand-written tests in `src/`.** The Test group emits builders, fakes, the seed, and whole suites (service unit tests, mapper tests, EF configuration tests, the authorization matrix, API functional tests, event contract tests). They are regenerated like everything else.
- **Coverage measures `src/` only.** A `coverlet.runsettings` you write (the starter does not ship one) excludes `**/gen-src/**` (and `**/Migrations/**`); generated tests exercising generated code count for nothing, so the number is about the code you wrote. A floor in `.coverage-floor` and a `coverage` gate with `needs: [tests]` ratchets it.
- **Unit tests mock everything** through the generated interfaces; a hand-built `DbContext` goes through `InMemoryDbTestHelper`. Functional tests go through `ApiTestFixture`. Mark integration tests with `[Trait("Category", "Integration")]` so `--filter "Category!=Integration"` is the daily run.
- **AwesomeAssertions, never FluentAssertions** (§2.2).

## 8. Agent instructions

Put the rules an agent will need in the first thirty lines of `CLAUDE.md` (or `AGENTS.md`), before anything else, because it reads them before it reads the error. The seed from `add-component` carries rules 1, 2 and 4; add 3 and 5 when you seed the contract (§6). An older repo writes all five in:

1. `*/gen-src/**` and every `*.g.cs` are generated from `../<spec-repo>`; the next regen overwrites them. **Never edit them.** If a task seems to need it, stop: the fix belongs in the spec or the generator. Say so and note that a regen is required. The only exception is a tracked patch (§9.1), and an agent proposes one rather than writing it.
2. Before writing a model, DTO, repository, mapper, service or controller by hand, check `gen-src/`. It probably exists.
3. Hand-written code goes in `src/`: `partial` classes in the generated namespace, concrete classes deriving from the generated `*Base`, `partial` mapper hooks. Never implement a generated `I{X}Handler` or `I{Tag}ApplicationService` directly.
4. The layering (§2.2) and where the seams live (§4).
5. The regen flow (§9), and that `./scripts/check-gen-contract.sh` and `./scripts/apply-gen-patches.sh --check` are the first things to run after any regen.

## 9. The regen flow

1. **The spec change merges** in the spec repo.
2. **Regenerate on a branch of this repo** with no uncommitted work. From the spec repo root (`cleanGenerated` deletes before it writes, so the tree must be disposable):
   ```bash
   cd ../hello-orders-specs
   ./scripts/specfuse/generate.sh Domain Infrastructure Api      # one jar run per group, bundled once
   ```
   `generate.sh` refuses a destination repo with uncommitted changes. With `scripts/post-generate.sh` wired in the spec repo (§9.1), each group's tracked patches go back on as soon as it is generated.
3. **Run the contract, then build.** `./scripts/check-gen-contract.sh` and `./scripts/apply-gen-patches.sh --check` first: a red rule is a generator defect or a hand-written file in the wrong place, and either is cheaper to see before the build. Then `dotnet build` and the unit tests. Fix the hand-written `src/` that the regen broke (a renamed member, a new abstract method on a base, a new placeholder contract); never the generated side.
4. **Review by file name, not by path.** A regen rewrites the whole tree, so diff size is not a signal. Diff changed models by file name (a moved file reads as delete plus add), diff each enum's **values**, diff operation parameter lists, trace every hand-written type that mirrors a generated one, and read `CHANGELOG.md` where the generator writes one. For C# it tracks Domain entities, value objects and services and the Test group's event builders, not controllers, DTOs or EF configuration, so it complements the file-by-file review rather than replacing it. Removals are the highest-risk content of a regen and nothing mechanical catches them.
5. **One PR per component**, containing the regen and only its required follow-ups. CI runs the contract and the mutation test, then the build.
6. **Merge, then advance the baseline** in the spec repo from the merged default branch, never from a local regen:
   ```bash
   cd ../hello-orders-specs
   ./scripts/specfuse/advance-state.sh --repo Backend --dry-run
   ./scripts/specfuse/advance-state.sh --repo Backend
   ```
   and open a spec-repo PR with only the changed `.specfuse/state/<group>.json` files ([`component-repos.md` §6](component-repos.md#6-advance-the-statedir-baseline-only-from-merged-component-code)).

When generated output is wrong, file it against the generator with the generated C# that is expected, never a proposed template change; the generator agent locates the template from the output shape. If the fix cannot wait, §9.1. When the spec is wrong, the component files a `specfuse:spec-issue` in the spec repo.

### 9.1 Temporary patches, until the generator is fixed

Sometimes generated code is wrong and the fix cannot wait for a generator release: it does not compile, or it does the wrong thing in a method you cannot override. "Never edit `gen-src/`" still holds in spirit: whatever you change must survive the next regen, be visible in review, and go away the moment the generator is fixed. A tracked patch does all three.

**First, look for a way that needs no patch.** In this order:

1. **The spec is wrong.** Fix it there and regenerate, or file a `specfuse:spec-issue` in the spec repo.
2. **Work around it from `src/`** with the §5 patterns: a `partial` member, an override on the generated `*Base` or `Default{Entity}Service`, a replacement registered after the generated call, a mapper hook. These survive every regen untouched. Mark each with a `// Workaround for clabonte/generator#NNNN` comment so it is found when the fix lands.
3. **Take the operation out of generation** with `x-manual` (§5.4) when the defect is confined to one operation and the hand-written version is small.
4. **Only then, patch `gen-src/`.**

Whichever you choose, file the defect against the generator first, with the generated C# you expected (§9). The patch names that issue; a patch without one is never removed.

**How a patch works.** `gen-patches/NNNN-<name>.patch` is a `git diff` of generated files, headed by `Generator-Issue:`, `Generator-Version:` and `Reason:` lines. `gen-patches/README.md` is the index: every active patch, its issue, and what breaks without it. The starter ships the index and `scripts/apply-gen-patches.sh`, which re-applies the patches after a regen and reports one line per patch:

| Report | Meaning | Do |
|---|---|---|
| `applied` | the patch went back on cleanly | commit it with the regen |
| `already present` | right after a regen, the generator now emits the fix itself | confirm, then retire the patch |
| `FAILED` | the generated code changed around it | re-derive the patch from the new output, or retire it if the defect is gone |

`--check` is the gate: every patch is applied, carries its header, is in the index, and only modifies existing files under `gen-src/`. A regen PR that forgot to re-apply a patch fails it.

**Re-apply on every regen, automatically.** The spec repo's `generate.sh` runs a project-owned `scripts/post-generate.sh` after each group. Have it call the component's script:

```bash
#!/bin/bash
# <spec-repo>/scripts/post-generate.sh <group> <language> <destination> <basePackage>
set -euo pipefail
if [ "$2" = "C#" ] && [ -x "$3/scripts/apply-gen-patches.sh" ]; then
  "$3/scripts/apply-gen-patches.sh" "$4"
fi
```

A `FAILED` patch exits non-zero and stops the run, so a regen never finishes with a patch silently dropped.

**Making one.** On a clean regen branch, edit the generated file, write the patch with its header and add the index row; the seeded `gen-patches/README.md` has the exact commands. Commit the patch, the patched files, the index row and a **Known failure modes** entry in `docs/generated-code-expectations.md` together. That entry is how the generator's consumer-QA reviewer learns the defect is known and tracked instead of reporting it again. A coding agent proposes a patch and waits; it never creates one on its own (§8).

**Keep patches small and away from the public surface.**

- Modify, never create or delete: a new type goes in `src/`. The path manifests record what the generator emits, and a patch that adds or removes a file makes them disagree with the tree.
- Leave the header block alone: `GEN-002` and `GEN-003` still apply to a patched file.
- The regen's `CHANGELOG.md` is written before the patch goes back on, while the baseline `advance-state.sh` captures comes from your merged, patched code. A patch that changes a tracked surface (a Domain entity, value object or service signature) therefore shows up in every regen's `CHANGELOG.md`. Say so in the PR rather than chasing it.

**Retiring one.** When the issue is fixed and the generator the spec repo runs (the kit's pin, or the project's `.specfuse/generator.lock`) reaches that release, regenerate and expect `already present`. Confirm the output is right without the patch, delete the patch file, move its row to **Retired**, and remove its expectations entry and any `src/` workaround tied to it. Review the index at every pin bump: a patch whose issue is closed but that still reports `applied` means the fix did not cover your case, so comment on or reopen the issue.

### 9.2 Upgrading to generator 0.24

Every C# consumer of `eventRuntime` authors migrations at this regen, and some must be applied **before** the new code runs. [`generator-releases.md`](generator-releases.md) has the full account; this is the order of work in this repo.

**Migrations.** One regen can carry all of these in order:

| Migration | Who needs it | What to write |
|---|---|---|
| `EventOutbox.Status` holds names | Every consumer of `eventRuntime` | **Write it by hand**, see below. `dotnet ef migrations add` scaffolds only the `AlterColumn`, which leaves existing rows holding `'0'`. |
| `AggregateVersion` and `SessionKey` | Every consumer of `eventRuntime` | `dotnet ef migrations add` produces it: an `int` `AggregateVersion` (default 0) on each table of an entity that is an event's subject, and `EventOutbox.SessionKey` with its filtered index. It goes after the `Status` migration, because the index filter names the new status values. |
| `ScheduledJobRun` | Every C# consumer | `dotnet ef migrations add`. Without it every timer tick fails. |
| Outbox tenancy columns | Tenancy not named `CompanyId` / `RestaurantId` | A `RenameColumn` for a renamed tier, or a `DropColumn` for an undeclared sub-tenant. Check that column is `NULL` everywhere first if a Python producer writes into the table. |
| `dbColumn` renames | A `namingOverrides.dbColumn` whose result differs from the C# name, such as `snake_case` | `CreatedAt`, `UpdatedAt`, `ConcurrencyToken` and optional scalars take the override. **Check the migration says `RenameColumn`**: a drop and add loses the data, so edit it if EF chose that. |

```csharp
// EventOutbox.Status: ordinals to names. Run the UPDATE between the AlterColumn and the CreateIndex.
migrationBuilder.DropIndex(name: "IX_EventOutbox_Status_CreatedAt", table: "EventOutbox");
migrationBuilder.DropIndex(name: "IX_EventOutbox_Status_NextRetryAt", table: "EventOutbox");
migrationBuilder.AlterColumn<string>(name: "Status", table: "EventOutbox", type: "nvarchar(32)", maxLength: 32, nullable: false, oldClrType: typeof(int), oldType: "int");
migrationBuilder.Sql("UPDATE EventOutbox SET Status = CASE Status WHEN '0' THEN 'Pending' WHEN '1' THEN 'Sent' WHEN '2' THEN 'Failed' WHEN '3' THEN 'Poisoned' ELSE Status END");
migrationBuilder.CreateIndex(name: "IX_EventOutbox_Status_CreatedAt", table: "EventOutbox", columns: new[] { "Status", "CreatedAt" });
migrationBuilder.CreateIndex(name: "IX_EventOutbox_Status_NextRetryAt", table: "EventOutbox", columns: new[] { "Status", "NextRetryAt" });
```

Raw SQL or a dashboard reading `Status = 0` must change. Code using `OutboxStatus.Pending` does not.

**Deploy order, in one release:**

1. Apply the migrations. C# and Python from this release both fail against the old `Status` column. The old C# hosts cannot read the new one either, so their drainer fails until step 3; rows wait in the table and none is lost.
2. Add `ScheduleHeartbeat.LogCategory` to the log-floor exemption in `OpenTelemetryBuilderExtensions.cs`, or the heartbeat is dropped.
3. Deploy the C# hosts.
4. Deploy Python workers. A Python worker from before this release keeps working after the migration, for this release only.

**Hand-written code that stops compiling or behaves differently:**

- **CS7036 on a runtime function.** `EventOutboxDrainerFunction`, `EventOutboxRetentionFunction` and `EventInboxRetentionFunction` gain `ILogger<ScheduleHeartbeat> heartbeatLogger` and `IScheduledJobGuard guard` after `logger`. A test that constructs one directly passes both.
- **CS0535 or CS0115 on an application service.** A `filter`, `sort`, `page` or `pageSize` parameter on a non-queryable application GET now reaches `I{Tag}ApplicationService` as a trailing parameter with no default, such as `string? filter`. Add it to the interface method, or to the `…Core` override and any `…Authorize` override, and apply it there. Drop any workaround that read the value off `HttpContext`.
- **`DbUpdateConcurrencyException` where the last writer used to win.** On an entity that is an event's subject and is not `concurrency: optimistic`, `AggregateVersion` is the concurrency token, and a generated service answers `409`. A detached instance passed to `Update` must carry the version it read, and two concurrent child creates on such a parent can answer `409`. A hand-written `ExecuteUpdate` or raw SQL moves nothing, so move the version in that statement.
- **`InvalidOperationException` at `BufferedEventCollector.Add`.** A test or producer adding a tenant-scoped event with no tenant now fails there.
- **A wire reader looking for the tenant in the body.** A tenancy member the payload does not declare is no longer in the outbox body; read the envelope header.
- **A `400` where the client used to succeed.** `filter` accepts only `filterableProperties` plus `Id`, `CreatedAt` and `UpdatedAt`, and an enum value in a request must match the spec exactly, case included, with `"unknown"` refused unless the enum declares it or is `x-extensible`. Stored enum data is unaffected.
- **A `403` or `404` on a write.** A project declaring `tenancy` gets a write guard: a write outside the caller's visibility answers `403`, and a body reference outside it `404`, where a missing id used to be a `500` and another tenant's id was accepted.

### 9.3 Upgrading to generator 0.25

No migration is required by this release. It changes what hand-written code and tests can see:

- **A test expecting a wrapped exception.** A domain exception now arrives as itself, not inside `InternalException`, so a 401, 403, 409, 412 or 422 raised below a service no longer answers 500. A test asserting the wrapper must assert the exception, and a host filter that unwraps `InternalException` can go. A group that writes its own exception classes must declare all ten that `domainExceptions` emits.
- **A `404` from a system path.** The write guard now checks references for an unrestricted caller (`RecordVisibility.All`) too: a missing target answers `404` rather than a foreign-key `500`, and a reference into another tenant is refused for every caller. A system path that wrote a cross-tenant reference on purpose must have its column declare `x-references: none`. A pillar-bound group's guard also compares a reference to a held `Read{Entity}` replica. A guarded save of a changed reference costs one more query per target type.
- **A `400` for a bad `filter` value.** A value that cannot convert to its property's type answers `400` for every type, where several answered `500`.
- **Partitioned Service Bus topics.** The dispatcher now sends one batch per session. Rows already `Poisoned` by the old refusal stay `Poisoned`.
- **`BlastRadius` values move.** It counts the route again, and a top-level list only superuser roles may call reads `platform`. `RequiresConfirmation` does not change. Recheck anything gating on the radius.
- **Hand-written workarounds you can delete:** a filter adding `Location`, `API-Version` or `ETag`, a `<Compile Remove>` of the authorization conformance test in a spec with no roles, and a placeholder type written to get past CS0246 in a `pillar` or `domains` group.
- **`Location` on a create can be absent on purpose.** When several reads spell the created entity's key, none is set. A client must then take the id from the response body.

### 9.4 Upgrading to generator 0.26

Two steps outside the regen, then the code changes:

- **Clean up the outbox's ordinal `Status` values before deploying the C# hosts.** Both drainers stop rewriting a leftover `'0'`..`'3'`, so a row written that way after your 0.24.0 migration, by a Python worker that was not yet redeployed, is never sent. First confirm every Python worker writing to `EventOutbox` runs code from 0.24.0 or later. Then check with `SELECT COUNT(*) FROM EventOutbox WHERE Status IN ('0', '1', '2', '3');` and, if it is not 0, run once:
  ```sql
  UPDATE EventOutbox SET Status = CASE Status WHEN '0' THEN 'Pending' WHEN '1' THEN 'Sent' WHEN '2' THEN 'Failed' WHEN '3' THEN 'Poisoned' ELSE Status END WHERE Status IN ('0', '1', '2', '3');
  ```
  Then deploy the C# hosts.
- **One EF migration for `TenantDataKeys`**, in every project whose `infrastructureProject` has `DbSet<TenantDataKey>`. `State` and `Purpose` become `nvarchar(32)` and `Algorithm` `nvarchar(64)`; `KekKeyIdentifier` stays unbounded. Check that no `Algorithm` value is longer than 64 characters. **Edit the scaffolded migration before applying it:** SQL Server refuses to narrow `State` while the filtered index depends on it, so put the `DropIndex` first in `Up` and the `CreateIndex` last, and do the same in `Down`:
  ```csharp
  migrationBuilder.DropIndex(name: "UX_TenantDataKey_TenantId_Purpose_Active", table: "TenantDataKeys");
  // the three AlterColumn calls EF emitted
  migrationBuilder.CreateIndex(name: "UX_TenantDataKey_TenantId_Purpose_Active", table: "TenantDataKeys", columns: new[] { "TenantId", "Purpose" }, unique: true, filter: "[State] = 'Active'");
  ```

What hand-written code and tests can see:

- **A rolled-back unit of work no longer publishes its events.** The root `ITransactionScope` now clears the `IEventCollector` with the change tracker, so a failed `perItem` job item's buffered event is not written by the next item's save. A workaround that caught inside the item to clear the collector can go.
- **A new `validate` error: `UPDATE_MEMBER_VALUE_OBJECT_FORM`.** An `Update*` member typed as an API-model form of a value object (`UpdateDraft` beside `Draft`) never compiled in C#; it now fails `validate` (API handbook §1.5).
- **A `sort` default that names a field the entity cannot sort by** no longer turns every request without `sort` into a `400`, and an omitted optional parameter reaches the handler with its spec `default`.
- **A new artifact pair, `apiClient` and `apiClientFake`**, for a service calling another Specfuse service. Opt-in, and a group that does not register them is unchanged (`Project_File.md` §11.1).
- **MCP:** do not register `mcpHost` or `mcpEvalHarness` on a real manifest yet (`Project_File.md` §1.5).

### 9.5 Upgrading to generator 0.27

One migration, only for a project whose `namingOverrides.dbColumn` renames columns (`snake_case`, `camelCase`, …):

- **Encrypted ciphertext and blind-index columns follow `dbColumn`.** `SecretOversizedCiphertext` becomes `secret_oversized_ciphertext`, and the blind indexes `email_equality` / `phone_prefix`. **Check that the migration says `RenameColumn`**: a drop and add loses the stored ciphertext. A project with no override, or with `PascalCase`, regenerates byte-identical.

What hand-written code and tests can see:

- **CS1503 on a repository finder.** For an entity whose `searchableProperties` name owned-type members (`title.en`), `I{Aggregate}Repository` finders gain `string? search = null` after the query specification. A caller passing the `CancellationToken` by position now binds it to `search`: pass it by name, `cancellationToken: ct`, which also compiles before the regen, so that fix can land first. A Moq `Setup` or `Verify` over such a finder must pass `It.IsAny<string?>()` as its second argument; that edit does not compile on the old signature, so it goes in the regen PR. Hand-written implementations and overrides add the parameter.
- **A list returns fewer rows.** The generated list applies `search` (API handbook §9), and `TotalItems` counts only the matches. The generated service test now checks that `search` reaches the finder.
- **A 500 where a response carried `"unknown"`.** A required enum property still at `UNKNOWN` fails with `UndeclaredEnumValueException`, which names the row; fix the writer or the stored rows (`Vendor_Extensions.md` §1.4.1).
- **New `validate` errors** on the spec side: `REQUIRED_PROPERTY_MISSING`, `ENTITY_FILTERABLE_PROPERTY_MISSING`, `ENTITY_SEARCHABLE_PROPERTY_UNSEARCHABLE_STORAGE`, `OPERATION_PAGINATED_WITHOUT_PAGE_PARAMETERS`, and a wider `ARTIFACT_SCHEMA_DEPENDENCY` on `Error`.
- **Workers retry a SQL connection dropped during the login handshake** instead of dead-lettering the message, and a `QuerySpecification` filter value reaches SQL as a parameter.

**MCP hosts** (`mcpHost` is now usable on a real manifest, `Project_File.md` §1.5):

- **The host is `Stateless` by default.** `SpecfuseMcpOptions.SessionMode` was `StatefulForInitializeClients`. A client that declares elicitation is asked to confirm a write by retrying the call with a sealed state, sealed through `IDataProtectionProvider`. A host with more than one replica shares the data protection key ring **and** the `IMcpConfirmationReplayGuard` (register one before `AddSpecfuseMcp`; the default is in memory), because a confirmation is now usable once.
- **A token must name its user** in `sub`, `nameidentifier` or `upn`, or `/mcp` answers `401`. Map another claim to one of those at authentication.
- **Writes reach the service.** The MCP caller context carries `If-Match: *` through `CallerContext.ServerSetsPrecondition`, so concurrency gates no longer refuse every MCP write; REST still refuses `If-Match: *` from an ordinary caller. Events a tool's write emits now name the caller. `McpCallerContextFactory.Create` gains a required `bool writes`.
- **A refusal carries its code** in `_meta` under `dev.specfuse/errorCode`, and a structured success adds a second text block holding the JSON. A client or test expecting exactly one content block must change.

### 9.6 Upgrading to generator 0.28

No migration. What hand-written code and tests can see:

- **Spare-parent tokens.** Read `TestParentScope.IdOf(...)` in `CreateHttpClient` to turn the remaining 403 rows of spare-parent create tests green (§4).
- **A new generated unit test, `DeclaredEnumResponseConformanceTests`**, under `authMatrixTest`. It pins how `DeclaredEnumResponseAttribute` hands a refused response to the host's exception filters: each filter runs only while the exception is set and not handled, as MVC does. A host with stacked exception filters may now send a different error body than before, the one MVC would send.
- **A property named `<Entity>Id` whose type is not that entity's key type is a plain column** (`Vendor_Extensions.md` §1.7). A `string` `gadgetId` beside a uuid-keyed `Gadget` loses its `Guid` type, navigation, foreign key and write-guard lookup, and regains its `HasMaxLength`. Check the migration: it should alter the column, not drop it.
- **An echoed `****` no longer overwrites a whole-value masked string** on PUT or PATCH (`Vendor_Extensions.md` §1.5). A `pattern: '^(?!\*{4}$).*$'` guard on such a field can go.
- **Value objects stop writing `isEmpty` / `isFrozen`** into responses (`[JsonIgnore]`). A `DefaultJsonTypeInfoResolver` modifier that stripped them can go.
- **List search on a searchable enum works on the EF Core InMemory provider** through the new `EnumSearch` class, and matches case-insensitively on SQLite too. A searchable string array still fails on InMemory.
- **Compile fixes you may have patched around:** an entity named `Application` (CS0118), a no-op update test over a `required` update member (CS9035), an unread `emitted` flag (CS0219), an Arazzo payload key that is a C# keyword (CS1002; drop any `<Compile Remove>`), a `style: form, explode: false` uuid query array (CS1503; drop a patched `QueryList.g.cs` or custom binder), a fractional `example` on a `decimal` (CS0664), MCP tools over an API-model request body (CS0246) and the MCP conformance suite on multi-service servers. Re-run `scripts/apply-gen-patches.sh` and retire each patch that reports `already present` (§9.1).
- **`TestSeed` rows carrying the tenant key all name the seeded tenant.** A seeding hook that re-tenanted rows by hand can go.
- **Functional tests send a real value for a required enum query parameter or header**, and a scenario test whose workflow input defaults to a date token resolves it at run time (`Arazzo_Handbook.md` §8.4).
- **MCP:** a successful preview's summary opens with `Preview only, nothing was saved.`; composites may declare `output:` (`Project_File.md` §1.5). A tool backed by an application read model still returns no data.

### 9.7 Upgrading to generator 0.29 and 0.30

The kit pins `0.30.0` directly from `0.28.0`, so this section covers `0.28.1`, `0.29.0` and `0.30.0`. **Two of the changes need an EF migration and a deploy order.** Read the generator's `docs/ASYNC-WRITE-PATH-MIGRATION.md` before regenerating; it has the rename table.

**Migrations and deploy order**

- **Enum members of a flattened (`OwnsOne`) value object are stored as their wire string** (`#3758`). Each such column moves from `int` to `nvarchar(32)`. In the scaffolded migration, replace each `AlterColumn` of an affected column with `migrationBuilder.ConvertEnumOrdinalColumnToWireString<TEnum>(table, column, nullable: …)` (from `EnumOrdinalMigrationExtensions`, in `EnumValueConverter.g.cs`); the plain `AlterColumn` would leave `2` as `'2'`. Ship the migration in the release that ships this regen, with no enum member inserted, removed or reordered in the same regen. Once every pod runs the new release, run `ConvertEnumOrdinalStringsToWireString<TEnum>(table, column)` once per column to convert the digits an old pod wrote during the rollout. **Not additive:** the previous release cannot read the converted column.
- **`ScheduledJobRun` gains three nullable columns** (`LastSucceededAt`, `ConsecutiveFailures`, `LastFinishedAt`). Apply that migration first, then deploy the regenerated code; against an unmigrated table every tick fails. A hand-written `IScheduledJobGuard` or `IScheduledJobWatermark` still compiles (the new members have default implementations) but records nothing until you implement them, and a mock of `IScheduledJobGuard` that sets up only `TryBeginAsync` may stop running the tick body.
- **A searchable string longer than 850, or unbounded, loses its index.** Author the migration that drops it (`Vendor_Extensions.md` covers `x-unbounded` and `info.x-defaults.stringMaxLength`).

**The asynchronous write path (`0.30.0`)**

- Every service, application-service, repository and unit-of-work method that does I/O has an `…Async` twin, and generated callers use it. Write actions are `async Task<IActionResult>`. A test that mocks or verifies a sync member no longer sees the call. A hand-written implementer of `IBaseRepository`, `I{Entity}Repository` or `IUnitOfWorkTransaction` must add the async members (no default).
- The sync members are deprecated in doc comments only: `0.30.0` raises no new warning, `0.32.0` adds `[Obsolete]`, `0.34.0` removes them. A sync `…Core` override still runs. Move to the async names before `0.32.0` if you build with `-warnaserror`.
- A hand-written `SaveChangesAsync(CancellationToken)` on a repository now hides the generated one (CS0108). Delete it in the regen commit.
- A sync `SaveChanges` with no ambient transaction no longer dispatches events inline: register `eventRuntimeFunctions` or `eventRuntimeHosted`, or the outbox rows stay `Pending`.
- SQL Server retry-on-failure is on by default (`Database:RetryOnFailure`). A transient failure answers **503 with `Retry-After`** (MCP: `service_unavailable`) under `ValidateOnlyTransactionFilter`; hosts without it register `TransientFailureExceptionFilter`.

**Other breaking changes**

- **Declared string formats are enforced** (`email`, `uri`, `e164`, `iso4217` and twenty more): a request DTO member gets a validation attribute, so an invalid value that used to be stored answers 400. `apiModel` needs a Domain group registering `domainModel`.
- **`ScenarioPrincipals.TenantAwareFactory` takes a `ScenarioPrincipalEnvelope`** (`0.29.0`). A test host that assigned its own factory reads role, tenant ids, identity and subjects off the envelope.
- **MCP structured content uses the host's MVC JSON options** (`McpJson.g.cs`), so a nested value object reaches the client in camelCase, as REST writes it.
- **Functions host:** `ConfigureServiceBusSubscriptionsAsync` also reads `AzureServiceBus:ConnectionString:fullyQualifiedNamespace`; with that key and no connection string it needs a registered `TokenCredential`, or the host fails at startup.
- **A value object's optional nested value object starts as `null`**, not `Empty`; the generated unit test `Empty_NestedVO_<Name>_ShouldAlsoBeEmpty` becomes `Empty_OptionalNestedVO_<Name>_ShouldBeNull`.

**New opt-in artifacts**

- **Idempotency:** `idempotencyRuntime` (Domain), `idempotencyRuntimeApi` (API), `idempotencyRuntimeImpl` (Infrastructure) and `idempotencyRuntimeFunctions` (Functions or generic host) make `Idempotency-Key` replay the original result. Call both `AddIdempotencyStore()` and `AddIdempotency()`, and write the `IdempotencyRecords` migration (the column list is in the generator's `docs/IDEMPOTENCY.md`). The generated Domain types replace a hand-written `IIdempotencyStore` and `IdempotencyRecord` in the same namespace. `idempotencyConformanceTest` (Test group) replaces a hand-written filter test.
- **`efModelDriftTest`** (Test group) fails when the EF model has changes no migration captures. It needs the migrations in the `DbContext`'s assembly.

**Fixes you may have patched around.** Re-run `scripts/apply-gen-patches.sh` and retire each patch that reports `already present` (§9.1):

- CS0246 on a read assigned to no aggregate in a pillar-filtered group (`#3633`; drop the `<Compile Remove>`), CS0738 on a nullable tenant key (`#3706`), CS0234 on an MCP tool or composite over a `Basic*`/`New*`/`Update*` model (`#3740`, `#3742`), CS0826 on an empty array in a scenario body (`#3773`), CS0246 in a deprecation shim after a deleted context type (`#3777`).
- An optional request body (`required: false`) no longer answers 415 without a body (`#3728`); a weakened `W/"…"` ETag passes `If-Match` (`#3734`), so middleware that stripped `W/` can go.
- Generated tests: a top-level array body posts its items (`#3747`), a `$response.body#/<array>/<n> == null` past the end passes (`#3688`), a create body seeds its unique members per call (`#3752`, drop the `x-sample` workaround), and `TestParentScope` is opened only where the spare parent is bound (`#3678`).
- SoftDelete query filters name only direct parents (`#3667`): deep lookups stop recompiling over every ancestor. No migration.
- **`MaskFill.StringFill`** replaces `DateMask.StringFill`, which still compiles but will be removed. Switch hand-written references.
- **MCP:** a tool over an application read model returns the model, less the members the read policy keeps unreadable (`#3677`); `tools/list` shows a caller only the tools its scopes allow (`#3573`); tools can return restaurant-local `<name>Local` time twins (`Project_File.md` §1.5).

### 9.8 Upgrading to generator 0.31

The kit pins `0.31.0` directly from `0.30.0`. **One change needs an EF migration and a one-off job, and four others change what a client receives.** Measured on `hello-orders`: the starter's three projects regenerate and build with 0 errors.

**Do these first**

1. **Admit the provenance stamp in your contract.** Every group now writes `gen-src/specfuse-stamp.<group>.json`, and `GEN-005` ("nothing but generated C# lives under `gen-src/`") fails on it. In your seeded `gen-contract.yml`, add one line to the `gen_src_non_cs` fileset's `exclude`:
   ```yaml
     - "*/gen-src/specfuse-stamp.*.json"
   ```
   Commit the stamps with the regen. `"specsDirty": true` in one means the spec checkout had uncommitted changes.
2. **Choose who answers exceptions.** `apiProject` now generates `DeclaredErrorResponseFilter`, which answers each domain exception with the body its operation declares. A host exception filter of yours, such as the `ExceptionFilter` the kit's starter used to seed, does not combine with it:

   | Your filter is registered | What happens |
   |---|---|
   | alone, without `ValidateOnlyTransactionFilter` | yours answers, as before. The generated mapping never runs, so the bodies still do not match the spec |
   | before `ValidateOnlyTransactionFilter` | yours is **no longer reached** for any exception the generator answers, unmapped ones included |
   | after it | yours runs first and hides the generated mapping and every mapper |

   **Delete the seeded `ExceptionFilter`** and register `DeclaredErrorResponseFilter` in its place. Move any case you added to it into an `IExceptionResponseMapper` in the same PR as the regen:
   ```csharp
   public sealed class QuotaMapper : IExceptionResponseMapper
   {
       public ExceptionResponse? TryMap(Exception exception) =>
           exception is QuotaExceededException
               ? new ExceptionResponse(429, new[] { new { message = "slow down" } },
                     new Dictionary<string, string> { ["Retry-After"] = "30" })
               : null;                      // null: the next mapper, then the generated mapping
   }
   // Program.cs
   builder.Services.AddSingleton<IExceptionResponseMapper, QuotaMapper>();
   ```
3. **Replace an `IFieldUnmaskPolicy`.** It is removed with `DenyAllFieldUnmaskPolicy`. Declare `x-protection.unmask` in the spec, or move the logic to `IFieldUnmaskDecision` and the recording to `IUnmaskAuditSink`. `IFieldUnmaskDecision` is generated only when some property declares a rule, so the spec change merges first (`Vendor_Extensions.md` §1.5).
4. **On `authorization.mode: scopes`, grant `unmask` before you deploy.** A role holding only `<domain>.all` stops revealing masked fields. Run `shadow` first and read `authorization.unmask_divergence`.

**Migration and deploy order**

- **An auto-included `hasOne` child of a soft-deletable parent gains a nullable `AncestorArchivedAt` column** (`#3878`). Its soft-delete filter now reads its own row instead of joining its ancestors, which made some primary-key reads very slow to compile. In this order:
  1. Scaffold and apply the migration.
  2. Deploy the regenerated host. A generated interceptor keeps the column in step from then on.
  3. Run `AncestorArchiveReconciler.ReconcileAsync(db, ct)` once. **Until it runs, a child of an already-archived ancestor is visible.** It can be run again safely.

  A hand-written partial of the `DbContext` that overrides `SaveChanges(bool)` or `SaveChangesAsync(bool, CancellationToken)` no longer compiles (CS0111): move that work to an interceptor. A project with no such child gets none of this. `hello-orders` has none.
- **Do not apply a migration scaffolded from a per-member value-object `protection` on an older jar** (`#3863`): it drops the encrypted columns. Regenerate and scaffold again.

**What clients and tests see change**

- **Error bodies follow the spec** (`#3083`). Where an operation declares a single `Error`, the body is that object and no longer a list; a declared `412` envelope is filled, with an `ETag`. A failed model validation answers the declared `400` instead of ASP.NET's `ValidationProblemDetails` (`#3817`), whichever exception filter you use; drop a custom `InvalidModelStateResponseFactory`. An exception nobody maps is a generic `500`. Table in `API_Handbook.md` §5.
- **`minItems`, `maxItems` and `uniqueItems` answer 400** (`#3776`). Delete the handler checks that did this.
- **More operations check `If-Match`** (`#3762`). An action such as `POST /invitations/{invitationId}/resend` on an `optimistic` child now answers `412` to a stale tag before your code runs. Its base declares the public method, so your implementation becomes `protected override … {Operation}Core(…)`. Delete the hand-written precondition check and the token recording after the save. A tenancy or ownership check that must answer before the `412` moves to `{Operation}Authorize`.
- **A child under the wrong parent is a 404 on `DELETE` and `PUT`** (`#3925`). Tests that stub `Get{Child}ById[Async]` for these stub `Get{Child}For{Parent}ById[Async]` instead. A child that is its own aggregate is still not checked (`#3937`): keep your check in `…Core`.
- **A duplicate child saved through its parent answers 409, not 500** (`#3907`). `I{Aggregate}Repository` gains `Find{Child}UniqueConstraintConflict` and its async twin: delete a hand-written copy (CS0111), and add them to a class that implements the interface directly (CS0535).
- **Masked value-object members leave masked** (`#3874`), where the declared mask used to be ignored.

**MCP hosts**

- **`IApprovalStore` has a working default**, `McpInMemoryApprovalStore`, where an unregistered store used to throw. It keeps requests in one process. **With more than one replica, register a persistent `McpApprovalStoreBase`**: forgetting it no longer fails, it only loses approvals.
- **Approval by link.** Set `SpecfuseMcpOptions.ApprovalPageUrl` to a page you serve, and a client that cannot be asked in the conversation gets a link. The page decides through `McpApprovalDecisions`. **Its endpoint must refuse an MCP-audience token**, or an agent could approve its own request.
- **Several manifests on one host.** Add one stream per manifest to `EffectsStreams` (setting it together with `EffectsStream` throws), and register an `IMcpToolsetSwitch` before `AddSpecfuseMcp` to choose the toolsets a caller is served.
- **`IMcpCallerLanguageSource`** supplies a person's stored language for the confirmation question.
- **A confirmed write that declares a `previewTool` sends `If-Match` with the version its preview read**, not `*`. A mock expecting `*` changes, and a record edited meanwhile answers `precondition_failed`.
- **`x-time: floating` inputs are `McpWallClock` parameters**, not `DateTime`. Code that calls a tool method directly passes `new McpWallClock(value)`.
- **The log line `MCP call confirmed:` is now `MCP confirmation:`**, and refusals write one too. Update alerts and queries.
- An allowlisted client (`TrustedApprovalClients`) that cannot ask is still trusted for irreversible tools; mark those `confirmation: server`.

**Workers.** A pool's shutdown budget is 120 s shorter (`#3754`); a chart that reads `pools[]` follows by itself. An in-process schedule that stalls now fails liveness, and the pod restarts (`#3764`).

**Generated tests**

- **`Arrange{OperationId}`** is a partial hook on each functional test class: implement it in your half to set up state, or change a path id or the body, before the request is sent. The generated classes are now `partial`.
- A multipart part is sent with a real sample of the type the spec declares under `encoding.<part>.contentType` (`#3921`). Declare it on upload operations whose handler checks the file type.
- A test that mocks a generated get as `GetByIdAsync(id, null, …)` must accept a specification: `It.IsAny<QuerySpecification?>()` (`#3883`).

**Fixes you may have patched around.** Re-run `scripts/apply-gen-patches.sh` and retire each patch that reports `already present` (§9.1): a refused or raced save left a transaction open; a cascade delete ignored `If-Match` at the write; a `DbContext` did not compile beside an entity named `Task`; reads loaded every `hasOne` child their response does not map (`#3883`).

**Still open:** `Basic*` list models send a renamed property under its C# name, `varVersion` for `version` (`#3924`). The `If-Match` check on `{Tag}ApplicationServiceBase` can answer a `412` carrying another parent's child's ETag (`#3938`).

## 10. The audit checklist

Run from the component repo root. Every check names the section with the explanation and the fix. The IDs are stable; the interactive page uses the same ones.

### Layout (§1)

**CS-01 · The spec repo is a sibling checkout and every C# group's `destination` resolves to this repo.**
```bash
python3 -c 'import json,glob,os; p=glob.glob("../*/*-project.json")[0]; d=json.load(open(p)); print(p); [print(g["name"], os.path.realpath(os.path.join(os.path.dirname(p), g["destination"]))) for g in d["groups"] if g["language"] in ("C#","csharp")]'
```
Every printed path is this repo.

**CS-02 · One project folder per C# group `basePackage`, each with `gen-src/` and `src/`.**
```bash
for d in */gen-src; do p=${d%/gen-src}; [ -f "$p/$p.csproj" ] && [ -d "$p/src" ] && echo "ok  $p" || echo "FAIL $p"; done
```

**CS-03 · Nothing hand-written under `gen-src/`, no `.g.cs` outside it, every generated file marked.** Covered by `GEN-001` to `GEN-005`.
```bash
./scripts/check-gen-contract.sh --only GEN-001 GEN-002 GEN-003 GEN-004 GEN-005
```

### Build wiring (§2)

**CS-04 · `Directory.Build.props` turns default globbing off and compiles exactly `src\**\*.cs` and `gen-src\**\*.cs`.** `GEN-020`.
```bash
./scripts/check-gen-contract.sh --only GEN-020
```

**CS-05 · Project references express the layering.** Domain references nothing; Infrastructure never references Api; Api references Infrastructure only as the composition root. `GEN-013`, `GEN-014`, plus a look at the Api project:
```bash
./scripts/check-gen-contract.sh --only GEN-013 GEN-014 && grep -n ProjectReference *.Api/*.csproj
```

**CS-06 · A fresh regen builds with zero edits.**
```bash
dotnet build --nologo
```
Adding `-warnaserror` (or `TreatWarningsAsErrors`, §2.1) once the build is clean is a team choice, not a generator requirement.

**CS-07 · `global.json` pins the SDK; the solution lists every project.**
```bash
cat global.json && dotnet sln list 2>/dev/null || grep -c '<Project Path' *.slnx
```

**CS-08 · Generated code, the generator's path manifests and the provenance stamps are committed.** `GEN-021`, plus:
```bash
./scripts/check-gen-contract.sh --only GEN-021 && git ls-files '*/gen-src/*' | wc -l && git ls-files '*.generated-paths.json' '*/gen-src/specfuse-stamp.*.json'
```
The count is positive, and every C# group's manifest and (from generator 0.31.0) stamp are listed.

### Composition root and seams (§4)

**CS-09 · `Program.cs` calls every generated registration the groups emit.**
```bash
grep -n 'AddServices\|AddRepositories\|AddSpecfuseAuthorization\|AddConcurrencyTokenSink\|AddEventRuntime\|AddInMemoryDatabase\|AddSqlServerDatabase\|Workers()' *.Api/src/Program.cs
```
One line per registration the generated `gen-src/**/*ServiceCollectionExtensions*.g.cs` and `ConfigureServices.g.cs` files define.

**CS-10 · Exactly one `UserHelper.GetUser(ClaimsPrincipal)` exists, hand-written or generated.**
```bash
grep -rln 'class UserHelper' */src */gen-src | wc -l
```
Prints `1`.

**CS-11 · The generated error filter is registered, and no hand-written exception filter competes with it.**
```bash
grep -n 'DeclaredErrorResponseFilter\|ValidateOnlyTransactionFilter' *.Api/src/Program.cs; grep -rln 'IExceptionFilter\|ExceptionFilterAttribute' */src --include='*.cs'
```
The first command prints at least one registration. The second prints nothing (§9.8).

**CS-12 · Every placeholder contract the spec needs has a hand-written implementation.** For each row of §4.3 that applies (tenancy declared, encryption declared, concurrency in use):
```bash
grep -rn 'ITenantResourceCheck\|IRecordVisibilityResolver\|IPrincipalKeyResolver\|ICallerFieldResolver\|IDataKeyProvider\|IKeyWrapper' */src --include='*.cs' | grep -v '^.*Test' | head
```
Each contract that applies has a `class … : I…` line, and `dotnet run --project *.Api` serves a role-gated request without a `NotConfigured` exception.

**CS-13 · With a Test group, `ApiTestFixture`, `ApiTestBase` (`CreateHttpClient`, `EnsureFakeData`) and `InMemoryDbTestHelper` exist in `src/` with the namespaces the generated tests import.**
```bash
grep -rln 'class ApiTestFixture\|class ApiTestBase\|class InMemoryDbTestHelper' *.Test/src && grep -rh '^using .*Test\.' *.Test/gen-src | sort -u
```

### Extension discipline (§5)

**CS-14 · Hand-written extensions are `partial` classes in the generated type's namespace, in `src/`.**
```bash
grep -rn 'partial class' */src --include='*.cs' | head
```
No generated type is redeclared non-partial, and `GEN-030` is green.

**CS-15 · Every generated `*Base` has a concrete class deriving from it and nothing implements a generated handler interface directly.** `GEN-040` to `GEN-042`.
```bash
./scripts/check-gen-contract.sh --only GEN-040 GEN-041 GEN-042
```

**CS-16 · Mapper hooks are implemented as `partial` methods on the generated `{Aggregate}DomainMapperHooks`, never by editing the mapper.**
```bash
grep -rn 'static partial void OnAfterTo' */src --include='*.cs' | head
```

**CS-17 · Custom services and decorators are registered after the generated `AddServices()` / `AddRepositories()` calls.**
```bash
grep -n 'AddServices\|AddRepositories\|AddScoped<I' *.Api/src/Program.cs
```
Every `AddScoped<I…Service` line comes after the `AddServices()` line.

### Contract and CI (§6, §7)

**CS-18 · `gen-contract.yml` is present, the engine runs, and every rule is green.**
```bash
./scripts/check-gen-contract.sh
```

**CS-19 · `docs/generated-code-expectations.md` exists with the five section names.**
```bash
grep -n -i '^#\+ *\(Standing expectations\|Integration contract\|Known failure modes\|Accepted quirks\|Do not report\)' docs/generated-code-expectations.md
```
Five lines.

**CS-20 · `.specfuse/verification.yml` has a `code` gate set with `gen-contract`, `gen-patches`, `build` (`needs: [gen-contract, gen-patches]`) and `tests` (`needs: [build]`).**
```bash
grep -n -A2 'name: *\(gen-contract\|gen-patches\|build\|tests\)$' .specfuse/verification.yml
```

**CS-21 · CI runs the contract before the build on every pull request.**
```bash
grep -n 'check-gen-contract\|dotnet build' .github/workflows/*.yml | head
```
The contract step appears before the build step, or in its own SDK-free workflow.

**CS-22 · Coverage excludes `gen-src/` and migrations.**
```bash
grep -n 'ExcludeByFile' coverlet.runsettings
```

**CS-23 · The mutation test exists and every rule bites.**
```bash
./scripts/test-gen-contract.sh
```
`0 missed`.

### Agent instructions and workflow (§8, §9)

**CS-24 · `CLAUDE.md` or `AGENTS.md` carries the five rules of §8 near the top.**
```bash
grep -n -i 'gen-src\|never edit\|partial\|Base\|check-gen-contract' CLAUDE.md AGENTS.md 2>/dev/null | head
```

**CS-25 · The README documents the sibling layout, the regen commands and the baseline step.**
```bash
grep -n 'generate.sh\|advance-state.sh\|\.\./' README.md | head
```

**CS-26 · Every temporary patch to generated code is applied, indexed, and names a generator issue.**
```bash
./scripts/apply-gen-patches.sh --check && grep -h '^Generator-Issue:' gen-patches/*.patch 2>/dev/null
```
Exit 0, and every issue listed is still open: a closed one is a patch to retire (§9.1).

## Where to go next

- [`component-repos.md`](component-repos.md): the language-neutral rules, the commit policy and the baseline step in full
- [`add-component.md`](add-component.md): the seeded host for a new C# repo
- [`Project_File.md`](../handbooks/Project_File.md): `destination`, `basePackage`, `cleanGenerated`, `tenancy`, the C# artifact catalogue
- [`templates/component-contract/csharp/`](../templates/component-contract/csharp/): the starter contract, its mutation test, the expectations skeleton and the patch tooling
- [`csharp-component.html`](csharp-component.html): this guide as an interactive map, with the checklist you can tick off and copy
