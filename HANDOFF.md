# Handoff: Best Ball Bag Check

**Written:** 2026-12-21. The site was built in one session from the owner's DraftKings and Underdog exports.

Start with `README.md`, which covers what the site shows, how to rebuild it, and the inputs. This file covers the build pipeline, the decisions behind it, the checks, and what is still open.

## Rules

- **Commits:** plain, with no Claude co-author line. This follows the owner's rule for their repos in `Documents\AGENTS.md`.
- **Python:** run it as `py`.
- **Publishing:** Pages serves `docs/` on `master`. Publish only `docs/`. `data/` holds other users' names and the owner's user keys, and is gitignored.
- **bbmdb username:** the owner approved using their Underdog username (`pjmerica`) on bbmdb.com on 2026-12-21. That covers bbmdb only.
- **Opponents stay anonymous.** Pods are `P001`…, teams are `P001-01`… in order of first appearance. Never put a DraftKings or Underdog username into `docs/`.
- **Smoke test:** run `node tests/smoke.js docs` before every push (`run_all.py` does it).

## Pipeline (`build/`, run in this order by `run_all.py`)

`ud.py` reads bbmdb's field tables (teams per pod reaching week 15, per tournament), so `fetch_bbmdb.py` runs before it.

| Step | Output (`data/processed/`) | Notes |
|------|----------------------------|-------|
| `load_dk.py` | dk_pods, dk_rosters, dk_layout | Newest milly export with `dk_boards`. Rosters with fewer than 20 picks are abandoned entries (28) |
| `history.py` | hist_comps | 2020-2025 closing ADP (last snapshot on or before Sep 7) joined to weekly stats from FF Starters; 15 game slots with the bye removed; scored in DK and UD |
| `enrich_dk.py` | dk_rosters_enriched, dk_pods_enriched | ADP on each draft date (latest snapshot on or before it), team, position. Lineups match the roster exports by 20-player set (402 of 483) for pick, contest, fee and seat |
| `score_dk.py` | dk_teams, dk_team_weeks.npy, … | Actual weekly best ball, weeks 1-15; standings after week 14; top 2 advance |
| `sim.py` | dk_sim_teams, dk_sim_my_adv_dist.npy | Draft-day xAdv. Each player's season is drawn from the K=40 nearest-ADP historical comps at his position. A Gaussian copula with NFL-team correlation 0.15 is shared across pods. 2,000 seasons. Takes about 7 minutes |
| `fetch_bbmdb.py` | `data/external/bbmdb_players.json`, `bbmdb_portfolio.json` | bbmdb.com is a Plotly Dash app with no API: it POSTs to `/_dash-update-component` the same callbacks its pages call (Players `nfl-players-store.data`; Portfolio `pf-contest-filter`, `refresh_portfolio_btn`, `portfolio-teams-display` with view mode `teams`; pod view `leaderboard-pod-view-open` with `tournament_entry_id` = the team's `v2:` id; Exposures `nfl-exposures-store.data`). Underdog only, current round (stage) only. Honest User-Agent, 2 s between requests, about 20 s per pod. Pods are stored raw; `--resume` reuses pods fetched in the last 6 hours |
| `ud.py` | ud_* | Scores the full-board Underdog pods exactly. Estimates the exposure-export teams against stand-in opponents: DraftKings field teams re-scored with Underdog rules, keeping their first 18 or 20 picks |
| `ud_bbmdb.py` | `ud_real.json` | Parses the pods (`fetch_bbmdb.parse_pod`), drops usernames, matches each alive team to an exported roster (85%+ of players), and marks exported teams advanced/out. Also checks the 11 full-board pods against bbmdb |
| `analyze.py` | `docs/data/site.json` | Everything the page shows. Logistic calibration of xAdv. Counterfactual carried/cost. Week-15 table |

`common.py` holds:

- DraftKings and Underdog scoring;
- the vectorized best-ball lineup: DraftKings QB/2RB/3WR/TE/FLEX, Underdog the same, Underdog Superflex QB/2RB/2WR/TE/FLEX/SFLEX;
- name normalization and `ALIASES`. Add an alias when a new player doesn't match nflverse; `analyze.py` prints the misses.

## Checks (all passed 2026-12-21)

- **DraftKings scoring:** week-1 points match DraftKings' board points to the cent for all 5,796 teams.
- **Underdog scoring:** 10 of 11 full-board pods match Underdog's totals through week 10. The miss is a Field General team whose export has 19 picks.
- **Underdog stand-in opponents:** they average 1,529 points (sd 143), against 1,523 (sd 143) for the real opponents in the Underdog pods.
- **The simulation is only weakly predictive:** AUC 0.54, calibration slope 0.40. It ranks teams a little better than chance, and its spread is too wide. The page shows both the raw and the calibrated xAdv.
- **Stale ADP ruled out:** using the snapshot nearest the draft date did not explain the gap.

## Decisions

- **The expectation uses only draft-day information:** ADP on the draft date, position and bye. No preseason projections.
- **"Carried":** an advancing team would have missed the cut if that player had scored his ADP expectation each week.
- **"Cost":** a non-advancing team would have advanced if that player had met his ADP expectation.
- **Week 15:** DraftKings round-2 groups are not in the exports or on any public site. Each advancer is compared with the 966 other advancers from the owner's pods, and P(win pod) = F^11. Players in a pending game count at their ADP expectation.
- **Underdog round 1 is real only where bbmdb shows it:** every team bbmdb lists in week 15 advanced; exported teams in tournaments bbmdb tracks for the owner and not among them are out. Teams from slates the exposure exports don't cover (the Superflex contests) appear only if they advanced.
- **bbmdb's "Behind"** is points behind the advancing line; negative for a team in an advancing spot (its lead over the first team out). Advancing spots per pod are inferred from the pod's advance chances, which add up to the number of spots.
- **Excluded:** the Downloads file `player-exposure-sack.csv` is someone else's exposure (its percentages don't match this portfolio).
- **Unlabelled contests:** 26 DraftKings lineups not in any roster export show as "Weekly Contest [contest not in roster export]".

## Open

- **Real week-15 pods:** re-export with the extension while week 15 or 16 is live. If the export then carries round-2 boards, `load_dk.py` needs a reader for them.
- **After week 15 finishes (Monday night, KC and NE):** run `py build/run_all.py` and push to finalize the week-15 numbers. bbmdb then moves to the next round (stage 16), and the week-15 pods will no longer be served: keep a copy of `data/external/bbmdb_portfolio.json` from week 15 if the week-15 view should stay.
- **Milly Metrics:** the owner has it open in Chrome. This session had no browser tools. A re-export from the extension while a round is live may carry DraftKings round-2 boards.
