"""`specfuse authoring rank` — score the initiative backlog and write BACKLOG_RANKED.md.

Implements the scoring model of docs/decision-backlog-themes-and-scoring.md
(specfuse/authoring#214, #215). Each backlog dossier may carry a `scores`
estimate (five criteria, integers 1-10); the active priorities file supplies
five weights. The score is

    raw   = WCI·CI + WBV·BV + WTF·TF − WCOI·COI − WR·R
    min   = (WCI + WBV + WTF)·1  − (WCOI + WR)·10
    max   = (WCI + WBV + WTF)·10 − (WCOI + WR)·1
    score = round_half_up(100 · (raw − min) / (max − min))

against those fixed bounds, so a score does not move when other ideas are
added or removed. max − min is 9·ΣW, positive whenever one weight is.

The output is deterministic: the same dossiers, criteria and priorities give
the same bytes. Nothing in it comes from the clock; the header's "as of" date
is the latest estimate among the ranked ideas.

Priorities files are named for the date they take effect, at whatever cadence
the project plans: a quarter (2027-Q1), a month (2027-03), an ISO week
(2027-W05) or a day (2027-03-17). The active file is the one with the latest
start date, so a project can change cadence without renaming anything. It is
not "the latest up to today": that would read the clock.
"""

from __future__ import annotations

import datetime as _dt
import re
import sys
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

import yaml

CRITERIA = ("ci", "bv", "tf", "coi", "r")
BENEFITS = ("ci", "bv", "tf")
COSTS = ("coi", "r")
LABELS = {"ci": "CI", "bv": "BV", "tf": "TF", "coi": "COI", "r": "R"}

# States an idea can be ranked in: still a candidate, not yet minted or ended.
RANKED_STATES = ("idea", "shaping", "ready", "specified")

PRODUCT_DIR = Path("docs/product")
BACKLOG_DIR = PRODUCT_DIR / "backlog"
SCORING_DIR = PRODUCT_DIR / "scoring"
CRITERIA_FILE = SCORING_DIR / "criteria.md"
PRIORITIES_DIR = SCORING_DIR / "priorities"
OUTPUT_FILE = PRODUCT_DIR / "BACKLOG_RANKED.md"

_QUARTER = re.compile(r"^(\d{4})-Q(\d)$")
_MONTH = re.compile(r"^(\d{4})-(\d{2})$")
_WEEK = re.compile(r"^(\d{4})-W(\d{2})$")
_DAY = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
PERIOD_FORMATS = "YYYY-QN, YYYY-MM, YYYY-Www or YYYY-MM-DD"
_FRONTMATTER = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", re.S)
_IDEA_FILE = re.compile(r"^IDEA-\d+.*\.md$")
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SCORES_KEYS = frozenset(CRITERIA) | {"criteria_revision", "estimated"}
_TITLE = re.compile(r"^#\s+IDEA-\d+\s*[—–-]+\s*(.+?)\s*$", re.M)


class RankError(Exception):
    """An input the command cannot rank from. The message names the file."""


# --------------------------------------------------------------------------- #
# The formula


def normalized(scores: dict[str, int], weights: dict[str, Fraction]) -> Fraction:
    """The exact 0-100 value before rounding."""
    raw = sum(weights[c] * scores[c] for c in BENEFITS) - sum(weights[c] * scores[c] for c in COSTS)
    benefit_w = sum(weights[c] for c in BENEFITS)
    cost_w = sum(weights[c] for c in COSTS)
    low = benefit_w * 1 - cost_w * 10
    high = benefit_w * 10 - cost_w * 1
    return Fraction(100) * (raw - low) / (high - low)


