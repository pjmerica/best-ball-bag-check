/* Playoff best ball (tab "Playoffs"): the January contests drafted for the NFL playoffs. Loaded after seasons.js;
   reads data/playoffs.json (build/playoffs.py: DraftKings' contest entry history since January 2024 and the playoff
   rosters in DraftKings' exposure exports; Underdog's teams found in its published results) and the Underdog teams
   in the owner's old exports from data/ud_seasons.json (loadSeasons).
   No ids, no usernames. */
'use strict';

let PLAY = null;
function loadPlayoffs() {
  if (!PLAY) {
    PLAY = Promise.all([fetch('data/playoffs.json', { cache: 'no-cache' }).then((r) => r.json()), loadSeasons().catch(() => null)])
      .then(([p, s]) => { p.ud = s && s.ud ? s.ud : null; PLAY = p; return p; });
  }
  return Promise.resolve(PLAY);
}

TABS.playoffs = () => {
  const box = $('playoffs-body');
  if (PLAY && !(PLAY instanceof Promise)) { box.replaceChildren(); drawPlayoffs(PLAY); return; }
  box.replaceChildren(el('p', { cls: 'cap', text: 'Loading…' }));
  loadPlayoffs().then((J) => { box.replaceChildren(); drawPlayoffs(J); })
    .catch((e) => box.replaceChildren(el('p', { cls: 'cap', text: 'No playoff data yet (' + e.message + ').' })));
};

const PO_STAGES = ['WC', 'DIV', 'CON', 'SB'];
const PO_START = { WC: 'Wild card start', DIV: 'Divisional start' };
const PO_OUT = { 'Wild card': 0, Divisional: 1, Conference: 2, 'Super Bowl': 3 };
const netCell = (v) => el('span', { cls: v > 0 ? 'up' : v < 0 ? 'down' : '', text: usd(v) });
const wonVsEven = (w, e) => el('span', { cls: w > e + 0.05 ? 'up' : w < e - 0.05 ? 'down' : '', text: `${w} (${isNum(e) ? e.toFixed(1) : '–'})` });

// one round of a run or roster: "1st of 6 · 110.70"
function poStep(p) {
  if (!p) return '–';
  if (p.won && p.size == null) return 'Won the group';
  const t = `${ordinal(p.place)} of ${p.size.toLocaleString()}`;
  return `${t} · ${p.pts.toFixed(2)}`;
}

// how far a player's NFL team went
function teamRun(p) {
  if (!p.team) return '–';
  if (p.champ) return 'Won the Super Bowl';
  if (!p.out) return 'Not in the playoffs';
  return p.out === 'Super Bowl' ? 'Lost the Super Bowl' : `Out in the ${p.out.toLowerCase()} round`;
}

