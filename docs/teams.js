/* Teams tab: one team at a time, DraftKings and Underdog. Loaded after app.js; uses its helpers and
   D (site.json); Underdog boards come from data/ud_pods.json (loadUdBoards). Deep link: #teams/P012-03 or #teams/U045.
   Teams go by the site's own codes. The teams advancing now also show their real DraftKings / Underdog ids,
   from data/team_ids.json (the owner asked for them on the site, 2026-12-21; build/teams.py). */
'use strict';

const TEAM_HASH = (location.hash.match(/^#teams\/([A-Z]\d{3}(?:-\d{2})?)$/) || [])[1] || null;
let TL = null;          // the team list
let teamSel = null;     // code of the team on screen
let teamsRedraw = null; // redraws the team list (to mark the selected row)
let TIDS = null;        // data/team_ids.json: { fields: {site: [[key, label]]}, teams: {code: {key: id}} }

function loadTeamIds() {
  if (!TIDS) TIDS = fetch('data/team_ids.json', { cache: 'no-cache' }).then((r) => r.json()).then((j) => { TIDS = j; return j; });
  return Promise.resolve(TIDS);
}
const idsOf = (code) => (TIDS && TIDS.teams && TIDS.teams[code]) || null;
const entryId = (t) => { const x = idsOf(t.code); return x ? (t.site === 'DraftKings' ? x.round4_entry_key || x.round3_entry_key || x.round2_entry_key || x.contest_entry_key : x.draft_entry_id) : null; };

function copyText(text, btn) {
  const done = () => { const was = btn.textContent; btn.textContent = 'Copied'; setTimeout(() => { btn.textContent = was; }, 1200); };
  if (typeof navigator !== 'undefined' && navigator.clipboard) navigator.clipboard.writeText(text).then(done).catch(() => {});
}

function downloadIds() {
  return loadTeamIds().then((J) => {
    if (typeof Blob === 'undefined' || typeof URL === 'undefined' || !URL.createObjectURL) return;
    const keys = [...new Set(Object.values(J.fields).flat().map(([k]) => k))];
    const label = Object.fromEntries(Object.values(J.fields).flat());
    const q = (v) => (v == null ? '' : /[",\n]/.test(String(v)) ? '"' + String(v).replace(/"/g, '""') + '"' : String(v));
    const lines = [['team', 'site', 'contest', 'drafted'].concat(keys.map((k) => label[k])).map(q).join(',')];
    for (const t of teamList()) {
      const x = J.teams[t.code];
      if (x) lines.push([t.code, t.site, t.contest, t.date].concat(keys.map((k) => x[k])).map(q).join(','));
    }
    const a = el('a', { href: URL.createObjectURL(new Blob([lines.join('\n') + '\n'], { type: 'text/csv' })), download: 'advancing_team_ids.csv' });
    document.body.append(a); a.click(); a.remove();
  }).catch(() => {});
}

function drawIds(box, t) {
  if (!t.adv) return;
  const wrap = el('div', { cls: 'id-box' });
  box.append(wrap);
  loadTeamIds().then((J) => {
    const x = J.teams[t.code];
    if (!x) { wrap.append(el('span', { cls: 'cap', text: 'No ids saved for this team.' })); return; }
    for (const [k, label] of J.fields[t.site]) {
      if (!x[k]) continue;
      const btn = el('button', { type: 'button', text: 'Copy', 'aria-label': 'Copy ' + label });
      btn.addEventListener('click', () => copyText(x[k], btn));
      wrap.append(el('span', { cls: 'id-label', text: label }), el('span', { cls: 'id-val', text: x[k] }), btn);
    }
  }).catch((e) => { wrap.append(el('span', { cls: 'cap', text: 'Could not load the ids (' + e.message + ').' })); });
}

function teamList() {
  if (TL) return TL;
  const udFee = new Map((D.ud.teams || []).filter((t) => t.pod).map((t) => [t.pod, t]));
  const w15 = new Map(D.w15.rows.map((r) => [r.team, r]));
  TL = D.my_teams.map((t) => ({ code: t.team, site: 'DraftKings', contest: t.contest, date: t.date, fee: t.fee, seat: t.seat, tot: t.tot,
    rank: t.rank, k: 2, adv: t.adv || !!t.wild, wild: !!t.wild, margin: t.margin, w15: t.adv || t.wild ? t.w15 : null, live: t.adv || !!t.wild,
    xadv: t.xadv, t, w: w15.get(t.team) }))
    .concat(D.ud.pods.map((p) => ({ code: p.id, site: 'Underdog', contest: p.contest, date: p.date, fee: (udFee.get(p.id) || {}).fee, seat: p.seat, tot: p.tot,
      rank: p.rank, k: p.k, adv: p.adv, margin: p.margin, w15: p.adv ? p.w15 : null, live: isNum(p.alive), xadv: (udFee.get(p.id) || {}).est, p })));
  return TL;
}

TABS.teams = () => {
  const L = teamList();
  let siteF = 'all', resF = 'adv';
  const inp = searchBox('teams-ctl', 'Search team code, entry ID, contest or player', () => drawList(), [
    el('select', { 'aria-label': 'Site', onchange: (e) => { siteF = e.target.value; drawList(); } },
      [['all', 'DraftKings + Underdog'], ['DraftKings', 'DraftKings'], ['Underdog', 'Underdog']].map(([v, t]) => el('option', { value: v, text: t }))),
    el('select', { 'aria-label': 'Result', onchange: (e) => { resF = e.target.value; drawList(); } },
      [['adv', 'Advanced to week 15'], ['out', 'Missed'], ['all', 'All teams']].map(([v, t]) => el('option', { value: v, text: t }))),
    el('button', { type: 'button', text: 'Download all IDs (CSV)', onclick: () => downloadIds() }),
  ]);
  const nAdv = L.filter((t) => t.adv === true);
  $('teams-lead').textContent = `${nAdv.length} of your ${L.length} teams advanced to week 15: ${nAdv.filter((t) => t.site === 'DraftKings').length} DraftKings, ${nAdv.filter((t) => t.site === 'Underdog').length} Underdog. ` +
    'Pick a team for its season: the roster week by week, its place in the pod, who carried it, and its week 15. Each team keeps a link of its own (#teams/code).';
  const idHit = (t, q) => { const x = idsOf(t.code); return !!x && Object.values(x).some((v) => norm(v).includes(q)); };
  const playerHit = (t, q) => {
    if (t.site === 'DraftKings') { const pod = podOf(t.code); const me = pod && pod.teams.find((x) => x.id === t.code); return me && me.p.some((i) => norm(D.players[i].name).includes(q)); }
    const B = (typeof UDB === 'object' && UDB && UDB.pods) ? UDB : null;
    const me = B && (B.pods[t.code] || []).find((x) => x.me);
    return me && me.p.some((x) => norm(B.names[x[0]]).includes(q));
  };
  const visible = () => {
    const q = norm(inp.value);
    return L.filter((t) => (siteF === 'all' || t.site === siteF) && (resF === 'all' || (resF === 'adv' ? t.adv === true : t.adv === false)) &&
      (!q || norm(t.code).includes(q) || norm(t.contest).includes(q) || (q.length > 3 && idHit(t, q)) || (q.length > 2 && playerHit(t, q))));
  };
  const drawList = () => {
    const rows = visible();
    $('teams-count').textContent = `${rows.length} team${rows.length === 1 ? '' : 's'}`;
    table('tb-teamlist', {
      rows, sort: 'margin', maxH: 360, rowCls: (r) => (r.code === teamSel ? 'me' : ''), onRow: (r) => showTeam(r.code, true),
      cols: [{ k: 'code', label: 'Team' }, { k: 'site', label: 'Site' }, { k: 'contest', label: 'Contest' }, { k: 'date', label: 'Drafted' },
        { k: 'fee', label: 'Fee', num: true, fmt: money }, { k: 'tot', label: 'Pts 1-14', num: true, fmt: f1 },
        { k: 'rank', label: 'Place', num: true, fmt: (v, r) => `${v} of 12` }, { k: 'margin', label: 'Margin', num: true, fmt: (v) => signCell(v) },
        { k: 'adv', label: 'Round 1', fmt: (v) => (v == null ? '–' : advCell(v)), sortVal: (r) => (r.adv == null ? null : +r.adv) },
        { k: 'w15', label: 'Wk 15', num: true, fmt: f1 },
        { k: 'eid', label: 'Entry ID', fmt: (v, r) => entryId(r) || '', cls: () => 'id-val', sortVal: (r) => entryId(r) }],
    });
  };
  drawList();
  loadTeamIds().then(() => drawList()).catch(() => {});
  teamsRedraw = drawList;
  // the UD boards also feed the player search; redraw once they arrive
  loadUdBoards().then(() => { if (norm(inp.value).length > 2) drawList(); }).catch(() => {});
  const start = teamSel || TEAM_HASH || (visible()[0] || L[0]).code;
  showTeam(start, false);
};

function podOf(code) {
  return D.pods.find((p) => p.id === code.slice(0, 4));
}

function stepTeam(d) {
  const L = teamList();
  const i = L.findIndex((t) => t.code === teamSel);
  const j = (i + d + L.length) % L.length;
  showTeam(L[j].code, true);
}

function showTeam(code, scroll) {
  const t = teamList().find((x) => x.code === code);
  if (!t) return;
  teamSel = code;
  history.replaceState(null, '', '#teams/' + code);
  if (teamsRedraw) teamsRedraw();
  const box = $('team-detail');
  box.replaceChildren();
  const nav = el('div', { cls: 'controls' }, [
    el('button', { type: 'button', text: '← Previous', onclick: () => stepTeam(-1) }),
    el('button', { type: 'button', text: 'Next →', onclick: () => stepTeam(1) }),
  ]);
  box.append(nav, el('h3', { text: `${t.code} · ${t.site} · ${t.contest}`, style: 'margin-top:8px' }),
    el('p', { cls: 'cap', text: `Drafted ${t.date}` + (isNum(t.fee) ? ` · ${money(t.fee)} entry` : '') + (t.seat ? ` · seat ${t.seat}` : '') +
      (t.site === 'Underdog' ? ` · ${t.p.fmt} · ${t.p.slate || ''}` : ` · ${t.t.family}`) }));
  drawIds(box, t);
  drawW15Line(box, t);
  if (t.site === 'DraftKings') drawDkTeam(t, box);
  else {
    const wait = el('p', { cls: 'cap', text: 'Loading the pod…' });
    box.append(wait);
    loadUdBoards().then((B) => { wait.remove(); drawUdTeam(t, B, box); })
      .catch((e) => { wait.textContent = 'Could not load the Underdog boards (' + e.message + ').'; });
  }
  if (scroll && box.scrollIntoView) box.scrollIntoView({ behavior: 'smooth' });
}

// the team's final week 15 result (data/week15.json, loaded by w15_results.js)
function drawW15Line(box, t) {
  if (!t.adv || typeof loadW15Results !== 'function') return;
  const line = el('div', { cls: 'ok-box w15-line' });
  box.append(line);
  loadW15Results().then((J) => {
    const side = t.site === 'DraftKings' ? J.dk : J.ud;
    const r = side && side.teams.find((x) => x.team === t.code);
    if (!r) { line.remove(); return; }
    const place = t.site === 'DraftKings' ? r.place : r.rank;
    const prize = t.site === 'DraftKings' ? (r.ticket ? ` · won a ${cash(r.ticket)} ticket` : ` · ${cash(r.cash)} prize`) : ` · ${r.k} of ${r.size} went on · margin ${sgn(r.margin, 2)}`;
    line.replaceChildren(el('b', { text: `Week 15: ${r.adv ? 'went on to week 16' : 'out'}. ` }),
      `${r.pts.toFixed(2)} pts, place ${place} of ${r.size}${prize}. Top scorers: ${topScorers(r.lineup)}.`,
      ...(r.adv && typeof tabLink === 'function' ? [' ', tabLink('w16', 'Week 16 tab →')] : []));
  }).catch(() => line.remove());
}

function teamTiles(box, tiles) {
  box.append(el('div', { cls: 'tiles' }, tiles.map(([l, v, d]) => el('div', { cls: 'tile' }, [el('div', { cls: 'label', text: l }), el('div', { cls: 'value', text: v }), el('div', { cls: 'delta', text: d })]))));
}

function placeChart(box, place, k, label) {
  const pl = el('div', { cls: 'chart' });
  box.append(el('p', { cls: 'cap', style: 'margin-top:10px', text: label }), pl);
  lines(pl, {
    x: place.map((_, i) => i + 1), xName: 'After week ', series: [{ name: 'Place', color: cssVar('--s1'), values: place }], yMin: 1, yMax: 12, invert: true,
    ref: k ? { value: k + 0.5, label: `advancing line (top ${k})` } : null, fmt: (v) => `place ${v}`, yFmt: (v) => String(v), height: 190,
    aria: 'place in the pod after each week',
  });
}

function weekCols(nWeeks, byeOf) {
  const cols = [];
  for (let k = 0; k < nWeeks; k++) {
    cols.push({ k: 'w' + k, label: 'W' + (k + 1), num: true, fmt: (v, r) => (byeOf && byeOf(r) === k + 1 ? 'bye' : isNum(v) ? v.toFixed(1) : '–'),
      cls: (r) => (byeOf && byeOf(r) === k + 1 ? 'bye' : r['u' + k] ? 'counted' : 'bench') });
  }
  return cols;
}

function sweatRows(box, names, site) {
  const S = D.sweat;
  if (!S || !S.games || !S.games.length) return;
  const mine = new Set(names.map(norm));
  const rows = S.players.filter((p) => mine.has(norm(p.name)));
  if (!rows.length) return;
  box.append(el('p', { cls: 'cap', style: 'margin-top:12px', text: `Still to play this week (${S.games.join(', ')}): this team's players, with their projection and how much a big game from each moves your expected advances across all your teams.` }));
  const h = el('div');
  box.append(h);
  table(h, {
    rows: rows.map((p) => Object.assign({ proj: site === 'Underdog' ? p.m_ud : p.m_dk, eff: site === 'Underdog' ? p.ud_lev : p.dk_lev }, p)), sort: 'proj',
    cols: [{ k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' }, { k: 'team', label: 'Team' }, { k: 'proj', label: 'Projection', num: true, fmt: f1 },
      { k: 'src', label: 'From' }, { k: 'eff', label: 'Effect on your advances', num: true, fmt: (v) => signCell(v, 2) }],
  });
}

// ------------------------------------------------------------------ DraftKings team
function drawDkTeam(t, box) {
  const m = t.t, pod = podOf(t.code);
  const me = pod.teams.find((x) => x.id === t.code);
  const P = me.p.map((i) => D.players[i]);
  const carried = (m.carried || []).map((i) => D.players[i].name);
  const cost = (m.cost || []).map((i) => D.players[i].name);
  const w = t.w;
  teamTiles(box, [
    m.wild ? ['Round 1', 'Advanced (wildcard)', `${m.rank} of 12 · ${f1(Math.abs(m.margin))} pts short of 2nd; DraftKings sent it on as a wildcard`]
      : ['Round 1', m.adv ? 'Advanced' : 'Out', `${m.rank} of 12 · ${m.margin > 0 ? 'won by' : 'missed by'} ${f1(Math.abs(m.margin))} pts`],
    ['Points, weeks 1-14', f1(m.tot), `expected ${f1(m.exp)} (${sgn(m.over)}) · beat ${pct(m.pctile, 1)} of the field`],
    ['Draft-day xAdv', pct(m.xadv), `calibrated ${pct(m.xadv_cal)} · in the top 2 after ${m.weeks_top2} of 14 weeks`],
    m.adv && w ? ['Week 15', f1(w.w15), (D.w15.pending.length ? `projected ${f1(w.w15_proj)} · ` : '') + `beats 11 advancers from your pods ${pct(w.p_win)} of the time`] : ['Build', m.build, m.stack ? `QB stack: ${m.stack} (+${m.stack_n})` : 'no QB stack'],
  ]);
  if (carried.length || cost.length) {
    box.append(el('p', { cls: 'cap', text: (carried.length ? `Carried by ${carried.join(', ')}: with any one of them at his ADP expectation this team misses. ` : '') +
      (cost.length ? `Cost by ${cost.join(', ')}: with any one of them at his ADP expectation this team advances.` : '') }));
  }
  placeChart(box, m.ranks, 2, 'Place in the pod after each week (DraftKings round 1: top 2 of 12 advance).');
  // roster week by week
  const used = [];
  for (let k = 0; k < 15; k++) used.push(bestBall(P.map((p) => p.wk[k] || 0), me.pos.split('')));
  const cset = new Set(carried), xset = new Set(cost);
  const rows = P.map((p, j) => {
    const r = { name: p.name, pos: p.pos, team: p.team, adp: p.adp, bye: p.bye, flag: cset.has(p.name) ? 'carried' : xset.has(p.name) ? 'cost' : '' };
    let tot = 0, cnt = 0, ex = 0;
    for (let k = 0; k < 15; k++) { r['w' + k] = p.wk[k]; r['u' + k] = used[k][j]; if (k < 14) { tot += p.wk[k] || 0; ex += p.xwk[k] || 0; if (used[k][j]) cnt += p.wk[k] || 0; } }
    return Object.assign(r, { tot, cnt, over: tot - ex });
  });
  const h = el('div', { style: 'margin-top:10px' });
  box.append(h);
  table(h, {
    rows, sort: 'adp', desc: false, maxH: 640,
    cols: [{ k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' }, { k: 'team', label: 'Team' }, { k: 'adp', label: 'ADP', num: true, fmt: f1 }]
      .concat(weekCols(15, (r) => r.bye), [{ k: 'tot', label: 'Pts 1-14', num: true, fmt: f1 }, { k: 'cnt', label: 'Counted', num: true, fmt: f1 },
        { k: 'over', label: 'vs exp', num: true, fmt: (v) => signCell(v) }, { k: 'flag', label: 'Carried / cost' }]),
    foot: 'Bold = in that week\'s best-ball lineup (QB, 2 RB, 3 WR, TE, FLEX). "vs exp": points over the ADP expectation, weeks 1-14.',
  });
  // the pod
  const h2 = el('div', { style: 'margin-top:12px' });
  box.append(el('p', { cls: 'cap', style: 'margin-top:12px', text: 'The pod, weeks 1-14 (other teams by the site\'s anonymous codes).' }), h2);
  table(h2, {
    rows: pod.teams.map((x) => ({ id: x.id, mine: x.me && x.id !== t.code, label: x.id === t.code ? 'This team' : x.me ? `${x.id} (yours)` : x.id, rank: x.rank, tot: x.tot, adv: x.adv, xadv: x.xadv, w15: x.adv ? x.w[14] : null, me: x.id === t.code, build: x.build })),
    sort: 'rank', desc: false, rowCls: (r) => (r.me ? 'me' : ''),
    cols: [{ k: 'rank', label: '#', num: true }, { k: 'label', label: 'Team', fmt: (v, r) => (r.mine ? teamCodeLink(r.id, v) : v) }, { k: 'tot', label: 'Pts 1-14', num: true, fmt: f1 }, { k: 'adv', label: 'Result', fmt: advCell },
      { k: 'xadv', label: 'xAdv', num: true, fmt: (v) => pct(v) }, { k: 'build', label: 'Build' }, { k: 'w15', label: 'Wk 15', num: true, fmt: f1 }],
  });
  if (m.adv) {
    const R = D.dk_w15;
    box.append(el('p', { cls: 'cap', style: 'margin-top:12px', text: R && R.available
      ? 'Week 15 group: see the DraftKings week 15 groups on the Week 15 tab.'
      : 'Week 15: DraftKings round 2 groups are not public, so the "beats 11 advancers" chance compares this team with the other advancers from your pods. Its real place and points (DraftKings\' contest history) are in the week 15 line at the top.' }));
    sweatRows(box, P.map((p) => p.name), 'DraftKings');
  }
}

// ------------------------------------------------------------------ Underdog team
function drawUdTeam(t, B, box) {
  const p = t.p, teams = B.pods[p.id];
  if (!teams) { box.append(el('p', { cls: 'cap', text: 'No board for this pod.' })); return; }
  const meI = teams.findIndex((x) => x.me), me = teams[meI];
  const nm = (i) => B.names[i];
  const R = D.ud.real;
  const alive = R && isNum(p.alive) ? R.teams[p.alive] : null;
  const carried = me.p.filter((x) => x[6] === 1).map((x) => nm(x[0]));
  teamTiles(box, [
    ['Round 1', p.adv == null ? 'Unknown' : p.adv ? 'Advanced' : 'Out',
      `${p.rank} of 12` + (isNum(p.margin) ? ` · ${p.margin > 0 ? 'won by' : 'missed by'} ${f1(Math.abs(p.margin))} pts` : '') + (p.src === 'bbmdb' ? ' · result from bbmdb' : '')],
    ['Points, weeks 1-14', f1(p.tot), isNum(p.cut) ? `cut line ${f1(p.cut)} (${p.k} of 12 advance)` : 'no week 14 cut in this tournament'],
    ['Estimate before the pods', pct(t.xadv), 'against stand-in opponents'],
    alive ? ['Week 15 (bbmdb)', f1(alive.pts), `${alive.rank} of ${alive.size} · ${alive.now ? 'in an advancing spot' : 'outside the advancing spots'} · ${pct(alive.adv, 0)} to advance`]
      : ['Week 15', p.adv ? 'Alive' : '–', p.adv ? '' : 'did not reach week 15'],
  ]);
  if (carried.length) {
    box.append(el('p', { cls: 'cap', text: (carried.length > 5 && isNum(p.margin)
      ? `It advanced by only ${f1(p.margin)} pts, so ${carried.length} players each carried it: without any one of them (lineups re-picked) it finishes at or below the cut line. ${carried.join(', ')}.`
      : `Carried by ${carried.join(', ')}: without any one of them (lineups re-picked) this team finishes at or below the cut line.`) }));
  }
  const cum = teams.map((x) => x.wk.reduce((a, v, i) => { a.push((a[i - 1] || 0) + (v || 0)); return a; }, []));
  const place = cum[meI].map((_, w) => 1 + cum.filter((c, j) => j !== meI && c[w] > cum[meI][w]).length);
  placeChart(box, place, p.k, `Place in the pod after each week${p.k ? ` (top ${p.k} of 12 advance)` : ''}.`);
  const rows = me.p.map((x) => {
    const r = { name: nm(x[0]), pos: x[1], pick: x[2], adp: x[3], tot: x[4], cnt: x[5], flag: x[6] === 1 ? 'carried' : '' };
    const wk = x[7] || [], mask = x[8] || 0;
    for (let k = 0; k < 15; k++) { r['w' + k] = wk[k]; r['u' + k] = (mask >> k) & 1; }
    return r;
  });
  const h = el('div', { style: 'margin-top:10px' });
  box.append(h);
  table(h, {
    rows, sort: 'pick', desc: false, maxH: 640,
    cols: [{ k: 'pick', label: 'Pick', num: true }, { k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' }, { k: 'adp', label: 'UD ADP', num: true, fmt: f1 }]
      .concat(weekCols(15, null), [{ k: 'tot', label: 'Pts 1-14', num: true, fmt: f1 }, { k: 'cnt', label: 'Counted', num: true, fmt: f1 }, { k: 'flag', label: 'Carried' }]),
    foot: `Bold = in that week's best-ball lineup (${p.fmt === 'Superflex' ? 'QB, 2 RB, 2 WR, TE, FLEX, SUPERFLEX' : 'QB, 2 RB, 3 WR, TE, FLEX'}). Underdog scoring for this tournament.`,
  });
  let opp = 0;
  const h2 = el('div', { style: 'margin-top:12px' });
  box.append(el('p', { cls: 'cap', style: 'margin-top:12px', text: 'The pod, weeks 1-14.' }), h2);
  table(h2, {
    rows: teams.map((x) => ({ label: x.me ? 'This team' : `Opponent ${++opp} (seat ${x.seat})`, rank: x.rank, tot: x.tot, adv: x.adv, w15: x.w15, me: x.me,
      top: x.p.filter((y) => y[5] > 0).sort((a, b) => b[5] - a[5]).slice(0, 3).map((y) => `${nm(y[0])} ${f0(y[5])}`).join(', ') })),
    sort: 'rank', desc: false, rowCls: (r) => (r.me ? 'me' : ''),
    cols: [{ k: 'rank', label: '#', num: true }, { k: 'label', label: 'Team' }, { k: 'tot', label: 'Pts 1-14', num: true, fmt: f1 },
      { k: 'adv', label: 'Result', fmt: (v) => (v == null ? '–' : advCell(v)) }, { k: 'top', label: 'Top scorers (counted pts)' }, { k: 'w15', label: 'Wk 15', num: true, fmt: f1 }],
  });
  if (alive && isNum(alive.pod)) {
    const pod = R.pods[alive.pod];
    box.append(el('p', { cls: 'cap', style: 'margin-top:12px', text: `Week 15 pod (bbmdb, ${alive.size} teams, ${alive.slots} advancing): points now, bbmdb's expected final score and advance chance. Bold = counted, underlined = still to play.` }));
    const grid = el('div', { cls: 'pod-grid' });
    pod.cards.forEach((c, k) => {
      const card = el('div', { cls: 'pod-card' + (c.sel ? ' me' : c.me ? ' mine' : '') + (k < alive.slots ? ' adv' : '') });
      card.append(el('div', { cls: 'pod-head' }, [el('b', { text: `${k + 1}. ${c.sel ? 'This team' : c.me ? 'You (another team)' : c.label}` }), el('span', { text: `${f1(c.pts)} pts · exp ${f1(c.exp)} · ${pct(c.adv, 0)}` })]));
      const ul = el('ul', { cls: 'pod-roster' });
      for (const [name, pos, pts, used, out, st] of c.p) {
        const li = el('li', { cls: (used ? 'used' : '') + (out ? ' out' : '') + (st !== 'final' && st !== 'nogame' ? ' pending' : '') });
        li.append(el('span', { text: `${name}${pos ? ' ' + pos : ''}` }), el('span', { cls: 'num', text: st === 'nogame' ? '–' : f1(pts) }));
        ul.append(li);
      }
      card.append(ul);
      grid.append(card);
    });
    box.append(grid);
    const sp = D.sweat && D.sweat.ud_pods && D.sweat.ud_pods[alive.pod];
    if (sp && D.sweat.games && D.sweat.games.length) {
      box.append(el('p', { cls: 'cap', text: `With ${D.sweat.games.join(', ')} still to play, this team advances in ${pct(100 * sp.p_adv, 0)} of the simulations` +
        (sp.sweat.length ? `; it moves most with ${sp.sweat.map(([n, v]) => `${n} (${v > 0 ? 'root for' : 'root against'})`).join(', ')}.` : '.') }));
    }
  }
  if (p.adv) sweatRows(box, rows.map((r) => r.name), 'Underdog');
}

// open a team from anywhere on the site (team code links: teamCodeLink in app.js), scrolled to its page
function openTeam(code) {
  const was = !!rendered.teams;
  teamSel = code;
  activate('teams');
  if (was) showTeam(code, true);
  else { const b = $('team-detail'); if (b && b.scrollIntoView) b.scrollIntoView({ behavior: 'smooth' }); }
}
