"""Self-contained HTML season report.

Everything is inlined - no CDN, no build step, no network at view time.  Charts
are hand-built SVG with a shared hover layer, so the file opens anywhere.
"""

from __future__ import annotations

import html
import json
from datetime import datetime
from typing import List, Optional, Sequence

from . import analysis, metrics
from .schema import team_abbreviation, team_key, team_name

# Palette slots (validated with the data-viz validator, light + dark).
CSS = """
:root { color-scheme: light dark; }
.viz-root {
  --surface-0:#fafafa; --surface-1:#ffffff; --border:#e4e4e4;
  --text-primary:#191919; --text-secondary:#666666; --grid:#ececec;
  --series-1:#257de0; --series-2:#f47230; --series-3:#00b894;
  --pos:#257de0; --neg:#ec4647; --mid:#efefef;
}
@media (prefers-color-scheme: dark) {
  :root:where(:not([data-theme="light"])) .viz-root {
    --surface-0:#111111; --surface-1:#191919; --border:#333333;
    --text-primary:#efefef; --text-secondary:#9c9c9c; --grid:#2a2a2a;
    --series-1:#338ced; --series-2:#e76624; --series-3:#00a888;
    --pos:#338ced; --neg:#eb6263; --mid:#383838;
  }
}
:root[data-theme="dark"] .viz-root {
  --surface-0:#111111; --surface-1:#191919; --border:#333333;
  --text-primary:#efefef; --text-secondary:#9c9c9c; --grid:#2a2a2a;
  --series-1:#338ced; --series-2:#e76624; --series-3:#00a888;
  --pos:#338ced; --neg:#eb6263; --mid:#383838;
}
* { box-sizing: border-box; }
body { margin:0; background:var(--surface-0); color:var(--text-primary);
  font: 15px/1.5 ui-sans-serif, system-ui, -apple-system, "Segoe UI", Helvetica, Arial, sans-serif; }
.wrap { max-width: 1120px; margin: 0 auto; padding: 32px 20px 72px; }
header.page { display:flex; justify-content:space-between; align-items:flex-start; gap:16px; flex-wrap:wrap; }
h1 { font-size: 28px; letter-spacing:-0.02em; margin:0 0 4px; }
.sub { color: var(--text-secondary); font-size: 14px; margin:0; }
.banner { margin:20px 0 0; padding:10px 14px; border-radius:8px; font-size:13.5px;
  background:#fff4e5; color:#7a3e00; border:1px solid #f0c899; }
@media (prefers-color-scheme: dark) { :root:where(:not([data-theme="light"])) .banner {
  background:#2e2008; color:#f3c88a; border-color:#5a3f12; } }
:root[data-theme="dark"] .banner { background:#2e2008; color:#f3c88a; border-color:#5a3f12; }
.tiles { display:grid; grid-template-columns:repeat(auto-fit,minmax(200px,1fr)); gap:12px; margin:24px 0 8px; }
.tile { background:var(--surface-1); border:1px solid var(--border); border-radius:10px; padding:14px 16px; }
.tile .k { font-size:12px; text-transform:uppercase; letter-spacing:.07em; color:var(--text-secondary); }
.tile .v { font-size:30px; font-weight:600; letter-spacing:-0.02em; margin:4px 0 2px; font-variant-numeric:tabular-nums; }
.tile .n { font-size:13.5px; color:var(--text-secondary); }
section.card { background:var(--surface-1); border:1px solid var(--border); border-radius:12px;
  padding:20px 22px 12px; margin-top:20px; }
h2 { font-size:17px; margin:0 0 2px; letter-spacing:-0.01em; }
.note { color:var(--text-secondary); font-size:13px; margin:0 0 14px; }
svg { display:block; width:100%; height:auto; overflow:visible; }
svg text { font-family:inherit; fill:var(--text-secondary); }
svg text.val { fill:var(--text-primary); font-variant-numeric:tabular-nums; }
svg text.seg { fill:var(--surface-1); font-variant-numeric:tabular-nums; }
svg text.name { fill:var(--text-primary); }
.legend { display:flex; gap:18px; flex-wrap:wrap; margin:0 0 12px; font-size:13px; color:var(--text-secondary); }
.legend span.swatch { display:inline-block; width:10px; height:10px; border-radius:3px; margin-right:6px; vertical-align:baseline; }
.hit { cursor:default; }
.hit:hover rect.mark, .hit:hover circle.mark { stroke:var(--surface-1); stroke-width:2; }
#tip { position:fixed; z-index:9; pointer-events:none; opacity:0; transition:opacity .08s;
  background:var(--text-primary); color:var(--surface-1); padding:7px 10px; border-radius:7px;
  font-size:12.5px; line-height:1.45; white-space:pre; box-shadow:0 4px 14px rgba(0,0,0,.18); }
details { margin-top:14px; }
summary { cursor:pointer; font-size:13.5px; color:var(--text-secondary); }
table { border-collapse:collapse; width:100%; font-size:13px; margin-top:12px; font-variant-numeric:tabular-nums; }
th, td { text-align:right; padding:6px 8px; border-bottom:1px solid var(--border); white-space:nowrap; }
th:first-child, td:first-child, th:nth-child(2), td:nth-child(2) { text-align:left; }
th { color:var(--text-secondary); font-weight:500; position:sticky; top:0; background:var(--surface-1); }
.scroll { max-height:420px; overflow:auto; }
button.theme { background:var(--surface-1); border:1px solid var(--border); color:var(--text-secondary);
  border-radius:8px; padding:7px 12px; font-size:13px; cursor:pointer; font-family:inherit; }
footer { color:var(--text-secondary); font-size:12.5px; margin-top:28px; }
a { color:var(--series-1); }
"""

