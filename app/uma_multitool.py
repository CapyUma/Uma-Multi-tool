"""Uma Multi-tool - trained umas -> umalator (alpha123.github.io/uma-tools/umalator-global) horse JSON.

Sources (all only READ, never modified):
  * veterans.json saved by your race tools        (--veterans, default: Documents\\Saved races\\veterans.json)
  * UmaLadder Companion finished careers           careers\\*.veteran.json
  * UmaLadder Companion career logs (live or done)  careers\\*.jsonl / *.jsonl.gz   (last state of the run)

Usage:
  python uma_multitool.py                    # all veterans + all companion careers -> output\\
  python uma_multitool.py --live             # only the newest career run (live while you play)
  python uma_multitool.py --live --watch     # keep rewriting output\\live\\current.json as the run goes on
  python uma_multitool.py --score 23523      # only umas with this evaluation (rank) score
  options: --distance short|mile|medium|long  --surface turf|dirt   (which aptitude goes in distance/surfaceAptitude;
           default: the uma's best distance, turf unless dirt is better)   --mood -2..2 (default: career mood, else 2)
"""
import os, sys, json, gzip, glob, re, time, argparse, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import inherit

APP = os.path.dirname(os.path.abspath(__file__))
if sys.stdout is not None: sys.stdout.reconfigure(encoding='utf-8')   # no console when run from the window
HOME = os.path.expanduser('~')


def short_path(p):
    """a path to save: '~' for the user's folder, so the Windows user name isn't in the app's files (os.path.expanduser reads it)"""
    p = os.path.normpath(p); h = os.path.normpath(HOME) + os.sep
    return '~' + os.sep + p[len(h):] if os.path.normcase(p).startswith(os.path.normcase(h)) else p


def no_home(text):
    """an error text without the user's folder"""
    for h in (HOME.replace('\\', '\\\\'), HOME, HOME.replace('\\', '/')): text = re.sub(re.escape(h), '~', text, flags=re.I)
    return text


DEF_VETERANS = os.path.join(HOME, 'Documents', 'Saved races', 'veterans.json')
DEF_COMPANION = os.path.join(os.environ.get('APPDATA', os.path.join(HOME, 'AppData', 'Roaming')), 'moe.umaladder.companion', 'careers')

APT = {1: 'G', 2: 'F', 3: 'E', 4: 'D', 5: 'C', 6: 'B', 7: 'A', 8: 'S'}
STRAT = {1: 'Nige', 2: 'Senkou', 3: 'Sasi', 4: 'Oikomi'}          # umalator spelling ("Sasi")
RUNAWAY_SKILL = 202051
DIST = ('short', 'mile', 'medium', 'long')

UMAS, OUTFITS, EXTRA = {}, {}, {}
SIM_OUTFITS = set()         # outfits the umalator has


def _load_umas():
    ld = lambda f: json.load(open(os.path.join(APP, 'data', f), encoding='utf-8'))
    try: extra = ld('gametora_extra.json')                  # umas and skills GameTora has and the umalator hasn't (data_update.py)
    except (OSError, ValueError): extra = {}
    extra = dict(dict(skills={}, umas={}, jp_skills={}, jp_umas={}), **extra)
    umas, names = ld('umas.json'), ld('outfit_names.json')
    for d, new in ((UMAS, umas), (OUTFITS, names), (EXTRA, extra)): d.clear(); d.update(new)
    SIM_OUTFITS.clear(); SIM_OUTFITS.update(o for u in UMAS.values() for o in u.get('outfits') or {})
    for o, x in EXTRA['umas'].items(): UMAS.setdefault(o[:4], dict(name=['', x['name']], outfits={}))['outfits'].setdefault(o, dict(aptitudes=x['aptitudes'], epithet=x['epithet']))


_load_umas()


def outfit_info(oid):
    """(name, outfit, aptitudes), named as on https://gametora.com/umamusume/characters: the first outfit has no addition ('Tokai Teio', ''),
    others say which it is ('Tokai Teio', '(Anime Collab)'). An outfit newer than data\\outfit_names.json has its in-game title"""
    u = UMAS.get(str(oid)[:4]) or {}
    o = (u.get('outfits') or {}).get(str(oid)) or EXTRA['jp_umas'].get(str(oid)) or {}
    n = OUTFITS.get(str(oid)) or [(OUTFITS.get(f'{str(oid)[:4]}01') or [''])[0] or (u.get('name') or ['', f'uma {oid}'])[-1], None]
    return n[0], f'({n[1]})' if n[1] else '' if n[1] == '' or str(oid).endswith('01') else o.get('epithet', ''), o.get('aptitudes')


def uma_name(oid):
    """Tokai Teio, Tokai Teio (Anime Collab)"""
    return ' '.join(outfit_info(oid)[:2]).strip()


# in-game rank: number 1 = G ... 18 = SS+, 19 = UG, 20-28 = UG1-UG9, 29 = UF, ... (10 per U letter)
RANKS = ['G', 'G+', 'F', 'F+', 'E', 'E+', 'D', 'D+', 'C', 'C+', 'B', 'B+', 'A', 'A+', 'S', 'S+', 'SS', 'SS+'] + \
        [p + l + (str(i) if i else '') for p in 'UL' for l in 'GFEDCBAS' for i in range(10)]


def rank_name(n):
    return RANKS[n - 1] if isinstance(n, int) and 1 <= n <= len(RANKS) else ''


# ---------- normalised record: dict(card, stats[5] spd/sta/pow/gut/wis, style, proper{10}, skills[(id, lv)], rarity, mood, score, created, source)
PROPER_KEYS = ('DistanceShort', 'DistanceMile', 'DistanceMiddle', 'DistanceLong', 'RunningStyleNige', 'RunningStyleSenko',
               'RunningStyleSashi', 'RunningStyleOikomi', 'GroundTurf', 'GroundDirt')
SNAKE = {'DistanceShort': 'proper_distance_short', 'DistanceMile': 'proper_distance_mile', 'DistanceMiddle': 'proper_distance_middle',
         'DistanceLong': 'proper_distance_long', 'RunningStyleNige': 'proper_running_style_nige', 'RunningStyleSenko': 'proper_running_style_senko',
         'RunningStyleSashi': 'proper_running_style_sashi', 'RunningStyleOikomi': 'proper_running_style_oikomi',
         'GroundTurf': 'proper_ground_turf', 'GroundDirt': 'proper_ground_dirt'}


def _tree(make, *args):
    """family tree with sparks (see inherit.py), or None if the file has no usable one"""
    try: return make(*args)
    except (KeyError, TypeError, AttributeError): return None


def from_saved_veteran(x):
    """veterans.json entry (snake_case, as in the game's API)"""
    return dict(card=x['card_id'], stats=[x['speed'], x['stamina'], x['power'], x['guts'], x['wiz']], style=x['running_style'],
                proper={k: x[v] for k, v in SNAKE.items()}, skills=[(s['skill_id'], s.get('level', 1)) for s in x.get('skill_array', [])],
                rarity=x.get('rarity'), mood=None, score=x.get('rank_score'), rank=x.get('rank'), created=x.get('create_time'), source='veterans.json',
                name=x.get('name'), tcid=x.get('trained_chara_id'), nickname=x.get('nickname_id'),
                talent=x.get('talent_level'), tree=_tree(inherit.tree_saved, x))


def from_companion_veteran(x):
    """careers\\*.veteran.json (game client object dump)"""
    g = lambda k: x.get(k, x.get(f'<{k}>k__BackingField'))
    prop = {k: x['_proper' + k] for k in PROPER_KEYS}
    return dict(card=x['_cardId'], stats=[x['_speed'], x['_stamina'], x['_power'], x['_guts'], x['_wiz']], style=x['_runningStyle'],
                proper=prop, skills=[(s[0], s[1]) for s in x.get('skills') or []], rarity=g('Rarity'), mood=None,
                score=x.get('_rankScore'), rank=x.get('_rank'), created=x.get('created') or g('CreateTime'), source='companion veteran',
                tcid=x.get('_id'), nickname=x.get('_nickNameId'), talent=g('TalentLevel'), tree=_tree(inherit.tree_client, x))


def from_career_state(r, path):
    """one state line ("r") of a companion career log"""
    stats = r.get('stats') or [0] * 5
    return dict(card=r['card'], stats=list(stats[:5]), style=r['running_style'], proper=dict(r['proper']),
                skills=[(s[0], s[1]) for s in r.get('skills') or []], rarity=r.get('rarity'),
                mood=(r['mood'] - 3) if isinstance(r.get('mood'), int) and 1 <= r['mood'] <= 5 else None,
                score=None, created=r.get('start_time'), source=f"career log turn {r.get('turn')}", turn=r.get('turn'),
                hints=[tuple(h[:3]) for h in r.get('hints') or [] if isinstance(h, (list, tuple)) and len(h) >= 3],
                skill_points=r.get('sp'), talent=r.get('talent'), evo_progress=[tuple(e[:3]) for e in r.get('evolutions') or [] if len(e) >= 3])


def career_states(path):
    """every state of a career log (.jsonl being written live, or .jsonl.gz), complete: [(state, fields written in that line)].
    The log leaves out fields that didn't change and only names them ("same"); they are filled in from the state before."""
    opener = gzip.open if path.endswith('.gz') else open
    prev = {}
    with opener(path, 'rt', encoding='utf-8', errors='replace') as f:   # read-only; tolerate a half-written last line
        for line in f:
            try: o = json.loads(line)
            except ValueError: continue
            r = o.get('r') if isinstance(o, dict) else None
            if not isinstance(r, dict): continue
            prev = {**{k: prev[k] for k in o.get('same') or [] if k in prev}, **r}
            if prev.get('card'): yield prev, r.keys()


def read_career_log(path):
    """last state of a career log"""
    last = None; g = None; seen = {}
    for s, _ in career_states(path):
        now = {(x['position'], i): x['factors'].count(i) for x in s.get('succession_fired') or [] for i in x['factors']}
        if last is None:
            if not now: g = _start_gains(s)                  # (else the log starts after an inspiration event: gains unknown)
        elif now != seen and g:
            new = [i for (p, i), n in now.items() for _ in range(n - seen.get((p, i), 0))]
            diff = lambda k: [a - b for a, b in zip(s.get(k) or [0] * 5, last.get(k) or [0] * 5)][:5]
            g['events'].append((new, diff('stats'), diff('caps')))
            old = _hint_map(last)
            for h, lv in _hint_map(s).items():
                if lv > old.get(h, 0): g['hints'][h] = g['hints'].get(h, 0) + lv - old.get(h, 0)
            for a, v in s['proper'].items():
                if v > last['proper'].get(a, v): g['apt'][a] = g['apt'].get(a, 0) + v - last['proper'][a]
        last, seen = s, now
    if not last: return None
    legacies = last.get('legacies')
    rec = from_career_state(last, path)
    rec['tree'] = _tree(inherit.tree_career, rec['card'], legacies) if legacies else None
    rec['gains'] = g
    return rec


def _hint_map(s): return {(str(h[0]), h[1]): h[2] for h in s.get('hints') or [] if isinstance(h, (list, tuple)) and len(h) >= 3}


# pink sparks (id without stars) -> aptitude
APT_SPARKS = {11: 'GroundTurf', 12: 'GroundDirt', 21: 'RunningStyleNige', 22: 'RunningStyleSenko', 23: 'RunningStyleSashi',
              24: 'RunningStyleOikomi', 31: 'DistanceShort', 32: 'DistanceMile', 33: 'DistanceMiddle', 34: 'DistanceLong'}


