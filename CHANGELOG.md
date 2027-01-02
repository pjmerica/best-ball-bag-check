# Changelog

## 2027-01-02: a shinier look (owner: "update my website to be more shiny")

- **Style only** (`docs/style.css`, the logo in `docs/index.html`); no data, script or wording changes. The new layer is one block at the end of `style.css` ("the finish"), over the colors and fonts at its top.
- **Header:** frosted glass over the page, with a gradient line along its bottom edge and a "BB" logo in the site's blue-to-violet gradient (also the tab icon). The open part (Sweat / 2026 season / History) is filled with the gradient, the open tab is underlined in it, and the live dot pulses.
- **Page:** a soft blue/violet glow behind the top, page titles larger. Cards and tiles sit on soft shadows; tiles have a gradient strip along the top and capital-letter labels. Clickable cards lift under the pointer; the start-here links show an arrow.
- **Tables:** capital-letter headers and light stripes; wide tables still fit where they did.
- **Status lines, notes and warnings:** a tinted wash behind their colored edge.
- **Dark mode:** a blue-black palette (cards `#151a23`). The chart colors are unchanged: against the new card color their contrast is 5.1-6.3:1 (5.1-6.4 before), and white text on the gradient is 4.9:1 or more.
- **Reduced motion:** anyone whose device asks for less motion gets no pulse, fades or lifts.

## 2026-12-30: Week 17 runs live on our own projection (bbmdb is gone)

