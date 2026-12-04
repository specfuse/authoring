# Copyright 2026 Specfuse Contributors
# Licensed under the Apache License, Version 2.0. See LICENSE.
"""`specfuse authoring rank` — the scoring formula, ordering and output file (#215)."""

from __future__ import annotations

import shutil
from datetime import date
from fractions import Fraction
from pathlib import Path

import pytest

from specfuse.authoring import cli, rank

ROOT = Path(__file__).resolve().parents[1]
W = {c: Fraction(1) for c in rank.CRITERIA}
BEST = {"ci": 10, "bv": 10, "tf": 10, "coi": 1, "r": 1}
WORST = {"ci": 1, "bv": 1, "tf": 1, "coi": 10, "r": 10}


def weights(**kw) -> dict[str, Fraction]:
    return {c: Fraction(str(kw.get(c, 0))) for c in rank.CRITERIA}


# --------------------------------------------------------------------------- #
# Formula


@pytest.mark.parametrize(
    "w",
    [W, weights(ci=3, bv=3, tf=2, coi=1, r=1), weights(ci=1), weights(r=2), weights(ci=0.5, coi=2.5)],
)
def test_bounds_best_is_100_worst_is_0(w):
    assert rank.score(BEST, w) == 100
    assert rank.score(WORST, w) == 0


def test_middle_estimate():
    # All weights equal: raw for 5s = 15 - 10 = 5; min = 3 - 20 = -17; max = 30 - 2 = 28.
    mid = {c: 5 for c in rank.CRITERIA}
    assert rank.normalized(mid, W) == Fraction(100 * 22, 45)
    assert rank.score(mid, W) == 49


def test_only_ratios_matter():
    est = {"ci": 7, "bv": 6, "tf": 8, "coi": 4, "r": 3}
    a = weights(ci=3, bv=3, tf=2, coi=1, r=1)
    b = weights(ci=6, bv=6, tf=4, coi=2, r=2)
    assert rank.normalized(est, a) == rank.normalized(est, b)


def test_rounds_half_up_not_half_even():
    assert rank.round_half_up(Fraction(101, 2)) == 51  # round(50.5) gives 50
    assert rank.round_half_up(Fraction(103, 2)) == 52
    assert rank.round_half_up(Fraction(1001, 20)) == 50  # 50.05
    assert rank.round_half_up(Fraction(0)) == 0


# --------------------------------------------------------------------------- #
# Ordering


def idea(n: int, scores=None, state="ready", **kw) -> rank.Idea:
    return rank.Idea(
        idea_id=f"IDEA-{n:03d}", title=f"Idea {n}", state=state, track=kw.get("track"),
        theme=kw.get("theme"), scores=scores, criteria_revision=kw.get("rev"),
        estimated=kw.get("estimated"), bundled=kw.get("bundled", False),
        path=Path(f"/p/docs/product/backlog/IDEA-{n:03d}-x.md"),
    )


def test_ties_share_a_rank_and_sort_by_exact_value_then_id():
    w = weights(ci=1, bv=1, tf=1, coi=1, r=1)  # span 45: one CI step = 2.22 points
    hi = {"ci": 9, "bv": 9, "tf": 9, "coi": 2, "r": 2}
    same_a = {"ci": 5, "bv": 5, "tf": 5, "coi": 5, "r": 5}
    same_b = dict(same_a)
    ranked, unscored = rank.rank_ideas(
        [idea(7, same_a), idea(3, same_b), idea(9, hi), idea(2)], w,
    )
    assert [(r.rank, r.idea.idea_id) for r in ranked] == [(1, "IDEA-009"), (2, "IDEA-003"), (2, "IDEA-007")]
    assert [i.idea_id for i in unscored] == ["IDEA-002"]


def test_equal_exact_values_sort_by_id():
    w = weights(ci=1, bv=1, tf=1, coi=1, r=1)  # span 45
    a = {"ci": 6, "bv": 5, "tf": 5, "coi": 5, "r": 5}  # raw - min = 23
    b = {"ci": 5, "bv": 5, "tf": 5, "coi": 5, "r": 4}  # raw - min = 23
    c = {"ci": 5, "bv": 5, "tf": 5, "coi": 5, "r": 5}  # raw - min = 22
    ranked, _ = rank.rank_ideas([idea(1, c), idea(12, b), idea(3, a)], w)
    assert [r.idea.idea_id for r in ranked] == ["IDEA-003", "IDEA-012", "IDEA-001"]
    assert [(r.rank, r.score) for r in ranked] == [(1, 51), (1, 51), (3, 49)]