def _start_gains(s):
    """what inspiration gave before the first logged turn: inherited uniques' hints, aptitudes above the outfit's own.
    -> dict(events [(activated sparks, stat gains, max stat gains)], hints {(group, rarity): levels}, apt {aptitude: levels})"""
    base = outfit_info(s['card'])[2]; order = PROPER_KEYS
    letters = {v: k for k, v in APT.items()}
    apt = {k: s['proper'][k] - letters[b] for k, b in zip(order, base or ()) if b in letters and s['proper'].get(k, 0) > letters[b]}
    return dict(events=[], hints={h: lv for h, lv in _hint_map(s).items() if h[0].startswith('9')}, apt=apt)


# ---------- umalator JSON
def to_umalator(rec, distance=None, surface=None, mood=None, extra_skills=()):
    p = rec['proper']
    dist_vals = [p['DistanceShort'], p['DistanceMile'], p['DistanceMiddle'], p['DistanceLong']]
    sty_vals = [p['RunningStyleNige'], p['RunningStyleSenko'], p['RunningStyleSashi'], p['RunningStyleOikomi']]
    d = DIST.index(distance) if distance else max(range(4), key=lambda i: (dist_vals[i], i == 2))
    s_val = p['GroundDirt'] if surface == 'dirt' or (surface is None and p['GroundDirt'] > p['GroundTurf']) else p['GroundTurf']
    style = rec['style'] if rec['style'] in STRAT else 2
    skill_ids = [sid for sid, _ in rec['skills']]
    skill_ids += [int(x) for x in extra_skills if int(x) not in skill_ids]      # planned (selected, not bought yet)
    removed = {int(x) for x in extra_skills if is_negative(x)}      # × debuffs planned for removal
    skill_ids = [int(x) for x in top_skills(skill_ids) if int(x) not in removed]   # gold replaces white, evolved replaces gold
    strategy = rec.get('force_strategy') or ('Oonige' if style == 1 and RUNAWAY_SKILL in skill_ids else STRAT[style])
    # unique skill = the 1xxxx(x)1 skill of this uma; its level is the unique level
    uniq = [lv for sid, lv in rec['skills'] if str(sid).startswith('1') and len(str(sid)) in (5, 6)]
    _, _, base_apt = outfit_info(rec['card'])
    aptitudes = [APT.get(v, 'G') for v in (base_apt or dist_vals + sty_vals + [p['GroundTurf'], p['GroundDirt']])]
    m = mood if mood is not None else (rec['mood'] if rec.get('mood') is not None else 2)
    return {"mood": m, "popularity": 1, "starCount": rec.get('rarity') or 3, "uniqueLv": uniq[0] if uniq else 1,
            "outfitId": str(rec['card']), "speed": rec['stats'][0], "stamina": rec['stats'][1], "power": rec['stats'][2],
            "guts": rec['stats'][3], "wisdom": rec['stats'][4], "strategy": strategy,
            "distanceAptitude": APT.get(dist_vals[d], 'G'), "surfaceAptitude": APT.get(s_val, 'G'),
            "strategyAptitude": style_apt(rec, strategy), "aptitudes": aptitudes,
            "skills": [str(sid) for sid in skill_ids]}


# running styles for the style menus: (umalator name, shown name). Runaway uses the Front aptitude.
STRATEGIES = (('Oonige', 'Runaway'), ('Nige', 'Front'), ('Senkou', 'Pace'), ('Sasi', 'Late'), ('Oikomi', 'End'))
_STYLE_IDX = {'Oonige': 0, 'Nige': 0, 'Senkou': 1, 'Sasi': 2, 'Oikomi': 3}


def style_apt(rec, strategy):
    """the uma's aptitude letter for a running style"""
    p = rec['proper']
    vals = [p['RunningStyleNige'], p['RunningStyleSenko'], p['RunningStyleSashi'], p['RunningStyleOikomi']]
    return APT.get(vals[_STYLE_IDX.get(strategy, 1)], 'G')


def default_strategy(rec):
    """the uma's own style (umalator name), Runaway if it has the Runaway skill"""
    return to_umalator(dict(rec, force_strategy=None))['strategy']


def restyle(u, rec, strategy):
    """umalator uma JSON with another running style (and the uma's aptitude for it)"""
    return dict(u, strategy=strategy, strategyAptitude=style_apt(rec, strategy)) if strategy else u


# epithet (title) "Independent Learner" = career finished with Independent Training (game master data: text_data 130, id 394)
INDEPENDENT_NICKNAMES = {394}


def is_independent(rec):
    return rec.get('nickname') in INDEPENDENT_NICKNAMES


_SK = None


def skills_db():
    """{skill id: (name, group id, rarity)} from data\\skill_data / skill_meta / skillnames (uma-tools)"""
    global _SK
    if _SK is None:
        ld = lambda f: json.load(open(os.path.join(APP, 'data', f), encoding='utf-8'))
        sd, meta, names = ld('skill_data.json'), ld('skill_meta.json'), ld('skillnames.json')
        _SK = {sid: ((names.get(sid) or [sid])[0], str(meta.get(sid, {}).get('groupId', '')), v.get('rarity'))
               for sid, v in sd.items()}
        for sid, x in EXTRA['skills'].items(): _SK.setdefault(sid, (x['name'], x['group'], x['rarity']))
        # an evolved skill is shown with its uma's name, e.g. "Teio Step (Tokai Teio)"
        evolutions(0); whose = {}
        for card, es in _EVO.items():
            for x in es:
                n = outfit_info(card)[0]
                if n and n not in whose.setdefault(str(x['new']), []): whose[str(x['new'])].append(n)
        for sid, ns in whose.items():
            if sid in _SK: _SK[sid] = (f"{_SK[sid][0]} ({' / '.join(ns)})",) + _SK[sid][1:]
    return _SK


_SIM = None


def in_sim(sid):
    """the umalator has this skill (data/skill_data.json)"""
    global _SIM
    if _SIM is None: _SIM = set(_ld('skill_data.json'))
    return str(sid) in _SIM


def sim_fit(u):
    """uma for the umalator without what it doesn't have: one unknown skill makes it ignore the whole link, an unknown outfit makes it hang.
    What was left out is noted in LEFT_OUT (the window tells the user)"""
    drop = [s for s in u['skills'] if not in_sim(s)]; no_outfit = bool(u.get('outfitId')) and u['outfitId'] not in SIM_OUTFITS
    if not drop and not no_outfit: return u
    db = skills_db()
    LEFT_OUT.update([f"the outfit of {uma_name(u['outfitId'])}"] * no_outfit + [db.get(s, (f'skill {s}',))[0] for s in drop])
    return dict(u, skills=[s for s in u['skills'] if s not in drop], outfitId='' if no_outfit else u.get('outfitId', ''))


LEFT_OUT = set()


def unknown(recs):
    """what these umas have that the app's lists don't -> (outfits, skills, hints without a skill, things GameTora knows but the umalator can't simulate or global doesn't have), sets of ids"""
    admit_jp(recs); db = skills_db(); groups = {(g, r) for _, g, r in db.values()}; of, sk, hi, sim = set(), set(), set(), set()
    for rec in recs:
        for c in {rec['card'], *(n.get('card') for n in (rec.get('tree') or {}).values() if n)}:
            if c and str(c) not in OUTFITS: of.add(str(c))
        if str(rec['card']) in OUTFITS and str(rec['card']) not in SIM_OUTFITS: sim.add(str(rec['card']))
        for s, _ in rec['skills']:
            if str(s) not in db: sk.add(str(s))
            elif not in_sim(s): sim.add(str(s))
        hi.update(f'{g}/{r}' for g, r, _ in rec.get('hints') or [] if (str(g), r) not in groups)
    return of, sk, hi, sim


def only_jp(i): return str(i) in EXTRA['jp_skills'] or str(i) in EXTRA['jp_umas']


def admit_jp(recs):
    """skills only the Japanese server has are not in skills_db, so nothing lists them, until one of these umas has the skill (or a hint for it)"""
    global _CHAINS, _GROUPS, _BASE
    db = skills_db(); jp = EXTRA['jp_skills']
    if not jp: return
    new = {str(s) for r in recs for s, _ in r['skills'] if str(s) not in db and str(s) in jp}
    groups = {(g, r) for _, g, r in db.values()}; hints = {(str(g), r) for rec in recs for g, r, _ in rec.get('hints') or []} - groups
    if hints: new |= {k for k, x in jp.items() if (x['group'], x['rarity']) in hints}
    if not new: return
    _SK.update({k: (jp[k]['name'], jp[k]['group'], jp[k]['rarity']) for k in new}); _CHAINS = _GROUPS = _BASE = None


def reload_data():
    """reads the lists in data\\ again (after an update)"""
    global _SK, _EVO, _CS, _CHAINS, _GROUPS, _BASE, _CO, _KK, _ORDER, _SIM
    _load_umas(); _SK = _EVO = _CS = _CHAINS = _GROUPS = _BASE = _CO = _KK = _ORDER = _SIM = None
    skills_db()


_EVO = None


def evolutions(card):
    """evolved skills of an outfit on the global server: [dict(new, old, groups)] (data/evolutions.json, GameTora)"""
    global _EVO
    if _EVO is None:
        try: _EVO = json.load(open(os.path.join(APP, 'data', 'evolutions.json'), encoding='utf-8'))
        except Exception: _EVO = {}
    return [dict(e, new=str(e['new']), old=str(e['old'])) for e in _EVO.get(str(card), []) if 'en' in e.get('servers', [])]


def evolved_of():
    """{evolved skill id: gold skill id} for all outfits"""
    evolutions(0)
    return {str(x['new']): str(x['old']) for es in _EVO.values() for x in es}


def evo_status(rec):
    """{evolved skill id: (met True/False/None, 'groups met / groups')}. Conditions come in groups: any condition of a
    group is enough, every group is needed. Progress is the companion's list, in the same order as the evolutions."""
    evs = evolutions(rec['card']); prog = rec.get('evo_progress') or []
    out = {}
    if not prog or len(prog) != sum(sum(e['groups']) for e in evs):
        return {e['new']: (None, '') for e in evs}               # no progress data / different evolution list
    i = 0
    for e in evs:
        ok = []
        for n in e['groups']:
            ok.append(any(p[2] >= p[1] for p in prog[i:i + n])); i += n
        out[e['new']] = (all(ok), f'{sum(ok)}/{len(ok)}')
    return out


def owned_ids(rec):
    """skills the uma has, counting the white / ○ skill under an owned gold / ◎ skill and the gold under an evolved one"""
    db = skills_db(); chains = _chains(); evo = evolved_of()
    have = {str(s) for s, _ in rec['skills'] if not is_negative(s)}     # an owned × skill is a debuff, not a skill
    for s in list(have):
        if s in evo: have.add(evo[s])
    for s in list(have):
        if s in db:
            ch = chains.get(db[s][1], [])
            if s in ch: have.update(ch[:ch.index(s)])
    return have


def debuffs(rec):
    """× (negative) skills the uma has; they can be removed in the Learn Skills list, and the ○ / ◎ / gold skill of the
    same group then costs the removal too"""
    return [str(s) for s, _ in rec['skills'] if is_negative(s)]


