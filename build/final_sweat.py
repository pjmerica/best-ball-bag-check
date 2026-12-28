"""The last game's sweat (owner 2026-12-28: "lets do a section for the MNF final sweat").

Once every game still to play kicks off in the week's last slot (Monday night, once Sunday night is final),
build/live.py adds J['final_sweat'] to week{N}.json, and docs/w16.js draws it at the top of the week's tab:

  games      the games still to play
  n_sim      runs in the count-only simulation behind money, ud_counts and players (sweat.py's, with more runs)
  money      what the week can still pay you, in dollars (an Underdog team: its seat if it goes through; a DraftKings
             lineup: its seat if it wins its group, else the loser's cash): mean, ud, dk, p10, p50, p90, best, and
             at_least [[amount, share of runs], ...]
  ud_counts  Underdog teams through: [[n, share of runs], ...]
  teams      each team still in doubt whose result hangs on these games, the biggest stake first:
             site, code, name, p, seat, lose, k (spots), size, you (points now), mine (your players still to play),
             safe (rivals who can't realistically pass you), out_of_reach (rivals already beyond you), implied (rivals
             you pass whenever a stricter line on the same players of yours holds: not listed),
             rivals: [{label, now, proj_margin, theirs, shared, kind, need, thr, floors}], the closest first. need says
             what has to happen for you to finish ahead of that rival, from best-ball arithmetic on the points now, the
             other players still to play at their projections: a player still to play adds to a lineup only what he
             scores over the player he would replace (his floor there, shown "(over 1.4)"); with several, their points
             over their floors add up; a player on both lineups cancels once he clears both floors (shared). kind:
             'you' (yours must reach thr), 'them' (theirs must stay under thr), 'both' (yours must outscore theirs by
             thr). Points: DraftKings' or Underdog's, by site.
  players    each player still to play on your teams or your rivals': name, pos, team, now_ud, now_dk, and
             bands [[ud_lo, ud_hi, dk_lo, dk_hi, share, ev, ud_teams, dk_wins]] (the runs cut at the 10/25/50/75/90th
             percentiles of his final points), best (index of the best band), swing (best band's ev minus the worst's)
"""
import numpy as np

from common import POS_CODE, best_ball, norm_name

FS_N = 60000                # runs: a DraftKings group win at 5% is then ~3,000 runs, ~300 in a 10% band
AMOUNTS = (500, 1000, 2000, 3000, 5000)
CUTS = (.1, .25, .5, .75, .9)
BIG = 400.0                 # a score no player reaches: his floor on a card is F(0) + BIG - F(BIG)
HI_SD = 2.5                 # a player's plausible best: his projection + this many spreads (for who is still in play)


def applies(J):
    """True while every game left kicks off in the week's last slot, and an earlier game has been played"""
    G = (J.get('live') or {}).get('games') or []
    left = [x for x in G if x['state'] != 'final']
    if not left or len(left) == len(G):
        return False
    last = max(x.get('kickoff') or '' for x in G)
    return all((x.get('kickoff') or '') == last for x in left)


def _r1(v):
    return None if v is None else round(float(v), 1)


class Card:
    """a lineup's players: [(key, name, pos, points now)]; points now of a player still to play: his points so far"""
    def __init__(self, label, rows, fmt, PL, site):
        self.label, self.fmt = label, fmt
        self.keys = [k for k, _, _, _ in rows]
        self.names = {k: n for k, n, _, _ in rows}
        self.pos = np.array([POS_CODE.get(p, -1) for _, _, p, _ in rows])
        self.now = np.array([v or 0.0 for _, _, _, v in rows], dtype=float)
        self.pend = [k for k in dict.fromkeys(self.keys) if k in PL]
        self.site = site

    def total(self, over=None):
        v = self.now.copy()
        for i, k in enumerate(self.keys):
            if over and k in over:
                v[i] = over[k]
        return float(best_ball(v, self.pos, self.fmt))

    def floor(self, k, base):
        """the points k must beat to add any (others as in base)"""
        a = self.total(dict(base, **{k: 0.0}))
        b = self.total(dict(base, **{k: BIG}))
        return a + BIG - b


