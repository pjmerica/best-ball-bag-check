/* Seasons 2024 onward and the hall of fame (tabs "Seasons" and "Hall of fame"). Loaded after app.js, w15_results.js
   and teams.js; reads data/seasons.json (build/seasons.py): DraftKings' contest entry history, every season-long
   best-ball lineup since 2024, and every lineup that reached a week 17 final, with its roster. No ids, no usernames. */
'use strict';

let SEAS = null;
function loadSeasons() {
  if (!SEAS) {
    const get = (u) => fetch(u, { cache: 'no-cache' }).then((r) => r.json());
    // data/ud_seasons.json (build/ud_seasons.py): Underdog 2024-25 rebuilt from the exposure exports; optional.
    // data/dk_2025.json (build/dk_2025.py): DraftKings 2025 rosters from the owner's tracker sheet with real results; optional.
    // data/ud_money.json (build/ud_money.py): every Underdog entry and prize from the owner's transactions file; optional.
    SEAS = Promise.all([get('data/seasons.json'), get('data/ud_seasons.json').catch(() => null), get('data/dk_2025.json').catch(() => null),
      get('data/ud_money.json').catch(() => null)])
      .then(([j, ud, dk25, udm]) => { j.ud = ud; j.dk25 = dk25; j.udm = udm; SEAS = j; return j; });
  }
  return Promise.resolve(SEAS);
}
// draw now if the file is already here (re-renders, theme switch), else once it arrives
function withSeasons(box, f) {
  if (SEAS && !(SEAS instanceof Promise)) { box.replaceChildren(); f(SEAS); return; }
  box.replaceChildren(el('p', { cls: 'cap', text: 'Loading…' }));
  loadSeasons().then((J) => { box.replaceChildren(); f(J); })
    .catch((e) => box.replaceChildren(el('p', { cls: 'cap', text: 'No season history yet (' + e.message + ').' })));
}

const usd = (v) => (isNum(v) ? (v < 0 ? '−\u2060$' : '$') + Math.abs(v).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '–');
const usd0 = (v) => (isNum(v) ? (v < 0 ? '−\u2060$' : '$') + Math.round(Math.abs(v)).toLocaleString() : '–');
const ordinal = (n) => { const s = ['th', 'st', 'nd', 'rd'], v = n % 100; return n.toLocaleString() + (s[(v - 20) % 10] || s[v] || s[0]); };
const SEASON_VAR = { 2024: '--s4', 2025: '--s3', 2026: '--s1' };
const seasonColor = (y) => cssVar(SEASON_VAR[y] || '--s2');

function cardOf(title, cap) {
  const c = el('div', { cls: 'card' });
  c.append(el('h3', { text: title }));
  if (cap) c.append(el('p', { cls: 'cap', text: cap }));
  return c;
}
function legendOf(items) {
  const lg = el('div', { cls: 'legend' });
  for (const it of items) {
    const i = el('i', it.line ? { cls: 'line' } : {});
    i.style.background = it.color;
    lg.append(el('span', {}, [i, it.name]));
  }
  return lg;
}

// ------------------------------------------------------------------ ALL-TIME MONEY, both sites
// By NFL season. A season's January playoff contests count with it: seasons.json "playoffs" and ud_money.json's
// kind "playoffs" both carry the season the contests were drafted in (2025 = January 2026).
const moneyNet = (v) => el('span', { cls: v > 0.005 ? 'up' : v < -0.005 ? 'down' : '', text: usd(v) });
function moneyAllTime(J) {
  const S = J.seasons || [], P = J.playoffs || [], M = J.udm;
  const UM = M ? M.seasons : [];
  const years = [...new Set(S.map((s) => s.season).concat(P.map((p) => p.season), UM.map((r) => r.season)))].sort();
  const part = (fees, won) => ({ fees, won, net: won - fees });
  const rows = years.map((y) => {
    const d = S.find((s) => s.season === y), dp = P.find((p) => p.season === y);
    const us = UM.find((r) => r.season === y && r.kind === 'season'), up = UM.find((r) => r.season === y && r.kind === 'playoffs');
    const r = { season: y, dk: d ? part(d.fees, d.cash) : null, dkp: dp ? part(dp.fees, dp.cash) : null,
      ud: us ? part(us.cost, us.won) : null, udp: up ? part(up.cost, up.won) : null, live: [], playoffs: dp ? dp.months : up ? up.months : [] };
    if (d && d.open_tickets) r.live.push(`${usd(d.open_tickets)} in DraftKings seats for later rounds (counted when they pay)`);
    if (us && us.in_play) r.live.push('Underdog season-long contests');
    if (up && up.in_play) r.live.push('Underdog playoff contests');
    return r;
  });
  const add = (list, k) => { const xs = list.map((r) => r[k]).filter(Boolean); return xs.length ? part(xs.reduce((a, x) => a + x.fees, 0), xs.reduce((a, x) => a + x.won, 0)) : null; };
  const total = { season: 'All', total: true, dk: add(rows, 'dk'), dkp: add(rows, 'dkp'), ud: add(rows, 'ud'), udp: add(rows, 'udp'), live: [] };
  for (const r of rows.concat(total)) {
    const xs = [r.dk, r.dkp, r.ud, r.udp].filter(Boolean);
    r.fees = xs.reduce((a, x) => a + x.fees, 0); r.won = xs.reduce((a, x) => a + x.won, 0); r.net = r.won - r.fees;
    r.roi = r.fees ? 100 * r.net / r.fees : null;
  }
  const other = M ? M.other.reduce((a, o) => a + o.net, 0) : null;
  return { rows, total, other, open: (S.find((s) => s.current) || {}).open_tickets || 0 };
}

function moneyCard(J) {
  const A = moneyAllTime(J), T = A.total, M = J.udm;
  const c = el('div', { cls: 'card', id: 'seasons-money' });
  c.append(el('h3', { text: 'Money, every season, both sites' }));
  capMore(c.appendChild(el('div', { cls: 'cap' })),
    'Entry fees against what came back, by NFL season. A season\'s January playoff contests count with it (2025 playoffs = January 2026). Hover a number for its fees and winnings.',
    'DraftKings: your contest entry history, season-long best ball and the January playoff contests; cash only, so a ticket into the next round counts when it pays. ' +
    'DraftKings\' other contests are not on this page. Underdog: your transactions file' + (M ? ` (${M.first} to ${M.through})` : '') + ': an entry drafted February to October counts for that season\'s ' +
    'season-long best ball, November to January for its playoff best ball. Underdog\'s other games and promotions go by calendar year, below the table. ' +
    'Deposits, withdrawals and balances are not here.');
  const dkNet = (T.dk ? T.dk.net : 0) + (T.dkp ? T.dkp.net : 0);
  const udNet = (T.ud ? T.ud.net : 0) + (T.udp ? T.udp.net : 0);
  const udLive = A.rows.some((r) => r.live.some((x) => x.startsWith('Underdog')));
  c.append(tilesOf([
    ['Best ball, both sites', usd0(T.net), `${usd0(T.won)} won on ${usd0(T.fees)} in fees (${sgn(T.roi, 0)}%)`],
    ['DraftKings', usd0(dkNet), `season-long ${usd0(T.dk ? T.dk.net : null)} · playoffs ${usd0(T.dkp ? T.dkp.net : null)}`],
    ['Underdog best ball', M ? usd0(udNet) : '–', M ? `season-long ${usd0(T.ud ? T.ud.net : null)} · playoffs ${usd0(T.udp ? T.udp.net : null)}` : 'no transactions file yet'],
    ['Still in play', A.open ? usd(A.open) : (udLive ? 'Underdog' : 'nothing'),
      (A.open ? 'DraftKings seats in later rounds, counted when they pay' : '') + (udLive ? (A.open ? '; ' : '') + 'Underdog contests still running' : '')],
  ].concat(M ? [['Everything here', usd0(T.net + A.other), `with Underdog's other games and promotions (${usd0(A.other)})`]] : [])));
  const cellOf = (k, label) => ({ k, label, num: true, sortVal: (r) => (r[k] ? r[k].net : null),
    fmt: (v) => (v ? el('span', { cls: v.net > 0.005 ? 'up' : v.net < -0.005 ? 'down' : '', text: usd(v.net), title: `${usd(v.fees)} in fees, ${usd(v.won)} back` }) : '–') });
  table(c.appendChild(el('div')), {
    rows: A.rows.concat(T), sort: 'season', desc: false, pinLast: (r) => r.total, cols: [
      { k: 'season', label: 'Season', sortVal: (r) => (r.total ? null : r.season),
        fmt: (v, r) => (r.total ? 'All seasons' : el('span', { text: r.live.length ? `${v} (in play)` : String(v),
          title: r.playoffs.length ? `Its playoff contests: ${r.playoffs.join(', ')}` : null })) },
      { k: 'net', label: 'Net', num: true, fmt: moneyNet, title: 'Won minus fees, both sites' },
      { k: 'roi', label: 'Return', num: true, fmt: (v) => el('span', { cls: v > 0 ? 'up' : v < 0 ? 'down' : '', text: isNum(v) ? `${sgn(v, 0)}%` : '–' }) },
      { k: 'fees', label: 'Fees', num: true, fmt: usd0 }, { k: 'won', label: 'Won', num: true, fmt: usd },
      cellOf('dk', 'DraftKings season-long'), cellOf('dkp', 'DraftKings playoffs'), cellOf('ud', 'Underdog season-long'), cellOf('udp', 'Underdog playoffs')],
    foot: A.rows.filter((r) => r.live.length).map((r) => `${r.season} is still in play: ${r.live.join(', ')}. `).join('') +
      '"–": nothing on that site that season (DraftKings season-long starts in 2024; your Underdog transactions start in May 2024). ' +
      'The playoff columns are the January after the season (return = net against fees).',
  });
  if (M) {
    const yrs = [...new Set(M.other.map((o) => o.year))].sort();
    c.append(el('p', { cls: 'cap', style: 'margin-top:8px' }, [el('b', { text: 'Underdog\'s other games and promotions (not best ball), by calendar year: ' }),
      yrs.map((y) => `${y} ${usd(M.other.filter((o) => o.year === y).reduce((a, o) => a + o.net, 0))}`).join(' · ') +
      `; together ${usd(A.other)}. Pick'em, weekly contests, card packs and promotions, `, el('a', { href: '#seasons', 'data-jump': 'ud-money', text: 'in the Underdog money card' }), '.']));
  }
  return c;
}

// "On this tab" (sectionNav in app.js): shorter names for some sections, and a fixed id for one the money card links to
const SEASONS_SHORT = { 'How your teams placed in their pods, week by week': 'Weekly place in the pod', 'Round 2, round 3 and the final': 'Rounds 2, 3 and the final',
  'Playoff best ball (January)': 'Playoffs (January)', 'Money: every entry and prize': 'Money', 'Money, every season, both sites': 'Money, every season',
  'Why: your players against the field': 'Why: players', 'Why: your builds against the field': 'Why: builds' };