def test_unrounded_value_breaks_a_displayed_tie():
    w = weights(ci=10, bv=1, tf=0.1)  # span 99.9
    low = {"ci": 6, "bv": 1, "tf": 1, "coi": 1, "r": 1}  # 100 * 50 / 99.9 = 50.05
    high = {"ci": 6, "bv": 1, "tf": 2, "coi": 1, "r": 1}  # 100 * 50.1 / 99.9 = 50.15
    ranked, _ = rank.rank_ideas([idea(1, low), idea(2, high)], w)
    assert [(r.rank, r.score, r.idea.idea_id) for r in ranked] == [(1, 50, "IDEA-002"), (1, 50, "IDEA-001")]


def test_only_candidate_states_are_ranked_and_followers_are_skipped():
    est = dict(BEST)
    ideas = [
        idea(1, est, "idea"), idea(2, est, "shaping"), idea(3, est, "ready"), idea(4, est, "specified"),
        idea(5, est, "minted"), idea(6, est, "delivered"), idea(7, est, "parked"), idea(8, est, "dropped"),
        idea(9, est, "ready", bundled=True), idea(10, None, "parked"),
    ]
    ranked, unscored = rank.rank_ideas(ideas, W)
    assert [r.idea.idea_id for r in ranked] == ["IDEA-001", "IDEA-002", "IDEA-003", "IDEA-004"]
    assert unscored == []


# --------------------------------------------------------------------------- #
# Files and the command


DOSSIER = """---
idea_id: {id}
slug: x
state: {state}
{extra}---

# {id} — {title}

Body.
"""


def write_dossier(root: Path, n: int, title: str, state="ready", extra="") -> Path:
    path = root / "docs/product/backlog" / f"IDEA-{n:03d}-x.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(DOSSIER.format(id=f"IDEA-{n:03d}", state=state, title=title, extra=extra))
    return path


def scores_block(ci, bv, tf, coi, r, rev=1, estimated="2026-12-04") -> str:
    return (
        f"scores:\n  ci: {ci}\n  bv: {bv}\n  tf: {tf}\n  coi: {coi}\n  r: {r}\n"
        f'  criteria_revision: {rev}\n  estimated: "{estimated}"\n'
    )


@pytest.fixture
def project(tmp_path: Path) -> Path:
    scoring = tmp_path / "docs/product/scoring"
    (scoring / "priorities").mkdir(parents=True)
    shutil.copy(ROOT / "templates/backlog-scoring-criteria.template.md", scoring / "criteria.md")
    shutil.copy(ROOT / "templates/backlog-scoring-priorities.template.yml", scoring / "priorities/2026-Q4.yml")
    (scoring / "priorities/2027-Q1.yml").write_text(
        'objective: "Win the workforce segment"\nweights:\n  ci: 4\n  bv: 2\n  tf: 2\n  coi: 1\n  r: 1\n'
    )
    write_dossier(tmp_path, 1, "Shift swaps", extra="track: product\ntheme: workforce\n" + scores_block(8, 6, 7, 3, 2))
    write_dossier(tmp_path, 2, "Supplier price feed", extra="theme: supplier-cost\n" + scores_block(5, 8, 6, 7, 6, rev=1, estimated="2026-11-20"))
    write_dossier(tmp_path, 3, "Unscored", state="idea", extra="track: null\ntheme: null\n")
    write_dossier(tmp_path, 4, "Already minted", state="minted", extra=scores_block(10, 10, 10, 1, 1))
    return tmp_path


def test_templates_are_valid_inputs(tmp_path):
    scoring = tmp_path / "docs/product/scoring"
    (scoring / "priorities").mkdir(parents=True)
    shutil.copy(ROOT / "templates/backlog-scoring-criteria.template.md", scoring / "criteria.md")
    shutil.copy(ROOT / "templates/backlog-scoring-priorities.template.yml", scoring / "priorities/2027-Q1.yml")
    assert rank.load_criteria_revision(tmp_path) == 1
    p = rank.load_priorities(tmp_path)
    assert p.period == "2027-Q1" and all(v > 0 for v in p.weights.values())


def test_dossier_template_frontmatter_parses():
    import yaml

    text = (ROOT / "templates/initiative-idea-dossier.template.md").read_text()
    data = yaml.safe_load(text.split("---\n")[1])
    assert data["track"] is None and data["theme"] is None and "scores" not in data