JS = """
(function () {
  var tip = document.getElementById('tip');
  function show(e) {
    var t = e.currentTarget.getAttribute('data-tip');
    if (!t) return;
    tip.textContent = t; tip.style.opacity = 1; move(e);
  }
  function move(e) {
    var pad = 14, w = tip.offsetWidth, h = tip.offsetHeight;
    var x = e.clientX + pad, y = e.clientY - h - 10;
    if (x + w > innerWidth - 8) x = e.clientX - w - pad;
    if (y < 8) y = e.clientY + pad;
    tip.style.left = x + 'px'; tip.style.top = y + 'px';
  }
  function hide() { tip.style.opacity = 0; }
  document.querySelectorAll('[data-tip]').forEach(function (el) {
    el.addEventListener('mouseenter', show);
    el.addEventListener('mousemove', move);
    el.addEventListener('mouseleave', hide);
  });
  var btn = document.getElementById('theme');
  if (btn) btn.addEventListener('click', function () {
    var dark = document.documentElement.getAttribute('data-theme') === 'dark';
    document.documentElement.setAttribute('data-theme', dark ? 'light' : 'dark');
    btn.textContent = dark ? 'Dark mode' : 'Light mode';
  });
})();
"""


def esc(value) -> str:
    return html.escape(str(value), quote=True)


def fmt(value: Optional[float], digits: int = 1) -> str:
    if value is None:
        return "–"
    return f"{value:.{digits}f}"


def pct(value: Optional[float]) -> str:
    return "–" if value is None else f"{100 * value:.1f}%"


# --- charts ---------------------------------------------------------------


def bar_chart(rows: Sequence[dict], *, value_key: str, label_key: str,
              suffix: str = "", width: int = 720, row_height: int = 26) -> str:
    """Horizontal bars, one series, 4px rounded data-end, direct value labels."""
    if not rows:
        return "<p class='note'>No data.</p>"
    label_w, right_pad = 168, 56
    plot_w = width - label_w - right_pad
    height = row_height * len(rows) + 8
    top = max((r[value_key] or 0) for r in rows) or 1
    bar_h = row_height - 10

    parts = [f"<svg viewBox='0 0 {width} {height}' role='img'>"]
    for index, row in enumerate(rows):
        y = index * row_height + 4
        value = row[value_key] or 0
        w = max(2.0, plot_w * value / top)
        tip = row.get("tip") or f"{row[label_key]} — {fmt(value)}{suffix}"
        parts.append(
            f"<g class='hit' data-tip='{esc(tip)}'>"
            f"<rect x='0' y='{y}' width='{width}' height='{row_height}' fill='transparent'/>"
            f"<text x='{label_w - 10}' y='{y + bar_h / 2 + 5}' text-anchor='end' font-size='12.5'>"
            f"{esc(row[label_key])}</text>"
            f"<rect class='mark' x='{label_w}' y='{y}' width='{w:.1f}' height='{bar_h}' rx='4' ry='4'"
            f" fill='var(--series-1)'/>"
            f"<text class='val' x='{label_w + w + 8:.1f}' y='{y + bar_h / 2 + 5}' font-size='12.5'>"
            f"{fmt(value)}{esc(suffix)}</text></g>"
        )
    parts.append("</svg>")
    return "".join(parts)


