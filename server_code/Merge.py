"""Merging two people's words (or one person's two devices), line by line, so nobody's line is lost.

Pure functions, no tables. theme/assets/yb-together.js has the same algorithm for the browser side (words typed while a
save was on its way): change both together. Tests: tools/testing/test_server.py ("nobody loses a line").

A section is {"id", "kind", "text", "by"}; by = one entry per line of text: the ids of the people who wrote it, joined
with "+" ("" = the song's owner, "src" = came with the song it was remixed from).

The rules, for a line that was there before (base), mine (this save) and theirs (what is stored now):
  only one of us changed it      -> that change wins
  I deleted it, they changed it  -> their words stay (and the other way round)
  we both changed it             -> both versions stay, theirs first
  we both added lines in a place -> both stay, theirs first; the same line twice counts once
"""


def words(line):
    return [w for w in "".join(c.lower() if c.isalnum() or c == "'" else " " for c in line).split() if w]


def sim(a, b):
    """0..1: how much of a line survived an edit (shared start and end, or shared words)."""
    if a == b:
        return 1.0
    if not a.strip() or not b.strip():
        return 0.0
    n = min(len(a), len(b))
    p = 0
    while p < n and a[p] == b[p]:
        p += 1
    s = 0
    while s < n - p and a[-1 - s] == b[-1 - s]:
        s += 1
    wa, wb = words(a), words(b)
    left = list(wb)
    hit = 0
    for w in wa:
        if w in left:
            left.remove(w)
            hit += 1
    return max((p + s) / float(max(len(a), len(b))), 2.0 * hit / (len(wa) + len(wb)) if wa or wb else 0.0)


def align(base, new):
    """Where did each base line go? Returns (fate, ins): fate[i] = index in new of base line i (changed or not) or None
    if it was deleted; ins[k] = the indexes of new lines added before base line k (ins[len(base)] = at the end)."""
    n, m = len(base), len(new)
    fate, ins = [None] * n, [[] for _ in range(n + 1)]
    a = 0
    while a < n and a < m and base[a] == new[a]:
        fate[a] = a
        a += 1
    z = 0
    while z < n - a and z < m - a and base[n - 1 - z] == new[m - 1 - z]:
        fate[n - 1 - z] = m - 1 - z
        z += 1
    B, N = base[a:n - z], new[a:m - z]
    bn, nn = len(B), len(N)
    if not bn or not nn or bn * nn > 160000:  # nothing to pair up (or absurdly long): all deleted / all added
        ins[a] += list(range(a, m - z))
        return fate, ins
    cost = [[0.0] * (nn + 1) for _ in range(bn + 1)]
    pair = [[0.0] * (nn + 1) for _ in range(bn + 1)]
    for i in range(1, bn + 1):
        cost[i][0] = float(i)
    for j in range(1, nn + 1):
        cost[0][j] = float(j)
    for i in range(1, bn + 1):
        for j in range(1, nn + 1):
            s = sim(B[i - 1], N[j - 1])
            pair[i][j] = 0.0 if s == 1.0 else 1.7 - 1.3 * s
            cost[i][j] = min(cost[i - 1][j - 1] + pair[i][j], cost[i - 1][j] + 1, cost[i][j - 1] + 1)
    i, j = bn, nn
    while i or j:
        if i and j and abs(cost[i][j] - cost[i - 1][j - 1] - pair[i][j]) < 1e-9:
            fate[a + i - 1] = a + j - 1
            i, j = i - 1, j - 1
        elif j and abs(cost[i][j] - cost[i][j - 1] - 1) < 1e-9:
            ins[a + i].insert(0, a + j - 1)
            j -= 1
        else:
            i -= 1
    return fate, ins


def credit(line, was, was_by, me):
    """Who wrote a line after I changed it: me alone if hardly anything is left of it, else both of us."""
    if not was.strip() or sim(was, line) < 0.3:
        return me
    people = was_by.split("+")
    return was_by if me in people else "+".join((people + [me])[:4])


def _same_typing(theirs, their_by, mine, me):
    """My own half-typed line that an earlier save of mine already stored: the longer one replaces it."""
    return their_by == me and theirs.strip() and mine.strip() and (mine.startswith(theirs) or theirs.startswith(mine))


