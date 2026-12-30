/* Weeks 16 and 17 (tabs "Week 16" and "Week 17"): round 3 and the final. Reads data/week16.json and
   data/week17.json (build/late_weeks.py: bbmdb's Underdog pods of the week, your DraftKings lineups playing it with
   their real groups where given, the sweat simulation, and the results from DraftKings' entry history once the week
   is over). The Week 17 button shows once week17.json exists. Loaded after app.js, seasons.js (cardOf, usd,
   ordinal) and w15_results.js (tilesOf). Opponents are anonymous; no ids. */
'use strict';

const LATE = {};
function loadLate(week) {
  if (!LATE[week]) LATE[week] = fetch(`data/week${week}.json`, { cache: 'no-cache' }).then((r) => { if (r.ok === false) throw new Error('HTTP ' + r.status); return r.json(); }).then((j) => { LATE[week] = j; return j; });
  return Promise.resolve(LATE[week]);
}
const loadW16 = () => loadLate(16);

function lateTab(week) {
  const box = $(`w${week}-body`);
  if (!box) return;
  const J = LATE[week];
  // drawn once per page load: nothing here depends on the width or the theme, and a phone fires a resize (which redraws
  // the open tab) whenever its address bar hides on scroll, which would close every fold and reset the quick look
  if (J && !(J instanceof Promise) && box.dataset.drawn === String(week) && box.children.length) return;
  if (J && !(J instanceof Promise)) { box.replaceChildren(); drawLate(J); box.dataset.drawn = String(week); return; }
  box.replaceChildren(el('p', { cls: 'cap', text: 'Loading…' }));
  loadLate(week).then((j) => { box.replaceChildren(); drawLate(j); box.dataset.drawn = String(week); })
    .catch((e) => box.replaceChildren(el('p', { cls: 'cap', text: `No week ${week} data yet (${e.message}).` })));
}
TABS.w16 = () => lateTab(16);
TABS.w17 = () => lateTab(17);
// the Week 17 button stays hidden until the build has written week17.json; it resolves to week 17's data or null
const qlW17 = (function showW17() {
  const b = document.querySelector && document.querySelector('[data-tab="w17"]');
  return fetch('data/week17.json', { cache: 'no-cache', method: 'HEAD' })
    .then((r) => { if (!(r && r.ok)) return null; if (b) b.hidden = false; return loadLate(17); }).catch(() => null);
})();
// While a week is being played (its first kickoff to the end of its last game, from the JSON's schedule) its tab and
// the Sweat button get a dot, and the Sweat button says how many teams are alive.
(function qlMark() {
  if (!document.querySelectorAll) return;
  Promise.all([loadLate(16).catch(() => null), qlW17]).then(([a, b]) => {
    let liveWk = null;
    for (const [wk, J] of [[16, a], [17, b]]) {
      const btn = document.querySelector(`[data-tab="w${wk}"]`);
      if (qlLive(J)) { liveWk = wk; if (btn) { btn.classList.add('ql-live'); btn.setAttribute('title', `Week ${wk} is being played`); } }
    }
    const sb = [...document.querySelectorAll('nav.sections button')].find((x) => x.dataset.sec === 'sweat');
    if (sb && liveWk) { sb.classList.add('ql-live'); sb.setAttribute('title', `Week ${liveWk} is being played`); }
    const ok = (J) => J && !(J instanceof Promise);
    const wk = ok(b) ? 17 : ok(a) ? 16 : null, J = wk === 17 ? b : a;
    const sub = $('sec-sweat-sub');
    if (!sub || !wk) return;
    const n = J.preview && !J.ud && !J.dk ? J.preview.teams.length : (J.ud ? J.ud.head.alive || 0 : 0) + (J.dk ? J.dk.head.alive || 0 : 0);
    const over = J.schedule && !(J.games || []).length;
    sub.textContent = over ? `Week ${wk} is over: the results` : `Week ${wk}${liveWk === wk ? ' live' : ''}: ${n} team${n === 1 ? '' : 's'} ${wk === 17 ? 'in a final' : 'alive'}`;
  }).catch(() => {});
})();
// Where the page opens with no address (app.js boot): this year's newest playoff week, Week 17 once its file exists,
// until a week after that week's last game; after that, null (the 2026 season).
const QL_KEEP_D = 7;
function qlRecent(J) {
  if (!J || J instanceof Promise) return false;
  const w = qlWindow(J), b = qlMs(J.built);
  if (!w) return isNum(b) && Date.now() <= b + QL_KEEP_D * 864e5;   // no schedule: by when the file was built
  return Date.now() <= w[1] + QL_KEEP_D * 864e5;
}
function lateLanding() {
  return Promise.all([loadLate(16).catch(() => null), qlW17]).then(([a, b]) => (qlRecent(b) ? 'w17' : qlRecent(a) ? 'w16' : null));
}

const w16time = (s) => (s || '').replace('T', ' ').replace(/(:\d\d)?(\.\d+)?(Z|\+00:00)$/, ' UTC');
const w16pct = (v) => (isNum(v) ? (v < 0.001 && v > 0 ? '<0.1%' : (100 * v).toFixed(v < 0.1 ? 1 : 0) + '%') : '–');
const w16who = (list) => (list || []).map(([n, v]) => `${n} ${v > 0 ? '+' : '−'}${Math.abs(100 * v).toFixed(0)}`).join(', ');
const f2 = (v) => (isNum(v) ? v.toFixed(2) : '–');

// ------------------------------------------------ Week 17 on our own projection (build/week17_preview.py; bbmdb, which
// posted the finalists, now forwards to UD Tracker, which shuts out scripts): your own finalists, their players' week-17
// lines and games, who is on more than one of them, and the sweat. During the games (build/live.py) the same page
// carries the points so far and the chances on the games as they stand, beside the numbers from before kickoff.
const pvNow = (r) => (r.state === 'in' || r.state === 'final' ? `${f1(r.now || 0)}${r.state === 'in' ? ' (on)' : ''}` : '–');
function drawPreview(J) {
  const box = $(`w${J.week}-body`), P = J.preview, T = P.teams;
  const pl = (n) => P.players[n] || {};      // keyed by the name as the cards spell it
  const onN = new Map(P.shared.map(([n, c]) => [n, c.length]));
  const seat = T.reduce((s, t) => s + (isNum(t.seat) ? t.seat : 0), 0);
  const best = T.slice().sort((a, b) => (b.p_first || 0) - (a.p_first || 0))[0];
  const kick = (s) => qlWhen(qlMs(s));
  const L = J.live;
  const started = !!(L && L.final + L.in_progress > 0);
  const lv = started ? `Live: ${L.final} of ${L.games.length} games final${L.in_progress ? `, ${L.in_progress} on now` : ''} (ESPN ${w16time(L.updated)}). `
    : L ? `Checked ${w16time(L.updated)}. ` : '';
  box.append(el('div', { cls: 'ql-status' }, [el('b', { text: started ? 'Week 17. ' : 'Before kickoff. ' }), lv +
    `Your ${T.length} Underdog team${T.length === 1 ? '' : 's'} in a final, on our own projection against the likely field from your draft rooms ` +
    '(bbmdb, which posted the finalists, now forwards to UD Tracker, which doesn\'t let scripts read it). ' +
    (P.dk_finalists.length ? `DraftKings: ${P.dk_finalists.length} lineup${P.dk_finalists.length === 1 ? '' : 's'} in a final.` : 'DraftKings: no lineup won its week-16 group.')]));
  box.append(tilesOf([
    started ? ['Points now', T.map((t) => f1(t.now)).join(' · '), T.map((t) => `${t.code}: ${t.left} to play`).join(' · ')]
      : ['Underdog finalists', String(T.length), T.map((t) => t.code).join(' · ')],
    [P.sweat ? 'Seats after week 16' : 'What the seats are worth', usd0(seat), P.sweat ? 'on season lines, minus what each was already paid' : 'expected prize, minus what each was already paid'],
    ['Best chance of first', best && isNum(best.p_first) ? `1 in ${Math.round(1 / best.p_first).toLocaleString()}` : '–', best ? `${best.code}, ${best.contest}` : ''],
    ['Shared players', String(P.shared.length), 'on two or more of your finalists'],
  ]));
  const cap = capMore(el('p', { cls: 'cap' }),
    'Each final below: your team, what its seat is worth, how it projects against the field, and each player\'s week-17 line (Underdog half-PPR points). ×2, ×3: the player is on that many of your finalists.',
    `Lines: the sportsbook props (${P.props ? 'feed of ' + P.props.slice(0, 16).replace('T', ' ') + ' UTC' : 'no feed'}), turned into Underdog points the way the Week 16 tab does; a player with no prop yet keeps his 2026 average (half the season, half his last six games); one who hasn't played since week 13 counts 0. ` +
    (P.team_from === 'sweat'
      ? 'Team projection, field average, chance of first and of the top five: the week 17 sweat below (the books\' lines). Seat: its value at the end of week 16, on season lines. '
      : `Team projection, field average, chance of first and of the top five: the finals model (finals_value.py, built ${String(P.finals_built || '').slice(0, 16).replace('T', ' ')} UTC), which simulates week 17 from season lines with a matchup factor and correlation within NFL teams and games, against a field weighted to look like the teams that reached the final. `) +
    'Field: the share of that tournament\'s week-16 teams that had the player (bbmdb\'s week-16 table, its last read before it closed).' +
    (L ? ' Now: Underdog points so far (ESPN\'s box scores, scored as Underdog does; "on" = his game is being played). A line stays as it was before his game started.' : ''));
  box.append(cap);
  if (P.sweat) drawFinalsSweat(box, P, kick, started);
  for (const t of T) {
    const d = el('details', { cls: 'fs-team', open: '' });
    d.append(el('summary', {}, [el('b', { text: `${t.code} · ${t.contest}` }),
      ` · ${isNum(t.seats) ? t.seats.toLocaleString() + '-team final' : 'final'} · ` +
      (started ? `${f1(t.now)} now, ${t.left} to play · projects ${f1(t.proj)} vs the field's ${f1(t.field_proj)}`
        : `seat ${usd0(t.seat)} · projects ${f1(t.proj)} vs the field's ${f1(t.field_proj)}`)]));
    const facts = [`Week 16: ${f1(t.pts16)}, ${ordinal(t.place16)} of ${t.pod16} in its pod`,
      isNum(t.p_first) ? `chance of first ${(100 * t.p_first).toFixed(2)}% (1 in ${Math.round(1 / t.p_first).toLocaleString()})` : null,
      isNum(t.p_top5) ? `top five ${(100 * t.p_top5).toFixed(1)}%` : null,
      isNum(t.field_avg) ? `its players were on ${f1(t.field_avg)}% of the field's teams on average` : null,
      `lineup: ${t.lineup}`].filter(Boolean);
    d.append(el('p', { cls: 'cap', text: facts.join(' · ') + '.' }));
    if (t.dead.length) d.append(el('p', { cls: 'cap', text: `Not playing: ${t.dead.map((n) => `${n} (${pl(n).src})`).join(', ')}.` }));
    const rows = t.players.map((r) => Object.assign({}, r, pl(r.name), { on: onN.get(r.name) || 1, ord: ['QB', 'RB', 'WR', 'TE'].indexOf(r.pos) }));
    const tb = el('div');
    table(tb, {
      rows, sort: 'ord', desc: false,
      cols: [
        { k: 'ord', label: 'Pos', fmt: (v, r) => r.pos },
        { k: 'name', label: 'Player', fmt: (v, r) => (r.on > 1 ? `${v} ×${r.on}` : v) },
        { k: 'opp', label: 'Week 17', fmt: (v, r) => (r.team ? `${r.team} ${v}` : '–') },
        { k: 'kick', label: 'Kickoff', fmt: (v) => kick(v), sortVal: (r) => r.kick || '' },
        { k: 'line', label: 'Line', num: true, fmt: (v) => (v > 0 ? f1(v) : '0'), title: 'Underdog half-PPR points expected in week 17' },
        ...(L ? [{ k: 'now', label: 'Now', num: true, fmt: (v, r) => pvNow(r), sortVal: (r) => (isNum(r.now) ? r.now : -1), title: 'Underdog points so far' }] : []),
        { k: 'src', label: 'From', fmt: (v) => (v === 'props' ? 'props' : v) },
        { k: 'pts16', label: 'Week 16', num: true, fmt: (v) => f1(v) },
        { k: 'field', label: 'Field', num: true, fmt: (v) => (isNum(v) ? pct(v, 0) : '–'), title: 'share of the tournament\'s week-16 teams that had him' },
      ],
    });
    d.append(tb);
    box.append(d);
  }
  if (P.shared.length) {
    box.append(el('h3', { cls: 'section-sub', text: 'On more than one of your finalists' }));
    const tb = el('div');
    table(tb, {
      rows: P.shared.map(([n, c]) => Object.assign({ n: c.length, teams: c.join(' · ') }, pl(n))), sort: 'n',
      cols: [
        { k: 'name', label: 'Player' }, { k: 'n', label: 'Teams', num: true }, { k: 'teams', label: 'Which' },
        { k: 'opp', label: 'Week 17', fmt: (v, r) => (r.team ? `${r.team} ${v}` : '–') },
        { k: 'kick', label: 'Kickoff', fmt: (v) => kick(v), sortVal: (r) => r.kick || '' },
        { k: 'line', label: 'Line', num: true, fmt: (v) => (v > 0 ? f1(v) : '0') },
      ],
    });
    box.append(tb);
  }
  if (P.games.length) {
    box.append(el('h3', { cls: 'section-sub', text: 'Your games, in kickoff order' }));
    box.append(el('p', { cls: 'cap', text: 'Every game with a player on one of your finalists (those playing): roster spots counts a player once per team that has him.' }));
    const tb = el('div');
    table(tb, {
      rows: P.games.map((g) => Object.assign({ who: g.players.map(([n, c]) => (c > 1 ? `${n} ×${c}` : n)).join(', ') }, g)), sort: 'kick', desc: false,
      cols: [
        { k: 'kick', label: 'Kickoff', fmt: (v) => kick(v) }, { k: 'game', label: 'Game' },
        { k: 'spots', label: 'Roster spots', num: true }, { k: 'who', label: 'Your players' },
      ],
    });
    box.append(tb);
  }
}

