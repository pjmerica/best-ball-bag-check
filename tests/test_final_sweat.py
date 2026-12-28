"""build/final_sweat.py: a rival's line ("Gibbs over 31.4", "Williams under 10.2") is where the best-ball totals cross.
Toy DraftKings lineups; each threshold is checked against the totals just above and below it. Run: py tests/test_final_sweat.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'build'))
import final_sweat as fs  # noqa: E402


def pl(**m):
    return {k: dict(m_dk=v, s_dk=6.0, now_dk=0.0) for k, v in m.items()}


def card(label, rows, PL):
    return fs.Card(label, [(k, k, p, v) for k, p, v in rows], 'dk', PL, 'dk')


BASE = [('q', 'QB', 20.0), ('r1', 'RB', 15.0), ('r2', 'RB', 1.4), ('w1', 'WR', 20.0), ('w2', 'WR', 12.0), ('w3', 'WR', 10.0),
        ('t', 'TE', 6.0), ('r3', 'RB', 0.5)]


def check():
    PL = pl(g=27.0, j=14.0)
    me = card('You', BASE + [('g', 'RB', 0.0)], PL)
    # a finished rival 15 ahead: your one player has to cover it plus his floor
    rv = card('R', [(k, p, v + (15.0 if k == 'q' else 0.0)) for k, p, v in BASE], PL)
    r, why = fs.versus(me, rv, PL, 'dk')
    assert r and r['kind'] == 'you', (r, why)
    t = r['thr']
    assert me.total({'g': t + 0.11}) > rv.total() > me.total({'g': t - 0.11}), r
    # a rival 4 behind with your player too (cancels) and one of his own: his line
    rv2 = card('R2', [(k, p, v - (4.0 if k == 'w1' else 0.0)) for k, p, v in BASE] + [('g', 'RB', 0.0), ('j', 'WR', 0.0)], PL)
    r2, why = fs.versus(me, rv2, PL, 'dk')
    assert r2 and r2['kind'] == 'them' and r2['shared'], (r2, why)
    for g in (20.0, 27.0, 35.0):
        lo, hi = {'g': g, 'j': r2['thr'] - 0.11}, {'g': g, 'j': r2['thr'] + 0.11}
        assert me.total(lo) > rv2.total(lo) and me.total(hi) < rv2.total(hi), (g, r2)
    # far behind with nothing left to play: out of reach; far ahead of a finished rival: safe
    assert fs.versus(card('Y', BASE, PL), rv, PL, 'dk') == (None, 'out')
    assert fs.versus(me, card('Z', [(k, p, v - 30.0 if k == 'q' else v) for k, p, v in BASE], PL), PL, 'dk') == (None, 'safe')
    print('final sweat: ok (lines match the best-ball totals; shared players cancel; out of reach and safe)')


if __name__ == '__main__':
    check()
