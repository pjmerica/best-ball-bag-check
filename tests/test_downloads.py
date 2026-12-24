"""py tests/test_downloads.py -- the copies run_all.py makes from Downloads on every run (build/downloads.py).

In temporary folders: the entry history gets one dated copy per day (a newer download of the same day replaces it,
an older one never does), a standings export is replaced only by a newer one, Underdog's transactions file is never
replaced, a Milly book already saved under another name is not copied again, and files that only look like exports
are left alone.
"""
import os
import shutil
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'build'))
import downloads  # noqa: E402

UUID = '0123abcd-0000-4000-8000-0123456789ab'


def write(path, text, mtime=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)
    if mtime is not None:
        os.utime(path, (mtime, mtime))


def main():
    tmp = tempfile.mkdtemp(prefix='downloads_test_')
    dl, raw = os.path.join(tmp, 'Downloads'), os.path.join(tmp, 'raw')
    os.makedirs(dl)
    downloads.DOWNLOADS, downloads.RAW, downloads.ROOT = dl, raw, tmp
    try:
        day = time.mktime((2026, 12, 29, 9, 0, 0, 0, 0, -1))
        write(os.path.join(dl, 'draftkings-contest-entry-history.csv'), 'v1', day)
        write(os.path.join(dl, 'contest-standings-123.csv'), 's1', day)
        write(os.path.join(dl, 'transactions_2024-05-01_2026-12-29.csv'), 't1', day)
        write(os.path.join(dl, f'{UUID}_2026-12-29.csv'), 'ud', day)
        write(os.path.join(dl, 'milly_portfolio (3).json'), '{"a": 1}', day)
        write(os.path.join(raw, 'milly_portfolio_saved.json'), '{"a": 1}')          # the same book, saved before
        write(os.path.join(dl, 'transactions_export.csv'), 'not one', day)            # wrong name: left alone
        write(os.path.join(dl, 'player-exposure-sack.csv'), 'other', day)             # no pattern matches it
        got = sorted(os.path.basename(c) for c in downloads.copy_downloads(quiet=True))
        want = sorted(['draftkings-contest-entry-history_2026-12-29.csv', 'contest-standings-123.csv',
                       'transactions_2024-05-01_2026-12-29.csv', f'{UUID}_2026-12-29.csv'])
        assert got == want, got
        assert downloads.copy_downloads(quiet=True) == [], 'a second run copies nothing'

        hist = os.path.join(raw, 'dk_entry_history', 'draftkings-contest-entry-history_2026-12-29.csv')
        write(os.path.join(dl, 'draftkings-contest-entry-history.csv'), 'v2', day + 3600)   # later the same day
        write(os.path.join(dl, 'contest-standings-123.csv'), 's2', day + 3600)
        write(os.path.join(dl, 'transactions_2024-05-01_2026-12-29.csv'), 't2', day + 3600)
        downloads.copy_downloads(quiet=True)
        assert open(hist).read() == 'v2'
        assert open(os.path.join(raw, 'dk_standings', 'contest-standings-123.csv')).read() == 's2'
        assert open(os.path.join(raw, 'ud_transactions', 'transactions_2024-05-01_2026-12-29.csv')).read() == 't1'

        write(os.path.join(dl, 'contest-standings-123.csv'), 's0', day - 3600)              # an older download
        downloads.copy_downloads(quiet=True)
        assert open(os.path.join(raw, 'dk_standings', 'contest-standings-123.csv')).read() == 's2'

        write(os.path.join(dl, 'draftkings-contest-entry-history.csv'), 'v3', day + 86400)  # the next day: a new copy
        downloads.copy_downloads(quiet=True)
        assert open(hist).read() == 'v2'
        assert os.path.exists(os.path.join(raw, 'dk_entry_history', 'draftkings-contest-entry-history_2026-12-30.csv'))
        assert not os.path.exists(os.path.join(raw, 'milly_portfolio (3).json'))
        assert os.listdir(os.path.join(raw, 'ud_transactions')) == ['transactions_2024-05-01_2026-12-29.csv']
        every = [f for _, _, files in os.walk(raw) for f in files]
        assert not any('sack' in f or 'export' in f for f in every), every
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print('downloads ok')


if __name__ == '__main__':
    main()
