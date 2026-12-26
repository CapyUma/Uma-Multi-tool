"""CM Build Analyzer tab: the decks, parent sparks and races of one character in a Champions Meeting, and the CM Skill Analyzer's
"One character" mode, which uses the same data (calculation: cm_builds.py)."""
import math, queue, threading
import tkinter as tk
from tkinter import ttk, messagebox

import cm_builds as cb
import uma_multitool as vc
import inherit
from inherit_tab import ONLY, SearchBox, SparkFinder, table
from sim_tabs import GREY, RUN_FG, HkButton, StyleBox, confirm_reload, data_state, item_key

MIN_PLAYERS = vc.HAKU_MIN_PLAYERS                 # sorted by win rate: decks of fewer players come last (a few lucky teams would lead)
SHOWN = 150                                       # decks listed at most
DECKS = (('usage', 'Usage', 70, 'e'), ('own', 'Win rate', 95, 'e'), ('adj', 'Adjusted win rate', 110, 'e'), ('team', 'Team win rate', 100, 'e'),
         ('players', 'Players', 60, 'e'), ('teams', 'Teams', 55, 'e'))


def pct(x): return f'{100 * x:.1f}%'


def versus(x, mean):
    """25.0% (+0.6): a win rate and its difference from the average, in percentage points"""
    d = round(100 * (x - mean), 1); return f"{pct(x)} ({f'{d:+.1f}' if d else '0.0'})"


def enough(rate, mean):
    """a win rate, empty if fewer than MIN_PLAYERS players are behind it"""
    return versus(rate[0], mean) if rate[1] >= MIN_PLAYERS else ''


def with_players(rate, mean):
    """a win rate, followed by its number of players if fewer than MIN_PLAYERS; empty without any"""
    return versus(rate[0], mean) + (f", {rate[1]} player{'s' * (rate[1] != 1)}" if rate[1] < MIN_PLAYERS else '') if rate[1] else ''


def by_rate(rows, how, rate):
    """rows by win rate with it (how = 'with', highest first) or without it ('without', lowest first); any other how: as they are. rate(row) = (win rate,
    players) of the one asked for. Rates from fewer than MIN_PLAYERS players come after the others, and rows without any last: a few lucky teams would lead"""
    if how not in ('with', 'without'): return list(rows)
    def key(r):
        x, n = rate(r); return (2, 0) if x is None else (n < MIN_PLAYERS, x if how == 'without' else -x)
    return sorted(rows, key=key)


def toggle_of(r):
    """which colour toggle a spark belongs to: race sparks have their own, apart from the white ones"""
    return 'race' if inherit.factor_kind(r['key'] * 100 + 1) == 'race' else r['band']


