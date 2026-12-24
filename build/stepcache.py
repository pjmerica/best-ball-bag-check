"""Skip a build step when nothing it uses has changed since its last run.

run_all.py runs every step as `py -I build/stepcache.py STEP TRACE`: this file runs the step in that process and
watches it with Python's audit hooks. They see every file the step opens, every folder it lists (glob), every file
it writes, renames, copies or deletes, and any network or subprocess use. os.path.exists / isfile / isdir /
getmtime / getsize and os.stat are wrapped too, so a check like "is there a standings export yet" counts. Afterwards
the trace goes to TRACE, and run_all.py keeps the last trace of each step in data/processed/run_cache.json (private).

A step is skipped next time only if all of these still hold:
  - the step's code and every build/*.py module it imported are unchanged (sha256);
  - every file it read is unchanged (size and time, else sha256: a file rewritten with the same bytes counts as
    unchanged), every file it checked for still exists or is still missing (and has the same size and time if it
    looked at them), and every folder it listed holds the same names;
  - every file it wrote is still exactly as it left it (so a deleted or hand-edited output brings the step back);
  - the settings that change results are unchanged (N_SIMS, the usernames, the FF Starters / AI_Agent_Work folders,
    the Python and library versions); only a hash of them is stored;
  - its last run used no network and no subprocess (bbmdb, the props' git show), and it is not in ALWAYS.
A file the step both read and wrote (ud_freeze's results file) counts as unchanged when it is still as the step
left it. A step's own clock (build times) doesn't count. `run_all.py --force` runs everything.

Files whose names hold token / email / dk_userkey / ud_user_id are never hashed (HANDOFF rules).
"""
import hashlib
import json
import os
import re
import runpy
import sys
import time

BUILD = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BUILD)
CACHE = os.path.join(ROOT, 'data', 'processed', 'run_cache.json')
VERSION = 1
# never skipped: the bbmdb fetch (network), the sweat and late weeks (they read the clock: before kickoff, week over)
# and ud_freeze (it saves results nothing else keeps, and stamps the day)
ALWAYS = {'fetch_bbmdb', 'sweat', 'late_weeks', 'live', 'ud_freeze'}
ENV_KEYS = ('N_SIMS', 'DK_USERNAME', 'UD_USERNAME', 'BBMDB_USERNAME', 'AI_AGENT_WORK', 'PROPS_REF', 'FF_STARTERS',
            'LOCALAPPDATA')
NEVER_READ = ('token', 'email', 'dk_userkey', 'ud_user_id')
# Python's platform module asks the shell for the Windows version (`ver`) when its WMI query fails (seen once, under load)
HARMLESS = re.compile(r'(?:.*[\\/])?(?:cmd(?:\.exe)?|command)\s+/c\s+"?(?:(?:cmd|command)\s+/c\s+)?ver"?', re.I)
VOLATILE_EVENTS = {'socket.connect', 'socket.getaddrinfo', 'urllib.Request', 'subprocess.Popen', 'os.system',
                   'os.exec', 'os.spawn', 'os.posix_spawn', 'os.startfile', '_winapi.CreateProcess', 'webbrowser.open'}

_stat = os.stat
_listdir = os.listdir
_isdir = os.path.isdir


def _ignored_prefixes():
    out = {os.path.normcase(os.path.join(BUILD, '__pycache__')), os.path.normcase(os.devnull)}
    for p in {sys.prefix, sys.base_prefix, sys.exec_prefix}:
        p = os.path.normcase(os.path.abspath(p))
        if not os.path.normcase(ROOT).startswith(p + os.sep):
            out.add(p)
    return tuple(out)


IGNORED = _ignored_prefixes()
_ROOT_N = os.path.normcase(ROOT)


def key(path):
    """the cache's name for a path: relative to the repo inside it (forward slashes), absolute outside; case-folded"""
    p = os.path.normcase(os.path.abspath(os.fsdecode(path)))
    if p == _ROOT_N or p.startswith(_ROOT_N + os.sep):
        return os.path.relpath(p, _ROOT_N).replace(os.sep, '/')
    return p


def real(k):
    return k if os.path.isabs(k) else os.path.join(ROOT, k)


RUNNER = key(__file__)
# Python's importer lists build/ to find modules: what a step imports is in its code hash, so a new file there (a new
# step) is not a change for the others
UNLISTED = {key(BUILD)}


def watched(path):
    if not isinstance(path, (str, bytes, os.PathLike)):
        return False
    p = os.path.normcase(os.path.abspath(os.fsdecode(path)))
    return not p.startswith(IGNORED)


def private_name(path):
    b = os.path.basename(os.fsdecode(path)).lower()
    return any(w in b for w in NEVER_READ)


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def sig(path, hashing=True):
    """None = missing, 'dir', or [size, mtime_ns, sha256 or None]"""
    try:
        st = _stat(path)
    except OSError:
        return None
    if _isdir(path):
        return 'dir'
    h = sha256(path) if hashing and not private_name(path) else None
    return [st.st_size, st.st_mtime_ns, h]