def chain_of(rec, sid):
    """buying chain of a skill's group for this uma: [owned × debuff] + ○ + ◎ + gold"""
    db = skills_db(); sid = str(sid)
    if sid not in db: return [sid]
    g = db[sid][1]
    return [x for x in debuffs(rec) if db[x][1] == g] + _chains().get(g, [] if is_negative(sid) else [sid])


def top_skills(ids):
    """skill list as the game keeps it: only the highest skill of each chain (gold replaces white, ◎ replaces ○,
    evolved replaces gold)"""
    db = skills_db(); chains = _chains(); evo = evolved_of()
    ids = [str(x) for x in ids]; drop = {evo[x] for x in ids if x in evo}
    for x in ids:
        if x in db and x not in evo:
            ch = chains.get(db[x][1], [])
            if x in ch: drop.update(ch[:ch.index(x)])
    return [x for x in dict.fromkeys(ids) if x not in drop]


_CS = None


def own_skills(rec):
    """skills of the outfit that can be learnt without a hint: innate ones, and awakening ones up to the uma's
    awakening level (level 2 unlocks the 1st, 3 the 2nd ...). Unknown level: all. (data/card_skills.json, GameTora)"""
    global _CS
    if _CS is None:
        try: _CS = json.load(open(os.path.join(APP, 'data', 'card_skills.json'), encoding='utf-8'))
        except Exception: _CS = {}
    c = _CS.get(str(rec['card'])) or {}
    t = rec.get('talent'); aw = c.get('awakening') or []
    aw = aw[:max(0, t - 1)] if isinstance(t, int) else aw
    db = skills_db()
    return [str(s) for s in (c.get('innate') or []) + aw if str(s) in db]       # (JP-only skills left out)


def buyable(rec):
    """skills the uma can learn now (its skill hints) -> [(skill id, name, hint level, gold)], not yet bought.
    Groups with ◎/○ variants list both (◎ is the upgrade); the negative × variant is left out."""
    db = skills_db(); have = owned_ids(rec)
    by = {}
    for sid, (name, g, rar) in db.items(): by.setdefault((g, rar), []).append(sid)
    out = []
    for g, rar, lv in rec.get('hints') or []:
        ids = sorted(by.get((str(g), rar), []))
        for sid in ids:
            if sid in have or is_negative(sid): continue             # drop the × / negative variant
            out.append((sid, db[sid][0], lv, rar == 2))
    # the outfit's own skills (innate / awakening): learnable without a hint; a gold one brings its white skill along
    listed = {x[0] for x in out}
    hint = {(str(g), r): l for g, r, l in rec.get('hints') or []}
    chains = _chains()
    for sid in own_skills(rec):
        ch = [x for x in chains.get(db[sid][1], [sid]) if not db[x][0].rstrip().endswith('×')]
        for x in ch[:ch.index(sid) + 1] if sid in ch else [sid]:
            if x in have or x in listed: continue
            out.append((x, db[x][0], hint.get((db[x][1], db[x][2]), 0), db[x][2] == 2)); listed.add(x)
    # owned × debuffs: can be removed (cost extra)
    for x in debuffs(rec):
        if x in db and x not in listed:
            out.append((x, db[x][0], hint.get((db[x][1], db[x][2]), 0), 'debuff')); listed.add(x)
    # evolved skills: offered where their gold skill can be learnt (or is owned); same cost as the gold skill
    listed = {x[0]: x for x in out}
    for e in evolutions(rec['card']):
        if e['new'] in have or e['new'] not in db: continue
        if e['old'] in listed or e['old'] in have:
            lv = listed[e['old']][2] if e['old'] in listed else ''
            out.append((e['new'], db[e['new']][0], lv, 'evolved'))
    out.sort(key=lambda x: skill_order(x[0]))         # same order as the game's Learn Skills list
    return out


_CHAINS = None


def _chains():
    """skill group -> its skills in buying order (white before gold, ○ before ◎), like uma-tools costForId"""
    global _CHAINS
    if _CHAINS is None:
        db = skills_db(); _CHAINS = {}
        sym = lambda n: 0 if n.rstrip().endswith('○') else 1 if n.rstrip().endswith('◎') else 0
        for sid in sorted(db, key=lambda x: (db[x][2] or 0, sym(db[x][0]), -int(x))):
            if is_negative(sid): continue                     # negative variants are not part of the buying chain
            _CHAINS.setdefault(db[sid][1], []).append(sid)
    return _CHAINS


_GROUPS = None


def is_negative(sid):
    """negative variant sharing a group with buyable skills: "×" skills, and the white xxxxx3 skill of a group that
    has ○ / ◎ or gold skills (Gatekept, Wallflower, Inner / Outer Post Averseness)"""
    global _GROUPS
    db = skills_db(); sid = str(sid)
    if sid not in db: return False
    name, g, rar = db[sid]
    if name.rstrip().endswith('×'): return True
    if _GROUPS is None:
        _GROUPS = {}
        for k, (n, gg, r) in db.items(): _GROUPS.setdefault(gg, []).append(k)
    return (rar == 1 and sid.endswith('3') and not name.rstrip().endswith(('○', '◎')) and len(_GROUPS.get(g, [])) > 1
            and int(sid[-1]) == max(int(x[-1]) for x in _GROUPS[g] if db[x][2] == 1))


def hinted_cost(base, hint, fast_learner=False):
    """game rule: hint Lv1-5 = 10/20/30/35/40 % off, +10 % with the Fast Learner status; rounded down"""
    hint = hint or 0
    off = (0.1 * hint if hint <= 3 else 0.3 + 0.05 * (hint - 3)) + (0.1 if fast_learner else 0)
    return int(base * (1 - off) + 1e-9)


_BASE = None


def _base_cost(sid):
    global _BASE
    if _BASE is None:
        meta = json.load(open(os.path.join(APP, 'data', 'skill_meta.json'), encoding='utf-8'))
        _BASE = {k: x['cost'] for k, x in (EXTRA['jp_skills'] | EXTRA['skills']).items()} | {k: v.get('baseCost', 0) for k, v in meta.items()}
    return _BASE.get(str(sid), 0)


def skill_costs(rec, planned=(), fast_learner=False):
    """-> (SP cost of each learnable / planned skill if bought now, total SP of all planned skills).
    A ◎ / gold skill also costs the ○ / white skill before it unless that is owned; when both are planned,
    the earlier one is paid once."""
    db = skills_db(); evo = evolved_of()
    owned = owned_ids(rec)
    hint = {(str(g), r): lv for g, r, lv in rec.get('hints') or []}
    def step(sid): return hinted_cost(_base_cost(sid), hint.get((db[sid][1], db[sid][2]), 0), fast_learner)
    def cost(sid):
        if sid in evo: return 0 if evo[sid] in owned else cost(evo[sid])     # evolved = cost of its gold skill
        c = 0
        for x in chain_of(rec, sid):
            if x not in owned: c += step(x)
            if x == sid: break
        return c
    planned = [str(p) for p in planned if str(p) in db and str(p) not in owned]
    each = {sid: cost(sid) for sid, *_ in buyable(rec)}
    for p in planned: each.setdefault(p, cost(p))
    total = 0
    for g in {db[p][1] for p in planned if p not in evo}:   # an evolved skill costs nothing on top of its gold skill                    # per group: pay the chain up to the highest planned skill once
        chain = chain_of(rec, next(p for p in planned if db[p][1] == g and p not in evo))
        top = max((p for p in planned if db[p][1] == g and p not in evo), key=lambda p: chain.index(p) if p in chain else -1)
        total += cost(top)
    return each, total


# ---------- finished veterans: what each skill is worth (distance lost without it)
def career_log_for(rec, path):
    """the companion career log of a finished uma, or None. Companion veteran files share the log's name; otherwise
    a log of the same outfit whose final skills are the veteran's skills."""
    folder = os.path.join(DEF_COMPANION, 'careers')
    if path and path.endswith('.veteran.json'):
        base = path[:-len('.veteran.json')]
        for ext in ('.jsonl.gz', '.jsonl'):
            if os.path.exists(base + ext): return base + ext
    want = {str(s) for s, _ in rec['skills']}
    for f in sorted(glob.glob(os.path.join(folder, f"{rec['card']}_*.jsonl*")), reverse=True):
        try:
            last = read_career_log(f)
            if last and {str(s) for s, _ in last['skills']} == want: return f
        except Exception: pass
    return None


_PH = {}


def purchase_hints(log):
    """{(group, rarity): hint level when that skill was bought} from a career log: the hint level in the turn before
    the skill appeared (bought skills drop out of the hint list). Skills bought along with a gold / ◎ skill included."""
    key = (log, os.path.getmtime(log))
    if key in _PH: return _PH[key]
    db = skills_db(); chains = _chains(); evo = evolved_of()
    last_hint, owned, got = {}, set(), {}
    for r, _ in career_states(log):
        if r.get('skills') is None: continue
        now = {str(x[0]) for x in r['skills']}
        for sid in now - owned:
            s2 = evo.get(sid, sid)                         # evolved: bought as its gold skill
            if s2 not in db: continue
            ch = chains.get(db[s2][1], [s2])
            for x in (ch[:ch.index(s2) + 1] if s2 in ch else [s2]):
                k = (db[x][1], db[x][2])
                if k not in got: got[k] = last_hint.get(k, 0)
        owned |= now
        for h in r.get('hints') or []:
            if isinstance(h, (list, tuple)) and len(h) >= 3: last_hint[(str(h[0]), h[1])] = h[2]
    _PH[key] = got
    return got


def owned_value_cost(rec, sid, hints=None, fast_learner=False):
    """SP the uma paid for an owned skill (whole chain: white + gold, ○ + ◎; evolved = its gold skill), with the hint
    levels at purchase (hints from purchase_hints) or none. None for skills that are not bought (unique, ×)."""
    db = skills_db(); sid = str(sid); evo = evolved_of(); hints = hints or {}
    s2 = evo.get(sid, sid)
    if s2 not in db or is_negative(s2): return None
    if db[s2][2] in (3, 4, 5) and not s2.startswith('9'): return None          # own unique skill: not bought
    ch = _chains().get(db[s2][1], [s2])
    return sum(hinted_cost(_base_cost(x), hints.get((db[x][1], db[x][2]), 0), fast_learner)
               for x in (ch[:ch.index(s2) + 1] if s2 in ch else [s2]))


def owned_step_cost(rec, sid, hints=None, fast_learner=False):
    """SP an owned skill cost on its own, on top of the skills before it in its chain (evolved = its gold skill's step),
    with the hint levels at purchase. None for skills that are not bought."""
    if owned_value_cost(rec, sid, hints) is None: return None
    db = skills_db(); s2 = evolved_of().get(str(sid), str(sid)); hints = hints or {}
    return hinted_cost(_base_cost(s2), hints.get((db[s2][1], db[s2][2]), 0), fast_learner)


def total_base_sp(rec):
    """total SP cost of all the uma's bought skills before any discount (white / ○ skills under a gold / ◎ counted;
    evolved = its gold skill; own unique and × skills not counted)"""
    return sum(owned_value_cost(rec, x) or 0 for x in top_skills([s for s, _ in rec['skills']]))


