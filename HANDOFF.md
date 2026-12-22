# Handoff: Best Ball Bag Check

**Written:** 2026-12-21. **Updated:** 2026-12-21 evening (every Underdog pod, Season story tab, sweat, DraftKings week-15 reader).

Start with `README.md`, which covers what the site shows, how to rebuild it, and the inputs. This file covers the build pipeline, the decisions behind it, the checks, and what is still open.

## Rules

- **Commits:** plain, with no Claude co-author line. This follows the owner's rule for their repos in `Documents\AGENTS.md`.
- **Python:** run it as `py`.
- **Publishing:** Pages serves `docs/` on `master`. Publish only `docs/`. `data/` holds other users' names and the owner's user keys, and is gitignored.
- **bbmdb username:** the owner approved using their Underdog username (`pjmerica`) on bbmdb.com on 2026-12-21. That covers bbmdb only.
- **Never send the owner's username to DraftKings** (owner, 2026-12-21). Nothing here contacts DraftKings at all, and DraftKings' bot protection (Akamai 403) is never worked around. DraftKings data comes only from the owner's exports and the Milly Metrics extension's storage.
- **Milly Metrics storage:** `build/milly_store.py` reads the extension's Chrome folder read-only and keeps only the book keys. It never reads `milly_token`, `milly_email`, `dk_userkey` or `ud_user_id`.
- **Opponents stay anonymous.** DraftKings pods are `P001`…, Underdog pods `U001`…, teams `P001-01`… Never put a DraftKings or Underdog username into `docs/`. **Ids: one exception, owner's call 2026-12-21:** the owner's own advancing teams show their real ids on the Teams tab, from `docs/data/team_ids.json` (written by `teams.py`: the teams advancing now, id fields only). No other file in `docs/` may carry an entry id, draft id or contest key, and opponents never get theirs. The smoke test fails if `site.json` carries a DraftKings id or any team id, if the Underdog boards carry an entry id, or if `team_ids.json` lists anything but the advancing teams' id fields.
- **Smoke test:** run `node tests/smoke.js docs` before every push (`run_all.py` does it, after `tests/test_props_proj.py`).
- **Props team codes:** the props feed writes the Rams and Jaguars as LAR / JAC (nflverse: LA / JAX). Build game codes with `props_proj.matchup_code`, never `away + home`.

## Pipeline (`build/`, run in this order by `run_all.py`)

| Step | Output | Notes |
|------|--------|-------|
| `milly_store.py` | `data/raw/milly_portfolio_chrome.json` | The newest Milly Metrics book from Chrome (a small LevelDB reader with snappy). Same shape as a "Save my book" download, plus `synced` (when the book and the Underdog part were read) |
| `load_dk.py` | dk_pods, dk_rosters, dk_layout | The newest book whose lineups still point at round-1 contests (`dk_w15.round1_source`): a week-15 sync re-points them. Rosters with fewer than 20 picks are abandoned entries (28) |
| `history.py` | hist_comps | 2020-2025 closing ADP (last snapshot on or before Sep 7) joined to weekly stats from FF Starters; 15 game slots with the bye removed; scored in DK and UD |
| `enrich_dk.py` | dk_rosters_enriched, dk_pods_enriched | ADP on each draft date, team, position. Lineups match the roster exports by 20-player set (402 of 483) for pick, contest, fee and seat |
| `score_dk.py` | dk_teams, dk_team_weeks.npy, … | Actual weekly best ball, weeks 1-15; standings after week 14; top 2 advance |
| `sim.py` | dk_sim_teams, dk_sim_my_adv_dist.npy | Draft-day xAdv: K=40 nearest-ADP historical comps per player, Gaussian copula (NFL-team correlation 0.15), 2,000 seasons, about 7 minutes |
| `fetch_bbmdb.py` | `data/external/bbmdb_*.json` | bbmdb.com (Plotly Dash, no API): POSTs the callbacks its pages call. Underdog only, current round only. 2 s between requests, about 20 s per pod; `--resume`. Each run is archived in `data/external/archive/` |
| `ud.py` | ud_* | Scores every Underdog pod from the newest book (download or Chrome copy; the newest copy of each draft wins) in its tournament's scoring (half PPR; `ud_ppr` for PPR, `ud_tep` for TE premium; Superflex lineups). Settles round 1 with the tournament's advancing spots (`k_adv`, from bbmdb's field tables), the cut line, your margin and "carried" per player. Also keeps the earlier estimate for exported teams against stand-in opponents |
| `ud_bbmdb.py` | `ud_real.json` | Parses bbmdb's week-15 pods, drops usernames, matches each alive team to an exported roster and to its round-1 pod, checks every pod against bbmdb |
| `dk_w15.py` | `dk_w15_pods.json` | DraftKings round-2 groups from a Milly Metrics sync done during week 15 (a board with one of your rosters, starting week 15+, and mostly not your round-1 pod-mates). Writes `{"available": false}` until one exists |
| `sweat.py` | `sweat.json` | The games still to play this week: props projections (`props_proj.py`), 6,000 correlated simulations re-settling the real Underdog week-15 pods and the DraftKings stand-in field, each player's effect on your expected advances (a multiple regression on the draws, so teammates don't leak into each other) |
| `analyze.py` | `docs/data/site.json`, `docs/data/ud_pods.json` | Everything the page shows; the Underdog boards go to their own file, loaded when a pod is opened |
| `teams.py` | `data/advancing_teams_ids.csv` (private), `docs/data/team_ids.json` (public) | The real ids of every advancing team beside the site's code (DraftKings lineup id, contest entry key, round-1 contest key, draft group; Underdog draft entry, draft and tournament ids). The CSV keeps rows from earlier runs and the contest, fee, points and margin; the public file has only the ids of the teams advancing now, shown on the Teams tab (`docs/teams.js`) |
| `season.py` | `docs/data/season.json` | The Season story tab (DraftKings week by week, close calls, zero weeks, stacks, exposure by month, Underdog). It checks itself against `dk_teams` and refuses to write any id field |

