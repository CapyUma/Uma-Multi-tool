"""Compare and Stamina tabs of the Uma Multi-tool window.

Both run on the umalator website (the same numbers it shows) and cross-check on Kachi Dev's umalator, which also gives
survival rates. See umalator_site.py.
"""
import os, json, math, time, threading, queue, datetime, statistics
import tkinter as tk
from tkinter import ttk, messagebox

import uma_multitool as vc
from uma_multitool import real_stat, shown_stat

RUNS = (('minrun', 'Minimum'), ('maxrun', 'Maximum'), ('meanrun', 'Mean'), ('medianrun', 'Median'))
HP_COEF = {'Nige': 0.95, 'Senkou': 0.89, 'Sasi': 1.0, 'Oikomi': 0.995, 'Oonige': 0.86}


def max_hp_to_stamina(strategy, hp, distance):
    """umalator StaCalc: stamina needed for a max HP (inverse of the HP formula)"""
    stam = 1.25 * (hp - distance) / HP_COEF.get(strategy, 1.0)
    return 1200 + (stam - 1200) * 2 if stam > 1200 else stam


def summary(xs):
    xs = sorted(xs); n = len(xs)
    if not n: return None
    med = (xs[n // 2 - 1] + xs[n // 2]) / 2 if n % 2 == 0 else xs[n // 2]
    return dict(min=xs[0], max=xs[-1], mean=sum(xs) / n, median=med, n=n)


def histogram(canvas, data, split=False):
    """bar chart like the umalator's (split = negative values in Uma 1's colour, positive in Uma 2's)"""
    canvas.delete('all')
    w, h = int(canvas.winfo_width() or 400), int(canvas.winfo_height() or 160)
    if not data or w < 50 or h < 50: return               # (too small to draw)
    lo, hi = min(data), max(data)
    if hi - lo < 1e-9: hi = lo + 1
    nb = 30; step = (hi - lo) / nb; counts = [0] * nb
    for x in data: counts[min(nb - 1, int((x - lo) / step))] += 1
    top = max(counts) or 1; pad = 18; bw = (w - 2 * pad) / nb
    for i, c in enumerate(counts):
        x0 = pad + i * bw; mid = lo + (i + 0.5) * step
        col = ('#2E75B6' if mid < 0 else '#C55A11') if split else '#2E75B6'
        canvas.create_rectangle(x0 + 1, h - pad - (h - 2 * pad) * c / top, x0 + bw - 1, h - pad, fill=col, outline='')
    canvas.create_line(pad, h - pad, w - pad, h - pad, fill='#888')
    canvas.create_text(pad, h - 4, text=f'{lo:.2f}', anchor='sw', font=('Segoe UI', 8))
    canvas.create_text(w - pad, h - 4, text=f'{hi:.2f}', anchor='se', font=('Segoe UI', 8))
    if split and lo < 0 < hi:
        x = pad + (0 - lo) / (hi - lo) * (w - 2 * pad)
        canvas.create_line(x, pad / 2, x, h - pad, fill='#444', dash=(3, 2))
        canvas.create_text(x, pad / 2, text='0', anchor='n', font=('Segoe UI', 8))


STAT_CAP = 2000                                       # highest stat the game (and the umalator) allows
APT_LETTERS = ('S', 'A', 'B', 'C', 'D', 'E', 'F', 'G')


def item_key(item):
    """identity of a listed uma (stays the same when a career in progress is re-read)"""
    if not item: return None
    kind, rec, path = item
    return (kind, path, vc.label_key(rec))


class StyleBox:
    """running style menu: follows the selected uma's own style when another uma is selected, can be forced by hand"""
    def __init__(self, parent, text='Style:', on_change=None):
        self.frame = ttk.Frame(parent); self.key = None; self.on_change = on_change
        ttk.Label(self.frame, text=text).pack(side='left')
        self.var = tk.StringVar()
        self.box = ttk.Combobox(self.frame, textvariable=self.var, values=[n for _, n in vc.STRATEGIES], state='readonly', width=9)
        self.box.pack(side='left', padx=3)
        self.box.bind('<<ComboboxSelected>>', lambda e: on_change and on_change())

    def get(self):
        """umalator style name, or None"""
        return next((c for c, n in vc.STRATEGIES if n == self.var.get()), None)

    def set(self, code):
        self.var.set(next((n for c, n in vc.STRATEGIES if c == code), ''))

    def follow(self, item, force=False):
        """a different uma (or force): back to its own style. -> True if reset"""
        k = item_key(item)
        if k == self.key and not force: return False
        self.key = k; self.set((item[1].get('force_strategy') or vc.default_strategy(item[1])) if item else None)
        return True


RUN_FG = '#0050B4'               # progress text of running simulations (blue, easy to see)
GREEN, ORANGE, GREY = '#1E6B1E', '#C55A11', '#777777'            # saved Hakuraku data: there, old, none (no error, so not red)


def when(t): return time.strftime('%Y-%m-%d %H:%M', time.localtime(t))


class EventBox(ttk.Frame):
    """CM / LOH and the number: the same setting everywhere it is shown (App.kind and App.cm, read with App.cm_id)"""
    def __init__(self, app, parent):
        super().__init__(parent)
        for k in ('CM', 'LOH'): ttk.Radiobutton(self, text=k, value=k, variable=app.kind, command=app.on_kind).pack(side='left', padx=(0, 4))
        s = ttk.Spinbox(self, from_=1, to=app.last_event(), textvariable=app.cm, width=4, command=app.on_cm); s.pack(side='left'); app.cm_boxes.append(s)


def data_state(what, saved, old=False):
    """text and colour of the line that tells whether there is saved Hakuraku data (the same in the Skill planner and the analyzers).
    what: whose data, saved: when it was downloaded (None = there is none), old: due for an update"""
    if saved is None and what.startswith('LOH'): return dict(text=f'\u25CB {what}: Hakuraku has no League of Heroes data yet', fg=GREY)
    if saved is None: return dict(text=f'\u25CB {what}: no saved data, press Import Hakuraku', fg=GREY)
    return dict(text=f'\u25CF {what}: data saved {when(saved)}' + (f' ({vc.HK_OLD})' if old else ''), fg=ORANGE if old else GREEN)


class HkButton(ttk.Frame):
    """Import Hakuraku: a normal button, orange when the data is old, big and blue when there is none. With table (a function that gives the tab's Treeview),
    an empty table then also shows a note with the same button in its middle"""
    def __init__(self, parent, text, command, table=None, note=''):
        super().__init__(parent); self.text, self.command, self.table, self.note = text, command, table, note; self.what = ''; self.missing = False; self.on = True; self.box = None
        self.normal = ttk.Button(self, text=text, command=command); self.normal.pack(); self.big = self.blue(self)

    def blue(self, parent, size=10):
        return tk.Button(parent, text=self.text, command=self.command, font=('Segoe UI', size, 'bold'), bg='#1F6FB5', fg='white', activebackground='#174F82', activeforeground='white',
                         disabledforeground='#D5E3F0', relief='flat', bd=0, padx=12, pady=1 if size < 11 else 5, cursor='hand2')

    def look(self, what, missing, old):
        """what: whose data (CM24 Front); missing: there is none; old: due for an update"""
        missing = missing and not what.startswith('LOH')     # (League of Heroes: Hakuraku has nothing yet, so it isn't recommended)
        self.what, self.missing = what, missing; self.normal.configure(text=f'Update Hakuraku (data {vc.HK_OLD})' if old else self.text, style='Stale.TButton' if old else 'TButton')
        a, b = (self.big, self.normal) if missing else (self.normal, self.big)
        if not a.winfo_manager(): b.pack_forget(); a.pack()
        self.show_box()

    def enable(self, on):
        self.on = on; s = 'normal' if on else 'disabled'; self.normal.configure(state=s); self.big.configure(state=s); self.show_box()

    def show_box(self):
        t = self.table() if self.table else None
        if t is None: return
        if not (self.missing and self.on) or t.get_children():
            if self.box: self.box.place_forget()
            return
        if not self.box:
            f = self.box = tk.Frame(t, background='white'); self.head = tk.Label(f, background='white', foreground='#1F4E79', font=('Segoe UI', 11, 'bold')); self.head.pack()
            tk.Label(f, text=self.note, background='white', foreground='#555555').pack(pady=(0, 5)); self.blue(f, 11).pack()
        self.head.configure(text=f'No Hakuraku data for {self.what} yet'); self.box.place(relx=.5, rely=.5, anchor='center')


def confirm_reload(what, saved, parent):
    """Import Hakuraku pressed: False if the copy is recent and the user would rather keep it"""
    return not vc.hk_recent(saved) or messagebox.askyesno('Import Hakuraku', f'The data for {what} was already downloaded in the last {vc.HK_RECENT // 3600} hours ({when(saved)}).\n\nDownload it again?\n\n'
                                                          'Yes = download again and replace the saved data\nNo = use the saved data', default='no', parent=parent)

STAT_KEYS = (('speed', 'Spd'), ('stamina', 'Sta'), ('power', 'Pow'), ('guts', 'Gut'), ('wisdom', 'Wit'))


class StatBox:
    """editable stats: filled with the selected uma's stats when another uma is selected, can be typed over"""
    def __init__(self, parent):
        self.frame = ttk.Frame(parent); self.key = None; self.vars = {}; self.item = None
        ttk.Label(self.frame, text='Stats:').pack(side='left')
        for k, t in STAT_KEYS:
            ttk.Label(self.frame, text=t).pack(side='left', padx=(6, 2))
            v = tk.StringVar(); ttk.Entry(self.frame, textvariable=v, width=6).pack(side='left'); self.vars[k] = v
        ttk.Button(self.frame, text='Reset', width=6, command=lambda: self.follow(self.item, force=True)).pack(side='left', padx=6)

    def follow(self, item, force=False):
        k = item_key(item)
        if k == self.key and not force: return
        self.key = k; self.item = item
        for (sk, _), x in zip(STAT_KEYS, item[1]['stats'] if item and not item[1].get('parent') else [''] * 5): self.vars[sk].set(str(x))

    def apply(self, u):
        """uma JSON with the typed stats. Raises ValueError for a bad entry."""
        out = dict(u)
        for k, t in STAT_KEYS:
            txt = self.vars[k].get().strip()
            if not txt: continue
            x = int(float(txt))
            if not 1 <= x <= STAT_CAP: raise ValueError(f'{t} must be between 1 and {STAT_CAP}.')
            out[k] = x
        return out


class SimTab:
    """shared: background run on the websites, status line"""
    def __init__(self, app, nb, title):
        self.app = app; self.q = queue.Queue(); self.running = False
        self.frame = ttk.Frame(nb, padding=6); nb.add(self.frame, text=title)
        self.info = tk.StringVar()

    def start(self, jobs, done):
        if self.running: return
        self.running = True; self.btn.configure(state='disabled')
        def work():
            try:
                import umalator_site
                self.q.put(('done', umalator_site.session(jobs, log=lambda m: self.q.put(('log', m)))))
            except Exception as e:
                self.q.put(('error', str(e)))
        threading.Thread(target=work, daemon=True).start()
        self._done = done; self.app.after(300, self.poll)

    def poll(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == 'log': self.info.set(val)
                else:
                    self.running = False; self.btn.configure(state='normal')
                    if kind == 'error' and val == 'Cancelled': self.info.set('Cancelled.')
                    elif kind == 'error':
                        self.info.set(''); messagebox.showerror('Uma Multi-tool', f'Could not get results from the website:\n{val}')
                    else: self._done(val)
                    return
        except queue.Empty:
            pass
        self.app.after(300, self.poll)

    def uma_text(self, item):
        """its status in the uma list, name and label: 'veteran: Tokai Teio  [C23A1.0]'. The status of a sample or replay uma has the name in it"""
        if not item: return '(none)'
        kind, rec, path = item; status = self.app.row(kind, rec, path)[0]; lab = vc.label_of(rec)
        return (status if rec.get('sample') else f"{status}: {vc.uma_name(rec['card'])}") + (f'  [{lab}]' if lab else '')


    def rank_score(self, item):
        if not item: return ''
        rec = item[1]
        return f"{vc.rank_name(rec.get('rank')) or ''} {rec.get('score') or ''}".strip() or 'no rank yet'

    def uma_details(self, item):
        """rank, score, stats, skill SP, style, aptitudes, skills - as in the uma list"""
        if not item: return ''
        kind, rec, path = item
        if rec.get('parent'): return 'Only its sparks and wins are known: see the Inheritance tab.'
        v = dict(zip([c for c, _, _ in self.app.COLS], self.app.row(kind, rec, path)))
        rk = f"{v['rank']} {v['score']}   " if v['rank'] or v['score'] else ''
        u = vc.to_umalator(dict(rec, force_strategy=None), *vc.course_aptitudes(self.app.race()['courseId'])); c = vc.courses().get(int(self.app.race()['courseId'])) or {}
        dist = ('Short', 'Mile', 'Medium', 'Long')[vc.dist_type(c['distance'])] if c else 'Distance'; surf = 'Dirt' if c.get('surface') == 2 else 'Turf'
        return (f"{rk}Spd {v['spd']}  Sta {v['sta']}  Pow {v['pow']}  Gut {v['gut']}  Wit {v['wit']}   Skill SP {v['sp']}   "
                f"{dist} {u['distanceAptitude']}   {surf} {u['surfaceAptitude']}   {v['style']} {u['strategyAptitude']}   {v['skills']} skills")


class CompareTab(SimTab):
    def __init__(self, app, nb):
        super().__init__(app, nb, 'Compare')
        f = self.frame; self.uma1 = None; self.uma2 = None; self.res = None; self.kachi = None
        top = ttk.Frame(f); top.pack(fill='x')
        self.u1 = tk.StringVar(value='(none - press "Set selected as Uma 1")'); self.u2 = tk.StringVar(value='(none - press "Set selected as Uma 2")')
        ttk.Label(top, text='Uma 1:', foreground='#2E75B6', font=('Segoe UI', 9, 'bold')).grid(row=0, column=0, sticky='w')
        ttk.Label(top, textvariable=self.u1).grid(row=0, column=1, sticky='w', padx=4)
        ttk.Button(top, text='Set selected as Uma 1', command=self.set_uma1).grid(row=0, column=2, sticky='w')
        ttk.Label(top, text='Uma 2:', foreground='#C55A11', font=('Segoe UI', 9, 'bold')).grid(row=2, column=0, sticky='w')
        ttk.Label(top, textvariable=self.u2).grid(row=2, column=1, sticky='w', padx=4)
        ttk.Button(top, text='Set selected as Uma 2', command=self.set_uma2).grid(row=2, column=2, sticky='w')
        self.d1 = tk.StringVar(); self.d2 = tk.StringVar()
        self.dframes = []
        for row, var, col in ((1, self.d1, '#2E75B6'), (3, self.d2, '#C55A11')):     # rank + score, then the editable stats
            fr = ttk.Frame(top); fr.grid(row=row, column=1, columnspan=3, sticky='w', padx=4); self.dframes.append(fr)
            ttk.Label(fr, textvariable=var, foreground=col, font=('Consolas', 9, 'bold'), width=12).pack(side='left')
        self.planned = tk.BooleanVar(value=True)
        self.ctl = [self._controls(top, 0, 0), self._controls(top, 2, 1)]
        bar = ttk.Frame(f); bar.pack(fill='x', pady=4)
        ttk.Checkbutton(bar, text='Include planned skills', variable=self.planned).pack(side='right')
        self.btn = ttk.Button(bar, text='Compare (alpha123 umalator)', command=self.run); self.btn.pack(side='left')
        self.use_kachi = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text='Also run on Kachi Dev (survival rate, cross-check)', variable=self.use_kachi,
                        command=lambda: self.btn.configure(text='Compare (alpha123 + Kachi Dev)' if self.use_kachi.get() else
                                                           'Compare (alpha123 umalator)')).pack(side='left', padx=6)
        ttk.Button(bar, text='Open in umalator', command=lambda: self.open('alpha')).pack(side='left', padx=6)
        ttk.Button(bar, text='Open in Kachi Dev', command=lambda: self.open('kachi')).pack(side='left')
        ttk.Label(bar, textvariable=self.info, foreground=RUN_FG).pack(side='left', padx=10)

        body = ttk.Frame(f); body.pack(fill='both', expand=True)
        left = ttk.Frame(body); left.pack(side='left', fill='both', expand=True)
        self.sum = tk.StringVar(); self.kachi_txt = tk.StringVar()
        ttk.Label(left, text='Distance difference (umalator), in lengths: negative = Uma 1 faster, positive = Uma 2 faster',
                  foreground='#555').pack(anchor='w')
        ttk.Label(left, textvariable=self.sum, font=('Consolas', 11, 'bold')).pack(anchor='w', pady=2)
        self.canvas = tk.Canvas(left, height=150, background='white', highlightthickness=0); self.canvas.pack(fill='both', expand=True)
        self.canvas.bind('<Configure>', lambda e: self.redraw())
        kf = ttk.LabelFrame(left, text='Kachi Dev (cross-check; it estimates some skills wrongly)', padding=4); kf.pack(side='bottom', fill='x', pady=4, before=self.canvas)      # (the chart shrinks, not this)
        kl = ttk.Label(kf, textvariable=self.kachi_txt, justify='left', wraplength=500); kl.pack(anchor='w')
        right = ttk.Frame(body); right.pack(side='left', fill='both', expand=True, padx=(8, 0))
        rb = ttk.Frame(right); rb.pack(fill='x')
        ttk.Label(rb, text='Race shown:').pack(side='left')
        self.which = tk.StringVar(value='meanrun')
        for k, t in RUNS: ttk.Radiobutton(rb, text=t, value=k, variable=self.which, command=self.fill_runs).pack(side='left', padx=3)
        tv = ttk.Frame(right); tv.pack(fill='both', expand=True)
        self.t1 = self._table(tv, 'Uma 1'); self.t2 = self._table(tv, 'Uma 2')
        # Kachi Dev's long notes wrap in the space the race details on the right leave free
        body.bind('<Configure>', lambda e: kl.configure(wraplength=max(400, min(e.width - right.winfo_reqwidth() - 40, e.width // 2 - 40))))

    def _table(self, parent, title):
        fr = ttk.Frame(parent); fr.pack(side='left', fill='both', expand=True, padx=2)
        t = ttk.Treeview(fr, columns=('k', 'v'), show='headings', height=9)
        t.heading('k', text=title); t.heading('v', text='')
        t.column('k', width=190); t.column('v', width=120, anchor='e')
        t.pack(fill='both', expand=True)
        return t

    def refresh(self):
        pass                                        # Uma 1 / Uma 2 are set with their buttons, not by the list selection

    def set_uma1(self):
        it = self.app.selected_item()
        if it: self.uma1 = it; self.defaults(0); self.relabel()

    def set_uma2(self):
        it = self.app.selected_item()
        if it: self.uma2 = it; self.defaults(1); self.relabel()

    def relabel(self):
        """names (with labels) and attributes of Uma 1 / Uma 2"""
        for it, u, d in ((self.uma1, self.u1, self.d1), (self.uma2, self.u2, self.d2)):
            if it: u.set(self.uma_text(it)); d.set(self.rank_score(it))
        if self.uma2: self.app.show_uma2(self.uma_text(self.uma2))
        if hasattr(self.app, 'inherit_tab'): self.app.inherit_tab.update()       # it shows the same Uma 1 / Uma 2

    def _controls(self, top, row, i):
        """style and aptitude menus of one uma (default from the uma when it is set, editable)"""
        fr = ttk.Frame(top); fr.grid(row=row, column=3, sticky='w', padx=(16, 0))
        sb = StyleBox(fr, 'Style:', on_change=lambda: self.style_changed(i)); sb.frame.pack(side='left')
        apts = {}
        for k, t in (('distanceAptitude', 'Dist'), ('surfaceAptitude', 'Surf'), ('strategyAptitude', 'Style apt')):
            ttk.Label(fr, text=t).pack(side='left', padx=(8, 2))
            v = tk.StringVar(); ttk.Combobox(fr, textvariable=v, values=APT_LETTERS, state='readonly', width=3).pack(side='left')
            apts[k] = v
        ttk.Button(fr, text='Reset', width=6, command=lambda: self.defaults(i)).pack(side='left', padx=6)
        stb = StatBox(self.dframes[i]); stb.frame.pack(side='left', padx=(6, 0))
        stb.frame.winfo_children()[-1].destroy()            # the row's Reset button resets stats too
        self.statbox = getattr(self, 'statbox', []) + [stb]
        return sb, apts

    def item(self, i):
        return self.uma1 if i == 0 else self.uma2

    def defaults(self, i):
        """style and aptitudes back to the uma's own (for the selected race)"""
        it = self.item(i)
        if not it: return
        sb, apts = self.ctl[i]; sb.follow(it, force=True); self.statbox[i].follow(it, force=True)
        u = self.app.uma_json(it, False)
        for k, v in apts.items(): v.set(u[k])

    def style_changed(self, i):
        it = self.item(i)
        if it: self.ctl[i][1]['strategyAptitude'].set(vc.style_apt(it[1], self.ctl[i][0].get()))

    def uma_for(self, i):
        it = self.item(i); sb, apts = self.ctl[i]
        u = vc.restyle(self.app.uma_json(it, self.planned.get()), it[1], sb.get())
        return self.statbox[i].apply(dict(u, **{k: v.get() for k, v in apts.items() if v.get()}))

    def umas(self):
        it1 = self.uma1
        if not it1 or not self.uma2:
            messagebox.showinfo('Compare', 'Select an uma in the list and press "Set selected as Uma 1", then the same for Uma 2.'); return None
        if self.app.no_stats(it1, 'Compare') or self.app.no_stats(self.uma2, 'Compare'): return None
        try: return self.uma_for(0), self.uma_for(1), it1
        except ValueError as e:
            messagebox.showerror('Compare', f'Stats: {e}' if str(e)[:1].isupper() else 'Stats must be numbers.'); return None

    def alpha_url(self):
        """umalator Compare link with Uma 1 and Uma 2 as set here (style, aptitudes, stats), or None"""
        u = self.umas()
        if not u: return None
        u1, u2, it1 = u
        return vc.UMALATOR + '#' + vc._pack(vc.alpha_state(self.app.race(), u1, u2, self.app.sim_opts(), vc.hint_levels(it1[1]), chartMode='all'))

    def open(self, site):
        u = self.umas()
        if not u: return
        u1, u2, it1 = u; race = self.app.race(); op = self.app.sim_opts()
        if not self.app.check_course(): return
        if site == 'alpha':
            os.startfile(self.alpha_url())
        else:
            self.app.kachi_tip(u1, u2); os.startfile(vc.kachi_link(race, u1, u2, op, mood=u1['mood']))

    def run(self):
        u = self.umas()
        if not u or not self.app.check_course(): return
        u1, u2, it1 = u; race = self.app.race(); op = self.app.sim_opts(); n = int(op['nsamples'])
        alpha = vc.UMALATOR + '#' + vc._pack(vc.alpha_state(race, u1, u2, op, vc.hint_levels(it1[1]), chartMode='all'))
        self.dropped = [vc.kachi_fit(u1)[1:], vc.kachi_fit(u2)[1:]]
        jobs = [('compare', alpha, {'n': n})]
        if self.use_kachi.get(): self.app.kachi_tip(u1, u2); jobs.append(('kachi', vc.kachi_link(race, u1, u2, op, mood=u1['mood']), {'n': n}))
        self.start(jobs, self.done)

    def done(self, out):
        self.res = out[0]; self.kachi = out[1] if len(out) > 1 else None
        self.info.set(f'Results from {datetime.datetime.now():%H:%M} ({len(self.res["results"])} races).')
        s = summary(self.res['results'])
        self.sum.set(f"Min {s['min']:+.2f} L   Max {s['max']:+.2f} L   Mean {s['mean']:+.2f} L   Median {s['median']:+.2f} L")
        k = self.kachi or {}; ks = summary(k.get('results') or []); st = k.get('stamina') or {}
        lines = []
        if st:
            lines.append(f"Survival rate (Kachi Dev):  Uma 1 {st['uma1']['survival']:.1f}%   Uma 2 {st['uma2']['survival']:.1f}%"
                         f"      (full spurt: Uma 1 {st['uma1']['spurt']:.1f}%, Uma 2 {st['uma2']['spurt']:.1f}%)")
        if ks:
            lines.append(f"Distance diff (Kachi Dev):  Mean {ks['mean']:+.2f} L   Median {ks['median']:+.2f} L   "
                         f"Min {ks['min']:+.2f} L   Max {ks['max']:+.2f} L")
        for i, (names, no_outfit) in enumerate(self.dropped):
            if names or no_outfit:
                lines.append(f"Uma {i + 1}: Kachi Dev can't simulate " + ', '.join((['its outfit (unique skill)'] if no_outfit else []) + names)
                             + ' - left out of its run, so its numbers for this uma are lower.')
        if k.get('failed'): lines.insert(0, f"Skipped, Kachi Dev failed: {k['failed']}\nThe umalator's results above are complete.")
        if self.kachi is None: lines = ['Not run (tick "Also run on Kachi Dev" to cross-check and get survival rates).']
        self.kachi_txt.set('\n'.join(lines) or 'No Kachi Dev results.')
        self.redraw(); self.fill_runs()

    def redraw(self):
        if self.res: histogram(self.canvas, self.res['results'], split=True)

    def fill_runs(self):
        for t in (self.t1, self.t2): t.delete(*t.get_children())
        if not self.res: return
        rd = self.res['runData'] or {}; r = rd.get(self.which.get()); n = len(self.res['results']) or 1
        if not r: return
        db = vc.skills_db()
        for i, t in enumerate((self.t1, self.t2)):
            rows = [('Time to finish', f"{r['finish'][i]:.4f} s" if r['finish'][i] is not None else ''),
                    ('Full spurt rate', f"{100 * rd['nspurt'][i] / n:.2f}%"),
                    ('Start delay', f"{r['sdly'][i]:.4f} s"), ('Top speed', f"{r['top'][i]:.2f} m/s"),
                    ('Time in downhill speedup mode', f"{r['dh'][i]:.2f} s")]
            for k, v in rows: t.insert('', 'end', values=(k, v))
            for sid, poss in r['sk'][i]:
                if sid in ('kakari', 'itidoriarasoi'):
                    name = 'Rushed (kakari)' if sid == 'kakari' else 'Spot Struggle'
                else: name = db.get(sid, (sid,))[0]
                for p in poss:
                    t.insert('', 'end', values=(name, f'{p[0]:.2f} m' if p[1] == -1 else f'{p[0]:.2f} – {p[1]:.2f} m'))


class StaminaTab(SimTab):
    def __init__(self, app, nb):
        super().__init__(app, nb, 'Stamina')
        f = self.frame; self.res = None; self.kachi = None; self.uma = None; self.dist = None
        top = ttk.Frame(f); top.pack(fill='x')
        self.u1 = tk.StringVar()
        ttk.Label(top, text='Uma:', font=('Segoe UI', 9, 'bold')).pack(side='left')
        ttk.Label(top, textvariable=self.u1).pack(side='left', padx=4)
        self.d1 = tk.StringVar()
        ttk.Label(f, textvariable=self.d1, font=('Consolas', 9)).pack(anchor='w')
        self.force = tk.BooleanVar(value=True); self.debuf = tk.BooleanVar(value=False); self.planned = tk.BooleanVar(value=True)
        ttk.Checkbutton(top, text='Force full spurt', variable=self.force).pack(side='left', padx=12)
        ttk.Checkbutton(top, text='Use Uma 2 (Compare tab) as debuffer', variable=self.debuf).pack(side='left')
        ttk.Checkbutton(top, text='Include planned skills', variable=self.planned).pack(side='left', padx=12)
        self.style = StyleBox(top, 'Style:'); self.style.frame.pack(side='left', padx=6)
        self.stats = StatBox(f); self.stats.frame.pack(anchor='w', pady=(4, 0))
        self.deb_txt = tk.StringVar(value='Uma 2 (debuffer): not set'); ttk.Label(self.stats.frame, textvariable=self.deb_txt, foreground='#C55A11').pack(side='left', padx=(24, 0))
        bar = ttk.Frame(f); bar.pack(fill='x', pady=4)
        self.btn = ttk.Button(bar, text='Calculate stamina (umalator + Kachi Dev survival)', command=self.run); self.btn.pack(side='left')
        ttk.Button(bar, text='Open in umalator', command=lambda: self.open('alpha')).pack(side='left', padx=6)
        ttk.Button(bar, text='Open in Kachi Dev', command=lambda: self.open('kachi')).pack(side='left')
        ttk.Label(bar, textvariable=self.info, foreground=RUN_FG).pack(side='left', padx=10)
        # the key results first: full spurt rate and survival rate
        key = ttk.LabelFrame(f, text='Results', padding=6); key.pack(fill='x', pady=(2, 6))
        self.spurt = tk.StringVar(); self.surv = tk.StringVar(); self.down = tk.StringVar(); self.kachi_txt = tk.StringVar(); self.req = tk.StringVar()
        big = ('Segoe UI', 14, 'bold')
        ttk.Label(key, text='Full spurt rate (umalator):', font=('Segoe UI', 12)).grid(row=0, column=0, sticky='w')
        ttk.Label(key, textvariable=self.spurt, font=big, foreground='#2E75B6').grid(row=0, column=1, sticky='w', padx=8)
        ttk.Label(key, text='Survival rate (Kachi Dev):', font=('Segoe UI', 12)).grid(row=1, column=0, sticky='w')
        ttk.Label(key, textvariable=self.surv, font=big, foreground='#2E7D32').grid(row=1, column=1, sticky='w', padx=8)
        rq = ttk.Frame(key); rq.grid(row=2, column=0, columnspan=2, sticky='w', pady=(4, 0))
        ttk.Label(rq, text='Stamina required for', font=('Segoe UI', 10)).pack(side='left')
        self.perc = tk.StringVar(value='95')
        sp = ttk.Spinbox(rq, from_=1, to=100, textvariable=self.perc, width=4, command=self.fill); sp.pack(side='left', padx=3)
        self.perc.trace_add('write', lambda *_: self.fill())
        ttk.Label(rq, text='% full spurt rate:', font=('Segoe UI', 10)).pack(side='left')
        ttk.Label(rq, textvariable=self.req, font=('Segoe UI', 10, 'bold')).pack(side='left', padx=4)
        ttk.Label(key, textvariable=self.kachi_txt, foreground='#777', justify='left', wraplength=900).grid(row=3, column=0, columnspan=2, sticky='w')
        # remaining HP: secondary
        hpf = ttk.LabelFrame(f, text='Remaining HP (umalator) - details', padding=4); hpf.pack(fill='both', expand=True)
        self.sum = tk.StringVar()
        ttk.Label(hpf, text='With "Force full spurt" this includes the stamina needed for a full last spurt, so it can be negative even '
                            'if the uma finishes.', foreground='#777', wraplength=900).pack(anchor='w')
        ttk.Label(hpf, textvariable=self.sum, font=('Consolas', 9)).pack(anchor='w')
        ttk.Label(hpf, textvariable=self.down, font=('Segoe UI', 9)).pack(anchor='w')
        self.canvas = tk.Canvas(hpf, height=90, background='white', highlightthickness=0); self.canvas.pack(fill='both', expand=True)
        self.canvas.bind('<Configure>', lambda e: self.redraw())

    def refresh(self):
        it = self.app.selected_item()
        self.u1.set(self.uma_text(it)); self.d1.set(self.uma_details(it)); self.style.follow(it); self.stats.follow(it)

    def inputs(self):
        it = self.app.selected_item()
        if not it: messagebox.showinfo('Stamina', 'Select an uma in the list.'); return None
        if self.app.no_stats(it, 'Stamina') or self.debuf.get() and self.app.no_stats(self.app.compare_tab.uma2, 'Stamina'): return None
        if not self.app.check_course(): return None
        u = vc.restyle(self.app.uma_json(it, self.planned.get()), it[1], self.style.get())
        try: u = self.stats.apply(u)
        except ValueError as e: messagebox.showerror('Stamina', f'Stats: {e}' if str(e)[:1].isupper() else 'Stats must be numbers.'); return None
        cmp_ = self.app.compare_tab
        try: deb = cmp_.uma_for(1) if self.debuf.get() and cmp_.uma2 else None
        except ValueError: messagebox.showerror('Stamina', "Uma 2's stats in the Compare tab must be numbers."); return None
        return it, u, deb

    def alpha_url(self):
        """umalator Stamina calculator link with this tab's uma (style, stats) and debuffer, or None"""
        x = self.inputs()
        if not x: return None
        it, u, deb = x
        more = dict(chartMode='all'); more.update({'debufUma': deb} if deb else {})
        return vc.UMALATOR + 'stamina#' + vc._pack(vc.alpha_state(self.app.race(), u, None, self.app.sim_opts(), vc.hint_levels(it[1]), **more))

    def open(self, site):
        x = self.inputs()
        if not x: return
        it, u, deb = x; race = self.app.race(); op = self.app.sim_opts()
        if site == 'alpha':
            os.startfile(self.alpha_url())
        else:
            self.app.kachi_tip(u); os.startfile(vc.kachi_link(race, u, u, op, mood=u['mood']))

    def run(self):
        x = self.inputs()
        if not x: return
        it, u, deb = x; race = self.app.race(); op = self.app.sim_opts(); n = int(op['nsamples'])
        more = dict(chartMode='all'); more.update({'debufUma': deb} if deb else {})
        alpha = vc.UMALATOR + 'stamina#' + vc._pack(vc.alpha_state(race, u, None, op, vc.hint_levels(it[1]), **more))
        self.uma = u; self.dist = (vc.courses().get(race['courseId']) or {}).get('distance', 2000)
        self.dropped = vc.kachi_fit(u)[1:]; self.app.kachi_tip(u)
        self.start([('stamina', alpha, {'n': n, 'force': self.force.get()}),
                    ('kachi', vc.kachi_link(race, u, u, op, mood=u['mood']), {'n': n})], self.done)

    def done(self, out):
        self.res, self.kachi = out
        self.info.set(f'Results from {datetime.datetime.now():%H:%M} ({len(self.res["remainingHp"])} races).')
        self.redraw(); self.fill()

    def redraw(self):
        if self.res: histogram(self.canvas, self.res['remainingHp'])

    def fill(self):
        if not self.res: return
        r = self.res; s = summary(r['remainingHp']); n = s['n']
        self.sum.set(f"Min {round(s['min'])} HP   Max {round(s['max'])} HP   Mean {round(s['mean'])} HP   Median {round(s['median'])} HP")
        self.spurt.set(f"{100 * (r['nspurt'] or 0) / n:.1f}%")
        try:
            p = max(1, min(100, int(self.perc.get())))
            req = sorted(r['requiredHp']); hp = req[math.ceil(len(req) * p / 100) - 1]
            self.req.set(str(round(max_hp_to_stamina(self.uma['strategy'], hp, self.dist))))
        except Exception:
            self.req.set('')
        d = r['downhillSave']
        if d: self.down.set(f"HP saved on downhills: {round(min(d))} – {round(max(d))} (avg {round(sum(d) / len(d))})")
        st = (self.kachi or {}).get('stamina') or {}
        bad = (self.kachi or {}).get('failed'); self.surv.set(f"{st['uma1']['survival']:.1f}%" if st else 'skipped' if bad else 'no result')
        lines = [f"Kachi Dev's own full spurt rate: {st['uma1']['spurt']:.1f}%. The full spurt rate is the real one whether or not "
                 "'Force full spurt' is on."] if st else [f'Skipped, Kachi Dev failed: {bad}' if bad else 'No Kachi Dev results.']
        names, no_outfit = self.dropped
        if names or no_outfit:
            lines.append("Kachi Dev can't simulate " + ', '.join((['its outfit (unique skill)'] if no_outfit else []) + names) + ' - left out of its run.')
        self.kachi_txt.set('\n'.join(lines))


STATS = (('speed', 'Speed'), ('stamina', 'Stamina'), ('power', 'Power'), ('guts', 'Guts'), ('wisdom', 'Wit'))
APTS = (('distanceAptitude', 'Distance'), ('surfaceAptitude', 'Surface'), ('strategyAptitude', 'Style'))


class MarginalTab(SimTab):
    """length gained per stat (+100 as entered and / or +100 real stat, one stat at a time) and by S instead of A aptitude.
    alpha123 umalator only; it does not run by itself (8 to 13 umalator compares)."""
    PLAIN_COLS = ('p_used', 'p_after', 'p_mean', 'p_median', 'p_per'); REAL_COLS = ('r_used', 'r_after', 'r_mean', 'r_median', 'r_per')
    def __init__(self, app, nb):
        super().__init__(app, nb, 'Stat Marginal Gains')
        f = self.frame; self.out = None; self.meta = None
        top = ttk.Frame(f); top.pack(fill='x')
        self.u1 = tk.StringVar(); self.d1 = tk.StringVar()
        ttk.Label(top, text='Uma:', font=('Segoe UI', 9, 'bold')).pack(side='left')
        ttk.Label(top, textvariable=self.u1).pack(side='left', padx=4)
        self.planned = tk.BooleanVar(value=True)
        ttk.Checkbutton(top, text='Include ticked skills', variable=self.planned).pack(side='left', padx=12)
        self.style = StyleBox(top, 'Style:'); self.style.frame.pack(side='left', padx=(0, 12))
        ttk.Label(top, text='Stat added (N):').pack(side='left')
        self.add = tk.StringVar(value='100')
        ttk.Spinbox(top, from_=1, to=1000, increment=10, textvariable=self.add, width=6).pack(side='left', padx=4)
        self.plain = tk.BooleanVar(value=True); self.real = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text='+N', variable=self.plain, command=self.show_modes).pack(side='left', padx=(8, 0))
        ttk.Checkbutton(top, text='+N real', variable=self.real, command=self.show_modes).pack(side='left', padx=(8, 0))
        ttk.Label(f, textvariable=self.d1, font=('Consolas', 9)).pack(anchor='w')
        self.stats = StatBox(f); self.stats.frame.pack(anchor='w', pady=(1, 0))
        bar = ttk.Frame(f); bar.pack(fill='x', pady=1)
        self.btn = ttk.Button(bar, text='Calculate marginal gains', command=self.run); self.btn.pack(side='left')
        ttk.Label(bar, textvariable=self.info, foreground=RUN_FG).pack(side='left', padx=10)
        self.desc = ttk.Label(f, text='One stat at a time vs the uma as it is. +N: as shown (1400 -> 1500). +N real: past 1200 the game halves stats, so +100 real is 1150 -> 1300, 1400 -> 1600. SP: filled in by Calculate L/SP (bottom right).',
                  foreground='#555', wraplength=1200, justify='left'); self.desc.pack(anchor='w')
        # the stat and aptitude tables side by side: one above the other, the aptitudes were cut off in a low window
        tabs = ttk.Frame(f); tabs.pack(fill='x', pady=(0, 2)); self.tabs = tabs; self.widths = {}
        self.st = ttk.Treeview(tabs, columns=('stat', 'now', 'real') + self.PLAIN_COLS + self.REAL_COLS, show='headings', height=6)
        for c, t, w in (('stat', 'Stat', 60), ('now', 'Now', 45), ('real', 'Real now', 60),
                        ('p_used', '+N', 50), ('p_after', 'Real after', 65), ('p_mean', 'Mean gain (L)', 85), ('p_median', 'Median gain (L)', 95), ('p_per', 'L per 100', 65),
                        ('r_used', '+N real', 65), ('r_after', 'Real after', 65), ('r_mean', 'Mean gain (L)', 85), ('r_median', 'Median gain (L)', 95), ('r_per', 'L per 100 real', 85)):
            self.st.heading(c, text=t); self.st.column(c, width=w, anchor='w' if c == 'stat' else 'e', stretch=False); self.widths[c] = w
        for _, t in STATS: self.st.insert('', 'end', iid=t, values=(t,))          # every row from the start, empty until calculated
        self.st.grid(row=0, column=0, sticky='nw')
        right = ttk.Frame(tabs); right.grid(row=0, column=1, sticky='nw', padx=(8, 0)); self.ap_widths = {}
        self.ap = ttk.Treeview(right, columns=('apt', 'now', 'mean', 'median'), show='headings', height=3)
        for c, t, w in (('apt', 'Aptitude', 70), ('now', 'Uma has', 60), ('mean', 'Mean gain (L)', 85), ('median', 'Median gain (L)', 95)):
            self.ap.heading(c, text=t); self.ap.column(c, width=w, anchor='w' if c == 'apt' else 'e', stretch=False); self.ap_widths[c] = w
        for _, t in APTS: self.ap.insert('', 'end', iid=t, values=(t,))
        self.ap.pack(anchor='w'); self.show_modes(); tabs.bind('<Configure>', lambda e: self.fit())
        ttk.Label(right, text='Length gained by S instead of A aptitude\n(others as the uma has them for this race).', foreground='#555', justify='left').pack(anchor='w', pady=(2, 0))

        low = ttk.Frame(f); low.pack(side='bottom', fill='x', pady=(2, 0), before=self.desc)   # packed first: never cut off
        # ---- two sets of stat gains (entered as is, not real stat), each against the uma as it is
        cf = ttk.LabelFrame(low, text='Compare two sets of stat gains (added as entered - not real stat)', padding=4)
        cf.pack(side='left', fill='both', expand=True)
        self.sets = []
        for c, t in enumerate(('', 'Spd', 'Sta', 'Pow', 'Gut', 'Wit', 'SP')): ttk.Label(cf, text=t).grid(row=0, column=c)
        self.sp_entries = []
        for r, name in ((1, 'Set A'), (2, 'Set B')):
            ttk.Label(cf, text=name, font=('Segoe UI', 9, 'bold')).grid(row=r, column=0, sticky='w', padx=(0, 4))
            vs = {}
            for c, (k, _) in enumerate(STAT_KEYS + (('sp', 'SP'),), start=1):
                v = tk.StringVar(value='0'); e = ttk.Entry(cf, textvariable=v, width=6); e.grid(row=r, column=c, padx=1)
                vs[k] = v
                if k == 'sp': e.configure(state='disabled'); self.sp_entries.append(e)
            self.sets.append(vs)
        self.cmp_btn = ttk.Button(cf, text='Compare sets (2 compares)', command=self.run_sets); self.cmp_btn.grid(row=1, column=7, rowspan=2, padx=8)
        self.sets_txt = tk.StringVar(value='SP is unlocked once L/SP has been estimated (right).')
        ttk.Label(cf, textvariable=self.sets_txt, font=('Consolas', 9), justify='left').grid(row=3, column=0, columnspan=8, sticky='w', pady=(4, 0))
        # ---- L / SP: what one more skill point is worth for this uma
        lf = ttk.LabelFrame(low, text='SP: estimated L / SP (does not run by itself)', padding=4); lf.pack(side='left', fill='both', padx=(8, 0))
        self.lsp_btn = ttk.Button(lf, text='Calculate L/SP', command=self.run_lsp); self.lsp_btn.pack(anchor='w')
        self.lsp = None; self.lsp_sp = 0; self.lsp_txt = tk.StringVar(); self.show_sp()
        self.lsp_help(); app.ab_mode_var.trace_add('write', lambda *_: self.lsp_help())
        ttk.Label(lf, textvariable=self.lsp_txt, justify='left', wraplength=380).pack(anchor='w', pady=(4, 0))

    def lsp_help(self):
        """how L/SP is estimated, with the auto build menu's activation rate choice (until there is an estimate)"""
        if self.lsp is not None: return
        m = self.app.ab_mode(); how = self.app.AB_MODES['ratio' if m == 'win' else m]
        self.lsp_txt.set('Starts from the skills the uma already has plus the skills ticked in the Skill planner (counted as bought). Auto build goes on until full spurt '
                         f'and survival rates are 70% or more, then the SP left are spent on the skills with the best L/SP in one table; L / SP = what the next skills after them give, over about 200 SP. Weights: {how} (the auto build menu in the planner).')

    def refresh(self):
        it = self.app.selected_item()
        if self.style.key != item_key(it) and self.lsp is not None:          # another uma: its L/SP has to be estimated again
            self.lsp = None; self.lsp_txt.set('Calculate L/SP again for this uma.')
            for e in self.sp_entries: e.configure(state='disabled')
            self.show_sp()
        self.u1.set(self.uma_text(it)); self.d1.set(self.uma_details(it)); self.style.follow(it); self.stats.follow(it)

    def show_sp(self):
        """the SP row of the stat table: N more SP at the estimated L/SP (the game doesn't halve SP: the same under +N and +N real)"""
        try: add = self.meta_add if self.out else float(self.add.get().replace(',', '.'))
        except ValueError: add = 100
        if self.lsp is None: v = ('SP',) + ('',) * 12
        else: g = (f'{self.lsp_sp + add:g}', '-', f'{self.lsp * add:+.2f}', '-', f'{100 * self.lsp:.2f}'); v = ('SP', f'{self.lsp_sp:g}', '-') + g + g
        if self.st.exists('SP'): self.st.delete('SP')
        self.st.insert('', 'end', iid='SP', values=v)

    def baseline(self):
        """(item, uma JSON with the tab's style, typed stats and ticked skills) or None"""
        it = self.app.selected_item()
        if not it: messagebox.showinfo('Stat Marginal Gains', 'Select an uma in the list.'); return None
        if self.app.no_stats(it, 'Stat Marginal Gains'): return None
        if not self.app.check_course(): return None
        u = vc.restyle(self.app.uma_json(it, self.planned.get()), it[1], self.style.get())
        try: return it, self.stats.apply(u)
        except ValueError as e:
            messagebox.showerror('Stat Marginal Gains', f'Stats: {e}' if str(e)[:1].isupper() else 'Stats must be numbers.'); return None

    def _thread(self, work, done, btn):
        """run work(log) in the background; done(result) on the window thread"""
        if self.running: return
        self.running = True; btn.configure(state='disabled'); q = queue.Queue()
        def go():
            try: q.put(('done', work(lambda m: q.put(('log', m)))))
            except Exception as e: q.put(('error', str(e)))
        threading.Thread(target=go, daemon=True).start()
        def poll():
            try:
                while True:
                    k, v = q.get_nowait()
                    if k == 'log': self.info.set(v); continue
                    self.running = False; btn.configure(state='normal')
                    if k == 'error' and v == 'Cancelled': self.info.set('Cancelled.')
                    elif k == 'error': self.info.set(''); messagebox.showerror('Stat Marginal Gains', f'Could not finish:\n{v}')
                    else: done(v)
                    return
            except queue.Empty:
                pass
            self.app.after(300, poll)
        self.app.after(300, poll)

    def run_sets(self):
        x = self.baseline()
        if not x: return
        it, u = x; race = self.app.race(); op = self.app.sim_opts(); n = int(op['nsamples'])
        try:
            adds = [{k: float(v.get().replace(',', '.') or 0) for k, v in st.items()} for st in self.sets]
        except ValueError:
            messagebox.showerror('Stat Marginal Gains', 'The stat gains must be numbers (0 for none).'); return
        hints = vc.hint_levels(it[1]); jobs = []; capped = []
        for name, a in zip('AB', adds):
            u2 = dict(u)
            for k, _ in STAT_KEYS:
                v = int(round(u[k] + a[k]))
                if v > STAT_CAP: capped.append(f'{name} {k}')
                u2[k] = max(1, min(STAT_CAP, v))
            jobs.append(('compare', vc.UMALATOR + '#' + vc._pack(vc.alpha_state(race, u, u2, op, hints, chartMode='all')),
                         {'n': n, 'label': f'set {name}'}))
        def work(log):
            import umalator_site
            with umalator_site.Session(log) as S: return [S.job(*j) for j in jobs]
        def done(out):
            self.info.set(f'Sets compared at {datetime.datetime.now():%H:%M} ({n} races each).')
            lines = []; tot = []
            for name, a, c in zip('AB', adds, out):
                sm = summary(c['results'])                 # positive = with the gains faster
                what = ', '.join(f'+{a[k]:g} {t}' for k, t in STAT_KEYS + (('sp', 'SP'),) if a.get(k)) or 'nothing'
                line = f"Set {name} ({what}):  stats {sm['mean']:+.2f} L (median {sm['median']:+.2f})"
                total = sm['mean']
                if self.lsp is not None and a.get('sp'):
                    spl = a['sp'] * self.lsp; total += spl
                    line += f"   + {a['sp']:g} SP at {100 * self.lsp:.2f} L per 100 = {spl:+.2f} L"
                if self.lsp is not None: line += f"   = {total:+.2f} L with SP"
                lines.append(line); tot.append((sm['mean'], total))
            diff0 = tot[0][0] - tot[1][0]
            lines.append(f"Without SP: Set {'A' if diff0 >= 0 else 'B'} better by {abs(diff0):.2f} L")
            if self.lsp is not None:
                diff = tot[0][1] - tot[1][1]
                lines.append(f"With SP:    Set {'A' if diff >= 0 else 'B'} better by {abs(diff):.2f} L")
            if capped: lines.append('Capped at 2000: ' + ', '.join(capped))
            self.sets_txt.set('\n'.join(lines))
        self._thread(work, done, self.cmp_btn)

    def run_lsp(self):
        it = self.app.selected_item()
        if not it or it[0] != 'career':
            messagebox.showinfo('Stat Marginal Gains', 'Select a career in progress or a test build: L/SP is estimated from the '
                                'skills it can still learn. ' + self.app.MOCK_TIP); return
        x = self.baseline()
        if not x: return
        it, u = x; rec = it[1]; app = self.app
        style = self.style.get() or vc.default_strategy(rec)
        prec = dict(rec, force_strategy=style if style != vc.default_strategy(rec) else None)
        prec = dict(prec, stats=[u[k] for k, _ in STAT_KEYS])            # the typed stats
        ticks = [str(t) for t in app.plans.get(app.plan_key(rec), [])]                   # always: the build goes on from what is chosen already
        sp = rec.get('skill_points') or 0; mode = 'ratio' if app.ab_mode() == 'win' else app.ab_mode()       # (win rates are scaled with this estimate)
        try: cm = app.cm_id()
        except ValueError: cm = None
        S = [None]; say = [lambda m: None]; b = app.builder(rec, prec, None, S, lambda m: say[0]('L/SP: ' + m)); what = [mode]
        def work(log):
            import umalator_site, autobuild
            say[0] = log
            try: b.weights, label, _ = app.get_weights(what[0] if cm else 'off', cm, style, rec['card'], [], log)
            except Exception as e: return e
            b.on = app.special(cm, style, rec['card'], log)
            with umalator_site.Session(log=lambda m: None) as S[0]: return dict(autobuild.estimate_lsp(b, ticks), kept=len(ticks), label=label)
        def done(r):
            if isinstance(r, Exception):
                self.info.set('')
                def without(): what[0] = 'off'; self._thread(work, done, self.lsp_btn)
                app.weights_failed(mode, r, 'Stat Marginal Gains', without); return
            app.reload_hk()
            if r['lsp'] is None:
                self.lsp_txt.set('No skills left to learn past the build: L/SP could not be estimated.'); return
            self.lsp = r['lsp']; self.lsp_sp = sp; self.show_sp()
            for e in self.sp_entries: e.configure(state='normal')
            db = vc.skills_db(); g = sum(x[1] for x in r['next']); c = sum(x[2] for x in r['next'])
            self.lsp_txt.set(f"Estimated L/SP: {100 * self.lsp:.2f} L per 100 SP\n"
                             f"Started from the uma's {len(rec['skills'])} skills + {r['kept']} ticked; the best L/SP skills added: {r['added']} ({r['spent']} of {sp} SP spent). Next skills: "
                             + ', '.join(db.get(x[0], (x[0],))[0] for x in r['next'])
                             + f"  ({c} SP for {g:.2f} L)\nFull spurt {100 * r['rates'][0]:.0f}%, survival {f"{100 * r['rates'][1]:.0f}%" if r['rates'][1] else 'not checked'} before the estimate. Weights: {r['label']}.")
            self.info.set(f'L/SP estimated at {datetime.datetime.now():%H:%M} ({r["runs"]} Skill table runs).')
        self._thread(work, done, self.lsp_btn)

    def run(self):
        it = self.app.selected_item()
        if not it: messagebox.showinfo('Stat Marginal Gains', 'Select an uma in the list.'); return
        if self.app.no_stats(it, 'Stat Marginal Gains'): return
        if not self.app.check_course(): return
        u = vc.restyle(self.app.uma_json(it, self.planned.get()), it[1], self.style.get())
        try: u = self.stats.apply(u)
        except ValueError as e:
            messagebox.showerror('Stat Marginal Gains', f'Stats: {e}' if str(e)[:1].isupper() else 'Stats must be numbers.'); return
        race = self.app.race(); op = self.app.sim_opts(); n = int(op['nsamples'])
        try:
            add = float(self.add.get().replace(',', '.')); assert add > 0
        except Exception:
            messagebox.showerror('Stat Marginal Gains', 'Enter a positive amount of real stat to add, e.g. 100.'); return
        modes = [m for m, v in (('plain', self.plain), ('real', self.real)) if v.get()]
        if not modes:
            messagebox.showinfo('Stat Marginal Gains', 'Tick +N, +N real or both.'); return
        add = int(add) if add == int(add) else add
        hints = vc.hint_levels(it[1])
        link = lambda a, b: vc.UMALATOR + '#' + vc._pack(vc.alpha_state(race, a, b, op, hints, chartMode='all'))
        jobs, meta = [], []
        for k, name in STATS:
            now = int(u[k]); real = real_stat(now); byval = {}
            for m in modes:
                used = min(STAT_CAP, round(now + add if m == 'plain' else shown_stat(real + add)))
                added = used - now if m == 'plain' else real_stat(used) - real
                if used not in byval:                       # below 1200 +N and +N real are the same value: one compare for both
                    byval[used] = len(jobs)
                    jobs.append(('compare', link(u, dict(u, **{k: used})), {'n': n, 'label': f'{name} {now} -> {used}'}))
                meta.append(('stat', name, now, real, m, used, added, byval[used]))
        for k, name in APTS:
            meta.append(('apt', name, u[k], len(jobs)))
            jobs.append(('compare', link(dict(u, **{k: 'A'}), dict(u, **{k: 'S'})), {'n': n, 'label': f'{name} A vs S'}))
        self.meta = meta; self.meta_add = add
        self.start(jobs, self.done)

    def show_modes(self):
        """columns of the ticked kinds of gain, and how many compares they take"""
        p, r = self.plain.get(), self.real.get()
        self.st.configure(displaycolumns=('stat', 'now', 'real') + (self.PLAIN_COLS if p else ()) + (self.REAL_COLS if r else ()))
        self.btn.configure(text=f"Calculate marginal gains (alpha123 umalator, {'8 to 13' if p and r else '8'} compares)")
        self.fit()

    def fit(self):
        """column widths of both tables: together as wide as the tab, whichever kinds of gain are shown"""
        room = self.tabs.winfo_width() - 16
        if room < 200: return                             # (not on screen yet)
        cols = self.st.cget('displaycolumns'); k = room / (sum(self.widths[c] for c in cols) + sum(self.ap_widths.values()))
        for c in cols: self.st.column(c, width=int(self.widths[c] * k))
        for c, w in self.ap_widths.items(): self.ap.column(c, width=int(w * k))
        self.st.configure(displaycolumns=cols); self.ap.configure(displaycolumns='#all')          # (a table only takes its new width when its columns are set again)

    def done(self, out):
        self.out = out
        self.info.set(f'Results from {datetime.datetime.now():%H:%M} ({len(out[0]["results"])} races per compare).')
        self.st.heading('p_used', text=f'+{self.meta_add:g}'); self.st.heading('r_used', text=f'+{self.meta_add:g} real')
        for _, t in STATS: self.st.item(t, values=(t,) + ('',) * 12)              # (a kind of gain that wasn't calculated stays empty)
        for m in self.meta:
            s = summary(out[m[-1]]['results'])        # positive = Uma 2 (more stat / S) faster
            if m[0] == 'stat':
                _, name, now, real, mode, used, added, _ = m
                self.st.set(name, 'now', now); self.st.set(name, 'real', f'{real:g}')
                per = f"{100 * s['mean'] / added:.2f}" if added > 0 else 'at the cap'
                for c, v in zip(self.PLAIN_COLS if mode == 'plain' else self.REAL_COLS,
                                (used, f'{real_stat(used):g}', f"{s['mean']:+.2f}", f"{s['median']:+.2f}", per)): self.st.set(name, c, v)
            else:
                _, name, has, _ = m
                self.ap.item(name, values=(name, has, f"{s['mean']:+.2f}", f"{s['median']:+.2f}"))
        self.show_sp()


class SkillAnalyzerTab:
    """CM Skill Analyzer: every skill's usage and win rates for a CM and style, from hakuraku.moe UmaLogs"""
    COLS = (('name', 'Skill', 250, 'w'), ('kind', 'Version', 95, 'w'), ('group_usage', 'Group usage', 85, 'e'),
            ('usage', 'Usage', 70, 'e'), ('act', 'Act. rate', 70, 'e'),
            ('win_act', 'Win if activated', 105, 'e'), ('win_miss', 'Win if not activated', 125, 'e'),
            ('adj', 'Adjusted win rate', 115, 'e'), ('win_none', 'Win if not bought', 110, 'e'), ('owned', 'Entries', 90, 'e'))

    def __init__(self, app, nb):
        self.app = app; self.rows = []; self.running = False; self.q = queue.Queue()
        self.frame = ttk.Frame(nb, padding=6); nb.add(self.frame, text='CM Skill Analyzer')
        top = ttk.Frame(self.frame); top.pack(fill='x', pady=(0, 4)); self.mode = tk.StringVar(value='all')
        for v, t in (('all', 'All characters'), ('one', 'One character')): ttk.Radiobutton(top, text=t, value=v, variable=self.mode, command=self.show_mode).pack(side='left', padx=(0, 8))
        self.cm = app.cm               # the same CM as the main window's Race row: changing either sets the CM and its race conditions
        EventBox(app, top).pack(side='left', padx=(3, 12))
        self.style = StyleBox(top, 'Style:', on_change=lambda: self.app.sync_style(self.style)); self.style.frame.pack(side='left')
        self.style.set(app.pstyle.get() or 'Senkou')
        self.cm.trace_add('write', lambda *_: self.app.update_hk_buttons())
        import builds_tab                                    # (it imports this module)
        self.chars = builds_tab.CharacterSkills(app, self.frame, self.style)
        f = self.all = ttk.Frame(self.frame); self.show_mode()
        top = ttk.Frame(f); top.pack(fill='x')
        ttk.Label(top, text='Minimum usage %').pack(side='left', padx=(0, 3))
        self.min_use = tk.StringVar(value='5')
        sp = ttk.Spinbox(top, from_=0, to=100, increment=1, textvariable=self.min_use, width=5, command=self.fill); sp.pack(side='left')
        sp.bind('<Return>', lambda e: self.fill()); sp.bind('<FocusOut>', lambda e: self.fill())
        self.btn = ttk.Button(top, text='Run', command=self.run); self.btn.pack(side='left', padx=(12, 4))
        self.hk_btn = HkButton(top, 'Import Hakuraku', lambda: self.run(refresh=True), lambda: getattr(self, 'tree', None), 'Takes a few seconds, only the first time.'); self.hk_btn.pack(side='left', padx=(0, 12))
        ttk.Label(top, text='Sort by').pack(side='left')
        self.sort = tk.StringVar(value='adj')
        for v, t in (('adj', 'adjusted win rate'), ('group_usage', 'group usage rate'), ('usage', 'usage rate')):
            ttk.Radiobutton(top, text=t, value=v, variable=self.sort, command=self.fill).pack(side='left', padx=3)
        self.state = tk.Label(f, anchor='w'); self.state.pack(anchor='w', pady=(4, 0)); self.shown = None       # is there data for what is chosen?
        self.info = tk.StringVar(value='Choose a CM and style and press Run (uses the saved copy of hakuraku.moe UmaLogs, downloads it if '
                                       'there is none; Import Hakuraku downloads it again). Doesn\'t run by itself.')
        ttk.Label(f, textvariable=self.info, foreground=RUN_FG).pack(anchor='w')
        ttk.Label(f, text='Adjusted win rate = win rate if activated x activation rate + win rate if not activated x (1 - activation rate). '
                          'Usage = share of the style\'s race entries owning that skill version (hakuraku leaves debuffers out); group usage = '
                          'the usage of the group\'s versions added up (white, ○, ◎, gold, evolved; × left out). Each version is its own line, '
                          'and an inherited unique skill is separate from the uma\'s own unique skill. '
                          'Win rates are the uma\'s own wins in hakuraku\'s simulated CM races - they can be inaccurate.',
                  foreground='#777', wraplength=1100, justify='left').pack(anchor='w')
        tf = ttk.Frame(f); tf.pack(fill='both', expand=True, pady=(4, 0))
        self.tree = ttk.Treeview(tf, columns=[c for c, *_ in self.COLS], show='headings', height=12)
        for c, t, w, a in self.COLS:
            self.tree.heading(c, text=t, command=lambda c=c: self.sort_by(c)); self.tree.column(c, width=w, anchor=a, stretch=(c == 'name'))
        sb = tk.Scrollbar(tf, orient='vertical', command=self.tree.yview, width=16); self.tree.configure(yscrollcommand=sb.set)
        self.tree.grid(row=0, column=0, sticky='nsew'); sb.grid(row=0, column=1, sticky='ns')
        tf.rowconfigure(0, weight=1); tf.columnconfigure(0, weight=1)
        self.tree.tag_configure('gold', foreground='#9C6500'); self.tree.tag_configure('evo', foreground='#7030A0')
        self.custom = None                                   # a column heading clicked: sort by it instead

    def show_mode(self):
        """all characters (with activation rates), or one character (from the CM Build Analyzer's data): one at a time, they don't fit together"""
        on, off = (self.chars.frame, self.all) if self.mode.get() == 'one' else (self.all, self.chars.frame)
        off.pack_forget(); on.pack(fill='both', expand=True)

    def refresh(self):
        self.chars.refresh()                                 # the selected uma's character; all characters: independent of it

    def show_state(self):
        """is there saved data for the chosen CM and style, and is it the one in the table"""
        try: cm = self.app.cm_id()
        except ValueError: self.state.configure(text='\u25CB Hakuraku data: choose a CM', fg=GREY); return
        style = self.style.get() or 'Senkou'; c = vc.hk_copy(cm, style)
        s = data_state(f'{vc.event_tag(cm)} {dict(vc.STRATEGIES).get(style, style)}', c and c['fetched'], vc.hk_stale(cm, style))
        if c and self.shown != (cm, style) and not self.running: s['text'] += ', press Run to show it'
        self.state.configure(**s)

    def matches(self, cm, style):
        try: return self.app.cm_id() == int(cm) and (self.style.get() or 'Senkou') == style
        except ValueError: return False

    def sort_by(self, c):
        self.custom = (c, not (self.custom and self.custom[0] == c and self.custom[1])); self.fill()

    def run(self, refresh=False):
        """show the CM / style from the app's copy of the hakuraku data (downloaded if there is none, or refresh)"""
        if self.running: return
        try: cm = self.app.cm_id()
        except ValueError: messagebox.showinfo('CM Skill Analyzer', 'Enter a CM number.'); return
        style = self.style.get() or 'Senkou'
        c = vc.hk_copy(cm, style)
        if refresh and c and not confirm_reload(f'{vc.event_tag(cm)}, {dict(vc.STRATEGIES).get(style, style)}', c['fetched'], self.app): refresh = False
        new = refresh or not c
        self.running = True; self.btn.configure(state='disabled'); self.hk_btn.enable(False); self.custom = None
        def work():
            try: self.q.put(('done', vc.umalog_cm_table(cm, style, 0, log=lambda m: self.q.put(('log', m)), refresh=refresh)))
            except LookupError as e: self.q.put(('none', str(e)))
            except Exception as e: self.q.put(('error', str(e)))
        threading.Thread(target=work, daemon=True).start()
        self.meta = (cm, style, new)
        self.info.set(f'Downloading {vc.event_tag(cm)} from hakuraku.moe UmaLogs...' if new else f'Reading the saved copy of {vc.event_tag(cm)}...')
        self.app.after(200, self.poll)

    def poll(self):
        try:
            while True:
                k, v = self.q.get_nowait()
                if k == 'log': self.info.set(v); continue
                self.running = False; self.btn.configure(state='normal'); self.hk_btn.enable(True)
                if k == 'none': self.info.set(v); messagebox.showinfo('CM Skill Analyzer', v); return
                if k == 'error': self.info.set(''); messagebox.showerror('CM Skill Analyzer', f'Could not read hakuraku.moe UmaLogs:\n{v}'); return
                self.rows, label, _ = v; cm, style, new = self.meta; self.shown = (cm, style)
                sname = next((n for c, n in vc.STRATEGIES if c == style), style)
                self.label = f'UmaLogs {label}, {sname}'; self.fill()
                if new: self.app.hk_downloaded(cm, style, run_analyzer=False)    # the planner may show this CM / style
                else: self.app.update_hk_buttons()
                return
        except queue.Empty:
            pass
        self.app.after(300, self.poll)

    def fill(self):
        self.tree.delete(*self.tree.get_children())
        if not self.rows: return
        try: mn = float(self.min_use.get().replace(',', '.')) / 100
        except ValueError: mn = 0.05
        rows = [r for r in self.rows if r['usage'] >= mn]
        if self.custom:
            c, desc = self.custom
            rows.sort(key=lambda r: (r[c] is None, r[c] if isinstance(r[c], str) else -(r[c] or 0) if desc else (r[c] or 0)))
        else:
            k = self.sort.get(); rows.sort(key=lambda r: -(r[k] or 0))
        pct = lambda x: f'{100 * x:.1f}%' if x is not None else ''
        for r in rows:
            tag = 'gold' if r['kind'] in ('gold', 'unique') else 'evo' if r['kind'] == 'evolved' else ''
            self.tree.insert('', 'end', values=(r['name'], r['kind'], f"{100 * r['group_usage']:.1f}%", f"{100 * r['usage']:.1f}%", pct(r['act']), pct(r['win_act']),
                                                pct(r['win_miss']), pct(r['adj']), pct(r['win_none']), f"{r['owned']:,}"), tags=(tag,) if tag else ())
        self.info.set(f'{self.label}: {len(rows)} skill versions with usage of at least {100 * mn:g}% (of {len(self.rows)} read).')
