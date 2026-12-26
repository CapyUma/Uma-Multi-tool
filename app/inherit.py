"""Inheritance chances: how likely each spark of an uma's parents and grandparents is to activate.

chance per inspiration event = base chance (spark type, stars) x (1 + affinity / 100), at most 100%
  * base chances: see BASE (the ones hakuraku.moe/veterans uses)
  * affinity: every ancestor has its own. T = the uma being trained, P = parent, Q = the other parent, G = grandparent:
      parent       rel(T,P) + rel(T,P,G1) + rel(T,P,G2) + rel(P,Q) + 3 per G1 won by both P and G1, P and G2, P and Q
      grandparent  rel(T,P,G) + 3 per G1 won by both P and G
    rel = sum of the points of the game's relation groups all of them are in
  * two events roll for sparks: early April of the Classic and of the Senior year (turns 31 and 55). The boosts at the
    start of a career aren't rolled and aren't part of the chances.

Stat gains
  * start of the career: START, fixed per stat spark (game table succession_initial_factor)
  * a spark that activates in an event gets a random level; the level gives stat and max stat together (game table
    succession_factor_effect; stat sparks: level 1..10 = +1, 4, 7 ... 28 and max +1 1 1 2 2 2 3 3 3 4)
  * how likely each level is isn't in the game's files. LEVEL_ODDS are estimates (maximum likelihood) from 19 logged events and 86
    whole careers (2026-12-23): about 50 / 640 / 460 activations of 1 / 2 / 3 star stat sparks. All of them fit the table.

Tables come from the installed game's master.mdb (only read); without it, from data\\succession.json, a copy of them.
    python inherit.py          write that copy again from the game's current tables
"""
import os, sys, json, sqlite3

APP = os.path.dirname(os.path.abspath(__file__))
MDB = os.path.join(os.path.expanduser('~'), 'AppData', 'LocalLow', 'Cygames', 'Umamusume', 'master', 'master.mdb')
COPY = os.path.join(APP, 'data', 'succession.json')

EVENT_TURNS = (31, 55)
POSITIONS = (10, 11, 12, 20, 21, 22)               # parent 1 and its parents, parent 2 and its parents
PARENTS = (10, 20)
POS_NAME = {10: 'Parent 1', 11: 'Grandparent 1-1', 12: 'Grandparent 1-2', 20: 'Parent 2', 21: 'Grandparent 2-1', 22: 'Grandparent 2-2'}
BANDS = (('blue', 'Blue'), ('pink', 'Pink'), ('green', 'Green'), ('white', 'White'))          # always listed in this order
STATS = ('Speed', 'Stamina', 'Power', 'Guts', 'Wit')
# % per star; event sparks (Carnival Bonus) have no known chance
BASE = {'stat': (70, 80, 90), 'apt': (1, 3, 5), 'unique': (5, 10, 15), 'race': (1, 2, 3), 'scenario': (3, 6, 9), 'skill': (3, 6, 9)}
RACE_BONUS = 3
START = {1: (5, 4), 2: (12, 9), 3: (21, 16)}       # stars: (stat, max stat) at the start of a career
_FLAT = {1: (.54, .42, .04), 2: (.33, .49, .18), 3: (.08, .53, .39)}
LEVEL_ODDS = {
    'stat': {1: (.45, .37, .10, .02, .01, .04, .01, 0, 0, 0), 2: (.055, .13, .095, .19, .32, .105, .065, .025, .01, .005),
             3: (.017, .012, .013, .017, .065, .19, .355, .291, .035, .005)},
    'race': _FLAT, 'scenario': _FLAT,                                                       # same odds group in the game
    'unique': {1: (.72, .04, .05, .19), 2: (.315, .275, .165, .245), 3: (.10, .50, .30, .10)},   # 3 stars: few cases
    'skill': {1: (.37, .34, .25, .03, .01), 2: (.15, .24, .40, .11, .10), 3: (.06, .13, .32, .40, .09)}}
# small extra gains without a stat-giving spark: "a skill already acquired" gives stats instead
_EXTRA = {(0, 0): .92, (1, 0): .04, (2, 0): .02, (3, 0): .01, (4, 0): .003, (5, 0): .003, (6, 0): .004}


