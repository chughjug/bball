"""Field names returned by basketball_reference_web_scraper.

The library returns plain dicts (or rows, in CSV mode) whose keys are stable
across versions.  Centralising them here means a rename upstream is a one-file
fix, and it documents exactly what this package assumes about the API.

Reference: https://jaebradley.github.io/basketball_reference_web_scraper/api/
"""

#: client.players_season_totals(season_end_year=...)
SEASON_TOTALS_FIELDS = (
    "slug",
    "name",
    "positions",
    "age",
    "team",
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

#: client.players_advanced_season_totals(season_end_year=...)
ADVANCED_TOTALS_FIELDS = (
    "slug",
    "name",
    "positions",
    "age",
    "team",
    "games_played",
    "minutes_played",
    "player_efficiency_rating",
    "true_shooting_percentage",
    "three_point_attempt_rate",
    "free_throw_attempt_rate",
    "offensive_rebound_percentage",
    "defensive_rebound_percentage",
    "total_rebound_percentage",
    "assist_percentage",
    "steal_percentage",
    "block_percentage",
    "turnover_percentage",
    "usage_percentage",
    "offensive_win_shares",
    "defensive_win_shares",
    "win_shares",
    "win_shares_per_48_minutes",
    "offensive_box_plus_minus",
    "defensive_box_plus_minus",
    "box_plus_minus",
    "value_over_replacement_player",
)

#: client.season_schedule(season_end_year=...)
SCHEDULE_FIELDS = (
    "start_time",
    "away_team",
    "away_team_score",
    "home_team",
    "home_team_score",
)

#: client.player_box_scores(day=..., month=..., year=...)
PLAYER_BOX_SCORE_FIELDS = (
    "slug",
    "name",
    "team",
    "location",
    "opponent",
    "outcome",
    "seconds_played",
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
    "game_score",
)


def team_name(value) -> str:
    """Render a Team enum member (or a plain string) as a readable name."""
    raw = getattr(value, "value", value)
    return str(raw).replace("_", " ").title()


def team_key(value) -> str:
    """A stable dict key for a team, whether it arrives as an enum or a string."""
    return str(getattr(value, "value", value)).upper().replace(" ", "_")


def position_names(value) -> list:
    """Normalise the `positions` field (a list of Position enums) to strings."""
    if value is None:
        return []
    if not isinstance(value, (list, tuple, set)):
        value = [value]
    return [str(getattr(p, "value", p)).replace("_", " ").title() for p in value]


#: Basketball Reference's three-letter codes, keyed by the Team enum value.
TEAM_ABBREVIATIONS = {
    "ATLANTA_HAWKS": "ATL",
    "BOSTON_CELTICS": "BOS",
    "BROOKLYN_NETS": "BRK",
    "CHARLOTTE_HORNETS": "CHO",
    "CHARLOTTE_BOBCATS": "CHA",
    "CHICAGO_BULLS": "CHI",
    "CLEVELAND_CAVALIERS": "CLE",
    "DALLAS_MAVERICKS": "DAL",
    "DENVER_NUGGETS": "DEN",
    "DETROIT_PISTONS": "DET",
    "GOLDEN_STATE_WARRIORS": "GSW",
    "HOUSTON_ROCKETS": "HOU",
    "INDIANA_PACERS": "IND",
    "LOS_ANGELES_CLIPPERS": "LAC",
    "LOS_ANGELES_LAKERS": "LAL",
    "MEMPHIS_GRIZZLIES": "MEM",
    "MIAMI_HEAT": "MIA",
    "MILWAUKEE_BUCKS": "MIL",
    "MINNESOTA_TIMBERWOLVES": "MIN",
    "NEW_JERSEY_NETS": "NJN",
    "NEW_ORLEANS_HORNETS": "NOH",
    "NEW_ORLEANS_PELICANS": "NOP",
    "NEW_YORK_KNICKS": "NYK",
    "OKLAHOMA_CITY_THUNDER": "OKC",
    "ORLANDO_MAGIC": "ORL",
    "PHILADELPHIA_76ERS": "PHI",
    "PHOENIX_SUNS": "PHO",
    "PORTLAND_TRAIL_BLAZERS": "POR",
    "SACRAMENTO_KINGS": "SAC",
    "SAN_ANTONIO_SPURS": "SAS",
    "SEATTLE_SUPERSONICS": "SEA",
    "TORONTO_RAPTORS": "TOR",
    "UTAH_JAZZ": "UTA",
    "VANCOUVER_GRIZZLIES": "VAN",
    "WASHINGTON_BULLETS": "WSB",
    "WASHINGTON_WIZARDS": "WAS",
}


def team_abbreviation(value) -> str:
    """Three-letter code for a team, falling back to initials."""
    key = team_key(value)
    if key in TEAM_ABBREVIATIONS:
        return TEAM_ABBREVIATIONS[key]
    return "".join(word[0] for word in key.split("_") if word)[:3] or key[:3]
