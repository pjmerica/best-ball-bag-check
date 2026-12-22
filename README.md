# Best Ball Bag Check 2026

A static GitHub Pages site that breaks down a 2026 best-ball portfolio: 483 DraftKings teams (all with full 12-team boards) and 362 Underdog teams. It answers three questions:

- **Why did teams advance?** Which players carried them, and which busts cost them a spot.
- **How did they advance against the field?** Every comparison uses the same pods, the same draft dates and the same scoring.
- **What was the expected advance rate?** It is based on draft-day ADP only.

Live site: https://pjmerica.github.io/best-ball-bag-check/

## Tabs

| Tab | What it shows |
|-----|---------------|
| Overview | Headline numbers: actual vs expected advance rate, fees, contest families, findings |
| Why we advanced | Players who carried advances or cost them (a counterfactual re-settle at ADP expectation). Surplus by position and draft capital. Every player's lift |
| Vs the field | Weekly scores, how often a team sat in an advancing spot, builds, stacks, exposure vs field, draft month and draft seat |
| Expected vs actual | Draft-day xAdv (a simulation), calibration, points over expectation, every drafted player's over/under |
| Week 15 | Advancing teams scored against the other advancers from the same pods (real week-15 pods aren't public) |
| Exposures | DraftKings, Underdog or both, against the field |
| My teams & pods | Every DraftKings team. Click to open its pod: standings, anonymous opponents, week-by-week lineups |
| Underdog | Your real week-15 pods from bbmdb.com (every team alive, every pod's rosters), real round-1 results for exported teams, the 11 full-board pods settled exactly, week-15 exposure vs your pod opponents |
| Method | How everything is computed, a glossary, and limits |

## Rebuilding

```
py build/run_all.py
```

The run downloads the latest nflverse weekly stats and schedule, runs every build step, writes `docs/data/site.json`, and finishes with the page smoke test (`node tests/smoke.js docs`). Commit and push `docs/` afterwards; Pages redeploys in about a minute.

| Flag | Effect |
|------|--------|
| `--copy-downloads` | Copies new `milly_portfolio*.json` and `dk_bb_my_rosters_*.csv` files from Downloads first |
| `--no-bbmdb` | Keeps the last bbmdb copy (the bbmdb fetch takes 30-45 minutes: one request per week-15 pod, about 20 s each) |
| `--no-download` | Keeps the current nflverse files |

The simulation (`build/sim.py`) takes about 7 minutes at 2,000 seasons. Set `N_SIMS` for a quicker or larger run.

## Inputs

None of these are committed: `data/` is gitignored.

| Path | What |
|------|------|
| `data/raw/milly_portfolio_*.json` | Browser-extension exports: DraftKings lineups and full boards; Underdog drafts with full boards. The newest export with `dk_boards` is used |
| `data/raw/dk_bb_my_rosters_*.csv` | DraftKings roster exports: pick numbers, contest, entry fee, draft seat |
| `data/raw/dk_adp/` | DraftKings pre-draft rankings snapshots, used for ADP on each draft's date |
| `data/raw/ud_exposure/` | Underdog exposure exports (2026 Season slate and pre-NFL-draft slate) |
| `data/nflverse/` | nflverse `stats_player_week_2026.csv` and nfldata `games.csv` (byes) |
| `../FF Starters/data/` | 2020-2025 closing ADP and weekly stats, from the separate FF Starters project; this is the history the simulation draws from |
| `data/external/bbmdb_players.json` | bbmdb.com player tables (Underdog only), fetched by `build/fetch_bbmdb.py` |
| `data/external/bbmdb_portfolio.json` | The owner's bbmdb portfolio by username: alive teams, exposures, every week-15 pod as bbmdb sends it (other users' names included, so never published) |

## Privacy

The raw exports contain other users' DraftKings and Underdog names and the owner's user keys. The build replaces every opponent with an anonymous id (`P001-01`, …), and drops the usernames in bbmdb's pods (opponents show as "Opponent 1" …). Only `docs/` is published, and none of the export's user names or keys appear in it.
