# hoopstat

Season analytics on top of
[`basketball_reference_web_scraper`](https://jaebradley.github.io/basketball_reference_web_scraper/api/):
a CLI for leaderboards, player lines and standings, plus a single-file HTML
season report you can open in any browser.

```
pip install basketball_reference_web_scraper
python -m hoopstat.cli leaders --sort ts --limit 10
python -m hoopstat.cli report -o season-report.html
```

Every command works offline with `--demo`, which swaps the scraper for a
deterministic simulated league of the same shape. Anything rendered from it is
labelled as simulated.

## What it does

**Leaderboards** over 19 metrics, including ones Basketball Reference's season
totals do not hand you directly — true shooting, effective field goal
percentage, per-36 rates, assist-to-turnover, steals+blocks per 36, Game Score
per game. Rate metrics carry the NBA's minutes qualifier (24.4 minutes per team
game) automatically; counting metrics do not.

```
$ python -m hoopstat.cli --demo --season 2026 leaders --sort ts --limit 5
#  Player              Tm   G  MIN/G   TS%
-  -----------------  ---  --  -----  ----
1  Nikola Mbaye       PHI  64   34.3  60.8
2  Nikola Brakefield  CHI  68   33.6  60.6
3  Trey Donovan       MEM  76   33.1  59.5
4  Keon Okafor        MEM  69   32.3  58.8
5  Nikola Novak       WAS  76   29.5  58.8
```

**A player's full season line**, including where the points come from:

```
$ python -m hoopstat.cli --demo --season 2026 player "Keon Okafor"

Keon Okafor  ·  MEM  ·  Point Guard  ·  age 31
69 games (69 started), 2226 minutes

      PTS/G:   22.6         REB/G:    5.0         AST/G:    4.6         STL/G:    0.7
      BLK/G:    0.5         TOV/G:    2.8         MIN/G:   32.3        PTS/36:   25.2
     REB/36:    5.6        AST/36:    5.1           FG%:   43.7           3P%:   41.5
        FT%:   82.9          eFG%:   52.8           TS%:   58.8          3PAr:  0.442
        FTr:  0.383       AST/TOV:   1.66    STL+BLK/36:   1.34        GmSc/G:  16.23

  points from  2P: 36.8%   3P: 40.1%   FT: 23.1%
```

**Standings and point differential** derived from the season schedule — the
scraper gives you games, not a table, so `hoopstat` builds one (and skips games
that have not been played, so it works mid-season).

**Best box scores on a date**, ranked by Game Score.

**An HTML report** (`report`) with four charts and a table view: scoring
leaders, points split by shot type, usage against true shooting for qualified
players, and team point differential. One self-contained file — no CDN, no
JavaScript libraries, light and dark mode, hover tooltips throughout.

## Commands

| Command | What it gives you |
|---|---|
| `leaders` | rank players by any metric, filtered by team / position / minutes |
| `player NAME` | one player's full season line |
| `teams` | standings, points for and against, differential |
| `games YYYY-MM-DD` | the day's best box scores |
| `report` | standalone HTML dashboard |

Global flags: `--season` (end year, e.g. `2026` for 2025-26), `--demo`,
`--refresh`, `--format {table,json,csv}`.

## How it talks to Basketball Reference

`hoopstat.source.LiveSource` wraps the scraper's client and caches every
response as JSON under `~/.cache/hoopstat` (override with `HOOPSTAT_CACHE`), so
repeated analysis of one season hits the site once. Uncached calls are spaced
3.5 seconds apart to stay inside Basketball Reference's rate limit. `--refresh`
re-fetches.

Four of the library's functions are used: `players_season_totals`,
`players_advanced_season_totals`, `season_schedule` and `player_box_scores`.
The field names they return are listed in `hoopstat/schema.py`, so an upstream
rename is a one-file fix.

## Layout

```
hoopstat/
  schema.py    field names and team-name helpers
  source.py    LiveSource (cached scraper) and DemoSource (offline league)
  metrics.py   derived metrics, all None-safe on zero denominators
  analysis.py  leaderboards, traded-player merging, standings
  report.py    the HTML report
  cli.py       argparse entry point
tests/         25 unit tests, no network needed
```

```
python -m unittest discover -s tests
```

## Publishing the report to GitHub Pages

`.github/workflows/pages.yml` builds the report and deploys it to Pages on every
push to `main`, daily at 11:20 UTC, and on demand (`workflow_dispatch`, with an
optional season input). The workflow installs the real scraper, so the published
page carries live Basketball Reference data — it falls back to the simulated
league only if the scrape fails, and the page says so when it does.

Pages must be serving from GitHub Actions. The workflow sets that itself
(`actions/configure-pages` with `enablement: true`); if the repository is
private, Pages needs a paid GitHub plan, so make the repository public or flip
it in **Settings → Pages**.

## Publishing to Vercel

Two ways, both already wired up:

**Import the repo** at [vercel.com/new](https://vercel.com/new) — `vercel.json`
sets the build (`bash build.sh public`) and output directory, so no settings to
fill in. Vercel then rebuilds on every push to `main`.

**Or deploy from CI**, which also refreshes the site daily on a schedule: add
`VERCEL_TOKEN`, `VERCEL_ORG_ID` and `VERCEL_PROJECT_ID` to the repository's
Actions secrets and `.github/workflows/vercel.yml` builds the page on GitHub's
runner and ships it as a prebuilt deployment. Without those secrets the job
skips itself instead of failing.

`build.sh` is the single build entry point for both paths and for Pages: it
installs the scraper, writes `index.html` for the current season, and falls back
to the simulated league if the scrape fails.

## Notes

- A traded player appears once per team in `players_season_totals`;
  `analysis.merge_totals` sums those rows back into one season line and keeps
  every team in a `teams` field.
- Box scores report makes, not points, so the `games` command derives the total
  from twos, threes and free throws.
- Data belongs to Basketball Reference. Keep usage personal and polite — the
  request throttle is there for a reason.