# ---------- game tables
def _from_mdb():
    c = sqlite3.connect('file:' + MDB.replace('\\', '/').replace('%', '%25').replace('?', '%3f').replace('#', '%23') + '?mode=ro', uri=True, timeout=5)
    try:
        q = lambda s: c.execute(s).fetchall()
        members = {}
        for t, ch in q('select relation_type, chara_id from succession_relation_member'): members.setdefault(str(ch), []).append(t)
        # win titles of one single G1 (race instance 1xxxxx); titles for several races (Triple Crown...) don't count
        g1 = [r[0] for r in q('select id, race_instance_id_1, race_instance_id_2 from single_mode_wins_saddle')
              if 100000 <= r[1] < 200000 and not r[2]]
        text = lambda cat: {str(i): t for i, t in q(f'select "index", text from text_data where category = {cat}')}
        # per G1 title: name, years it can be run in (1 Junior, 2 Classic, 3 Classic or Senior, 4 Senior; None: not in the calendar), month,
        # half (1 early, 2 late), racecourse, distance, ground (1 turf, 2 dirt)
        when = {}
        for i, *x in q('select race_instance_id, race_permission, month, half from single_mode_program order by base_program_id, id'): when.setdefault(i, x)
        races = {str(i): [n, *when.get(r, (None, None, None)), t, d, g] for i, r, n, t, d, g in q(
            'select s.id, s.race_instance_id_1, n.text, t.text, c.distance, c.ground from single_mode_wins_saddle s '
            'join race_instance i on i.id = s.race_instance_id_1 join race r on r.id = i.race_id join race_course_set c on c.id = r.course_set '
            'join text_data n on n.category = 111 and n."index" = s.id join text_data t on t.category = 35 and t."index" = c.race_track_id') if i in set(g1)}
        effects = {}                                         # {spark group: {level: [[target, value]]}}: 1-5 stat, 61-65 max stat, 41 skill hint
        for g, lv, t, v in q('select factor_group_id, effect_id, target_type, value_1 from succession_factor_effect '
                             'where target_type between 1 and 5 or target_type between 61 and 65 or (target_type = 41 and effect_id = 1)'):
            effects.setdefault(str(g), {}).setdefault(str(lv), []).append([t, v])
        return dict(effects=effects, points={str(t): p for t, p in q('select relation_type, relation_point from succession_relation')},
                    members=members, g1=g1, races=races, factors=text(147), charas={k: v for k, v in text(6).items() if k in members})
    finally:
        c.close()


_T = None


def tables():
    """relation points, relation groups per character, G1 win titles, spark names, character names"""
    global _T
    if _T is None:
        d = None
        if os.path.exists(MDB):
            try: d = _from_mdb()
            except sqlite3.Error: d = None                   # being updated by the game, or its layout changed
        if not d or not d['members'] or not d['factors']:
            with open(COPY, encoding='utf-8') as f: d = json.load(f)
        _T = dict(effects={int(g): {int(l): e for l, e in x.items()} for g, x in d['effects'].items()}, points={int(k): v for k, v in d['points'].items()}, members={int(k): set(v) for k, v in d['members'].items()},
                  g1=set(d['g1']), races={int(k): v for k, v in d['races'].items()}, factors={int(k): v for k, v in d['factors'].items()}, charas={int(k): v for k, v in d['charas'].items()})
    return _T


def factor_kind(fid):
    s = str(fid)
    if len(s) == 3: return 'stat'
    if len(s) == 4: return 'apt'
    if len(s) == 8: return 'unique'
    return {'1': 'race', '3': 'scenario', '4': 'event'}.get(s[0], 'skill')


def band(kind):
    return {'stat': 'blue', 'apt': 'pink', 'unique': 'green'}.get(kind, 'white')


def order(key):
    """sort key of a spark (id without its stars) in the game's order: blue, pink, green, white, each by id"""
    return [b for b, _ in BANDS].index(band(factor_kind(key * 100 + 1))), key


def factor_name(fid):
    return tables()['factors'].get(fid) or f'spark {fid}'


def chara(card):
    return card // 100


