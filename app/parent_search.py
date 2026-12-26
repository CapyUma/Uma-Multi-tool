"""Parents to borrow: which main parents, white sparks and blue / pink sparks the strongest runners of a Champions Meeting used, and trainers on uma.moe
who lend such a parent (tab: parent_tab.py).

How the advice for a CM and running style is made (guide(); saved with the other Hakuraku data, one file per CM and style)
  * the strongest characters of the style with enough players (UmaLogs summary of hakuraku.moe), RUNNERS of them, with the CM Build Analyzer's data
  * every win rate is compared with the average of its own character, a player counts once: a strong character doesn't make a skill look good
  * main parents: the inherited unique skills, usage among the umas that can inherit it (a character can't have itself as a parent). Ticked: clearly more
    wins than average, and activates in at least LEAST_ACT of the races or restores stamina. Highest usage first
  * white sparks: skills most of these characters don't have themselves, bought by at least 10 %, with clearly more wins than the umas of the same character
    without it: the ones nearly everyone buys, the highest L/SP (umalator, on two strong builds with recovery skills added) and the highest win rate
  * blue sparks: the stat these umas' parents had the most stars of. Pink: distance and surface of the course, and the style
How trainers are ranked (search(), rank()): uma.moe is asked for each ticked main parent, with full friend lists too; many white sparks and the wanted ones first.
"""
import collections, itertools, json, os, time, urllib.error

import cm_builds as cb
import inherit
import uma_multitool as vc

RUNNERS = 5                                       # characters whose builds are read
LEAST_ACT = .4
Z = 1.64                                          # "clearly": 95 % sure, by the spread between players
STAMINA_GOLD = ('Swinging Maestro', 'Breath of Fresh Air', 'Relax', 'Cooldown', 'Iron Will', 'Gourmand', 'Unruffled')      # so that stamina isn't what decides the L/SP
# not ticked at first, though the numbers are good: got another way than from a parent
LEFT_OUT = {'High Speed': 'comes from the scenario', 'Deep Breaths': 'better as gold', 'Corner Recovery ○': 'better as gold', 'Standard Distance ○': 'only helps other skills activate',
            'Corner Adept ○': 'too common to look for', 'Early Start': 'weak without its gold'}
STILL = ('Firm Conditions ○', 'Scramble', 'On the Attack')      # ticked although mostly owned as gold
SPARK_STYLE = {'Oonige': 21, 'Nige': 21, 'Senkou': 22, 'Sasi': 23, 'Oikomi': 24}
MODES = (('parent', 'Parent'), ('gp', 'Grandparent'), ('ggp', 'Great-grandparent'))      # what the uma searched for is going to be for the ace
DIRT = 12                                         # its pink spark: for parents that have to win dirt G1s too
FULL = 1000                                       # followers a trainer can have
GAP = 1.01                                        # seconds between two questions to uma.moe (60 per minute allowed)


class Refused(Exception): """uma.moe doesn't accept the key"""


# ---------- the advice for a CM and style
def guide_file(cm, style): return os.path.join(vc.HK_DIR, f'parents_cm{int(cm)}_{style}.json')


def saved_at(cm, style):
    try: return os.path.getmtime(guide_file(cm, style))
    except OSError: return None


def saved(cm, style):
    try:
        with open(guide_file(cm, style), encoding='utf-8') as f: G = json.load(f)
        G['parents'], G['whites'], G['blue']; return G
    except (OSError, ValueError, KeyError, TypeError): return None


def stale(cm, style):
    t = saved_at(cm, style); return t is not None and time.time() - t > vc.HK_STALE and not vc.cm_ended(cm)


def strongest(pairs, style):
    """outfits of the style's strongest characters: the RUNNERS most used ones of the eight with the highest win rate"""
    P = [p for p in pairs if p['style'] == cb.STYLE_NO[style] and p.get('individual') is not None]
    for least, rate in ((30, 1 / 9), (15, 0), (1, 0)):           # (nine runners: 1/9 is average)
        top = sorted((p for p in P if p['owners'] >= least and p['individual'] > rate), key=lambda p: -p['individual'])[:8]
        if len(top) >= 3 or least == 1: return [p['card'] for p in sorted(top, key=lambda p: -p['owners'])[:RUNNERS]]


def votes(es): return sum(e['vote'] for e in es)
def players(es): return len({e['player'] for e in es})
def mean(es, k='lift'): v = votes(es); return sum(e['vote'] * e[k] for e in es) / v if v else 0


def error(es, k='lift'):
    """standard error of mean(), from the differences between players"""
    by = collections.defaultdict(lambda: [0, 0]); v = votes(es); m = mean(es, k)
    for e in es: b = by[e['player']]; b[0] += e['vote'] * e[k]; b[1] += e['vote']
    return sum((a - m * w) ** 2 for a, w in by.values()) ** .5 / v if v else 0


