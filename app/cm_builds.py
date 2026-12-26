"""CM Build Analyzer data: which support decks, parent sparks and races the teams of a Champions Meeting used for one
character (each outfit is its own character) and running style. Source: hakuraku.moe UmaLogs (every evaluated team with its umas'
decks, parents and wins); a copy of each CM / style / character is kept in output\\hakuraku.

How a deck is counted
  * players count once: a player's teams with the character share one vote (many players try dozens of teams)
  * individual win rate = team win rate x the character's share of its team's wins = its own wins / races
  * weighted usage: vote x individual win rate
  * adjusted win rate (optional): individual win rate x penalty(): teams with one helper (debuffer or sacrificial runaway) / 1.5, two / 3, three: none;
    x 8/9 with one inactive teammate, x 7/9 with two; weighted usage then uses it instead. Who is what: roles()
  * popular characters are in tens of thousands of teams: at most MAX_PAGES pages of 100 are read, spread evenly over
    the list (sorted by win rate), so good and bad teams are represented alike
Optional races: only the number of races won is published. Wins beyond the character's required races (career goals + 3 finals)
must come from optional races, so the shares are minimums (lost races and lost goals aren't seen).

    python cm_builds.py          write data\\cm_builds.json (names, required races) again from the game's current tables
"""
import collections, concurrent.futures, itertools, json, os, sqlite3, sys, time, urllib.error, urllib.parse

import inherit
import uma_multitool as vc

COPY = os.path.join(vc.APP, 'data', 'cm_builds.json')
STYLE_NO = {'Nige': 1, 'Senkou': 2, 'Sasi': 3, 'Oikomi': 4, 'Oonige': 5}
DEBUFFER = 6                                      # hakuraku's own "style" for debuffers (their running style is separate)
RUNAWAY = 5                                       # front runners with the Runaway skill
SACRIFICE = 0.01                                  # a runaway that wins at most this share of the races is a sacrificial one, an uma with DEBUFFS debuff skills a debuffer. CM24, 273 runaways in front runner teams: 184 were at or below 1 %, the others spread thinly up to 30 %
DEBUFFS = 4
INACTIVE = 0.002                                  # who wins less than this without being a helper is inactive
PENALTY = {1: 1 / 1.5, 2: 1 / 3}                  # by number of helpers in the team
_DEBUFFS = None
KEEN_EYE, DOMINATOR, ESCAPADES = 200691, 201151, {110071, 910071}      # (564 Escapades: own and inherited)
PAGE, MAX_PAGES = 100, 40
SMALL = 100                                       # fewer teams or different umas than this: warn when the data is read
CARD_TYPE = {101: 'Spd', 105: 'Sta', 102: 'Pow', 103: 'Gut', 106: 'Wit'}
RARITY = {1: 'R', 2: 'SR', 3: 'SSR'}


# ---------- names and required races
def _from_mdb():
    c = sqlite3.connect('file:' + inherit.MDB.replace('\\', '/').replace('%', '%25').replace('?', '%3f').replace('#', '%23') + '?mode=ro', uri=True, timeout=5)
    try:
        q = lambda s: c.execute(s).fetchall()
        text = lambda cat: {i: t for i, t in q(f'select "index", text from text_data where category = {cat}')}
        title, chara, stitle, schara = text(5), text(6), text(76), text(77)
        umas = {str(i): [chara[ch], title.get(i, '')] for i, ch in q('select id, chara_id from card_data') if i < 1000000 and ch in chara}
        cards = {str(i): [schara.get(i, f'card {i}'), stitle.get(i, ''), CARD_TYPE.get(cmd) if t == 1 else 'Group' if t == 3 else 'Pal', r]
                 for i, r, cmd, t in q('select id, rarity, command_id, support_card_type from support_card_data')}
        # career goals that are races (condition_type 1), and the finals (group 701); goals on the same turn are alternatives
        need = {str(ch): n for ch, n in q('select r.chara_id, count(distinct x.turn) from single_mode_route r join single_mode_route_race x '
                                          'on x.race_set_id = r.race_set_id where r.scenario_id = 0 and x.condition_type = 1 '
                                          'and x.scenario_group_id in (100, 701) group by r.chara_id')}
        ranks = {str(i): least for i, least in q('select id, min_value from single_mode_rank')}          # in-game rank: its lowest score
        return dict(umas=umas, cards=cards, required=need, ranks=ranks)
    finally:
        c.close()