- **bbmdb.com closed.** Since 2026-12-30 every request to bbmdb.com is forwarded to udtracker.app (UD Tracker). Its robots.txt disallows ClaudeBot from the whole site and every agent from `/best-ball/mine` and `/api/`, and a cookie check turns scripts away, so nothing here reads it (owner OK or not). `fetch_bbmdb.py` now prints why and sends no request (a request to bbmdb.com would be redirected there); `run_all.py` carries on with the last reads in `data/external/`. Milly Metrics is gone too (owner).
- **The Week 17 tab is the preview, made live** (owner: "can you just have our own projection"). `build/live.py` picks the Week 17 pass when `week17.json` is the preview and there is no `ud_real_s17.json` (`preview_mode`): it reads ESPN as in week 16, writes `data/live/w17_preview_live.json` and runs `week17_preview.py --sweat --live`, which re-runs `finals_value.py --sweat --live` on the games as they stand:
  - a game final: the player's points, no spread; a game on: points so far + his pre-kickoff line × the share left (spread × its square root, never below the points so far); he plays if he has a box-score line yet;
  - each player's line is frozen at his game's kickoff (`w17_preview_frozen.json`; the books take a game's props down), and the page shows that line (`w17_preview_lines.json`);
  - the last sweat before the first kickoff is kept as `finals_sweat_w17_pre.json`: its worth, chances and effects go beside the live ones once a game has started.
- **Page** (`docs/w16.js`): status "Live: N of 16 games final" with the ESPN time; a Points now tile and column (each finalist's best ball now and how many of its players have yet to play); each player's points so far ("on" while his game is being played) in the team, root-for and root-against tables; worth, chance of first and each player's effect before kickoff beside the live ones. The bbmdb wording is replaced (bbmdb "now forwards to UD Tracker, which doesn't let scripts read it").
- `live.py` summary for the pass, `strip_times` ignores the sweat's build times (no commit when only they changed), `live_history.py` records the preview (each finalist's chance of first and expected prize, the total). `--rehearse 16 --scenario 4,1` rehearses week 17 on week 16's box scores (checked: 2 minutes a pass; $517 before kickoff).
- Refreshed before kickoff on the 2026-12-29 17:37 UTC props: $517 expected from the four finals, 1 in 91 that one of them wins.
- Tests: `tests/test_week17_live.py` (history snapshot, build times, `live_of`); `tests/smoke.js` checks the live status, the points now and the before-kickoff numbers once a game has started.

## 2026-12-29 (night): pick'em left out of the Underdog money

- Owner: "dont include pick'em". `ud_money.py` leaves pick'em out of `ud_money.json`, together with its No Sweat refunds and token bonus. It is gone from the Seasons tab's tiles, the other-games table and the all-in total; the ledger check still counts it. Underdog all-in is now −$771.60 (was −$1,115.31; pick'em was −$343.71), and promotions are back to +$752.40. This replaces the same evening's move of the pick'em promos ($35) into promotions.

## 2026-12-29 (evening): the week 17 sweat on the preview

- **Week 17 sweat** (owner: "build out the week 17 sweat with my teams that made it"). `py build/week17_preview.py --sweat` writes the preview, runs `finals_value.py --sweat` on its finalists and puts the result on the Week 17 tab (`preview.sweat`, drawn by `drawFinalsSweat` in `docs/w16.js`):
  - tiles: what the four finals are worth now ($517 on the 17:37 UTC props, against $411 on season lines after week 16), the chance one of them wins (1 in 91), $1,000 or more (7.3%), the typical result ($112);
  - each final: worth now, the week-16 seat, chance of first, top 10, a place above the minimum prize, projection against the field, its 1-in-100 score and about what wins the final;
  - root for (69 players) and root against (107): each player's effect on your expected finals winnings in dollars per +1 SD of his week-17 points, his teammates and game held as simulated, the final it mostly works through, and his share of each final's likely field.
- **`finals_value.py --sweat`**: only the finalists in the preview; week-17 lines from the sportsbook props where the books have one (props_proj.py, with sweat.py's spread), else the season line; a player the owner marked hurt in week 16 with no prop plays in half the simulations; the owner's week-17 `out` rows play in none (in the normal run too). Keeps every simulation's prize and writes `data/processed/finals_sweat_w17.json`; `finals_value_w17.json` (the week-16 seat values) is left alone. The effects come from one regression of the total on every player your finalists or 1% of a final's field have, so a barely owned teammate of the field's players no longer shows as a big "root against".
- With a sweat, the preview's team lines (projection, field, chance of first, top five) use the sweat's numbers, and the $411 tile is labelled the seat value after week 16.
- `tests/smoke.js`: the sweat covers exactly the finalists, has sane chances and players both ways, and is drawn on the tab.

## 2026-12-29: Week 17 preview, and the page check after the last game

- **Week 17 tab, before bbmdb posts the finals** (owner: "lets add a week 17 but we will wait to finish it until the pods are up"). `build/week17_preview.py` writes `docs/data/week17.json` with `preview` and no `ud` / `dk`; `docs/w16.js` (`drawPreview`) draws it, so the tab and the Sweat button show week 17 from now on. For each Underdog finalist it shows:
  - the final's size, what the seat is worth and the finals model's projection against the field (`finals_value_w17.json`, re-run after Monday night);
  - every player's week-17 game, kickoff, half-PPR line from the props (his 2026 line when the books have none, 0 when he hasn't played since week 13), week-16 points, and how common he was in that tournament's week-16 field (bbmdb).
  - Below that: the players on two or more finalists, and the games in kickoff order with your roster spots in each.
  - nflverse lists the Saturday and flexed games at Sunday 1 pm until their times are set, so the preview takes the props feed's kickoff for a game that has one.
  - Once bbmdb serves the finals (`ud_real_s17.json`), `late_weeks.py --week=17` writes the full page over it, and the preview script refuses to run.
- **Page check (`tests/smoke.js`) after the week's last game:** with every game final the page draws no order buttons and has no players to sweat, so the "Most money first" and "game on now" checks now apply only while games are left. They had held back the updater's last two passes on Monday night. It also checks the preview: every finalist has 18 players, each with a week-17 line, and a seat value.

## 2026-12-28: the final sweat (Monday night)

- **New section at the top of the Week 16 tab once only the week's last game is left** (owner: "lets do a section for the MNF final sweat"). `build/final_sweat.py`, called by `live.py` on every pass while every game still to play kicks off in the week's last slot, adds `final_sweat` to `week16.json`; `docs/w16.js` (`qlFinal`) draws it. It has:
  - **Money:** what the week can still pay from here (average, typical, the run 9 in 10 beat, the chance of $1,000+ and $3,000+, the best run) and how many Underdog teams get through.
  - **What each team needs:** each team still in doubt, against each rival who can still decide it, in exact best-ball arithmetic on the points now ("Gibbs over 31.4", "Jameson Williams under 10.2"). A player still to play adds only what he scores over the player he would replace, his floor; a player on both lineups cancels. The other players still to play sit at their projections, so a line can move a few tenths with them. Three rivals per team are shown, the rest fold, and teams under 1% fold into "Long shots". A rival you pass whenever a stricter line on the same players holds is left out.
  - **Root for, in dollars:** expected winnings by where each player's final points land (six bands of the simulated range, Underdog points with DraftKings' beside them), the biggest swing first.
- These come from a second, count-only run of `sweat.py` with 60,000 simulations (`final_sweat.FS_N`; about 20 s). The page's own chances still come from the 6,000-run pass with each player's effect. `sweat.KEEP` now also keeps each player's DraftKings points (`D_dk`). `late_weeks.write()` holds the privacy checks, so `live.py` can write the page again with the section added. `tests/test_final_sweat.py` checks the lines against the best-ball totals.

## 2026-12-27 (afternoon): every final's payout table

- **The owner copied the Prizes tab of every Underdog final they are in** (Hound Dog 2, Pointer, Doberman, Frenchie 5, Frenchie 3, Frenchie 3 but Superflex, UDFA, UDFA 3, Basset Hound 2, Little Dalmatian 3 and 4) into `data/external/ud_payouts/` (private). Each adds up to exactly the finalists' pool worked out before from the prize pool and the payments, and the places below each final match what knocked-out teams were paid. UDFA, UDFA 3 and Basset Hound 2 share Frenchie 5's table, Superflex shares Frenchie 3's, and LD3 and LD4 are the 2025 LD2 table that LD2 and LD3 already used. So every finals seat on the page is now the team's own expected prize from the real table: Pointer U107 $1,043 (1.24x the average seat), Frenchie 5 U100 1.33x, LD3 U250 1.22x, Hound Dog 2 0.67-0.97x, Basset Hound 2 U372 0.68x, Doberman U359 0.75x, Frenchie 3 U088 0.41x. Underdog EV at 18:00 UTC: $1,003 (was $1,038).
- **Frenchie 3 but Superflex's rounds were 11% too big in the research file** (1,040 in week 16 and a 520-seat final; really 936 and 468): bbmdb's rostered count was divided by 18 players, and Superflex rosters have 20. Nothing on the page used those sizes.
- **King of the Desert is worked out, no longer marked ~.** Its 1st prize, a "$3M King of the Desert Round 1 Ticket", shows no dollar value (King of the Desert is DraftKings' PGA live final in Scottsdale; the owner doesn't know the ticket's value). The week-16 pool, $29,110, is the ticket + $6,140 to 2nd-22nd + 198 week-16 losers x their cash; $15 is the only whole-dollar cash that makes the ticket a round number, $20,000 ($3M / 150 seats). Was a $30 guess and a $17,030 ticket. P262-01's seat $630 -> $728 and $15 if it loses. DraftKings EV at 18:00 UTC: $1,032 (was $993; Drake London and Bijan Robinson out since this morning also moved it).
- **`build/ladder.py`: a table's expected prize by band** (one binomial CDF per band instead of one pmf per place; exact, `tests/test_ladder.py` checks it against the per-place sum). The per-place sum over 992 places for 400 field teams x 4,000 simulations made a run take most of an hour. The run still took 86 minutes with about 1 GB of the laptop's memory free; it took 5 minutes earlier in the day. `finals_value_w17.json` is now written whole and then renamed, so `live.py` never reads half a file (one of its passes failed at 15:22 UTC when a run read `week16.json` while it was being written).
- `tests/test_finals.py` also checks every whole Underdog table against its finalists' pool and the week-16 payment against the table's minimum.

## 2026-12-27: finals seats from the real payout tables

- **Expected winnings used each final's average seat and never its payout table** (owner: "if you dont know the top prizes how are you calculating EV?", "go find the contest prizes for each one"). The public web has none of them (searches only; nothing fetched from DraftKings; Underdog's help center and udtracker refuse automated reads). The owner pasted the six DraftKings finals from the DK app; they are in `data/external/dk_payouts/` (private, README there) with what the owner's entry history shows about each round.
  - **Every table adds up exactly** against the week-16 tickets, which gives each contest's cash to a week-16 loser: Chain-Mover $50 (16-seat final, $2,300 a seat on average), Training Camp $50 (136 seats, $4,822.94), Tuddy VII $35 (14, $1,302.86), Pocket Cup $5 (41 seats, $220.85; its 1st-5th each win a $1,000 Pocket Cup Final ticket, the only value that leaves whole-dollar loser cash), $300K Play-Action $180 a group (275 seats, $580.91; most likely $30 to 2nd and $15 to 3rd-12th). King of the Desert's 1st prize is a Round 1 ticket with no dollar value shown: worked out at ~$17,030 with the loser cash guessed at $30, marked ~ on the page until the owner finds either number.
  - **The site's DraftKings seats were the week-16 ticket times the group size**, which also counts the cash the 11 losers get: $2,850 for a Chain-Mover win against a real $2,300 average seat, $5,373 for Training Camp against $4,823. And the losers' cash was left out of EV. Both are fixed: EV = chance x seat + (1 - chance) x loser cash (`lose` on each DK team; `tests/test_finals.py`).
- **A seat is now worth what it is to that team, not to an average finalist,** wherever the whole payout table is known (the six DK finals, Underdog's Little Dalmatian 2 and 3). New `build/finals_value.py` (the week-17 preview from earlier today, now a build step, run by hand) simulates week 17 against the likely final field and prices each team's places with the table, divided by what an average finalist gets from the same model. Finals pay mostly at the top, so it matters: P476-07 (Chain-Mover) $2,884 a seat (1.25x average), P053-01 (Training Camp) $2,596 (0.54x), Play-Action P399-07 1.19x, P433-04 0.68x, P430-02 0.57x, King of the Desert 0.60x, Pocket Cup 1.03x; Underdog LD2 teams 0.47-0.77x, LD3's U250 1.13x.
- **Effect at 13:19 UTC (same inputs):** DraftKings EV $1,046 -> $993 (Training Camp -$107, King of the Desert -$35, Chain-Mover +$47, Tuddy's sure $35), Underdog $1,112 -> $1,038 (the LD2 teams). The recorded EV history steps at this change. Underdog's other nine finals still use their average seat: no payout table is public; the owner is reading them from the app.

## 2026-12-27: player effects worked out exactly

- **Each player's effect on your chances (Who to root for, the biggest swings, each team's sweat) was a regression slope, and it was wrong in two ways** (owner: "how is raridon -.02 when I have him and none of my opponents do", "explain mathematically why it was -.0002 when that's impossible").
  - The slope compares the simulations where a player happened to score more with the rest; it never asks what changes when he does. Eli Raridon is on one DraftKings team (P133-07, its 4th tight end), which won its group in 4 of 6,000 simulations. His coefficient is the sum of his (residual) draws in those 4 simulations, -1.28 + 1.25 - 0.78 + 0.06 = -0.75, over their sum of squares in all 6,000 (4,888): -0.00015, with a standard error of 0.00037. Raised 1 SD in all 6,000, he changes no result: his effect is 0. Before the first fix below, each pod also took every player of the week, so a player on none of its rosters got noise from it: Raridon's -0.02 was mostly the 16 Underdog pods he isn't in.
  - Across all 1,203 player-pod and player-group effects of a pass, 221 (18%) had a sign that is impossible (a player only on your card below 0, or only on opponents' above 0), and the big effects came out a quarter to a third too small: in best ball a player's extra points count most once he is in the lineup, which the slope at the draws misses. Mahomes +0.40 (really +0.52), Warren +0.43 (+0.54), Sean Tucker -0.32 (-0.42), Tetairoa McMillan -0.32 (-0.43), Ted Hurst +0.25 (+0.38), Brock Bowers -0.01 (+0.10).
  - **Now:** every simulation is run again with only that player's score 1 SD higher (a questionable player: playing against sitting), everyone else's draw unchanged, and the effect is the mean change. Exact on the draws, so the sign can't be wrong (`tests/test_effects.py` checks it on made-up pods, and that the counting shortcut against a whole field equals re-ranking it). The chances and expected winnings are the same as before to the last digit (no new random numbers); a pass takes about 1 3/4 minutes.
  - Earlier the same night (reverted by this): the regression on each pod's own players only, then estimates across the impossible sign set to 0. That hid the symptom without fixing the method.

## 2026-12-26 (night): Week 16 recorded over time

- **The chances and expected winnings are kept pass by pass** (owner: "lets start recording the EV and prob fluctuations so they can be plotted later"): `docs/data/week16_history.json` (`build/live_history.py`). Each point: when, the games final and on (with the score and clock), Underdog teams expected to go on, DraftKings group wins expected, expected winnings for each site, and every team's chance and expected winnings. The live refresh adds a point with each page it publishes and commits the two together. `--backfill` rebuilt the week from the 70 commits of `week16.json` (Dec 23 to halftime of CIN at IND, 67 points); the 55 points from before the page showed expected winnings got them from each team's seat value now (fixed until DraftKings settles a team; the kickoff point matches the page's "at kickoff" figures to the cent) and are marked `ev_from`. Gaps: the laptop asleep Dec 26 02:09-12:05 UTC, and the updater down 22:13-23:02 UTC when the session it ran in ended.
- The live updater now runs as its own hidden process (output in `data/live/updater.log`), so it survives the session that started it.

## 2026-12-26 (evening): a player who changed teams

- **Daniel Jones was in the wrong game** (owner: "daniel jones in on atlanta"). A player's team came from the last week nflverse had him (Jones: Indianapolis, week 11), so his Atlanta line was played out in CIN at IND: shrinking with that game's clock, and gone from the sweat once it was final, until Sunday. The owner's status file now also takes `team ATL` (`16,Daniel Jones,team ATL,...`): the player's team is set before anything else, until ESPN lists him in a box score this week. Each pass also prints `TEAM CHECK` for any player whose props line is in another game than his team's (week 16: Craig Reynolds and Jaleel McLaughlin too, on no roster in the pods or groups). The live updater loads `sweat.py` once: restart it after a code change.

## 2026-12-26: two top lines on Week 16

- **Numbers line** (owner: "UD adv DK adv total adv, UD EV DK EV and total EV"): six boxes at the top of the week's tab: Underdog teams expected to go on, DraftKings group wins expected, the two added, and expected winnings for each site and both, each with its number at kickoff. Results replace the expectations once they are counted. Three to a row on a phone.
- **Who to root for, rest of the week** (owner): the five biggest root-fors and root-againsts among the games not yet final, with team and kickoff (or "on now"); the full list stays under Who to root for.
- **DraftKings' yardage bonuses during a game** (owner: "sure"). The scoring and the before-kickoff projections already matched FF Starters (+3 at 300 passing / 100 rushing / 100 receiving yards; projection = 3 x the chance from the yardage line). During a game, the rest of a player's line used to be his projection times the share of the game left, so a receiver at 95 yards got no credit for the likely +3. Now each bonus he has not reached is drawn from his yards so far plus the rest of his yardage line (spread x the square root of the share left), with his own draw so it comes with his big games; the pregame bonus share comes out of the rest. A receiver projected 70 yards, at 95 with a quarter left: about a 70% chance, +1.9 DraftKings points expected over the old way. `props_proj` keeps each yardage line and its spread (`yd`, `bonus`), the live refresh freezes them at kickoff and passes ESPN's yards (`live['yds']`), `sweat.live_dk_bonus` does the draw. A test in `tests/test_live.py`.

## 2026-12-25 (night): expected winnings on Week 16

- **Week 16 shows expected winnings from here** (owner: "yes do that"), updated with every live pass: the total beside the expected teams and group wins (and as a tile in the details), each team's "worth $X ($Y at kickoff) · seat $Z" in the quick look, and a third order, **Most money first**. Worth = the chance times what reaching the final is worth on average, beyond what the team was already paid.
  - Underdog: the tournament's finals prize pool per seat (the payout table in `data/external/ud_payouts/`) minus the Qual and QF payments. The Frenchie 3 but Superflex borrows The Frenchie 3's pool (its own is not known).
  - DraftKings (marked ~): no finals payout table is on file, so a seat is the week-16 ticket times the group size; a settled group win counts its real ticket.
  - At 9 PM Christmas night: $2,873 from here, against $1,722 at kickoff. U359 (The Doberman, a $1,850 seat) and P476-07 ($60K Chain-Mover, ~$2,850) carry the most.
- On a phone the worth gets its own line under what the team is playing for.

## 2026-12-25: the live refresh past the second game

- **The Week 16 tab stopped updating at 4:10 PM ET Christmas Day, after GB at CHI ended.** The smoke test's mid-week check took the live file, marked its first game final and its second on now, but left the second game's real "final" in place. With two games final it saw "2 of 16 games final" and no game on, so every pass was held back. It now puts every later game back to unplayed before making up the mid-week state. The page itself was fine.
- **The refresh also keeps the laptop awake when the next kickoff is under an hour away or already past.** ESPN still listed BUF at DEN as not started 8 minutes after its scheduled kickoff, so the laptop was allowed to sleep just as the game began; short gaps between games (BUF at DEN to LA at SEA) are covered too.
- Two copies of the refresh had been running since 3:27 PM (a background start that looked like it had exited), so the site was published every 5 minutes. Stopped; one copy runs.

## 2026-12-24 (late): the live refresh keeps going

- **The gameday refresh (`build/live.py --every`) keeps the laptop awake while a game is on.** On battery Windows sleeps after 3 minutes idle, which paused the refresh, so the Week 16 tab stopped updating during HOU at PHI. Between games it lets the laptop sleep and times its next pass by the clock, so it runs as soon as the laptop wakes. `--let-sleep` turns the keep-awake off.
- **The smoke test takes about 40 seconds (was about 4.5 minutes).** Opening every DraftKings pod through a tab switch walked the test's whole stub DOM each time; it now opens the first pod that way and draws the rest in place. Each live publish runs it, so the site is now about 1 minute behind a pass instead of 5.
- Zach Charbonnet out (owner's note).

## 2026-12-24 (night): Sweat, 2026 season and History

- **Three parts instead of 16 tabs in a row.** Buttons at the top pick **Sweat** (Week 17 once it exists, Week 16, Week 15), **2026 season** (At a glance, Teams, Why we advanced, Vs the field, Expected vs actual, Season story, Exposures, My teams & pods, Underdog) or **History** (At a glance, Seasons in detail, Hall of fame, Playoff best ball); each has its own row of tabs. Method is beside Theme. The Sweat button says how many teams are alive and gets a red dot while games are on.
- **The page opens on the week being sweated** (Week 16 now; Week 17 once it exists) from before kickoff until a week after the last game, and leaves the address bare so a bookmark keeps doing that. Old links (`#fame`, `#teams/P053-01` ...) still work and switch the part.
- **History at a glance (new):** finished seasons +$517 (2023-25; with 2026 so far −$4,009), the best season, 7 finals, the biggest prize, the January playoff contests; one row per season with each site's teams drafted, how many reached week 15, week 16 and the final against equal odds, and its net; your best finishes.
- **2026 at a glance (new, top of 2026 season):** teams drafted, reached week 15, alive now, net so far, and the same row for 2026 (the final's expected count until week 16 is played, then who reached it).
- On a phone the title row scrolls away and only the part buttons and tabs stay; the open tab stays in view in its row; Week 16 starts with your teams. Jump links land below the header. The old round-1 tiles no longer repeat "Alive in week 16", and they say where 135 / 137 and 124 / 127 come from.
- **2026 at a glance has its own address, `#2026`**, so a link to it opens it; old `#overview` links open the week being sweated. Links that jump to another tab (Week 15 from 2026 at a glance, Playoff best ball from Seasons in detail, a pod from Week 15, a team code) can be undone with Back. A tab clicked while the page is still loading is drawn once the data is in (it used to stay blank), and the header shows the right part while loading. `#w17` before Week 17 exists opens Week 16. "Back to the quick look" lands below the header. A minus sign no longer wraps away from its amount. The close-calls chart has a short axis label on a phone.
- Checked by four agents (browser, readability, every number against the data, code review) before publishing; the smoke test checks the parts, the landing rule, the addresses and the History numbers.

## 2026-12-24 (evening): a faster rebuild and a safer publish

- `py build/run_all.py` skips every step whose code, inputs and settings haven't changed (`build/stepcache.py` records what each step read and wrote). A run with nothing new takes about a minute instead of 19. It copies your downloads on every run and ends with a summary: what changed on each page, which inputs are old, and what to download next.
- `--week` runs only what weeks 16-17 need, `--force` runs everything, and `--only STEP` picks steps.
- `py build/publish.py "message"` drops files whose only change is a build time, runs the smoke test and a privacy scan (user names, ids, emails, sheet addresses, banking words), commits `docs/`, pushes and waits for the site to rebuild. `--dry-run` only checks.
- `dk_history.py` can run alone (`enrich_dk` writes `dk_pods_enriched_base`); unused code removed; the outputs are unchanged.

## 2026-12-24 (later): easier to use, on a phone too

- **Phones:** no page-wide sideways scroll on any tab, a smaller header, tiles two across, and the first column of every table stays put while you scroll sideways. The address bar sliding in and out no longer redraws the tab.
- **Seasons:** one money table at the top for every season on both sites (fees, winnings, net, return, what is still in play), and links to each section; the 2025 DraftKings roster tables are folded.
- **Links:** team codes open their team page; the Overview starts with "start here" links (Week 16 marked live); Seasons, Playoffs and Season story have section links; each tab remembers where you were scrolled and the browser's Back returns there; a Top button after a long scroll.
- The smoke test now also checks that the stylesheet's blocks are all closed (a merge had left one open, which hid the section links' styling).

## 2026-12-24: Week 16 quick look and the gameday refresh

- **Quick look at the top of the Week 16 / Week 17 tab:** one status line (when the numbers were built, how old the props are, games final, the next kickoff), every team still alive in one list (points so far and projection, its place and the gap to the line, its chance now against before kickoff, what it is playing for, players out or questionable; tap one for its pod or group), and who to root for in the games on now and next, with the teams each player helps or hurts. The page opens on the week being played.
- **Gameday refresh:** `py build/live.py --every 10 --push` (main checkout, master) reads ESPN's live box scores every 10 minutes, re-simulates what is left (final games fixed, games in progress = points so far plus the projection for the share left) and pushes `docs/data/week16.json` alone after the smoke test. Its scores, clock and finals go into the quick look; players in a game on now show their points so far. Rehearsed on week 15's box scores (4 games final, 1 at halftime) on a laptop and a phone width. ESPN only; nothing about you is sent, and DraftKings is never contacted.
- Re-simulated before kickoff on the 08:34 UTC props (Davante Adams still out by your note; Andy Dalton and Saquon Barkley questionable).

## 2026-12-23 (later still): Hall of fame by money won

- The Hall of fame lists every final by what the team won, most first: DraftKings the final's prize (its earlier rounds pay in tickets), Underdog everything the team was paid in the tournament. Ties go to the bigger final prize, then the newer season.

## 2026-12-23 (later): results from your Underdog payments

- Each Underdog prize names its tournament and round, and Underdog pays every team that gets out of a round (its prizes are cumulative: each round pays the next round's minimum cash). So the transactions count how many of your teams got out of each round, tournament by tournament. `ud_seasons.py` now reads them.
- **2024 finals on the Hall of fame:** The Poodle paid $66 in week 16 (a final seat; the other $6 was a bonus for a week-16 loser) and The Dachshund $76. Neither final paid more: both finished in the minimum cash they already had ($80 and $100 in all). The file names the tournament, not the team, so each card lists every team that could be the one: U24-025 or U24-006 (even), U24-115 (77%) or U24-117.
- **2024 on the Seasons tab:** 17+ teams reached week 15 (16 paid where expected 9.9, plus a Dachshund team), 4 week 16, 2 the final; 44 teams were in tournaments that paid nothing all season, so they stay estimates. Each 2024 team's result is now its chance given its tournament's count ("payments"), and the tournament table shows the counts.
- **2025 checked:** the counts equal your tracker in every tournament but The Puppy, where Underdog paid one team for weeks 1-14 and the tracker has two (U25-070, U25-071). The Schnauzer 2's $3 in week 16 is a loser's bonus, so the tracker's 2 finalists stand. Two paid 2025 teams are not in your exports (Rookies and Sophomores; The First Quarter, which reached week 16).
- The 2025 Underdog finalists' cards add what they were paid on the way: the Little Board team $80 in all, Flock Community Contest 9 $2,500.

## 2026-12-23 (late): your player news overrides the books

- `data/external/player_status.csv` (private): a player you say is out scores 0 in every simulation, a questionable one plays in half, even while the sportsbook props still list him. The Week 16 tab lists them. First use: Davante Adams out for week 16 (the props from 20:27 UTC still had him at 10.2 DraftKings points). P053-01's chance to win its Training Camp group falls from 4.4% to 2.8%; several Underdog teams gain (their opponents had him), 4.4 to 4.5 expected to reach week 17.

## 2026-12-23 (night): Underdog money from your transactions file

- **Underdog money on the Seasons tab** (`build/ud_money.py` → `docs/data/ud_money.json`): every entry and prize since May 2024 from the transactions file you downloaded. Best ball by season (season-long and playoff contests apart), every tournament that paid you and the round that paid, and Underdog's other games (pick'em, weekly contests, card packs, promotions) by year. Deposits, withdrawals and your balance are not published.
- **Results:** season-long best ball 2024 −$660, 2025 +$1,642 (the $2,450 Flock Community Contest 9 final), 2026 −$1,436 so far with 16 teams alive; playoff best ball −$472, −$332 and −$144 so far; pick'em −$344; weekly contests −$123; promotions +$752. All in: −$1,115.
- **Hall of fame:** the two 2025 Underdog finalists now show their prizes ($2,450 and $20), and "Won in finals" counts them.
- The transactions confirm the 2025 tracker's 48 teams into week 15 and 7 into week 16, and 2026's 16 teams in week 16.

## 2026-12-23 (evening): your real week-16 groups, DraftKings results after the week, Week 17

- **Your 8 DraftKings week-16 groups** (the standings exports you downloaded) are on the Week 16 tab: every opponent's roster, anonymous, with the simulation's projection and chance to win the group. Against them your lineups are expected to win 0.48 groups (the stand-in field had said 0.71; equal odds 0.70): most of your opponents project higher.
- **Questionable players:** a player the books have pulled props for, who hasn't been ruled out and played recently, plays in half the simulations instead of being counted out (Carnell Tate, Bucky Irving this week); his effect in the sweat table is him playing against him sitting.
- **Results after the week:** `dk_history.py` ties each round-3 (week 16) and final row of a fresh entry history to its lineup (by its standings export, by being your only lineup in that tournament, or by its points to the cent). The Week 16 tab then shows place, points, cash and final seat beside the chance before kickoff (`sweat_w16_pre.json`), and the lineups keep showing after Monday night (they had dropped off).
- **Week 17 tab** (hidden until week 17 is known): the finals, with each lineup's chance to win and expected place; a final's standings export puts it against the real field. `build/week16.py` is now `build/late_weeks.py` and builds both weeks.
- Team pages show each lineup's week-16 entry and contest ids (and the final's, later). The Seasons tab's "Still alive" card keeps the lineups listed while a round is being played.

## 2026-12-23: Week 16 tab

- **New tab "Week 16"** (`build/week16.py` → `docs/data/week16.json`, `docs/w16.js`): your 16 Underdog teams in their real week-16 pods (bbmdb) and your 8 DraftKings lineups still alive, each with its chance to reach week 17; who you're sweating in the games left (props projections, 6,000 simulations, each player's effect on your expected advances and group wins). Click a pod for every team's players and projections, or a DraftKings lineup for its roster.
- **DraftKings groups:** `build/dk_groups.py` reads a group's standings export (or, once the format is known, a pasted group); until then each lineup is measured against a stand-in field in a group of 12.
- **bbmdb's later rounds no longer touch the week-15 data.** `ud_bbmdb.py` writes `ud_real_s{stage}.json` and keeps `ud_real.json` as the week-15 view; `fetch_bbmdb.py` keeps the field tables per stage. The first week-16 fetch had overwritten the week-15 field tables (`bbmdb_players.json`, which sets each Underdog tournament's advancing spots); they were rebuilt from the outputs built with them, and a rebuild reproduces the published `site.json` exactly.
- `sweat.py` runs for the week bbmdb serves (`sweat_w16.json`); week 15's `sweat.json` and the Week 15 tab are unchanged.
- Once week 16 is final, `week16.py` saves bbmdb's final read (`ud_week16_final.json`), so `ud_freeze.py` records who reached week 17.

## 2026-12-23: Underdog playoff teams from Underdog's published results

- **Your Underdog teams found by username** in Underdog's public pick-by-pick files (owner's OK: "yeah go search for them"). `fetch_ud_public.py user:{key}` streams all four rounds of each published playoff contest (2024-25: Way Too Early Wild Card, Mitten, Big Mitten, Bigger Mitten, Gauntlet; 2025-26: Mitten, Gauntlet) and Best Ball Mania V / VI; the username is compared on this computer only and is not written anywhere.
- **Found:** 6 Mitten teams that no export had (4 in January 2025, 2 in January 2026); one each year reached round 2. None in the Gauntlet or the Big / Bigger Mitten. The search also finds exactly the Way Too Early Wild Card and Best Ball Mania V teams of the exports (and no Best Ball Mania VI team), so the season-long tabs don't change.
- **Playoffs tab, Underdog:** a table per contest, round by round, against equal odds; every team's place in each round, by how much it made or missed round 2, and its chance from its points against the contest's real groups; click a team for its roster with each player's points by round (Underdog half PPR from nflverse, equal to Underdog's own number for all 78 counted player-rounds). Fees and prizes aren't in Underdog's files, so the Mitten teams show no fee.

