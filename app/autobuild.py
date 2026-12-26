"""Auto build: chooses skills for a career in progress with its skill points, using the alpha123 umalator.

Rounds: one umalator Skill table run (the uma with the skills chosen so far counted as bought) gives each learnable
skill's mean gain in lengths, weighted by the chosen activation rate method (Weights). The best skills by L / SP are
added a few at a time and the table is run again, since skills overlap (two acceleration skills are worth less together
than apart). Once few SP are left (ENDGAME_SP), the remaining SP are spent for the most total length (a small knapsack)
instead of L / SP, so they are not left unspent.

A round ends early, and the table is run again,
  * when a skill with RECOVERY or more HP recovery was bought: recovery is worth a lot until the stamina suffices, then little
  * when a gold / ◎ / evolved skill was wanted while a skill it needs has a higher L / SP: only that one is bought, and the
    higher one has to be worth its extra SP in the next table
Skills already ticked are never removed. × debuff removals are not chosen (the Skill table can't value them).
"""
import json, os

import cm_builds
import uma_multitool as vc

ENDGAME_SP = 400        # below this many SP left: spend for total length, not L / SP
MIN_GAIN = 0.05         # lengths: skills worth less than this are not bought
STEP_SKILLS = 3         # skills added per round in the L / SP phase
STEP_SP_FRACTION = 0.4  # ... and at most this share of the SP left per round (at least one skill)
MAX_ROUNDS = 40
RECOVERY = 150          # HP recovery effect of 1.5 % (skill data: 1 / 100 %)
WIN_CONSTANT = 1.0      # 'win': L / SP added = this x -((win rate without the skill - average) / average) x estimated L / SP of the build

# ways to weight a skill's simulated gain; the first is the default
MODES = {'ratio': 'Hakuraku activation rate / Umalator activation rate',
         'win': 'Hakuraku / Umalator activation rate + win rate when not picked',
         'uma': 'Umalator activation rates', 'rate': 'Hakuraku activation rates', 'root': 'Square root of Hakuraku activation rates'}
NEEDS_HK = ('ratio', 'win', 'rate', 'root')


class Weights:
    """coefficient of a skill's gain, and what is added to its L / SP.
    rates {skill id: hakuraku activation rate}, win {skill id: win rate without it / average - 1}, lsp: L / SP of the current build"""
    def __init__(self, mode='off', rates=None, win=None, lsp=None):
        self.mode, self.rates, self.win, self.lsp = mode, rates or {}, win or {}, lsp

    @staticmethod
    def of(d, sid):
        """a skill's entry; an evolved skill without one: that of the gold skill it evolves from"""
        sid = str(sid); return d[sid] if sid in d else d.get(vc.evolved_of().get(sid))

    def coef(self, sid, act=None):
        """act: the skill's activation rate in the umalator run (None: not known)"""
        if self.mode == 'uma': return 1.0 if act is None else act
        r = self.of(self.rates, sid)
        if r is None or self.mode == 'off': return 1.0
        if self.mode == 'rate': return r
        if self.mode == 'root': return r ** 0.5
        return min(1.0, r / act) if act else 1.0           # mean gain / act = gain when it activates; x the real rate

    def bonus(self, sid):
        """L / SP to add ('win' only)"""
        d = self.of(self.win, sid) if self.mode == 'win' and self.lsp else None
        return -d * WIN_CONSTANT * self.lsp if d is not None else 0.0

    def plain(self):
        """the same without the win rates (for the L / SP estimate they are scaled with)"""
        return Weights('ratio', self.rates) if self.mode == 'win' else self


# skills of Front and Runaway umas the umalator doesn't value rightly (README: "Special rules for some skills")
FRONT = ('Nige', 'Oonige')
DODGE, PARTNERS = '201262', ('200452', '210052')                     # Dodging Danger; Prudent Positioning, Ignited Spirit WIT: they show no gain
LANE = (DODGE, *PARTNERS, '201261', '200451', '210051')              # with their gold versions (evolved ones have effects of their own: valued as usual)
LANE_USAGE, LANE_WIN = 0.25, -0.05                                   # least usage of Dodging Danger, and win rate without it / average - 1
CONCENTRATION = '200431'                                             # its gain is underestimated
CONC_USAGE, CONC_WIN = 0.40, -0.01
_RULES = {}


