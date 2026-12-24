/* The two "At a glance" pages: History (tab "history": every season since 2024 on both sites) and the 2026 summary at
   the top of the 2026 season part (drawSeasonGlance, called from app.js TABS.overview). Loaded last: it uses
   seasons.js (loadSeasons, moneyAllTime, usd, usd0, ordinal, udPaidTotal, udFinalPrize, udPaidFinalTotal, cardOf),
   w15_results.js (loadW15Results, tilesOf) and w16.js (loadLate, qlW17). Reads no file of its own. */
'use strict';

// everything both pages need: the seasons files, the week 15 results and the newest playoff week (each may be missing)
function loadGlance() {
  if (!loadGlance.p) {
    const late = typeof loadLate === 'function'
      ? Promise.all([loadLate(16).catch(() => null), typeof qlW17 !== 'undefined' ? qlW17 : null]) : Promise.resolve([null, null]);
    loadGlance.p = Promise.all([loadSeasons(), typeof loadW15Results === 'function' ? loadW15Results().catch(() => null) : null, late])
      .then(([J, w15, [w16, w17]]) => (loadGlance.v = { J, w15, w16: w16 && !(w16 instanceof Promise) ? w16 : null, w17: w17 && !(w17 instanceof Promise) ? w17 : null }));
  }
  return loadGlance.p;
}
// draw now if everything is here (a re-render, a theme switch), else once it arrives
function withGlance(box, f) {
  if (!box) return;
  if (loadGlance.v) { box.replaceChildren(); f(loadGlance.v, box); return; }
  box.replaceChildren(el('p', { cls: 'cap', text: 'Loading…' }));
  loadGlance().then((G) => { box.replaceChildren(); f(G, box); })
    .catch((e) => box.replaceChildren(el('p', { cls: 'cap', text: 'No season history yet (' + e.message + ').' })));
}

