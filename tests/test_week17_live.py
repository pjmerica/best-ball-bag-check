"""Week 17 on our own projection (no bbmdb): the live pieces that don't need ESPN or a simulation.
    py -m pytest tests/test_week17_live.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'build'))
import live  # noqa: E402
import live_history  # noqa: E402
import week17_preview  # noqa: E402


def preview_page():
    return dict(built='2026-12-31T20:00:00Z', live_updated='2027-01-01T02:00:00Z', week=17, ud=None, dk=None,
                live=dict(updated='2027-01-01T02:00:00Z', final=0, in_progress=1, to_play=15,
                          games=[dict(game='BAL at CIN', away='BAL', home='CIN', a_score=7, h_score=3, state='in', quarter=2,
                                      clock='4:12', detail='2nd', kickoff='2027-01-01T01:15Z', left=0.6)]),
                preview=dict(teams=[dict(code='U100', contest='The Frenchie 5', seat=135.62)],
                             sweat=dict(built='2027-01-01T02:01:00Z', total=dict(ev=300.5),
                                        teams={'U100': dict(ev=300.5, p_first=0.012)},
                                        pre=dict(built='2026-12-31T23:00:00Z', total=dict(ev=250.0)))))


def test_history_snapshot_of_the_preview():
    pt, teams = live_history.snapshot(preview_page())
    assert pt['ud_ev'] == 300.5 and pt['dk_ev'] is None
    assert pt['p'] == {'U100': 0.012} and pt['ev'] == {'U100': 300.5} and pt['p_is'] == 'first'
    assert teams == {'U100': dict(site='UD', contest='The Frenchie 5', seat=135.62)}
    assert 'BAL 7-3 CIN' in pt['games']


def test_build_times_do_not_count_as_a_change():
    a, b = preview_page(), preview_page()
    b['preview']['sweat']['built'] = '2027-01-01T03:00:00Z'
    b['preview']['sweat']['pre']['built'] = '2027-01-01T00:00:00Z'
    b['live_updated'] = b['live']['updated'] = '2027-01-01T03:00:00Z'
    assert live.strip_times(a) == live.strip_times(b)
    b['preview']['sweat']['total']['ev'] = 301.0
    assert live.strip_times(a) != live.strip_times(b)


def test_live_of():
    L = dict(team={'k_on': 'CIN'}, pts={'k_on': [10.0, 8.5]}, state={'CIN': 'in', 'BAL': 'in', 'DET': 'pre', 'NE': 'final'})
    assert week17_preview.live_of(L, 'k_on', 'BAL') == ('in', 8.5)        # ESPN's team beats the roster's
    assert week17_preview.live_of(L, 'k_none', 'NE') == ('final', 0.0)    # final with no line: 0
    assert week17_preview.live_of(L, 'k_pre', 'DET') == ('pre', None)
    assert week17_preview.live_of(L, 'k_bye', 'XXX') == (None, None)


if __name__ == '__main__':          # run_all.py runs each test file as a script
    for f in (test_history_snapshot_of_the_preview, test_build_times_do_not_count_as_a_change, test_live_of):
        f()
    print('week 17 live: ok (history snapshot, build times, live_of)')