def removal_link(rec, race, distance, surface, mood, opts):
    """for umalator_site.Session.removals: (compare link of the uma against itself, its skills to leave out one by one)
    (the umalator's Skill table can't value owned skills: they show 0 there, and a lower version (white under gold, ○ under ◎) shows
    a negative number that is only the loss from downgrading, about a quarter to two thirds of what the skill is worth)"""
    full = to_umalator(rec, distance, surface, mood)
    url = UMALATOR + '#' + _pack(alpha_state(race, full, full, opts, hint_levels(rec), chartMode='all'))
    return url, [str(x) for x in full['skills'] if not is_negative(x) and in_sim(x)]


def veteran_as_career(rec, path=None):
    """a finished uma as if its career were still in progress, before buying skills -> (career-like rec, ticks, note).
    With its career log: the last turn with skill hints (every skill it could learn, with hint levels); SP = what it spent.
    Without: its bought skills become learnable at base cost (hint levels unknown); SP = their total base cost.
    The bought skills are ticked."""
    db = skills_db()
    log = career_log_for(rec, path)
    bought = [str(s) for s, _ in rec['skills']]
    if log:
        last_h = None                                    # the last time its hints changed: before the skills were bought at the end
        for r, written in career_states(log):
            if 'hints' in written and r.get('hints') and r.get('skills') is not None: last_h = r
        if last_h:
            c = from_career_state(last_h, log)
            have = {str(s) for s, _ in c['skills']}
            final = read_career_log(log)
            spent = (c.get('skill_points') or 0) - ((final or {}).get('skill_points') or 0)
            c = dict(c, stats=list(rec['stats']), score=rec.get('score'), rank=rec.get('rank'), skill_points=max(0, spent),
                     tcid=rec.get('tcid'), nickname=rec.get('nickname'), name=rec.get('name'), tree=rec.get('tree'), gains=(final or {}).get('gains'))
            ticks = []
            for sid in top_skills([x for x in bought if x not in have]):
                if sid in db and not is_negative(sid): ticks = toggle_planned(c, ticks, sid)
            # the cost model can be a few SP off the game's: never less SP than its own build costs here
            c['skill_points'] = max(c['skill_points'], skill_costs(c, ticks)[1])
            return c, ticks, (f'from its career log ({os.path.basename(log)}): all skills it could learn on turn '
                              f'{last_h.get("turn")}, with their hint levels; {c["skill_points"]} SP (what it spent)')
    # no log: unbought = only its own unique skill(s); the bought skills are offered at base cost
    own_unique = [(s, lv) for s, lv in rec['skills'] if str(s) in db and db[str(s)][2] in (3, 4, 5) and not str(s).startswith('9')]
    hints = {}
    evo = evolved_of()
    for sid in top_skills(bought):
        s2 = evo.get(sid, sid)
        if s2 not in db or is_negative(s2) or (db[s2][2] in (3, 4, 5) and not s2.startswith('9')): continue
        ch = _chains().get(db[s2][1], [s2])
        for x in (ch[:ch.index(s2) + 1] if s2 in ch else [s2]): hints[(db[x][1], db[x][2])] = 0
    c = dict(rec, skills=own_unique, hints=[(int(g) if str(g).isdigit() else g, r, lv) for (g, r), lv in hints.items()],
             skill_points=total_base_sp(rec), turn=None, source='veteran copy')
    ticks = []
    for sid in top_skills(bought):
        if sid in db and not is_negative(sid) and sid not in {str(s) for s, _ in own_unique}: ticks = toggle_planned(c, ticks, sid)
    return c, ticks, f'no career log: its bought skills at base cost (hint levels unknown); {c["skill_points"]} SP (their base cost)'


def assume_bought(rec, planned):
    """the uma as if the ticked skills were bought (ticked × debuffs removed)"""
    planned = [str(p) for p in planned]
    removed = {p for p in planned if is_negative(p)}
    skills = [(s, lv) for s, lv in rec['skills'] if str(s) not in removed]
    skills += [(int(p), 1) for p in planned if p not in removed and p not in {str(s) for s, _ in skills}]
    return dict(rec, skills=skills)


def step_cost(rec, sid, fast_learner=False):
    """SP for this skill alone, on top of the ones before it in its chain (an evolved skill: 0)"""
    db = skills_db(); sid = str(sid)
    if sid in evolved_of() or sid not in db: return 0
    hint = {(str(g), r): lv for g, r, lv in rec.get('hints') or []}
    return hinted_cost(_base_cost(sid), hint.get((db[sid][1], db[sid][2]), 0), fast_learner)


def toggle_planned(rec, planned, sid):
    """Tick / untick a skill like the game does:
    ticking a gold or ◎ skill also ticks the white / ○ skill(s) before it (unless already owned);
    unticking a white / ○ skill also unticks the gold / ◎ skill(s) that need it."""
    db = skills_db(); owned = owned_ids(rec); evo = evolved_of()
    planned = [str(x) for x in planned]; sid = str(sid)
    if sid in evo:                                    # evolved skill: needs its gold skill (and that one's white skill)
        if sid in planned: return [x for x in planned if x != sid]
        planned = toggle_planned(rec, planned, evo[sid]) if evo[sid] not in planned and evo[sid] not in owned else planned
        return planned + [sid]
    chain = chain_of(rec, sid)
    i = chain.index(sid) if sid in chain else 0
    if sid in planned:
        drop = set(chain[i:])
        drop |= {n for n, o in evo.items() if o in drop}               # and the evolved skill built on it
        return [x for x in planned if x not in drop]
    for x in chain[:i + 1]:
        if x not in owned and x not in planned: planned.append(x)
    return planned


# ---------- umalator share links (race conditions + uma + hint levels in the link)
UMALATOR = 'https://alpha123.github.io/uma-tools/umalator-global/'
# uma-tools enums: season 1 Spring 2 Summer 3 Autumn 4 Winter 5 Sakura; ground 1 Firm 2 Good 3 Soft 4 Heavy;
# weather 1 Sunny 2 Cloudy 3 Rainy 4 Snowy; time 1 Morning 2 Midday 3 Evening 4 Night
SEASONS = ['Spring', 'Summer', 'Autumn', 'Winter', 'Sakura']
GROUNDS = ['Firm', 'Good', 'Soft', 'Heavy']
WEATHERS = ['Sunny', 'Cloudy', 'Rainy', 'Snowy']
TIMES = ['Morning', 'Midday', 'Evening', 'Night']
INOUT = {1: '', 2: 'inner', 3: 'outer', 4: 'outer>inner'}
TURNS = {1: 'Right-handed', 2: 'Left-handed', 3: 'Straight', 4: 'Straight'}
_CO = None
_ld = lambda f: json.load(open(os.path.join(APP, 'data', f), encoding='utf-8'))


def tracks():
    """{track name: [course dict(id, distance, surface 1 turf / 2 dirt, inout, turn, label)]} (GameTora data)"""
    out = {}
    for tid, t in _ld('racetracks.json').items():
        cs = t['courses']; seen = {}
        for c in cs:
            lab = f"{c['distance']}m {'Turf' if c['surface'] == 1 else 'Dirt'}" + (f" ({INOUT[c['inout']]})" if INOUT.get(c['inout']) else '')
            seen[lab] = seen.get(lab, 0) + 1
            c = dict(c, label=lab, track=t['name'])
            if seen[lab] > 1: c['label'] = f"{lab} [{c['id']}]"          # two layouts with the same distance
            out.setdefault(t['name'], []).append(c)
    return out


def courses():
    """{courseId: course dict} for every course"""
    global _CO
    if _CO is None:
        _CO = {c['id']: c for cs in tracks().values() for c in cs}
    return _CO


def in_umalator(course_id):
    """the umalator only simulates the courses in its own course data"""
    return str(course_id) in _ld('course_data.json')


LOH = 1000                      # League of Heroes 3 is event number 1003 wherever the app has a CM number


def event_tag(cm):
    """CM24, LOH3"""
    try: n = int(cm)
    except (TypeError, ValueError): return 'CM' + str(cm)
    return f'LOH{n - LOH}' if n > LOH else f'CM{n}'


def cm_list():
    """{cm number: CM dict(name, courseId, ground, season, weather, time, source...)} (GameTora data, tools/update_cm_data.py)"""
    try: loh = _ld('loh_list.json')                         # (League of Heroes: LOH + its number, see event_tag)
    except (OSError, ValueError): loh = []
    return {c['cm']: c for c in _ld('cm_list.json')} | {LOH + c['cm']: c for c in loh}


def dist_type(metres):
    return 0 if metres <= 1400 else 1 if metres <= 1800 else 2 if metres <= 2400 else 3


def course_aptitudes(course_id):
    """(distance, surface) words for to_umalator from a course"""
    c = courses().get(int(course_id))
    return (DIST[dist_type(c['distance'])], 'turf' if c['surface'] == 1 else 'dirt') if c else (None, None)


def decode_link(url):
    """settings stored in an umalator share link (the part after #)"""
    import base64, urllib.parse
    h = url.split('#', 1)[1] if '#' in url else url
    return json.loads(gzip.decompress(base64.b64decode(urllib.parse.unquote(h.strip()))).decode('utf-8'))


def race_from_link(url):
    """race dict (courseId, season, ground, weather, time) from an umalator share link"""
    o = decode_link(url); r = o.get('racedef') or {}
    return dict(courseId=int(o['courseId']), season=r.get('season', 1), ground=r.get('ground', 1),
                weather=r.get('weather', 1), time=r.get('time', 2))


def hint_levels(rec):
    """{skill id: hint level} for every skill covered by the uma's hints (○ and ◎ share the hint)"""
    db = skills_db(); lv = {(str(g), r): l for g, r, l in rec.get('hints') or []}
    return {sid: lv[(g, r)] for sid, (n, g, r) in db.items() if (g, r) in lv and in_sim(sid)}


KACHI = 'https://kachi-dev.github.io/uma-tools/umalator-global/'
DEFAULT_SEED = 2615953739
# simulation settings shared by both sites: pos keep, spot struggle, wit checks for skills, seed, number of races
DEFAULT_OPTS = dict(posKeep=True, spotStruggle=True, witChecks=True, seed=DEFAULT_SEED, nsamples=100)


def _pack(o):
    import base64, urllib.parse
    raw = gzip.compress(json.dumps(o, separators=(',', ':')).encode('utf-8'))
    return urllib.parse.quote(base64.b64encode(raw).decode('ascii'), safe='')


def _racedef(race):
    return dict(ground=race.get('ground', 1), weather=race.get('weather', 1), season=race.get('season', 1),
                time=race.get('time', 2), grade=100)


def alpha_state(race, uma1, uma2=None, opts=None, hints=None, **more):
    """settings for an umalator share link"""
    op = dict(DEFAULT_OPTS, **(opts or {})); uma1, uma2 = sim_fit(uma1), sim_fit(uma2) if uma2 else None
    if more.get('debufUma'): more['debufUma'] = sim_fit(more['debufUma'])
    o = dict(courseId=int(race['courseId']), nsamples=int(op['nsamples']), seed=int(op['seed']),
             usePosKeep=bool(op['posKeep']), useCompeteTop=bool(op['spotStruggle']), useIntChecks=bool(op['witChecks']),
             racedef=_racedef(race), hintLevels=hints or {}, uma1=uma1, uma2=uma2 or uma1)
    o.update(more)
    return o


