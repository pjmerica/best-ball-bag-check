"""Copy the newest Milly Metrics book out of Chrome's own storage into data/raw.

The Milly Metrics extension keeps every sync in chrome.storage.local (a LevelDB folder in the
Chrome profile). Reading it here means a press of "Sync Underdog" / "Sync DraftKings" in the
extension is enough: no "Save my book" download needed.

Read-only: the Chrome files are opened for reading and never changed. Only the book keys are
kept (WANT below). The extension's sign-in token, the Milly account email and the DraftKings
user key are never read into the output.

Writes data/raw/milly_portfolio_chrome.json in the same shape as a "Save my book" export,
plus `synced` (when each part was read from Underdog / DraftKings).
"""
import datetime as dt
import glob
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import RAW  # noqa: E402

EXT_ID = 'gmcgdbaofbbbcciaibbbpcachgjdjbdo'   # Milly Metrics (manifest name checked below)
WANT = ('drafts', 'dk_boards', 'dk_lineups', 'dk_player_map', 'dk_pick_order', 'dk_pool_raw', 'dk_pod_misses',
        'milly_sync', 'milly_last_sync', 'ud_synced_at', 'milly_prog_dk', 'milly_prog_ud')
NEVER = ('milly_token', 'milly_email', 'dk_userkey', 'ud_user_id')
OUT = os.path.join(RAW, 'milly_portfolio_chrome.json')


# ---------------------------------------------------------------- LevelDB (read-only)
def _varint(b, i):
    r = s = 0
    while True:
        c = b[i]
        i += 1
        r |= (c & 0x7f) << s
        s += 7
        if c < 0x80:
            return r, i


def _unsnappy(b):
    n, i = _varint(b, 0)
    out = bytearray()
    while i < len(b):
        t = b[i]
        i += 1
        k = t & 3
        if k == 0:
            ln = t >> 2
            if ln >= 60:
                nb = ln - 59
                ln = int.from_bytes(b[i:i + nb], 'little')
                i += nb
            ln += 1
            out += b[i:i + ln]
            i += ln
            continue
        if k == 1:
            ln = ((t >> 2) & 7) + 4
            off = ((t >> 5) << 8) | b[i]
            i += 1
        elif k == 2:
            ln = (t >> 2) + 1
            off = int.from_bytes(b[i:i + 2], 'little')
            i += 2
        else:
            ln = (t >> 2) + 1
            off = int.from_bytes(b[i:i + 4], 'little')
            i += 4
        if off >= ln:
            out += out[-off:len(out) - off + ln]
        else:
            for _ in range(ln):
                out.append(out[-off])
    if len(out) != n:
        raise ValueError('snappy length mismatch')
    return bytes(out)


def _block(data, off, size):
    raw = data[off:off + size]
    return _unsnappy(raw) if data[off + size] == 1 else raw


def _entries(blk):
    nre = struct.unpack('<I', blk[-4:])[0]
    end = len(blk) - 4 - 4 * nre
    i, key = 0, b''
    while i < end:
        sh, i = _varint(blk, i)
        ns, i = _varint(blk, i)
        vl, i = _varint(blk, i)
        key = key[:sh] + blk[i:i + ns]
        i += ns
        yield key, blk[i:i + vl]
        i += vl


def _table(path):
    data = open(path, 'rb').read()
    ft = data[-48:]
    _, j = _varint(ft, 0)
    _, j = _varint(ft, j)
    io, j = _varint(ft, j)
    isz, j = _varint(ft, j)
    for _, h in _entries(_block(data, io, isz)):
        bo, k = _varint(h, 0)
        bs, k = _varint(h, k)
        for ik, v in _entries(_block(data, bo, bs)):
            tag = struct.unpack('<Q', ik[-8:])[0]
            yield ik[:-8], tag >> 8, tag & 0xff, v