const SEASONS_IDS = { 'Money: every entry and prize': 'ud-money' };

// ------------------------------------------------------------------ SEASONS
TABS.seasons = () => withSeasons($('seasons-body'), drawSeasons);

function drawSeasons(J) {
  const box = $('seasons-body');
  const S = J.seasons;
  const cur = S.find((s) => s.current);
  const nav = el('div', { cls: 'card', id: 'seasons-nav' });
  box.append(nav, moneyCard(J));
  const tot = S.reduce((a, s) => ({ teams: a.teams + s.teams, fees: a.fees + s.fees, cash: a.cash + s.cash, fin: a.fin + s.r4.n }),
    { teams: 0, fees: 0, cash: 0, fin: 0 });
  box.append(el('h2', { cls: 'site-head', text: 'DraftKings' }));
  box.append(tilesOf([
    ['Teams drafted', tot.teams.toLocaleString(), S.map((s) => `${s.season}: ${s.teams}`).join(' · ')],
    ['Entry fees', usd0(tot.fees), S.map((s) => `${s.season}: ${usd0(s.fees)}`).join(' · ')],
    ['Cash won', usd0(tot.cash), cur && cur.open_tickets ? `+ ${usd(cur.open_tickets)} in ${cur.season} round 3 tickets still in play` : ''],
    ['Net', usd0(tot.cash - tot.fees), `${sgn((tot.cash - tot.fees) / tot.fees * 100, 0)}% on fees`],
    ['Week 17 finals', String(tot.fin), 'every one is on the Hall of fame tab'],
  ]));

  // ---------------------------------------------- season table
  const c1 = cardOf('Season by season',
    'Round 1 is weeks 1-14 in 12-team pods; the top 2 of each pod go on to round 2 (week 15), then one team per group to round 3 (week 16) and the final (week 17). ' +
    '"Equal odds" is what pod-average teams would get: 2 of 12 in round 1, one of each group after that.' +
    (cur ? ` ${cur.season} is still being played (DraftKings history through ${J.history_through}).` : ''));
  const rows = S.map((s) => ({
    season: s.season, teams: s.teams, fees: s.fees, r2: s.r2.n, rate: s.adv_rate, even2: s.adv_even, r3: s.r3.n, even3: s.r2.even,
    r4: s.r4.n, even4: s.r3.even, cash: s.cash, net: s.net, roi: s.roi, current: s.current,
    live: s.current && !s.r3.n ? s.r2.tickets : 0,     // holding a round 3 ticket, round 3 not played yet
  }));
  table(c1.appendChild(el('div')), {
    rows, sort: 'season', desc: false, cols: [
      { k: 'season', label: 'Season', fmt: (v, r) => (r.current ? `${v} (so far)` : String(v)) },
      { k: 'teams', label: 'Teams', num: true }, { k: 'fees', label: 'Entry fees', num: true, fmt: usd0 },
      { k: 'r2', label: 'Week 15', num: true, fmt: (v, r) => `${v} (${pct(r.rate, 1)})`, title: 'Teams that reached round 2 (week 15), and the share of your teams' },
      { k: 'even2', label: 'Equal odds', num: true, fmt: f1, title: '2 of every 12 teams' },
      { k: 'r3', label: 'Week 16', num: true, fmt: (v, r) => (r.live ? `${r.live} playing` : String(v)), sortVal: (r) => r.r3 || r.live },
      { k: 'even3', label: 'Equal odds', num: true, fmt: f1, title: 'One per round-2 group' },
      { k: 'r4', label: 'Final', num: true }, { k: 'cash', label: 'Cash won', num: true, fmt: usd },
      { k: 'net', label: 'Net', num: true, fmt: (v) => el('span', { cls: v > 0 ? 'up' : v < 0 ? 'down' : '', text: usd(v) }) },
      { k: 'roi', label: 'Return', num: true, fmt: (v) => el('span', { cls: v > 0 ? 'up' : v < 0 ? 'down' : '', text: isNum(v) ? `${sgn(v, 0)}%` : '–' }) }],
  });
  box.append(c1);

  // ---------------------------------------------- two charts: reaching week 15, and money
  const g = el('div', { cls: 'grid2' });
  const cA = cardOf('Teams that reached week 15', 'Your teams that finished top 2 in their pod (round 2 also takes a few 3rd places as wildcards), against equal odds.');
  const cvA = el('div', { cls: 'chart' });
  const colA = { you: cssVar('--s1'), even: cssVar('--s3') };
  cA.append(legendOf([{ name: 'Reached week 15', color: colA.you }, { name: 'Equal odds (2 of 12)', color: colA.even }]), cvA);
  const cB = cardOf('Entry fees and cash won', 'Cash only: a ticket to the next round is counted when it turns into cash.' +
    (cur && cur.open_tickets ? ` ${cur.season} still has ${usd(cur.open_tickets)} in round 3 tickets.` : ''));
  const cvB = el('div', { cls: 'chart' });
  const colB = { fees: cssVar('--s2'), cash: cssVar('--s1') };
  cB.append(legendOf([{ name: 'Entry fees', color: colB.fees }, { name: 'Cash won', color: colB.cash }]), cvB);
  g.append(cA, cB);
  box.append(g);
  const cats = S.map((s) => String(s.season));
  columns(cvA, {
    cats, aria: 'Teams that reached week 15 by season', tipTitle: (i) => `${cats[i]}: ${S[i].teams} teams`,
    series: [{ name: 'Reached week 15', color: colA.you, values: S.map((s) => s.r2.n) },
      { name: 'Equal odds', color: colA.even, values: S.map((s) => s.adv_even) }],
    fmt: (v) => (isNum(v) ? (Number.isInteger(v) ? String(v) : v.toFixed(1)) : '–'),
  });
  columns(cvB, {
    cats, aria: 'Entry fees and cash won by season', yFmt: (v) => '$' + v.toLocaleString(),
    series: [{ name: 'Entry fees', color: colB.fees, values: S.map((s) => s.fees) }, { name: 'Cash won', color: colB.cash, values: S.map((s) => s.cash) }],
    fmt: usd0,
  });

  // ---------------------------------------------- week by week in round 1
  const cW = cardOf('How your teams placed in their pods, week by week',
    'Each week DraftKings ranks the pod on that week\'s points alone: 1 is the best score in the pod that week, 6.5 is the middle of 12. The average of all your teams; lower is better.');
  const cvW = el('div', { cls: 'chart' });
  cW.append(legendOf(S.map((s) => ({ name: String(s.season), color: seasonColor(s.season), line: true }))), cvW);
  box.append(cW);
  const weeks = Array.from({ length: 14 }, (_, i) => i + 1);
  lines(cvW, {
    x: weeks.map(String), xName: 'Week ', invert: true, aria: 'Average weekly place in the pod by week and season',
    ref: { value: 6.5, label: 'middle of the pod' },
    series: S.map((s) => ({ name: String(s.season), color: seasonColor(s.season), values: weeks.map((w) => { const i = s.weekly.week.indexOf(w); return i >= 0 ? s.weekly.place[i] : null; }) })),
    fmt: (v) => (isNum(v) ? v.toFixed(2) : '–'),
  });
  const wt = el('div', { style: 'margin-top:10px' });
  cW.append(wt);
  table(wt, {
    rows: S.map((s) => ({ season: s.season, place: s.avg_week_place, top2: s.top2_weeks, pts: s.avg_week_pts, pod: s.pod_size })), sort: 'season', desc: false,
    cols: [{ k: 'season', label: 'Season' }, { k: 'place', label: 'Avg weekly place', num: true, fmt: (v) => v.toFixed(2) },
      { k: 'top2', label: 'Weeks top 2 of the pod', num: true, fmt: (v) => pct(v, 1), title: 'Share of team-weeks with a top-2 score in the pod (16.7% is average)' },
      { k: 'pts', label: 'Avg weekly pts', num: true, fmt: f1 }],
  });

  // ---------------------------------------------- the later rounds
  const cR = cardOf('Round 2, round 3 and the final', 'Every lineup that played each round: group wins, tickets (in some tournaments 2nd place gets one too), average place and points, cash.');
  const rr = [];
  for (const s of S) for (const [k, name] of [['r2', 'Round 2 (week 15)'], ['r3', 'Round 3 (week 16)'], ['r4', 'Final (week 17)']]) {
    const x = s[k];
    if (!x.n) continue;
    rr.push({ season: s.season, round: name, order: s.season * 10 + Number(k[1]), n: x.n, wins: x.wins, tickets: x.tickets, even: x.even,
      place: x.avg_place, size: x.sizes.join('/'), pts: x.avg_pts, cash: x.cash, tv: x.ticket_value, final: k === 'r4',
      finishes: k === 'r4' ? J.fame.filter((f) => f.season === s.season).map((f) => `${ordinal(f.place)} of ${f.size.toLocaleString()}`).join(', ') : '' });
  }
  table(cR.appendChild(el('div')), {
    rows: rr, sort: 'order', desc: false, cols: [
      { k: 'season', label: 'Season' }, { k: 'round', label: 'Round', sortVal: (r) => r.order },
      { k: 'n', label: 'Teams', num: true }, { k: 'wins', label: 'Won group', num: true, fmt: (v, r) => (r.final ? '–' : String(v)) },
      { k: 'even', label: 'Equal odds', num: true, fmt: (v, r) => (r.final ? '–' : f1(v)) },
      { k: 'tickets', label: 'Tickets', num: true, fmt: (v, r) => (r.final ? '–' : `${v} (${usd0(r.tv)})`) },
      { k: 'place', label: 'Avg place', num: true, fmt: (v, r) => (r.final ? r.finishes : `${f1(v)} of ${r.size}`) }, { k: 'pts', label: 'Avg pts', num: true, fmt: f1 },
      { k: 'cash', label: 'Cash', num: true, fmt: usd }],
  });
  box.append(cR);

  // ---------------------------------------------- tournaments, one season at a time
  const cT = cardOf('By tournament', 'Teams entered, what reached each round, and cash against fees. Pick a season.');
  const sel = el('select', { 'aria-label': 'Season' }, S.slice().reverse().map((s) => el('option', { value: String(s.season), text: String(s.season) })));
  const tb = el('div');
  cT.append(el('div', { cls: 'controls' }, [sel]), tb);
  box.append(cT);
  const drawT = () => {
    const s = S.find((x) => String(x.season) === sel.value) || S[S.length - 1];
    table(tb, {
      rows: s.tours, sort: 'fees', maxH: 520, cols: [
        { k: 'contest', label: 'Tournament' }, { k: 'teams', label: 'Teams', num: true }, { k: 'fee', label: 'Fee', num: true, fmt: usd },
        { k: 'fees', label: 'Fees', num: true, fmt: usd0 }, { k: 'r2', label: 'Week 15', num: true }, { k: 'r3', label: 'Week 16', num: true },
        { k: 'r4', label: 'Final', num: true }, { k: 'cash', label: 'Cash', num: true, fmt: usd },
        { k: 'net', label: 'Net', num: true, fmt: (v) => el('span', { cls: v > 0 ? 'up' : v < 0 ? 'down' : '', text: usd(v) }) },
        { k: 'best', label: 'Best finish' }],
    });
  };
  sel.value = String(S[S.length - 1].season);
  sel.addEventListener('change', drawT);
  drawT();
  if (J.dk25) drawDk2025(J.dk25, box);

  // ---------------------------------------------- January playoff contests
  if (J.playoffs && J.playoffs.length) {
    const cP = cardOf('Playoff best ball (January)');
    cP.append(el('p', { cls: 'cap' }, ['Separate contests drafted for the NFL playoffs, counted under the season they belong to and left out of everything above. Round by round, tournament by tournament and the rosters: ',
      el('a', { href: '#playoffs', text: 'the Playoff best ball tab', onclick: (e) => { if (e && e.preventDefault) e.preventDefault(); openTab('playoffs'); } }), '.']));
    table(cP.appendChild(el('div')), {
      rows: J.playoffs, sort: 'season', desc: false, cols: [
        { k: 'season', label: 'Season', fmt: (v, r) => `${v} (${r.months.join(', ')})` }, { k: 'entries', label: 'Entries', num: true },
        { k: 'contests', label: 'Contests', num: true }, { k: 'fees', label: 'Fees', num: true, fmt: usd }, { k: 'cash', label: 'Cash', num: true, fmt: usd },
        { k: 'net', label: 'Net', num: true, fmt: (v) => el('span', { cls: v > 0 ? 'up' : v < 0 ? 'down' : '', text: usd(v) }) }],
    });
    box.append(cP);
  }
  if (J.ud) drawUdSeasons(J.ud, box, J.udm);
  sectionNav(nav, box, { first: 'Both sites', short: SEASONS_SHORT, ids: SEASONS_IDS, prefix: 'sx', tab: 'seasons',
    label: (t) => t.replace(/^(\d{4}): your rosters, with their real results$/, '$1 rosters, real results') });
}

