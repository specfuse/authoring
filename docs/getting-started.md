<!--
Copyright 2026 Specfuse Contributors
Licensed under the Apache License, Version 2.0. See LICENSE.
-->

# Getting started

This guide takes you from zero to a generated backend: install the kit, bootstrap a project, author your first domain, validate it, and run the generator.

## 1. Prerequisites

| Tool | Why | Check |
|---|---|---|
| **Python 3.10+** | runs the `specfuse` CLI | `python3 --version` |
| **[pipx](https://pipx.pypa.io/)** or **[uv](https://docs.astral.sh/uv/)** | installs the CLI as an isolated app | `pipx --version` / `uv --version` |
| **Java 21+ (JRE)** | the code generator is a Java binary | `java -version` |
| **[Claude Code](https://claude.com/claude-code)** (optional) | the `/specfuse-authoring:*` authoring skills | — |
| **GitHub access token** | only needed to run `generate` (pulls the private generator) | see §6 |
| **Node.js + [redocly](https://redocly.com/docs/cli/) + [Spectral](https://github.com/stoplight/spectral)** | the project's `scripts/specfuse/` bundle and lint your specs | `redocly --version` / `spectral --version` |
| **PyYAML, in the `python3` on your PATH** | several `scripts/specfuse/` helpers parse YAML — notably the AsyncAPI bundle step | `python3 -c 'import yaml'` |

**PyYAML goes in your `python3`, not in the CLI's install.** The project scripts run with whatever `python3` is on your PATH. pipx or uv keeps the CLI in its own isolated environment, so neither installing the CLI nor `pipx inject` makes PyYAML visible to them. Pick one:

```bash
python3 -m venv .venv && . .venv/bin/activate && pip install PyYAML   # any OS; activate it before running the scripts
sudo apt install python3-yaml                                          # Debian / Ubuntu
sudo dnf install python3-pyyaml                                        # Fedora
python3 -m pip install --user PyYAML                                   # where your python3 allows it (not on PEP 668-managed installs such as Homebrew)
```

For the Node tools: `npm install -g @redocly/cli @stoplight/spectral-cli`.

You do **not** need to clone this repo. The CLI ships every kit asset (handbooks, samples, templates, schemas) inside the package, and the Claude Code authoring assets ship as the `specfuse-authoring` plugin in the `specfuse/specfuse` marketplace.

## 2. Install the CLI and bootstrap a project

```bash
pipx install specfuse               # the whole Specfuse suite (isolated CLI app)
#   (or: uv tool install specfuse)
specfuse authoring init ~/projects/my-app
```

The kit is one component of the suite, and the suite is driven through the single `specfuse` command: `specfuse authoring …` is this kit, and `pipx upgrade specfuse` / `uv tool upgrade specfuse` pulls every component's new release. There are no extras to name and no install flags to remember.

> A bare `pip install` into a system Python is blocked on PEP-668 externally-managed environments (Debian/Ubuntu, Homebrew). Use `pipx` (then `pipx upgrade specfuse`) or a virtualenv.

> **Standalone install.** `pip install specfuse-authoring` remains supported for using the kit alone or as a library, and its flat `specfuse-authoring` command is a deprecated alias until 1.0.0 — drop the `specfuse ` prefix from the commands in this guide. Install one way or the other, not both: the two installs provide the same flat command name, pipx will not repoint a shim another venv owns (`File exists at ~/.local/bin/specfuse-authoring and points to … Not modifying.`), and the loser's upgrades stop changing what actually runs. `specfuse doctor` reports which install owns each command.

You'll be prompted for three things (or pass them as flags for non-interactive use):

| Prompt | Flag | Example | Rules |
|---|---|---|---|
| Project name | `--name` | `my-app` | kebab-case |
| Project token | `--token` | `myapp` | lowercase alphanumeric, no dots — used as the channel-address prefix (`myapp.events`) |
| Initial domain | `--domain` | `order` | kebab-case |

```bash
specfuse authoring init ~/projects/my-app --name my-app --token myapp --domain order
```

This creates a complete project skeleton: the `api/specs/v1/` tree, a `{name}-project.json` generator config, a `CLAUDE.md`, the authoring contract (handbooks + samples) scaffolded into `.specfuse/authoring/`, and a `.claude/settings.json` wired to the `specfuse-authoring` plugin.

```bash
cd ~/projects/my-app
git init && git add . && git commit -m "Initial bootstrap from spec-authoring-kit"
```

### Install the authoring plugin

The design and validation skills (and the 5 design sub-agents) ship as the `specfuse-authoring` plugin in the shared `specfuse` marketplace. `init` auto-wires the plugin into `.claude/settings.json`, but install it once in Claude Code with:

```
/plugin marketplace add specfuse/specfuse
/plugin install specfuse-authoring@specfuse
```

The skills read the authoring contract from `.specfuse/authoring/` (scaffolded by `init`).

## 3. Author your first domain

The [handbooks](../handbooks/) are the authoritative spec-authoring contract. Start here:

| To design… | Read | Command |
|---|---|---|
| An entity or endpoint | [`API_Handbook.md`](../handbooks/API_Handbook.md) + [`samples/endpoint-samples.yaml`](../samples/endpoint-samples.yaml) | author by hand |
| An async event / scheduled job | [`AsyncAPI_Handbook.md`](../handbooks/AsyncAPI_Handbook.md) | `/specfuse-authoring:design-async` |
| A cross-domain scenario | [`Arazzo_Handbook.md`](../handbooks/Arazzo_Handbook.md) | `/specfuse-authoring:design-scenario` |
| A setup recipe | [`Arazzo_Handbook.md`](../handbooks/Arazzo_Handbook.md) §7 | `/specfuse-authoring:design-recipe` |
| AI agent access policy | [`AI_Access_Policy_Framework.md`](../handbooks/AI_Access_Policy_Framework.md) | copy the template |

The skills run inside Claude Code in your project directory. The bundled [`examples/hello-orders/`](../examples/hello-orders/) is a complete worked reference — pattern-match against it.

> **`aiAccess` is required on every entity.** Each `x-entity` must declare an `aiAccess` block. For entities the AI must not touch, use the canonical Tier 0 form `operations: []` with a `reason`. See `Vendor_Extensions.md` §1.1.1.

## 4. Validate

Inside Claude Code, the kit's skills validate your specs against the handbook rules:

```
/specfuse-authoring:validate            # OpenAPI surface
/specfuse-authoring:validate-async      # AsyncAPI messages and operations
/specfuse-authoring:validate-scenarios  # Arazzo scenarios and recipes
```

## 5. Generate code

The generator turns your validated specs into backend, frontend, and worker artifacts:

```bash
specfuse authoring generate generate --group "<group name>" <project>-project.json
```

Everything after `specfuse authoring generate` goes to the generator unchanged, so name the generator's own command (`generate`, `validate`, `baseline`, …) first. Its `--group` takes one group per run.

On first run the CLI resolves the generator pinned for your kit version (see [`generator.lock`](../generator.lock)), or the project's own `.specfuse/generator.lock` when it has one ([generator access](generator-access.md)), downloads it, **verifies its SHA-256**, caches it under `~/.specfuse/jars/`, and runs it. Subsequent runs use the cache.

Generated code lands in the component repos named by each group's `destination`. See [Setting up component repos](component-repos.md) for the layout, commit policy, and regen flow.

## 6. Generator access (token setup)

The generator is distributed as a private release asset. To pull it, the CLI needs **one** of:

- **GitHub CLI** — install [`gh`](https://cli.github.com/) and `gh auth login`. The CLI uses it transparently. *(recommended)*
- **A token** — export a GitHub token with read access to the generator-distribution repo:
  ```bash
  export SPECFUSE_TOKEN=ghp_xxx
  ```

Your kit maintainer issues the access. Revoking the token revokes the generator; the kit itself stays usable. The cache and config live under `~/.specfuse/` (override with `$SPECFUSE_HOME`). Full setup, CI tokens, and troubleshooting: [`generator-access.md`](generator-access.md).

If no generator is pinned yet for your kit version, `generate` exits with a clear message — upgrade the kit once a generator-bearing release is available.

## 7. Keep assets current

When the kit ships an update, pull it into your project:

```bash
specfuse authoring upgrade ~/projects/my-app
```

Add `--dry-run` to see what would change before anything is written.

This overlays the kit-owned files from the installed package — the handbooks, samples and Spectral schemas under `.specfuse/authoring/`, plus the `scripts/specfuse/` tooling the skills call — and re-asserts the plugin config in `.claude/settings.json`. **Your specs are never touched**: `api/`, `CLAUDE.md`, your project file and `.gitignore` are seeded once at `init` and owned by you thereafter.

### What upgrade will and will not do

`upgrade` records a sha256 of every file it writes in `.specfuse/authoring/.scaffold-manifest`. That record is what lets it tell three otherwise identical-looking files apart:

| Situation | What happens |
|---|---|
| Kit file, untouched | Replaced silently |
| Kit file you edited | Replaced, with a warning naming the file |
| File the kit never wrote, sitting in a kit directory | **Kept**, with a note — never deleted |
| Kit file dropped from a newer release | Removed, but only because the manifest proves the kit wrote it |

So edits to shipped handbooks or scripts do not survive an upgrade — that is the contract, and the warning tells you which file lost changes. Send improvements upstream instead (see [`CONTRIBUTING.md`](../CONTRIBUTING.md)).

A project scaffolded by a **newer** kit than the one installed is refused rather than rolled back:

```
Error: refusing downgrade: … was scaffolded by kit 0.6.0, but the installed kit is 0.5.5.
Upgrade the CLI first: pipx upgrade specfuse (or `pipx upgrade specfuse-authoring` on a standalone install)
```

Projects created before the overlay existed have no manifest. They are adopted on first `upgrade` — it reports `kit unversioned -> <version>`, writes everything, and stays quiet about pre-existing edits it has no baseline for.

**Your idea dossiers are yours, so `upgrade` leaves them alone.** When the dossier template has gained front-matter fields that older dossiers lack, `upgrade` says how many dossiers would change. To add the fields, run `specfuse authoring upgrade <project> --migrate-dossiers`; add `--dry-run` first to see what it would do. It adds only the missing fields, as empty values (`null` or `[]`), and changes nothing already there: `state_changed` stays `null` until a skill next changes the idea's state, so no time is guessed. A missing field whose template default is a real value, such as `autonomy_guess`, is reported for you to set.

To pull newer skills themselves, run `/plugin update specfuse-authoring@specfuse` inside Claude Code.

## Where to go next

- [`flows.html`](flows.html) — interactive map of the lifecycle, project layout, skills, validation and upgrades; also in your project at `.specfuse/authoring/docs/flows.html`
- [`README.md`](../README.md) — kit overview and asset map
- [`handbooks/`](../handbooks/) — the full authoring contract
- [`coordinator-contract.md`](coordinator-contract.md) — what a tool reading your project from outside may rely on, such as stable `flows.html` links
- [`component-repos.md`](component-repos.md) — setting up the repos that receive generated code
- [`examples/hello-orders/`](../examples/hello-orders/) — a complete worked project
- [`compatibility.md`](../compatibility.md) — kit ↔ generator version matrix
- [`CONTRIBUTING.md`](../CONTRIBUTING.md) — contributing back to the kit