# ---------- family tree: {position: dict(card, factors [ids], wins [win title ids])}, own sparks and wins under 'self'
def _val(o, name):
    """field of a game client object dump, whatever way it was written (<Name>k__BackingField, _name, name)"""
    low = name[0].lower() + name[1:]
    for k in (f'<{name}>k__BackingField', '_' + low, low, name):
        if k in o: return o[k]


def _list(x):
    """a list, also when dumped as the client's List object ({'_items': [...], '_size': n})"""
    if isinstance(x, dict): x = (x.get('_items') or [])[:x.get('_size')]
    return [i for i in x or [] if i is not None]


def _client_node(o):
    fs = o['factors'] if 'factors' in o else [_val(f, 'FactorId') for f in _list(_val(o, 'FactorDataArray'))]
    ws = o['wins'] if 'wins' in o else _val(o, 'WinSaddleIdArray')
    return dict(card=_val(o, 'CardId'), factors=list(fs or []), wins=list(ws or []))


def _client_lineage(o):
    return {_val(x, 'PositionId'): _client_node(x) for x in _list(o.get('lineage') or _val(o, 'SuccessionCharaList'))}


def tree_saved(x):
    """veterans.json entry"""
    up = {}                                             # sparks raised after the career: {(position, spark): new spark}
    for e in x.get('factor_extend_array') or []:
        try: up[(e['position_id'], e['base_factor_id'])] = e['factor_id']
        except (KeyError, TypeError): pass
    def node(o, pos):
        out = []
        for f in [f['factor_id'] for f in o.get('factor_info_array') or []] or o.get('factor_id_array') or []:
            for _ in range(3): f = up.get((pos, f), f)
            out.append(f)
        return dict(card=o['card_id'], factors=out, wins=list(o.get('win_saddle_id_array') or []))
    t = {a['position_id']: node(a, a['position_id']) for a in x.get('succession_chara_array') or []}
    t['self'] = node(x, 1)
    return t


def tree_client(x):
    """careers\\*.veteran.json"""
    return dict(_client_lineage(x), self=_client_node(x))


def tree_career(card, legacies):
    """career in progress: its two legacies (veterans with a family tree of their own)"""
    t = {}
    for base, leg in zip((10, 20), legacies or []):
        t[base] = _client_node(leg); line = _client_lineage(leg)
        for i, pos in ((1, 10), (2, 20)):
            if pos in line: t[base + i] = line[pos]
    t['self'] = dict(card=card, factors=[], wins=[])
    return t


def tree_as_parents(card, tree1, tree2=None):
    """a planned career of outfit / character `card` with one or two veterans (their trees) as its legacies"""
    t = {'self': dict(card=card, factors=[], wins=[])}
    for base, src in ((10, tree1), (20, tree2)):
        if not src: continue
        t[base] = src['self']
        for i, pos in ((1, 10), (2, 20)):
            if pos in src: t[base + i] = src[pos]
    return t


def tree_of_parent(tree, base):
    """the other way round: the tree of parent `base` (10 or 20) by itself, or None if it isn't there"""
    if base not in tree: return None
    return {'self': tree[base], **{pos: tree[base + i] for i, pos in ((1, 10), (2, 20)) if base + i in tree}}


# ---------- affinity and chances
def rel(*charas):
    """points of the relation groups all these characters are in; the same character twice gives none"""
    if len(set(charas)) < len(charas): return 0
    T = tables(); m = [T['members'].get(c, set()) for c in charas]
    return sum(T['points'].get(t, 0) for t in set.intersection(*m))


def g1_wins(node):
    """the different G1 titles an uma won. A race moved to another racecourse has a title of its own, in the game too"""
    return set(node['wins']) & tables()['g1']


def shared_g1(a, b):
    return len(g1_wins(a) & g1_wins(b))


def affinities(tree):
    """{position: affinity} of every ancestor in the tree"""
    t = chara(tree['self']['card']); out = {}
    for base in (10, 20):
        p, other = tree.get(base), tree.get(30 - base)
        if not p: continue
        pc = chara(p['card']); total = rel(t, pc)
        for pos in (base + 1, base + 2):
            g = tree.get(pos)
            if not g: continue
            r = rel(t, pc, chara(g['card'])); s = RACE_BONUS * shared_g1(p, g)
            out[pos] = r + s; total += r + s
        if other: total += rel(pc, chara(other['card'])) + RACE_BONUS * shared_g1(p, other)
        out[base] = total
    return out