def stacked_chart(rows: Sequence[dict], width: int = 720) -> str:
    """Points per game split into 2P / 3P / FT, with per-segment labels."""
    if not rows:
        return "<p class='note'>No data.</p>"
    keys = (("two_point", "2-pointers", "var(--series-1)"),
            ("three_point", "3-pointers", "var(--series-2)"),
            ("free_throw", "Free throws", "var(--series-3)"))
    label_w, right_pad, row_height = 168, 56, 30
    plot_w = width - label_w - right_pad
    height = row_height * len(rows) + 8
    top = max(sum(r[k] for k, _, _ in keys) for r in rows) or 1
    bar_h = row_height - 12

    parts = [f"<svg viewBox='0 0 {width} {height}' role='img'>"]
    for index, row in enumerate(rows):
        y = index * row_height + 4
        total = sum(row[k] for k, _, _ in keys)
        x = float(label_w)
        tip = "\n".join(
            [f"{row['name']} ({row['team']}) — {fmt(total)} PTS/G"]
            + [f"{name}: {fmt(row[key])} ({pct(row[key] / total if total else None)})"
               for key, name, _ in keys]
        )
        parts.append(
            f"<g class='hit' data-tip='{esc(tip)}'>"
            f"<rect x='0' y='{y}' width='{width}' height='{row_height}' fill='transparent'/>"
            f"<text x='{label_w - 10}' y='{y + bar_h / 2 + 5}' text-anchor='end' font-size='12.5'>"
            f"{esc(row['name'])}</text>"
        )
        for position, (key, _name, color) in enumerate(keys):
            seg = plot_w * row[key] / top
            if seg <= 0:
                continue
            gap = 2 if position < len(keys) - 1 else 0
            w = max(1.0, seg - gap)
            first, last = position == 0, position == len(keys) - 1
            rx = 4 if (first or last) else 0
            parts.append(
                f"<rect class='mark' x='{x:.1f}' y='{y}' width='{w:.1f}' height='{bar_h}'"
                f" rx='{rx}' ry='{rx}' fill='{color}'/>"
            )
            if w > 34:
                parts.append(
                    f"<text class='seg' x='{x + w / 2:.1f}' y='{y + bar_h / 2 + 4}' text-anchor='middle'"
                    f" font-size='11'>{fmt(row[key])}</text>"
                )
            x += seg
        parts.append(
            f"<text class='val' x='{label_w + plot_w * total / top + 8:.1f}'"
            f" y='{y + bar_h / 2 + 5}' font-size='12.5'>{fmt(total)}</text></g>"
        )
    parts.append("</svg>")
    return "".join(parts)


