/* Seasons 2024 onward and the hall of fame (tabs "Seasons" and "Hall of fame"). Loaded after app.js, w15_results.js
   and teams.js; reads data/seasons.json (build/seasons.py): DraftKings' contest entry history, every season-long
   best-ball lineup since 2024, and every lineup that reached a week 17 final, with its roster. No ids, no usernames. */
'use strict';

let SEAS = null;
function loadSeasons() {
  if (!SEAS) SEAS = fetch('data/seasons.json', { cache: 'no-cache' }).then((r) => r.json()).then((j) => { SEAS = j; return j; });
  return Promise.resolve(SEAS);
}
// draw now if the file is already here (re-renders, theme switch), else once it arrives
function withSeasons(box, f) {
  if (SEAS && !(SEAS instanceof Promise)) { box.replaceChildren(); f(SEAS); return; }
  box.replaceChildren(el('p', { cls: 'cap', text: 'Loading…' }));
  loadSeasons().then((J) => { box.replaceChildren(); f(J); })
    .catch((e) => box.replaceChildren(el('p', { cls: 'cap', text: 'No season history yet (' + e.message + ').' })));
}

const usd = (v) => (isNum(v) ? (v < 0 ? '−$' : '$') + Math.abs(v).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '–');
const usd0 = (v) => (isNum(v) ? (v < 0 ? '−$' : '$') + Math.round(Math.abs(v)).toLocaleString() : '–');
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

// ------------------------------------------------------------------ SEASONS
TABS.seasons = () => withSeasons($('seasons-body'), drawSeasons);

function drawSeasons(J) {
  const box = $('seasons-body');
  const S = J.seasons;
  const cur = S.find((s) => s.current);
  const tot = S.reduce((a, s) => ({ teams: a.teams + s.teams, fees: a.fees + s.fees, cash: a.cash + s.cash, fin: a.fin + s.r4.n }),
    { teams: 0, fees: 0, cash: 0, fin: 0 });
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

  // ---------------------------------------------- January playoff contests
  if (J.playoffs && J.playoffs.length) {
    const cP = cardOf('Playoff best ball (January)', 'Separate contests drafted for the NFL playoffs, counted under the season they belong to and left out of everything above.');
    table(cP.appendChild(el('div')), {
      rows: J.playoffs, sort: 'season', desc: false, cols: [
        { k: 'season', label: 'Season', fmt: (v, r) => `${v} (${r.months.join(', ')})` }, { k: 'entries', label: 'Entries', num: true },
        { k: 'contests', label: 'Contests', num: true }, { k: 'fees', label: 'Fees', num: true, fmt: usd }, { k: 'cash', label: 'Cash', num: true, fmt: usd },
        { k: 'net', label: 'Net', num: true, fmt: (v) => el('span', { cls: v > 0 ? 'up' : v < 0 ? 'down' : '', text: usd(v) }) }],
    });
    box.append(cP);
  }
}

// ------------------------------------------------------------------ HALL OF FAME
TABS.fame = () => withSeasons($('fame-body'), drawFame);

function drawFame(J) {
  const box = $('fame-body');
  const F = J.fame.slice().sort((a, b) => b.season - a.season || a.place - b.place);
  const won = F.reduce((a, f) => a + (f.won || 0), 0);
  const best = F.slice().sort((a, b) => (b.prize || 0) - (a.prize || 0))[0];
  box.append(tilesOf([
    ['Week 17 finals', String(F.length), F.length ? [...new Set(F.map((f) => f.season))].sort().map((y) => `${y}: ${F.filter((f) => f.season === y).length}`).join(' · ') : 'none yet'],
    ['Won in finals', usd0(won), F.length ? `from ${usd0(F.reduce((a, f) => a + (f.fee || 0), 0))} in entry fees` : ''],
    ['Biggest prize', best ? usd0(best.prize) : '–', best ? `${ordinal(best.place)} of ${best.size.toLocaleString()}, ${best.season} ${best.contest}` : ''],
    ['Final seats', usd0(F.reduce((a, f) => a + (f.seat || 0), 0)), 'what the tickets into those finals were worth'],
  ]));
  if (!F.length) box.append(el('p', { cls: 'cap', text: 'No DraftKings team has reached a week 17 final yet.' }));
  for (const f of F) fameCard(f, box);
  if (J.alive && J.alive.length) box.append(aliveCard(J));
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
  const c = cardOf('Still alive this season',
    `These teams are playing round 3 in week 16; a group winner reaches the week 17 final and joins this page once DraftKings' history shows it.`);
  table(c.appendChild(el('div')), {
    rows: J.alive, sort: 'ticket', cols: [
      { k: 'team', label: 'Team', fmt: (v) => (v ? el('a', { href: '#teams/' + v, text: v, onclick: (e) => { if (e && e.preventDefault) e.preventDefault(); activate('teams'); showTeam(v, true); } }) : '–') },
      { k: 'contest', label: 'Tournament' }, { k: 'round', label: 'Playing' },
      { k: 'last_place', label: 'Week 15', num: true, fmt: (v, r) => `${ordinal(v)} of ${r.last_size}, ${r.last_pts.toFixed(2)} pts` },
      { k: 'ticket', label: 'Seat worth', num: true, fmt: usd }],
  });
  return c;
}
