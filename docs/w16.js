/* Week 16 (tab "Week 16"): round 3, live. Reads data/week16.json (build/week16.py: bbmdb's week-16 Underdog pods,
   your DraftKings lineups still alive with their real groups where given, and the sweat simulation). Loaded after
   app.js, seasons.js (cardOf) and w15_results.js (tilesOf). Opponents are anonymous; no ids. */
'use strict';

let W16 = null;
function loadW16() {
  if (!W16) W16 = fetch('data/week16.json', { cache: 'no-cache' }).then((r) => r.json()).then((j) => { W16 = j; return j; });
  return Promise.resolve(W16);
}

TABS.w16 = () => {
  const box = $('w16-body');
  if (W16 && !(W16 instanceof Promise)) { box.replaceChildren(); drawW16(W16); return; }
  box.replaceChildren(el('p', { cls: 'cap', text: 'Loading…' }));
  loadW16().then((J) => { box.replaceChildren(); drawW16(J); })
    .catch((e) => box.replaceChildren(el('p', { cls: 'cap', text: 'No week 16 data yet (' + e.message + ').' })));
};

const w16time = (s) => (s || '').replace('T', ' ').replace(/:\d\dZ$/, ' UTC').replace('Z', ' UTC');
const w16pct = (v) => (isNum(v) ? (v < 0.001 && v > 0 ? '<0.1%' : (100 * v).toFixed(v < 0.1 ? 1 : 0) + '%') : '–');
const w16who = (list) => (list || []).map(([n, v]) => `${n} ${v > 0 ? '+' : '−'}${Math.abs(100 * v).toFixed(0)}`).join(', ');

