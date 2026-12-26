"""Comparison of two parent setups (opened from the Inheritance tab): SetupCompare, with the window that asks for the
parents (ParentPicker: the veteran list with filters) and the friend code search (FriendBar)."""
import tkinter as tk
from tkinter import ttk, messagebox

import inherit
import uma_multitool as vc
from inherit_tab import (COLOURS, GREY, SORTS, G1Viewer, KeyWindow, ONLY, SearchBox, SparkFinder, chance_diff, chance_text, name_of, named_stars, plus, signed, spark_name,
                         stars_text, table)

SLOTS = (('A', 10), ('A', 20), ('B', 10), ('B', 20))                # asked for in this order
SETUP_COL = {'A': '#2E75B6', 'B': '#C55A11'}
APTS = ((11, 'Turf'), (12, 'Dirt'), (31, 'Sprint'), (32, 'Mile'), (33, 'Medium'), (34, 'Long'), (21, 'Front'), (22, 'Pace'), (23, 'Late'), (24, 'End'))


def slot_name(n, base): return f'Setup {n}, parent {base // 10}'


def own_stars(tree, direct=False):
    """{spark: stars} a veteran brings as a parent: its own and its two parents' (the grandparents), or only its own"""
    return inherit.star_totals(tree, ('self',) if direct else ('self', 10, 20))


def of_band(stars, band): return {k: n for k, n in stars.items() if inherit.band(inherit.factor_kind(k * 100 + 1)) == band}


def white_total(stars):
    """(stars of the white sparks other than race sparks, stars of the race sparks)"""
    w = of_band(stars, 'white'); race = sum(n for k, n in w.items() if inherit.factor_kind(k * 100 + 1) == 'race'); return sum(w.values()) - race, race


def white_list(stars):
    """Right-Handed ○ 5 (+3): white sparks (+ race sparks for the same skill)"""
    out = []
    for k, own, rs in inherit.merge_races(of_band(stars, 'white')):
        n = sum(stars[r] for r in rs); out.append(f"{inherit.factor_name(k * 100 + 1)} " + ' '.join(([str(stars[k])] if own else []) + ([f'(+{n})'] if n else [])))
    return ', '.join(out)


def stars_list(stars, band):
    s = of_band(stars, band); return ', '.join(f'{inherit.factor_name(k * 100 + 1)} {s[k]}' for k in (inherit.pink_order(s) if band == 'pink' else sorted(s)))


def number(var):
    try: return max(0, int(var.get().strip() or 0))
    except ValueError: return 0


class FriendBar:
    """friend code search and the friends' parents found since the app started (in memory only, unless saved to the veteran list)"""
    def __init__(self, parent, src, win):
        self.src = src; self.win = win; self.shown = None; f = self.frame = ttk.Frame(parent)
        ttk.Label(f, text='Friend code').pack(side='left'); e = ttk.Entry(f, textvariable=src.code, width=18); e.pack(side='left', padx=4)
        e.bind('<Return>', lambda ev: self.search())
        ttk.Button(f, text='Search', command=self.search).pack(side='left')
        ttk.Button(f, text='uma.moe key...', command=lambda: KeyWindow(win)).pack(side='left', padx=4)
        ttk.Label(f, text='Loaded:').pack(side='left', padx=(12, 4)); self.pick = tk.StringVar()
        self.box = ttk.Combobox(f, textvariable=self.pick, state='disabled', width=50); self.box.pack(side='left')
        self.box.bind('<<ComboboxSelected>>', lambda ev: self.chosen())
        self.keep = ttk.Button(f, text='Save to veteran list', state='disabled', command=lambda: self.friend() and src.app.save_parents(self.friend())); self.keep.pack(side='left', padx=(6, 0))
        self.note = tk.StringVar(); ttk.Label(f, textvariable=self.note, foreground=GREY).pack(side='left', padx=8)
        src.listeners.append(self.refresh); f.bind('<Destroy>', lambda ev: ev.widget is f and src.listeners.remove(self.refresh)); self.refresh()

    def search(self):
        self.src.search_friend(lambda got: None, self.failed, self.note, self.win)

    def failed(self):
        self.shown = None
        if self.frame.winfo_exists(): self.refresh()

    def chosen(self): self.src.friend_pick = self.friend(); self.src.changed()

    def friend(self): return dict(self.src.friend_names()).get(self.pick.get())

    def refresh(self):
        names = self.src.friend_names(); now = ([id(g) for _, g in names], id(self.src.friend_pick), len(self.src.app.parents.recs))
        if now == self.shown: return
        self.shown = now; n = next((n for n, g in names if g is self.src.friend_pick), None)
        if names and not n: n, self.src.friend_pick = names[0]; self.shown = (now[0], id(self.src.friend_pick), now[2])      # the newest
        self.box.configure(values=[n for n, _ in names], state='readonly' if names else 'disabled')
        self.pick.set(n or 'none yet'); g = self.src.friend_pick if names else None
        kept = bool(g) and self.src.app.parents.has(g); self.keep.configure(state='normal' if g and not kept else 'disabled')
        self.note.set(('In the veteran list.' if kept else 'Kept until the app closes.') + (f" Listed {g['updated'][:10]}, {g['site']}." if g and g['updated'] else ''))