// the week-17 sweat on the preview (finals_value.py --sweat): what the finals are worth with the books' lines, each
// final's chances, and the players to root for and against
function drawFinalsSweat(box, P, kick, started) {
  const S = P.sweat, T = S.total, PRE = started ? S.pre : null;      // before the first kickoff the two would be the same
  const one = (p) => (isNum(p) && p > 0 ? `1 in ${Math.round(1 / p).toLocaleString()}` : '–');
  const ab = (t) => t.replace(/^The /, '').split(' ').map((w) => (/^\d+$/.test(w) ? w : w[0])).join('');   // The Hound Dog 2 -> HD2
  const usdS = (v) => el('span', { cls: v > 0 ? 'up' : v < 0 ? 'down' : '', text: (v > 0 ? '+' : v < 0 ? '−' : '') + '$' + Math.round(Math.abs(v)).toLocaleString() });
  const seat16 = P.teams.reduce((s, t) => s + (isNum(t.seat) ? t.seat : 0), 0);
  const firsts = Object.values(S.teams).map((t) => t.first_prize);
  const finals = [...new Set(P.teams.map((t) => t.contest))];
  box.append(el('h3', { cls: 'section-sub', text: 'The week 17 sweat' }));
  box.append(tilesOf([
    PRE ? ['Expected from the finals', usd0(T.ev), `before kickoff ${usd0(PRE.total.ev)} (${usd0(seat16)} on season lines after week 16)`]
      : ['Expected from the finals', usd0(T.ev), `with the books' week-17 lines (${usd0(seat16)} on season lines after week 16)`],
    ['Chance one of them wins', one(T.p_any_first), (PRE ? `before kickoff ${one(PRE.total.p_any_first)}; ` : '') + `first prize ${usd0(Math.min(...firsts))}${Math.max(...firsts) > Math.min(...firsts) ? ' to ' + usd0(Math.max(...firsts)) : ''}`],
    ['$1,000 or more', pct(100 * T.p_over['1000'], 1), `$10,000 or more: ${pct(100 * T.p_over['10000'], 1)}`],
    ['Typical result', usd0(T.pct['50']), `half the simulations end below it; 9 in 10 below ${usd0(T.pct['90'])}`],
  ]));
  box.append(capMore(el('p', { cls: 'cap' }),
    'What each final is worth now, its chances, and about what it takes to win it; then the players to root for and against, by what a big game from him does to your expected finals winnings.',
    `${S.n_sim.toLocaleString()} simulations of week 17 (built ${String(S.built).slice(0, 16).replace('T', ' ')} UTC) on the sportsbook props of ${String(S.props || '').slice(0, 16).replace('T', ' ')} UTC, turned into Underdog points the way the Week 16 tab does; a player with no prop yet keeps his season line (with a matchup factor)` +
    (PRE ? `; during the games, a game final counts his points, and a game on his points so far plus his line times the share of the game left (before kickoff: the run of ${String(PRE.built).slice(0, 16).replace('T', ' ')} UTC)` : '') +
    (S.hurt16.length ? `, and one hurt in week 16 with no prop yet (${S.hurt16.join(', ')}) plays in half the simulations` : '') + '. ' +
    'Each final\'s field is the finals model\'s: teams from your own draft rooms that got this far, weighted to match bbmdb\'s ownership and by their chance to win week 16. ' +
    'Your place in a simulation is the share of the field above your score; prizes come from the payout table, scaled so an average finalist is worth an average seat, minus what earlier rounds already paid. ' +
    'Effect: the change in your expected finals winnings when he scores one spread (standard deviation) above his line, with his teammates and his game as simulated (one regression over every player your finalists or 1% of a final\'s field have). ' +
    `Field: the share of each final's likely finalists that have him (${finals.map((t) => `${ab(t)} = ${t.replace(/^The /, '')}`).join(', ')}). Winning score: the middle of the simulated best scores in that final.`));
  const tt = P.teams.map((t) => Object.assign({ code: t.code, contest: t.contest, now: t.now, left: t.left },
    S.teams[t.code] || {}, { pre: PRE && PRE.teams[t.code] }));
  const tb = el('div');
  table(tb, {
    rows: tt, sort: 'ev',
    cols: [
      { k: 'code', label: 'Team' }, { k: 'contest', label: 'Final', fmt: (v, r) => `${v.replace(/^The /, '')} (${r.seats})` },
      ...(PRE ? [{ k: 'now', label: 'Points now', num: true, fmt: (v, r) => `${f1(v)} (${r.left} to play)` }] : []),
      { k: 'ev', label: 'Worth now', num: true, fmt: (v) => usd0(v), title: 'expected prize with the books\' lines, minus what earlier rounds paid' },
      PRE ? { k: 'pre', label: 'Before kickoff', num: true, fmt: (v) => (v ? usd0(v.ev) : '–'), sortVal: (r) => (r.pre ? r.pre.ev : 0), title: 'worth before the first game' }
        : { k: 'seat16', label: 'After week 16', num: true, fmt: (v) => usd0(v), title: 'the seat\'s value on season lines, from the end of week 16' },
      { k: 'p_first', label: 'First', num: true, fmt: (v, r) => `${pct(100 * v, 2)} (${one(v)})` + (r.pre ? `, was ${pct(100 * r.pre.p_first, 2)}` : '') },
      { k: 'p_top10', label: 'Top 10', num: true, fmt: (v) => pct(100 * v, 1) },
      { k: 'p_over_min', label: 'Above the minimum prize', num: true, fmt: (v, r) => pct(100 * v, 0), title: 'finishing in a place that pays more than the last places do' },
      { k: 'proj', label: 'Projects', num: true, fmt: (v, r) => `${f1(v)} (field ${f1(r.field_proj)})` },
      ...(PRE ? [] : [{ k: 'p99', label: '1 in 100 week', num: true, fmt: (v) => f1(v), title: 'its 99th-percentile score' }]),
      { k: 'win_score', label: 'Winning score', num: true, fmt: (v) => `about ${Math.round(v)}` },
    ],
  });
  box.append(tb);
  const cols = [
    { k: 'name', label: 'Player', fmt: (v, r) => (r.mine.length > 1 ? `${v} ×${r.mine.length}` : v) },
    { k: 'opp', label: 'Week 17', fmt: (v, r) => (r.team ? `${r.team} ${v}` : '–') },
    { k: 'kick', label: 'Kickoff', fmt: (v) => kick(v), sortVal: (r) => r.kick || '' },
    { k: 'line', label: 'Line', num: true, fmt: (v) => f1(v), title: 'Underdog half-PPR points expected in week 17' },
    ...(PRE ? [{ k: 'now', label: 'Now', num: true, fmt: (v, r) => pvNow(r), sortVal: (r) => (isNum(r.now) ? r.now : -1), title: 'Underdog points so far' }] : []),
    { k: 'mine', label: 'Your teams', fmt: (v) => (v.length ? v.join(' · ') : '–'), sortVal: (r) => r.mine.length },
    { k: 'own', label: 'Field', fmt: (v) => finals.map((t) => `${ab(t)} ${pct(v[t], 0)}`).join(' · '), sortVal: (r) => Math.max(...finals.map((t) => r.own[t] || 0)) },
    { k: 'eff', label: 'Effect', num: true, fmt: (v) => usdS(v), title: 'change in your expected finals winnings per +1 SD from him' + (PRE ? ' (of what is left of his game)' : '') },
    ...(PRE ? [{ k: 'eff_pre', label: 'Before kickoff', num: true, fmt: (v) => (isNum(v) ? usdS(v) : '–'), title: 'his effect before the first game' }] : []),
    { k: 'top', label: 'Mostly through', fmt: (v, r) => { const [c, x] = Object.entries(r.by).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]))[0]; return `${c} ${x > 0 ? '+' : '−'}$${Math.round(Math.abs(x))}`; } },
  ];
  for (const [label, sign, note] of [['Root for', 1, 'Mostly your own players. A player you share with the field can still help you overall.'],
    ['Root against', -1, 'The field\'s players, and a few of yours that help the field more than you.']]) {
    const rows = S.players.filter((p) => sign * p.eff > 0);
    box.append(el('h3', { cls: 'section-sub', text: `${label}: ${rows.length} players` }));
    box.append(el('p', { cls: 'cap', text: note }));
    const d = el('div');
    table(d, { rows, sort: 'eff', desc: sign > 0, cols, limit: 20 });
    box.append(d);
  }
}

