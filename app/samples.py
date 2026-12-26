"""Sample veterans: builds other players used in a Champions Meeting, drawn at random from hakuraku.moe UmaLogs and shown at the top of
the veteran list. In the list until the app closes; every draw is also kept in output\\saved_samples.json (Saved samples...).

How samples are drawn
  * individual win rate = team win rate x the uma's share of its team's wins = its own wins / races; the filter uses it after the debuffer
    penalty (cm_builds.penalty: debuffers, sacrificial runaways and inactive teammates), the label shows it without
  * the list of teams is sorted by win rate: SPREAD pages spread over all of it are read (all pages if there are fewer), more only if they
    don't have enough umas
  * every player gives one uma before anyone gives a second one; an uma that is in several teams counts with one of them, chosen at random
Import umalator JSON: umas copied with an umalator's export button, as sets too.
Import from replay: the runners of a race saved by the Horse ACT plugin (both of its file layouts) as one set of samples.
"""
import concurrent.futures, datetime, json, os, queue, random, re, threading, time, urllib.parse, uuid
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

import cm_builds as cb
import uma_multitool as vc
from inherit_tab import SearchBox

FILE = os.path.join(vc.APP, 'output', 'saved_samples.json')
GUIDE = os.path.join(vc.APP, 'data', 'guide_samples.json')         # sample builds that come with the app; each set is added to the saved samples once
ADDED = os.path.join(vc.APP, 'output', 'guide_samples_added.json')
SHORT = {'Oonige': 'Rw', 'Nige': 'Fr', 'Senkou': 'Pc', 'Sasi': 'Ls', 'Oikomi': 'Ec'}
SPREAD, MOST = 12, 40                             # pages of teams read at first / at most for one choice of character and style
MAX_N = 200


# ---------- drawing
def pct(x): return f'{100 * x:.1f}%'


def ordinal(n): return f"{n}{'th' if n % 100 in (11, 12, 13) else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def default_label(rec):
    if rec.get('json'): return 'from JSON'
    if rec.get('place'): return f"{rec['trainer'] or 'NPC'} ({ordinal(rec['place'])})"
    return f"Ind {pct(rec['own'])} / Team {pct(rec['team'])}" + (' debuffer' if rec.get('debuffer') else '')


def status(rec):
    """CM24 Pc Narita Brian (BLAZE) Sample 1.2 (second uma of the first draw), Replay Pc Narita Brian (BLAZE) (Trainer Name)"""
    uma = f"{SHORT[vc.default_strategy(rec)]} {vc.uma_name(rec['card'])}"
    if rec.get('place'): return f"Replay {uma} ({rec['trainer'] or 'NPC'})"
    if rec.get('json'): return f'JSON {uma}'
    return f"{vc.event_tag(rec['cm'])} {uma} Sample {rec.get('code', '')}".rstrip()


def number(s, no):
    """a drawn set gets its number, its umas 1.1, 1.2, ..."""
    s['no'] = no
    for i, r in enumerate(s['samples'], 1): r['code'] = f'{no}.{i}'


def aptitudes(rec):
    """umalator JSON with the aptitudes for the course of its CM or replay"""
    return vc.to_umalator(rec, *vc.course_aptitudes(rec.get('course') or (vc.cm_list().get(rec['cm']) or {}).get('courseId') or 0))


def item(rec): return 'veteran', rec, f"<sample {rec['sample']}>"


def to_rec(e, cm):
    """an uma of a UmaLogs team as a veteran of the list. Known aptitudes: distance, surface and style of the CM's race; the others are the outfit's own"""
    m = e['uma']; run = m['racingStyle']; style = 1 if run == 5 else run; no = {v: k for k, v in vc.APT.items()}
    proper = {k: v if isinstance(v, int) else no.get(v, 1) for k, v in zip(vc.PROPER_KEYS, vc.outfit_info(m['card'])[2] or [1] * 10)}
    d, s = vc.course_aptitudes((vc.cm_list().get(cm) or {}).get('courseId') or 0); dist, surf, sty = (no.get(a, 1) for a in m['aptitudes'])
    if d: proper[vc.PROPER_KEYS[vc.DIST.index(d)]] = dist; proper['GroundTurf' if s == 'turf' else 'GroundDirt'] = surf
    proper[vc.PROPER_KEYS[3 + style]] = sty
    ranks = cb.tables().get('ranks') or {}
    rec = dict(card=m['card'], stats=list(m['stats']), style=style, proper=proper, skills=[(x[0], x[1]) for x in m['skills']], rarity=None, mood=None,
               score=m['score'], rank=max((r for r, least in ranks.items() if least <= m['score']), default=None), created=None, source='hakuraku sample',
               sample=uuid.uuid4().hex, build=m['id'], cm=cm, own=e['own'], adj=e['adj'], team=e['team'], debuffer=e['role'] == 'debuffer',
               drawn=time.strftime('%Y-%m-%d %H:%M'))
    return dict(rec, label=default_label(rec))


