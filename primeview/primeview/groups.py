"""Gruppieren wie CorelDRAW (Punkt 102, seit 1.9.4) – nur Auswahlhilfe in PrimeView, die Datei bleibt unverändert.

Eine Gruppenliste je Seite ist ein Tupel von Einträgen (gid, Eltern-gid oder None, frozenset(direkte Elemente)).
Elemente sind bei Objekten Auswahl-Elemente der Objektauswahl (Objektnummer, (Objekt, Teil) …), bei Schneidekonturen
Kennzeichen einer Kontur (`cut_sig`). Gruppen lassen sich verschachteln (Gruppe in Gruppe); ein Element gehört höchstens
einer Gruppe direkt an.

Klick wählt die äußerste Gruppe, Strg+Klick ein einzelnes Element darin. Strg+G gruppiert die Auswahl (ganze Gruppen
darin werden Untergruppen), Strg+U hebt die äußerste Ebene auf, „Alle Gruppierungen aufheben“ alle Ebenen."""
import itertools

_gids = itertools.count(1)


def new_gid(groups=()):
    """Neue Gruppenkennung (größer als alle vorhandenen)."""
    n = next(_gids)
    used = {g[0] for g in groups}
    while n in used:
        n = next(_gids)
    return n


def _base(x):
    return x[0] if isinstance(x, tuple) and x and isinstance(x[0], int) else x


def direct_of(groups, item, match=None):
    """Gruppe, der `item` direkt angehört (gid) oder None. match(Element der Gruppe, item) → bool (Standard: gleich
    bzw. gleiche Objektnummer bei Teilen)."""
    for gid, _p, items in groups:
        if item in items:
            return gid
    b = _base(item)
    for gid, _p, items in groups:
        if match is not None:
            if any(match(x, item) for x in items):
                return gid
        elif b != item and b in items:
            return gid
    return None


def parent_of(groups, gid):
    for g, p, _i in groups:
        if g == gid:
            return p
    return None


def top_of(groups, item, match=None):
    """Äußerste Gruppe, zu der `item` gehört, oder None."""
    g = direct_of(groups, item, match)
    seen = set()
    while g is not None and g not in seen:
        seen.add(g)
        p = parent_of(groups, g)
        if p is None:
            return g
        g = p
    return g


def children(groups, gid):
    return [g for g, p, _i in groups if p == gid]


def leaves(groups, gid):
    """Alle Elemente einer Gruppe (rekursiv)."""
    out, todo, seen = set(), [gid], set()
    while todo:
        g = todo.pop()
        if g in seen:
            continue
        seen.add(g)
        for gg, p, items in groups:
            if gg == g:
                out |= set(items)
            if p == g:
                todo.append(gg)
    return out


def count_units(groups, gid):
    """Anzahl direkter Bestandteile (Elemente + Untergruppen) – für „Gruppe aus n Elementen“."""
    for g, _p, items in groups:
        if g == gid:
            return len(items) + len(children(groups, gid))
    return 0


def group(groups, sel, match=None):
    """Auswahl `sel` gruppieren: Elemente in einer Gruppe bringen ihre äußerste Gruppe als Untergruppe mit, die übrigen
    werden direkte Elemente. Rückgabe (neue Gruppenliste, gid) oder (groups, None), wenn weniger als zwei Bestandteile."""
    tops, loose = set(), set()
    for it in sel:
        t = top_of(groups, it, match)
        if t is not None:
            tops.add(t)
        else:
            loose.add(it)
    if len(tops) + len(loose) < 2:
        return tuple(groups), None
    gid = new_gid(groups)
    out = [(g, (gid if g in tops else p), items) for g, p, items in groups]
    out.append((gid, None, frozenset(loose)))
    return tuple(out), gid


def ungroup(groups, gids, all_levels=False):
    """Gruppen `gids` auflösen: eine Ebene (Untergruppen werden selbständig) bzw. alle Ebenen (auch Untergruppen)."""
    drop = set(gids)
    if all_levels:
        todo = list(drop)
        while todo:
            g = todo.pop()
            for c in children(groups, g):
                if c not in drop:
                    drop.add(c)
                    todo.append(c)
    out = []
    for g, p, items in groups:
        if g in drop:
            continue
        while p in drop:
            p = parent_of(groups, p)
        out.append((g, p, items))
    return clean(tuple(out))


