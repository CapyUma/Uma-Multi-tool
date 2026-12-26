"""Inheritance tab of the Uma Multi-tool window, with its Spark viewer and saved setups windows (calculation: inherit.py;
parent setup comparison: compare_setups.py)."""
import datetime, json, os, queue, threading
import tkinter as tk
from tkinter import font as tkfont, ttk, messagebox, simpledialog

import inherit
import uma_multitool as vc

SEL, U1, U2, PAIR, SAVED = 'selected', 'uma1', 'uma2', 'pair', 'saved'
SETUP_FILE = os.path.join(vc.APP, 'output', 'parent_setups.json')
SHORT = {10: 'P1', 11: 'GP1-1', 12: 'GP1-2', 20: 'P2', 21: 'GP2-1', 22: 'GP2-2'}
COLOURS = {'blue': '#1F6FB5', 'pink': '#C2417C', 'green': '#3C7D22', 'white': '#222222'}
SORTS = (('default', 'In-game order'), ('event', 'Chance per event'), ('stars', 'Total stars'))
GREY = '#777'


def pct(x): return '?' if x is None else f'{100 * x:.1f}%'


def plus(main, extra=0, sure=True):
    """20(+10): from stat sparks (+ from other sparks); ~ = the split is an estimate"""
    a, b = round(main), round(extra)
    return f"{'' if sure else '~'}{a}" + (f'(+{b})' if b else '')


def signed(x): return f'{round(x):+d}' if round(x) else '0'


def name_of(node): return vc.uma_name(node['card'])


def friend_name(g): return g['trainer'] or g['code']


def distinct(pairs):
    """[(name, x)] with a number after names that were there before"""
    out = {}
    for n, x in pairs:
        k = n; i = 2
        while k in out: k = f'{n} #{i}'; i += 1
        out[k] = x
    return list(out.items())


def who(tree, p):
    """P1 (Tokai Teio), GP1-1 (Kitasan Black): an ancestor in short, without its outfit"""
    return f"{SHORT[p]} ({vc.outfit_info(tree[p]['card'])[0]})"


def plus_text(row, own, race, fmt):
    """value of a merged line: white spark (+what its race sparks add), or just the race sparks' without a white one"""
    return fmt(race) if not row['own'] else f'{fmt(own)} (+{fmt(race)})'


def stars_text(row):
    if not row['races']: return f"{row['stars']}★"
    return plus_text(row, row['own'] and row['own']['stars'], sum(r['stars'] for r in row['races']), lambda n: f'{n}★')


def chance_text(row, k):
    """6.0% (+3.8%): with the race sparks it is 9.8%"""
    if not row['races'] or not row['own']: return pct(row[k])
    return plus_text(row, row['own'][k], row[k] - row['own'][k], pct)


def chance_diff(a, b, k):
    """B-A of two chances (race sparks included), in percentage points: negative = A's is higher"""
    if a[k] is None or b[k] is None: return '?'
    d = round(round(100 * b[k], 1) - round(100 * a[k], 1), 1); return f'{d:+.1f}%' if d else '0'


def stats_text(gains, sign='+'):
    return ' '.join(f'{sign}{round(g)} {n}' for g, n in zip(gains, inherit.STATS) if round(g))


def table(parent, cols, height, sort=None):
    """Treeview with scroll bars in a frame; cols = [(id, heading, width, anchor)], the last one stretches (never narrower than its width: scroll sideways instead)"""
    fr = ttk.Frame(parent); t = ttk.Treeview(fr, columns=[c for c, *_ in cols], show='headings', height=height, selectmode='browse')
    for c, text, w, a in cols:
        t.heading(c, text=text, **({'command': lambda c=c: sort(c)} if sort and c in ('event', 'stars', 'name') else {}))
        t.column(c, width=w, minwidth=w if c == cols[-1][0] else 20, anchor=a, stretch=c == cols[-1][0])
    sb = tk.Scrollbar(fr, orient='vertical', command=t.yview, width=16); hsb = tk.Scrollbar(fr, orient='horizontal', command=t.xview, width=14)
    def sideways(a, b):
        hsb.set(a, b); need = float(a) > 0 or float(b) < 1          # the bar is only there when something is out of sight
        if need != bool(hsb.winfo_manager()): hsb.grid() if need else hsb.grid_remove()
    t.configure(yscrollcommand=sb.set, xscrollcommand=sideways); t.hsb = hsb
    t.grid(row=0, column=0, sticky='nsew'); sb.grid(row=0, column=1, sticky='ns'); hsb.grid(row=1, column=0, sticky='ew')
    fr.rowconfigure(0, weight=1); fr.columnconfigure(0, weight=1)
    for k, col in COLOURS.items(): t.tag_configure(k, foreground=col)
    return fr, t


def fit_last(t, least):
    """the last column of a table is as wide as its longest text (at least `least`), so that all of it can be scrolled to; it still fills the table"""
    f = tkfont.nametofont(ttk.Style(t).lookup('Treeview', 'font') or 'TkDefaultFont'); *others, c = t['columns']
    need = max([least] + [f.measure(t.set(i, c)) + 20 for i in t.get_children()])
    t.column(c, minwidth=need, width=max(need, t.winfo_width() - sum(t.column(x, 'width') for x in others) - 2))


ONLY = ' [parent only]'                                # after the name of a spark counted without the grandparents


def spark_name(k):
    """name of a spark (id without its stars) in the spark searches"""
    return inherit.factor_name(k * 100 + 1) + (' (race)' if inherit.factor_kind(k * 100 + 1) == 'race' else '')


def named_stars(stars):
    """{name: stars} of every spark; race sparks count for the skill they give a hint for, and also by themselves as "... (race)" """
    out = {}
    for k, own, rs in inherit.merge_races(stars, True): out[spark_name(k)] = out.get(spark_name(k), 0) + (stars[k] if own else 0) + sum(stars[r] for r in rs)
    return out


def finds(text, name):
    """every word searched for is in the name"""
    return all(w in name.lower() for w in text.lower().split())


