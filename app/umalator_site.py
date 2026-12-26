"""Results from the umalator websites, read from the sites themselves (nothing is simulated here).

* umalator (alpha123.github.io/uma-tools/umalator-global): Skill table (L per skill), Compare, Stamina calculator
* Kachi Dev's umalator (kachi-dev.github.io/uma-tools/umalator-global): Compare, which also gives survival rates

A hidden Microsoft Edge opens the site with a share link (uma, race, settings), presses RUN and keeps a copy of the
results the site's simulation workers send to the page. Edge runs in a private
window without the Windows account, and its profile (in Windows' temporary folder, never in the app's) is deleted afterwards.
"""
import atexit, os, json, re, shutil, tempfile, time, subprocess, urllib.request, itertools, threading

APP = os.path.dirname(os.path.abspath(__file__))
EDGE_PATHS = [r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe', r'C:\Program Files\Microsoft\Edge\Application\msedge.exe']
EDGE_DIR = os.path.join(tempfile.gettempdir(), 'uma-multitool-edge')            # one folder per run
CHART_ROUNDS = 5    # each umalator worker reports its Skill table results 5 times (more samples each round; workers given no skills report too)

# runs in the page before its own scripts: copies what the simulation workers send to the page (Maps / typed arrays
# turned into plain JSON, long per-frame arrays reduced to the numbers the sites show)
HOOK = r"""(() => {
  const W = window.Worker;
  window.__sim = {sent: 0, recv: 0, chart: {}, compare: null, ncompare: 0, hpcalc: null, done: false};
  const arr = a => Array.from(a || []);
  const ent = m => m && m.forEach ? Array.from(m.entries()).map(([k, v]) => [k, arr(v).map(arr)]) : [];
  const run = r => !r ? null : {
    finish: arr(r.t).map(a => { a = arr(a); return a.length ? a[a.length - 1] : null; }),
    top: arr(r.v).map(a => arr(a).reduce((x, y) => Math.max(x, y), 0)),
    sdly: arr(r.sdly), dh: arr(r.dh), sk: arr(r.sk).map(ent)};
  const runs = d => d ? {nspurt: d.nspurt, minrun: run(d.minrun), maxrun: run(d.maxrun), meanrun: run(d.meanrun), medianrun: run(d.medianrun)} : null;
  // The umalator's worker knows in which races each skill activated but doesn't send it: its own script is loaded with one more call,
  // made after every race that counts (nothing it calculates changes). If the script isn't recognised any more it runs as it is, without rates.
  const PRE = `(() => { let A = [{}, {}]; const pm = self.postMessage.bind(self);
    self.__race = sk => { for (const i of [0, 1]) for (const id of sk[i].keys()) A[i][id] = (A[i][id] || 0) + 1; };
    self.postMessage = (m, ...r) => { if (m && m.type === 'chart') m.acts = A[1]; else if (m && m.type === 'compare') { m.acts = A; A = [{}, {}]; } return pm(m, ...r); };
  })();\n`;
  const RACE = /([\w$]+)\.sk\[1\]=new Map\(([\w$]+)\),\2\.clear\(\),\1\.sk\[0\]=new Map\(([\w$]+)\),\3\.clear\(\),[^;{}]*;else\{/g;
  const counting = {};
  const script = url => {
    if (!location.pathname.startsWith('/uma-tools/') || location.hostname !== 'alpha123.github.io') return url;
    if (!(url in counting)) {
      counting[url] = url;
      try {
        const x = new XMLHttpRequest(); x.open('GET', url, false); x.send();
        if (x.status === 200 && (x.responseText.match(RACE) || []).length === 1)
          counting[url] = URL.createObjectURL(new Blob([PRE + x.responseText.replace(RACE, (m, d) => m + `self.__race(${d}.sk),`)], {type: 'text/javascript'}));
      } catch (err) {}
      window.__sim.acts = counting[url] !== url;
    }
    return counting[url];
  };
  function Hooked(url, opts) {
    url = script(String(url));
    const w = new W(url, opts), pm = w.postMessage.bind(w); window.__sim.worker = url;
    w.postMessage = (m, ...r) => {
      if (m && m.msg === 'compare' && window.__sim.grab === true) { window.__sim.grab = structuredClone(m.data); return; }   // removals: only its settings
      if (m && m.msg === 'chart' && m.data && m.data.skills) window.__sim.sent++; return pm(m, ...r); };
    w.addEventListener('error', e => { window.__sim.crash = String(e.message || 'the simulation stopped'); });      // (used for Kachi Dev)
    w.addEventListener('message', e => {
      const d = e.data || {}, S = window.__sim;
      try {
        if (d.type === 'chart' && d.results) {
          S.recv++; d.results.forEach((v, k) => { S.chart[k] = {mean: v.mean, median: v.median, min: v.min, max: v.max, act: d.acts ? (d.acts[k] || 0) / v.results.length : null, n: v.results.length}; });
        } else if (d.type === 'compare' && d.results) {
          const r = d.results, st = r.staminaStats;
          S.ncompare++;
          S.compare = {results: arr(r.results), runData: runs(r.runData),
                       stamina: st ? {uma1: {survival: st.uma1.staminaSurvivalRate, spurt: st.uma1.fullSpurtRate},
                                      uma2: {survival: st.uma2.staminaSurvivalRate, spurt: st.uma2.fullSpurtRate}} : null};
        } else if (d.type === 'compare-complete') {
          S.done = true;
        } else if (d.type === 'hpcalc' && d.results) {
          const r = d.results;
          S.hpcalc = {remainingHp: arr(r.results.remainingHp), requiredHp: arr(r.results.requiredHp),
                      downhillSave: arr(r.results.downhillSave), nspurt: r.runData ? r.runData.nspurt : null};
        }
      } catch (err) { S.error = String(err); }
    });
    return w;
  }
  Hooked.prototype = W.prototype; window.Worker = Hooked;
  // the uma against itself without one skill, for each of these skills: the site's own compare, several at once
  window.__removals = ids => {
    const S = window.__sim, d = S.grab, q = ids.slice(); S.rem = {};
    for (let i = Math.min(q.length, 8, Math.max(2, (navigator.hardwareConcurrency || 4) - 2)); i > 0; --i) {
      const w = new W(S.worker); let id = null;
      const next = () => {
        id = q.shift(); if (id === undefined) { w.terminate(); return; }
        const skills = new Map([...d.uma1.skills].filter(([g, x]) => x !== id));
        if (skills.size !== d.uma1.skills.size - 1) { S.error = 'skill ' + id + ' is not on the uma'; return; }
        w.postMessage({msg: 'compare', data: {...d, uma2: {...d.uma2, skills}}});
      };
      w.onmessage = e => {
        const r = e.data.type === 'compare' && Array.from(e.data.results.results);
        if (r && r.length >= d.nsamples) { S.rem[id] = {results: r, act: e.data.acts ? (e.data.acts[0][id] || 0) / r.length : null}; next(); }            // (shorter ones are the site's first quick rounds)
      };
      w.onerror = e => { S.error = String(e.message || 'the simulation stopped'); };
      next();
    }
  };
})();"""


def _running(pid):
    import ctypes
    k = ctypes.windll.kernel32; k.OpenProcess.restype = ctypes.c_void_p; h = k.OpenProcess(0x1000, False, pid)            # only asks whether it runs
    if not h: return False
    code = ctypes.c_ulong(); k.GetExitCodeProcess(ctypes.c_void_p(h), ctypes.byref(code)); k.CloseHandle(ctypes.c_void_p(h)); return code.value == 259


def clean_up():
    """delete the profiles of runs that couldn't do it themselves (the app or the computer was stopped), also where older versions kept them"""
    for base in (EDGE_DIR, os.path.join(APP, 'output', 'edge')):
        try: names = os.listdir(base)
        except OSError: continue
        for n in names:
            m = re.fullmatch(r'run-(\d+)-\d+', n)
            if m and not _running(int(m[1])): shutil.rmtree(os.path.join(base, n), ignore_errors=True)
        try: os.rmdir(base)                                 # only if nothing is left in it
        except OSError: pass


class Browser:
    def __init__(self, base):
        import websocket
        edge = next((p for p in EDGE_PATHS if os.path.exists(p)), None)
        if not edge: raise RuntimeError('Microsoft Edge not found')
        # each run gets its own Edge profile folder and port, so two runs at once (e.g. two windows) don't collide
        import socket
        with socket.socket() as so: so.bind(('127.0.0.1', 0)); self.port = so.getsockname()[1]
        base = os.path.join(base, f'run-{os.getpid()}-{self.port}'); self.base = base
        for d in ('profile', 'tmp'): os.makedirs(os.path.join(base, d), exist_ok=True)
        env = dict(os.environ, TEMP=os.path.join(base, 'tmp'), TMP=os.path.join(base, 'tmp'))
        args = [edge, '--headless=new', f'--remote-debugging-port={self.port}', f'--user-data-dir={os.path.join(base, "profile")}',
                f'--disk-cache-dir={os.path.join(base, "cache")}', f'--crash-dumps-dir={os.path.join(base, "crash")}',
                '--inprivate', '--disable-features=msImplicitSignin,msEdgeImplicitSignin',       # else Edge signs in to the Windows account and copies its history
                '--no-first-run', '--no-default-browser-check', '--disable-crash-reporter', '--disable-breakpad',
                '--disable-sync', '--disable-extensions', '--disable-background-networking', '--disable-component-update',
                '--window-size=1600,1200', 'about:blank']
        self.proc = subprocess.Popen(args, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        atexit.register(self.close)                         # the app is closed during a run
        page = None
        for _ in range(60):
            try:
                page = next(t for t in json.load(urllib.request.urlopen(f'http://127.0.0.1:{self.port}/json')) if t['type'] == 'page'); break
            except Exception: time.sleep(0.5)
        if not page: self.close(); raise RuntimeError('could not start Edge')
        self.ws = websocket.create_connection(page['webSocketDebuggerUrl'], timeout=120, suppress_origin=True)
        self.ids = itertools.count(1)
        for m in ('Page.enable', 'Runtime.enable'): self.cmd(m)
        self.cmd('Page.addScriptToEvaluateOnNewDocument', source=HOOK)

    def cmd(self, method, **params):
        i = next(self.ids); self.ws.send(json.dumps({'id': i, 'method': method, 'params': params}))
        while True:
            m = json.loads(self.ws.recv())
            if m.get('id') == i:
                if 'error' in m: raise RuntimeError(f"{method}: {m['error']}")
                return m.get('result', {})

    def js(self, expr):
        r = self.cmd('Runtime.evaluate', expression=expr, awaitPromise=True, returnByValue=True)
        if 'exceptionDetails' in r: raise RuntimeError(json.dumps(r['exceptionDetails'])[:300])
        return r.get('result', {}).get('value')

    def open(self, url, what):
        # a link that differs only after '#' would not reload the page (old results and settings would stay): go via a blank page
        self.cmd('Page.navigate', url='about:blank')
        t0 = time.time()
        while self.js("location.href") != 'about:blank' and time.time() - t0 < 10: time.sleep(0.2)
        self.cmd('Page.navigate', url=url)
        t0 = time.time()
        while not self.js("!!document.querySelector('#run') && !!window.__sim"):
            _check()
            if time.time() - t0 > 90: raise RuntimeError(f'{what} did not load')
            time.sleep(0.5)
        time.sleep(1.5); _check()                                 # let it read the settings from the link

    def close(self):
        try: self.cmd('Browser.close')
        except Exception: pass
        try: self.proc.wait(10)
        except Exception: self.proc.kill()
        atexit.unregister(self.close)                   # then this run's own profile folder only
        for _ in range(10):
            try: shutil.rmtree(self.base); break
            except FileNotFoundError: break
            except Exception: time.sleep(0.5)


_LOCK = threading.Lock()

# Cancel: every run started before cancel() stops at its next check (about a second), and its Edge is closed
CANCELLED = 'Cancelled'
_CANCEL_AT = 0.0
_TL = threading.local()


class Cancelled(Exception):
    def __init__(self): super().__init__(CANCELLED)


def cancel():
    """stop all simulations running or waiting now (runs started afterwards aren't affected)"""
    global _CANCEL_AT
    _CANCEL_AT = time.time()


def busy():
    """a simulation is running (or waiting for the browser)"""
    return _LOCK.locked()


def _mark():
    if not hasattr(_TL, 'start'): _TL.start = time.time()          # when this worker thread's first run began


def _check():
    if getattr(_TL, 'start', None) is not None and _CANCEL_AT >= _TL.start: raise Cancelled()


def _wait(b, ready, progress, log, what, timeout=600):
    t0 = time.time(); last = None
    while True:
        _check()
        st = b.js('window.__sim')
        if st.get('error'): raise RuntimeError(f'{what}: {st["error"]}')
        if ready(st): return st
        p = progress(st)
        if p != last: last = p; log(f'{what}... {p}')
        if time.time() - t0 > timeout: raise RuntimeError(f'{what} took too long')
        time.sleep(1)


class Session:
    """one hidden Edge kept open for several runs: with Session(log) as s: s.job('chart', url)"""
    def __init__(self, log=print):
        self.log = log; self.b = None

    def __enter__(self):
        _mark()
        while not _LOCK.acquire(timeout=0.5): _check()        # another run has the browser: wait (or be cancelled)
        try:
            _check(); self.b = Browser(EDGE_DIR)
        except BaseException: _LOCK.release(); raise
        return self

    def __exit__(self, *exc):
        try: self.b.close()
        finally: _LOCK.release()

    def kachi(self, url, extra=None):
        """Kachi Dev's compare, or dict(failed = why) if it can't be used: it is only a cross-check and is older than the game, so whatever goes wrong
        there (site down, simulator crashed on a skill it can't read, no progress) must not stop or lose the other results"""
        b = self.b; n = int((extra or {}).get('n') or 100); quiet = 60 + n / 20          # seconds without progress (100 races take 1 or 2)
        try:
            self.log('Opening Kachi Dev...'); b.open(url, 'Kachi Dev'); b.js("document.querySelector('#run').click()"); t0 = time.time(); last = None
            while True:
                _check(); s = b.js('window.__sim'); done = len(s['compare']['results']) if s['compare'] else 0
                if s['done'] and s['compare'] and s['compare']['stamina']: return s['compare']
                if s.get('crash') or s.get('error'): raise RuntimeError(f"its simulator stopped with an error: {s.get('crash') or s['error']}")
                now = (done, s['ncompare'], s['done'])
                if now != last: last = now; t0 = time.time(); self.log(f'Comparing on Kachi Dev... {done} / {n} races')
                if time.time() - t0 > quiet: raise RuntimeError(f'no progress for {quiet:.0f} seconds')
                time.sleep(0.5)
        except Cancelled: raise
        except Exception as e: self.log('Kachi Dev failed: skipped'); return dict(failed=str(e))

    def job(self, kind, url, extra=None):
        """kind 'chart' | 'compare' | 'stamina' | 'kachi' (see kachi: never fails); extra: n = number of races, force = force full spurt, label"""
        _check()
        if kind == 'kachi': return self.kachi(url, extra)
        b, log = self.b, self.log; extra = extra or {}
        site = 'the umalator'
        if extra.get('label'): site += f" ({extra['label']})"
        log(f'Opening {site}...'); b.open(url, site)
        if kind == 'stamina' and 'force' in extra:        # "Force full spurt" is not part of the link
            b.js(f"(() => {{ const c = document.querySelector('#stacalcForceMaxSpurt'); if (c && c.checked !== {str(bool(extra['force'])).lower()}) c.click(); }})()")
            time.sleep(0.5)
        b.js("document.querySelector('#run').click()")
        n = int(extra.get('n') or 100)                   # number of races (the link's nsamples)
        if kind == 'chart':
            return _wait(b, lambda s: s['sent'] and s['recv'] >= s['sent'] * CHART_ROUNDS,
                         lambda s: f"{int(100 * s['recv'] / max(1, s['sent'] * CHART_ROUNDS))}%", log, f'Simulating on {site}', 600)['chart']
        if kind == 'compare':
            return _wait(b, lambda s: s['compare'] and len(s['compare']['results']) >= n,
                         lambda s: f"{len(s['compare']['results']) if s['compare'] else 0} / {n} races", log, f'Comparing on {site}')['compare']
        if kind == 'stamina':
            return _wait(b, lambda s: s['hpcalc'] and len(s['hpcalc']['remainingHp']) >= n,
                         lambda s: f"{len(s['hpcalc']['remainingHp']) if s['hpcalc'] else 0} / {n} races", log, f'Stamina calculator on {site}')['hpcalc']
        raise ValueError(kind)


    def removals(self, url, sids):
        """url: compare link of an uma against itself. -> {skill id: dict(results = the uma vs the uma without that skill, act = share of the races in
        which the skill activated, None if not known)}, the same numbers as one
        compare link per skill, but in one page and several at a time (one worker per free processor core, at most 8)"""
        _check(); b, log = self.b, self.log; log('Opening the umalator...'); b.open(url, 'the umalator')
        b.js("window.__sim.grab = true; document.querySelector('#run').click()"); t0 = time.time()
        while b.js("window.__sim.grab === true"):
            _check()
            if time.time() - t0 > 20: raise RuntimeError('the umalator did not start a compare (the site may have changed)')
            time.sleep(0.1)
        b.js(f"window.__removals({json.dumps([str(x) for x in sids])})"); done = -1; t0 = time.time()
        while True:
            _check(); err, n = b.js("[window.__sim.error || null, Object.keys(window.__sim.rem).length]")
            if err: raise RuntimeError(err)
            if n != done: done = n; t0 = time.time(); log(f'Simulating the uma without each skill: {n} / {len(sids)}')
            if n >= len(sids): return b.js("window.__sim.rem")
            if time.time() - t0 > 300: raise RuntimeError('the umalator stopped answering')
            time.sleep(0.2)


def session(jobs, log=print):
    """jobs = [(kind, url, extra dict)]. One Edge for all of them. -> list of results in the same order"""
    with Session(log) as s:
        return [s.job(kind, url, extra) for kind, url, extra in jobs]


def run(url, log=print, timeout=600):
    """Skill table results for a chartMode 'selected' link -> {skill id: dict(mean, median, min, max) in L, act = share of its n simulated
    races in which it activated (None if the site's script wasn't recognised)}"""
    return session([('chart', url, None)], log)[0]
