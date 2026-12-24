"""py tests/test_stepcache.py -- run_all.py skips a step only when nothing it used changed (build/stepcache.py).

A fake step in a temporary folder reads a file, globs a folder, checks whether a file exists, looks at another
file's time, reads and rewrites its own file and writes an output. After one traced run it must be skipped, and each
kind of change below must bring it back. Also: a step that runs a subprocess is never skipped, a failing step leaves
no trace, and the trace records what it should.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, '..', 'build')
sys.path.insert(0, BUILD)
import stepcache  # noqa: E402

STEP = r'''
import glob, json, os
D = {d!r}
a = open(os.path.join(D, 'a.csv')).read()
listed = sorted(os.path.basename(f) for f in glob.glob(os.path.join(D, 'raw', '*.txt')))
maybe = os.path.exists(os.path.join(D, 'maybe.txt'))
t = os.path.getmtime(os.path.join(D, 'stamp.txt'))
own = os.path.join(D, 'own.csv')
n = int(open(own).read()) if os.path.exists(own) else 0
open(own, 'w').write(str(max(n, 1)))           # idempotent: rewrites the same value
tmp = os.path.join(D, 'out.json.part')
json.dump(dict(a=a, listed=listed, maybe=maybe), open(tmp, 'w'))
os.replace(tmp, os.path.join(D, 'out.json'))
'''


def run(step, trace, ok=True):
    r = subprocess.run([sys.executable, '-I', os.path.join(BUILD, 'stepcache.py'), step, trace], capture_output=True, text=True)
    assert (r.returncode == 0) == ok, (r.returncode, r.stdout, r.stderr)
    return json.load(open(trace, encoding='utf-8')) if ok else None


def touch_later(p):
    st = os.stat(p)
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))


def main():
    D = tempfile.mkdtemp(prefix='stepcache_test_')
    try:
        os.makedirs(os.path.join(D, 'raw'))
        for f, s in (('a.csv', 'x,y\n1,2\n'), ('raw/one.txt', '1'), ('stamp.txt', 's')):
            open(os.path.join(D, f), 'w').write(s)
        step = os.path.join(D, 'fake_step.py')
        open(step, 'w').write(STEP.format(d=D))
        trace = os.path.join(D, 'trace.json')
        chk = stepcache.Checker()
        k = stepcache.key

        rec = run(step, trace)
        assert k(os.path.join(D, 'a.csv')) in rec['inputs'], rec['inputs']
        assert k(os.path.join(D, 'raw')) in rec['lists'] and rec['lists'][k(os.path.join(D, 'raw'))] == ['one.txt']
        assert rec['probes'][k(os.path.join(D, 'maybe.txt'))] == {'s': 'missing'}
        assert rec['probes'][k(os.path.join(D, 'stamp.txt'))].get('st') == 1
        assert k(os.path.join(D, 'out.json')) in rec['outputs'] and rec['outputs'][k(os.path.join(D, 'out.json.part'))] is None
        assert k(step) in rec['code'] and not rec['volatile']
        assert chk.why_run('fake', rec) is None, chk.why_run('fake', rec)

        # the step's own file (read, then rewritten): still as it left it, so still skipped
        rec = run(step, trace)
        assert chk.why_run('fake', rec) is None, chk.why_run('fake', rec)

        def expect(change, undo, words):
            change()
            why = chk.why_run('fake', rec)
            assert why and words in why, (words, why)
            undo()
            assert chk.why_run('fake', rec) is None, ('after undo', chk.why_run('fake', rec))

        a = os.path.join(D, 'a.csv')
        # same bytes, new time: not a change
        touch_later(a)
        assert chk.why_run('fake', rec) is None, chk.why_run('fake', rec)
        old = open(a).read()
        expect(lambda: open(a, 'w').write('x,y\n1,3\n'), lambda: open(a, 'w').write(old), 'input changed')
        new_txt = os.path.join(D, 'raw', 'two.txt')
        expect(lambda: open(new_txt, 'w').write('2'), lambda: os.remove(new_txt), 'folder changed')
        maybe = os.path.join(D, 'maybe.txt')
        expect(lambda: open(maybe, 'w').write('m'), lambda: os.remove(maybe), 'appeared')
        stamp = os.path.join(D, 'stamp.txt')
        st0 = os.stat(stamp)
        expect(lambda: touch_later(stamp), lambda: os.utime(stamp, ns=(st0.st_atime_ns, st0.st_mtime_ns)), 'appeared, went or changed')
        out = os.path.join(D, 'out.json')
        body = open(out).read()
        expect(lambda: open(out, 'w').write('{}'), lambda: open(out, 'w').write(body), 'output changed')
        expect(lambda: os.remove(out), lambda: open(out, 'w').write(body), 'output changed')
        own = os.path.join(D, 'own.csv')
        expect(lambda: open(own, 'w').write('7'), lambda: open(own, 'w').write('1'), 'changed')
        src = open(step).read()
        expect(lambda: open(step, 'w').write(src + '\n# edit\n'), lambda: open(step, 'w').write(src), 'code changed')
        # a new file in build/ (a new step) is not a change for the others: imports are in the code hash
        extra = os.path.join(BUILD, 'zz_stepcache_test_tmp.py')
        rec['lists'][stepcache.key(BUILD)] = sorted(os.listdir(BUILD))
        open(extra, 'w').write('')
        try:
            assert chk.why_run('fake', rec) is None, chk.why_run('fake', rec)
        finally:
            os.remove(extra)
        assert chk.why_run('fake', rec, force=True) == 'forced'
        assert chk.why_run('sweat', rec) == 'always runs'

        # a subprocess makes the step volatile: it runs every time
        open(step, 'w').write(src + '\nimport subprocess, sys\nsubprocess.run([sys.executable, "-c", "pass"])\n')
        rec2 = run(step, trace)
        assert any(v.startswith('subprocess.Popen') for v in rec2['volatile']), rec2['volatile']
        assert 'subprocess' in chk.why_run('fake', rec2)

        # platform's Windows-version query ('ver' through the shell) is not a reason to rerun
        open(step, 'w').write(src + '\nimport platform\nplatform._syscmd_ver()\n')
        assert not run(step, trace)['volatile']

        # a failing step: non-zero exit, no trace written
        os.remove(trace)
        open(step, 'w').write(src + '\nraise SystemExit("boom")\n')
        run(step, trace, ok=False)
        assert not os.path.exists(trace)
        open(step, 'w').write(src + '\nimport sys\nsys.exit(0)\n')
        assert run(step, trace)['outputs']                    # exit 0 from inside the step still counts as success
    finally:
        time.sleep(0.2)
        shutil.rmtree(D, ignore_errors=True)
    print('stepcache ok')


if __name__ == '__main__':
    main()