_T = None


def tables():
    """umas {outfit id: [name, title]}, support cards {id: (character, title, type, rarity)}, required races {character id: number}"""
    global _T
    if _T is None:
        d = None
        if os.path.exists(inherit.MDB):
            try: d = _from_mdb()
            except (sqlite3.Error, KeyError): d = None       # being updated by the game, or its layout changed
        if not d or not d['umas'] or not d['cards']:
            with open(COPY, encoding='utf-8') as f: d = json.load(f)
        _T = {k: {int(i): v for i, v in x.items()} for k, x in d.items()}
        n = collections.Counter((v[0], v[2], v[3]) for v in _T['cards'].values()); _T['same'] = {k for k, x in n.items() if x > 1}
    return _T


def characters():
    """{shown name: outfit id} of every character in the game, one per outfit"""
    ids = {*tables()['umas'], *(int(o) for ch in vc.UMAS.values() for o in ch.get('outfits') or {})}
    return dict(sorted((vc.uma_name(i), i) for i in ids))


def card_type(cid):
    """Spd, Sta, Pow, Gut, Wit, Group or Pal; None for a card that isn't known"""
    c = tables()['cards'].get(cid); return c and c[2]


def card_name(cid, full=False):
    """Spd Kitasan Black (SR: named), with its title if several such cards exist (or full)"""
    c = tables()['cards'].get(cid)
    if not c: return f'card {cid}'
    name, title, typ, rar = c; s = f"{typ or ''} {name}".strip() + ('' if rar == 3 else f' {RARITY.get(rar, "")}')
    return f'{s} {title}' if full or (name, typ, rar) in tables()['same'] else s


# ---------- the app's own copy: one file per CM, style and character
_MEM = {}


def build_file(cm, style, card, debuff=False):
    return os.path.join(vc.HK_DIR, f"builds_cm{int(cm)}_{style}_{int(card)}{'_debuffer' if debuff else ''}.json")


def saved(cm, style, card, debuff=False):
    f = build_file(cm, style, card, debuff)
    try: m = os.path.getmtime(f)
    except OSError: return None
    if _MEM.get('key') != (f, m):
        try:
            with open(f, encoding='utf-8') as fh: d = json.load(fh)
        except Exception: return None
        _MEM.update(key=(f, m), data=d)
    return _MEM['data']


def saved_at(cm, style, card, debuff=False):
    """when the copy was saved (without reading it), None = there is none"""
    try: return os.path.getmtime(build_file(cm, style, card, debuff))
    except OSError: return None


def stale(cm, style, card, debuff=False):
    """older than vc.HK_STALE while the CM is still on"""
    t = saved_at(cm, style, card, debuff)
    return t is not None and time.time() - t > vc.HK_STALE and not vc.cm_ended(cm)


def _get(path):
    for i in range(6):
        try: return vc._haku_get_net(path)
        except urllib.error.HTTPError as e:                  # 429 too many requests / 5xx: wait and try again
            if i == 5 or (e.code != 429 and e.code < 500): raise
            try: wait = float(e.headers.get('Retry-After') or 0)
            except ValueError: wait = 0
            time.sleep(min(60, max(wait, 2 ** i)))
        except (OSError, ValueError):
            if i == 5: raise
            time.sleep(2 ** i)


