"""Saved parents: parents other trainers lend, kept in the veteran list (output\\saved_parents.json) until they are deleted. Added in the Parent search tab or
after a friend code search. Only their sparks, race wins and score are known, so they are for the Inheritance tab; simulations refuse them (App.no_stats)."""
import json, os, time, uuid

import cm_builds as cb
import uma_multitool as vc

FILE = os.path.join(vc.APP, 'output', 'saved_parents.json')
KEYS = ('code', 'trainer', 'card', 'score', 'updated', 'site')


def make(g, saved=None, pid=None):
    """a parent as found by friend code or search -> a record of the veteran list. Stats and skills are unknown; aptitudes: the outfit's own"""
    apt = vc.outfit_info(g['card'])[2] or [1] * 10; proper = dict(zip(vc.PROPER_KEYS, apt)); score = g.get('score')
    ranks = cb.tables().get('ranks') or {}
    return dict({k: g.get(k) for k in KEYS}, parent=pid or uuid.uuid4().hex, stats=[0] * 5, style=1 + max(range(4), key=lambda i: apt[4 + i]), proper=proper, skills=[], rarity=None, mood=None,
                rank=max((r for r, least in ranks.items() if score and least <= score), default=None), created=None, source='saved parent', saved=saved or time.strftime('%Y-%m-%d %H:%M'), tree=g['tree'])


class SavedParents:
    def __init__(self): self.recs = self.load()

    @staticmethod
    def load():
        if not os.path.exists(FILE): return []
        try:
            with open(FILE, encoding='utf-8') as f: d = json.load(f)
            return [make(dict(x, card=int(x['card']), tree={k if k == 'self' else int(k): dict(card=n['card'], factors=n['factors'], wins=n['wins']) for k, n in x['tree'].items()}), str(x['saved']), str(x['id'])) for x in d]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            try: os.replace(FILE, FILE + '.unreadable')      # kept, so that saving doesn't overwrite it
            except OSError: pass
            return []

    def store(self):
        """OSError: not saved"""
        os.makedirs(os.path.dirname(FILE), exist_ok=True)
        with open(FILE + '.tmp', 'w', encoding='utf-8') as f:
            json.dump([dict({k: r[k] for k in KEYS}, id=r['parent'], saved=r['saved'], tree=r['tree']) for r in self.recs], f, ensure_ascii=False)
        os.replace(FILE + '.tmp', FILE)

    def items(self): return [('veteran', r, f"<saved parent {r['parent']}>") for r in self.recs]

    def has(self, g): return any(r['code'] == g['code'] and r['tree'] == g['tree'] for r in self.recs)
    def has_tree(self, tree): return any(r['tree'] == tree for r in self.recs)

    def add(self, *gs):
        """-> (new, updated): a trainer lends one parent at a time, so another one of the same trainer replaces the one saved before (its label stays)"""
        new = up = 0; before = list(self.recs)
        for g in gs:
            if self.has(g): continue
            i = next((i for i, r in enumerate(self.recs) if g['code'] and r['code'] == g['code']), None)
            if i is None: self.recs.insert(new, make(g)); new += 1
            else: self.recs[i] = make(g, pid=self.recs[i]['parent']); up += 1
        try: self.store()
        except OSError: self.recs = before; raise
        return new, up

    def delete(self, rec):
        before = self.recs; self.recs = [r for r in self.recs if r['parent'] != rec['parent']]
        try: self.store()
        except OSError: self.recs = before; raise
        vc.set_label(rec, '')
