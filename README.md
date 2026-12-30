# Best Ball Bag Check 2026

A static GitHub Pages site that breaks down a 2026 best-ball portfolio: 483 DraftKings teams and 372 Underdog teams, all with full 12-team boards. It answers three questions:

- **Why did teams advance?** Which players carried them, and which busts cost them a spot.
- **How did they advance against the field?** Every comparison uses the same pods, the same draft dates and the same scoring.
- **What was the expected advance rate?** It is based on draft-day ADP only.

Live site: https://pjmerica.github.io/best-ball-bag-check/

## Tabs

The site has three parts, picked with the big buttons at the top; each has its own row of tabs. With no address the page opens on **Sweat**'s newest week, from before its first kickoff until a week after its last game; otherwise on the 2026 season. Every tab has its own address (`#w16`, `#history`, `#teams/P012-03` ...), and a part's button returns to the tab last open in it.

**Sweat: this year's playoff weeks (15-17)**

| Tab | What it shows |
|-----|---------------|
| Week 17 | The final: your four Underdog finalists on our own projection against the likely field from your draft rooms (bbmdb closed on 2026-12-30), what each final is worth, its chances, who to root for and against; live during the games (points so far, chances now beside before kickoff) |
| Week 16 | Round 3: your Underdog teams in their real week-16 pods (bbmdb) and your DraftKings lineups in their real groups (from the standings exports you downloaded; anonymous opponents with their projections and chances), each with its chance to reach week 17, and who you're sweating in the games left. After the week: the results beside the chances before kickoff |
| Week 15 | **Results (final):** what happened, DraftKings' own place, points and prize for every round-2 entry (your contest history, each matched to its lineup), bbmdb's final Underdog pods, every team's lineup and your players on both sites. Below: what the page showed while the week was being played (the sweat, advancers against the other advancers from your pods) |

**2026 season: how the year got here**

| Tab | What it shows |
|-----|---------------|
| At a glance | 2026 on both sites: teams drafted, how many reached weeks 15, 16 and the final (against equal odds), net so far and what is in play; links to the rest of the part. Then DraftKings round 1: actual vs expected advance rate, fees, contest families, findings |
| Teams | One team at a time, DraftKings and Underdog: roster week by week (counted or bench), place in the pod after each week, who carried it, the pod, and its week 15. Filter to the teams that advanced; each team has its own link (`#teams/P012-03`, `#teams/U045`). Advancing teams show their real DraftKings / Underdog ids |
| Why we advanced | Players who carried advances or cost them (a counterfactual re-settle at ADP expectation). Surplus by position and draft capital. Every player's lift |
| Vs the field | Weekly scores, how often a team sat in an advancing spot, builds, stacks, exposure vs field, draft month and draft seat |
| Expected vs actual | Draft-day xAdv (a simulation), calibration, points over expectation, every drafted player's over/under |
| Season story | The DraftKings season week by week: the weeks that decided pods, who filled your lineups, close calls, zero-point weeks, stacks, exposure by draft month, and Underdog |
| Exposures | DraftKings, Underdog or both, against the field |
| My teams & pods | Every DraftKings team. Click to open its pod: standings, anonymous opponents, week-by-week lineups |
| Underdog | Your real week-15 pods from bbmdb.com; every round-1 pod settled exactly (cut line, margin, your weekly place, who carried you); player rates against your pod opponents; week-15 exposure |

**History: every season since 2024**

