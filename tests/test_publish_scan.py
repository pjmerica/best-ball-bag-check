"""py tests/test_publish_scan.py -- publish.py's privacy scan finds each kind of leak, and the published docs/ is clean.

Plants one leak at a time in a copy-shaped docs/ folder: another user's name, the owner's user name, a uuid, a 9+ digit
number outside team_ids.json, an email, a Google sheet address, a banking word or an id field in the data. Also the
build-time comparison: a file whose only change is its build time or the order of tied rows is 'build time'.
"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'build'))
import publish  # noqa: E402
from summary import compare  # noqa: E402

OTHERS, OWNERS = {'SomeOpponent99'}, {'ownername'}


def docs_with(files):
    root = os.path.join(tempfile.mkdtemp(prefix='scan_test_'), 'docs')
    for rel, body in files.items():
        f = os.path.join(root, rel)
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, 'w', encoding='utf-8') as fh:
            fh.write(body if isinstance(body, str) else json.dumps(body))
    return root


def found(files):
    root = docs_with(files)
    try:
        return publish.scan(root, others=OTHERS, owners=OWNERS)
    finally:
        shutil.rmtree(os.path.dirname(root), ignore_errors=True)


def main():
    clean = {'index.html': '<p>Deposits, withdrawals and the balance are not published.</p>',
             'data/site.json': {'built': '2026-12-24', 'pts': 1529.123456789012, 'team': 'P053-01', 'note': 'Opponent 3'},
             'data/team_ids.json': {'teams': {'P053-01': {'entry_key': '1234567890', 'draft': '1b2c3d4e-0000-4000-8000-000000000000'}}}}
    assert found(clean) == [], found(clean)
    leaks = {
        "another user's name": {'data/site.json': {'pods': [{'name': 'someopponent99'}]}},
        "the owner's user name": {'app.js': '// by OwnerName'},
        'a uuid': {'data/week16.json': {'t': '1b2c3d4e-0000-4000-8000-000000000000'}},
        'a number of 9+ digits': {'data/week16.json': {'e': 1234567890}},
        'an email address': {'about.html': 'write to someone@example.com'},
        'a Google sheet address': {'data/x.json': {'u': 'https://docs.google.com/spreadsheets/d/abc/edit'}},
        'a banking word': {'data/ud_money.json': {'rows': [{'kind': 'Deposit', 'amt': 50}]}},
        'an id field': {'data/week17.json': {'teams': [{'entry_key': 'x'}]}},
    }
    for what, files in leaks.items():
        got = found({**clean, **files})
        assert any(what in g[1] for g in got), (what, got)
    # build times and tied rows
    a = json.dumps({'built': '1', 'rows': [{'x': 1}, {'x': 2}], 'w': {'sweat_built': '1', 'v': 3}}).encode()
    b = json.dumps({'built': '2', 'rows': [{'x': 2}, {'x': 1}], 'w': {'sweat_built': '2', 'v': 3}}).encode()
    c = json.dumps({'built': '2', 'rows': [{'x': 2}, {'x': 1}], 'w': {'sweat_built': '2', 'v': 4}}).encode()
    assert compare(a, a) == 'same' and compare(a, b) == 'build time' and compare(a, c) == 'changed'
    assert compare(None, a) == 'new' and compare(a, None) == 'gone'
    # the docs/ in this checkout (if it is the published one, it must be clean)
    probs = publish.scan(others=set())
    assert not probs, probs
    print('publish scan ok')


if __name__ == '__main__':
    main()
