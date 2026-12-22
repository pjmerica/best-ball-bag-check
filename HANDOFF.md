# Handoff: Best Ball Bag Check

**Written:** 2026-12-21. **Updated:** 2026-12-22 (week 15 final: DraftKings' entry history matched to the lineups, Underdog's final week-15 pods frozen, Week 15 results section; afternoon: Seasons 2024-26 and Hall of fame tabs; evening: Underdog 2024-25 on the Seasons tab).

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
| `dk_history.py` | dk_hist_weeks, dk_round2 (private: entry and contest keys); fills labels and fees in dk_pods_enriched | DraftKings' "contest entry history" CSV (`data/raw/dk_entry_history/`, the owner downloads it; `run_all.py --copy-downloads` copies it). DraftKings runs each pod as a new contest every week, so the rows carry no lineup id: weeks 1-14 are matched by that week's points to the cent plus the weekly place in the pod (week 9 also by contest key), round 2 by week-15 points among the top-2 finishers (then 3rd: wildcards) and the tournament. Labels the 53 pods the roster exports missed, and fills 27 entry fees from each lineup's week-1 row. Other seasons in the file are counted, not used |
| `sim.py` | dk_sim_teams, dk_sim_my_adv_dist.npy | Draft-day xAdv: K=40 nearest-ADP historical comps per player, Gaussian copula (NFL-team correlation 0.15), 2,000 seasons, about 7 minutes |
| `fetch_bbmdb.py` | `data/external/bbmdb_*.json` | bbmdb.com (Plotly Dash, no API): POSTs the callbacks its pages call. Underdog only, current round only. 2 s between requests, about 20 s per pod; `--resume`. Each run is archived in `data/external/archive/` |
| `ud.py` | ud_* | Scores every Underdog pod from the newest book (download or Chrome copy; the newest copy of each draft wins) in its tournament's scoring (half PPR; `ud_ppr` for PPR, `ud_tep` for TE premium; Superflex lineups). Settles round 1 with the tournament's advancing spots (`k_adv`, from bbmdb's field tables), the cut line, your margin and "carried" per player. Also keeps the earlier estimate for exported teams against stand-in opponents |
| `ud_bbmdb.py` | `ud_real.json` | Parses bbmdb's week-15 pods, drops usernames, matches each alive team to an exported roster and to its round-1 pod, checks every pod against bbmdb |
| `dk_w15.py` | `dk_w15_pods.json` | DraftKings round-2 groups from a Milly Metrics sync done during week 15 (a board with one of your rosters, starting week 15+, and mostly not your round-1 pod-mates). Writes `{"available": false}` until one exists |
| `sweat.py` | `sweat.json` | The games still to play this week: props projections (`props_proj.py`), 6,000 correlated simulations re-settling the real Underdog week-15 pods and the DraftKings stand-in field, each player's effect on your expected advances (a multiple regression on the draws, so teammates don't leak into each other) |
| `analyze.py` | `docs/data/site.json`, `docs/data/ud_pods.json` | Everything the page shows; the Underdog boards go to their own file, loaded when a pod is opened |
| `week15.py` | `docs/data/week15.json`, `data/week15_results.csv` (private, with ids), `data/processed/ud_week15_final.json` | Week 15 as it finished: DraftKings' own place, points and prize per round-2 entry with each lineup's week-15 lineup; Underdog from bbmdb's pods once every game is final. The first all-final stage-15 copy of `ud_real.json` is frozen (and refreshed while bbmdb still serves stage 15), so the record survives bbmdb moving to week 16. The Week 15 tab's results section (`docs/w15_results.js`) and the team pages' week-15 line read it |
| `teams.py` | `data/advancing_teams_ids.csv` (private), `docs/data/team_ids.json` (public) | The real ids of every advancing team beside the site's code (DraftKings lineup id, contest entry key, round-1 contest key, draft group; Underdog draft entry, draft and tournament ids). The CSV keeps rows from earlier runs and the contest, fee, points and margin; the public file has only the ids of the teams advancing now, shown on the Teams tab (`docs/teams.js`) |
| `season.py` | `docs/data/season.json` | The Season story tab (DraftKings week by week, close calls, zero weeks, stacks, exposure by month, Underdog). It checks itself against `dk_teams` and refuses to write any id field |
| `seasons.py` | `docs/data/seasons.json` | The Seasons 2024-26 and Hall of fame tabs (`docs/seasons.js`), from the newest entry history alone. Seasons run March to February. Teams = round-1 week-1 rows. Round = `(Round N)` in the contest name. Tournament = the name with "Early Bird", "Week N", "Round N" and "(i/n)" taken out. Playoff best ball (game type, name, or a date after the season's last regular-season Sunday; the 2026 final runs into January) is kept apart. Hall of fame: every round-4 row. Its roster comes from that final's standings export (`data/raw/dk_standings/contest-standings-{Contest_Key}.csv`): your rows are found by your username and the "(i/n)" suffix, on this machine only (`DK_USERNAME`, default the owner's). The roster is scored with that season's nflverse stats, and its rounds 2-3 are matched by tournament and points to the cent. For the current season the roster comes from `dk_layout`. Refuses to write a 9+-digit number or the username |
| `fetch_ud_public.py` | `data/external/ud_public/` (private) | Underdog's public pick-by-pick files, from underdognetwork.com/football/best-ball-research on storage.googleapis.com/underdog-inc/underblog/. Files: Best Ball Mania V (2024) and VI (2025), and the Way Too Early Wild Card (2024-25 playoffs). Round-1 files are about 5 GB and are streamed, not saved. Each is reduced to: one row per team (pod, points; usernames and user ids dropped); the owner's own teams, matched by the `Draft Entry` ids in their exports; and every pick of 40 drafts, for the scoring check. The round-2 to round-4 files give the advancing count and which of the owner's teams are in them (`made_playoffs` is 0 on every round-1 row, so it can't be used). A file is fetched only if its outputs are missing; `--force` refetches. Each run takes about 2 minutes per 5 GB |
| `ud_seasons.py` | `docs/data/ud_seasons.json` | Underdog 2024-25 on the Seasons tab. It reads the owner's old exposure exports (`data/raw/ud_exposure_all/`; the newest copy of each entry wins). Seasons go by draft date; playoff contests are 6-team pods with 10 rounds, drafted in November. Scoring: Underdog's rules from that season's nflverse stats, weeks 1-14. The playoff contests are scored on the wild-card round with QB + 4 FLEX. Chance to reach week 15: the team takes a random team's place in each real BBM pod of that season, and we count how often it finishes top k. A 20-player Little Board team is measured on its first 18 picks. k: Best Ball Mania 2 of 12; otherwise the 2026 same-name tournament (`ud_teams.parquet`), else 2 of 12 ("assumed"). The 2026 row comes from `site.json`. Refuses to write anything that looks like an Underdog id |

`common.py` holds the DraftKings and Underdog scoring (`fumbles_lost` counts every fumble lost, `ud_variant` picks the Underdog scoring from a tournament title), the vectorized best-ball lineup, name normalization and `ALIASES`.

`props_proj.py` reads `nfl-props/oddsapi.json` at `origin/master` of the owner's `AI_Agent_Work` checkout with `git show` (after a `git fetch`), so that repo's files are never touched. Each book's quote is re-derived and calibrated the way FF Starters' `week 15-17 lines` project does (its 2026 constants are copied into `props_proj.py`; refresh them if that project re-fits). `sweat.py --no-fetch` skips the fetch.

## Checks (all passed 2026-12-21; DraftKings history and seasons 2026-12-22)

- **Hall of fame:** for all three 2025 finalists, the week-17 best ball scored from nflverse equals DraftKings' points to the cent (`check_final`). All 14 round-1 weeks also match a weekly row of yours, and the round-2 and round-3 rows match uniquely. In 4 of the 42 weeks another of your lineups had the same points: the week still counts as found, and its place shows only when the tied rows agree (blank in those 4).
- **Underdog 2024-25 scoring:** checked against Underdog's own points (`roster_points`) for every team in 40 public BBM drafts per season:
  - 2024: 480 of 480 to the cent;
  - 2025: 94% to the cent, all within 0.5 (stat corrections);
  - the owner's 9 teams in the public files: all to the cent.

  Underdog's files drop hyphens ("SmithNjigba"), so names are also matched with spaces removed. The players still unmatched had no weeks 1-14 stats that season (Aiyuk, Mixon, Derek Carr in 2025 ...).
- **Underdog playoff lineup:** no team in the Way Too Early Wild Card file counts more than 5 players: one QB plus any 4 of RB/WR/TE. QB + 4 FLEX reproduces 92% of 240 public teams to the cent (QB/RB/WR/TE/FLEX: 67%). In the rest, Underdog left a scoring RB/WR out of the lineup (Najee Harris 3 times); the cause is not known.
- **Seasons:** teams per season = week-1 rows. 2024's weeks 3-14 have 215 rows against 216 in weeks 1-2. The cause is not known; it changes none of the round counts. `seasons.py` prints every week whose count differs.

- **DraftKings history:** all 6,762 weekly rows (weeks 1-14) equal one of your lineups' best-ball scores that week to the cent, and week 9's contest keys link all 483 rows to their lineups with the same points. 6,473 rows link to exactly one lineup; the rest are lineups with identical scores. Tournaments from the history agree with the roster exports for every lineup that has both. The week-1 row's entry fee matches the roster export for 438 of 438.
- **Round 2 (week 15):** all 137 DraftKings entries matched to a lineup (135 top-2 finishers, each exactly once, plus 2 $100K Minicamp wildcards), every one by exact points with one candidate in its tournament.

- **DraftKings scoring:** week-1 points match DraftKings' board points to the cent for all 5,796 teams.
- **Underdog scoring:** 352 of 372 teams match Underdog's own totals through week 10 (the Nov 18 sync) to the cent; the other 20 are 0.1 off, all with Bo Nix (one stat correction).
- **Underdog round 1:** settled in the real pods, all 359 teams in tournaments with a known cut agree with bbmdb's week-15 list (121 advanced, 238 out).
- **Underdog stand-in opponents:** 1,529 points on average (sd 143), against 1,538 (sd 137) for the real opponents in all 372 pods.
- **The simulation is only weakly predictive:** AUC 0.54, calibration slope 0.40. The page shows both the raw and the calibrated xAdv.
- **Season story:** week-by-week best ball adds up to `dk_teams.total`, and re-settling reproduces all 135 DraftKings advancers.

## Decisions

- **DraftKings wildcards:** $100K Minicamp sent two 3rd-place teams (P019-06, P033-05) to round 2. `advanced` stays the top-2 rule, because the field's wildcards are unknown and every comparison with the field uses it; `my_teams[].wild` marks them, and the Teams tab, the ids and the week-15 record count them (137 in round 2).
- **DraftKings keys are weekly.** The `contest_entry_key` / `round1_contest_key` the Milly Metrics book carries are each lineup's week-9 contest (the book was synced in week 9); the Teams tab labels them so. Week 15's keys come from the history (`round2_entry_key`, `round2_contest_key`). The lineup id is the stable one.
- **Week 15 results** come from DraftKings and bbmdb, not from the stand-in comparison: place, points and prize are DraftKings' own; Underdog's from bbmdb's final pods.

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

- **2024 and 2025: done 2026-12-22** (Seasons 2024-26 tab). There are no DraftKings rosters before 2026 except the finals' standings exports, so the earlier seasons show results only: no players and no exposures. The UUID-named CSVs in Downloads (`{user}_{slate}_{date}.csv`) are Underdog exposure exports from 2024 on, with rosters but no results: `ud_seasons.py` scores them (evening of 2026-12-22).
- **Underdog 2024-25 are estimates** (owner, 2026-12-22: "score them now with probabilities, I will work on finding better info"). The owner is looking for real results; when they arrive, add them as known results in `ud_seasons.py`. Gaps:
  - The newest 2024 export is from Aug 27, 2024, so teams drafted after that are missing.
  - The field is Best Ball Mania's, which may be sharper than the small tournaments.
  - 103 teams are in tournaments with assumed advancing spots.
  - The 18 Little Way Too Early Wild Card teams aren't in Underdog's files.
- **2026 finalists:** they join the Hall of fame when a fresh entry history (after week 16) has round-4 rows. Until then the current-season roster comes from `dk_layout`. For a past final, export that contest's standings and run `py build/run_all.py --copy-downloads`.
- **`dk_history.py` run alone twice** labels from its own patched `dk_pods_enriched`. Run `enrich_dk.py` first (as `run_all.py` does).
- **Week 16:** bbmdb will move to stage 16. `ud_bbmdb.py`, `analyze.py` and the Week 15 tab assume the current round is week 15, so check them before the next full run with the bbmdb fetch; the week-15 record is safe in `ud_week15_final.json`. DraftKings' round-3 entries appear in a fresh entry-history download.

- **DraftKings week-15 groups:** the owner presses **Sync DraftKings** in Milly Metrics on draftkings.com/mycontests while a round is live (no download needed), then `py build/run_all.py`. The extension reads each lineup's current contest, so round-2 groups should come in (not yet seen; the reader was tested on a synthetic book). If DraftKings pauses the sync, wait 30 minutes and press again. The DraftKings part of the Chrome book is still the Nov 4 one; a Dec 9-10 pod read stopped at 334 of 483 and saved nothing.
- **After Monday night (week 15 final):** `py build/run_all.py` (with the bbmdb fetch) and push, before bbmdb moves to stage 16. Each fetch is archived by stage in `data/external/archive/`.
- **Underdog points after week 10:** the Underdog part of the book was synced Nov 18. A fresh Sync Underdog would re-check the scoring through week 14.
