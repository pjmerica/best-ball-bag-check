"""Join the owner's bbmdb portfolio (real Underdog week-15 teams and pods) to the Underdog exports.

Reads data/external/bbmdb_portfolio.json (fetch_bbmdb.py) and the ud_* tables (ud.py).

Every team bbmdb lists in the current round advanced from round 1. Each one is
matched to an exported roster by its players, so exported teams get a real
`advanced` flag instead of the estimate. Opponents are reduced to anonymous
cards: no usernames leave this step.

Writes data/processed/ud_real_s{stage}.json for every stage bbmdb serves, and data/processed/ud_real.json only while
bbmdb serves week 15. Every reader of ud_real.json (analyze, season, dk_w15, week15, sweat for week 15) wants the
round-1 view: "listed in the current round" means "advanced from round 1" only in week 15. From week 16 on bbmdb
lists just the teams still alive, so ud_real.json stays the week-15 copy (ud_week15_final.json has the same final read).
"""
import json
import os
import sys
from collections import Counter

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import PROC, ROOT, norm_name  # noqa: E402
from fetch_bbmdb import parse_pod  # noqa: E402

SRC = os.path.join(ROOT, 'data', 'external', 'bbmdb_portfolio.json')
OUT = os.path.join(PROC, 'ud_real.json')
FIRST_STAGE = 15
MIN_OVERLAP = 0.85   # share of the bbmdb roster that must match an exported roster


def num(s, strip='%$'):
    if s is None:
        return None
    s = str(s).replace(',', '').strip()
    for ch in strip:
        s = s.replace(ch, '')
    mult = 1
    if s[-1:] in ('K', 'k', 'M', 'm'):
        mult = 1e3 if s[-1] in 'Kk' else 1e6
        s = s[:-1]
    try:
        return float(s) * mult
    except ValueError:
        return None


def status_code(r):
    c = r.get('status_class') or ''
    if 'completed' in c:
        return 'final'
    if 'no-game' in c:
        return 'nogame'
    return (r.get('status') or '').strip() or 'pending'