| Tab | What it shows |
|-----|---------------|
| At a glance | All-time net on both sites, the best season, finals reached, the biggest prize and the January playoff contests; one card per season with each site's teams drafted, reached week 15 / week 16 / the final and its net; your best finishes; links to the detail |
| Seasons in detail | Every DraftKings best-ball season from your entry history: teams drafted, how many reached week 15 (against 2 in 12 at equal odds), fees, cash and net; rounds 2, 3 and the final; average weekly place in the pod, week by week; every tournament; the January playoff contests. 2025 rosters from your DraftKings exposure exports, all 377 matched to their real results (every team, the players on them and the builds, with real advance rates). Then Underdog 2024 and 2025, rebuilt from your old exposure exports: every team's points and its chance to reach week 15 against that season's real Best Ball Mania pods; 2025's real results from your tracker sheet's marks (and the chance against what happened), 2024 exact only where Underdog's own files have the team, by tournament and team, beside 2026's real pods; and why: your players and builds against the whole Best Ball Mania field (each player's exposure, ADP and field advance rate) |
| Hall of fame | Every lineup that reached a week-17 final (DraftKings from the entry history; Underdog 2025 from your tracker sheet's marks, place and prize unknown): place and winnings, how it got there (round 1 week by week, the group wins), weekly points and its roster. Below: this season's teams still alive |
| Playoff best ball | The January playoff best-ball contests. DraftKings (entry history, since January 2024): lineups, fees, cash and net per January, groups won against equal odds, round by round, every tournament, every lineup that won its first group with its later rounds, and the rosters the exposure exports caught (12 of January 2026's 57) with each player's playoff points and how far his team went. Underdog: the 2024-25 playoff teams in your exports, scored, and every team of yours in Underdog's published playoff results (the Mitten 2024-25 and 2025-26, the Way Too Early Wild Card), round by round with rosters |

**Method** (the button beside Theme): how everything is computed, a glossary, and limits.

## Rebuilding

The routine, after downloading anything new (it stays in Downloads; the run copies it):

```
py build/run_all.py --week                 # weeks 16-17: bbmdb, DraftKings history and groups, sweat, Week 16/17 tabs
py build/run_all.py                        # everything (unchanged steps are skipped, so this is quick too)
py build/publish.py "Week 16: Sunday"      # drop build-time-only changes, smoke test, privacy scan, commit docs/, push
```

`run_all.py` copies new downloads from Downloads into `data/raw/` (never over a newer copy; see `build/downloads.py`), downloads the latest nflverse weekly stats and schedule, copies the newest Milly Metrics book out of Chrome, runs the build steps, runs the tests and the page smoke test (`node tests/smoke.js docs`), and ends with a summary: which pages changed and how ("Week 16: Underdog expected to reach week 17 4.51 -> 4.44"), inputs that are getting old (props, the bbmdb read, the entry history, missing standings exports), and what to download next. `py build/summary.py` prints just the last two parts.

A step whose code and inputs haven't changed since its last run is skipped (`build/stepcache.py`; it records what each step read and wrote in `data/processed/run_cache.json`). The bbmdb fetch, the sweat, the Week 16/17 tabs and `ud_freeze.py` always run.

It writes `docs/data/` (`site.json`, `ud_pods.json`, `season.json`, `week15.json`, `team_ids.json`, `seasons.json`, `playoffs.json`, `week16.json` (and `week17.json` once week 17 is known), `dk_2025.json`, `ud_seasons.json`, `ud_money.json`).

To refresh the Milly Metrics data, press **Sync Underdog** / **Sync DraftKings** in the extension (on underdogfantasy.com / draftkings.com/mycontests) and rerun: no download needed.

| Flag | Effect |
|------|--------|
| `--week` | Only what weeks 16 and 17 need: `dk_history`, the bbmdb fetch, `ud_bbmdb`, `dk_groups`, `sweat`, `late_weeks`, `ud_freeze`, `teams`, `seasons`, `ud_money`. The season-long tabs keep their last build |
| `--no-bbmdb` | Keeps the last bbmdb copy. Since 2026-12-30 the fetch sends nothing anyway: bbmdb.com forwards to udtracker.app, which shuts out scripts |
| `--no-download` | Keeps the current nflverse files |
| `--no-copy` | Copies nothing from Downloads. Copied by default: new `milly_portfolio*.json` and `dk_bb_my_rosters_*.csv` files, `draftkings-contest-entry-history.csv` (dated), `contest-standings-*.csv`, the Underdog exposure exports and transactions file, and DraftKings exposure exports of past seasons (`dk_exposure*.csv`, the newest file per draft). `--copy-downloads` is still accepted |
| `--force` | Runs every step, changed or not |
| `--only STEP ...` | Just these steps, in pipeline order (`--only sweat late_weeks`) |

`publish.py --dry-run` does every check and changes nothing. A real publish refuses to run off `master`, refuses if anything outside `docs/` is staged, and stops on any privacy hit (another user's name, the owner's user name, an email, a Google sheet address, a banking word, or an id outside `team_ids.json`). It then waits for GitHub Pages to build the pushed commit.

The simulation (`build/sim.py`) takes about 7 minutes at 2,000 seasons. Set `N_SIMS` for a quicker or larger run.

## Inputs

None of these are committed: `data/` is gitignored.

| Path | What |
|------|------|
| `data/raw/milly_portfolio_*.json` | Milly Metrics books: "Save my book" downloads, and `milly_portfolio_chrome.json`, copied from the extension's Chrome storage by `build/milly_store.py`. DraftKings lineups and full boards; Underdog drafts with full boards |
| `data/raw/dk_bb_my_rosters_*.csv` | DraftKings roster exports: pick numbers, contest, entry fee, draft seat |
| `data/external/ud_results/` | Each season's real Underdog results, one file per season (`build/ud_freeze.py`): which week each team reached, saved while bbmdb and the Milly Metrics book still have the season. Private (draft ids); never delete it, nothing else keeps these results |
| `data/external/ud_sheet_2025/` | Your 2025 Best Ball Exposures Tracker (Google Sheet): its address in `source.txt`, the downloaded .xlsx, and the tournament structures, DraftKings rosters and every roster with your "Adv. to W15 / W16 / W17" marks taken from it (`build/sheet_2025.py`; `--fetch` downloads the sheet again). Your corrections to those marks go in `mark_fixes.csv` there (platform, draft, adv_w15, adv_w16, adv_w17, note). The copy shared first, with no marks, is in `first_link/` |
| `data/external/ud_payouts/` | Underdog prize tables found on the web (2026-12-23): `ud_payouts.csv`, one row per prize band or round payment, and a README on how Underdog pays (cumulative: each round pays every team that gets out of it the next round's minimum cash) and where each number came from. Only the Little Dalmatian 2/3 final ladder is complete; other finals have an average seat value worked out from your payments and bbmdb's round sizes |
| `data/raw/dk_entry_history/` | DraftKings' contest entry history (My Contests > History > Download): every entry's weekly points, place and prize, every round, 2024 onward (History: Seasons in detail and the Hall of fame) |
| `data/raw/dk_standings/` | DraftKings contest standings exports (a contest's page > Export Lineups), `contest-standings-{contest key}.csv`: your week-16 groups and the week-17 finals, past and present. They hold every entrant's name, so they stay private |
| `data/raw/dk_exposure_past/` | DraftKings exposure exports of past seasons (`dk_exposure_{file date}.csv`): every 2025 draft with all 20 picks, the source of the 2025 rosters (`build/dk_2025.py`) |
| `data/raw/dk_adp/` | DraftKings pre-draft rankings snapshots, used for ADP on each draft's date |
| `data/raw/ud_exposure/` | Underdog exposure exports (2026 Season slate and pre-NFL-draft slate) |
| `data/raw/ud_exposure_all/` | Every Underdog exposure export as downloaded (`{user}_{slate}_{date}.csv`, 2024 onward): the 2024 and 2025 rosters |
| `data/external/ud_public/` | Underdog's public pick-by-pick results for Best Ball Mania V / VI and the playoff contests (Way Too Early Wild Card, Mitten, Gauntlet), reduced by `build/fetch_ud_public.py` (the field, your own teams, a scoring sample; no usernames kept). `user_*` files: your teams found by username, on this computer only |
| `data/nflverse/` | nflverse `stats_player_week_2026.csv` (and 2024, 2025 for the finals) and nfldata `games.csv` (byes, season weeks) |
| `../FF Starters/data/` | 2020-2025 closing ADP and weekly stats, from the separate FF Starters project; this is the history the simulation draws from |
| `data/external/bbmdb_players.json` | bbmdb.com player tables (Underdog only), fetched by `build/fetch_bbmdb.py` |
| `../AI_Agent_Work` (git, `origin/master`) | `nfl-props/oddsapi.json`: sportsbook player props, for the week-15 sweat projections |
| `data/external/bbmdb_portfolio.json` | The owner's bbmdb portfolio by username: alive teams, exposures, every week-15 pod as bbmdb sends it (other users' names included, so never published) |

## Privacy

The real DraftKings and Underdog ids of every team that advanced (lineup id, week 15 entry and contest keys, week 9 entry and contest keys, draft group; Underdog draft entry, draft and tournament ids) are saved next to the site's team codes in `data/advancing_teams_ids.csv` by `build/teams.py`, with each team's week 15 result. That file is private (gitignored) and keeps every team that has ever been listed. `data/week15_results.csv` has every week-15 team's result with its ids.

At the owner's request the same ids are also on the site: each advancing team's page on the Teams tab shows them (with copy buttons), the team list has an Entry ID column, and "Download all IDs (CSV)" saves them. They come from `docs/data/team_ids.json`, which holds only the ids of the teams advancing now. Opponents' ids are never published.


The raw exports contain other users' DraftKings and Underdog names and the owner's user keys. The build replaces every opponent with an anonymous id (`P001-01`, …), and drops the usernames in bbmdb's pods (opponents show as "Opponent 1" …). Nothing in the build contacts DraftKings. Only `docs/` is published, and none of the export's user names or keys appear in it.
