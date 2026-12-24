/* Season story tab: renders docs/data/season.json with the chart and table helpers from app.js. */
'use strict';

let SD = null;
const seasonLoad = fetch('data/season.json', { cache: 'no-cache' }).then((r) => r.json()).then((d) => {
  SD = d;
  const active = document.querySelector('section.tab.active');
  if (active && active.id === 'tab-season') { TABS.season(); rendered.season = true; }
}).catch((e) => { const b = $('ss-summary'); if (b) b.textContent = 'Season data could not be loaded (' + e + ').'; });

const ord = (n) => n + (n % 100 >= 11 && n % 100 <= 13 ? 'th' : ['th', 'st', 'nd', 'rd'][n % 10] || 'th');

/* Heatmap: one hue, light to dark (cell opacity on the surface), 2px gaps, tooltip per cell.
   o: rows[] labels, cols[] labels, values[r][c], fmt, tip(r, c) -> rows[], labelW, legendFmt */
function heatmap(container, o) {
  const box = typeof container === 'string' ? $(container) : container;
  box.replaceChildren();
  const W = Math.max(box.clientWidth, 320);
  const labelW = Math.min(o.labelW || 170, W * 0.36);
  const nC = o.cols.length, nR = o.rows.length;
  const cw = (W - labelW - 8) / nC, ch = o.cellH || 20, gap = 2, top = 22;
  const H = top + nR * ch + 30;
  const vals = o.values.flat().filter(isNum);
  const hi = o.max != null ? o.max : Math.max(...vals, 1e-9);
  const color = o.color || cssVar('--s1');
  const op = (v) => (isNum(v) ? 0.1 + 0.9 * Math.min(1, Math.max(0, v / hi)) : 0);
  const s = svg('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': o.aria || 'heatmap' });
  o.cols.forEach((c, ci) => text(s, labelW + ci * cw + cw / 2, top - 7, c, { 'text-anchor': 'middle' }));
  o.rows.forEach((rl, ri) => {
    const y = top + ri * ch;
    text(s, labelW - 8, y + ch / 2 + 4, rl, { 'text-anchor': 'end', class: 'cat' });
    o.values[ri].forEach((v, ci) => {
      const x = labelW + ci * cw;
      const rect = svg('rect', { x: x + gap / 2, y: y + gap / 2, width: Math.max(cw - gap, 1), height: ch - gap, rx: 3,
        fill: isNum(v) ? color : 'none', 'fill-opacity': op(v), stroke: isNum(v) ? 'none' : cssVar('--grid'), class: 'mark' }, s);
      rect.addEventListener('pointermove', (e) => { rect.classList.add('hl'); showTip(e, `${rl} · ${o.cols[ci]}`, o.tip ? o.tip(ri, ci) : [{ value: (o.fmt || f1)(v) }]); });
      rect.addEventListener('pointerleave', () => { rect.classList.remove('hl'); hideTip(); });
    });
  });
  // scale
  const lx = labelW, ly = H - 16, steps = 5, sw = Math.min(46, (W - labelW) / (steps + 2));
  text(s, lx - 8, ly + 9, o.legendLabel || 'scale', { 'text-anchor': 'end' });
  for (let i = 0; i < steps; i++) {
    const v = (hi * (i + 0.5)) / steps;
    svg('rect', { x: lx + i * sw + 1, y: ly, width: sw - 2, height: 10, rx: 2, fill: color, 'fill-opacity': op(v) }, s);
  }
  text(s, lx, ly - 3 + 24, (o.legendFmt || f1)(0), { 'text-anchor': 'start' });
  text(s, lx + steps * sw, ly - 3 + 24, (o.legendFmt || f1)(hi), { 'text-anchor': 'end' });
  box.append(s);
}

const ssTile = ([l, v, d]) => el('div', { cls: 'tile' }, [el('div', { cls: 'label', text: l }), el('div', { cls: 'value', text: v }), el('div', { cls: 'delta', text: d })]);