// ------------------------------------------------------------------ one season, both sites: drafted -> week 15 -> week 16 -> final
// Each step: n (a number or text), its label, and one line under it. "live": the round is being played.
function roadOf(G, y) {
  const J = G.J, S = (J.seasons || []).find((s) => s.season === y);
  const U = J.ud ? (J.ud.seasons || []).find((s) => s.season === y) : null;
  const M = J.udm ? J.udm.seasons : [];
  const cur = !!(S && S.current) || !!(U && U.current);
  const w16 = cur ? G.w16 : null, w17 = cur ? G.w17 : null;   // this year's playoff weeks (week17.json once it exists)
  // a playoff week's state: being played, over, or still to kick off
  const st = (W) => {
    if (!W) return null;
    const over = !!W.schedule && !(W.games || []).length, live = typeof qlLive === 'function' && qlLive(W);
    return { over, live, word: live ? 'playing now' : over ? 'played' : 'this week' };
  };
  const s16 = st(w16), s17 = st(w17);
  const notes = [];
  const rows = [];
  if (S) {
    const fin = (J.fame || []).filter((f) => f.season === y);
    const k16 = w16 && w16.dk ? w16.dk.head : null, k17 = w17 && w17.dk ? w17.dk.head : null;
    let r3;    // week 16: the history's round-3 rows once there are any, else the lineups holding a round-3 seat
    if (S.r3.n || !S.current) r3 = { n: String(S.r3.n), d: `equal odds ${f1(S.r2.even)}` };
    else r3 = { n: String(S.r2.tickets || 0), d: s16 ? s16.word : w17 ? 'played' : '', live: !!(s16 && s16.live) };
    let r4;    // the final: the history's round-4 rows, else week 17's file, else week 16's result or expectation
    if (S.r4.n || !S.current) {
      r4 = { n: String(S.r4.n), d: fin.length ? `won ${usd0(fin.reduce((a, f) => a + (f.prize || 0), 0))}` : (S.current ? '' : `equal odds ${f1(S.r3.even)}`) };
      if (S.current && s17 && !s17.over && !fin.length) Object.assign(r4, { d: s17.word, live: s17.live });
    } else if (w17) r4 = { n: String(k17 ? k17.alive || 0 : 0), d: s17.word, live: s17.live };
    else if (k16 && k16.settled) r4 = { n: String(k16.won || 0), d: 'reached' };
    else if (k16 && isNum(k16.exp)) r4 = { n: f1(k16.exp), d: 'expected', pending: true };
    else r4 = { n: '–', d: 'to come', pending: true };
    rows.push({
      site: 'DraftKings', short: 'DK', net: S.net, netNote: S.current && S.open_tickets ? `${usd0(S.open_tickets)} in unpaid seats` : '',
      steps: [
        { n: S.teams.toLocaleString(), k: 'Drafted', d: `${usd0(S.fees)} fees` },
        { n: `${S.r2.n}`, k: 'Week 15', d: [pct(S.adv_rate, 0), `equal odds ${f1(S.adv_even)}`] },
        Object.assign({ k: 'Week 16' }, r3), Object.assign({ k: 'Final' }, r4),
      ],
    });
  }
  if (U) {
    const us = M.find((r) => r.season === y && r.kind === 'season');
    // n15 counts out of base15 teams, against even15 (pod-average teams); "min": a lower bound (2024's payments)
    let w15 = null, base15 = U.teams, even15 = U.even, approx = false, min = false;
    let p16 = { n: '–', d: '' }, p17 = { n: '–', d: '' };
    if (U.current) {
      const wu = G.w15 && G.w15.ud ? G.w15.ud.head : null;
      const u16 = w16 && w16.ud ? w16.ud.head : null, u17 = w17 && w17.ud ? w17.ud.head : null;
      if (wu) {          // every team bbmdb had in week 15 (some not in your exports); equal odds known for the settled pods only
        w15 = wu.n;
        if (U.known && U.known < U.teams) { even15 = U.even * U.teams / U.known; approx = true; }
      } else { w15 = U.known_adv; base15 = U.known || U.teams; }
      const n16 = wu ? wu.adv : u16 ? u16.alive : null;
      if (isNum(n16)) p16 = { n: String(n16), d: s16 ? s16.word : w17 ? 'played' : '', live: !!(s16 && s16.live) };
      if (u17) p17 = { n: String(u17.alive || 0), d: s17.word, live: s17.live };
      else if (u16 && isNum(u16.reached)) p17 = { n: String(u16.reached), d: 'reached' };
      else if (u16 && isNum(u16.sim)) p17 = { n: f1(u16.sim), d: 'expected', pending: true };
    } else if (U.paid && U.known < U.teams) {            // 2024: counted from your payments
      w15 = U.paid.w15 + U.paid.w15_min; min = U.paid.w15_min > 0;
      p16 = { n: String(U.paid.w16), d: '' }; p17 = { n: String(U.paid.w17), d: '' };
    } else if (U.known) {                                 // 2025: the tracker's marks
      w15 = U.known_adv; base15 = U.known;
      if (isNum(U.known_w16)) p16 = { n: String(U.known_w16), d: '' };
      if (isNum(U.known_w17)) p17 = { n: String(U.known_w17), d: '' };
    }
    const finWon = J.udm ? udFinalsWon(J, y) : null;
    if (finWon && !p17.d) p17.d = `won ${usd0(finWon)}`;
    if (us && us.entries > U.teams) notes.push(`Underdog ${y}: ${U.teams} teams in your exports, ${us.entries} paid entries in your transactions (the fees and net count them all)`);
    rows.push({
      site: 'Underdog', short: 'UD', net: us ? us.net : null, netNote: us && us.in_play ? 'contests still running' : '',
      steps: [
        { n: U.teams.toLocaleString(), k: 'Drafted', d: `${usd0(us ? us.cost : U.fees)} fees` },
        { n: w15 == null ? '–' : `${w15}${min ? '+' : ''}`, k: 'Week 15',
          d: [isNum(w15) && base15 ? `${pct(100 * w15 / base15, 0)}${min ? '+' : ''}` : null, `equal odds ${approx ? '≈' : ''}${f1(even15)}`] },
        Object.assign({ k: 'Week 16' }, p16), Object.assign({ k: 'Final' }, p17),
      ],
    });
  }
  const A = moneyAllTime(J), row = A.rows.find((r) => r.season === y);
  return { season: y, cur, rows, money: row || null, notes };
}
// what Underdog paid in a season's finals (the tracker's finalists, and the 2024 finals found from the payments)
function udFinalsWon(J, y) {
  if (!J.ud) return 0;
  const UF = J.ud.teams.filter((t) => t.season === y && t.roster && t.known && t.known.reached === 17);
  const PF = (J.ud.paid_finals || []).filter((f) => f.season === y);
  return UF.reduce((a, t) => a + (udFinalPrize(J.udm, t) || 0), 0) + PF.reduce((a, f) => a + (f.final_won || 0), 0);
}

