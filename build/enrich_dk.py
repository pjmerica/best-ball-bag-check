"""Add ADP at draft time, NFL team and position to every DK roster row, and the
original contest / entry fee / draft seat / pick numbers to the user's teams.

Reads data/processed/dk_rosters.parquet + dk_pods.parquet, the dated DK ADP
snapshots in data/raw/dk_adp/, and the DK roster export(s) in data/raw/.
Writes data/processed/dk_rosters_enriched.parquet and dk_pods_enriched_base.parquet (dk_history.py adds the entry
history's labels and fees and writes dk_pods_enriched.parquet, which the later steps read).
"""
import glob
import os
import re
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from common import PROC, RAW, SKILL, load_weekly_2026, norm_name  # noqa: E402

TEAM_FIX = {'LAR': 'LA', 'JAC': 'JAX', 'WSH': 'WAS', 'LVR': 'LV'}
UNDRAFTED_ADP = 250.0


def load_snapshots():
    snaps = []
    for p in sorted(glob.glob(os.path.join(RAW, 'dk_adp', 'dk_adp_*.csv'))):
        stamp = re.search(r'dk_adp_(\d{4}-\d{2}-\d{2}T\d{4})', p).group(1)
        ts = pd.Timestamp(stamp[:10] + ' ' + stamp[11:13] + ':' + stamp[13:15])
        if ts.year < 2026:
            continue
        s = pd.read_csv(p, usecols=['ID', 'Name', 'Position', 'ADP', 'Team'])
        s['key'] = s.Name.map(norm_name)
        s['Team'] = s.Team.replace(TEAM_FIX)
        snaps.append((ts, s.drop_duplicates('key').set_index('key')))
    return snaps


