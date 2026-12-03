#!/usr/bin/env bash
# Build the static site: one HTML file, generated from live season data.
# Used by Vercel (see vercel.json) and by the GitHub Actions workflows.
set -u

OUT="${1:-public}"
mkdir -p "$OUT"

pip3 install --quiet --disable-pip-version-check basketball_reference_web_scraper \
  || pip install --quiet --disable-pip-version-check basketball_reference_web_scraper \
  || echo "warning: could not install the scraper; falling back to the demo league" >&2

# Fall back to the simulated league if the scrape fails, so a bad night
# upstream doesn't take the site down. The page itself says which it used.
python3 -m hoopstat.cli ${SEASON:+--season "$SEASON"} report -o "$OUT/index.html" \
  || python3 -m hoopstat.cli ${SEASON:+--season "$SEASON"} --demo report -o "$OUT/index.html"

test -s "$OUT/index.html"