## 2026-12-23: Playoffs tab

- **New tab "Playoffs"** (Every season group), from `build/playoffs.py` → `docs/data/playoffs.json` and `docs/playoffs.js`.
  - DraftKings: every playoff lineup since January 2024 from the entry history. Shown per January (lineups, fees, cash, net, groups won against equal odds, the Super Bowl final), per format and round, per tournament, and every lineup that won its first group with its later rounds.
  - The 12 January 2026 rosters in the Dec 10, 2025 exposure export: scored with DraftKings' playoff lineup (QB, RB, 2 WR, TE, FLEX), all 12 matched to the cent. Each roster opens with its players' points by round and how far their NFL teams went, followed by a players table.
  - Underdog: the 25 teams of 2024-25 with their chance and Underdog's published results.
  - A box at the top says what is on file for the coming January.
- **Fix: January 2024's playoff money.** Its round-2 and round-3 contests put "Round 2" in the name, not "(Round 2)" at the end, so they were read as new entries and $170.37 of ticket entries counted as fees. January 2024 is −$133.00, not −$303.37. Playoff best ball since 2024 is −$765.76, not −$936.13, and everything on DraftKings since 2021 is −$3,072.21, not −$3,242.58. Season-long numbers are unchanged.
- `run_all.py --copy-downloads` now also copies exposure exports that contain playoff drafts, whatever their year.