def main():
    ros = pd.read_parquet(os.path.join(PROC, 'dk_rosters.parquet'))
    pods = pd.read_parquet(os.path.join(PROC, 'dk_pods.parquet'))
    pods['draft_ts'] = pd.to_datetime(pods.draft_date)
    snaps = load_snapshots()
    print(len(snaps), 'ADP snapshots', snaps[0][0], '->', snaps[-1][0])
    stamps = np.array([s[0] for s in snaps], dtype='datetime64[ns]')

    # snapshot index per pod: latest snapshot at or before the draft
    idx = np.searchsorted(stamps, pods.draft_ts.values.astype('datetime64[ns]'), side='right') - 1
    pods['snap_i'] = np.clip(idx, 0, len(snaps) - 1)
    pods['adp_snapshot'] = [str(snaps[i][0].date()) for i in pods.snap_i]

    w = load_weekly_2026()
    nfl_pos = w[w.position.isin(SKILL)].groupby('key').position.agg(lambda s: s.mode().iat[0])
    nfl_team = w.sort_values('week').groupby('key').team.first()
    # any snapshot's view of each player (fallback for players missing from the pod's snapshot)
    allsnap = pd.concat([s.assign(ts=t) for t, s in snaps]).reset_index()
    latest_adp = allsnap.sort_values('ts').groupby('key').ADP.last()
    snap_pos = allsnap.groupby('key').Position.agg(lambda s: s.mode().iat[0])
    snap_team = allsnap.sort_values('ts').groupby('key').Team.last()

    ros = ros.merge(pods[['pod_id', 'snap_i', 'draft_ts']], on='pod_id', how='left')
    adp = np.full(len(ros), np.nan)
    team = np.empty(len(ros), dtype=object)
    for si, grp in ros.groupby('snap_i'):
        s = snaps[si][1]
        adp[grp.index] = grp.key.map(s.ADP).values
        team[grp.index] = grp.key.map(s.Team).values
    ros['adp'] = adp
    ros['adp_source'] = np.where(np.isnan(adp), 'fallback', 'snapshot')
    # missing from that day's board -> later board's ADP, else undrafted
    ros['adp'] = ros.adp.fillna(ros.key.map(latest_adp)).fillna(UNDRAFTED_ADP)
    ros['adp'] = ros.adp.clip(upper=UNDRAFTED_ADP)
    ros['team'] = pd.Series(team).fillna(ros.key.map(snap_team)).fillna(ros.key.map(nfl_team)).values
    ros['pos'] = np.where(ros.pos.isin(SKILL), ros.pos,
                          ros.key.map(snap_pos).fillna(ros.key.map(nfl_pos)))
    ros.loc[ros.slot_order < 0, ['pos', 'team']] = None

    # draft-order proxy for every team: picks ranked by ADP within the team
    ros['adp_rank_in_team'] = ros[ros.slot_order >= 0].groupby('team_id').adp.rank(method='first')

    # ------------------------------------------------ the user's own picks
    my = ros[ros.is_me & (ros.slot_order >= 0)]
    my_sets = my.groupby('team_id').key.apply(frozenset)
    exports = sorted(glob.glob(os.path.join(RAW, 'dk_bb_my_rosters_*.csv')))
    r = pd.concat([pd.read_csv(p, encoding='utf-8-sig') for p in exports]).drop_duplicates(['LineupKey', 'OverallPick'])
    r['key'] = r.Player.map(norm_name)
    csv_sets = r.groupby('LineupKey').key.apply(frozenset)
    by_set = {}
    for lk, s in csv_sets.items():
        by_set.setdefault(s, []).append(lk)
    team_to_lk = {}
    for tid, s in my_sets.items():
        cands = by_set.get(s, [])
        if len(cands) == 1:
            team_to_lk[tid] = cands[0]
    print('matched my teams to roster export:', len(team_to_lk), 'of', len(my_sets))
    lk_info = r.groupby('LineupKey').agg(contest=('ContestName', 'first'), entry_fee=('EntryFee', 'first'),
                                        draft_seat=('DraftSeat', 'first'), first_pick_at=('PickedAt', 'min'))
    pick_of = r.set_index(['LineupKey', 'key']).OverallPick.to_dict()
    ros['pick'] = [pick_of.get((team_to_lk.get(t), k), np.nan) if m else np.nan
                   for t, k, m in zip(ros.team_id, ros.key, ros.is_me)]
    ros['round'] = np.ceil(ros.pick / 12)

    # pod-level info for my team
    me_team = ros[ros.is_me].groupby('pod_id').team_id.first()
    pods['my_team'] = pods.pod_id.map(me_team)
    pods['lineup_key'] = pods.my_team.map(team_to_lk)
    info = lk_info.reindex(pods.lineup_key)
    pods['contest'] = info.contest.values
    pods['entry_fee'] = info.entry_fee.values
    pods['draft_seat'] = info.draft_seat.values

    # Unmatched (drafted after the roster export): contest from the weekly name
    def clean(n):
        n = re.sub(r'\s*Week \d+', '', n)
        return n
    # learn weekly-name -> contest mapping from matched teams (only if unambiguous)
    m = pods.dropna(subset=['contest'])
    amb = m.groupby('weekly_contest').contest.nunique()
    uniq = m.groupby('weekly_contest').contest.first()[amb == 1]
    fee_by_contest = m.groupby('contest').entry_fee.first()
    for i in pods.index[pods.contest.isna()]:
        wk = pods.at[i, 'weekly_contest']
        if wk in uniq.index:
            pods.at[i, 'contest'] = uniq[wk]
        else:
            base = clean(wk)
            cands = [c for c in fee_by_contest.index if base.replace(' (Tournament)', '').replace('NFL Best Ball ', '') in c]
            pods.at[i, 'contest'] = cands[0] if len(cands) == 1 else base + ' [contest not in roster export]'
        if pods.at[i, 'contest'] in fee_by_contest.index:
            pods.at[i, 'entry_fee'] = fee_by_contest[pods.at[i, 'contest']]
    pods['contest_short'] = (pods.contest.str.replace('NFL Best Ball ', '', regex=False)
                             .str.replace(r'\s*\((Early Bird )?Tournament\)', '', regex=True)
                             .str.replace(r'\s*\[[^\]]*\]', '', regex=True).str.strip())
    pods['early_bird'] = pods.weekly_contest.str.contains('Early Bird') | pods.contest.str.contains('Early Bird', na=False)
    print(pods.contest_short.value_counts().head(25).to_string())
    print('fees known for', pods.entry_fee.notna().sum(), 'pods; total $', pods.entry_fee.sum())

    ros.drop(columns=['snap_i']).to_parquet(os.path.join(PROC, 'dk_rosters_enriched.parquet'), index=False)
    pods.drop(columns=['snap_i']).to_parquet(os.path.join(PROC, 'dk_pods_enriched_base.parquet'), index=False)
    print('ADP from snapshot', (ros.adp_source == 'snapshot').mean().round(3),
          '| undrafted-capped', (ros.adp >= UNDRAFTED_ADP).mean().round(3))
    print('positions', ros.pos.value_counts(dropna=False).to_dict())


if __name__ == '__main__':
    main()