const pNet = (m) => (m.dkp ? m.dkp.net : 0) + (m.udp ? m.udp.net : 0);
const glanceNet = (v, cls) => el('span', { cls: (cls ? cls + ' ' : '') + (v > 0.005 ? 'up' : v < -0.005 ? 'down' : ''), text: isNum(v) ? (v > 0 ? '+\u2060' : '') + usd0(v) : '–' });
function roadCard(R, o = {}) {
  const c = el('div', { cls: 'card road-card' + (R.cur ? ' cur' : '') });
  const m = R.money;
  c.append(el('div', { cls: 'road-head' }, [
    el('h3', {}, [String(R.season), R.cur ? el('span', { cls: 'pill road-pill', text: 'in play' }) : null]),
    m ? el('div', { cls: 'road-net', title: 'Both sites, the season\'s January playoff contests included' }, [glanceNet(m.net, 'road-big'),
      el('span', { cls: 'road-netk', text: (isNum(m.roi) ? `${sgn(m.roi, 0)}% on ${usd0(m.fees)}${R.cur ? ' so far' : ''}` : '') +
        (m.dkp || m.udp ? ` · January playoffs ${(pNet(m) > 0 ? '+\u2060' : '') + usd0(pNet(m))}` : '') })]) : null,
  ]));
  const g = el('div', { cls: 'road', role: 'table', 'aria-label': `${R.season}: teams through each round` });
  g.append(el('div', { cls: 'road-tr road-th', role: 'row' }, [el('span', { role: 'columnheader', text: '' }),
    ...['Drafted', 'Week 15', 'Week 16', 'Final'].map((k) => el('span', { role: 'columnheader', text: k }))]));
  for (const r of R.rows) {
    g.append(el('div', { cls: 'road-tr', role: 'row' }, [
      el('span', { cls: 'road-site', role: 'rowheader' }, [el('b', {}, [el('span', { cls: 'site-long', text: r.site }), el('span', { cls: 'site-short', text: r.short || r.site })]),
        r.net != null ? el('span', { cls: 'road-sitenet', title: 'Season-long contests on this site: won minus fees' }, [glanceNet(r.net)]) : null,
        r.netNote ? el('span', { cls: 'road-sitenote', text: r.netNote }) : null]),
      ...r.steps.map((s) => el('span', { cls: 'road-step' + (s.live ? ' live' : '') + (s.pending ? ' pending' : ''), role: 'cell' }, [
        el('b', { text: s.n }), ...[].concat(s.d || []).filter(Boolean).map((t) => el('small', { text: t }))])),
    ]));
  }
  c.append(g);
  if (o.link) c.append(o.link);
  if (o.foot) c.append(el('p', { cls: 'cap road-foot', text: o.foot }));
  return c;
}
// the note under the season cards: what the columns count. hist: the History page (every season), else the current season's page.
function roadFoot(hist) {
  return 'Week 15: teams that got out of round 1 (weeks 1-14); Week 16 and Final: out of the round before. "Equal odds": what pod-average teams ' +
    'would get' + (hist ? ' ("+": at least; "≈": scaled from the pods with a known cut)' : ' (≈: scaled from the pods with a known cut)') +
    '. The big number is the season on both sites, its January playoff contests included; under each site, its season-long contests alone. ' +
    'Cash only: a DraftKings seat counts when it pays. ' +
    (hist ? 'Underdog\'s counts come from your payments (2024), your tracker sheet (2025) and bbmdb\'s pods (2026).'
      : 'Underdog: bbmdb\'s pods, including teams your exports don\'t have. "Expected": the sweat simulation\'s average while the week is still to play.');
}

// every final reached, most won first (the Hall of fame tab's order). n: the finals it stands for (a 2024 card from the
// payments can be more than one seat). won: null without the Underdog transactions file (its prizes come from there).
function fameRows(J) {
  const out = (J.fame || []).map((f) => ({ season: f.season, site: 'DraftKings', what: f.contest, finish: `${ordinal(f.place)} of ${f.size.toLocaleString()}`, won: f.prize || 0, n: 1 }));
  if (J.ud) {
    for (const t of J.ud.teams.filter((x) => x.roster && x.known && x.known.reached === 17)) {
      const tot = udPaidTotal(J.udm, t.season, t.tournament), p = udFinalPrize(J.udm, t);
      out.push({ season: t.season, site: 'Underdog', what: t.tournament, finish: 'final (place not published)', won: J.udm ? (isNum(tot) ? tot : p || 0) : null, n: 1 });
    }
    for (const f of J.ud.paid_finals || []) out.push({ season: f.season, site: 'Underdog', what: f.tournament, finish: 'final (team from your payments)', won: udPaidFinalTotal(f), n: f.seats || 1 });
  }
  return out.sort((a, b) => (b.won || 0) - (a.won || 0) || b.season - a.season);
}

