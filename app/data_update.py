"""Downloads the lists of umas, skills, Champions Meetings and racetracks into data\\ (the button for new umas and skills, and
tools\\update_cm_data.py).

Three sources, each used only if all of its files arrive and look right (else the files of that source stay as they are):
  GameTora     cm_list, racetracks, evolutions, card_skills, outfit_names, and gametora_extra: umas and skills the umalator doesn't
               have, of the global server and (kept apart) of the Japanese one
  umalator     skill_data, skill_meta, skillnames, umas, course_data: what the alpha123 umalator can simulate (its own files)
               skill_icons: the pictures of the skills, made small, and which skill has which (only new ones are downloaded)
  Kachi Dev    kachi_known: what Kachi Dev's umalator knows
event_dates() only reads the Champions Meetings (cm_list) and Leagues of Heroes (loh_list) of the global server, from GameTora and the game's official news (the app does this by itself too).
CMs the global server has held use GameTora's global data; later ones use the JP data (global may still change them).
"""
import base64, calendar, concurrent.futures, html, http.client, json, os, re, struct, threading, time, urllib.error, urllib.request, zlib

APP = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(APP, 'data')
GAMETORA = 'https://gametora.com/data/'
ICONS = 'https://gametora.com/images/umamusume/skill_icons/utx_ico_skill_{}.png'
ICON = 18               # height and width of a skill's picture in the app's list
UMALATOR = 'https://raw.githubusercontent.com/alpha123/uma-tools/master/umalator-global/'
KACHI = 'https://raw.githubusercontent.com/kachi-dev/uma-tools/master/umalator-global/'
SITE_FILES = ('skill_data', 'skill_meta', 'skillnames', 'umas', 'course_data')
KEEP = 0.97             # a new list must still have this share of the entries of the present one

# what https://gametora.com/umamusume/characters calls each kind of outfit (its first outfit has no addition)
VERSIONS = dict(alt='Alt Version', summer='Summer', anime_collab='Anime Collab', fantasy='Fantasy', fairytale='Fairytale', wedding='Wedding', full_armor='Full Armor',
                halloween='Halloween', fall_festival='Festival', christmas='Christmas', new_year='New Year', valentine='Valentine', ballroom='Ballroom',
                cheerleader='Cheerleader', camping='Camping', commander='Commander', grand_live='Grand Concert', steampunk='Steampunk', blaze='BLAZE',
                sports_fest='Sports Festival', summer_trip='Summer Trip', warfare='Warfare', autumn='Autumn', larc="Project L'Arc", uaf='U.A.F.', gff='Great Food Festival',
                mecha='Mecha', twinkle='The Twinkle Legends', island='Deserted Island', parade='Parade', onsen='Onsen', beyond_dreams='Beyond Dreams',
                tracen_ken='Tracen-ken', shuntaisai='Shuntaisai', five_point_five_anni='5.5th Anni')


class BadData(Exception):
    """a download that isn't what it should be"""


def get(url, tries=3, raw=False, post=None):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, None if post is None else json.dumps(post).encode(), {'User-Agent': 'Mozilla/5.0'} | ({'Content-Type': 'application/json'} if post is not None else {})), timeout=20) as r: d = r.read(); return d if raw else json.loads(d.decode('utf-8'))
        except urllib.error.HTTPError as e:
            if e.code in (403, 404) or i == tries - 1: raise
        except ValueError: raise BadData('the answer is not a data file')
        except (OSError, http.client.HTTPException):
            if i == tries - 1: raise
        time.sleep(1 + 2 * i)


def present(name):
    try:
        with open(os.path.join(DATA, name + '.json'), encoding='utf-8') as f: return json.load(f)
    except (OSError, ValueError): return None


_SAVE = threading.Lock()


def save(files):
    """all files are written completely before the first one replaces the present one"""
    with _SAVE: _save(files)