## 2026-12-22 (evening): readability, week 15 final everywhere, Underdog results kept

- **Tabs:** all 13 show at once, in three groups: 2026 (Overview, Week 15 next to it, then the rest), Every season
  (Seasons 2024-26, Hall of fame) and About (Method). The last two were cut off at laptop width. Phones still scroll
  the row.
- **Week 15 is final on every tab:** the Overview's week-15 tile is now "Alive in week 16" (DraftKings 8 of 137,
  Underdog 16 of 127) and its finding gives the real result next to the projection (5 group wins and 18 2nd places
  against 10.2 and 21.5 projected). The Underdog tab says "played week 15" / "reached week 16" instead of "alive" /
  "right now", its filter reads "Went on to week 16 / Out in week 15", and bbmdb's table no longer calls the week
  provisional. The Week 15 tab's Underdog note gives the result.
- **Wide tables no longer clipped:** the Underdog tab's four half-width cards are full width (the estimate chart and
  its tournament table side by side), and a pod's standings get 3/5 of the card beside the race chart.
- **Shorter captions:** the longest ones (DraftKings 2025 rosters, Underdog players, Underdog round 1 pods) keep one
  sentence and fold the method under "How this was worked out".
- **Underdog results kept for later seasons:** new `build/ud_freeze.py` (in `run_all.py` after `week15`) saves each
  team's real result to the private `data/external/ud_results/2026.csv`, because bbmdb and the Milly Metrics book
  hold only the current season. 2026: 372 teams, round 1 known for 365 (127 reached week 15), 16 reached week 16.

