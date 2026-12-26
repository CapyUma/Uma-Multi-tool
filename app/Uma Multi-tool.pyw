"""Uma Multi-tool - window. Double-click "Start Uma Multi-tool.pyw" next to the app folder (or this file).

Lists your umas (careers in progress first, then veterans, newest first). Select one, press "Copy JSON" and paste it
into the umalator's horse import. Careers in progress refresh by themselves every few seconds.
Sources are only read (veterans.json and the UmaLadder Companion folder).
"""
import os, sys, json, time, copy, datetime, threading, queue
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

APP = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, APP)
try:
    import uma_multitool as vc, autobuild, cm_builds as cb
except Exception:
    import traceback
    _r = tk.Tk(); _r.withdraw(); messagebox.showerror('Could not start', traceback.format_exc()[-1500:]); raise

STYLE = {1: 'Front', 2: 'Pace', 3: 'Late', 4: 'End'}
COLS = (('status', 'Status', 125), ('uma', 'Uma', 215), ('label', 'Label', 120), ('rank', 'Rank', 50), ('score', 'Score', 60), ('spd', 'Spd', 48), ('sta', 'Sta', 48),
        ('pow', 'Pow', 48), ('gut', 'Gut', 48), ('wit', 'Wit', 48), ('sp', 'Skill SP', 62), ('style', 'Style', 70), ('apt', 'Dist / Surf / Style', 115),
        ('skills', 'Skills', 50), ('date', 'Date', 125))


