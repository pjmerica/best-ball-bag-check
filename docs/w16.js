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
  if (J && !(J instanceof Promise)) { box.replaceChildren(); drawLate(J); return; }
  box.replaceChildren(el('p', { cls: 'cap', text: 'Loading…' }));
  loadLate(week).then((j) => { box.replaceChildren(); drawLate(j); })
    .catch((e) => box.replaceChildren(el('p', { cls: 'cap', text: `No week ${week} data yet (${e.message}).` })));
}
TABS.w16 = () => lateTab(16);
TABS.w17 = () => lateTab(17);
// the Week 17 button stays hidden until the build has written week17.json
(function showW17() {
  const b = document.querySelector && document.querySelector('[data-tab="w17"]');
  if (!b) return;
  fetch('data/week17.json', { cache: 'no-cache', method: 'HEAD' }).then((r) => { if (r && r.ok) b.hidden = false; }).catch(() => {});
})();

const w16time = (s) => (s || '').replace('T', ' ').replace(/(:\d\d)?(\.\d+)?(Z|\+00:00)$/, ' UTC');
const w16pct = (v) => (isNum(v) ? (v < 0.001 && v > 0 ? '<0.1%' : (100 * v).toFixed(v < 0.1 ? 1 : 0) + '%') : '–');
const w16who = (list) => (list || []).map(([n, v]) => `${n} ${v > 0 ? '+' : '−'}${Math.abs(100 * v).toFixed(0)}`).join(', ');
const f2 = (v) => (isNum(v) ? v.toFixed(2) : '–');

function drawLate(J) {
  const wk = J.week, fin = !!J.final_round, nxt = wk + 1;
  const box = $(`w${wk}-body`);
  const U = J.ud, K = J.dk;
  const uh = U ? U.head : null, kh = K ? K.head : null;
  const left = J.games || [];
  const started = left.length < (J.n_games || 16) || (U && U.teams.some((t) => t.pts > 0));
  const over = !left.length;
  const goal = fin ? 'win the final' : `reach week ${nxt}`;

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
    table(c.appendChild(el('div')), {
      rows, sort: 'abs', maxH: 460,
      cols: [{ k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' }, { k: 'team', label: 'Team' },
        { k: 'src', label: 'Projection from', fmt: (v) => ({ props: 'props', season: '2026 avg', out: 'ruled out', 'out (your note)': 'out (your news)', questionable: 'questionable (2026 avg, plays in half)' }[v] || v) },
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
    const detD = el('div', { style: 'margin-top:12px' });
    const showD = (t) => detD.replaceChildren(w16Dk(t, J));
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
    const det = el('div', { style: 'margin-top:12px' });
    const show = (t) => det.replaceChildren(w16Pod(t, U.pods[t.pod], started, J));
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
