"""Unit tests - run with: python -m unittest discover -s tests"""

import contextlib
import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hoopstat import analysis, metrics, report  # noqa: E402
from hoopstat.cli import main  # noqa: E402
from hoopstat.schema import team_abbreviation, team_key, team_name  # noqa: E402
from hoopstat.source import DemoSource  # noqa: E402


def totals(**overrides):
    row = {
        "slug": "testpl01",
        "name": "Test Player",
        "positions": ["POINT GUARD"],
        "age": 27,
        "team": "BOSTON_CELTICS",
        "games_played": 10,
        "games_started": 10,
        "minutes_played": 360,
        "made_field_goals": 40,
        "attempted_field_goals": 100,
        "made_three_point_field_goals": 10,
        "attempted_three_point_field_goals": 30,
        "made_free_throws": 20,
        "attempted_free_throws": 25,
        "offensive_rebounds": 10,
        "defensive_rebounds": 30,
        "assists": 50,
        "steals": 10,
        "blocks": 5,
        "turnovers": 20,
        "personal_fouls": 25,
        "points": 110,
    }
    row.update(overrides)
    return row


class TestMetrics(unittest.TestCase):
    def test_per_game_and_per_36(self):
        row = totals()
        self.assertAlmostEqual(metrics.per_game(row, "points"), 11.0)
        self.assertAlmostEqual(metrics.per_game(row, "rebounds"), 4.0)
        self.assertAlmostEqual(metrics.per_36(row, "points"), 11.0)

    def test_shooting_percentages(self):
        row = totals()
        self.assertAlmostEqual(metrics.field_goal_percentage(row), 0.40)
        self.assertAlmostEqual(metrics.three_point_percentage(row), 10 / 30)
        self.assertAlmostEqual(metrics.free_throw_percentage(row), 0.80)
        # eFG% credits the three as 1.5 twos: (40 + 5) / 100.
        self.assertAlmostEqual(metrics.effective_field_goal_percentage(row), 0.45)
        # TS% = points / (2 * (FGA + 0.44 * FTA)).
        self.assertAlmostEqual(
            metrics.true_shooting_percentage(row), 110 / (2 * (100 + 0.44 * 25))
        )

    def test_zero_denominators_return_none(self):
        empty = totals(attempted_field_goals=0, attempted_free_throws=0, points=0,
                       made_field_goals=0, made_three_point_field_goals=0,
                       attempted_three_point_field_goals=0, made_free_throws=0,
                       minutes_played=0, games_played=0, turnovers=0)
        for fn in (
            metrics.field_goal_percentage,
            metrics.three_point_percentage,
            metrics.free_throw_percentage,
            metrics.effective_field_goal_percentage,
            metrics.true_shooting_percentage,
            metrics.three_point_attempt_rate,
            metrics.assist_to_turnover,
            metrics.stocks_per_36,
        ):
            with self.subTest(fn=fn.__name__):
                self.assertIsNone(fn(empty))
        self.assertIsNone(metrics.per_game(empty, "points"))

    def test_point_breakdown_reconciles_with_points(self):
        row = totals()
        breakdown = metrics.point_breakdown(row)
        self.assertAlmostEqual(breakdown["total"], row["points"])
        self.assertAlmostEqual(sum(breakdown["shares"].values()), 1.0)

    def test_missing_keys_are_treated_as_zero(self):
        self.assertEqual(metrics.rebounds({}), 0.0)
        self.assertEqual(metrics.game_score({}), 0.0)


class TestAnalysis(unittest.TestCase):
    def test_merge_totals_sums_a_traded_player(self):
        rows = [
            totals(team="BOSTON_CELTICS", games_played=20, points=200, minutes_played=600),
            totals(team="MIAMI_HEAT", games_played=40, points=500, minutes_played=1200),
        ]
        merged = analysis.merge_totals(rows)
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["games_played"], 60)
        self.assertEqual(merged[0]["points"], 700)
        self.assertEqual(merged[0]["teams"], ["BOSTON_CELTICS", "MIAMI_HEAT"])

    def test_leaderboard_orders_and_limits(self):
        rows = [
            totals(slug="a", name="A", points=300),
            totals(slug="b", name="B", points=100),
            totals(slug="c", name="C", points=200),
        ]
        board = analysis.leaderboard(rows, "points", limit=2)
        self.assertEqual([r["name"] for r in board], ["A", "C"])
        self.assertEqual(board[0]["label"], "PTS/G")

    def test_turnovers_rank_ascending(self):
        rows = [totals(slug="a", name="A", turnovers=10), totals(slug="b", name="B", turnovers=90)]
        board = analysis.leaderboard(rows, "turnovers", limit=1)
        self.assertEqual(board[0]["name"], "A")

    def test_rate_metrics_apply_a_minutes_qualifier(self):
        rows = [totals(slug="low", name="Low Minutes", minutes_played=50)]
        self.assertEqual(analysis.leaderboard(rows, "ts"), [])
        self.assertEqual(len(analysis.leaderboard(rows, "ts", min_minutes=0)), 1)
        # Counting metrics have no floor.
        self.assertEqual(len(analysis.leaderboard(rows, "points")), 1)

    def test_unknown_metric_raises(self):
        with self.assertRaises(KeyError):
            analysis.leaderboard([totals()], "dunks")

    def test_team_and_position_filters(self):
        rows = [
            totals(slug="a", name="A", team="BOSTON_CELTICS", positions=["CENTER"]),
            totals(slug="b", name="B", team="MIAMI_HEAT", positions=["POINT GUARD"]),
        ]
        self.assertEqual(
            [r["name"] for r in analysis.leaderboard(rows, "points", team="BOSTON_CELTICS")], ["A"]
        )
        self.assertEqual(
            [r["name"] for r in analysis.leaderboard(rows, "points", position="guard")], ["B"]
        )

    def test_standings_counts_wins_and_differential(self):
        schedule = [
            {"home_team": "BOSTON_CELTICS", "home_team_score": 110,
             "away_team": "MIAMI_HEAT", "away_team_score": 100},
            {"home_team": "MIAMI_HEAT", "home_team_score": 120,
             "away_team": "BOSTON_CELTICS", "away_team_score": 90},
            # An unplayed game must not count.
            {"home_team": "BOSTON_CELTICS", "home_team_score": None,
             "away_team": "MIAMI_HEAT", "away_team_score": None},
        ]
        table = {row["team"]: row for row in analysis.standings(schedule)}
        self.assertEqual(table["MIAMI_HEAT"]["wins"], 1)
        self.assertEqual(table["MIAMI_HEAT"]["losses"], 1)
        self.assertEqual(table["MIAMI_HEAT"]["games"], 2)
        self.assertAlmostEqual(table["MIAMI_HEAT"]["point_differential"], 10.0)
        self.assertAlmostEqual(table["BOSTON_CELTICS"]["point_differential"], -10.0)

    def test_standings_handles_an_empty_schedule(self):
        self.assertEqual(analysis.standings([]), [])