def scatter_chart(points: Sequence[dict], *, x_label: str, y_label: str,
                  width: int = 720, height: int = 380) -> str:
    """One-series scatter with a recessive grid and per-point tooltips."""
    if not points:
        return "<p class='note'>No data.</p>"
    left, bottom, top_pad, right_pad = 52, 44, 14, 14
    plot_w = width - left - right_pad
    plot_h = height - bottom - top_pad

    xs = [p["x"] for p in points]
    ys = [p["y"] for p in points]

    def bounds(values):
        low, high = min(values), max(values)
        pad = (high - low) * 0.08 or 1.0
        return low - pad, high + pad

    x0, x1 = bounds(xs)
    y0, y1 = bounds(ys)

    def px(value):
        return left + plot_w * (value - x0) / (x1 - x0)

    def py(value):
        return top_pad + plot_h - plot_h * (value - y0) / (y1 - y0)

    parts = [f"<svg viewBox='0 0 {width} {height}' role='img'>"]
    for i in range(5):
        value = y0 + (y1 - y0) * i / 4
        y = py(value)
        parts.append(
            f"<line x1='{left}' x2='{width - right_pad}' y1='{y:.1f}' y2='{y:.1f}'"
            f" stroke='var(--grid)' stroke-width='1'/>"
            f"<text x='{left - 8}' y='{y + 4:.1f}' text-anchor='end' font-size='11'>"
            f"{100 * value:.0f}%</text>"
        )
    for i in range(5):
        value = x0 + (x1 - x0) * i / 4
        parts.append(
            f"<text x='{px(value):.1f}' y='{height - bottom + 20}' text-anchor='middle'"
            f" font-size='11'>{value:.0f}</text>"
        )
    parts.append(
        f"<text x='{left + plot_w / 2}' y='{height - 6}' text-anchor='middle' font-size='12'>"
        f"{esc(x_label)}</text>"
        f"<text transform='rotate(-90)' x='{-(top_pad + plot_h / 2)}' y='14'"
        f" text-anchor='middle' font-size='12'>{esc(y_label)}</text>"
    )
    for point in points:
        parts.append(
            f"<g class='hit' data-tip='{esc(point['tip'])}'>"
            f"<circle class='mark' cx='{px(point['x']):.1f}' cy='{py(point['y']):.1f}' r='5'"
            f" fill='var(--series-1)' fill-opacity='0.72'/></g>"
        )
    # Label the handful of extreme points so identity is not hover-only.
    placed: list = []
    for point in sorted(points, key=lambda p: p["x"] + 40 * p["y"], reverse=True):
        if len(placed) >= 4:
            break
        x, y = px(point["x"]), py(point["y"])
        if any(abs(x - ox) < 90 and abs(y - oy) < 15 for ox, oy in placed):
            continue
        flip = x + 9 + 7 * len(point["name"]) > width - right_pad
        parts.append(
            f"<text class='val' x='{(x - 9) if flip else (x + 9):.1f}' y='{y + 4:.1f}'"
            f" text-anchor='{'end' if flip else 'start'}' font-size='11.5'>"
            f"{esc(point['name'])}</text>"
        )
        placed.append((x, y))
    parts.append("</svg>")
    return "".join(parts)


def diverging_chart(rows: Sequence[dict], width: int = 720, row_height: int = 22) -> str:
    """Point differential: one diverging axis, blue up / red down, gray zero."""
    if not rows:
        return "<p class='note'>No data.</p>"
    label_w = 150
    plot_w = width - label_w - 70
    centre = label_w + plot_w / 2
    span = max(abs(r["point_differential"]) for r in rows) or 1
    height = row_height * len(rows) + 10
    bar_h = row_height - 8

    parts = [f"<svg viewBox='0 0 {width} {height}' role='img'>"]
    parts.append(
        f"<line x1='{centre}' x2='{centre}' y1='0' y2='{height - 10}'"
        f" stroke='var(--mid)' stroke-width='2'/>"
    )
    for index, row in enumerate(rows):
        y = index * row_height + 5
        value = row["point_differential"]
        w = max(1.5, (plot_w / 2) * abs(value) / span)
        x = centre if value >= 0 else centre - w
        color = "var(--pos)" if value >= 0 else "var(--neg)"
        tip = (f"{row['name']}\n{row['wins']}-{row['losses']} "
               f"({pct(row['win_percentage'])})\n"
               f"{value:+.1f} per game · {fmt(row['points_for_per_game'])} for / "
               f"{fmt(row['points_against_per_game'])} against")
        label_x = (centre + w + 8) if value >= 0 else (centre - w - 8)
        anchor = "start" if value >= 0 else "end"
        parts.append(
            f"<g class='hit' data-tip='{esc(tip)}'>"
            f"<rect x='0' y='{y}' width='{width}' height='{row_height}' fill='transparent'/>"
            f"<text x='{label_w - 12}' y='{y + bar_h / 2 + 4}' text-anchor='end' font-size='12'>"
            f"{esc(row['name'])}</text>"
            f"<rect class='mark' x='{x:.1f}' y='{y}' width='{w:.1f}' height='{bar_h}'"
            f" rx='4' ry='4' fill='{color}'/>"
            f"<text class='val' x='{label_x:.1f}' y='{y + bar_h / 2 + 4}' text-anchor='{anchor}'"
            f" font-size='11.5'>{value:+.1f}</text></g>"
        )
    parts.append("</svg>")
    return "".join(parts)


