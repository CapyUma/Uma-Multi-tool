"""Filter of the Parent search tab: what every parent shown must have, as in uma.moe's own filter. Kept in output\\gui_settings.json ('parents_filter')."""
import tkinter as tk
from tkinter import ttk

import cm_builds as cb
import inherit
import parent_search as ps
import uma_multitool as vc
from compare_setups import APTS, number
from inherit_tab import COLOURS, GREY, SearchBox, SparkFinder, spark_name

ROWS = (('blue', 'Blue stars', [(spark_name(i + 1), n) for i, n in enumerate(inherit.STATS)]), ('pink', 'Pink stars', [(spark_name(k), t) for k, t in APTS]))
TOTAL = {b: t for t, b in ps.TOTAL.items()}
GPS = ('gp1', 'gp2', 'no1', 'no2')


class Filter:
    """the values; changed() is called after every change. The window (open()) shows and edits them"""
    def __init__(self, app, changed, find, mode):
        self.mode = mode                                     # what is searched for, shared with the tab
        self.app = app; self.changed = changed; self.find = find; self.win = None; self.job = None; self.quiet = True; s = app.settings.get('parents_filter') or {}
        self.least = {}; self.boxes = {k: tk.StringVar() for k in (*GPS, 'card')}; self.lb = tk.StringVar(); self.free = tk.BooleanVar(); self.races = []; self.sparks = []
        self.charas = dict(sorted((vc.outfit_info(c * 100 + 1)[0], c) for c in inherit.tables()['charas'])); g1 = inherit.tables()['g1']; self.titles = {}; self.cards = {}
        for i, r in sorted(inherit.tables()['races'].items()):
            if i in g1: self.titles.setdefault(r[0], []).append(i)
        for i in cb.tables()['cards']: self.cards.setdefault(cb.card_name(i, True), i)
        for only in (0, 1):
            for n in [x for b, _, ks in ROWS for x in (TOTAL[b], *(k for k, _ in ks))] + [TOTAL['green'], TOTAL['white'], ps.WHITES] + [ps.WINS, ps.SCORE] * only + [ps.AFF] * (not only): self.least[f'{only}|{n}'] = tk.StringVar()
        self.names = [n for n in ps.spark_names()]; self.put(s)
        for v in (*self.least.values(), *self.boxes.values(), self.lb, self.free): v.trace_add('write', lambda *_: self.later())
        self.quiet = False

    def put(self, s):
        """saved values into the fields; what isn't known any more is left out"""
        for k, v in self.least.items(): v.set((s.get('least') or {}).get(k, ''))
        for k, v in self.boxes.items(): x = s.get(k) or ''; v.set(x if x in (self.cards if k == 'card' else self.charas) else '')
        self.lb.set(s.get('lb') or ''); self.free.set(bool(s.get('free'))); self.races = [r for r in s.get('races') or [] if r in self.titles]; self.sparks = [tuple(x) for x in s.get('sparks') or [] if len(x) == 3 and x[0] in self.names]

    def later(self):
        if self.quiet: return
        if self.job: self.app.after_cancel(self.job)
        self.job = self.app.after(250, self.now)

    def now(self):
        self.job = None
        self.app.settings['parents_filter'] = dict(least={k: v.get().strip() for k, v in self.least.items() if number(v)}, sparks=[list(x) for x in self.sparks], races=self.races, lb=self.lb.get(), free=self.free.get(), **{k: v.get() for k, v in self.boxes.items()})
        self.app.save_settings_file(); self.changed()

    def value(self):
        """what parent_search.search() and rank() need"""
        if self.job: self.app.after_cancel(self.job); self.now()
        F = dict(ps.NO_FILTER, sparks=[]); special = {ps.SCORE: 'score', ps.AFF: 'aff'}
        for k, v in self.least.items():
            only, n = k.split('|', 1)
            if number(v): F.update({special[n]: number(v)}) if n in special else F['sparks'].append((n, only == '1', number(v)))
        F['sparks'] += self.sparks; F['gps'] = [self.charas[self.boxes[k].get()] for k in GPS[:2] if self.boxes[k].get()]; F['no_gps'] = [self.charas[self.boxes[k].get()] for k in GPS[2:] if self.boxes[k].get()]
        F['races'] = [(r, self.titles[r]) for r in self.races]; F['card'] = self.cards.get(self.boxes['card'].get()); F['lb'] = min(4, number(self.lb)) if F['card'] else 0; F['free'] = self.free.get(); return F

    def text(self):
        """the filter in words, '' = none"""
        F = self.value(); alone = ' (parent only)'
        name = lambda n: {**{t: f'{b} stars' for b, t in TOTAL.items()}}.get(n, n)
        out = [f'{name(n)} {least}{"" if n in (ps.WINS, ps.WHITES) else "★"}+{alone if o and n != ps.WINS else ""}' for n, o, least in F['sparks']] + [f'{t} {F[k]:,}+' for k, t in (('aff', 'affinity'), ('score', 'score')) if F[k]]
        out += [f'parent {self.boxes[k].get()}' for k in GPS[:2] if self.boxes[k].get()] + [f'no parent {self.boxes[k].get()}' for k in GPS[2:] if self.boxes[k].get()] + [f'won {r}' for r in self.races]
        if F['card']: out.append(self.boxes['card'].get() + (f" LB{F['lb']}+" if F['lb'] else ''))
        return ', '.join(out + ['free place'] * F['free'])

    def clear(self):
        self.quiet = True; self.put({}); self.quiet = False; self.now()
        if self.win and self.win.winfo_exists(): self.fill()

    # ---- the window
    def open(self):
        if self.win and self.win.winfo_exists(): self.win.lift(); self.win.focus_set(); return
        w = self.win = tk.Toplevel(self.app); w.title('Parent search: filter'); w.transient(self.app); w.minsize(900, 420); w.bind('<Escape>', lambda ev: ev.widget is w and w.destroy()); self.body = None
        b = ttk.Frame(w, padding=(10, 4, 10, 10)); b.pack(side='bottom', fill='x')
        ttk.Button(b, text='Find parents', command=lambda: self.find()).pack(side='left'); ttk.Button(b, text='Clear all', command=self.clear).pack(side='left', padx=6); ttk.Button(b, text='Close', command=w.destroy).pack(side='right')
        ttk.Label(b, text='Only parents that meet everything set here are shown. It counts from the next search on.', foreground=GREY).pack(side='left', padx=8); self.fill()

    def fill(self):
        if self.body: self.body.destroy()
        f = self.body = ttk.Frame(self.win, padding=(10, 10, 10, 0)); f.pack(fill='both', expand=True)
        def row(p, text, colour='#222222', width=16): r = ttk.Frame(p); r.pack(fill='x', pady=1); ttk.Label(r, text=text, width=width, foreground=colour).pack(side='left'); return r
        def spin(r, text, k, top=99, width=3): ttk.Label(r, text=text).pack(side='left', padx=(0, 2)); ttk.Spinbox(r, textvariable=self.least[k], from_=0, to=top, width=width).pack(side='left', padx=(0, 9))
        r = ttk.Frame(f); r.pack(fill='x', pady=(0, 6)); ttk.Label(r, text='Search for a', font=('Segoe UI', 9, 'bold')).pack(side='left', padx=(6, 6))
        for k, t in ps.MODES: ttk.Radiobutton(r, text=t, value=k, variable=self.mode).pack(side='left', padx=(0, 10))
        for only, text in ((0, 'Parent and its two parents together, at least'), (1, 'The parent alone, at least')):
            lf = ttk.LabelFrame(f, text=text, padding=6); lf.pack(fill='x', pady=(0, 6)); top = 3 if only else 9
            for b, t, ks in ROWS:
                r = row(lf, t, COLOURS[b]); spin(r, 'Total', f'{only}|{TOTAL[b]}', top)
                for n, short in ks: spin(r, short, f'{only}|{n}', top)
            r = row(lf, 'Other'); spin(r, 'Green stars', f"{only}|{TOTAL['green']}", top); spin(r, 'White sparks', f'{only}|{ps.WHITES}'); spin(r, 'White stars (without race sparks)', f"{only}|{TOTAL['white']}", 199, 4)
            if only: spin(r, 'G1 wins', f'{only}|{ps.WINS}', 40); spin(r, 'Score', f'{only}|{ps.SCORE}', 40000, 7)
            else: spin(r, 'Affinity', f'{only}|{ps.AFF}', 400, 4)
        lf = ttk.LabelFrame(f, text='Any sparks', padding=6); lf.pack(fill='x', pady=(0, 6))
        sf = self.finder = SparkFinder(lf, lambda: None, 'Add', live=False, per_row=2, hint='(any colour: type a name and pick it; all of those added must be there)'); sf.frame.pack_configure(pady=0); sf.names = self.names
        for n, only, least in self.sparks: sf.pick.set(n); sf.add(); c = sf.chips[-1]; c['least'].set(str(least)); c['only'].set(only)
        if sf.job: sf.frame.after_cancel(sf.job); sf.job = None
        def took(): self.sparks = [(n, m == inherit.PARENTS, least) for n, m, least in sf.queries()]; self.later()
        sf.changed = took
        lf = ttk.LabelFrame(f, text='More', padding=6); lf.pack(fill='x', pady=(0, 6))
        for text, a, b, word in (('Its parents include', 'gp1', 'gp2', 'and'), ('but not', 'no1', 'no2', 'or')):
            r = row(lf, text, width=22); SearchBox(r, self.boxes[a], self.charas, lambda: None, can_empty=True).entry.pack(side='left'); ttk.Label(r, text=word).pack(side='left', padx=6); SearchBox(r, self.boxes[b], self.charas, lambda: None, can_empty=True).entry.pack(side='left')
        r = row(lf, 'G1 races it won', width=22); v = tk.StringVar(); chips = ttk.Frame(r)
        def race(gone=None):
            n = v.get(); v.set('')
            if gone: self.races.remove(gone)
            elif n and n not in self.races: self.races.append(n)
            show(); self.later()
        def show():
            for c in chips.winfo_children(): c.destroy()
            for n in self.races: ttk.Button(chips, text=f'{n}  ✕', command=lambda n=n: race(n)).pack(side='left', padx=(0, 4))
            if not self.races: ttk.Frame(chips, width=1, height=1).pack()
        SearchBox(r, v, list(self.titles), race).entry.pack(side='left', padx=(0, 6)); chips.pack(side='left'); show()
        r = row(lf, 'Support card lent too', width=22); SearchBox(r, self.boxes['card'], list(self.cards), lambda: None, width=44, can_empty=True).entry.pack(side='left'); ttk.Label(r, text='limit break at least').pack(side='left', padx=(9, 3)); ttk.Spinbox(r, textvariable=self.lb, from_=0, to=4, width=3).pack(side='left')
        ttk.Checkbutton(lf, text='Only trainers with a free place in their friend list', variable=self.free).pack(anchor='w', pady=(3, 0))