class TestSchema(unittest.TestCase):
    def test_name_and_key_helpers(self):
        self.assertEqual(team_name("LOS_ANGELES_LAKERS"), "Los Angeles Lakers")
        self.assertEqual(team_key("los angeles lakers"), "LOS_ANGELES_LAKERS")
        self.assertEqual(team_abbreviation("GOLDEN_STATE_WARRIORS"), "GSW")
        self.assertEqual(team_abbreviation("FUTURE_EXPANSION_TEAM"), "FET")

    def test_enum_like_objects_are_unwrapped(self):
        class Fake:
            value = "BOSTON_CELTICS"

        self.assertEqual(team_name(Fake()), "Boston Celtics")


class TestReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = DemoSource()
        cls.html = report.build_report(
            2026,
            source.players_season_totals(2026),
            source.season_schedule(2026),
            source.players_advanced_season_totals(2026),
            source.name,
            simulated=True,
        )

    def test_report_is_a_standalone_document(self):
        self.assertTrue(self.html.startswith("<!doctype html>"))
        self.assertIn("</html>", self.html)
        self.assertNotIn("http://", self.html)  # no external assets
        self.assertNotIn("<script src", self.html)

    def test_simulated_data_is_labelled_in_the_page(self):
        self.assertIn("Simulated data", self.html)

    def test_every_chart_section_is_present(self):
        for heading in ("Scoring leaders", "Where the points come from",
                        "Usage against efficiency", "Team point differential"):
            self.assertIn(heading, self.html)

    def test_report_survives_empty_input(self):
        html = report.build_report(2026, [], [], [], "empty", simulated=False)
        self.assertIn("No data.", html)

    def test_player_names_are_escaped(self):
        html = report.build_report(
            2026, [totals(name="<script>alert(1)</script>")], [], [], "test"
        )
        self.assertNotIn("<script>alert(1)", html)


class TestCli(unittest.TestCase):
    def test_commands_exit_zero_in_demo_mode(self):
        for argv in (
            ["--demo", "--season", "2026", "leaders", "--limit", "3"],
            ["--demo", "--season", "2026", "leaders", "--sort", "ts", "--limit", "3"],
            ["--demo", "--season", "2026", "teams"],
            ["--demo", "--season", "2026", "games", "2026-01-15", "--limit", "3"],
            ["--demo", "--season", "2026", "--format", "json", "leaders", "--limit", "2"],
            ["--demo", "--season", "2026", "--format", "csv", "teams"],
        ):
            with self.subTest(argv=argv), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(argv), 0)

    def test_unknown_player_exits_nonzero(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["--demo", "--season", "2026", "player", "Nobody At All"]), 1)

    def test_report_command_writes_a_file(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "r.html"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(
                    main(["--demo", "--season", "2026", "report", "-o", str(out)]), 0
                )
            self.assertGreater(out.stat().st_size, 10_000)


class TestDemoSource(unittest.TestCase):
    def test_is_deterministic(self):
        first = DemoSource().players_season_totals(2026)
        second = DemoSource().players_season_totals(2026)
        self.assertEqual(first, second)

    def test_totals_are_internally_consistent(self):
        for row in DemoSource().players_season_totals(2026):
            self.assertLessEqual(row["made_field_goals"], row["attempted_field_goals"])
            self.assertLessEqual(
                row["made_three_point_field_goals"], row["attempted_three_point_field_goals"]
            )
            self.assertLessEqual(row["made_free_throws"], row["attempted_free_throws"])
            self.assertAlmostEqual(row["points"], metrics.point_breakdown(row)["total"])


if __name__ == "__main__":
    unittest.main()
