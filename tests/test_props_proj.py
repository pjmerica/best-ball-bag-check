"""py tests/test_props_proj.py -- the props feed spells two teams differently from nflverse.

Before this was handled, every player in DAL at LA and JAX at HOU looked like he had no line
(and the sweat treated him as inactive) because 'DALLA' never matched the feed's 'DALLAR'."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'build'))
import props_proj  # noqa: E402

assert props_proj.matchup_code('DAL', 'LA') == 'DALLAR'
assert props_proj.matchup_code('JAX', 'HOU') == 'JACHOU'
assert props_proj.matchup_code('NE', 'KC') == 'NEKC'
assert props_proj.matchup_code('LA', 'LAC') == 'LARLAC'
src = open(os.path.join(os.path.dirname(props_proj.__file__), 'sweat.py'), encoding='utf-8').read()
assert 'props_proj.matchup_code' in src and "f'{a}{h}'" not in src, 'sweat.py must build game codes with matchup_code'
print('props_proj ok')
