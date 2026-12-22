# Changelog

## 2026-12-22

- **Week 15 recorded, both sites.** New "Week 15 results" section at the top of the Week 15 tab (`build/week15.py`,
  `docs/w15_results.js`, `docs/data/week15.json`): what happened, where every DraftKings team finished in its group,
  results by tournament, each team's lineup, the Underdog pods as they finished, and every player on both sites.
  Each team page on the Teams tab gets its week-15 result. Private record with ids: `data/week15_results.csv`.
- **DraftKings' contest entry history** (`build/dk_history.py`, from the owner's download). DraftKings runs every pod as
  a new contest each week, so its rows were matched to the lineups by points:
  - weeks 1-14: all 6,762 rows equal one of your lineups' scores to the cent (a full-season check of the scoring);
  - week 15: all 137 round-2 entries matched (exact points, one candidate in the tournament). 8 went on to week 16.
- **Wildcards:** $100K Minicamp sent two 3rd-place teams (P019-06, P033-05) to round 2, so 137 DraftKings teams played
  week 15, not 135. The comparisons with the field keep the top-2 rule; the Teams tab, ids and the record count them.
- **Tournament labels and fees:** the history labels the 53 pods the roster exports missed (22 "Weekly Contest" pods were
  $20M Millionaire: 149 Millionaire teams, 48 alive in week 15, not 126 and 41) and fills 27 entry fees from each
  lineup's week-1 row (matches the roster exports 438 of 438).
- **Ids:** the Teams tab adds each DraftKings team's week 15 entry ID and contest key; the keys the Milly Metrics book
  carries are relabelled as week 9's (the week it was synced; DraftKings issues new keys every week).
- **Underdog's final week-15 pods** from bbmdb after Monday night: 16 of 127 advanced. The first all-final copy is frozen
  in `data/processed/ud_week15_final.json`; bbmdb's archive copies are now named to the minute, so a second run in the
  same round no longer overwrites the first.

## 2026-12-21 (night)

- Fixed: the props matching dropped every player in games with the Rams or the Jaguars (the feed spells them
  LAR / JAC, nflverse LA / JAX), so the sweat would have called them inactive. Tonight's NE at KC numbers were not
  affected. `props_proj.matchup_code` builds the feed's codes; `tests/test_props_proj.py` (run by `run_all.py`) checks it.
- **Teams tab**: every one of your 855 teams on its own (filtered to the advancers by default): roster week by week
  with the counted players in bold, place in the pod after each week against the advancing line, the players who
  carried it or cost it, the pod's standings, and its week 15 (Underdog: the real bbmdb pod and what is still to
  play). Deep links `#teams/<code>`; search by team code, entry ID, contest or player.
- **Advancing teams' ids saved** in the private `data/advancing_teams_ids.csv` (`build/teams.py`): the real DraftKings and
  Underdog ids beside the site's team codes. Rows from earlier runs are kept.
- **And shown on the site** (owner's request): each advancing team's page lists its ids with copy buttons (DraftKings
  entry ID, lineup ID, round 1 contest key, draft group; Underdog draft entry, draft and tournament IDs), the team list
  has an Entry ID column, and "Download all IDs (CSV)" saves them all. Public file `docs/data/team_ids.json`: ids only,
  teams advancing now only. The smoke test checks every advancing team shows its ids and that no other file has them.
- `site.json` gains each DraftKings team's carried / cost players; the Underdog boards gain your players' weekly points
  and counted weeks.
- Fixed: the header counted 362 Underdog teams (the exposure exports) instead of all 372; the sweat table's "Size"
  column printed unrounded numbers. The smoke test now fails on duplicate ids in index.html (the Teams list had
  first drawn into the My teams & pods tab, which used the same id).

## 2026-12-21 (evening)

- **Every Underdog pod.** `build/milly_store.py` reads the Milly Metrics extension's own Chrome storage (read-only; never
  the sign-in token, the Milly email or the DraftKings user key). Its book has all 372 Underdog teams with full 12-team
  pods; the downloaded exports had 11.
  - Scoring matches Underdog's own totals to the cent for 352 of 372 teams (the rest 0.1 off, one Bo Nix correction).
    Two fixes got there: fumbles lost on returns (nflverse files them only in `fumbles_lost_total`) and the PPR /
    TE-premium Frenchie tournaments.
  - Round 1 settled in every pod with the tournament's real advancing spots: 121 of 359 advanced, and every one of
    the 359 agrees with bbmdb's week-15 list. Pods with no known cut take bbmdb's status.
  - New on the Underdog tab: every pod (filter, cut line, margin), each pod's board with your weekly place and the
    players who carried you, and player columns for carried teams and the same player on your opponents' teams.
    Boards load from `docs/data/ud_pods.json` when a pod is opened.
- **Season story tab** (`build/season.py`, `docs/season.js`): the DraftKings season week by week, the weeks that decided
  pods, a weekly contributor heatmap, close calls, zero-point weeks, stacks, exposure by draft month, and Underdog.
- **Who you're sweating** (`build/sweat.py`, Week 15 tab): the games still to play simulated from sportsbook props
  (`build/props_proj.py`, read from the owner's AI_Agent_Work checkout, converted the way FF Starters' "week 15-17
  lines" project does), re-settling the real Underdog pods and the DraftKings stand-in field.
- **DraftKings week 15** (`build/dk_w15.py`, `docs/dk_w15.js`): reads round-2 groups from a Milly Metrics sync done
  during the week (none yet); `load_dk.py` keeps using the newest round-1 book.
- Week 15: a player's pending game comes from his current NFL team, not his draft-day team (Kenneth Walker III).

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
