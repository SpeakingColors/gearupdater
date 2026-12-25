"""The search box: looks through every product, best match first, and forgives spaces, doubled letters and small typos.

The mockup (docs/mockup/source) holds the same rules in JavaScript; tests/test_search.py runs both on the same queries."""
import re
import unicodedata

from . import model as MD

# how good a hit is, best first
WHOLE, START, NEAR, INSIDE, KEYWORD, TEXT, TYPO = 100, 60, 55, 50, 40, 20, 10


def norm(s):
    """Lower case, no accents, and doubled letters as one, so 'Purrrstressor', 'purstressor' and 'PURRSTRESSOR' are the same."""
    s = unicodedata.normalize("NFKD", str(s or "")).lower()
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"([a-z])\1+", r"\1", s)


def words(s):
    return re.findall(r"[a-z0-9]+", norm(s))


def distance(a, b, limit):
    """Typing mistakes between two words (missing, extra, wrong or swapped letters), or limit + 1 when there are more."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    before, prev = None, list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            d = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y))
            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                d = min(d, before[j - 2] + 1)
            cur.append(d)
        before, prev = prev, cur
    return min(prev[-1], limit + 1)


def allowed(word):
    """How many mistakes a word of this length may have."""
    return 0 if len(word) < 4 else 1 if len(word) < 8 else 2


def fields(row):
    """(name, search words, text, not installed) of one row: everything the search looks at."""
    p = row.product
    return (p.name, "%s %s %s %s" % (p.keywords, p.tag, p.kind_label, MD.CAT_LABEL.get(p.cat, "")),
            "%s %s %s %s" % (p.about, MD.STATUS_TEXT[row.status], MD.status_line(row), "installed" if MD.in_tab(row, "installed") else ""),
            MD.in_tab(row, "notinstalled"))


class Entry:
    def __init__(self, row):
        name, keys, text, self.missing = fields(row)
        self.name, self.keys, self.text = words(name), words(keys), words(text)
        self.joined = "".join(self.name)

    def word_score(self, w, typos):
        if any(n.startswith(w) for n in self.name):
            return START
        if len(w) > 1 and w in self.joined:
            return INSIDE
        if any(k.startswith(w) for k in self.keys):
            return KEYWORD
        if any(t.startswith(w) or (len(w) > 3 and w in t) for t in self.text):
            return TEXT
        n = allowed(w)
        if typos and n and any(distance(w, k, n) <= n or (len(k) > len(w) and distance(w, k[:len(w)], n) <= n) for k in self.name + [self.joined] + self.keys):
            return TYPO
        return 0

    def score(self, query, typos=False):
        """0 = no match. Every word must be found somewhere; the weakest word decides, the others break a tie."""
        ws = words(query)
        if not ws:
            return 0
        whole = "".join(ws)
        if self.joined.startswith(whole):
            return WHOLE * 1000 + (1 if self.joined == whole else 0)
        if self.missing and "instaled" in ws and "not" not in ws:        # 'installed' must not find 'Not installed'
            return 0
        n = allowed(whole)
        if len(whole) > 5 and distance(whole, self.joined, n) <= n:       # 'supersaw' means SupurrSaw before any other supersaw
            return NEAR * 1000
        got = [self.word_score(w, typos) for w in ws]
        if all(got):
            return min(got) * 1000 + sum(got)
        if len(whole) > 3 and whole in self.joined:                       # 'cat pro' style: the words run together in the name
            return INSIDE * 1000
        return TYPO * 1000 if typos and n and distance(whole, self.joined, n) <= n else 0


def search(rows, query):
    """The rows that match, best first; products with an update go first among equals. Typing mistakes only count
    when nothing matches as typed."""
    entries = [(r, Entry(r)) for r in rows]
    for typos in (False, True):
        hits = [(e.score(query, typos), r) for r, e in entries]
        hits = [(s, r) for s, r in hits if s]
        if hits:
            hits.sort(key=lambda h: (-h[0], h[1].status != MD.UPDATE, h[1].product.name.lower()))
            return [r for _, r in hits]
    return []


def closest(rows, query):
    """The product whose name looks most like the query, for 'Did you mean ...?', or None when nothing comes near."""
    q = "".join(words(query))
    best, name = 0.0, None
    if len(q) < 3:
        return None
    for r in rows:
        for w in [Entry(r).joined] + Entry(r).name:
            size = max(len(q), len(w))
            like = 1 - distance(q, w, size) / size
            if like > best:
                best, name = like, r.product.name
    return name if best >= 0.5 else None
