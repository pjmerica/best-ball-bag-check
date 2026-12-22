# Changelog

## 2026-12-21 (later)

- Underdog tab uses real data from bbmdb.com, pulled by the owner's username (approved by the owner):
  - every team alive in week 15, with its real pod: each team's points, expected points, advance chance and roster;
  - round-1 results for exported teams, matched by roster, against the earlier estimate;
  - week-15 exposure against the owner's pod opponents.
- New step `build/ud_bbmdb.py`. `fetch_bbmdb.py` keeps pods raw and saves progress every 10 pods (`--resume`).
- Overview, Week 15 and Method tabs show the real Underdog numbers.

## 2026-12-21

- First version of the site, with nine tabs: Overview, Why we advanced, Vs the field, Expected vs actual, Week 15, Exposures, My teams & pods, Underdog, Method.
- Build pipeline in `build/`, run as a whole by `build/run_all.py`.
- Page smoke test in `tests/smoke.js`.
- Data: DraftKings milly export of 2026-11-04 (483 lineups, full boards), DraftKings roster exports up to 2026-09-03, Underdog exposure exports, nflverse stats through week 15, and bbmdb.com player tables.
