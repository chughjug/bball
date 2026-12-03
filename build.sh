#!/usr/bin/env bash
# Build the static site: one HTML file, generated from live season data.
# Used by Vercel (see vercel.json) and by the GitHub Actions workflows.
set -u

OUT="${1:-public}"
mkdir -p "$OUT"

# tzdata: the scraper resolves game times in US/Eastern through zoneinfo,
# which has no bundled database on slim Linux images.
PACKAGES="basketball_reference_web_scraper tzdata"
pip3 install --quiet --disable-pip-version-check $PACKAGES \
  || pip install --quiet --disable-pip-version-check $PACKAGES \
  || echo "warning: could not install the scraper; falling back to the demo league" >&2

# Fall back to the simulated league if the scrape fails, so a bad night
# upstream doesn't take the site down. The page itself says which it used.
python3 -m hoopstat.cli ${SEASON:+--season "$SEASON"} report -o "$OUT/index.html" \
  || python3 -m hoopstat.cli ${SEASON:+--season "$SEASON"} --demo report -o "$OUT/index.html"

test -s "$OUT/index.html"
