"""Command-line entry point for the authoring kit — `specfuse authoring`.

The suite is driven through the single `specfuse` command; the umbrella
dispatches `specfuse authoring …` into `specfuse.authoring.cli:_run` by dotted
path, so that name is public API and must not be renamed without a matching
change in the umbrella's DELEGATED_COMMANDS.

The flat `specfuse-authoring` script stays in [project.scripts] as a deprecated
alias for standalone installs; it comes out in the coordinated 1.0.0 release
train, once every component has migrated its own references.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__


def _prog() -> str:
    """The command name to print in usage/--version.

    Taken from how the CLI was actually invoked, because both spellings reach
    this same function: the umbrella rewrites sys.argv when it dispatches
    `specfuse authoring …`, while the deprecated flat script calls it directly.
    Anything that is not literally the flat script — the umbrella, `python -m`,
    a test harness — gets the subcommand form, so `specfuse authoring --help`
    prints usage a reader can paste back.
    """
    invoked = Path(sys.argv[0] or "").name
    return invoked if invoked == "specfuse-authoring" else "specfuse authoring"


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    # `generate` passes every following token verbatim to the jar, including
    # leading-dash flags (argparse REMAINDER mishandles a leading '-'), so
    # intercept it before argparse touches the tail.
    if raw and raw[0] == "generate":
        from . import generator
        return generator.generate(raw[1:])

    prog = _prog()
    parser = argparse.ArgumentParser(
        prog=prog,
        description="Bootstrap Specfuse projects, run the spec->code generator, and rank the initiative backlog.",
    )
    parser.add_argument("--version", action="version", version=f"{prog} {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Bootstrap a new Specfuse project.")
    p_init.add_argument("target", type=Path, help="Target directory for the new project.")
    p_init.add_argument("--name", help="Project name (kebab-case). Prompted if omitted.")
    p_init.add_argument("--token", help="Project token (lowercase alnum). Prompted if omitted.")
    p_init.add_argument("--domain", help="Initial domain (kebab-case). Prompted if omitted.")
    p_init.add_argument("-y", "--yes", action="store_true", help="Don't prompt to overwrite a non-empty dir.")

    p_upgrade = sub.add_parser(
        "upgrade",
        help="Update kit-owned files (handbooks, samples, schemas, scripts) in an existing project.",
    )
    p_upgrade.add_argument("target", type=Path, help="Existing project directory.")
    p_upgrade.add_argument(
        "-n", "--dry-run", action="store_true",
        help="Report what would change without writing anything.",
    )
    p_upgrade.add_argument(
        "--migrate-dossiers", action="store_true",
        help="Also add the dossier template's newer front-matter fields to older idea dossiers, as empty values.",
    )

    # `refresh` predates the versioned overlay and synced only handbooks and
    # samples, blindly. Kept as an alias so existing muscle memory and docs
    # keep working; it now runs the overlay.
    p_refresh = sub.add_parser("refresh", help="Deprecated alias for `upgrade`.")
    p_refresh.add_argument("target", type=Path, help="Existing project directory.")
    p_refresh.add_argument("-n", "--dry-run", action="store_true", help=argparse.SUPPRESS)

    p_comp = sub.add_parser(
        "add-component",
        help="Seed a component repo (C# backend or Python services) beside the spec repo, once.",
    )
    p_comp.add_argument("language", choices=("csharp", "python"), help="Component language.")
    p_comp.add_argument("directory", help="Directory to create beside the spec repo, e.g. Backend.")
    p_comp.add_argument("--project", type=Path, help="Project file (default: the one *-project.json here).")
    p_comp.add_argument("--namespace", help="C# root namespace (default: the project name in PascalCase).")
    p_comp.add_argument("--group-prefix", default="", help="Prefix for the new group names, to avoid clashes.")
    p_comp.add_argument("--no-generate", action="store_true", help="Seed only; don't run generate.sh.")
    p_comp.add_argument("-n", "--dry-run", action="store_true", help="Report what would be created.")

    p_rank = sub.add_parser(
        "rank",
        help="Score the initiative backlog and write docs/product/BACKLOG_RANKED.md.",
    )
    p_rank.add_argument(
        "project", type=Path, nargs="?", default=Path("."),
        help="Product-specs repo root (default: the current directory).",
    )
    p_rank.add_argument(
        "--check", action="store_true",
        help="Write nothing; exit 1 when BACKLOG_RANKED.md is out of date.",
    )

    p_status = sub.add_parser(
        "status",
        help="Show where product definition stands: the idea funnel, what is owed, initiatives. Read only.",
    )
    p_status.add_argument(
        "project", type=Path, nargs="?", default=Path("."),
        help="Product-specs repo root (default: the current directory).",
    )
    p_status.add_argument(
        "--json", action="store_true",
        help="Print the report as JSON (docs/coordinator-contract.md); times in UTC.",
    )
    p_status.add_argument(
        "--orchestrator", type=Path,
        help="Orchestration repo path (default: repos.orchestrator in .specfuse/authoring/config.yml, else ../orchestrator).",
    )
    p_status.add_argument(
        "--stale-days", type=int, default=90, metavar="N",
        help="An idea or shaping idea with no blocking question owes a park decision after N days in its state (default 90).",
    )

    p_gen = sub.add_parser(
        "generate",
        help="Run the pinned generator (downloads/verifies the jar on demand).",
    )
    p_gen.add_argument("args", nargs=argparse.REMAINDER, help="Arguments passed through to the generator jar.")

    ns = parser.parse_args(argv)

    if ns.command == "init":
        from . import bootstrap
        return bootstrap.init(
            ns.target, name=ns.name, token=ns.token, domain=ns.domain, assume_yes=ns.yes
        )
    if ns.command in ("upgrade", "refresh"):
        if ns.command == "refresh":
            print(
                f"{prog}: `refresh` is deprecated — use `upgrade`.",
                file=sys.stderr,
            )
        from . import bootstrap
        return bootstrap.upgrade(ns.target, dry_run=ns.dry_run,
                                 migrate_dossiers=getattr(ns, "migrate_dossiers", False))
    if ns.command == "add-component":
        from . import component
        return component.add_component(
            ns.language, ns.directory, project_file=ns.project, namespace=ns.namespace,
            group_prefix=ns.group_prefix, generate=not ns.no_generate, dry_run=ns.dry_run,
        )
    if ns.command == "rank":
        from . import rank
        return rank.run(ns.project, check=ns.check)
    if ns.command == "status":
        from . import status
        return status.run(ns.project, as_json=ns.json, orchestrator=ns.orchestrator, stale_days=ns.stale_days)
    if ns.command == "generate":
        from . import generator
        return generator.generate(ns.args)
    return 1


def _run() -> int:
    """Entry point wrapper that survives a closed stdout.

    Piping into a reader that exits early — `… | head`, `… | grep -q` — closes
    the pipe under us. Python then fails to flush stdout at shutdown and exits
    120 with a BrokenPipeError traceback, which looks like a crash in the CLI
    rather than the normal end of a pipeline. Redirect the dangling stdout to
    devnull and report the conventional SIGPIPE status instead.
    """
    import os

    try:
        rc = main()
        sys.stdout.flush()
        return rc
    except BrokenPipeError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 128 + 13  # conventional SIGPIPE exit status


if __name__ == "__main__":
    raise SystemExit(_run())