def versus(me, rv, PL, site):
    """what has to happen for `me` to finish ahead of `rv` (see the module doc); None if it can't realistically go
    either way, with the reason ('safe' or 'out')"""
    m, s, nw = f'm_{site}', f's_{site}', f'now_{site}'
    proj = {k: float(PL[k][m]) for k in set(me.pend) | set(rv.pend)}
    lo = {k: float(PL[k][nw] or 0.0) for k in proj}
    hi = {k: float(PL[k][m] + HI_SD * (PL[k][s] or 0.0)) for k in proj}
    shared = [k for k in me.pend if k in rv.pend]
    U = [k for k in me.pend if k not in shared]
    V = [k for k in rv.pend if k not in shared]
    mmax = me.total(dict(proj, **{k: hi[k] for k in U})) - rv.total(dict(proj, **{k: lo[k] for k in V}))
    mmin = me.total(dict(proj, **{k: lo[k] for k in U})) - rv.total(dict(proj, **{k: hi[k] for k in V}))
    if mmin > 0:
        return None, 'safe'
    if mmax < 0:
        return None, 'out'
    # the margin with your and their own players at 0 (shared ones at their projection: they count for both)
    M0 = me.total(dict(proj, **{k: 0.0 for k in U})) - rv.total(dict(proj, **{k: 0.0 for k in V}))
    fu = {k: me.floor(k, proj) for k in U}
    fv = {k: rv.floor(k, proj) for k in V}
    sh = [dict(name=me.names[k], floor=_r1(max(me.floor(k, proj), rv.floor(k, proj)))) for k in shared]
    def nm(ks, c, fl):
        return ' + '.join(c.names[k] + (f' (over {fl[k]:.1f})' if fl[k] > 0.05 else '') for k in ks)
    if len(U) == 1 and not V:                       # one of yours to play: his own line
        kind, thr = 'you', fu[U[0]] - M0
        need = f'{me.names[U[0]]} over {thr:.1f}' if thr > lo[U[0]] else None
    elif len(V) == 1 and not U:                     # one of theirs: his own line
        kind, thr = 'them', fv[V[0]] + M0
        need = f'{rv.names[V[0]]} under {thr:.1f}'
    elif not V:                                     # several of yours: their points over each one's floor, together
        kind, thr = 'you', -M0
        need = f'{nm(U, me, fu)}: {thr:.1f} between them' if thr > 0 else None
    elif not U:
        kind, thr = 'them', M0
        need = f'{nm(V, rv, fv)}: under {thr:.1f} between them'
    else:
        kind, thr = 'both', -M0
        need = (f'{nm(U, me, fu)} must outscore {nm(V, rv, fv)} by {thr:.1f}' if thr >= 0 else
                f'{nm(U, me, fu)} can trail {nm(V, rv, fv)} by up to {-thr:.1f}')
    if need is None:
        return None, 'safe'
    return dict(label=rv.label, now=_r1(rv.total()), proj_margin=_r1(me.total(proj) - rv.total(proj)), mine=[me.names[k] for k in U],
                theirs=[rv.names[k] for k in rv.pend], shared=sh, kind=kind, need=need, thr=_r1(thr),
                floors={**{me.names[k]: _r1(v) for k, v in fu.items()}, **{rv.names[k]: _r1(v) for k, v in fv.items()}}), None