def pooled(Ds):
    """the entries of several characters, with lift = own win rate minus the average of that character"""
    out = []
    for D in Ds:
        es = cb.entries(D, False); avg = cb.win_rate(es)[0] or 0
        for e in es: e['lift'] = e['own'] - avg; e['card'] = D['card']; out.append(e)
    return out


def parent_of(sid):
    """outfit whose unique skill is inherited as this skill (9xxxxx)"""
    return (1000 + int(sid[2:5])) * 100 + int(sid[1]) + 1


def _effects(sid): return [e for a in (vc_skill_data().get(str(sid)) or {}).get('alternatives', []) for e in a['effects']]
def heals(sid): return any(e['type'] == 9 and e['modifier'] > 0 for e in _effects(sid))
def on_others(sid): return any(e['target'] != 1 for e in _effects(sid))


_SD = None


def vc_skill_data():
    global _SD
    if _SD is None:
        with open(os.path.join(vc.APP, 'data', 'skill_data.json'), encoding='utf-8') as f: _SD = json.load(f)
    return _SD


def spark_of():
    """{skill name: its white spark (without stars)}"""
    out = {}
    for k, n in sorted(inherit.tables()['factors'].items(), reverse=True):
        if inherit.factor_kind(k) == 'skill': out[n] = k // 100
    return out


