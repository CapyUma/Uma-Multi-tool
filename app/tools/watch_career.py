"""Watch the UmaLadder Companion and the converter while a career is played (read-only; prints one line per event)."""
import os, sys, time, glob, subprocess, json
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
if sys.stdout is not None: sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)
import uma_multitool as vc

LOGDIR = os.path.join(os.path.dirname(vc.DEF_COMPANION), 'logs')


def running(name):
    try:
        out = subprocess.run(['tasklist', '/FI', f'IMAGENAME eq {name}', '/NH'], capture_output=True, text=True,
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stdout
        return name.lower() in out.lower()
    except Exception:
        return None


def log_file():
    fs = sorted(glob.glob(os.path.join(LOGDIR, 'companion-*.log')), key=os.path.getmtime)
    return fs[-1] if fs else None


app_up, cur, sig, turn = None, None, None, None
lf = log_file(); pos = os.path.getsize(lf) if lf else 0
print(f'watching {vc.DEF_COMPANION}; current career: {vc.current_career() or "none"}')
while True:
    try:
        up = running('umaladder-companion.exe')
        if up != app_up:
            print(f'{time.strftime("%H:%M:%S")} companion app {"RUNNING" if up else "not running"}'); app_up = up
        c = vc.current_career()
        if c != cur:
            print(f'{time.strftime("%H:%M:%S")} career in progress: {os.path.basename(c) if c else "none (newest log is finished)"}')
            cur = c; sig = None
        if c:
            s = (os.path.getmtime(c), os.path.getsize(c))
            if s != sig:
                sig = s
                rec = vc.read_current(c)
                key = rec and (rec.get('turn'), tuple(rec['stats']), tuple(rec['skills']), rec.get('mood'))
                if rec and key != turn:
                    turn = key
                    try:
                        d = vc.to_umalator(rec); ok = f"converter OK ({d['strategy']}, {d['distanceAptitude']}/{d['surfaceAptitude']}/{d['strategyAptitude']}, mood {d['mood']})"
                    except Exception as ex:
                        ok = f'CONVERTER ERROR: {ex!r}'
                    name, ep, _ = vc.outfit_info(rec['card'])
                    print(f"{time.strftime('%H:%M:%S')} {name} {ep} turn {rec.get('turn')}: {'/'.join(map(str, rec['stats']))}, "
                          f"{len(rec['skills'])} skills, {rec.get('skill_points', '?')} SP - {ok}  [{os.path.basename(c)}]")
        nl = log_file()
        if nl != lf: lf, pos = nl, 0
        if lf and os.path.getsize(lf) > pos:
            with open(lf, encoding='utf-8', errors='replace') as f:
                f.seek(pos); new = f.read(); pos = f.tell()
            for line in new.splitlines():
                if any(w in line.lower() for w in ('error', 'panic', 'fail', 'exception')):
                    print(f'{time.strftime("%H:%M:%S")} companion log: {line.strip()[:200]}')
    except Exception as ex:
        print(f'{time.strftime("%H:%M:%S")} watcher error: {ex!r}')
    time.sleep(2)