def team_needs(J, S):
    PL = {norm_name(p['name']): p for p in J.get('players') or [] if p.get('state') != 'final'}
    fmts = {p['pod']: p.get('fmt', 'ud') for p in S.get('ud_pods') or []}
    out = []
    U = J.get('ud') or {}
    for t in U.get('teams') or []:
        p = t.get('p_sim')
        if p is None or not (0.0005 < p < 0.9995) or t.get('pod') is None:
            continue
        cards = U['pods'][t['pod']]['cards']
        me_i = next((j for j, c in enumerate(cards) if c.get('sel')), next((j for j, c in enumerate(cards) if c.get('me')), None))
        if me_i is None:
            continue

        def ud_rows(c):
            rows = []
            for x in c['p']:      # [name, pos, pts, used, out, status, proj]
                k = norm_name(x[0])
                if x[4] or (x[5] == 'nogame' and k not in PL):
                    v = 0.0
                elif k in PL and x[5] in ('pending', 'live'):
                    v = PL[k]['now_ud']
                else:
                    v = x[2]
                rows.append((k, x[0], x[1], v))
            return rows
        fmt = fmts.get(t['pod'], 'ud')
        mine = Card('You', ud_rows(cards[me_i]), fmt, PL, 'ud')
        mine.pend = [k for k in mine.pend if any(norm_name(x[0]) == k and x[5] in ('pending', 'live') and not x[4] for x in cards[me_i]['p'])]
        rivals = []
        for j, c in enumerate(cards):
            if j == me_i:
                continue
            rv = Card(c.get('label') or f'Opponent {j}', ud_rows(c), fmt, PL, 'ud')
            rv.pend = [k for k in rv.pend if any(norm_name(x[0]) == k and x[5] in ('pending', 'live') and not x[4] for x in c['p'])]
            rivals.append(rv)
        out.append(_team('ud', t['code'], t.get('t'), p, t.get('seat'), 0.0, t.get('slots') or 1, len(cards), mine, rivals, PL))
    K = J.get('dk') or {}
    for t in K.get('teams') or []:
        p = t.get('p_win')
        if p is None or not (0.0005 < p < 0.9995) or not t.get('group'):
            continue
        rows = [(norm_name(e[0]), e[0], e[1], PL[norm_name(e[0])]['now_dk'] if norm_name(e[0]) in PL and e[4] is not None else e[3])
                for e in t['roster']]
        mine = Card('You', rows, 'dk', PL, 'dk')
        mine.pend = [k for k in mine.pend if any(norm_name(e[0]) == k and e[4] is not None for e in t['roster'])]
        rivals = []
        for c in t['group']:
            if c.get('me'):
                continue
            rows = [(norm_name(e[0]), e[0], e[1], PL[norm_name(e[0])]['now_dk'] if norm_name(e[0]) in PL and e[3] is not None else e[2])
                    for e in c['p']]
            rv = Card(c.get('label'), rows, 'dk', PL, 'dk')
            rv.pend = [k for k in rv.pend if any(norm_name(e[0]) == k and e[3] is not None for e in c['p'])]
            rivals.append(rv)
        out.append(_team('dk', t['code'], t.get('contest'), p, t.get('seat'), t.get('lose') or 0.0, t.get('k') or 1,
                         len(t['group']), mine, rivals, PL))
    out = [x for x in out if x and x['rivals']]
    out.sort(key=lambda x: -((x['seat'] or 0) - (x['lose'] or 0)) * (x['p'] * (1 - x['p'])) ** 0.5)
    return out


def _team(site, code, name, p, seat, lose, k, size, mine, rivals, PL):
    rows, safe, gone = [], 0, 0
    for rv in rivals:
        r, why = versus(mine, rv, PL, site)
        if r:
            rows.append(r)
        elif why == 'safe':
            safe += 1
        else:
            gone += 1
    # a rival beaten by your players alone is implied by a stricter line on the same players (Gibbs over 31.4 covers
    # Gibbs over 16.7): keep the strictest
    top = {}
    for r in rows:
        if r['kind'] == 'you':
            key = tuple(r['mine'])
            if key not in top or r['thr'] > top[key]['thr']:
                top[key] = r
    implied = [r for r in rows if r['kind'] == 'you' and top[tuple(r['mine'])] is not r]
    rows = [r for r in rows if not any(r is x for x in implied)]
    rows.sort(key=lambda r: r['proj_margin'])
    return dict(site=site, code=code, name=name, p=round(float(p), 4), seat=_r1(seat), lose=_r1(lose), k=k, size=size,
                you=_r1(mine.total()), mine=[mine.names[x] for x in mine.pend], safe=safe, out_of_reach=gone,
                implied=len(implied), rivals=rows)