## 2026-12-22 (later still): U25-070 added

- **U25-070 (The Puppy, 1719.1 pts, 93% chance) now counts as reaching week 15**, on the owner's word ("I would
  add it"): its mark was not updated either. Nothing proves it: Underdog publishes no results for The Puppy, the
  sheet's other fields (Regular Season Place, Net Profit, Notes) are blank on every Underdog roster, and "Best Ball
  Finals.xlsx" in Downloads is week-17 projections only. The note in `mark_fixes.csv` says it rests on the points.
- Underdog 2025: 48 reached week 15 (expected 43.1), 7 week 16, 2 the final. Advancers averaged a 72% chance,
  the rest 5%. No unmarked team is left above 65%.

## 2026-12-22 (later): one Underdog mark corrected

- **The owner confirmed the suspect mark** ("I think I just didn't update them, I think you are right"): in The
  Schnauzer 2, U25-097 (1715.1 pts, 91% chance) reached week 15, not U25-098 (1375.6 pts, ~0%). The sheet is left as
  it is; corrections go in `data/external/ud_sheet_2025/mark_fixes.csv` (private: draft ids), which `ud_seasons.py`
  and `dk_2025.py` apply on top of the sheet's marks (`read_marks`). The page lists the corrected teams in its notes
  and marks them "corrected by you" in the every-team table.