def clean(groups):
    """Leere Gruppen und Gruppen mit nur einem Bestandteil auflösen (wie CorelDRAW nach dem Löschen)."""
    groups = tuple(groups)
    changed = True
    while changed:
        changed = False
        for g, p, items in groups:
            n = len(items) + len(children(groups, g))
            if n < 2:
                # einziges Element bzw. einzige Untergruppe rückt eine Ebene hoch
                out = []
                for g2, p2, it2 in groups:
                    if g2 == g:
                        continue
                    if p2 == g:
                        p2 = p
                    out.append((g2, p2, it2))
                if items and p is not None:
                    out = [(g2, p2, (it2 | items) if g2 == p else it2) for g2, p2, it2 in out]
                groups = tuple(out)
                changed = True
                break
    return groups


def remap(groups, fn):
    """Elemente umrechnen (fn → neues Element oder None = entfällt)."""
    out = []
    for g, p, items in groups:
        new = set()
        for x in items:
            j = fn(x)
            if isinstance(j, list):                 # 318: ein Element → mehrere (getrennte Kombination)
                new.update(j)
            elif j is not None:
                new.add(j)
        out.append((g, p, frozenset(new)))
    return clean(tuple(out))


def expand(groups, items, match=None):
    """Auswahl um die äußersten Gruppen ihrer Elemente erweitern (Klick auf ein Element = ganze Gruppe)."""
    out = set(items)
    for it in list(items):
        t = top_of(groups, it, match)
        if t is not None:
            out |= leaves(groups, t)
    return out


def tops_in(groups, items, match=None):
    """{äußerste gid: Elemente der Auswahl darin} für die Elemente einer Auswahl."""
    out = {}
    for it in items:
        t = top_of(groups, it, match)
        if t is not None:
            out.setdefault(t, set()).add(it)
    return out


# ---------------------------------------------------------------------------
# Schneidekonturen: Kennzeichen einer Kontur, das Bearbeiten (andere Zuweisung, versetzen) übersteht
# ---------------------------------------------------------------------------
def cut_sig(u):
    """Kennzeichen einer Schneidekontur (Einheit aus `Document.cut_units`): ein Punkt im Inneren der Kontur
    (bzw. auf der Linie bei Linien der Datei), auf 0,1 pt gerundet."""
    try:
        a = u.get("area")
        if a is not None and not a.is_empty:
            p = a.representative_point()
            return ("a", round(p.x, 1), round(p.y, 1))
        ln = u["line"]
        p = ln.interpolate(0.37, normalized=True)
        return ("l", round(p.x, 1), round(p.y, 1))
    except Exception:
        return None


def cut_match(sig, u):
    """Gehört die Kontur `u` zum Kennzeichen `sig`?"""
    if not sig or u is None:
        return False
    try:
        from shapely.geometry import Point
        pt = Point(sig[1], sig[2])
        a = u.get("area")
        if sig[0] == "a" and a is not None:
            return a.buffer(0.3).contains(pt)
        return u["line"].distance(pt) <= 0.5
    except Exception:
        return False


def cut_resolver(groups, units):
    """match-Funktion für Schneidekonturen: Element (Kennzeichen) passt zur Einheits-Id, wenn die Einheit es enthält.
    Kennzeichen werden der kleinsten passenden Einheit zugeordnet (eine Kontur innerhalb einer anderen)."""
    by_id = {u["id"]: u for u in units}
    owner = {}
    for _g, _p, items in groups:
        for s in items:
            cands = [u for u in units if cut_match(s, u)]
            if cands:
                best = min(cands, key=lambda u: (u.get("area").area if u.get("area") is not None else 0.0))
                owner[s] = best["id"]

    def match(sig, uid):
        return owner.get(sig) == uid
    return match, by_id
