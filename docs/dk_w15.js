/* DraftKings week 15 (round 2) groups on the Week 15 tab. Loaded after app.js; reads D.dk_w15
   (build/dk_w15.py, published by analyze.py). Real groups when a Milly Metrics "Sync DraftKings"
   carried them; otherwise a note on how to get them. Opponents are anonymous. */
'use strict';

(function () {
  const base = TABS.w15;
  TABS.w15 = () => { base(); drawDkW15(); };
})();

let DKW15 = { box: null, pod: null };
function dkW15Box() {
  if (!DKW15.box) DKW15.box = $('w15-dk');
  if (!DKW15.box) {                 // no container in index.html: add one at the end of the tab
    DKW15.box = el('div', { id: 'w15-dk', cls: 'card' });
    $('tab-w15').append(DKW15.box);
  }
  return DKW15.box;
}

function drawDkW15() {
  const R = D.dk_w15;
  const box = dkW15Box();
  box.replaceChildren();
  if (!R || !R.available) {
    const s = R && R.last_dk_sync;
    box.append(el('h3', { text: 'Real DraftKings week 15 groups: not synced yet' }),
      el('p', { cls: 'cap', text: (R && R.reason) || 'No DraftKings round-2 group has been read from your Milly Metrics book.' }),
      el('p', { cls: 'cap', text: (R && R.how_to_get) || 'Press "Sync DraftKings" in the Milly Metrics extension on draftkings.com/mycontests while week 15 is live, then rebuild.' }));
    if (s && s.saved) box.append(el('p', { cls: 'cap', text: `Newest book: saved ${s.saved.slice(0, 10)}, DraftKings contests from week ${s.newest_contest_week ?? '?'}.` }));
    return;
  }
  const n = R.n_teams, miss = R.missing;
  $('w15-warn').replaceChildren(el('b', { text: 'Real DraftKings week 15 groups are below. ' }),
    `${n} of your ${R.n_advanced_r1} advancers came in your Milly Metrics sync (book saved ${String(R.last_dk_sync.saved || '').slice(0, 10)})` +
    (miss ? `; ${miss} did not, and for those the charts and the last table still compare each advancer with the advancers from your own pods.` : '.'));
  box.append(el('h3', { text: 'Your DraftKings week 15 groups (real)' }));
  box.append(el('p', { cls: 'cap', text:
    `Groups and rosters as DraftKings listed them at your last sync; points are DraftKings scoring of the nflverse week 15 stats` +
    (R.to_play && R.to_play.length ? `, with ${R.to_play.join(' and ')} still to play (those players count 0 so far and are simulated for "Exp" and "Win %")` : '') +
    `. How many advance from a group is not in the data: ${R.slots} is assumed. "Behind" = points behind the leader (negative = lead over second). Click a row for the group.` }));
  const tiles = [
    ['Groups found', String(n), `of ${R.n_advanced_r1} advancers`],
    ['Leading now', String(R.now_wins), `${pct(100 * R.now_wins / Math.max(n, 1), 0)} of groups found`],
    ['Expected group wins', f1(R.exp_wins), R.to_play && R.to_play.length ? 'with the late game simulated' : 'week complete'],
  ];
  box.append(el('div', { cls: 'tiles' }, tiles.map(([l, v, d]) => el('div', { cls: 'tile' }, [el('div', { cls: 'label', text: l }), el('div', { cls: 'value', text: v }), el('div', { cls: 'delta', text: d })]))));
  const tb = el('div');
  DKW15.pod = el('div', { id: 'dkw15-pod' });
  box.append(tb, DKW15.pod);
  const rows = R.teams.map((t, i) => Object.assign({ i, place: `${t.rank} of ${t.size}`,
    r1: t.r1_rank ? `${t.r1_rank}${t.r1_rank === 1 ? 'st' : t.r1_rank === 2 ? 'nd' : 'th'} by ${f1(Math.abs(t.r1_margin))}` : '–' }, t));
  table(tb, {
    rows, sort: 'adv', maxH: 460, onRow: (r) => openDkW15(R, r.i),
    cols: [{ k: 't', label: 'Contest' }, { k: 'd', label: 'Drafted' }, { k: 'pts', label: 'Wk 15 pts', num: true, fmt: f1 },
      { k: 'place', label: 'Place', sortVal: (r) => r.rank },
      { k: 'now', label: 'Now', fmt: (v) => el('span', { cls: v ? 'adv-yes' : 'adv-no', text: v ? '✓ leads' : '✗ behind' }), sortVal: (r) => +r.now },
      { k: 'pending', label: 'Still to play', num: true }, { k: 'exp', label: 'Exp pts', num: true, fmt: f1 },
      { k: 'adv', label: 'Win %', num: true, fmt: (v) => pct(v, 0) }, { k: 'behind', label: 'Behind', num: true, fmt: (v) => sgn(v, 1) },
      { k: 'r1', label: 'Round 1', sortVal: (r) => r.r1_margin }],
  });
}

function openDkW15(R, i) {
  const t = R.teams[i];
  const box = DKW15.pod || dkW15Box();
  box.replaceChildren();
  const pod = R.pods[t.pod];
  if (!pod) { box.append(el('p', { cls: 'cap', text: 'No group data for this team.' })); return; }
  box.append(el('h3', { text: `${t.t} · drafted ${t.d || '?'} · week 15 group (${t.size} teams, ${t.slots} advancing assumed)`, style: 'margin-top:14px' }));
  const grid = el('div', { cls: 'pod-grid' });
  pod.cards.forEach((c, k) => {
    const card = el('div', { cls: 'pod-card' + (c.sel ? ' me' : c.me ? ' mine' : '') + (k < t.slots ? ' adv' : '') });
    card.append(el('div', { cls: 'pod-head' }, [
      el('b', { text: `${k + 1}. ${c.sel ? 'You' : c.me ? 'You (another team)' : c.label}` }),
      el('span', { text: c.no_lineup ? 'no lineup' : `${f1(c.pts)} pts · exp ${f1(c.exp)} · ${pct(c.adv, 0)}` }),
    ]));
    const ul = el('ul', { cls: 'pod-roster' });
    for (const [name, pos, pts, used, out, st] of c.p) {
      const li = el('li', { cls: (used ? 'used' : '') + (out ? ' out' : '') + (st === 'pending' ? ' pending' : '') });
      li.append(el('span', { text: `${name}${pos ? ' ' + pos : ''}` }),
        el('span', { cls: 'num', text: st === 'nogame' ? '–' : f1(pts), title: st === 'final' ? 'final' : st === 'nogame' ? 'no game' : out ? 'ruled out' : 'still to play' }));
      ul.append(li);
    }
    card.append(ul);
    grid.append(card);
  });
  box.append(grid, el('p', { cls: 'cap', text: 'Bold = counted in the best-ball lineup now. Underlined = game still to play. Dimmed = ruled out or no game. Cards are in order of points now; the shaded card leads.' }));
}