def _save(files):
    try:
        for n, d in files.items():
            with open(os.path.join(DATA, n + '.json.tmp'), 'w', encoding='utf-8') as f: json.dump(d, f, ensure_ascii=False, indent=None if n in SITE_FILES + ('kachi_known',) else 1)
        for n in files: os.replace(os.path.join(DATA, n + '.json.tmp'), os.path.join(DATA, n + '.json'))
    finally:
        for n in files:
            try: os.remove(os.path.join(DATA, n + '.json.tmp'))
            except OSError: pass


def _ids(name, d):
    return {c['cm'] for c in d} if name in ('cm_list', 'loh_list') else set(d['skills']) | set(d['outfits']) if name == 'kachi_known' else set(d['of']) if name == 'skill_icons' else set(d)


def check(files):
    """BadData if a list is empty or has lost entries the present one has"""
    for n, d in files.items():
        if n == 'gametora_extra': continue                  # shrinks when the umalator catches up
        new = _ids(n, d); old = present(n); old = _ids(n, old) if old else set()
        if not new or len(old & new) < KEEP * len(old): raise BadData(f'the new {n} list is incomplete ({len(old & new)} of {len(old)} known entries)')


def cm_entry(x, g):
    """the entry of cm_list: x = the CM on the Japanese server, g = on the global one (or None). GameTora's start is the start of round 1 (not of the
    registration) and its end the end of the final, in seconds since 1970"""
    r = (g or x)['race']
    return dict(cm=x['id'], name=(g or {}).get('name') or x.get('name_en') or x.get('name'), name_jp=x.get('name'),
                source='global' if g else 'jp (global may differ)', global_start=(g or {}).get('start'), global_end=(g or {}).get('end'),
                courseId=r['course_set'], track=r['track'], distance=r['distance'], surface=r['ground'],
                ground=r['condition'], season=r['season'], weather=r['weather'], time=r['time'], turn=r['turn'])


def loh_entries(jp, en):
    """loh_list: the Leagues of Heroes like cm_entry(). Their ground, weather and mood are random in every race (0 on GameTora): random, entered as firm and sunny. length: seconds from start to end"""
    out = []; en = {x['id']: x for x in en}; jp = {x['id']: x for x in jp}
    for i in sorted(jp | en):
        x = jp.get(i) or en[i]; g = en.get(i); c = cm_entry(x, g); r = (g or x)['race']
        out.append(dict(c, name='League of Heroes', name_jp='リーグオブヒーローズ', ground=r['condition'] or 1, weather=r['weather'] or 1, random=not (r['condition'] and r['weather']), length=(g or x)['end'] - (g or x)['start']))
    return out


def keep_official(new, name):
    """new list of GameTora, with what only the official news has announced so far"""
    old = {c['cm']: c for c in present(name) or [] if c.get('official')}
    def keep(c):
        o = old.get(c['cm'])
        return c if not o else o if not c.get('global_start') else dict(c, official=True) if c['global_start'] == o['global_start'] else c
    return [keep(c) for c in new]


# ---- the game's official news (the feed behind https://umamusume.com/news/): earlier than GameTora
NEWS = 'https://umamusume.com/api/ajax/pr_info_index?format=json'
_DATE = r'(\d{1,2}):(\d{2}) ([ap])\.m\., ([A-Z][a-z]{2})[a-z]*\.? (\d{1,2})(?:, (\d{4}))?'
_MONTHS = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()
_WORDS = dict(season=dict(Spring=1, Summer=2, Fall=3, Autumn=3, Winter=4, Sakura=5), ground=dict(Firm=1, Good=2, Soft=3, Heavy=4), weather=dict(Sunny=1, Cloudy=2, Rainy=3, Snowy=4),
              time=dict(Morning=1, Midday=2, Afternoon=2, Daytime=2, Evening=3, Night=4), surface=dict(Turf=1, Dirt=2))


def _stamp(m, year=None):
    h, mi, ap, mon, day, y = m; return calendar.timegm((int(y or year), _MONTHS.index(mon) + 1, int(day), int(h) % 12 + 12 * (ap == 'p'), int(mi), 0))


