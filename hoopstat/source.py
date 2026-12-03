"""Data sources.

``LiveSource`` calls basketball_reference_web_scraper and caches every response
on disk, so repeated analysis of one season hits the site once.  ``DemoSource``
synthesises a league with the same shape, so the CLI, the metrics and the report
are exercisable with no network at all.

Basketball Reference asks scrapers to stay under about 20 requests a minute;
``LiveSource`` sleeps between uncached calls to respect that.
"""

from __future__ import annotations

import json
import os
import random
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Callable, List

DEFAULT_CACHE_DIR = Path(
    os.environ.get("HOOPSTAT_CACHE", Path.home() / ".cache" / "hoopstat")
)

#: Seconds to wait between live requests (Basketball Reference rate limit).
REQUEST_INTERVAL = 3.5


class MissingDependency(RuntimeError):
    """Raised when the live source is used without the scraper installed."""


def _jsonify(value):
    """Make scraper output JSON-serialisable (enums, datetimes, nested lists)."""
    if isinstance(value, dict):
        return {key: _jsonify(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_jsonify(item) for item in value]
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if hasattr(value, "value"):  # enum member
        return value.value
    return value


class LiveSource:
    """Cached wrapper around ``basketball_reference_web_scraper.client``."""

    name = "basketball-reference.com"
    simulated = False

    def __init__(self, cache_dir: Path = DEFAULT_CACHE_DIR, refresh: bool = False):
        self.cache_dir = Path(cache_dir)
        self.refresh = refresh
        self._last_request = 0.0

    # -- plumbing ----------------------------------------------------------

    @property
    def _client(self):
        try:
            from basketball_reference_web_scraper import client
        except ImportError as exc:  # pragma: no cover - depends on environment
            raise MissingDependency(
                "basketball_reference_web_scraper is not installed.\n"
                "  pip install basketball_reference_web_scraper\n"
                "Or run with --demo to use the bundled simulated league."
            ) from exc
        return client

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_request
        if self._last_request and elapsed < REQUEST_INTERVAL:
            time.sleep(REQUEST_INTERVAL - elapsed)
        self._last_request = time.monotonic()

    def _cached(self, key: str, fetch: Callable[[], object]) -> List[dict]:
        path = self.cache_dir / f"{key}.json"
        if path.exists() and not self.refresh:
            return json.loads(path.read_text())
        self._throttle()
        payload = _jsonify(fetch())
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload))
        return payload

    # -- the API we depend on ---------------------------------------------

    def players_season_totals(self, season_end_year: int) -> List[dict]:
        return self._cached(
            f"totals-{season_end_year}",
            lambda: self._client.players_season_totals(season_end_year=season_end_year),
        )

    def players_advanced_season_totals(self, season_end_year: int) -> List[dict]:
        return self._cached(
            f"advanced-{season_end_year}",
            lambda: self._client.players_advanced_season_totals(
                season_end_year=season_end_year
            ),
        )

    def season_schedule(self, season_end_year: int) -> List[dict]:
        return self._cached(
            f"schedule-{season_end_year}",
            lambda: self._client.season_schedule(season_end_year=season_end_year),
        )

    def player_box_scores(self, day: int, month: int, year: int) -> List[dict]:
        return self._cached(
            f"box-{year:04d}-{month:02d}-{day:02d}",
            lambda: self._client.player_box_scores(day=day, month=month, year=year),
        )


# --------------------------------------------------------------------------
# Simulated league
# --------------------------------------------------------------------------

TEAMS = [
    ("ATLANTA_HAWKS", "ATL"),
    ("BOSTON_CELTICS", "BOS"),
    ("BROOKLYN_NETS", "BRK"),
    ("CHICAGO_BULLS", "CHI"),
    ("CLEVELAND_CAVALIERS", "CLE"),
    ("DALLAS_MAVERICKS", "DAL"),
    ("DENVER_NUGGETS", "DEN"),
    ("DETROIT_PISTONS", "DET"),
    ("GOLDEN_STATE_WARRIORS", "GSW"),
    ("HOUSTON_ROCKETS", "HOU"),
    ("INDIANA_PACERS", "IND"),
    ("LOS_ANGELES_CLIPPERS", "LAC"),
    ("LOS_ANGELES_LAKERS", "LAL"),
    ("MEMPHIS_GRIZZLIES", "MEM"),
    ("MIAMI_HEAT", "MIA"),
    ("MILWAUKEE_BUCKS", "MIL"),
    ("MINNESOTA_TIMBERWOLVES", "MIN"),
    ("NEW_ORLEANS_PELICANS", "NOP"),
    ("NEW_YORK_KNICKS", "NYK"),
    ("OKLAHOMA_CITY_THUNDER", "OKC"),
    ("ORLANDO_MAGIC", "ORL"),
    ("PHILADELPHIA_76ERS", "PHI"),
    ("PHOENIX_SUNS", "PHO"),
    ("PORTLAND_TRAIL_BLAZERS", "POR"),
    ("SACRAMENTO_KINGS", "SAC"),
    ("SAN_ANTONIO_SPURS", "SAS"),
    ("TORONTO_RAPTORS", "TOR"),
    ("UTAH_JAZZ", "UTA"),
    ("WASHINGTON_WIZARDS", "WAS"),
    ("CHARLOTTE_HORNETS", "CHO"),
]