function drawPlayoffs(J) {
  const box = $('playoffs-body');
  const S = J.seasons || [];
  const SN = J.stage_names || { WC: 'Wild card', DIV: 'Divisional', CON: 'Conference', SB: 'Super Bowl' };
  const up = J.upcoming;
  if (up) {
    const have = up.lineups || up.rosters;
    box.append(el('div', { cls: 'warn-box' }, [el('b', { text: `${up.label}: ` }), have
      ? `${up.lineups} lineups in your DraftKings history so far, ${up.rosters} rosters from your exposure exports.`
      : 'nothing here yet. DraftKings lists a contest in your history only once it starts (the wild-card round, about Jan 9). ' +
        'For the rosters too, download DraftKings\' exposure export after your last playoff draft, and Underdog\'s for its playoff slate ' +
        '(Drafts → Completed); the next build picks both up from Downloads.']));
  }

  const nav = el('div', { cls: 'card', id: 'playoffs-nav' });
  box.append(nav);

  // ------------------------------------------------------------ DraftKings
  box.append(el('h2', { cls: 'site-head', text: 'DraftKings' }));
  if (!S.length) { box.append(el('p', { cls: 'cap', text: 'No playoff contests in your DraftKings history.' })); }
  else {
    const add = (f) => S.reduce((a, s) => a + (f(s) || 0), 0);
    const n = add((s) => s.lineups), fees = add((s) => s.fees), cash = add((s) => s.cash);
    const w1 = add((s) => s.r1.wins), e1 = add((s) => s.r1.exp), wl = add((s) => s.later.wins), nl = add((s) => s.later.n), el_ = add((s) => s.later.exp);
    box.append(tilesOf([
      ['Lineups', n.toLocaleString(), S.map((s) => `${s.label}: ${s.lineups}`).join(' · ')],
      ['Entry fees', usd0(fees), 'Round 1 only: a group win pays the next round\'s entry'],
      ['Cash won', usd0(cash), `Net ${usd0(cash - fees)} (${pct((cash - fees) / fees * 100, 0)} of the fees)`],
      ['First groups won', `${w1} of ${n}`, `${e1.toFixed(1)} at equal odds`],
      ['Later groups won', `${wl} of ${nl}`, `${el_.toFixed(1)} at equal odds`],
    ]));

    // each January (on the page before its chart draws, which sizes itself to the card)
    const cS = cardOf('Each January');
    box.append(cS);
    capMore(cS.appendChild(el('div', { cls: 'cap' })),
      'Every playoff lineup, by the January it was played. Groups won: how many lineups won their group and went on, with the number a lineup picked at random would win in brackets.',
      'Two formats. Wild card start: groups of 6 in the wild-card round, then groups of 6 in the divisional and conference rounds, then a Super Bowl final. ' +
      'Divisional start: groups of 4 in the divisional round, groups of 8 in the conference round, then the final. One lineup per group goes on. ' +
      'Equal odds: 1 in 6 for a group of 6, 1 in 4 for a group of 4, and so on, added over your lineups. ' +
      'Fees are round 1\'s: each later round is entered with the ticket the group win paid. Every place from round 2 on pays some cash.');
    table(cS.appendChild(el('div')), {
      rows: S, sort: 'season', desc: false, cols: [
        { k: 'season', label: 'January', fmt: (v, r) => r.label },
        { k: 'lineups', label: 'Lineups', num: true, fmt: (v, r) => `${v} (${r.wc} wild card · ${r.div} divisional)` },
        { k: 'fees', label: 'Fees', num: true, fmt: usd }, { k: 'cash', label: 'Cash', num: true, fmt: usd },
        { k: 'net', label: 'Net', num: true, fmt: netCell },
        { k: 'r1', label: 'First groups won', num: true, sortVal: (r) => r.r1.wins - r.r1.exp, fmt: (v) => wonVsEven(v.wins, v.exp),
          title: 'Won the first group (equal odds in brackets)' },
        { k: 'later', label: 'Later groups won', num: true, sortVal: (r) => r.later.wins, fmt: (v) => `${v.wins} of ${v.n} (${v.exp.toFixed(1)})` },
        { k: 'best_final', label: 'Super Bowl final', num: true, sortVal: (r) => (r.best_final ? -r.best_final.place : null),
          fmt: (v) => (v ? `${ordinal(v.place)} of ${v.size.toLocaleString()} · ${usd(v.cash)}` : 'none') }],
    });
    const cv = el('div', { cls: 'chart', style: 'margin-top:12px' });
    cS.append(el('h4', { text: 'First groups won, against equal odds', style: 'margin:14px 0 4px' }),
      legendOf([{ name: 'Won', color: cssVar('--s1') }, { name: 'Equal odds', color: cssVar('--s2') }]), cv);
    hbars(cv, {
      cats: S.map((s) => s.label), labelW: 90, aria: 'First groups won against equal odds, each January',
      series: [{ name: 'Won', color: cssVar('--s1'), values: S.map((s) => s.r1.wins) },
        { name: 'Equal odds', color: cssVar('--s2'), values: S.map((s) => s.r1.exp) }],
      fmt: (v) => (Number.isInteger(v) ? String(v) : v.toFixed(1)),
      tip: (i) => [{ label: 'Lineups', value: String(S[i].lineups) }],
    });

    // round by round
    const cR = cardOf('Round by round', 'Each format\'s rounds: lineups that played, how many won their group (equal odds), their average points and the cash.');
    const RR = S.flatMap((s) => s.rounds.map((r) => ({ ...r, label: s.label, season: s.season })));
    table(cR.appendChild(el('div')), {
      rows: RR, cols: [
        { k: 'season', label: 'January', fmt: (v, r) => r.label },
        { k: 'start', label: 'Format', fmt: (v) => PO_START[v] || v },
        { k: 'round', label: 'Round', num: true }, { k: 'stage', label: 'NFL round', fmt: (v) => SN[v] || v },
        { k: 'n', label: 'Lineups', num: true },
        { k: 'sizes', label: 'Group size', num: true, fmt: (v) => v.map((x) => x.toLocaleString()).join(', ') },
        { k: 'wins', label: 'Groups won', num: true, fmt: (v, r) => (r.stage === 'SB' ? 'final' : wonVsEven(v, r.exp)) },
        { k: 'pts', label: 'Avg points', num: true, fmt: (v) => (isNum(v) ? v.toFixed(2) : '–') },
        { k: 'cash', label: 'Cash', num: true, fmt: usd }],
    });
    box.append(cR);

    // every tournament
    const C = J.contests || [];
    const cC = cardOf('Every tournament');
    const odd = C.filter((c) => c.r2 > c.wins);
    cC.append(el('p', { cls: 'cap', text: 'Won rd 1: lineups that won their first group (equal odds in brackets). Rd 2 and rd 3: lineups that played those rounds.' +
      (odd.length ? ' ' + odd.map((c) => `${c.label} ${c.tournament}: ${c.r2} lineups played round 2 from ${c.wins} first-round wins in the history; the other's round 1 is not in the file.`).join(' ') : '') }));
    const selC = el('select', { 'aria-label': 'January' }, [el('option', { value: '', text: 'Every January' })]
      .concat(S.slice().reverse().map((s) => el('option', { value: String(s.season), text: s.label }))));
    const tC = el('div');
    cC.append(el('div', { cls: 'controls' }, [selC]), tC);
    const drawC = () => table(tC, {
      rows: C.filter((c) => !selC.value || String(c.season) === selC.value), sort: 'cash', maxH: 520, cols: [
        { k: 'season', label: 'January', fmt: (v, r) => r.label }, { k: 'tournament', label: 'Tournament' },
        { k: 'start', label: 'Format', fmt: (v) => PO_START[v] || v }, { k: 'fee', label: 'Fee', num: true, fmt: usd },
        { k: 'lineups', label: 'Lineups', num: true },
        { k: 'wins', label: 'Won rd 1', num: true, fmt: (v, r) => wonVsEven(v, r.exp) },
        { k: 'r2', label: 'Rd 2', num: true }, { k: 'r3', label: 'Rd 3', num: true },
        { k: 'final', label: 'Final', fmt: (v) => v || '–' },
        { k: 'best_pts', label: 'Best rd 1 pts', num: true, fmt: (v) => (isNum(v) ? v.toFixed(2) : '–') },
        { k: 'cash', label: 'Cash', num: true, fmt: usd }, { k: 'net', label: 'Net', num: true, fmt: netCell }],
    });
    selC.addEventListener('change', drawC);
    drawC();
    box.append(cC);

    // every run past round 1
    const RU = J.runs || [];
    const cU = cardOf('Every lineup that won its first group',
      'Round by round: place in the group and points. Deepest runs first. Wild card start lineups play all four NFL rounds; divisional start ones begin in the divisional round (– before that).');
    const at = (r, st) => r.path.find((p) => p.stage === st);
    table(cU.appendChild(el('div')), {
      rows: RU, maxH: 520, cols: [
        { k: 'season', label: 'January', fmt: (v, r) => r.label }, { k: 'tournament', label: 'Tournament' },
        ...PO_STAGES.map((st) => ({ k: 'st_' + st, label: SN[st], sortVal: (r) => { const p = at(r, st); return p ? (p.won ? 0 : p.place) : null; },
          fmt: (v, r) => { const p = at(r, st); return p ? el('span', { cls: p.place === 1 ? 'up' : '', text: poStep(p) }) : '–'; } })),
        { k: 'cash', label: 'Cash', num: true, fmt: usd }],
    });
    box.append(cU);

    // rosters
    const R = J.rosters || [];
    if (R.length) drawPoRosters(J, R, box);
  }

  // ------------------------------------------------------------ Underdog
  box.append(el('h2', { cls: 'site-head', text: 'Underdog' }));
  const U = J.ud && J.ud.teams ? J.ud.teams.filter((t) => t.playoff) : [];
  if (!U.length && !(J.underdog && J.underdog.teams && J.underdog.teams.length)) box.append(el('p', { cls: 'cap', text: 'No Underdog playoff teams on file.' }));
  else drawUdPlayoffs(J.ud, U, J.underdog, box, SN);
  sectionNav(nav, box, { prefix: 'px', tab: 'playoffs' });
}