# the umalator's own default uma (its bundle.js: no outfit, 1600/1300/1100/800/1100, Pace, S/A/A, no skills): a link slot
# with this looks just as if the link had left it alone (a link must have both umas, or the site ignores the whole link)
UMALATOR_DEFAULT_UMA = {"mood": 2, "popularity": 1, "starCount": 3, "uniqueLv": 1, "outfitId": "", "speed": 1600,
                        "stamina": 1300, "power": 1100, "guts": 800, "wisdom": 1100, "strategy": "Senkou",
                        "distanceAptitude": "S", "surfaceAptitude": "A", "strategyAptitude": "A",
                        "aptitudes": ["S", "S", "S", "S", "A", "A", "A", "A", "A", "A"], "skills": []}


def umalator_link(rec, race, page='', distance=None, surface=None, mood=None, extra_skills=(), opts=None, uma2=None, debuf=None):
    """link that opens the umalator with this race (course + conditions), settings, the uma as uma 1 (uma 2 = uma2 or the
    same uma) and its skill hint levels. page '' = compare, 'skills' = skill table, 'stamina' = stamina calculator."""
    uma = to_umalator(rec, distance, surface, mood, extra_skills)
    more = dict(chartMode='all')
    if debuf: more['debufUma'] = debuf
    return UMALATOR + page + '#' + _pack(alpha_state(race, uma, uma2, opts, hint_levels(rec), **more))


def chart_link(rec, race, skills, distance=None, surface=None, mood=None, opts=None):
    """umalator Skill table link that tests only these skills on the uma as it is now (bought skills only)"""
    uma = to_umalator(rec, distance, surface, mood)
    return UMALATOR + 'skills#' + _pack(alpha_state(race, uma, None, opts, hint_levels(rec), chartMode='selected',
                                                     chartSkills=[str(x) for x in skills if in_sim(x)]))


def kachi_uma(u):
    """umalator uma JSON -> Kachi Dev's uma fields"""
    return {k: u[k] for k in ('outfitId', 'speed', 'stamina', 'power', 'guts', 'wisdom', 'strategy', 'distanceAptitude',
                              'surfaceAptitude', 'strategyAptitude', 'mood', 'skills')} | {'forcedSkillPositions': {}}


_KK = None


def kachi_known():
    """(skill ids, outfit ids) Kachi Dev's umalator has (data/kachi_known.json); None if unknown"""
    global _KK
    if _KK is None:
        try:
            d = json.load(open(os.path.join(APP, 'data', 'kachi_known.json'), encoding='utf-8'))
            _KK = (set(d['skills']), set(d['outfits']))
        except Exception: _KK = (None, None)
    return _KK


def real_stat(x):
    """the game halves stats past 1200: 1400 shown = 1300 real"""
    return x if x <= 1200 else 1200 + (x - 1200) / 2


def shown_stat(real):
    """inverse of real_stat: the value to enter for a real stat (1300 real -> 1400)"""
    return real if real <= 1200 else 1200 + (real - 1200) * 2


# skills that take a little HP in the game but all of it on Kachi Dev: Nothing Ventured, Risky Business, It's All or Nothing (evolved)
KACHI_DRAIN = ('202031', '202032', '104901111')
KACHI_DRAIN_STAMINA = 0.98        # left out there, with this share of the real stamina instead

# skills Kachi Dev lists but can't read: its simulator crashes on them (every listed skill was tried on 2026-12-24). Defeatist, Trick (Front / Rear), Tantalizing
# Trick, the four Frenzied ones, Catch 'Em Off Guard, Oppression, Racing Spirit: Wit, Presents from X and Dreams Donned with Pride! (own and inherited)
KACHI_CRASH = {'200411', '200771', '200772', '200781', '200791', '200801', '200811', '200821', '202361', '202362', '210131', '110231', '910231', '120011', '920011'}


def kachi_drains(u):
    """names of the uma's KACHI_DRAIN skills"""
    return [skills_db()[s][0] for s in u['skills'] if s in KACHI_DRAIN]


def kachi_fit(u):
    """uma for Kachi Dev: KACHI_DRAIN skills are swapped for 2 % less real stamina, and skills / outfit it doesn't know are left out (they would make it ignore the whole link), as are KACHI_CRASH skills.
    -> (uma, [left-out skill names], outfit left out?)"""
    sk, of = kachi_known(); u = kachi_uma(u); db = skills_db()
    if kachi_drains(u):
        u['stamina'] = round(shown_stat(KACHI_DRAIN_STAMINA * real_stat(u['stamina'])))
        u['skills'] = [s for s in u['skills'] if s not in KACHI_DRAIN]
    drop = [s for s in u['skills'] if s in KACHI_CRASH or sk is not None and s not in sk]
    u['skills'] = [s for s in u['skills'] if s not in drop]
    no_outfit = of is not None and u['outfitId'] not in of
    if no_outfit: u['outfitId'] = ''
    return u, [db.get(s, (s,))[0] for s in drop], no_outfit


def kachi_link(race, uma1, uma2=None, opts=None, mood=2):
    """Kachi Dev umalator link (compare page). Settings mapped: pos keep -> posKeepMode Approximate / None,
    spot struggle -> leadCompetition, wit checks -> skillWisdomCheck; Kachi's own Dueling stays on (its default)."""
    op = dict(DEFAULT_OPTS, **(opts or {}))
    o = dict(courseId=int(race['courseId']), nsamples=int(op['nsamples']), seed=int(op['seed']),
             posKeepMode=1 if op['posKeep'] else 0, racedef=dict(_racedef(race), mood=mood),
             uma1=kachi_fit(uma1)[0], uma2=kachi_fit(uma2 or uma1)[0],
             witVarianceSettings=dict(syncRng=False, skillWisdomCheck=bool(op['witChecks']), rushedKakari=True),
             competeFight=True, leadCompetition=bool(op['spotStruggle']))
    return KACHI + '#' + _pack(o)


def random_seed():
    import random
    return random.getrandbits(32)


_LABELS = None


def labels(refresh=False):
    """{(card, rank score, speed): label} from veterans.json's "name" field (read-only). Labels come only from
    veterans.json / UmaLadder data - never from screenshots or race files."""
    global _LABELS
    if _LABELS is not None and not refresh: return _LABELS
    _LABELS = {}
    try:
        for x in json.load(open(DEF_VETERANS, encoding='utf-8')):
            if isinstance(x, dict) and x.get('name'):
                _LABELS[(x.get('card_id'), x.get('rank_score'), x.get('speed'))] = str(x['name'])
    except Exception:
        pass
    return _LABELS


# labels typed in by the user (the game's veteran memos aren't in veterans.json / UmaLadder data), kept across restarts
LABEL_FILE = os.path.join(APP, 'output', 'labels.json')
_MANUAL = None


def label_key(rec):
    """veteran id (the same in veterans.json and UmaLadder's veteran files), else outfit + career start"""
    if rec.get('mock'): return f"mock|{rec['mock']}"          # test build (app only, never saved)
    if rec.get('sample'): return f"sample|{rec['sample']}"    # sample veteran: its label is kept with it (samples.py)
    if rec.get('test'): return f"test|{rec['test']}"
    if rec.get('parent'): return f"parent|{rec['parent']}"    # saved parent of another trainer (saved_parents.py)
    return f"v{rec['tcid']}" if rec.get('tcid') else f"c{rec.get('card')}|{rec.get('created')}"


def manual_labels():
    global _MANUAL
    if _MANUAL is None:
        try: _MANUAL = {str(k): str(v) for k, v in json.load(open(LABEL_FILE, encoding='utf-8')).items()}
        except Exception: _MANUAL = {}
    return _MANUAL


def set_label(rec, text):
    m = manual_labels(); k = label_key(rec); text = (text or '').strip()
    if text: m[k] = text
    else: m.pop(k, None)
    os.makedirs(os.path.dirname(LABEL_FILE), exist_ok=True)
    if k.startswith('mock|'): return                       # test builds' labels stay in the app only
    with open(LABEL_FILE + '.tmp', 'w', encoding='utf-8') as f:
        json.dump({a: b for a, b in m.items() if not a.startswith('mock|')}, f, indent=1, ensure_ascii=False)
    os.replace(LABEL_FILE + '.tmp', LABEL_FILE)


def label_of(rec):
    """label typed in by the user, else veterans.json's name (empty in today's data)"""
    if rec.get('sample'): return rec['label']
    m = manual_labels().get(label_key(rec)) or rec.get('test')
    if m: return m
    if rec.get('parent'): return f"{rec['trainer']} {rec['code']}".strip()
    if rec.get('name'): return str(rec['name'])
    return labels().get((rec.get('card'), rec.get('score'), (rec.get('stats') or [None])[0]), '')


# ---- skill activation rates from hakuraku.moe UmaLogs (simulated Champions Meeting data)
HAKURAKU = 'https://hakuraku.moe'
HAKU_STYLE = {'Oonige': 'Oonige', 'Nige': 'Nige', 'Senkou': 'Senko', 'Sasi': 'Sashi', 'Oikomi': 'Oikomi'}
HAKU_MIN_PLAYERS = 5            # rates from fewer players than this are skipped (too few to mean anything)
HAKU_MIN_ENTRIES = 1000        # ... and skill variants owned in fewer simulated race entries than this


def _haku_get(path):
    return _haku_get_net(path)


def _haku_get_net(path):
    import urllib.request
    req = urllib.request.Request(HAKURAKU + path, headers={'User-Agent': 'Mozilla/5.0', 'Accept-Encoding': 'gzip'})
    with urllib.request.urlopen(req, timeout=30) as r:
        b = r.read()
    if b[:2] == b'\x1f\x8b': b = gzip.decompress(b)
    return json.loads(b)


UMA_MOE = 'https://uma.moe'
UMA_KEY_FILE = os.path.join(APP, 'output', 'uma_moe_key.bin')


def _dpapi(data, protect):
    """bytes encrypted / decrypted by Windows for this Windows account only"""
    import ctypes
    from ctypes import wintypes
    class Blob(ctypes.Structure): _fields_ = [('n', wintypes.DWORD), ('p', ctypes.POINTER(ctypes.c_char))]
    src = Blob(len(data), ctypes.cast(ctypes.create_string_buffer(data, len(data)), ctypes.POINTER(ctypes.c_char))); out = Blob()
    f = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
    if not f(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)): raise OSError('Windows could not encrypt or decrypt the key')
    free = ctypes.windll.kernel32.LocalFree; free.argtypes = [ctypes.c_void_p]
    try: return ctypes.string_at(out.p, out.n)
    finally: free(out.p)


def uma_moe_key():
    """the saved uma.moe API key, or None"""
    try:
        with open(UMA_KEY_FILE, 'rb') as f: return _dpapi(f.read(), False).decode('ascii') or None
    except (OSError, ValueError): return None


def set_uma_moe_key(key):
    """save the key (empty = remove it)"""
    key = key.strip()
    if not key:
        if os.path.exists(UMA_KEY_FILE): os.remove(UMA_KEY_FILE)
        return
    if not re.fullmatch(r'[!-~]+', key): raise ValueError('The key has characters that API keys do not have.')
    os.makedirs(os.path.dirname(UMA_KEY_FILE), exist_ok=True)
    with open(UMA_KEY_FILE, 'wb') as f: f.write(_dpapi(key.encode('ascii'), True))


def _uma_moe_get(path, key):
    import urllib.request
    class Same(urllib.request.HTTPRedirectHandler):          # the key must not follow a redirect to another site
        def redirect_request(self, req, fp, code, msg, headers, new):
            return super().redirect_request(req, fp, code, msg, headers, new) if new.startswith(UMA_MOE + '/') else None
    req = urllib.request.Request(UMA_MOE + path, headers={'User-Agent': 'Mozilla/5.0', 'X-API-Key': key, 'Accept': 'application/json'})
    with urllib.request.build_opener(Same).open(req, timeout=30) as r: return json.loads(r.read())