// ------------------------------------------------------------------ UNDERDOG 2024-26
// an estimated chance: never printed as a certain 100% or 0%
const P100 = (v, d = 1) => {
  if (!isNum(v)) return '–';
  const lim = 0.5 * 10 ** -(d + 2);
  if (v >= 1 - lim) return `>${(100 - 10 ** -d).toFixed(d)}%`;
  if (v < lim) return `<${(10 ** -d).toFixed(d)}%`;
  return pct(v * 100, d);
};
const SPOTS_TIP = 'How many of each pod reach week 15. Best Ball Mania: from Underdog\'s data. Others: your 2025 tracker sheet (2024 teams: the same tournament in 2025), ' +
  'else the same tournament in 2026 (bbmdb), else assumed 2 of 12 (marked *).';

// a rate against its base: green above, red below
const rateCell = (v, base) => el('span', { cls: !isNum(v) ? '' : v > base + 5e-4 ? 'up' : v < base - 5e-4 ? 'down' : '', text: isNum(v) ? pct(v * 100, 1) : '–' });
// builds (build/ud_seasons.py BUILD_DIMS), one row per value, in a fixed order
const BUILD_LABEL = { rb_early: 'RBs in the first 5 picks', wr_early: 'WRs in the first 5 picks', qb: 'QBs on the roster', te: 'TEs on the roster',
  qb_first: 'Round of the first QB', te_first: 'Round of the first TE' };
const ROUND_ORDER = ['1-3', '4-6', '7-9', '10-12', '13+', 'none'];
function buildRows(builds) {
  const rows = [];
  const ord = (v) => (ROUND_ORDER.includes(v) ? ROUND_ORDER.indexOf(v) : Number(v));
  Object.keys(BUILD_LABEL).forEach((dim, di) => {
    (builds[dim] || []).slice().sort((a, b) => ord(a.v) - ord(b.v)).forEach((b, i) => rows.push({
      ...b, order: di * 100 + i,
      build: `${BUILD_LABEL[dim]}: ${dim.endsWith('_first') ? (b.v === 'none' ? 'none' : `rounds ${b.v}`) : (b.v === '4' ? '4+' : b.v)}` }));
  });
  return rows;
}

// an Underdog team's real result: the tracker's marks (how far it went) or Underdog's own files
// a 2024 team's result from Underdog's payments: its chance given how many of the tournament's teams were paid
function udPaidResult(q) {
  const far = isNum(q.p17) && q.p17 >= 0.05 ? ['the final', q.p17] : isNum(q.p16) && q.p16 >= 0.05 ? ['week 16', q.p16] : null;
  const tip = { title: 'Underdog\'s payments count how many of your teams in this tournament got out of each round, not which ones: ' +
    'this is the team\'s chance given that count and its points' };
  if (q.p15 <= 0.005) return el('span', { cls: 'down', text: 'out after week 14 (payments)', ...tip });
  if (far && far[1] >= 0.995) return el('span', { cls: 'up', text: `reached ${far[0]} (payments)`, ...tip });
  const base = q.p15 >= 0.995 ? 'reached week 15' : `${P100(q.p15, 0)} it reached week 15`;
  return el('span', { cls: q.p15 >= 0.5 ? 'up' : '', text: base + (far ? `; ${P100(far[1], 0)} ${far[0]}` : '') + ' (payments)', ...tip });
}
function udResult(v, r) {
  if (!v) return r && r.paid ? udPaidResult(r.paid) : '–';
  if (v.src === 'tracker') {
    const fix = v.fixed ? ' (corrected by you)' : '';
    const tip = v.fixed ? { title: 'You corrected your tracker sheet\'s mark for this team' } : {};
    if (!v.adv) return el('span', { cls: 'down', text: `out after week 14${fix}`, ...tip });
    const where = v.reached === 17 ? 'reached the final' : v.reached === 16 ? 'reached week 16' : 'reached week 15';
    return el('span', { cls: 'up', text: `${where}; ${v.later.map(f1).join(' / ')} pts${fix}`, ...tip });
  }
  return el('span', { cls: v.adv ? 'up' : 'down', text: v.adv ? `advanced; next round ${v.later.map(f1).join(', ')} pts, out` : 'out' });
}
// "3 of 7" with the rate against a base, for the why tables' real results
const realCols = (base) => [
  { k: 'my_adv', label: 'Yours advanced', num: true, fmt: (v, r) => (r.my_known ? `${v} of ${r.my_known}` : '–'), sortVal: (r) => (r.my_known ? r.my_adv : -1),
    title: 'Your teams with him (or with this build) that really reached week 15: your tracker sheet' },
  { k: 'my_rate', label: 'Your rate', num: true, fmt: (v) => (isNum(v) ? rateCell(v, base) : '–'), sortVal: (r) => (isNum(r.my_rate) ? r.my_rate : -1),
    title: `Against all your teams with a known result, ${pct(base * 100, 1)}` }];

// ------------------------------------------------------------------ UNDERDOG MONEY (build/ud_money.py)
const UD_KIND = { season: 'Season-long best ball', playoffs: 'Playoff best ball' };
const UD_GAME = { pickem: "Pick'em", weekly: 'Weekly contests (battle royale, weekly winner)', packs: 'Card packs', promos: 'Promotions and credits' };
const udNetCell = (v) => el('span', { cls: v > 0 ? 'up' : v < 0 ? 'down' : '', text: usd(v) });
const udPaidCounts = (v) => (v ? [v.w15, v.w16, v.w17].map((n) => (isNum(n) ? String(n) : '–')).join(' / ') +
  (v.final && v.final.length ? ` · final ${usd0(v.final.reduce((a, x) => a + x, 0))}` : '') : '');
const udRounds = (paid) => paid.map((p) => `${p.round} ×${p.n} (${usd0(p.won)})`).join(' · ') || '–';
// the season tile: what the finished seasons netted
function udMoneyTile(M, seasons) {
  const R = M.seasons.filter((r) => seasons.includes(r.season));
  const net = R.reduce((a, r) => a + r.net, 0);
  return [`Best ball ${seasons.length > 1 ? `${seasons[0]}-${String(seasons[seasons.length - 1]).slice(2)}` : seasons.join('')}`, usd0(net),
    `won ${usd0(R.reduce((a, r) => a + r.won, 0))} on ${usd0(R.reduce((a, r) => a + r.cost, 0))} in entries (your transactions)`];
}
function udMoney(M, box) {
  const S = M.seasons, T = M.totals;
  const live = S.filter((r) => r.in_play);
  const c = cardOf('Money: every entry and prize',
    `From your Underdog transactions file (Account > Transactions > Download), ${M.first} to ${M.through}. An entry row has no tournament name, so its date decides: ` +
    'drafted February to October counts for that season\'s season-long best ball, November to January for its playoff best ball. Prizes carry the tournament and the round ' +
    'that paid them (Weeks 1-14 = the qualifying round; Week 15, Week 16, Week 17 final). Deposits, withdrawals and your balance are left out.');
  box.append(c);
  c.append(tilesOf([
    ['Season-long best ball', usd0(T.season), live.some((r) => r.kind === 'season') ? `${live.filter((r) => r.kind === 'season').map((r) => r.season).join(', ')} still in play` : 'all seasons'],
    ['Playoff best ball', usd0(T.playoffs), 'every January so far'],
    ["Pick'em and weekly", usd0(T.pickem + T.weekly), `pick'em ${usd0(T.pickem)} · weekly ${usd0(T.weekly)}`],
    ['Promotions', usd0(T.promos), 'deposit bonuses, promo credits, refunds'],
    ['All in', usd0(T.all), 'everything above plus card packs'],
  ]));
  const t1 = el('div');
  c.append(el('h4', { text: 'Best ball by season', style: 'margin:12px 0 4px' }), t1);
  table(t1, {
    rows: S.map((r, i) => ({ ...r, order: i, label: UD_KIND[r.kind] })), sort: 'order', desc: false, cols: [
      { k: 'season', label: 'Season', fmt: (v, r) => (r.in_play ? `${v} (in play)` : String(v)), sortVal: (r) => r.order },
      { k: 'label', label: 'Contests' }, { k: 'entries', label: 'Entries', num: true, title: 'Paid entries (cancelled drafts refunded and taken off the cost)' },
      { k: 'cost', label: 'Entry fees', num: true, fmt: usd0 }, { k: 'won', label: 'Won', num: true, fmt: usd },
      { k: 'net', label: 'Net', num: true, fmt: udNetCell },
      { k: 'roi', label: 'Return', num: true, fmt: (v) => el('span', { cls: v > 0 ? 'up' : v < 0 ? 'down' : '', text: isNum(v) ? `${sgn(v, 0)}%` : '–' }) },
      { k: 'paid', label: 'Prizes by round', fmt: udRounds, sortVal: (r) => r.won }],
  });
  const t2 = el('div');
  c.append(el('h4', { text: 'Every tournament that paid you', style: 'margin:12px 0 4px' }),
    el('p', { cls: 'cap', text: 'The round is the one that paid: a tournament can pay in a round without its team advancing (some pay the entry fee back for a top finish in the pod).' }), t2);
  table(t2, {
    rows: M.tours.map((x) => ({ ...x, label: UD_KIND[x.kind] })), sort: 'won', maxH: 520, cols: [
      { k: 'season', label: 'Season' }, { k: 'label', label: 'Contests' }, { k: 'tournament', label: 'Tournament' },
      { k: 'won', label: 'Won', num: true, fmt: usd }, { k: 'rounds', label: 'Paid in', fmt: udRounds, sortVal: (r) => r.rounds.length }],
  });
  const t3 = el('div');
  c.append(el('h4', { text: "Underdog's other games, by year", style: 'margin:12px 0 4px' }), t3);
  table(t3, {
    rows: M.other.map((o) => ({ ...o, game: UD_GAME[o.product] || o.product })), sort: 'year', desc: false, cols: [
      { k: 'year', label: 'Year' }, { k: 'game', label: 'Game' }, { k: 'entries', label: 'Entries', num: true, fmt: (v, r) => (r.product === 'promos' ? '–' : String(v)) },
      { k: 'cost', label: 'Paid', num: true, fmt: (v, r) => (r.product === 'promos' ? '–' : usd(v)) }, { k: 'back', label: 'Back', num: true, fmt: usd },
      { k: 'net', label: 'Net', num: true, fmt: udNetCell }],
    foot: 'Card packs: what you paid against card buybacks (some buybacks are credit you can play with but not withdraw).',
  });
}
// a finalist's prize from the transactions, when its tournament paid exactly one team in that season's final
function udFinalPrize(M, t) {
  if (!M) return null;
  const x = M.tours.find((r) => r.kind === 'season' && r.season === t.season && r.tournament === t.tournament);
  const f = x && x.rounds.find((r) => r.round === 'Week 17 final');
  return f && f.n === 1 ? f.won : null;
}

