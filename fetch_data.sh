#!/usr/bin/env bash
# Download the open nflverse data the site is built from.
set -euo pipefail
mkdir -p data
RAW=https://raw.githubusercontent.com/nflverse/nfldata/master/data
for f in games.csv officials.csv teamcolors.csv teams.csv; do
  curl -fsSL -o "data/$f" "$RAW/$f"
done
CUR=$(python3 -c "import pandas as p;g=p.read_csv('data/games.csv');print(int(g[g.home_score.notna()].season.max()))")
for y in $(seq $((CUR-5)) "$CUR"); do
  curl -fsSL -o "data/pbp_$y.csv.gz" "https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_$y.csv.gz"
done
echo "Downloaded seasons $((CUR-5))-$CUR"