class ParentPicker:
    """the veteran list with filters: asks for one parent after the other"""
    COLS = (('it', 'IT', 28, 'center'), ('uma', 'Uma', 225, 'w'), ('label', 'Label', 80, 'w'), ('score', 'Score', 55, 'e'), ('aff', 'Affinity', 58, 'e'), ('g1', 'G1 wins', 58, 'e'), ('blue', 'Blue stars', 190, 'w'), ('pink', 'Pink stars', 190, 'w'),
            ('white', 'White (+race)', 95, 'e'), ('parents', 'Its parents', 290, 'w'), ('date', 'Date', 120, 'w'))

    def __init__(self, comparer, slot):
        self.cmp = comparer; self.src = src = comparer.src; self.slot = tk.StringVar(); self.shown = None; self.by = {}; self.job = None
        self.sort = ('date', True); w = self.win = tk.Toplevel(comparer.win); w.title('Choose the parents'); w.geometry('1430x780'); w.minsize(900, 480); w.transient(comparer.win)
        f = ttk.Frame(w, padding=8); f.pack(fill='both', expand=True)
        r = ttk.Frame(f); r.pack(fill='x'); self.radios = {}
        for s in SLOTS:
            b = self.radios[s] = ttk.Radiobutton(r, value=f'{s[0]}{s[1]}', variable=self.slot, command=self.refresh); b.pack(side='left', padx=(0, 16))
        self.head = tk.StringVar(); self.head_lab = ttk.Label(f, textvariable=self.head, font=('Segoe UI', 11, 'bold')); self.head_lab.pack(anchor='w', pady=(6, 2))

        lf = ttk.LabelFrame(f, text='Filter', padding=6); lf.pack(fill='x')
        r = ttk.Frame(lf); r.pack(fill='x', pady=1); ttk.Label(r, text='Uma or label').pack(side='left')
        self.text = self.var(); e = self.first = ttk.Entry(r, textvariable=self.text, width=24); e.pack(side='left', padx=4); e.bind('<Return>', lambda ev: self.tree.focus_set())
        ttk.Label(r, text='Its own parents include').pack(side='left', padx=(18, 4)); self.par = []
        for i in range(2):
            if i: ttk.Label(r, text='and').pack(side='left', padx=4)
            v = tk.StringVar(); SearchBox(r, v, src.charas, self.refresh, can_empty=True).entry.pack(side='left'); self.par.append(v)
        ttk.Checkbutton(r, text='Use only Independent Trainers', variable=src.only_indep, command=self.refresh).pack(side='left', padx=(18, 0))
        ttk.Button(r, text='Clear filters', command=self.clear).pack(side='right')
        self.min = {}
        for name, band, keys in (('Blue stars, at least', 'blue', [(i + 1, n) for i, n in enumerate(inherit.STATS)]), ('Pink stars, at least', 'pink', APTS)):
            r = ttk.Frame(lf); r.pack(fill='x', pady=1); ttk.Label(r, text=name, width=20, foreground=COLOURS[band]).pack(side='left')
            for k, t in ((band, 'Total'), *keys):
                ttk.Label(r, text=t).pack(side='left', padx=(0, 2)); v = self.min[k] = self.var()
                ttk.Spinbox(r, textvariable=v, from_=0, to=9, width=2).pack(side='left', padx=(0, 9))
        r = ttk.Frame(lf); r.pack(fill='x', pady=1); ttk.Label(r, text='White stars, at least', width=20).pack(side='left')
        ttk.Label(r, text='Total without race sparks').pack(side='left', padx=(0, 2)); v = self.min['white'] = self.var(); ttk.Spinbox(r, textvariable=v, from_=0, to=199, width=4).pack(side='left', padx=(0, 9))
        self.finder = SparkFinder(lf, self.refresh, live=False, per_row=3, width=20, hint='(any colour: type a name, pick it; all of those added must be there)'); self.finder.frame.pack_configure(pady=1)
        self.direct = tk.BooleanVar(value=False)
        ttk.Checkbutton(lf, text='Count only the parent itself, without its own parents (the grandparents)', variable=self.direct, command=self.refresh).pack(anchor='w', pady=(2, 0))

        self.bar = FriendBar(f, src, w); self.bar.frame.pack(fill='x', pady=(6, 0))
        self.use = ttk.Button(self.bar.frame, text='Use this friend', command=self.paste); self.use.pack(side='left', padx=(6, 0), after=self.bar.box)
        self.info = tk.StringVar(); ttk.Label(f, textvariable=self.info, foreground=GREY).pack(anchor='w', pady=(4, 2))
        r = ttk.Frame(f); r.pack(side='bottom', fill='x', pady=(6, 0))
        self.ok = ttk.Button(r, text='Use the selected uma', command=self.take); self.ok.pack(side='left', padx=(0, 6)); ttk.Button(r, text='Close', command=w.destroy).pack(side='left')
        ttk.Label(r, text='or double-click it. The next empty place is asked for after that.', foreground=GREY).pack(side='left', padx=6)
        self.detail = tk.Text(f, height=4, wrap='word', font=('Segoe UI', 9), relief='flat', background=ttk.Style().lookup('TFrame', 'background') or '#F0F0F0', state='disabled'); self.detail.pack(side='bottom', fill='x', pady=(4, 0))
        fr, self.tree = table(f, self.COLS, 8); fr.pack(fill='both', expand=True)
        for c, text, *_ in self.COLS: self.tree.heading(c, text=text, command=lambda c=c: self.sort_by(c))
        self.tree.bind('<Double-1>', lambda ev: self.tree.identify_row(ev.y) and self.take()); self.tree.bind('<Return>', lambda ev: self.take()); self.tree.bind('<<TreeviewSelect>>', lambda ev: self.describe())
        src.listeners.append(self.refresh); w.bind('<Destroy>', lambda ev: ev.widget is w and self.closed()); w.bind('<Escape>', lambda ev: ev.widget is w and w.destroy())
        self.ask(slot); e.focus_set()

    def closed(self):
        self.src.listeners.remove(self.refresh)
        if self.job: self.win.after_cancel(self.job); self.job = None

    def var(self):
        """a filter typed in: the list follows shortly after the last key"""
        v = tk.StringVar(); v.trace_add('write', lambda *_: self.later()); return v

    def later(self):
        if self.job: self.win.after_cancel(self.job)
        self.job = self.win.after(200, self.refresh)

    def ask(self, slot): self.slot.set(f'{slot[0]}{slot[1]}'); self.refresh()

    def now(self): return self.slot.get()[0], int(self.slot.get()[1:])

    # ---- filters
    def clear(self):
        for v in (self.text, *self.par, *self.min.values()): v.set('')
        self.direct.set(False); self.finder.clear()

    def sort_by(self, c):
        self.sort = (c, not self.sort[1] if c == self.sort[0] else c not in ('uma', 'label', 'parents')); self.refresh()

    def rows(self):
        """[(record, stars)] of the veterans that can be a parent; stars as counted now"""
        app = self.src.app; only = self.src.only_indep.get(); d = self.direct.get()
        return [(r, own_stars(r['tree'], d)) for k, r, _ in app.items if k == 'veteran' and not r.get('mock') and r.get('tree') and (not only or vc.is_independent(r) or r.get('parent'))]

    def passes(self, r, stars, every):
        q = self.text.get().lower().split(); name = f"{vc.uma_name(r['card'])} {vc.label_of(r)}".lower()
        if not all(w in name for w in q): return False
        want = [self.src.charas[v.get()] for v in self.par if v.get()]; has = [inherit.chara(r['tree'][p]['card']) for p in (10, 20) if p in r['tree']]
        if any(c not in has for c in want): return False
        for k, v in self.min.items():
            n = number(v)
            if n and (white_total(stars)[0] if k == 'white' else sum(of_band(stars, k).values()) if isinstance(k, str) else stars.get(k, 0)) < n: return False
        own = named_stars(own_stars(r['tree'], True)) if self.finder.wants_parents() else {}
        return self.finder.met(every, own)

    def refresh(self):
        if self.job: self.win.after_cancel(self.job); self.job = None
        n, base = slot = self.now(); st = self.cmp.state
        for s, b in self.radios.items():
            x = st[s[0]][s[1]]; b.configure(text=f"{slot_name(*s)}: {vc.outfit_info(x['tree']['self']['card'])[0] if x else 'empty'}")
        self.head.set(f'Choose {slot_name(*slot)}'); self.head_lab.configure(foreground=SETUP_COL[n])
        fr = self.bar.friend(); self.use.configure(state='normal' if fr else 'disabled', text=f'Use this friend as {n}{base // 10}')
        bad = self.cmp.taken(*slot); other = st[n][30 - base]; train = self.src.charas.get(st[n]['uma'])
        self.tree.configure(displaycolumns=[c for c, *_ in self.COLS if c != 'it' or not self.src.only_indep.get()])
        now = ([id(r) for _, r, _ in self.src.app.items], self.src.only_indep.get(), train, id(other), self.direct.get(), self.text.get(), [v.get() for v in (*self.par, *self.min.values())],
               self.finder.state(), self.sort, bad, dict(vc.manual_labels()))
        if now == self.shown: return
        self.shown = now; rows = self.rows(); keep = self.picked(); self.tree.delete(*self.tree.get_children()); self.by = {}; names = set(); hits = []; hidden = {}
        for r, stars in rows:
            every = named_stars(stars); names |= set(every)
            if not self.passes(r, stars, every): continue
            if inherit.chara(r['card']) in bad: k = bad[inherit.chara(r['card'])]; hidden[k] = hidden.get(k, 0) + 1; continue
            t = r['tree']; tot = {b: sum(of_band(stars, b).values()) for b in ('blue', 'pink')}; tot['white'] = w, race = white_total(stars)
            aff = inherit.affinities(inherit.tree_as_parents(train * 100 + 1, t, other and other['tree']))[10] if train else ''
            vals = ('✓' if vc.is_independent(r) else '', vc.uma_name(r['card']), vc.label_of(r) or '', r.get('score') or 0, aff, len(inherit.g1_wins(t['self'])), stars_list(stars, 'blue'), stars_list(stars, 'pink'), f'{w}★ (+{race}★)',
                    ' + '.join(name_of(t[p]) for p in (10, 20) if p in t), str(r.get('created') or '')[:16])
            hits.append((dict(zip([c for c, *_ in self.COLS], vals), **tot), vals, r))
        self.finder.names = sorted(names); c, down = self.sort
        hits.sort(key=lambda h: h[0][c].lower() if isinstance(h[0][c], str) else h[0][c], reverse=down)
        for _, vals, r in hits:
            i = self.tree.insert('', 'end', values=vals); self.by[i] = r
            if r is keep: self.tree.selection_set(i); self.tree.see(i)
        self.info.set(f"{len(hits)} of {len(rows)} {'Independent Trainers' if self.src.only_indep.get() else 'veterans'}." + ''.join(f' {k} hidden: {why}.' for why, k in hidden.items()) + (f" Affinity: as a parent of {st[n]['uma']}" + (', the other parent included.' if other else ', without another parent yet.') if train else ' Affinity: choose the uma to train first.') + ' Click a heading to sort.'); self.describe()

    # ---- choosing
    def picked(self):
        s = self.tree.selection(); return self.by.get(s[0]) if s else None

    def describe(self):
        r = self.picked(); text = ''
        if r:
            stars = own_stars(r['tree'], self.direct.get())
            text = f"Green: {stars_list(stars, 'green') or 'none'}\nWhite: " + (white_list(stars) or 'none')
        self.detail.configure(state='normal'); self.detail.delete('1.0', 'end'); self.detail.insert('1.0', text); self.detail.configure(state='disabled')
        self.ok.configure(state='normal' if r else 'disabled')

    def take(self):
        r = self.picked()
        if r and self.cmp.put(*self.now(), dict(tree=r['tree'], friend=None), self.win): self.next()

    def paste(self):
        if self.cmp.paste(*self.now(), self.win): self.next()

    def next(self):
        """on to the next empty place; done when there is none"""
        i = SLOTS.index(self.now()); s = next((s for s in SLOTS[i + 1:] + SLOTS[:i] if not self.cmp.state[s[0]][s[1]]), None)
        if s: self.tree.selection_set(()); self.ask(s)
        else: self.win.destroy(); self.cmp.win.focus_set()