// everything a finalist of this tournament got: each round pays every team that gets out of it the same, week 16 the seat
function udPaidTotal(M, season, tournament) {
  if (!M) return null;
  const x = M.tours.find((r) => r.kind === 'season' && r.season === season && r.tournament === tournament);
  if (!x) return null;
  const r = (lab) => x.rounds.find((q) => q.round === lab);
  const one = (lab) => (r(lab) ? r(lab).won / r(lab).n : 0);
  const sf = r('Week 16'), fin = r('Week 17 final');
  if (!sf || sf.n > 1 || (fin && fin.n > 1)) return null;   // two teams paid in a round: which share was the finalist's is not known
  return one('Weeks 1-14') + one('Week 15') + sf.won + (fin ? fin.won : 0);
}

function drawUdSeasons(U, box, M) {
  const S = U.seasons;
  const past = S.filter((s) => !s.current);
  const cur = S.find((s) => s.current);
  const T = U.teams;
  const reg = T.filter((t) => !t.playoff);
  const known = T.filter((t) => t.known);
  const best = reg.slice().sort((a, b) => b.p - a.p)[0];
  const sum = (a, f) => a.reduce((x, s) => x + f(s), 0);
  box.append(el('h2', { cls: 'site-head', text: 'Underdog' }),
    el('p', { cls: 'lead', text: (M ? 'The money is real: every entry and prize from your Underdog transactions file (below). That file names each prize\'s tournament and round but not the team, so ' : 'Underdog has no contest history to download, and publishes results only for Best Ball Mania and a few playoff contests. So ') +
      '2024 and 2025 are rebuilt from your old exposure exports: every roster scored week by week from that season\'s stats, and its chance to reach week 15 ' +
      'measured against that season\'s real Best Ball Mania pods (Underdog\'s public files). The chances are estimates; the results are real for 2025 ' +
      '(your tracker sheet\'s marks: which teams reached weeks 15, 16 and 17) and for the teams Underdog\'s own files show; for 2024 your payments ' +
      'count how many teams got out of each round in each tournament, and each team\'s chance is taken given that count. ' +
      (cur ? `${cur.season} comes from your real pods (bbmdb).` : '') }));
  box.append(tilesOf([
    ['Teams 2024-25', String(sum(past, (s) => s.teams)), past.map((s) => `${s.season}: ${s.teams}`).join(' · ') + (T.length > reg.length ? ` · + ${T.length - reg.length} playoff` : '')],
    ['Expected to reach week 15', f1(sum(past, (s) => s.expected)), `equal odds ${f1(sum(past, (s) => s.even))}`],
    M ? udMoneyTile(M, past.map((s) => s.season))
      : ['Entry fees 2024-25', usd0(sum(past, (s) => s.fees)), 'winnings unknown: Underdog does not publish them'],
    ['Best shot', best ? P100(best.p, 0) : '–', best ? `${best.code}, ${best.tournament} (${best.season}), ${f1(best.pts)} pts` : ''],
    ['Real results', String(known.length), known.length ? `${known.filter((t) => t.known.adv).length} reached week 15` +
      (known.some((t) => t.known.src === 'tracker') ? ` · ${known.filter((t) => t.known.src === 'tracker').length} from your tracker, ${known.filter((t) => t.known.src !== 'tracker').length} from Underdog's files` : '')
      : 'none of your contests'],
  ]));

  // ---------------------------------------------- season table
  const c1 = cardOf('Season by season',
    'Expected = the sum of every team\'s chance to reach week 15. Equal odds = what pod-average teams would get (2 of 12 in most tournaments). ' +
    'Percentile: where the median team\'s points sit among that season\'s Best Ball Mania teams (50% = the middle).');
  table(c1.appendChild(el('div')), {
    rows: S.map((s) => ({ ...s, order: s.season })), sort: 'order', desc: false, cols: [
      { k: 'season', label: 'Season', fmt: (v, r) => (r.current ? `${v} (real pods)` : r.known && r.known === r.teams ? `${v} (real results)` : `${v} (estimate)`), sortVal: (r) => r.order },
      { k: 'teams', label: 'Teams', num: true }, { k: 'fees', label: 'Entry fees', num: true, fmt: usd0 },
      { k: 'avg_pts', label: 'Avg pts wks 1-14', num: true, fmt: f1 },
      { k: 'median_pctile', label: 'Percentile', num: true, fmt: (v) => P100(v, 0), title: 'Median team vs that season\'s Best Ball Mania teams' },
      { k: 'expected', label: 'Expected week 15', num: true, fmt: (v, r) => (r.current ? `${f1(v)}†` : f1(v)) },
      { k: 'even', label: 'Equal odds', num: true, fmt: f1 },
      { k: 'known', label: 'Actual', num: true, fmt: (v, r) => (r.current ? `${r.known_adv} of ${v} advanced`
        : r.paid && v < r.teams ? `${r.paid.w15 + r.paid.w15_min}${r.paid.w15_min ? '+' : ''} reached week 15 (your payments)`
          : v ? `${r.known_adv} of ${v}` + ((r.known_src || []).includes('tracker') ? ' (your tracker)' : ' (Underdog\'s files)') : '–'),
        title: '2025: your tracker sheet. 2024: your Underdog payments (each prize names its tournament and round)' }],
    foot: cur ? `† ${cur.season}: ${cur.note}.` : '',
  });
  box.append(c1);
  if (M) udMoney(M, box);

  // ---------------------------------------------- charts: how good a shot each team had; expected vs equal odds
  const g = el('div', { cls: 'grid2' });
  const cA = cardOf('How good a shot each team had', 'Your 2024 and 2025 teams by their chance to reach week 15. A pod-average team has about 17% (2 of 12).');
  const cvA = el('div', { cls: 'chart' });
  cA.append(legendOf(past.map((s) => ({ name: String(s.season), color: seasonColor(s.season) }))), cvA);
  const allKnown = (s) => s.current || (s.known && s.known === s.teams);
  const actYears = S.filter(allKnown).map((s) => s.season);
  const cB = cardOf('Expected against equal odds', `Teams expected to reach week 15 from their points, against equal odds` +
    (actYears.length ? `; ${actYears.join(' and ')} also show${actYears.length === 1 ? 's' : ''} what really advanced` : '') + '.');
  const cvB = el('div', { cls: 'chart' });
  const colB = { exp: cssVar('--s1'), even: cssVar('--s3'), act: cssVar('--s2') };
  cB.append(legendOf([{ name: 'Expected', color: colB.exp }, { name: 'Equal odds', color: colB.even }].concat(actYears.length ? [{ name: 'Advanced', color: colB.act }] : [])), cvB);
  g.append(cA, cB);
  box.append(g);
  const bands = Array.from({ length: 10 }, (_, i) => `${i * 10}-${i * 10 + 10}%`);
  columns(cvA, {
    cats: bands, aria: 'Teams by chance to reach week 15', xLabel: 'Chance to reach week 15', tipTitle: (i) => `${bands[i]} chance`,
    series: past.map((s) => ({ name: String(s.season), color: seasonColor(s.season), values: s.p_dist })), fmt: (v) => (isNum(v) ? String(v) : '–'),
  });
  const cats = S.map((s) => String(s.season));
  columns(cvB, {
    cats, aria: 'Expected and equal-odds week 15 teams by season', tipTitle: (i) => `${cats[i]}: ${S[i].teams} teams`,
    series: [{ name: 'Expected', color: colB.exp, values: S.map((s) => s.expected) }, { name: 'Equal odds', color: colB.even, values: S.map((s) => s.even) }]
      .concat(actYears.length ? [{ name: 'Advanced', color: colB.act, values: S.map((s) => (allKnown(s) ? s.known_adv : null)) }] : []),
    fmt: (v) => (isNum(v) ? (Number.isInteger(v) ? String(v) : v.toFixed(1)) : '–'),
  });

  // ---------------------------------------------- the chance against what happened (seasons with every result known)
  for (const s of past.filter((x) => x.calib && x.known === x.teams)) {
    const Ts = reg.filter((t) => t.season === s.season && t.known);
    const avg = (a) => (a.length ? a.reduce((x, t) => x + t.p, 0) / a.length : null);
    const yes = Ts.filter((t) => t.known.adv), no = Ts.filter((t) => !t.known.adv);
    const cC = cardOf(`${s.season}: the chance against what happened`,
      `Every ${s.season} team's estimated chance to reach week 15, against your tracker sheet's marks. Expected ${f1(s.known_exp)}, reached ${s.known_adv} ` +
      `(equal odds ${f1(s.known_even)}); ${s.known_w16} went on to week 16 and ${s.known_w17} to the week 17 final. ` +
      `The teams that advanced had an average chance of ${P100(avg(yes), 0)}; the rest ${P100(avg(no), 0)}.`);
    table(cC.appendChild(el('div')), {
      rows: s.calib.map((b, i) => ({ ...b, order: i, rate: b.adv / b.n, exp_rate: b.exp / b.n })), sort: 'order', desc: false, cols: [
        { k: 'band', label: 'Chance to reach week 15', sortVal: (r) => r.order }, { k: 'n', label: 'Teams', num: true },
        { k: 'exp', label: 'Expected', num: true, fmt: f1 }, { k: 'adv', label: 'Reached week 15', num: true },
        { k: 'rate', label: 'Rate', num: true, fmt: (v, r) => `${pct(v * 100, 0)} (expected ${pct(r.exp_rate * 100, 0)})` }],
    });
    box.append(cC);
  }

  // ---------------------------------------------- a season with no tracker: what the payments say (2024)
  for (const s of past.filter((x) => x.paid && x.known < x.teams)) {
    const P = s.paid;
    const late = U.tours.filter((t) => t.season === s.season && !t.playoff && t.paid && !isNum(t.paid.w15) && t.paid.w16);
    const cP = cardOf(`${s.season}: what your payments say`,
      `Underdog\'s prizes are cumulative: each round pays every team that gets out of it the next round\'s minimum cash, so the prizes in your transactions count ` +
      `how many of your teams got out of each round, tournament by tournament (not which ones). A tournament can pay $0 in its early rounds, so a count starts ` +
      `at the first round it paid you that season.`);
    cP.append(tilesOf([
      ['Reached week 15', `${P.w15 + P.w15_min}${P.w15_min ? '+' : ''}`, `${P.w15} paid out of weeks 1-14 · expected ${f1(P.counted_exp)} for those ${P.counted} teams` +
        (P.w15_min ? ` · + ${P.w15_min} in ${late.map((t) => t.tournament).join(', ')}, which paid nothing for weeks 1-14` : '')],
      ['Reached week 16', String(P.w16), 'paid out of week 15'],
      ['Reached the final', String(P.w17), `a week-16 prize worth a final seat · the finals paid ${usd0(P.final_won)} more (Hall of fame)`],
      ['Not counted', String(P.uncounted), 'teams in tournaments that paid you nothing all season: none got out, or they went out in a $0 round'],
    ]));
    box.append(cP);
  }

  // ---------------------------------------------- tournaments and teams, one season at a time
  const opts = [];
  for (const s of past.slice().reverse()) {
    opts.push({ v: `${s.season}`, label: String(s.season), season: s.season, playoff: false });
    if (T.some((t) => t.season === s.season && t.playoff)) opts.push({ v: `${s.season}p`, label: `${s.season} playoffs`, season: s.season, playoff: true });
  }
  const sel = el('select', { 'aria-label': 'Underdog season' }, opts.map((o) => el('option', { value: o.v, text: o.label })));
  const cT = cardOf('By tournament', 'Teams entered, the advancing spots used, average points and the teams expected to advance. ' + SPOTS_TIP);
  const tb = el('div');
  const cX = cardOf('Every team', 'Points scored with Underdog\'s rules from that season\'s stats, the percentile among that season\'s Best Ball Mania teams, ' +
    'and the chance those points reach week 15 in a real pod. Result: your tracker sheet\'s marks (2025) or Underdog\'s own files, with the points in each later week ' +
    '(scored the same way; the place in the pod is not known). Top scorers: points that counted in the lineup.');
  const xb = el('div');
  cT.append(el('div', { cls: 'controls' }, [sel]), tb);
  cX.append(xb);
  box.append(cT, cX);
  // why: your players and builds against the whole field (Underdog's public files), same season picker
  const cY = el('div', { cls: 'card' }), cZ = el('div', { cls: 'card' });
  box.append(cY, cZ);
  let posF = 'All', mineOnly = true, q = '', W = null, pt = null;
  const ps = posSelect(() => { posF = ps.value; if (pt) pt.redraw(whyRows()); });
  const cbx = el('input', { type: 'checkbox', checked: 'checked' });
  cbx.addEventListener('change', () => { mineOnly = cbx.checked; if (pt) pt.redraw(whyRows()); });
  const inp = el('input', { type: 'search', placeholder: 'Search players', 'aria-label': 'Search players' });
  inp.addEventListener('input', () => { q = norm(inp.value); if (pt) pt.redraw(whyRows()); });
  const whyRows = () => (W ? W.players.filter((p) => (posF === 'All' || p.pos === posF) && (!mineOnly || p.n > 0) && (!q || norm(p.name).includes(q))) : []);
  const drawWhy = (o) => {
    W = (U.why || {})[o.v];
    cY.replaceChildren();
    cZ.replaceChildren();
    if (!W) { cY.append(el('h3', { text: 'Why: your players against the field' }), el('p', { cls: 'cap', text: 'No field data for this season.' })); cZ.style.display = 'none'; return; }
    cZ.style.display = '';
    const base = W.base, d = W.pick_rate - base;
    const real = W.my_known > 0;
    const verdict = Math.abs(d) < 0.0025 ? 'the same as' : d > 0 ? `${pct(d * 100, 1)} points better than` : `${pct(-d * 100, 1)} points worse than`;
    cY.append(el('h3', { text: 'Why: your players against the field' }),
      el('p', { cls: 'cap', text: `All ${W.field_teams.toLocaleString()} ${W.field} teams, by the players they held: how many took him (Field %), where (ADP), ` +
        `the points he counted for them, and how often those teams reached ${o.playoff ? 'the next round' : 'week 15'} (Field advance %; every team: ${pct(base * 100, 1)}). ` +
        `Teams holding the players you drafted advanced ${pct(W.pick_rate * 100, 1)} of the time, ${verdict} the average pick. ` +
        'Your chance: the average estimated chance of your teams holding him.' +
        (real ? ` Yours advanced: how many of your teams holding him really reached week 15 (your tracker; all ${W.my_known} of your teams: ` +
          `${pct(W.my_base * 100, 1)}, against an average chance of ${pct(W.my_exp * 100, 1)}).` : '') }));
    const bt = el('div');
    cY.append(bt);
    table(bt, {
      rows: W.bands.map((b, i) => ({ ...b, order: i })), sort: 'order', desc: false, cols: [
        { k: 'band', label: 'Your picks in rounds', sortVal: (r) => r.order }, { k: 'picks', label: 'Picks', num: true },
        { k: 'rate', label: 'Field advance % of those players', num: true, fmt: (v) => rateCell(v, base),
          title: `How often field teams holding the players you took in these rounds advanced; every round's average is ${pct(base * 100, 1)}` }],
    });
    cY.append(el('div', { cls: 'controls', style: 'margin-top:12px' }, [inp, ps, el('label', {}, [cbx, 'Only players on my teams'])]));
    const pb = el('div');
    cY.append(pb);
    pt = table(pb, {
      rows: whyRows(), sort: 'n', maxH: 560, cols: [
        { k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' },
        { k: 'n', label: 'Your teams', num: true }, { k: 'my_pct', label: 'Your %', num: true, fmt: (v) => pct(v, 1) },
        { k: 'field_pct', label: 'Field %', num: true, fmt: (v) => pct(v, 1), title: `Share of all ${W.field} teams holding him (a player taken in every draft: ${pct(100 / W.pod, 1)})` },
        { k: 'my_pick', label: 'Your pick', num: true, fmt: f1, title: 'Your average overall pick' }, { k: 'adp', label: 'ADP', num: true, fmt: f1 },
        { k: 'pts', label: 'Pts counted', num: true, fmt: f1, title: 'Average points he counted in the lineup of field teams holding him' },
        { k: 'rate', label: 'Field advance %', num: true, fmt: (v) => rateCell(v, base) },
        { k: 'my_p', label: 'Your chance', num: true, fmt: (v) => P100(v, 1), title: 'Average estimated chance of your teams holding him' }]
        .concat(real ? realCols(W.my_base) : []),
      foot: 'Untick "Only players on my teams" to add the field\'s regulars (taken in a quarter of drafts or more) you never took.',
    });
    cZ.append(el('h3', { text: 'Why: your builds against the field' }),
      el('p', { cls: 'cap', text: `How ${W.field} teams were built (${W.early_rounds} first picks = "early"), how often each build advanced, and your teams with that build. ` +
        'Your chance: their average estimated chance, so a build can look weak in the field and still have worked for you.' +
        (real ? ' Yours advanced: how many of them really reached week 15 (your tracker).' : '') }));
    table(cZ.appendChild(el('div')), {
      rows: buildRows(W.builds), sort: 'order', desc: false, maxH: 640, cols: [
        { k: 'build', label: 'Build', sortVal: (r) => r.order },
        { k: 'field_pct', label: 'Field teams', num: true, fmt: (v) => pct(v, 1) },
        { k: 'rate', label: 'Field advance %', num: true, fmt: (v) => rateCell(v, base) },
        { k: 'n', label: 'Your teams', num: true }, { k: 'my_pct', label: 'Your %', num: true, fmt: (v) => pct(v, 1) },
        { k: 'my_p', label: 'Your chance', num: true, fmt: (v) => P100(v, 1) }].concat(real ? realCols(W.my_base) : []),
    });
  };
  const draw = () => {
    const o = opts.find((x) => x.v === sel.value) || opts[0];
    if (!o) return;
    drawWhy(o);
    const po = o.playoff;
    table(tb, {
      rows: U.tours.filter((t) => t.season === o.season && t.playoff === po), sort: 'teams', maxH: 520, cols: [
        { k: 'tournament', label: 'Tournament' }, { k: 'teams', label: 'Teams', num: true }, { k: 'fee', label: 'Fee', num: true, fmt: usd },
        { k: 'fees', label: 'Fees', num: true, fmt: usd0 },
        { k: 'k', label: 'Advance', num: true, title: SPOTS_TIP, fmt: (v, r) => `${v} of ${po ? 6 : 12}${r.k_src.startsWith('assumed') ? '*' : ''}` },
        { k: 'avg_pts', label: 'Avg pts', num: true, fmt: f1 }, { k: 'expected', label: 'Expected', num: true, fmt: (v) => v.toFixed(2) },
        { k: 'even', label: 'Equal odds', num: true, fmt: (v) => v.toFixed(2) },
        { k: 'best_p', label: 'Best chance', num: true, fmt: (v, r) => `${P100(v, 0)} (${r.best})` },
        { k: 'adv', label: 'Reached week 15', num: true, fmt: (v, r) => (r.known ? `${v} of ${r.known}` : '–'), sortVal: (r) => (r.known ? r.adv : -1),
          title: 'Real results: your tracker sheet (2025) or Underdog\'s own files' }]
        .concat(po ? [] : [{ k: 'paid', label: 'Paid out of wks 1-14 / 15 / 16', fmt: (v) => udPaidCounts(v), sortVal: (r) => (r.paid ? (r.paid.w15 || 0) + 10 * (r.paid.w16 || 0) + 100 * (r.paid.w17 || 0) : -1),
          title: 'Your Underdog payments: how many of your teams this tournament paid for getting out of weeks 1-14, week 15 and week 16 (a final seat). ' +
            '– = it paid nothing in that round, which can be a $0 round' }]),
    });
    table(xb, {
      rows: T.filter((t) => t.season === o.season && t.playoff === po), sort: 'p', maxH: 620, cols: [
        { k: 'code', label: 'Team' }, { k: 'tournament', label: 'Tournament' }, { k: 'date', label: 'Drafted' },
        { k: 'pts', label: po ? 'Wild-card pts' : 'Pts wks 1-14', num: true, fmt: f1 },
        { k: 'pctile', label: 'Percentile', num: true, fmt: (v) => P100(v, 0) },
        { k: 'p', label: po ? 'Chance to advance' : 'Chance week 15', num: true, fmt: (v) => P100(v, 1) },
        { k: 'known', label: 'Result', fmt: (v, r) => udResult(v, r),
          title: 'Your tracker sheet (2025), Underdog\'s own files, or for 2024 your Underdog payments (the team\'s chance given how many of the tournament\'s teams were paid)',
          sortVal: (r) => (r.known ? 1 + (r.known.reached ? r.known.reached - 14 : r.known.adv) : r.paid ? r.paid.p15 + (r.paid.p16 || 0) + (r.paid.p17 || 0) : 0) },
        { k: 'top', label: 'Top scorers', fmt: (v) => v.map((x) => `${x.name} ${f1(x.pts)}`).join(', '), sortVal: (r) => (r.top[0] ? r.top[0].pts : 0) }],
    });
  };
  sel.addEventListener('change', draw);
  draw();

  // ---------------------------------------------- how it was checked
  const ck = U.checks || {};
  const items = [];
  for (const s of past) {
    const c = ck[s.season], F = U.fields[s.season];
    if (F) items.push(`${s.season} field: ${F.contest}, ${F.pods.toLocaleString()} real pods (${F.teams.toLocaleString()} teams; ${F.next_round.toLocaleString()} reached round 2, ` +
      `${F.k} of every 12). The middle team scored ${f1(F.median)}; the 2nd-best team in a pod (the usual cut) scored ${f1(F.cut2)} in the middle pod.`);
    if (c) items.push(`${s.season} scoring: our weeks 1-14 points equal Underdog's to the cent for ${P100(c.exact, 0)} of ${c.teams} Best Ball Mania teams, ` +
      `within a point for ${P100(c.within_1, 0)} (average miss ${c.mean_abs.toFixed(2)}).`);
    if (s.assumed_k) items.push(`${s.season}: ${s.assumed_k} team${s.assumed_k === 1 ? '' : 's'} in tournaments with no known advancing spots, counted as 2 of 12 (*).`);
  }
  items.push('Advancing spots: your 2025 tracker sheet lists every 2025 tournament\'s (Flock Community Contests 1 of 12, The Little Board 3, ...). ' +
    '2024 teams use the same tournament\'s 2025 spots, the nearest known season; a tournament it does not list falls back to 2026 (bbmdb).');
  if (U.why) items.push('Why tables: every pick of every Best Ball Mania team in Underdog\'s public files (and every Way Too Early Wild Card team), ' +
    'reduced to each player\'s share of teams, ADP, points counted and how often teams holding him advanced; builds the same way. ' +
    'Your teams were mostly in smaller tournaments, so the field is a stand-in.');
  const pk = Object.keys(U.fields).find((k) => k.endsWith('_playoff'));
  if (pk) {
    const F = U.fields[pk], c = ck[pk];
    items.push(`Playoff best ball: scored on the wild-card round, QB + 4 flex, against ${F.pods.toLocaleString()} real ${F.contest} pods of ${F.n} (${F.k} advance).` +
      (c ? ` That lineup matches Underdog's points to the cent for ${P100(c.exact, 0)} of ${c.teams} public teams.` : ''));
  }
  if (ck.yours) items.push(`Your ${ck.yours.teams} teams in Underdog's files: our points ` +
    (ck.yours.max_abs < 0.005 ? 'equal Underdog\'s to the cent for every one.' : `differ from Underdog's by at most ${ck.yours.max_abs.toFixed(2)}.`));
  if (ck.marks) items.push(`2025 results: your tracker sheet's "Adv. to W15 / W16 / W17" marks, matched to your exports by draft id (${ck.marks.found} of ${ck.marks.rosters}, ` +
    `${ck.marks.same_players === ck.marks.found ? 'every one with the same players' : `${ck.marks.same_players} with the same players`}). A blank counts as not advanced. ` +
    (ck.marks.fixed && ck.marks.fixed.length ? `Corrected by you after the sheet: ${ck.marks.fixed.join(', ')} (marked "corrected by you" in the table). ` : '') +
    'The same sheet\'s marks agree with DraftKings\' entry history on all 377 DraftKings teams. Weeks 15-17 points are scored from the stats; the place in the pod is not known.');
  for (const s of past.filter((x) => x.paid)) {
    const chk = (U.paid_check || []).filter((x) => x.season === s.season);
    const ne = s.paid.not_exported || [];
    if (s.known === s.teams) items.push(`${s.season} against your payments: the teams Underdog paid for getting out of each round equal your tracker's count in every tournament` +
      (chk.length ? ', except ' + chk.map((x) => `${x.tournament}: Underdog paid ${x.paid} for reaching week ${x.week}, your tracker has ${x.tracker} (${x.teams.join(', ')}), so one mark is wrong`).join('; ') : '') + '.' +
      (ne.length ? ` Underdog also paid ${ne.length} team${ne.length === 1 ? '' : 's'} that ${ne.length === 1 ? 'is' : 'are'} not in your exports: ` +
        ne.map((x) => `${x.tournament} (got to week ${x.reached})`).join(', ') + '.' : ''));
  }
  items.push('A week-16 prize of more than twice the entry fee is counted as a final seat; a smaller one is the bonus some contests pay week-16 losers ' +
    '(the 2024 Poodle paid $66 and $6; the 2025 Schnauzer 2 team your tracker has out in week 16 got $3, its entry fee).');
  items.push('Not known: your actual pods, and for 2024 which team got each prize (your transactions count the teams paid in each tournament and round, not which ones). The field is Best Ball Mania\'s; ' +
    'smaller tournaments may have been softer, so the chances may run a little low.');
  const cM = cardOf('How this was worked out');
  cM.append(el('ul', { cls: 'notes' }, items.map((t) => el('li', { text: t }))));
  box.append(cM);
}

// ------------------------------------------------------------------ DRAFTKINGS 2025: rosters from DraftKings' exposure exports, real results
// a count that may hold a share (a week-15 row two rosters could have): 12.5 stays, 12 shows as 12
const cnt = (v) => (isNum(v) ? (Number.isInteger(v) ? String(v) : v.toFixed(1)) : '–');

function drawDk2025(D, box) {
  const T = D.teams, base = D.base;
  const allRate = D.entries ? D.entries_adv / D.entries : null;
  const sec = el('div');
  box.append(sec);
  sec.append(el('h3', { cls: 'sub-head', text: `${D.season}: your rosters, with their real results` }),
    capMore(el('div', { cls: 'cap' }), `Your ${D.rosters} ${D.season} DraftKings rosters, each tied to its real result: ${D.matched} of ${D.entries} entries in your history matched` +
      (D.unmatched ? ` (${D.unmatched} rosters did not).` : '.'),
      `The rosters (all 20 picks each) come from your ${D.source}` +
      (D.dropped ? ` (${D.dropped} more drafts appear only in older exports: DraftKings dropped them, so they never had an entry)` : '') + '. ' +
      `Each was scored week by week with DraftKings' rules and found in your entry history by its points to the cent in all 14 weeks. ` +
      'Weeks 15-17 are found the same way, each row of the history going to one roster only. ' +
      'One stat differs from DraftKings\' (Caleb Williams, week 6: 0.5 less) and is corrected.' +
      (D.marks && D.marks.teams ? ` Your tracker sheet's "Adv. to W15 / W16 / W17" marks agree with these results on ${D.marks.agree} of ${D.marks.teams} teams` +
        (T.some((t) => t.r2 && t.r2.by_mark) ? '; where two rosters had the same week-15 score, the marks say which one advanced.' : '.') : '')));
  sec.append(tilesOf([
    ['Rosters matched', `${D.matched}`, `of ${D.entries} entries in ${D.season}`],
    ['Reached week 15', cnt(D.adv), D.matched === D.entries ? `${pct(base * 100, 1)} of your ${D.season} entries · equal odds 16.7%`
      : `${pct(base * 100, 1)} · all ${D.season} entries ${D.entries_adv} (${pct(allRate * 100, 1)}) · equal odds 16.7%`],
    ['Fees on these teams', usd0(D.fees), `cash won by them ${usd0(D.won)}`],
    ['Best team', T.length ? f1(Math.max(...T.map((t) => t.pts))) + ' pts' : '–', 'weeks 1-14'],
  ]));
  const cT = cardOf('By tournament', 'Your matched rosters per tournament, how many reached week 15, and the same for all your entries in it (the entry history).');
  table(cT.appendChild(el('div')), {
    rows: D.tours, sort: 'teams', maxH: 420, cols: [
      { k: 'tournament', label: 'Tournament' }, { k: 'teams', label: 'Rosters', num: true }, { k: 'entries', label: 'All entries', num: true },
      { k: 'fee', label: 'Fee', num: true, fmt: usd }, { k: 'avg_pts', label: 'Avg pts', num: true, fmt: f1 },
      { k: 'adv', label: 'Reached week 15', num: true, fmt: (v, r) => `${cnt(v)} of ${r.teams}` },
      { k: 'all_adv', label: 'All entries', num: true, fmt: (v, r) => `${v} of ${r.entries}`, title: 'Every entry of yours in the tournament, matched or not' }],
  });
  const cX = cardOf('Every team', 'Points weeks 1-14 with DraftKings\' rules (equal to DraftKings\' own), the average place in the pod week by week (that week\'s points only; 6.5 is the middle), ' +
    'weeks with a top-2 score, and how far it went.');
  const res = (t) => {
    if (!t.adv) return el('span', { cls: 'down', text: 'out after week 14' });
    const last = t.r4 || t.r3 || t.r2;
    const where = t.r4 ? 'final' : t.r3 ? 'week 16' : 'week 15';
    const at = last.place ? ordinal(last.place) : last.places ? `${ordinal(last.places[0])}-${ordinal(last.places[1])}` : '';
    const txt = at ? `${where}: ${at} of ${last.size.toLocaleString()}, ${f1(last.pts)} pts` : where;
    const wk = `week-${t.r4 ? 17 : t.r3 ? 16 : 15} score`;
    if (last.maybe) {
      const m = last.maybe;
      return el('span', { cls: 'maybe', title: `${m.rows} row${m.rows > 1 ? 's' : ''} of the entry history ${m.rows > 1 ? 'have' : 'has'} this tournament and ${wk}, and ${m.with.length + 1} rosters have it: ` +
        `the history can't tell which. Each counts as ${m.share} in the totals.`,
        text: `maybe: ${txt}, or ${m.with.join(' / ')} (same ${wk})` + (last.cash ? `; won ${usd(last.cash)} if it was this one` : '') });
    }
    const tip = last.places ? `Rosters with the same ${wk} in this tournament took these places; which was which is not in the history.`
      : last.by_mark ? `Another roster had the same ${wk} in this tournament; your tracker sheet's marks say it was this one.` : '';
    return el('span', { cls: 'up', title: tip, text: txt + (t.won ? `, won ${usd(t.won)}` : '') });
  };
  table(cX.appendChild(el('div')), {
    rows: T, sort: 'pts', maxH: 620, cols: [
      { k: 'code', label: 'Team' }, { k: 'tournament', label: 'Tournament' }, { k: 'drafted', label: 'Drafted' },
      { k: 'pts', label: 'Pts wks 1-14', num: true, fmt: f1 },
      { k: 'avg_place', label: 'Avg weekly place', num: true, fmt: (v) => (isNum(v) ? v.toFixed(2) : '–') },
      { k: 'top2', label: 'Top-2 weeks', num: true },
      { k: 'adv', label: 'Result', fmt: (v, r) => res(r), sortVal: (r) => (r.r4 ? 4 : r.r3 ? 3 : r.r2 ? 2 : 1) * 1e5 + r.pts },
      { k: 'top', label: 'Top scorers', fmt: (v) => v.map((x) => `${x.name} ${f1(x.pts)}`).join(', '), sortVal: (r) => (r.top[0] ? r.top[0].pts : 0) }],
  });
  const cP = cardOf('Why: the players on these teams', `Every player on your ${D.matched} matched rosters and how often those teams really reached week 15 ` +
    `(all of them: ${pct(base * 100, 1)}). Pts counted: his average points in the lineup, weeks 1-14. Small counts swing a lot: pick a minimum.`);
  let minN = 3, posF = 'All';
  const rowsP = () => D.players.filter((p) => p.n >= minN && (posF === 'All' || p.pos === posF));
  const mn = el('select', { 'aria-label': 'Minimum teams' }, [1, 3, 5, 10].map((n) => el('option', { value: String(n), text: n === 1 ? 'Every player' : `On ${n}+ teams` })));
  mn.value = '3';
  const ps = posSelect(() => { posF = ps.value; t.redraw(rowsP()); });
  mn.addEventListener('change', () => { minN = Number(mn.value); t.redraw(rowsP()); });
  cP.append(el('div', { cls: 'controls' }, [mn, ps]));
  const t = table(cP.appendChild(el('div')), {
    rows: rowsP(), sort: 'n', maxH: 560, cols: [
      { k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' }, { k: 'n', label: 'Teams', num: true },
      { k: 'my_pct', label: 'Your %', num: true, fmt: (v) => pct(v, 1) }, { k: 'pick', label: 'Avg pick', num: true, fmt: f1 },
      { k: 'counted', label: 'Pts counted', num: true, fmt: f1 },
      { k: 'adv', label: 'Reached week 15', num: true, fmt: (v, r) => `${cnt(v)} of ${r.n}` },
      { k: 'rate', label: 'Rate', num: true, fmt: (v) => rateCell(v, base), title: `Against all your matched teams, ${pct(base * 100, 1)}` }],
  });
  const cB = cardOf('Why: how the teams were built', 'Your matched rosters by build (the first 5 picks = "early") and how often each build really reached week 15.');
  table(cB.appendChild(el('div')), {
    rows: buildRows(D.builds), sort: 'order', desc: false, maxH: 640, cols: [
      { k: 'build', label: 'Build', sortVal: (r) => r.order },
      { k: 'n', label: 'Teams', num: true }, { k: 'adv', label: 'Reached week 15', num: true, fmt: cnt },
      { k: 'rate', label: 'Rate', num: true, fmt: (v) => rateCell(v, base) }],
  });
  // the four tables are long: folded under one line, opened with a click
  const fold = el('details', { cls: 'fold' }, [el('summary', { text: `Show the ${D.season} tables: by tournament, all ${T.length} teams with their results, and why (players and builds)` })]);
  fold.append(cT, cX, cP, cB);
  sec.append(fold);
}

// ------------------------------------------------------------------ HALL OF FAME
TABS.fame = () => withSeasons($('fame-body'), drawFame);

function drawFame(J) {
  const box = $('fame-body');
  const F = J.fame.slice().sort((a, b) => b.season - a.season || a.place - b.place);
  const UF = J.ud ? J.ud.teams.filter((t) => t.roster && t.known && t.known.reached === 17) : [];
  const PF = J.ud && J.ud.paid_finals ? J.ud.paid_finals : [];   // finals found from the payments (2024): the team is not known
  const udWon = UF.reduce((a, t) => a + (udFinalPrize(J.udm, t) || 0), 0) + PF.reduce((a, f) => a + f.final_won, 0);
  const udYears = [...new Set(UF.map((t) => t.season).concat(PF.map((f) => f.season)))].sort((a, b) => b - a);
  const udN = (y) => UF.filter((t) => t.season === y).length + PF.filter((f) => f.season === y).reduce((a, f) => a + f.seats, 0);
  const won = F.reduce((a, f) => a + (f.won || 0), 0);
  const best = F.slice().sort((a, b) => (b.prize || 0) - (a.prize || 0))[0];
  box.append(tilesOf([
    ['Week 17 finals', String(F.length + udYears.reduce((a, y) => a + udN(y), 0)), (F.length ? [...new Set(F.map((f) => f.season))].sort().map((y) => `DraftKings ${y}: ${F.filter((f) => f.season === y).length}`).join(' · ') : 'none yet') +
      udYears.map((y) => ` · Underdog ${y}: ${udN(y)}${PF.some((f) => f.season === y) ? ' (your payments)' : ''}`).join('')],
    ['Won in finals', usd0(won + udWon), (F.length ? `DraftKings ${usd0(won)} from ${usd0(F.reduce((a, f) => a + (f.fee || 0), 0))} in entry fees` : '') +
      (udWon ? ` · Underdog ${usd0(udWon)}` : '')],
    ['Biggest prize', best ? usd0(best.prize) : '–', best ? `${ordinal(best.place)} of ${best.size.toLocaleString()}, ${best.season} ${best.contest}` : ''],
    ['Final seats', usd0(F.reduce((a, f) => a + (f.seat || 0), 0)), 'what the tickets into those finals were worth'],
  ]));
  if (!F.length) box.append(el('p', { cls: 'cap', text: 'No DraftKings team has reached a week 17 final yet.' }));
  // every final, most won first: DraftKings the final's prize (the rounds before pay tickets), Underdog all it was paid in the tournament
  const cards = F.map((f) => ({ won: f.prize || 0, fin: f.prize || 0, season: f.season, draw: () => fameCard(f, box) }))
    .concat(UF.map((t) => {
      const p = udFinalPrize(J.udm, t), tot = udPaidTotal(J.udm, t.season, t.tournament);
      return { won: isNum(tot) ? tot : p || 0, fin: p || 0, season: t.season, draw: () => udFameCard(t, box, p, tot) };
    }))
    .concat(PF.map((f) => ({ won: udPaidFinalTotal(f), fin: f.final_won, season: f.season, draw: () => udPaidFameCard(f, J.ud, box) })));
  cards.sort((a, b) => b.won - a.won || b.fin - a.fin || b.season - a.season);
  if (cards.length > 1) box.append(el('p', { cls: 'cap', text: 'Most won first. DraftKings: the final\'s prize (the rounds before it pay in tickets). ' +
    'Underdog: everything the team was paid in the tournament (its prizes come round by round).' }));
  for (const c of cards) c.draw();
  if (J.alive && J.alive.length) box.append(aliveCard(J));
}

// an Underdog finalist: how far it went from the owner's tracker marks, its points from the stats (place and prize not published)
function udFameCard(t, parent, prize, total) {
  const c = el('div', { cls: 'card fame' });
  parent.append(c);
  const L = t.known.later;
  c.append(el('h3', { text: `${t.season} · Underdog · ${t.tournament} · ${t.code}` }),
    el('div', { cls: 'fame-result' }, [el('span', { cls: 'fame-place', text: 'Reached the week 17 final' }),
      isNum(prize) ? el('span', { cls: 'fame-prize', text: `won ${usd(prize)} in the final` + (isNum(total) && total > prize ? ` · ${usd(total)} in all` : '') })
        : el('span', { cls: 'pill', text: 'place and prize not known' })]),
    el('p', { cls: 'cap', text: `Drafted ${t.date} for a ${usd(t.fee)} entry. Your tracker sheet marks it through week 17. ` +
      (isNum(prize) ? `The prize is from your Underdog transactions (this tournament paid one team of yours in its ${t.season} final)` +
        (isNum(total) && total > prize ? `; with what it was paid for getting out of each round on the way, ${usd(total)} in all` : '') + '; the place is not published' :
        'Underdog does not publish this tournament\'s results, so the place and prize are not known') +
      '; the points are scored with Underdog\'s rules from nflverse stats.' }));
  const path = el('div', { cls: 'path' });
  const steps = [['Round 1 (wks 1-14)', `${f1(t.pts)} pts`, `chance to reach week 15 ${P100(t.p, 0)} · ${P100(t.pctile, 0)} percentile of Best Ball Mania`],
    ['Week 15', `${f1(L[0])} pts`, 'advanced'], ['Week 16', `${f1(L[1])} pts`, 'advanced'], ['Final (week 17)', `${f1(L[2])} pts`, isNum(prize) ? `won ${usd(prize)}` : 'place not known']];
  for (const [r, v, d] of steps) path.append(el('div', { cls: 'step' }, [el('div', { cls: 'step-r', text: r }), el('div', { cls: 'step-v', text: v }), el('div', { cls: 'step-d', text: d })]));
  c.append(path);
  const W = t.weeks.concat(L);
  const cv = el('div', { cls: 'chart' });
  c.append(el('h4', { text: 'Points each week', style: 'margin:12px 0 4px' }), cv);
  columns(cv, {
    cats: W.map((_, i) => String(i + 1)), height: 180, xLabel: 'Week (15-17: the playoff rounds)', aria: 'Points each week',
    series: [{ name: 'Points', color: cssVar('--s1'), values: W }], tipTitle: (i) => `Week ${i + 1}`, fmt: (v) => (isNum(v) ? v.toFixed(2) : '–'),
  });
  const tbl = el('div', { style: 'margin-top:10px' });
  c.append(el('h4', { text: 'The roster', style: 'margin:12px 0 4px' }), tbl);
  const wk = (k, ck) => ({ k, label: `Wk ${k.slice(1)}`, num: true, fmt: (v, r) => el('span', { cls: r[ck] ? 'hof-used' : 'hof-bench', text: isNum(v) ? v.toFixed(1) : '–' }) });
  table(tbl, {
    rows: t.roster, sort: 'w17', maxH: 2000, cols: [{ k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' },
      wk('w15', 'c15'), wk('w16', 'c16'), wk('w17', 'c17'),
      { k: 'season_pts', label: 'Wks 1-14 pts', num: true, fmt: f1 },
      { k: 'r1_used', label: 'Counted wks 1-14', num: true, title: 'Weeks in round 1 his points counted in the best-ball lineup' }],
    foot: 'Bold: in the lineup that counted that week. Underdog scoring (half PPR' + (/TEP|PPR/.test(t.tournament) ? ', this tournament\'s variant' : '') + ') from nflverse stats.',
  });
}

// all a 2024 finalist was paid: one share of each round's prize (every team out of a round gets the same), the seat in week 16, the final
const udPaidFinalTotal = (f) => (f.qual[0] || 0) + (f.qf[0] || 0) + Math.max(...f.sf) + f.final_won;
// a final found from the payments (2024): every team that could be the one, with its chance
function udPaidFameCard(f, U, parent) {
  const c = el('div', { cls: 'card fame' });
  parent.append(c);
  const T = f.candidates.map((code) => U.teams.find((t) => t.code === code)).filter(Boolean);
  const seat = Math.max(...f.sf);
  const total = udPaidFinalTotal(f);
  const amt = (a) => (a.length ? a.map((x) => usd0(x)).join(' and ') : 'nothing');
  c.append(el('h3', { text: `${f.season} · Underdog · ${f.tournament} · ${T.length > 1 ? T.map((t) => t.code).join(' or ') : T.map((t) => t.code).join('')}` }),
    el('div', { cls: 'fame-result' }, [el('span', { cls: 'fame-place', text: 'Reached the week 17 final' }),
      f.final_won ? el('span', { cls: 'fame-prize', text: `won ${usd(f.final_won)} in the final · ${usd(total)} in all` })
        : el('span', { cls: 'fame-prize', text: `${usd(total)} in all · nothing more in the final` })]),
    el('p', { cls: 'cap', text: `From your Underdog payments. ${f.tournament} (${usd(f.fee)} entry, ${f.teams} of your teams) paid you ${amt(f.qual)} for getting out of weeks 1-14, ` +
      `${amt(f.qf)} for week 15 and ${amt(f.sf)} in week 16. Each round pays every team that gets out of it the next round's minimum cash, so ${usd0(seat)} in week 16 ` +
      `is a final seat${f.sf.length > 1 ? `; the ${amt(f.sf.filter((x) => x !== seat))} went to a week-16 loser (a bonus some contests pay)` : ''}. ` +
      (f.final_won ? `The final paid ${usd(f.final_won)} more. ` : 'The final paid nothing more: the team finished in the minimum cash it already had. ') +
      'The file names the tournament, not the team, so here is every team that could be the one: its chance is from its points and the counts Underdog paid. ' +
      'Points are scored with Underdog\'s rules from nflverse stats; the place in the final is not known.' }));
  const tb = el('div');
  c.append(tb);
  table(tb, {
    rows: T.map((t) => ({ code: t.code, date: t.date, pts: t.pts, p: t.p, w15: t.later[0], w16: t.later[1], w17: t.later[2], p17: t.paid.p17 })), sort: 'p17', cols: [
      { k: 'code', label: 'Team' }, { k: 'date', label: 'Drafted' }, { k: 'pts', label: 'Wks 1-14 pts', num: true, fmt: f1 },
      { k: 'p', label: 'Chance wk 15', num: true, fmt: (v) => P100(v, 0), title: 'From its points alone, before the payments' },
      { k: 'w15', label: 'Wk 15', num: true, fmt: f1 }, { k: 'w16', label: 'Wk 16', num: true, fmt: f1 }, { k: 'w17', label: 'Wk 17', num: true, fmt: f1 },
      { k: 'p17', label: 'Chance it is the one', num: true, fmt: (v) => P100(v, 0),
        title: 'Given how many of your teams in this tournament Underdog paid in each round; the pods in weeks 15 and 16 are not known, so they count as even' }],
  });
  for (const t of T) {
    const d = el('details', { style: 'margin-top:8px' }, [el('summary', { text: `${t.code}: the roster` })]);
    const rb = el('div');
    d.append(rb);
    c.append(d);
    const wk = (k, ck) => ({ k, label: `Wk ${k.slice(1)}`, num: true, fmt: (v, r) => el('span', { cls: r[ck] ? 'hof-used' : 'hof-bench', text: isNum(v) ? v.toFixed(1) : '–' }) });
    table(rb, {
      rows: t.roster, sort: 'w17', maxH: 2000, cols: [{ k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' },
        wk('w15', 'c15'), wk('w16', 'c16'), wk('w17', 'c17'), { k: 'season_pts', label: 'Wks 1-14 pts', num: true, fmt: f1 }],
      foot: 'Bold: in the lineup that counted that week.',
    });
  }
}

// the card goes on the page before its chart is drawn (a chart sizes itself to its box)
function fameCard(f, parent) {
  const c = el('div', { cls: 'card fame' });
  if (parent) parent.append(c);
  c.append(el('h3', { text: `${f.season} · ${f.contest}` + (f.entry ? ` · entry ${f.entry}` : '') + (f.team ? ` · ${f.team}` : '') }),
    el('div', { cls: 'fame-result' }, [el('span', { cls: 'fame-place', text: `${ordinal(f.place)} of ${f.size.toLocaleString()}` }),
      el('span', { cls: 'fame-prize', text: `won ${usd(f.prize)}` })]),
    el('p', { cls: 'cap', text: (isNum(f.fee) ? `Drafted for a ${usd(f.fee)} entry. ` : '') +
      `The seat in the final was worth ${usd(f.seat)}; the final paid ${usd0(f.pool)} across ${f.paid ? f.paid.toLocaleString() : f.size.toLocaleString()} places.` +
      (f.check_final === false ? ' (Our week 17 score differs from DraftKings\', probably a stat correction.)' : '') }));
  if (!f.path) {
    c.append(el('p', { cls: 'cap', text: 'No roster for this final: export the final\'s standings from DraftKings (the contest page > Export Lineups) into data/raw/dk_standings/.' }));
    return c;
  }
  const path = el('div', { cls: 'path' });
  for (const p of f.path) {
    let main, det;
    if (p.missing) { main = 'not found'; det = `${p.candidates} matching rows`; } else if (p.round.startsWith('Round 1')) {
      main = `${f1(p.pts)} pts`;
      det = `average weekly place ${f1(p.avg_place)} · top 2 of the pod in ${p.top2} week${p.top2 === 1 ? '' : 's'}`;
    } else if (p.round.startsWith('Final')) {
      main = `${ordinal(p.place)} of ${p.size.toLocaleString()}`;
      det = `${p.pts.toFixed(2)} pts · ${usd(p.cash)}`;
    } else {
      main = p.place === 1 ? 'Won the group' : `${ordinal(p.place)} of ${p.size}`;
      det = `${p.pts.toFixed(2)} pts in a group of ${p.size}` + (p.ticket ? ` · ticket ${usd(p.ticket)}` : '') + (p.cash ? ` · ${usd(p.cash)}` : '');
    }
    path.append(el('div', { cls: 'step' }, [el('div', { cls: 'step-r', text: p.round }), el('div', { cls: 'step-v', text: main }), el('div', { cls: 'step-d', text: det })]));
  }
  c.append(path);
  const r1 = f.path[0];
  if (r1 && r1.places) {
    c.append(el('p', { cls: 'cap', text: 'Place in the pod each week of round 1 (that week\'s points only; – where two of your lineups tied that week): ' +
      r1.places.map((p, i) => `wk ${i + 1}: ${p == null ? '–' : p}`).join(' · ') }));
  }
  const cv = el('div', { cls: 'chart' });
  c.append(el('h4', { text: 'Points each week', style: 'margin:12px 0 4px' }), cv);
  columns(cv, {
    cats: f.weeks.map((_, i) => String(i + 1)), height: 180, xLabel: 'Week (15-17: the playoff rounds)', aria: 'Points each week',
    series: [{ name: 'Points', color: cssVar('--s1'), values: f.weeks }], tipTitle: (i) => `Week ${i + 1}`, fmt: (v) => (isNum(v) ? v.toFixed(2) : '–'),
  });
  const tbl = el('div', { style: 'margin-top:10px' });
  c.append(el('h4', { text: 'The roster', style: 'margin:12px 0 4px' }), tbl);
  const wk = (k, ck) => ({
    k, label: `Wk ${k.slice(1)}`, num: true,
    fmt: (v, r) => el('span', { cls: r[ck] ? 'hof-used' : 'hof-bench', text: isNum(v) ? v.toFixed(1) : '–' }),
  });
  table(tbl, {
    rows: f.roster, sort: 'w17', maxH: 2000, cols: [{ k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' },
      wk('w15', 'c15'), wk('w16', 'c16'), wk('w17', 'c17'),
      { k: 'season_pts', label: 'Wks 1-14 pts', num: true, fmt: f1 },
      { k: 'r1_used', label: 'Counted wks 1-14', num: true, title: 'Weeks in round 1 his points counted in the best-ball lineup' }],
    foot: 'Bold: in the lineup that counted that week. DraftKings scoring (full PPR, 300/100/100-yard bonuses) from nflverse stats.',
  });
  return c;
}

function aliveCard(J) {
  const round = J.alive[0].round || '', last = J.alive[0].last_round || 'Round before';
  const fin = /Final/.test(round);
  const c = cardOf('Still alive this season',
    fin ? 'These lineups are in the week 17 final.' : `These lineups are playing ${round.replace(/^Round 3/, 'round 3')}; a group winner reaches the week 17 final and joins the Hall of fame once DraftKings' history shows it. The Week 16 tab has their groups and chances.`);
  table(c.appendChild(el('div')), {
    rows: J.alive, sort: 'ticket', cols: [
      { k: 'team', label: 'Team', fmt: (v) => (v ? el('a', { href: '#teams/' + v, text: v, onclick: (e) => { if (e && e.preventDefault) e.preventDefault(); pushHash('#teams/' + v); activate('teams'); showTeam(v, true); } }) : '–') },
      { k: 'contest', label: 'Tournament' }, { k: 'round', label: 'Playing' },
      { k: 'last_place', label: last.replace(/^Round \d \((.*)\)$/, (m, w) => w.replace(/^w/, 'W')), num: true, fmt: (v, r) => (isNum(v) ? `${ordinal(v)} of ${r.last_size}, ${r.last_pts.toFixed(2)} pts` : '–') },
      { k: 'ticket', label: 'Seat worth', num: true, fmt: usd }],
  });
  return c;
}