def volatile_detail(ev, args):
    """which program or host, for the record (a program's name or a host only: never a full command or address)"""
    try:
        if ev == 'subprocess.Popen':
            prog = args[1][0] if isinstance(args[1], (list, tuple)) and args[1] else args[0] or args[1]
            return ' ' + os.path.basename(os.fsdecode(prog)).split()[0]
        if ev == 'urllib.Request':
            from urllib.parse import urlsplit
            return ' ' + (urlsplit(args[0]).hostname or '')
    except Exception:       # noqa: BLE001
        pass
    return ''


# ------------------------------------------------------------------------------------------------ the step's side
class Tracer:
    def __init__(self):
        self.inputs, self.probes, self.lists = {}, {}, {}
        self.written = {}            # key -> real path
        self.volatile = []
        self.busy = False
        self.skip_create = False

    def read(self, path):
        k = key(path)
        if k not in self.written and k not in self.inputs:
            self.inputs[k] = sig(path)

    def write(self, path):
        self.written.setdefault(key(path), os.fsdecode(path))

    def probe(self, path, with_stat):
        if self.busy or not watched(path):
            return
        k = key(path)
        if k in self.written:
            return
        old = self.probes.get(k)
        if old is not None and (old.get('st') or not with_stat):
            return
        self.busy = True
        try:
            try:
                st = _stat(path)
            except (OSError, ValueError, TypeError):
                st = None
            if st is None:
                rec = {'s': 'missing'}
            elif _isdir(path):
                rec = {'s': 'dir'}
            else:
                rec = {'s': 'file'}
                if with_stat:
                    rec.update(st=1, sz=st.st_size, mt=st.st_mtime_ns)
            if old is None or old['s'] == rec['s']:      # an upgrade to a stat probe keeps what the first probe saw
                self.probes[k] = rec
        finally:
            self.busy = False

    def hook(self, ev, args):
        if self.busy:
            return
        if ev in VOLATILE_EVENTS:
            if ev == 'subprocess.Popen' and len(args) > 1 and isinstance(args[1], str) and HARMLESS.fullmatch(args[1].strip()):
                self.skip_create = True
                return
            if ev == '_winapi.CreateProcess' and self.skip_create:
                self.skip_create = False
                return
            what = ev + volatile_detail(ev, args)
            if what not in self.volatile:
                self.volatile.append(what)
            return
        if ev not in ('open', 'os.rename', 'os.remove', '_winapi.CopyFile2', 'os.scandir', 'os.listdir'):
            return
        self.busy = True
        try:
            if ev == 'open':
                path, mode, flags = (tuple(args) + (None, None))[:3]
                if not watched(path):
                    return
                if mode is not None:
                    w = any(c in mode for c in 'wax+')
                    r = 'r' in mode or 'a' in mode or '+' in mode
                else:
                    f = flags or 0
                    w = bool(f & (os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC))
                    r = not (f & os.O_WRONLY) or bool(f & os.O_APPEND)
                if r and private_name(path):
                    self.inputs.setdefault(key(path), 'private')
                elif r:
                    self.read(path)
                if w:
                    self.write(path)
            elif ev in ('os.rename', 'os.remove'):
                for p in args[:2 if ev == 'os.rename' else 1]:
                    if watched(p):
                        self.read(p)
                        self.write(p)
            elif ev == '_winapi.CopyFile2':
                if watched(args[0]):
                    self.read(args[0])
                if watched(args[1]):
                    self.write(args[1])
            else:                                         # os.scandir / os.listdir: a glob over a folder
                path = args[0] if args and args[0] not in (None, '') else '.'
                if watched(path) and not isinstance(path, int):
                    k = key(path)
                    if k not in self.lists and k not in UNLISTED:
                        try:
                            self.lists[k] = sorted(_listdir(path))
                        except OSError:
                            self.lists[k] = None
        finally:
            self.busy = False

    def wrap(self, mod, name, with_stat):
        orig = getattr(mod, name)

        def f(path, *a, **kw):
            self.probe(path, with_stat)
            return orig(path, *a, **kw)
        f.__name__ = getattr(orig, '__name__', name)
        f.__doc__ = getattr(orig, '__doc__', None)
        setattr(mod, name, f)

    def install(self):
        for n in ('exists', 'lexists', 'isfile', 'isdir'):
            self.wrap(os.path, n, False)
        for n in ('getmtime', 'getsize', 'getctime'):
            self.wrap(os.path, n, True)
        self.wrap(os, 'stat', True)
        sys.addaudithook(self.hook)

    def result(self, step_file):
        self.busy = True
        code = {}
        files = {os.path.abspath(step_file)}
        for m in list(sys.modules.values()):
            f = getattr(m, '__file__', None)
            if f and os.path.normcase(os.path.dirname(os.path.abspath(f))) == os.path.normcase(BUILD) and f.endswith('.py'):
                files.add(os.path.abspath(f))
        files.discard(os.path.abspath(__file__))       # this runner: it doesn't change what a step computes
        for f in sorted(files):
            code[key(f)] = sha256(f)
        outputs = {k: sig(p) for k, p in self.written.items()}
        return dict(code=code, inputs=self.inputs, probes=self.probes, lists=self.lists, outputs=outputs,
                    volatile=self.volatile)


