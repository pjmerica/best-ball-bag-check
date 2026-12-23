"""Keep each season's real Underdog results after their sources move on.

bbmdb shows only the current season (none of its pages has a season picker), and the Milly Metrics book holds only
the season being synced. Once a new season starts, both lose this one, and Underdog itself publishes results only
for Best Ball Mania. So this step saves what is known now, per team, in a private file that later builds can read
the way ud_seasons.py reads the 2025 tracker marks.

Writes data/external/ud_results/{season}.csv (private: draft and entry ids; data/ is gitignored), one row per
Underdog team: season, platform, draft, entry, tournament, drafted, adv_w15, adv_w16, adv_w17 (1 = reached that
week, 0 = did not, blank = not known yet), w15, w16 (the team's points in that round), source, updated.

Sources:
- Round 1 comes from the Milly Metrics pods (data/processed/ud_pods.parquet). A team in bbmdb's week 15 list
  reached week 15 even where the book could not settle its pod.
- Week 16 comes from bbmdb's final week 15 read (data/processed/ud_week15_final.json, written by week15.py).
- Week 17 comes from a final week 16 read (ud_week16_final.json), once the pipeline writes one.

A saved result is never replaced by a blank, so re-running after the sources change keeps what was saved. A
known result that changes is reported.
"""
import datetime
import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import PROC, ROOT, SEASON  # noqa: E402

OUT_DIR = os.path.join(ROOT, 'data', 'external', 'ud_results')
COLS = ['season', 'platform', 'draft', 'entry', 'tournament', 'drafted', 'adv_w15', 'adv_w16', 'adv_w17',
        'w15', 'w16', 'source', 'updated']
RESULT = ['adv_w15', 'adv_w16', 'adv_w17', 'w15', 'w16']


def final_read(week):
    """bbmdb's final read of a playoff week: {Milly pod id: team}, or {} if there is none yet."""
    f = os.path.join(PROC, f'ud_week{week}_final.json')
    if not os.path.exists(f):
        return {}
    j = json.load(open(f, encoding='utf-8'))
    return {t['milly_pod']: t for t in j['teams'] if t.get('milly_pod')}


def blank(v):
    return v is None or (isinstance(v, float) and pd.isna(v)) or v == ''


def current():
    P = pd.read_parquet(os.path.join(PROC, 'ud_pods.parquet'))
    r15, r16 = final_read(15), final_read(16)
    today = datetime.date.today().isoformat()
    rows = []
    for _, p in P.iterrows():
        a15 = None if pd.isna(p.advanced) else int(p.advanced)
        row = dict(season=SEASON, platform='Underdog', draft=p.draft_id, entry=p.entry, tournament=p.contest,
                   drafted=str(p.draft_date)[:10], adv_w15=a15, adv_w16=None, adv_w17=None, w15=None, w16=None,
                   source='milly', updated=today)
        t15, t16 = r15.get(p.pod_id), r16.get(p.pod_id)
        if t15 is not None:
            row.update(adv_w15=1, adv_w16=int(bool(t15['now'])), w15=round(float(t15['pts']), 2), source='milly+bbmdb')
        if t16 is not None:
            row.update(adv_w16=1, adv_w17=int(bool(t16['now'])), w16=round(float(t16['pts']), 2), source='milly+bbmdb')
        if row['adv_w15'] == 0:
            row.update(adv_w16=0, adv_w17=0)
        elif row['adv_w16'] == 0:
            row['adv_w17'] = 0
        rows.append(row)
    return pd.DataFrame(rows, columns=COLS)


def merge(old, new):
    """New results over old ones, but a blank never replaces a saved value."""
    if old is None or old.empty:
        return new, []
    o = old.set_index('draft')
    changed = []
    out = []
    for _, r in new.iterrows():
        r = r.copy()
        if r.draft in o.index:
            prev = o.loc[r.draft]
            for c in RESULT:
                if blank(r[c]) and not blank(prev[c]):
                    r[c] = prev[c]
                elif not blank(r[c]) and not blank(prev[c]) and float(r[c]) != float(prev[c]):
                    changed.append((r.draft, r.tournament, c, prev[c], r[c]))
        out.append(r)
    kept = o.loc[~o.index.isin(new.draft)].reset_index()      # teams the sources no longer list: keep them
    return pd.concat([pd.DataFrame(out), kept[COLS]], ignore_index=True), changed


def main():
    if not os.path.exists(os.path.join(PROC, 'ud_pods.parquet')):
        print('no Underdog pods built yet: nothing to save')
        return
    os.makedirs(OUT_DIR, exist_ok=True)
    out = os.path.join(OUT_DIR, f'{SEASON}.csv')
    old = pd.read_csv(out, dtype={'draft': str, 'entry': str}) if os.path.exists(out) else None
    df, changed = merge(old, current())
    for d, t, c, a, b in changed:
        print(f'  changed: {t} ({d[:8]}...) {c} {a} -> {b}')
    df = df.sort_values(['drafted', 'tournament', 'draft']).reset_index(drop=True)
    df.to_csv(out, index=False)
    known = df.adv_w15.notna().sum()
    print(f'Underdog {SEASON} results saved to {os.path.relpath(out, ROOT)}: {len(df)} teams, {known} with round 1 known '
          f'({int(df.adv_w15.fillna(0).sum())} reached week 15), week 16 known for {int(df.adv_w16.notna().sum())} '
          f'({int(df.adv_w16.fillna(0).sum())} reached it), week 17 known for {int(df.adv_w17.notna().sum())} '
          f'({int(df.adv_w17.fillna(0).sum())} reached it)')


if __name__ == '__main__':
    main()
