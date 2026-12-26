"""Parent search tab: finds trainers on uma.moe who lend a good parent for a character, style and CM (how: parent_search.py)."""
import gc, queue, threading, time
import tkinter as tk
from tkinter import ttk, messagebox

import cm_builds as cb
import inherit
import parent_search as ps
import uma_multitool as vc
from inherit_tab import COLOURS, GREY, KeyWindow, SearchBox, name_of, table
from parent_filter import Filter
from sim_tabs import GREY as NONE, RUN_FG, HkButton, StyleBox, confirm_reload, data_state, item_key

ON, OFF = '☑', '☐'
KEEP = 30 * 60                                    # the answers of uma.moe are used again for so long (another number of parents, another character)


def star(k, n, own=0): return f'{n}★' + (f' ({own}★)' if own else '') + f' {inherit.factor_name(k * 100 + 1)}'


class ParentTab:
    P_COLS = (('on', '', 26, 'center'), ('uma', 'Main parent (click to tick)', 160, 'w'), ('use', 'Usage', 44, 'e'), ('win', '+% winrate', 68, 'e'), ('act', 'Activates', 58, 'e'), ('skill', 'Inherited skill', 190, 'w'))
    W_COLS = (('on', '', 26, 'center'), ('skill', 'White spark (click to tick)', 180, 'w'), ('use', 'Bought', 44, 'e'), ('win', '+% winrate', 68, 'e'), ('lsp', 'L/100 SP', 64, 'e'))
    COLS = (('uma', 'Main parent', 170, 'w'), ('aff', 'Affinity', 55, 'e'), ('blue', 'Blue (parent alone)', 175, 'w'), ('pink', 'Pink (parent alone)', 165, 'w'), ('green', 'Green', 45, 'center'), ('white', 'All white', 58, 'e'),
            ('hits', 'Wanted white (alone)', 138, 'center'), ('g1', 'G1 wins (its parents)', 122, 'center'), ('trainer', 'Trainer', 105, 'w'), ('code', 'Friend code', 95, 'w'), ('fol', 'Followers', 78, 'e'), ('saved', 'Saved', 45, 'center'), ('gps', 'Its parents', 290, 'w'), ('score', 'Score', 55, 'e'), ('card', 'Support card lent too', 190, 'w'), ('date', 'Listed', 85, 'w'))

    def __init__(self, app, nb):
        self.app = app; self.q = queue.Queue(); self.running = False; self.stop = False; self.G = None; self.shown = None; self.uma = None; self.after_id = None; self.rows = []; self.batches = []; self.pool = None; self.job = 0
        self.names = cb.characters(); self.name = tk.StringVar(); self.n = tk.StringVar(value=str(app.settings.get('parents_n') or 10)); self.info = tk.StringVar(); self.aim = tk.StringVar(); self.pop = None; self.pop_of = None
        self.mode = tk.StringVar(value=app.settings.get('parents_mode') if app.settings.get('parents_mode') in dict(ps.MODES) else 'parent')
        f = self.frame = ttk.Frame(nb, padding=6); nb.add(f, text='Parent search')
        r = ttk.Frame(f); r.pack(fill='x'); ttk.Label(r, text='Character to train').pack(side='left', padx=(0, 3))
        SearchBox(r, self.name, self.names, self.changed, width=34).entry.pack(side='left')
        self.style = StyleBox(r, 'Style:', on_change=lambda: app.sync_style(self.style)); self.style.frame.pack(side='left', padx=(10, 6)); self.style.set('Senkou')
        ttk.Label(r, text='CM').pack(side='left', padx=(4, 0))
        ttk.Spinbox(r, from_=1, to=max(app.cms), textvariable=app.cm, width=4, command=app.on_cm).pack(side='left', padx=(3, 12))      # the Race row's CM, as in the analyzers
        ttk.Label(r, text='Parents to show').pack(side='left', padx=(0, 3)); s = ttk.Spinbox(r, textvariable=self.n, from_=1, to=50, width=4); s.pack(side='left'); s.bind('<Return>', lambda e: self.find())
        self.btn = ttk.Button(r, text='Find parents', command=self.find); self.btn.pack(side='left', padx=(10, 4))
        self.cancel_btn = ttk.Button(r, text='Cancel', command=self.cancel, state='disabled'); self.cancel_btn.pack(side='left')
        self.filter_btn = ttk.Button(r, text='Filter...', command=lambda: self.filter.open()); self.filter_btn.pack(side='left', padx=(10, 0))
        ttk.Button(r, text='uma.moe key...', command=lambda: KeyWindow(app)).pack(side='right')
        self.hk_btn = HkButton(r, 'Import Hakuraku', lambda: self.find(refresh=True), lambda: getattr(self, 'tree', None), 'The app has to find out first which parents and sparks win: about 5 minutes, only the first time.'); self.hk_btn.pack(side='right', padx=6)
        r = ttk.Frame(f); r.pack(fill='x', pady=(3, 2)); m = ttk.Frame(r); m.pack(side='right'); ttk.Label(m, text='Search for a', font=('Segoe UI', 9, 'bold')).pack(side='left', padx=(6, 4))
        for k, t in ps.MODES: ttk.Radiobutton(m, text=t, value=k, variable=self.mode).pack(side='left', padx=(0, 8))
        self.mode.trace_add('write', lambda *_: self.mode_changed()); self.state = tk.Label(r, anchor='w'); self.state.pack(side='left'); ttk.Label(r, textvariable=self.info, foreground=RUN_FG).pack(side='left', padx=12)

        self.filter = Filter(app, self.filtered, lambda: self.find(), self.mode); r = self.filter_row = ttk.Frame(f); ttk.Button(r, text='Clear filter', command=self.filter.clear).pack(side='right', padx=(6, 0))
        self.filter_text = tk.StringVar(); ttk.Label(r, textvariable=self.filter_text, foreground='#9C5700', wraplength=1080, justify='left').pack(side='left', anchor='w')
        body = self.body = ttk.PanedWindow(f, orient='horizontal'); body.pack(fill='both', expand=True)
        left = ttk.Frame(body); body.add(left, weight=0); right = ttk.Frame(body); body.add(right, weight=1); self.wide = False; body.bind('<Configure>', self.divide)
        a = ttk.Frame(left); a.pack(fill='x', pady=(0, 4)); ttk.Label(a, text='Add spark').pack(side='left', padx=(0, 4)); self.extra = tk.StringVar(); self.extras = {}
        for n, ks in ps.spark_names().items():
            for k in ks:
                b = inherit.band(inherit.factor_kind(k * 100 + 1)); card = k // 100 * 100 + k % 100
                if b == 'white': self.extras[n] = k
                elif b == 'green' and str(card) in vc.OUTFITS: self.extras[f'{n} - {vc.uma_name(card)}'] = k
        x = SearchBox(a, self.extra, list(self.extras), self.add_spark, width=28); x.tint = lambda n: COLOURS['green'] if inherit.factor_kind(self.extras[n] * 100 + 1) == 'unique' else 'black'; x.entry.pack(side='left', fill='x', expand=True)
        ttk.Label(a, text='(green = main parent)', foreground=GREY).pack(side='left', padx=(6, 0))
        fr, self.pt = table(left, self.P_COLS, 5); fr.pack(fill='both', expand=True); fr, self.wt = table(left, self.W_COLS, 5); fr.pack(fill='both', expand=True, pady=(4, 0))
        for t, k in ((self.pt, 'parents'), (self.wt, 'whites')):
            t.tag_configure('off', foreground=GREY); t.tag_configure('added', background='#E6F0FA'); t.bind('<ButtonRelease-1>', lambda e, t=t, k=k: self.toggle(t, k, e))
        ttk.Label(left, textvariable=self.aim, foreground=GREY, wraplength=420, justify='left').pack(anchor='w', pady=(3, 0)); left.bind('<Configure>', lambda e: left.winfo_children()[-1].configure(wraplength=max(200, e.width - 10)))
        b = ttk.Frame(right); b.pack(side='bottom', fill='x', pady=(4, 0))
        self.acts = [ttk.Button(b, text=t, command=c, state='disabled') for t, c in (('Use as parent 2 in Inheritance', self.use), ('Save to veteran list', self.save), ('Save all of the last search', lambda: self.save(True)))]
        self.copy_btn = tk.Button(b, text='Copy friend code', state='disabled', bg='#E4E4E4', disabledforeground='#9A9A9A', command=self.copy, font=('Segoe UI', 11, 'bold'), relief='flat', bd=0, padx=14, pady=3, cursor='hand2', activebackground='#174F82', activeforeground='white'); self.copy_btn.pack(side='left', padx=(0, 10))
        for x in self.acts: x.pack(side='left', padx=(0, 6))
        self.detail = tk.Text(right, height=3, wrap='word', font=('Segoe UI', 9), relief='flat', background=ttk.Style(app).lookup('TFrame', 'background') or '#F0F0F0', state='disabled'); self.detail.pack(side='bottom', fill='x', pady=(3, 0))
        fr, self.tree = table(right, self.COLS, 6); fr.pack(fill='both', expand=True, padx=(6, 0)); self.tree.tag_configure('full', foreground='#9C5700')
        self.sort = None
        for c, text, *_ in self.COLS: self.tree.heading(c, command=lambda c=c: self.sort_by(c))
        self.tree.bind('<<TreeviewSelect>>', lambda e: self.describe()); self.tree.bind('<Double-1>', lambda e: self.tree.identify_row(e.y) and self.save())
        self.tree.bind('<Escape>', lambda e: self.unselect()); app.bind_all('<Button-1>', self.elsewhere, add='+'); f.bind('<Unmap>', lambda e: self.app.state() == 'iconic' or self.unselect()); app.bind('<Configure>', lambda e: e.widget is app and self.pop and self.place_pop(), add='+')
        app.cm.trace_add('write', lambda *_: self.changed()); f.bind('<Map>', lambda e: self.changed()); self.filtered(); self.refresh()

    def divide(self, e):
        """the left lists get the width of their columns at first; after that the line between can be dragged"""
        if not self.wide and e.width > 300: self.wide = True; self.app.after_idle(lambda: self.body.sashpos(0, min(400, int(.42 * e.width))))

    # ---- what is chosen
    def mode_changed(self): self.app.settings['parents_mode'] = self.mode.get(); self.app.save_settings_file(); self.fill_guide()

    def key(self):
        try: cm = int(self.app.cm.get())
        except ValueError: return None
        return (cm, self.style.get() or 'Senkou') if cm in vc.cm_list() else None

    def count(self):
        try: return max(1, min(50, int(self.n.get().strip())))
        except ValueError: return 10

    def refresh(self):
        """another uma selected in the list: its character (not for a saved parent)"""
        it = self.app.selected_item() if hasattr(self.app, 'tree') else None
        if it and not it[1].get('parent') and item_key(it) != self.uma:
            self.uma = item_key(it); n = next((n for n, i in self.names.items() if i == it[1].get('card')), None)
            if n and n != self.name.get(): self.name.set(n)

    def changed(self):
        if self.after_id: self.app.after_cancel(self.after_id)
        self.after_id = self.app.after(200, self.show_saved)

    def show_saved(self):
        self.after_id = None; k = self.key(); self.update_button()
        if self.running or not self.frame.winfo_ismapped(): return
        t = ps.saved_at(*k) if k else None
        if (k, t) != self.shown: self.shown = (k, t); self.G = ps.saved(*k) if t else None; self.fill_guide()

    def what(self, k): return f'CM{k[0]} {dict(vc.STRATEGIES)[k[1]]}, parents of the strongest umas'

    def update_button(self):
        k = self.key(); old = bool(k) and ps.stale(*k)
        self.hk_btn.look(f'CM{k[0]} {dict(vc.STRATEGIES)[k[1]]}' if k else '', bool(k) and ps.saved_at(*k) is None, old)
        self.state.configure(**(data_state(self.what(k), ps.saved_at(*k), old) if k else dict(text='○ Hakuraku data: choose a CM', fg=NONE)))

    # ---- the user's own criteria and sparks
    def filtered(self):
        """the filter was changed: it is shown above the lists"""
        t = self.filter.text(); self.filter_text.set(f'Filter: {t}'); self.filter_btn.configure(text='Filter (on)...' if t else 'Filter...')
        if t: self.filter_row.pack(fill='x', pady=(0, 3), before=self.body)
        else: self.filter_row.pack_forget()
        self.fill_guide()

    def mine(self):
        """the sparks added by hand for this CM and style"""
        k = self.key(); return self.app.settings.get('parents_added', {}).get(f'{k[0]}|{k[1]}', []) if k else []

    def add_spark(self):
        """a spark was picked in Add spark: ticked in the main parents (green) or white sparks, as a new line if it isn't listed"""
        n = self.extra.get(); self.extra.set(''); k = self.extras.get(n)
        if not k or self.running: return
        if not self.key(): messagebox.showinfo('Parent search', 'Choose a CM number first: added sparks count for one CM and style.', parent=self.app); return
        s = self.app.settings; t, w = (self.pt, 'parents') if inherit.factor_kind(k * 100 + 1) == 'unique' else (self.wt, 'whites'); r = next((r for r in self.lines(w) if self.same(r, k)), None)
        if not r: s.setdefault('parents_added', {}).setdefault('|'.join(map(str, self.key())), []).append(k)
        elif not self.ticked(r): self.set_tick(r, True)
        self.app.save_settings_file(); self.fill_guide(); i = next(str(i) for i, r in enumerate(self.lines(w)) if self.same(r, k)); t.see(i); t.selection_set(i)

    def same(self, r, k): return r['card'] == k // 100 * 100 + k % 100 if 'card' in r else r['spark'] == k

    def lines(self, w):
        """the rows of a list: the advice, then the added sparks that aren't in it"""
        rows = self.G[w] if self.G else []; green = w == 'parents'
        return rows + [ps.added_row(k, rows) for k in self.mine() if (inherit.factor_kind(k * 100 + 1) == 'unique') == green and not any(self.same(r, k) for r in rows)]

    # ---- the advice: which main parents and white sparks are looked for
    def ticked(self, r):
        """an unticked one stays off for every CM and style, a ticked one only counts for this CM and style"""
        s = self.app.settings; return bool(r.get('added')) or any(self.same(r, k) for k in self.mine() if ('card' in r) == (inherit.factor_kind(k * 100 + 1) == 'unique')) or r['sid'] not in s.get('parents_off', []) and (r['on'] or f"{self.key()[0]}|{self.key()[1]}|{r['sid']}" in s.get('parents_on', []))

    def set_tick(self, r, yes):
        """an added spark goes away again when it is unticked"""
        s = self.app.settings; off, on = s.setdefault('parents_off', []), s.setdefault('parents_on', []); me = f"{self.key()[0]}|{self.key()[1]}|{r['sid']}"
        for l, x in ((off, r['sid']), (on, me)):
            while x in l: l.remove(x)
        l = self.mine(); l[:] = [k for k in l if ('card' in r) != (inherit.factor_kind(k * 100 + 1) == 'unique') or not self.same(r, k)]
        if r.get('added'): return
        if not yes and r['on']: off.append(r['sid'])
        elif yes and not r['on']: on.append(me)

    def toggle(self, t, k, ev):
        i = t.identify_row(ev.y)
        if not i or not self.key() or self.running: return
        r = self.lines(k)[int(i)]; self.set_tick(r, not self.ticked(r)); self.app.save_settings_file(); self.fill_guide(t)

    def fill_guide(self, only=None):
        pc = lambda x: f'{100 * x:.0f}%'
        for t, k in ((self.pt, 'parents'), (self.wt, 'whites')):
            if only and t is not only: continue
            y = t.yview()[0]; t.delete(*t.get_children())
            for i, r in enumerate(self.lines(k)):
                on = self.ticked(r)
                if r.get('added'): t.insert('', 'end', iid=str(i), values=(ON, vc.uma_name(r['card']), '', '', '', r['skill']) if k == 'parents' else (ON, r['name'], '', '', ''), tags=('added',)); continue
                win = f"{100 * r['lift' if k == 'parents' else 'd']:+.1f}%"
                v = (vc.uma_name(r['card']), pc(r['use']), win, '?' if r['rate'] is None else pc(r['rate']), r['skill'] + (' (recovery)' if r['heal'] else '')) if k == 'parents' else \
                    (r['name'], pc(r['use']), win, '' if r['lsp'] is None else f"{r['lsp'] / 10:.2f}")
                t.insert('', 'end', iid=str(i), values=(ON if on else OFF, *v), tags=() if on else ('off',))
            if only: t.yview_moveto(y)
        if not self.G: self.aim.set('Press "Find parents". The first search for a CM and style also reads the builds of its strongest umas from hakuraku.moe and tests the white skills in the umalator: about 5 minutes, only once.' if self.key() else ''); return
        G = self.G; name = lambda k: inherit.factor_name(k * 100 + 1); d, s, y = ps.pinks(G['cm'], G['style'])
        if self.mode.get() == 'ggp': self.aim.set('Great-grandparent, for looping white sparks: any uma can come up, so the main parents above are not used. The ticked white sparks of the uma itself count most, those of its two parents moderately, dirt sparks a little. Blue and green do not count.'); return
        if self.mode.get() == 'gp': self.aim.set(f"Grandparent: the uma's own sparks count most: blue ({' or '.join(map(name, ps.must_blue(self.filter.value()) or ps.blue_wanted(G)))}), pink ({name(d)}, then {name(s)} and {name(y)}) and green (main parents above). Of its two parents only white sparks, dirt and G1 wins count, a little."); return
        self.aim.set((f"Blue: {' or '.join(map(name, ps.blue_wanted(G)))} 3★ or more, 6★ in all." if not ps.must_blue(self.filter.value()) else 'Blue: as in the filter.') + f" Pink: {name(d)}, then {name(s)} and {name(y)}. From {G['teams']:,} teams of {G['players']:,} players with {', '.join(map(vc.uma_name, G['runners']))}."
                     + (f" Small sample: the numbers can be far off by chance." if G['players'] < cb.SMALL else '') + (f" {G['note']}" if G['note'] else ''))

    # ---- searching
    def busy(self, on):
        self.running = on
        self.btn.configure(state='disabled' if on else 'normal'); self.hk_btn.enable(not on)
        self.cancel_btn.configure(state='normal' if on else 'disabled')

    def cancel(self): self.stop = True; self.info.set('Cancelling...')

    def find(self, refresh=False):
        """Find parents; refresh: Import Hakuraku (only the advice is read again)"""
        if self.running: return
        k = self.key(); card = self.names.get(self.name.get())
        if not k: messagebox.showinfo('Parent search', 'Choose a CM number.', parent=self.app); return
        force = refresh and vc.hk_recent(ps.saved_at(*k))      # (there is new data already: asked first, then all of it is read again)
        if refresh and not confirm_reload(self.what(k), ps.saved_at(*k), self.app): return
        if not refresh and not card: messagebox.showinfo('Parent search', 'Choose the character to train (type part of the name).', parent=self.app); return
        if not refresh and not vc.uma_moe_key():
            messagebox.showinfo('Parent search', 'The search needs your own API key for uma.moe (free). The next window says how to get one.', parent=self.app); KeyWindow(self.app); return
        gc.collect()                                         # variables of closed windows must not be cleaned up by the thread below
        import umalator_site as us
        n = self.count(); self.app.settings['parents_n'] = n; self.app.save_settings_file(); self.busy(True); self.stop = False; self.job += 1; job = self.job; self.info.set('Searching...'); have = ps.saved(*k); pool = self.pool; must = self.filter.value(); mode = self.mode.get(); added = list(self.mine())
        off, on = set(self.app.settings.get('parents_off', [])), set(self.app.settings.get('parents_on', []))
        def log(m):
            if self.stop: raise us.Cancelled()
            self.q.put((job, 'log', m))
        def work():
            try:
                G = ps.guide(*k, log, refresh=refresh, force=force) if refresh or not have else have; self.q.put((job, 'guide', G))
                if refresh: self.q.put((job, 'done', None)); return
                green = lambda i: inherit.factor_kind(i * 100 + 1) == 'unique'; hand = lambda r: any(self.same(r, i) for i in added if green(i) == ('card' in r))
                tick = lambda r: hand(r) or r['sid'] not in off and (r['on'] or f"{k[0]}|{k[1]}|{r['sid']}" in on); extra = lambda w, g: G[w] + [ps.added_row(i, G[w]) for i in added if green(i) == g and not any(self.same(r, i) for r in G[w])]
                P = [r for r in extra('parents', True) if r.get('added') or tick(r)]; own = [r for r in P if r['card'] // 100 == card // 100]; P = [r for r in P if r not in own]; W = [r for r in extra('whites', False) if r.get('added') or tick(r)]; blue = ps.must_blue(must) or ps.blue_wanted(G)
                if mode == 'ggp' and not W: raise LookupError('No white spark is ticked. A great-grandparent is chosen by its white sparks: tick at least one in the list on the left.')
                if not P and mode != 'ggp': raise LookupError('No main parent is ticked' + (' (a character cannot be its own parent)' if own else '') + '. Tick at least one in the list on the left.')
                same = (k, mode, card // 100 if mode == 'ggp' else 0, G['fetched'], tuple(r['sid'] for r in P), tuple(r['sid'] for r in W), repr(must))
                if pool and pool[0] == same and time.time() - pool[1] < KEEP: found = pool[2]
                else: found = ps.search(*k, card, P, W, blue, log, must, mode); self.q.put((job, 'pool', (same, time.time(), found)))
                log('Ranking'); rows, total = ps.rank(found, *k, card, P, W, blue, n, must, mode)
                self.q.put((job, 'done', (rows, total, card, k, mode)))
            except us.Cancelled: self.q.put((job, 'none', None))
            except vc.NoUmaLog as e: self.q.put((job, 'none', f'{e}\n\nChoose a CM with a similar course that has a UmaLog.'))
            except (LookupError, ps.Refused) as e: self.q.put((job, 'none', str(e)))
            except Exception as e: self.q.put((job, 'error', vc.no_home(str(e) or type(e).__name__)))
        threading.Thread(target=work, daemon=True).start(); self.app.after(150, self.poll)

    def poll(self):
        try:
            while True:
                job, what, v = self.q.get_nowait()
                if job != self.job: continue
                if what == 'log':
                    if not self.stop: self.info.set(v + '...')
                    continue
                if what == 'pool': self.pool = v; continue
                if what == 'guide':
                    if self.key() == (v['cm'], v['style']): self.G = v; self.shown = (self.key(), ps.saved_at(*self.key())); self.fill_guide()
                    self.update_button(); self.app.builds_downloaded(); continue
                self.busy(False)
                if what == 'done':
                    if v: self.fill(*v)
                    else: self.info.set('')
                elif what == 'none' and v is None: self.info.set('Cancelled.')
                else: self.info.set(''); (messagebox.showinfo if what == 'none' else messagebox.showerror)('Parent search', v if what == 'none' else f'Could not finish the search:\n{v}', parent=self.app)
                self.show_saved(); return
        except queue.Empty: pass
        self.app.after(200, self.poll)

    # ---- results
    def fill(self, rows, total, card, k, mode):
        """the parents of a new search on top, those of the earlier ones below them (kept until the app closes); a trainer who is in the new ones goes from the old ones"""
        weak = sum(r['level'] == 2 for r in rows); new = {r['code'] for r in rows}; what = f"{vc.uma_name(card)}, CM{k[0]} {dict(vc.STRATEGIES)[k[1]]}" + ('' if mode == 'parent' else f', as a {dict(ps.MODES)[mode].lower()}')
        for r in rows: r['trainee'] = card; r['found'] = what
        self.batches = [b for b in [rows] + [[r for r in b if r['code'] not in new] for b in self.batches] if b]; self.sort = None; self.list_rows()
        self.info.set(f"{len(rows)} of {total:,} parents for {what}, best first." + (f' {weak} of them miss some of what is looked for.' if weak else '') if rows else 'uma.moe lists no parent that meets the whole filter. Lower a number or tick more main parents.' if self.filter.text() else 'uma.moe lists no such parent.')
        if rows: self.tree.see('0')
        self.describe()

    def list_rows(self):
        self.tree.delete(*self.tree.get_children()); self.rows = []
        for n, b in enumerate(self.batches):
            if n: self.tree.insert('', 'end', iid=f'gap{n}')
            for r in sorted(b, key=lambda r: self.sort_key(r, self.sort[0]), reverse=self.sort[1]) if self.sort else b: self.tree.insert('', 'end', iid=str(len(self.rows)), tags=('full',) if (r['followers'] or 0) >= ps.FULL else (), values=self.shown_as(r)); self.rows.append(r)

    def shown_as(self, r):
        t = r['tree']; c = r['support']
        total = lambda z: f'{len(z)}: {sum(s for _, s in z)}★'; own = r['own']
        return (name_of(t['self']), r['aff'], ', '.join(star(a, b, own.get(a, 0)) for a, b in r['blue'].items()), ', '.join(star(a, b, own.get(a, 0)) for a, b in r['pink'].items()), f"{r['green']}★", r['white'],
                f"{total(r['hits'])} ({total(r['mine'])})", f"{r['wins'][0]} ({', '.join(map(str, r['wins'][1:]))})", r['trainer'], r['code'], 'full' if (r['followers'] or 0) >= ps.FULL else r['followers'], '✓' if self.app.parents.has(r) else '',
                ' + '.join(name_of(t[p]) for p in (10, 20) if p in t), r['score'] or '', f"{cb.card_name(c['support_card_id'])} LB{c.get('limit_break_count') or 0}" if c.get('support_card_id') else '', r['updated'][:10])

    def sort_key(self, r, c):
        n = {'aff': r['aff'], 'g1': r['wins'][0], 'hits': (len(r['hits']), sum(s for _, s in r['hits'])), 'white': r['white'], 'green': r['green'], 'blue': sum(r['blue'].values()), 'pink': sum(r['pink'].values()), 'fol': r['followers'] or 0, 'score': r['score'] or 0}
        return n[c] if c in n else str(self.shown_as(r)[[x[0] for x in self.COLS].index(c)]).lower()

    def sort_by(self, c):
        """a heading was clicked: each search is sorted by itself; the third click gives the ranking back"""
        text = c in ('uma', 'trainer', 'code', 'gps', 'card'); keep = self.picked()
        self.sort = (c, not text) if not self.sort or self.sort[0] != c else (c, text) if self.sort[1] != text else None; self.list_rows()
        i = next((i for i, r in enumerate(self.rows) if r is keep), None)
        if i is not None: self.tree.selection_set(str(i)); self.tree.see(str(i))

    def picked(self):
        s = self.tree.selection(); return self.rows[int(s[0])] if s and s[0].isdigit() else None

    def describe(self):
        r = self.picked(); t = 'Click a parent to see its white sparks.' if self.rows else ''; self.show_pop(r)
        if r:
            t = f"Found for {r['found']}. Shared G1 wins with its parents: {' and '.join(map(str, r['shared']))}." + (f" Its parent{'s' if len(r['also']) > 1 else ''} {' and '.join(map(vc.uma_name, r['also']))} can also pass on a wanted unique skill." if r['also'] else '')
            if r['must']: t += ' Filter: ' + ', '.join(f'{n} {s}' + '★' * (n not in (ps.WINS, ps.WHITES)) + ' (parent only)' * (o and n != ps.WINS) for n, o, s in r['must']) + '.'
            if (r['followers'] or 0) >= ps.FULL: t += ' This trainer has the most followers allowed: you can only follow once a place is free.'
        self.detail.configure(state='normal'); self.detail.delete('1.0', 'end'); self.detail.insert('1.0', t); self.detail.configure(state='disabled')
        for b in self.acts[:-1]: b.configure(state='normal' if r else 'disabled')
        self.acts[-1].configure(state='normal' if self.rows else 'disabled')
        c = r and r['code']; self.copy_btn.configure(text='Copy friend code' + (f"  {' '.join(c[i:i + 3] for i in range(0, len(c), 3))}" if r else ''), state='normal' if r else 'disabled', bg='#1F6FB5' if r else '#E4E4E4', fg='white', disabledforeground='#9A9A9A')

    # ---- the window with the white sparks of the parent clicked
    def unselect(self):
        if self.tree.selection(): self.tree.selection_set(())
        self.show_pop(None)

    def elsewhere(self, e):
        """a click anywhere in the app: outside of the results and their buttons it ends the selection"""
        if not self.tree.selection(): return
        w = str(e.widget); within = lambda x: w == str(x) or w.startswith(str(x) + '.')
        if w == str(self.tree): keep = self.tree.identify_region(e.x, e.y) != 'nothing' and self.tree.identify_row(e.y).isdigit() or self.tree.identify_region(e.x, e.y) in ('heading', 'separator')
        else: keep = within(self.tree.master) or within(self.copy_btn.master) or within(self.detail) or self.pop is not None and within(self.pop)
        if not keep: self.app.after_idle(self.unselect)

    def show_pop(self, r):
        if r is not None and r is self.pop_of and self.pop: return
        if self.pop: self.pop.destroy()
        self.pop = None; self.pop_of = r
        if not r or not self.frame.winfo_ismapped(): return
        w = self.pop = tk.Toplevel(self.app); w.withdraw(); w.overrideredirect(True); w.configure(background='#1F4E79'); f = tk.Frame(w, background='white', padx=10, pady=6); f.pack(fill='both', expand=True, padx=1, pady=1)
        h = tk.Frame(f, background='white'); h.pack(fill='x'); tk.Label(h, text=f"White sparks of {name_of(r['tree']['self'])}" + (f", {r['trainer']}" if r['trainer'] else ''), font=('Segoe UI', 11, 'bold'), foreground='#1F4E79', background='white').pack(side='left')
        x = tk.Label(h, text='✕', background='white', cursor='hand2', padx=6); x.pack(side='right'); x.bind('<Button-1>', lambda e: self.app.after_idle(self.unselect))
        tk.Label(h, text='stars of the parent and its two parents together (of the parent alone)', font=('Segoe UI', 9), foreground='#666666', background='white').pack(side='left', padx=12)
        lines = self.white_lines(r); n = max(8, -(-len(lines) // 3)); b = tk.Frame(f, background='white'); b.pack(fill='both', expand=True, pady=(4, 0))
        for i in range(0, max(1, len(lines)), n):
            t = tk.Text(b, width=41, height=n, font=('Segoe UI', 9), relief='flat', background='white', wrap='none', cursor='arrow', tabs=(200, 'right', 206), takefocus=False); t.pack(side='left', anchor='n', padx=(0, 10))
            t.tag_configure('head', font=('Segoe UI', 9, 'bold'), foreground='#1F4E79'); t.tag_configure('want', background='#E3F3E1'); t.tag_configure('own', foreground='#666666')
            for text, own, tag in lines[i:i + n]: t.insert('end', text, tag); t.insert('end', f'\t({own}★)\n' if own else '\n', (tag, 'own'))
            t.configure(state='disabled')
        w.update_idletasks(); self.place_pop(); self.own_pop(); w.deiconify(); w.lift()

    def own_pop(self):
        """make the app its owner for Windows: always just above the app, never above other programs, gone while the app is minimised"""
        try:
            import ctypes; f = ctypes.windll.user32.SetWindowLongPtrW; f.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]; f.restype = ctypes.c_void_p; f(int(self.pop.frame(), 16), -8, int(self.app.frame(), 16))
        except (AttributeError, OSError, ValueError, tk.TclError): pass

    def place_pop(self):
        """above the results, so that the list stays visible"""
        w = self.pop; t = self.tree; W, H = w.winfo_reqwidth(), w.winfo_reqheight(); w.geometry(f'+{max(self.app.winfo_rootx(), t.winfo_rootx() + t.winfo_width() - W)}+{max(0, t.winfo_rooty() - H - 4)}')

    def white_lines(self, r):
        """[(text, stars of the parent alone, tag)]: the wanted ones, other skills, scenarios, races; most stars first"""
        every, own = (inherit.star_totals(r['tree'], p) for p in (('self', 10, 20), ('self',))); kind = lambda k: inherit.factor_kind(k * 100 + 1); name = lambda k: inherit.factor_name(k * 100 + 1); out = []
        ks = sorted((k for k in every if inherit.band(kind(k)) == 'white'), key=lambda k: (-every[k], -own.get(k, 0), name(k))); want = set(r['want'])
        for head, xs, tag in (('Wanted', [k for k in ks if k in want], 'want'), ('Other skills', [k for k in ks if k not in want and kind(k) not in ('race', 'scenario')], ''), ('Scenarios', [k for k in ks if k not in want and kind(k) == 'scenario'], ''), ('Races', [k for k in ks if k not in want and kind(k) == 'race'], '')):
            if xs: out += [(f'{head} ({len(xs)})', 0, 'head')] + [(f'{name(k)}\t{every[k]}★', own.get(k, 0), tag) for k in xs]
        return out or [('No white sparks.', 0, '')]

    def marks(self):
        for i, r in enumerate(self.rows): self.tree.set(str(i), 'saved', '✓' if self.app.parents.has(r) else '')

    def save(self, every=False):
        gs = (self.batches[0] if self.batches else []) if every else [r for r in [self.picked()] if r]
        if gs: self.app.save_parents(*gs)

    def copy(self):
        r = self.picked()
        if r: self.app.clipboard_clear(); self.app.clipboard_append(r['code']); self.app.status.set(f"Copied the friend code of {r['trainer'] or 'this trainer'}: {r['code']}. In the game: Friends > Trainer Search.")

    def use(self):
        r = self.picked()
        if r: self.app.inherit_tab.src.use_friend({k: r[k] for k in ('code', 'trainer', 'card', 'score', 'updated', 'tree', 'site', 'note')}, vc.outfit_info(r['trainee'])[0]); self.app.nb.select(self.app.inherit_tab.frame)