// ------------------------------------------------------------------ HISTORY at a glance
TABS.history = () => withGlance($('history-body'), drawHistory);

function drawHistory(G, box) {
  const J = G.J, A = moneyAllTime(J), T = A.total;
  const hasCard = (y) => (J.seasons || []).some((s) => s.season === y) || (J.ud && J.ud.seasons.some((s) => s.season === y));
  const years = A.rows.map((r) => r.season).filter(hasCard);
  const noCard = A.rows.filter((r) => !hasCard(r.season));      // 2023: DraftKings' January 2024 playoff contests only
  const done = A.rows.filter((r) => !r.live.length);
  const best = done.slice().sort((a, b) => b.net - a.net)[0];
  const F = fameRows(J);
  const big = F.filter((f) => isNum(f.won)).sort((a, b) => b.won - a.won)[0];
  const po = A.rows.reduce((a, r) => ({ fees: a.fees + (r.dkp ? r.dkp.fees : 0) + (r.udp ? r.udp.fees : 0), won: a.won + (r.dkp ? r.dkp.won : 0) + (r.udp ? r.udp.won : 0) }), { fees: 0, won: 0 });
  const poLive = A.rows.some((r) => r.live.includes('Underdog playoff contests'));
  const nFin = (site) => F.filter((f) => f.site === site).reduce((a, f) => a + f.n, 0);
  const sites = J.udm ? 'both sites' : 'DraftKings only (no Underdog transactions file)';
  const fin = done.reduce((a, r) => ({ net: a.net + r.net, fees: a.fees + r.fees, won: a.won + r.won }), { net: 0, fees: 0, won: 0 });
  const span = done.length ? `${done[0].season}-${String(done[done.length - 1].season).slice(2)}` : '';
  const sign = (v) => (v > 0 ? '+\u2060' : '') + usd0(v);
  const tl = tilesOf([
    ['Finished seasons', sign(fin.net), `${span}, ${sites}: ${usd0(fin.won)} won on ${usd0(fin.fees)}` +
      (A.rows.some((r) => r.live.length) ? `. With ${A.rows.filter((r) => r.live.length).map((r) => r.season).join(', ')} so far: ${sign(T.net)}` : '')],
    best ? ['Best season', (best.net > 0 ? '+\u2060' : '') + usd0(best.net), `${best.season}: ${sgn(best.roi, 0)}% on ${usd0(best.fees)}`] : ['Best season', '–', ''],
    ['Week 17 finals', String(nFin('DraftKings') + nFin('Underdog')), `DraftKings ${nFin('DraftKings')} · Underdog ${nFin('Underdog')}`],
    big ? ['Biggest prize', usd0(big.won), `${big.season} ${big.site}: ${big.finish}, ${big.what}`] : ['Biggest prize', '–', 'no final yet'],
    ['Playoff best ball', (po.won - po.fees > 0 ? '+\u2060' : '') + usd0(po.won - po.fees), `the January contests: ${usd0(po.won)} won on ${usd0(po.fees)}` + (poLive ? '; this season\'s still in play' : '')],
  ]);
  tl.id = 'hist-tiles';
  box.append(tl);

  box.append(el('h3', { cls: 'sub-head', text: 'Season by season: how far your teams got' }));
  const g = el('div', { cls: 'grid3 road-grid' });
  const notes = [];
  for (const y of years) {
    const R = roadOf(G, y);
    notes.push(...R.notes);
    g.append(roadCard(R, R.cur ? { link: tabLink('overview', 'This season in full →', null, 'more-link') } : {}));
  }
  for (const r of noCard) notes.push(`The all-time total also has ${r.season}'s January playoff contests (${(r.net > 0 ? '+\u2060' : '') + usd0(r.net)}), which have no card`);
  box.append(g, el('p', { cls: 'note road-foot', text: roadFoot(true) + (notes.length ? ' ' + notes.join('. ') + '.' : '') }));

  const g2 = el('div', { cls: 'grid2' });
  const cF = cardOf('Your best finishes', 'Every team that reached a week 17 final, most won first. DraftKings: the final\'s prize. Underdog: all the team was paid in its tournament.');
  if (F.length) {
    const ol = el('ol', { cls: 'fame-list' });
    for (const f of F.slice(0, 6)) {
      ol.append(el('li', {}, [el('b', { text: isNum(f.won) ? usd0(f.won) : '–' }), el('span', { text: ` ${f.season} ${f.site} · ${f.what}` }), el('small', { text: f.finish })]));
    }
    cF.append(ol);
    cF.append(tabLink('fame', F.length > 6 ? `All ${F.length} finals, with their rosters →` : 'Their rosters and how they got there →', null, 'more-link'));
  } else cF.append(el('p', { cls: 'cap', text: 'No final yet.' }));
  const cL = cardOf('The detail', null);
  const L = el('nav', { cls: 'start-grid one', 'aria-label': 'History tabs' });
  const item = (tab, title, what, id) => tabLink(tab, [el('b', { text: title }), el('span', { text: what })], id);
  L.append(
    item('seasons', 'Money, every season', 'Fees, prizes and net by season and site, and what is still in play.', 'seasons-money'),
    item('seasons', 'Seasons in detail', 'Every tournament, how your teams placed week by week, Underdog 2024-25 rebuilt from your exports.'),
    item('fame', 'Hall of fame', 'Each final: what it won, its rounds, the roster that did it.'),
    item('playoffs', 'Playoff best ball', 'The January contests drafted for the NFL playoffs, round by round.'),
  );
  cL.append(L);
  g2.append(cF, cL);
  box.append(g2);
}