_FIRST = (
    "Marcus Devin Kai Jalen Andre Tobias Rhys Omar Luka Nikola Elias Tariq Dante "
    "Isaiah Cole Mateo Shai Franz Bogdan Quinn Keon Noah Emeka Arman Dejan Riley "
    "Zion Trey Maxi Obi"
).split()
_LAST = (
    "Okafor Renfro Castellanos Vasquez Adeyemi Lindqvist Mbaye Donovan Kristiansen "
    "Haliburton Ivanovic Brakefield Nakamura Olatunji Petrovic Santos Whitlock "
    "Ahmadi Lindgren Brooks Ferreira Markkala Osei Dubois Novak Sandoval Agbaji "
    "Mitrovic Hollins Pereira"
).split()

_POSITIONS = ["POINT GUARD", "SHOOTING GUARD", "SMALL FORWARD", "POWER FORWARD", "CENTER"]


class DemoSource:
    """A synthetic league with the same field names the scraper returns.

    Deterministic for a given seed, so the demo report is reproducible.  The
    numbers are invented - anything rendered from this source is labelled as
    simulated.
    """

    name = "simulated league (no network)"
    simulated = True

    def __init__(self, seed: int = 20260101):
        self.seed = seed

    def _rng(self, salt: str) -> random.Random:
        return random.Random(f"{self.seed}:{salt}")

    def players_season_totals(self, season_end_year: int) -> List[dict]:
        rng = self._rng(f"totals-{season_end_year}")
        rows = []
        for team, _abbr in TEAMS:
            for depth in range(12):
                rows.append(self._player(rng, team, depth, season_end_year))
        return rows

    def _player(self, rng, team, depth, season_end_year) -> dict:
        name = f"{rng.choice(_FIRST)} {rng.choice(_LAST)}"
        slug = name.lower().replace(" ", "")[:7] + f"{rng.randrange(100):02d}"
        games = rng.randint(55, 82) if depth < 8 else rng.randint(20, 70)
        # Starters play more and shoot more; bench players much less.
        load = max(0.18, 1.0 - 0.09 * depth) * rng.uniform(0.82, 1.18)
        minutes = round(games * 36.0 * load * rng.uniform(0.75, 1.0))
        position = _POSITIONS[min(4, depth % 5)]
        big = position in ("POWER FORWARD", "CENTER")

        fga = round(minutes * rng.uniform(0.32, 0.52))
        three_rate = rng.uniform(0.05, 0.3) if big else rng.uniform(0.25, 0.62)
        three_attempts = round(fga * three_rate)
        three_made = round(three_attempts * rng.uniform(0.28, 0.42))
        two_attempts = fga - three_attempts
        two_made = round(two_attempts * rng.uniform(0.44, 0.62 if big else 0.55))
        fta = round(fga * rng.uniform(0.12, 0.42))
        ftm = round(fta * (rng.uniform(0.6, 0.78) if big else rng.uniform(0.74, 0.92)))

        made_fg = two_made + three_made
        points = 2 * two_made + 3 * three_made + ftm
        return {
            "slug": slug,
            "name": name,
            "positions": [position],
            "age": rng.randint(19, 38),
            "team": team,
            "games_played": games,
            "games_started": games if depth < 5 else rng.randint(0, 12),
            "minutes_played": minutes,
            "made_field_goals": made_fg,
            "attempted_field_goals": fga,
            "made_three_point_field_goals": three_made,
            "attempted_three_point_field_goals": three_attempts,
            "made_free_throws": ftm,
            "attempted_free_throws": fta,
            "offensive_rebounds": round(minutes * rng.uniform(0.02, 0.1 if big else 0.04)),
            "defensive_rebounds": round(minutes * rng.uniform(0.08, 0.24 if big else 0.13)),
            "assists": round(minutes * rng.uniform(0.02, 0.06 if big else 0.22)),
            "steals": round(minutes * rng.uniform(0.01, 0.055)),
            "blocks": round(minutes * rng.uniform(0.004, 0.08 if big else 0.02)),
            "turnovers": round(minutes * rng.uniform(0.02, 0.09)),
            "personal_fouls": round(minutes * rng.uniform(0.05, 0.12)),
            "points": points,
        }

    def players_advanced_season_totals(self, season_end_year: int) -> List[dict]:
        from . import metrics

        rows = []
        for row in self.players_season_totals(season_end_year):
            rng = self._rng(f"adv-{row['slug']}")
            ts = metrics.true_shooting_percentage(row) or 0.0
            minutes = row["minutes_played"] or 1
            # Share of a ~100-possession team game the player ends himself.
            possessions = (
                row["attempted_field_goals"]
                + 0.44 * row["attempted_free_throws"]
                + row["turnovers"]
            )
            usage = 48.0 * possessions / minutes
            rows.append(
                {
                    "slug": row["slug"],
                    "name": row["name"],
                    "positions": row["positions"],
                    "age": row["age"],
                    "team": row["team"],
                    "games_played": row["games_played"],
                    "minutes_played": minutes,
                    "player_efficiency_rating": round(rng.uniform(6, 31), 1),
                    "true_shooting_percentage": round(ts, 3),
                    "three_point_attempt_rate": round(
                        metrics.three_point_attempt_rate(row) or 0.0, 3
                    ),
                    "free_throw_attempt_rate": round(
                        metrics.free_throw_attempt_rate(row) or 0.0, 3
                    ),
                    "usage_percentage": round(usage, 1),
                    "box_plus_minus": round(rng.uniform(-5.5, 8.5), 1),
                    "win_shares": round(rng.uniform(-0.6, 13.0), 1),
                    "win_shares_per_48_minutes": round(rng.uniform(-0.03, 0.26), 3),
                    "value_over_replacement_player": round(rng.uniform(-0.8, 6.5), 1),
                }
            )
        return rows

    def season_schedule(self, season_end_year: int) -> List[dict]:
        rng = self._rng(f"schedule-{season_end_year}")
        # A strength rating per team drives plausible scores and standings.
        strength = {team: rng.gauss(0, 4.5) for team, _ in TEAMS}
        games = []
        day = datetime(season_end_year - 1, 10, 22, 19, 0)
        names = [team for team, _ in TEAMS]
        for round_index in range(27):
            order = names[:]
            rng.shuffle(order)
            for i in range(0, len(order), 2):
                home, away = order[i], order[i + 1]
                margin = strength[home] - strength[away] + 2.8 + rng.gauss(0, 11)
                base = rng.gauss(114, 7)
                home_score = round(base + margin / 2)
                away_score = round(base - margin / 2)
                if home_score == away_score:
                    home_score += 1
                games.append(
                    {
                        "start_time": (day.isoformat() + "+00:00"),
                        "away_team": away,
                        "away_team_score": away_score,
                        "home_team": home,
                        "home_team_score": home_score,
                    }
                )
            day = day + timedelta(days=3)
        return games

    def player_box_scores(self, day: int, month: int, year: int) -> List[dict]:
        rng = self._rng(f"box-{year}-{month}-{day}")
        rows = []
        for team, _ in TEAMS[: 2 * rng.randint(2, 6)]:
            for _ in range(9):
                name = f"{rng.choice(_FIRST)} {rng.choice(_LAST)}"
                fga = rng.randint(2, 24)
                made = rng.randint(0, fga)
                threes = rng.randint(0, max(0, made))
                ftm = rng.randint(0, 12)
                rows.append(
                    {
                        "slug": name.lower().replace(" ", "")[:7],
                        "name": name,
                        "team": team,
                        "location": "HOME",
                        "opponent": TEAMS[rng.randrange(len(TEAMS))][0],
                        "outcome": rng.choice(["WIN", "LOSS"]),
                        "seconds_played": rng.randint(300, 2400),
                        "made_field_goals": made,
                        "attempted_field_goals": fga,
                        "made_three_point_field_goals": threes,
                        "attempted_three_point_field_goals": threes + rng.randint(0, 6),
                        "made_free_throws": ftm,
                        "attempted_free_throws": ftm + rng.randint(0, 4),
                        "offensive_rebounds": rng.randint(0, 5),
                        "defensive_rebounds": rng.randint(0, 12),
                        "assists": rng.randint(0, 12),
                        "steals": rng.randint(0, 4),
                        "blocks": rng.randint(0, 4),
                        "turnovers": rng.randint(0, 6),
                        "personal_fouls": rng.randint(0, 6),
                        "game_score": round(rng.uniform(-2, 34), 1),
                    }
                )
        return rows


def get_source(demo: bool = False, refresh: bool = False, cache_dir=DEFAULT_CACHE_DIR):
    return DemoSource() if demo else LiveSource(cache_dir=cache_dir, refresh=refresh)