def read_post(post):
    """a news post about a Champions Meeting or League of Heroes -> dict(kind, name, start, end or None, and the race conditions it has), None: another post or no date in it"""
    title = post.get('title') or ''; m = re.search(r'Champions Meeting: (.+?)(?= is | has |!|$)', title); kind = 'CM' if m else 'LOH' if 'League of Heroes' in title else None
    if not kind: return None
    text = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]*>', ' ', post.get('message') or ''))); out = dict(kind=kind, name=m[1].strip() if m else 'League of Heroes', end=None)
    one = re.search(r'Round 1: From ' + _DATE, text) if kind == 'CM' else None; span = re.search(r'Event (?:Availability )?Period:?\s*(?:Event: )?(?:From )?' + _DATE + r'(?:\s*[–—-]\s*' + _DATE + ')?', text)
    if one and one[6]: out['start'] = _stamp(one.groups())
    elif span and (span[6] or span[12]):
        a, b = span.groups()[:6], span.groups()[6:]; out['start'] = _stamp(a, b[5])
        if b[0]:
            out['end'] = _stamp(b, a[5]) + 59
            if out['end'] < out['start']: out['start'] = _stamp(a, int(b[5]) - 1)      # (from December to January: only the end has its year)
    else: return None
    r = re.search(r'Race Conditions?:? (.{0,220})', text)
    if r:
        words = [w.strip() for w in r[1].split('/')]; out['track'] = words[0]
        for w in words[1:]:
            d = re.match(r'([\d,]+) ?m\b', w); first = w.split(' ')[0]
            if d: out['distance'] = int(d[1].replace(',', ''))
            if first in ('Inner', 'Outer'): out['inout'] = first
            for k, v in _WORDS.items():
                if first in v: out.setdefault(k, v[first])
    return out


def add_news(entries, posts, tracks):
    """entries of cm_list or loh_list with the dates and conditions of the posts of their kind (oldest first)"""
    E = {c['cm']: dict(c) for c in entries}
    for p in posts:
        same = lambda c: 'length' in c or c['name'].lower() == p['name'].lower()
        course = lambda c: all(p.get(k) is None or p[k] == v for k, v in (('distance', c['distance']), ('surface', c['surface']), ('track', (tracks.get(str(c['track'])) or {}).get('name'))))
        near = [c for c in E.values() if c.get('global_start') and abs(c['global_start'] - p['start']) < 10 * 86400 and same(c)]
        if not near:                                         # a new one: the next with this name (LOH: with this racecourse, else the very next) after the last one before it
            last = max([n for n, c in E.items() if c.get('global_start') and c['global_start'] < p['start']], default=0); ahead = [c for n, c in sorted(E.items()) if n > last and not c.get('global_start') and same(c)][:6]
            near = [c for c in ahead if course(c)] or ahead
            if not near or 'length' not in near[0] and near[0]['cm'] > last + 6: continue
        c = near[0]; length = c.get('length') or 6 * 86400 - 60; c.update(global_start=p['start'], global_end=p['end'] or (c.get('global_end') if c.get('global_start') == p['start'] else None) or p['start'] + length, source='global', official=True)
        for tid, t in tracks.items():                        # (another racecourse than on the Japanese server)
            if t['name'] != p.get('track') or course(c): continue
            fit = [k for k in t['courses'] if k['distance'] == p.get('distance') and k['surface'] == p.get('surface')]; io = {'Inner': 2, 'Outer': 3}.get(p.get('inout')); fit = [k for k in fit if k['inout'] == io] or fit
            if fit: c.update(courseId=fit[0]['id'], track=int(tid), distance=fit[0]['distance'], surface=fit[0]['surface'], turn=fit[0]['turn'])
        for k in ('season', 'ground', 'weather', 'time'):
            if p.get(k): c[k] = p[k]
        if 'length' in c: c['random'] = not (p.get('ground') and p.get('weather')) and c.get('random', True)
    return [E[n] for n in sorted(E)]