def rules(D):
    """which special rules hold for an uma, style and CM, from its CM Build Analyzer data -> set of 'lane', 'concentration'"""
    if not cm_builds.has_skills(D) or D['style'] not in FRONT or D['debuff']: return set()
    k = (D['cm'], D['style'], D['card'], D['fetched'])
    if k not in _RULES:
        w = cm_builds.without_skill(D, (DODGE, CONCENTRATION)); r = _RULES[k] = set()
        if w.get(DODGE, 0) <= LANE_WIN and cm_builds.usage(D, DODGE, higher=False) >= LANE_USAGE: r.add('lane')
        if w.get(CONCENTRATION, 0) <= CONC_WIN and cm_builds.usage(D, CONCENTRATION) > CONC_USAGE: r.add('concentration')
    return _RULES[k]


def lane_combo(rec, planned=(), fast=False):
    """the cheapest Dodging Danger + partner for an uma with these ticks; what it has or ticked already is free -> [the two skills] or None"""
    planned = [str(x) for x in planned]; have = vc.owned_ids(vc.assume_bought(rec, planned)); can = have | {x[0] for x in vc.buyable(rec)}; out = []
    for p in PARTNERS:
        if DODGE in can and p in can: out.append((vc.skill_costs(rec, with_all(rec, planned, (DODGE, p)), fast)[1], [DODGE, p]))
    return min(out, key=lambda x: x[0])[1] if out else None


def with_all(rec, planned, sids):
    """ticks with these skills (and what they need)"""
    for x in sids:
        if x not in planned and x not in vc.owned_ids(vc.assume_bought(rec, planned)): planned = vc.toggle_planned(rec, planned, x)
    return planned


def recommended(rec, planned, fast, on):
    """[(name, skills)] the special rules (rules(), on) recommend for the uma, in buying order"""
    out = []
    if 'lane' in on: out.append(('recommended combo', lane_combo(rec, planned, fast) or []))
    if 'concentration' in on and (CONCENTRATION in planned or any(x[0] == CONCENTRATION for x in vc.buyable(rec))): out.append(('recommended', [CONCENTRATION]))
    return [x for x in out if x[1]]


_REC = None


def recovers(sid):
    """the skill gives its uma RECOVERY or more HP"""
    global _REC
    if _REC is None:
        with open(os.path.join(vc.APP, 'data', 'skill_data.json'), encoding='utf-8') as f: d = json.load(f)
        _REC = {k for k, v in d.items() if any(e['type'] == 9 and e['target'] == 1 and e['modifier'] >= RECOVERY
                                               for a in v['alternatives'] for e in a['effects'])}
    return str(sid) in _REC