class SetupCompare:
    """window comparing two parent setups: stat gains and stars. state = {'A' / 'B': {10, 20: dict(tree, friend = trainer or None) or None, 'uma': name}}"""
    BLUE = (('stat', 'Blue spark', 125, 'w'), *((f'{k}{s}', f'{t} {n}', w, 'e') for k, t, w in (('total', 'Projected', 88), ('base', 'Base', 62),
            ('ctotal', 'Proj. cap', 84), ('cap', 'Cap', 58), ('stars', 'Stars', 62)) for s, n in (('d', 'B-A'), ('a', 'A'), ('b', 'B'))))
    COLS = (('name', 'Spark', 220, 'w'), ('rd', 'Whole career B-A', 115, 'e'), ('ra', 'Whole career A', 115, 'e'), ('rb', 'Whole career B', 115, 'e'),
            ('ed', 'Per event B-A', 95, 'e'), ('ea', 'Per event A', 110, 'e'), ('eb', 'Per event B', 110, 'e'),
            ('sd', 'Stars B-A', 75, 'e'), ('sa', 'Stars A', 85, 'e'), ('sb', 'Stars B', 85, 'e'), ('x', '', 20, 'w'))

    def __init__(self, app, src, ask=True):
        self.app = app; self.src = src; self.shown = None; self.picker = None; self.lab = {}; self.friend_btns = []; self.uma = {}; self.g1 = {}
        if not src.setup_ab: src.setup_ab = dict(same=True, **{n: {10: None, 20: None, 'uma': src.trainee.get()} for n in 'AB'})
        self.state = src.setup_ab
        w = self.win = tk.Toplevel(app); w.title('Compare parent setups'); w.geometry('1290x860'); w.minsize(900, 480)
        f = ttk.Frame(w, padding=8); f.pack(fill='both', expand=True)
        top = ttk.Frame(f); top.pack(fill='x')
        for i, n in enumerate('AB'):
            lf = tk.LabelFrame(top, text=f'Setup {n}', fg=SETUP_COL[n], font=('Segoe UI', 9, 'bold'), padx=6, pady=4); lf.grid(row=0, column=i, sticky='nsew', padx=(0, 4) if not i else (4, 0)); lf.columnconfigure(1, weight=1)
            ttk.Label(lf, text='Uma to train').grid(row=0, column=0, sticky='w'); r = ttk.Frame(lf); r.grid(row=0, column=1, columnspan=5, sticky='w', padx=6)
            v = self.uma[n] = tk.StringVar(value=self.state[n]['uma']); SearchBox(r, v, src.charas, lambda n=n: self.train(n)).entry.pack(side='left'); ttk.Label(r, text='(type a name)', foreground=GREY).pack(side='left', padx=4)
            for row, base in ((1, 10), (2, 20)):
                ttk.Label(lf, text=f'Parent {base // 10}').grid(row=row, column=0, sticky='w'); t = self.lab[n, base] = tk.StringVar()
                ttk.Label(lf, textvariable=t, width=10).grid(row=row, column=1, sticky='ew', padx=6)
                ttk.Button(lf, text='Choose...', command=lambda s=(n, base): self.choose_parent(s)).grid(row=row, column=2, pady=1)
                b = ttk.Button(lf, text='Paste friend', command=lambda s=(n, base): self.paste(*s)); b.grid(row=row, column=3, padx=3); self.friend_btns.append(b)
                ttk.Button(lf, text='✕', width=2, command=lambda s=(n, base): self.put(*s, None)).grid(row=row, column=4)
            r = ttk.Frame(lf); r.grid(row=3, column=0, columnspan=5, sticky='w', pady=(4, 0))
            ttk.Button(r, text='Save setup...', command=lambda n=n: self.save(n)).pack(side='left')
            b = ttk.Menubutton(r, text='Import setup'); m = tk.Menu(b, tearoff=False); m.configure(postcommand=lambda m=m, n=n: self.fill_menu(m, n)); b.configure(menu=m); b.pack(side='left', padx=6)
            ttk.Button(r, text='Common G1 Schedule...', command=lambda n=n: self.open_g1(n)).pack(side='left')
            top.columnconfigure(i, weight=1, uniform='s')
        self.same = tk.BooleanVar(value=self.state['same'])
        ttk.Checkbutton(f, text='Train the same uma with both setups', variable=self.same, command=lambda: self.train('A')).pack(anchor='w', pady=(4, 0))
        self.bar = FriendBar(f, src, w); self.bar.frame.pack(fill='x', pady=(4, 0))
        self.sort = tk.StringVar(value='default')
        r = ttk.Frame(f); r.pack(fill='x', pady=(6, 0)); ttk.Label(r, text='Sort by').pack(side='left')
        for v, t in (*SORTS, ('diff', 'Biggest star difference')): ttk.Radiobutton(r, text=t, value=v, variable=self.sort, command=lambda: self.refresh(True)).pack(side='left', padx=4)
        self.finder = SparkFinder(f, self.refresh)
        self.info = tk.StringVar(); ttk.Label(f, textvariable=self.info, wraplength=1240, justify='left').pack(anchor='w', pady=4)
        self.blue = ttk.Treeview(f, columns=[c for c, *_ in self.BLUE], show='headings', height=5, selectmode='none')
        for c, text, wd, a in self.BLUE: self.blue.heading(c, text=text); self.blue.column(c, width=wd, anchor=a)
        self.blue.tag_configure('blue', foreground=COLOURS['blue']); self.blue.pack(fill='x', pady=(0, 6))
        fr, self.tree = table(f, self.COLS, 10); fr.pack(fill='both', expand=True)
        src.listeners.append(self.refresh); w.bind('<Destroy>', lambda e: e.widget is w and src.listeners.remove(self.refresh)); self.refresh()
        empty = next((s for s in SLOTS if not self.state[s[0]][s[1]]), None)
        if ask and empty: self.choose_parent(empty)

    # ---- the setups
    def choose_parent(self, slot):
        if self.picker and self.picker.win.winfo_exists(): self.picker.ask(slot); self.picker.win.lift(); self.picker.win.focus_set()
        else: self.picker = ParentPicker(self, slot)

    def open_g1(self, n):
        def get():
            t = {b: self.state[n][b]['tree']['self'] for b in (10, 20) if self.state[n][b]}; return t, f'Setup {n}' + ('' if t else ': no parents chosen yet.')
        v = self.g1.get(n)
        if v and v.win.winfo_exists(): v.win.lift(); v.win.focus_set()
        else: self.g1[n] = G1Viewer(self.win, self.src, get)

    def taken(self, n, base):
        """{character: why it can't be this parent}"""
        s = self.state[n]; o = s[30 - base]; out = {}
        if s['uma'] in self.src.charas: out[self.src.charas[s['uma']]] = f"{s['uma']} is the uma to train"
        if o: c = o['tree']['self']['card']; out[inherit.chara(c)] = f'{vc.outfit_info(c)[0]} is already the other parent'
        return out

    def put(self, n, base, x, win=None):
        """set (or empty: None) one parent. -> done?"""
        why = x and self.taken(n, base).get(inherit.chara(x['tree']['self']['card']))
        if why: messagebox.showinfo(slot_name(n, base), f'This uma cannot be used here: {why}.', parent=win or self.win); return False
        self.state[n][base] = x; self.src.changed(); return True

    def paste(self, n, base, win=None):
        g = self.bar.friend()
        return bool(g) and self.put(n, base, dict(tree=g['tree'], friend=self.src.lent_by(g)), win)

    def train(self, n):
        self.state['same'] = self.same.get()
        for k in 'AB' if self.same.get() else n: self.uma[k].set(self.uma[n].get()); self.state[k]['uma'] = self.uma[n].get()
        self.src.changed()

    def fill_menu(self, m, n):
        m.delete(0, 'end'); cur = self.src.current()
        m.add_command(label='Parents shown in the Inheritance tab' + (f": {cur['title']}" if cur['tree'] else ' (none)'), state='normal' if cur['tree'] else 'disabled',
                      command=lambda: self.bring(n, cur['tree'], cur['friend']))
        m.add_separator()
        for name, s in self.src.names(): m.add_command(label=name, command=lambda s=s: self.bring(n, s['tree'], s['friend']))
        if not self.src.setups: m.add_command(label='No saved setups yet', state='disabled')

    def bring(self, n, tree, friend):
        """import a whole setup"""
        uma = vc.outfit_info(tree['self']['card'])[0]; uma = uma if uma in self.src.charas else ''; o = self.state['B' if n == 'A' else 'A']
        for base in (10, 20):
            t = inherit.tree_of_parent(tree, base); self.state[n][base] = t and dict(tree=t, friend=friend.get(base))
        if self.same.get() and o['uma'] != uma and (o[10] or o[20]): self.same.set(False)       # the other setup keeps its own uma
        self.uma[n].set(uma); self.train(n)

    def choose(self, pair):
        """compare two saved setups"""
        self.same.set(True)
        for n in 'AB': self.state[n].update({10: None, 20: None})
        for n, s in zip('AB', pair): self.bring(n, s['tree'], s['friend'])

    def title(self, n):
        s = self.state[n]; return f"{s['uma']} from " + ' + '.join(name_of(s[b]['tree']['self']) for b in (10, 20) if s[b])

    def problem(self, n):
        s = self.state[n]
        if s['uma'] not in self.src.charas: return f'Setup {n}: choose the uma to train.'
        for b in (10, 20):
            why = s[b] and self.taken(n, b).get(inherit.chara(s[b]['tree']['self']['card']))
            if why: return f'Setup {n}: {why}.'

    def family(self, n):
        s = self.state[n]; return inherit.tree_as_parents(self.src.charas[s['uma']] * 100 + 1, *(s[b] and s[b]['tree'] for b in (10, 20)))

    def save(self, n):
        s = self.state[n]; p = self.problem(n) or (None if s[10] and s[20] else f'Setup {n}: choose both parents first.')
        if p: messagebox.showinfo('Save setup', p, parent=self.win); return
        self.src.keep(self.family(n), self.title(n), {b: s[b]['friend'] for b in (10, 20) if s[b]['friend']}, self.win)

    # ---- the comparison
    def refresh(self, force=False):
        for (n, b), t in self.lab.items():
            x = self.state[n][b]
            if x:
                stars = own_stars(x['tree']); t.set(name_of(x['tree']['self']) + (f" (friend {x['friend']})" if x['friend'] else '') + f"\n{stars_list(stars, 'blue')}  |  {stars_list(stars, 'pink')}")
            else: t.set('(empty)\n')
        for b in self.friend_btns: b.configure(state='normal' if self.src.friends else 'disabled')
        now = ([(self.state[n]['uma'], *(id(self.state[n][b]) for b in (10, 20))) for n in 'AB'], self.src.races.get(), self.finder.state())
        if now == self.shown and not force: return
        self.shown = now; F = self.finder; F.note.set(''); self.blue.delete(*self.blue.get_children()); self.tree.delete(*self.tree.get_children())
        none = [f'{n}{b // 10}' for n, b in SLOTS if not self.state[n][b]]
        if len(none) == 4: self.info.set('Choose the parents of both setups, or import saved setups.'); return
        p = next(filter(None, map(self.problem, 'AB')), None)
        if p: self.info.set(p); return
        trees = [self.family(n) for n in 'AB']
        proj = {m: [{x['k']: x for x in inherit.projection(t, every=True, positions=m)} for t in trees] for m in F.modes()}; pa, pb = proj[inherit.POSITIONS]
        races = self.src.races.get(); totals = [inherit.star_totals(t, inherit.POSITIONS) for t in trees]; F.names = sorted({n for t in totals for n in named_stars(t)}); seen = set()
        tot = [sum(round(v) for x in p.values() for v in x['total']) for p in (pa, pb)]
        self.info.set((f"Not complete yet, still empty: {', '.join(none)} (A1 = setup A, parent 1). " if none else '') +
                      f'Projected increase of all five stats together: A {tot[0]:.0f}, B {tot[1]:.0f} ({signed(tot[1] - tot[0])}). '
                      '20(+10) = 20 from blue sparks, 10 expected from other sparks; B-A counts both.')
        for k, m in ((k, m) for k in pa for m in F.modes()):
            name = inherit.STATS[k]; a, b = (p[k] for p in proj[m]); n = max(a['stars'], b['stars'])
            if not n or not F.want(m, name, name, n): continue
            seen.add((name, m)); vals = [name + ONLY * (m == inherit.PARENTS)]
            for key in ('total', 'base', 'cap_total', 'cap', 'stars'):
                x, y = a[key], b[key]
                vals += [signed(sum(map(round, y)) - sum(map(round, x))), plus(*x), plus(*y)] if isinstance(x, tuple) else [signed(y - x), x, y]
            self.blue.insert('', 'end', values=vals, tags=('blue',))
        self.blue.configure(height=max(1, len(self.blue.get_children())))
        rows = []; none = dict(stars=0, event=0, run=0, own=None, races=[])
        for m in F.modes():
            sa, sb = ({s['key']: s for s in inherit.shown_sparks(t, races=True, positions=m) if s['kind'] != 'stat'} for t in trees)
            for k in {*sa, *sb}:
                s, a, b = sa.get(k) or sb[k], sa.get(k, none), sb.get(k, none); full = self.name(s, a, b)
                if F.want(m, spark_name(k), full, max(a['stars'], b['stars']), s['kind'] == 'race' and not races): rows.append((s, a, b, full + ONLY * (m == inherit.PARENTS))); seen.add((k, m))
        rows.sort(key=lambda r: inherit.order(r[0]['key'])); F.tell(len(seen), {k for t in totals for k in t}, races)
        c = self.sort.get(); bands = [b for b, _ in inherit.BANDS]
        val = {'default': lambda a, b: 0, 'diff': lambda a, b: -abs(b['stars'] - a['stars'])}.get(c, lambda a, b: -max(a[c] or 0, b[c] or 0))
        rows.sort(key=lambda r: (bands.index(inherit.band(r[0]['kind'])), val(*r[1:3])))
        for s, a, b, full in rows:
            self.tree.insert('', 'end', tags=(inherit.band(s['kind']),), values=(full, *(x for k in ('run', 'event') for x in (chance_diff(a, b, k), chance_text(a, k), chance_text(b, k))),
                             signed(b['stars'] - a['stars']), stars_text(a), stars_text(b)))

    @staticmethod
    def name(s, a, b):
        rs = sorted({r['key'] for x in (a, b) for r in x['races']}); return inherit.merged_name(s['key'], bool(a['own'] or b['own']), rs) + (' (race)' if s['kind'] == 'race' else '')
