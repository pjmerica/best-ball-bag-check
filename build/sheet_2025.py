"""The owner's 2025 Best Ball Exposures Tracker (a Google Sheet; Michael Dubner's template), reduced to three files.

The sheet's address is private: it is read from data/external/ud_sheet_2025/source.txt (gitignored), never kept in
the repo (a shared /edit link is turned into its .xlsx export). The sheet is downloaded to
data/external/ud_sheet_2025/sheet.xlsx (--fetch downloads it again). The copy shared first (no results marked) is
kept in first_link/ there.

Writes, in the same private folder:
  structures.csv   every 2025 tournament the template lists: platform, name, format, and how many teams per pod
                   reach week 15 / 16 / 17 ("# Teams Adv to W15" ...). Used for the Underdog 2025 advancing spots.
  dk_rosters.csv   the owner's DraftKings 2025 rosters: draft, tournament, fee, draft date, overall pick, player,
                   position, and whether the roster has all 20 picks. Two tabs hold them: "Roster Metadata" (names by
                   round, every roster) and "DK CSV Import" (DraftKings' own export, positions); the union is used.
                   Rosters still being drafted when the sheet was last filled in are incomplete.
  rosters.csv      every roster block of the "Rosters" tab, all platforms: platform, tournament, draft id, fee, draft
                   date, draft slot, the owner's "Adv. to W15 / W16 / W17" marks (1 = Yes; a blank counts as no: the
                   owner marked the teams that advanced), round, overall pick, player, position.

The owner's marks are their own record. DraftKings' results come from its entry history (build/dk_2025.py), which
the marks agree with; for Underdog 2025 the marks are the results (build/ud_seasons.py).
"""
import argparse
import os
import re
import sys
import urllib.request

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT  # noqa: E402

DIR = os.path.join(ROOT, 'data', 'external', 'ud_sheet_2025')
SRC = os.path.join(DIR, 'source.txt')
XLSX = os.path.join(DIR, 'sheet.xlsx')
UA = 'best-ball-bag-check/1.0 (personal research script)'
DK_POS = {1: 'QB', 2: 'RB', 3: 'WR', 4: 'TE'}


def fetch():
    url = open(SRC, encoding='utf-8').read().strip()
    m = re.match(r'(https://docs\.google\.com/spreadsheets/d/[A-Za-z0-9_-]+)', url)
    if m:
        url = m.group(1) + '/export?format=xlsx'
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=120) as r, open(XLSX, 'wb') as fh:
        fh.write(r.read())
    print('downloaded the sheet:', os.path.getsize(XLSX), 'bytes')


def tab(wb, name):
    rows = []
    for r in wb[name].iter_rows(values_only=True):
        r = list(r)
        while r and r[-1] is None:
            r.pop()
        if r:
            rows.append(r)
    return rows


def cell(r, i):
    return r[i] if i < len(r) else None


def structures(wb):
    rows = tab(wb, 'Results')
    hi = next(i for i, r in enumerate(rows) if '# Teams Adv to W15' in r)
    h = rows[hi]
    c0 = h.index('Fantasy Platform')
    names = h[c0:c0 + 12]
    out = []
    for r in rows[hi + 1:]:
        x = [cell(r, c0 + j) for j in range(12)]
        if x[0] in ('Underdog', 'DraftKings', 'Drafters', 'FFPC') and x[1]:
            out.append(dict(zip(names, x)))
    s = pd.DataFrame(out).rename(columns={'Fantasy Platform': 'platform', 'Tournament': 'tournament', 'Format': 'format',
                                          'QB Format': 'qb_format', 'Entry Fee': 'fee', '# Teams Adv to W15': 'adv_w15',
                                          '# Teams Adv to W16': 'adv_w16', '# Teams Adv To W17': 'adv_w17'})
    s['tournament'] = s.tournament.astype(str).str.strip()
    s = s[['platform', 'tournament', 'format', 'qb_format', 'fee', 'adv_w15', 'adv_w16', 'adv_w17']]
    s.to_csv(os.path.join(DIR, 'structures.csv'), index=False)
    print(f'structures: {len(s)} tournaments ({s.platform.value_counts().to_dict()})')