class Builder:
    def __init__(self, rec, sp_total, fast, race, distance, surface, mood, opts, weights=None, run_chart=None, log=print, stamina=None,
                 endgame_sp=ENDGAME_SP, step_skills=STEP_SKILLS, step_fraction=STEP_SP_FRACTION, min_gain=MIN_GAIN):
        self.rec, self.sp, self.fast = rec, sp_total, fast
        self.race, self.d, self.s, self.mood, self.opts = race, distance, surface, mood, opts
        self.weights, self.run_chart, self.log = weights or Weights(), run_chart, log
        self.endgame_sp, self.step_skills, self.step_fraction, self.min_gain = endgame_sp, step_skills, step_fraction, min_gain
        self.on = set()                               # special rules that hold (rules)
        self.stamina = stamina                       # ticks -> (full spurt rate, survival rate), 0-1; only the L / SP estimate needs it
        self.front = (rec.get('force_strategy') or vc.default_strategy(rec)) in FRONT
        self.db = vc.skills_db(); self.rounds = 0; self.history = []

    def spent(self, planned):
        return vc.skill_costs(self.rec, planned, self.fast)[1]

    def group(self, sid):
        """skills of one group replace each other (an evolved skill: its gold skill's group)"""
        sid = vc.evolved_of().get(str(sid), str(sid)); return self.db[sid][1] if sid in self.db else sid

    def with_skill(self, planned, sid):
        """ticks for adding a skill (its white / ○ skill too) -> (new ticks, SP it adds)"""
        new = vc.toggle_planned(self.rec, planned, sid) if str(sid) not in planned else list(planned)
        return new, self.spent(new) - self.spent(planned)

    def evaluate(self, planned, limit=True):
        """one Skill table run on the uma with these ticks bought -> {sid: (weighted gain, SP to add)}, of the affordable skills
        (limit False: of all), those worth less than min_gain included"""
        base = vc.assume_bought(self.rec, planned); left = self.sp - self.spent(planned); cands = []
        for sid, name, lv, kind in vc.buyable(base):
            if kind == 'debuff' or str(sid) in planned or self.front and str(sid) in LANE: continue        # (LANE: only as a combo)
            new, add = self.with_skill(planned, sid)
            if add <= left or not limit: cands.append((str(sid), add))
        if not cands: return {}
        self.rounds += 1
        res = self.run_chart(vc.chart_link(base, self.race, [c for c, _ in cands], self.d, self.s, self.mood, self.opts),
                             f'round {self.rounds}: {len(cands)} skills, {left} SP left')
        sure = {CONCENTRATION} if self.front and 'concentration' in self.on else ()          # (recommended: coefficient 1)
        return {sid: (res[sid]['mean'] * (1 if sid in sure else self.weights.coef(sid, res[sid].get('act'))) + (0 if sid in sure else self.weights.bonus(sid)) * add, add)
                for sid, add in cands if (res.get(sid) or {}).get('mean') is not None}

    @staticmethod
    def lsp(x): return x[0] / x[1] if x[1] else x[0] * 1e9         # (free: an evolved skill whose gold skill is owned)

    def better_dep(self, planned, sid, table):
        """of the skills this one needs and that aren't bought yet, the one with the best L / SP if that beats the skill's own, or None"""
        need = [x for x in self.with_skill(planned, sid)[0] if x != sid and x not in planned and x in table]
        best = max(need, key=lambda x: self.lsp(table[x]), default=None)
        return best if best and self.lsp(table[best]) > self.lsp(table[sid]) else None

    def pick_lsp(self, planned, table):
        """the best few by L / SP (one per skill group), within this round's SP"""
        cap = max(1, int((self.sp - self.spent(planned)) * self.step_fraction)); chosen, groups, used = [], set(), 0
        for sid in sorted(table, key=lambda x: -self.lsp(table[x])):
            if table[sid][0] < self.min_gain or self.group(sid) in groups or chosen and used + table[sid][1] > cap: continue
            used += table[sid][1]; groups.add(self.group(sid)); chosen.append(sid)
            if len(chosen) >= self.step_skills: break
        return chosen

    def pick_total(self, planned, table):
        """spend the rest for the most total length: knapsack over SP, one skill per group (gains as measured), best L / SP first"""
        left = self.sp - self.spent(planned); by_group = {}
        for sid, (g, add) in table.items():
            if g >= self.min_gain: by_group.setdefault(self.group(sid), []).append((sid, g, add))
        best = {0: (0.0, [])}                       # SP used -> (gain, skills)
        for opts in by_group.values():
            nxt = dict(best)
            for used, (gain, sk) in best.items():
                for sid, g, add in opts:
                    u = used + add
                    if u <= left and (u not in nxt or nxt[u][0] < gain + g): nxt[u] = (gain + g, sk + [sid])
            best = nxt
        return sorted(max(best.values(), key=lambda x: x[0])[1], key=lambda x: -self.lsp(table[x]))

    def buy(self, planned, picks, table):
        """buy the picks in order until the table has to be run again -> (ticks, skills bought, why it stopped or '')"""
        bought = []; name = lambda x: self.db.get(x, (x,))[0]
        for sid in picks:
            dep = self.better_dep(planned, sid, table)
            new, _ = self.with_skill(planned, dep or sid)
            if self.spent(new) > self.sp: continue
            added = [x for x in new if x not in planned]; planned = new; bought.append(dep or sid)
            if dep: return planned, bought, f'{name(dep)} has a higher L/SP than {name(sid)}: bought alone first'
            if any(recovers(x) for x in added): return planned, bought, 'recovery bought'
        return planned, bought, ''

    def start(self, planned):
        """the given ticks, with what the special rules recommend if it is possible and affordable"""
        planned = [str(x) for x in planned]
        for what, sids in recommended(self.rec, planned, self.fast, self.on) if self.front else ():
            new = with_all(self.rec, planned, sids); add = [x for x in new if x not in planned]; cost = self.spent(new) - self.spent(planned)
            if not add or self.spent(new) > self.sp: continue
            self.history.append(dict(round=0, mode=what, left=self.sp - self.spent(planned), chosen=[(x, self.db[x][0]) for x in add], why=what))
            planned = new; self.log(f"{what} bought first: {' + '.join(self.db[x][0] for x in sids)} ({cost} SP)")
        return planned

    def build(self, planned=()):
        """-> ticks (the given ones kept, chosen skills added)"""
        planned = self.start(planned)
        while self.rounds < MAX_ROUNDS:
            planned, bought = self.round(planned)
            if not bought: break
        return planned

    def round(self, planned):
        """one table and what is bought from it -> (ticks, skills bought)"""
        table = self.evaluate(planned); left = self.sp - self.spent(planned); endgame = left < self.endgame_sp
        worth = {x: v for x, v in table.items() if (table.get(self.better_dep(planned, x, table)) or v)[0] >= self.min_gain}    # (neither it nor the better skill it needs)
        planned, bought, why = self.buy(planned, (self.pick_total if endgame else self.pick_lsp)(planned, worth), table)
        if not bought: return planned, []
        names = [self.db.get(c, (c,))[0] for c in bought]
        self.history.append(dict(round=self.rounds, mode='total L' if endgame else 'L/SP', left=left, chosen=list(zip(bought, names)), why=why))
        self.log(f"round {self.rounds} ({'total L' if endgame else 'L/SP'}, {left} SP left): {', '.join(names)}" + (f' ({why})' if why else ''))
        return planned, bought

    def fill_up(self, table, sp):
        """from one table: buy by L / SP until sp SP are used. The next step of a group (gold after its white skill) counts as the
        difference to the step bought. -> [(sid, gain, SP)] in buying order; the last one is the first that doesn't fit"""
        have, out, used = {}, [], 0
        while True:
            steps = []
            for sid, (g, add) in table.items():
                g0, a0 = have.get(self.group(sid), (0, 0))
                if g - g0 >= self.min_gain and add > a0: steps.append(((g - g0) / (add - a0), sid, g - g0, add - a0))
            if not steps: return out
            _, sid, g, add = max(steps); have[self.group(sid)] = table[sid]; out.append((sid, g, add)); used += add
            if used > sp: return out