function drawLate(J) {
  if (J.preview && !J.ud && !J.dk) return drawPreview(J);
  const wk = J.week, fin = !!J.final_round, nxt = wk + 1;
  const box = $(`w${wk}-body`);
  const U = J.ud, K = J.dk;
  const uh = U ? U.head : null, kh = K ? K.head : null;
  const left = J.games || [];
  const started = left.length < (J.n_games || 16) || (U && U.teams.some((t) => t.pts > 0)) ||
    (K && K.teams.some((t) => (t.group || []).some((c) => c.now > 0)));
  const over = !left.length;
  const goal = fin ? 'win the final' : `reach week ${nxt}`;

  // ------------------------------------------------ quick look (filled in at the end, once the detail views exist)
  const qlBox = el('div', { cls: 'ql' });
  const open = {};   // open.ud(team) / open.dk(lineup): show its pod or group below and scroll to it; open.end: where the details start
  open.end = el('h3', { cls: 'section-sub ql-target', text: over ? `Week ${wk} in full: totals, your ${fin ? 'finals' : 'pods and groups'}` : `The details: totals, every player you're sweating, your ${fin ? 'finals' : 'pods and groups'}` });
  box.append(qlBox, open.end);

  // ------------------------------------------------ status
  const ud_part = !U ? `bbmdb has not served week ${wk} yet, so Underdog isn't here until it does. `
    : U.final ? 'Underdog: bbmdb\'s final read, saved for the record. ' : `Underdog pods read from bbmdb ${w16time(U.fetched)}. `;
  const dk_part = !K ? 'DraftKings: download your entry history after Monday night to show which lineups reached it. '
    : kh.results ? (kh.settled ? 'DraftKings results from your entry history. ' : `DraftKings: ${kh.results} of ${kh.alive} results in your entry history so far. `) : '';
  box.append(el('div', { cls: over && (!U || U.final) ? 'ok-box' : 'warn-box' }, [
    el('b', { text: over ? `Week ${wk} is over. ` : `${left.length} of ${J.n_games} games still to play. ` }),
    (over ? '' : `Simulated ${w16time(J.sweat_built)}` + (J.props ? ` with sportsbook props from ${w16time(J.props)}. ` : '. ')) + ud_part + dk_part +
      (over && U && !U.final ? 'Run the build once more after Monday night, before bbmdb moves on, to save the final Underdog read. ' : '') +
      'A fresh build (py build/run_all.py) re-reads bbmdb and re-runs the simulation with the games that have finished.',
  ]));
  if (!over && J.questionable && J.questionable.length) {
    box.append(el('p', { cls: 'cap' }, [el('b', { text: 'Questionable: ' }),
      `${J.questionable.join(', ')}. The books have pulled ${J.questionable.length > 1 ? 'their props' : 'his props'} but nobody has ruled ${J.questionable.length > 1 ? 'them' : 'him'} out, so the simulation plays ${J.questionable.length > 1 ? 'each' : 'him'} in half of its runs on his 2026 numbers. ` +
      'In the sweat table, his effect is him playing against him sitting.']));
  }
  if (!over && J.noted_out && J.noted_out.length) {
    box.append(el('p', { cls: 'cap' }, [el('b', { text: 'Out (your news, ahead of the books): ' }),
      `${J.noted_out.join(', ')}: 0 points in every simulation, even though the props still list ${J.noted_out.length > 1 ? 'them' : 'him'}.`]));
  }

  // ------------------------------------------------ tiles
  const tiles = [];
  if (U) {
    tiles.push([fin ? 'Underdog teams in a final' : 'Underdog teams alive', String(uh.alive),
      fin ? `${U.pods.length} contests` : `${uh.slots} advancing spots in their pods` + (started ? ` · ${uh.now} in one right now` : '')]);
    if (isNum(uh.reached)) tiles.push([fin ? 'Underdog: finals won' : `Underdog: reached week ${nxt}`, String(uh.reached), `expected ${f1(uh.pre)} before kickoff · bbmdb ${uh.bbmdb_exp} · equal odds ${f1(uh.even)}`]);
    else tiles.push([fin ? 'Underdog: expected final wins' : `Underdog: expected to reach week ${nxt}`, fin ? f2(uh.sim) : f1(uh.sim),
      `10-90% range ${f0(uh.p10)}-${f0(uh.p90)} · bbmdb ${uh.bbmdb_exp}` + (fin ? '' : ` · equal odds ${f1(uh.even)}`) + (isNum(uh.pre) && started ? ` · ${f1(uh.pre)} before kickoff` : '')]);
  }
  if (K) {
    tiles.push([fin ? 'DraftKings lineups in a final' : 'DraftKings lineups alive', String(kh.alive),
      kh.groups === kh.alive && kh.alive ? `every ${fin ? 'final' : 'group'} on file (your standings exports)` : kh.groups ? `${kh.groups} of ${kh.alive} real ${fin ? 'finals' : 'groups'} on file` : `${fin ? 'finals' : 'groups'} not on file yet: measured against a stand-in field`]);
    if (kh.results && kh.settled) tiles.push([fin ? 'DraftKings: final winnings' : 'DraftKings: group wins', fin ? usd(kh.cash) : String(kh.won),
      fin ? `${kh.results} lineups` : `of ${kh.alive} · expected ${f2(kh.pre)} before kickoff · equal odds ${f2(kh.even)} · cash ${usd(kh.cash)}, final seats ${usd(kh.tickets)}`]);
    else tiles.push([fin ? 'DraftKings: expected final wins' : 'DraftKings: expected group wins', f2(kh.exp),
      `10-90% range ${isNum(kh.p10) ? kh.p10.toFixed(1) : '–'}-${isNum(kh.p90) ? kh.p90.toFixed(1) : '–'}` + (isNum(kh.even) && !fin ? ` · equal odds ${f2(kh.even)}` : '') + (isNum(kh.pre) && started ? ` · ${f2(kh.pre)} before kickoff` : '')]);
  }
  const ev = qlEv(J);
  if (ev) tiles.push([over ? `Week ${nxt} finals seats: worth about` : 'Expected winnings from here', usd0(ev.now),
    (started ? `${usd0(ev.pre)} at kickoff · ` : '') + ev.parts.join(' · ') + ' · what reaching the final is worth, on average (how: under Your teams)']);
  box.append(tilesOf(tiles));

  // ------------------------------------------------ who you're sweating
  if (left.length && J.players && J.players.length) {
    const c = cardOf('Who you\'re sweating this week');
    const unit = fin ? 'share of each final\'s field you finish ahead of' : 'expected Underdog advances and DraftKings group wins';
    capMore(c.appendChild(el('div', { cls: 'cap' })),
      `Effect: how much one standard deviation more from that player, everyone else unchanged, moves your ${unit}. Positive: root for him. Negative: your opponents have more of him than you do. Questionable players: him playing against him sitting.`,
      `Every finished game is fixed; each player still to play gets a projection from sportsbook props (median of the books, converted the FF Starters way; a player in a covered game with no props is treated as inactive unless he is questionable), else from his 2026 points per game. ` +
      `${(J.n_sim || 0).toLocaleString()} simulated finishes, teammates correlated, re-settle every Underdog pod (the real week-${wk} pods from bbmdb) and every DraftKings ${fin ? 'final' : 'group'} ` +
      (K && kh.groups === kh.alive ? '(your real ones, from the standings exports you downloaded).' : K && kh.groups ? '(your real ones where given; the rest against a stand-in field).' :
        '(against a stand-in field: the other lineups that reached week 15 from your round-1 pods).'));
    const rows = J.players.filter((x) => x.ud_mine + x.ud_opp + x.dk_mine + x.dk_field > 0)
      .map((x) => Object.assign({ root: Math.abs(x.total) < 0.02 ? '–' : x.total > 0 ? 'for' : 'against', abs: Math.abs(x.total) }, x));
    const fold = c.appendChild(el('details', { cls: 'ql-fold' }, el('summary', { text: `The full table: all ${rows.length} players on your teams or your opponents' (sort by any column)` })));
    table(fold.appendChild(el('div')), {
      rows, sort: 'abs', maxH: 460,
      cols: [{ k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' }, { k: 'team', label: 'Team' },
        { k: 'src', label: 'Projection from', fmt: (v) => ({ props: 'props', season: '2026 avg', out: 'ruled out', 'out (your note)': 'out (your news)', 'done (your note)': 'hurt: his points so far are final (your news)', questionable: 'questionable (2026 avg, plays in half)' }[v] || v) },
        { k: 'm_ud', label: 'Proj UD', num: true, fmt: f1 }, { k: 'm_dk', label: 'Proj DK', num: true, fmt: f1 }, { k: 'root', label: 'Root' },
        { k: 'ud_mine', label: 'Your UD teams', num: true }, { k: 'ud_opp', label: 'UD opp teams', num: true },
        { k: 'ud_lev', label: 'UD effect', num: true, fmt: (v) => signCell(v, 2), title: fin ? 'Change in the share of your Underdog finals you beat, per +1 SD from him' : 'Change in expected Underdog advances per +1 SD from him' },
        { k: 'dk_mine', label: 'Your DK lineups', num: true }, { k: 'dk_field', label: K && kh.groups ? 'DK opp lineups' : 'DK stand-in field', num: true },
        { k: 'dk_lev', label: 'DK effect', num: true, fmt: (v) => signCell(v, 2), title: fin ? 'Change in the share of your DraftKings finals you beat, per +1 SD from him' : 'Change in expected DraftKings group wins per +1 SD from him' },
        { k: 'abs', label: 'Size', num: true, fmt: (v) => (isNum(v) ? v.toFixed(2) : '–'), title: 'Both effects together, ignoring sign: how much this player matters to you' }],
    });
    box.append(c);
  }

  // ------------------------------------------------ DraftKings
  if (K) {
    const cD = cardOf(fin ? 'DraftKings: your lineups in the final' : `DraftKings: your lineups in week ${wk}`);
    const hasRes = K.teams.some((t) => t.res && t.res.settled);
    capMore(cD.appendChild(el('div', { cls: 'cap' })),
      (fin ? `Your ${kh.alive} lineups in a week-17 final.` : `Your ${kh.alive} lineups that won a place in week ${wk} (round 3). One lineup in each group goes on to the week 17 final.`) +
        ` Click a row for its roster${K.teams.some((t) => t.group) ? ' and group' : ''}.` + (hasRes ? ' Result: from your DraftKings entry history.' : ''),
      (kh.groups === kh.alive ? `Every ${fin ? 'final' : 'group'} is your real one, from the standings exports you downloaded (opponents anonymous). ` :
        `DraftKings doesn't show the groups to the site, so a lineup without its real group is measured against a stand-in field: every other lineup from your round-1 pods that reached week 15${fin ? '' : ', in a group of 12'}. Download a group's standings and its chance comes from the real opponents. `) +
      'Projected: the simulation\'s average DraftKings points this week (full PPR, bonuses). Expected place: average finish in the simulations.' +
      (hasRes ? ' "Linked by" says how the history row was tied to the lineup: its standings export, the only lineup of that tournament, its points to the cent, or nearest points within 5 (a stat correction).' : ''));
    const detD = el('div', { cls: 'ql-target', style: 'margin-top:12px' });
    const showD = (t) => detD.replaceChildren(w16Dk(t, J));
    open.dk = (t) => { detD.replaceChildren(qlBack(qlBox), w16Dk(t, J)); if (detD.scrollIntoView) detD.scrollIntoView({ behavior: 'smooth', block: 'start' }); };
    const resCols = hasRes ? [
      { k: 'res_place', label: 'Result', num: true, sortVal: (t) => (t.res ? t.res.place : 99), fmt: (v, t) => (t.res && t.res.settled ? el('span', { cls: t.res.adv ? 'adv-yes' : '', text: `${ordinal(t.res.place)} of ${t.res.size}${t.res.adv ? ' ✓' : ''}` }) : '–') },
      { k: 'res_pts', label: 'Points', num: true, sortVal: (t) => (t.res ? t.res.pts : -1), fmt: (v, t) => (t.res ? f2(t.res.pts) : '–') },
      { k: 'res_won', label: fin ? 'Won' : 'Cash / final seat', num: true, sortVal: (t) => (t.res ? (t.res.cash || 0) + (t.res.ticket || 0) : -1), fmt: (v, t) => (t.res ? usd((t.res.cash || 0) + (t.res.ticket || 0)) : '–') },
      { k: 'res_how', label: 'Linked by', sortVal: (t) => (t.res ? t.res.how : ''), fmt: (v, t) => (t.res ? t.res.how : '–') }] : [];
    table(cD.appendChild(el('div')), {
      rows: K.teams.map((t) => Object.assign({ who: w16who(t.sweat), even: t.size ? (t.k || 1) / t.size : null }, t)), sort: hasRes ? 'res_place' : 'p_win', desc: !hasRes, maxH: 420, onRow: showD,
      cols: [{ k: 'code', label: 'Lineup' }, { k: 'contest', label: 'Tournament' },
        { k: 'prev_place', label: `Week ${wk - 1}`, fmt: (v, t) => (v === 1 ? 'won its group' : `${ordinal(v)}, went on`) + (t.prev_size ? ` (${t.prev_size})` : '') },
        { k: 'src', label: fin ? 'Final' : 'Group', fmt: (v, t) => (v === 'your group' || v === 'the final' ? `yours (${t.size})` : v ? `stand-in${t.size ? ' (' + t.size + ')' : ''}` : '–') },
        ...resCols,
        ...(over && hasRes ? [{ k: 'p_pre', label: 'Chance before kickoff', num: true, fmt: w16pct }] : [
          { k: 'proj', label: 'Projected', num: true, fmt: f1 },
          { k: 'p_win', label: fin ? 'Chance to win the final' : 'Chance to win the group', num: true, fmt: w16pct },
          { k: 'exp_place', label: 'Expected place', num: true, fmt: f1 },
          ...(started ? [{ k: 'p_pre', label: 'Before kickoff', num: true, fmt: w16pct }] : []),
          ...(fin ? [] : [{ k: 'even', label: 'Equal odds', num: true, fmt: w16pct }]),
          { k: 'who', label: 'Swing players' }])],
    });
    if (K.unlinked && K.unlinked.length) {
      cD.append(el('p', { cls: 'cap', text: `Not tied to a lineup yet: ${K.unlinked.map((u) => `${u.contest}, ${ordinal(u.place)} of ${u.size}${u.adv ? ' (won its group)' : ''}`).join('; ')}. ` +
        'Several of your lineups played that tournament; the rows are told apart by points once the week\'s stats are in, or by the group\'s standings export.' }));
    }
    cD.append(detD);
    box.append(cD);
    const firstD = K.teams.slice().sort((a, b) => (b.p_win || 0) - (a.p_win || 0))[0];
    if (firstD) showD(firstD);
  }

  // ------------------------------------------------ Underdog
  if (U) {
    const cU = cardOf(fin ? 'Underdog: your finals' : `Underdog: your week ${wk} pods`);
    capMore(cU.appendChild(el('div', { cls: 'cap' })),
      `Each team you have alive, in its real week ${wk} ${fin ? 'final' : 'pod'} (bbmdb). Chance: the simulation's chance to ${goal}, beside bbmdb's own. Swing players: who moves that team's chance most (points of chance per +1 SD; negative = an opponent's player). Click a row for the ${fin ? 'contest' : 'pod'}.`,
      (fin ? '' : `Spots: how many in the pod go on to week ${nxt} (from bbmdb's chances, which add up to the spots). `) +
      `bbmdb projects from its own numbers; the simulation from sportsbook props. They can differ by team, most where one of your players has no prop (treated as inactive or questionable) or is ruled out.`);
    const det = el('div', { cls: 'ql-target', style: 'margin-top:12px' });
    const show = (t) => det.replaceChildren(w16Pod(t, U.pods[t.pod], started, J));
    open.ud = (t) => { det.replaceChildren(qlBack(qlBox), w16Pod(t, U.pods[t.pod], started, J)); if (det.scrollIntoView) det.scrollIntoView({ behavior: 'smooth', block: 'start' }); };
    table(cU.appendChild(el('div')), {
      rows: U.teams.map((t) => Object.assign({ swing: isNum(t.p_sim) ? t.p_sim * (1 - t.p_sim) : null, who: w16who(t.sweat) }, t)),
      sort: 'p_sim', maxH: 520, onRow: show,
      cols: [{ k: 'code', label: 'Team' }, { k: 't', label: 'Tournament' }, { k: 'd', label: 'Drafted' }, { k: 'w15', label: 'Wk 15 pts', num: true, fmt: f1 },
        ...(started ? [{ k: 'pts', label: `Wk ${wk} pts`, num: true, fmt: f1 }, { k: 'rank', label: U.final ? 'Place' : 'Place now', num: true, fmt: (v, t) => `${v} of ${t.size}` },
          { k: 'now', label: U.final ? (fin ? 'Won' : 'Went on') : 'Now', fmt: (v) => el('span', { cls: v ? 'adv-yes' : 'adv-no', text: v ? (U.final ? '✓' : '✓ in') : (U.final ? '✗' : '✗ out') }), sortVal: (t) => +t.now },
          ...(U.final ? [] : [{ k: 'left', label: 'Yours to play', num: true }])] : []),
        { k: 'size', label: fin ? 'Teams' : 'Pod', num: true, title: 'Teams in the contest' }, ...(fin ? [] : [{ k: 'slots', label: 'Spots', num: true }]),
        ...(U.final ? [{ k: 'p_pre', label: 'Chance before kickoff', num: true, fmt: w16pct }] : [
          { k: 'p_sim', label: fin ? 'Chance to win' : 'Chance', num: true, fmt: w16pct },
          ...(fin ? [{ k: 'exp_place', label: 'Expected place', num: true, fmt: f1 }] : []),
          ...(started ? [{ k: 'p_pre', label: 'Before kickoff', num: true, fmt: w16pct }] : []),
          { k: 'adv', label: 'bbmdb', num: true, fmt: (v) => pct(v, 0) }]),
        { k: 'who', label: 'Swing players' }],
    });
    cU.append(det);
    box.append(cU);
    const firstU = U.teams.slice().sort((a, b) => (b.swing || 0) - (a.swing || 0))[0];
    if (firstU) show(firstU);
  }
  qlDraw(qlBox, J, open, { started, over });
}
const drawW16 = drawLate;

// one Underdog pod: every card with each player's points (or projection while his game is to play)
function w16Pod(t, pod, started, J) {
  const wk = (J && J.week) || 16, fin = J && J.final_round;
  const c = el('div');
  c.append(el('h4', { text: `${t.code || 'Team'} · ${t.t} · drafted ${t.d} · week ${wk} ${fin ? 'final' : 'pod'} (${t.size} teams${fin ? '' : `, ${t.slots} go on`})`, style: 'margin:4px 0' }));
  const grid = el('div', { cls: 'pod-grid' });
  pod.cards.forEach((card, k) => {
    const d = el('div', { cls: 'pod-card' + (card.sel ? ' me' : card.me ? ' mine' : '') + (started && k < t.slots ? ' adv' : '') });
    d.append(el('div', { cls: 'pod-head' }, [
      el('b', { text: `${started ? (k + 1) + '. ' : ''}${card.sel ? 'You' : card.me ? 'You (another team)' : card.label}` }),
      el('span', { text: `${f1(card.pts)} pts · bbmdb exp ${f1(card.exp)} · ${pct(card.adv, 0)}` }),
    ]));
    const ul = el('ul', { cls: 'pod-roster' });
    for (const [name, pos, pts, used, out, st, proj] of card.p) {
      const pending = st !== 'final' && st !== 'nogame';
      const li = el('li', { cls: (used ? 'used' : '') + (out ? ' out' : '') + (pending ? ' pending' : '') });
      li.append(el('span', { text: `${name}${pos ? ' ' + pos : ''}` }),
        el('span', { cls: 'num', text: st === 'nogame' || out ? '–' : pending ? (isNum(proj) ? `proj ${f1(proj)}` : '–') : f1(pts),
          title: st === 'final' ? 'final' : st === 'nogame' ? 'no game' : out ? 'ruled out' : `to play: ${st}` }));
      ul.append(li);
    }
    d.append(ul);
    grid.append(d);
  });
  c.append(grid, el('p', { cls: 'cap', text: 'Points for finished games; "proj" for games still to play (sportsbook props, Underdog half PPR). ' + (started ? 'Bold = counted in the best-ball lineup now. ' : 'Bold = bbmdb\'s projected lineup. ') + 'Dimmed = no game or ruled out.' +
    (started ? ' Cards are in order of points now; shaded cards hold an advancing spot.' : ' bbmdb\'s expected points and chance are beside each team.') }));
  return c;
}

// one DraftKings lineup: its roster, and its real group if on file
function w16Dk(t, J) {
  const wk = (J && J.week) || 16, fin = J && J.final_round;
  const c = el('div');
  const head = t.res && t.res.settled ? `${ordinal(t.res.place)} of ${t.res.size}, ${f2(t.res.pts)} pts` + (t.res.adv ? ', won its group' : '')
    : `chance to win the ${fin ? 'final' : 'group'} ${w16pct(t.p_win)}`;
  c.append(el('h4', { text: `${t.code} · ${t.contest} · ${head}`, style: 'margin:4px 0' }));
  const rows = t.roster.map(([name, pos, team, pts, proj]) => ({ name, pos, team, pts, proj }));
  const tb = el('div');
  c.append(tb);
  table(tb, {
    rows, sort: 'proj', maxH: 2000,
    cols: [{ k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' }, { k: 'team', label: 'Team' },
      { k: 'pts', label: `Wk ${wk} pts`, num: true, fmt: f1 }, { k: 'proj', label: 'Projected', num: true, fmt: f1 }],
    foot: `Projected: DraftKings points from sportsbook props (0 = ruled out, or no prop in a game the books cover). Wk ${wk} pts: finished games.`,
  });
  if (t.group) {
    const grid = el('div', { cls: 'pod-grid', style: 'margin-top:10px' });
    const started = t.group.some((card) => card.p.some(([, , pts]) => isNum(pts)));
    const cards = t.group.slice().sort((a, b) => (started ? (b.now || 0) - (a.now || 0) : (b.proj || 0) - (a.proj || 0)));
    for (const card of cards) {
      const d = el('div', { cls: 'pod-card' + (card.me ? ' me' : '') });
      d.append(el('div', { cls: 'pod-head' }, [el('b', { text: card.me ? 'You' : card.label }),
        el('span', { text: (started ? `${f1(card.now)} pts now · ` : '') + `proj ${f1(card.proj)} · wins ${w16pct(card.p_first)}` })]));
      const ul = el('ul', { cls: 'pod-roster' });
      const val = (x) => (isNum(x[2]) ? x[2] : x[3] || 0);
      for (const [name, pos, pts, pj] of card.p.slice().sort((a, b) => val(b) - val(a))) {
        ul.append(el('li', { cls: isNum(pts) ? '' : 'pending' }, [el('span', { text: `${name}${pos ? ' ' + pos : ''}` }),
          el('span', { cls: 'num', text: isNum(pts) ? f1(pts) : isNum(pj) ? `proj ${f1(pj)}` : '–' })]));
      }
      d.append(ul);
      grid.append(d);
    }
    c.append(el('p', { cls: 'cap', text: `Your ${fin ? 'final' : 'group'}, from the standings export you downloaded (opponents numbered in DraftKings' order). ` +
      `Cards in order of ${started ? 'best-ball points now' : 'projection'}. "proj": the simulation's average best-ball score (1 QB, 2 RB, 3 WR, 1 TE, a flex, from all 20); "wins": its chance to finish first. Players sorted by points, or projection while their game is to play.` }), grid);
  }
  return c;
}

/* ================================================================ quick look
   The top of the Week 16 / Week 17 tab, for a glance during the games, on a phone or a laptop: one status line, every
   team still alive in one list (points so far and projection, where it stands against the line, its chance now against
   before kickoff, what it is playing for; tap one for its pod or group below), and who to root for in the games on now
   and next. Works on today's JSON and reads, when a gameday refresh adds them, these live fields: a pod or group card's
   points so far (`now`, else `pts`), a player's points so far (players[].now_ud / now_dk, else .pts and .status), a
   game's status and score (schedule[].status, .away_score, .home_score, .final; late_weeks.live_fields puts build/live.py's
   ESPN read there). Every name here starts with "ql". */
const QL_GAME_H = 4.5;   // a game counts as over this many hours after kickoff (as build/common.week_over_at)
const QL_ON_H = 4;       // and as on now for this many hours after kickoff, unless the data says final
const QL_TOP = 5;        // players shown per game before "more"

const qlMs = (s) => { const t = Date.parse(s || ''); return isFinite(t) ? t : null; };
function qlWhen(ms) {
  if (!isNum(ms)) return '–';
  try { return new Date(ms).toLocaleString(undefined, { weekday: 'short', hour: 'numeric', minute: '2-digit' }); }
  catch (e) { return new Date(ms).toISOString().slice(0, 16).replace('T', ' ') + ' UTC'; }
}
function qlAgo(ms) {
  if (!isNum(ms)) return '';
  const m = Math.round((Date.now() - ms) / 60000), a = Math.abs(m);
  if (a < 1) return 'just now';
  const s = a < 60 ? `${a} min` : a < 36 * 60 ? `${Math.round(a / 60)} h` : `${Math.round(a / 1440)} days`;
  return m > 0 ? `${s} ago` : `in ${s}`;
}
// the week's games: the build's schedule (kickoff, final score), else the list of games still to play, in order
function qlGames(J) {
  if (J.schedule && J.schedule.length) return J.schedule.map((g) => Object.assign({}, g, { t: qlMs(g.kick) }));
  return (J.games || []).map((s) => { const [away, home] = String(s).split(' at '); return { game: s, away, home, t: null, final: false }; });
}
// [first kickoff, end of the last game] in ms, or null without a schedule; ends at the build once every game is final
function qlWindow(J) {
  const ks = ((J && J.schedule) || []).map((g) => qlMs(g.kick)).filter(isNum);
  if (!ks.length) return null;
  const end = Math.max(...ks) + QL_GAME_H * 3600e3;
  return [Math.min(...ks), (J.games || []).length ? end : Math.min(end, qlMs(J.built) || end)];
}
function qlLive(J) {
  const w = J && !(J instanceof Promise) ? qlWindow(J) : null;
  const t = Date.now();
  return !!w && t >= w[0] && t <= w[1];
}
const qlPts = (c) => (!c ? null : isNum(c.now) ? c.now : isNum(c.pts) ? c.pts : null);
// players still to play (or playing): Underdog card rows [name, pos, pts, used, out, status, proj];
// DraftKings group rows [name, pos, pts, proj, status?]: no points yet (or a status other than final) and a projection
const qlUdLeft = (c) => (c ? c.p.filter((p) => p[5] !== 'final' && p[5] !== 'nogame' && !p[4]).length : null);
const qlDkLeft = (c) => (c ? c.p.filter((p) => (typeof p[4] === 'string' ? p[4] !== 'final' : !isNum(p[2])) && p[3] > 0).length : null);
// a link above an opened pod or group, back up to the quick look
const qlBack = (target) => el('a', { href: '#', cls: 'ql-back', text: '↑ Back to the quick look',
  onclick: (e) => { if (e && e.preventDefault) e.preventDefault(); if (target.scrollIntoView) target.scrollIntoView({ behavior: 'smooth', block: 'start' }); } });
const qlLast = (n) => String(n).replace(/\s+(Jr\.?|Sr\.?|II|III|IV|V)$/i, '').split(' ').slice(-1)[0];

// every team still alive, in one shape: where it stands against the line, its chance, what it is playing for
function qlRows(J, started) {
  const U = J.ud, K = J.dk, fin = !!J.final_round, rows = [];
  const P = new Map((J.players || []).map((p) => [norm(p.name), p]));
  const flags = (names) => names.map((n) => P.get(norm(n))).filter((p) => p && (p.src === 'out (your note)' || p.src === 'questionable'))
    .map((p) => ({ name: p.name, out: p.src !== 'questionable' }));
  // the line: the score to beat for the last place that goes on (the k-th best of the others). Ahead of it = in.
  const stand = (mine, others, k, val) => {
    const o = others.filter((c) => isNum(val(c))).sort((a, b) => val(b) - val(a));
    const line = o.length >= k ? o[k - 1] : null;
    return { line, place: isNum(mine) ? 1 + o.filter((c) => val(c) > mine).length : null, gap: line && isNum(mine) ? mine - val(line) : null };
  };
  (U ? U.teams : []).forEach((t, i) => {
    const pod = U.pods[t.pod];
    const me = pod && (pod.cards.find((c) => c.sel) || pod.cards.find((c) => c.me));
    if (!me) return;
    const k = fin ? 1 : t.slots || 1;
    const val = (c) => (started ? qlPts(c) : c.exp);
    const proj = isNum(me.proj) ? me.proj : me.exp;
    const pts = isNum(qlPts(me)) ? qlPts(me) : t.pts;
    const s = stand(started ? pts : proj, pod.cards.filter((c) => c !== me), k, val);
    if (U.final && isNum(t.rank)) s.place = t.rank;   // bbmdb's final place
    rows.push({ site: 'UD', t, code: t.code || `Underdog ${i + 1}`, contest: t.t, size: t.size, k, pts, proj, ...s,
      left: qlUdLeft(me), lineLeft: qlUdLeft(s.line), chance: U.final ? null : t.p_sim, pre: t.p_pre, even: t.size ? k / t.size : null,
      result: U.final ? (t.now ? 'in' : 'out') : null, flags: flags(me.p.map((p) => p[0])), seat: t.seat, seatHow: t.seat_how,
      goal: fin ? `Win the final (${t.size} teams)` : `${k} of ${t.size} go${k > 1 ? '' : 'es'} to the week ${J.week + 1} final` });
  });
  (K ? K.teams : []).forEach((t) => {
    const g = t.group, me = g ? g.find((c) => c.me) : null;
    const k = t.k || 1, size = t.group_size || t.size;
    const val = (c) => (started ? qlPts(c) : c.proj);
    const pts = me ? qlPts(me) : isNum(t.now) ? t.now : isNum(t.pts) ? t.pts : null;
    const s = g ? stand(started ? pts : t.proj, g.filter((c) => !c.me), k, val) : { line: null, place: null, gap: null };
    const res = t.res && t.res.settled ? t.res : null;
    rows.push({ site: 'DK', t, code: t.code, contest: t.contest, size, k, pts, proj: t.proj, ...s, expPlace: t.exp_place,
      left: me ? qlDkLeft(me) : (t.my_pending || []).length, lineLeft: qlDkLeft(s.line), chance: res ? null : t.p_win, pre: t.p_pre,
      even: size ? k / size : null, result: res ? (res.adv ? 'in' : 'out') : null, res, flags: flags((t.roster || []).map((p) => p[0])),
      seat: t.seat, seatHow: t.seat_how, lose: t.lose,
      goal: fin ? `Win the final (${isNum(size) ? size.toLocaleString() : '?'} entries)` : `Win the group of ${size}: a seat in its final` });
  });
  return rows;
}

// ------------------------------------------------ expected winnings: each team's chance times what its finals seat is worth,
// plus (DraftKings) the cash a week-16 loser gets times the chance of losing (late_weeks.py; week 16 only)
function qlEv(J) {
  const H = [['Underdog', J.ud && J.ud.head], ['DraftKings', J.dk && J.dk.head]].filter(([, h]) => h && isNum(h.ev));
  if (!H.length) return null;
  return { now: H.reduce((a, [, h]) => a + h.ev, 0), pre: H.reduce((a, [, h]) => a + (h.ev_pre || 0), 0), parts: H.map(([s, h]) => `${s} ${usd0(h.ev)}`) };
}
function qlWorth(r) {   // this team's expected winnings now (a settled result counts as 1 or 0)
  if (!isNum(r.seat)) return null;
  const p = r.result ? (r.result === 'in' ? 1 : 0) : r.chance;
  return isNum(p) ? p * r.seat + (1 - p) * (r.lose || 0) : null;
}

function qlDraw(box, J, open, ctx) {
  const { started, over } = ctx;
  box.replaceChildren();
  qlTop(box, J, ctx);
  if (!over) qlRootTop(box, J);
  qlStatus(box, J, ctx);
  const jump = box.appendChild(el('p', { cls: 'ql-jump' }));
  const fs = !over && J.final_sweat ? qlFinal(box, J) : null;
  const rows = qlRows(J, started);
  const parts = fs ? [['The final sweat', fs]] : [];
  if (rows.length) parts.push(['Your teams', qlTeams(box, J, rows, open, ctx)]);
  if (!over) { const r = qlRoot(box, J); if (r) parts.push(['Who to root for', r]); }
  if (open.end) parts.push(['The details', open.end]);
  // jump links, for a phone: the list of teams is long
  for (const [label, target] of parts) {
    jump.append(el('a', { href: '#', text: label + ' ↓', onclick: (e) => { if (e && e.preventDefault) e.preventDefault(); if (target.scrollIntoView) target.scrollIntoView({ behavior: 'smooth', block: 'start' }); } }));
  }
}

// ------------------------------------------------ the top line: advances and expected winnings, each site and both
// (owner: "UD adv, DK adv, total adv, UD EV, DK EV and total EV"). Advances: Underdog teams to the next week and
// DraftKings group wins, expected (or counted once the results are in); EV: expected winnings from here (qlEv).
function qlTop(box, J, ctx) {
  const uh = J.ud && J.ud.head, kh = J.dk && J.dk.head, fin = !!J.final_round;
  const uAdv = uh ? (isNum(uh.reached) ? uh.reached : uh.sim) : null, uDone = uh && isNum(uh.reached);
  const kAdv = kh ? (kh.results && kh.settled ? kh.won : kh.exp) : null, kDone = kh && kh.results && kh.settled;
  const sum = (a, b) => (isNum(a) || isNum(b) ? (a || 0) + (b || 0) : null);
  const cells = [];
  const fmtA = (v) => (isNum(v) ? (Number.isInteger(v) ? String(v) : v.toFixed(2)) : '–');
  const was = (v, f) => (ctx.started && isNum(v) ? `${f(v)} at kickoff` : '');
  const adv = fin ? 'wins' : 'adv';
  const what = fin ? 'finals expected to be won' : `expected to reach week ${J.week + 1}`;
  if (uh) cells.push([`UD ${adv}`, fmtA(uAdv), uDone ? `of ${uh.alive}, counted` : was(uh.pre, fmtA), `Underdog teams ${uDone ? (fin ? 'that won' : 'that went on') : what}`]);
  if (kh) cells.push([`DK ${adv}`, fmtA(kAdv), kDone ? `of ${kh.alive}, counted` : was(kh.pre, fmtA), `DraftKings ${fin ? 'finals' : 'group wins'} ${kDone ? 'counted' : 'expected'}`]);
  if (uh && kh) cells.push([`Total ${adv}`, fmtA(sum(uAdv, kAdv)), was(sum(uh.pre, kh.pre), fmtA), 'Underdog and DraftKings together']);
  const uEv = uh && isNum(uh.ev) ? uh.ev : null, kEv = kh && isNum(kh.ev) ? kh.ev : null;
  if (isNum(uEv)) cells.push(['UD EV', usd0(uEv), was(uh.ev_pre, usd0), 'Underdog: expected winnings from here (each team\'s chance times what a finals seat is worth)']);
  const kEst = (J.dk && J.dk.teams || []).some((t) => /^estimate/.test(t.seat_how || '')) ? '~' : '';
  if (isNum(kEv)) cells.push(['DK EV', kEst + usd0(kEv), was(kh.ev_pre, usd0), 'DraftKings: expected winnings from here (each lineup\'s chance times its finals seat, plus the cash a week-16 loser gets)' + (kEst ? '; ~: a seat value is partly estimated' : '')]);
  if (isNum(uEv) && isNum(kEv)) cells.push(['Total EV', usd0(uEv + kEv), was(sum(uh.ev_pre, kh.ev_pre), usd0), 'Both sites\' expected winnings from here']);
  if (!cells.length) return;
  box.append(el('div', { cls: 'ql-top', role: 'group', 'aria-label': 'Advances and expected winnings' },
    cells.map(([k, v, sub, title]) => el('div', { cls: 'ql-top-c', title }, [el('small', { text: k }), el('b', { text: v }), sub ? el('small', { text: sub }) : null]))));
}

// ------------------------------------------------ the second top line: who to root for and against in the rest of the
// week's games (owner, 2026-12-26), the biggest effects first; the full list is under "Who to root for"
const QL_ROOT_N = 5;
function qlRootTop(box, J) {
  const left = new Set((J.games || []).flatMap((g) => String(g).split(' at ')));
  const zero = (p) => p.src === 'out (your note)' || p.src === 'out' || /no props/.test(p.src || '');
  const P = (J.players || []).filter((p) => left.has(p.team) && !zero(p) && isNum(p.total) && Math.abs(p.total) >= 0.02)
    .sort((a, b) => Math.abs(b.total) - Math.abs(a.total));
  if (!P.length) return;
  const G = qlGames(J);
  const when = (p) => { const g = G.find((x) => !x.final && (x.away === p.team || x.home === p.team)); return g ? (g.status ? 'on now' : isNum(g.t) ? qlWhen(g.t) : '') : ''; };
  const chip = (p) => el('span', { cls: 'ql-rt-p ' + (p.total > 0 ? 'up' : 'down'), title: `${p.total > 0 ? 'Root for' : 'Root against'} ${p.name}: a big game from him moves your expected advances by ${p.total > 0 ? '+' : '−'}${Math.abs(p.total).toFixed(2)}` },
    [el('b', { text: `${p.total > 0 ? '▲' : '▼'} ${p.name}` }),
      p.src === 'questionable' ? el('span', { cls: 'ql-tag q', title: 'questionable: plays in half the simulations', text: 'Q' }) : null,
      el('small', { text: ` ${p.team}${when(p) ? ' · ' + when(p) : ''}` })]);
  const row = (label, list) => (list.length ? el('div', { cls: 'ql-rt-row' }, [el('span', { cls: 'ql-rt-k', text: label }), ...list.map(chip)]) : null);
  box.append(el('div', { cls: 'ql-roottop', role: 'group', 'aria-label': 'Who to root for in the rest of the week' }, [
    row('Root for', P.filter((p) => p.total > 0).slice(0, QL_ROOT_N)),
    row('Against', P.filter((p) => p.total < 0).slice(0, QL_ROOT_N)),
  ]));
}

// ------------------------------------------------ the final sweat (owner, 2026-12-28: "a section for the MNF final
// sweat"): once only the week's last game is left, J.final_sweat (build/final_sweat.py): what the week can still pay,
// what each team still in doubt needs against each rival, and each player's points in dollars
const FS_RIVALS = 3;     // rivals shown per team before "more" (the closest first)
const FS_LONG = 0.01;    // teams under this chance fold into "Long shots"
function qlFinal(box, J) {
  const F = J.final_sweat, M = F.money || {};
  const G = (J.live && J.live.games || []).filter((x) => F.games.includes(x.game));
  const mon = G.length && G.every((x) => x.kickoff && new Date(x.kickoff).toLocaleDateString('en-US', { weekday: 'long', timeZone: 'America/New_York' }) === 'Monday');
  const on = G.some((x) => x.state === 'in');
  const score = G.map((x) => (x.state === 'pre' ? x.game : `${x.away} ${x.a_score}, ${x.home} ${x.h_score}${x.detail ? ` (${x.detail})` : ''}`)).join(' · ');
  const wrap = el('div', { cls: 'ql-block ql-target fs' });
  wrap.append(el('div', { cls: 'ql-head' }, [el('h3', { text: `${mon ? 'Monday night' : 'The last game'}: the final sweat` }), el('span', { cls: 'ql-muted', text: score })]));
  wrap.append(el('p', { cls: 'cap', text: `From ${F.n_sim.toLocaleString()} simulations of what is left${on ? ', re-run every pass while the game is on' : ''}. ` +
    'Each Underdog team pays its finals seat if it goes through; each DraftKings lineup pays its seat if it wins its group, otherwise the loser\'s cash.' }));
  const at = (a) => { const x = (M.at_least || []).find((r) => r[0] === a); return x ? x[1] : null; };
  const cells = [['Average', usd0(M.mean), `UD ${usd0(M.ud)} + DK ${usd0(M.dk)}`], ['Typical', usd0(M.p50), 'half the runs end below'],
    ['Floor', usd0(M.p10), '9 runs in 10 end above'], ['$1,000+', w16pct(at(1000)), 'of the runs'], ['$3,000+', w16pct(at(3000)), 'of the runs'], ['Best run', usd0(M.best), 'the luckiest simulation']];
  wrap.append(el('div', { cls: 'fs-money' }, cells.map(([k, v, s]) => el('div', { cls: 'fs-c' }, [el('small', { text: k }), el('b', { text: v }), el('small', { text: s })]))));
  const cnt = (F.ud_counts || []).filter((r) => r[1] >= 0.0005).sort((a, b) => b[1] - a[1]);
  if (cnt.length) wrap.append(el('p', { cls: 'fs-line' }, [el('b', { text: 'Underdog teams through: ' }), cnt.map(([n, p]) => `${n} in ${w16pct(p)}`).join(' · ')]));

  // what each team needs
  if ((F.teams || []).length) {
    wrap.append(el('h4', { cls: 'fs-h', text: 'What each team needs' }));
    wrap.append(el('p', { cls: 'cap', text: 'Exact best-ball arithmetic on the points now, the other players still to play at their projections. ' +
      'A player still to play adds only what he scores over the player he would replace: "(over 4.1)" means his first 4.1 points add nothing. ' +
      'A player on both lineups cancels once he clears both floors. DraftKings teams in DraftKings points, Underdog teams in Underdog points.' }));
    const longs = F.teams.filter((t) => t.p < FS_LONG);
    let longBox = null;
    for (const t of F.teams) {
      const site = t.site === 'dk' ? 'DraftKings' : 'Underdog';
      const spots = t.site === 'dk' ? 'win the group' : (t.k > 1 ? `finish in the top ${t.k} of ${t.size}` : `finish 1st of ${t.size}`);
      const card = el('div', { cls: 'fs-team' });
      card.append(el('div', { cls: 'fs-t-head' }, [
        el('b', { text: t.name }), el('span', { cls: 'ql-muted', text: ` ${site}` }),
        el('span', { cls: 'fs-p', text: w16pct(t.p) }),
        el('span', { cls: 'ql-muted', text: `seat ${usd0(t.seat)}${t.lose ? `, else ${usd0(t.lose)}` : ''} · you ${f1(t.you)} now${t.mine.length ? ` · to play: ${t.mine.join(', ')}` : ' · you\'re done'}` }),
      ]));
      const li = (r) => {
        const x = el('li');
        x.append(el('span', { cls: 'fs-who', text: `${r.label} ${f1(r.now)}${r.theirs.length ? '' : ' (done)'}` }), ': ',
          el('b', { cls: r.kind === 'them' ? 'down' : 'up', text: r.need }));
        for (const s of r.shared || []) x.append(el('small', { cls: 'ql-muted', text: ` · ${s.name} is on both: cancels once he clears ${f1(s.floor)}` }));
        return x;
      };
      card.append(el('ul', { cls: 'fs-rivals' }, t.rivals.slice(0, FS_RIVALS).map(li)));
      if (t.rivals.length > FS_RIVALS) {
        card.append(el('details', { cls: 'fs-more' }, [el('summary', { text: `${t.rivals.length - FS_RIVALS} more rival${t.rivals.length - FS_RIVALS > 1 ? 's' : ''}, further back` }),
          el('ul', { cls: 'fs-rivals' }, t.rivals.slice(FS_RIVALS).map(li))]));
      }
      const notes = [`You need to ${spots}`];
      if (t.k > 1) notes.push(`${t.k - 1} of the rivals listed can still finish ahead of you`);
      if (t.out_of_reach) notes.push(`${t.out_of_reach} already out of reach`);
      if (t.implied) notes.push(`${t.implied} more ${t.implied > 1 ? 'are' : 'is'} passed whenever the lines above hold`);
      if (t.safe) notes.push(`${t.safe} other${t.safe > 1 ? 's' : ''} can't realistically pass you`);
      card.append(el('small', { cls: 'ql-muted', text: notes.join('. ') + '.' }));
      if (t.p < FS_LONG) {
        if (!longBox) longBox = el('details', { cls: 'fs-more' }, el('summary', { text: `Long shots, under ${FS_LONG * 100}% (${longs.length})` }));
        longBox.append(card);
      } else wrap.append(card);
    }
    if (longBox) wrap.append(longBox);
  }

  // each player, in dollars
  const P = F.players || [];
  if (P.length) {
    wrap.append(el('h4', { cls: 'fs-h', text: 'Root for, in dollars' }));
    wrap.append(el('p', { cls: 'cap', text: 'Your expected winnings by where each player\'s final points land (the simulations cut at his 10th, 25th, 50th, 75th and 90th percentiles), everyone else left to chance. ' +
      'Underdog points, with DraftKings points in brackets. Biggest swing first.' }));
    const rng = (b) => `${f1(b[0])}–${f1(b[1])}`;
    const tb = el('tbody');
    for (const p of P) {
      const b = p.bands[p.best], w = p.bands.reduce((a, x) => (x[5] < a[5] ? x : a), p.bands[0]);
      const so = isNum(p.left) && p.left < 1 ? `${f1(p.now_ud)} so far` : 'to play';
      tb.append(el('tr', {}, [
        el('td', {}, [el('b', { text: p.name }), el('small', { cls: 'ql-muted', text: ` ${p.team} ${p.pos} · ${so}` })]),
        el('td', {}, [el('b', { cls: 'up', text: rng(b) }), el('small', { cls: 'ql-muted', text: ` (${rng(b.slice(2))})` })]),
        el('td', { cls: 'num' }, [el('b', { text: usd0(b[5]) })]),
        el('td', {}, [el('span', { cls: 'down', text: rng(w) }), el('small', { cls: 'ql-muted', text: ` ${usd0(w[5])}` })]),
        el('td', { cls: 'num', text: usd0(p.swing) }),
        el('td', { cls: 'fs-bands' }, p.bands.map((x, i) => el('span', { cls: i === p.best ? 'up' : '', title: `${rng(x)} Underdog points (${rng(x.slice(2))} DraftKings), ${w16pct(x[4])} of the runs: ${usd0(x[5])}, ${x[6].toFixed(2)} Underdog teams through, ${w16pct(x[7])} DraftKings group wins`, text: `${rng(x)}: ${usd0(x[5])}` }))),
      ]));
    }
    wrap.append(el('div', { cls: 'tbl-wrap fs-tbl' }, el('table', { cls: 'data' }, [
      el('thead', {}, el('tr', {}, ['Player', 'Best for you', 'EV there', 'Worst for you', 'Swing', 'Every band'].map((h, i) => el('th', { cls: i === 2 || i === 4 ? 'num' : '', text: h })))),
      tb])));
  }
  box.append(wrap);
  return wrap;
}

// ------------------------------------------------ one status line: when the numbers were built, props, games final
function qlStatus(box, J, ctx) {
  const G = qlGames(J), now = Date.now();
  const done = G.filter((g) => g.final), n = J.n_games || G.length;
  const built = qlMs(J.built), U = J.ud;
  const upcoming = G.filter((g) => !g.final && !g.status && isNum(g.t) && g.t > now).sort((a, b) => a.t - b.t);
  const missed = G.filter((g) => !g.final && isNum(g.t) && isNum(built) && g.t < now && g.t > built);   // kicked off after the build
  const kicked = G.some((g) => isNum(g.t) && g.t <= now);
  const head = ctx.over ? `Week ${J.week} is over.` : !ctx.started ? (kicked ? 'Numbers from before kickoff.' : 'Before kickoff.') : `${done.length} of ${n} games final.`;
  const bits = [`Numbers built ${qlWhen(built)} (${qlAgo(built)})`];
  if (!ctx.over && J.props) bits.push(`sportsbook props from ${qlWhen(qlMs(J.props))} (${qlAgo(qlMs(J.props)).replace(' ago', ' old')})`);
  if (U && U.fetched) bits.push(`Underdog pods read from bbmdb ${qlAgo(qlMs(U.fetched))}`);
  const s = el('div', { cls: 'ql-status' + (missed.length ? ' stale' : '') }, [el('b', { text: head + ' ' }), bits.join(' · ') + '. ']);
  if (done.length && !ctx.over) {
    const sc = (g) => (isNum(g.away_score) && isNum(g.home_score) ? `${g.away} ${g.away_score}, ${g.home} ${g.home_score}` : g.game);
    const last = done.slice().sort((a, b) => (b.t || 0) - (a.t || 0));
    s.append(`Final: ${last.slice(0, 4).map(sc).join(' · ')}${last.length > 4 ? ` and ${last.length - 4} more` : ''}. `);
  }
  if (upcoming.length && !ctx.over) s.append(`Next kickoff: ${upcoming.filter((g) => g.t === upcoming[0].t).map((g) => g.game).join(', ')}, ${qlWhen(upcoming[0].t)}. `);
  if (missed.length) s.append(el('b', { text: `${missed.length === 1 ? `${missed[0].game} has` : `${missed.length} games have`} kicked off since this build: not in these numbers yet. ` }));
  s.append(el('span', { cls: 'ql-muted', text: 'The page shows the last build: rebuild (py build/run_all.py) and reload for newer numbers.' }));
  box.append(s);
  const news = [];
  if (!ctx.over && J.noted_out && J.noted_out.length) news.push(el('span', { cls: 'ql-tag out', text: 'Out' }), ` ${J.noted_out.join(', ')} (your news: 0 points in every simulation). `);
  if (!ctx.over && J.questionable && J.questionable.length) news.push(el('span', { cls: 'ql-tag q', text: 'Q' }), ` ${J.questionable.join(', ')} (questionable: plays in half the simulations).`);
  if (news.length) box.append(el('div', { cls: 'ql-news' }, news));
}

// ------------------------------------------------ every team still alive, most at stake first
function qlTeams(box, J, rows, open, ctx) {
  const { started, over } = ctx, fin = !!J.final_round, U = J.ud, K = J.dk;
  const nu = rows.filter((r) => r.site === 'UD').length, nk = rows.length - nu;
  const wrap = el('div', { cls: 'ql-block ql-target' });
  const head = el('div', { cls: 'ql-head' }, [el('h3', { text: over ? `Your ${rows.length} teams in week ${J.week}` : `Your ${rows.length} teams still alive` })]);
  let mode = 'chance';
  const list = el('div', { cls: 'ql-list' });
  const seg = el('div', { cls: 'seg', role: 'group', 'aria-label': 'Order' });
  const ev = qlEv(J);
  const modes = over ? [] : [['chance', 'Best chance first'], ['close', 'Closest to the line']].concat(ev ? [['worth', 'Most money first']] : []);
  for (const [m, label] of modes) {
    seg.append(el('button', { type: 'button', 'aria-pressed': m === mode ? 'true' : 'false', text: label,
      onclick: () => { mode = m; seg.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', b.textContent === label ? 'true' : 'false')); draw(); } }));
  }
  if (modes.length) head.append(seg);
  // one line of totals
  const uh = U && U.head, kh = K && K.head;
  const tot = [];
  if (uh) {
    tot.push(isNum(uh.reached) ? `Underdog: ${uh.reached} of ${nu} ${fin ? 'won' : 'went on'} (${f1(uh.pre)} expected at kickoff)`
      : `Underdog: ${fin ? f2(uh.sim) : f1(uh.sim)} of ${nu} expected to ${fin ? 'win' : 'go on'}${started && isNum(uh.pre) ? ` (${fin ? f2(uh.pre) : f1(uh.pre)} at kickoff)` : ''}`);
  }
  if (kh) {
    tot.push(kh.results && kh.settled ? `DraftKings: ${fin ? usd(kh.cash) + ' won' : `${kh.won} of ${nk} groups won`} (${f2(kh.pre)} expected at kickoff)`
      : `DraftKings: ${f2(kh.exp)} of ${nk} ${fin ? 'finals' : 'groups'} expected to be won${started && isNum(kh.pre) ? ` (${f2(kh.pre)} at kickoff)` : ''}`);
  }
  if (ev) tot.push(over ? `finals seats worth about ${usd0(ev.now)}` : `expected winnings from here ${usd0(ev.now)}${started ? ` (${usd0(ev.pre)} at kickoff)` : ''}`);
  const evHow = ev ? ' Worth: the chance times what a seat in the final is worth to that team beyond what it was already paid, plus (DraftKings) the chance of losing times the cash a week-16 loser gets. ' +
    'A seat: where the final\'s payout table is on file (DraftKings from its app; Underdog where a whole table is known), its average seat scaled by how the team compares with the likely finalists in a simulation of week 17, so a strong team\'s seat is worth more than average and a weak one\'s less. ' +
    'Otherwise Underdog: the finals prize pool per seat minus the Qual and QF payments (The Frenchie 3 but Superflex borrows The Frenchie 3\'s pool: its own is not known). Marked ~: partly estimated (hover a seat for how it was found). ' +
    'Finals pay mostly at the top, so a seat\'s worth leans on a small chance of a big prize: most seats get far less.' : '';
  const lineDef = fin ? 'over / under the line: points ahead of second place, or behind first' : 'over / under the line: points ahead of the first team out, or behind the last team in';
  wrap.append(head);
  capMore(wrap.appendChild(el('div', { cls: 'cap' })), `${tot.join(' · ')}. Tap a team for its ${fin ? 'final' : 'pod or group'} below.`,
    (started ? `Place: by points so far; ${lineDef}. "left": players still to play or playing. Chance: the simulation's, now and at kickoff.`
      : `Before kickoff, place and line come from the projections (Underdog: bbmdb's; DraftKings: the simulation's); ${lineDef}. Chance: the simulation's (sportsbook props), so an Underdog team can be under bbmdb's line and still have a good chance. Equal odds: the spots that go on divided by the teams.`) +
    ' Order: best chance first, or closest to the line (the smallest gap either way)' + (ev ? ', or most money first (expected winnings).' : '.') + evHow);
  const order = (a, b) => {
    if (over) return (b.result === 'in') - (a.result === 'in') || (b.pre || 0) - (a.pre || 0);
    if (mode === 'worth') return (qlWorth(b) || 0) - (qlWorth(a) || 0) || (b.chance || 0) - (a.chance || 0);
    if (mode === 'close') return (isNum(a.gap) ? Math.abs(a.gap) : 1e9) - (isNum(b.gap) ? Math.abs(b.gap) : 1e9) || (b.chance || 0) - (a.chance || 0);
    return (b.chance || 0) - (a.chance || 0) || (b.pre || 0) - (a.pre || 0);
  };
  const draw = () => {
    list.replaceChildren(...rows.slice().sort(order).map((r) => qlTeamRow(r, J, ctx, open)));
  };
  draw();
  wrap.append(list);
  box.append(wrap);
  return wrap;
}

function qlTeamRow(r, J, ctx, open) {
  const { started, over } = ctx, fin = !!J.final_round;
  const go = r.site === 'UD' ? open.ud : open.dk;
  const b = el('button', { type: 'button', cls: 'ql-row' + (r.result === 'in' || (!r.result && started && isNum(r.gap) && r.gap > 0) ? ' in' : ''),
    title: `Open ${r.code}'s ${r.site === 'UD' ? (fin ? 'final' : 'pod') : fin ? 'final' : 'group'} below`, onclick: () => { if (go) go(r.t); } });
  const cell = (cls, big, small, bigCls) => el('span', { cls: 'ql-c ' + cls }, [el('b', { cls: bigCls || null, text: big }), small == null ? null : el('small', { text: small })]);
  // points so far / projection
  const ptsCell = started || over
    ? cell('ql-pts', f1(r.pts), over ? 'points' : `so far${isNum(r.proj) ? ` · proj ${f1(r.proj)}` : ''}${isNum(r.left) ? ` · ${r.left} left` : ''}`)
    : cell('ql-pts', f1(r.proj), 'projected points');
  // where it stands against the line
  let lineCell;
  if (r.res) lineCell = cell('ql-line', `${ordinal(r.res.place)} of ${r.res.size}`, `${f1(r.res.pts)} pts, DraftKings' result`);
  else if (isNum(r.place)) {
    const g = r.gap;
    const gapTxt = !isNum(g) ? (r.k >= r.size ? 'everyone goes on' : '') : `${g >= 0 ? '+' : '−'}${Math.abs(g).toFixed(1)} ${g >= 0 ? 'over' : 'under'} the line`;
    const lefts = started && !over && isNum(r.left) && isNum(r.lineLeft) ? ` · you ${r.left} left, line ${r.lineLeft}` : '';
    lineCell = el('span', { cls: 'ql-c ql-line' }, [el('b', { text: `${started || over ? '' : 'proj. '}${ordinal(r.place)} of ${r.size}` }),
      el('small', {}, [el('span', { cls: isNum(g) ? (g >= 0 ? 'up' : 'down') : '', text: gapTxt }), lefts])]);
  } else lineCell = cell('ql-line', isNum(r.expPlace) ? `exp. ${f1(r.expPlace)}` : '–', isNum(r.expPlace) ? `average place of ${isNum(r.size) ? r.size.toLocaleString() : '?'}` : 'no group on file');
  // chance now against before kickoff
  let chanceCell;
  if (r.result) chanceCell = el('span', { cls: 'ql-c ql-chance' }, [el('b', { cls: r.result === 'in' ? 'adv-yes' : 'adv-no', text: r.result === 'in' ? (fin ? '✓ won' : '✓ went on') : '✗ out' }),
    el('small', { text: `${w16pct(r.pre)} at kickoff` })]);
  else {
    const d = started && isNum(r.chance) && isNum(r.pre) ? r.chance - r.pre : 0;
    chanceCell = el('span', { cls: 'ql-c ql-chance' }, [el('b', { cls: Math.abs(d) >= 0.005 ? (d > 0 ? 'up' : 'down') : null, text: w16pct(r.chance) }),
      el('small', { text: started ? `${w16pct(r.pre)} at kickoff` : `equal odds ${w16pct(r.even)}` })]);
  }
  // what it is playing for, and its players out or questionable
  const forCell = el('span', { cls: 'ql-c ql-for' }, [el('small', { text: r.goal })]);
  const worth = qlWorth(r);
  if (isNum(r.seat) && r.result !== 'out') {
    const est = /^estimate/.test(r.seatHow || '') ? '~' : '';
    const was = started && !r.result && isNum(r.pre) ? ` (${usd0(r.pre * r.seat + (1 - r.pre) * (r.lose || 0))} at kickoff)` : '';
    const lose = !r.result && r.lose ? ` · ${usd0(r.lose)} if it loses` : '';
    forCell.append(el('small', { cls: 'ql-worth', title: r.seatHow ? `Seat value: ${r.seatHow}` : null,
      text: r.result ? `a finals seat: ${est}${usd0(r.seat)}` : `worth ${est}${usd0(worth)}${was} · seat ${est}${usd0(r.seat)}${lose}` }));
  }
  for (const f of r.flags) forCell.append(el('span', { cls: 'ql-tag ' + (f.out ? 'out' : 'q'), title: f.out ? `${f.name}: out (your news), 0 points` : `${f.name}: questionable, plays in half the simulations`, text: `${qlLast(f.name)} ${f.out ? 'out' : 'Q'}` }));
  b.append(el('span', { cls: 'ql-site ' + r.site.toLowerCase(), text: r.site }),
    el('span', { cls: 'ql-c ql-name' }, [el('b', { text: r.code }), el('small', { text: r.contest })]),
    ptsCell, lineCell, chanceCell, forCell);
  return b;
}

// ------------------------------------------------ who to root for: the games on now and next, the players that matter
function qlIndex(J) {   // player -> your teams that have him, and your teams whose opponents have him
  const ix = new Map();
  const add = (name, code, mine) => {
    const k = norm(name);
    if (!ix.has(k)) ix.set(k, { mine: new Set(), opp: new Set() });
    ix.get(k)[mine ? 'mine' : 'opp'].add(code);
  };
  const U = J.ud, K = J.dk;
  (U ? U.teams : []).forEach((t, i) => {
    const pod = U.pods[t.pod];
    for (const c of (pod ? pod.cards : [])) for (const p of c.p) add(p[0], t.code || `Underdog ${i + 1}`, !!c.sel);
  });
  for (const t of (K ? K.teams : [])) {
    for (const p of t.roster || []) add(p[0], t.code, true);
    for (const c of t.group || []) if (!c.me) for (const p of c.p) add(p[0], t.code, false);
  }
  return ix;
}
function qlCodes(list, max = 8) {   // team codes, a line break never inside one (P476-07 keeps its hyphen together)
  const c = list.map((x) => String(x).replace(/-/g, '\u2011'));
  return c.length > max ? `${c.slice(0, max).join(' ')} +${c.length - max}` : c.join(' ');
}
function qlRoot(box, J) {
  const P = (J.players || []).filter((x) => x.ud_mine + x.ud_opp + x.dk_mine + x.dk_field > 0);
  if (!P.length) return null;
  const fin = !!J.final_round, now = Date.now(), ix = qlIndex(J);
  const sides = (p) => {
    const x = ix.get(norm(p.name)) || { mine: new Set(), opp: new Set() };
    return { mine: [...x.mine], opp: [...x.opp].filter((c) => !x.mine.has(c)) };
  };
  const G = qlGames(J);
  const upcoming = G.filter((g) => !g.final && !g.status && (!isNum(g.t) || g.t > now));
  const nextT = upcoming.length ? (isNum(upcoming[0].t) ? Math.min(...upcoming.map((g) => g.t).filter(isNum)) : null) : undefined;
  const state = (g) => {
    if (g.final) return 'final';
    if (g.status) return 'on';
    if (isNum(g.t) && g.t <= now) return now < g.t + QL_ON_H * 3600e3 ? 'on' : 'ended';
    if (isNum(g.t)) return g.t === nextT ? 'next' : 'later';
    return g === upcoming[0] ? 'next' : 'later';
  };
  const inGame = (g) => P.filter((p) => p.team === g.away || p.team === g.home);
  const wrap = el('div', { cls: 'ql-block ql-target' });
  wrap.append(el('div', { cls: 'ql-head' }, [el('h3', { text: 'Who to root for' })]));
  const unit = fin ? 'the share of your finals\' fields you finish ahead of' : `your teams going on to week ${J.week + 1} (expected number)`;
  capMore(wrap.appendChild(el('div', { cls: 'cap' })),
    `▲ root for him: a big game helps you more than it helps your opponents. ▼ root against him: your opponents have more of him. Yours: your teams that have him. Against: your teams whose opponents have him.`,
    `The number beside each player: how much a big game from him (one standard deviation above his projection, everyone else unchanged) moves ${unit}, in the simulation; Underdog and DraftKings added together. ` +
    `Questionable players: him playing against him sitting. Players marked out by you, or with no props in a game the books cover, score 0 in every simulation, so they move nothing; they are listed under their game.`);
  // the whole week in one line: the biggest sweats left
  const liveG = new Set(G.filter((g) => ['on', 'next', 'later'].includes(state(g))).flatMap((g) => [g.away, g.home]));
  const big = P.filter((p) => liveG.has(p.team) && Math.abs(p.total) >= 0.02).sort((a, b) => Math.abs(b.total) - Math.abs(a.total)).slice(0, 6);
  if (big.length) {
    const gOf = (p) => G.find((g) => g.away === p.team || g.home === p.team);
    wrap.append(el('p', { cls: 'ql-big' }, [el('b', { text: 'Biggest sweats left this week: ' }),
      ...big.flatMap((p, i) => [i ? ' · ' : '', el('span', { cls: p.total > 0 ? 'up' : 'down', text: `${p.total > 0 ? '▲' : '▼'} ${p.name}` }),
        ` (${p.team}${gOf(p) && isNum(gOf(p).t) ? ', ' + qlWhen(gOf(p).t) : ''})`])]));
  }
  const card = (g) => qlGame(g, state(g), inGame(g), sides, J);
  const groups = [['on', 'On now'], ['next', isNum(nextT) ? `Next: ${qlWhen(nextT)}` : 'Next']];
  for (const [k, label] of groups) {
    const gs = G.filter((g) => state(g) === k);
    if (!gs.length) continue;
    wrap.append(el('div', { cls: 'ql-sub', text: label }), el('div', { cls: 'ql-games' }, gs.map(card)));
  }
  const later = G.filter((g) => state(g) === 'later');
  if (later.length) {
    const d = el('details', { cls: 'ql-fold' }, el('summary', { text: `Later this week: ${later.length} more game${later.length > 1 ? 's' : ''}` }));
    d.append(el('div', { cls: 'ql-games' }, later.map(card)));
    wrap.append(d);
  }
  const ended = G.filter((g) => state(g) === 'ended');
  if (ended.length) wrap.append(el('p', { cls: 'cap', text: `Over by the clock but not final in these numbers: ${ended.map((g) => g.game).join(', ')}. Rebuild to bring their stats in.` }));
  box.append(wrap);
  return wrap;
}

function qlGame(g, st, P, sides, J) {
  const now = Date.now();
  const c = el('div', { cls: 'ql-game' + (st === 'on' ? ' on' : '') });
  const score = isNum(g.away_score) && isNum(g.home_score) ? `${g.away} ${g.away_score}, ${g.home} ${g.home_score}` : '';
  const when = st === 'on' ? [g.status || `kicked off ${qlWhen(g.t)}`, score].filter(Boolean).join(' · ')
    : isNum(g.t) ? `${qlWhen(g.t)}${g.t - now < 36 * 3600e3 ? ' · ' + qlAgo(g.t) : ''}` : '';
  c.append(el('div', { cls: 'ql-ghead' }, [el('b', { text: g.game }), el('span', { text: when })]));
  const zero = (p) => p.src === 'out (your note)' || p.src === 'out' || /no props/.test(p.src || '');
  const live = P.filter((p) => !zero(p)).sort((a, b) => Math.abs(b.total) - Math.abs(a.total));
  const li = (p) => {
    const s = sides(p), dir = Math.abs(p.total) < 0.01 ? 0 : p.total > 0 ? 1 : -1;
    // a gameday refresh (build/live.py) gives each player in a game on now his points so far (now_ud, now_dk)
    const pts = (p.state === 'in' || p.state === 'final') && (isNum(p.now_ud) || isNum(p.now_dk)) ? `${f1(p.now_ud || 0)} UD · ${f1(p.now_dk || 0)} DK so far${p.state === 'final' ? ' · final' : ''}`
      : isNum(p.pts) ? `${f1(p.pts)} pts so far${p.status ? ' · ' + p.status : ''}` : `proj ${f1(p.m_ud)} UD · ${f1(p.m_dk)} DK`;
    return el('li', { cls: dir > 0 ? 'for' : dir < 0 ? 'against' : '' }, [
      el('span', { cls: 'ql-dir', text: dir > 0 ? '▲' : dir < 0 ? '▼' : '·', title: dir > 0 ? 'root for him' : dir < 0 ? 'root against him' : 'hardly matters' }),
      el('span', { cls: 'ql-who' }, [el('b', { text: p.name }), ` ${p.pos} ${p.team}`,
        p.src === 'questionable' ? el('span', { cls: 'ql-tag q', title: 'questionable: plays in half the simulations', text: 'Q' }) : null,
        p.src === 'done (your note)' ? el('span', { cls: 'ql-tag out', title: 'hurt (your news): his points so far are his final score', text: 'hurt, final' }) : null,
        el('small', { text: pts })]),
      el('span', { cls: 'ql-eff ' + (dir > 0 ? 'up' : dir < 0 ? 'down' : ''), text: sgn(p.total, 2), title: 'How much a big game from him moves you (see "How this was worked out")' }),
      el('span', { cls: 'ql-teams' }, [s.mine.length ? el('span', { cls: 'ql-mine', text: 'yours: ' + qlCodes(s.mine) }) : null,
        s.mine.length && s.opp.length ? ' · ' : '', s.opp.length ? el('span', { cls: 'ql-opp', text: 'against: ' + qlCodes(s.opp) }) : null]),
    ]);
  };
  const top = live.filter((p) => Math.abs(p.total) >= 0.01).slice(0, QL_TOP);
  c.append(top.length ? el('ul', { cls: 'ql-pl' }, top.map(li)) : el('p', { cls: 'ql-muted', text: 'Nobody here moves your teams much.' }));
  const rest = live.filter((p) => !top.includes(p));
  if (rest.length) {
    const d = el('details', { cls: 'ql-fold' }, el('summary', { text: `${rest.length} more player${rest.length > 1 ? 's' : ''} in this game` }));
    d.append(el('ul', { cls: 'ql-pl' }, rest.map(li)));
    c.append(d);
  }
  // players who score 0 in every simulation: yours or your opponents'
  const outs = P.filter(zero);
  const line = (list, label, cls, tip) => {
    if (!list.length) return;
    c.append(el('p', { cls: 'ql-muted ql-outs' }, [el('span', { cls: 'ql-tag ' + cls, text: label, title: tip }), ' ',
      list.map((p) => { const s = sides(p); return `${p.name}${s.mine.length ? ` (yours: ${qlCodes(s.mine, 4)})` : ''}${!s.mine.length && s.opp.length ? ` (against: ${qlCodes(s.opp, 4)})` : ''}`; }).join(', ')]));
  };
  line(outs.filter((p) => p.src === 'out (your note)'), 'Out, your news', 'out', 'You marked him out: 0 points in every simulation');
  line(outs.filter((p) => p.src !== 'out (your note)' && sides(p).mine.length), 'Counted out', 'zero',
    'Ruled out, or no props in a game the books cover: 0 points in every simulation. If he plays, rebuild once the books post his props.');
  return c;
}
