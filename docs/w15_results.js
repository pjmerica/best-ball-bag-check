/* Week 15 results (final), at the top of the Week 15 tab. Loaded after app.js and dk_w15.js; reads
   data/week15.json (build/week15.py): DraftKings' own place, points and prize for every round-2 entry
   (your contest history, each entry matched to its lineup) and bbmdb's final Underdog week-15 pods.
   No ids, no usernames. */
'use strict';

(function () {
  const base = TABS.w15;
  TABS.w15 = () => { base(); drawW15Results(); };
})();

let W15R = null;
function loadW15Results() {
  if (!W15R) W15R = fetch('data/week15.json', { cache: 'no-cache' }).then((r) => r.json()).then((j) => { W15R = j; return j; });
  return Promise.resolve(W15R);
}

const cash = (v) => (isNum(v) ? '$' + v.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '–');
const placeTxt = (p, n) => `${p} of ${n}`;
const topScorers = (lineup, k = 3) => lineup.slice(0, k).map(([n, , p]) => `${n} ${f1(p)}`).join(', ');

function w15ResultsBox() {
  let box = $('w15-results');
  if (!box) {
    box = el('div', { id: 'w15-results' });
    const h = $('tab-w15').querySelector('h2');
    h.after(box);
  }
  return box;
}

function tilesOf(list) {
  return el('div', { cls: 'tiles' }, list.map(([l, v, d]) => el('div', { cls: 'tile' },
    [el('div', { cls: 'label', text: l }), el('div', { cls: 'value', text: v }), el('div', { cls: 'delta', text: d })])));
}

