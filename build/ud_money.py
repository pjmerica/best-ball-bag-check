"""Underdog money: every entry and prize since the account opened, from the transactions file the owner downloads
(Underdog > Account > Transactions > Download; data/raw/ud_transactions/transactions_{from}_{to}.csv, the newest
file wins). Columns: item, timestamp, old_balance, amount, new_balance, description. One row per balance change.

What each row is:
- best ball entries: TournamentEntry "Entered tournament" (and "Cancelled tournament" refunds). The row carries no
  tournament name, so its date decides: drafted February to October = that season's season-long best ball, November
  to January = that season's playoff best ball.
- best ball prizes: TournamentRoundDraftEntry "{tournament} - {round}" (Qual = weeks 1-14, QF = week 15, SF = week 16,
  Final = week 17; a playoff contest's rounds are the playoff weeks) and TournamentPayout "{tournament} - Round N
  Prize". A prize paid in January or February belongs to the playoff contests of the season before.
- weekly contests: battle royale (DraftPoolEntry) and weekly winner entries and prizes.
- pick'em (EntrySlip "Created pick'em entry", PickemPoolEntry, BoostPayout) and card packs (EntrySlip "... Pack ...",
  card buybacks): Underdog's other games, kept apart from best ball.
- promotions: deposit bonuses and promo credits, playback refunds, support credits, and pick'em's No Sweat
  refunds and token bonuses ("Pick'em boost payout" stays in pick'em: it pays the winning entry, not just the boost).
- banking (deposits from the owner's bank or Venmo, withdrawals): not a result; left out of the page entirely.

Writes docs/data/ud_money.json: results only (entries, prizes, net), no deposits, withdrawals or balances, no ids.
"""
import glob
import json
import os
import re
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DOCS, RAW  # noqa: E402

SRC = os.path.join(RAW, 'ud_transactions')
OUT = os.path.join(DOCS, 'data', 'ud_money.json')
BANK = {'Online Banking deposit', 'Venmo deposit', 'Initiated withdrawal', 'Withdrawal cancelled'}
PICKEM_PROMOS = {'No Sweat refund', 'Token bonus payout'}    # pick'em promos: credits, not winnings
ROUND_NAME = {'Qual': 'Weeks 1-14', 'QF': 'Week 15', 'SF': 'Week 16', 'Final': 'Week 17 final'}
PO_ROUND_NAME = {'Qual': 'Round 1', 'QF': 'Round 2', 'SF': 'Round 3', 'Final': 'Final'}
# the season table's short labels; anything else (The Eliminator's weekly rounds, "Round N Prize") is "other"
SHORT = {'season': {'Qual': 'Wk 1-14', 'QF': 'Wk 15', 'SF': 'Wk 16', 'Final': 'Final'},
         'playoffs': {'Qual': 'Rd 1', 'QF': 'Rd 2', 'SF': 'Rd 3', 'Final': 'Final'}}


def round_label(kind, rd):
    names = ROUND_NAME if kind == 'season' else PO_ROUND_NAME
    if rd in names:
        return names[rd], list(names).index(rd)
    m = re.match(r'^R(\d+)$', rd)
    return (f'Round {m.group(1)}' if m else rd), 9


def r2(x):
    return round(float(x), 2)


def season_of(ts):
    """NFL seasons run February (drafts open) to January (playoffs): January belongs to the season before"""
    return ts.year if ts.month >= 2 else ts.year - 1


def classify(r):
    """(product, season) for one row; product None = banking (left out)"""
    item, d, ts = r['item'], r['description'], r['ts']
    if d in BANK or item == 'Withdrawal':
        return None, None
    if item == 'WalletCreditBackfill':
        return 'skip', None
    if item == 'TournamentEntry':
        return ('playoffs' if ts.month in (11, 12, 1) else 'season'), season_of(ts)
    if item in ('TournamentRoundDraftEntry', 'TournamentPayout'):
        return ('playoffs' if ts.month in (1, 2) else 'season'), season_of(ts)
    if item in ('DraftPoolEntry', 'WeeklyWinnerEntry', 'WeeklyWinnerWeekEntry'):
        return 'weekly', season_of(ts)
    if item == 'EntrySlip' and 'Pack' in d:
        return 'packs', ts.year
    if item == 'BoostPayout' and d in PICKEM_PROMOS:
        return 'promos', ts.year
    if item in ('EntrySlip', 'PickemPoolEntry', 'BoostPayout'):
        return 'pickem', ts.year
    if item in ('Deposit', 'PlaybackPayout'):
        return 'promos', ts.year
    raise SystemExit(f'ud_money: unknown transaction {item!r} / {d!r}: add it to classify()')


def prize_name(d):
    """'The Poodle - SF' -> ('The Poodle', 'SF'); 'The Marathon - Round 1 Prize' -> ('The Marathon', 'Round 1')"""
    m = re.match(r'^(.*) - (Qual|QF|SF|Final|R\d+)$', d) or re.match(r'^(.*) - (Round \d+) Prize$', d)
    return (m.group(1), m.group(2)) if m else (d, '')