class Pool:
    """the umas read so far for a UmaLog, character and style (None = any)"""
    def __init__(self, sid, card, style):
        self.sid, self.card, self.no = sid, card, style and cb.STYLE_NO[style]; self.total = None; self.read = {}; self.seen = set(); self.entries = []

    def get(self, p):
        slot = {}
        if self.card: slot.update(card=self.card, chara=self.card // 100)
        if self.no: slot['style'] = self.no
        q = urllib.parse.quote(json.dumps([slot, {}, {}], separators=(',', ':')))
        return cb._get(f'/api/simdata/snapshots/{urllib.parse.quote(self.sid)}/teams?slots={q}&players=all&sort=raw&limit={cb.PAGE}&offset={p * cb.PAGE}')

    def add(self, p, d):
        ts = d.get('teams') or []; self.total = d.get('totalTeams') or 0; self.read[p] = ts[0]['wins'] / ts[0]['n'] if ts and ts[0].get('n') else 0
        for t in ts:
            if t['id'] in self.seen or not t.get('n'): continue
            self.seen.add(t['id']); rs = cb.roles(t)
            for i, (m, own) in enumerate(zip(t['members'], t['memberWins'])):
                if (self.card and m['card'] != self.card) or (self.no and m['style'] != self.no) or m.get('racingStyle') not in range(1, 6): continue
                r = own / t['n']; keep = {k: m[k] for k in ('id', 'card', 'stats', 'style', 'racingStyle', 'skills', 'score', 'aptitudes')}
                self.entries.append(dict(player=t['owner']['id'], uma=keep, own=r, adj=r * cb.penalty(*cb.counts(rs, i)), team=t['wins'] / t['n'], role=rs[i]))

    def fetch(self, ps, log):
        with concurrent.futures.ThreadPoolExecutor(4) as ex:             # gently: hakuraku limits requests
            for p, d in zip(ps, ex.map(self.get, ps)): self.add(p, d); log(f'Samples: {len(self.read)} pages of teams read')

    def left(self, cutoff):
        """pages not read yet that can have an uma good enough: the teams are sorted by win rate, and no uma wins more than its team"""
        low = min((p for p, best in self.read.items() if best < (cutoff or 0)), default=None)
        return [p for p in range(-(-self.total // cb.PAGE)) if p not in self.read and (low is None or p < low)]

    def players(self, cutoff, have):
        """{player: {uma id: its teams}} of the umas that pass the filter and aren't in the list yet"""
        out = {}
        for e in self.entries:
            if e['uma']['id'] not in have and (cutoff is None or e['adj'] >= cutoff): out.setdefault(e['player'], {}).setdefault(e['uma']['id'], []).append(e)
        return out


_POOL = None


def draw(cm, n, card=None, style=None, cutoff=None, have=(), log=lambda m: None):
    """up to n random umas of a CM as veterans. cutoff: least individual win rate with debuffer penalty (0-1), have: uma ids to leave out.
    LookupError: no UmaLog, or no such uma"""
    global _POOL
    log('Samples: looking up the CM'); sid = vc._umalog_snapshot(cm)['snapshotId']; P = _POOL
    if not P or (P.sid, P.card, P.no) != (sid, card, style and cb.STYLE_NO[style]): P = Pool(sid, card, style); P.add(0, P.get(0)); _POOL = P
    size = lambda: sum(map(len, P.players(cutoff, have).values()))
    spread = lambda ps, k: ps if len(ps) <= k else [random.choice(ps[i * len(ps) // k:(i + 1) * len(ps) // k]) for i in range(k)]
    if len(P.read) < SPREAD: P.fetch(spread(P.left(None), SPREAD - len(P.read)), log)
    while size() < n and len(P.read) < MOST and P.left(cutoff): P.fetch(spread(P.left(cutoff), 8), log)
    by = P.players(cutoff, have); out = []
    while by and len(out) < n:
        for p in random.sample(list(by), len(by)):
            if len(out) == n: break
            out.append(to_rec(random.choice(by[p].pop(random.choice(list(by[p])))), cm))
            if not by[p]: del by[p]
    if not out:
        raise LookupError(f'No {"more " if have else ""}umas in the UmaLogs of {vc.event_tag(cm)} match these filters' + (' (those already in the list are left out).' if have else '.'))
    return out


# ---------- replays
def _plain(d):
    """keys of either file layout ('finishOrder', 'FinishOrder', '_raceParam', '<RaceHorse>k__BackingField') in lower case without the extras"""
    return {re.sub(r'^<(.*)>k__BackingField$', r'\1', k).lstrip('_').lower(): v for k, v in d.items()}


def read_replay(path):
    """-> (set of samples, number of runners left out). Left out: NPCs without an outfit (no character data the umalator could use). ValueError: not a race replay"""
    try:
        with open(path, encoding='utf-8-sig') as f: d = _plain(json.load(f))
        course = _plain(d['racecourseset'])['id']; horses = sorted(map(_plain, d['racehorse']), key=lambda h: h['finishorder']); out = []
        for h in horses:
            r = h['responsehorsedata']
            if not r.get('card_id'): continue
            rec = dict(card=r['card_id'], stats=[r[k] for k in ('speed', 'stamina', 'pow', 'guts', 'wiz')], style=r['running_style'], proper={k: r[v] for k, v in vc.SNAKE.items()},
                       skills=[(s['skill_id'], s.get('level', 1)) for s in r['skill_array']], rarity=r.get('rarity'), mood=None, score=_plain(h.get('trainedcharadata') or {}).get('rankscore'),
                       rank=r.get('final_grade'), created=None, source='replay', talent=r.get('talent_level'), sample=uuid.uuid4().hex, build='', cm=None, course=course, own=None, adj=None,
                       team=None, place=h['finishorder'] + 1, trainer=r.get('trainer_name') or '', drawn=time.strftime('%Y-%m-%d %H:%M'))
            out.append(dict(rec, label=default_label(rec)))
        first = horses[0]; c = vc.courses().get(course) or {}
        where = f"{c['track']} {c['distance']} m {'turf' if c['surface'] == 1 else 'dirt'}" if c else f'course {course}'
        title = f"Replay {datetime.date.fromtimestamp(os.path.getmtime(path))}: {where}, {d.get('racetype')}, 1st {first['charaname']} {first['finishtimeraw']:.2f} s"
        key = f"{d.get('randomseed')}|{course}|" + ','.join(f"{h['finishtimeraw']:.4f}" for h in horses)          # the same race, also from a copy of the file
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as e: raise ValueError(f'{os.path.basename(path)}: not a race replay ({type(e).__name__})')
    return dict(when=time.strftime('%Y-%m-%d %H:%M'), cm=None, title=title, label='', replay=key, runners=len(out), samples=out), len(horses) - len(out)


# ---------- umalator JSON
def read_json(text, course):
    """umas exported by an umalator (alpha123's or Kachi Dev's copy button: one JSON object; several in a list or one after the other work too) -> (sets of samples, what was left out).
    The JSON has the aptitudes for one race only: they are taken for the distance and surface of course; the others are the outfit's own. ValueError: why it can't be used"""
    found = []; dec = json.JSONDecoder(); i = 0; text = text.strip().lstrip('\ufeff')
    try:
        while i < len(text):
            x, i = dec.raw_decode(text, i); found += x if isinstance(x, list) else [x]
            while i < len(text) and text[i] in ' \r\n\t,;': i += 1
    except (ValueError, RecursionError): raise ValueError('This is not JSON. In the umalator, press the copy button of the uma, then paste it here.')
    if not found or not all(isinstance(x, dict) and 'skills' in x and 'speed' in x for x in found): raise ValueError('This JSON is not an uma of the umalator: it needs stats, a running style and skills.')
    no = {v: k for k, v in vc.APT.items()}; STY = {'Oonige': 1, 'Nige': 1, 'Senkou': 2, 'Sasi': 3, 'Oikomi': 4}; d, surf = vc.course_aptitudes(course or 0); db = vc.skills_db(); out = []; notes = []
    for x in found:
        o = str(x.get('outfitId') or '')
        if not o: raise ValueError('No uma is chosen in this JSON (outfitId is empty). Choose the character in the umalator and copy it again.')
        if o not in vc.OUTFITS: raise ValueError(f'The app does not know the uma with outfit ID {o[:12]} yet.' + ' Try the update button for skill, uma and CM lists.')
        if x.get('strategy') not in STY: raise ValueError(f"Unknown running style: {str(x.get('strategy'))[:20]}.")
        try:
            stats = [max(1, min(2000, int(x[k]))) for k in ('speed', 'stamina', 'power', 'guts', 'wisdom')]; lv = max(1, min(6, int(x.get('uniqueLv') or 1))); ids = list(dict.fromkeys(str(s).split('-')[0] for s in x['skills']))
        except (KeyError, TypeError, ValueError, OverflowError): raise ValueError('A stat or the skills of this JSON are missing or not numbers.')
        known = [s for s in ids if s.isdigit() and s in db]
        if len(known) < len(ids): notes.append(f"{vc.uma_name(int(o))}: {len(ids) - len(known)} unknown skill{'s' * (len(ids) - len(known) > 1)} left out")
        sty = STY[x['strategy']]; proper = {k: v if isinstance(v, int) else no.get(v, 1) for k, v in zip(vc.PROPER_KEYS, vc.outfit_info(int(o))[2] or [1] * 10)}; apt = lambda k: no.get(str(x.get(k)).upper())
        if d and apt('distanceAptitude'): proper[vc.PROPER_KEYS[vc.DIST.index(d)]] = apt('distanceAptitude')
        if d and apt('surfaceAptitude'): proper['GroundTurf' if surf == 'turf' else 'GroundDirt'] = apt('surfaceAptitude')
        if apt('strategyAptitude'): proper[vc.PROPER_KEYS[3 + sty]] = apt('strategyAptitude')
        rec = dict(card=int(o), stats=stats, style=sty, proper=proper, skills=[(int(s), lv if s.startswith('1') and len(s) in (5, 6) else 1) for s in known], rarity=x.get('starCount') if x.get('starCount') in range(1, 6) else None, mood=None, score=None, rank=None,
                   created=None, source='umalator JSON', json=True, sample=uuid.uuid4().hex, build='', cm=None, course=course, own=None, adj=None, team=None, drawn=time.strftime('%Y-%m-%d %H:%M'))
        if x['strategy'] == 'Oonige': rec['force_strategy'] = 'Oonige'
        key = 'json|' + json.dumps([o, stats, sty, sorted(ids), [x.get(k) for k in ('strategy', 'distanceAptitude', 'surfaceAptitude', 'strategyAptitude')], course])      # the same uma again: not saved twice
        out.append(dict(when=time.strftime('%Y-%m-%d %H:%M'), cm=None, title=f"Umalator JSON: {vc.uma_name(int(o))}, {' / '.join(map(str, stats))}", label='', replay=key, runners=1, samples=[dict(rec, label=default_label(rec))]))
    return out, notes


# ---------- saved samples: [dict(when, cm, title, label, samples [veterans])], newest first
def load():
    """the saved sets, with the app's own sets that were never added before in front (a deleted one stays deleted).
    A newer version of such a set takes the place of the saved one, unless the user gave one of its umas a label"""
    sets = read(); mine = []; done = []; renewed = False
    try:
        with open(ADDED, encoding='utf-8') as f: done = list(json.load(f))
    except (OSError, ValueError, TypeError): pass
    try:
        with open(GUIDE, encoding='utf-8') as f: own = json.load(f)
        for s in own:
            for r in s['samples']: r['skills'] = [tuple(x) for x in r['skills']]
        mine = [s for s in own if s['guide'] not in done + [x.get('guide') for x in sets]]; new = {s['guide']: s for s in own}
        for i, x in enumerate(sets):
            s = new.get(x.get('guide'))
            if s and s['when'] > x['when'] and all(r['label'] == default_label(r) for r in x['samples']):
                number(s, x.get('no', 0)); sets[i] = dict(s, label=x.get('label', '')); renewed = True
        no = max((s.get('no', 0) for s in sets), default=0)
        for i, s in enumerate(mine, 1):
            number(s, no + i)
        if mine or renewed: store(mine + sets)
        if mine:
            with open(ADDED, 'w', encoding='utf-8') as f: json.dump(done + [s['guide'] for s in mine], f)
    except (OSError, ValueError, KeyError, TypeError): pass          # no such file, or output can't be written: they stay for this session
    return mine + sets


def read():
    try:
        with open(FILE, encoding='utf-8') as f: sets = json.load(f)
        for s in sets:
            for r in s['samples']:
                r['skills'] = [tuple(x) for x in r['skills']]
                if r.get('place') and r['label'] == f"{ordinal(r['place'])} {r['trainer'] or 'NPC'}": r['label'] = default_label(r)      # the default label of the first version
        no = max((s.get('no', 0) for s in sets), default=0)
        for s in reversed(sets):                              # drawn before there were numbers: the oldest first
            if not s.get('replay') and not s.get('no'): no += 1; number(s, no)
        return sets
    except FileNotFoundError: return []
    except (ValueError, KeyError, TypeError):                 # damaged: keep it, don't write over it
        os.replace(FILE, FILE + time.strftime('.damaged-%Y%m%d%H%M%S')); return []


def store(sets):
    os.makedirs(os.path.dirname(FILE), exist_ok=True)
    with open(FILE + '.tmp', 'w', encoding='utf-8') as f: json.dump(sets, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(FILE + '.tmp', FILE)


class SampleBar:
    """the rows above the uma list: Draw samples, Saved samples, Clear samples, Import from replay, filters"""
    def __init__(self, app, parent):
        self.app = app; self.shown = []; self.running = False; self.q = queue.Queue(); self.win = None; self.sets = load()
        self.names = cb.characters(); f = self.frame = ttk.Frame(parent, padding=(0, 0, 0, 3))
        self.n = tk.StringVar(value='10'); self.name = tk.StringVar(); self.style = tk.StringVar(); self.least = tk.StringVar(value='10')
        self.by_name, self.by_style, self.by_win = (tk.BooleanVar(value=True) for _ in range(3))
        a = ttk.Frame(f); a.grid(row=0, column=0, sticky='w'); b = ttk.Frame(f)
        f.bind('<Configure>', lambda e: b.grid(**dict(row=0, column=1) if a.winfo_reqwidth() + b.winfo_reqwidth() <= e.width else dict(row=1, column=0), sticky='w'))      # narrow window: the filters go below
        self.btn = ttk.Button(a, text='Draw samples', command=self.draw, state='disabled'); self.btn.pack(side='left')
        ttk.Button(a, text='Saved samples...', command=self.open_saved).pack(side='left', padx=4)
        self.clear_btn = ttk.Button(a, text='Clear samples', command=self.clear, state='disabled'); self.clear_btn.pack(side='left')
        ttk.Separator(a, orient='vertical').pack(side='left', fill='y', padx=12, pady=2)
        ttk.Label(a, text='Import from replay').pack(side='left', padx=(0, 4)); ttk.Button(a, text='Choose replays...', command=self.import_replays).pack(side='left')
        ttk.Button(a, text='Import umalator JSON...', command=self.import_json).pack(side='left', padx=(12, 0)); self.json_win = None
        ttk.Label(b, text='To draw: number').pack(side='left', padx=(0, 3)); ttk.Spinbox(b, textvariable=self.n, from_=1, to=MAX_N, width=4).pack(side='left')
        ttk.Checkbutton(b, text='Filter by character', variable=self.by_name).pack(side='left', padx=(12, 3))
        self.name_box = SearchBox(b, self.name, self.names, self.update, width=26, can_empty=True).entry; self.name_box.pack(side='left')
        ttk.Checkbutton(b, text='Filter by style', variable=self.by_style).pack(side='left', padx=(12, 3))
        self.style_box = ttk.Combobox(b, textvariable=self.style, values=[t for _, t in vc.STRATEGIES], state='readonly', width=9); self.style_box.pack(side='left')
        ttk.Checkbutton(b, text='Filter by individual win rate', variable=self.by_win).pack(side='left', padx=(12, 3))
        self.least_box = ttk.Spinbox(b, textvariable=self.least, from_=0, to=100, increment=1, width=5); self.least_box.pack(side='left')
        ttk.Label(b, text='% or more').pack(side='left', padx=(2, 0))
        for v in (self.n, self.name, self.style, self.least, self.by_name, self.by_style, self.by_win, app.cm): v.trace_add('write', lambda *_: self.update())
        self.update()

    def follow(self, it):
        """an uma was clicked in the list: its character and style go into the filters that are ticked"""
        if not it: return
        rec = it[1]; name = next((n for n, i in self.names.items() if i == rec['card']), None)
        if self.by_name.get() and name: self.name.set(name)
        if self.by_style.get(): self.style.set(dict(vc.STRATEGIES)[rec.get('force_strategy') or vc.default_strategy(rec)])

    def choice(self):
        """dict(cm, n, card, style, cutoff), or None while something is missing"""
        try: cm = self.app.cm_id(); n = int(self.n.get()); least = float(self.least.get().replace(',', '.').strip('% ')) / 100 if self.by_win.get() else None
        except ValueError: return None
        card = self.names.get(self.name.get()) if self.by_name.get() else None
        style = next((c for c, t in vc.STRATEGIES if t == self.style.get()), None) if self.by_style.get() else None
        if cm not in self.app.cms or not 1 <= n <= MAX_N or (self.by_name.get() and not card) or (self.by_style.get() and not style) or (least is not None and not 0 <= least <= 1): return None
        return dict(cm=cm, n=n, card=card, style=style, cutoff=least)

    def update(self):
        self.name_box.configure(state='normal' if self.by_name.get() else 'disabled'); self.style_box.configure(state='readonly' if self.by_style.get() else 'disabled')
        self.least_box.configure(state='normal' if self.by_win.get() else 'disabled')
        cm = self.app.cm.get().strip() and self.app.kind.get() + self.app.cm.get().strip(); self.btn.configure(text='Drawing...' if self.running else f'Draw samples ({cm})' if cm else 'Draw samples',
                                                           state='normal' if self.choice() and not self.running else 'disabled')
        self.clear_btn.configure(state='normal' if self.shown else 'disabled')

    # ---- drawing
    def draw(self):
        c = self.choice()
        if not c or self.running: return
        self.running = True; self.update(); have = {r['build'] for r in self.shown}
        def work():
            try: self.q.put(('done', draw(**c, have=have, log=lambda m: self.q.put(('log', m)))))
            except LookupError as e: self.q.put(('none', str(e)))
            except Exception as e: self.q.put(('error', str(e)))
        threading.Thread(target=work, daemon=True).start(); self.app.after(150, lambda: self.poll(c))

    def poll(self, c):
        try:
            while True:
                what, v = self.q.get_nowait()
                if what == 'log': self.app.status.set(v + '...'); continue
                self.running = False; self.update()
                if what != 'done':
                    self.app.status.set('No samples drawn.')
                    (messagebox.showinfo if what == 'none' else messagebox.showerror)('Samples', v if what == 'none' else f'Could not read hakuraku.moe UmaLogs:\n{v}', parent=self.app); return
                title = ', '.join([f"{vc.event_tag(c['cm'])}", vc.uma_name(c['card']) if c['card'] else 'any character', dict(vc.STRATEGIES)[c['style']] if c['style'] else 'any style',
                                   'any win rate' if c['cutoff'] is None else f"win rate {100 * c['cutoff']:g}%+"])
                s = dict(when=time.strftime('%Y-%m-%d %H:%M'), cm=c['cm'], title=title, label='', samples=v)
                number(s, 1 + max([x.get('no', 0) for x in self.sets] + [int(r['code'].split('.')[0]) for r in self.shown if r.get('code')], default=0))
                self.sets.insert(0, s); saved = self.save()
                self.show(v); few = f"only {len(v)} of {c['n']} found" if len(v) < c['n'] else f'{len(v)} drawn'
                self.app.status.set(f"Samples: {few} ({title})" + (', kept in Saved samples.' if saved else ', NOT saved.')); return
        except queue.Empty: pass
        self.app.after(200, lambda: self.poll(c))

    # ---- replays
    def import_replays(self):
        """the runners of the chosen race replays: a saved set for each race, and into the list"""
        folder = os.path.expanduser(self.app.settings.get('replay_dir') or '') or os.path.join(vc.HOME, 'Documents', 'Saved races')
        fs = filedialog.askopenfilenames(parent=self.app, title='Import from replay: choose one or more race replays (saved by Horse ACT)', filetypes=[('Race replays', '*.json'), ('All files', '*.*')],
                                         initialdir=folder if os.path.isdir(folder) else vc.HOME)
        if not fs: return
        self.app.settings['replay_dir'] = vc.short_path(os.path.dirname(fs[0])); self.app.save_settings_file(); recs = []; new = known = left = 0; bad = []
        for f in fs:
            try: s, npc = read_replay(f)
            except ValueError as e: bad.append(str(e)); continue
            left += npc
            if not s['samples']: bad.append(f'{os.path.basename(f)}: only NPC runners'); continue
            old = next((x for x in self.sets if x.get('replay') == s['replay'] and len(x['samples']) == x['runners']), None)
            if old: known += 1; recs += old['samples']
            else: self.sets.insert(0, s); new += 1; recs += s['samples']
        saved = self.save() if new else True; n = self.show(list({r['sample']: r for r in recs}.values())) if recs else 0
        self.app.status.set(f"Replays: {n} runner{'s' * (n != 1)} added to the list" + (f', {left} generic NPCs left out' if left else '') + (f', {known} replay(s) already saved' if known else '')
                            + ('.' if saved else ', NOT saved.'))
        if bad: messagebox.showwarning('Import from replay', 'Not imported:\n' + '\n'.join(bad[:15]) + (f'\n... and {len(bad) - 15} more' if len(bad) > 15 else ''), parent=self.app)

    # ---- umalator JSON
    def import_json(self):
        """window to paste the JSON of an umalator's export button, or open a file with it"""
        if self.json_win and self.json_win.winfo_exists(): self.json_win.lift(); self.json_win.focus_set(); return
        w = self.json_win = tk.Toplevel(self.app); w.title('Import umalator JSON'); w.transient(self.app); w.minsize(520, 300); f = ttk.Frame(w, padding=10); f.pack(fill='both', expand=True)
        ttk.Label(f, wraplength=640, justify='left', text='Copy an uma with the export / copy button of the umalator, then paste it here. The uma is added to the list and to Saved samples. '
                  'Its distance and surface aptitudes are taken for the race chosen in the Race row, so choose that first.').pack(anchor='w', pady=(0, 6))
        b = ttk.Frame(f); b.pack(side='bottom', fill='x', pady=(8, 0)); t = self.json_text = tk.Text(f, height=12, width=90, wrap='char', undo=True, font=('Consolas', 9)); t.pack(fill='both', expand=True)
        def clip():
            try: return self.app.clipboard_get()
            except tk.TclError: return ''
        def paste(x):
            if x.strip(): t.delete('1.0', 'end'); t.insert('1.0', x.strip()[:2000000])
        def file():
            p = filedialog.askopenfilename(parent=w, title='Umalator JSON', filetypes=[('JSON', '*.json *.txt'), ('All files', '*.*')])
            if not p: return
            try:
                with open(p, encoding='utf-8-sig') as fh: paste(fh.read(2000000))
            except (OSError, ValueError): messagebox.showerror('Import umalator JSON', 'This file could not be read as text.', parent=w)
        def add():
            if self.add_json(t.get('1.0', 'end'), w): w.destroy()
        ttk.Button(b, text='Add to veteran list', command=add).pack(side='left'); ttk.Button(b, text='Paste', command=lambda: paste(clip())).pack(side='left', padx=6); ttk.Button(b, text='Open file...', command=file).pack(side='left')
        ttk.Button(b, text='Cancel', command=w.destroy).pack(side='right'); w.bind('<Escape>', lambda e: w.destroy()); x = clip()
        if '"outfitId"' in x and '"skills"' in x: paste(x)
        t.focus_set()

    def add_json(self, text, win):
        try: sets, notes = read_json(text, self.app.race()['courseId'])
        except ValueError as e: messagebox.showinfo('Import umalator JSON', str(e), parent=win); return False
        recs = []; new = 0
        for s in sets:
            old = next((x for x in self.sets if x.get('replay') == s['replay'] and x['samples']), None)
            if not old: self.sets.insert(0, s); new += 1
            recs += (old or s)['samples']
        saved = self.save() if new else True; n = self.show(recs)
        self.app.status.set(f"JSON: {n} uma{'s' * (n != 1)} added to the list" + (f', {len(sets) - new} already saved' if new < len(sets) else '') + ('.' if saved else ', NOT saved.'))
        if notes: messagebox.showwarning('Import umalator JSON', '\n'.join(notes[:15]), parent=win)
        return True

    # ---- the list of this session
    def items(self): return [item(r) for r in self.shown]

    def show(self, recs):
        """put samples at the top of the veteran list -> number of new ones"""
        have = {r['sample'] for r in self.shown}; new = [r for r in recs if r['sample'] not in have]; self.shown = new + self.shown
        self.app.samples_changed(new[0] if new else None); self.update(); return len(new)

    def first_start(self):
        """the first start of a fresh copy: the newest CM guide's builds are in the list, on their CM's race, so there is something to try"""
        sets = [s for s in self.sets if s.get('guide')]; cm = max((s['cm'] for s in sets), default=None)
        if not sets: return
        if not self.app.cm.get().strip(): self.app.cm.set(str(cm))
        self.show([r for s in sets if s['cm'] == cm for r in s['samples']])

    def clear(self): self.shown = []; self.app.samples_changed(); self.update()

    # ---- saved
    def save(self):
        try: store(self.sets); ok = True
        except OSError as e: ok = False; messagebox.showerror('Samples', f'Could not save {FILE}:\n{e}', parent=self.app)
        if self.win and self.win.top.winfo_exists(): self.win.fill()
        return ok

    def relabel(self, rec, text):
        """empty: the default label again"""
        rec['label'] = text.strip() or default_label(rec); self.save()

    def open_saved(self):
        if self.win and self.win.top.winfo_exists(): self.win.top.lift(); self.win.top.focus_set(); return
        self.win = SavedWindow(self)


class SavedWindow:
    COLS = (('label', 'Label', 170, 'w'), ('style', 'Style', 60, 'w'), ('own', 'Individual win', 90, 'e'), ('adj', 'With penalty', 85, 'e'), ('team', 'Team win', 70, 'e'),
            ('score', 'Score', 55, 'e'), ('stats', 'Spd / Sta / Pow / Gut / Wit', 180, 'center'), ('apt', 'Dist / Surf / Style', 110, 'center'), ('skills', 'Skills', 45, 'e'))

    def __init__(self, bar):
        self.bar = bar; w = self.top = tk.Toplevel(bar.app); w.title('Saved samples'); w.geometry('1500x560'); w.minsize(700, 300); w.transient(bar.app)
        f = ttk.Frame(w, padding=8); f.pack(fill='both', expand=True)
        ttk.Label(f, foreground='#777', text='Every draw or replay is one set; the CM guide sets come with the app. Select samples or whole sets (Ctrl / Shift for several). Double-click a label to edit it. With penalty: individual win rate after the penalty for debuffers, sacrificial runaways and inactive teammates, which the filter uses.').pack(anchor='w', pady=(0, 4))
        r = ttk.Frame(f); r.pack(side='bottom', fill='x', pady=(6, 0)); self.buttons = []
        for t, c in (('Add to veteran list', self.add), ('Edit label...', self.label), ('Delete', self.delete)):
            b = ttk.Button(r, text=t, command=c); b.pack(side='left', padx=(0, 6)); self.buttons.append(b)
        ttk.Button(r, text='Close', command=w.destroy).pack(side='right'); self.note = tk.StringVar(); ttk.Label(r, textvariable=self.note).pack(side='left', padx=8)
        tf = ttk.Frame(f); tf.pack(fill='both', expand=True); t = self.tree = ttk.Treeview(tf, columns=[c for c, *_ in self.COLS], selectmode='extended')
        t.heading('#0', text='Set / uma', anchor='w'); t.column('#0', width=590, minwidth=200)
        for c, text, width, a in self.COLS: t.heading(c, text=text); t.column(c, width=width, anchor=a, stretch=c == 'label')
        sb = tk.Scrollbar(tf, orient='vertical', command=t.yview, width=16); hsb = tk.Scrollbar(tf, orient='horizontal', command=t.xview, width=14)
        t.configure(yscrollcommand=sb.set, xscrollcommand=hsb.set); t.grid(row=0, column=0, sticky='nsew'); sb.grid(row=0, column=1, sticky='ns'); hsb.grid(row=1, column=0, sticky='ew')
        tf.rowconfigure(0, weight=1); tf.columnconfigure(0, weight=1); t.tag_configure('set', background='#DDEBF7')
        t.bind('<<TreeviewSelect>>', lambda e: self.state()); t.bind('<Double-1>', self.double); t.bind('<Delete>', lambda e: self.delete()); self.rows = {}; self.fill()

    def fill(self):
        """the sets again; what was open and selected stays so"""
        t = self.tree; key = lambda x: x['samples'][0]['sample'] + ' set' if 'samples' in x else x['sample']; first = not self.rows
        opened = {id(self.rows[i]) for i in t.get_children() if t.item(i, 'open')}; sel = {id(self.rows[i]) for i in t.selection()}
        t.delete(*t.get_children()); self.rows = {}
        for n, s in enumerate(self.bar.sets):
            i = t.insert('', 'end', iid=key(s), text=f"{s['when']}  {'Sample ' + str(s['no']) + ': ' if s.get('no') else ''}{s['title']} ({len(s['samples'])})", values=(s['label'],), tags=('set',), open=id(s) in opened or first and n == 0); self.rows[i] = s
            for r in s['samples']:
                u = aptitudes(r); rate = lambda k: '' if r[k] is None else pct(r[k])
                j = t.insert(i, 'end', iid=key(r), text=f"{r.get('code', '')} {vc.uma_name(r['card'])}".strip(), values=(r['label'], dict(vc.STRATEGIES)[u['strategy']], rate('own'), rate('adj'), rate('team'), r['score'] or '',
                             ' / '.join(map(str, r['stats'])), f"{u['distanceAptitude']} / {u['surfaceAptitude']} / {u['strategyAptitude']}", len(r['skills']))); self.rows[j] = r
        t.selection_set([i for i, x in self.rows.items() if id(x) in sel]); self.note.set('' if self.rows else 'No saved samples yet.'); self.state()

    def state(self):
        n = len(self.tree.selection())
        for b, ok in zip(self.buttons, (n, n == 1, n)): b.configure(state='normal' if ok else 'disabled')

    def chosen(self):
        """the selected samples, those of selected sets included, each once"""
        out = {}
        for i in self.tree.selection():
            x = self.rows[i]
            for r in x.get('samples', [x]): out[r['sample']] = r
        return list(out.values())

    def add(self):
        rs = self.chosen()
        if not rs: return
        n = self.bar.show(rs); self.note.set(f'{n} added to the veteran list' + (f', {len(rs) - n} already there.' if n < len(rs) else '.'))

    def double(self, ev):
        if self.tree.identify_row(ev.y) and self.tree.identify_column(ev.x) == '#1': self.label(); return 'break'

    def label(self):
        sel = self.tree.selection()
        if len(sel) != 1: return
        x = self.rows[sel[0]]; whole = 'samples' in x
        v = simpledialog.askstring('Label', f"Label for {'the set ' + x['title'] if whole else vc.uma_name(x['card'])}:\n(empty = {'no label' if whole else 'default: ' + default_label(x)})",
                                   initialvalue=x['label'], parent=self.top)
        if v is None: return
        if whole: x['label'] = v.strip(); self.bar.save()
        else: self.bar.relabel(x, v); self.bar.app.labels_changed()

    def delete(self):
        gone = {r['sample'] for r in self.chosen()}
        if not gone or not messagebox.askyesno('Saved samples', f"Delete {len(gone)} saved sample{'s' * (len(gone) != 1)}? This can't be undone.\n(Those in the veteran list stay there until the app closes.)", parent=self.top): return
        for s in self.bar.sets: s['samples'] = [r for r in s['samples'] if r['sample'] not in gone]
        self.bar.sets[:] = [s for s in self.bar.sets if s['samples']]; self.bar.save()