def table_view(rows: Sequence[dict], summary: str) -> str:
    """A collapsible table so every chart has a non-visual equivalent."""
    head = ("#", "Player", "Team", "G", "MIN/G", "PTS/G", "REB/G", "AST/G",
            "TS%", "eFG%", "3PAr")
    body = []
    for index, row in enumerate(rows, 1):
        body.append(
            "<tr>"
            + f"<td>{index}</td><td>{esc(row.get('name'))}</td>"
            + f"<td>{esc(team_key(row.get('team')))}</td>"
            + f"<td>{row.get('games_played')}</td>"
            + f"<td>{fmt(metrics.per_game(row, 'minutes_played'))}</td>"
            + f"<td>{fmt(metrics.per_game(row, 'points'))}</td>"
            + f"<td>{fmt(metrics.per_game(row, 'rebounds'))}</td>"
            + f"<td>{fmt(metrics.per_game(row, 'assists'))}</td>"
            + f"<td>{pct(metrics.true_shooting_percentage(row))}</td>"
            + f"<td>{pct(metrics.effective_field_goal_percentage(row))}</td>"
            + f"<td>{pct(metrics.three_point_attempt_rate(row))}</td>"
            + "</tr>"
        )
    return (
        f"<details><summary>{esc(summary)}</summary><div class='scroll'><table>"
        + "<thead><tr>" + "".join(f"<th>{esc(h)}</th>" for h in head) + "</tr></thead>"
        + "<tbody>" + "".join(body) + "</tbody></table></div></details>"
    )


def legend(items) -> str:
    return "<p class='legend'>" + "".join(
        f"<span><span class='swatch' style='background:{color}'></span>{esc(name)}</span>"
        for name, color in items
    ) + "</p>"


def tile(key: str, value: str, note: str) -> str:
    return (f"<div class='tile'><div class='k'>{esc(key)}</div>"
            f"<div class='v'>{esc(value)}</div><div class='n'>{esc(note)}</div></div>")


# --- page -----------------------------------------------------------------