def main():
    if not os.path.exists(SRC):
        print('no bbmdb portfolio yet (run fetch_bbmdb.py); Underdog stays on estimates')
        return
    pf = json.load(open(SRC, encoding='utf-8'))
    for p in pf['pods']:
        p['cards'] = parse_pod(p['raw']) if 'raw' in p else p.get('cards', [])
    me = pf['username']
    ud_t = pd.read_parquet(os.path.join(PROC, 'ud_teams.parquet'))
    ud_p = pd.read_parquet(os.path.join(PROC, 'ud_picks.parquet'))
    pod_t = pd.read_parquet(os.path.join(PROC, 'ud_pod_teams.parquet'))
    pod_p = pd.read_parquet(os.path.join(PROC, 'ud_pod_picks.parquet'))
    pods_meta = pd.read_parquet(os.path.join(PROC, 'ud_pods.parquet'))

    # name -> position from every roster we have
    pos_of = dict(zip(ud_p.key, ud_p.pos))
    pos_of.update(dict(zip(pod_p.key, pod_p.pos)))
    color_votes = {}
    for pod in pf['pods']:
        for c in pod['cards']:
            for r in c['rows']:
                p = pos_of.get(norm_name(r['name']))
                if p and r.get('color'):
                    color_votes.setdefault(r['color'], Counter())[p] += 1
    color_pos = {k: v.most_common(1)[0][0] for k, v in color_votes.items()}

    # exported rosters: entry -> set of player keys, grouped by tournament
    roster = ud_p.groupby('entry').key.apply(set).to_dict()
    t_of = dict(zip(ud_t.entry, ud_t.tournament))
    by_t = {}
    for e, t in t_of.items():
        by_t.setdefault(t, []).append(e)
    # the full-board pods from the Milly Metrics book, mine only
    mine_pod = pod_t[pod_t.is_me]
    pod_roster = pod_p[pod_p.is_me].groupby('team_id').key.apply(set).to_dict()
    pod_contest = dict(zip(pods_meta.pod_id, pods_meta.contest))

    pod_by_entry = {p['entry_id']: p for p in pf['pods']}
    teams, pods, matched, matched_pod = [], [], {}, {}
    for t in pf['teams']:
        pod = pod_by_entry.get(t['entry_id'])
        row = dict(t=t['tournament'], d=t['drafted'], pts=t['pts'], adv=num(t['adv']), exp=num(t['exp_pts']),
                   ev=num(t['ev']), behind=num(t['behind']), now=bool(t['advancing_now']),
                   pod=None, rank=None, size=None, slots=None, entry=None, milly_pod=None)
        if pod and pod['cards']:
            cards = pod['cards']
            sel = [c for c in cards if c['selected']] or [c for c in cards if c['user'] == me]
            mine_keys = {norm_name(r['name']) for r in sel[0]['rows']} if sel else set()
            # match to an exported team in the same tournament
            best, bo = None, 0.0
            for e in by_t.get(t['tournament'], []):
                o = len(mine_keys & roster[e]) / max(len(mine_keys), 1)
                if o > bo:
                    best, bo = e, o
            if best is not None and bo >= MIN_OVERLAP and best not in matched:
                matched[best] = len(teams)
                row['entry'] = best
            for tid, keys in pod_roster.items():
                if pod_contest[tid.split('-')[0]] == t['tournament'] and len(mine_keys & keys) / max(len(mine_keys), 1) >= MIN_OVERLAP:
                    matched_pod[tid] = len(teams)
                    row['milly_pod'] = tid.split('-')[0]
            pts = [num(c['pts']) or 0 for c in cards]
            order = sorted(range(len(cards)), key=lambda i: -pts[i])
            out_cards, opp = [], 0
            for i in order:
                c = cards[i]
                is_me = c['user'] == me
                if not is_me:
                    opp += 1
                players = []
                for r in c['rows']:
                    k = norm_name(r['name'])
                    players.append([r['name'], pos_of.get(k) or color_pos.get(r.get('color'), ''), num(r['pts']),
                                    int(bool(r['used'])), int(bool(r['out'])), status_code(r)])
                out_cards.append(dict(me=is_me, sel=bool(c['selected']), label='You' if is_me else f'Opponent {opp}',
                                      pts=num(c['pts']), exp=num(c['exp_pts']), adv=num(c['adv']), p=players))
            advs = [c['adv'] or 0 for c in out_cards]
            row.update(pod=len(pods), size=len(cards), slots=int(round(sum(advs) / 100)) or 1,
                       rank=1 + [i for i, c in enumerate(out_cards) if c['sel']][0] if any(c['sel'] for c in out_cards) else None)
            pods.append(dict(t=t['tournament'], fetched=pod.get('fetched_at'), cards=out_cards))
        teams.append(row)

    # round 1, real: exported teams in tournaments bbmdb tracks for this user
    tracked = set(pf['contests'])
    ud_t['tracked'] = ud_t.tournament.isin(tracked)
    ud_t['advanced'] = ud_t.entry.isin(matched)
    r1 = ud_t[ud_t.tracked]
    by_tour = (r1.groupby(['slate', 'tournament'])
               .agg(n=('entry', 'size'), adv=('advanced', 'sum'), est=('p_adv_est', 'sum'), fee=('fee', 'first'),
                    pts=('total', 'mean')).reset_index().sort_values('n', ascending=False))
    bins = [0, .05, .15, .3, .5, .7, 1.0001]
    cal = (r1.assign(b=pd.cut(r1.p_adv_est, bins, include_lowest=True, right=False))
           .groupby('b', observed=True).agg(n=('entry', 'size'), est=('p_adv_est', 'mean'), real=('advanced', 'mean')).reset_index())

    # every full-board pod: does bbmdb agree with my own settlement? (None: no known cut)
    pod_check = []
    for _, x in mine_pod.iterrows():
        pod_check.append(dict(pod=x.pod_id, contest=pod_contest[x.pod_id], mine_adv=None if x.advanced != x.advanced else bool(x.advanced),
                              bbmdb_adv=x.team_id in matched_pod, tracked=pod_contest[x.pod_id] in tracked))

    unmatched = [t for t in teams if t['entry'] is None]
    res = dict(
        fetched_at=pf['fetched_at'], stage=pf.get('stage'), summary=pf['summary'], contests=pf['contests'],
        teams=teams, pods=pods, exposures=pf.get('exposures', {}),
        by_tournament_bbmdb=pf.get('by_tournament', []),
        r1=dict(n=int(len(r1)), adv=int(r1.advanced.sum()), est=float(r1.p_adv_est.sum()),
                n_untracked=int((~ud_t.tracked).sum()), n_alive_not_in_export=len(unmatched),
                by_tournament=by_tour.to_dict('records'),
                calib=[dict(b=str(x.b), n=int(x.n), est=float(x.est), real=float(x.real)) for x in cal.itertuples()],
                adv_entries=sorted(matched)),
        pod_check=pod_check, color_pos=color_pos,
    )
    stage = int(pf.get('stage') or FIRST_STAGE)
    json.dump(res, open(os.path.join(PROC, f'ud_real_s{stage}.json'), 'w', encoding='utf-8'), default=float)
    if stage == FIRST_STAGE:
        json.dump(res, open(OUT, 'w', encoding='utf-8'), default=float)
    else:
        print(f'bbmdb serves week {stage}: wrote ud_real_s{stage}.json; ud_real.json keeps the week-{FIRST_STAGE} view')
        print(f'{len(teams)} alive teams in week {stage}, {len(pods)} pods')
        return
    print(f'{len(teams)} alive teams, {len(pods)} pods; matched to exports {len(matched)}, '
          f'not in export {len(unmatched)}')
    print(f'round 1 (exported, tracked): {res["r1"]["adv"]} of {res["r1"]["n"]} advanced; estimate was {res["r1"]["est"]:.1f}')
    print('pod check:', [(p['pod'], p['contest'], p['mine_adv'], p['bbmdb_adv']) for p in pod_check])
    print('colors:', color_pos)


if __name__ == '__main__':
    main()