TABS.season = () => {
  if (!SD) { const b = $('ss-summary'); if (b) b.textContent = 'Loading…'; return; }
  const S = SD, m = S.meta;
  const C = { me: cssVar('--s1'), field: cssVar('--s2'), exp: cssVar('--s3'), s4: cssVar('--s4') };
  const W = S.weekly.rows;

  // ---------------------------------------------------------------- headline
  const best = W.reduce((a, b) => (b.edge > a.edge ? b : a)), worst = W.reduce((a, b) => (b.edge < a.edge ? b : a));
  const dec = W.reduce((a, b) => (b.decided > a.decided ? b : a));
  const cc = S.close.counts, z = S.eff.zero;
  $('ss-tiles').replaceChildren(...[
    ['Weeks you beat the field', `${W.filter((w) => w.edge > 0).length} of ${W.length}`, `avg ${sgn(W.reduce((a, w) => a + w.edge, 0) / W.length)} pts a week`],
    ['Best week vs the field', `Week ${best.week}`, `${sgn(best.edge)} pts per team`],
    ['Worst week vs the field', `Week ${worst.week}`, `${sgn(worst.edge)} pts per team`],
    ['Most decisive week', `Week ${dec.week}`, `${sgn(dec.decided, 0)} advances came from it`],
    ['Advances by under 10 pts', String(cc.adv10), `${cc.miss10} misses by under 10`],
    ['Zero-point weeks cost', `${f0(z.lost_my)} pts`, `per team · field ${f0(z.lost_field)}`],
  ].map(ssTile));
  $('ss-summary').replaceChildren(...S.summary.map((s) => el('li', { text: s })));

  // ---------------------------------------------------------------- week by week
  hbars('ss-edge', {
    cats: W.map((w) => `Week ${w.week}`), labelW: 80, series: [{ name: 'You minus the field', color: C.me, values: W.map((w) => w.edge) }],
    fmt: (v) => sgn(v), tickFmt: (v) => (v > 0 ? '+' : '') + v, aria: 'weekly points edge over the field',
    tip: (i) => [{ value: f1(W[i].my), label: 'your average' }, { value: f1(W[i].field), label: 'field average' },
      { value: pct(W[i].pod_win_rate), label: 'of your teams top-scored their pod (8.3% at random)' }],
  });
  hbars('ss-decided', {
    cats: W.map((w) => `Week ${w.week}`), labelW: 80, series: [{ name: 'Advances that week gave you', color: C.me, values: W.map((w) => w.decided) }],
    fmt: (v) => sgn(v, 0), tickFmt: (v) => (v > 0 ? '+' : '') + v, aria: 'advances decided by each week',
    tip: (i) => [{ value: String(m.my_adv - W[i].decided), label: `your advances if week ${W[i].week} hadn't counted (actual ${m.my_adv})` }],
  });
  legend('ss-lg-spot', [{ name: 'Your teams in the top 2', color: C.me, kind: 'line' }, { name: 'Your eventual advancers already there', color: C.exp, kind: 'line' }, { name: 'Random 16.7%', kind: 'dash' }]);
  lines('ss-spot', {
    x: W.map((w) => w.week), xName: 'After week ', yMin: 0, yFmt: (v) => v + '%', fmt: (v) => pct(v), ref: { value: 16.7, label: 'random 16.7%' },
    series: [{ name: 'Your teams in the top 2', color: C.me, values: W.map((w) => w.top2) },
      { name: 'Eventual advancers already in the top 2', color: C.exp, values: W.map((w) => 100 * w.adv_in2 / m.n_my) }],
  });
  const cb = S.weekly.comebacks, cl = S.weekly.collapses;
  $('ss-turns').replaceChildren(el('b', { text: 'Turnarounds: ' }),
    `${cb.after_w10} of your ${m.my_adv} advancers were outside the top 2 after week 10 (${cb.after_w7} after week 7, ${cb.after_w12} after week 12). ` +
    `Going the other way, ${cl.after_w10} teams in the top 2 after week 10 missed (${cl.after_w12} after week 12).`);
  table('ss-tb-weekly', {
    rows: W, sort: 'week', desc: false, cols: [
      { k: 'week', label: 'Week', num: true }, { k: 'my', label: 'Your avg', num: true, fmt: f1 }, { k: 'field', label: 'Field avg', num: true, fmt: f1 },
      { k: 'edge', label: 'Edge', num: true, fmt: (v) => signCell(v) }, { k: 'my_adv', label: 'Your advancers', num: true, fmt: f1, title: 'Average week score of your teams that advanced' },
      { k: 'my_out', label: 'Your others', num: true, fmt: f1 }, { k: 'pod_win_rate', label: 'Top-scored pod', num: true, fmt: (v) => pct(v), title: 'Share of your teams with the highest score in their pod that week' },
      { k: 'top2', label: 'In top 2', num: true, fmt: (v) => pct(v) }, { k: 'entered', label: 'Moved in', num: true }, { k: 'left', label: 'Dropped out', num: true },
      { k: 'decided', label: 'Advances it gave', num: true, fmt: (v) => signCell(v, 0), title: 'Your advances minus your advances with this week removed from every team in your pods' }],
  });

  // ---------------------------------------------------------------- who carried you
  const CP = S.contrib.players;
  heatmap('ss-heat', {
    rows: CP.map((p) => `${p.name} (${p.pos})`), cols: CP[0] ? CP[0].cells.map((_, i) => String(i + 1)) : [], values: CP.map((p) => p.cells),
    labelW: 200, legendLabel: 'pts per team', fmt: (v) => f1(v), legendFmt: (v) => v.toFixed(1), aria: 'points each player put into your lineups each week',
    tip: (ri, ci) => {
      const p = CP[ri];
      return [{ value: f1(p.cells[ci]), label: 'pts per portfolio team' }, { value: isNum(p.raw[ci]) ? p.raw[ci].toFixed(1) : '–', label: 'his DraftKings score' },
        { value: `${p.counted[ci]} of ${p.n}`, label: 'your teams that counted him' }];
    },
  });
  $('cap-heat').textContent = `Points each player put into your lineups each week, divided across all ${m.n_my} of your teams (so a row adds up to his share of your average team's score). The 25 players here scored ${pct(S.contrib.top25_share)} of your weeks 1-14 points. Darker = more.`;
  table('ss-tb-heat', {
    rows: CP, sort: 'total', maxH: 420, cols: [
      { k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' }, { k: 'n', label: 'Your teams', num: true },
      { k: 'exp', label: 'Your %', num: true, fmt: (v) => pct(v, 0) }, { k: 'field_exp', label: 'Field %', num: true, fmt: (v) => pct(v, 0) },
      { k: 'total', label: 'Pts per team', num: true, fmt: (v) => v.toFixed(1), title: 'Weeks 1-14 points in your lineups, divided by all your teams' },
      { k: 'share', label: 'Share of your pts', num: true, fmt: (v) => pct(v) }, { k: 'rate', label: 'Adv % with him', num: true, fmt: (v) => pct(v) }]
      .concat(CP[0] ? CP[0].cells.map((_, i) => ({ k: 'c' + i, label: 'W' + (i + 1), num: true, fmt: (v, r) => f1(r.cells[i]), sortVal: (r) => r.cells[i] })) : []),
  });

  // ---------------------------------------------------------------- draft slots
  const SL = S.slots;
  legend('ss-lg-slot', [{ name: 'Your teams', color: C.me }, { name: 'Field', color: C.field }]);
  hbars('ss-slot', {
    cats: SL.map((s) => `${ord(s.slot)} player`), labelW: 90,
    series: [{ name: 'Your teams', color: C.me, values: SL.map((s) => s.my_over) }, { name: 'Field', color: C.field, values: SL.map((s) => s.field_over) }],
    fmt: (v) => sgn(v, 0), tickFmt: (v) => (v > 0 ? '+' : '') + v, aria: 'points over ADP expectation by draft slot',
    tip: (i) => [{ value: `${f1(SL[i].my_counted)} vs ${f1(SL[i].field_counted)}`, label: 'pts that counted, you vs field' }],
  });
  table('ss-tb-slot', {
    rows: SL, sort: 'slot', desc: false, cols: [
      { k: 'slot', label: 'Slot', num: true, title: "The team's Nth player by draft-day ADP" },
      { k: 'my_over', label: 'Your pts vs ADP', num: true, fmt: (v) => signCell(v) }, { k: 'field_over', label: 'Field pts vs ADP', num: true, fmt: (v) => signCell(v) },
      { k: 'my_counted', label: 'Your counted pts', num: true, fmt: f1 }, { k: 'field_counted', label: 'Field counted pts', num: true, fmt: f1 },
      { k: 'my_n', label: 'Your players', num: true }, { k: 'field_n', label: 'Field players', num: true }],
  });

  // ---------------------------------------------------------------- close calls
  const hh = S.close.hist;
  const cats = hh.edges.slice(0, -1).map((e) => (e > 0 ? '+' : '') + e);
  columns('ss-close', {
    cats, series: [{ name: 'Your teams', color: C.me, values: hh.edges.slice(0, -1).map((_, i) => hh.adv[i] + hh.miss[i]) }],
    fmt: f0, xLabel: 'Points above the first team out (advanced) or short of 2nd place (missed), bins of 10',
    xLabelShort: 'Points from the cut line, bins of 10', height: 230,
    tipTitle: (i) => `${hh.edges[i]} to ${hh.edges[i + 1]} pts`, refs: [{ at: hh.edges.indexOf(0) - 0.5, label: 'cut line' }],
  });
  $('ss-close-note').textContent = `${cc.adv10} of your advances came by under 10 points (${cc.adv25} under 25, ${cc.adv50} under 50) and ${cc.miss10} of your misses by under 10 (${cc.miss25} under 25, ${cc.miss50} under 50). Not shown: ${hh.adv_beyond} advances by 150+ and ${hh.miss_beyond} misses by 150+.`;
  const who = (c) => (c ? `${c.player} wk ${c.week} (${f1(c.pts)})` : '–');
  table('ss-tb-closeadv', {
    rows: S.close.adv, sort: 'margin', desc: false, maxH: 420, onRow: (r) => openPod(r.pod, r.team), cols: [
      { k: 'team', label: 'Team', fmt: (v) => teamCodeLink(v), title: 'Click the code for the team\'s page, the row for its pod' }, { k: 'contest', label: 'Contest' }, { k: 'margin', label: 'Won by', num: true, fmt: f1 },
      { k: 'best', label: 'Biggest player-week', fmt: (v) => who(v), sortVal: (r) => r.best.effect },
      { k: 'eff', label: 'Worth', num: true, fmt: (v, r) => f1(r.best.effect), sortVal: (r) => r.best.effect, title: 'Team points lost that week had he scored 0' },
      { k: 'flips', label: 'Player-weeks worth the spot', num: true, title: 'Single player-weeks on your team that, at 0, would have cost you the spot' }],
  });
  table('ss-tb-closemiss', {
    rows: S.close.miss, sort: 'margin', maxH: 420, onRow: (r) => openPod(r.pod, r.team), cols: [
      { k: 'team', label: 'Team', fmt: (v) => teamCodeLink(v), title: 'Click the code for the team\'s page, the row for its pod' }, { k: 'contest', label: 'Contest' }, { k: 'margin', label: 'Short by', num: true, fmt: (v) => f1(-v) },
      { k: 'own', label: 'Your fix', fmt: (v, r) => (r.own_flips ? `${r.own.player} wk ${r.own.week}: ${f1(r.own.pts)} → ${f1(r.own.exp)}` : '–'), sortVal: (r) => r.own.effect,
        title: 'The single player-week on your team that, at his ADP expectation, would have put you through' },
      { k: 'own_n', label: 'Such player-weeks', num: true }, { k: 'opp', label: 'Their spike', fmt: (v) => (v && v.flips ? `${v.player} wk ${v.week} (${f1(v.pts)}) for the #${v.place} team` : '–'),
        title: 'A single player-week on a team ahead of you that, gone, would have let you in' }],
  });

  // ---------------------------------------------------------------- efficiency and zero weeks
  const EP = S.eff.pos;
  legend('ss-lg-eff', [{ name: 'Your teams', color: C.me }, { name: 'Field', color: C.field }]);
  hbars('ss-eff', {
    cats: EP.map((p) => p.pos), labelW: 50, domain: [0, 100],
    series: [{ name: 'Your teams', color: C.me, values: EP.map((p) => p.my_share) }, { name: 'Field', color: C.field, values: EP.map((p) => p.field_share) }],
    fmt: (v) => pct(v, 0), tickFmt: (v) => v + '%', aria: 'share of rostered points that counted by position',
    tip: (i) => [{ value: `${f1(EP[i].my_counted)} vs ${f1(EP[i].field_counted)}`, label: 'counted pts per team-week, you vs field' },
      { value: `${f1(EP[i].my_bench)} vs ${f1(EP[i].field_bench)}`, label: 'bench pts per team-week' }],
  });
  table('ss-tb-eff', {
    rows: EP, sort: 'pos', desc: false, cols: [{ k: 'pos', label: 'Pos' }, { k: 'my_share', label: 'Your counted %', num: true, fmt: (v) => pct(v) },
      { k: 'field_share', label: 'Field counted %', num: true, fmt: (v) => pct(v) }, { k: 'my_counted', label: 'Your counted / wk', num: true, fmt: f1 },
      { k: 'field_counted', label: 'Field counted / wk', num: true, fmt: f1 }, { k: 'my_bench', label: 'Your bench / wk', num: true, fmt: f1 },
      { k: 'field_bench', label: 'Field bench / wk', num: true, fmt: f1 }],
  });
  $('ss-zero-note').replaceChildren(el('b', { text: 'If nobody had a zero: ' }),
    `filling every zero-point week (injury, inactive or no touches; byes excluded) with the player's ADP expectation, for every team in your pods, gives you ${z.adv_if_healthy} advances instead of ${z.adv_actual} ` +
    `(${z.gained} gained, ${z.lost_adv} lost). Your average team lost ${f0(z.lost_my)} points to zero weeks, the field's ${f0(z.lost_field)}; ` +
    `your first ${m.core} players by ADP had ${f1(z.core_zero_my)} zero weeks per team (field ${f1(z.core_zero_field)}).`);
  const ZP = S.eff.players;
  const zt = ZP.slice().sort((a, b) => b.lost_total - a.lost_total).slice(0, 12);
  hbars('ss-zero', {
    cats: zt.map((p) => `${p.name} (${p.pos})`), labelW: 190, series: [{ name: 'Points lost across your teams', color: C.field, values: zt.map((p) => p.lost_total) }],
    fmt: f0, aria: 'points your teams lost to each player’s zero weeks',
    tip: (i) => [{ value: String(zt[i].zero_weeks), label: `zero weeks (${zt[i].weeks.join(', ')})` }, { value: `${zt[i].n}`, label: 'your teams hold him' },
      { value: f1(zt[i].lost_team), label: 'pts lost per team holding him' }, { value: String(zt[i].cost), label: 'advances it cost' }],
  });
  table('ss-tb-zero', {
    rows: ZP, sort: 'cost', maxH: 380, cols: [
      { k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' }, { k: 'n', label: 'Your teams', num: true },
      { k: 'zero_weeks', label: 'Zero weeks', num: true }, { k: 'weeks', label: 'Weeks', fmt: (v) => v.join(', ') },
      { k: 'hurt', label: 'Teams it hurt', num: true, title: 'Your teams whose score drops because of his zero weeks' },
      { k: 'lost_team', label: 'Pts lost / team', num: true, fmt: f1 }, { k: 'lost_total', label: 'Pts lost, all', num: true, fmt: f0 },
      { k: 'cost', label: 'Advances cost', num: true, title: 'Your non-advancing teams that advance had his zero weeks been his ADP expectation' }],
  });

  // ---------------------------------------------------------------- stacks
  const SG = S.stacks.groups;
  legend('ss-lg-stack', [{ name: 'Your teams', color: C.me }, { name: 'Field', color: C.field }, { name: 'Random 16.7%', kind: 'dash' }]);
  hbars('ss-stack', {
    cats: SG.map((g) => `${g.key} (${g.mine.n} / ${g.field.n})`), labelW: 260,
    series: [{ name: 'Your teams', color: C.me, values: SG.map((g) => g.mine.rate) }, { name: 'Field', color: C.field, values: SG.map((g) => g.field.rate) }],
    fmt: (v) => pct(v), tickFmt: (v) => v + '%', ref: { value: 16.7, label: '16.7%' }, aria: 'advance rate by QB stack type',
    tip: (i) => [{ value: pct(SG[i].mine.xadv), label: 'your draft-day xAdv' }, { value: pct(SG[i].field.xadv), label: 'field xAdv' }],
  });
  table('ss-tb-stackqb', {
    rows: S.stacks.by_qb, sort: 'n', maxH: 400, cols: [
      { k: 'qb', label: 'QB' }, { k: 'team', label: 'Team' }, { k: 'n', label: 'Your stacks', num: true }, { k: 'adv', label: 'Advanced', num: true },
      { k: 'rate', label: 'Adv %', num: true, fmt: (v) => pct(v) }, { k: 'field_n', label: 'Field stacks', num: true }, { k: 'field_rate', label: 'Field adv %', num: true, fmt: (v) => pct(v) },
      { k: 'avg_pieces', label: 'Pieces', num: true, fmt: f1 }, { k: 'pieces', label: 'Most-paired pass catchers' },
      { k: 'bring', label: 'Wk-17 bring-backs', num: true }, { k: 'o15', label: 'Wk 15' }, { k: 'o16', label: 'Wk 16' }, { k: 'o17', label: 'Wk 17' }],
  });

  // ---------------------------------------------------------------- exposure by draft month
  const MO = S.months;
  const mLabel = (s) => { const [y, mm] = s.split('-'); return ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][+mm - 1] + (y !== '2026' ? ' ' + y : ''); };
  heatmap('ss-months', {
    rows: MO.players.map((p) => `${p.name} (${p.pos})`), cols: MO.months.map((x, i) => `${mLabel(x)} (${MO.n[i]})`), values: MO.players.map((p) => p.cells),
    labelW: 200, legendLabel: 'your exposure', legendFmt: (v) => v.toFixed(0) + '%', max: Math.ceil(Math.max(10, ...MO.players.flatMap((p) => p.cells).filter(isNum)) / 10) * 10, aria: 'exposure by draft month',
    tip: (ri, ci) => {
      const p = MO.players[ri];
      return [{ value: pct(p.cells[ci], 0), label: `of your ${MO.n[ci]} teams that month` }, { value: pct(p.field[ci], 0), label: 'of field teams in those pods' },
        { value: f1(p.adp[ci]), label: 'average ADP that month' }];
    },
  });
  table('ss-tb-months', {
    rows: MO.players, sort: 'n', maxH: 420, cols: [
      { k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' }, { k: 'exp', label: 'Your %', num: true, fmt: (v) => pct(v, 0) },
      { k: 'over', label: 'Pts vs ADP', num: true, fmt: (v) => signCell(v, 0), title: 'Weeks 1-14 points minus ADP expectation' },
      { k: 'rate', label: 'Adv % with him', num: true, fmt: (v) => pct(v) }]
      .concat(MO.months.map((x, i) => ({ k: 'm' + i, label: mLabel(x), num: true, fmt: (v, r) => pct(r.cells[i], 0), sortVal: (r) => r.cells[i] }))),
  });

  // ---------------------------------------------------------------- Underdog
  const UD = S.ud;
  const udCard = $('ss-ud-card');
  if (!UD) { if (udCard) udCard.style.display = 'none'; return; }
  if (udCard) udCard.style.display = '';
  const UW = UD.pods ? UD.pods.weekly : UD.weekly;
  $('ss-ud-note').textContent = UD.pods
    ? `Your ${UD.pods.n} Underdog pods: your teams' average week score against the opponents in the same pods.` + (isNum(UD.adv) ? ` ${UD.adv} of your ${UD.n} exported teams reached week 15.` : '')
    : `Your ${UD.n} Underdog teams' average week score (half PPR)` + (isNum(UD.adv) ? `, split by whether the team reached week 15 (${UD.adv} did).` : '.') + ' Opponents come in when the full Underdog pods are loaded.';
  if (UD.pods) {
    legend('ss-lg-ud', [{ name: 'Your teams', color: C.me, kind: 'line' }, { name: 'Pod opponents', color: C.field, kind: 'line' }]);
    lines('ss-ud-weekly', { x: UW.map((w) => w.week), xName: 'Week ', series: [{ name: 'Your teams', color: C.me, values: UW.map((w) => w.my) }, { name: 'Pod opponents', color: C.field, values: UW.map((w) => w.opp) }], height: 220 });
  } else {
    legend('ss-lg-ud', isNum(UD.adv) ? [{ name: 'Reached week 15', color: C.me, kind: 'line' }, { name: 'Did not', color: C.field, kind: 'line' }] : [{ name: 'Your teams', color: C.me, kind: 'line' }]);
    lines('ss-ud-weekly', { x: UW.map((w) => w.week), xName: 'Week ', height: 220,
      series: isNum(UD.adv) ? [{ name: 'Reached week 15', color: C.me, values: UW.map((w) => w.adv) }, { name: 'Did not', color: C.field, values: UW.map((w) => w.out) }]
        : [{ name: 'Your teams', color: C.me, values: UW.map((w) => w.my) }] });
  }
  hbars('ss-ud-eff', {
    cats: UD.eff.map((p) => p.pos), labelW: 50, domain: [0, 100], series: [{ name: 'Counted share', color: C.me, values: UD.eff.map((p) => p.share) }],
    fmt: (v) => pct(v, 0), tickFmt: (v) => v + '%', aria: 'Underdog share of rostered points that counted',
    tip: (i) => [{ value: f1(UD.eff[i].counted), label: 'counted pts per team-week' }, { value: f1(UD.eff[i].bench), label: 'bench pts per team-week' }],
  });
  table('ss-tb-ud', {
    rows: UD.players, sort: 'per_team', maxH: 380, cols: [
      { k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' }, { k: 'n', label: 'Your teams', num: true }, { k: 'exp', label: 'Your %', num: true, fmt: (v) => pct(v, 0) },
      { k: 'per_team', label: 'Pts per team', num: true, fmt: (v) => v.toFixed(1), title: 'Weeks 1-14 points in your lineups, divided by all your Underdog teams' },
      { k: 'share', label: 'Share of your pts', num: true, fmt: (v) => pct(v) }, { k: 'rate', label: 'Reached wk 15 with him', num: true, fmt: (v) => pct(v) }],
  });
};
