"""Load the DraftKings pods from the bbc-extension export.

Writes data/processed/dk_pods.parquet and dk_rosters.parquet. Opponents are kept
only as anonymous team ids (no DraftKings usernames leave data/raw).
"""
import glob
import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from common import RAW, PROC, norm_name  # noqa: E402
from dk_w15 import round1_source  # noqa: E402


def newest_dk_export():
    best = None
    for p in glob.glob(os.path.join(RAW, 'milly_portfolio*.json')):
        d = json.load(open(p, encoding='utf-8'))
        if d.get('dk_boards'):
            if best is None or d['exported_at'] > best[1]['exported_at']:
                best = (p, d)
    return best


def main():
    # the newest book whose lineups still point at round-1 contests (a week-15 sync re-points them)
    path, d = round1_source() or newest_dk_export()
    print('DK export:', os.path.basename(path), d['exported_at'])
    pmap = d['dk_player_map']
    # real position per player name (slot ids carry FLEX / BN)
    name_pos = {}
    for v in pmap.values():
        if v['p'] in ('QB', 'RB', 'WR', 'TE'):
            name_pos[v['n']] = v['p']
    lineups = {str(l['ContestKey']): l for l in d['dk_lineups']}
    for l in d['dk_lineups']:
        for pl in l['Players']:
            if pl['pn'] in ('QB', 'RB', 'WR', 'TE'):
                name_pos.setdefault(f"{pl['fn']} {pl['ln']}", pl['pn'])

    pods, rows = [], []
    for i, (ck, b) in enumerate(sorted(d['dk_boards'].items())):
        lu = lineups[ck]
        pod_id = f'P{i + 1:03d}'
        users = b['users']
        # stable anonymous ids: order of first appearance on the board (= draft room order)
        order = []
        for p in b['picks']:
            if p[0] not in order:
                order.append(p[0])
        for u in users:
            if u['userKey'] not in order:
                order.append(u['userKey'])
        uinfo = {u['userKey']: u for u in users}
        pods.append(dict(pod_id=pod_id, contest_key=ck, weekly_contest=lu['ContestName'],
                         draft_group=lu['ContestDraftGroupId'], draft_date=lu['DraftDate'][:19],
                         n_teams=len(users), n_no_lineup=len(b['noLineup'])))
        for slot_i, uk in enumerate(order):
            u = uinfo.get(uk, {})
            team_id = f'{pod_id}-{slot_i + 1:02d}'
            picks = [p for p in b['picks'] if p[0] == uk]
            for j, p in enumerate(picks):
                v = pmap.get(str(p[1]), {})
                nm = v.get('n')
                rows.append(dict(pod_id=pod_id, team_id=team_id, is_me=bool(u.get('isMe')),
                                 board_points=u.get('points'), board_rank=u.get('rank'),
                                 slot_order=j, player=nm, pos=name_pos.get(nm, v.get('p')),
                                 key=norm_name(nm)))
            if not picks:  # entry that never drafted (auto-drafted later or empty)
                rows.append(dict(pod_id=pod_id, team_id=team_id, is_me=bool(u.get('isMe')),
                                 board_points=u.get('points'), board_rank=u.get('rank'),
                                 slot_order=-1, player=None, pos=None, key=''))
    pods = pd.DataFrame(pods)
    ros = pd.DataFrame(rows)
    os.makedirs(PROC, exist_ok=True)
    pods.to_parquet(os.path.join(PROC, 'dk_pods.parquet'), index=False)
    ros.to_parquet(os.path.join(PROC, 'dk_rosters.parquet'), index=False)
    print(len(pods), 'pods;', ros.team_id.nunique(), 'teams;', len(ros), 'roster rows')
    print('teams per pod', ros.groupby('pod_id').team_id.nunique().value_counts().to_dict())
    print('players per team', ros[ros.slot_order >= 0].groupby('team_id').size().value_counts().to_dict())
    print('positions', ros.pos.value_counts(dropna=False).to_dict())


if __name__ == '__main__':
    main()