def uma_moe_parent(it):
    """a trainer's parent as uma.moe (and hakuraku.moe) lists it -> dict as in friend_parents"""
    many = lambda x: [i for i in (x if isinstance(x, list) else [x]) if i]; h = it['inheritance']
    def node(card, side):
        return dict(card=card, factors=[i for c in ('blue', 'pink', 'green', 'white') for i in many(h.get(f'{side}_{c}_factors'))],
                    wins=many(h.get(f'{side}_win_saddles')))
    tree = {'self': node(h['main_parent_id'], 'main')}
    for pos, side in ((10, 'left'), (20, 'right')):
        if h.get(f'parent_{side}_id'): tree[pos] = node(h[f'parent_{side}_id'], side)
    return dict(code=str(it.get('account_id') or ''), trainer=it.get('trainer_name') or '', card=h['main_parent_id'], score=h.get('parent_rank'),
                updated=str(it.get('last_updated') or ''), tree=tree, site='uma.moe', note='')


def friend_parents(code):
    """the parents a trainer lends to friends, by friend code (trainer ID), from uma.moe's database. Its API needs the user's own API
    key; without one, if uma.moe doesn't answer or lists nothing, from hakuraku.moe's lookup. The site gets only the code.
    -> [dict(code, trainer, card, score, updated, tree, site, note = why it isn't from uma.moe)], never empty. The game has one per
    trainer today, and the sites list one; if they ever list several, all of them are returned, in the site's order.
    ValueError: not a code; LookupError: nothing listed for it."""
    import urllib.error
    listed = lambda d: [x for x in d.get('items') or [] if (x.get('inheritance') or {}).get('main_parent_id')]
    code = re.sub(r'[\s-]', '', str(code))
    if not re.fullmatch(r'[0-9]{9,15}', code): raise ValueError('A friend code is a number with 12 digits (spaces and dashes are fine).')
    d = None; site = 'uma.moe'; note = ''; key = uma_moe_key()
    if not key: note = 'no uma.moe key set'
    else:
        try: d = _uma_moe_get(f'/api/v3/search?trainer_id={code}&search_type=inheritance&max_follower_num=1000', key)
        except urllib.error.HTTPError as e:
            note = 'uma.moe refused the key' if e.code in (401, 403) else 'uma.moe: too many requests' if e.code == 429 else f'uma.moe error {e.code}'
        except (OSError, ValueError): note = 'uma.moe not reachable'
        if d is not None and not listed(d): d = None; note = 'not listed on uma.moe'
    if d is None: site = 'hakuraku.moe'; d = _haku_get(f'/api/uma-search?viewer_id={code}&max_follower_num=1000') or {}
    many = lambda x: [i for i in (x if isinstance(x, list) else [x]) if i]
    ps = many(d.get('practice_partner_info'))
    if ps:                                                   # whole veterans, as in veterans.json
        return [dict(code=code, trainer=p.get('name') or '', card=p['card_id'], score=p.get('rank_score'), updated=str(p.get('create_time') or ''),
                     tree=inherit.tree_saved(p), site=site, note=note) for p in ps]
    if not listed(d): raise LookupError(f'{site} lists no parent for this friend code' + (f' ({note})' if note else '') + '.')
    out = []
    for g in (dict(uma_moe_parent(it), code=code, site=site, note=note) for it in listed(d)):
        if not any(g['tree'] == x['tree'] for x in out): out.append(g)
    return out


# ---- the app's own copy of hakuraku UmaLogs data: one file per CM and running style, with the time it was downloaded
HK_DIR = os.path.join(APP, 'output', 'hakuraku')
HK_STALE = 48 * 3600            # a copy older than this gets the orange "Update Hakuraku" button (while the CM is on)
HK_OLD = f'over {HK_STALE // 3600} h old'
HK_RECENT = 24 * 3600           # downloading a copy newer than this again asks first
CM_DAYS = 7                     # a Champions Meeting is over this long after its global start
_HK_MEM = {}


def hk_file(cm, strategy):
    return os.path.join(HK_DIR, f'cm{int(cm)}_{strategy}.json')


def hk_copy(cm, strategy):
    """the local copy for a CM and running style, or None"""
    f = hk_file(cm, strategy)
    try: m = os.path.getmtime(f)
    except OSError: return None
    k = (int(cm), strategy)
    if k not in _HK_MEM or _HK_MEM[k][0] != m:
        try: _HK_MEM[k] = (m, json.load(open(f, encoding='utf-8')))
        except Exception: return None
    return _HK_MEM[k][1]


MONTHS = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()


def cm_times(c):
    """(start of round 1, release of the final, end of the final) of a CM of cm_list on the global server, or None if it isn't announced. A CM lasts six days
    and its final can be raced for the last 24 hours"""
    s = c.get('global_start')
    if not s: return None
    e = c.get('global_end') or s + (c.get('length') or 6 * 86400 - 60)
    if 'length' in c: return s, e, e                     # (League of Heroes)
    return s, e + 60 - 86400 if e % 3600 else e - 86400, e          # (GameTora's end is one minute before the full hour)