LSP_RANGE = 200         # the estimate is over about this many SP past the build
ENOUGH_STAMINA = 0.7    # full spurt and survival rate from which one table is enough for it


def estimate_lsp(b, planned):
    """what more skill points are worth to the uma with these ticks. While its full spurt or survival rate is under ENOUGH_STAMINA it is
    built round by round like auto build does (speed and acceleration skills look poor without the stamina to use them); then one Skill table is
    enough: spend the SP left on the skills with the best L / SP and take the ones after them, over about LSP_RANGE SP. See README for the checks.
    -> dict(lsp or None, next [(sid, gain, SP)], added = number of skills the SP went to, spent SP, runs, rates)"""
    start = len(planned); planned = b.start(planned); before = b.rounds; rates = b.stamina(planned) if b.stamina else (1, 1)
    while min(r for r in rates if r is not None) < ENOUGH_STAMINA and b.rounds - before < MAX_ROUNDS:
        new, bought = b.round(planned)
        if not bought: break                                   # SP spent: what comes next is measured on this build
        more = any(recovers(x) for x in new if x not in planned); planned = new
        if more: rates = b.stamina(planned)                    # (only recovery raises them)
    left = max(0, b.sp - b.spent(planned)); used = 0; nxt = []
    for sid, g, sp in b.fill_up(b.evaluate(planned, limit=False), left + LSP_RANGE):
        used += sp
        if used > left: nxt.append((sid, g, sp))
        else: planned, _ = b.with_skill(planned, sid)
    cost = sum(x[2] for x in nxt)
    return dict(lsp=sum(x[1] for x in nxt) / cost if cost else None, next=nxt, added=len(planned) - start, spent=b.spent(planned),
                runs=b.rounds - before, rates=rates)


def stamina_rates(job, rec, race, distance, surface, mood, opts, log=lambda m: None, on_kachi=lambda u: None):
    """-> function for Builder's stamina: (full spurt rate from the umalator, survival rate from Kachi Dev, the only site with one; None if it failed there) of the uma with
    some ticks. job(kind, url, extra): umalator_site.Session.job"""
    off = []                                                 # Kachi Dev failed: not tried again for this estimate
    def rates(ticks):
        u = vc.to_umalator(rec, distance, surface, mood, ticks); n = int(opts['nsamples'])
        r = job('stamina', vc.UMALATOR + 'stamina#' + vc._pack(vc.alpha_state(race, u, None, opts, vc.hint_levels(rec), chartMode='all')), {'n': n})
        spurt = (r['nspurt'] or 0) / len(r['remainingHp'])
        if spurt < ENOUGH_STAMINA: log(f'full spurt rate {100 * spurt:.0f}%: building on until it is {100 * ENOUGH_STAMINA:.0f}%'); return spurt, 0
        if off: return spurt, None
        on_kachi(u); k = job('kachi', vc.kachi_link(race, u, u, opts, mood=mood), {'n': n})
        if k.get('failed'): off.append(1); log('Kachi Dev failed: going on without the survival rate'); return spurt, None
        live = k['stamina']['uma1']['survival'] / 100
        log(f'full spurt rate {100 * spurt:.0f}%, survival rate {100 * live:.0f}%'); return spurt, live
    return rates