def merge_lines(base, mine, theirs, their_by, me):
    """Three lists of lines -> (lines, by, clashes). clashes = lines both of us changed (both kept)."""
    their_by = (list(their_by or []) + [""] * len(theirs))[:len(theirs)]
    if mine == base:
        return list(theirs), their_by, 0
    mf, mi = align(base, mine)
    tf, ti = align(base, theirs)
    out, by, clashes = [], [], 0
    for k in range(len(base) + 1):
        start = len(out)
        for j in ti[k]:
            out.append(theirs[j])
            by.append(their_by[j])
        here = list(range(start, len(out)))  # their new lines in this place, each may stand for one of mine
        for j in mi[k]:
            line = mine[j]
            twin = [x for x in here if out[x] == line] or [x for x in here if _same_typing(out[x], by[x], line, me)]
            if twin:
                here.remove(twin[0])
                if len(line) > len(out[twin[0]]):
                    out[twin[0]] = line
                continue
            out.append(line)
            by.append(me)
        if k == len(base):
            break
        b = base[k]
        m = None if mf[k] is None else mine[mf[k]]
        t = None if tf[k] is None else theirs[tf[k]]
        t_by = "" if tf[k] is None else their_by[tf[k]]
        if m == t:
            if t is not None:
                out.append(t)
                by.append(t_by)
        elif m == b:
            if t is not None:
                out.append(t)
                by.append(t_by)
        elif t == b:
            if m is not None:
                out.append(m)
                by.append(credit(m, b, t_by, me))
        elif m is None or not m.strip():  # I emptied it, they changed it: their words stay
            out.append(t)
            by.append(t_by)
        elif t is None or not t.strip():
            out.append(m)
            by.append(me)
        elif _same_typing(t, t_by, m, me):
            out.append(m if len(m) > len(t) else t)
            by.append(me)
        else:
            out += [t, m]
            by += [t_by, me]
            clashes += 1
    return out, by, clashes


def lines_of(sec):
    return (sec.get("text") or "").split("\n")


def _by(sec):
    n = len(lines_of(sec))
    return (list(sec.get("by") or []) + [""] * n)[:n]


def _sec(sec, lines=None, by=None, kind=None):
    lines = lines_of(sec) if lines is None else lines
    return {"id": sec["id"], "kind": kind or sec.get("kind") or "Verse", "text": "\n".join(lines),
            "by": _by(sec) if by is None else by}


def merge_sections(base, mine, theirs, me):
    """Whole songs -> (sections, clashes). Sections are matched by id."""
    B, M = {s["id"]: s for s in base}, {s["id"]: s for s in mine}
    T = {s["id"]: s for s in theirs}
    out, clashes = [], 0
    for t in theirs:
        i, m, b = t["id"], M.get(t["id"]), B.get(t["id"])
        if m is None:
            if b is None or lines_of(t) != lines_of(b):  # new, or changed since I last saw it: my delete doesn't take it
                out.append(_sec(t))
            continue
        lines, by, n = merge_lines(lines_of(b) if b else [], lines_of(m), lines_of(t), _by(t), me)
        clashes += n
        kind = m.get("kind") if b is None or m.get("kind") != b.get("kind") else t.get("kind")
        out.append(_sec(t, lines, by, kind))
    # my order, if I moved sections and they didn't
    common = [s["id"] for s in base if s["id"] in M and s["id"] in T]
    order = lambda secs: [s["id"] for s in secs if s["id"] in common]  # noqa: E731
    if order(mine) != common and order(theirs) == common:
        slots = [x for x, s in enumerate(out) if s["id"] in common]
        have = {s["id"]: s for s in out}
        for x, i in zip(slots, order(mine)):
            out[x] = have[i]
    for x, m in enumerate(mine):
        i = m["id"]
        if i in T:
            continue
        b = B.get(i)
        if b is not None and lines_of(m) == lines_of(b):  # they deleted it and I hadn't touched it
            continue
        was = lines_of(b) if b else []
        new = _sec(m, by=[me if ln not in was else "" for ln in lines_of(m)])
        at = 0
        for p in range(x - 1, -1, -1):
            hit = [k for k, s in enumerate(out) if s["id"] == mine[p]["id"]]
            if hit:
                at = hit[0] + 1
                break
        out.insert(at, new)
    return out, clashes


def with_ids(sections):
    """Every section gets an id (songs from before co-writing have none: s0, s1 ... by place) and one `by` per line."""
    out, seen = [], set()
    for n, s in enumerate(sections or []):
        i = str(s.get("id") or "s%d" % n)
        while i in seen:
            i += "x"
        seen.add(i)
        out.append(_sec(dict(s, id=i)))
    return out