class App(tk.Tk):
    COLS = COLS                                     # list columns (used by the Compare / Stamina tabs)
    def __init__(self):
        super().__init__()
        self.title('Uma Multi-tool'); self.geometry('1250x900'); self.minsize(950, 620)
        try: self.iconbitmap(default=os.path.join(APP, 'data', 'icon.ico'))      # for every window of the app
        except tk.TclError: pass
        for c in ('Tk', 'Toplevel'): self.bind_class(c, '<Map>', self.sharp_icon, '+')
        self.charts = {}; self.items = []; self.by_iid = {}; self.filter = tk.StringVar(); self.status = tk.StringVar()
        self.settings = self.load_settings()
        self.mood = tk.StringVar(value='2')
        # shown only while an uma of the list has something the app's lists don't (check_unknown)
        nf = self.new_bar = tk.Frame(self, background='#FCE4D6', padx=8, pady=4); self.new_text = tk.StringVar(); self.updating = False; self.update_q = queue.Queue()
        ttk.Style(self).configure('Stale.TButton', foreground='#C55A11', font=('Segoe UI', 9, 'bold'))
        self.new_btn = ttk.Button(nf, text=self.NEW_BTN, style='Stale.TButton', command=self.update_lists); self.new_btn.pack(side='left')
        tk.Label(nf, textvariable=self.new_text, background='#FCE4D6', foreground='#7F3300', anchor='w').pack(side='left', padx=(10, 0))
        self.left_shown = ('', 0)                       # what the last hint said the umalator doesn't have, and when
        top = self.top = ttk.Frame(self, padding=8); top.pack(fill='x')
        ttk.Label(top, text='Search').pack(side='left')
        e = ttk.Entry(top, textvariable=self.filter, width=26); e.pack(side='left', padx=4)
        self.filter.trace_add('write', lambda *_: self.fill())
        ttk.Button(top, text='Refresh list', command=self.load).pack(side='right')
        # where veterans.json is (new users may keep it somewhere else), and whether the UmaLadder Companion runs
        for k in ('veterans_path', 'replay_dir'):           # saved without the user's folder (by older versions with it)
            p = self.settings.get(k)
            if p and vc.short_path(p) != p: self.settings[k] = vc.short_path(p); self.save_settings_file()
        if self.settings.get('veterans_path'): vc.DEF_VETERANS = os.path.expanduser(self.settings['veterans_path'])
        import umalator_site; threading.Thread(target=umalator_site.clean_up, daemon=True).start()
        ttk.Button(top, text='Select veterans...', command=self.select_veterans).pack(side='right', padx=(0, 6))
        self.vet_info = tk.StringVar()
        self.vet_label = tk.Label(top, textvariable=self.vet_info, anchor='e'); self.vet_label.pack(side='right', padx=(12, 6))
        cf = ttk.Frame(top); cf.pack(side='left', padx=(16, 0))
        self.comp_dot = tk.Canvas(cf, width=12, height=12, highlightthickness=0); self.comp_dot.pack(side='left')
        self.comp_oval = self.comp_dot.create_oval(1, 1, 11, 11, fill='#BBBBBB', outline='')
        self.comp_info = tk.StringVar(value='UmaLadder Companion: checking...')
        self.comp_label = tk.Label(cf, textvariable=self.comp_info); self.comp_label.pack(side='left', padx=(4, 0))
        self.comp_q = queue.Queue(); self.after(300, self.check_companion)

        # race conditions sent to the umalator (in the link)
        rf = ttk.Frame(self, padding=(8, 0, 8, 2)); rf.pack(fill='x')
        self.tracks = vc.tracks(); self.cms = vc.cm_list()
        r = self.settings.get('race') or {}
        self.cm = tk.StringVar(value=r.get('cm', '')); self.cm_name = tk.StringVar(); self.cm_boxes = []        # the number, of a Champions Meeting or League of Heroes (kind)
        self.kind = tk.StringVar(value='LOH' if r.get('kind') == 'LOH' else 'CM'); self.last_no = dict(self.settings.get('event_no') or {}, **{self.kind.get(): self.cm.get()}); self._kind = self.kind.get()
        self.track = tk.StringVar(); self.course = tk.StringVar(); self.turn = tk.StringVar()
        self.season = tk.StringVar(value=r.get('season') or 'Spring'); self.ground = tk.StringVar(value=r.get('ground') or 'Firm')
        self.weather = tk.StringVar(value=r.get('weather') or 'Sunny'); self.time_ = tk.StringVar(value=r.get('time') or 'Midday')
        self._quiet = True
        self.set_course(r.get('courseId') or self.tracks['Tokyo'][0]['id'])
        import sim_tabs
        ttk.Label(rf, text='Race').pack(side='left', padx=(0, 6)); sim_tabs.EventBox(self, rf).pack(side='left', padx=(0, 2))
        self.cm.trace_add('write', lambda *_: self.on_cm())
        ttk.Label(rf, textvariable=self.cm_name, foreground='#1F4E79').pack(side='left')
        ttk.Label(rf, text='Racecourse').pack(side='left', padx=(3, 0))
        tb = self.track_box = ttk.Combobox(rf, textvariable=self.track, values=list(self.tracks), width=14, state='readonly'); tb.pack(side='left', padx=3)
        tb.bind('<<ComboboxSelected>>', self.on_track)
        ttk.Label(rf, text='Distance').pack(side='left', padx=(2, 0))
        self.course_box = ttk.Combobox(rf, textvariable=self.course, width=21, state='readonly'); self.course_box.pack(side='left', padx=3)
        self.course_box['values'] = [c['label'] for c in self.tracks[self.track.get()]]
        self.turn_label = ttk.Label(rf, textvariable=self.turn, font=('Segoe UI', 9, 'bold')); self.turn_label.pack(side='left', padx=4)
        self.hide_indep = tk.BooleanVar(value=bool(self.settings.get('hide_independent')))
        ttk.Checkbutton(rf, text='Hide Independent Trainers', variable=self.hide_indep, command=self.on_hide_indep).pack(side='right')
        for t, *p in (('Set up guide', 'Set Up Instructions.pdf'), ('User guide', 'User Guide.pdf')):      # (right to left)
            ttk.Button(rf, text=t, command=lambda p=p: self.open_guide(*p)).pack(side='right', padx=(0, 6))
        rf2 = ttk.Frame(self, padding=(8, 0, 8, 6)); rf2.pack(fill='x')
        ttk.Label(rf2, text='Conditions').pack(side='left', padx=(38, 0))
        for lab, var, vals, w in (('Season', self.season, vc.SEASONS, 8), ('Ground', self.ground, vc.GROUNDS, 6),
                                  ('Weather', self.weather, vc.WEATHERS, 7), ('Time', self.time_, vc.TIMES, 8)):
            ttk.Label(rf2, text=lab).pack(side='left', padx=(5, 0))
            ttk.Combobox(rf2, textvariable=var, values=vals, width=w, state='readonly').pack(side='left', padx=3)
        for v in (self.course, self.season, self.ground, self.weather, self.time_): v.trace_add('write', lambda *_: self.race_changed())
        ttk.Label(rf2, text='Mood').pack(side='left', padx=(5, 0))           # next to Time, like the other conditions
        ttk.Combobox(rf2, textvariable=self.mood, values=('2', '1', '0', '-1', '-2'), width=3, state='readonly').pack(side='left', padx=3)
        self.mood.trace_add('write', lambda *_: self.show())
        lb = ttk.Button(rf2, text='Use umalator link from clipboard', command=self.paste_link); lb.pack(side='right')
        self.cm_btn = ttk.Button(rf2, text='Check dates', command=self.check_cms); self.cm_btn.pack(side='right', padx=(0, 6)); self.cm_by_hand = False      # always there
        # when the CM is: beside the conditions, or on a line of its own in a narrow window
        self.cm_when = tk.StringVar(); self.cm_line = ttk.Frame(self, padding=(46, 0, 8, 6)); self.cm_labels = []
        for f in (rf2, self.cm_line): self.cm_labels.append(tk.Label(f, textvariable=self.cm_when, anchor='w', fg='#1F4E79'))
        self.cm_labels[1].pack(side='left'); self.cm_rows = rf2, lb; rf2.bind('<Configure>', lambda e: self.place_cm_when())
        self.cm_asking = False; self.cm_retry = 0; self.cm_answer = queue.Queue(); self.after(1500, self.cm_tick)
        self._quiet = False; self.update_turn(); self.update_cm_name()

        # simulation settings, same as the umalator's (sent to the umalator and Kachi Dev)
        if not self.settings.get('wit_default_on'):         # once: settings saved while wit checks were off by default
            self.settings['wit_default_on'] = True
            if self.settings.get('sim'): self.settings['sim']['witChecks'] = True
            self.save_settings_file()
        so = dict(vc.DEFAULT_OPTS, **(self.settings.get('sim') or {}))
        rf3 = ttk.Frame(self, padding=(8, 0, 8, 6)); rf3.pack(fill='x')
        ttk.Label(rf3, text='Simulation').pack(side='left', padx=(38, 4))
        self.poskeep = tk.BooleanVar(value=so['posKeep']); self.spot = tk.BooleanVar(value=so['spotStruggle'])
        self.witchk = tk.BooleanVar(value=so['witChecks'])
        self.nsamples = tk.StringVar(value=str(so['nsamples'])); self.seed = tk.StringVar(value=str(so['seed']))
        for t, v in (('Simulate pos keep', self.poskeep), ('Enable Spot Struggle', self.spot), ('Wit checks for skills', self.witchk)):
            ttk.Checkbutton(rf3, text=t, variable=v, command=self.save_sim).pack(side='left', padx=6)
        ttk.Label(rf3, text='Races').pack(side='left', padx=(14, 2))
        ttk.Spinbox(rf3, textvariable=self.nsamples, values=(100, 200, 500, 1000, 2000, 5000), width=6).pack(side='left')
        ttk.Label(rf3, text='Seed').pack(side='left', padx=(12, 2))
        ttk.Entry(rf3, textvariable=self.seed, width=12).pack(side='left')
        ttk.Button(rf3, text='\U0001F3B2 Randomize seed', command=lambda: self.seed.set(str(vc.random_seed()))).pack(side='left', padx=4)
        for v in (self.nsamples, self.seed): v.trace_add('write', lambda *_: self.save_sim())
        # stops every umalator simulation running now (L/SP, skill values, auto build, Compare, Stamina, Marginal Gains)
        ttk.Style(self).configure('Cancel.TButton', foreground='#C00000', font=('Segoe UI', 9, 'bold'))
        self.cancel_btn = ttk.Button(rf3, text='\u23F9 Cancel running simulations', command=self.cancel_sims, state='disabled')
        self.cancel_btn.pack(side='right')
        self.tip_due = self.tip_win = None; self.small_due = ''        # hint and small sample warning to show (set by background threads), hint shown
        self.after(500, self.cancel_tick)

        btn = ttk.Frame(self, padding=(8, 4)); btn.pack(side='bottom', fill='x')
        ttk.Button(btn, text='Copy JSON', command=self.copy).pack(side='left')
        ttk.Button(btn, text='Save JSON...', command=self.save).pack(side='left', padx=6)
        self.open_btn = ttk.Button(btn, text='Open in umalator: Compare', width=30, command=self.open_link); self.open_btn.pack(side='left')
        ttk.Button(btn, text='Copy link', command=lambda: self.open_link(copy=True)).pack(side='left', padx=6)
        ttk.Button(btn, text='Edit label...', command=self.edit_label).pack(side='left')
        ttk.Button(btn, text='Create test build', command=self.make_mock).pack(side='left', padx=(6, 0))
        ttk.Button(btn, text='Delete test build', command=self.delete_mock).pack(side='left', padx=6)
        self.del_parent = ttk.Button(btn, text='Delete saved parent', command=self.delete_parent)      # only shown while one is selected
        self.status_label = ttk.Label(btn, textvariable=self.status); self.status_label.pack(side='left', padx=12)

        pw = ttk.PanedWindow(self, orient='vertical'); pw.pack(fill='both', expand=True, padx=8)
        tf = ttk.Frame(pw); pw.add(tf, weight=1)
        import samples
        self.samples = samples.SampleBar(self, tf); self.samples.frame.grid(row=0, column=0, columnspan=2, sticky='ew')      # sample builds of other players
        self.tree = ttk.Treeview(tf, columns=[c for c, _, _ in COLS], show='headings', selectmode='browse')
        for c, t, w in COLS:
            self.tree.heading(c, text=t); self.tree.column(c, width=w, anchor='center' if c in ('rank', 'label') else 'w' if c in ('uma', 'status', 'date', 'apt', 'style') else 'e')
        # scroll bars always visible (grid, so a wide table can't push them out): drag the bar to move through the list
        sb = tk.Scrollbar(tf, orient='vertical', command=self.tree.yview, width=18)
        hsb = tk.Scrollbar(tf, orient='horizontal', command=self.tree.xview, width=14)
        self.tree.configure(yscrollcommand=sb.set, xscrollcommand=hsb.set)
        self.tree.grid(row=1, column=0, sticky='nsew'); sb.grid(row=1, column=1, sticky='ns'); hsb.grid(row=2, column=0, sticky='ew')
        tf.rowconfigure(1, weight=1); tf.columnconfigure(0, weight=1)
        self.tree.tag_configure('career', background='#FFF2CC'); self.tree.tag_configure('mock', background='#E2F0D9'); self.tree.tag_configure('sample', background='#DDEBF7'); self.tree.tag_configure('parent', background='#F6E3EE')
        self.tree.bind('<<TreeviewSelect>>', lambda _: self.show())
        self.tree.bind('<Double-1>', self.on_double)
        self.tree.bind('<ButtonRelease-1>', lambda e: self.tree.identify_row(e.y) and self.samples.follow(self.selected_item()))      # only by hand: not for the uma selected at the start
        for k in ('Up', 'Down', 'Prior', 'Next'): self.tree.bind(f'<KeyRelease-{k}>', lambda e: self.samples.follow(self.selected_item()))
        ttk.Style(self).configure('TNotebook.Tab', padding=(12, 3))          # wider tab handles
        nb = ttk.Notebook(pw); pw.add(nb, weight=1); self.nb = nb
        nb.bind('<<NotebookTabChanged>>', lambda e: self.open_btn.configure(text='Open in umalator: ' + self.umalator_page()[1]))
        low = nb

        # skill planner: skills to buy (not bought yet); ticked ones are included in the JSON
        pf = ttk.Frame(low, padding=4); low.add(pf, text='Skill planner (skills to buy)'); self.planner_frame = pf
        self.plan_info = tk.StringVar(value='Select a career in progress or a test build to see the skills it can learn.')
        spf = ttk.Frame(pf); spf.pack(fill='x')
        self.sp_text = tk.StringVar()
        self.sp_label = tk.Label(spf, textvariable=self.sp_text, font=('Segoe UI', 10, 'bold'), anchor='w')
        self.sp_label.pack(side='left', fill='x', expand=True)
        self.fast = tk.BooleanVar(value=False)
        ttk.Checkbutton(spf, text='Fast Learner (-10% SP)', variable=self.fast, command=self.on_fast).pack(side='right')
        import sim_tabs
        self.pstyle = sim_tabs.StyleBox(spf, 'Style:', on_change=self.on_style); self.pstyle.frame.pack(side='right', padx=12)
        lf = ttk.Frame(pf); lf.pack(fill='x', pady=(2, 2))
        self.lsp_btn = ttk.Button(lf, text='Calculate L/SP on the umalator', command=self.calc_lsp); self.lsp_btn.pack(side='left')
        self.lsp_btn2 = ttk.Button(lf, text='Recalculate with ticked skills bought', command=lambda: self.calc_lsp(True))
        self.lsp_btn2.pack(side='left', padx=6)
        self.sort_lsp = tk.BooleanVar(value=False)
        ttk.Checkbutton(lf, text='Sort by L/SP (highest first)', variable=self.sort_lsp, command=self.show).pack(side='left', padx=10)
        self.lsp_info = tk.StringVar(); ttk.Label(lf, textvariable=self.lsp_info, foreground=self.RUN_FG).pack(side='left', padx=6)
        # hakuraku.moe UmaLogs: activation and win rates (columns), and whether L/SP uses the activation rate
        hk = ttk.Frame(pf); hk.pack(fill='x', pady=(0, 2))
        self.hk_btn = sim_tabs.HkButton(hk, self.HK_IMPORT, self.import_hk); self.hk_btn.pack(side='left')
        # coefficients: typed by hand (Manual), or from activation rates (and win rates)
        ttk.Label(hk, text='Coefficients:').pack(side='left', padx=(10, 3))
        if not self.settings.get('ratio_default_on'):       # once: Hakuraku / Umalator activation rate became the default of both menus
            self.settings.update(ratio_default_on=True, coef_mode='ratio', ab_mode='ratio'); self.save_settings_file()
        self.coef_mode = tk.StringVar(value=self.COEF_MODES.get(self.settings.get('coef_mode'), self.COEF_MODES['ratio']))
        cbx = ttk.Combobox(hk, textvariable=self.coef_mode, values=list(self.COEF_MODES.values()), state='readonly', width=58)
        cbx.pack(side='left'); cbx.bind('<<ComboboxSelected>>', lambda e: self.on_coef_mode())
        ttk.Button(hk, text='Reset coefficients', command=self.reset_coefs).pack(side='left', padx=6)
        self.avg_win = tk.StringVar(); ttk.Label(hk, textvariable=self.avg_win, font=('Segoe UI', 10, 'bold')).pack(side='left', padx=(10, 0))      # saved data only
        hk2 = ttk.Frame(pf); hk2.pack(fill='x', pady=(0, 2))           # is there data for what is selected?
        self.hk_state = tk.Label(hk2, anchor='w'); self.hk_state.pack(side='left')
        self.by_char = tk.BooleanVar(value=self.settings.get('planner_by_char', True)); self._char = (None, None)
        ttk.Checkbutton(hk2, text='Filter by character', variable=self.by_char, command=self.on_by_char).pack(side='left', padx=(18, 4))
        self.char_state = tk.Label(hk2, anchor='w'); self.char_state.pack(side='left')
        self.hk = None; self._hk_key = None                  # the local hakuraku copy for the CM and planner style (reload_hk)
        self.coef_note = tk.StringVar(value='')
        self.after(1000, self.hk_tick)
        self.coef_label = ttk.Label(pf, textvariable=self.coef_note, foreground='#555555', wraplength=1200, justify='left'); self.coef_label.pack(fill='x')
        abf = ttk.Frame(pf); abf.pack(fill='x', pady=(0, 2))
        self.ab_btn = ttk.Button(abf, text='Auto build (best vs Uma 2)', command=self.auto_build); self.ab_btn.pack(side='left')
        self.ab_mode_var = tk.StringVar(value=self.AB_MODES.get(self.settings.get('ab_mode'), self.AB_MODES['ratio']))
        ab = ttk.Combobox(abf, textvariable=self.ab_mode_var, values=list(self.AB_MODES.values()), state='readonly', width=58)
        ab.pack(side='left', padx=8)
        ab.bind('<<ComboboxSelected>>', lambda e: self.on_ab_mode())
        self.ab_info = tk.StringVar(); ttk.Label(abf, textvariable=self.ab_info, foreground=self.RUN_FG).pack(side='left', padx=6)
        ttk.Label(pf, textvariable=self.plan_info, wraplength=1100).pack(fill='x')
        ttk.Style(self).layout('Plan.Treeview.Item', [('Treeitem.padding', dict(sticky='nswe', children=[('Treeitem.image', dict(side='left', sticky=''))]))])      # (no room for the + of a tree)
        self.ptree = ttk.Treeview(pf, columns=('on', 'skill', 'hint', 'cost', 'len', 'lsp', 'coef', 'act', 'uact', 'use', 'adj', 'wg', 'wd', 'ws', 'wi', 'wn'),
                                  show='tree headings', style='Plan.Treeview', height=8, selectmode='none')
        for c, t, w, a in (('on', '', 28, 'center'), ('skill', 'Skill (click to tick)', 300, 'w'), ('hint', 'Hint', 40, 'center'),
                           ('cost', 'SP  (+ this step)', 110, 'e'), ('len', 'Mean gain (L)', 95, 'e'),
                           ('lsp', 'L / SP  (x coef, rate)', 125, 'e'), ('coef', 'Coef (click)', 135, 'center'),
                           ('act', 'Act. rate (Hakuraku)', 130, 'e'), ('uact', 'Act. rate (umalator)', 125, 'e'), ('use', 'Usage', 65, 'e'), ('adj', 'Adjusted win rate', 115, 'e'), ('wg', 'Win gold', 95, 'e'), ('wd', 'Win ◎', 95, 'e'),
                           ('ws', 'Win ○ / white', 95, 'e'), ('wi', 'Win not act.', 95, 'e'), ('wn', 'Win not bought', 100, 'e')):
            self.ptree.heading(c, text=t); self.ptree.column(c, width=w, anchor=a, stretch=(c == 'skill'))
        self.ptree.column('#0', width=28, minwidth=28, anchor='center', stretch=False); self._icons = None      # the skill's picture
        self.ptree.tag_configure('on', background='#D9EAD3'); self.ptree.tag_configure('gold', foreground='#9C6500')
        self.ptree.tag_configure('debuff', foreground='#C00000'); self.ptree.tag_configure('evo', foreground='#7030A0'); self.ptree.tag_configure('evo_no', foreground='#A08CB4')
        psb = ttk.Scrollbar(pf, orient='vertical', command=self.ptree.yview); self.ptree.configure(yscrollcommand=psb.set)
        self.ptree.bind('<Button-1>', self.toggle_plan)
        add = ttk.Frame(pf); add.pack(side='bottom', fill='x', pady=(4, 0))
        ttk.Label(add, text='Add other skill').pack(side='left')
        self.add_var = tk.StringVar()
        self.add_box = ttk.Combobox(add, textvariable=self.add_var, width=30); self.add_box.pack(side='left', padx=4, fill='x', expand=True)
        self.add_box.bind('<KeyRelease>', self.suggest); self.add_box.bind('<<ComboboxSelected>>', self.add_other)
        self.add_box.bind('<Return>', self.add_other)
        ttk.Button(add, text='Clear ticks', command=self.clear_plan).pack(side='left')
        phsb = ttk.Scrollbar(pf, orient='horizontal', command=self.ptree.xview); self.ptree.configure(xscrollcommand=phsb.set)
        phsb.pack(side='bottom', fill='x')
        self.ptree.pack(side='left', fill='both', expand=True); psb.pack(side='left', fill='y')
        import sim_tabs
        self.compare_tab = sim_tabs.CompareTab(self, nb); self.stamina_tab = sim_tabs.StaminaTab(self, nb); self.marginal_tab = sim_tabs.MarginalTab(self, nb); self.analyzer_tab = sim_tabs.SkillAnalyzerTab(self, nb)
        import inherit_tab, builds_tab, parent_tab, saved_parents
        self.parents = saved_parents.SavedParents()      # parents of other trainers, kept in the list
        self.builds_tab = builds_tab.BuildAnalyzerTab(self, nb); self.builds_tab.style.set(self.analyzer_tab.style.get())
        self.inherit_tab = inherit_tab.InheritTab(self, nb)
        self.parent_tab = parent_tab.ParentTab(self, nb); self.parent_tab.style.set(self.analyzer_tab.style.get())
        nb.insert(0, self.compare_tab.frame); nb.select(self.compare_tab.frame)      # Compare first and shown at the start, then the planner
        self.mocks = []; self.mock_n = 0          # test builds: in the app only, gone when it closes
        self.plans = self.load_plans()
        self.coefs = self.load_coefs()
        self.lsp_est = {}                         # plan key -> estimated L/SP of the build (est_state it is for)
        self.win_rates = {}                       # (CM, style, outfit) -> (when downloaded, {skill id: win rate without it / average - 1})
        self.lsp = self.load_lsp(); self.lsp_q = queue.Queue(); self.lsp_running = False
        self.load(); self.widen()
        it = next((x for x in self.items if x[1].get('test')), None)      # something to compare with from the start
        if it: self.compare_tab.uma2 = it; self.compare_tab.defaults(1); self.compare_tab.relabel()
        self.after(4000, self.live_tick)
        if os.path.exists(self.FIRST): self.samples.first_start(); self.after(700, self.welcome)

    ICONS = {}                                      # size -> icon handle

    def sharp_icon(self, ev):
        """gives a window its icon in exactly the sizes of the title bar and the taskbar (Tk only gives 16 and 32 pixels, which Windows shrinks: blurry)"""
        try:
            import ctypes
            from ctypes import wintypes as wt
            u = ctypes.WinDLL('user32'); u.LoadImageW.restype = wt.HANDLE; u.LoadImageW.argtypes = wt.HINSTANCE, wt.LPCWSTR, wt.UINT, ctypes.c_int, ctypes.c_int, wt.UINT
            u.SendMessageW.argtypes = wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM
            scale = ctypes.WinDLL('shcore').GetScaleFactorForDevice(0) / 100
            for big, size in ((0, round(16 * scale)), (1, round(24 * scale))):
                if size not in self.ICONS: self.ICONS[size] = u.LoadImageW(None, os.path.join(APP, 'data', 'icon.ico'), 1, size, size, 0x10)
                if self.ICONS[size]: u.SendMessageW(int(ev.widget.frame(), 16), 0x80, big, self.ICONS[size])
        except Exception: pass                               # (the icon Tk has set stays)

    # ---- data
    def load(self):
        keep = self.current()
        vc.labels(refresh=True)
        self.show_vet_info()
        self.items = self.with_mocks(vc.list_all(vc.DEF_VETERANS))
        self.fill(keep)

    # ---- umas and skills the app's lists don't have
    NEW_BTN = 'Update skill, uma and CM lists from GameTora'

    def check_unknown(self):
        """the bar at the top: shown while an uma of the list has something unknown, or only known from GameTora's Japanese data or without the umalator"""
        of, sk, hi, sim = vc.unknown([r for _, r, _ in self.items]); db = vc.skills_db()
        name = lambda x: vc.uma_name(x) if x in vc.OUTFITS else db[x][0]
        jp = [name(x) for x in sorted(sim) if vc.only_jp(x)]; known = [name(x) for x in sorted(sim) if not vc.only_jp(x)]
        new = [f'uma {x}' for x in sorted(of)] + [f'skill {x}' for x in sorted(sk)] + [f"skill hint {x.split('/')[0]}" for x in sorted(hi)]
        some = lambda xs: ', '.join(xs[:3]) + (f' and {len(xs) - 3} more' if len(xs) > 3 else '')
        self.new_things = (new, jp, known)
        if not self.updating:
            self.new_text.set('.   '.join(t for t in (new and f'Not recognized: {some(new)}', jp and f'Only on the Japanese server so far: {some(jp)}', known and f'Not in the umalator yet: {some(known)}') if t))
        if new or jp or known or self.updating: self.new_bar.pack(fill='x', before=self.top)
        else: self.new_bar.pack_forget()

    def update_lists(self):
        """downloads the lists in the background (data_update.py)"""
        if self.updating: return
        self.updating = True; self.new_btn.configure(state='disabled'); self.new_text.set('Downloading the lists...')
        def work():
            try:
                import data_update
                self.update_q.put(('done', data_update.update(lambda m: self.update_q.put(('log', m)))))
            except Exception as e: self.update_q.put(('done', {'GameTora': vc.no_home(str(e))}))
        threading.Thread(target=work, daemon=True).start(); self.after(200, self.update_poll)

    def update_poll(self, res=None):
        while res is None and not self.update_q.empty():
            k, v = self.update_q.get()
            if k == 'log': self.new_text.set(v)
            else: res = v
        import umalator_site
        if res is None: self.after(200, self.update_poll); return
        if umalator_site.busy():                             # not while a simulation uses the lists
            self.new_text.set('Downloaded. The new lists are used as soon as the running simulation ends.'); self.after(500, self.update_poll, res); return
        before = self.new_things; self.updating = False; self.new_btn.configure(state='normal')
        try: self.use_lists()
        except Exception as e: messagebox.showerror('Lists', f'The new lists could not be read. Start the app again.\n\n{vc.no_home(str(e))}', parent=self); return
        new, jp, known = self.new_things; bad = {n: e for n, e in res.items() if e}; t = []
        if len(bad) < len(res): t.append('Updated from ' + ', '.join(n for n in res if n not in bad) + '.')
        if bad: t.append('Not updated (the old lists stay):\n' + '\n'.join(f'    {n}: {e}' for n, e in bad.items()))
        if before[0] and not new: t.append('Everything in your list is recognized now.')
        if new: t.append('Still not recognized: ' + ', '.join(new) + '.' + ('' if bad else ' The sites don\'t have it yet. Try again in a few days.'))
        if jp: t.append('Known only from the Japanese server so far (names are fan translations): ' + ', '.join(jp) + '.')
        if jp or known: t.append('Not in the umalator yet: ' + ', '.join(jp + known) + '. Simulations leave this out until the umalator has it, so the results of these umas are a little off.')
        self.status.set('Lists updated.' if not bad else 'Some lists were not updated.' if len(bad) < len(res) else 'The lists were not updated.')
        (messagebox.showwarning if bad else messagebox.showinfo)('Skill, uma and CM lists', '\n\n'.join(t), parent=self)

    def use_lists(self):
        """the lists in data were replaced: use them without a restart"""
        vc.reload_data(); self._icons = None; autobuild._REC = None; autobuild._RULES.clear(); cb._T = None; cb._MEM.clear()
        import inherit
        for d, new in ((self.builds_tab.names, cb.characters()), (self.samples.names, cb.characters()), (self.parent_tab.names, cb.characters()),
                       (self.inherit_tab.src.charas, dict(sorted((vc.outfit_info(c * 100 + 1)[0], c) for c in inherit.tables()['charas'])))): d.clear(); d.update(new)
        r = self.race(); self.tracks = vc.tracks(); self.cms = vc.cm_list()
        self.size_boxes(); self.track_box['values'] = list(self.tracks); self.set_course(r['courseId']); self.update_cm_name()
        self.load(); self.show()

    RUN_FG = '#0050B4'           # progress text of running simulations (blue, easy to see)

    def cancel_sims(self):
        import umalator_site
        umalator_site.cancel(); self.status.set('Cancelling - the simulations stop within a few seconds...')

    def cancel_tick(self):
        import umalator_site
        busy = umalator_site.busy()
        if vc.LEFT_OUT:                                      # something the umalator doesn't have was left out of a link (vc.sim_fit)
            out = sorted(list(vc.LEFT_OUT)); vc.LEFT_OUT.clear(); t = 'The umalator doesn\'t have ' + ', '.join(out) + ' yet: left out of the simulation, so its results are a little off.'
            if self.left_shown[0] != t or time.time() - self.left_shown[1] > 60: self.left_shown = (t, time.time()); self.tip_due = '\n\n'.join(x for x in (t, self.tip_due) if x)
        if self.tip_due: self.tip(self.tip_due); self.tip_due = None
        if self.small_due: t, self.small_due = self.small_due, ''; messagebox.showwarning('Small sample', t, parent=self)
        self.cancel_btn.configure(state='normal' if busy else 'disabled', style='Cancel.TButton' if busy else 'TButton')
        if not busy and self.status.get().startswith('Cancelling'): self.status.set('Simulations cancelled.')
        self.after(500, self.cancel_tick)

    def tip(self, text, seconds=15):
        """a small hint next to the pointer: gone after a while or with a click on it"""
        if self.tip_win and self.tip_win.winfo_exists(): self.tip_win.destroy()
        w = self.tip_win = tk.Toplevel(self); w.overrideredirect(True); w.attributes('-topmost', True)
        x = tk.Label(w, text=text + '\n(click to close)', justify='left', wraplength=460, background='#FFFFE1', relief='solid', borderwidth=1, padx=8, pady=6); x.pack()
        w.update_idletasks(); w.geometry(f'+{max(0, min(self.winfo_pointerx() + 14, self.winfo_screenwidth() - w.winfo_reqwidth()))}+{max(0, min(self.winfo_pointery() + 18, self.winfo_screenheight() - w.winfo_reqheight()))}')
        x.bind('<Button-1>', lambda e: w.destroy()); w.after(1000 * seconds, w.destroy)

    @staticmethod
    def drain_text(umas):
        """about skills Kachi Dev gets wrong, '' if none of these umas (umalator JSON) has one"""
        out = {n: (u['stamina'], vc.kachi_fit(u)[0]['stamina']) for u in umas for n in vc.kachi_drains(u)}
        return '' if not out else (f"Kachi Dev drains all stamina when {' / '.join(out)} activates, which is wrong. For Kachi Dev the skill is left out and the real stamina "
                                   f"lowered by 2 % instead (entered as {', '.join(f'{b} instead of {a}' for a, b in dict.fromkeys(out.values()))}). The alpha123 umalator still simulates it.")

    def kachi_tip(self, *umas):
        t = self.drain_text(umas)
        if t: self.tip(t)

    def kachi_later(self, u):
        """kachi_tip from a background thread: shown by cancel_tick"""
        self.tip_due = self.drain_text([u]) or self.tip_due

    def show_vet_info(self):
        p = vc.DEF_VETERANS; self.vet_time = self.veterans_time(); got = vc.read_veterans(p)
        name = os.path.join(os.path.basename(os.path.dirname(p)), os.path.basename(p))
        if got is None:
            self.vet_info.set('veterans.json not found - press Select veterans...' if not os.path.exists(p) else f'{name}: not a veterans.json')
            self.vet_label.configure(fg='#C00000')
        else:
            when = f', updated {datetime.datetime.fromtimestamp(self.vet_time):%Y-%m-%d %H:%M}' if self.vet_time else ''
            n, bad = len(got[0]), got[1]
            self.vet_info.set(f'{name}: {n} veterans' + (f', {bad} unreadable' if bad else '') + when); self.vet_label.configure(fg='#C55A11' if bad else '#555555')

    @staticmethod
    def veterans_time():
        """when veterans.json was last saved (None = no file)"""
        try: return os.path.getmtime(vc.DEF_VETERANS)
        except OSError: return None

    def check_veterans(self):
        """veterans.json saved again since the list was loaded: say so"""
        t = self.veterans_time()
        if t and t != self.vet_time:
            self.vet_info.set(f'veterans.json updated {datetime.datetime.fromtimestamp(t):%Y-%m-%d %H:%M} - press Refresh list')
            self.vet_label.configure(fg='#C55A11')

    FIRST = os.path.join(APP, 'data', 'first_start')        # in a fresh copy of the program: shows the welcome window once

    def welcome(self):
        """the first start: where the two guides are"""
        try: os.remove(self.FIRST)
        except OSError: pass
        w = self.welcome_win = tk.Toplevel(self); w.title('Welcome'); w.transient(self); w.resizable(False, False); f = ttk.Frame(w, padding=20); f.pack()
        ttk.Style(self).configure('Guide.TButton', font=('Segoe UI', 12, 'bold'), padding=(14, 10))
        ttk.Label(f, text='Welcome to the Uma Multi-tool!', font=('Segoe UI', 17, 'bold'), foreground='#1F4E79').pack(anchor='w')
        ttk.Label(f, text='Two short guides help you get started. Click one to open it:', font=('Segoe UI', 10)).pack(anchor='w', pady=(4, 12))
        for name, path, text in (('Set up guide', 'Set Up Instructions.pdf', 'Show your own veterans and the career you are playing, and get the free key for the parent search. All of it is optional.'),
                                 ('User guide', 'User Guide.pdf', 'What the app can do, with pictures, and short answers to "How do I ...".')):
            r = ttk.Frame(f); r.pack(fill='x', pady=5); ttk.Button(r, text=name, style='Guide.TButton', width=14, command=lambda p=path: self.open_guide(p)).pack(side='left')
            ttk.Label(r, text=text, wraplength=330, justify='left', font=('Segoe UI', 10)).pack(side='left', padx=(14, 0))
        ttk.Label(f, text='You can open both at any time with the buttons at the top right of the app.', foreground='#666666').pack(anchor='w', pady=(12, 0))
        if self.samples.shown: ttk.Label(f, text=f'To try things out, the list already has {len(self.samples.shown)} strong builds from {vc.event_tag(self.samples.shown[0]["cm"])}.', foreground='#666666').pack(anchor='w')
        ttk.Button(f, text='Start using the app', command=w.destroy).pack(anchor='e', pady=(12, 0)); w.bind('<Escape>', lambda e: w.destroy())
        w.update_idletasks(); w.geometry(f'+{max(0, self.winfo_rootx() + (self.winfo_width() - w.winfo_reqwidth()) // 2)}+{max(0, self.winfo_rooty() + (self.winfo_height() - w.winfo_reqheight()) // 3)}'); w.lift(); w.focus_set()

    def open_guide(self, *path):
        """opens a guide of the program's folder (next to app) in the PDF viewer"""
        p = os.path.join(os.path.dirname(APP), *path)
        if not os.path.exists(p): messagebox.showinfo('Guide not found', f'"{os.path.join(*path)}" is not in the program\'s folder, next to the "app" folder.', parent=self); return
        try: os.startfile(p); self.status.set(f'Opened {path[-1]}.')
        except OSError as e: messagebox.showerror('Could not open the guide', f'Windows could not open {path[-1]}:\n{e.strerror}', parent=self)

    def select_veterans(self):
        """choose the veterans.json the horseACT plugin saves (only read, never changed)"""
        cur = vc.DEF_VETERANS
        f = filedialog.askopenfilename(parent=self, title='Select veterans.json (saved by the horseACT plugin)',
                                       initialdir=os.path.dirname(cur) if os.path.isdir(os.path.dirname(cur)) else os.path.expanduser('~'),
                                       initialfile='veterans.json', filetypes=[('veterans.json', '*.json'), ('All files', '*.*')])
        if not f: return
        f = os.path.normpath(f)
        if vc.read_veterans(f) is None:
            messagebox.showerror('Select veterans', f'{f}\n\nis not a veterans.json (a list of veterans from the game).', parent=self); return
        vc.DEF_VETERANS = f; self.settings['veterans_path'] = vc.short_path(f); self.save_settings_file()
        self.load()

    COMP_STATES = {'working': ('#2E9E3E', 'UmaLadder Companion: working (live runs are read)'),
                   'offline': ('#E08A00', 'UmaLadder Companion: offline - start it to read live runs'),
                   'not installed': ('#C00000', 'UmaLadder Companion: not installed - needed for live runs')}

    def check_companion(self):
        """every 10 s, in the background: is the UmaLadder Companion installed / running?"""
        try:
            st = self.comp_q.get_nowait()
            col, text = self.COMP_STATES[st]
            self.comp_dot.itemconfigure(self.comp_oval, fill=col); self.comp_info.set(text)
            self.comp_label.configure(fg=col if st != 'working' else '#1E6B1E')
            self.after(10000, self.check_companion); return
        except queue.Empty:
            pass
        if not getattr(self, '_comp_busy', False):
            self._comp_busy = True
            def work():
                try: self.comp_q.put(vc.companion_state())
                except Exception: self.comp_q.put('offline')
                finally: self._comp_busy = False
            threading.Thread(target=work, daemon=True).start()
        self.after(200, self.check_companion)

    def with_mocks(self, items):
        """test builds go right after the careers in progress, then sample veterans, then saved parents"""
        items = [x for x in items if not x[1].get('mock') and not x[1].get('sample') and not x[1].get('parent')]
        n = sum(1 for k, _, _ in items if k == 'career')
        return items[:n] + list(self.mocks) + self.samples.items() + self.parents.items() + items[n:]

    def samples_changed(self, select=None):
        """sample veterans were added (select: the one to select) or cleared"""
        keep = self.current(); self.items = self.with_mocks(self.items); self.widen()
        self.fill(f"veteran|<sample {select['sample']}>|{select['card']}|None" if select else keep); self.show()

    def widen(self):
        """samples have a longer status and label, saved parents a longer label"""
        wide = (bool(self.samples.shown), bool(self.parents.recs))
        if wide == getattr(self, 'wide', (False, False)): return
        self.wide = wide
        for c, w, on in (('status', 290, wide[0]), ('label', 200, any(wide))): self.tree.column(c, width=w if on else next(x for k, _, x in COLS if k == c))

    # ---- saved parents (saved_parents.py)
    def parents_changed(self, select=None):
        keep = self.current(); self.items = self.with_mocks(self.items); self.fill(f"veteran|<saved parent {select['parent']}>|{select['card']}|None" if select else keep); self.show()
        self.parent_tab.marks(); self.inherit_tab.src.changed()

    def save_parents(self, *found):
        """parents found by friend code or in the Parent search tab: into the list, also after the app closes"""
        try: new, up = self.parents.add(*found)
        except OSError as e: messagebox.showerror('Saved parents', f'The parents could not be saved:\n{e.strerror or e}', parent=self); return
        self.parents_changed(); n = len(found); known = n - new - up
        self.status.set('Already in the veteran list.' if known == n else 'Veteran list: ' + ', '.join(t for t in (new and f"{new} saved parent{'s' * (new != 1)} added", up and f'{up} replaced (the trainer lends another one now)', known and f'{known} already there') if t) + '.')

    def delete_parent(self):
        it = self.selected_item()
        if not it or not it[1].get('parent'): messagebox.showinfo('Saved parents', 'Select a saved parent to delete.', parent=self); return
        rec = it[1]
        if not messagebox.askyesno('Saved parents', f"Delete the saved parent {vc.uma_name(rec['card'])} from {rec['trainer'] or rec['code']}?", parent=self): return
        try: self.parents.delete(rec)
        except OSError as e: messagebox.showerror('Saved parents', f'The parent could not be deleted:\n{e.strerror or e}', parent=self); return
        self.parents_changed(); self.status.set('Saved parent deleted.')

    def no_stats(self, item, what='Uma Multi-tool'):
        """True (and a message) for a saved parent: it can't be simulated"""
        if not item or not item[1].get('parent'): return False
        messagebox.showinfo(what, f"{vc.uma_name(item[1]['card'])} is a saved parent: only its sparks and wins are known, not its stats and skills, so it can't be simulated or copied.\n\n"
                                  'Use it in the Inheritance tab, there also as Uma 1 or Uma 2.', parent=self); return True

    def show_uma2(self, text):
        """who Uma 2 (Compare tab) is, where it is used without being shown: auto build and the Stamina tab's debuffer"""
        self.stamina_tab.deb_txt.set('Uma 2 (debuffer): ' + text)
        if text != getattr(self, 'uma2_text', None) and not getattr(self, 'ab_running', False): self.ab_info.set('Uma 2: ' + text)
        self.uma2_text = text

    def labels_changed(self):
        self.fill(self.current()); self.compare_tab.relabel(); self.stamina_tab.refresh(); self.marginal_tab.refresh()

    def apt_text(self, rec):
        """aptitudes for the selected course's distance and surface, and for the uma's own style (the Style column)"""
        u = vc.to_umalator(dict(rec, force_strategy=None), *vc.course_aptitudes(self.race()['courseId']))
        return f"{u['distanceAptitude']} / {u['surfaceAptitude']} / {u['strategyAptitude']}"

    def row(self, kind, rec, path):
        name, ep, _ = vc.outfit_info(rec['card'])
        if rec.get('mock'):
            status = f"test build {rec['mock']}"
            when = f"copy of turn {rec.get('turn')}" if rec.get('turn') else 'copy of veteran'
        elif kind == 'career':
            age = time.time() - rec.get('updated', 0)
            status = 'IN PROGRESS'
            when = datetime.datetime.fromtimestamp(rec.get('updated', 0)).strftime('%Y-%m-%d %H:%M')
            status += f" (turn {rec.get('turn')})"
        else:
            status, when = 'veteran', str(rec.get('created') or '')[:16]
            if vc.is_independent(rec): status = 'Independent Trainer'
            if rec.get('test'): status, when = 'Default test uma', 'comes with the app'
            if rec.get('parent'):                           # only its sparks are known
                return ('Saved parent', f'{name} {ep}'.strip(), vc.label_of(rec), vc.rank_name(rec.get('rank')) or '', rec.get('score') or '', *[''] * 9, f"saved {rec['saved'][:10]}")
            if rec.get('sample'): import samples; status, when = samples.status(rec), f"{'imported' if rec.get('place') or rec.get('json') else 'drawn'} {rec['drawn']}"
        st = 'Runaway' if rec['style'] == 1 and vc.RUNAWAY_SKILL in [s for s, _ in rec['skills']] else STYLE.get(rec['style'], '?')
        return (status, f'{name} {ep}'.strip(), vc.label_of(rec) or '', vc.rank_name(rec.get('rank')), rec.get('score') or '', *rec['stats'], vc.total_base_sp(rec), st,
                self.apt_text(rec), len(rec['skills']), when)

    def on_hide_indep(self):
        self.settings['hide_independent'] = self.hide_indep.get(); self.save_settings_file(); self.fill(self.current())

    def fill(self, keep=None):
        self.check_unknown(); q = self.filter.get().lower().strip(); hide = self.hide_indep.get(); hidden = 0
        self.tree.delete(*self.tree.get_children()); self.by_iid = {}
        for i, (kind, rec, path) in enumerate(self.items):
            if hide and kind == 'veteran' and vc.is_independent(rec): hidden += 1; continue
            vals = self.row(kind, rec, path)
            if q and q not in ' '.join(map(str, vals)).lower(): continue
            iid = f"{kind}|{path}|{rec['card']}|{rec.get('created')}|{i}"
            self.tree.insert('', 'end', iid=iid, values=vals, tags=('mock' if rec.get('mock') else 'sample' if rec.get('sample') else 'parent' if rec.get('parent') else kind,)); self.by_iid[iid] = (kind, rec, path)
        kids = self.tree.get_children()
        sel = next((k for k in kids if keep and k.split('|')[:4] == keep.split('|')[:4]), kids[0] if kids else None)
        if sel: self.tree.selection_set(sel); self.tree.see(sel)
        n_c = sum(1 for k, r, _ in self.items if k == 'career' and not r.get('mock'))
        n_m = len(self.mocks); n_s = len(self.samples.shown); n_t = sum(1 for _, r, _ in self.items if r.get('test') and not r.get('mock')); n_p = len(self.parents.recs)
        self.status.set(f'{len(self.items) - n_m - n_s - n_t - n_p} umas' + (f' ({hidden} Independent Trainers hidden)' if hidden else '') + (' - career in progress shown on top' if n_c else ' - no career in progress')
                        + (f' - {n_m} test build(s) (not saved)' if n_m else '') + (f' - {n_s} sample(s)' if n_s else '') + (f' - {n_p} saved parent(s)' if n_p else ''))

    def current(self):
        s = self.tree.selection() if hasattr(self, 'tree') else ()
        return s[0] if s else None

    def data(self):
        k = self.current()
        if not k: return None, None
        kind, rec, path = self.by_iid[k]
        if self.no_stats(self.by_iid[k]): return None, None
        d, s = vc.course_aptitudes(self.race()['courseId'])      # aptitudes for the selected race's distance / surface
        m = int(self.mood.get())
        extra = self.plans.get(self.plan_key(rec), []) if kind == 'career' else []
        return rec, vc.to_umalator(self.prec(rec), d, s, m, extra)

    def prec(self, rec):
        """the uma with the skill planner's style (JSON, links, L/SP)"""
        st = self.pstyle.get() if hasattr(self, 'pstyle') else None
        return dict(rec, force_strategy=st if st != vc.default_strategy(rec) else None) if st else rec

    def on_style(self):
        self.sync_style(self.pstyle)

    def sync_style(self, src, show=True):
        """the Skill planner, CM Skill Analyzer and CM Build Analyzer share one style: src was changed"""
        code = src.get(); an, bt, pa = (getattr(self, t, None) for t in ('analyzer_tab', 'builds_tab', 'parent_tab'))
        for box in (self.pstyle, an and an.style, bt and bt.style, pa and pa.style):
            if box and box is not src and code: box.set(code)
        if show: self.show()
        self.update_hk_buttons()
        if bt: bt.changed()
        if an: an.chars.changed()
        if pa: pa.changed()

    def chart(self, session, url, job=None):
        """Skill table results of a link (or those of another job: kind, url, extra); the same table again (same uma, skills, race, settings and seed) isn't simulated twice"""
        if url not in self.charts:
            res = session.job(*(job or ('chart', url)))
            if res.get('failed'): return res                 # Kachi Dev: may work next time
            while len(self.charts) >= 300: self.charts.pop(next(iter(self.charts)))
            self.charts[url] = res
        return self.charts[url]

    def show(self):
        it = self.selected_item()
        parent = bool(it and it[1].get('parent'))              # a saved parent has no style of its own: the menus stay as they are
        self.del_parent.pack(side='left', padx=(0, 6), before=self.status_label) if parent else self.del_parent.pack_forget()
        if hasattr(self, 'pstyle') and not parent and self.pstyle.follow(it) and it: self.sync_style(self.pstyle, False)      # back to the uma's own style for a new uma
        if hasattr(self, 'builds_tab'): self.builds_tab.refresh(); self.analyzer_tab.refresh()
        if hasattr(self, 'hk_btn'): self.reload_hk()
        self.fill_plan()
        if hasattr(self, 'marginal_tab'): self.compare_tab.refresh(); self.stamina_tab.refresh(); self.marginal_tab.refresh()
        if hasattr(self, 'inherit_tab'): self.inherit_tab.update()
        if hasattr(self, 'parent_tab'): self.parent_tab.refresh()

    # ---- used by the Compare / Stamina tabs
    def selected_item(self):
        k = self.current()
        return self.by_iid.get(k) if k else None

    def uma_json(self, item, planned=True):
        kind, rec, path = item
        d, s = vc.course_aptitudes(self.race()['courseId'])
        extra = self.plans.get(self.plan_key(rec), []) if kind == 'career' and planned else []
        return vc.to_umalator(rec, d, s, int(self.mood.get()), extra)

    def sim_opts(self):
        def num(v, d, lo, hi):
            try: return max(lo, min(hi, int(str(v.get()).strip())))
            except ValueError: return d
        return dict(posKeep=self.poskeep.get(), spotStruggle=self.spot.get(), witChecks=self.witchk.get(),
                    nsamples=num(self.nsamples, vc.DEFAULT_OPTS["nsamples"], 10, 20000), seed=num(self.seed, vc.DEFAULT_SEED, 0, 2 ** 32 - 1))

    def save_settings_file(self):
        try:
            os.makedirs(os.path.dirname(self.SET_FILE), exist_ok=True)
            with open(self.SET_FILE + '.tmp', 'w', encoding='utf-8') as f: json.dump(self.settings, f, indent=1)
            os.replace(self.SET_FILE + '.tmp', self.SET_FILE)
        except Exception:
            pass

    def save_sim(self):
        self.settings['sim'] = self.sim_opts()
        try:
            os.makedirs(os.path.dirname(self.SET_FILE), exist_ok=True)
            with open(self.SET_FILE + '.tmp', 'w', encoding='utf-8') as f: json.dump(self.settings, f, indent=1)
            os.replace(self.SET_FILE + '.tmp', self.SET_FILE)
        except Exception: pass

    def check_course(self):
        if vc.in_umalator(self.race()['courseId']): return True
        messagebox.showwarning('Course not in umalator', 'The umalator does not have this course yet, so it cannot simulate it.')
        return False

    def on_double(self, ev):
        """double-click: on the Label column edit the label, elsewhere copy the JSON"""
        col = self.tree.identify_column(ev.x)
        if col and [c for c, _, _ in COLS][int(col[1:]) - 1] == 'label': self.edit_label(); return
        self.copy()

    def edit_label(self):
        it = self.selected_item()
        if not it: messagebox.showinfo('Label', 'Select an uma in the list first.'); return
        rec = it[1]; name, ep, _ = vc.outfit_info(rec['card'])
        v = simpledialog.askstring('Label', f'Label for {name} {ep}'.strip() + f" ({rec.get('score') or 'career'}):\n"
                                   f"(e.g. C23A1.0 or C23FrPa; empty = {'default label' if rec.get('sample') or rec.get('test') else 'no label'})", initialvalue=vc.label_of(rec) or '', parent=self)
        if v is None: return
        if rec.get('sample'): self.samples.relabel(rec, v)      # (kept with the saved samples)
        else: vc.set_label(rec, v)
        self.labels_changed()

    def copy(self):
        rec, d = self.data()
        if not d: return
        self.clipboard_clear(); self.clipboard_append(json.dumps(d, separators=(',', ':')))
        name, ep, _ = vc.outfit_info(rec['card'])
        k = self.current(); n_plan = len(self.plans.get(self.plan_key(rec), [])) if k and self.by_iid[k][0] == 'career' else 0
        self.status.set(f'Copied {name} {ep}' + (f' (+{n_plan} planned skill(s))' if n_plan else '') + ' - paste it into the umalator.')

    def save(self):
        rec, d = self.data()
        if not d: return
        out = os.path.join(APP, 'output'); os.makedirs(out, exist_ok=True)
        f = filedialog.asksaveasfilename(initialdir=out, initialfile=vc.file_name(rec), defaultextension='.json',
                                         filetypes=[('JSON', '*.json')])
        if f:
            with open(f, 'w', encoding='utf-8') as fh: json.dump(d, fh, separators=(',', ':'))
            self.status.set(f'Saved {os.path.basename(f)}')

    # ---- race conditions / umalator links
    SET_FILE = os.path.join(APP, 'output', 'gui_settings.json')

    def load_settings(self):
        try: return json.load(open(self.SET_FILE, encoding='utf-8'))
        except Exception: return {}

    def sel_course(self):
        return next((c for c in self.tracks.get(self.track.get(), []) if c['label'] == self.course.get()), None)

    def race(self):
        c = self.sel_course()
        ix = lambda lst, v, d: lst.index(v) + 1 if v in lst else d
        return dict(courseId=c['id'] if c else 10606, season=ix(vc.SEASONS, self.season.get(), 1),
                    ground=ix(vc.GROUNDS, self.ground.get(), 1), weather=ix(vc.WEATHERS, self.weather.get(), 1),
                    time=ix(vc.TIMES, self.time_.get(), 2))

    def set_course(self, course_id):
        c = vc.courses().get(int(course_id))
        if not c: return False
        self.track.set(c['track'])
        if hasattr(self, 'course_box'): self.course_box['values'] = [x['label'] for x in self.tracks[c['track']]]
        self.course.set(c['label']); self.cur_course = c['id']; return True

    def on_track(self, ev=None):
        cs = self.tracks[self.track.get()]
        old = vc.courses().get(getattr(self, 'cur_course', None)) or {}
        self.course_box['values'] = [c['label'] for c in cs]
        if self.course.get() not in self.course_box['values']:      # keep the distance / surface if this track has it
            # same surface, nearest distance (same surface first; else the other surface)
            best = min(cs, key=lambda c: (c['surface'] != old.get('surface'), abs(c['distance'] - old.get('distance', 2000)),
                                          c['inout'] != old.get('inout')))
            self.course.set(best['label'])

    def cm_id(self):
        """the event chosen: the CM's number, for a League of Heroes vc.LOH + its number (a key of self.cms). ValueError: none"""
        n = int(self.cm.get())
        if not 0 < n < vc.LOH: raise ValueError(n)
        return n + vc.LOH * (self.kind.get() == 'LOH')

    def last_event(self):
        """the highest number of the kind chosen"""
        loh = self.kind.get() == 'LOH'; return max([n - vc.LOH * loh for n in self.cms if (n > vc.LOH) == loh], default=1)

    def size_boxes(self):
        for b in self.cm_boxes: b.configure(to=self.last_event())

    def on_kind(self):
        """CM / LOH was switched (in any tab): the number last chosen of that kind, else the next one that isn't over"""
        k = self.kind.get()
        if k == self._kind: return
        self.last_no[self._kind] = self.cm.get(); self._kind = k; self.size_boxes(); n = str(self.last_no.get(k) or '')
        if not n.isdigit(): n = str(next((i % vc.LOH for i, c in sorted(self.cms.items()) if (i > vc.LOH) == (k == 'LOH') and not vc.cm_ended(i)), 1))
        self.cm.set(n)                                       # (everything that follows the CM is told by this)

    def on_cm(self):
        if self._quiet: return
        try: n = self.cm_id()
        except ValueError: self.update_cm_name(); return
        c = self.cms.get(n)
        if c:
            self._quiet = True
            self.set_course(c['courseId'])
            self.season.set(vc.SEASONS[c['season'] - 1]); self.ground.set(vc.GROUNDS[c['ground'] - 1])
            self.weather.set(vc.WEATHERS[c['weather'] - 1]); self.time_.set(vc.TIMES[c['time'] - 1])
            self._quiet = False
        self.race_changed()

    def update_cm_name(self):
        try: c = self.cms.get(self.cm_id())
        except ValueError: c = None
        self.show_cm_when(c)
        if not c: self.cm_name.set(f'(no {self.kind.get()} preset)' if self.cm.get().strip() else ''); return
        self.cm_name.set(c['name'] + ('' if c['source'] == 'global' else ' (JP)') + ('' if self.as_preset(c) else ' - changed'))

    def as_preset(self, c):
        """the racecourse and conditions are the ones of the CM"""
        r = self.race()
        return all(r[k] == c[k] for k in ('courseId', 'season', 'time') + (() if c.get('random') else ('ground', 'weather')))

    # ---- when the CM is
    CM_ASK, EVENT_ASK = 3600, 86400      # the dates are read again after this long: while the next CM isn't announced / otherwise (a League of Heroes can be announced any time)

    def show_cm_when(self, c):
        """the countdown to round 1 (or the final), or the dates of a CM that is over"""
        t, counting = vc.cm_when(c) if c else ('', False)
        if t == self.cm_when.get(): return
        self.cm_when.set(t)
        for l in self.cm_labels: l.configure(font=('Segoe UI', 9, 'bold' if counting else 'normal'))
        self.place_cm_when()

    def place_cm_when(self):
        rf2, lb = self.cm_rows; here, line = self.cm_labels
        need = sum(w.winfo_reqwidth() for w in rf2.winfo_children()) + 150         # (150: the gaps, so that it doesn't jump with the seconds)
        beside = rf2.winfo_width() >= need; t = bool(self.cm_when.get())
        if t and beside: here.pack(side='left', padx=(14, 0))
        else: here.pack_forget()
        if t and not beside: self.cm_line.pack(fill='x', after=rf2)
        else: self.cm_line.pack_forget()

    def cm_tick(self):
        """every second: the countdown, and now and then the dates are read again"""
        try:
            try: self.show_cm_when(self.cms.get(self.cm_id()))
            except ValueError: pass
            import umalator_site
            if self.cm_asking:
                if not self.cm_answer.empty() and not umalator_site.busy() and not self.updating:      # (not while a simulation uses the lists)
                    new, error = self.cm_answer.get(); self.cm_asking = False
                    if new: self.use_cms()
                    if self.cm_by_hand: self.cm_checked(new, error)
            elif not self.updating and time.time() > self.cm_retry and abs(time.time() - self.settings.get('cm_asked', 0)) > (self.CM_ASK if vc.cm_unannounced(self.cms) else self.EVENT_ASK):
                self.cm_asking = True; self.cm_retry = time.time() + 600                                # (no connection: again in 10 minutes)
                threading.Thread(target=self.ask_cms, daemon=True).start()
        except Exception:
            self.cm_asking = False
            if self.cm_by_hand: self.cm_checked(False, {'The lists': 'the answer could not be used'})
        self.after(1000, self.cm_tick)

    def ask_cms(self):
        try:
            import data_update
            new, error = data_update.event_dates()
            if not all(error.values()): self.settings['cm_asked'] = int(time.time())
        except Exception as e: new = False; error = {'The lists': vc.no_home(str(e) or type(e).__name__)}      # (no connection or a new layout: nothing changes)
        self.cm_answer.put((new, error))

    def check_cms(self):
        """Check dates: reads the dates of all CMs and Leagues of Heroes of the global server from GameTora and the official news now"""
        if self.cm_by_hand: return
        self.cm_by_hand = True; self.cm_btn.configure(state='disabled'); self.status.set('Reading the CM and LOH dates from GameTora and the official news...')
        if not self.cm_asking: self.cm_asking = True; threading.Thread(target=self.ask_cms, daemon=True).start()      # (else the app is asking already); the answer: cm_tick

    def cm_checked(self, new, error):
        self.cm_by_hand = False; self.cm_btn.configure(state='normal')
        bad = {k: e for k, e in error.items() if e}; why = '\n'.join(f'{k}: {e}' for k, e in bad.items())
        if bad and len(bad) == len(error): self.status.set('The dates were not read.'); messagebox.showerror('CM and LOH dates', f'Neither source could be read. The dates the app has stay.\n\n{why}', parent=self); return
        t = ['The dates were updated.' if new else 'Nothing has changed.']
        for k, what in (('CM', 'Champions Meeting'), ('LOH', 'League of Heroes')):
            known = [c for c in self.cms.values() if ('length' in c) == (k == 'LOH') and c.get('global_start')]; ahead = sorted((c for c in known if vc.cm_times(c)[2] > time.time()), key=lambda c: c['global_start'])
            t.append(f'{what}: {len(known)} known on the global server.\n' + ('\n'.join(f"{self.event_name(c)}: {'starts' if k == 'LOH' else 'round 1'} {time.strftime('%Y-%m-%d %H:%M', time.localtime(c['global_start']))}" for c in ahead) if ahead else 'The next one is not announced yet.'))
        if bad: t.append(f'Not read:\n{why}')
        self.status.set('CM and LOH dates read.'); (messagebox.showwarning if bad else messagebox.showinfo)('CM and LOH dates', '\n\n'.join(t), parent=self)

    @staticmethod
    def event_name(c): return f"LOH{c['cm']}" if 'length' in c else f"CM{c['cm']} {c['name']}"

    def use_cms(self):
        """GameTora has announced a CM: use its times, racecourse and conditions"""
        try: c = self.cms.get(self.cm_id())
        except ValueError: c = None
        old = self.cms; preset = bool(c) and self.as_preset(c)
        self.cms = vc.cm_list(); self.size_boxes()
        if preset: self.on_cm()                              # (conditions changed by hand stay)
        else: self.update_cm_name()
        new = [c for n, c in sorted(self.cms.items()) if c.get('global_start') and not (old.get(n) or {}).get('global_start')]
        if new: self.status.set(f"Announced: {self.event_name(new[0])}. {vc.cm_when(new[0])[0]}")
        self.save_settings_file()

    def update_turn(self):
        c = self.sel_course()
        if not c: self.turn.set(''); return
        self.cur_course = c['id']
        ok = vc.in_umalator(c['id'])
        self.turn.set(vc.TURNS.get(c['turn'], '?') + ('' if ok else '  (not in umalator)'))
        self.turn_label.configure(foreground='#1E6B1E' if ok else '#C00000')
        self.turn_label.configure(width=13 if ok else 30)

    def race_changed(self):
        if self._quiet: return
        self.update_turn(); self.update_cm_name()
        self.last_no[self._kind] = self.cm.get(); self.settings['event_no'] = dict(self.last_no); self.settings['race'] = dict(kind=self.kind.get(), cm=self.cm.get(), courseId=self.race()['courseId'], season=self.season.get(),
                                     ground=self.ground.get(), weather=self.weather.get(), time=self.time_.get())
        try:
            os.makedirs(os.path.dirname(self.SET_FILE), exist_ok=True)
            with open(self.SET_FILE + '.tmp', 'w', encoding='utf-8') as f: json.dump(self.settings, f, indent=1)
            os.replace(self.SET_FILE + '.tmp', self.SET_FILE)
        except Exception: pass
        if hasattr(self, 'tree'):
            for iid, (_, rec, _) in self.by_iid.items(): self.tree.set(iid, 'apt', self.apt_text(rec))   # another distance / surface
            self.show()

    def paste_link(self):
        try: r = vc.race_from_link(self.clipboard_get())
        except Exception:
            messagebox.showinfo('No umalator link', 'Copy a share link from the umalator first (its course and race conditions are taken over).'); return
        self._quiet = True
        ok = self.set_course(r['courseId'])
        self.season.set(vc.SEASONS[r['season'] - 1]); self.ground.set(vc.GROUNDS[r['ground'] - 1])
        self.weather.set(vc.WEATHERS[r['weather'] - 1]); self.time_.set(vc.TIMES[r['time'] - 1])
        self._quiet = False; self.race_changed()
        self.status.set('Race conditions taken from the link.' if ok else f"Course {r['courseId']} is not in the course list.")

    def umalator_page(self):
        """which umalator page the bottom button opens, from the tab shown: ('skills' | 'stamina' | '', name)"""
        try: cur = self.nb.select()
        except Exception: return '', 'Compare'
        if cur == str(getattr(self, 'planner_frame', '')): return 'skills', 'Skill table'
        if hasattr(self, 'stamina_tab') and cur == str(self.stamina_tab.frame): return 'stamina', 'Stamina'
        return '', 'Compare'                                # Compare tab, and the default for the other tabs

    def open_link(self, copy=False):
        """open (or copy) the umalator on the page of the tab shown (Skill planner -> Skill table, Stamina -> Stamina
        calculator, otherwise Compare). Uma 1 / Uma 2 set in the Compare tab go into the link on every page; without a
        Compare-tab Uma 1 the tab's own uma is Uma 1 (selected uma; Stamina tab: as set there), and without a Uma 2 the
        umalator's own default uma is left in that slot."""
        if not vc.in_umalator(self.race()['courseId']):
            messagebox.showwarning('Course not in umalator', 'The umalator does not have this course yet, so it cannot '
                                   'simulate it. Pick another course, or wait for the umalator to add it.'); return
        page, name = self.umalator_page()
        cmp_ = self.compare_tab
        if (self.no_stats(cmp_.uma1, 'Open in umalator') or self.no_stats(cmp_.uma2, 'Open in umalator')
                or not cmp_.uma1 and page != 'stamina' and self.no_stats(self.selected_item(), 'Open in umalator')): return
        try:
            if cmp_.uma1:
                u1, rec1, w1 = cmp_.uma_for(0), cmp_.uma1[1], 'Uma 1 from the Compare tab'
            elif page == 'stamina':
                x = self.stamina_tab.inputs()
                if not x: return
                u1, rec1, w1 = x[1], x[0][1], "the Stamina tab's uma as Uma 1"
            else:
                it = self.selected_item()
                if not it: messagebox.showinfo('Open in umalator', 'Select an uma in the list (or set Uma 1 in the Compare tab).'); return
                kind, rec, path = it; d, s_ = vc.course_aptitudes(self.race()['courseId'])
                extra = self.plans.get(self.plan_key(rec), []) if kind == 'career' else []      # ticked skills included
                u1, rec1, w1 = vc.to_umalator(self.prec(rec), d, s_, int(self.mood.get()), extra), rec, 'the selected uma as Uma 1'
            if cmp_.uma2: u2, w2 = cmp_.uma_for(1), 'Uma 2 from the Compare tab'
            else: u2, w2 = dict(vc.UMALATOR_DEFAULT_UMA), "the umalator's default Uma 2"
        except ValueError:
            messagebox.showerror('Open in umalator', "The stats typed in the Compare tab must be numbers."); return
        more = dict(chartMode='all')
        if page == 'stamina' and self.stamina_tab.debuf.get() and cmp_.uma2: more['debufUma'] = u2   # (Stamina tab's debuffer)
        url = vc.UMALATOR + page + '#' + vc._pack(vc.alpha_state(self.race(), u1, u2, self.sim_opts(), vc.hint_levels(rec1), **more))
        what = f'{w1}, {w2}'
        if copy:
            self.clipboard_clear(); self.clipboard_append(url); self.status.set(f'umalator link copied ({name} page: {what}).')
        else:
            os.startfile(url); self.status.set(f'Opened the umalator {name} page: {what} (race and skill hint levels filled in).')

    # ---- planned skills
    PLAN_FILE = os.path.join(APP, 'output', 'planned_skills.json')

    def load_plans(self):
        try: return json.load(open(self.PLAN_FILE, encoding='utf-8'))
        except Exception: return {}

    def save_plans(self):
        os.makedirs(os.path.dirname(self.PLAN_FILE), exist_ok=True)
        tmp = self.PLAN_FILE + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f: json.dump(self.saved_only(self.plans), f, indent=1)
        os.replace(tmp, self.PLAN_FILE)

    @staticmethod
    def plan_key(rec): return f"mock|{rec['mock']}" if rec.get('mock') else f"sample|{rec['sample']}" if rec.get('sample') else f"{rec['card']}|{rec.get('created')}"

    @staticmethod
    def saved_only(d):
        """drop test builds and samples (keys 'mock|N' / '_fast|mock|N' / 'sample|id') before anything is written to a file"""
        return {k: v for k, v in d.items() if not (k.startswith(('mock|', '_fast|mock|', 'sample|')))}

    def make_mock(self, ticks=None, style=None, src=None):
        """copy of the selected career in progress, with its ticked skills (or the given ones); its own ticks from then
        on. App only."""
        it = src or self.selected_item()
        if not it:
            messagebox.showinfo('Test build', 'Select an uma to copy.'); return
        if self.no_stats(it, 'Test build'): return
        kind, rec, path = it
        note = None
        if kind != 'career':                          # veteran: as if its career were still in progress, before buying skills
            rec, vt, note = vc.veteran_as_career(rec, path)
            if ticks is None: ticks = vt
        self.mock_n += 1; n = self.mock_n
        new = copy.deepcopy(rec); new['mock'] = n; new.pop('sample', None); new.pop('test', None)
        if style: new['force_strategy'] = style if style != vc.default_strategy(rec) else None
        self.plans[f'mock|{n}'] = [str(x) for x in (ticks if ticks is not None else self.plans.get(self.plan_key(rec), []))]
        self.plans[f'_fast|mock|{n}'] = self.plans.get('_fast|' + self.plan_key(rec), False)
        item = ('career', new, f'<test build {n}>'); self.mocks.append(item); self.items = self.with_mocks(self.items)
        self.fill(); sel = next(k for k, v in self.by_iid.items() if v[1] is new) if any(v[1] is new for v in self.by_iid.values()) else None
        if sel: self.tree.selection_set(sel); self.tree.see(sel)
        self.show()
        if note: self.status.set(f'Test build {n} (veteran as if still in training): {note}')

    # ---- auto build: a test build with the skills chosen for the most length against Uma 2 (Compare tab)
    def auto_build(self):
        it = self.selected_item()
        if getattr(self, 'ab_running', False): return
        if not it or it[0] != 'career':
            if it: self.need_career('Auto build (it spends the skill points)')
            else: messagebox.showinfo('Auto build', 'Select a career in progress or a test build first.')
            return
        cmp_ = self.compare_tab
        if not cmp_.uma2:
            messagebox.showinfo('Auto build', 'Set Uma 2 in the Compare tab first: the build is chosen to do best against it.'); return
        if self.no_stats(cmp_.uma2, 'Auto build'): return
        if not self.check_course(): return
        try: u2 = cmp_.uma_for(1)
        except ValueError: messagebox.showerror('Auto build', "Uma 2's stats in the Compare tab must be numbers."); return
        kind, rec, path = it
        sp = rec.get('skill_points')
        if not sp: messagebox.showinfo('Auto build', 'This career has no skill points recorded yet.'); return
        style = self.pstyle.get() or vc.default_strategy(rec); prec = self.prec(rec)
        ticks = [str(x) for x in self.plans.get(self.plan_key(rec), [])]
        fast = bool(self.plans.get('_fast|' + self.plan_key(rec), False))
        if vc.skill_costs(rec, ticks, fast)[1] > sp:
            messagebox.showinfo('Auto build', 'The ticked skills already cost more SP than the uma has.'); return
        mode = self.ab_mode()
        try: cm = self.cm_id()
        except ValueError:
            if mode in autobuild.NEEDS_HK: messagebox.showinfo('Auto build', 'Choose a CM number first: the activation rates are for a CM and style.'); return
            cm = None
        hints = vc.hint_levels(rec); race = self.race(); d, s = vc.course_aptitudes(race['courseId']); op = self.sim_opts(); mood = int(self.mood.get())
        key = self.plan_key(rec); ready = (self.lsp_est.get(key) or {}); est = self.est_job(rec) if mode == 'win' else None; S = [None]
        self.ab_running = True; self.ab_btn.configure(state='disabled'); q = queue.Queue()
        b = self.builder(rec, prec, None, S, lambda m: q.put(('log', 'Auto build ' + m)))
        def work(mode=mode):
            try:
                import umalator_site
                try: W, src, warn = self.get_weights(mode, cm, style, rec['card'], [x[0] for x in vc.buyable(rec)], lambda m: q.put(('log', m)))
                except Exception as e: q.put(('rates', e)); return
                b.weights = W; b.on = self.special(cm, style, rec['card'], lambda m: q.put(('log', m))); q.put(('read', warn))
                with umalator_site.Session(log=lambda m: q.put(('log', m))) as S[0]:
                    if mode == 'win':
                        e = est(W, lambda m: q.put(('log', m)), S[0]) if est else ready
                        if e: W.lsp = e['lsp']; q.put(('est', e))
                    planned = b.build(ticks)
                    def vs(t):
                        u1 = vc.to_umalator(prec, d, s, mood, t)
                        c = S[0].job('compare', vc.UMALATOR + '#' + vc._pack(vc.alpha_state(race, u1, u2, op, hints, chartMode='all')),
                                  {'n': op['nsamples'], 'label': 'auto build vs Uma 2'})
                        return -sum(c['results']) / len(c['results'])       # positive = this build faster than Uma 2
                    q.put(('done', dict(planned=planned, spent=b.spent(planned), before=vs(ticks), after=vs(planned), rounds=b.rounds, src=src)))
            except Exception as e:
                q.put(('error', str(e)))
        threading.Thread(target=work, daemon=True).start()
        def poll():
            try:
                while True:
                    k, v = q.get_nowait()
                    if k == 'log': self.ab_info.set(v); continue
                    if k == 'est': self.lsp_est[key] = v; continue
                    if k == 'read':
                        self.reload_hk()                                 # (downloaded if there was no copy)
                        if v: messagebox.showwarning('Small sample', v, parent=self)
                        continue
                    if k == 'rates':
                        self.ab_info.set(''); again = []
                        self.weights_failed(mode, v, 'Auto build', lambda: again.append(1))
                        if again: threading.Thread(target=work, args=('off',), daemon=True).start(); continue
                    self.ab_running = False; self.ab_btn.configure(state='normal')
                    if k == 'rates': return
                    if k == 'error' and v == 'Cancelled': self.ab_info.set('Auto build cancelled.'); return
                    if k == 'error': self.ab_info.set(''); messagebox.showerror('Auto build', f'Could not finish the auto build:\n{v}'); return
                    new = [x for x in v['planned'] if x not in ticks]
                    self.make_mock(ticks=v['planned'], style=style, src=it)
                    self.ab_info.set(f"Test build {self.mock_n}: +{len(new)} skills, {v['spent']} / {sp} SP, vs Uma 2 "
                                     f"{v['after']:+.2f} L (was {v['before']:+.2f} L with the ticked skills).")
                    messagebox.showinfo('Auto build', f"Made test build {self.mock_n} with {len(new)} more skill(s) "
                                        f"({v['spent']} of {sp} SP, {v['rounds']} umalator runs; weights: {v['src']}).\n\n"
                                        f"Against Uma 2: {v['after']:+.2f} L (positive = faster), was {v['before']:+.2f} L with "
                                        f"only the ticked skills.\n\nThe ticked skills were kept. The original uma is unchanged.")
                    return
            except queue.Empty:
                pass
            self.after(300, poll)
        self.after(300, poll)

    def delete_mock(self):
        it = self.selected_item()
        if not it or not it[1].get('mock'):
            messagebox.showinfo('Test build', 'Select a test build to delete.'); return
        n = it[1]['mock']
        self.mocks = [m for m in self.mocks if m[1] is not it[1]]; self.items = [m for m in self.items if m[1] is not it[1]]
        for k in (f'mock|{n}', f'_fast|mock|{n}'): self.plans.pop(k, None); self.lsp.pop(k, None)
        self.fill(); self.show()

    MOCK_TIP = ('For a finished uma (veteran), select it and press "Create test build" (bottom bar): the test build acts '
                'like a career in progress, with the skill points it spent and the skills it could learn.')

    def need_career(self, what, popup=True):
        """a veteran is selected but this needs a career in progress: say so, and how a test build helps"""
        if not self.selected_item(): return
        msg = f'{what} needs a career in progress or a test build. {self.MOCK_TIP}'
        if popup: messagebox.showinfo('Uma Multi-tool', msg, parent=self)
        else: self.status.set(msg)

    def sel_career(self):
        k = self.current()
        if not k: return None
        kind, rec, path = self.by_iid[k]
        return rec if kind == 'career' else None

    def lsp_buttons(self):
        """nothing can be clicked while a calculation runs; ticked skills are only for a career in progress or a test build"""
        self.lsp_btn.configure(state='disabled' if self.lsp_running else 'normal')
        self.lsp_btn2.configure(state='normal' if self.sel_career() and not self.lsp_running else 'disabled')

    def skill_icon(self, sid):
        """the skill's picture from GameTora (data\\skill_icons.json, data_update.py), '' = none"""
        if self._icons is None:
            try:
                with open(os.path.join(vc.APP, 'data', 'skill_icons.json'), encoding='utf-8') as f: d = json.load(f)
                self._icons = (d['of'], d['png'], {})
            except (OSError, ValueError, KeyError, TypeError): self._icons = ({}, {}, {})
        of, png, made = self._icons; i = of.get(str(sid)) or of.get(str(vc.evolved_of().get(str(sid))))
        if i not in made:
            try: made[i] = tk.PhotoImage(master=self, data=png[i])
            except (KeyError, tk.TclError): made[i] = ''
        return made[i]

    def fill_plan(self):
        self.ptree.delete(*self.ptree.get_children())
        rec = self.sel_career()
        self.lsp_btn.configure(text='Calculate L/SP on the umalator'); self.lsp_buttons()
        if not rec:
            self.sp_text.set('')
            it = self.selected_item()
            if it: self.fill_values(it)
            else: self.plan_info.set('Select an uma in the list above.')
            return
        key = self.plan_key(rec); planned = [str(x) for x in self.plans.get(key, [])]
        have = {str(sid) for sid, _ in rec['skills']}
        # bought since being ticked: no longer "planned"
        if any(p in have for p in planned):
            self.plans[key] = planned = [p for p in planned if p not in have]; self.save_plans()
        fast = self.plans.get('_fast|' + key, False); self.fast.set(fast)
        each, spent = vc.skill_costs(rec, planned, fast)
        rows = vc.buyable(rec); listed = {sid for sid, *_ in rows}
        db = vc.skills_db()
        for sid in planned:                                  # ticked skills added by name (not among the hints)
            if sid not in listed and sid in db: rows.append((sid, db[sid][0], '', db[sid][2] == 2))
        # in-game order (skills added by name, which the game would not list, go last)
        rows.sort(key=lambda r: (r[0] not in listed,) + vc.skill_order(r[0]))
        res, note, base = self.lsp_for(rec, planned)
        # L/SP uses the cost on the uma the umalator simulated (with the ticked skills bought, for a recalculation)
        each_l = each if base is None else vc.skill_costs(base, [], fast)[0]
        ticked_run = base is not None
        def lsp_of(sid):
            if res is None or sid not in res or (ticked_run and sid in planned): return None
            c = each_l.get(sid)
            return res[sid]['mean'] / c if c and sid in combo and (W or self.coef(sid) == 1) else self.weighted(W, sid, res[sid], c) if c else None
        W = self.plan_weights(rec, [r[0] for r in rows]); combo = self.recommended_now(rec, planned, fast)
        if res is not None and self.sort_lsp.get():
            rows.sort(key=lambda r: (lsp_of(r[0]) is None, -(lsp_of(r[0]) or 0)))
        self.lsp_info.set(note)
        evo = vc.evo_status(rec); hkc = self.hk_cols([r[0] for r in rows])
        for sid, name, lv, gold in rows:
            on = sid in planned
            if gold == 'evolved':
                met, n = evo.get(sid, (None, ''))
                label = name + ' (evolved' + ('' if met is None else ', conditions met' if met else f', conditions {n} met') + ')'
                tag = 'evo' if met is not False else 'evo_no'
            elif gold == 'debuff':
                label, tag = name + ' (debuff - remove)', 'debuff'
            else:
                label, tag = name + (' (gold)' if gold else ''), 'gold' if gold else None
            c = each.get(sid, ''); st = vc.step_cost(rec, sid, fast)
            cost = f'{c}  (+{st})' if c != '' and st != c else c          # extra SP compared to the level before it
            if res is None or vc.is_negative(sid): ln, ls = '', ''
            elif ticked_run and sid in planned: ln, ls = 'ticked', ''        # counted as bought in this run
            elif sid in res:
                ln = f"{res[sid]['mean']:.2f}"; x = lsp_of(sid); ls = f'{x:.4f}' if x is not None else '--'
            elif not vc.in_sim(sid): ln, ls = 'not in umalator', ''
            else: ln, ls = 'no gain', ''                             # the umalator found it can't trigger in this race
            r = None if ticked_run and sid in planned else (res or {}).get(sid)
            self.ptree.insert('', 'end', iid=sid, image=self.skill_icon(sid), values=('\u2611' if on else '\u2610', label, lv, cost, ln, ls, combo[sid] if sid in combo and (W or self.coef(sid) == 1) else self.coef_text(W, sid, r)) + self.rate_cols(hkc[sid], r),
                              tags=(('on',) if on else ()) + ((tag,) if tag else ()))
        sp = rec.get('skill_points')
        if sp is not None:
            left = sp - spent
            self.sp_text.set(f'Skill points: {sp}  -  selected {spent}  =  {left} left')
            self.sp_label.configure(fg='#C00000' if left < 0 else '#1E6B1E')
        else:
            self.sp_text.set(f'Selected: {spent} SP'); self.sp_label.configure(fg='black')
        self.plan_info.set(f'{len(planned)} ticked of {len(rows)} learnable. Ticked skills are added to the JSON. SP = cost now (hint discount; a ◎ / gold skill includes '
                           'the ○ / white skill before it unless owned; an evolved skill costs the same as its gold skill and ticks it).')

    # ---- L/SP from the umalator website
    LSP_FILE = os.path.join(APP, 'output', 'lsp_results.json')

    def load_lsp(self):
        try: return json.load(open(self.LSP_FILE, encoding='utf-8'))
        except Exception: return {}

    def lsp_key(self, rec):
        """results are valid for this uma state (stats, skills, mood) and race"""
        d, s = vc.course_aptitudes(self.race()['courseId'])
        u = vc.to_umalator(self.prec(rec), d, s, int(self.mood.get()))
        return json.dumps([u, self.race(), self.sim_opts()], sort_keys=True)

    def lsp_for(self, rec, planned=()):
        """-> (results, note, uma the run assumed (None = as it is now))"""
        r = self.lsp.get(self.plan_key(rec))
        if not r: return None, 'Press "Calculate L/SP" to get each skill\'s gain from the umalator.', None
        ticked = r.get('ticked')
        base = vc.assume_bought(rec, ticked) if ticked is not None else None
        fresh = r.get('key') == self.lsp_key(base or rec) and (ticked is None or set(ticked) == set(planned))
        when = r.get('when', '')
        what = f'with the {len(ticked)} ticked skill(s) counted as bought' if ticked is not None else 'for the uma as it is now'
        return r['res'], (f'L/SP from the umalator ({when}), {what}.' if fresh else
                          f'L/SP from {when} ({what}): the race, settings, ticks or uma have changed since - calculate again.'), base

    # manual coefficients per skill (x the L/SP shown and ranked), kept for all umas
    COEF_FILE = os.path.join(APP, 'output', 'skill_coefficients.json')

    def load_coefs(self):
        try: return {k: float(v) for k, v in json.load(open(self.COEF_FILE, encoding='utf-8')).items()}
        except Exception: return {}

    def coef(self, sid):
        return self.coefs.get(str(sid), 1.0)

    COEF_WARNING = ('Activation and win rates from UmaLogs come from simulated CM races of many other builds: they '
                    'can be inaccurate for your uma (its stats, skills, gate and the field change them), a gold skill and its white '
                    'skill share one rate, and the umalator already simulates when a skill can trigger.')

    HK_IMPORT = 'Import Hakuraku (activation + win rates)'

    def hk_target(self):
        """(CM number, planner style) the planner's Hakuraku columns are for"""
        try: cm = self.cm_id()
        except ValueError: return None, None
        it = self.selected_item() if hasattr(self, 'tree') else None
        return cm, self.pstyle.get() or (vc.default_strategy(it[1]) if it else None)

    def reload_hk(self):
        """the planner's Hakuraku data = the app's local copy for the CM and the planner's style (never downloads) -> changed"""
        cm, style = self.hk_target(); d = key = None
        c = vc.hk_copy(cm, style) if cm and style else None
        if c:
            key = (cm, style, c.get('fetched'))
            if key == self._hk_key: d = self.hk
            else:
                try: d = vc.umalog_skill_data(cm, style)
                except Exception: d = key = None
        changed = key != self._hk_key
        self.hk, self._hk_key = d, key
        self.show_note(); self.update_hk_buttons()
        return changed

    def update_hk_buttons(self):
        """'Import Hakuraku' turns into an orange 'Update Hakuraku' when the copy for the CM / style is over 48 h old (CM still on)"""
        cm, style = self.hk_target()
        self.set_hk_button(self.hk_btn, cm, style); self.show_hk_state()
        an = getattr(self, 'analyzer_tab', None)
        if an:
            try: acm = self.cm_id()
            except ValueError: acm = None
            self.set_hk_button(an.hk_btn, acm, an.style.get() or 'Senkou'); an.show_state(); an.chars.update_button()
        if hasattr(self, 'builds_tab'): self.builds_tab.update_button()

    # ---- the planner's data: skill data of the style (all characters), and that of the selected uma's character (the CM Build Analyzer's)
    def char_target(self):
        """(CM, style, outfit) of the character data, None without an uma or CM"""
        cm, style = self.hk_target(); it = self.selected_item() if hasattr(self, 'tree') else None
        return (cm, style, it[1]['card']) if cm and style and it else None

    def char_stats(self):
        """cb.character_stats for the planner's columns, None = show all characters: filter off, no data, or too few players"""
        k = self.char_target() if self.by_char.get() else None; D = cb.saved(*k) if k else None
        if not cb.has_skills(D): return None
        key = (k, D['fetched'])
        if self._char[0] != key: self._char = (key, cb.character_stats(D) if cb.skill_players(D) >= cb.CHAR_PLAYERS else None)
        return self._char[1]

    @staticmethod
    def win_text(x, mean):
        """a win rate and its difference from the average in percentage points, as in the CM Build Analyzer: 32.2% (+1.8)"""
        import builds_tab
        return '' if x is None else builds_tab.versus(x, mean) if mean is not None else builds_tab.pct(x)

    def show_average(self):
        """average win rate of what the planner's win rates are from: the character, or the whole style"""
        cm, style = self.hk_target(); C = self.char_stats(); mean = C['mean'] if C else (self.hk or {}).get('mean'); one = bool(C)
        if mean is None and self.by_char.get() and self.char_target():           # no data of the style, but the character's (too few players for its skills)
            D = cb.saved(*self.char_target()); mean = cb.character_mean(D) if cb.has_skills(D) else None; one = True
        self.avg_win.set('' if mean is None else f"Average win rate {100 * mean:.1f}% ({vc.uma_name(self.char_target()[2]) if one else 'all characters'}, {vc.event_tag(cm)} {dict(vc.STRATEGIES).get(style, style)})")

    def show_hk_state(self):
        """is there saved data for the CM and style, and how much for the character"""
        import sim_tabs
        green, orange, grey = sim_tabs.GREEN, sim_tabs.ORANGE, sim_tabs.GREY; cm, style = self.hk_target(); c = vc.hk_copy(cm, style) if cm and style else None
        self.hk_state.configure(**dict(text='\u25CB Hakuraku data: choose a CM and an uma', fg=grey) if not cm or not style
                                else sim_tabs.data_state(f"{vc.event_tag(cm)} {dict(vc.STRATEGIES).get(style, style)}", c and c['fetched'], vc.hk_stale(cm, style)))
        self.show_average(); k = self.char_target()
        if not k: self.char_state.configure(text='', fg=grey); return
        D = cb.saved(*k); name = vc.uma_name(k[2]); n = cb.skill_players(D) if cb.has_skills(D) else None; on = self.by_char.get()
        if n is None: text, col = f'\u25CB {name}: no saved data' + (', press Import Hakuraku. All characters shown.' if on else ''), grey
        else:
            old = cb.stale(*k); text = f"\u25CF {name}: {n:,} players, {len(D['builds']):,} umas" + (f' ({vc.HK_OLD})' if old else ''); col = grey if not on else orange if old else green
            if n < cb.CHAR_PLAYERS:
                mean = cb.character_mean(D); text = f'\u25CF {name}: {n:,} players' + (f', average win rate {100 * mean:.1f}%' if mean is not None else '')
                text += f' - too few for skill win rates (needs {cb.CHAR_PLAYERS})' + (': all characters shown' if on else ''); col = orange if on else grey
        self.char_state.configure(text=text, fg=col)

    def on_by_char(self):
        self.settings['planner_by_char'] = self.by_char.get(); self.save_settings_file(); self.show()

    @staticmethod
    def set_hk_button(b, cm, style):
        k = bool(cm and style); b.look(f'{vc.event_tag(cm)} {dict(vc.STRATEGIES).get(style, style)}', k and not vc.hk_copy(cm, style), k and vc.hk_stale(cm, style))

    def hk_tick(self):
        self.update_hk_buttons(); self.after(600000, self.hk_tick)      # a copy can get old while the app is open

    def hk_downloaded(self, cm, style, run_analyzer=True):
        """a new copy of a CM / style was saved: show it in the planner, and in the analyzer if it shows that CM / style"""
        if self.reload_hk(): self.fill_plan()
        an = getattr(self, 'analyzer_tab', None)
        if run_analyzer and an and an.matches(cm, style) and not an.running: an.run()

    def show_note(self):
        """the note about the data shown: grey, orange when data that the coefficients need is missing"""
        import sim_tabs
        self.coef_note.set(self.hk_note()); self.coef_label.configure(foreground=sim_tabs.ORANGE if not self.hk and self.coef_mode_key() in autobuild.NEEDS_HK else '#555555')

    def hk_note(self):
        """which data the planner shows, and what its coefficients are"""
        h, m = self.hk, self.coef_mode_key(); sname = lambda c: next((n for x, n in vc.STRATEGIES if x == c), c); parts = []
        if h:
            when = time.strftime('%Y-%m-%d %H:%M', time.localtime(h['fetched'])) if h.get('fetched') else '?'
            parts.append(f"Hakuraku UmaLogs {h.get('label')}, {sname(h.get('style'))} (copy from {when}): activation and win rates (can be inaccurate).")
        if hasattr(self, 'tree') and self.char_stats():
            parts.append(f"Usage and win rates: only {vc.uma_name(self.char_target()[2])}, win rates of having the skill (whether it activates isn't known per character). Activation rates: all characters.")
        elif h and self.by_char.get() and hasattr(self, 'tree') and self.char_target(): parts.append('Filter by character changes nothing here: no data or too few players of this character, so everything is of all characters.')
        if not h and m in autobuild.NEEDS_HK: parts.append('Hakuraku has no League of Heroes data yet: the coefficients are 1.' if self.kind.get() == 'LOH' else 'No Hakuraku data for this CM and style yet (press Import Hakuraku): the coefficients are 1.')
        parts.append({'manual': 'Coefficients: manual.', 'ratio': 'Coefficients = Hakuraku / umalator activation rate, at most 1.', 'uma': 'Coefficients = umalator activation rate.',
                      'rate': 'Coefficients = Hakuraku activation rate.', 'root': 'Coefficients = square root of the Hakuraku activation rate.',
                      'win': '*Coefficients = Hakuraku / umalator activation rate, at most 1 (+ L/SP added for the win rate without the skill).'}[m] if h or m in ('manual', 'uma') else '')
        it = self.selected_item() if hasattr(self, 'tree') and hasattr(self, 'win_rates') else None
        if m == 'win' and it:
            cm, style = self.hk_target(); D = cm and style and cb.saved(cm, style, it[1]['card']); e = self.lsp_est.get(self.plan_key(it[1]))
            if not cb.has_skills(D): parts.append('No win rates for this uma, style and CM yet: choose the option again or press Calculate L/SP to read them.')
            else:
                small = min(len(D['teams']), len(D['builds'])) < cb.SMALL
                parts.append(f"Win rates: {len(D['teams']):,} teams{' - SMALL SAMPLE' if small else ''}.")
                if it[0] != 'career': parts.append('Nothing is added for a finished uma (no L/SP estimate): use Create test build.')
                elif not e: parts.append('No L/SP estimate for this build yet: choose the option again or press Calculate L/SP.')
                else: parts.append(f"Estimated L/SP of the build: {e['lsp']:.4f}" + ('.' if e['state'] == self.build_state(it[1]) else ' (the build, race or settings have changed since: calculate again).'))
        return ' '.join(x for x in parts if x)

    COEF_MODES = {'manual': 'Manual', **autobuild.MODES}
    AB_MODES = {**autobuild.MODES, 'off': "Don't use activation rates"}

    def coef_mode_key(self):
        return next((k for k, v in self.COEF_MODES.items() if v == self.coef_mode.get()), 'ratio')

    def ab_mode(self):
        """auto build / L/SP estimate: a key of autobuild.MODES, or 'off'"""
        return next((k for k, v in self.AB_MODES.items() if v == self.ab_mode_var.get()), 'ratio')

    def set_manual(self):
        """a coefficient was typed or reset: the menu goes back to Manual"""
        if self.coef_mode_key() != 'manual':
            self.coef_mode.set(self.COEF_MODES['manual']); self.settings['coef_mode'] = 'manual'; self.save_settings_file()

    # ---- activation rate methods (autobuild.Weights)
    def on_ab_mode(self):
        old = self.settings.get('ab_mode', 'ratio'); self.settings['ab_mode'] = self.ab_mode(); self.save_settings_file()
        if self.ab_mode() == 'win': self.prepare_win(self.ab_info, lambda: self.set_ab_mode(old if old != 'win' else 'ratio'))

    def set_ab_mode(self, m):
        self.ab_mode_var.set(self.AB_MODES[m]); self.settings['ab_mode'] = m; self.save_settings_file()

    def on_coef_mode(self):
        old = self.settings.get('coef_mode', 'ratio'); m = self.settings['coef_mode'] = self.coef_mode_key(); self.save_settings_file(); self.show()
        if m == 'win': self.prepare_win(self.lsp_info, lambda: self.set_coef_mode(old if old != 'win' else 'ratio'))
        elif m in autobuild.NEEDS_HK and not self.hk:
            messagebox.showinfo('Coefficients', 'There is no Hakuraku data for this CM and style yet: press Import Hakuraku. '
                                'The coefficients follow the activation rates once it is there.', parent=self)

    def set_coef_mode(self, m):
        self.coef_mode.set(self.COEF_MODES[m]); self.settings['coef_mode'] = m; self.save_settings_file(); self.show()

    def background(self, work, done, failed, info):
        """work(log) in the background, its log lines in info; then done(result) or failed(exception) in the window's thread"""
        q = queue.Queue()
        def go():
            try: q.put(('done', work(lambda m: q.put(('log', m)))))
            except Exception as e: q.put(('error', e))
        threading.Thread(target=go, daemon=True).start()
        def poll():
            try:
                while True:
                    k, v = q.get_nowait()
                    if k == 'log': info.set(v); continue
                    info.set(''); (done if k == 'done' else failed)(v); return
            except queue.Empty: pass
            self.after(200, poll)
        self.after(100, poll)

    def special(self, cm, style, card, log):
        """autobuild.rules of an uma, style and CM; their CM Build Analyzer data is read if there is none (not for the window's thread)"""
        if not cm or style not in autobuild.FRONT: return set()
        D = cb.saved(cm, style, card)
        if not cb.has_skills(D):
            try: D = cb.download(cm, style, card, log=log); self.small_due = cb.small_sample(D)
            except (OSError, ValueError, LookupError) as e: log(f'Special rules for front runners not checked ({e})'); return set()
        return autobuild.rules(D)

    @staticmethod
    def get_weights(mode, cm, style, card, sids, log):
        """(may download: not for the window's thread) -> (Weights, where the rates are from, warning about a small sample or '')"""
        if mode not in autobuild.NEEDS_HK: return autobuild.Weights(mode), 'umalator activation rates' if mode == 'uma' else 'no activation rates', ''
        h = vc.umalog_skill_data(cm, style, log=log); sname = next((n for c, n in vc.STRATEGIES if c == style), style)
        src = f"{autobuild.MODES[mode]}, UmaLogs {h['label']}, {sname}"
        if mode != 'win': return autobuild.Weights(mode, h['rates']), src, ''
        D = cb.saved(cm, style, card); warn = ''
        if not cb.has_skills(D):                       # none yet (or saved by an older version, without skills); a copy with them is never updated here
            D = cb.download(cm, style, card, log=log); warn = cb.small_sample(D)
        log('Win rates without each skill...')
        return autobuild.Weights('win', h['rates'], cb.without_skill(D, sids)), f"{src}, {len(D['teams']):,} teams", warn

    def weights_failed(self, mode, e, title, without=None):
        """tell why the rates couldn't be read; without: what to do instead, asked for the methods that can be left out"""
        no = f'{autobuild.MODES["win"]} is unavailable for CMs with no UmaLog.\n\n{e}' if isinstance(e, vc.NoUmaLog) else f'No win rates for this uma, style and CM:\n{e}'
        if str(e) == 'Cancelled': return
        if mode == 'win' and isinstance(e, LookupError): messagebox.showinfo(title, no, parent=self); return
        why = str(e) if isinstance(e, LookupError) else f'Could not read hakuraku.moe UmaLogs ({e}).'
        if without is None or mode == 'win': messagebox.showerror(title, why, parent=self)
        elif messagebox.askyesno(title, f'{why}\n\nGo on without activation rates?', parent=self): without()

    def build_state(self, rec, prec=None):
        """what an L/SP estimate is valid for: the uma with its ticks and SP, CM, race and settings (new Hakuraku data: import_hk)"""
        key = self.plan_key(rec); d, s = vc.course_aptitudes(self.race()['courseId']); prec = prec or self.prec(rec); cm, _ = self.hk_target()
        u = vc.to_umalator(prec, d, s, int(self.mood.get()))
        return json.dumps([u, sorted(str(x) for x in self.plans.get(key, [])), bool(self.plans.get('_fast|' + key)), rec.get('skill_points'), rec.get('hints'),
                           self.race(), self.sim_opts(), cm], sort_keys=True)

    def builder(self, rec, prec, weights, S, log):
        """autobuild.Builder for the uma as it is in the window, simulating in the browser session S. Call in the window's thread (it reads the menus)"""
        race = self.race(); d, s = vc.course_aptitudes(race['courseId'])
        mood, op = int(self.mood.get()), self.sim_opts()
        return autobuild.Builder(prec, rec.get('skill_points') or 0, bool(self.plans.get('_fast|' + self.plan_key(rec), False)), race, d, s, mood, op, weights,
                                 lambda url, what: (log(f'{what}...'), self.chart(S[0], url))[1], log=log,
                                 stamina=autobuild.stamina_rates(lambda *j: self.chart(S[0], j[1], j), prec, race, d, s, mood, op, log, self.kachi_later))

    def prepare_win(self, info, revert):
        """win rate method chosen: read the uma's win rates (only if there are none), and estimate the build's L/SP if that wasn't done; revert() if it can't be used"""
        it = self.selected_item(); cm, style = self.hk_target()
        if not it or not cm or not style:
            messagebox.showinfo('Win rates', 'Select an uma and a CM number first: the win rates are for an uma, style and CM.', parent=self); revert(); return
        if self.no_stats(it, 'Win rates'): revert(); return
        if self.lsp_running: messagebox.showinfo('Win rates', 'Wait for the calculation that is running, then choose this again.', parent=self); revert(); return
        rec = it[1]; key = self.plan_key(rec); est = self.est_job(rec) if it[0] == 'career' and vc.in_umalator(self.race()['courseId']) else None
        self.lsp_running = True; self.lsp_buttons()
        def work(log):
            W, _, warn = self.get_weights('win', cm, style, rec['card'], [], log)
            e = err = None
            if est:
                try: e = est(W, log)
                except Exception as x: err = x                       # the win rates are there: keep the choice
            return warn, e, err
        def done(r):
            warn, e, err = r; self.lsp_running = False
            if e: self.lsp_est[key] = e
            self.hk_downloaded(cm, style, run_analyzer=False); self.show()
            if warn: messagebox.showwarning('Small sample', warn, parent=self)
            if err and str(err) != 'Cancelled': messagebox.showerror('L/SP', f'Could not estimate the L/SP of the build:\n{err}', parent=self)
        def failed(e): self.lsp_running = False; self.lsp_buttons(); self.weights_failed('win', e, 'Win rates'); revert()
        self.background(work, done, failed, info)

    def est_job(self, rec):
        """L/SP estimate of the uma with its ticks -> job(weights, log, open browser session or None) for a background thread, None if there is one already"""
        key = self.plan_key(rec); state = self.build_state(rec); S = [None]; (cm, style) = self.hk_target(); ticks = [str(x) for x in self.plans.get(key, [])]
        if (self.lsp_est.get(key) or {}).get('state') == state: return None
        say = [lambda m: None]; b = self.builder(rec, self.prec(rec), None, S, lambda m: say[0]('L/SP estimate: ' + m))
        def job(W, log, session=None):
            import umalator_site
            say[0] = log; b.weights = W.plain(); b.on = self.special(cm, style, rec['card'], log)
            def go(): r = autobuild.estimate_lsp(b, ticks); return dict(r, state=state) if r['lsp'] is not None else None
            if session: S[0] = session; return go()
            with umalator_site.Session(log=log) as S[0]: return go()
        return job

    def builds_downloaded(self):
        """CM Build Analyzer data was read"""
        if self.coef_mode_key() == 'win': self.show()

    def recommended_now(self, rec, planned, fast):
        """{skill id: 'recommended combo' / 'recommended'} from the saved CM Build Analyzer data (never downloads); they count with coefficient 1"""
        cm, style = self.hk_target(); D = cb.saved(cm, style, rec['card']) if cm and style in autobuild.FRONT else None
        return {x: what for what, sids in autobuild.recommended(rec, planned, fast, autobuild.rules(D)) for x in sids} if D else {}

    def plan_weights(self, rec, sids):
        """Weights of the planner's coefficients menu for these skills, None = Manual"""
        m = self.coef_mode_key()
        if m == 'manual': return None
        rates = (self.hk or {}).get('rates'); win = None
        if m == 'win':
            cm, style = self.hk_target(); D = cb.saved(cm, style, rec['card']) if cm and style else None
            if cb.has_skills(D):
                k = (cm, style, rec['card'])
                if self.win_rates.get(k, (0,))[0] != D['fetched']: self.win_rates[k] = (D['fetched'], {}, set())
                _, win, known = self.win_rates[k]; new = {str(x) for x in sids} - known
                if new: win.update(cb.without_skill(D, new)); known |= new
        return autobuild.Weights(m, rates, win, (self.lsp_est.get(self.plan_key(rec)) or {}).get('lsp'))

    def weighted(self, W, sid, r, cost):
        """L/SP of a skill's result with its coefficient"""
        return r['mean'] / cost * (self.coef(sid) if W is None else W.coef(sid, r.get('act'))) + (W.bonus(sid) if W else 0)

    def coef_text(self, W, sid, r):
        """the Coef column: 0.85, or *0.85 (+0.0012 L/SP) with win rates; '-' = needs a run (the umalator's activation rate)"""
        if W is None: return f'{self.coef(sid):g}'
        act = (r or {}).get('act'); t = '-' if act is None and W.mode in ('ratio', 'win', 'uma') else f'{W.coef(sid, act):.3g}'
        return t if W.mode != 'win' else f'*{t} ({round(W.bonus(sid), 4) + 0.0:+.4f} L/SP)' if W.lsp and W.of(W.win, sid) is not None else f'*{t}'

    @staticmethod
    def rate_cols(hk, r):
        """the Hakuraku columns with the umalator's activation rate after hakuraku's"""
        act = (r or {}).get('act'); return hk[:1] + (f'{100 * act:.1f}%' if act is not None else '',) + hk[1:]

    def act_rate(self, sid):
        """imported activation rate of a skill (an evolved skill: its gold skill's), or None"""
        return autobuild.Weights.of(self.hk['rates'], sid) if self.hk else None

    def hk_cols(self, sids):
        """per row: activation rate, usage and adjusted win rate of that version, then win rates (gold, ◎, ○ / white, not activated, not bought) on the top row of each group"""
        out = {}
        C = self.char_stats()
        if C: return self.char_cols(sids, C)
        if not self.hk: return {s: ('',) * 8 for s in sids}
        key_of, win = self.hk.get('key_of') or {}, self.hk.get('win') or {}
        rank = {'gold': 3, 'dbl': 2, 'single': 1}
        top = {}
        for s_ in sids:
            k = key_of.get(str(s_)) or key_of.get(vc.evolved_of().get(str(s_), ''))
            if k and (k not in top or rank[vc.win_kind(s_)] > rank[vc.win_kind(top[k])]): top[k] = s_
        pct = lambda x: f'{100 * x:.1f}%' if x is not None else ''; win_ = lambda x: self.win_text(x, self.hk.get('mean'))
        for s_ in sids:
            r = self.act_rate(s_); k = key_of.get(str(s_)) or key_of.get(vc.evolved_of().get(str(s_), ''))
            w = win.get(k) or {} if k and top.get(k) == s_ else {}
            u = (self.hk.get('usage') or {}).get(str(s_))
            out[s_] = (pct(r), f'{100 * u:.2f}%' if u is not None else '', win_((self.hk.get('adj') or {}).get(str(s_)))) + tuple(win_(w.get(x)) for x in ('gold', 'dbl', 'single', 'inactive', 'none'))
        return out

    def char_cols(self, sids, C):
        """hk_cols of one character: win rates of having a version instead of activating it, so 'not activated' stays empty"""
        rank = {'gold': 3, 'dbl': 2, 'single': 1}; top = {}; group = {s: cb.skill_group(s) for s in sids}; pct = lambda x: f'{100 * x:.1f}%' if x is not None else ''; win_ = lambda x: self.win_text(x, C['mean'])
        for s in sids:
            g = group[s]
            if not vc.is_negative(s) and (g not in top or rank[vc.win_kind(s)] > rank[vc.win_kind(top[g])]): top[g] = s
        out = {}
        for s in sids:
            first = top.get(group[s]) == s; w = C['win'].get(group[s], {}) if first else {}; u = C['usage'].get(str(s))
            out[s] = (pct(self.act_rate(s)), f'{100 * u:.2f}%' if u is not None else '', win_(C['own'].get(str(s))), *(win_(w.get(x)) for x in ('gold', 'dbl', 'single')), '',
                      win_(C['none'].get(group[s])) if first else '')
        return out

    def import_hk(self):
        """hakuraku.moe UmaLogs data for the selected CM and the planner's style (activation and win rates), and with Filter by character that of the
        uma's character; copies are kept in output\\hakuraku and used from then on. Only what is missing or old is downloaded, unless asked to read it all again"""
        cm, style = self.hk_target()
        if not cm: messagebox.showinfo('Import Hakuraku', 'Choose a CM number first.'); return
        if not style: messagebox.showinfo('Import Hakuraku', 'Select an uma or choose a style first.'); return
        sname = dict(vc.STRATEGIES).get(style, style); k = self.char_target() if self.by_char.get() else None; D = cb.saved(*k) if k else None; c = vc.hk_copy(cm, style)
        due = lambda t: not vc.hk_recent(t) and not vc.cm_ended(cm)              # (the data of a CM that is over doesn't change any more)
        rates = not c or due(c['fetched']); char = bool(k) and (not cb.has_skills(D) or due(D['fetched'])); what = f'{vc.event_tag(cm)}, {sname}'
        if not rates and not char:
            when = lambda t: time.strftime('%Y-%m-%d %H:%M', time.localtime(t))
            if not messagebox.askyesno('Import Hakuraku', f"There is saved data for {what} already:\n\nAll characters: {when(c['fetched'])}" + (f"\n{vc.uma_name(k[2])}: {when(D['fetched'])}" if k else '')
                                       + '\n\nDownload it again?\n\nYes = download again and replace the saved data\nNo = use the saved data', default='no', parent=self):
                self.show(); self.status.set(f'Using the saved Hakuraku data of {what}.'); return
            rates, char = True, bool(k)
        elif rates and not messagebox.askokcancel('Import Hakuraku', f'Download the activation and win rates of {what} style' + (f' and the data of {vc.uma_name(k[2])}' if char else '') + ' from '
                                                  f'hakuraku.moe UmaLogs? (A copy is kept, so this is only needed again to update it.)\n\nWarning: {self.COEF_WARNING}', icon='warning', parent=self): return
        self.hk_btn.enable(False)
        def work(log):
            errs = []
            if rates: vc.hk_data(cm, style, log=log, refresh=True)
            if char:
                try: cb.download(*k, log=log)
                except Exception as e: errs.append((e, k[2]))            # (the style's data is saved already)
            return errs
        def done(errs):
            self.hk_btn.enable(True)
            if rates: self.lsp_est.clear(); self.hk_downloaded(cm, style)            # (other activation rates)
            self.show()
            for e, card in errs: messagebox.showinfo('Import Hakuraku', f'No data for {vc.uma_name(card)}:\n{e}', parent=self)
        def failed(e):
            self.hk_btn.enable(True); self.show()
            if isinstance(e, LookupError): messagebox.showinfo('Import Hakuraku', str(e), parent=self)
            else: messagebox.showerror('Import Hakuraku', f'Could not read hakuraku.moe UmaLogs:\n{e}', parent=self)
        self.background(work, done, failed, self.lsp_info)

    def reset_coefs(self):
        if not self.coefs and self.coef_mode_key() == 'manual': return
        if not messagebox.askyesno('Reset coefficients', f'Set the typed coefficients ({len(self.coefs)} skills) back to 1 and the menu to Manual?', parent=self): return
        self.coefs = {}; self.save_coefs(); self.set_manual(); self.show_note(); self.show()

    def save_coefs(self):
        os.makedirs(os.path.dirname(self.COEF_FILE), exist_ok=True)
        with open(self.COEF_FILE + '.tmp', 'w', encoding='utf-8') as f: json.dump(self.coefs, f, indent=1)
        os.replace(self.COEF_FILE + '.tmp', self.COEF_FILE)

    def edit_coef(self, sid):
        name = vc.skills_db().get(sid, (sid,))[0]
        W = None; auto = self.coef_mode_key() != 'manual'; rec = (self.selected_item() or (0, {}))[1]; res = (self.lsp.get(self.plan_key(rec)) or {}).get('res') or {}
        if auto:                                                    # the coefficients shown now stay, except the one typed
            sids = self.ptree.get_children(); W = self.plan_weights(rec, sids); shown = {x: round(W.coef(x, (res.get(x) or {}).get('act')), 3) for x in sids}
        v = simpledialog.askstring('Coefficient', f'Coefficient for {name}\n(multiplies its L/SP; e.g. 0.5 = half as useful; empty = 1)' + ('\nThe menu goes to Manual; the other skills listed keep the coefficients shown (without win rates).' if auto else '') + ':',
                                   initialvalue=f'{shown[sid] if auto else self.coef(sid):g}', parent=self)
        if v is None: return
        try: x = float(v.strip().replace(',', '.')) if v.strip() else 1.0
        except ValueError: messagebox.showerror('Coefficient', 'Enter a number such as 0.5 or 1.'); return
        for k, y in {**(shown if auto else {}), sid: x}.items():
            if y == 1: self.coefs.pop(k, None)
            else: self.coefs[k] = y
        self.save_coefs(); self.set_manual(); self.show_note(); self.show()

    # ---- finished veterans: each skill's value = distance lost without it
    def veteran_hints(self, rec, path):
        log = vc.career_log_for(rec, path)
        return (vc.purchase_hints(log), log) if log else ({}, None)

    def fill_values(self, item):
        kind, rec, path = item
        if rec.get('parent'):
            self.lsp_btn.configure(state='disabled'); self.lsp_info.set(''); self.plan_info.set('A saved parent: only its sparks and wins are known. See the Inheritance tab.'); return
        self.lsp_btn.configure(text='Calculate skill values (L lost without each)')
        hints, log = self.veteran_hints(rec, path)
        db = vc.skills_db(); key = self.plan_key(rec)
        d, s = vc.course_aptitudes(self.race()['courseId'])
        skills = vc.to_umalator(rec, d, s, int(self.mood.get()))['skills']
        r = self.lsp.get(key) if (self.lsp.get(key) or {}).get('mode') == 'removal' else None
        res = r['res'] if r else None
        def lsp_of(sid):
            c = vc.owned_value_cost(rec, sid, hints)
            return self.weighted(W, sid, res[sid], c) if res and sid in res and c else None
        rows = list(skills); W = self.plan_weights(rec, rows)
        if res is not None and self.sort_lsp.get():
            rows.sort(key=lambda x: (lsp_of(x) is None, -(lsp_of(x) or 0), -(res.get(x, {}).get('mean') or 0)))
        # the uma's own unique skill (no SP cost) always comes first
        rows.sort(key=lambda x: not (x in db and db[x][2] in (3, 4, 5) and vc.owned_value_cost(rec, x, hints) is None))
        evo = vc.evolved_of(); hkc = self.hk_cols(list(rows))
        for sid in rows:
            if sid not in db: continue
            name, g, rar = db[sid]
            tag = 'evo' if sid in evo else 'gold' if rar == 2 else 'debuff' if vc.is_negative(sid) else None
            label = name + (' (evolved)' if sid in evo else ' (gold)' if rar == 2 else ' (unique)' if rar in (3, 4, 5) else
                            ' (debuff)' if vc.is_negative(sid) else '')
            k2 = (db[evo.get(sid, sid)][1], db[evo.get(sid, sid)][2])
            lv = hints.get(k2, '') if log else ''
            c = vc.owned_value_cost(rec, sid, hints); st = vc.owned_step_cost(rec, sid, hints)
            cost = '' if c is None else f'{c}  (+{st})' if st is not None and st != c else c    # SP of this step alone
            if res is None: ln, ls = '', ''
            elif sid in res:
                ln = f"{res[sid]['mean']:.2f}"; x = lsp_of(sid); ls = f'{x:.4f}' if x is not None else ''
            else: ln, ls = '' if vc.in_sim(sid) else 'not in umalator', ''
            r1 = (res or {}).get(sid)
            self.ptree.insert('', 'end', iid=sid, image=self.skill_icon(sid), values=('', label, lv, cost, ln, ls, self.coef_text(W, sid, r1)) + self.rate_cols(hkc[sid], r1),
                              tags=(tag,) if tag else ())
        total = sum(vc.owned_value_cost(rec, x, hints) or 0 for x in skills)
        base = vc.total_base_sp(rec)
        self.sp_text.set(f'Skill SP: {total} SP spent   /   {base} SP value' if log else
                         f'Skill SP: {base} SP value   (SP spent unknown - no career log for the hint discounts)')
        self.sp_label.configure(fg='black')
        src = (f'Hint levels at purchase from the career log ({os.path.basename(log)}).' if log else
               'No career log for this uma: SP = base cost (no hint discount).')
        self.plan_info.set('Finished uma: each skill\'s value = distance lost if that skill were removed (one umalator compare per skill, several at a time, same seed). '
                           'SP = what the skill cost, its white / ○ skill included. ' + src +
                           ' To tick skills, get the L/SP of the skills it could learn or auto build, press "Create test build" (bottom bar) and use the test build.')
        if r:
            fresh = r.get('key') == self.lsp_key(rec)
            self.lsp_info.set(f"Skill values from the umalator ({r.get('when', '')})." if fresh else
                              f"Skill values from {r.get('when', '')}: the race, settings or mood have changed since - calculate again.")
        else:
            self.lsp_info.set('Press "Calculate skill values" to simulate each skill being removed (usually 5 to 15 seconds).')

    def calc_removal(self, item):
        """each bought skill gets one umalator compare: the uma vs the uma without that skill (why not the Skill table: vc.removal_link)"""
        kind, rec, path = item
        if self.no_stats(item, 'L/SP') or not self.check_course(): return
        race = self.race(); d, s = vc.course_aptitudes(race['courseId']); op = self.sim_opts()
        url, sids = vc.removal_link(self.prec(rec), race, d, s, int(self.mood.get()), op)
        if not sids: return
        key = self.plan_key(rec); lkey = self.lsp_key(rec)
        self.lsp_running = True; self.lsp_buttons()
        def work():
            try:
                import umalator_site
                with umalator_site.Session(log=lambda m: self.lsp_q.put(('log', m))) as S: out = S.removals(url, sids)
                res = {}
                for sid in sids:
                    xs = sorted(out[sid]['results']); n = len(xs)
                    # negative = uma 1 (all skills) faster: the distance lost without the skill is -diff
                    res[sid] = dict(mean=-sum(xs) / n, median=-(xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2),
                                    min=-xs[-1], max=-xs[0], act=out[sid]['act'])
                self.lsp_q.put(('done', (key, lkey, res, 'removal')))
            except Exception as e:
                self.lsp_q.put(('error', str(e)))
        threading.Thread(target=work, daemon=True).start()
        self.after(300, self.lsp_poll)

    def calc_lsp(self, with_ticked=False):
        rec = self.sel_career()
        if not rec and not with_ticked and not self.lsp_running and self.selected_item():
            self.calc_removal(self.selected_item()); return
        if not rec and with_ticked and not self.lsp_running: self.need_career('Recalculating with ticked skills'); return
        if not rec or self.lsp_running: return
        ticked = [str(x) for x in self.plans.get(self.plan_key(rec), [])] if with_ticked else None
        if with_ticked and not ticked:
            messagebox.showinfo('L/SP', 'Tick some skills first: they are counted as bought and the rest are tested on top.'); return
        if with_ticked: rec = vc.assume_bought(rec, ticked)
        race = self.race()
        if not vc.in_umalator(race['courseId']):
            messagebox.showwarning('Course not in umalator', 'The umalator does not have this course yet.'); return
        skills = [x[0] for x in vc.buyable(rec) if x[3] != 'debuff']
        key = self.plan_key(rec)
        if not with_ticked: skills += [x for x in self.plans.get(key, []) if x not in skills and not vc.is_negative(x)]
        d, s = vc.course_aptitudes(race['courseId'])
        url = vc.chart_link(self.prec(rec), race, skills, d, s, int(self.mood.get()), self.sim_opts())
        lkey = self.lsp_key(rec); est = None; cm, style = self.hk_target(); win = self.coef_mode_key() == 'win' and bool(cm)
        if win: est = self.est_job(self.sel_career()); card = rec['card']; have = cb.has_skills(cb.saved(cm, style, card))
        self.lsp_running = True; self.lsp_buttons()
        def work():
            try:
                import umalator_site
                log = lambda m: self.lsp_q.put(('log', m)); W = None; self.special(cm, style, rec['card'], log)
                if est or win and not have:
                    try: W, _, warn = self.get_weights('win', cm, style, card, [], log); self.lsp_q.put(('warn', warn))
                    except Exception as e: self.lsp_q.put(('rates', e))
                with umalator_site.Session(log=log) as S:
                    res = self.chart(S, url)
                    if W and est: self.lsp_q.put(('est', (key, est(W, log, S))))
                self.lsp_q.put(('done', (key, lkey, res, ticked)))
            except Exception as e:
                self.lsp_q.put(('error', str(e)))
        threading.Thread(target=work, daemon=True).start()
        self.after(300, self.lsp_poll)

    def lsp_poll(self):
        try:
            while True:
                kind, val = self.lsp_q.get_nowait()
                if kind == 'log': self.lsp_info.set(val)
                elif kind == 'est':
                    if val[1]: self.lsp_est[val[0]] = val[1]
                elif kind == 'warn':
                    if val: messagebox.showwarning('Small sample', val, parent=self)
                elif kind == 'rates': self.weights_failed('win', val, 'Win rates'); self.set_coef_mode('ratio')
                elif kind == 'error':
                    self.lsp_running = False; self.lsp_buttons()
                    if val == 'Cancelled': self.lsp_info.set('Cancelled.'); return
                    self.lsp_info.set(''); messagebox.showerror('L/SP', f'Could not get results from the umalator:\n{val}'); return
                else:
                    key, lkey, res, ticked = val
                    when = datetime.datetime.now().strftime('%H:%M')
                    self.lsp[key] = (dict(key=lkey, res=res, mode='removal', when=when) if ticked == 'removal' else
                                     dict(key=lkey, res=res, ticked=ticked, when=when))
                    try:
                        os.makedirs(os.path.dirname(self.LSP_FILE), exist_ok=True)
                        with open(self.LSP_FILE + '.tmp', 'w', encoding='utf-8') as f: json.dump(self.saved_only(self.lsp), f)
                        os.replace(self.LSP_FILE + '.tmp', self.LSP_FILE)
                    except Exception: pass
                    self.lsp_running = False; self.lsp_buttons(); self.sort_lsp.set(True); self.show(); return
        except queue.Empty:
            pass
        self.after(300, self.lsp_poll)

    def toggle_plan(self, ev):
        rec = self.sel_career(); sid = self.ptree.identify_row(ev.y)
        if sid and self.ptree.identify_column(ev.x) == '#7': self.edit_coef(sid); return     # Coef column: edit, don't tick
        if not rec and sid: self.need_career('Ticking skills', popup=False); return
        if not rec or not sid: return
        key = self.plan_key(rec); planned = [str(x) for x in self.plans.get(key, [])]
        self.plans[key] = vc.toggle_planned(rec, planned, sid); self.save_plans(); self.show()

    def on_fast(self):
        rec = self.sel_career()
        if not rec: self.fast.set(False); self.need_career('Fast Learner'); return
        self.plans['_fast|' + self.plan_key(rec)] = bool(self.fast.get()); self.save_plans(); self.show()

    def clear_plan(self):
        rec = self.sel_career()
        if not rec: self.need_career('Clearing ticks'); return
        self.plans[self.plan_key(rec)] = []; self.save_plans(); self.show()

    def suggest(self, ev=None):
        q = self.add_var.get().lower().strip()
        if len(q) < 2: return
        db = vc.skills_db()
        hits = sorted({f'{n}  [{sid}]' for sid, (n, g, r) in db.items()
                       if q in n.lower() and vc.in_sim(sid) and not sid.startswith('1') and not vc.is_negative(sid)})[:40]
        self.add_box['values'] = hits

    def add_other(self, ev=None):
        rec = self.sel_career(); t = self.add_var.get()
        import re as _re
        m = _re.search(r'\[(\d+)\]\s*$', t)
        if not m:
            self.suggest(); vals = self.add_box['values']
            m = _re.search(r'\[(\d+)\]\s*$', vals[0]) if len(vals) == 1 else None
        if not rec and m: self.need_career('Adding a skill'); return
        if not rec or not m: return
        key = self.plan_key(rec); planned = [str(x) for x in self.plans.get(key, [])]
        if m.group(1) not in planned: planned = vc.toggle_planned(rec, planned, m.group(1))
        self.plans[key] = planned; self.save_plans(); self.add_var.set(''); self.show()

    # ---- careers in progress: re-read when the companion app writes a new turn
    def live_tick(self):
        try:
            self.check_veterans()
            changed = False
            for i, (kind, rec, path) in enumerate(self.items):
                if kind != 'career' or rec.get('mock') or not os.path.exists(path): continue
                m = os.path.getmtime(path)
                if m != rec.get('updated'):
                    new = vc.read_current(path)
                    if new: new['updated'] = m; self.items[i] = (kind, new, path); changed = True
            folder = vc.DEF_COMPANION
            if os.path.isdir(folder):
                known = {p for k, r, p in self.items if k == 'career' and not r.get('mock')}
                cur = vc.current_career(folder); now = {cur} if cur else set()
                if now != known: self.load(); changed = False      # a career started or finished
            if changed:
                keep = self.current(); self.fill(keep); self.show()
        except Exception:
            pass
        self.after(4000, self.live_tick)


if __name__ == '__main__':
    try:                                    # its own icon in the taskbar, not Python's
        import ctypes; ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('UmaMultiTool.App')
    except Exception: pass
    try:
        App().mainloop()
    except Exception:                       # no console: show the problem instead of closing silently
        import traceback
        err = vc.no_home(traceback.format_exc())
        with open(os.path.join(APP, 'error_log.txt'), 'w', encoding='utf-8') as f: f.write(err)
        try:
            r = tk.Tk(); r.withdraw(); messagebox.showerror('Could not start', err[-1500:])
        except Exception:
            pass