def money(J, keep, n):
    """dollars and counts per run, from sweat.KEEP of the count-only run"""
    ud = {t['pod']: t for t in (J.get('ud') or {}).get('teams') or []}
    dk = {t['code']: t for t in (J.get('dk') or {}).get('teams') or []}
    udv, dkv, cnt, wins = np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n)
    for pod, a in (keep.get('ud') or {}).items():
        if pod in ud:
            udv += a * (ud[pod].get('seat') or 0.0)
            cnt += a
    for code, w in (keep.get('dk') or {}).items():
        if code in dk:
            w = np.asarray(w, dtype=float)
            dkv += w * (dk[code].get('seat') or 0.0) + (1 - w) * (dk[code].get('lose') or 0.0)
            wins += w
    return udv + dkv, udv, dkv, cnt, wins


def players(J, keep, ev, cnt, wins):
    names = keep.get('players') or []
    Du, Dd = keep.get('D_ud'), keep.get('D_dk')
    PL = {p['name']: p for p in J.get('players') or [] if p.get('state') != 'final'}
    rows = []
    for i, nm in enumerate(names):
        if nm not in PL or Du is None or Dd is None:
            continue
        x, y = Du[:, i].astype(float), Dd[:, i].astype(float)
        if x.std() < 0.3:
            continue
        q = np.quantile(x, CUTS)
        b = np.searchsorted(q, x, side='left')          # band 0: <= the 10th percentile, ..., band 5: above the 90th
        bands = []
        for j in range(len(CUTS) + 1):
            m = b == j
            if m.sum() < 0.02 * len(x):
                continue
            bands.append([_r1(x[m].min()), _r1(x[m].max()), _r1(y[m].min()), _r1(y[m].max()), round(float(m.mean()), 3),
                          round(float(ev[m].mean()), 1), round(float(cnt[m].mean()), 3), round(float(wins[m].mean()), 4)])
        if len(bands) < 2:
            continue
        evs = [r[5] for r in bands]
        p = PL[nm]
        rows.append(dict(name=nm, pos=p.get('pos'), team=p.get('team'), now_ud=p.get('now_ud'), now_dk=p.get('now_dk'),
                         left=p.get('left'), bands=bands, best=int(np.argmax(evs)), swing=round(max(evs) - min(evs), 1)))
    rows.sort(key=lambda r: -r['swing'])
    return rows


def build(J, S, keep, n):
    ev, udv, dkv, cnt, wins = money(J, keep, n)
    G = (J.get('live') or {}).get('games') or []
    return dict(
        games=[x['game'] for x in G if x['state'] != 'final'], n_sim=n,
        money=dict(mean=round(float(ev.mean()), 1), ud=round(float(udv.mean()), 1), dk=round(float(dkv.mean()), 1),
                   p10=round(float(np.quantile(ev, .1)), 1), p50=round(float(np.quantile(ev, .5)), 1),
                   p90=round(float(np.quantile(ev, .9)), 1), best=round(float(ev.max()), 1),
                   at_least=[[a, round(float((ev >= a).mean()), 4)] for a in AMOUNTS]),
        ud_counts=[[int(c), round(float((np.rint(cnt) == c).mean()), 4)] for c in np.unique(np.rint(cnt))],
        teams=team_needs(J, S),
        players=players(J, keep, ev, cnt, wins))