function drawW15Results() {
  const box = w15ResultsBox();
  box.replaceChildren(el('p', { cls: 'cap', text: 'Loading the week 15 results…' }));
  loadW15Results().then((J) => {
    box.replaceChildren();
    if (!J || !J.dk) return;
    const h = J.dk.head, u = J.ud ? J.ud.head : null;
    $('w15-warn').replaceChildren(el('b', { text: 'Week 15 is final. ' }),
      'The results just below are DraftKings\' own (place, points and prize for each of your round-2 entries, from your contest history) and bbmdb\'s final Underdog pods. ' +
      'Further down is what the page showed while the week was being played: each advancer against the advancers from your own pods.');

    // ------------------------------------------------ the story and the headline numbers
    const top = el('div', { cls: 'card' });
    top.append(el('h3', { text: 'What happened in week 15' }),
      el('ul', { cls: 'story' }, J.story.map((s) => el('li', { text: s }))));
    top.append(tilesOf([
      ['DraftKings to week 16', `${h.adv} of ${h.n}`, `${h.wins} group wins + ${h.adv_second} 2nd-place tickets`],
      ['DraftKings 2nd places', String(h.seconds), `${h.seconds - h.adv_second} of them cash only`],
      ['DraftKings prizes', cash(h.cash), `+ ${cash(h.ticket)} in tickets`],
      ['Millionaire', `${h.mill_wins} of ${h.mill_n}`, `won their group (${h.mill_seconds} 2nd)`],
    ].concat(u ? [['Underdog to week 16', `${u.adv} of ${u.n}`, `${u.close_in} by < 5 pts, ${u.close_out} missed by < 5`]] : [])));
    box.append(top);

    // ------------------------------------------------ DraftKings: where the teams finished
    const C = { mill: cssVar('--s1'), other: cssVar('--s2') };
    const other = h.places.map((v, i) => v - h.mill_places[i]);
    const ch = el('div', { cls: 'card' });
    const lg = el('div', { cls: 'legend' }), cv = el('div', { cls: 'chart' });
    ch.append(el('h3', { text: 'Where your DraftKings teams finished in their week 15 groups' }),
      el('p', { cls: 'cap', text: `Place in the 12-team group, from DraftKings' contest history. Every 1st place got a ticket to week 16` +
        (h.second_ticket.length ? `; in ${h.second_ticket.join(' and ')} 2nd place did too` : '') + `. ${h.n} teams; average place ${h.avg_place}.` }),
      lg, cv);
    box.append(ch);
    for (const it of [{ name: '$20M Millionaire', color: C.mill }, { name: 'Other tournaments', color: C.other }]) {
      const i = el('i'); i.style.background = it.color; lg.append(el('span', {}, [i, it.name]));
    }
    columns(cv, {
      cats: h.places.map((_, i) => String(i + 1)), xLabel: 'Place in the group (1 = won)', aria: 'Your DraftKings week 15 places',
      series: [{ name: '$20M Millionaire', color: C.mill, values: h.mill_places }, { name: 'Other tournaments', color: C.other, values: other }],
      tipTitle: (i) => `Place ${i + 1}`, fmt: (v) => `${v} team${v === 1 ? '' : 's'}`,
    });

    // ------------------------------------------------ DraftKings: by tournament, then each team
    const tc = el('div', { cls: 'card' });
    const tbT = el('div');
    tc.append(el('h3', { text: 'DraftKings round 2 by tournament' }), tbT);
    box.append(tc);
    table(tbT, {
      rows: J.dk.tournaments, sort: 'n', cols: [
        { k: 'contest', label: 'Tournament' }, { k: 'n', label: 'Teams', num: true }, { k: 'wins', label: 'Won group', num: true },
        { k: 'seconds', label: '2nd', num: true }, { k: 'adv', label: 'To week 16', num: true },
        { k: 'avg_place', label: 'Avg place', num: true, fmt: f1 }, { k: 'avg_pts', label: 'Avg pts', num: true, fmt: f1 },
        { k: 'cash', label: 'Cash', num: true, fmt: cash }, { k: 'ticket', label: 'Tickets', num: true, fmt: cash }],
    });

    const dc = el('div', { cls: 'card' });
    const det = el('div'), tbDk = el('div');
    dc.append(el('h3', { text: 'Each DraftKings team in week 15' }),
      el('p', { cls: 'cap', text: 'Points are DraftKings\' own and match the site\'s scoring of the week 15 stats to the cent. "Round 1" is the pod finish that sent the team here. Click a team for its lineup.' }),
      tbDk, det);
    box.append(dc);
    table(tbDk, {
      rows: J.dk.teams, sort: 'pts', maxH: 460, onRow: (r) => lineupBox(det, r, 'DraftKings'), cols: [
        { k: 'team', label: 'Team', fmt: (v) => teamCodeLink(v) }, { k: 'contest', label: 'Tournament' },
        { k: 'r1', label: 'Round 1', fmt: (v) => (v === 'wildcard' ? '3rd (wildcard)' : v === '1' ? '1st' : '2nd') },
        { k: 'pts', label: 'Wk 15 pts', num: true, fmt: (v) => (isNum(v) ? v.toFixed(2) : '–') },
        { k: 'place', label: 'Place', num: true, fmt: (v, r) => placeTxt(v, r.size) },
        { k: 'cash', label: 'Prize', num: true, fmt: (v, r) => (r.ticket ? `${cash(r.ticket)} ticket` : cash(v)), sortVal: (r) => r.cash + r.ticket },
        { k: 'adv', label: 'Week 16', fmt: (v) => advCell(v), sortVal: (r) => (r.adv ? 1 : 0) },
        { k: 'lineup', label: 'Top scorers', fmt: (v) => topScorers(v) }],
    });

    // ------------------------------------------------ Underdog
    if (J.ud) {
      const uc = el('div', { cls: 'card' });
      const udet = el('div'), tbUT = el('div'), tbU = el('div', { style: 'margin-top:12px' });
      uc.append(el('h3', { text: 'Each Underdog team in week 15' }),
        el('p', { cls: 'cap', text: `bbmdb's pods as they finished (read ${u.fetched.slice(0, 16).replace('T', ' ')} UTC). "Spots" is how many of the pod went on; "Margin" is points over the first team out (if you advanced) or behind the last team in. Click a team for its lineup.` }),
        tbUT, tbU, udet);
      box.append(uc);
      table(tbUT, {
        rows: J.ud.tournaments, sort: 'n', cols: [
          { k: 'contest', label: 'Tournament' }, { k: 'n', label: 'Teams', num: true }, { k: 'adv', label: 'To week 16', num: true },
          { k: 'k', label: 'Spots', num: true, fmt: (v, r) => `${v} of ${r.size}` }, { k: 'avg_pts', label: 'Avg pts', num: true, fmt: f1 },
          { k: 'close', label: 'Within 5 pts', num: true }],
      });
      table(tbU, {
        rows: J.ud.teams, sort: 'margin', maxH: 460, onRow: (r) => lineupBox(udet, r, 'Underdog'), cols: [
          { k: 'team', label: 'Team', fmt: (v) => teamCodeLink(v) }, { k: 'contest', label: 'Tournament' }, { k: 'pts', label: 'Wk 15 pts', num: true, fmt: (v) => (isNum(v) ? v.toFixed(2) : '–') },
          { k: 'rank', label: 'Place', num: true, fmt: (v, r) => placeTxt(v, r.size) }, { k: 'k', label: 'Spots', num: true },
          { k: 'margin', label: 'Margin', num: true, fmt: (v) => signCell(v, 2) },
          { k: 'adv', label: 'Week 16', fmt: (v) => advCell(v), sortVal: (r) => (r.adv ? 1 : 0) },
          { k: 'lineup', label: 'Top scorers', fmt: (v) => topScorers(v) }],
      });
    }

    // ------------------------------------------------ players, both sites
    const pc = el('div', { cls: 'card' }), tbP = el('div');
    pc.append(el('h3', { text: 'Your players in week 15' }),
      el('p', { cls: 'cap', text: 'Every player on your week 15 teams: how many of your teams had him on each site, his week 15 points (DraftKings full PPR; Underdog half PPR), and how many of those teams went on to week 16.' }),
      tbP);
    box.append(pc);
    table(tbP, {
      rows: J.players, sort: 'dk_n', maxH: 480, cols: [
        { k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' },
        { k: 'dk_n', label: 'DK teams', num: true }, { k: 'dk_pts', label: 'DK pts', num: true, fmt: f1 },
        { k: 'dk_adv', label: 'DK to wk 16', num: true }, { k: 'dk_place', label: 'DK avg place', num: true, fmt: f1 },
        { k: 'ud_n', label: 'UD teams', num: true }, { k: 'ud_pts', label: 'UD pts', num: true, fmt: f1 },
        { k: 'ud_adv', label: 'UD to wk 16', num: true }],
    });
  }).catch((e) => { box.replaceChildren(el('p', { cls: 'cap', text: 'No week 15 results yet (' + e.message + ').' })); });
}

function lineupBox(det, r, site) {
  det.replaceChildren();
  const head = site === 'DraftKings'
    ? `${r.team} · ${r.contest} · ${r.pts.toFixed(2)} pts · place ${placeTxt(r.place, r.size)} · ${r.adv ? 'went on to week 16' : 'out'}`
    : `${r.team || 'Team not in your book'} · ${r.contest} · ${r.pts.toFixed(2)} pts · place ${placeTxt(r.rank, r.size)} (${r.k} went on) · ${r.adv ? 'went on to week 16' : 'out'}`;
  det.append(el('h4', { text: head, style: 'margin:14px 0 6px' }));
  const rows = r.lineup.map(([name, pos, pts]) => ({ name, pos, pts, used: 'counted' }))
    .concat((r.bench || []).map(([name, pos, pts]) => ({ name, pos, pts, used: 'bench' })));
  table(det.appendChild(el('div')), {
    rows, sort: 'pts', cols: [{ k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' }, { k: 'pts', label: 'Pts', num: true, fmt: (v) => (isNum(v) ? v.toFixed(2) : '–') },
      { k: 'used', label: '' }],
    foot: site === 'DraftKings' ? 'The starting lineup that counted, then the best four on the bench.' : 'The lineup that counted.',
  });
}