class BuildData:
    """choosing and reading the CM Build Analyzer data of a CM, style and character. A user of it has frame, style, name (the character), debuff, btn, hk_btn, state, info and fill()"""
    TITLE = 'CM Build Analyzer'

    def setup(self, app):
        self.app = app; self.running = False; self.q = queue.Queue(); self.D = None; self.shown = None; self.after_id = None; self.uma = None
        self.names = cb.characters(); self.name = tk.StringVar(); self.debuff = tk.BooleanVar(value=False)

    def choices(self, parent):
        """character, debuffer builds and the two buttons"""
        ttk.Label(parent, text='Character').pack(side='left', padx=(0, 3))
        SearchBox(parent, self.name, self.names, self.changed, width=44).entry.pack(side='left')
        ttk.Checkbutton(parent, text='Debuffer builds', variable=self.debuff, command=self.changed).pack(side='left', padx=(8, 0))
        self.btn = ttk.Button(parent, text='Run', command=self.run); self.btn.pack(side='left', padx=(12, 4))
        self.hk_btn = HkButton(parent, 'Import Hakuraku', lambda: self.run(refresh=True), lambda: getattr(self, 'tree', None), 'Up to about a minute, only the first time.'); self.hk_btn.pack(side='left')

    def follow_choices(self):
        self.app.cm.trace_add('write', lambda *_: self.changed()); self.frame.bind('<Map>', lambda e: self.changed())
        self.refresh()

    # ---- what is chosen
    def key(self):
        """(CM, style, outfit, debuffer builds) or None"""
        try: cm = int(self.app.cm.get())
        except ValueError: return None
        card = self.names.get(self.name.get())
        return (cm, self.style.get() or 'Senkou', card, self.debuff.get()) if card else None

    def refresh(self):
        """another uma selected in the list: its character (another one can be searched, until the next selection)"""
        it = self.app.selected_item() if hasattr(self.app, 'tree') else None
        if it and item_key(it) != self.uma:
            self.uma = item_key(it)
            n = next((n for n, i in self.names.items() if i == it[1].get('card')), None)
            if n and n != self.name.get(): self.name.set(n); self.changed()

    def changed(self):
        """another CM, style or character: show its saved copy (never downloads by itself)"""
        self.update_button()
        if self.after_id: self.app.after_cancel(self.after_id)
        self.after_id = self.app.after(250, self.show_saved)

    def show_saved(self):
        self.after_id = None; k = self.key()
        if self.running or not self.frame.winfo_ismapped(): return
        D = cb.saved(*k) if k else None
        if D and k == self.shown and D['fetched'] == self.D['fetched']: return              # (another tab may have read it again)
        if D: self.set_data(k, D); return
        self.D = self.shown = None; self.fill(); self.update_button()
        self.info.set('No saved data for this CM, style and character: press Run to read it from hakuraku.moe UmaLogs (up to about a minute, only the first time).'
                      if k else 'Choose a CM, a style and a character (type part of the name), then press Run.')

    def update_button(self):
        k = self.key(); old = bool(k) and cb.stale(*k)
        self.hk_btn.look(self.what(k) if k else '', bool(k) and cb.saved_at(*k) is None, old)
        self.state.configure(**data_state(self.what(k), cb.saved_at(*k), old) if k else dict(text='\u25CB Hakuraku data: choose a CM and a character', fg=GREY))

    @staticmethod
    def what(k):
        """CM24 Pace, Narita Brian: what a key stands for"""
        cm, style, card, debuff = k; return f"CM{cm} {dict(vc.STRATEGIES).get(style, style)}{' debuffer' if debuff else ''}, {vc.uma_name(card)}"

    # ---- reading
    def run(self, refresh=False):
        if self.running: return
        k = self.key()
        if not k: messagebox.showinfo(self.TITLE, 'Enter a CM number and choose a character from the list (type part of the name).'); return
        old = cb.saved(*k)
        if refresh and old and not confirm_reload(self.what(k), old['fetched'], self.app): refresh = False
        new = refresh or not old
        self.running = True; self.btn.configure(state='disabled'); self.hk_btn.enable(False); self.info.set('Reading...')
        def work():
            try: self.q.put(('done', cb.data(*k, log=lambda m: self.q.put(('log', m)), refresh=refresh)))
            except LookupError as e: self.q.put(('none', str(e)))
            except Exception as e: self.q.put(('error', str(e)))
        threading.Thread(target=work, daemon=True).start(); self.app.after(150, lambda: self.poll(k, new))

    def poll(self, k, new):
        try:
            while True:
                what, v = self.q.get_nowait()
                if what == 'log': self.info.set(v + '...'); continue
                self.running = False; self.btn.configure(state='normal'); self.hk_btn.enable(True); self.update_button()
                if what == 'done':
                    if k == self.key(): self.set_data(k, v)
                    else: self.shown = None; self.show_saved()                   # another choice was made meanwhile
                    if new and cb.small_sample(v): messagebox.showwarning(self.TITLE, cb.small_sample(v))
                    if new: self.app.builds_downloaded()                         # the planner may use these win rates
                    return
                if self.shown != self.key(): self.D = self.shown = None; self.fill()
                self.info.set(v if what == 'none' else 'Could not read hakuraku.moe UmaLogs.')
                (messagebox.showinfo if what == 'none' else messagebox.showerror)(self.TITLE, v if what == 'none' else f'Could not read hakuraku.moe UmaLogs:\n{v}')
                return
        except queue.Empty: pass
        self.app.after(200, lambda: self.poll(k, new))

    def set_data(self, k, D):
        self.D = D; self.shown = k; self.fill()


