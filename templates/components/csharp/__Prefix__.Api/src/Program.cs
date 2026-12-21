// Seeded once by `specfuse authoring add-component`. Yours to change.
using {{Prefix}}.Api.Authorization;
using {{Prefix}}.Api.Filters;
using {{Prefix}}.Domain;
using {{Prefix}}.Infrastructure;
using {{Prefix}}.Infrastructure.Concurrency;
using {{Prefix}}.Infrastructure.Events;
using Microsoft.AspNetCore.Authentication.JwtBearer;

var builder = WebApplication.CreateBuilder(args);

// The generated filter answers each domain exception with the error body its operation
// declares. For an exception of your own, register an IExceptionResponseMapper rather
// than a second exception filter, which would hide this one.
builder.Services.AddControllers(options => options.Filters.Add<DeclaredErrorResponseFilter>());

// Authentication. The generated [RoleRequired] filter challenges an anonymous caller,
// so a scheme must exist, or every role-gated request fails with a 500. JWT bearer
// reads its settings from Authentication:Schemes:Bearer; for local runs,
// `dotnet user-jwts create` writes them (see README.md). Claims keep their JWT names:
// the generated reader looks for `sub` and `roles`. Point this at your identity provider.
builder.Services.AddAuthentication(JwtBearerDefaults.AuthenticationScheme)
    .AddJwtBearer(options => options.MapInboundClaims = false);

// Generated registrations (gen-src/**/ConfigureServices.g.cs and friends).
builder.Services.AddServices();
builder.Services.AddRepositories();
builder.Services.AddSpecfuseAuthorization();
builder.Services.AddConcurrencyTokenSink();

// Events are buffered per request and dispatched on commit. AddNullEventDispatcher
// drops them, which suits local runs without a broker. In production, call
// AddEventRuntime() (Azure Service Bus topics) or register a dispatcher of your own.
builder.Services.AddEventRuntimeCore().AddNullEventDispatcher();

// ConnectionStrings:Default selects SQL Server; without it the app runs on an
// in-memory database, so it starts with no infrastructure at all.
var connectionString = builder.Configuration.GetConnectionString("Default");
if (string.IsNullOrEmpty(connectionString))
    builder.Services.AddInMemoryDatabase("{{Prefix}}");
else
    builder.Services.AddSqlServerDatabase(connectionString);

var app = builder.Build();
app.UseAuthentication();
app.UseAuthorization();
app.MapControllers();
app.Run();
