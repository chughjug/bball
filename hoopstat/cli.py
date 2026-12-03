"""hoopstat command line interface."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import date, datetime
from pathlib import Path

from . import analysis, metrics
from .report import build_report
from .schema import position_names, team_abbreviation, team_key, team_name
from .source import MissingDependency, get_source


def _season_default() -> int:
    today = date.today()
    return today.year + 1 if today.month >= 10 else today.year


def _fmt(value, digits=1):
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def _print_table(headers, rows) -> None:
    widths = [len(h) for h in headers]
    cells = []
    for row in rows:
        row = [str(c) for c in row]
        cells.append(row)
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))
    align = ["<" if i < 2 else ">" for i in range(len(headers))]
    line = "  ".join(f"{h:{align[i]}{widths[i]}}" for i, h in enumerate(headers))
    print(line)
    print("  ".join("-" * w for w in widths))
    for row in cells:
        print("  ".join(f"{c:{align[i]}{widths[i]}}" for i, c in enumerate(row)))


def _emit(args, headers, rows, records) -> None:
    if args.format == "json":
        json.dump(records, sys.stdout, indent=2, default=str)
        print()
    elif args.format == "csv":
        writer = csv.DictWriter(sys.stdout, fieldnames=list(records[0].keys()) if records else [])
        writer.writeheader()
        writer.writerows(records)
    else:
        _print_table(headers, rows)


# --- commands -------------------------------------------------------------


def cmd_leaders(args, source) -> int:
    totals = source.players_season_totals(args.season)
    rows = analysis.leaderboard(
        totals,
        metric=args.sort,
        limit=args.limit,
        team=args.team,
        position=args.position,
        min_minutes=args.min_minutes,
    )
    if not rows:
        print("No players matched those filters.", file=sys.stderr)
        return 1
    label = rows[0]["label"]
    percent = label.endswith("%") or args.sort == "three-rate"

    records, table = [], []
    for rank, row in enumerate(rows, 1):
        value = row["value"]
        shown = f"{100 * value:.1f}" if percent else f"{value:.2f}"
        records.append(
            {
                "rank": rank,
                "name": row.get("name"),
                "team": team_abbreviation(row.get("team")),
                "games_played": row.get("games_played"),
                "minutes_played": row.get("minutes_played"),
                args.sort: round(value, 4),
            }
        )
        table.append(
            [
                rank,
                row.get("name"),
                team_abbreviation(row.get("team")),
                row.get("games_played"),
                _fmt(metrics.per_game(row, "minutes_played")),
                shown,
            ]
        )
    _emit(args, ["#", "Player", "Tm", "G", "MIN/G", label], table, records)
    return 0


def cmd_player(args, source) -> int:
    totals = analysis.merge_totals(source.players_season_totals(args.season))
    needle = args.name.lower()
    matches = [r for r in totals if needle in str(r.get("name", "")).lower()]
    if not matches:
        print(f"No player matching {args.name!r} in {args.season}.", file=sys.stderr)
        return 1
    if len(matches) > 1 and not args.all:
        print("Several players match:", file=sys.stderr)
        for row in matches[:20]:
            print(f"  {row['name']} ({team_abbreviation(row.get('team'))})", file=sys.stderr)
        return 1

    for row in matches:
        teams = " / ".join(team_abbreviation(t) for t in row.get("teams", [row.get("team")]))
        print(f"\n{row.get('name')}  ·  {teams}  ·  "
              f"{', '.join(position_names(row.get('positions'))) or 'n/a'}  ·  age {row.get('age')}")
        print(f"{row.get('games_played')} games ({row.get('games_started')} started), "
              f"{row.get('minutes_played')} minutes\n")
        pairs = [
            ("PTS/G", _fmt(metrics.per_game(row, "points"))),
            ("REB/G", _fmt(metrics.per_game(row, "rebounds"))),
            ("AST/G", _fmt(metrics.per_game(row, "assists"))),
            ("STL/G", _fmt(metrics.per_game(row, "steals"))),
            ("BLK/G", _fmt(metrics.per_game(row, "blocks"))),
            ("TOV/G", _fmt(metrics.per_game(row, "turnovers"))),
            ("MIN/G", _fmt(metrics.per_game(row, "minutes_played"))),
            ("PTS/36", _fmt(metrics.per_36(row, "points"))),
            ("REB/36", _fmt(metrics.per_36(row, "rebounds"))),
            ("AST/36", _fmt(metrics.per_36(row, "assists"))),
            ("FG%", _fmt(100 * (metrics.field_goal_percentage(row) or 0))),
            ("3P%", _fmt(100 * (metrics.three_point_percentage(row) or 0))),
            ("FT%", _fmt(100 * (metrics.free_throw_percentage(row) or 0))),
            ("eFG%", _fmt(100 * (metrics.effective_field_goal_percentage(row) or 0))),
            ("TS%", _fmt(100 * (metrics.true_shooting_percentage(row) or 0))),
            ("3PAr", _fmt(metrics.three_point_attempt_rate(row), 3)),
            ("FTr", _fmt(metrics.free_throw_attempt_rate(row), 3)),
            ("AST/TOV", _fmt(metrics.assist_to_turnover(row), 2)),
            ("STL+BLK/36", _fmt(metrics.stocks_per_36(row), 2)),
            ("GmSc/G", _fmt(metrics.game_score(row) / max(1, row.get("games_played") or 1), 2)),
        ]
        for i in range(0, len(pairs), 4):
            print("   ".join(f"{k:>11}: {v:>6}" for k, v in pairs[i:i + 4]))

        breakdown = metrics.point_breakdown(row)
        shares = breakdown["shares"]
        print("\n  points from  "
              + "   ".join(
                  f"{name}: {_fmt(100 * (shares[key] or 0))}%"
                  for key, name in (("two_point", "2P"), ("three_point", "3P"),
                                    ("free_throw", "FT"))
              ))
    return 0


def cmd_teams(args, source) -> int:
    table = analysis.standings(source.season_schedule(args.season))
    if not table:
        print("No completed games in that season yet.", file=sys.stderr)
        return 1
    records, rows = [], []
    for rank, row in enumerate(table, 1):
        records.append(row)
        rows.append(
            [
                rank,
                row["name"],
                team_abbreviation(row["team"]),
                f"{row['wins']}-{row['losses']}",
                f"{row['win_percentage']:.3f}",
                _fmt(row["points_for_per_game"]),
                _fmt(row["points_against_per_game"]),
                f"{row['point_differential']:+.1f}",
            ]
        )
    _emit(args, ["#", "Team", "Tm", "W-L", "PCT", "PF/G", "PA/G", "DIFF"], rows, records)
    return 0


def cmd_games(args, source) -> int:
    day = datetime.strptime(args.date, "%Y-%m-%d").date()
    boxes = source.player_box_scores(day=day.day, month=day.month, year=day.year)
    if not boxes:
        print(f"No box scores for {args.date}.", file=sys.stderr)
        return 1
    boxes = sorted(boxes, key=lambda r: r.get("game_score") or 0, reverse=True)[: args.limit]
    records, rows = [], []
    for row in boxes:
        minutes = (row.get("seconds_played") or 0) / 60
        records.append(row)
        rows.append(
            [
                row.get("name"),
                team_abbreviation(row.get("team")),
                team_abbreviation(row.get("opponent")),
                str(getattr(row.get("outcome"), "value", row.get("outcome")) or "")[:1],
                f"{minutes:.0f}",
                row.get("points", _points_from_box(row)),
                (row.get("offensive_rebounds") or 0) + (row.get("defensive_rebounds") or 0),
                row.get("assists"),
                _fmt(row.get("game_score")),
            ]
        )
    _emit(args, ["Player", "Tm", "Opp", "W/L", "MIN", "PTS", "REB", "AST", "GmSc"], rows, records)
    return 0


def _points_from_box(row) -> int:
    """Box scores report makes, not points; derive the total."""
    threes = row.get("made_three_point_field_goals") or 0
    made = row.get("made_field_goals") or 0
    return 2 * (made - threes) + 3 * threes + (row.get("made_free_throws") or 0)


def cmd_report(args, source) -> int:
    totals = source.players_season_totals(args.season)
    schedule = source.season_schedule(args.season)
    advanced = []
    if not args.no_advanced:
        try:
            advanced = source.players_advanced_season_totals(args.season)
        except Exception as exc:  # the usage/efficiency chart is optional
            print(f"advanced totals unavailable ({exc}); skipping that chart", file=sys.stderr)

    html = build_report(
        season=args.season,
        totals=totals,
        schedule=schedule,
        advanced=advanced,
        source_name=source.name,
        simulated=getattr(source, "simulated", False),
    )
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"wrote {out}  ({len(html) // 1024} KB)")
    return 0


# --- wiring ---------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hoopstat",
        description="Season analytics on top of basketball_reference_web_scraper.",
    )
    parser.add_argument("--season", type=int, default=_season_default(),
                        help="season end year, e.g. 2026 for 2025-26 (default: current)")
    parser.add_argument("--demo", action="store_true",
                        help="use the built-in simulated league instead of the network")
    parser.add_argument("--refresh", action="store_true", help="ignore the on-disk cache")
    parser.add_argument("--format", choices=("table", "json", "csv"), default="table")

    sub = parser.add_subparsers(dest="command", required=True)

    leaders = sub.add_parser("leaders", help="rank players by a metric")
    leaders.add_argument("--sort", default="points", choices=sorted(metrics.METRICS),
                         metavar="METRIC", help=f"one of: {', '.join(sorted(metrics.METRICS))}")
    leaders.add_argument("--limit", type=int, default=15)
    leaders.add_argument("--team", help="filter to one team, e.g. BOSTON_CELTICS")
    leaders.add_argument("--position", help="filter by position, e.g. CENTER")
    leaders.add_argument("--min-minutes", type=float, default=None,
                         help="minutes floor (rate metrics default to the NBA qualifier)")
    leaders.set_defaults(func=cmd_leaders)

    player = sub.add_parser("player", help="one player's season line")
    player.add_argument("name", help="full or partial name")
    player.add_argument("--all", action="store_true", help="print every match")
    player.set_defaults(func=cmd_player)

    teams = sub.add_parser("teams", help="standings and point differential")
    teams.set_defaults(func=cmd_teams)

    games = sub.add_parser("games", help="best box scores on a date")
    games.add_argument("date", help="YYYY-MM-DD")
    games.add_argument("--limit", type=int, default=15)
    games.set_defaults(func=cmd_games)

    report = sub.add_parser("report", help="write a standalone HTML season report")
    report.add_argument("-o", "--output", default="season-report.html")
    report.add_argument("--no-advanced", action="store_true",
                        help="skip the advanced-totals request")
    report.set_defaults(func=cmd_report)

    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    source = get_source(demo=args.demo, refresh=args.refresh)
    try:
        return args.func(args, source)
    except MissingDependency as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except KeyboardInterrupt:  # pragma: no cover
        return 130


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