class BuildAnalyzerTab(BuildData):
    HELP = ('Win rates: 28.3% (+3.9) = 3.9% above the average (24.4%): the one at the top for decks, that of the decks counted (all, or only the selected one) for cards and sparks. Usage: each player counts once, shared over the teams they tried. Win rate = team win rate x the uma\'s share of its team\'s wins (its own wins). '
            'Weighted: usage counts in proportion to that win rate. Adjusted win rate (optional): win rate / 1.5 with one debuffer or sacrificial runaway in the team, / 3 with two, '
            'unchanged with three; x 8/9 with one inactive teammate (wins under 0.2%), x 7/9 with two; weighting then uses it. Minimum usage applies to decks and cards; versions within a 5-card group: minimum / square root of its number of versions. '
            'Sparks are those of both parents and all grandparents; a grey row has a win rate from fewer than 5 players (their number follows it). To see only one deck\'s cards, sparks and races: click it and tick Show only ... for selected deck. Click it again to unselect it. Simulated races: win rates show correlation, not cause.')

    def __init__(self, app, nb):
        self.setup(app); self.rows = {}; self.min_shown = None; self.sparks = []; self.cards = []; self.own = None; self.base = self.spark_base = None
        f = self.frame = ttk.Frame(nb, padding=6); nb.add(f, text='CM Build Analyzer')
        top = ttk.Frame(f); top.pack(fill='x')
        ttk.Label(top, text='CM').pack(side='left')
        ttk.Spinbox(top, from_=1, to=max(app.cms), textvariable=app.cm, width=4, command=app.on_cm).pack(side='left', padx=(3, 12))      # the Race row's CM
        self.style = StyleBox(top, 'Style:', on_change=lambda: app.sync_style(self.style)); self.style.frame.pack(side='left', padx=(0, 12))
        self.choices(top)
        self.avg = tk.StringVar(); ttk.Label(top, textvariable=self.avg, font=('Segoe UI', 10, 'bold')).pack(side='left', padx=(14, 0))      # of this CM, style and character
        opt = ttk.Frame(f); opt.pack(fill='x', pady=(4, 0))
        self.weighted = tk.BooleanVar(value=True); self.five = tk.BooleanVar(value=True)
        ttk.Checkbutton(opt, text='Weight usage by win rate', variable=self.weighted, command=self.fill).pack(side='left')
        self.adjusted = tk.BooleanVar(value=False)
        ttk.Checkbutton(opt, text='Adjusted win rate (debuffer penalty)', variable=self.adjusted, command=self.fill).pack(side='left', padx=(16, 0))
        ttk.Checkbutton(opt, text='Group decks by 5 shared cards', variable=self.five, command=self.fill).pack(side='left', padx=16)
        ttk.Label(opt, text='Minimum usage %').pack(side='left', padx=(8, 3)); self.min_use = tk.StringVar(value='0.5')
        sp = ttk.Spinbox(opt, from_=0, to=100, increment=0.1, textvariable=self.min_use, width=5, command=self.fill); sp.pack(side='left')
        for ev in ('<Return>', '<FocusOut>'): sp.bind(ev, lambda e: self.minimum() != self.min_shown and self.fill())
        self.state = tk.Label(f, anchor='w'); self.state.pack(anchor='w', pady=(4, 0))          # is there data for what is chosen?
        self.info = tk.StringVar(); ttk.Label(f, textvariable=self.info, foreground=RUN_FG, wraplength=1200, justify='left').pack(anchor='w')
        ttk.Label(f, text=self.HELP, foreground='#777', wraplength=1200, justify='left').pack(anchor='w')

        bar = ttk.Frame(f); bar.pack(fill='x', pady=(6, 2)); ttk.Label(bar, text='Show', font=('Segoe UI', 9, 'bold')).pack(side='left', padx=(0, 6))
        self.view = tk.StringVar(value='decks')              # one table at a time: together they are too small
        for v, t in (('decks', 'Decks'), ('cards', 'Support cards'), ('sparks', 'Sparks')): ttk.Radiobutton(bar, text=t, value=v, variable=self.view, command=self.show_view).pack(side='left', padx=(0, 8))
        ttk.Label(bar, text='Sort by', font=('Segoe UI', 9, 'bold')).pack(side='left', padx=(14, 6))
        self.sort = tk.StringVar(value='most'); self.sorts = dict.fromkeys(('decks', 'cards', 'sparks'), 'most')       # each table has its own order
        self.sort_btns = [ttk.Radiobutton(bar, text=t, value=v, variable=self.sort, command=self.resort) for v, t in
                          (('most', 'usage'), ('with', 'win rate with it'), ('without', 'win rate without it (lowest first)'))]
        for b in self.sort_btns: b.pack(side='left', padx=(0, 8))
        self.only = tk.BooleanVar(value=False)               # cards, sparks and races of the selected deck only
        self.only_btn = ttk.Checkbutton(bar, variable=self.only, command=self.details, state='disabled'); self.only_btn.pack(side='left', padx=(12, 0))
        self.sel_txt = tk.StringVar(); ttk.Label(f, textvariable=self.sel_txt, justify='left', wraplength=1200).pack(anchor='w')
        lf = ttk.Frame(f); rf = ttk.Frame(f); tf = ttk.Frame(f); self.views = dict(decks=tf, cards=lf, sparks=rf)
        r = ttk.Frame(lf); r.pack(fill='x'); ttk.Label(r, text='Card types', font=('Segoe UI', 9, 'bold')).pack(side='left', padx=(0, 6)); self.types = {}
        for c, t in (('Spd', 'Speed'), ('Sta', 'Stamina'), ('Pow', 'Power'), ('Gut', 'Guts'), ('Wit', 'Wit'), ('Group', 'Group'), ('Pal', 'Pal')):
            v = self.types[c] = tk.BooleanVar(value=True); ttk.Checkbutton(r, text=t, variable=v, command=self.fill_cards).pack(side='left', padx=2)
        fr, self.ctree = table(lf, (('usage', 'Usage', 65, 'e'), ('players', 'Players', 55, 'e'), ('teams', 'Teams', 50, 'e'), ('mlb', 'Max LB', 55, 'e'), ('own', 'Win rate', 92, 'e'),
                                     ('without', 'Win if not used', 98, 'e'), ('card', 'Card', 260, 'w')), 7); fr.pack(fill='both', expand=True)
        r = ttk.Frame(rf); r.pack(fill='x'); ttk.Label(r, text='Sparks per setup', font=('Segoe UI', 9, 'bold')).pack(side='left', padx=(0, 6))
        self.bands = {}
        for b, t in (('blue', 'Blue'), ('pink', 'Pink'), ('green', 'Green'), ('white', 'White'), ('race', 'Race')):
            v = self.bands[b] = tk.BooleanVar(value=b in ('green', 'white')); ttk.Checkbutton(r, text=t, variable=v, command=self.fill_sparks).pack(side='left', padx=2)
        self.by_colour = tk.BooleanVar(value=False); ttk.Checkbutton(r, text='Group by color', variable=self.by_colour, command=self.fill_sparks).pack(side='left', padx=(10, 0))
        self.finder = SparkFinder(rf, self.fill_sparks, per_row=2, below=1100)
        fr, self.stree = table(rf, (('stars', 'Avg stars', 62, 'e'), ('number', 'Avg number', 75, 'e'), ('share', 'Setups with it', 85, 'e'), ('win', 'Win with', 160, 'e'),
                                     ('without', 'Win without', 160, 'e'), ('spark', 'Spark', 200, 'w')), 4)          # at least 4 rows, more if there is room
        fr.pack(fill='both', expand=True); self.stree.tag_configure('few', foreground='#999')       # (a table can only colour whole rows)

        t = self.tree = ttk.Treeview(tf, columns=[c for c, *_ in DECKS] , height=8, selectmode='browse')
        t.heading('#0', text='Deck', anchor='w'); t.column('#0', width=760, minwidth=300, stretch=True)
        for c, text, w, a in DECKS: t.heading(c, text=text); t.column(c, width=w, anchor=a, stretch=False)
        sb = tk.Scrollbar(tf, orient='vertical', command=t.yview, width=16); t.configure(yscrollcommand=sb.set)
        t.grid(row=0, column=0, sticky='nsew'); sb.grid(row=0, column=1, sticky='ns'); tf.rowconfigure(0, weight=1); tf.columnconfigure(0, weight=1)
        t.bind('<<TreeviewSelect>>', lambda e: self.details()); t.bind('<Button-1>', self.click)
        self.show_view(); self.follow_choices()

    # ---- showing
    def minimum(self):
        """minimum usage, 0-1"""
        try: return min(1, max(0, float(self.min_use.get().replace(',', '.').strip('% ')) / 100))
        except ValueError: return .005

    def fill(self):
        self.min_shown = mn = self.minimum(); shown = [x for x in DECKS if x[0] != 'adj' or self.adjusted.get()]; self.tree.configure(displaycolumns=[x[0] for x in shown])
        if self.tree.winfo_width() > 1: self.tree.column('#0', width=max(300, self.tree.winfo_width() - sum(x[2] for x in shown) - 4))       # the rest for the cards
        t = self.tree; t.delete(*t.get_children()); self.rows = {}; self.es = []
        if not self.D: self.avg.set(''); self.details(); return
        D = self.D; self.es = es = cb.entries(D, self.weighted.get(), self.adjusted.get()); groups = cb.bases(es) if self.five.get() else cb.decks(es)
        votes = sum(e['vote'] for e in es); mean = self.mean = {k: sum(e['vote'] * e[k] for e in es) / votes for k in ('own', 'adj', 'team')}
        self.avg.set(f"Average win rate {pct(mean['own'])} (team {pct(mean['team'])})")
        how = self.sorts['decks']; order = lambda rs: by_rate(rs, how, lambda r: (r['own'], r['players']))      # (they come sorted by usage)
        found = len(groups); groups = order([r for r in groups if r['usage'] >= mn])
        t.heading('usage', text='Usage (w.)' if self.weighted.get() else 'Usage')
        rank = {r['card']: i for i, r in enumerate(cb.cards(es))}
        names = lambda cs: '  |  '.join(cb.card_name(c) for c in sorted(cs, key=lambda c: rank.get(c, 999)))
        def add(parent, r, text):
            i = t.insert(parent, 'end', text=text, values=[pct(r[c]) if c == 'usage' else versus(r[c], mean[c]) if c in mean else f'{r[c]:,}' for c, *_ in DECKS]); self.rows[i] = r; return i
        for r in groups[:SHOWN]:
            ds = r.get('decks') or []
            show = [d for d in ds if d['usage'] >= mn / math.sqrt(len(ds))] if len(ds) > 1 else []
            i = add('', r, names(r['deck']) + (f'  |  + 1 of {len(ds)}' + (f' ({len(show)} shown)' if len(show) < len(ds) else '') if len(ds) > 1 else ''))
            if show:
                for d in order(show): add(i, d, '+ ' + names(set(d['deck']) - set(r['deck'])))
        style = next((n for c, n in vc.STRATEGIES if c == D['style']), D['style'])
        part = '' if D['read'] >= D['total'] else f" of {D['total']:,} (evenly spread from the best to the worst, to keep the download small)"
        self.info.set(f"UmaLogs {D['label']}, {style}{' debuffers' if D['debuff'] else ''}: "
                      f"{D['read']:,} teams{part}, {len({e['player'] for e in es}):,} players, {found:,} {'deck groups' if self.five.get() else 'decks'}, {len(groups):,} with at least {100 * mn:g}% usage"
                      + (f' (first {SHOWN} shown)' if len(groups) > SHOWN else '') + '.'
                      + (f' Decks of fewer than {MIN_PLAYERS} players are listed last.' if how == 'with' else '') + (' SMALL SAMPLE (fewer than 100 teams or umas): the win rates and usage are a rough guide.' if cb.small_sample(D) else '')
                      + (' This copy is from an older version: its adjusted win rates leave out hidden debuffers, sacrificial runaways and inactive teammates. Import Hakuraku adds them.' if self.adjusted.get() and not D.get('roles') else ''))
        self.details()

    def resort(self):
        """another order for the table that is shown"""
        v = self.view.get(); self.sorts[v] = self.sort.get(); dict(decks=self.fill, cards=self.fill_cards, sparks=self.fill_sparks)[v]()

    def show_view(self):
        """decks, support cards or sparks; a selected deck stays selected"""
        self.sort.set(self.sorts[self.view.get()]); self.sort_btns[0].configure(text='average stars' if self.view.get() == 'sparks' else 'usage')
        self.sort_btns[1].configure(text='win rate' if self.view.get() == 'decks' else 'win rate with it'); b = self.sort_btns[2]
        if self.view.get() == 'decks': b.pack_forget()       # decks vary too much for a win rate without one to mean anything
        else: b.pack(side='left', padx=(0, 8), after=self.sort_btns[1])
        for v in self.views.values(): v.pack_forget()
        self.views[self.view.get()].pack(fill='both', expand=True, pady=(4, 0))
        self.only_btn.configure(text=f"Show only {'support cards' if self.view.get() == 'cards' else 'sparks'} for selected deck")

    def click(self, ev):
        """a second click on the selected deck: back to all decks"""
        i = self.tree.identify_row(ev.y)
        if i and i in self.tree.selection() and 'indicator' not in self.tree.identify_element(ev.x, ev.y): self.tree.selection_remove(i); return 'break'

    def details(self):
        self.own = None; self.only_btn.configure(state='normal' if self.tree.selection() else 'disabled')
        if not self.D: self.sel_txt.set(''); self.sparks = []; self.cards = []; self.fill_cards(); self.fill_sparks(); return
        sel = self.tree.selection(); row = self.rows.get(sel[0]) if sel else None; only = bool(row) and self.only.get(); es = row['entries'] if only else self.es
        # cards and sparks are compared with the average of these same teams: against all decks', a good deck would have every spark above average, with and without it
        self.base = cb.win_rate(es)[0]; self.spark_base = cb.win_rate([e for e in es if e['build']['parents'] == 6])[0]
        self.cards = cb.cards(es); self.fill_cards()
        self.sparks, tot = cb.sparks(es); self.own = es; self.fill_sparks()
        deck = row['deck'] if row else ()
        text = ('Selected deck: ' + '  |  '.join(cb.card_name(c) for c in deck) + '  |  + any sixth card' * (len(deck) == 5) + '\n' if deck else '') + (f'Selected deck only: win rate {pct(self.base)}, which its support cards and sparks are compared with. Sparks' if only else 'All decks: sparks') + ' per setup: ' + ', '.join(f'{b} {s:.1f} stars ({n:.1f})' for b, (s, n) in tot.items())
        rc = cb.races(es, self.D['card'])
        if rc:
            text += f"\nRaces won: {rc['won']:.1f} on average, {rc['fans']:,.0f} fans."
            if rc['extra']:
                text += (f" The career requires {rc['required']} (goals and finals), so optional races were won by at least: "
                         + ', '.join(f'{n}+ races {100 * x:.0f}%' for n, x in rc['extra'].items()) + '. (Which races isn\'t published.)')
        self.sel_txt.set(text)

    def fill_cards(self):
        """the support cards of the ticked types"""
        self.ctree.delete(*self.ctree.get_children()); how = self.sorts['cards']
        for r in by_rate(self.cards, how, lambda r: (r['own'], r['players']) if how == 'with' else r['without']):       # (they come sorted by usage)
            t = self.types.get(cb.card_type(r['card']))
            if r['usage'] >= self.min_shown and (not t or t.get()):
                self.ctree.insert('', 'end', values=(pct(r['usage']), f"{r['players']:,}", f"{r['teams']:,}", f"{100 * r['mlb']:.0f}%", versus(r['own'], self.base), enough(r['without'], self.base), cb.card_name(r['card'], full=True)))

    def fill_sparks(self):
        """the ticked colours, or whatever matches the search (in every colour); win rates with and without a spark for green and white ones"""
        self.stree.delete(*self.stree.get_children())
        F = self.finder; F.names = sorted({r['name'] for r in self.sparks}); asked = F.queries(); names = {n for n, *_ in asked}; note = ''
        rows = [r for r in self.sparks if r['name'] not in names and (all(w in r['name'].lower() for w in F.text.lower().split()) if F.text else not asked and self.bands[toggle_of(r)].get())]
        if asked and self.sparks:
            if F.wants_parents() and not cb.has_own(self.own):
                note = '; parent only: this saved copy lacks it, press Import Hakuraku'; asked = [q for q in asked if q[1] == inherit.POSITIONS]
            asked = list(dict.fromkeys((n, 'own' if m == inherit.PARENTS else 'sparks', least) for n, m, least in asked)); got, share, win = cb.spark_query(self.own, asked)
            rows += [dict(r, name=r['name'] + f" {r['least']}★+" * (r['least'] > 1) + ONLY * (r['part'] == 'own')) for r in got]
            if len(asked) > 1: note = f"; {100 * share:.1f}% of setups have all of them" + (f', win rate {with_players(win, self.spark_base)}' if win[1] else '') + note
        bands = list(self.bands); rows.sort(key=lambda r: bands.index(toggle_of(r))); F.note.set(f'{len(rows)} found{note}' if F.active() and self.sparks else '')
        how = self.sorts['sparks']; is_rated = lambda r: r['band'] in ('green', 'white')
        if not self.by_colour.get() or how != 'most': rows.sort(key=lambda r: -r['stars'])         # (they come grouped by colour)
        rows = by_rate(rows, how, lambda r: r['win' if how == 'with' else 'without'] if is_rated(r) else (None, 0))
        if self.by_colour.get(): rows.sort(key=lambda r: bands.index(toggle_of(r)))
        for r in rows:
            rated = is_rated(r); win = (with_players(r['win'], self.spark_base), with_players(r['without'], self.spark_base)) if rated else ('', '')
            few = rated and any(0 < r[k][1] < MIN_PLAYERS for k in ('win', 'without'))
            self.stree.insert('', 'end', values=(f"{r['stars']:.2f}", f"{r['number']:.2f}", f"{100 * r['share']:.0f}%", *win, r['name']), tags=('few' if few else r['band'],))


