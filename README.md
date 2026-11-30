# World Cup History

An interactive website about the men's FIFA World Cup, 1930 to 2026: tournaments, teams (with comparisons across World Cups) and players.

It is a plain static site: `index.html` plus the data files in `data/`. There is nothing to build, so any static host (such as Vercel) can serve it as is.

## Data sources

- **1930 to 2022:** [Fjelstul World Cup Database](https://github.com/jfjelstul/worldcup), © 2023 Joshua C. Fjelstul, Ph.D., used under [CC-BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/legalcode). Modified: totals and tables are calculated from it.
- **Detailed 2018 and 2022 stats** (assists, shots, xG, passes and more): [StatsBomb Open Data](https://github.com/statsbomb/open-data).
- **2026 results and scorers:** [openfootball/worldcup.json](https://github.com/openfootball/worldcup.json) (public domain).

The files in `data/` are derived from the Fjelstul database and are shared under CC-BY-SA 4.0.

## Updating the data

`scripts/build_data.py` rebuilds the files in `data/` from the source downloads:

    python3 scripts/build_data.py <folder with the downloaded sources> data