def round_half_up(value: Fraction) -> int:
    """Round a non-negative value half up: 50.5 gives 51 (Python's round() gives 50)."""
    return int((value + Fraction(1, 2)) // 1)


def score(scores: dict[str, int], weights: dict[str, Fraction]) -> int:
    return round_half_up(normalized(scores, weights))


# --------------------------------------------------------------------------- #
# Inputs


@dataclass(frozen=True)
class Priorities:
    period: str
    start: _dt.date
    path: Path
    objective: str
    weights: dict[str, Fraction]


@dataclass(frozen=True)
class Idea:
    idea_id: str
    title: str
    state: str
    track: str | None
    theme: str | None
    scores: dict[str, int] | None
    criteria_revision: int | None
    estimated: str | None
    bundled: bool
    path: Path


def _weight(value: object, key: str, where: Path) -> Fraction:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RankError(f"{where}: weights.{key} must be a number, got {value!r}")
    w = Fraction(str(value))
    if w < 0:
        raise RankError(f"{where}: weights.{key} must not be negative, got {value}")
    return w


def period_start(name: str) -> _dt.date | None:
    """The date a priorities file named `name` (without .yml) takes effect.

    None when the name is not one of the period formats. Raises ValueError for
    a name in a period format that is not a real period (2027-Q5, 2027-13,
    2027-W53 in a 52-week year, 2027-02-30).
    """
    if m := _QUARTER.match(name):
        year, quarter = int(m[1]), int(m[2])
        if not 1 <= quarter <= 4:
            raise ValueError(f"quarter {quarter} is not 1-4")
        return _dt.date(year, 3 * (quarter - 1) + 1, 1)
    if m := _MONTH.match(name):
        return _dt.date(int(m[1]), int(m[2]), 1)
    if m := _WEEK.match(name):
        return _dt.date.fromisocalendar(int(m[1]), int(m[2]), 1)
    if _DAY.match(name):
        return _dt.date.fromisoformat(name)
    return None


def load_priorities(root: Path) -> Priorities:
    """The active priorities file: the one with the latest start date.

    Every `*.yml` in the folder must be named for a period. A file that is not
    would otherwise be ignored without a word, and a project that named its
    monthly weights differently would keep ranking on old ones. Two files that
    start on the same day (2027-Q1 and 2027-01) are ambiguous and refused.
    """
    folder = root / PRIORITIES_DIR
    dated: list[tuple[_dt.date, Path]] = []
    for path in sorted(folder.glob("*.yml")) if folder.is_dir() else []:
        where = path.relative_to(root)
        try:
            start = period_start(path.stem)
        except ValueError as exc:
            raise RankError(f"{where}: not a real period ({exc})") from None
        if start is None:
            raise RankError(f"{where}: name is not a period; use {PERIOD_FORMATS}")
        dated.append((start, path))
    if not dated:
        raise RankError(
            f"no priorities file: expected {PRIORITIES_DIR}/<period>.yml, named {PERIOD_FORMATS} "
            "(starter: .specfuse/authoring/templates/backlog-scoring-priorities.template.yml)"
        )
    dated.sort()
    for (a_start, a), (b_start, b) in zip(dated, dated[1:]):
        if a_start == b_start:
            raise RankError(
                f"{a.relative_to(root)} and {b.relative_to(root)} both take effect on "
                f"{a_start.isoformat()}; keep one"
            )
    start, path = dated[-1]
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise RankError(f"{path.relative_to(root)}: not valid YAML: {exc}") from None
    where = path.relative_to(root)
    if not isinstance(data, dict) or not isinstance(data.get("weights"), dict):
        raise RankError(f"{where}: needs a `weights:` mapping with {', '.join(CRITERIA)}")
    raw = data["weights"]
    missing = [c for c in CRITERIA if c not in raw]
    if missing:
        raise RankError(f"{where}: weights missing {', '.join(missing)}")
    unknown = sorted(set(raw) - set(CRITERIA))
    if unknown:
        raise RankError(f"{where}: unknown weights {', '.join(map(str, unknown))}")
    weights = {c: _weight(raw[c], c, where) for c in CRITERIA}
    if not any(weights.values()):
        raise RankError(f"{where}: at least one weight must be positive")
    objective = data.get("objective")
    return Priorities(
        period=path.stem,
        start=start,
        path=path,
        objective=str(objective).strip() if objective is not None else "",
        weights=weights,
    )


def _frontmatter(path: Path, root: Path) -> tuple[dict, str]:
    text = path.read_text(encoding="utf-8")
    m = _FRONTMATTER.match(text)
    if not m:
        raise RankError(f"{path.relative_to(root)}: no YAML frontmatter")
    try:
        data = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError as exc:
        raise RankError(f"{path.relative_to(root)}: frontmatter is not valid YAML: {exc}") from None
    if not isinstance(data, dict):
        raise RankError(f"{path.relative_to(root)}: frontmatter is not a mapping")
    return data, text[m.end():]


def load_criteria_revision(root: Path) -> int | None:
    """criteria.md's `revision:`, or None when the project has no criteria file."""
    path = root / CRITERIA_FILE
    if not path.is_file():
        return None
    data, _ = _frontmatter(path, root)
    rev = data.get("revision")
    if isinstance(rev, bool) or not isinstance(rev, int) or rev < 1:
        raise RankError(f"{CRITERIA_FILE}: `revision:` must be a positive integer, got {rev!r}")
    return rev


def _estimated(value: object, where: Path) -> str | None:
    """`scores.estimated` as the mint schema takes it: a quoted YYYY-MM-DD string.

    Unquoted, YAML reads the value as a date object, and the registry's
    `validate-frontmatter` rejects it at mint. Rejecting it here too means a
    dossier `rank` accepts is one `initiative-intake` can copy unchanged.
    """
    if value is None:
        return None
    if isinstance(value, _dt.date):
        raise RankError(
            f'{where}: scores.estimated must be quoted, e.g. estimated: "{value.isoformat()}" '
            "(unquoted, YAML reads a date and the registry rejects it at mint)"
        )
    if not isinstance(value, str) or not _ISO_DATE.match(value):
        raise RankError(f"{where}: scores.estimated must be a YYYY-MM-DD string, got {value!r}")
    return value


def _optional_str(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _scores(block: object, where: Path) -> tuple[dict[str, int], int | None, str | None]:
    if not isinstance(block, dict):
        raise RankError(f"{where}: `scores` must be a mapping")
    missing = [c for c in CRITERIA if c not in block]
    if missing:
        raise RankError(f"{where}: scores missing {', '.join(missing)}")
    unknown = sorted(map(str, set(block) - _SCORES_KEYS))
    if unknown:
        raise RankError(
            f"{where}: unknown scores keys {', '.join(unknown)} "
            "(the block takes only ci, bv, tf, coi, r, criteria_revision, estimated)"
        )
    out: dict[str, int] = {}
    for c in CRITERIA:
        v = block[c]
        if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= 10:
            raise RankError(f"{where}: scores.{c} must be an integer from 1 to 10, got {v!r}")
        out[c] = v
    rev = block.get("criteria_revision")
    if rev is not None and (isinstance(rev, bool) or not isinstance(rev, int) or rev < 1):
        raise RankError(f"{where}: scores.criteria_revision must be a positive integer, got {rev!r}")
    return out, rev, _estimated(block.get("estimated"), where)


def load_ideas(root: Path) -> list[Idea]:
    """Every dossier under docs/product/backlog/, parsed. Errors name the file."""
    folder = root / BACKLOG_DIR
    if not folder.is_dir():
        raise RankError(f"no backlog: expected dossiers in {BACKLOG_DIR}/")
    ideas = []
    for path in sorted(p for p in folder.iterdir() if p.is_file() and _IDEA_FILE.match(p.name)):
        where = path.relative_to(root)
        data, body = _frontmatter(path, root)
        idea_id = data.get("idea_id")
        if not isinstance(idea_id, str) or not idea_id.startswith("IDEA-"):
            raise RankError(f"{where}: `idea_id` must be IDEA-NNN, got {idea_id!r}")
        title_match = _TITLE.search(body)
        scores = rev = estimated = None
        if data.get("scores") is not None:
            scores, rev, estimated = _scores(data["scores"], where)
        ideas.append(
            Idea(
                idea_id=idea_id,
                title=title_match.group(1) if title_match else "",
                state=str(data.get("state", "")),
                track=_optional_str(data.get("track")),
                theme=_optional_str(data.get("theme")),
                scores=scores,
                criteria_revision=rev,
                estimated=estimated,
                bundled=bool(data.get("bundled_into")),
                path=path,
            )
        )
    return ideas


# --------------------------------------------------------------------------- #
# Ranking and rendering


def _id_key(idea_id: str) -> tuple[int, str]:
    digits = re.sub(r"\D", "", idea_id)
    return (int(digits) if digits else 0, idea_id)


@dataclass(frozen=True)
class Ranked:
    rank: int
    score: int
    exact: Fraction
    idea: Idea


def rank_ideas(ideas: list[Idea], weights: dict[str, Fraction]) -> tuple[list[Ranked], list[Idea]]:
    """Ranked rows and the unscored candidates.

    Order: score descending, then the unrounded value descending, then the
    idea id ascending. Ideas with the same displayed score share a rank
    (1, 2, 2, 4).
    """
    candidates = [i for i in ideas if i.state in RANKED_STATES and not i.bundled]
    scored = [i for i in candidates if i.scores is not None]
    unscored = sorted((i for i in candidates if i.scores is None), key=lambda i: _id_key(i.idea_id))
    rows = sorted(
        ((score(i.scores, weights), normalized(i.scores, weights), i) for i in scored),
        key=lambda t: (-t[0], -t[1], _id_key(t[2].idea_id)),
    )
    ranked: list[Ranked] = []
    for pos, (s, exact, idea) in enumerate(rows, start=1):
        shared = ranked and ranked[-1].score == s
        ranked.append(Ranked(rank=ranked[-1].rank if shared else pos, score=s, exact=exact, idea=idea))
    return ranked, unscored


def _fmt_weight(w: Fraction) -> str:
    if w.denominator == 1:
        return str(w.numerator)
    return format(float(w), "g")


def _cell(text: str | None) -> str:
    return (text or "—").replace("|", "\\|")


def _link(idea: Idea, root: Path) -> str:
    rel = idea.path.relative_to(root / PRODUCT_DIR).as_posix()
    return f"[{idea.idea_id}]({rel})"


def render(
    root: Path,
    priorities: Priorities,
    criteria_revision: int | None,
    ranked: list[Ranked],
    unscored: list[Idea],
) -> str:
    estimates = [r.idea.estimated for r in ranked if r.idea.estimated]
    as_of = max(estimates) if estimates else None
    weights = " · ".join(f"{LABELS[c]} {_fmt_weight(priorities.weights[c])}" for c in CRITERIA)
    prio_rel = priorities.path.relative_to(root / PRODUCT_DIR).as_posix()

    out = [
        "<!-- Generated by `specfuse authoring rank`. Do not edit by hand: change the",
        "     dossiers, scoring/criteria.md or scoring/priorities/, then rerun it. -->",
        "",
        "# Ranked initiative backlog",
        "",
        f"- **Period:** {priorities.period}, from {priorities.start.isoformat()} ([`{prio_rel}`]({prio_rel}))",
        f"- **Objective:** {priorities.objective or '—'}",
        f"- **Weights:** {weights}",
        f"- **Criteria revision:** {criteria_revision if criteria_revision is not None else '— (no scoring/criteria.md)'}",
        f"- **As of:** {as_of or '—'} (the latest estimate among the ranked ideas)",
        "",
        "Score is 0–100 against fixed bounds: 100 is the best possible estimate",
        "(10 on every benefit, 1 on cost and risk), 0 the worst. Ranked: ideas in",
        f"{', '.join(f'`{s}`' for s in RANKED_STATES)} that are not folded into another idea.",
        "",
    ]
    if ranked:
        out += [
            "| Rank | Score | Idea | Title | State | Track | Theme | CI | BV | TF | COI | R | Estimated |",
            "|---:|---:|---|---|---|---|---|---:|---:|---:|---:|---:|---|",
        ]
        any_stale = False
        for r in ranked:
            i = r.idea
            est = i.estimated or "—"
            stale = (
                criteria_revision is not None
                and (i.criteria_revision is None or i.criteria_revision < criteria_revision)
            )
            if stale:
                any_stale = True
                est += f" (rev {i.criteria_revision if i.criteria_revision is not None else '?'})"
            out.append(
                f"| {r.rank} | {r.score} | {_link(i, root)} | {_cell(i.title)} | {i.state} "
                f"| {_cell(i.track)} | {_cell(i.theme)} | "
                + " | ".join(str(i.scores[c]) for c in CRITERIA)
                + f" | {est} |"
            )
        if any_stale:
            out += [
                "",
                f"`(rev N)`: estimated under criteria revision N, older than the current {criteria_revision}. "
                "`(rev ?)`: the estimate records no revision. Re-estimate with `ideation-shape`.",
            ]
    else:
        out.append("No scored ideas yet.")
    out += ["", "## Not scored", ""]
    if unscored:
        out += ["| Idea | Title | State | Track | Theme |", "|---|---|---|---|---|"]
        for i in unscored:
            out.append(f"| {_link(i, root)} | {_cell(i.title)} | {i.state} | {_cell(i.track)} | {_cell(i.theme)} |")
    else:
        out.append("None.")
    return "\n".join(out) + "\n"


def build(root: Path) -> tuple[str, int, int]:
    priorities = load_priorities(root)
    criteria_revision = load_criteria_revision(root)
    ranked, unscored = rank_ideas(load_ideas(root), priorities.weights)
    return render(root, priorities, criteria_revision, ranked, unscored), len(ranked), len(unscored)


def run(root: Path, *, check: bool = False) -> int:
    """CLI body. 0 = written or up to date; 1 = bad input or (with check) stale file."""
    root = root.resolve()
    try:
        text, n_ranked, n_unscored = build(root)
    except RankError as exc:
        print(f"specfuse authoring rank: {exc}", file=sys.stderr)
        return 1
    target = root / OUTPUT_FILE
    current = target.read_text(encoding="utf-8") if target.is_file() else None
    if check:
        if current == text:
            print(f"{OUTPUT_FILE} is up to date")
            return 0
        print(
            f"specfuse authoring rank: {OUTPUT_FILE} is out of date; run `specfuse authoring rank`",
            file=sys.stderr,
        )
        return 1
    if current != text:
        target.write_text(text, encoding="utf-8")
        verb = "wrote"
    else:
        verb = "unchanged"
    print(f"{verb} {OUTPUT_FILE} ({n_ranked} ranked, {n_unscored} not scored)")
    return 0