def pages(total):
    """page numbers to read: all, or MAX_PAGES spread evenly from the first to the last"""
    n = -(-total // PAGE)
    return list(range(n)) if n <= MAX_PAGES else sorted({round(i * (n - 1) / (MAX_PAGES - 1)) for i in range(MAX_PAGES)})


def debuff_skills():
    """ids of the skills that only weaken others (speed, stamina, acceleration, vision, rushed). What a skill is mainly for counts: one that also does something for
    its own uma (Stamina Siphon: recovery, Speed Eater: speed) isn't one. Exception: Keen Eye, which only debuffers use despite its recovery"""
    global _DEBUFFS
    if _DEBUFFS is None:
        with open(os.path.join(vc.APP, 'data', 'skill_data.json'), encoding='utf-8') as f: sd = json.load(f)
        bad = lambda e: e['target'] != 1 and (e['modifier'] < 0 or e['type'] == 13)          # 13: others stay rushed for longer
        _DEBUFFS = {int(s) for s, v in sd.items() if (es := [e for a in v['alternatives'] for e in a['effects']]) and all(map(bad, es))} | {KEEN_EYE}
    return _DEBUFFS


def debuff_count(m):
    """number of debuff skills of an uma of a hakuraku team; with 564 Escapades, Dominator and Keen Eye count twice"""
    ids = {x[0] for x in m.get('skills') or []}; return len(ids & debuff_skills()) + (len(ids & {KEEN_EYE, DOMINATOR}) if ids & ESCAPADES else 0)


def roles(t):
    """role of each uma of a hakuraku team, one only: debuffer (hakuraku says so, or DEBUFFS debuff skills and hardly any wins: hakuraku lists some as front runners),
    runaway (sacrificial: pulls the front pack away from the other styles, then runs out of stamina), inactive (hardly ever wins, for no known reason) or active"""
    out = []
    for m, own in zip(t['members'], t['memberWins']):
        r = own / t['n']
        out.append('debuffer' if m['style'] == DEBUFFER or r <= SACRIFICE and debuff_count(m) >= DEBUFFS
                   else 'runaway' if m['style'] == RUNAWAY and r <= SACRIFICE else 'inactive' if r < INACTIVE else 'active')
    return out


def counts(rs, i):
    """(helpers in the team, inactive teammates of uma i) from roles()"""
    return sum(r in ('debuffer', 'runaway') for r in rs), sum(r == 'inactive' for k, r in enumerate(rs) if k != i)


def penalty(helpers, inactive):
    """what a win rate is multiplied with: helpers make winning easier, and an inactive teammate leaves 8 competitors instead of 9"""
    return PENALTY.get(helpers, 1) * (9 - inactive) / 9


def condense(teams, card, style_no, debuff):
    """what the analysis needs of hakuraku's teams -> (teams, builds). Team: [player, races, team wins, own wins, helpers, build, inactive teammates].
    Build: deck [[card id, limit break]], sparks {spark id without stars: [stars, number]} over the 6 ancestors, own: the same over
    the two parents only (copies saved by older versions don't have it), races won, fans, skills [skill ids]"""
    out, builds, index, seen = [], [], {}, set()
    for t in teams:
        if t['id'] in seen or not t.get('n'): continue
        seen.add(t['id'])
        rs = roles(t)
        for i, (m, own) in enumerate(zip(t['members'], t['memberWins'])):
            if m['card'] != card or (m['style'] != DEBUFFER or m.get('racingStyle') != style_no if debuff else m['style'] != style_no): continue
            if m['id'] not in index:
                sp = {}; mine = {}
                for p in m.get('parents') or []:
                    for f in p.get('factors') or []:
                        for d in (sp, mine) if p.get('positionId') in inherit.PARENTS else (sp,):
                            x = d.setdefault(str(f['id'] // 100), [0, 0]); x[0] += f['id'] % 100; x[1] += 1
                index[m['id']] = len(builds)
                builds.append(dict(deck=[[d['id'], d.get('lb', 0)] for d in m.get('deck') or []], sparks=sp, own=mine, parents=len(m.get('parents') or []),
                                   wins=m.get('singleModeWinCount'), fans=m.get('fanCount'),
                                   skills=[x[0] for x in m.get('skills') or []]))
            h, idle = counts(rs, i); out.append([t['owner']['id'], t['n'], t['wins'], own, h, index[m['id']], idle])
    return out, builds


def download(cm, style, card, debuff=False, log=None):
    """read the teams from hakuraku.moe and save the condensed copy. LookupError: no UmaLog, or no team with this character"""
    log = log or (lambda m: None); log('hakuraku UmaLogs: looking up the CM')
    snap = vc._umalog_snapshot(cm); no = STYLE_NO[style]; sid = snap['snapshotId']
    slots = urllib.parse.quote(json.dumps([dict(card=card, chara=card // 100, style=DEBUFFER if debuff else no), {}, {}], separators=(',', ':')))
    get = lambda p: _get(f'/api/simdata/snapshots/{urllib.parse.quote(sid)}/teams?slots={slots}&players=all&sort=raw&limit={PAGE}&offset={p * PAGE}')
    first = get(0); total = first.get('totalTeams') or 0
    todo = pages(total); teams = list(first.get('teams') or [])
    with concurrent.futures.ThreadPoolExecutor(4) as ex:     # gently: hakuraku limits requests
        for i, d in enumerate(ex.map(get, [p for p in todo if p])):
            teams += d.get('teams') or []; log(f'hakuraku UmaLogs: {i + 2} / {len(todo)} pages of teams')
    try:
        tl, builds = condense(teams, card, no, debuff)
        if teams and not all(isinstance(t.get(k), (int, float)) for t in teams for k in ('n', 'wins')): raise vc.HkFormat()
    except (KeyError, IndexError, TypeError, AttributeError) as e: raise vc.HkFormat() from e
    if builds and not (any(b['deck'] for b in builds) and any(b['skills'] for b in builds) and any(b['sparks'] for b in builds)): raise vc.HkFormat()      # a part renamed: the copy from before stays
    if not teams and total: raise vc.HkFormat()
    if not tl: raise LookupError(f"No {'debuffer ' if debuff else ''}team in {vc.event_tag(cm)} used {vc.uma_name(card)} with this style "
                                 f"(UmaLogs {snap.get('label') or sid}).")
    D = dict(cm=int(cm), style=style, card=card, debuff=debuff, label=snap.get('label') or sid, fetched=time.time(), total=total,
             read=len(teams), players=first.get('totalOwners'), roles=True, teams=tl, builds=builds)      # roles: counted with roles() (older copies: only hakuraku's own debuffers)
    os.makedirs(vc.HK_DIR, exist_ok=True); f = build_file(cm, style, card, debuff)
    with open(f + '.tmp', 'w', encoding='utf-8') as fh: json.dump(D, fh, separators=(',', ':'))
    os.replace(f + '.tmp', f)
    return D


def small_sample(D):
    """warning text if the data is from fewer than SMALL teams or different umas, else ''"""
    t, u = len(D['teams']), len(D['builds'])
    if min(t, u) >= SMALL: return ''
    style = next((n for c, n in vc.STRATEGIES if c == D['style']), D['style'])
    return (f"Small sample: {vc.event_tag(D['cm'])} {style} {vc.uma_name(D['card'])}{' (debuffer)' if D['debuff'] else ''} has only {t:,} team{'s' * (t != 1)} with {u:,} different "
            f"uma{'s' * (u != 1)} (fewer than {SMALL}). Its win rates and usage can be far off by chance.")


def has_skills(D):
    """copies saved by older versions of the app don't have the umas' skills"""
    return bool(D) and any(b.get('skills') for b in D['builds'])


def without_skill(D, sids):
    """{skill id: win rate of the umas without the skill / average win rate - 1}: -0.1 = 10 % lower without it. As in the CM Build
    Analyzer: the uma's own wins, players count once. Having a higher skill of its chain (gold for white, evolved for gold) counts as having it. Skills that fewer
    than HAKU_MIN_PLAYERS players went without are left out"""
    es = entries(D, False); avg, _ = win_rate(es); out = {}
    if not avg: return out
    db = vc.skills_db(); full = {}                      # build -> its skills with the lower ones of each chain
    for e in es:
        b = e['build']
        if id(b) not in full: full[id(b)] = vc.owned_ids(dict(skills=[(s, 1) for s in b.get('skills') or []]))
    for sid in map(str, sids):
        if sid not in db: continue
        rate, players = win_rate([e for e in es if sid not in full[id(e['build'])]])
        if players >= vc.HAKU_MIN_PLAYERS: out[sid] = rate / avg - 1
    return out


def usage(D, sid, higher=True):
    """share of the umas (players count once) with a skill; higher: a higher or evolved skill of its chain counts too"""
    sid = str(sid); es = entries(D, False); v = sum(e['vote'] for e in es); memo = {}
    for e in es:
        b = e['build']
        if id(b) not in memo: memo[id(b)] = sid in (vc.owned_ids(dict(skills=[(s, 1) for s in b.get('skills') or []])) if higher else {str(s) for s in b.get('skills') or []})
    return sum(e['vote'] for e in es if memo[id(e['build'])]) / v if v else 0


# Skill planner, "Filter by character". Checked on 2026-12-24 with four characters of CM24 (92 to 1072 players), skills with at least 5 % usage: from 200 players
# on, a character's own win rates predicted those of its other players clearly better than the style's rates over all characters did; with 100 they were
# no better than the character's average, with fewer worse (one standard error is about 3 points with 92 players, 1.5 with 800)
CHAR_PLAYERS = 200
CHAR_SIDE = 20                                    # win rates need so many players with (or without) the skill: one standard error is then about 4 points


def skill_players(D):
    """number of players whose umas' skills are known"""
    return len({t[0] for t in D['teams'] if D['builds'][t[5]].get('skills')}) if D else 0


def character_mean(D):
    """average (individual) win rate of a character's umas whose skills are known, None if fewer than HAKU_MIN_PLAYERS players"""
    rate, n = win_rate([e for e in entries(D, False) if e['build'].get('skills')]); return rate if n >= vc.HAKU_MIN_PLAYERS else None


def character_stats(D):
    """what the Skill planner shows for one character: usage and own {skill id: share of the umas (players count once) / win rate with exactly that version},
    win and none {skill group: {'gold' / 'dbl' / 'single': win rate with that version} / win rate without any version},
    mean = character_mean"""
    es = [e for e in entries(D, False) if e['build'].get('skills')]; out = dict(usage={}, own={}, win={}, none={}, mean=character_mean(D)); most = {}
    for r in skills(es):
        g = skill_group(r['sid']); out['usage'][r['sid']] = r['usage']
        if r['none'][1] >= CHAR_SIDE: out['none'][g] = r['none'][0]
        if r['players'] < CHAR_SIDE: continue
        out['own'][r['sid']] = r['own']; k = vc.win_kind(r['sid'])
        if r['players'] > most.get((g, k), 0): most[g, k] = r['players']; out['win'].setdefault(g, {})[k] = r['own']      # (gold and evolved: the one more players have)
    return out


def data(cm, style, card, debuff=False, log=None, refresh=False):
    return (None if refresh else saved(cm, style, card, debuff)) or download(cm, style, card, debuff, log)


# ---------- analysis
class Group:
    """some entries (teams of the character) added up: usage and win rates"""
    def __init__(self, entries): self.entries = entries

    def rates(self, all_votes, all_weights):
        v = sum(e['vote'] for e in self.entries); mean = lambda k: sum(e['vote'] * e[k] for e in self.entries) / v
        return dict(plain=v / all_votes, usage=sum(e['weight'] for e in self.entries) / all_weights if all_weights else 0,
                    own=mean('own'), adj=mean('adj'), team=mean('team'), teams=len(self.entries), players=len({e['player'] for e in self.entries}))


def entries(D, weighted=True, adjusted=False):
    """one entry per team, with its player's vote and its weight (adjusted: weighted by the win rate after the debuffer penalty)"""
    n = collections.Counter(t[0] for t in D['teams']); out = []
    for player, races, wins, own, help_, b, *idle in D['teams']:           # (copies saved by older versions have no idle)
        r = own / races; adj = r * penalty(help_, idle[0] if idle else 0); vote = 1 / n[player]
        out.append(dict(player=player, build=D['builds'][b], vote=vote, own=r, adj=adj, team=wins / races, weight=vote * (adj if adjusted else r) if weighted else vote,
                        deck=tuple(sorted(c for c, _ in D['builds'][b]['deck']))))
    return out


def decks(es):
    """same six cards = one deck (limit breaks don't matter) -> rows with the highest usage first"""
    by = {}
    for e in es:
        if len(e['deck']) == 6: by.setdefault(e['deck'], []).append(e)
    av, aw = sum(e['vote'] for e in es), sum(e['weight'] for e in es)
    return sorted((dict(Group(x).rates(av, aw), deck=k, entries=x) for k, x in by.items()), key=lambda r: (-r['usage'], -r['plain'], r['deck']))


def bases(es):
    """decks sharing five cards lumped together: the five cards with the most usage first, then the same with the decks left.
    Each deck is in one group only -> rows with base (5 cards; 6 for a deck nothing else is grouped with) and decks (its versions)"""
    rows = decks(es); left = {r['deck']: r for r in rows}; having = {}
    for r in rows:
        for b in set(itertools.combinations(r['deck'], 5)): having.setdefault(b, []).append(r['deck'])
    av, aw = sum(e['vote'] for e in es), sum(e['weight'] for e in es)
    size = lambda b: (sum(left[d]['usage'] for d in having[b] if d in left), sum(left[d]['plain'] for d in having[b] if d in left))
    import heapq
    heap = [(tuple(-x for x in size(b)), b) for b in having]; heapq.heapify(heap); out = []
    while heap and left:
        k, b = heapq.heappop(heap); now = tuple(-x for x in size(b))
        if not any(d in left for d in having[b]): continue
        if any(abs(x - y) > 1e-12 for x, y in zip(now, k)): heapq.heappush(heap, (now, b)); continue      # some of its decks were taken: smaller now
        ds = [left.pop(d) for d in having[b] if d in left]; ds.sort(key=lambda r: (-r['usage'], -r['plain'])); x = [e for r in ds for e in r['entries']]
        out.append(dict(Group(x).rates(av, aw), deck=b if len(ds) > 1 else ds[0]['deck'], entries=x, decks=ds))
    return sorted(out, key=lambda r: (-r['usage'], -r['plain'], r['deck']))


def win_rate(es):
    """(individual win rate, players) of some entries; (None, 0) without any"""
    v = sum(e['vote'] for e in es); return (sum(e['vote'] * e['own'] for e in es) / v if v else None), len({e['player'] for e in es})


def cards(es):
    """each support card: usage (share of the entries' weight), share at max limit break, win rates, without = win_rate of the entries not using it"""
    by, mlb = {}, collections.Counter(); av, aw = sum(e['vote'] for e in es), sum(e['weight'] for e in es)
    for e in es:
        for c, lb in e['build']['deck']: by.setdefault(c, []).append(e); mlb[c] += e['vote'] * (lb >= 4)
    return sorted((dict(Group(x).rates(av, aw), card=c, mlb=mlb[c] / sum(e['vote'] for e in x),
                        without=win_rate([e for e in es if c not in e['deck']])) for c, x in by.items()), key=lambda r: (-r['usage'], -r['plain']))


def skill_group(sid):
    """what counts as the same skill: white, ○, ◎, gold and evolved versions together; an inherited unique skill by itself"""
    sid = str(sid)
    if sid.startswith('9'): return sid
    sid = vc.evolved_of().get(sid, sid); db = vc.skills_db()
    return 'group ' + db[sid][1] if sid in db and db[sid][1] else sid


def skills(es):
    """each skill version the umas have (× left out) -> rows: sid, name, kind, usage, win rates, players and teams as in Group.rates, any = win_rate with any
    version of its group, none = win_rate without all of them, group_usage. (any and none are opposites: never both above or both below the average)"""
    by, groups, memo, group_of = {}, {}, {}, {}; av, aw = sum(e['vote'] for e in es), sum(e['weight'] for e in es); db = vc.skills_db()
    total = collections.Counter(e['player'] for e in es); wins = sum(e['vote'] * e['own'] for e in es)
    for e in es:
        b = e['build']
        if id(b) not in memo:
            ids = {str(s) for s in b.get('skills') or []}
            for s in ids - group_of.keys(): group_of[s] = None if vc.is_negative(s) else skill_group(s)       # (once per skill: slow)
            ids = {s for s in ids if group_of[s]}; memo[id(b)] = ids, {group_of[s] for s in ids}
        for s in memo[id(b)][0]: by.setdefault(s, []).append(e)
        for g in memo[id(b)][1]: groups.setdefault(g, []).append(e)
    def without(x):
        """win_rate of all the other entries"""
        if len(x) == len(es): return None, 0
        n = collections.Counter(e['player'] for e in x); v = av - sum(e['vote'] for e in x)
        return (wins - sum(e['vote'] * e['own'] for e in x)) / v, sum(n[p] < k for p, k in total.items())
    whole = {g: dict(group_usage=sum(e['weight'] for e in x) / aw if aw else 0, any=win_rate(x), none=without(x)) for g, x in groups.items()}
    return [dict(Group(x).rates(av, aw), **whole[group_of[s]], sid=s, name=db[s][0] if s in db else f'skill {s}', kind=vc.version_kind(s)) for s, x in by.items()]


def sparks(es):
    """sparks over the six ancestors, averaged over the entries (their weights) -> (rows, {band: (stars, number)}).
    Row: key (spark without stars), band, stars and number per parent setup, share = setups that have it, win / without = win_rate with / without it"""
    es = [e for e in es if e['build']['parents'] == 6]; w = sum(e['weight'] for e in es); tot = {b: [0, 0] for b, _ in inherit.BANDS}
    if not w: return [], tot
    acc = {}
    for e in es:
        for k, (stars, n) in e['build']['sparks'].items():
            a = acc.setdefault(int(k), [0, 0, 0]); a[0] += e['weight'] * stars; a[1] += e['weight'] * n; a[2] += e['weight']
    rows = [dict(key=k, band=inherit.band(inherit.factor_kind(k * 100 + 1)), name=inherit.factor_name(k * 100 + 1), stars=a / w, number=b / w, share=c / w,
                 win=win_rate([e for e in es if str(k) in e['build']['sparks']]), without=win_rate([e for e in es if str(k) not in e['build']['sparks']]))
            for k, (a, b, c) in acc.items()]
    for r in rows: tot[r['band']][0] += r['stars']; tot[r['band']][1] += r['number']
    bands = [b for b, _ in inherit.BANDS]
    rows.sort(key=lambda r: (bands.index(r['band']), r['key'] if r['band'] == 'blue' else 0, -r['stars'], r['key']))
    return rows, tot


def spark_query(es, asked):
    """asked = [(spark name, 'sparks' or 'own', at least so many stars)] -> (a row as in sparks() for each spark known by that name, with share,
    win and without for the setups that have so many stars; share and win rate of the setups that meet all of them)"""
    es = [e for e in es if e['build']['parents'] == 6]; w = sum(e['weight'] for e in es); left = es; out = []
    ids = {inherit.factor_name(k * 100 + 1): k for k in {int(k) for e in es for k in e['build']['sparks']}}
    for name, part, least in asked:
        k = ids.get(name); has = lambda e: e['build'][part].get(str(k), (0, 0))
        yes = [e for e in es if has(e)[0] >= least]; no = [e for e in es if has(e)[0] < least]; left = [e for e in left if has(e)[0] >= least]
        if yes: out.append(dict(key=k, band=inherit.band(inherit.factor_kind(k * 100 + 1)), name=name, part=part, least=least, stars=sum(e['weight'] * has(e)[0] for e in es) / w,
                                number=sum(e['weight'] * has(e)[1] for e in es) / w, share=sum(e['weight'] for e in yes) / w, win=win_rate(yes), without=win_rate(no)))
    return out, sum(e['weight'] for e in left) / w if w else 0, win_rate(left)


def has_own(es):
    """are the parents' own sparks known?"""
    return all('own' in e['build'] for e in es)


def races(es, card):
    """races won: average, required races, share with at least 1..n wins beyond them (weighted), average fans. None if not known"""
    need = tables()['required'].get(card // 100); es = [e for e in es if e['build']['wins']]; w = sum(e['weight'] for e in es)
    if not w: return None
    mean = lambda f: sum(e['weight'] * f(e['build']) for e in es) / w
    return dict(won=mean(lambda b: b['wins']), fans=mean(lambda b: b['fans'] or 0), required=need,
                extra={n: mean(lambda b: b['wins'] >= need + n) for n in (1, 2, 3, 5)} if need else None)


if __name__ == '__main__':
    with open(COPY + '.tmp', 'w', encoding='utf-8') as f: json.dump(_from_mdb(), f, ensure_ascii=False, separators=(',', ':'))
    os.replace(COPY + '.tmp', COPY); print('written', COPY)