- Underdog 2025 still 47 / 7 / 2. Teams that advanced averaged a 72% chance, the rest 5.5%; the 0-10% band now has
  1 advancer (1.08 expected).

## 2026-12-22 (late night): the owner's marks, Underdog 2025 real results

- **The owner's second tracker sheet** (the copy with the marks) replaces the first as `data/external/ud_sheet_2025/`
  (the first is kept in `first_link/`). `sheet_2025.py` now also writes `rosters.csv`: every roster block with the
  owner's "Adv. to W15 / W16 / W17" marks. 593 rosters: DraftKings 377 (marked 88 / 7 / 3), Underdog 216 (47 / 7 / 2).
- **DraftKings:** the marks agree with the entry history on all 377 teams, weeks 15-17. They settle the one tie the
  history couldn't: D25-103 advanced, not D25-242 (both 157.7 in week 15, $1.5M Play-Action). No "maybe" left.
- **Underdog 2025 has real results** (`ud_seasons.py`): all 216 rosters found in the exports by draft id, every one
  with the same players. 47 reached week 15 (expected 43.1, equal odds 40.3), 7 week 16, 2 the week-17 final. The
  chances hold up (teams that advanced averaged 70%, the rest 6%): new card "2025: the chance against what happened".
  Every team shows how far it went and its points in weeks 15-17 (scored from the stats; places not known); the
  tournament table has "Reached week 15"; the why tables add "Yours advanced" and "Your rate" for players and builds.