def news():
    """the posts of the last months about CMs and LOHs, oldest first"""
    got = {}
    for off in (0, 50):
        d = get(NEWS, post=dict(announce_label=0, limit=50, offset=off)); L = d.get('information_list')
        if not L and not off: raise BadData('the answer has no news in it')
        for x in L or []: got[x['announce_id']] = x
    return [p for p in (read_post(x) for x in sorted(got.values(), key=lambda x: str(x.get('post_at')))) if p]


def event_dates():
    """reads the CMs and LOHs of the global server from GameTora and from the official news into cm_list and loh_list -> (True if something is new, {source: None or why it failed}). Where both know something, the news counts"""
    res = {}; tracks = present('racetracks') or {}; courses = {c['id'] for t in tracks.values() for c in t['courses']}
    old = {n: present(n) or [] for n in ('cm_list', 'loh_list')}; new = dict(old)
    try:
        man = get(GAMETORA + 'manifests/umamusume.json'); ld = lambda key: get(f'{GAMETORA}umamusume/{key}.{man[key]}.json')
        C = {c['cm']: c for c in old['cm_list']}
        for g in ld('en/events/champions-meeting'):
            c = cm_entry(dict(id=g['id'], name=(C.get(g['id']) or {}).get('name_jp') or g.get('name')), g)
            if c['courseId'] in courses: C[g['id']] = c      # (a new racecourse comes with the update of all lists: only the dates until then)
            elif g['id'] in C: C[g['id']] = dict(C[g['id']], global_start=c['global_start'], global_end=c['global_end'])
        cms = keep_official([C[k] for k in sorted(C)], 'cm_list')
        L = [c for c in keep_official(loh_entries(ld('events/league-of-heroes'), ld('en/events/league-of-heroes')), 'loh_list') if c['courseId'] in courses]
        new = dict(cm_list=cms, loh_list=L); res['GameTora'] = None
    except Exception as e: res['GameTora'] = why(e)
    try:
        posts = news(); new = {n: add_news(new[n], [p for p in posts if p['kind'] == k], tracks) for n, k in (('cm_list', 'CM'), ('loh_list', 'LOH'))}; res['Official news'] = None
    except Exception as e: res['Official news'] = why(e)
    files = {n: v for n, v in new.items() if v and v != old[n]}
    if files: check(files); save(files)
    return bool(files), res


def gametora():
    man = get(GAMETORA + 'manifests/umamusume.json')
    ld = lambda key: get(f'{GAMETORA}umamusume/{key}.{man[key]}.json')
    cards = ld('character-cards')
    jp, en = ld('events/champions-meeting'), {x['id']: x for x in ld('en/events/champions-meeting')}
    lohs = loh_entries(ld('events/league-of-heroes'), ld('en/events/league-of-heroes'))
    names = {t['id']: t['name_en'] for t in ld('racetracks_extended')}
    tracks = {}
    for t in ld('racetracks'):
        tid = int(t['id'])
        tracks[str(tid)] = dict(name=names.get(tid, str(tid)), courses=[
            dict(id=c['id'], distance=c['length'], surface=c['terrain'], inout=c.get('inout', 1), turn=c.get('turn'))
            for c in sorted(t['courses'], key=lambda c: (c['terrain'], c['length'], c.get('inout', 1), c['id']))])
    cms = []
    for x in sorted(jp, key=lambda x: x['id']):
        cms.append(cm_entry(x, en.get(x['id'])))
    cms, lohs = keep_official(cms, 'cm_list'), keep_official(lohs, 'loh_list')
    # evolved skills per outfit: new (evolved) skill, old (gold skill it evolves from), condition groups
    # (any condition of a group is enough; every group is needed), servers that have it
    evos = {}
    for e in ld('evolutions'):
        if 'card_id' not in e: continue                      # scenario evolutions (no outfit)
        evos[str(e['card_id'])] = [dict(new=x['new'], old=x['old'], servers=x.get('servers', []),
                                        groups=[len(g) for g in x['conditions']], conditions=x['conditions'])
                                   for x in e['evolutions']]
    # skills each outfit can learn without a hint: innate ones from the start, awakening ones from awakening level 2, 3, 4, 5...
    card_skills = {str(c['card_id']): dict(innate=c.get('skills_innate') or [], awakening=c.get('skills_awakening') or [],
                                           unique=c.get('skills_unique') or [])
                   for c in cards}
    outfit_names = {str(c['card_id']): [c['name_en'], VERSIONS.get(c.get('version'), (c.get('version') or '').replace('_', ' ').title())] for c in cards}
    return dict(cm_list=cms, loh_list=lohs, racetracks=tracks, evolutions=evos, card_skills=card_skills, outfit_names=outfit_names), cards, ld('skills')