def _log(path):
    """Write-ahead log: 32 KiB blocks of records, each payload a WriteBatch."""
    data = open(path, 'rb').read()
    i, buf = 0, b''
    while i + 7 <= len(data):
        left = 32768 - (i % 32768)
        if left < 7:
            i += left
            continue
        ln = struct.unpack('<H', data[i + 4:i + 6])[0]
        typ = data[i + 6]
        frag = data[i + 7:i + 7 + ln]
        i += 7 + ln
        if typ == 0 and ln == 0:
            continue
        if typ in (1, 2):          # FULL / FIRST
            buf = frag
        elif typ in (3, 4):        # MIDDLE / LAST
            buf += frag
        if typ in (1, 4):
            seq = struct.unpack('<Q', buf[:8])[0]
            cnt = struct.unpack('<I', buf[8:12])[0]
            j = 12
            for n in range(cnt):
                kind = buf[j]
                j += 1
                kl, j = _varint(buf, j)
                key = buf[j:j + kl]
                j += kl
                val = b''
                if kind == 1:
                    vl, j = _varint(buf, j)
                    val = buf[j:j + vl]
                    j += vl
                yield key, seq + n, kind, val
            buf = b''


def read_store(folder, keys):
    latest = {}
    files = [(p, _table) for p in glob.glob(os.path.join(folder, '*.ldb'))] + \
            [(p, _log) for p in glob.glob(os.path.join(folder, '*.log'))]
    for p, reader in files:
        try:
            for k, seq, kind, v in reader(p):
                ks = k.decode('utf-8', 'replace')
                if ks in NEVER or ks not in keys:
                    continue
                if ks not in latest or seq > latest[ks][0]:
                    latest[ks] = (seq, kind, v)
        except (OSError, ValueError, IndexError, struct.error) as e:
            print('  skipped', os.path.basename(p), type(e).__name__, e)
    return {k: json.loads(v.decode('utf-8')) for k, (seq, kind, v) in latest.items() if kind == 1}


def store_folders():
    root = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Google', 'Chrome', 'User Data')
    out = []
    for prof in glob.glob(os.path.join(root, '*')):
        f = os.path.join(prof, 'Local Extension Settings', EXT_ID)
        if not os.path.isdir(f):
            continue
        names = []
        for m in glob.glob(os.path.join(prof, 'Extensions', EXT_ID, '*', 'manifest.json')):
            try:
                names.append((json.load(open(m, encoding='utf-8')).get('name'), os.path.basename(os.path.dirname(m))))
            except (OSError, ValueError):
                pass
        if not any(n == 'Milly Metrics' for n, _ in names):
            continue
        out.append((max(os.path.getmtime(p) for p in glob.glob(os.path.join(f, '*'))), f, max(v for _, v in names)))
    return sorted(out, reverse=True)


def iso(ms):
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ') if ms else None


def main():
    found = store_folders()
    if not found:
        print('Milly Metrics storage not found in Chrome; nothing copied.')
        return
    best = None
    for mtime, folder, ver in found:
        s = read_store(folder, WANT)
        n = len(s.get('drafts') or []) + len(s.get('dk_lineups') or [])
        print(f'  {os.path.basename(os.path.dirname(os.path.dirname(folder)))}: v{ver}, {len(s.get("drafts") or [])} UD teams, '
              f'{len(s.get("dk_lineups") or [])} DK lineups, {len(s.get("dk_boards") or {})} DK pods')
        if n and (best is None or n > best[0]):
            best = (n, s, ver)
    if best is None:
        print('Milly Metrics storage holds no teams; nothing copied.')
        return
    _, s, ver = best
    sync = s.get('milly_sync') or {}
    synced = dict(book=iso(s.get('milly_last_sync') or sync.get('at')), ud=iso(s.get('ud_synced_at')))
    out = dict(source='chrome-store', version=ver, exported_at=synced['book'] or synced['ud'], synced=synced,
               drafts=s.get('drafts') or [], dk_lineups=s.get('dk_lineups') or [], dk_boards=s.get('dk_boards') or {},
               dk_player_map=s.get('dk_player_map') or {}, dk_pick_order=s.get('dk_pick_order') or {},
               dk_pool_raw=s.get('dk_pool_raw'), dk_pod_misses=s.get('dk_pod_misses'),
               dk_sync_progress=s.get('milly_prog_dk'), counts=dict(ud=len(s.get('drafts') or []),
                                                                     dk=len(s.get('dk_lineups') or []),
                                                                     dk_pods=len(s.get('dk_boards') or {})))
    old = None
    if os.path.exists(OUT):
        try:
            old = json.load(open(OUT, encoding='utf-8')).get('synced')
        except (OSError, ValueError):
            pass
    json.dump(out, open(OUT, 'w', encoding='utf-8'))
    print(f"Milly book from Chrome: synced {synced}, {out['counts']}" + ('' if old == synced else ' (new)'))


if __name__ == '__main__':
    main()
