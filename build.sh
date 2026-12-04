#!/usr/bin/env bash
# Build the static site: one HTML file, generated from live season data.
# Used by Vercel (see vercel.json), the Pages workflow and the Vercel workflow.
set -u

OUT="${1:-public}"
mkdir -p "$OUT"

# tzdata: the scraper resolves game times in US/Eastern through zoneinfo,
# which has no bundled database on slim Linux images - without it every live
# call raises ZoneInfoNotFoundError.
PACKAGES="basketball_reference_web_scraper tzdata"

# Vercel's build image has python3 but not always a `pip3` on PATH, and some
# images need --user. Try the usual spellings before giving up.
install_packages() {
  python3 -m pip install --quiet --disable-pip-version-check $PACKAGES && return 0
  python3 -m pip install --quiet --disable-pip-version-check --user $PACKAGES && return 0
  pip3 install --quiet --disable-pip-version-check $PACKAGES && return 0
  pip install --quiet --disable-pip-version-check $PACKAGES && return 0
  return 1
}

if ! install_packages; then
  echo "warning: could not install $PACKAGES - the page will use the demo league" >&2
fi

# Fall back to the simulated league if the scrape fails, so a bad night
# upstream doesn't take the site down. The page itself says which it used.
if ! python3 -m hoopstat.cli ${SEASON:+--season "$SEASON"} report -o "$OUT/index.html"; then
  echo "warning: live build failed - falling back to the simulated league" >&2
  python3 -m hoopstat.cli ${SEASON:+--season "$SEASON"} --demo report -o "$OUT/index.html"
fi

test -s "$OUT/index.html"