def small_png(b, size=ICON):
    """a PNG file made smaller (every new pixel is the average of the ones it covers), with transparency"""
    if b[:8] != b'\x89PNG\r\n\x1a\n': raise BadData('a skill picture is not a PNG file')
    i, z, pal, tr = 8, b'', b'', b''
    while i < len(b):
        n, kind = struct.unpack('>I4s', b[i:i + 8]); c = b[i + 8:i + 8 + n]; i += 12 + n
        if kind == b'IHDR': w, h, depth, colour, _, _, lace = struct.unpack('>IIBBBBB', c)
        elif kind == b'PLTE': pal = c
        elif kind == b'tRNS': tr = c
        elif kind == b'IDAT': z += c
    k = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[colour]
    if lace or not (depth == 8 or depth < 8 and colour == 3) or not 0 < w <= 512 or not 0 < h <= 512: raise BadData('a skill picture has an unknown format')
    raw, line, bpp, rows, last = zlib.decompress(z), (w * k * depth + 7) // 8, max(1, k * depth // 8), [], None
    last = bytearray(line)
    for y in range(h):
        f, r = raw[y * (line + 1)], bytearray(raw[y * (line + 1) + 1:(y + 1) * (line + 1)])
        for x in range(line):
            a = r[x - bpp] if x >= bpp else 0; u = last[x]; q = last[x - bpp] if x >= bpp else 0
            if f == 4: pa, pb, pc = abs(u - q), abs(a - q), abs(a + u - 2 * q); p = a if pa <= pb and pa <= pc else u if pb <= pc else q
            else: p = (0, a, u, (a + u) // 2)[f]
            r[x] = (r[x] + p) & 255
        last = r; px = []
        for x in range(w):
            if colour == 3: v = r[x * depth // 8] >> (8 - depth - x * depth % 8) & (1 << depth) - 1; px.append((*pal[3 * v:3 * v + 3], tr[v] if v < len(tr) else 255))
            else: v = r[x * k:x * k + k]; px.append((*(v[:3] if k > 2 else [v[0]] * 3), v[-1] if k in (2, 4) else 255))
        rows.append(px)
    side = lambda j, n: [(m, min(m + 1, (j + 1) * n / size) - max(m, j * n / size)) for m in range(int(j * n / size), min(n, int((j + 1) * n / size) + 1))]
    out = b''
    for y in range(size):
        out += b'\0'
        for x in range(size):
            s = [0.0] * 4; area = 0
            for yy, a in side(y, h):
                for xx, c in side(x, w): p = rows[yy][xx]; e = a * c; area += e; s[3] += e * p[3]; s[0] += e * p[3] * p[0]; s[1] += e * p[3] * p[1]; s[2] += e * p[3] * p[2]
            out += bytes([round(v / s[3]) if s[3] else 0 for v in s[:3]] + [round(s[3] / area)])
    part = lambda kind, c: struct.pack('>I', len(c)) + kind + c + struct.pack('>I', zlib.crc32(kind + c))
    return b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>IIBBBBB', size, size, 8, 6, 0, 0, 0)) + part(b'IDAT', zlib.compress(out, 9)) + part(b'IEND', b'')


def icons(skills, log=lambda m: None):
    """{of: {skill id: picture id}, png: {picture id: small PNG, base64}}: the pictures the app has stay, only new ones are downloaded. One that can't be had now
    is left out and tried again at the next update"""
    old = present('skill_icons') or {}; have = dict(old.get('png') or {})
    of = {str(x['id']): str(x.get('iconid') or s.get('iconid')) for s in skills for x in (s, s.get('gene_version')) if x and (x.get('iconid') or s.get('iconid'))}
    want = sorted(i for i in set(of.values()) - set(have) if i.isdigit())
    def one(i):
        try: return i, base64.b64encode(small_png(get(ICONS.format(i), raw=True))).decode()
        except Exception: return i, None
    if want: log(f'Downloading {len(want)} skill picture' + 's' * (len(want) > 1) + ' from GameTora...')
    with concurrent.futures.ThreadPoolExecutor(4) as ex: have.update((i, p) for i, p in ex.map(one, want) if p)
    return dict(of=of, png=have)


def extra(cards, skills, data, umas):
    """what GameTora has and the umalator (skill_data, umas) hasn't: skills and umas of the global server, and under jp_ those only Japan has
    (fan translations; the app shows them only for a loaded uma that has them)"""
    out = dict(skills={}, umas={}, jp_skills={}, jp_umas={})
    for s in skills:
        jp = 'en' in (s.get('unreleased') or [])
        for x in (s, s.get('gene_version')):                 # (the version other umas inherit)
            if x and str(x['id']) not in data:
                name = x.get('name_en') or s.get('name_en') or s.get('enname') or s.get('jpname') or f"skill {x['id']}"
                out['jp_skills' if jp else 'skills'][str(x['id'])] = dict(name=name, group=str(x['id'])[:-1], rarity=x['rarity'], cost=x.get('cost') or 0)
    known = {o for u in umas.values() for o in u['outfits']}
    for c in cards:
        a = c.get('aptitude') or []
        if str(c['card_id']) not in known and len(a) == 10:
            # (theirs: turf, dirt, distances, styles - ours: distances, styles, turf, dirt)
            out['umas' if c.get('release_en') else 'jp_umas'][str(c['card_id'])] = dict(name=c['name_en'], epithet=c.get('title_en_gl') or '',
                                                                                         aptitudes=['GFEDCBAS'.index(x) + 1 for x in a[2:] + a[:2]])
    return out


def site_files():
    f = {n: get(f'{UMALATOR}{n}.json') for n in SITE_FILES}
    for k, v in f['skill_data'].items(): v['rarity'], v['alternatives'], f['skill_meta'][k]['groupId'], f['skill_meta'][k]['baseCost']
    for u in f['umas'].values(): u['name'][-1], [o['aptitudes'] for o in u['outfits'].values()]
    return f


def kachi():
    return dict(kachi_known=dict(skills=sorted(get(KACHI + 'skill_meta.json')), outfits=sorted(o for u in get(KACHI + 'umas.json').values() for o in u.get('outfits', {}))))


def why(e):
    if isinstance(e, urllib.error.HTTPError): return f'the site answered with error {e.code}'
    if isinstance(e, BadData): return str(e)
    if isinstance(e, PermissionError): return 'Windows did not let the app write into its data folder'
    if isinstance(e, (OSError, http.client.HTTPException)): return 'no connection'
    return 'its data has a new layout'


def update(log=print):
    """-> {source: None (updated) or why it wasn't}"""
    res = {}
    def source(name, make):
        log(f'Downloading from {name}...')
        try: files = make(); check(files); save(files); res[name] = None
        except Exception as e: res[name] = why(e)            # (whatever a changed layout breaks: the present files stay)
    source("the umalator", site_files)                       # first: GameTora fills in what it doesn't have
    def gt():
        files, cards, skills = gametora()
        return files | dict(skill_icons=icons(skills, log), gametora_extra=extra(cards, skills, present('skill_data') or {}, present('umas') or {}))
    source('GameTora', gt)
    source('Kachi Dev', kachi)
    return res
