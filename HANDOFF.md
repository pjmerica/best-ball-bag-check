# Handoff: Best Ball Bag Check

**Written:** 2026-12-21. The site was built in one session from the owner's DraftKings and Underdog exports.

Start with `README.md`, which covers what the site shows, how to rebuild it, and the inputs. This file covers the build pipeline, the decisions behind it, the checks, and what is still open.

## Rules

- **Commits:** plain, with no Claude co-author line. This follows the owner's rule for their repos in `Documents\AGENTS.md`.
- **Python:** run it as `py`.
- **Publishing:** Pages serves `docs/` on `master`. Publish only `docs/`. `data/` holds other users' names and the owner's user keys, and is gitignored.
- **Opponents stay anonymous.** Pods are `P001`…, teams are `P001-01`… in order of first appearance. Never put a DraftKings or Underdog username into `docs/`.
- **Smoke test:** run `node tests/smoke.js docs` before every push (`run_all.py` does it).

## Pipeline (`build/`, run in this order by `run_all.py`)

| Step | Output (`data/processed/`) | Notes |
|------|----------------------------|-------|
| `load_dk.py` | dk_pods, dk_rosters, dk_layout | Newest milly export with `dk_boards`. Rosters with fewer than 20 picks are abandoned entries (28) |
| `history.py` | hist_comps | 2020-2025 closing ADP (last snapshot on or before Sep 7) joined to weekly stats from FF Starters; 15 game slots with the bye removed; scored in DK and UD |
| `enrich_dk.py` | dk_rosters_enriched, dk_pods_enriched | ADP on each draft date (latest snapshot on or before it), team, position. Lineups match the roster exports by 20-player set (402 of 483) for pick, contest, fee and seat |
| `score_dk.py` | dk_teams, dk_team_weeks.npy, … | Actual weekly best ball, weeks 1-15; standings after week 14; top 2 advance |
| `sim.py` | dk_sim_teams, dk_sim_my_adv_dist.npy | Draft-day xAdv. Each player's season is drawn from the K=40 nearest-ADP historical comps at his position. A Gaussian copula with NFL-team correlation 0.15 is shared across pods. 2,000 seasons. Takes about 7 minutes |
| `ud.py` | ud_* | Scores the full-board Underdog pods exactly. Estimates the exposure-export teams against stand-in opponents: DraftKings field teams re-scored with Underdog rules, keeping their first 18 or 20 picks |
| `fetch_bbmdb.py` | `data/external/bbmdb_players.json` | bbmdb.com is a Plotly Dash app with no API. It POSTs to `/_dash-update-component`, output `nfl-players-store.data`. Underdog tournaments only. Honest User-Agent, 2 s between requests |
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
- **Excluded:** the Downloads file `player-exposure-sack.csv` is someone else's exposure (its percentages don't match this portfolio).
- **Unlabelled contests:** 26 DraftKings lineups not in any roster export show as "Weekly Contest [contest not in roster export]".

## Open

- **Real week-15 pods:** re-export with the extension while week 15 or 16 is live. If the export then carries round-2 boards, `load_dk.py` needs a reader for them.
- **Underdog advancement from bbmdb:** bbmdb can filter by username, which would give real Underdog advancement and week-15 pods. Sending the owner's username to bbmdb needs the owner's OK first.
- **After week 15 finishes (Monday night, KC and NE):** run `py build/run_all.py` and push to finalize the week-15 numbers.
