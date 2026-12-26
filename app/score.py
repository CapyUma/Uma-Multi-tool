"""The rank score (evaluation) of a trained uma, as the game counts it. score(rec) for any record of the app; run this file to check it against your own veterans.

  score = points of the five stats + points of the skills. Worked out on 2026-12-26 from master.mdb and 259 veterans with their real scores: exact for 252 of them,
  the other 7 were 1 to 65 points off (reason not found).
  * stat: every point of a stat is worth LOW[its block of 50] up to 1200, HIGH[its block of 10] above; the sum of each stat is rounded down.
    HIGH was fitted to stats up to 1651; above that it is only a guess, and single stats may be a point off. A stat of 1200 gives 3841
  * skill: grade_value of skill_data in master.mdb (a gold and its white one: only the one owned) x the aptitude the skill needs: S / A 1.1, B / C 0.9, D / E / F 0.8, G 0.7, rounded.
    Style (tags 101-104) and distance (201-204) count, both if a skill needs both, the better one if it lists several. The surface (501, 502) does NOT count, nor ground, season ...
  * own unique skill: its level x 170, x 120 for umas with 1 or 2 stars. Inherited uniques are ordinary skills (180)
"""
import math, sqlite3

LOW = (.5, .8, 1, 1.3, 1.6, 1.8, 2.1, 2.4, 2.6, 2.8, 2.9, 3, 3.1, 3.3, 3.4, 3.5, 3.9, 4.1, 4.2, 4.3, 5.2, 5.5, 6.6, 6.8, 6.9)      # (0-49, 50-99 ...; the last one is only 1200)
HIGH = (71 / 9, 8, 8.1, 8.3, 8.4, 8.5, 8.6, 8.8, 8.9, 9.0, 9.2, 9.3, 9.5, 9.6, 9.7, 9.8, 9.9, 10.1, 10.2, 10.3, 10.5, 10.6, 10.7, 10.9, 11.0, 11.1, 11.3, 11.4, 11.5, 11.7,
        11.8, 11.9, 12.1, 12.2, 12.3, 12.4, 12.6, 12.7, 12.8, 13.0, 13.1, 13.2, 13.4, 13.5, 13.6, 13.7)                                  # (1201-1209, 1210-1219 ...)
APT = (0, .7, .8, .8, .8, .9, .9, 1.1, 1.1)       # by aptitude 1 = G ... 8 = S
TAGS = {101: 'RunningStyleNige', 102: 'RunningStyleSenko', 103: 'RunningStyleSashi', 104: 'RunningStyleOikomi', 201: 'DistanceShort', 202: 'DistanceMile', 203: 'DistanceMiddle', 204: 'DistanceLong'}
_G = None


def stat_points(v):
    s = sum(LOW[x // 50] for x in range(min(v, 1200) + 1)) + sum(HIGH[min((x - 1200) // 10, len(HIGH) - 1)] for x in range(1201, v + 1))
    return math.floor(s + 1e-6)


def grades():
    """{skill id: (grade_value, rarity, tags)} from the game's own database"""
    global _G
    if _G is None:
        import inherit
        c = sqlite3.connect('file:' + inherit.MDB.replace('\\', '/').replace('%', '%25').replace('?', '%3f').replace('#', '%23') + '?mode=ro', uri=True, timeout=5)
        try: _G = {i: (g, r, [int(x) for x in str(t).split('/') if x.isdigit()]) for i, g, r, t in c.execute('select id, grade_value, rarity, tag_id from skill_data')}
        finally: c.close()
    return _G


def skill_points(sid, level, proper, stars=5):
    """points of one skill; proper = the aptitudes of the record (1 = G ... 8 = S)"""
    value, rarity, tags = grades()[int(sid)]
    if rarity in (3, 4, 5): return level * (170 if stars >= 3 else 120)
    f = 1
    for family in (1, 2):
        a = [proper[TAGS[t]] for t in tags if t in TAGS and t // 100 == family]
        if a: f *= APT[max(a)]
    return round(value * f)


def score(rec):
    return sum(map(stat_points, rec['stats'])) + sum(skill_points(s, lv, rec['proper'], rec.get('rarity') or 5) for s, lv in rec['skills'])


if __name__ == '__main__':
    import uma_multitool as vc
    off = []; n = 0
    for kind, r, _ in vc.list_all():
        if kind != 'veteran' or not r.get('score') or r.get('parent'): continue
        d = r['score'] - score(r); n += 1
        if r.get('test'): print(f"{r['test']}: {score(r)}")
        if d: off.append(d)
    print(f'{n - len(off)} of {n} veterans exact' + (f', the others off by {sorted(off)}' if off else ''))