function drawW16(J) {
  const box = $('w16-body');
  const U = J.ud, K = J.dk, uh = U.head, kh = K.head;
  const left = J.games || [];
  const started = left.length < 16 || U.teams.some((t) => t.pts > 0);
  box.append(el('div', { cls: U.final ? 'ok-box' : 'warn-box' }, [
    el('b', { text: U.final ? 'Week 16 is over. ' : left.length ? `${left.length} of 16 games still to play ` : 'Every game is final; waiting for bbmdb\'s final read. ' },),
    U.final ? 'Underdog: bbmdb\'s final read, saved for the record.' :
      (left.length ? `when this was built (${w16time(J.sweat_built)}): ${left.join(', ')}. ` : '') +
      `Underdog pods read from bbmdb ${w16time(U.fetched)}` + (J.props ? `; sportsbook props ${w16time(J.props)}.` : '.') +
      ' A fresh build (py build/run_all.py) re-reads bbmdb and re-runs the simulation with the games that have finished.',
  ]));

  box.append(tilesOf([
    ['Underdog teams alive', String(uh.alive), `${uh.slots} advancing spots in their pods` + (started ? ` · ${uh.now} in one right now` : '')],
    ['Underdog: expected to reach week 17', f1(uh.sim), `10-90% range ${f0(uh.p10)}-${f0(uh.p90)} · bbmdb ${uh.bbmdb_exp} · equal odds ${f1(uh.even)}`],
    ['DraftKings lineups alive', String(kh.alive), kh.groups ? `${kh.groups} of ${kh.alive} real groups on file` : 'groups not on file yet: measured against a stand-in field'],
    ['DraftKings: expected group wins', isNum(kh.exp) ? kh.exp.toFixed(2) : '–', `10-90% range ${isNum(kh.p10) ? kh.p10.toFixed(1) : '–'}-${isNum(kh.p90) ? kh.p90.toFixed(1) : '–'} · equal odds ${isNum(kh.even) ? kh.even.toFixed(2) : '–'}`],
  ]));

  // ------------------------------------------------ who you're sweating
  if (left.length && J.players && J.players.length) {
    const c = cardOf('Who you\'re sweating this week');
    capMore(c.appendChild(el('div', { cls: 'cap' })),
      'Effect: how much one standard deviation more from that player, everyone else unchanged, moves your expected Underdog advances and DraftKings group wins. Positive: root for him. Negative: your opponents have more of him than you do.',
      `Every finished game is fixed; each player still to play gets a projection from sportsbook props (median of the books, converted the FF Starters way; a player in a covered game with no props is treated as inactive), else from his 2026 points per game. ` +
      `${(J.n_sim || 0).toLocaleString()} simulated finishes, teammates correlated, re-settle every Underdog pod (the real week-16 pods from bbmdb, with each pod's advancing spots) and every DraftKings group ` +
      (kh.groups === kh.alive ? '(your real groups).' : kh.groups ? '(your real groups where given; the rest against a stand-in field).' :
        '(against a stand-in field: the other lineups that reached week 15 from your round-1 pods, in a group of 12 with one going on, the size of past seasons\' round 3).'));
    const rows = J.players.filter((x) => x.ud_mine + x.ud_opp + x.dk_mine + x.dk_field > 0)
      .map((x) => Object.assign({ root: Math.abs(x.total) < 0.02 ? '–' : x.total > 0 ? 'for' : 'against', abs: Math.abs(x.total) }, x));
    table(c.appendChild(el('div')), {
      rows, sort: 'abs', maxH: 460,
      cols: [{ k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' }, { k: 'team', label: 'Team' },
        { k: 'src', label: 'Projection from', fmt: (v) => ({ props: 'props', season: '2026 avg', out: 'ruled out' }[v] || v) },
        { k: 'm_ud', label: 'Proj UD', num: true, fmt: f1 }, { k: 'm_dk', label: 'Proj DK', num: true, fmt: f1 }, { k: 'root', label: 'Root' },
        { k: 'ud_mine', label: 'Your UD teams', num: true }, { k: 'ud_opp', label: 'UD opp teams', num: true },
        { k: 'ud_lev', label: 'UD effect', num: true, fmt: (v) => signCell(v, 2), title: 'Change in expected Underdog advances per +1 SD from him' },
        { k: 'dk_mine', label: 'Your DK lineups', num: true }, { k: 'dk_field', label: kh.groups ? 'DK opp lineups' : 'DK stand-in field', num: true },
        { k: 'dk_lev', label: 'DK effect', num: true, fmt: (v) => signCell(v, 2), title: 'Change in expected DraftKings group wins per +1 SD from him' },
        { k: 'abs', label: 'Size', num: true, fmt: (v) => (isNum(v) ? v.toFixed(2) : '–'), title: 'Both effects together, ignoring sign: how much this player matters to you' }],
    });
    box.append(c);
  }

  // ------------------------------------------------ Underdog
  const cU = cardOf('Underdog: your week 16 pods');
  capMore(cU.appendChild(el('div', { cls: 'cap' })),
    'Each team you have alive, in its real week 16 pod (bbmdb). Chance: the simulation\'s, beside bbmdb\'s own. Swing players: who moves that team\'s chance most (points of chance per +1 SD; negative = an opponent\'s player). Click a row for the pod.',
    'Spots: how many in the pod go on to week 17 (from bbmdb\'s chances, which add up to the spots). bbmdb projects from its own numbers; the simulation from sportsbook props. They agree on the total (' +
    `${f1(uh.sim)} vs ${uh.bbmdb_exp}) but can differ by team, most where one of your players has no prop (treated as inactive) or is ruled out.`);
  const det = el('div', { style: 'margin-top:12px' });
  const show = (t) => det.replaceChildren(w16Pod(t, U.pods[t.pod], started));
  table(cU.appendChild(el('div')), {
    rows: U.teams.map((t) => Object.assign({ swing: isNum(t.p_sim) ? t.p_sim * (1 - t.p_sim) : null, who: w16who(t.sweat) }, t)),
    sort: 'p_sim', maxH: 520, onRow: show,
    cols: [{ k: 'code', label: 'Team' }, { k: 't', label: 'Tournament' }, { k: 'd', label: 'Drafted' }, { k: 'w15', label: 'Wk 15 pts', num: true, fmt: f1 },
      ...(started ? [{ k: 'pts', label: 'Wk 16 pts', num: true, fmt: f1 }, { k: 'rank', label: 'Place now', num: true, fmt: (v, t) => `${v} of ${t.size}` },
        { k: 'now', label: 'Now', fmt: (v) => el('span', { cls: v ? 'adv-yes' : 'adv-no', text: v ? '✓ in' : '✗ out' }), sortVal: (t) => +t.now },
        { k: 'left', label: 'Yours to play', num: true }] : []),
      { k: 'size', label: 'Pod', num: true, title: 'Teams in the pod' }, { k: 'slots', label: 'Spots', num: true },
      { k: 'p_sim', label: 'Chance', num: true, fmt: w16pct }, { k: 'adv', label: 'bbmdb', num: true, fmt: (v) => pct(v, 0) },
      { k: 'who', label: 'Swing players' }],
  });
  cU.append(det);
  box.append(cU);
  const firstU = U.teams.slice().sort((a, b) => (b.swing || 0) - (a.swing || 0))[0];
  if (firstU) show(firstU);

  // ------------------------------------------------ DraftKings
  const cD = cardOf('DraftKings: your lineups in week 16');
  capMore(cD.appendChild(el('div', { cls: 'cap' })),
    `Your ${kh.alive} lineups that won a place in week 16 (round 3). One lineup in each group goes on to the week 17 final. Click a row for its roster` + (kh.groups ? ' and group.' : '.'),
    (kh.groups === kh.alive ? 'Every group is your real one, from what you gave the site.' :
      'DraftKings doesn\'t show the groups to the site, so a lineup without its real group is measured against a stand-in field: every other lineup from your round-1 pods that reached week 15, in a group of 12 (round 3 had 12 in past seasons, a few 10). Give the site a group and its chance comes from the real opponents. ') +
    ' Projected: the simulation\'s average DraftKings points this week (full PPR, bonuses).');
  const detD = el('div', { style: 'margin-top:12px' });
  const showD = (t) => detD.replaceChildren(w16Dk(t));
  table(cD.appendChild(el('div')), {
    rows: K.teams.map((t) => Object.assign({ who: w16who(t.sweat), even: t.k / t.size }, t)), sort: 'p_win', maxH: 420, onRow: showD,
    cols: [{ k: 'code', label: 'Lineup' }, { k: 'contest', label: 'Tournament' }, { k: 'w15_place', label: 'Week 15', fmt: (v) => (v === 1 ? 'won its group' : `${ordinal(v)}, went on`) },
      { k: 'src', label: 'Group', fmt: (v, t) => (v === 'your group' ? `yours (${t.size})` : 'stand-in (12)') },
      { k: 'proj', label: 'Projected', num: true, fmt: f1 }, { k: 'p_win', label: 'Chance to win the group', num: true, fmt: w16pct },
      { k: 'even', label: 'Equal odds', num: true, fmt: w16pct }, { k: 'who', label: 'Swing players' }],
  });
  cD.append(detD);
  box.append(cD);
  const firstD = K.teams.slice().sort((a, b) => b.p_win - a.p_win)[0];
  if (firstD) showD(firstD);
}

// one Underdog pod: every card with each player's points (or projection while his game is to play)
function w16Pod(t, pod, started) {
  const c = el('div');
  c.append(el('h4', { text: `${t.code || 'Team'} · ${t.t} · drafted ${t.d} · week 16 pod (${t.size} teams, ${t.slots} go on)`, style: 'margin:4px 0' }));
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
function w16Dk(t) {
  const c = el('div');
  c.append(el('h4', { text: `${t.code} · ${t.contest} · chance to win the group ${w16pct(t.p_win)}`, style: 'margin:4px 0' }));
  const rows = t.roster.map(([name, pos, team, pts, proj]) => ({ name, pos, team, pts, proj }));
  const tb = el('div');
  c.append(tb);
  table(tb, {
    rows, sort: 'proj', maxH: 2000,
    cols: [{ k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' }, { k: 'team', label: 'Team' },
      { k: 'pts', label: 'Wk 16 pts', num: true, fmt: f1 }, { k: 'proj', label: 'Projected', num: true, fmt: f1 }],
    foot: 'Projected: DraftKings points from sportsbook props (0 = ruled out, or no prop in a game the books cover). Wk 16 pts: finished games.',
  });
  if (t.group) {
    const grid = el('div', { cls: 'pod-grid', style: 'margin-top:10px' });
    for (const card of t.group) {
      const d = el('div', { cls: 'pod-card' + (card.me ? ' me' : '') });
      d.append(el('div', { cls: 'pod-head' }, [el('b', { text: card.me ? 'You' : card.label }), el('span', { text: `${card.p.length} players` })]));
      const ul = el('ul', { cls: 'pod-roster' });
      for (const [name, pos, pts, pj] of card.p) {
        ul.append(el('li', { cls: isNum(pts) ? '' : 'pending' }, [el('span', { text: `${name}${pos ? ' ' + pos : ''}` }),
          el('span', { cls: 'num', text: isNum(pts) ? f1(pts) : isNum(pj) ? `proj ${f1(pj)}` : '–' })]));
      }
      d.append(ul);
      grid.append(d);
    }
    c.append(el('p', { cls: 'cap', text: 'Your group, from what you gave the site (opponents in the order DraftKings listed them).' }), grid);
  }
  return c;
}