def parent_rows(es, rates):
    by = collections.defaultdict(list); db = vc.skills_db(); V = votes(es); out = []
    for e in es:
        for s in {str(s) for s in e['build']['skills'] if str(s).startswith('9')}: by[s].append(e)
    for s, x in by.items():
        if s not in db or len(s) != 6 or votes(x) / V < .025 or players(x) < min(40, max(10, players(es) / 20)): continue
        card = parent_of(s); can = votes([e for e in es if e['card'] // 100 != card // 100])
        if str(card) not in vc.OUTFITS or not can: continue
        out.append(dict(sid=s, skill=db[s][0], card=card, use=votes(x) / can, lift=mean(x), se=error(x), players=players(x), rate=rates.get(s), heal=heals(s)))
    return sorted(out, key=lambda r: -r['use'])


def white_rows(es, Ds):
    """white skills with a spark: use, d = win rate with it minus without it (same characters on both sides), innate = characters that have or learn it by themselves"""
    db = vc.skills_db(); evo = vc.evolved_of(); own = {}; out = []; sparks = spark_of()
    with open(os.path.join(vc.APP, 'data', 'card_skills.json'), encoding='utf-8') as f: CS = json.load(f)
    fam = lambda s: db.get(str(evo.get(str(s), s)), ('', '', 0))
    for e in es:
        i = id(e['build'])
        if i not in own: own[i] = vc.owned_ids(dict(skills=[(s, 1) for s in e['build']['skills']]))
    few = max(8, min(40, players(es) / 20)); cards = [D['card'] for D in Ds]
    known = {c: {fam(k)[1] for t in ('innate', 'awakening') for k in CS.get(str(c), {}).get(t, [])} for c in cards}
    for s, (name, group, rar) in list(db.items()):
        if rar != 1 or s.startswith('9') or name.endswith('◎') or vc.is_negative(s) or on_others(s): continue
        spark = sparks.get(name) or sparks.get(name.replace(' ○', ''))
        if not spark: continue
        innate = [c for c in cards if group in known[c]]; x = [e for e in es if e['card'] not in innate]
        yes = [e for e in x if s in own[id(e['build'])]]; no = [e for e in x if s not in own[id(e['build'])]]
        if not x or players(yes) < few or players(no) < few * .6: continue
        g = collections.defaultdict(lambda: [0, 0, 0, 0]); num = den = 0
        for e in x: a = g[e['card']]; j = 0 if s in own[id(e['build'])] else 2; a[j] += e['vote'] * e['own']; a[j + 1] += e['vote']
        for a, b, c, d in g.values():
            if b and d: w = b * d / (b + d); num += w * (a / b - c / d); den += w
        if not den: continue
        gold = votes([e for e in yes if any(fam(k)[1] == group and fam(k)[2] > 1 for k in e['build']['skills'])]) / votes(yes)
        use = votes(yes) / votes(x); d = num / den
        out.append(dict(sid=s, name=name, spark=spark, use=use, d=d, se=(error(yes) ** 2 + error(no) ** 2) ** .5, gold=gold, innate=len(innate), heal=heals(s), lsp=None, win=(1 - use) * d))
    return [r for r in out if r['use'] >= .1 and r['d'] - Z * r['se'] > 0 and r['innate'] <= max(1, len(cards) // 2 - (len(cards) > 4))]


def choose_whites(rows):
    """gives the rows a reason (why) and ticks (on): up to 4 that nearly everyone buys, 5 with the highest L/SP, 4 with the highest win rate; and shows why the others are left out"""
    def out(r):
        if r['name'] in STILL: return ''
        return LEFT_OUT.get(r['name']) or ('restores stamina: better as gold' if r['heal'] else 'nearly always bought as gold' if r['gold'] >= .7 else '')
    for r in rows: r['why'] = out(r); r['on'] = False
    left = [r for r in rows if not r['why']]
    def take(why, xs, n):
        for r in [r for r in xs if not r['on']][:n]: r['on'] = True; r['why'] = why
    take('most umas buy it', sorted((r for r in left if r['use'] >= .5), key=lambda r: r['use'] * -r['d']), 4)
    take('high L/SP', sorted((r for r in left if r['lsp']), key=lambda r: -r['lsp']), 5)
    take('high win rate', sorted((r for r in left if r['use'] > .2), key=lambda r: -r['win']), 4)
    if sum(r['on'] for r in left) < 5: take('more wins with it', sorted(left, key=lambda r: -r['d']), 5)
    rows[:] = sorted((r for r in rows if r['why']), key=lambda r: (not r['on'], -r['use'])); return rows


def starters(c):
    """three green skills that always activate at the start of this CM's race"""
    names = ({1: 'Right-Handed ○', 2: 'Left-Handed ○'}.get(c.get('turn')), {1: 'Spring Runner ○', 2: 'Summer Runner ○', 3: 'Fall Runner ○', 4: 'Winter Runner ○', 5: 'Spring Runner ○'}.get(c['season']),
             'Firm Conditions ○' if c['ground'] == 1 else 'Wet Conditions ○', 'Non-Standard Distance ○' if c['distance'] % 400 else 'Standard Distance ○', {1: 'Sunny Days ○', 2: 'Cloudy Days ○', 3: 'Rainy Days ○', 4: 'Snowy Days ○'}.get(c['weather']))
    ids = {n: s for s, (n, *_) in vc.skills_db().items() if not s.startswith('9') and vc.in_sim(s)}
    return [ids[n] for n in names if n in ids][:3]


def needs_starters(s):
    """does it only activate after other skills did at the start (Groundwork)"""
    return any('activate_count_start' in a['condition'] + a.get('precondition', '') for a in (vc_skill_data().get(str(s)) or {}).get('alternatives', []))


def simulate(cm, style, cards, whites, uniques, rates, log):
    """umalator, on two strong builds of different characters: lsp of the white skills (L per 1000 SP; those that need other skills at the start: with three green skills) and gain of the inherited ones (L, x the coefficient the app uses)"""
    import autobuild, samples, umalator_site as us
    c = vc.cm_list()[cm]; race = {k: c[k] for k in ('courseId', 'season', 'ground', 'weather', 'time')}; ap = vc.course_aptitudes(c['courseId'])
    if not vc.in_umalator(c['courseId']): raise LookupError('the umalator does not have this course yet')
    db = vc.skills_db(); evo = vc.evolved_of(); fam = lambda s: db.get(str(evo.get(str(s), s)), (0, 0))[1]; builds = []
    for card in cards:
        try: got = samples.draw(cm, 5, card, style, cb.win_rate(cb.entries(cb.saved(cm, style, card), False))[0], log=log)
        except LookupError: continue
        got = [r for r in got if not r['debuffer']]
        if got: builds.append(sorted(got, key=lambda r: r['score'] or 0)[len(got) // 2])
        if len(builds) == 2: break
    if not builds: raise LookupError('no strong build to test the skills on')
    W = autobuild.Weights('ratio', rates); gold = [next((s for s in db if db[s][0] == n and not s.startswith('9') and vc.in_sim(s)), None) for n in STAMINA_GOLD]
    L = collections.defaultdict(list); U = collections.defaultdict(list); ids = [r['sid'] for r in whites]
    white = lambda s: str(s) in db and db[str(s)][2] == 1 and not str(s).startswith('9')
    with us.Session(lambda m: log('Testing skills: ' + m)) as S:
        for i, r in enumerate(builds):
            r = dict(r, hints=[], skill_points=0); opt = dict(vc.DEFAULT_OPTS, nsamples=200, seed=1000 + i)
            def run(skills, test):
                if not test: return {}
                return S.job('chart', vc.chart_link(dict(r, skills=skills), race, test, *ap, 2, opt))
            base = [tuple(s) for s in r['skills'] if not white(s[0])]; have = {str(s[0]) for s in base}; base += [(int(s), 1) for s in gold if s and s not in have]
            own = vc.owned_ids(dict(skills=base)); late = [s for s in ids if s in own and not heals(s)]; F = {fam(s) for s in late}
            plain = [s for s in ids if s not in own]; fed = [s for s in plain if needs_starters(s)]
            res = [(base, run(base, [s for s in plain if s not in fed]))]
            if fed: more = base + [(int(s), 1) for s in starters(c) if s not in own]; res.append((more, run(more, fed)))
            if late: less = [x for x in base if fam(x[0]) not in F or str(x[0]).startswith('9')]; res.append((less, run(less, late)))      # owned as gold: tested without the gold
            for skills, o in res:
                for s in ids:
                    if s in o: L[s].append(1000 * o[s]['mean'] / max(1, vc.skill_costs(dict(r, skills=skills), [s])[1]))
            o = run([x for x in base if not str(x[0]).startswith('9')], [s for s in uniques if parent_of(s) // 100 != r['card'] // 100 and vc.in_sim(s)])
            for s in uniques:
                if s in o: U[s].append(o[s]['mean'] * W.coef(s, o[s]['act']))
    avg = lambda d: {k: sum(v) / len(v) for k, v in d.items()}
    return avg(L), avg(U), [r['card'] for r in builds]


def guide(cm, style, log=lambda m: None, refresh=False, sim=True, force=False):
    """the advice for a CM and style; read and worked out if there is no saved copy (a few minutes), or refresh. NoUmaLog / LookupError: nothing known.
    Saved Hakuraku data (of any tab) is used again: refresh downloads only what is missing or over 24 hours old (nothing once the CM is over), force everything"""
    cm = int(cm); due = lambda t: force or refresh and not vc.hk_recent(t) and not vc.cm_ended(cm)
    if not refresh:
        G = saved(cm, style)
        if G: return G
    log('Strongest runners: looking up the CM'); snap = vc._umalog_snapshot(cm)
    cards = strongest(vc._haku_get(f"/api/simdata/snapshots/{snap['snapshotId']}/summary").get('pairs') or [], style)
    if not cards: raise LookupError(f'No uma in {vc.event_tag(cm)} used this style (UmaLogs {snap.get("label") or snap["snapshotId"]}).')
    Ds = []
    for i, c in enumerate(cards):
        say = lambda m, i=i, c=c: log(f'Runner {i + 1} of {len(cards)}, {vc.uma_name(c)}: ' + m.replace('hakuraku UmaLogs: ', ''))
        try: D = cb.data(cm, style, c, log=say, refresh=due(cb.saved_at(cm, style, c)) or cb.stale(cm, style, c))
        except vc.NoUmaLog: raise
        except LookupError: continue
        if cb.has_skills(D): Ds.append(D)
    if not Ds: raise LookupError(f'No builds of this style in the UmaLog of {vc.event_tag(cm)}.')
    log('Activation rates'); rates = vc.umalog_skill_data(cm, style, log=log, refresh=due((vc.hk_copy(cm, style) or {}).get('fetched')) or vc.hk_stale(cm, style))['rates']
    es = pooled(Ds); log('Working out the best parents and sparks'); P = parent_rows(es, rates); whites = white_rows(es, Ds); note = ''; tested = []
    if sim:
        try:
            L, U, tested = simulate(cm, style, [D['card'] for D in Ds], whites, [p['sid'] for p in P], rates, log)
            for r in whites: r['lsp'] = L.get(r['sid'])
            for p in P: p['L'] = U.get(p['sid'])
        except Exception as e:
            import umalator_site
            if isinstance(e, umalator_site.Cancelled): raise
            note = f'The umalator test did not work ({vc.no_home(str(e))}), so the white sparks were chosen without L/SP.'
    for p in P:
        works = p['heal'] or ((p['rate'] is None or p['rate'] >= LEAST_ACT) and (p.get('L') is None or p['L'] >= .05))
        p['on'] = works and p['lift'] - Z * p['se'] > 0
        p['why'] = '' if p['on'] else 'rarely activates' if p['rate'] is not None and p['rate'] < LEAST_ACT and not p['heal'] else 'hardly gains distance' if not works else 'wins less than average' if p['lift'] + Z * p['se'] < 0 else 'not clearly better than average'
        p['works'] = works
    for p in [p for p in P if p['works'] and not p['on'] and p['lift'] > 0][:max(0, 2 - sum(p['on'] for p in P))]: p['on'] = True      # too little data to be sure about any: the most used that don't look bad
    on = [p for p in P if p['on']][8:]
    for p in on: p['on'] = False; p['why'] = 'less used than the eight above'
    e6 = [dict(e, weight=e['vote']) for e in es if e['build']['parents'] == 6]; rows, _ = cb.sparks(e6)
    blue = {str(r['key']): r['stars'] for r in rows if r['band'] == 'blue'}
    G = dict(cm=cm, style=style, label=snap.get('label') or snap['snapshotId'], fetched=time.time(), runners=[D['card'] for D in Ds], players=players(es), teams=len(es), average=mean(es, 'own'),
             parents=[p for p in P if p['on'] or p['use'] >= .05], whites=choose_whites(whites), blue=blue, tested=tested, note=note)
    os.makedirs(vc.HK_DIR, exist_ok=True); f = guide_file(cm, style)
    with open(f + '.tmp', 'w', encoding='utf-8') as fh: json.dump(G, fh, ensure_ascii=False, separators=(',', ':'))
    os.replace(f + '.tmp', f); return G


def blue_wanted(G):
    """stats whose blue sparks count as needed: the one the runners' parents had most of, and another one that is nearly level"""
    b = sorted(((s, int(k)) for k, s in G['blue'].items()), reverse=True)
    return [k for s, k in b if s >= .85 * b[0][0]][:2] if b else [2]


def pinks(cm, style):
    """[distance spark, surface spark, style spark] of the CM's course"""
    c = vc.courses().get(int(vc.cm_list()[int(cm)]['courseId'])) or {}
    return [31 + vc.dist_type(c.get('distance') or 2000), 12 if c.get('surface') == 2 else 11, SPARK_STYLE[style]]


# ---------- sparks and filter chosen by hand
TOTAL = {'Blue stars': 'blue', 'Pink stars': 'pink', 'Green stars': 'green', 'White stars': 'white'}      # (white: without race sparks)
WINS, WHITES, SCORE, AFF = 'G1 wins', 'White sparks', 'Score', 'Affinity'
NO_FILTER = dict(sparks=(), gps=(), no_gps=(), races=(), card=None, lb=0, free=False, aff=0, score=0)      # sparks: [(name of spark_names(), TOTAL, WINS or WHITES, parent only?, at least)]; parents: characters; races: [(name, titles)]
_NAMES = None


def spark_names():
    """{name: [sparks without their stars]} of everything a parent can have, in the game's order; named as in the Inheritance tab's spark search"""
    global _NAMES
    if _NAMES is None:
        from inherit_tab import spark_name
        _NAMES = {}
        for k in sorted({f // 100 for f in inherit.tables()['factors'] if f % 100 in (1, 2, 3)}, key=inherit.order):
            if inherit.factor_kind(k * 100 + 1) != 'event': _NAMES.setdefault(spark_name(k), []).append(k)
    return _NAMES


def added_row(k, rows):
    """a spark the user added to the main parents (green) or white sparks, like a row of guide(). It counts like an average ticked main parent / like the most valuable ticked white spark"""
    name = inherit.factor_name(k * 100 + 1); on = [r for r in rows if r['on']]
    if inherit.factor_kind(k * 100 + 1) == 'unique': return dict(sid=f'spark {k}', skill=name, card=k // 100 * 100 + k % 100, use=sum(r['use'] for r in on) / len(on) if on else .2, on=True, added=True)
    return dict(sid=f'spark {k}', name=name, spark=k, worth=max(map(weight, on), default=2), on=True, added=True)


def stars_of(tree, only):
    """{name: stars} of a parent and its own two parents (only: of the parent alone), with the totals"""
    from inherit_tab import named_stars
    s = inherit.star_totals(tree, ('self',) if only else ('self', 10, 20)); out = named_stars(s); kind = lambda k: inherit.factor_kind(k * 100 + 1)
    return dict(out, **{t: sum(n for k, n in s.items() if inherit.band(kind(k)) == b and kind(k) != 'race') for t, b in TOTAL.items()})


def meets(x, g, F):
    """[(name, parent only?, its number)] of the sparks asked for, None if the parent (x = uma.moe's answer, g = uma_moe_parent) misses anything of the filter; affinity: rate()"""
    t = g['tree']; h = x['inheritance']; S = {o: stars_of(t, o) for o in {o for _, o, _ in F['sparks']}}; gps = {n['card'] // 100 for k, n in t.items() if k != 'self'}
    for o, d in S.items(): d[WHITES] = h.get('main_white_count' if o else 'white_count') or 0; d[WINS] = len(inherit.g1_wins(t['self']))
    out = [(n, o, S[o].get(n, 0)) for n, o, _ in F['sparks']]; card = x.get('support_card') or {}
    ok = (all(a[2] >= b[2] for a, b in zip(out, F['sparks'])) and gps.issuperset(F['gps']) and not gps & set(F['no_gps']) and all(set(ids) & set(t['self']['wins']) for _, ids in F['races']) and (g['score'] or 0) >= F['score']
          and (not F['card'] or card.get('support_card_id') == F['card'] and (card.get('limit_break_count') or 0) >= F['lb']) and (not F['free'] or (x.get('follower_num') or 0) < FULL))
    return out if ok else None


def outfits(chara): return ','.join(sorted(o for o in vc.OUTFITS if int(o) // 100 == chara))


def must_query(F):
    """the filter for uma.moe, as far as it can: it doesn't add race sparks to the skill they give a hint for (so either is asked for), and knows no "both parents" or least affinity. meets() checks the answers"""
    q = ''
    for name, only, least in F['sparks']:
        if name == WINS: continue                             # (search() has a least number of its own)
        if name == WHITES: q += f"&min_{'main_' * only}white_count={least}"; continue
        if name in TOTAL: q += f'&min_{TOTAL[name]}_stars_sum={least}'; continue
        ks = spark_names().get(name) or []
        if not ks: continue
        race = [k for v in spark_names().values() for k in v if inherit.factor_kind(k * 100 + 1) == 'race' and k not in ks and inherit.home(k) in ks]; band = inherit.band(inherit.factor_kind(ks[0] * 100 + 1))
        top = 4 if only else 10; low = least if len(ks) == 1 and not race and least < top else 1
        q += '&' + (f'{band}_sparks' if not only else 'main_white_factors' if band == 'white' else f'main_parent_{band}_sparks') + '=' + ','.join(_span(k, low, top) for k in ks + race)
    if F['gps']: q += f"&parent_id={outfits(F['gps'][0])}"
    if F['no_gps']: q += '&exclude_parent_id=' + ','.join(map(outfits, F['no_gps']))
    for _, ids in F['races']: q += f'&main_win_saddle={ids[0]}' * (len(ids) == 1)      # (several = all of them for uma.moe: a race with two titles is only checked by meets())
    if F['card']: q += f"&support_card_id={F['card']}&min_limit_break={F['lb']}"
    return q


def must_blue(F): return [k for n, *_ in F['sparks'] if n not in TOTAL for k in spark_names().get(n, []) if inherit.factor_kind(k * 100 + 1) == 'stat']


# ---------- trainers on uma.moe
def _span(key, a, b): return ','.join(str(key * 100 + i) for i in range(a, b))


def ask(query, key):
    for i in range(4):
        try: return vc._uma_moe_get('/api/v3/search?search_type=inheritance&limit=100&' + query, key)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403): raise Refused('uma.moe refused the API key. Check it under "uma.moe key...".') from e
            if i == 3 or (e.code != 429 and e.code < 500): raise
            time.sleep(15 if e.code == 429 else 2 ** i)
        except (OSError, ValueError):
            if i == 3: raise
            time.sleep(2 ** i)


def search(cm, style, trainee, parents, whites, blue, log=lambda m: None, must=NO_FILTER, mode='parent'):
    """parents of trainers for a trainee (outfit or character x 100 + 1): asks uma.moe for each main parent (rows of guide()) -> the answers, each trainer once.
    must: what every parent has to have, see NO_FILTER. mode: see MODES and rate()"""
    key = vc.uma_moe_key()
    if not key: raise Refused('uma.moe needs a personal API key (free): press "uma.moe key..." to see how to get one.')
    dist = pinks(cm, style)[0]; mine = [w for w in whites if w.get('added')][:6]; best = mine + sorted((w for w in whites if w not in mine), key=weight, reverse=True)[:max(0, 3 - len(mine))]; pool = {}; n = 0; parents = [p for p in parents if p['card'] // 100 != trainee // 100]
    stats = '' if must_blue(must) else '&blue_sparks=' + ','.join(_span(b, 3, 10) for b in blue); last = [0]; hard = must_query(must); six = '' if 'min_blue_stars_sum' in hard else '&min_blue_stars_sum=6'
    def one(q):
        time.sleep(max(0, GAP - (time.time() - last[0]))); last[0] = time.time(); got = ask(q, key).get('items') or []; new = 0
        for x in got:
            h = x.get('inheritance') or {}
            if h.get('main_parent_id') and len(str(x.get('account_id') or '')) == 12: new += x['account_id'] not in pool; pool[x['account_id']] = x
        return len(got)
    wins = max([x for n, _, x in must['sparks'] if n == WINS], default=0); by = lambda k: f'&sort_by={k}&sort_order=desc'; whole = must['gps'][1:] or any(len(ids) > 1 for _, ids in must['races'])
    if mode == 'ggp':                                         # any uma: only its white sparks count, first of all its own
        W = (mine + sorted((w for w in whites if w not in mine), key=weight, reverse=True))[:6]; sets = [(w,) for w in W] + list(itertools.combinations(W[:5], 2)) + list(itertools.combinations(W[:4], 3))
        who = f"exclude_main_parent_id={outfits(trainee // 100)}&max_follower_num={FULL - must['free']}&min_win_count={wins}{hard}"
        for i, ws in enumerate(sets):
            log(f'uma.moe: white sparks, question {i + 1} of {len(sets)}, {len(pool)} umas found'); one(who + by('white_count') + ''.join(f"&main_white_factors={_span(w['spark'], 3 if len(ws) == 1 else 1, 4)}" for w in ws))
        for k, more in ((must['aff'], f"{by('affinity_score')}&player_chara_id={trainee // 100}"), (must['score'], by('parent_rank')), (hard, by('white_count')), (whole, by('win_count'))):
            if k: one(who + more)
        return list(pool.values())
    for i, p in enumerate(parents):
        ask_for = f"main_parent_id={p['card']}&max_follower_num={FULL - must['free']}{hard}"; who = ask_for + by('white_count')
        strict = f'{who}&min_win_count={max(17, wins)}{six}{stats}&pink_sparks={_span(dist, 1, 10)}'; found = 0
        if mode == 'gp':                                      # its own blue, pink and green sparks
            surf, sty = pinks(cm, style)[1:]; own = lambda least: '' if must_blue(must) else '&main_parent_blue_sparks=' + ','.join(_span(b, least, 4) for b in blue); w = f'&min_win_count={wins}'
            for j, q in enumerate((f'{own(3)}&main_parent_pink_sparks={_span(dist, 2, 4)}', f"{own(3)}&main_parent_green_sparks={_span(p['card'], 3, 4)}", f'{own(3)}&main_parent_pink_sparks={_span(surf, 3, 4)},{_span(sty, 3, 4)}', own(3), own(2) + f'&main_parent_pink_sparks={_span(dist, 1, 4)}', '')):
                log(f"uma.moe: {vc.uma_name(p['card'])} ({i + 1} of {len(parents)}), {len(pool)} grandparents found"); k = 0 if j == 5 and found >= 20 else one(ask_for + by('win_count' if j == 3 else 'white_count') + w + q); found += k
        else:
          for j, more in enumerate(['', *(f"&white_sparks={_span(w['spark'], 1, 10)}" for w in best), '&page=1']):
            log(f"uma.moe: {vc.uma_name(p['card'])} ({i + 1} of {len(parents)}), {len(pool)} parents found")
            if more == '&page=1' and found < 100: continue
            k = one(strict + more)
            if not more: found = k
          if found < 20: log(f"uma.moe: {vc.uma_name(p['card'])}, wider search"); one(f'{who}&min_win_count={max(10, wins)}{stats}'); one(f'{who}&min_win_count={wins}' if hard or wins else f'{who}&min_blue_stars_sum=5')
        for key_, more in ((must['aff'], f"{by('affinity_score')}&player_chara_id={trainee // 100}"), (must['score'], by('parent_rank')), (whole, by('win_count') + '&page=0'), (whole, by('win_count') + '&page=1')):
            if key_: one(f'{ask_for}&min_win_count={wins}{more}')
    return list(pool.values())


def weight(w): return w['worth'] if 'worth' in w else .4 + min(w.get('lsp') or 0, 10) / 8 + 6 * w['d']
def by_spark(ids): return {i // 100: i % 100 for i in (ids if isinstance(ids, list) else [ids]) if i}


def rate(x, cm, style, trainee, parents, whites, blue, must=NO_FILTER, mode='parent'):
    """an answer of uma.moe as a row (None: a criterion isn't met): tree, sparks over the parent and its two parents, wanted white sparks, affinity with the trainee, score.
    mode 'gp' (it becomes a grandparent of the ace): its own blue, pink and green sparks make up most of the score; of its two parents only the white sparks, dirt and G1 wins count, a little.
    'ggp' (great-grandparent, for looping white sparks): blue and green don't count at all; its own wanted white sparks count most, those of its two parents moderately, dirt a little"""
    g = vc.uma_moe_parent(x); met = meets(x, g, must)
    if met is None: return None
    t = g['tree']; h = x['inheritance']; plan = inherit.tree_as_parents(trainee, t); A = inherit.affinities(plan)
    b, p, w = (by_spark(h.get(k)) for k in ('blue_sparks', 'pink_sparks', 'white_sparks')); dist, surf, sty = pinks(cm, style); aff = A.get(10, 0); gps = [A[i] for i in (11, 12) if i in A]
    if aff < must['aff']: return None
    hits = sorted(([r['name'], w[r['spark']], weight(r)] for r in whites if r['spark'] in w), key=lambda z: -z[2]); green = next((i % 100 for i in t['self']['factors'] if inherit.factor_kind(i) == 'unique'), 0)
    cards = {r['card'] for r in parents}; also = [n['card'] for k, n in t.items() if k != 'self' and n['card'] in cards and n['card'] // 100 not in (g['card'] // 100, trainee // 100)]
    need = sum(b.get(k, 0) for k in blue); order = sorted(b, key=lambda k: -b[k])
    apt = vc.outfit_info(trainee)[2] or [7] * 10; low = lambda i: apt[i] < 7            # (an aptitude below A needs the pink sparks more)
    base = (min(sum(b.values()), 9) * .6 + .3 * need + .8 * min(p.get(dist, 0), 7) + (.8 if low(8 if surf == 11 else 9) else .3) * p.get(surf, 0) + (.8 if low(sty - 17) else .3) * p.get(sty, 0)
            + sum(q * (1.3 + .5 * min(s, 5)) for _, s, q in hits) + .12 * (h.get('white_count') or 0) + 2 * green + 2.5 * len(set(also)))
    mb, mp, mw = (by_spark(h.get(f'main_{k}_factors')) for k in ('blue', 'pink', 'white')); mine = [(r['name'], mw[r['spark']], weight(r)) for r in whites if r['spark'] in mw]
    old_p, old_w = ([by_spark(h.get(f'{side}_{k}_factors')) for side in ('left', 'right')] for k in ('pink', 'white')); bonus = 1 + aff / 400; theirs = sum(weight(r) * d.get(r['spark'], 0) for r in whites for d in old_w); old_dirt = sum(d.get(DIRT, 0) for d in old_p)
    if mode == 'gp':
        best = {dist: 2.2, surf: 1.3, sty: 1.3}
        base = (sum((3.2 if k in blue else 1.2) * n for k, n in mb.items()) + sum(best.get(k, .3) * n for k, n in mp.items()) + 2.2 * green
                + min(4, .1 * theirs + .02 * sum(map(len, old_w))) + .2 * old_dirt + .04 * sum(len(inherit.g1_wins(t[i])) for i in (10, 20) if i in t))
    elif mode == 'ggp': base = sum(2 * q * (1 + s) for _, s, q in mine) + .8 * theirs + .5 * mp.get(DIRT, 0) + .2 * old_dirt
    else: bonus = 1 + (aff + (sum(gps) / len(gps) if gps else 0)) / 200
    wins = [len(inherit.g1_wins(t[i])) for i in ('self', 10, 20) if i in t]; shared = [inherit.shared_g1(t['self'], t[i]) for i in (10, 20) if i in t]
    return dict(g, followers=x.get('follower_num'), blue={k: b[k] for k in order}, pink={k: p[k] for k in dict.fromkeys([dist, surf, sty] + [DIRT] * (mode != 'parent') + [k for n, *_ in must['sparks'] for k in spark_names().get(n, [])]) if k in p}, own=mb | mp, mine=[z[:2] for z in mine], want=[r['spark'] for r in whites], mode=mode, must=met, support=x.get('support_card') or {}, green=green, white=h.get('white_count') or 0,
                hits=[z[:2] for z in hits], aff=aff, wins=wins, shared=shared, also=also if mode == 'parent' else [], need=need, points=base * bonus)


def rank(pool, cm, style, trainee, parents, whites, blue, n=10, must=NO_FILTER, mode='parent'):
    """the n best of search()'s answers. Every main parent gets a share by its usage (at least one, if there are enough places); parents with a high affinity,
    many G1 wins in common and at least four of the wanted white sparks come before the others -> (rows best first, how many answers there were)"""
    R = []
    for x in pool:
        try: R.append(rate(x, cm, style, trainee, parents, whites, blue, must, mode))
        except (KeyError, TypeError, ValueError): pass
    R = [r for r in R if r and r['card'] // 100 != trainee // 100 and len(r['wins']) == 3]; R.sort(key=lambda r: -r['points']); by = collections.defaultdict(list)
    for r in R: by[r['card']].append(r['aff'])
    cut = {c: sorted(v) for c, v in by.items()}; at = lambda c, q: cut[c][int(q * (len(cut[c]) - 1))]; many = min(4, len(whites) // 2)
    if mode == 'ggp':
        for r in R: r['level'] = 0 if len(r['mine']) >= min(3, len(whites)) else 1 if r['mine'] else 2
        return R[:n], len(R)
    def level(r):
        if mode == 'gp':
            b = max([r['own'].get(k, 0) for k in blue], default=0); p = max(r['own'].get(k, 0) for k in pinks(cm, style)); return 0 if b == 3 and p >= 2 and r['green'] >= 2 else 1 if b >= 2 and p and r['green'] else 2
        if r['green'] < 1 or r['need'] < 3 or sum(r['blue'].values()) < 6: return 2
        if r['aff'] >= at(r['card'], .5) and min(r['wins'][1:]) >= 15 and min(r['shared']) >= 14 and len(r['hits']) >= many: return 0
        return 1 if r['aff'] >= at(r['card'], .25) and min(r['shared']) >= 10 and len(r['hits']) >= many - 1 else 2
    for r in R: r['level'] = level(r)
    use = {p['card']: p['use'] ** .5 for p in sorted(parents, key=lambda p: -p['use']) if p['card'] in by}; got = collections.Counter(); out = []
    share = {c: max(1, round(n * u / sum(use.values()))) for c, u in use.items()}
    for lv, quota in ((0, True), (1, True), (0, False), (1, False), (2, False)):
        for r in R:
            if len(out) >= n: break
            if r['level'] == lv and r not in out and (not quota or got[r['card']] < share.get(r['card'], 0)): out.append(r); got[r['card']] += 1
    return sorted(out, key=lambda r: -r['points']), len(R)