// ------------------------------------------------------------------ 2026 at a glance (top of the 2026 season part)
function drawSeasonGlance(box) {
  withGlance(box, (G, b) => {
    const J = G.J, cur = (J.seasons || []).find((s) => s.current) || (J.seasons || [])[(J.seasons || []).length - 1];
    if (!cur) return;
    const R = roadOf(G, cur.season);
    const m = R.money;
    const nUd = J.ud ? ((J.ud.seasons.find((s) => s.season === cur.season) || {}).teams || 0) : 0;
    const w15 = R.rows.reduce((a, r) => a + (parseInt(r.steps[1].n, 10) || 0), 0);
    // the newest playoff week: alive in it, or once it is over how many got through
    const late = G.w17 || G.w16;
    let now = null;
    if (late) {
      const dk = late.dk ? late.dk.head : null, ud = late.ud ? late.ud.head : null;
      const over = !!late.schedule && !(late.games || []).length;
      if (late.week === 16 && over) {
        const kd = dk ? (dk.settled ? dk.won || 0 : null) : 0, kud = ud ? (isNum(ud.reached) ? ud.reached : null) : 0;
        now = ['Reached the final', String((kd || 0) + (kud || 0)) + (kd == null || kud == null ? '+' : ''),
          `DraftKings ${kd == null ? 'results to come' : kd} · Underdog ${kud == null ? 'results to come' : kud}`];
      } else {
        const n = (ud ? ud.alive || 0 : 0) + (dk ? dk.alive || 0 : 0);
        now = [late.week === 17 ? (over ? 'Played the final' : 'In the final') : `Alive in week ${late.week}`, String(n),
          `DraftKings ${dk ? dk.alive || 0 : 0} · Underdog ${ud ? ud.alive || 0 : 0}` + (late.week === 17 && over ? '; results on the Week 17 tab' : '')];
      }
    }
    const tiles = [
      ['Teams drafted', (cur.teams + nUd).toLocaleString(), `DraftKings ${cur.teams} · Underdog ${nUd}`],
      ['Reached week 15', String(w15), R.rows.map((r) => `${r.site} ${r.steps[1].n}`).join(' · ')],
      now,
      m ? ['Net so far', (m.net > 0 ? '+\u2060' : '') + usd0(m.net), `${usd0(m.won)} won on ${usd0(m.fees)}` + (m.live.length ? '; more in play' : '')] : null,
    ].filter(Boolean);
    b.append(tilesOf(tiles));
    b.append(roadCard(R, { foot: roadFoot(false) }));
  });
}