def dk_rosters(wb):
    rows = tab(wb, 'Roster Metadata')
    h0, h1 = rows[0], rows[1]
    i_names = h0.index('Player Names by Round')
    i_picks = h0.index('PickNumber')
    col = {c: h1.index(c) for c in ('Fantasy Platform', 'Tournament', 'Draft ID (Required)', 'Entry Fee', 'Draft Start Date', 'Draft Pick')}
    meta, rec = {}, []
    for r in rows[2:]:
        if cell(r, col['Fantasy Platform']) != 'DraftKings':
            continue
        did = str(int(float(cell(r, col['Draft ID (Required)']))))
        d = cell(r, col['Draft Start Date'])
        meta[did] = dict(tournament=str(cell(r, col['Tournament'])).strip(), fee=cell(r, col['Entry Fee']),
                         drafted=d.strftime('%Y-%m-%d') if hasattr(d, 'strftime') else str(d)[:10], slot=cell(r, col['Draft Pick']))
        for j in range(20):
            nm, pk = cell(r, i_names + j), cell(r, i_picks + j)
            if nm and pk:
                rec.append(dict(draft=did, pick=int(float(pk)), player=str(nm).strip(), pos=None, src='metadata'))
    a = pd.DataFrame(rec)
    rows = tab(wb, 'DK CSV Import')
    h = rows[0]
    ix = {c: h.index(c) for c in ('first', 'last', 'pick', 'draftId', 'positionId', 'contestName', 'timestamp')}
    rec = []
    for r in rows[1:]:
        if cell(r, ix['draftId']) is None:
            continue
        rec.append(dict(draft=str(int(float(cell(r, ix['draftId'])))), pick=int(float(cell(r, ix['pick']))),
                        player=f"{cell(r, ix['first']) or ''} {cell(r, ix['last']) or ''}".strip(),
                        pos=DK_POS.get(int(float(cell(r, ix['positionId'])))) if cell(r, ix['positionId']) is not None else None,
                        src='dk_export'))
    b = pd.DataFrame(rec)
    u = pd.concat([b, a]).drop_duplicates(['draft', 'pick'])          # DraftKings' own export first (full names, positions)
    # positions for picks only the metadata tab has: the template's ADP list, else left to the scorer
    adp = tab(wb, 'ADP Import')
    hp = adp[0]
    pos_by = {}
    for r in adp[1:]:
        if cell(r, hp.index('Name')) and cell(r, hp.index('Pos')):
            pos_by[str(cell(r, hp.index('Name'))).strip()] = cell(r, hp.index('Pos'))
    u['pos'] = u.pos.fillna(u.player.map(pos_by))
    u = u[u.draft.isin(meta)]
    for k in ('tournament', 'fee', 'drafted', 'slot'):
        u[k] = u.draft.map({d: m[k] for d, m in meta.items()})
    n = u.groupby('draft').pick.transform('size')
    u['complete'] = n == 20
    u = u.sort_values(['draft', 'pick'])
    u[['draft', 'tournament', 'fee', 'drafted', 'slot', 'pick', 'player', 'pos', 'complete', 'src']].to_csv(
        os.path.join(DIR, 'dk_rosters.csv'), index=False)
    c = u.drop_duplicates('draft')
    print(f'DraftKings rosters: {len(c)} drafts, {int(c.complete.sum())} complete (20 picks); '
          f'{int(u.pos.isna().sum())} picks without a position; last draft {c.drafted.max()}')


def rosters(wb):
    """Every roster block of the Rosters tab (21 rows: labels in A/B, the picks in C-F), with the owner's marks."""
    rows = list(wb['Rosters'].iter_rows(max_col=6, values_only=True))
    yes = lambda v: int(str(v).strip().lower() == 'yes')  # noqa: E731
    num = lambda v: str(int(v)) if isinstance(v, float) else ('' if v is None else str(v).strip())  # noqa: E731
    rec = []
    for i, r in enumerate(rows):
        if r[0] != 'Metadata':
            continue
        lab = {rr[0]: rr[1] for rr in rows[i + 1:i + 21] if isinstance(rr[0], str)}
        if not lab.get('Fantasy Platform'):
            continue
        d = lab.get('Draft Start Date')
        base = dict(platform=lab['Fantasy Platform'], tournament=str(lab.get('Tournament') or '').strip(),
                    draft=num(lab.get('Draft ID (Required)')), fee=lab.get('Entry Fee'),
                    drafted=d.strftime('%Y-%m-%d') if hasattr(d, 'strftime') else str(d or '')[:10],
                    slot=lab.get('Draft Pick'), adv_w15=yes(lab.get('Adv. to W15')), adv_w16=yes(lab.get('Adv. to W16')),
                    adv_w17=yes(lab.get('Adv. to W17')))
        for rr in rows[i + 1:i + 21]:
            if rr[4]:
                pos = re.sub(r'\d+$', '', str(rr[5] or ''))
                rec.append({**base, 'round': int(rr[2]) if rr[2] else None, 'pick': int(rr[3]) if rr[3] else None,
                            'player': str(rr[4]).strip(), 'pos': pos or None})
    u = pd.DataFrame(rec)
    u.to_csv(os.path.join(DIR, 'rosters.csv'), index=False)
    c = u.drop_duplicates(['platform', 'draft'])
    print(f'rosters tab: {len(c)} rosters ({c.platform.value_counts().to_dict()}); marked to week 15 / 16 / 17: '
          + ', '.join(f'{p} {int(g.adv_w15.sum())} / {int(g.adv_w16.sum())} / {int(g.adv_w17.sum())}' for p, g in c.groupby('platform')))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--fetch', action='store_true', help='download the sheet again')
    a = ap.parse_args()
    if not os.path.exists(SRC):
        print(f'no sheet address in {SRC}: skipped')
        return
    if a.fetch or not os.path.exists(XLSX):
        fetch()
    import openpyxl
    wb = openpyxl.load_workbook(XLSX, read_only=True, data_only=True)
    structures(wb)
    dk_rosters(wb)
    rosters(wb)


if __name__ == '__main__':
    main()