`common.py` holds the DraftKings and Underdog scoring (`fumbles_lost` counts every fumble lost, `ud_variant` picks the Underdog scoring from a tournament title), the vectorized best-ball lineup, name normalization and `ALIASES`.

`props_proj.py` reads `nfl-props/oddsapi.json` at `origin/master` of the owner's `AI_Agent_Work` checkout with `git show` (after a `git fetch`), so that repo's files are never touched. Each book's quote is re-derived and calibrated the way FF Starters' `week 15-17 lines` project does (its 2026 constants are copied into `props_proj.py`; refresh them if that project re-fits). `sweat.py --no-fetch` skips the fetch.

## Checks (all passed 2026-12-21)

- **DraftKings scoring:** week-1 points match DraftKings' board points to the cent for all 5,796 teams.
- **Underdog scoring:** 352 of 372 teams match Underdog's own totals through week 10 (the Nov 18 sync) to the cent; the other 20 are 0.1 off, all with Bo Nix (one stat correction).
- **Underdog round 1:** settled in the real pods, all 359 teams in tournaments with a known cut agree with bbmdb's week-15 list (121 advanced, 238 out).
- **Underdog stand-in opponents:** 1,529 points on average (sd 143), against 1,538 (sd 137) for the real opponents in all 372 pods.
- **The simulation is only weakly predictive:** AUC 0.54, calibration slope 0.40. The page shows both the raw and the calibrated xAdv.
- **Season story:** week-by-week best ball adds up to `dk_teams.total`, and re-settling reproduces all 135 DraftKings advancers.

## Decisions

- **The expectation uses only draft-day information:** ADP on the draft date, position and bye. No preseason projections.
- **"Carried" (DraftKings):** an advancing team would have missed the cut if that player had scored his ADP expectation each week. **"Cost":** a non-advancing team would have advanced if he had met it.
- **"Carried" (Underdog):** the team advanced, and without that player's points (lineups re-picked) it would have finished at or below the cut line.
- **Underdog advancing spots** per tournament come from bbmdb's field tables: alive teams = rostered slots / picks per team, divided by the tournament size (BBM VII 2 of 12, Big Board 3, the Hounds 4 …). A rate outside 3-50% means no week-14 cut (The Frenchie 6) or an unknown size (slates missing from the exposure exports); those pods take bbmdb's alive status where bbmdb tracks the tournament.
- **Week 15 DraftKings:** round-2 groups are not public. Each advancer is compared with the 966 other advancers from the owner's pods: P(win pod) = F^11. A pending game is decided by the player's current NFL team.
- **Sweat effect:** change in expected advances (Underdog) / group wins (DraftKings) per +1 SD of the player's own points. A player in a covered game with no props at all is treated as inactive.
- **bbmdb's "Behind"** is points behind the advancing line; negative = lead over the first team out.
- **Excluded:** the Downloads file `player-exposure-sack.csv` is someone else's exposure.
- **Unlabelled contests:** 26 DraftKings lineups not in any roster export show as "Weekly Contest [contest not in roster export]".

## Open

- **DraftKings week-15 groups:** the owner presses **Sync DraftKings** in Milly Metrics on draftkings.com/mycontests while a round is live (no download needed), then `py build/run_all.py`. The extension reads each lineup's current contest, so round-2 groups should come in (not yet seen; the reader was tested on a synthetic book). If DraftKings pauses the sync, wait 30 minutes and press again. The DraftKings part of the Chrome book is still the Nov 4 one; a Dec 9-10 pod read stopped at 334 of 483 and saved nothing.
- **After Monday night (week 15 final):** `py build/run_all.py` (with the bbmdb fetch) and push, before bbmdb moves to stage 16. Each fetch is archived by stage in `data/external/archive/`.
- **Underdog points after week 10:** the Underdog part of the book was synced Nov 18. A fresh Sync Underdog would re-check the scoring through week 14.