def test_latest_priorities_file_is_active(project):
    assert rank.load_priorities(project).period == "2027-Q1"


# --------------------------------------------------------------------------- #
# Priorities cadence: files are named for the date they take effect


@pytest.mark.parametrize(
    "name, start",
    [
        ("2027-Q1", date(2027, 1, 1)),
        ("2027-Q4", date(2027, 10, 1)),
        ("2027-03", date(2027, 3, 1)),
        ("2027-W05", date(2027, 2, 1)),   # ISO week 5 of 2027 starts Monday 1 February
        ("2026-W53", date(2026, 12, 28)),  # 2026 has 53 ISO weeks
        ("2027-03-17", date(2027, 3, 17)),
    ],
)
def test_period_start(name, start):
    assert rank.period_start(name) == start


@pytest.mark.parametrize("name", ["2027-Q0", "2027-Q5", "2027-13", "2027-00", "2027-W53", "2027-W00", "2027-02-30"])
def test_period_start_rejects_impossible_periods(name):
    with pytest.raises(ValueError):
        rank.period_start(name)


@pytest.mark.parametrize("name", ["2027Q1", "q1-2027", "weights", "2027-1", "2027-W5"])
def test_period_start_ignores_other_names(name):
    assert rank.period_start(name) is None


def priorities(project, *names):
    folder = project / "docs/product/scoring/priorities"
    for old in folder.glob("*.yml"):
        old.unlink()
    for n in names:
        (folder / f"{n}.yml").write_text(f'objective: "{n}"\nweights:\n  ci: 1\n  bv: 1\n  tf: 1\n  coi: 1\n  r: 1\n')


@pytest.mark.parametrize(
    "names, active",
    [
        (["2027-Q1", "2027-03"], "2027-03"),            # monthly after quarterly: a digit sorts before Q
        (["2026-12", "2027-Q1"], "2027-Q1"),
        (["2027-03", "2027-W14"], "2027-W14"),          # weekly after monthly: W14 starts 2027-04-05
        (["2027-W14", "2027-04"], "2027-W14"),          # April 1 is before Monday of week 14
        (["2027-Q2", "2027-04-02"], "2027-04-02"),
        (["2026-W53", "2027-01-03"], "2027-01-03"),     # ISO week-year straddles the calendar year
    ],
)
def test_latest_start_date_wins_across_cadences(project, names, active):
    priorities(project, *names)
    p = rank.load_priorities(project)
    assert p.period == active
    out, _, _ = rank.build(project)
    assert f"**Period:** {active}, from {p.start.isoformat()}" in out


def test_same_start_date_is_refused(project, capsys):
    priorities(project, "2027-Q1", "2027-01")
    assert rank.run(project) == 1
    err = capsys.readouterr().err
    assert "2027-01.yml and docs/product/scoring/priorities/2027-Q1.yml both take effect on 2027-01-01" in err


@pytest.mark.parametrize(
    "name, message",
    [("march-weights", "name is not a period; use YYYY-QN, YYYY-MM, YYYY-Www or YYYY-MM-DD"),
     ("2027-13", "not a real period"),
     ("2027-W53", "not a real period")],
)
def test_a_misnamed_priorities_file_is_an_error_not_ignored(project, capsys, name, message):
    priorities(project, "2027-Q1", name)
    assert rank.run(project) == 1
    err = capsys.readouterr().err
    assert message in err and f"{name}.yml" in err


def test_writes_the_ranked_file(project, capsys):
    assert cli.main(["rank", str(project)]) == 0
    out = (project / rank.OUTPUT_FILE).read_text()
    assert "**Period:** 2027-Q1" in out
    assert "**Objective:** Win the workforce segment" in out
    assert "**Weights:** CI 4 · BV 2 · TF 2 · COI 1 · R 1" in out
    assert "**As of:** 2026-12-04" in out
    lines = [l for l in out.splitlines() if l.startswith("| 1 ") or l.startswith("| 2 ")]
    assert "[IDEA-001](backlog/IDEA-001-x.md)" in lines[0] and "workforce" in lines[0]
    assert "[IDEA-002](backlog/IDEA-002-x.md)" in lines[1]
    assert "IDEA-004" not in out
    assert "| [IDEA-003](backlog/IDEA-003-x.md) | Unscored | idea | — | — |" in out
    assert "wrote docs/product/BACKLOG_RANKED.md (2 ranked, 1 not scored)" in capsys.readouterr().out