function drawPoRosters(J, R, box) {
  const SN = J.stage_names;
  const bySeason = {};
  for (const r of R) (bySeason[r.season] = bySeason[r.season] || []).push(r);
  for (const [season, list] of Object.entries(bySeason)) {
    const s = (J.seasons || []).find((x) => String(x.season) === season);
    const lab = list[0].label;
    const played = list.some((r) => r.weeks);
    const c = cardOf(`${lab} rosters`);
    const found = list.filter((r) => r.matched).length;
    c.append(el('p', { cls: 'cap', text: (s ? `${list.length} of the ${s.lineups} lineups: ` : `${list.length} lineups: `) +
      'the playoff drafts in your DraftKings exposure exports. ' + (played
      ? `Scored with DraftKings' playoff lineup (QB, RB, 2 WR, TE and FLEX) from nflverse stats; ${found} of ${list.length} equal a row of your history to the cent. ` +
        'Each round shows the lineup\'s points whether or not it was still alive; bold where it was playing. Click a lineup for its roster.'
      : 'Not played yet. Click a lineup for its roster.') }));
    const stages = list[0].stages || PO_STAGES;
    const tb = el('div'), det = el('div', { style: 'margin-top:12px' });
    c.append(tb, det);
    const show = (r) => { det.replaceChildren(poRoster(r, SN)); };
    table(tb, {
      rows: list, sort: 'code', desc: false, onRow: show, cols: [
        { k: 'code', label: 'Lineup' }, { k: 'tournament', label: 'Tournament' }, { k: 'drafted', label: 'Drafted' },
        ...stages.map((st, i) => ({ k: 'w' + i, label: SN[st] || st, num: true, sortVal: (r) => (r.weeks ? r.weeks[i] : null),
          fmt: (v, r) => { if (!r.weeks) return '–'; const alive = r.path.some((p) => p.stage === st); return el('span', { cls: alive ? 'hof-used' : 'hof-bench', text: r.weeks[i].toFixed(2) }); } })),
        { k: 'path', label: 'Result', sortVal: (r) => r.path.length, fmt: (v, r) => poResult(r, SN) },
        { k: 'cash', label: 'Cash', num: true, fmt: usd }],
    });
    show(list.slice().sort((a, b) => b.path.length - a.path.length || (b.weeks ? b.weeks[0] : 0) - (a.weeks ? a.weeks[0] : 0))[0]);
    box.append(c);
  }
  const P = J.players || [];
  if (P.length) {
    const n = R.filter((r) => r.matched).length;
    const c = cardOf('Players on those rosters', `How often each player was on the ${n} rosters, how far his NFL team went, and his DraftKings points over the four rounds. ` +
      'Won wild card: rosters with him that won their wild-card group.');
    table(c.appendChild(el('div')), {
      rows: P, sort: 'rosters', maxH: 520, cols: [
        { k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' }, { k: 'team', label: 'Team' },
        { k: 'out', label: 'His team', sortVal: (r) => (r.champ ? 4 : r.out ? PO_OUT[r.out] : -1), fmt: (v, r) => teamRun(r) },
        { k: 'rosters', label: 'Rosters', num: true }, { k: 'adv', label: 'Won wild card', num: true },
        { k: 'avg_pick', label: 'Avg pick', num: true, fmt: (v) => (isNum(v) ? v.toFixed(1) : '–') },
        { k: 'total', label: 'Playoff pts', num: true, fmt: (v) => (isNum(v) ? v.toFixed(1) : '–') }],
    });
    box.append(c);
  }
}

function poResult(r, SN) {
  if (r.matched === null || !r.weeks) return 'Not played yet';
  if (!r.matched) return 'Not found in the history';
  const last = r.path[r.path.length - 1];
  const where = (SN[last.stage] || last.stage).toLowerCase();
  if (last.place === 1 && last.stage !== 'SB') return `Won the ${where} group`;
  return (r.path.length > 1 ? `Won ${r.path.length - 1}, then ` : '') + `${ordinal(last.place)} of ${last.size} in the ${where} round`;
}

function poRoster(r, SN) {
  const c = el('div');
  c.append(el('h4', { text: `${r.code} · ${r.tournament} · drafted ${r.drafted}`, style: 'margin:4px 0' }));
  if (r.path.length) {
    const path = el('div', { cls: 'path' });
    for (const p of r.path) {
      const main = p.place === 1 && p.stage !== 'SB' ? 'Won the group' : `${ordinal(p.place)} of ${p.size.toLocaleString()}`;
      const det = `${p.pts.toFixed(2)} pts` + (p.ticket ? ` · ticket ${usd(p.ticket)}` : '') + (p.cash ? ` · ${usd(p.cash)}` : '');
      path.append(el('div', { cls: 'step' }, [el('div', { cls: 'step-r', text: SN[p.stage] || p.stage }), el('div', { cls: 'step-v', text: main }), el('div', { cls: 'step-d', text: det })]));
    }
    c.append(path);
  }
  const stages = r.stages || PO_STAGES;
  const rows = r.players.map((p) => ({ ...p, ...Object.fromEntries(stages.map((st, i) => ['w' + i, p.pts[i]])) }));
  const tb = el('div', { style: 'margin-top:8px' });
  c.append(tb);
  table(tb, {
    rows, sort: 'pick', desc: false, maxH: 2000, cols: [
      { k: 'pick', label: 'Pick', num: true }, { k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' }, { k: 'team', label: 'Team' },
      { k: 'out', label: 'His team', fmt: (v, p) => teamRun(p) },
      ...stages.map((st, i) => ({ k: 'w' + i, label: SN[st] || st, num: true,
        fmt: (v, p) => el('span', { cls: p.used[i] && v > 0 ? 'hof-used' : 'hof-bench', text: isNum(v) ? v.toFixed(1) : '–' }) })),
      { k: 'total', label: 'Total', num: true, fmt: (v) => (isNum(v) ? v.toFixed(1) : '–') }],
    foot: 'Bold: in the lineup that counted that round (QB, RB, 2 WR, TE, FLEX). DraftKings scoring (full PPR, 300/100/100-yard bonuses) from nflverse stats.',
  });
  return c;
}

// Underdog: the teams in your old exposure exports (ud_seasons.json) and the teams found in Underdog's public
// files by username (playoffs.json "underdog"), one row per team; a team in both keeps the export's code.
function drawUdPlayoffs(UD, U, PU, box, SN) {
  const pubT = (PU && PU.teams) || [];
  const byCode = Object.fromEntries(pubT.map((t) => [t.code, t]));
  const rows = U.map((t) => ({ ...t, pub: byCode[t.code] || null }))
    .concat(pubT.filter((t) => !t.in_exports).map((t) => ({ code: t.code, season: t.season, tournament: t.tournament, date: t.drafted,
      fee: null, pts: t.pts, pctile: t.pctile, p: t.chance, even: t.even, pub: t })));
  for (const r of rows) {
    if (r.pub) { r.p = r.pub.chance; r.pctile = r.pub.pctile; r.even = r.pub.even; }
    r.adv = r.pub ? (r.pub.path[0].advanced ? 1 : 0) : r.known ? r.known.adv : null;
    r.depth = r.pub ? r.pub.path.length : r.known ? 1 + (r.known.adv ? 1 : 0) : 0;
  }
  const seasons = [...new Set(rows.map((t) => t.season))].sort();
  const known = rows.filter((t) => t.adv !== null);
  const adv = known.filter((t) => t.adv).length;
  const fees = rows.reduce((a, t) => a + (t.fee || 0), 0);
  const noFee = rows.filter((t) => t.fee == null).length;
  const est = rows.filter((t) => t.adv === null).reduce((a, t) => a + (t.p || 0), 0);
  box.append(tilesOf([
    ['Teams', String(rows.length), seasons.map((s) => `Jan ${s + 1}: ${rows.filter((t) => t.season === s).length}`).join(' · ')],
    ['Entry fees', usd0(fees), noFee ? `plus ${noFee} found in Underdog's files, whose fees aren't in them` : ''],
    ['Reached round 2', `${adv} of ${known.length}`, `the teams Underdog published · ${known.reduce((a, t) => a + (t.even || 0), 0).toFixed(1)} at equal odds, ` +
      `${known.reduce((a, t) => a + (t.p || 0), 0).toFixed(1)} from their points`],
    ['Estimated, the rest', `${est.toFixed(1)} of ${rows.length - known.length}`, 'from their points against the published groups'],
  ]));

  const C = ((PU && PU.contests) || []).filter((c) => c.yours);
  const none = ((PU && PU.contests) || []).filter((c) => !c.yours);
  if (C.length) {
    const c = cardOf('Each Underdog contest, round by round');
    const fmtOf = (x) => x.rounds.map((r, i) => (r.k ? `${i ? 'then ' : ''}groups of ${r.size}, top ${r.k}` : `a final of ${r.teams.toLocaleString()}`)).join(', ');
    capMore(c.appendChild(el('div', { cls: 'cap' })),
      'Your teams in Underdog\'s published results, found by your username on this computer. Each round: teams of yours that went on, of those playing it (equal odds in brackets).',
      C.map((x) => `${x.contest} (${x.label}): ${x.entries.toLocaleString()} teams; ${fmtOf(x)}.`).join(' ') +
      (none.length ? ' Searched, none of yours: ' + none.map((x) => `${x.contest} (${x.label})`).join(', ') + '.' : '') +
      ' Underdog publishes the picks and points, not fees or prizes.');
    table(c.appendChild(el('div')), {
      rows: C, sort: 'season', desc: false, cols: [
        { k: 'season', label: 'January', fmt: (v, x) => x.label }, { k: 'contest', label: 'Contest' },
        { k: 'yours', label: 'Your teams', num: true, fmt: (v, x) => `${v} of ${x.entries.toLocaleString()}` },
        ...PO_STAGES.map((st, i) => ({ k: 'r' + i, label: SN[st], sortVal: (x) => (x.rounds[i] ? x.rounds[i].adv : null),
          fmt: (v, x) => { const r = x.rounds[i]; if (!r || !r.yours) return '–'; if (!r.k) return `${r.yours} in the final`;
            return el('span', { cls: r.adv > r.even + 0.05 ? 'up' : r.adv < r.even - 0.05 ? 'down' : '', text: `${r.adv} of ${r.yours} (${r.even.toFixed(1)})` }); } })),
        { k: 'chance', label: 'Round 1 from points', num: true, title: 'Expected teams through round 1 from their wild-card points against the real groups',
          fmt: (v) => (isNum(v) ? v.toFixed(2) : '–') }],
    });
    box.append(c);
  }

  const f = UD && UD.fields && UD.fields[`${seasons[0]}_playoff`];
  const c = cardOf('Every Underdog playoff team');
  capMore(c.appendChild(el('div', { cls: 'cap' })),
    'From your old Underdog exposure exports and from Underdog\'s published results (found by your username). Result: Underdog\'s own places, round by round, where published; chance: from the wild-card points alone. Click a published team for its roster.',
    'Chance: how often a team with these points finishes in the top 2 of 6 when it takes a random team\'s place in the real round-1 groups of its contest ' +
    (f ? `(for the export teams without published results, the ${f.contest}'s ${f.pods.toLocaleString()} groups)` : '') +
    '. By: the wild-card points minus the last team that went on (missed) or minus the best team that didn\'t (made it). Underdog published no results for the Little Way Too Early Wild Card. ' +
    'Underdog published 2024-25\'s Way Too Early Wild Card, Mitten, Big and Bigger Mitten and Gauntlet, and 2025-26\'s Mitten and Gauntlet. Teams in any other playoff contest are here only if one of your exports has them; your only Underdog playoff export has drafts through Nov 24, 2024.');
  const tb = el('div'), det = el('div', { style: 'margin-top:12px' });
  c.append(tb, det);
  const show = (r) => { if (r.pub) det.replaceChildren(udRoster(r, SN)); };
  table(tb, {
    rows, sort: 'depth', maxH: 520, onRow: show, cols: [
      { k: 'code', label: 'Team' }, { k: 'tournament', label: 'Tournament' },
      { k: 'season', label: 'January', fmt: (v) => `Jan ${v + 1}` }, { k: 'date', label: 'Drafted' },
      { k: 'fee', label: 'Fee', num: true, fmt: usd },
      { k: 'pts', label: 'Wild card pts', num: true, fmt: (v) => (isNum(v) ? v.toFixed(2) : '–') },
      { k: 'pctile', label: 'Vs the field', num: true, fmt: (v) => (isNum(v) ? `${ordinal(Math.round(v * 100))} pct` : '–'), title: 'Percentile of the points among every team in the contest\'s round 1' },
      { k: 'p', label: 'Chance', num: true, fmt: (v) => P100(v) },
      { k: 'depth', label: 'Result', sortVal: (t) => (t.adv === null ? null : t.depth * 1000 - (t.pub ? t.pub.path[t.pub.path.length - 1].place : 0)),
        fmt: (v, t) => (t.adv === null ? 'not published' : el('span', { cls: t.adv ? 'adv-yes' : 'adv-no',
          text: (t.adv ? '✓ ' : '✗ ') + (t.pub ? t.pub.path.map((p) => `${ordinal(p.place)} of ${p.size}`).join(' → ') : t.adv ? 'Round 2' : 'Out') })) },
      { k: 'margin', label: 'By', num: true, sortVal: (t) => (t.pub ? t.pub.margin : null), title: 'Wild-card points minus the last team that went on (missed) or the best team that didn\'t (made it)',
        fmt: (v, t) => (t.pub && isNum(t.pub.margin) ? el('span', { cls: t.pub.margin >= 0 ? 'up' : 'down', text: (t.pub.margin >= 0 ? '+' : '') + t.pub.margin.toFixed(2) }) : '–') }],
  });
  const first = rows.filter((r) => r.pub).sort((a, b) => b.depth - a.depth || b.season - a.season || b.pts - a.pts)[0];
  if (first) show(first);
  box.append(c);
}

function udRoster(r, SN) {
  const t = r.pub;
  const c = el('div');
  c.append(el('h4', { text: `${r.code} · ${t.tournament} (${t.label}) · drafted ${t.drafted}`, style: 'margin:4px 0' }));
  const path = el('div', { cls: 'path' });
  for (const p of t.path) {
    const main = p.k ? `${ordinal(p.place)} of ${p.size.toLocaleString()}` + (p.advanced ? ' · went on' : '') : `${ordinal(p.place)} of ${p.size.toLocaleString()}`;
    const det = `${p.pts.toFixed(2)} pts` + (p.k ? (p.advanced
      ? (isNum(p.first_out) ? ` · next best ${p.first_out.toFixed(2)}` : '')
      : (isNum(p.last_in) ? ` · top ${p.k} needed ${p.last_in.toFixed(2)}` : '')) : '') + (p.ties ? ` · tied with ${p.ties}` : '');
    path.append(el('div', { cls: 'step' }, [el('div', { cls: 'step-r', text: SN[p.stage] || p.stage }), el('div', { cls: 'step-v', text: main }), el('div', { cls: 'step-d', text: det })]));
  }
  c.append(path);
  const stages = t.stages || PO_STAGES;
  const rows = t.players.map((p) => ({ ...p, ...Object.fromEntries(stages.map((st, i) => ['w' + i, p.pts[i]])) }));
  const tb = el('div', { style: 'margin-top:8px' });
  c.append(tb);
  table(tb, {
    rows, sort: 'pick', desc: false, maxH: 2000, cols: [
      { k: 'pick', label: 'Round', num: true }, { k: 'overall', label: 'Pick', num: true }, { k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' },
      { k: 'team', label: 'Team' }, { k: 'out', label: 'His team', fmt: (v, p) => teamRun(p) },
      ...stages.map((st, i) => ({ k: 'w' + i, label: SN[st] || st, num: true,
        fmt: (v, p) => el('span', { cls: p.counted[i] ? 'hof-used' : 'hof-bench', text: isNum(v) ? v.toFixed(1) : '–' }) })),
      { k: 'total', label: 'Total', num: true, fmt: (v) => (isNum(v) ? v.toFixed(1) : '–') }],
    foot: 'Bold: counted by Underdog in a round the team played (Underdog\'s file). Every round: Underdog\'s half PPR from nflverse stats, which equals Underdog\'s own number for every counted player.',
  });
  return c;
}