def cm_when(c, now=None):
    """what the app shows next to the CM: (text, True while something is counted down), in the computer's time zone"""
    now = time.time() if now is None else now; t = cm_times(c); loh = 'length' in c; more = '   (weather, ground and mood are random)' if c.get('random') else ''
    if not t: return ('Not announced yet' if loh else 'Round 1 not announced yet') + more, False
    lt = time.localtime
    day = lambda s: f'{MONTHS[lt(s).tm_mon - 1]} {lt(s).tm_mday}'
    at = lambda s: f'{day(s)}, {lt(s).tm_hour:02d}:{lt(s).tm_min:02d}'
    def left(s):
        n = -int((now - s) // 1); d = n // 86400
        return (f'{d} day' + 's' * (d != 1) + ' ' if d else '') + f'{n // 3600 % 24:02d}:{n // 60 % 60:02d}:{n % 60:02d}'
    start, final, end = t
    if loh:                                              # no rounds: one period
        if now < start: return f'Starts in {left(start)} ({at(start)}){more}', True
        if now < end: return f'Started: {day(start)}   Ends in {left(end)} ({at(end)}){more}', True
        return f'{day(start)}, {lt(start).tm_year} to {day(end)}, {lt(end).tm_year}{more}', False
    if now < start: return f'Round 1 in {left(start)} ({at(start)})', True
    if now < final: return f'Round 1: {day(start)}   Final in {left(final)} ({at(final)})', True
    if now < end: return f'Round 1: {day(start)}   Final: {day(final)} (ends in {left(end)})', True
    return f'Round 1: {day(start)}, {lt(start).tm_year}   Final: {day(final)}, {lt(final).tm_year}', False


def cm_unannounced(cms, now=None):
    """the last CM of the global server is over and no later one is known"""
    now = time.time() if now is None else now
    return all(t[2] < now for t in (cm_times(c) for c in cms.values() if 'length' not in c) if t)


def cm_ended(cm):
    """True once a CM is over on the global server (global start + CM_DAYS); False if its global start isn't known"""
    try: c = cm_list().get(int(cm)) or {}; start = c.get('global_start')
    except (TypeError, ValueError): return False
    if start and 'length' in c: return time.time() > cm_times(c)[2]
    return bool(start) and time.time() > start + CM_DAYS * 86400


def hk_stale(cm, strategy):
    """the copy is older than HK_STALE and the CM hasn't ended (newer data may be on hakuraku)"""
    d = hk_copy(cm, strategy)
    return bool(d) and time.time() - d.get('fetched', 0) > HK_STALE and not cm_ended(cm)


def hk_recent(t):
    """a copy downloaded at this time (None = no copy) is so new that downloading it again needs a confirmation"""
    return t is not None and time.time() - t < HK_RECENT


class HkFormat(ValueError):
    """hakuraku sent something the app can't read; nothing was saved"""
    def __init__(self): super().__init__("Hakuraku's data has a new layout this version of the app can't read. Nothing was saved; if there was a copy from before, it is kept.")


HK_COLUMNS = ('skillId', 'style', 'owned', 'activated', 'ownWinsActive', 'ownWinsInactive')


def hk_check(D):
    """HkFormat if downloaded skill data can't be used"""
    try:
        col = {c: i for i, c in enumerate(D['columns'])}; num = [col[c] for c in HK_COLUMNS[2:]]; rows = [*D['groups'].values(), *D['rows'].values()]
        ok = bool(D['groups'] and D['rows'] and D['pop'][0] > 0 and 0 <= D['pop'][1] <= D['pop'][0])
        ok = ok and all(isinstance(r[i], (int, float)) and r[i] >= 0 for r in rows for i in num) and all(r[col['activated']] <= r[col['owned']] for r in rows) and any(r[col['activated']] for r in rows)
        hk_units(D)
    except (KeyError, IndexError, TypeError, AttributeError, ValueError): ok = False
    if not ok: raise HkFormat()


def hk_download(cm, strategy, log=None):
    """download a CM's newest UmaLog skill data for one running style from hakuraku.moe and save a copy of it (HkFormat: unreadable, the copy from before stays)"""
    try: D = _hk_read(cm, strategy, log)
    except (KeyError, IndexError, TypeError, AttributeError) as e: raise HkFormat() from e
    hk_check(D)
    os.makedirs(HK_DIR, exist_ok=True); f = hk_file(cm, strategy)
    with open(f + '.tmp', 'w', encoding='utf-8') as fh: json.dump(D, fh, separators=(',', ':'))
    os.replace(f + '.tmp', f)


def _hk_read(cm, strategy, log=None):
    import urllib.parse, concurrent.futures
    snap = _umalog_snapshot(cm); q = urllib.parse.quote(snap['snapshotId'])
    if log: log('hakuraku UmaLogs: reading the overview')
    ov = _haku_get_net(f'/api/simdata/snapshots/{q}/skills/overview?counts=builds-v2')
    col = {c: i for i, c in enumerate(ov['columns'])}
    variants = {str(k): [str(x) for x in v] for k, v in ov['variants'].items()}
    style = HAKU_STYLE.get(strategy, 'Senko')
    groups = {str(r[col['skillId']]): r for r in ov['rows'] if r[col['style']] == style}
    if not groups and any(r[col['style']] in HAKU_STYLE.values() for r in ov['rows']): raise LookupError(f'No uma of this running style in the UmaLogs of {event_tag(cm)}.')
    multi = sorted(k for k in groups if len(variants.get(k, [k])) > 1)    # groups with versions: need their details
    def detail(k):
        import urllib.error
        for i in range(7):
            try: return k, _haku_get_net(f'/api/simdata/snapshots/{q}/skills/details/{k}')
            except urllib.error.HTTPError as e:              # 429 too many requests / 5xx: wait and try again
                if i == 6 or (e.code != 429 and e.code < 500): raise
                try: wait = float(e.headers.get('Retry-After') or 0)
                except ValueError: wait = 0
                time.sleep(max(wait, 2 ** i))
            except Exception:
                if i == 6: raise
                time.sleep(2 ** i)
    det = {}
    with concurrent.futures.ThreadPoolExecutor(4) as ex:     # gently: hakuraku limits requests
        for i, (k, d) in enumerate(ex.map(detail, multi)):
            if log: log(f'hakuraku UmaLogs: {i + 1} / {len(multi)} skill groups')
            det[k] = d
    now = time.time(); label = snap.get('label') or snap['snapshotId']
    rows, var = {}, {}
    for k, g in groups.items():
        ids = variants.get(k, [k]); var[k] = ids
        if k in det:
            for vid, v in (det[k]['variants'] or {}).items():
                r = next((r for r in v.get('rows') or [] if r[col['style']] == style), None)
                if r: rows[str(vid)] = r
        else: rows[ids[0]] = g
    return dict(cm=int(cm), style=strategy, label=label, snapshot=snap['snapshotId'], fetched=now, columns=ov['columns'],
                pop=(ov.get('populationByStyle') or {}).get(style) or [0, 0], groups=groups, variants=var, rows=rows)


def hk_data(cm, strategy, log=None, refresh=False):
    """the local copy for a CM and style; downloaded first if there is none (or refresh). LookupError: no UmaLog."""
    if not refresh:
        d = hk_copy(cm, strategy)
        if d: return d
    hk_download(cm, strategy, log)
    d = hk_copy(cm, strategy)
    if not d: raise LookupError(f'Could not save the hakuraku data of {event_tag(cm)}.')
    return d


def hk_units(D):
    """skill groups of a copy, with each inherited unique skill (9xxxxx) split off from the uma's own unique skill:
    -> ({unit key: {'row': counts (group row, or the inherited version's), 'members': [skill ids]}}, {skill id: unit key})"""
    col = D['columns']; num = [i for i, c in enumerate(col) if c not in ('skillId', 'style')]
    units, unit_of = {}, {}
    for k, g in D['groups'].items():
        ids = [str(x) for x in D['variants'].get(k, [k])]
        inh = [x for x in ids if x.startswith('9') and len(ids) > 1 and x in D['rows']]
        row = list(g)
        for x in inh:
            r = D['rows'][x]; units[x] = dict(row=r, members=[x]); unit_of[x] = x
            row = [a - b if i in num else a for i, (a, b) in enumerate(zip(row, r))]
        rest = [x for x in ids if x not in inh]
        units[k] = dict(row=row, members=rest)
        for x in rest: unit_of[x] = k
    return units, unit_of


class NoUmaLog(LookupError):
    """hakuraku.moe has no UmaLog of that CM"""


def _umalog_snapshot(cm):
    snaps = _haku_get('/api/simdata/manifest').get('snapshots') or []
    snap = next((x for x in snaps if re.fullmatch(rf'{event_tag(cm).lower()}(-.*)?', str(x.get('cmId', '')).lower()) and x.get('skillAnalysis')), None)
    if not snap and int(cm) > LOH: raise NoUmaLog(f'hakuraku.moe has no data for {event_tag(cm)} (League of Heroes). Its UmaLogs only have Champions Meetings so far.')
    if not snap: raise NoUmaLog(f'{event_tag(cm)} has no UmaLog on hakuraku.moe (UmaLogs has ' +
                                   ', '.join(sorted({re.sub(r'-.*', '', x['cmId']).upper() for x in snaps}, key=lambda t: int(re.sub(r'\D', '', t) or 0))) + ').')
    return snap


def win_kind(sid):
    """which win rate column a skill variant goes in: 'gold' (gold / unique / evolved), 'dbl' (◎), 'single' (○ / white)"""
    db = skills_db(); sid = str(sid)
    if sid not in db: return 'single'
    name, g, rar = db[sid]
    if sid in evolved_of() or rar in (2, 3, 4, 5) and not sid.startswith('9'): return 'gold'
    return 'dbl' if name.rstrip().endswith('◎') else 'single'


def version_kind(sid):
    """which version of its group a skill is, as shown in the analyzers"""
    db = skills_db(); sid = str(sid)
    return ('inherited unique' if sid.startswith('9') else 'unique' if sid in db and db[sid][2] in (3, 4, 5) else
            'evolved' if sid in evolved_of() else {'gold': 'gold', 'dbl': '◎', 'single': '○ / white'}[win_kind(sid)])


def _win_rates(own, act, wins_act, wins_miss):
    """-> (activation rate, win rate when activated, when learned but not activated, adjusted win rate =
    win if activated x activation rate + win if not activated x (1 - activation rate)); None = no such entries"""
    ar = min(1.0, act / own)
    wa = wins_act / act if act else None
    wm = wins_miss / (own - act) if own > act else None
    adj = (wa or 0) * ar + (wm or 0) * (1 - ar) if (wa is not None or wm is not None) else None
    return ar, wa, wm, adj


def umalog_skill_data(cm, strategy, sids=None, log=None, refresh=False):
    """hakuraku.moe UmaLogs data for these skills (None: all), for a CM and running style, from the local copy
    (downloaded first if there is none, or refresh): rates {skill id: activation rate (activated / owned) of that version},
    usage {skill id: share of the style's race entries that own that version (hakuraku leaves debuffers out)},
    win {group key: {'gold' / 'dbl' / 'single': win rate when that version activated, 'inactive': learned but not
    activated, 'none': not learned}} (individual wins), adj {skill id: adjusted win rate of that version}, mean = average win rate of the style's umas, key_of {skill id: group key}, label, fetched.
    An inherited unique skill is a group of its own. Raises LookupError if the CM has no UmaLog."""
    D = hk_data(cm, strategy, log, refresh)
    col = {c: i for i, c in enumerate(D['columns'])}; pop = D['pop']
    U, unit_of = hk_units(D)
    keys = sorted(U) if sids is None else sorted({unit_of[str(s)] for s in sids if str(s) in unit_of})
    o, a, wa_, wi_ = col['owned'], col['activated'], col['ownWinsActive'], col['ownWinsInactive']
    rates, win, usage, adj = {}, {}, {}, {}
    for k in keys:
        u = U[k]; g = u['row']; w = {}
        own, act = g[o], g[a]
        if own >= HAKU_MIN_ENTRIES:
            if own > act: w['inactive'] = g[wi_] / (own - act)
            if pop[0] > own: w['none'] = (pop[1] - g[wa_] - g[wi_]) / (pop[0] - own)
            for x in u['members']: rates.setdefault(x, round(min(1, act / own), 3))
        for vid in u['members']:
            if is_negative(vid): continue                      # × versions: not a column
            row = D['rows'].get(vid)
            if not row or row[o] < HAKU_MIN_ENTRIES: continue
            rates[vid] = round(min(1, row[a] / row[o]), 3)
            if pop[0]: usage[vid] = row[o] / pop[0]
            adj[vid] = _win_rates(row[o], row[a], row[wa_], row[wi_])[3]
            if row[a]: w[win_kind(vid)] = row[wa_] / row[a]
        if w: win[k] = w
    return dict(rates=rates, win=win, usage=usage, adj=adj, mean=pop[1] / pop[0] if pop[0] else None, key_of=unit_of, label=D['label'], cm=int(cm), style=strategy,
                fetched=D.get('fetched'))


def umalog_cm_table(cm, strategy, min_usage=0.0, log=None, refresh=False):
    """every skill version of a CM's UmaLog for one running style, with usage >= min_usage -> (rows, label, fetched).
    Each row: skill id, name, kind, usage (owned / all entries of the style), group_usage (usage of the group's versions
    added up, × left out), act (activated / owned), win_act (own win rate
    when activated), win_miss (learned, not activated), adj = win_act x act + win_miss x (1 - act), win_none (no version of
    the group learned; an inherited unique skill is a group of its own), owned (entries). × versions left out."""
    D = hk_data(cm, strategy, log, refresh)
    col = {c: i for i, c in enumerate(D['columns'])}; pop = D['pop']
    if not pop[0]: return [], D['label'], D.get('fetched')
    o, a, wa_, wi_ = col['owned'], col['activated'], col['ownWinsActive'], col['ownWinsInactive']
    db = skills_db(); out = []
    U, unit_of = hk_units(D)
    # group usage: usage of all versions of the group added up (white, ○, ◎, gold, evolved; × left out).
    # hakuraku keeps an evolved skill as a group of its own: it is added to its gold skill's group here
    fam = {k: k for k in U}
    for e, gold in evolved_of().items():
        if e in unit_of and gold in unit_of: fam[unit_of[e]] = unit_of[gold]
    fam_own = {}
    for k, u in U.items():
        n = sum(D['rows'][v][o] for v in u['members'] if not is_negative(v) and v in D['rows'])
        fam_own[fam[k]] = fam_own.get(fam[k], 0) + n
    for k, u in U.items():
        g = u['row']
        win_none = (pop[1] - g[wa_] - g[wi_]) / (pop[0] - g[o]) if pop[0] > g[o] else None
        group_usage = fam_own[fam[k]] / pop[0]
        for vid in u['members']:
            if is_negative(vid): continue
            row = D['rows'].get(vid)
            if not row or not row[o] or row[o] / pop[0] < min_usage: continue
            own, act = row[o], row[a]
            ar, wa, wm, adj = _win_rates(own, act, row[wa_], row[wi_])
            sid = str(vid); name = db.get(sid, (sid,))[0]
            out.append(dict(sid=sid, name=name, kind=version_kind(sid), usage=own / pop[0], group_usage=group_usage, act=ar,
                            win_act=wa, win_miss=wm, adj=adj, win_none=win_none, owned=own))
    return out, D['label'], D.get('fetched')


_ORDER = None


def skill_order(sid):
    """display order of a skill (uma-tools skill_meta "order", then id) - matches the in-game Learn Skills list"""
    global _ORDER
    if _ORDER is None:
        meta = json.load(open(os.path.join(APP, 'data', 'skill_meta.json'), encoding='utf-8'))
        _ORDER = {k: v.get('order', 999) for k, v in meta.items()}
    evo = evolved_of().get(str(sid))
    if evo: return (_ORDER.get(evo, 999), 0)           # evolved skill: just above the gold skill it evolves from
    return (_ORDER.get(str(sid), 999), int(sid))


def file_name(rec):
    name, epithet, _ = outfit_info(rec['card'])
    when = re.sub(r'[^0-9]', '', str(rec.get('created') or ''))[:12]
    score = f" {rec['score']}" if rec.get('score') else ''
    return re.sub(r'[\\/:*?"<>|]', '', f"{name} {epithet} ({rec['card']}){score} {when}".replace('  ', ' ').strip()) + '.json'


def write(out_dir, rec, data):
    os.makedirs(out_dir, exist_ok=True)
    f = os.path.join(out_dir, file_name(rec))
    tmp = f + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh: json.dump(data, fh, separators=(',', ':'))
    os.replace(tmp, f)
    return f


def career_logs(folder):
    fs = glob.glob(os.path.join(folder, '*.jsonl')) + glob.glob(os.path.join(folder, '*.jsonl.gz'))
    return sorted(fs, key=os.path.getmtime)


def capture_files(companion=DEF_COMPANION):
    """Training Log snapshots the companion saves while a career is played (also for a resumed career)."""
    cap = os.path.join(os.path.dirname(companion), 'captures')
    return glob.glob(os.path.join(cap, '*', 'it.run', '*.json'))


def current_career(companion=DEF_COMPANION):
    """The one career that can be unfinished (the game allows one at a time): the newest of
       * an open career log careers\\*.jsonl (written turn by turn when the app saw the career start), and
       * a Training Log snapshot captures\\...\\it.run\\*.json (saved whenever the Training Log is opened, e.g. resumed careers),
    if it is newer than the last finished career (*.jsonl.gz / *.veteran.json). Older open logs are aborted runs."""
    done = glob.glob(os.path.join(companion, '*.jsonl.gz')) + glob.glob(os.path.join(companion, '*.veteran.json'))
    last_done = max((os.path.getmtime(f) for f in done), default=0)
    live = glob.glob(os.path.join(companion, '*.jsonl')) + capture_files(companion)
    live = [f for f in live if os.path.getmtime(f) > last_done]
    return max(live, key=os.path.getmtime) if live else None


def from_capture(path):
    """Training Log snapshot (game API format, like veterans.json)"""
    d = json.load(open(path, encoding='utf-8'))
    c = (d.get('SingleModeChara') or [None])[0]
    if not c: return None
    style = c.get('race_running_style') or c.get('running_style') or 2
    return dict(card=c['card_id'], stats=[c['speed'], c['stamina'], c['power'], c['guts'], c['wiz']], style=style,
                proper={k: c[v] for k, v in SNAKE.items()}, skills=[(s['skill_id'], s.get('level', 1)) for s in c.get('skill_array') or []],
                rarity=c.get('rarity'), mood=(c['motivation'] - 3) if isinstance(c.get('motivation'), int) and 1 <= c['motivation'] <= 5 else None,
                score=None, created=c.get('start_time'), source='training log snapshot', turn=c.get('turn'),
                skill_points=c.get('skill_point'),
                hints=[(h['group_id'], h['rarity'], h.get('level', 1)) for h in c.get('skill_tips_array') or []],
                talent=c.get('talent_level'), evo_progress=[(e['condition_id'], e.get('total_count', 0), e.get('current_count', 0))
                              for e in c.get('skill_upgrade_info_array') or []],
                tree=_tree(inherit.tree_career, c['card_id'], d['Parents']) if d.get('Parents') else None,
                gains=_tree(_capture_gains, d))


def _capture_gains(d):
    """inspiration gains in a Training Log snapshot (as in _start_gains; both events in one). Its GainInfo[1] is the career's total from
    inspiration, year 1 = the start of the career."""
    g = lambda o, k: o[f'<{k}>k__BackingField']
    years = {g(y, 'Year'): [g(x, 'FactorId') for x in g(y, 'GainFactorInfoArray') or []] for y in d['SuccessionFactorGainInfo']}
    tot = d['GainInfo'][1]; names = ('Speed', 'Stamina', 'Power', 'Guts', 'Wiz'); st, mx = [], []
    for k, n in enumerate(names):
        s0 = [inherit.START[i % 100] for i in years.get(1, []) if i // 100 == k + 1]
        st.append(g(tot, n) - sum(a for a, _ in s0)); mx.append(g(tot, 'Max' + n) - sum(b for _, b in s0))
    fired = [i for y, x in years.items() if y != 1 for i in x]
    return dict(events=[(fired, st, mx)] if fired else [],
                hints={(str(t['group_id']), t['rarity']): t['level'] for t in g(tot, 'SkillTipsArray') or []},
                apt={a: g(tot, 'Proper' + a) for a in PROPER_KEYS if g(tot, 'Proper' + a)})


def gains_index(companion=None):
    """{(outfit, final stats): gains} of every finished career in the companion's logs and snapshots, to find the career of a veteran"""
    companion = companion or DEF_COMPANION; out = {}
    for f in capture_files(companion) + career_logs(companion):
        try: r = read_current(f)
        except (OSError, EOFError, ValueError, KeyError, TypeError, IndexError): continue
        if r and r.get('gains'): out[(r['card'], tuple(r['stats']))] = r['gains']
    return out


def read_current(path):
    """career in progress from either kind of file"""
    return read_career_log(path) if path.endswith(('.jsonl', '.jsonl.gz')) else from_capture(path)


COMPANION_EXE = 'umaladder-companion.exe'


def companion_installed():
    """the UmaLadder Companion app is installed (its program file, or its entry in Windows' installed apps; read only)"""
    for env in ('ProgramFiles', 'ProgramFiles(x86)', 'ProgramW6432', 'LOCALAPPDATA'):
        base = os.environ.get(env)
        if not base: continue
        for sub in (('UmaLadder Companion',), ('Programs', 'UmaLadder Companion'), ('Programs', 'umaladder-companion')):
            if os.path.exists(os.path.join(base, *sub, COMPANION_EXE)): return True
    try:
        import winreg
        for root, path in ((winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Uninstall'),
                           (winreg.HKEY_LOCAL_MACHINE, r'Software\Microsoft\Windows\CurrentVersion\Uninstall'),
                           (winreg.HKEY_LOCAL_MACHINE, r'Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall')):
            try: k = winreg.OpenKey(root, path)
            except OSError: continue
            with k:
                for i in range(winreg.QueryInfoKey(k)[0]):
                    try:
                        with winreg.OpenKey(k, winreg.EnumKey(k, i)) as sk:
                            if 'umaladder companion' in str(winreg.QueryValueEx(sk, 'DisplayName')[0]).lower(): return True
                    except OSError: pass
    except ImportError:
        pass
    return False


def companion_state():
    """UmaLadder Companion: 'working' (running), 'offline' (installed, not running) or 'not installed'"""
    import subprocess
    try:
        out = subprocess.run(['tasklist', '/FI', f'IMAGENAME eq {COMPANION_EXE}', '/NH', '/FO', 'CSV'], capture_output=True,
                             text=True, timeout=15, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stdout
        if COMPANION_EXE in out.lower(): return 'working'
    except Exception:
        pass
    return 'offline' if companion_installed() else 'not installed'


def usable(rec):
    """the record, if everything the list and the umalator JSON need can be read (else an exception)"""
    if not all(isinstance(x, (int, float)) for x in (rec['card'], rec['style'], *rec['stats'], *rec['proper'].values())): raise ValueError('not a number')
    to_umalator(rec); total_base_sp(rec); return rec


def read_veterans(path):
    """(veterans, number of entries that couldn't be read) of a veterans.json; None if it isn't one. An unreadable entry doesn't stop the others"""
    try:
        with open(path, encoding='utf-8') as f: d = json.load(f)
    except (OSError, ValueError): return None
    if not isinstance(d, list): return None
    out = []
    for x in d:
        try: out.append(usable(from_saved_veteran(x)))
        except Exception: pass
    return (out, len(d) - len(out)) if out or not d else None


def test_umas():
    """the default test umas that come with the app (data/test_umas.json): [(kind, rec, path)], shown at the end of the list"""
    try: us = _ld('test_umas.json')
    except (OSError, ValueError): return []
    out = []
    for x in us:
        rec = dict(card=x['card'], stats=x['stats'], style=x['style'], proper=x['proper'], skills=[tuple(s) for s in x['skills']], rarity=x['rarity'], mood=None,
                   score=x['score'], rank=x['rank'], created=None, source='test_umas.json', talent=x.get('talent'), tree=None, test=x['label'])
        try: out.append(('veteran', usable(rec), f"<test uma {x['label']}>"))
        except Exception: pass
    return out


def list_all(veterans=None, companion=DEF_COMPANION):
    """For the window: [(kind, rec, path)], careers in progress first (newest first), then veterans newest first.
    kind = 'career' (unfinished career log) or 'veteran'. Duplicates (same uma in several sources) are shown once. The app's own test umas come last."""
    veterans = veterans or DEF_VETERANS
    careers = []
    f = current_career(companion)
    if f:
        try: rec = usable(read_current(f))
        except Exception: rec = None
        if rec: rec['updated'] = os.path.getmtime(f); careers.append(('career', rec, f))
    vets, seen, srcs = [], set(), []
    for f in glob.glob(os.path.join(companion, '*.veteran.json')):
        try: srcs.append((usable(from_companion_veteran(json.load(open(f, encoding='utf-8')))), f))
        except Exception: pass
    srcs += [(r, veterans) for r in (read_veterans(veterans) or ([], 0))[0]]
    for rec, f in srcs:
        key = (rec['card'], tuple(rec['stats']), tuple(sorted(s for s, _ in rec['skills'])))
        if key in seen: continue
        seen.add(key); vets.append(('veteran', rec, f))
    vets.sort(key=lambda t: str(t[1].get('created') or ''), reverse=True)
    return careers + vets + test_umas()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--veterans', default=DEF_VETERANS)
    ap.add_argument('--companion', default=DEF_COMPANION, help='UmaLadder Companion careers folder')
    ap.add_argument('--out', default=os.path.join(APP, 'output'))
    ap.add_argument('--live', action='store_true', help='only the newest career log (the run in progress)')
    ap.add_argument('--watch', action='store_true', help='with --live: keep updating output\\live\\current.json')
    ap.add_argument('--score', type=int, help='only umas with this evaluation score')
    ap.add_argument('--distance', choices=DIST); ap.add_argument('--surface', choices=('turf', 'dirt'))
    ap.add_argument('--mood', type=int, choices=range(-2, 3))
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    for src in (a.veterans, a.companion):
        s = os.path.abspath(src)
        if out == s or out.startswith(s.rstrip('\\/') + os.sep):
            sys.exit('output folder must not be inside a source folder')
    conv = lambda r: to_umalator(r, a.distance, a.surface, a.mood)

    if a.live:
        last_sig = None
        while True:
            f = current_career(a.companion)
            if not f:
                if not a.watch: sys.exit('no career in progress (start or resume one with the UmaLadder Companion running)')
                time.sleep(3); continue
            sig = (f, os.path.getmtime(f), os.path.getsize(f))
            if sig != last_sig:
                rec = read_current(f)
                if rec:
                    data = conv(rec)
                    d = os.path.join(out, 'live'); os.makedirs(d, exist_ok=True)
                    cur = os.path.join(d, 'current.json'); tmp = cur + '.tmp'
                    with open(tmp, 'w', encoding='utf-8') as fh: json.dump(data, fh, separators=(',', ':'))
                    os.replace(tmp, cur)
                    name, ep, _ = outfit_info(rec['card'])
                    print(f"{datetime.datetime.now():%H:%M:%S} {name} {ep} turn {rec.get('turn')}: "
                          f"{'/'.join(map(str, rec['stats']))}, {len(rec['skills'])} skills -> {cur}")
                    if not a.watch: print(json.dumps(data, separators=(',', ':')))
                last_sig = sig
            if not a.watch: break
            time.sleep(3)
        return

    n = 0
    if os.path.exists(a.veterans):
        got = read_veterans(a.veterans)
        if got is None: sys.exit(f'{a.veterans} is not a veterans.json')
        if got[1]: print(f'{got[1]} unreadable veteran(s) left out')
        for rec in got[0]:
            if a.score and rec['score'] != a.score: continue
            write(os.path.join(out, 'veterans'), rec, conv(rec)); n += 1
    for f in sorted(glob.glob(os.path.join(a.companion, '*.veteran.json'))):
        rec = from_companion_veteran(json.load(open(f, encoding='utf-8')))
        if a.score and rec['score'] != a.score: continue
        write(os.path.join(out, 'companion veterans'), rec, conv(rec)); n += 1
    if not a.score:
        for f in career_logs(a.companion):
            rec = read_career_log(f)
            if rec: write(os.path.join(out, 'companion careers'), rec, conv(rec)); n += 1
    print(f'{n} file(s) written under {out}')


if __name__ == '__main__':
    main()