def chance(fid, affinity):
    """0..1 per inspiration event, or None if not known"""
    b = BASE.get(factor_kind(fid)); stars = fid % 100
    if not b or not 1 <= stars <= 3: return None
    return min(1.0, b[stars - 1] / 100 * (1 + affinity / 100))


def at_least(ps, k):
    """chance of at least k successes among independent rolls with chances ps"""
    d = [1.0] + [0.0] * k                               # d[i] = chance of exactly i; d[k] = k or more
    for p in ps:
        for i in range(k, 0, -1): d[i] = (d[i] if i == k else d[i] * (1 - p)) + d[i - 1] * p
        d[0] *= 1 - p
    return d[k]


def events_left(turn):
    return sum(turn < t for t in EVENT_TURNS) if turn else len(EVENT_TURNS)


def sparks(tree, left=len(EVENT_TURNS), positions=POSITIONS):
    """every different spark of the ancestors (positions: of only these), in the game's order: dict(key, name, kind, stars (total), sources [(position, stars, chance per event)],
    event = chance of at least one activation in one event, run / run2 = at least one / two over both events,
    left = at least one in the events still to come). Chances are None for sparks with unknown chances."""
    aff = affinities(tree); by = {}
    for pos in positions:
        if pos not in tree: continue
        for f in tree[pos]['factors']:
            by.setdefault(f // 100, []).append((pos, f % 100, chance(f, aff[pos]), f))
    out = []
    for key, src in sorted(by.items(), key=lambda x: order(x[0])):
        ps = [p for _, _, p, _ in src]; known = None not in ps; n = len(EVENT_TURNS)
        c = lambda rolls, k=1: at_least(rolls, k) if known else None
        out.append(dict(key=key, name=factor_name(src[0][3]), kind=factor_kind(src[0][3]), stars=sum(s[1] for s in src), sources=[s[:3] for s in src],
                        event=c(ps), run=c(ps * n), run2=c(ps * n, 2), left=c(ps * left)))
    return out


def star_totals(tree, positions):
    """{spark: total stars} over some ancestors"""
    out = {}
    for p in positions:
        for f in tree.get(p, {}).get('factors', ()): out[f // 100] = out.get(f // 100, 0) + f % 100
    return out


def pink_order(stars):
    """aptitude sparks of {spark: stars}: distance, surface, style; within each the most stars first"""
    return sorted((k for k in stars if factor_kind(k * 100 + 1) == 'apt'), key=lambda k: ((3, 1, 2).index(k // 10), -stars[k], k))


# ---------- race sparks: shown with the skill they give a hint for
def hint_skill(key):
    """skill id a skill or race spark (id without its stars) gives a hint for, or None"""
    return next((v for t, v in tables()['effects'].get(key, {}).get(1, ()) if t == 41), None) if factor_kind(key * 100 + 1) in ('skill', 'race') else None


_HOME = None


def home(key):
    """the white skill spark for the skill a race spark gives a hint for (ids without stars); None: it gives stats only"""
    global _HOME
    if _HOME is None:                                     # skill ids of one skill differ in the last digit only (its versions)
        _HOME = {hint_skill(k) // 10: k for k in sorted(tables()['effects'], reverse=True) if factor_kind(k * 100 + 1) == 'skill' and hint_skill(k)}
    sid = hint_skill(key)
    return _HOME.get(sid // 10) if sid else None


def merge_races(keys, races=False):
    """how to list these sparks: [(key, own spark there?, [race sparks merged into it])] in the game's order. A race spark that gives a
    skill hint goes into that skill's line; races: it is listed by itself too, as are the ones that give stats only (else left out)"""
    keys = set(keys); race = sorted(k for k in keys if factor_kind(k * 100 + 1) == 'race'); into = {}
    for k in race:
        if home(k): into.setdefault(home(k), []).append(k)
    shown = (keys - set(race)) | set(into) | (set(race) if races else set())
    return [(k, k in keys, into.get(k, [])) for k in sorted(shown, key=order)]


def merged_name(key, own, races):
    """Oi Racecourse ○ (+J.D. Derby), or (from J.D. Derby) without a white spark of the skill"""
    r = ', '.join(factor_name(k * 100 + 1) for k in races)
    return factor_name(key * 100 + 1) + (f" ({'+' if own else 'from '}{r})" if r else '')


def shown_sparks(tree, left=len(EVENT_TURNS), races=False, positions=POSITIONS):
    """sparks(tree), race sparks merged into their skill's line (merge_races). Each also has own (the line's own spark, or None), races
    (the race sparks merged into it). stars and the chances count all of them: the chance that any of them activates"""
    by = {s['key']: s for s in sparks(tree, left, positions)}; out = []; n = len(EVENT_TURNS)
    for k, own, rs in merge_races(by, races):
        s = by.get(k); rs = [by[r] for r in rs]
        if not rs: out.append(dict(s, own=s, races=[])); continue
        ps = [c for x in ([s] if s else []) + rs for _, _, c in x['sources']]
        out.append(dict(key=k, name=merged_name(k, own, [r['key'] for r in rs]), kind='skill', stars=sum(x['stars'] for x in ([s] if s else []) + rs),
                        sources=s['sources'] if s else [], event=at_least(ps, 1), run=at_least(ps * n, 1), run2=at_least(ps * n, 2), left=at_least(ps * left, 1), own=s, races=rs))
    return out


# ---------- stat gains
def _outcomes(fid, k):
    """[(stat gain, max stat gain, chance)] of stat k (0-4) when this spark activates"""
    eff = tables()['effects'].get(fid // 100, {}); odds = LEVEL_ODDS.get(factor_kind(fid), {}).get(fid % 100, ())
    out = []
    for lv, p in enumerate(odds, 1):
        e = eff.get(lv, ())
        if p: out.append((sum(v for t, v in e if t == k + 1), sum(v for t, v in e if t == k + 61), p))
    return out if any(a or b for a, b, _ in out) else []


def start_gain(tree, k, positions=POSITIONS):
    """(stat, max stat) from the stat sparks at the start of the career"""
    got = [START.get(f % 100, (0, 0)) for p in positions for f in tree.get(p, {}).get('factors', ()) if f // 100 == k + 1]
    return sum(a for a, _ in got), sum(b for _, b in got)


def projection(tree, every=False, positions=POSITIONS):
    """expected stat gains of a whole career, for the stats with stat sparks (every: all five): [dict(k, key, name, stars, sources, base, cap
    (start of the career), total, cap_total = (from stat sparks, from other sparks))]. Stat sparks are taken to activate in
    both events; other sparks count with their chance."""
    aff = affinities(tree); out = []; n = len(EVENT_TURNS)
    for k, name in enumerate(STATS):
        base, cap = start_gain(tree, k, positions); src = []; g = [base, 0.0]; c = [cap, 0.0]
        for p in positions:
            for f in tree.get(p, {}).get('factors', ()):
                blue = f // 100 == k + 1
                if blue: src.append((p, f % 100))
                o = _outcomes(f, k); w = n * (1 if blue else chance(f, aff[p]) or 0)
                g[not blue] += w * sum(a * q for a, _, q in o); c[not blue] += w * sum(b * q for _, b, q in o)
        if src or every: out.append(dict(k=k, key=k + 1, name=name, stars=sum(s for _, s in src), sources=src, base=base, cap=cap, total=tuple(g), cap_total=tuple(c)))
    return out


def _add(dist, outcomes, top):
    new = {}
    for (a, b), p in dist.items():
        for x, y, q in outcomes:
            t = (a + x, b + y)
            if t[0] <= top[0] and t[1] <= top[1]: new[t] = new.get(t, 0) + p * q
    return new


def split_gain(k, fired, gain, cap):
    """how much of a recorded gain of stat k came from its stat sparks: the most likely split, given what activated.
    -> (stat from stat sparks, stat from others, max stat from stat sparks, max stat from others, certain?)"""
    top = (gain, cap); blue = {(0, 0): 1.0}; rest = {t: p for t, p in _EXTRA.items() if t[0] <= gain}; nb = 0
    for f in fired:
        o = _outcomes(f, k)
        if not o: continue
        if f // 100 == k + 1: blue = _add(blue, o, top); nb += 1
        else: rest = _add(rest, o, top)
    if not nb: return 0, gain, 0, cap, True
    ps = {(a, b): p * rest.get((gain - a, cap - b), 0) for (a, b), p in blue.items()}
    tot = sum(ps.values())
    if not tot: return gain, 0, cap, 0, False                # e.g. cut off at the max stat
    (a, b), p = max(ps.items(), key=lambda x: x[1])
    return a, gain - a, b, cap - b, p >= .9 * tot


def gained(tree, events, k):
    """recorded gain of stat k so far, the start included; events = [(activated sparks, stat gains [5], max stat gains [5])]"""
    base, cap = start_gain(tree, k); out = [base, 0, cap, 0]; sure = True
    for fired, st, mx in events:
        *x, ok = split_gain(k, fired, st[k], mx[k]); out = [a + b for a, b in zip(out, x)]; sure &= ok
    return (*out, sure)


def _levels(fid):
    """[(({stat: gain}, {stat: max stat gain}), chance)] per level of this spark"""
    odds = LEVEL_ODDS.get(factor_kind(fid), {}).get(fid % 100, ()); eff = tables()['effects'].get(fid // 100, {})
    return [(tuple(sum(v for t, v in eff.get(lv, ()) if t == k) for k in range(1, 6)), p) for lv, p in enumerate(odds, 1) if p]


def _share(fired, st, mx, key):
    """most likely (gain of the five stats, certain?) of one spark in an event, given everything that activated and the event's totals"""
    ds = {(0,) * 5: 1.0}
    for f in (f for f in fired if f // 100 == key):
        new = {}
        for a, p in ds.items():
            for b, q in _levels(f): t = tuple(map(sum, zip(a, b))); new[t] = new.get(t, 0) + p * q
        ds = new
    for k in [k for k in range(5) if any(g[k] for g in ds)]:                  # the others that activated must explain the rest of the gain
        rest = {t: p for t, p in _EXTRA.items() if t[0] <= st[k]}
        for f in fired:
            o = _outcomes(f, k) if f // 100 != key else None
            if o: rest = _add(rest, o, (st[k], mx[k]))
        ds = {g: p * rest.get((st[k] - g[k], mx[k]), 0) for g, p in ds.items()}
    tot = sum(ds.values())
    if not tot: return (0,) * 5, False                                        # e.g. cut off at the max stat: how much isn't known
    g, p = max(ds.items(), key=lambda x: x[1]); return g, p >= .9 * tot


def spark_stats(events, key):
    """stats a race or scenario spark gave in the recorded events: ([gain of the five stats], certain?), None if it never activated. The logs
    have only each event's total per stat: it is shared out one spark after the other, each getting its most likely part of what is left"""
    tot = [0] * 5; sure = True; seen = False
    for fired, st, mx in events:
        if not any(f // 100 == key for f in fired): continue
        seen = True; left, st = list(fired), list(st)
        for k in sorted({f // 100 for f in fired if factor_kind(f) in ('race', 'scenario')}, reverse=True):        # scenario sparks (the largest) first
            g, ok = _share(left, st, mx, k)
            if k == key: tot = [a + b for a, b in zip(tot, g)]; sure &= ok; break
            left = [f for f in left if f // 100 != k]; st = [a - b for a, b in zip(st, g)]
    return (tot, sure) if seen else None


def expected_stats(s):
    """average gain of the five stats from a race or scenario spark (a row of sparks()) over a whole career"""
    return [len(EVENT_TURNS) * sum((c or 0) * sum(g[k] * p for g, p in _levels(s['key'] * 100 + n)) for _, n, c in s['sources']) for k in range(5)]


def main():
    d = _from_mdb(); tmp = COPY + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(d, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, COPY)
    print(f"{len(d['charas'])} characters, {len(d['points'])} relation groups, {len(d['g1'])} G1 titles, {len(d['factors'])} sparks -> {COPY}")


if __name__ == '__main__':
    if sys.stdout: sys.stdout.reconfigure(encoding='utf-8')
    main()
