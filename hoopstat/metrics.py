"""Derived metrics computed from basketball_reference_web_scraper season totals.

Every function takes a totals dict as returned by
``client.players_season_totals`` and is safe against zero denominators
(a player with no attempts gets ``None``, never a ZeroDivisionError).
"""

from __future__ import annotations

from typing import Mapping, Optional

Totals = Mapping[str, object]


def _num(row: Totals, key: str) -> float:
    value = row.get(key)
    if value is None:
        return 0.0
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _ratio(numerator: float, denominator: float) -> Optional[float]:
    if denominator <= 0:
        return None
    return numerator / denominator


# --- volume ---------------------------------------------------------------


def minutes(row: Totals) -> float:
    return _num(row, "minutes_played")


def rebounds(row: Totals) -> float:
    return _num(row, "offensive_rebounds") + _num(row, "defensive_rebounds")


def per_game(row: Totals, stat: str) -> Optional[float]:
    """Season total of ``stat`` divided by games played."""
    total = rebounds(row) if stat == "rebounds" else _num(row, stat)
    return _ratio(total, _num(row, "games_played"))


def per_36(row: Totals, stat: str) -> Optional[float]:
    """Rate-adjust a counting stat to a 36-minute baseline."""
    total = rebounds(row) if stat == "rebounds" else _num(row, stat)
    return _ratio(total * 36.0, minutes(row))


# --- shooting -------------------------------------------------------------


def field_goal_percentage(row: Totals) -> Optional[float]:
    return _ratio(_num(row, "made_field_goals"), _num(row, "attempted_field_goals"))


def three_point_percentage(row: Totals) -> Optional[float]:
    return _ratio(
        _num(row, "made_three_point_field_goals"),
        _num(row, "attempted_three_point_field_goals"),
    )


def free_throw_percentage(row: Totals) -> Optional[float]:
    return _ratio(_num(row, "made_free_throws"), _num(row, "attempted_free_throws"))


def effective_field_goal_percentage(row: Totals) -> Optional[float]:
    """eFG% - field goal percentage that credits a three as 1.5 twos."""
    made = _num(row, "made_field_goals") + 0.5 * _num(row, "made_three_point_field_goals")
    return _ratio(made, _num(row, "attempted_field_goals"))


def true_shooting_percentage(row: Totals) -> Optional[float]:
    """TS% - points per shooting possession, counting free throws.

    Uses Basketball Reference's 0.44 free-throw-to-possession coefficient.
    """
    attempts = _num(row, "attempted_field_goals") + 0.44 * _num(row, "attempted_free_throws")
    return _ratio(_num(row, "points"), 2.0 * attempts)


def three_point_attempt_rate(row: Totals) -> Optional[float]:
    """Share of a player's field goal attempts taken from three."""
    return _ratio(
        _num(row, "attempted_three_point_field_goals"),
        _num(row, "attempted_field_goals"),
    )


def free_throw_attempt_rate(row: Totals) -> Optional[float]:
    """Free throw attempts per field goal attempt."""
    return _ratio(_num(row, "attempted_free_throws"), _num(row, "attempted_field_goals"))


def point_breakdown(row: Totals) -> dict:
    """Points split into their three sources, as raw points and as shares.

    ``made_field_goals`` includes threes, so twos are the difference.
    """
    threes = _num(row, "made_three_point_field_goals")
    twos = _num(row, "made_field_goals") - threes
    free_throws = _num(row, "made_free_throws")
    points = {
        "two_point": 2.0 * twos,
        "three_point": 3.0 * threes,
        "free_throw": free_throws,
    }
    total = sum(points.values())
    shares = {key: _ratio(value, total) for key, value in points.items()}
    return {"points": points, "shares": shares, "total": total}


# --- production -----------------------------------------------------------


def assist_to_turnover(row: Totals) -> Optional[float]:
    return _ratio(_num(row, "assists"), _num(row, "turnovers"))


def stocks_per_36(row: Totals) -> Optional[float]:
    """Steals + blocks per 36 minutes."""
    return _ratio(36.0 * (_num(row, "steals") + _num(row, "blocks")), minutes(row))


def game_score(row: Totals) -> float:
    """John Hollinger's Game Score, applied to season totals.

    Basketball Reference reports this per box score; computing it from totals
    gives a single-number season workload proxy that divides cleanly by games.
    """
    return (
        _num(row, "points")
        + 0.4 * _num(row, "made_field_goals")
        - 0.7 * _num(row, "attempted_field_goals")
        - 0.4 * (_num(row, "attempted_free_throws") - _num(row, "made_free_throws"))
        + 0.7 * _num(row, "offensive_rebounds")
        + 0.3 * _num(row, "defensive_rebounds")
        + _num(row, "steals")
        + 0.7 * _num(row, "assists")
        + 0.7 * _num(row, "blocks")
        - 0.4 * _num(row, "personal_fouls")
        - _num(row, "turnovers")
    )


#: Metrics exposed to the CLI's --sort flag, mapped to a callable and a label.
METRICS = {
    "points": (lambda r: per_game(r, "points"), "PTS/G"),
    "rebounds": (lambda r: per_game(r, "rebounds"), "REB/G"),
    "assists": (lambda r: per_game(r, "assists"), "AST/G"),
    "steals": (lambda r: per_game(r, "steals"), "STL/G"),
    "blocks": (lambda r: per_game(r, "blocks"), "BLK/G"),
    "turnovers": (lambda r: per_game(r, "turnovers"), "TOV/G"),
    "minutes": (lambda r: per_game(r, "minutes_played"), "MIN/G"),
    "points-per-36": (lambda r: per_36(r, "points"), "PTS/36"),
    "rebounds-per-36": (lambda r: per_36(r, "rebounds"), "REB/36"),
    "assists-per-36": (lambda r: per_36(r, "assists"), "AST/36"),
    "ts": (true_shooting_percentage, "TS%"),
    "efg": (effective_field_goal_percentage, "eFG%"),
    "fg": (field_goal_percentage, "FG%"),
    "three": (three_point_percentage, "3P%"),
    "ft": (free_throw_percentage, "FT%"),
    "three-rate": (three_point_attempt_rate, "3PAr"),
    "ast-tov": (assist_to_turnover, "AST/TOV"),
    "stocks": (stocks_per_36, "STL+BLK/36"),
    "game-score": (lambda r: _ratio(game_score(r), _num(r, "games_played")), "GmSc/G"),
}

#: Metrics where a lower number is the better number.
LOWER_IS_BETTER = {"turnovers"}