class SparkFinder:
    """search for sparks: typing filters at once (live), picking a name adds it, also several times. Every added spark has a ✕, a minimum
    of stars and "parent only" (without the grandparents). names = what can be found, set by the owner; changed() is called after any change"""
    def __init__(self, parent, changed, text='Find sparks', live=True, per_row=3, hint='', width=None, below=0):
        self.changed = changed; self.live = live; self.per_row = per_row; self.chips = []; self.job = None; self.most = {}
        f = self.frame = ttk.Frame(parent); f.pack(fill='x', pady=(4, 0)); r = self.row = ttk.Frame(f); r.pack(fill='x')
        ttk.Label(r, text=text, **({'width': width} if width else {})).pack(side='left', padx=(0, 0 if width else 4)); self.pick = tk.StringVar()
        self.box = SearchBox(r, self.pick, [], self.add, width=28, keep=live); self.box.entry.pack(side='left')
        self.note = tk.StringVar(); n = ttk.Label(f if below else r, textvariable=self.note, foreground=GREY, wraplength=below); n.pack(**({'anchor': 'w'} if below else {'side': 'left', 'padx': 8}))      # below: a line of its own, so wide
        if hint: ttk.Label(r, text=hint, foreground=GREY).pack(side='left')
        self.area = ttk.Frame(f); self.area.pack(fill='x')
        if live: self.box.text.trace_add('write', lambda *_: self.later())
        f.bind('<Destroy>', lambda ev: ev.widget is f and self.job and f.after_cancel(self.job))

    @property
    def names(self): return self.box.names

    @names.setter
    def names(self, x): self.box.names = x

    def later(self):
        if self.job: self.frame.after_cancel(self.job)
        self.job = self.frame.after(150, self.now)

    def now(self):
        if self.job: self.frame.after_cancel(self.job); self.job = None
        self.changed()

    def add(self):
        n = self.pick.get(); self.pick.set('')
        if n:
            f = ttk.Frame(self.area); c = dict(name=n, only=tk.BooleanVar(value=False), least=tk.StringVar(value='1'), frame=f); self.chips.append(c)
            ttk.Label(f, text=n, font=('Segoe UI', 9, 'bold')).pack(side='left')
            ttk.Label(f, text='at least').pack(side='left', padx=3); ttk.Spinbox(f, textvariable=c['least'], from_=1, to=99, width=3).pack(side='left'); ttk.Label(f, text='★').pack(side='left')
            c['least'].trace_add('write', lambda *_: self.later())
            ttk.Checkbutton(f, text='parent only', variable=c['only'], command=self.now).pack(side='left', padx=(6, 0))
            ttk.Button(f, text='✕', width=2, command=lambda: self.drop(c)).pack(side='left', padx=2)
        self.place(); self.now()

    def drop(self, *gone):
        for c in gone: c['frame'].destroy(); self.chips.remove(c)
        self.place(); self.now()

    def clear(self): self.pick.set(''); self.drop(*self.chips)

    def place(self):
        for i, c in enumerate(self.chips): c['frame'].grid(row=i // self.per_row, column=i % self.per_row, sticky='w', padx=(0, 14), pady=2)
        if not self.chips: self.area.configure(height=1)

    # ---- what is searched for
    @property
    def text(self): return self.box.text.get().strip() if self.live else ''

    def active(self): return bool(self.text or self.chips)

    def wants_parents(self): return any(c['only'].get() for c in self.chips)

    def modes(self): return (inherit.POSITIONS, inherit.PARENTS) if self.wants_parents() else (inherit.POSITIONS,)

    def state(self): return self.text, tuple((c['name'], c['only'].get(), c['least'].get()) for c in self.chips)

    def queries(self):
        """[(name, whose sparks: inherit.POSITIONS or PARENTS, at least so many stars)] of the added sparks"""
        def least(c):
            try: return max(1, int(c['least'].get().strip()))
            except ValueError: return 1
        return [(c['name'], inherit.PARENTS if c['only'].get() else inherit.POSITIONS, least(c)) for c in self.chips]

    def met(self, every, own):
        """does {name: stars} of everyone / of the parents only have all the added sparks?"""
        return all((own if m == inherit.PARENTS else every).get(n, 0) >= least for n, m, least in self.queries())

    def want(self, m, name, full, stars, hidden=False):
        """list this line? m = whose sparks it counts, name = spark_name, full = as listed (with the races merged into it), hidden = a race
        spark that is only listed if it was added. A spark added with and without "parent only" has two lines"""
        self.most[name, m] = max(stars, self.most.get((name, m), 0)); mine = [(p, least) for n, p, least in self.queries() if n == name]
        if mine: return any(p == m and stars >= least for p, least in mine)
        return m == inherit.POSITIONS and not hidden and (bool(self.text) or not self.chips) and finds(self.text, full)

    def tell(self, n, keys=(), races=True):
        """the note, after want() was asked about every line: 3 found, which added ones aren't there with enough stars, and which race sparks among
        keys match but aren't listed (Show race sparks is off)"""
        most, self.most = self.most, {}
        if not self.active(): self.note.set(''); return
        gone = [f'{x} {least}★' + ONLY * (m == inherit.PARENTS) for x, m, least in self.queries() if most.get((x, m), 0) < least]
        hid = [m for m in (inherit.factor_name(k * 100 + 1) for k in sorted(keys) if inherit.factor_kind(k * 100 + 1) == 'race' and not inherit.home(k))
               if finds(self.text, m) and m + ' (race)' not in [c['name'] for c in self.chips]] if self.text and not races else []
        self.note.set(f'{n} found' + (f"; not there: {', '.join(gone)}" if gone else '') + (f"; hidden race spark{'s' * (len(hid) > 1)}: {', '.join(hid)}" if hid else ''))


class SearchBox:
    """entry that finds a name while typing: click a match, or Enter for the first / marked one"""
    def __init__(self, parent, var, names, picked, width=22, can_empty=False, keep=False):
        self.keep = keep                                     # text typed without picking a name stays
        self.tint = None                                     # name -> colour in the list of matches
        self.var = var; self.names = names; self.picked = picked; self.pop = None; self.can_empty = can_empty
        self.text = tk.StringVar(value=var.get()); e = self.entry = ttk.Entry(parent, textvariable=self.text, width=width)
        e.bind('<KeyRelease>', self.key); e.bind('<Return>', lambda ev: self.pick()); e.bind('<Escape>', lambda ev: self.close(True))
        e.bind('<FocusIn>', lambda ev: e.after_idle(e.selection_range, 0, 'end')); e.bind('<FocusOut>', lambda ev: e.after(200, self.left))
        e.bind('<Down>', lambda ev: self.move(1)); e.bind('<Up>', lambda ev: self.move(-1))
        t = var.trace_add('write', lambda *_: self.text.set(var.get()))
        e.bind('<Destroy>', lambda ev: (var.trace_remove('write', t), self.close()))

    def matches(self):
        q = self.text.get().lower().strip(); hits = [n for n in self.names if q in n.lower()] if q else []
        return sorted(hits, key=lambda n: not any(w.startswith(q) for w in [n.lower(), *n.lower().split()]))      # word starts first

    def key(self, ev):
        if ev.keysym in ('Return', 'Escape', 'Up', 'Down', 'Tab', 'Shift_L', 'Shift_R'): return
        hits = self.matches()
        if not hits: self.close(); return
        if not self.pop:
            self.pop = tk.Toplevel(self.entry); self.pop.overrideredirect(True); self.pop.attributes('-topmost', True)
            self.list = tk.Listbox(self.pop, activestyle='none', exportselection=False, takefocus=False, font=('Segoe UI', 9)); self.list.pack(fill='both', expand=True)
            self.list.bind('<ButtonRelease-1>', lambda ev: self.pick())
        self.list.delete(0, 'end'); self.list.insert('end', *hits)
        for i, n in enumerate(hits if self.tint else ()): self.list.itemconfigure(i, foreground=self.tint(n), selectforeground='white')
        self.list.configure(height=min(8, len(hits))); self.list.selection_set(0)
        self.pop.update_idletasks(); e = self.entry
        self.pop.geometry(f'{max(e.winfo_width(), 180)}x{self.list.winfo_reqheight()}+{e.winfo_rootx()}+{e.winfo_rooty() + e.winfo_height()}')

    def move(self, by):
        if not self.pop: return
        i = min(max((self.list.curselection() or (0,))[0] + by, 0), self.list.size() - 1)
        self.list.selection_clear(0, 'end'); self.list.selection_set(i); self.list.see(i)

    def pick(self):
        if self.emptied(): return
        s = self.list.curselection() if self.pop else (); hits = self.matches()
        n = self.list.get(s[0]) if s else hits[0] if hits else None
        self.close()
        if n: self.var.set(n); self.picked()

    def emptied(self):
        """nothing in the entry any more: that is a choice too, if allowed"""
        if not self.can_empty or self.text.get().strip() or not self.var.get(): return False
        self.close(); self.var.set(''); self.picked(); return True

    def left(self):
        if not self.entry.winfo_exists(): return
        try: here = self.entry.focus_get() is self.entry
        except KeyError: here = False                         # the open list of a combobox (tkinter doesn't know that widget)
        if not here and not self.emptied(): self.close(not self.keep)

    def close(self, back=False):
        if self.pop: self.pop.destroy(); self.pop = None
        if back: self.text.set(self.var.get())               # nothing picked: the name chosen before


class KeyWindow:
    """the user's own API key for uma.moe"""
    def __init__(self, app):
        w = self.win = tk.Toplevel(app); w.title('uma.moe API key'); w.transient(app); w.resizable(False, False); f = ttk.Frame(w, padding=12); f.pack()
        ttk.Label(f, text='uma.moe lets apps search its database only with a personal API key (free):\n\n1. Sign in on uma.moe with Google or Discord.\n'
                          '2. Open Settings, section API Keys, and create a key. Copy it.\n3. Paste it here and press Save. It is stored on this computer, encrypted for your Windows account.\n\n'
                          'The Parent search tab needs it. Without a key, friend codes are searched on hakuraku.moe instead.', justify='left').pack(anchor='w')
        self.state = tk.StringVar(value='A key is saved.' if vc.uma_moe_key() else 'No key is saved.'); ttk.Label(f, textvariable=self.state, foreground=GREY).pack(anchor='w', pady=(8, 2))
        self.key = tk.StringVar(); e = ttk.Entry(f, textvariable=self.key, width=60, show='•'); e.pack(fill='x'); e.focus_set(); e.bind('<Return>', lambda ev: self.save())
        r = ttk.Frame(f); r.pack(fill='x', pady=(10, 0))
        for t, c in (('Open uma.moe settings', lambda: os.startfile('https://uma.moe/settings')), ('Save', self.save), ('Remove saved key', self.remove), ('Close', w.destroy)):
            ttk.Button(r, text=t, command=c).pack(side='left', padx=(0, 6))

    def save(self):
        if not self.key.get().strip(): self.state.set('Paste a key first.'); return
        try: vc.set_uma_moe_key(self.key.get())
        except (OSError, ValueError) as e: self.state.set(f'Not saved: {e}'); return
        self.key.set(''); self.state.set('Key saved. The next search uses it.')

    def remove(self): vc.set_uma_moe_key(''); self.state.set('No key is saved.')


class NotFound:
    """no parent found for a friend code: other databases to look in by hand (they don't let apps search)"""
    SITES = (('Umamusume DB (pure-db)', 'https://uma.pure-db.com/en-us/search'), ('ChronoGenesis', 'https://chronogenesis.net/friend_search'))

    def __init__(self, parent, code, why, app):
        self.app = app; self.code = code; w = self.win = tk.Toplevel(parent); w.title('Friend code'); w.transient(parent); w.resizable(False, False)
        f = ttk.Frame(w, padding=12); f.pack()
        ttk.Label(f, text=f'{why}\n\nCheck the code, or look for it on another site. A button copies the code and opens the site\'s search\n'
                          'in your browser: paste it there. These sites only allow searches by hand, so the app can\'t read their results.', justify='left').pack(anchor='w')
        r = ttk.Frame(f); r.pack(fill='x', pady=(10, 0))
        for t, u in self.SITES: ttk.Button(r, text=f'Search on {t}', command=lambda u=u: self.go(u)).pack(side='left', padx=(0, 6))
        ttk.Button(r, text='Close', command=w.destroy).pack(side='left')

    def go(self, url):
        self.app.clipboard_clear(); self.app.clipboard_append(self.code); os.startfile(url); self.app.status.set('Friend code copied: paste it into the search page.')


class Source:
    """whose parents are looked at, and the saved setups: shared by the tab and its windows"""
    FRIEND_HELP = 'finds the parent this trainer lends, in the uma.moe database'
    def __init__(self, app):
        self.app = app; self.listeners = []; self.setups = self.load(); self.opened = None
        self.friends = []                                     # parents found by friend code. In memory only (trainers can change theirs any time), unless they are saved to the veteran list
        self.friend_pick = None                               # the one of them chosen to be pasted into a setup
        self.setup_ab = None                                  # the setups in the comparison window (compare_setups.py), also in memory only
        self.friend = None; self.seen2 = None; self.friend_q = queue.Queue(); self.searching = False; self.code = tk.StringVar(); self.friend_text = tk.StringVar(value=self.FRIEND_HELP)
        self.mode = tk.StringVar(value=SEL); self.mode.trace_add('write', lambda *_: self.changed())
        self.only_indep = tk.BooleanVar(value=True)          # only Independent Trainers in the window that asks for parents
        self.races = tk.BooleanVar(value=False)              # race sparks also as lines of their own
        self.charas = dict(sorted((vc.outfit_info(c * 100 + 1)[0], c) for c in inherit.tables()['charas']))
        saved = app.settings.get('inherit_trainee')
        self.trainee = tk.StringVar(value=saved if saved in self.charas else '')
        self.index = None; self.q = queue.Queue()             # recorded gains of finished careers: read once, in the background
        threading.Thread(target=self._read_index, daemon=True).start(); app.after(500, self._poll)

    def _read_index(self):
        try: self.q.put(vc.gains_index())
        except Exception: self.q.put({})

    def _poll(self):
        try: self.index = self.q.get_nowait(); self.changed()
        except queue.Empty: self.app.after(500, self._poll)

    def changed(self):
        if self.app.compare_tab.uma2 is not self.seen2:       # a new Uma 2 was set: it is parent 2 again
            self.seen2 = self.app.compare_tab.uma2; self.drop_friend(False)
        for f in list(self.listeners): f()

    def set_trainee(self):
        self.app.settings['inherit_trainee'] = self.trainee.get(); self.app.save_settings_file()
        if self.mode.get() == PAIR: self.changed()
        else: self.mode.set(PAIR)

    def bar(self, parent):
        """the choice of uma, with the Compare tab's own Uma 1 / Uma 2"""
        cmp_ = self.app.compare_tab; f = ttk.Frame(parent); r = ttk.Frame(f); r.pack(fill='x')
        ttk.Label(r, text='Parents of').pack(side='left', padx=(0, 4))
        for v, t in ((SEL, 'Selected uma'), (U1, 'Uma 1'), (U2, 'Uma 2')):
            ttk.Radiobutton(r, text=t, value=v, variable=self.mode).pack(side='left', padx=3)
        ttk.Radiobutton(r, text='or: Uma 1 + Uma 2 (or a friend\'s) as the parents, training', value=PAIR, variable=self.mode).pack(side='left', padx=(14, 3))
        s = SearchBox(r, self.trainee, self.charas, self.set_trainee); s.entry.pack(side='left'); ttk.Label(r, text='(type a name)', foreground=GREY).pack(side='left', padx=3)
        ttk.Radiobutton(r, text='Saved setup', value=SAVED, variable=self.mode).pack(side='left', padx=(14, 3)); f.search = s
        r = ttk.Frame(f); r.pack(fill='x', pady=(3, 0))
        for i, (var, cmd, col) in enumerate(((cmp_.u1, cmp_.set_uma1, '#2E75B6'), (cmp_.u2, cmp_.set_uma2, '#C55A11')), 1):
            ttk.Label(r, text=f'Uma {i}:', foreground=col, font=('Segoe UI', 9, 'bold')).pack(side='left', padx=(0 if i == 1 else 18, 0))
            ttk.Label(r, textvariable=var).pack(side='left', padx=4)
            ttk.Button(r, text=f'Set selected as Uma {i}', command=cmd).pack(side='left')
        r = ttk.Frame(f); r.pack(fill='x', pady=(3, 0)); ttk.Label(r, text="Friend code for parent 2:").pack(side='left')
        e = ttk.Entry(r, textvariable=self.code, width=18); e.pack(side='left', padx=4); e.bind('<Return>', lambda ev: self.find_friend())
        ttk.Button(r, text='Search', command=self.find_friend).pack(side='left')
        ttk.Button(r, text='uma.moe key...', command=lambda: KeyWindow(self.app)).pack(side='left', padx=(4, 0))
        ttk.Label(r, textvariable=self.friend_text, foreground='#C55A11').pack(side='left', padx=8)
        x = ttk.Button(r, text='Use Uma 2 instead', command=self.drop_friend); x.pack(side='left')
        y = ttk.Button(r, text='Save to veteran list', command=lambda: self.app.save_parents(self.friend))
        def show():
            for b in (x, y): b.pack(side='left', padx=(0, 4)) if self.friend else b.pack_forget()
            y.configure(state='disabled' if self.friend and self.app.parents.has(self.friend) else 'normal')
        self.listeners.append(show); f.bind('<Destroy>', lambda ev: ev.widget is f and self.listeners.remove(show)); show()
        return f

    # ---- a friend's parent, by friend code
    def find_friend(self):
        def found(got):
            self.friend = got[0]; self._friend_label()
            if self.mode.get() == PAIR: self.changed()
            else: self.mode.set(PAIR)
        self.search_friend(found, self._friend_label, self.friend_text)

    def search_friend(self, found, failed, say, win=None):
        """look the friend code up in the background: found(parents) or failed(), say = where "Searching..." is shown"""
        code = self.code.get().strip()
        if not code or self.searching: return
        self.searching = True; say.set('Searching...')
        def work():
            try: self.friend_q.put((vc.friend_parents(code), None))
            except (KeyError, json.JSONDecodeError): self.friend_q.put((None, 'The answer of the website could not be read.'))
            except LookupError as e: self.friend_q.put((None, e))
            except ValueError as e: self.friend_q.put((None, str(e)))
            except Exception as e: self.friend_q.put((None, f'Could not search: {e}'))
        threading.Thread(target=work, daemon=True).start(); self.app.after(150, self._friend_poll, code, found, failed, win)

    def _friend_poll(self, code, found, failed, win):
        try: got, err = self.friend_q.get_nowait()
        except queue.Empty: self.app.after(150, self._friend_poll, code, found, failed, win); return
        self.searching = False; win = win if win and win.winfo_exists() else self.app
        if err:
            failed()
            if isinstance(err, LookupError): self.not_found = NotFound(win, ''.join(c for c in code if c.isdigit()), str(err), self.app)
            else: messagebox.showinfo('Friend code', err, parent=win)
            return
        self.friends = got + [g for g in self.friends if g['code'] != got[0]['code']]        # newest first; a new search replaces the old answer
        self.friend_pick = got[0]; found(got); self.changed()

    def use_friend(self, g, trainee=None):
        """a parent of the Parent search tab as parent 2, for a character to train"""
        g = next((x for x in self.friends if x['code'] == g['code'] and x['tree'] == g['tree']), g)
        self.friends = [g] + [x for x in self.friends if x['code'] != g['code']]; self.friend_pick = self.friend = g; self.seen2 = self.app.compare_tab.uma2; self.code.set(g['code']); self._friend_label()
        if trainee in self.charas: self.trainee.set(trainee); self.app.settings['inherit_trainee'] = trainee; self.app.save_settings_file()
        if self.mode.get() == PAIR: self.changed()
        else: self.mode.set(PAIR)

    def lent_by(self, g):
        """the trainer of a parent that is only known until the app closes; None if it is saved to the veteran list"""
        return None if self.app.parents.has(g) else friend_name(g)

    def friend_names(self):
        """[(shown name, parent)] of the friends' parents loaded since the app started"""
        return distinct((f"{name_of(g)} from {friend_name(g)}" + (f", score {g['score']:,}" if g['score'] else ''), g) for g in self.friends)

    def _friend_label(self):
        g = self.friend
        self.friend_text.set(f"Parent 2: {name_of(g)} from {friend_name(g)}" + (f", score {g['score']:,}" if g['score'] else '') +
                             (f", listed {g['updated'][:10]}" if g['updated'] else '') + f" (from {g['site']}{': ' + g['note'] if g['note'] else ''})" if g else self.FRIEND_HELP)

    def drop_friend(self, tell=True):
        if not self.friend: return
        self.friend = None; self._friend_label()
        if tell: self.changed()

    def current(self):
        """-> dict(text, tree (or None), left (events still to come or None), gains (or None), title, friend {position: trainer})"""
        out = dict(text='', tree=None, left=None, gains=None, title='', friend={}); m = self.mode.get(); cmp_ = self.app.compare_tab
        if m == PAIR:
            fr = self.friend; a = cmp_.uma1; b = ('veteran', dict(card=fr['card'], tree=fr['tree']), '') if fr else cmp_.uma2
            if not a or not b:
                miss = 'Uma 1' if b else 'Uma 2' if a else 'Uma 1 and Uma 2'
                return dict(out, text=f'Set {miss}: select an uma in the list and press "Set selected as ...".' + ('' if b else ' Parent 2 can also come from a friend code.'))
            for i, it in ((1, a), (2, b)):
                if it[0] == 'career': return dict(out, text=f'Uma {i} has no sparks yet: they are decided when its career ends. Set a veteran.')
                if not it[1].get('tree'): return dict(out, text=f'No spark data was saved for Uma {i}.')
            na, nb = (vc.uma_name(x[1]['card']) for x in (a, b)); ca, cb = (inherit.chara(x[1]['card']) for x in (a, b))
            if ca == cb: return dict(out, text=f'Both parents are {vc.outfit_info(a[1]["card"])[0]}: the game needs two different characters.')
            c = self.charas.get(self.trainee.get()); out['stars'] = inherit.tree_as_parents(ca * 100 + 1, a[1]['tree'], b[1]['tree'])
            out['pair'] = f'{na} + {nb}'
            if not c: return dict(out, text='Choose the uma to train.')
            if c in (ca, cb): return dict(out, text=f'{self.trainee.get()} cannot be its own parent: choose another uma to train.')
            t = f'{self.trainee.get()} from {na} + {nb}'
            return dict(out, tree=inherit.tree_as_parents(c * 100 + 1, a[1]['tree'], b[1]['tree']), title=t, text=f'Planned career: {t}.', friend={20: self.lent_by(fr)} if fr and self.lent_by(fr) else {})
        if m == SAVED:
            s = self.opened
            if not s: return dict(out, text='No saved setup is open: press "Saved setups..." and open one.')
            return dict(out, tree=s['tree'], title=s['title'], text=f'Saved setup: {self.show_name(s)}.', friend=s['friend'])
        it = self.app.selected_item() if m == SEL else cmp_.uma1 if m == U1 else cmp_.uma2
        if not it: return dict(out, text='Select an uma.' if m == SEL else f'Set Uma {m[-1]}: select an uma in the list and press its button.')
        kind, rec, path = it; name = vc.uma_name(rec['card']); tree = rec.get('tree'); lent = rec.get('parent')
        if not tree or not any(p in tree for p in inherit.POSITIONS): return dict(out, text=f'No parent data was saved for {name}.')
        gains = rec.get('gains') or (self.index or {}).get((rec['card'], tuple(rec['stats'])))
        note = '' if gains or lent else ' Reading career records...' if self.index is None else ' No record of this career, so Total gained is empty.'
        par = ' + '.join(name_of(tree[p]) for p in (10, 20) if p in tree); title = f'{name} from {par}'
        if kind == 'career':
            left = inherit.events_left(rec.get('turn'))
            return dict(out, tree=tree, left=left, gains=gains, title=title, text=f"{title}, turn {rec.get('turn') or '?'}: {left} of {len(inherit.EVENT_TURNS)} inspiration events still to come.{note}")
        return dict(out, tree=tree, gains=gains, title=title, text=f'{title}: ' + (f"saved parent of {rec['trainer'] or 'another trainer'}, friend code {rec['code']}" + (f", listed {rec['updated'][:10]}" if rec['updated'] else '') + '. Trainers can change theirs: check it before you borrow it.' if lent else f'finished career.{note}'))

    def save(self, win=None):
        """keep the current parents as a setup"""
        cur = self.current()
        if not cur['tree']: messagebox.showinfo('Parent setups', cur['text'], parent=win or self.app); return None
        return self.keep(cur['tree'], cur['title'], cur['friend'], win)

    def keep(self, tree, title, friend, win=None):
        """ask for a name and save the setup; friend = {position: trainer} of the parents found by friend code. -> the setup, or None"""
        same = next((s for s in self.setups if s['tree'] == tree), None)
        if same: title = same['title']
        elif friend: title += f" (friend {', '.join(friend.values())})"
        name = simpledialog.askstring('Save setup', ('These parents are already saved. You can change the name.\n\n' if same else '') +
                                      f'Name of the setup (empty = default name):\n\nDefault: {title}' +
                                      ("\n\nThe friend's parent is only kept until the app closes, since\nfriends can change it (unless you save it to the veteran list\nfirst). The rest of the setup stays saved." if friend else ''),
                                      initialvalue=same['label'] if same else '', parent=win or self.app)
        if name is None: return None
        if same: self.relabel(same, name); return same
        s = dict(label=name.strip(), title=title, saved=f'{datetime.datetime.now():%Y-%m-%d %H:%M}', tree=tree, friend=dict(friend)); self.setups.append(s)
        if self.store(): self.app.status.set(f'Saved parent setup: {self.show_name(s)}. Rename or delete it under "Saved setups...".')
        self.changed(); return s

    def names(self):
        """[(shown name, setup)], every name different"""
        return distinct((f"{s['label']}: {s['title']}" if s['label'] else s['title'], s) for s in self.setups)

    def show_name(self, s): return next((n for n, x in self.names() if x is s), s['title'])

    def relabel(self, s, text): s['label'] = text.strip(); self.store(); self.changed()

    def delete(self, gone):
        self.setups[:] = [s for s in self.setups if not any(s is g for g in gone)]; self.store()
        if any(self.opened is g for g in gone): self.opened = None
        self.changed()

    def open(self, s):
        self.opened = s
        if self.mode.get() == SAVED: self.changed()
        else: self.mode.set(SAVED)

    # ---- saved setups on disk
    @staticmethod
    def load():
        if not os.path.exists(SETUP_FILE): return []
        try:
            with open(SETUP_FILE, encoding='utf-8') as f: d = json.load(f)
            return [dict(label=str(s.get('label') or ''), title=str(s['title']), saved=str(s.get('saved') or ''), friend={},
                         tree={k if k == 'self' else int(k): dict(card=n['card'], factors=n['factors'], wins=n['wins']) for k, n in s['tree'].items()}) for s in d]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            try: os.replace(SETUP_FILE, SETUP_FILE + '.unreadable')       # kept, so that saving doesn't overwrite it
            except OSError: pass
            return []

    def on_disk(self, s):
        """the setup as it is written to disk: without parents found by friend code that aren't saved to the veteran list. None if nothing is left of it"""
        out = {k: s[k] for k in ('label', 'title', 'saved', 'tree')}; gone = [b for b in s['friend'] if not self.app.parents.has_tree(inherit.tree_of_parent(s['tree'], b))]
        if not gone: return out
        t = out['tree'] = {p: n for p, n in s['tree'].items() if p == 'self' or p // 10 * 10 not in gone}
        if not any(b in t for b in (10, 20)): return None
        out['title'] = f"{vc.outfit_info(t['self']['card'])[0]} from " + ' + '.join(name_of(t[b]) if b in t else "friend's parent (not kept)" for b in (10, 20))
        return out

    def store(self):
        try:
            os.makedirs(os.path.dirname(SETUP_FILE), exist_ok=True)
            with open(SETUP_FILE + '.tmp', 'w', encoding='utf-8') as f: json.dump([d for d in map(self.on_disk, self.setups) if d], f, ensure_ascii=False)
            os.replace(SETUP_FILE + '.tmp', SETUP_FILE); return True
        except OSError as e:
            messagebox.showerror('Parent setups', f'The setups could not be saved to {SETUP_FILE}:\n{e}'); return False


class InheritTab:
    BLUE_COLS = (('stat', 'Blue spark', 125, 'w'), ('stars', 'Total stars', 68, 'e'), ('base', 'Base increase', 84, 'e'),
                 ('total', 'Projected total', 90, 'e'), ('cap', 'Cap increase', 78, 'e'), ('cap_total', 'Projected cap', 84, 'e'),
                 ('gained', 'Total gained', 78, 'e'), ('cap_gained', 'Cap gained', 72, 'e'), ('from', 'From (stars)', 600, 'w'))
    COLS = (('name', 'Spark', 185, 'w'), ('stars', 'Total stars', 75, 'e'), ('event', 'Per event', 75, 'e'), ('run', 'Whole career', 90, 'e'),
            ('run2', 'Twice or more', 110, 'e'), ('left', 'Still to come', 110, 'e'), ('gained', 'Total gained', 130, 'center'),
            ('from', 'From (stars, chance per event)', 420, 'w'))
    TREE_COLS = (('pos', 'Ancestor', 100, 'w'), ('uma', 'Uma', 165, 'w'), ('aff', 'Affinity', 65, 'e'))

    def __init__(self, app, nb):
        self.app = app; self.rows = []; self.cur = None; self.sets = {}; self.shown = None; self.viewer = None; self.comparer = None; self.saved = None; self.g1 = None
        f = self.frame = ttk.Frame(nb, padding=6); nb.add(f, text='Inheritance')
        self.src = Source(app); self.src.bar(f).pack(fill='x')
        r = ttk.Frame(f); r.pack(fill='x', pady=(4, 0))
        ttk.Button(r, text='Spark viewer...', command=self.open_viewer).pack(side='left')
        ttk.Button(r, text='Save these parents', command=self.src.save).pack(side='left', padx=(12, 4))
        ttk.Button(r, text='Saved setups...', command=self.open_saved).pack(side='left', padx=(0, 4))
        ttk.Button(r, text='Compare parent setups...', command=self.open_comparer).pack(side='left')
        ttk.Button(r, text='Common G1 Schedule...', command=self.open_g1).pack(side='left', padx=(4, 0))
        ttk.Label(r, text='Sort by').pack(side='left', padx=(18, 3))
        self.sort = tk.StringVar(value='event')
        for v, t in SORTS: ttk.Radiobutton(r, text=t, value=v, variable=self.sort, command=self.fill).pack(side='left', padx=3)
        ttk.Label(r, text='Show').pack(side='left', padx=(18, 3))
        self.kinds = {'Pink, green, white': None, 'Pink': 'pink', 'Green': 'green', 'White': 'white'}; self.kind = tk.StringVar(value='Pink, green, white')
        kb = ttk.Combobox(r, textvariable=self.kind, values=list(self.kinds), state='readonly', width=17); kb.pack(side='left')
        kb.bind('<<ComboboxSelected>>', lambda e: self.fill())
        self.finder = SparkFinder(f, self.fill)
        ttk.Checkbutton(self.finder.row, text='Show race sparks', variable=self.src.races, command=self.src.changed).pack(side='left', padx=(18, 6))
        self.info = tk.StringVar(); ttk.Label(f, textvariable=self.info, wraplength=1150, justify='left').pack(anchor='w', pady=(4, 0))
        ttk.Label(f, text='Base = at the start of the career. Projected = start + the average of both inspiration events (Classic and Senior April), blue '
                          'sparks always activating. 20(+10) = 20 from blue sparks, 10 from other sparks. ~ = total is exact, its split is the most likely one. '
                          'A race spark that gives a skill hint counts in that skill\'s line: 4★ (+3★), 6.0% (+3.8%) = the white spark (+what the race adds). '
                          'Affinity 239(+110) = 239 in all, 110 of it from the parent itself, the rest from its two grandparents.',
                  foreground=GREY, wraplength=1150, justify='left').pack(anchor='w')
        body = ttk.Frame(f); body.pack(fill='both', expand=True, pady=(4, 0))
        self.anc = ttk.Treeview(body, columns=[c for c, *_ in self.TREE_COLS], show='headings', height=6, selectmode='none')
        for c, text, w, a in self.TREE_COLS: self.anc.heading(c, text=text); self.anc.column(c, width=w, anchor=a, stretch=False)
        self.anc.grid(row=0, column=0, rowspan=3, sticky='nw', padx=(0, 8))
        self.blue = ttk.Treeview(body, columns=[c for c, *_ in self.BLUE_COLS], show='headings', height=1, selectmode='none')
        for c, text, w, a in self.BLUE_COLS: self.blue.heading(c, text=text); self.blue.column(c, width=w, anchor=a, stretch=c == 'from')
        self.blue.tag_configure('blue', foreground=COLOURS['blue']); self.blue.grid(row=0, column=1, sticky='ew')
        hsb = tk.Scrollbar(body, orient='horizontal', command=self.blue.xview, width=14); self.blue.configure(xscrollcommand=hsb.set); hsb.grid(row=1, column=1, sticky='ew', pady=(0, 2))
        fr, self.tree = table(body, self.COLS, 6, self.sort_by); fr.grid(row=2, column=1, sticky='nsew')
        body.rowconfigure(2, weight=1); body.columnconfigure(1, weight=1)
        self.tree.tag_configure('fired', background='#E2F0D9')
        self.src.listeners.append(self.refresh)

    def sort_by(self, c):
        self.sort.set('default' if c == 'name' else c); self.fill()

    def open_viewer(self):
        if self.viewer and self.viewer.win.winfo_exists(): self.viewer.win.lift(); self.viewer.win.focus_set()
        else: self.viewer = SparkViewer(self.app, self.src)

    def open_g1(self):
        def get():
            cur = self.src.current(); return cur['tree'] or cur.get('stars'), cur['title'] or cur.get('pair') or cur['text']       # as in the Spark viewer
        if self.g1 and self.g1.win.winfo_exists(): self.g1.win.lift(); self.g1.win.focus_set()
        else: self.g1 = G1Viewer(self.app, self.src, get)

    def open_comparer(self, pair=()):
        import compare_setups
        if self.comparer and self.comparer.win.winfo_exists(): self.comparer.win.lift(); self.comparer.win.focus_set()
        else: self.comparer = compare_setups.SetupCompare(self.app, self.src, ask=not pair)
        if pair: self.comparer.choose(pair)

    def open_saved(self):
        if self.saved and self.saved.win.winfo_exists(): self.saved.win.lift(); self.saved.win.focus_set()
        else: self.saved = SavedSetups(self)

    def update(self):
        """the list selection, Uma 1 / Uma 2 or a live career changed: this tab and the open windows"""
        self.src.changed()

    def what_it_gave(self, s, g):
        """Total gained of a pink, green or white spark"""
        if s['kind'] == 'apt':
            n = g['apt'].get(vc.APT_SPARKS.get(s['key']), 0); return f'+{n} aptitude' if n else '-'
        if s['kind'] in ('race', 'scenario'):
            x = inherit.spark_stats(g['events'], s['key'])
            return '-' if not x else ('' if x[1] else '~') + (stats_text(x[0]) or 'activated')
        n = 0; db = vc.skills_db(); keys = [s['key'], *(r['key'] for r in s['races'])]
        for sid in {v for k in keys for t, v in inherit.tables()['effects'].get(k, {}).get(1, ()) if t == 41}:
            if str(sid) in db: n = max(n, g['hints'].get((str(db[str(sid)][1]), db[str(sid)][2]), 0))
        fired = any(i // 100 in keys for e in g['events'] for i in e[0])
        if s['kind'] == 'unique' and n: return f'+{n} hint'                  # also given at the start of a career
        return '-' if not fired else f'+{n} hint' if n else 'activated'

    def expected(self, s):
        """no career record: the average stat gain of a race or scenario spark over a career"""
        if s['kind'] not in ('race', 'scenario'): return ''
        t = stats_text([round(x, 1) if x >= 1 else 0 for x in inherit.expected_stats(s)]); return f'(average {t})' if t else '(average under +1)'

    def refresh(self):
        cur = self.src.current(); tree, left, g = cur['tree'], cur['left'], cur['gains']; text = cur['text']
        now = (tree, left, g, text, self.src.races.get())
        if now == self.shown: return                         # a live career is read again every few seconds: keep the scroll position
        self.shown = now
        self.anc.delete(*self.anc.get_children()); self.cur = cur; self.sets = {}; self.has_left = bool(left)
        if tree:
            aff = inherit.affinities(tree)
            for p in inherit.POSITIONS:
                if p not in tree: continue
                own = f'(+{aff[p] - sum(aff.get(p + i, 0) for i in (1, 2))})' if p in (10, 20) else ''       # the rest comes from its grandparents
                self.anc.insert('', 'end', values=(inherit.POS_NAME[p], name_of(tree[p]), f'{aff[p]}{own}'))
            proj = inherit.projection(tree)
            if g:                                            # stats without a blue spark can still gain from white ones
                rest = [(n, *inherit.gained(tree, g['events'], k)) for k, n in enumerate(inherit.STATS) if k not in [x['k'] for x in proj]]
                rest = [f'{n} ' + ', '.join(([f'+{a + b}'] if a + b else []) + ([f'cap +{c + d}'] if c + d else [])) for n, a, b, c, d, _ in rest if a + b or c + d]
                if rest: text += ' Also gained without blue sparks: ' + '; '.join(rest) + '.'
        self.info.set(text); self.fill()

    def lines(self, positions):
        """(blue rows, other rows) counting the sparks of these ancestors. What a career really gave is only known for all of them together"""
        if positions in self.sets: return self.sets[positions]
        tree, left, g = self.cur['tree'], self.cur['left'], self.cur['gains']; blues = []; rows = []; every = positions == inherit.POSITIONS
        for x in inherit.projection(tree, positions=positions):
            got = cap = ''
            if g and every: a, b, c, d, ok = inherit.gained(tree, g['events'], x['k']); got, cap = plus(a, b, ok), plus(c, d, ok)
            blues.append((x['name'], f"{x['stars']}★", x['base'], plus(*x['total']), x['cap'], plus(*x['cap_total']), got, cap,
                          ',  '.join(f"{who(tree, p)} {'★' * n}" for p, n in x['sources'])))
        srcs = lambda x: ',  '.join(f"{who(tree, p)} {'★' * n} {pct(c)}" for p, n, c in x['sources'])
        for s in inherit.shown_sparks(tree, left or 0, True, positions):
            if s['kind'] == 'stat': continue
            rows.append(dict(s, band=inherit.band(s['kind']), left=s['left'] if left else None, gained=self.expected(s) if not g else self.what_it_gave(s, g) if every else '',
                             src=';  '.join(([srcs(s)] if s['own'] else []) + [f"{r['name']}: {srcs(r)}" for r in s['races']])))
        self.sets[positions] = blues, rows; return blues, rows

    def fill(self):
        self.tree.delete(*self.tree.get_children())
        F = self.finder; k = None if F.active() else self.kinds[self.kind.get()]; races = self.src.races.get(); blues = []; rows = []; keys = ()
        if self.cur and self.cur['tree']:
            keys = inherit.star_totals(self.cur['tree'], inherit.POSITIONS); F.names = sorted(named_stars(keys))
            for m in F.modes():
                only = ONLY if m == inherit.PARENTS else ''; bs, rs = self.lines(m)
                bs = [x for x in bs if F.want(m, x[0], x[0], int(x[1][:-1]))]; rs = [r for r in rs if F.want(m, spark_name(r['key']), r['name'], r['stars'], r['kind'] == 'race' and not races)]
                blues += [(x[0] + only, *x[1:]) for x in bs]; rows += [dict(r, name=r['name'] + (' (race)' if r['kind'] == 'race' else '') + only) for r in rs if not k or r['band'] == k]
            rows.sort(key=lambda r: inherit.order(r['key'])); F.tell(len(rows) + len(blues), keys, races)
        else: F.note.set('')
        self.blue.delete(*self.blue.get_children()); self.blue.configure(height=max(1, len(blues)))
        for x in blues: self.blue.insert('', 'end', tags=('blue',), values=x)
        c = self.sort.get(); bands = [b for b, _ in inherit.BANDS]
        rows.sort(key=lambda r: (bands.index(r['band']), 0 if c == 'default' else -(r[c] or 0)))
        for r in rows:
            self.tree.insert('', 'end', tags=(r['band'],) + (('fired',) if r['gained'][:1] not in ('', '-', '(') else ()),
                             values=(r['name'], stars_text(r), *(chance_text(r, c) for c in ('event', 'run', 'run2')), chance_text(r, 'left') if self.has_left else '', r['gained'], r['src']))
        fit_last(self.blue, self.BLUE_COLS[-1][2]); fit_last(self.tree, self.COLS[-1][2])


class SparkViewer:
    """window with only the total stars of every spark"""
    VIEWS = {"Each parent's side (parent + its grandparents)": (('Parent 1 side', (10, 11, 12)), ('Parent 2 side', (20, 21, 22))),
             "Each parent's side, excluding grandparents": (('Parent 1', (10,)), ('Parent 2', (20,))),
             'Parents 1 + 2': (('Parents 1 + 2', (10, 20)),),
             'Parents 1 + 2 and all grandparents': (('Parents and grandparents', inherit.POSITIONS),),
             'Each grandparent': tuple((inherit.POS_NAME[p], (p,)) for p in (11, 12, 21, 22))}

    def __init__(self, app, src):
        self.app = app; self.src = src; self.shown = None
        w = self.win = tk.Toplevel(app); w.title('Spark viewer'); w.geometry('1050x720'); w.minsize(600, 300)
        f = ttk.Frame(w, padding=8); f.pack(fill='both', expand=True); src.bar(f).pack(fill='x')
        r = ttk.Frame(f); r.pack(fill='x', pady=(6, 0)); ttk.Label(r, text='Total stars of').pack(side='left', padx=(0, 4))
        self.view = tk.StringVar(value=next(iter(self.VIEWS)))
        b = ttk.Combobox(r, textvariable=self.view, values=list(self.VIEWS), state='readonly', width=46); b.pack(side='left')
        b.bind('<<ComboboxSelected>>', lambda e: self.refresh())
        ttk.Button(r, text='Save these parents', command=lambda: src.save(w)).pack(side='left', padx=12)
        self.finder = SparkFinder(f, self.refresh, per_row=3)
        self.info = tk.StringVar(); ttk.Label(f, textvariable=self.info, wraplength=1000).pack(anchor='w', pady=4)
        self.body = ttk.Frame(f); self.body.pack(fill='both', expand=True)
        src.listeners.append(self.refresh); w.bind('<Destroy>', lambda e: e.widget is w and src.listeners.remove(self.refresh)); self.refresh()

    def refresh(self):
        cur = self.src.current(); tree = cur['tree'] or cur.get('stars')       # stars don't depend on the uma to train
        title = cur['title'] or cur.get('pair') or cur['text']; F = self.finder; races = self.src.races.get(); now = (tree, self.view.get(), title, races, F.state())
        if now == self.shown: return
        self.shown = now; self.info.set(title)
        for c in self.body.winfo_children(): c.destroy()
        if not tree: F.note.set(''); return
        self.tables = []; seen = set(); keys = inherit.star_totals(tree, inherit.POSITIONS); F.names = sorted(named_stars(keys))
        for i, (title, pos) in enumerate(self.VIEWS[self.view.get()]):
            names = ' + '.join(name_of(tree[p]) for p in pos if p in tree) if len(pos) <= 3 else ''
            lf = ttk.LabelFrame(self.body, text=title + (f': {names}' if names else ''), padding=4); lf.grid(row=0, column=i, sticky='nsew', padx=3)
            fr, t = table(lf, (('stars', 'Stars', 85, 'e'), ('name', 'Spark', 170, 'w')), 10); fr.pack(fill='both', expand=True)
            lines = []
            for m in F.modes():
                stars = inherit.star_totals(tree, [p for p in pos if p in m])
                for k, own, rs in inherit.merge_races(stars, True):
                    kind = inherit.factor_kind(k * 100 + 1); full = inherit.merged_name(k, own, rs); race = kind == 'race'
                    n = sum(stars[r] for r in rs)
                    if not F.want(m, spark_name(k), full, n + (stars[k] if own else 0), race and not races): continue
                    seen.add((k, m))
                    lines.append((inherit.order(k), f'{stars[k]}★ (+{n}★)' if own and rs else f'{stars[k] if own else n}★', full + ' (race)' * race + ONLY * (m == inherit.PARENTS), inherit.band(kind)))
            for _, n, name, band in sorted(lines): t.insert('', 'end', values=(n, name), tags=(band,))
            self.body.columnconfigure(i, weight=1, uniform='c'); self.tables.append(t)
        F.tell(len(seen), keys, races)
        for i in range(len(self.tables), self.body.grid_size()[0]): self.body.columnconfigure(i, weight=0, uniform='')
        self.body.rowconfigure(0, weight=1)


class G1Viewer:
    """window with the G1s the two parents won, as a race calendar (layout of uma.guide's Agenda Planner): those a new parent trained from
    them should win too. get() -> (tree or None, title)"""
    YEARS = (('Junior Year', (1,)), ('Classic Year', (2, 3)), ('Senior Year', (3, 4)))         # with the values of inherit's G1 table shown in each
    MONTHS = ('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')
    LOOK = {(True, True): ('#CFE8C0', '#3C7D22', 'P1 + P2'), (True, False): ('#DCE9F7', '#2E75B6', 'P1'), (False, True): ('#FBE5D6', '#C55A11', 'P2')}

    def __init__(self, parent, src, get):
        self.get = get; self.shown = None; self.races = []; w = self.win = tk.Toplevel(parent); w.title('Common G1 Schedule'); w.geometry('1420x800'); w.minsize(1300, 400)
        f = ttk.Frame(w, padding=8); f.pack(fill='both', expand=True)
        self.info = tk.StringVar(); ttk.Label(f, textvariable=self.info, wraplength=1380, justify='left').pack(anchor='w')
        r = ttk.Frame(f); r.pack(fill='x', pady=4); self.who = tk.StringVar(value='either'); ttk.Label(r, text='Won by').pack(side='left', padx=(0, 3))
        for v, t in (('either', 'either parent'), ('both', 'both parents')): ttk.Radiobutton(r, text=t, value=v, variable=self.who, command=self.refresh).pack(side='left', padx=3)
        ttk.Label(r, text='').pack(side='left', padx=6)
        for key, t in (((True, True), 'both parents'), ((True, False), 'only parent 1'), ((False, True), 'only parent 2')):
            fill, line, _ = self.LOOK[key]; n = sum(key) * inherit.RACE_BONUS
            tk.Label(r, text=f'{t}: +{n} affinity', bg=fill, fg=line, font=('Segoe UI', 9, 'bold'), padx=6).pack(side='left', padx=3)
        ttk.Label(f, text='The affinity is what the new parent gains as a parent later if it wins the race too. A race open in the Classic and the Senior year is shown in both (*), but counts '
                          'only once. The same race at another racecourse is a different one: it has to be won at the racecourse shown.', foreground=GREY, wraplength=1380, justify='left').pack(anchor='w', pady=(0, 4))
        fr = ttk.Frame(f); fr.pack(fill='both', expand=True); c = self.cv = tk.Canvas(fr, background='#F2F4F8', highlightthickness=0)
        sb = tk.Scrollbar(fr, orient='vertical', command=c.yview, width=16); c.configure(yscrollcommand=sb.set); sb.pack(side='right', fill='y'); c.pack(side='left', fill='both', expand=True)
        self.name_font = tkfont.Font(w, family='Segoe UI', size=8, weight='bold'); self.small = tkfont.Font(w, family='Segoe UI', size=8)
        c.bind('<Configure>', lambda e: self.draw()); w.bind('<MouseWheel>', lambda e: c.yview() != (0.0, 1.0) and c.yview_scroll(-1 if e.delta > 0 else 1, 'units'))
        src.listeners.append(self.refresh); w.bind('<Destroy>', lambda e: e.widget is w and src.listeners.remove(self.refresh)); w.bind('<Escape>', lambda e: w.destroy()); self.refresh()

    def refresh(self):
        tree, title = self.get(); now = (tree, title, self.who.get())
        if now == self.shown: return
        self.shown = now; self.races = []
        if tree and any(p in tree for p in (10, 20)):
            a, b = (inherit.g1_wins(tree[p]) if p in tree else set() for p in (10, 20)); T = inherit.tables()['races']; undated = []
            for i in a & b if self.who.get() == 'both' else a | b:
                race, *when, course, dist, ground = T[i]; key = (i in a, i in b)
                if when[0]: self.races.append((-sum(key), race, course, f"{course}, {'Turf' if ground == 1 else 'Dirt'} {dist}", key, *when))
                else: undated.append(f'{race} ({course}, {self.LOOK[key][2]})')
            title += '\n' + '.  '.join(f'Parent {p // 10}: {name_of(tree[p])}, {len(w)} different G1s' if p in tree else f'Parent {p // 10}: empty' for p, w in ((10, a), (20, b))) + f'.  Won by both: {len(a & b)}.'
            if undated: title += ' Not in the normal calendar: ' + ', '.join(sorted(undated)) + '.'
            self.races.sort()                                                  # those of both parents first
        self.info.set(title); self.draw()

    def draw(self):
        """three years next to each other, each 4 half months wide; a row is as high as its fullest day"""
        c = self.cv; c.delete('all'); line = self.name_font.metrics('linespace'); card = 4 * line + 8; gap = 4; head = line + 12
        width = max(c.winfo_width(), 880); panel = (width - 2 * gap) / 3; cell = (panel - 5 * gap) / 4
        days = {}                                                              # {(year, half month 0-23): races}
        for x in self.races:
            for y, (_, when) in enumerate(self.YEARS):
                if x[5] in when: days.setdefault((y, 2 * (x[6] - 1) + x[7] - 1), []).append(x)
        high = [max([1] + [len(d) for (y, h), d in days.items() if h // 4 == r]) for r in range(6)]
        tops = [head + gap + sum(n * card + line + 6 for n in high[:r]) for r in range(7)]
        for y, (name, _) in enumerate(self.YEARS):
            x0 = y * (panel + gap); c.create_rectangle(x0, 0, x0 + panel - 1, tops[6], fill='#EDF0F6', outline='#D3D9E4')
            c.create_rectangle(x0, 0, x0 + panel - 1, head, fill='#C1695C', outline=''); c.create_text(x0 + panel / 2, head / 2, text=name, fill='white', font=('Segoe UI', 10, 'bold'))
            for h in range(24):
                x = x0 + gap + h % 4 * (cell + gap); t = tops[h // 4]; b = t + high[h // 4] * card; off = y == 0 and h < 13          # before the debut
                here = days.get((y, h), ())
                c.create_rectangle(x, t, x + cell, b, fill='#EDF0F6' if off else '#F8F9FC', outline='#E3E7EF' if off else '#D3D9E4')
                c.create_text(x + cell / 2, b + line / 2 + 1, text=f"{'Late' if h % 2 else 'Early'} {self.MONTHS[h // 2]}", font=self.small, fill='#9AA3B2' if off else '#444')
                for i, (_, race, _, where, key, when, *_) in enumerate(here):
                    fill, col, won = self.LOOK[key]; u = t + i * card; mid = x + cell / 2
                    c.create_rectangle(x + 1, u + 1, x + cell - 1, u + card - 1, fill=fill, outline=col, width=2 if all(key) else 1)
                    c.create_text(mid, u + 4 + line, text=race + ('*' if when == 3 else ''), font=self.name_font, width=cell - 6, justify='center')
                    c.create_text(mid, u + 4 + 2.5 * line, text=where, font=self.small, fill='#444'); c.create_text(mid, u + 4 + 3.5 * line, text=f'{won}  +{sum(key) * inherit.RACE_BONUS}', font=self.name_font, fill=col)
        c.configure(scrollregion=(0, 0, width, tops[6] + 1))


class SavedSetups:
    """window with the saved parent setups: open, rename, delete, compare"""
    COLS = (('label', 'Name', 200, 'w'), ('uma', 'Trained uma', 130, 'w'), ('p1', 'Parent 1 (its parents)', 270, 'w'), ('p2', 'Parent 2 (its parents)', 270, 'w'),
            ('found', 'Found sparks (total stars)', 300, 'w'), ('blue', 'Blue stars', 190, 'w'), ('pink', 'Pink stars', 170, 'w'), ('saved', 'Saved', 120, 'w'))

    def __init__(self, tab):
        self.tab = tab; self.src = src = tab.src; self.shown = None; self.by = {}
        w = self.win = tk.Toplevel(tab.app); w.title('Saved parent setups'); w.geometry('1330x420'); w.minsize(700, 250)
        f = ttk.Frame(w, padding=8); f.pack(fill='both', expand=True)
        self.finder = SparkFinder(f, self.refresh, 'Find setups with sparks'); self.finder.frame.pack_configure(pady=(0, 6))
        fr, self.tree = table(f, self.COLS, 10); self.tree.configure(selectmode='extended'); fr.pack(fill='both', expand=True)
        self.tree.bind('<Double-1>', lambda e: self.tree.identify_row(e.y) and self.open()); self.tree.bind('<Delete>', lambda e: self.delete())
        r = ttk.Frame(f); r.pack(fill='x', pady=(6, 0))
        for t, c in (('Open', self.open), ('Open in Spark viewer', lambda: self.open(True)), ('Common G1 Schedule...', self.g1_wins), ('Rename...', self.label), ('Delete', self.delete), ('Compare the two selected', self.compare)):
            ttk.Button(r, text=t, command=c).pack(side='left', padx=(0, 6))
        self.info = tk.StringVar(); ttk.Label(r, textvariable=self.info, foreground=GREY).pack(side='left', padx=6)
        src.listeners.append(self.refresh); w.bind('<Destroy>', lambda e: e.widget is w and src.listeners.remove(self.refresh)); self.refresh()

    def refresh(self):
        F = self.finder; q = F.text; now = (F.state(), [(s['label'], s['title'], s['saved'], id(s)) for s in self.src.setups])
        if now == self.shown: return
        self.shown = now; keep = self.picked(); self.tree.delete(*self.tree.get_children()); self.by = {}; self.tree.configure(displaycolumns=[c for c, *_ in self.COLS if c != 'found' or F.active()]); names = set()
        for s in self.src.setups:
            t = s['tree']; stars = inherit.star_totals(t, inherit.POSITIONS)
            every = named_stars(stars); mine = named_stars(inherit.star_totals(t, inherit.PARENTS)) if F.wants_parents() else {}; names |= set(every)
            if not F.met(every, mine): continue                                # every added spark must be there
            hits = list(dict.fromkeys(f'{n}{ONLY * (m == inherit.PARENTS)} {(mine if m == inherit.PARENTS else every)[n]}' for n, m, _ in F.queries()))
            if q:
                more = [f"{inherit.merged_name(k, own, rs)} {(stars[k] if own else 0) + sum(stars[r] for r in rs)}" for k, own, rs in inherit.merge_races(stars, True) if finds(q, inherit.merged_name(k, own, rs))]
                if not more: continue
                hits += more
            side = lambda b: name_of(t[b]) + (' (' + ' + '.join(name_of(t[p]) for p in (b + 1, b + 2) if p in t) + ')' if b + 1 in t or b + 2 in t else '') if b in t else ''
            tot = lambda kind: ', '.join(f'{inherit.factor_name(k * 100 + 1)} {stars[k]}' for k in (inherit.pink_order(stars) if kind == 'apt' else sorted(stars)) if inherit.factor_kind(k * 100 + 1) == kind)
            i = self.tree.insert('', 'end', values=(s['label'] or s['title'], name_of(t['self']), side(10), side(20), ', '.join(hits), tot('stat'), tot('apt'), s['saved'])); self.by[i] = s
            if any(s is k for k in keep): self.tree.selection_add(i)
        F.names = sorted(names); F.note.set(f'{len(self.by)} of {len(self.src.setups)} setups' if F.active() else '')
        self.info.set('Double-click opens a setup in the Inheritance tab.' if self.src.setups else 'Nothing saved yet: press "Save these parents" in the Inheritance tab.')

    def picked(self): return [self.by[i] for i in self.tree.selection() if i in self.by]

    def one(self):
        p = self.picked()
        if len(p) != 1: messagebox.showinfo('Parent setups', 'Select one setup.', parent=self.win); return None
        return p[0]

    def open(self, viewer=False):
        s = self.one()
        if not s: return
        self.src.open(s)
        if viewer: self.tab.open_viewer()
        else: self.tab.app.nb.select(self.tab.frame); self.tab.app.lift()

    def g1_wins(self):
        s = self.one()
        if s: G1Viewer(self.win, self.src, lambda: (s['tree'], self.src.show_name(s)))

    def label(self):
        s = self.one()
        if not s: return
        t = simpledialog.askstring('Rename', f"Name of the setup (empty = default name):\n\nDefault: {s['title']}", initialvalue=s['label'], parent=self.win)
        if t is not None: self.src.relabel(s, t)

    def delete(self):
        p = self.picked()
        if not p: messagebox.showinfo('Parent setups', 'Select the setups to delete.', parent=self.win); return
        what = f'"{self.src.show_name(p[0])}"' if len(p) == 1 else f'these {len(p)} setups'
        if messagebox.askyesno('Delete', f'Delete {what}? This cannot be undone.', parent=self.win): self.src.delete(p)

    def compare(self):
        p = self.picked()
        if len(p) != 2: messagebox.showinfo('Parent setups', 'Select two setups (Ctrl+click).', parent=self.win); return
        self.tab.open_comparer(p)
