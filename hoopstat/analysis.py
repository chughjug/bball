"""Leaderboards, team aggregation and standings built from scraper output."""

from __future__ import annotations

from collections import defaultdict
from typing import Iterable, List, Optional, Sequence

from . import metrics
from .schema import position_names, team_key, team_name

#: A player needs this many minutes per team game to qualify for a rate title,
#: mirroring the NBA's 58.4% (2000/82) minutes threshold.
QUALIFYING_MINUTES_PER_GAME = 24.4

#: Rate metrics are meaningless at tiny volume, so they carry a minutes filter.
RATE_METRICS = {"ts", "efg", "fg", "three", "ft", "three-rate", "ast-tov", "stocks"}


def merge_totals(totals: Sequence[dict]) -> List[dict]:
    """Collapse a traded player's per-team rows into one season row.

    Basketball Reference lists a traded player once per team plus a combined
    ``TOTAL`` row; ``players_season_totals`` returns only the per-team rows, so
    summing by slug is what reproduces the season line.  Teams are kept as a
    list in ``teams`` and the last team is used for display.
    """
    counting = (
        "games_played",
        "games_started",
        "minutes_played",
        "made_field_goals",
        "attempted_field_goals",
        "made_three_point_field_goals",
        "attempted_three_point_field_goals",
        "made_free_throws",
        "attempted_free_throws",
        "offensive_rebounds",
        "defensive_rebounds",
        "assists",
        "steals",
        "blocks",
        "turnovers",
        "personal_fouls",
        "points",
    )
    merged: dict = {}
    for row in totals:
        slug = row.get("slug") or row.get("name")
        if slug not in merged:
            merged[slug] = dict(row)
            merged[slug]["teams"] = [team_key(row.get("team"))]
            continue
        target = merged[slug]
        for field in counting:
            target[field] = (target.get(field) or 0) + (row.get(field) or 0)
        key = team_key(row.get("team"))
        if key not in target["teams"]:
            target["teams"].append(key)
        target["team"] = row.get("team")
    return list(merged.values())


def qualified(rows: Iterable[dict], team_games: int = 82) -> List[dict]:
    """Players with enough minutes to appear on a rate leaderboard."""
    floor = QUALIFYING_MINUTES_PER_GAME * team_games
    return [r for r in rows if (r.get("minutes_played") or 0) >= floor]


def leaderboard(
    totals: Sequence[dict],
    metric: str = "points",
    limit: int = 15,
    team: Optional[str] = None,
    position: Optional[str] = None,
    min_minutes: Optional[float] = None,
    team_games: int = 82,
) -> List[dict]:
    """Rank players by one metric from ``metrics.METRICS``.

    Rate metrics get a minutes qualifier by default; counting metrics do not.
    """
    if metric not in metrics.METRICS:
        raise KeyError(
            f"unknown metric {metric!r}; choose from {', '.join(sorted(metrics.METRICS))}"
        )
    compute, label = metrics.METRICS[metric]

    rows = merge_totals(totals)
    if team:
        wanted = team_key(team)
        rows = [r for r in rows if wanted in (r.get("teams") or [team_key(r.get("team"))])]
    if position:
        wanted_pos = position.upper()
        rows = [
            r
            for r in rows
            if any(wanted_pos in p.upper() for p in position_names(r.get("positions")))
        ]

    if min_minutes is None and metric in RATE_METRICS:
        min_minutes = QUALIFYING_MINUTES_PER_GAME * team_games
    if min_minutes:
        rows = [r for r in rows if (r.get("minutes_played") or 0) >= min_minutes]

    scored = []
    for row in rows:
        value = compute(row)
        if value is None:
            continue
        scored.append({**row, "metric": metric, "label": label, "value": value})

    scored.sort(key=lambda r: r["value"], reverse=metric not in metrics.LOWER_IS_BETTER)
    return scored[:limit]


def team_totals(totals: Sequence[dict]) -> List[dict]:
    """Sum player totals into one row per team."""
    buckets: dict = defaultdict(lambda: defaultdict(float))
    for row in totals:
        key = team_key(row.get("team"))
        bucket = buckets[key]
        for field, value in row.items():
            if isinstance(value, (int, float)) and field != "age":
                bucket[field] += value
    out = []
    for key, bucket in buckets.items():
        row = {"team": key, "name": team_name(key), **{k: v for k, v in bucket.items()}}
        out.append(row)
    out.sort(key=lambda r: r["name"])
    return out


def standings(schedule: Sequence[dict]) -> List[dict]:
    """Win/loss records and point differential from a season schedule.

    Games that have not been played yet (null scores) are skipped, so this works
    mid-season as well as on a finished year.
    """
    table: dict = defaultdict(
        lambda: {"wins": 0, "losses": 0, "points_for": 0, "points_against": 0, "games": 0}
    )
    for game in schedule:
        home_score = game.get("home_team_score")
        away_score = game.get("away_team_score")
        if home_score is None or away_score is None:
            continue
        home = team_key(game.get("home_team"))
        away = team_key(game.get("away_team"))
        for team, scored, allowed in ((home, home_score, away_score), (away, away_score, home_score)):
            entry = table[team]
            entry["games"] += 1
            entry["points_for"] += scored
            entry["points_against"] += allowed
            entry["wins" if scored > allowed else "losses"] += 1

    rows = []
    for team, entry in table.items():
        games = entry["games"] or 1
        rows.append(
            {
                "team": team,
                "name": team_name(team),
                "wins": entry["wins"],
                "losses": entry["losses"],
                "games": entry["games"],
                "win_percentage": entry["wins"] / games,
                "points_for_per_game": entry["points_for"] / games,
                "points_against_per_game": entry["points_against"] / games,
                "point_differential": (entry["points_for"] - entry["points_against"]) / games,
            }
        )
    rows.sort(key=lambda r: (-r["win_percentage"], -r["point_differential"]))
    return rows


def shooting_profile(totals: Sequence[dict], limit: int = 10) -> List[dict]:
    """Top scorers with their points split by shot type."""
    top = leaderboard(totals, metric="points", limit=limit)
    out = []
    for row in top:
        breakdown = metrics.point_breakdown(row)
        games = row.get("games_played") or 1
        out.append(
            {
                "name": row.get("name"),
                "team": team_key(row.get("team")),
                "points_per_game": row["value"],
                "two_point": breakdown["points"]["two_point"] / games,
                "three_point": breakdown["points"]["three_point"] / games,
                "free_throw": breakdown["points"]["free_throw"] / games,
            }
        )
    return out