def main():
    files = sorted(glob.glob(os.path.join(SRC, 'transactions_*.csv')), key=os.path.getmtime)
    if not files:
        print('no Underdog transactions file in', SRC, '(Underdog > Account > Transactions > Download)')
        return
    src = files[-1]
    t = pd.read_csv(src)
    t['ts'] = pd.to_datetime(t.timestamp.str[:19])
    t = t.sort_values('ts', kind='stable').reset_index(drop=True)
    # the file is a ledger: each row starts from the last one's balance
    gaps = int(((t.old_balance - t.new_balance.shift()).abs() > 0.011).iloc[1:].sum())
    assert gaps == 0, f'{gaps} rows do not continue the balance: a partial or re-ordered file?'
    assert ((t.old_balance + t.amount - t.new_balance).abs() < 0.011).all()
    t[['product', 'season']] = t.apply(lambda r: pd.Series(classify(r)), axis=1)
    through = t.ts.max()
    print(f'Underdog transactions: {os.path.basename(src)}, {len(t)} rows, {t.ts.min():%Y-%m-%d} to {through:%Y-%m-%d}')

    res = t[t['product'].notna() & (t['product'] != 'skip')].copy()
    res['season'] = res.season.astype(int)
    res['entry'] = res.description.isin(['Entered tournament', 'Entered battle royale', 'Entered weekly winner',
                                         "Created pick'em entry"]) | (res['product'].eq('packs') & res.amount.lt(0))
    res['refund'] = res.description.str.startswith('Cancelled')

    # ------------------------------------------------------------ best ball, by season
    def in_play(kind, y):
        end = pd.Timestamp(y + 1, 1, 6) if kind == 'season' else pd.Timestamp(y + 1, 2, 15)
        return through < end

    rows, tours = [], []
    bb = res[res['product'].isin(['season', 'playoffs'])]
    for (kind, y), g in bb.groupby(['product', 'season']):
        ent, ref = g[g.entry], g[g.refund]
        prz = g[~g.entry & ~g.refund]
        cost = -ent.amount.sum() - ref.amount.sum()
        won = prz.amount.sum()
        rnd = {}
        short = SHORT[kind]
        for d, a in zip(prz.description, prz.amount):
            name, rd = prize_name(d)
            lab = short.get(rd, 'other')
            rnd.setdefault(lab, [0, 0.0, list(short).index(rd) if rd in short else 9])
            rnd[lab][0] += 1
            rnd[lab][1] += a
        rows.append(dict(season=int(y), kind=kind, entries=int(len(ent)), cancelled=int(len(ref)), cost=r2(cost), won=r2(won),
                         net=r2(won - cost), roi=r2((won - cost) / cost * 100) if cost else None, in_play=in_play(kind, y),
                         paid=[dict(round=k, n=v[0], won=r2(v[1])) for k, v in sorted(rnd.items(), key=lambda kv: kv[1][2])],
                         months=sorted({f'{m:%b %Y}' for m in ent.ts}, key=lambda s: pd.Timestamp(s))))
        per = {}
        for d, a in zip(prz.description, prz.amount):
            name, rd = prize_name(d)
            x = per.setdefault(name, dict(season=int(y), kind=kind, tournament=name, won=0.0, rounds={}))
            x['won'] += a
            lab, order = round_label(kind, rd)
            rr = x['rounds'].setdefault(lab, dict(n=0, won=0.0, order=order))
            rr['n'] += 1
            rr['won'] += a
        for x in per.values():
            x['won'] = r2(x['won'])
            x['rounds'] = [dict(round=k, n=v['n'], won=r2(v['won'])) for k, v in sorted(x['rounds'].items(), key=lambda kv: kv[1]['order'])]
            x['deepest'] = x['rounds'][-1]['round']
            tours.append(x)

    # ------------------------------------------------------------ everything else, by year
    other = []
    for (p, y), g in res[res['product'].isin(['weekly', 'pickem', 'packs', 'promos'])].groupby(['product', 'season']):
        ent = g[g.entry]
        rest = g[~g.entry]
        other.append(dict(product=p, year=int(y), entries=int(len(ent)), cost=r2(-ent.amount.sum()),
                          back=r2(rest.amount.sum()), net=r2(g.amount.sum())))

    def tot(kind):
        return r2(sum(r['net'] for r in rows if r['kind'] == kind))
    oth = {p: r2(sum(o['net'] for o in other if o['product'] == p)) for p in ('weekly', 'pickem', 'packs', 'promos')}
    settled = [r for r in rows if not r['in_play']]
    totals = dict(season=tot('season'), playoffs=tot('playoffs'), **oth,
                  best_ball_settled=r2(sum(r['net'] for r in settled)),
                  all=r2(res.amount.sum()))
    # the ledger closes: everything but banking adds up to the money made or lost
    bank = t[t['product'].isna()].amount.sum()
    assert abs(totals['all'] + bank - t.new_balance.iloc[-1]) < 0.02
    out = dict(built=pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%dT%H:%M:%SZ'), first=f'{t.ts.min():%Y-%m-%d}', through=f'{through:%Y-%m-%d}',
               seasons=sorted(rows, key=lambda r: (r['season'], r['kind'] != 'season')), tours=tours, other=other, totals=totals)
    s = json.dumps(out, indent=1)
    assert not re.search(r'\d{9,}|[0-9a-f]{8}-[0-9a-f]{4}-|pjmerica|balance|deposit|withdraw', s, re.I), 'ud_money.json would carry ids or banking'
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as f:
        f.write(s)
    for r in out['seasons']:
        print(f"  {r['season']} {r['kind']:8} entries {r['entries']:4} cost {r['cost']:9.2f} won {r['won']:9.2f} net {r['net']:9.2f}"
              f"{' (in play)' if r['in_play'] else ''}  paid: {', '.join(f'{p['round']} {p['n']}' for p in r['paid'])}")
    for o in other:
        print(f"  {o['year']} {o['product']:8} entries {o['entries']:4} cost {o['cost']:9.2f} back {o['back']:9.2f} net {o['net']:9.2f}")
    print('totals:', totals)
    print('wrote', os.path.relpath(OUT))


if __name__ == '__main__':
    main()