- **Hall of fame:** the 2 Underdog finalists (U25-035, The Little Board; U25-194, Flock Community Contest 9), with
  their rosters and weekly points; place and prize not known (Underdog does not publish them).
- One mark to check with the owner: U25-098 (The Schnauzer 2, 1375.6 pts, ~0% chance) is marked as advancing while
  U25-097 (1715.1 pts, 91%) is not. (Corrected later the same day: see above.)

## 2026-12-22 (night): every 2025 DraftKings team matched

- **DraftKings 2025 rosters now come from DraftKings' own exposure exports** (`dk_exposure*.csv` in Downloads,
  copied to `data/raw/dk_exposure_past/` by `run_all.py --copy-downloads`, newest file per draft). The tracker sheet
  is the fallback. All 377 rosters (20 picks each) match the entry history in all 14 weeks; the sheet had given
  164. 88 reached week 15 (23.3%), as in the history; winnings $8,060 and fees $4,378 add up to the history's.
  4 drafts appear only in older exports: DraftKings dropped them (the sheet's one unmatched roster was one).
- **The tracker sheet has no advancers marked.** Its Roster Finder has an "Advance Status" filter, but it reads each
  roster's "Adv. to W15/16/17" Yes/No cells, and all 303 are blank (a fresh download says the same).
- **Weeks 15-17: one history row per roster.** Rosters with the same tournament and week score now share the rows
  that have it: three $15M Millionaire rosters with 138.6 and three such rows all advanced (7th-9th, which was which
  is unknown); D25-103 and D25-242 ($1.5M Play-Action) both scored 157.7 and one row has it, so each counts 0.5 and
  the page says "maybe". Before, the pair counted twice (89).

## 2026-12-22 (late evening): the owner's 2025 tracker sheet, and why teams advanced

- **The owner's 2025 Best Ball Exposures Tracker** (a shared Google Sheet; Michael Dubner's template) is read by
  `build/sheet_2025.py`. The sheet's address lives in `data/external/ud_sheet_2025/source.txt` (private), never in
  the repo. The sheet holds no results: its place / advanced / profit columns are empty, and its 81 Underdog teams
  were all in the exports already. Two things in it were new:
  - **Every 2025 tournament's advancing spots** (`structures.csv`). Underdog 2025 now uses them; 2024 uses the same
    tournament's 2025 spots. Several had been wrong: Flock Community Contests advance 1 of 12 (were assumed 2),
    The Little Board 3 (was 2, from 2026), The Pomeranian and The Hound Dog 2 (were 4), The Mini Golden 1 (was 4).
    Assumed spots: 103 teams → 2. Underdog expected to reach week 15: 2024 13.1 (equal odds 24.2), 2025 43.1 (40.3).
  - **222 DraftKings 2025 rosters** (`dk_rosters.csv`; 165 complete, the rest were still drafting when the sheet was
    last filled in, Jul 24, 2025).