def build_report(
    season: int,
    totals: Sequence[dict],
    schedule: Sequence[dict],
    advanced: Optional[Sequence[dict]] = None,
    source_name: str = "basketball-reference.com",
    simulated: bool = False,
) -> str:
    merged = analysis.merge_totals(totals)
    table = analysis.standings(schedule)
    team_games = max(1, round(sum(r["games"] for r in table) / max(1, len(table)))) if table else 82

    scorers = analysis.leaderboard(totals, "points", limit=15)
    rebounders = analysis.leaderboard(totals, "rebounds", limit=1)
    passers = analysis.leaderboard(totals, "assists", limit=1)
    profile = analysis.shooting_profile(totals, limit=10)

    bar_rows = [
        {
            "name": f"{r['name']} · {team_abbreviation(r.get('team'))}",
            "value": r["value"],
            "tip": (f"{r['name']} ({team_name(r.get('team'))})\n"
                    f"{fmt(r['value'])} PTS/G over {r.get('games_played')} games\n"
                    f"TS% {pct(metrics.true_shooting_percentage(r))} · "
                    f"eFG% {pct(metrics.effective_field_goal_percentage(r))}"),
        }
        for r in scorers
    ]

    # Usage vs efficiency, qualified players only.
    usage_by_slug = {}
    for row in advanced or []:
        if row.get("usage_percentage") is not None:
            usage_by_slug[row.get("slug")] = row["usage_percentage"]
    points = []
    for row in analysis.qualified(merged, team_games=team_games):
        usage = usage_by_slug.get(row.get("slug"))
        ts = metrics.true_shooting_percentage(row)
        if usage is None or ts is None:
            continue
        points.append(
            {
                "x": usage,
                "y": ts,
                "name": str(row.get("name", "")).split(" ")[-1],
                "tip": (f"{row.get('name')} ({team_key(row.get('team'))})\n"
                        f"Usage {usage:.1f}% · TS% {pct(ts)}\n"
                        f"{fmt(metrics.per_game(row, 'points'))} PTS/G on "
                        f"{fmt(metrics.per_game(row, 'attempted_field_goals'))} FGA/G"),
            }
        )

    best = table[0] if table else None
    tiles = [
        tile("Scoring leader", f"{fmt(scorers[0]['value'])}" if scorers else "–",
             f"{scorers[0]['name']} · PTS/G" if scorers else "no data"),
        tile("Rebounding leader", f"{fmt(rebounders[0]['value'])}" if rebounders else "–",
             f"{rebounders[0]['name']} · REB/G" if rebounders else "no data"),
        tile("Assist leader", f"{fmt(passers[0]['value'])}" if passers else "–",
             f"{passers[0]['name']} · AST/G" if passers else "no data"),
        tile("Best record", f"{best['wins']}-{best['losses']}" if best else "–",
             f"{best['name']} · {best['point_differential']:+.1f} per game" if best else "no data"),
    ]

    banner = ""
    if simulated:
        banner = (
            "<p class='banner'><strong>Simulated data.</strong> No network was available, "
            "so every number on this page comes from <code>hoopstat</code>'s built-in demo "
            "league, not from Basketball Reference. Re-run without <code>--demo</code> for "
            "real season data.</p>"
        )

    scatter_note = (
        f"Qualified players only ({analysis.QUALIFYING_MINUTES_PER_GAME:.1f} minutes per team "
        f"game, {len(points)} players). Up and to the right is high volume at high efficiency."
    )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(season - 1)}-{esc(str(season)[-2:])} season report · hoopstat</title>
<style>{CSS}</style>
</head>
<body class="viz-root">
<div id="tip" role="status" aria-live="polite"></div>
<div class="wrap">
  <header class="page">
    <div>
      <h1>{esc(season - 1)}–{esc(str(season)[-2:])} season report</h1>
      <p class="sub">{esc(len(merged))} players · {esc(len(table))} teams ·
        {esc(sum(r['games'] for r in table) // 2)} games played ·
        source: {esc(source_name)} · generated {esc(datetime.now().strftime('%Y-%m-%d %H:%M'))}</p>
    </div>
    <button class="theme" id="theme" type="button">Dark mode</button>
  </header>
  {banner}

  <div class="tiles">{''.join(tiles)}</div>

  <section class="card">
    <h2>Scoring leaders</h2>
    <p class="note">Points per game, top 15. Hover a row for shooting efficiency.</p>
    {bar_chart(bar_rows, value_key='value', label_key='name')}
    {table_view(scorers, 'Show the top 15 as a table')}
  </section>

  <section class="card">
    <h2>Where the points come from</h2>
    <p class="note">Top 10 scorers, points per game split by shot type.</p>
    {legend([('2-pointers', 'var(--series-1)'), ('3-pointers', 'var(--series-2)'),
             ('Free throws', 'var(--series-3)')])}
    {stacked_chart(profile)}
  </section>

  <section class="card">
    <h2>Usage against efficiency</h2>
    <p class="note">{esc(scatter_note)}</p>
    {scatter_chart(points, x_label='Usage percentage', y_label='True shooting percentage')}
  </section>

  <section class="card">
    <h2>Team point differential</h2>
    <p class="note">Average margin per game, best to worst. Hover for the record.</p>
    {diverging_chart(sorted(table, key=lambda r: -r['point_differential']))}
  </section>

  <footer>
    Built with <a href="https://jaebradley.github.io/basketball_reference_web_scraper/api/">
    basketball_reference_web_scraper</a>. Data belongs to Basketball Reference;
    this report is for personal analysis.
  </footer>
</div>
<script>{JS}</script>
</body>
</html>
"""