def test_deterministic_and_check(project, capsys):
    assert rank.run(project) == 0
    first = (project / rank.OUTPUT_FILE).read_bytes()
    assert rank.run(project) == 0
    assert (project / rank.OUTPUT_FILE).read_bytes() == first
    assert "unchanged" in capsys.readouterr().out
    assert rank.run(project, check=True) == 0
    write_dossier(project, 5, "New", extra=scores_block(9, 9, 9, 1, 1))
    assert rank.run(project, check=True) == 1
    assert (project / rank.OUTPUT_FILE).read_bytes() == first  # --check writes nothing


def test_flags_estimates_under_an_older_criteria_revision(project):
    crit = project / rank.CRITERIA_FILE
    crit.write_text(crit.read_text().replace("revision: 1", "revision: 2", 1))
    out, _, _ = rank.build(project)
    assert "2026-12-04 (rev 1)" in out
    assert "older than the current 2" in out


def test_no_stale_note_when_every_estimate_is_current(project):
    out, _, _ = rank.build(project)
    assert "(rev" not in out


@pytest.mark.parametrize(
    "weights_yaml, message",
    [
        ("  ci: 1\n  bv: 1\n  tf: 1\n  coi: 1\n", "weights missing r"),
        ("  ci: -1\n  bv: 1\n  tf: 1\n  coi: 1\n  r: 1\n", "must not be negative"),
        ("  ci: 0\n  bv: 0\n  tf: 0\n  coi: 0\n  r: 0\n", "at least one weight must be positive"),
        ("  ci: true\n  bv: 1\n  tf: 1\n  coi: 1\n  r: 1\n", "must be a number"),
        ("  ci: 1\n  bv: 1\n  tf: 1\n  coi: 1\n  r: 1\n  theme: 2\n", "unknown weights theme"),
    ],
)
def test_bad_weights_are_rejected(project, capsys, weights_yaml, message):
    (project / "docs/product/scoring/priorities/2027-Q2.yml").write_text("weights:\n" + weights_yaml)
    assert rank.run(project) == 1
    err = capsys.readouterr().err
    assert message in err and "2027-Q2.yml" in err
    assert not (project / rank.OUTPUT_FILE).exists()


@pytest.mark.parametrize(
    "block, message",
    [
        ("scores:\n  ci: 11\n  bv: 1\n  tf: 1\n  coi: 1\n  r: 1\n", "scores.ci must be an integer from 1 to 10"),
        ("scores:\n  ci: 0\n  bv: 1\n  tf: 1\n  coi: 1\n  r: 1\n", "scores.ci must be an integer from 1 to 10"),
        ("scores:\n  ci: 5.5\n  bv: 1\n  tf: 1\n  coi: 1\n  r: 1\n", "scores.ci must be an integer from 1 to 10"),
        ("scores:\n  ci: 5\n  bv: 1\n  tf: 1\n  coi: 1\n", "scores missing r"),
        ("scores:\n  ci: 5\n  bv: 1\n  tf: 1\n  coi: 1\n  r: 1\n  estimated: 2026-12-04\n",
         'scores.estimated must be quoted, e.g. estimated: "2026-12-04"'),
        ('scores:\n  ci: 5\n  bv: 1\n  tf: 1\n  coi: 1\n  r: 1\n  estimated: "Dec 4"\n',
         "scores.estimated must be a YYYY-MM-DD string"),
        ("scores:\n  ci: 5\n  bv: 1\n  tf: 1\n  coi: 1\n  r: 1\n  score: 80\n", "unknown scores keys score"),
    ],
)
def test_bad_scores_are_rejected(project, capsys, block, message):
    write_dossier(project, 6, "Bad", extra=block)
    assert rank.run(project) == 1
    err = capsys.readouterr().err
    assert message in err and "IDEA-006-x.md" in err


def test_missing_priorities_is_an_error(tmp_path, capsys):
    write_dossier(tmp_path, 1, "A")
    assert rank.run(tmp_path) == 1
    assert "no priorities file" in capsys.readouterr().err


def test_no_criteria_file_still_ranks(project):
    (project / rank.CRITERIA_FILE).unlink()
    out, n, _ = rank.build(project)
    assert n == 2 and "no scoring/criteria.md" in out and "(rev" not in out