- **DraftKings 2025 with real results** (`build/dk_2025.py`, `docs/data/dk_2025.json`, Seasons tab under the
  DraftKings tables). Each complete roster is scored with DraftKings' rules and found in the entry history by its
  points to the cent in all 14 weeks, then week 15/16/17. 164 of 165 match (one roster scores like none of the
  owner's lineups). One stat correction found from the rosters themselves: Caleb Williams week 6, DraftKings 0.5
  lower than nflverse (5 rosters miss by exactly that; none of the matched ones holds him). 44 of the 164 reached
  week 15 (26.8%; all 377 2025 entries: 23.3%). The tab shows every team (weekly place, top-2 weeks, how far it went),
  the players on them with their real advance rate, and the builds.
- **Why, for Underdog 2024-25: the whole field** (`fetch_ud_public.py` `:players` keys, `ud_seasons.py` `why`).
  Every pick of all 672,672 Best Ball Mania teams per season (and all Way Too Early Wild Card teams) reduced to each
  player's share of teams, ADP, points counted and how often teams holding him advanced; and the same by build
  (early RBs/WRs, QB and TE counts, round of the first QB/TE). Aggregates only. On the tab, per season: the field's
  advance rate of the players you drafted (2024 15.9% vs 16.7% for the average pick; 2025 16.7%, exactly average),
  by band of rounds, every player with your exposure against the field's, and your builds against the field's.

- **Underdog 2024 and 2025 on the Seasons tab** (`build/fetch_ud_public.py`, `build/ud_seasons.py`,
  `docs/data/ud_seasons.json`). Underdog has no results download, so the seasons are rebuilt from the owner's old
  exposure exports: 151 teams in 2024, 216 in 2025, plus 25 playoff best-ball teams.
  - **Scoring:** every roster is scored week by week from that season's nflverse stats.
  - **Chance to reach week 15:** each team's points are measured against that season's real Best Ball Mania pods.
    Underdog publishes them at underdognetwork.com/football/best-ball-research; there are 56,056 pods each season.
  - **Expected to reach week 15:** 14.9 in 2024 (equal odds 26.2) and 42.4 in 2025 (equal odds 41.0). These are
    estimates.
  - **Exact results:** where Underdog's own files hold one of the owner's teams, the result is exact. That's 2 Best
    Ball Mania V teams (out) and 7 Way Too Early Wild Card teams. 2 of the 7 advanced and went out in round 2.
  - **Checks:** our weeks 1-14 points equal Underdog's to the cent for 480 of 480 public BBM V teams. For BBM VI it's
    94%, and all are within half a point. All 9 of the owner's teams in the files match.
- **Advancing spots per tournament:** Best Ball Mania advanced 2 of 12 (counted in the round-2 files). For the
  others, the 2026 tournament of the same name is used; 103 teams in tournaments with no known spots are counted as
  2 of 12, marked *.
- `run_all.py --copy-downloads` also copies the Underdog exposure exports (`data/raw/ud_exposure_all/`). It no longer
  re-copies a Milly book that is already saved under a dated name.

- **Seasons 2024-26 tab** (`build/seasons.py`, `docs/seasons.js`, `docs/data/seasons.json`): every NFL best-ball season in
  DraftKings' entry history, side by side. For each season:
  - teams drafted and how many reached week 15: 2024 216 → 22 (10.2%), 2025 377 → 88 (23.3%), 2026 483 → 137 (28.4%),
    against 2 in 12 at equal odds;
  - fees, cash and net;
  - round 2, round 3 and the final (group wins, tickets, average place and points);
  - the average weekly place in the pod, week by week;
  - every tournament;
  - the January playoff best-ball contests, kept separate.
- **Hall of fame tab**: every lineup that reached a week-17 final, with its winnings. Three so far, all 2025:
  - $15M Millionaire 2 of 2: 156th of 1,021, $5,000;
  - $15M Millionaire 1 of 2: 958th of 1,021, $1,000;
  - $25K Tuddy XIII: 10th of 14, $400.

  Each card shows the path (round 1 week by week, the round-2 and round-3 group wins, the final), weekly points and the
  20-man roster, with the counted players in bold. The rosters come from the finals' standings exports
  (`data/raw/dk_standings/`, private) and are scored from nflverse. Every week-17 score and every round-1 week matches
  DraftKings to the cent. The 2026 teams still alive are listed with links to their team pages.
- `run_all.py` downloads nflverse's 2024 and 2025 weekly stats once, and `--copy-downloads` also copies
  `contest-standings-*.csv` exports.
- **Fixed: one $20M Millionaire lineup (P464-10) was unlabelled.** `dk_history.py` now labels a lineup by elimination
  when one tournament's week-1 rows outnumber its labelled lineups by exactly the unlabelled count. The Millionaire now
  has 150 lineups, as the history's 150 week-1 entries at $25 say (was 149).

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