def run_step(step_file, trace_out, argv):
    """Run one build step in this process under the tracer; write the trace when it succeeds."""
    sys.path.insert(0, BUILD)
    t = Tracer()
    t0 = time.time()
    sys.argv = [step_file] + list(argv)
    t.install()
    code = 0
    try:
        runpy.run_path(step_file, run_name='__main__')
    except SystemExit as e:
        code = e.code
    if code not in (None, 0):
        raise SystemExit(code)
    sys.stdout.flush()
    rec = t.result(step_file)
    rec['seconds'] = round(time.time() - t0, 1)
    rec['env'] = env_hash()
    rec['at'] = time.strftime('%Y-%m-%dT%H:%M:%S')
    with open(trace_out, 'w', encoding='utf-8') as f:
        json.dump(rec, f)


# ------------------------------------------------------------------------------------------------ run_all's side
def env_hash():
    vals = {k: os.environ.get(k) for k in ENV_KEYS}
    vals['python'] = sys.version
    try:
        from importlib.metadata import version
        for lib in ('numpy', 'pandas', 'pyarrow', 'openpyxl'):
            try:
                vals[lib] = version(lib)
            except Exception:       # noqa: BLE001 (not installed)
                vals[lib] = None
    except ImportError:
        pass
    return hashlib.sha256(json.dumps(vals, sort_keys=True).encode()).hexdigest()[:16]


def load_cache():
    try:
        with open(CACHE, encoding='utf-8') as f:
            c = json.load(f)
        return c if c.get('version') == VERSION else {'version': VERSION, 'steps': {}}
    except (OSError, ValueError):
        return {'version': VERSION, 'steps': {}}


def save_cache(c):
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    tmp = CACHE + '.part'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(c, f, indent=0)
    os.replace(tmp, CACHE)


class Checker:
    """Compares files with their recorded state; remembers hashes by (path, size, time) within one run."""
    def __init__(self):
        self.memo = {}

    def same(self, k, rec):
        p = real(k)
        if rec == 'private':
            return True                       # never hashed; the step reads it each time it runs anyway
        try:
            st = os.stat(p)
        except OSError:
            return rec is None
        if os.path.isdir(p):
            return rec == 'dir'
        if not isinstance(rec, list):
            return False
        size, mt, h = rec
        if st.st_size != size:
            return False
        if st.st_mtime_ns == mt:
            return True
        if h is None:
            return False
        m = (k, st.st_size, st.st_mtime_ns)
        if m not in self.memo:
            self.memo[m] = sha256(p)
        return self.memo[m] == h

    def probe_same(self, k, rec):
        p = real(k)
        try:
            st = os.stat(p)
        except OSError:
            return rec['s'] == 'missing'
        if os.path.isdir(p):
            return rec['s'] == 'dir'
        if rec['s'] != 'file':
            return False
        return not rec.get('st') or (st.st_size == rec['sz'] and st.st_mtime_ns == rec['mt'])

    def why_run(self, step, rec, force=False):
        """None if the step can be skipped, else the reason it runs (plain words)."""
        if force:
            return 'forced'
        if step in ALWAYS:
            return 'always runs'
        if not rec:
            return 'no earlier run on file'
        if rec.get('volatile'):
            return 'used ' + ' / '.join(sorted({'the network' if v.startswith(('socket', 'urllib')) else 'a subprocess'
                                                for v in rec['volatile']})) + f' last time ({rec["volatile"][0]})'
        if rec.get('env') != env_hash():
            return 'settings or library versions changed'
        for k, h in rec['code'].items():
            if k == RUNNER:
                continue
            if not os.path.exists(real(k)) or sha256(real(k)) != h:
                return f'code changed: {os.path.basename(k)}'
        outs = rec.get('outputs', {})
        for k, s in outs.items():
            if not self.same(k, s):
                return f'its output changed since: {k}'
        for k, s in rec.get('inputs', {}).items():
            if not self.same(k, s) and not (k in outs and self.same(k, outs[k])):
                return f'input changed: {k}'
        for k, pr in rec.get('probes', {}).items():
            if not self.probe_same(k, pr) and not (k in outs and self.same(k, outs[k])):
                return f'file appeared, went or changed: {k}'
        for k, names in rec.get('lists', {}).items():
            if k in UNLISTED:
                continue
            try:
                now = sorted(os.listdir(real(k)))
            except OSError:
                now = None
            if now != names:
                new = sorted(set(now or []) - set(names or []))
                return f'folder changed: {k}' + (f' (new: {", ".join(new[:3])}{" ..." if len(new) > 3 else ""})' if new else '')
        return None


if __name__ == '__main__':
    if len(sys.argv) < 3:
        raise SystemExit('usage: py -I build/stepcache.py STEP.py TRACE.json [step args]')
    run_step(os.path.abspath(sys.argv[1]), sys.argv[2], sys.argv[3:])