class CharacterSkills(BuildData):
    """CM Skill Analyzer, one character: its skills' usage and win rates from the CM Build Analyzer's data (which has no activations)"""
    TITLE = 'CM Skill Analyzer'
    COLS = (('name', 'Skill', 250, 'w'), ('kind', 'Version', 105, 'w'), ('group_usage', 'Group usage', 110, 'e'), ('usage', 'Usage', 75, 'e'), ('own', 'Win with it', 105, 'e'),
            ('any', 'Win with any version', 130, 'e'), ('none', 'Win if not bought', 115, 'e'), ('players', 'Players', 65, 'e'), ('teams', 'Teams', 65, 'e'))
    HELP = ('hakuraku.moe has no activation rates for a single character, so these are win rates of owning a skill, from the same teams as in the CM Build Analyzer (shared copy; each player counts once). '
            '28.3% (+3.9) = 3.9% above the average at the top. Win with it: umas with exactly this version. Win with any version / if not bought: umas with / without any version of the '
            'skill (white, ○, ◎, gold, evolved); one of these two is above the average and the other below. An inherited unique skill is separate from the uma\'s own. '
            f'Win rates from fewer than {MIN_PLAYERS} players are left empty. They show correlation, not cause: a skill can look good because of the card or parent it comes from.')

    def __init__(self, app, parent, style):
        self.setup(app); self.style = style; self.rows = []; self.custom = None
        f = self.frame = ttk.Frame(parent)
        top = ttk.Frame(f); top.pack(fill='x'); self.choices(top)
        self.avg = tk.StringVar(); ttk.Label(top, textvariable=self.avg, font=('Segoe UI', 10, 'bold')).pack(side='left', padx=(14, 0))
        opt = ttk.Frame(f); opt.pack(fill='x', pady=(4, 0))
        self.weighted = tk.BooleanVar(value=True); ttk.Checkbutton(opt, text='Weight usage by win rate', variable=self.weighted, command=self.fill).pack(side='left')
        ttk.Label(opt, text='Sort by').pack(side='left', padx=(16, 3)); self.sort = tk.StringVar(value='own')
        for v, t in (('own', 'win rate'), ('group_usage', 'group usage rate'), ('usage', 'usage rate')):
            ttk.Radiobutton(opt, text=t, value=v, variable=self.sort, command=self.sort_menu).pack(side='left', padx=3)
        ttk.Label(opt, text='Minimum usage %').pack(side='left', padx=(16, 3)); self.min_use = tk.StringVar(value='5')
        sp = ttk.Spinbox(opt, from_=0, to=100, increment=1, textvariable=self.min_use, width=5, command=self.show_rows); sp.pack(side='left')
        for ev in ('<Return>', '<FocusOut>'): sp.bind(ev, lambda e: self.show_rows())
        self.state = tk.Label(f, anchor='w'); self.state.pack(anchor='w', pady=(4, 0))          # is there data for what is chosen?
        self.info = tk.StringVar(); ttk.Label(f, textvariable=self.info, foreground=RUN_FG, wraplength=1200, justify='left').pack(anchor='w')
        ttk.Label(f, text=self.HELP, foreground='#777', wraplength=1200, justify='left').pack(anchor='w')
        tf = ttk.Frame(f); tf.pack(fill='both', expand=True, pady=(4, 0))
        t = self.tree = ttk.Treeview(tf, columns=[c for c, *_ in self.COLS], show='headings', height=12)
        for c, text, w, a in self.COLS: t.heading(c, text=text, command=lambda c=c: self.sort_by(c)); t.column(c, width=w, anchor=a, stretch=c == 'name')
        sb = tk.Scrollbar(tf, orient='vertical', command=t.yview, width=16); t.configure(yscrollcommand=sb.set)
        t.grid(row=0, column=0, sticky='nsew'); sb.grid(row=0, column=1, sticky='ns'); tf.rowconfigure(0, weight=1); tf.columnconfigure(0, weight=1)
        t.tag_configure('gold', foreground='#9C6500'); t.tag_configure('evo', foreground='#7030A0')
        self.follow_choices()

    def sort_by(self, c):
        self.custom = (c, not (self.custom and self.custom[0] == c and self.custom[1])); self.show_rows()

    def sort_menu(self):
        self.custom = None; self.show_rows()

    def fill(self):
        """calculate the rows again (other data or weighting)"""
        self.rows = []; self.avg.set(''); D = self.D
        if D and cb.has_skills(D):
            self.es = [e for e in cb.entries(D, self.weighted.get()) if e['build'].get('skills')]; self.rows = cb.skills(self.es); self.mean = cb.win_rate(self.es)[0]
            self.avg.set(f'Average win rate {pct(self.mean)}')
        self.show_rows()

    def show_rows(self):
        t = self.tree; t.delete(*t.get_children()); D = self.D
        if not D: return                                     # (show_saved says what to do)
        if not self.rows: self.info.set("This saved copy is from before the umas' skills were kept: press Import Hakuraku."); return
        try: mn = min(1, max(0, float(self.min_use.get().replace(',', '.').strip('% ')) / 100))
        except ValueError: mn = .05
        c, desc = self.custom or (self.sort.get(), True); rows = [r for r in self.rows if r['usage'] >= mn]
        def value(r):
            """what a column shows, None = empty"""
            if c in ('any', 'none'): return r[c][0] if r[c][1] >= MIN_PLAYERS else None
            return None if c == 'own' and r['players'] < MIN_PLAYERS else r[c]
        full = [r for r in rows if value(r) is not None]; full.sort(key=lambda r: r['name']); full.sort(key=value, reverse=desc if c not in ('name', 'kind') else not desc)
        t.heading('usage', text='Usage (w.)' if self.weighted.get() else 'Usage'); t.heading('group_usage', text='Group usage (w.)' if self.weighted.get() else 'Group usage')
        for r in full + [r for r in rows if value(r) is None]:
            tag = 'gold' if r['kind'] in ('gold', 'unique') else 'evo' if r['kind'] == 'evolved' else ''
            t.insert('', 'end', values=(r['name'], r['kind'], pct(r['group_usage']), pct(r['usage']), enough((r['own'], r['players']), self.mean), enough(r['any'], self.mean),
                                        enough(r['none'], self.mean), f"{r['players']:,}", f"{r['teams']:,}"), tags=(tag,) if tag else ())
        style = next((n for x, n in vc.STRATEGIES if x == D['style']), D['style'])
        self.info.set(f"UmaLogs {D['label']}, {style}{' debuffer' if D['debuff'] else ''} {vc.uma_name(D['card'])}: "
                      f"{D['read']:,} of {D['total']:,} teams, {len({e['player'] for e in self.es}):,} players, {len(rows)} skill versions with usage of at least {100 * mn:g}% (of {len(self.rows)})."
                      + (' SMALL SAMPLE (fewer than 100 teams or umas): a rough guide.' if cb.small_sample(D) else ''))
