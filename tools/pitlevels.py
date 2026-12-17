#!/usr/bin/env python3
"""PETSCII Pit story levels: make, pack and preview the STORY game's levels.

Generated levels follow the game's own rules (petsciipit.bas 4460-5230,
hole 5850-5880, rune 6300-6330), with whole-level retries instead of the
game's give-up-after-2000-tries overlap, and every level is checked so it can
be completed (start room centre -> stairs). A level can instead be drawn by
hand in levels.txt (level 1, the tutorial, is).

Packed level record (padded to whole 254-byte blocks):
  0      NR (rooms, 5-7 when generated)
  1..    NR x 4 bytes: x, y, width, height (room 1 = start, last = stairs)
  ..     NR bytes: room type RT% (1 entry, 2 stairs, 3 treasury, 4 room,
         5 apothecary)
  ..     2 bytes: hidden hole cell (lo, hi), $FFFF = none
  ..     CHAR's shop: side (0 = none; 1 top, 2 bottom, 3 left, 4 right), then
         if there is one its x, y (a 9x7 room, levels 5, 10 ... 100; the
         game furnishes it, the map holds its walls, door and corridor) and
         what CHAR says: length 1, line 1, length 2, line 2 (up to 19 each)
  ..     notes: count, then per note: cell lo, cell hi, length 1, line 1,
         length 2, line 2 (screen codes, up to 39 characters a line); bit 7
         of length 1 set = only readable with Glyph Lore
  ..     fixed monsters: count, then per monster: cell lo, cell hi, type
         (1 leech 2 goblin 3 imp 4 serpent 5 guard 6 cultist 7 golem), group size.
         0 = monsters are placed at random by the game.
  ..     teleportation circle (V30): 0 = none, 1 = a two-way pair, 2 = one-way;
         then circle A, circle B (0 for one-way), landing beside B (where
         stepping on A takes you), landing beside A (0 for one-way), 2 bytes
         each, lo/hi
  ..     hidden doors (V30): count, then per door: cell lo, cell hi, room
  ..     room names: per room a length and the text (screen codes);
         length 0 = the game names the room itself
  ..     map, rows 3-24 (880 cells) as runs: one byte = type*16 + (run-1)
Map cell types: 0 blank, 1 floor, 2 room wall, 3 the light (the ending's
cursor), 4 its halo, 5 potion, 6 chest, 7 rune, 8 note (scroll, screen code
167), 9 stairs, 10 corridor wall. Circles are floor and hidden doors are room
wall in the map; the game marks them (MA% 18 and 19) from their own lists.

Files:
  levels.prg    block 0 = "PIT LEVELS" header, then each level padded to
                whole 254-byte blocks (level 0 = the tutorial, then levels
                1-100), then the ending (line count, then per line a length
                and the text)
  levelidx.prg  load address $BC00 (STORY keeps it under the BASIC ROM and
                copies it to $C400 to read it): per record (102) track, sector, block
                count (made by reading the finished d64 back)

levels.txt (src/levels.txt in the repo, or next to the tool), one change per line, # = comment:
  12 seed 5123                     regenerate level 12 from another seed
  30 rune off                      no floor rune on level 30
  45 note LINE ONE | LINE TWO      a note, placed in a random room
  30 lore LINE ONE | LINE TWO      a note only Glyph Lore can read
  5 char LINE ONE | LINE TWO       what CHAR says in his shop (19 a line)
  1 room 2 4 7 5                   hand-made level: rooms in order (x y w h)
                                   map characters also: % circle (two = a pair),
                                   ~ the landing of a one-way circle, = hidden door
  1 shop 2 10 4                    a drawn level's CHAR's shop (side, x, y)
  1 group 12 6 3                   a drawn level's monster at x y comes 3 at a time
  100 escape 31 16                 where level 100's way-out circle appears once
                                   the line is changed (x y, a floor square in
                                   a room, not where you start; default: just
                                   right of the start)
  40 circle stairs oneway door     the level's teleportation circles (from
                                   level 10, generated levels): off, shortcut
                                   (a pair between two far rooms), stairs (the
                                   stairs room is cut off from the corridors)
                                   or loot (the rune's room, else a note's, is
                                   cut off); oneway = the far end has no circle
                                   back; door = the cut-off room's openings
                                   become hidden doors (loot + oneway always
                                   has doors, as the way back)
  1 name 4 DORMITORY               a room's name (any level)
  ending THE TEXT OF ONE LINE      the ending, up to 10 lines of 39
  1 map                            hand-made level: the next 22 lines are
                                   rows 3-24, 40 characters each, then "end"
     map characters: space blank, . floor, # room wall, + corridor wall,
     P potion, C chest, S stairs, R rune, N note, O hidden hole,
     * the light, : its halo,
     L G I E U T M monster (leech goblin imp serpent guard cultist golem)
     on floor.
     Notes on a hand-made map take the "note" lines in reading order.

usage: pitlevels.py sample <out-dir> [levels...]   preview PNGs + sizes
       pitlevels.py build <out-dir>                all 100: levels.prg,
                                                   previews, stats
       pitlevels.py index <d64>                    read levels back from the
                                                   d64, write levelidx.prg
"""
import random, sys, os

W, ROW0, ROW1 = 40, 3, 24
BLANK, FLOOR, WALL, POTION, CHEST, RUNE, NOTE, STAIRS, CWALL = 0, 1, 2, 5, 6, 7, 8, 9, 10
LIGHT, HALO = 3, 4
CIRCLE, DOOR = 18, 19       # the game's MA% values; not in the packed map
MONSTERS = "LGIEUTM"


def gen_level(lv, rng, rune=True, notes=()):
    """One level with the game's rules. Returns a dict, or None to retry."""
    ma = [0] * 1000
    rm = [0] * 1000
    nr = 5 + int(rng.random() * 3)
    qb = 0
    if lv > 0 and lv % 5 == 0:                         # CHAR's shop (petsciipitendless 4460)
        nr = 5 + int(rng.random() * 2)
        qb = 1 + int(rng.random() * 4)                 # 1 top, 2 bottom, 3 left, 4 right
        xs = 1 + int(rng.random() * 30)
        ys = 3 + int(rng.random() * 14)
        xs = {3: 1, 4: 30}.get(qb, xs)
        ys = {1: 3, 2: 16}.get(qb, ys)
    rooms = []
    for i in range(nr):
        for tr in range(2000):
            w1 = 4 + int(rng.random() * 4)
            h1 = 3 + int(rng.random() * 3)
            x1 = 1 + int(rng.random() * (39 - w1))
            y1 = 3 + int(rng.random() * (21 - h1))
            ok = all(x1 + w1 + 1 < rx or rx + rw + 1 < x1 or
                     y1 + h1 + 1 < ry or ry + rh + 1 < y1
                     for rx, ry, rw, rh in rooms)
            if (qb == 1 and y1 < 11) or (qb == 2 and y1 + h1 >= 16) or \
               (qb == 3 and x1 < 11) or (qb == 4 and x1 + w1 >= 30):
                ok = False                             # keep the shop's band clear
            if ok:
                break
        else:
            return None          # the game would accept an overlap here
        rooms.append((x1, y1, w1, h1))
    for i, (rx, ry, rw, rh) in enumerate(rooms, 1):
        for y in range(ry, ry + rh):
            for x in range(rx, rx + rw):
                ix = y * W + x
                if x in (rx, rx + rw - 1) or y in (ry, ry + rh - 1):
                    ma[ix] = WALL
                else:
                    ma[ix] = FLOOR
                    rm[ix] = i

    def cwalls(ux, uy):
        uz = uy * W + ux
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0), (-1, -1), (1, -1), (-1, 1), (1, 1)):
            if (dy < 0 and uy <= 3) or (dy > 0 and uy >= 24) or (dx < 0 and ux <= 0) or (dx > 0 and ux >= 39):
                continue
            if ma[uz + dy * W + dx] == BLANK:
                ma[uz + dy * W + dx] = CWALL

    def centre(r):
        rx, ry, rw, rh = r
        return rx + rw // 2, ry + rh // 2

    for i in range(nr - 1):
        cx, cy = centre(rooms[i])
        ex, ey = centre(rooms[i + 1])
        x = cx
        while x != ex:
            ix = cy * W + x
            ma[ix] = FLOOR
            if rm[ix] == 0:
                cwalls(x, cy)
            x += (ex > cx) - (ex < cx)
        y = cy
        while y != ey:
            ix = y * W + ex
            ma[ix] = FLOOR
            if rm[ix] == 0:
                cwalls(ex, y)
            y += (ey > cy) - (ey < cy)
    if qb:                                             # the shop room, its door and corridor (7400-7490)
        for y in range(ys, ys + 7):
            for x in range(xs, xs + 9):
                inner = xs < x < xs + 8 and ys < y < ys + 6
                ma[y * W + x] = FLOOR if inner else WALL
                if inner:
                    rm[y * W + x] = nr + 1
        d1 = xs + 4 + 4 * (qb == 3) - 4 * (qb == 4)
        d2 = ys + 3 + 3 * (qb == 1) - 3 * (qb == 2)
        ma[d2 * W + d1] = FLOOR
        best = min(range(nr), key=lambda k: (abs(centre(rooms[k])[0] - d1) + abs(centre(rooms[k])[1] - d2), k))
        ex, ey = centre(rooms[best])
        x, y = d1, d2

        def step(x, y):
            ix = y * W + x
            ma[ix] = FLOOR
            if rm[ix] == 0:
                cwalls(x, y)
        if qb > 2:
            while x != ex:
                x += (ex > x) - (ex < x)
                step(x, y)
        while y != ey:
            y += (ey > y) - (ey < y)
            step(x, y)
        while x != ex:
            x += (ex > x) - (ex < x)
            step(x, y)
    sx, sy = centre(rooms[-1])
    ma[sy * W + sx] = STAIRS
    rt = [0] * (nr + 1)

    def interior(pr):
        rx, ry, rw, rh = rooms[pr - 1]
        qx = rx + 1 + int(rng.random() * (rw - 2))
        qy = ry + 1 + int(rng.random() * (rh - 2))
        return qx, qy

    for _ in range(nr // 3 + 1):                       # potions
        pr = 2 + int(rng.random() * (nr - 2))
        qx, qy = interior(pr)
        ma[qy * W + qx] = POTION
        if rt[pr] == 0:
            rt[pr] = 5
    for _ in range(min(lv // 3 + 1, 5)):               # chests
        pr = 2 + int(rng.random() * (nr - 2))
        qx, qy = interior(pr)
        ma[qy * W + qx] = CHEST
        rt[pr] = 3
    rt[1] = 1
    rt[nr] = 2
    for i in range(2, nr):
        if rt[i] not in (3, 5):
            rt[i] = 4
    hz = -1                                            # hidden hole
    if not (lv < 5 or rng.random() * 5 >= lv - 4):
        while True:
            pr = 2 + int(rng.random() * (nr - 2))
            qx, qy = interior(pr)
            if ma[qy * W + qx] == FLOOR and (qx, qy) != centre(rooms[pr - 1]):
                hz = qy * W + qx
                break
    nlist = []
    for note in notes:                                 # story notes
        while True:
            pr = 2 + int(rng.random() * (nr - 2))
            qx, qy = interior(pr)
            ix = qy * W + qx
            if ma[ix] == FLOOR and ix != hz and (qx, qy) != centre(rooms[pr - 1]):
                ma[ix] = NOTE
                nlist.append((ix, note))
                break
    if lv >= 3 and rune:                               # floor rune
        while True:
            pr = 2 + int(rng.random() * (nr - 2))
            qx, qy = interior(pr)
            ix = qy * W + qx
            if ma[ix] == FLOOR and ix != hz and (qx, qy) != centre(rooms[pr - 1]):
                ma[ix] = RUNE
                break
    shop = (qb, xs, ys) if qb else None
    lvl = dict(lv=lv, nr=nr, rooms=rooms, rt=rt[1:], hole=hz, notes=nlist, monsters=[], names={}, ma=ma,
               shop=shop, made="generated")
    return lvl if reachable(lvl) else None



def moves(lvl):
    """Where you can step from each standing cell: walls block, hidden doors
    don't, and stepping onto a circle puts you on its landing (V30)."""
    ma = lvl["ma"]
    doors = {d for d, _ in lvl.get("doors", [])}
    jump = {}
    c = lvl.get("circle")
    if c:
        a, b, la, lb = c
        if a != la:                            # level 100's way out (a == la) leaves the level: plain floor here
            jump[a] = la
        if b:
            jump[b] = lb
    go = lambda n: n in doors or (ma[n] not in (BLANK, WALL, CWALL) and n not in jump) or n in jump
    out = {}
    for cell in range(ROW0 * W, (ROW1 + 1) * W):
        if cell in jump or not (cell in doors or ma[cell] not in (BLANK, WALL, CWALL)):
            continue
        y, x = divmod(cell, W)
        out[cell] = []
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < W and ROW0 <= ny <= ROW1:
                n = ny * W + nx
                if go(n):
                    out[cell].append(jump.get(n, n))
    return out


def spread(graph, start):
    seen, todo = {start}, [start]
    while todo:
        for n in graph.get(todo.pop(), ()):
            if n not in seen:
                seen.add(n)
                todo.append(n)
    return seen


def start_cell(lvl):
    rx, ry, rw, rh = lvl["rooms"][0]
    return (ry + rh // 2) * W + rx + rw // 2


def reachable(lvl):
    st = [c for c in range(1000) if lvl["ma"][c] == STAIRS]
    return bool(st) and st[0] in spread(moves(lvl), start_cell(lvl))


def way_out(lvl):
    """Every cell you can get to can still get to the stairs (V30)."""
    g = moves(lvl)
    st = [c for c in range(1000) if lvl["ma"][c] == STAIRS][0]
    back = {}
    for c, ns in g.items():
        for n in ns:
            back.setdefault(n, []).append(c)
    there = spread(g, start_cell(lvl))
    return st in there and there <= spread(back, st)


def room_of(lvl, cell):
    y, x = divmod(cell, W)
    for i, (rx, ry, rw, rh) in enumerate(lvl["rooms"]):
        if rx < x < rx + rw - 1 and ry < y < ry + rh - 1:
            return i
    return -1


def spot(lvl, k, rng, avoid):
    """A circle cell in room k (0-based) and a landing beside it."""
    rx, ry, rw, rh = lvl["rooms"][k]
    ma, centre = lvl["ma"], (ry + rh // 2) * W + rx + rw // 2
    free = lambda c: ma[c] == FLOOR and c != lvl["hole"] and c != centre and c not in avoid \
        and room_of(lvl, c) == k
    cells = [y * W + x for y in range(ry + 1, ry + rh - 1) for x in range(rx + 1, rx + rw - 1)]
    rng.shuffle(cells)
    for c in cells:
        if free(c):
            for d in (1, -1, W, -W):
                if ma[c + d] == FLOOR and room_of(lvl, c + d) == k and c + d != lvl["hole"] and c + d not in avoid:
                    return c, c + d
    return None


def openings(lvl, k):
    rx, ry, rw, rh = lvl["rooms"][k]
    return [y * W + x for y in range(ry, ry + rh) for x in range(rx, rx + rw)
            if (x in (rx, rx + rw - 1) or y in (ry, ry + rh - 1)) and lvl["ma"][y * W + x] == FLOOR]


def add_circles(lvl, mode, oneway, door, rng):
    """Place the level's circle pair and any hidden doors; falls back to a
    plain shortcut, then to none, if the way out can't be kept (V30)."""
    rooms, ma = lvl["rooms"], lvl["ma"]
    cen = lambda k: (rooms[k][0] + rooms[k][2] // 2, rooms[k][1] + rooms[k][3] // 2)
    dist = lambda a, b: abs(cen(a)[0] - cen(b)[0]) + abs(cen(a)[1] - cen(b)[1])
    stairs = next(c for c in range(1000) if ma[c] == STAIRS)
    for m in (mode, "shortcut"):
        if m == "off":
            break
        trial = dict(lvl, ma=list(ma), doors=[], circle=None)
        if m == "shortcut":
            pairs = sorted(((i, j) for i in range(len(rooms)) for j in range(i + 1, len(rooms))),
                           key=lambda ij: (-dist(*ij), ij))
            a, t = next(((i, j) for i, j in pairs if spot(trial, i, random.Random(0), ())
                         and spot(trial, j, random.Random(0), ())), (0, 0))
            if a == t:
                continue
            way = oneway
        else:
            if m == "stairs":
                t = room_of(lvl, stairs)
            else:
                t = next((room_of(lvl, c) for want in (RUNE, NOTE) for c in range(1000)
                          if ma[c] == want and room_of(lvl, c) not in (0, room_of(lvl, stairs), -1)), -1)
            if t <= 0 or (lvl["hole"] >= 0 and room_of(lvl, lvl["hole"]) == t):
                continue
            gaps = openings(lvl, t)
            hidden = door or (m == "loot" and oneway)
            if not gaps or len(gaps) > 4:
                continue
            for c in gaps:
                trial["ma"][c] = WALL
                if hidden:
                    trial["doors"].append((c, t + 1))
            a = max((i for i in range(len(rooms)) if i != t and spot(trial, i, random.Random(0), ())),
                    key=lambda i: (dist(i, t), i), default=-1)
            if a < 0:
                continue
            way = oneway
        s1 = spot(trial, a, rng, ())
        s2 = spot(trial, t, rng, s1 or ())
        if not s1 or not s2:
            continue
        trial["circle"] = (s1[0], 0, s2[1], 0) if way else (s1[0], s2[0], s2[1], s1[1])
        if way:                                   # one-way: you land on the spot itself
            trial["circle"] = (s1[0], 0, s2[0], 0)
        if not way_out(trial):
            continue
        if m == "loot" and not any(trial["ma"][c] in (RUNE, NOTE) and room_of(trial, c) == t
                                   for c in spread(moves(trial), start_cell(trial))):
            continue
        lvl.update(ma=trial["ma"], doors=trial["doors"], circle=trial["circle"], cut=m + " oneway" * way)
        return
    lvl.update(doors=[], circle=None, cut="off")


def make_level(lv, seed, rune=True, notes=()):
    rng = random.Random(seed)
    while True:
        l = gen_level(lv, rng, rune, notes)
        if l:
            l["seed"] = seed
            return l


def hand_level(lv, o):
    """A level drawn in levels.txt."""
    rows, rooms = o["map"], o.get("rooms", [])
    if len(rows) != 22:
        raise SystemExit("level %d map: %d rows, need 22 (rows 3-24)" % (lv, len(rows)))
    if len(rooms) < 2:
        raise SystemExit("level %d map: give at least 2 rooms (start and stairs)" % lv)
    ma, hole, mons, notepos = [0] * 1000, -1, [], []
    code = {" ": BLANK, ".": FLOOR, "#": WALL, "+": CWALL, "P": POTION, "C": CHEST,
            "S": STAIRS, "R": RUNE, "N": NOTE, "O": FLOOR, "*": LIGHT, ":": HALO,
            "%": FLOOR, "~": FLOOR, "=": WALL}      # V31: circle, one-way landing, hidden door
    circ, land, doors = [], [], []
    for y, row in enumerate(rows, ROW0):
        row = row.ljust(40)[:40]
        for x, ch in enumerate(row):
            ix = y * W + x
            if ch in MONSTERS:
                ma[ix] = FLOOR
                mons.append((ix, MONSTERS.index(ch) + 1, 1))
            elif ch in code:
                ma[ix] = code[ch]
                if ch == "O":
                    hole = ix
                if ch == "N":
                    notepos.append(ix)
                if ch == "%":
                    circ.append(ix)
                if ch == "~":
                    land.append(ix)
                if ch == "=":
                    doors.append(ix)
            else:
                raise SystemExit("level %d map: unknown character %r at row %d" % (lv, ch, y))
    texts = o.get("notes", [])
    if len(texts) != len(notepos):
        raise SystemExit("level %d map: %d N cells but %d note lines" % (lv, len(notepos), len(texts)))
    rt = [4] * len(rooms)
    for i, (rx, ry, rw, rh) in enumerate(rooms):
        cells = [ma[y * W + x] for y in range(ry + 1, ry + rh - 1) for x in range(rx + 1, rx + rw - 1)]
        if POTION in cells:
            rt[i] = 5
        if CHEST in cells:
            rt[i] = 3
    rt[0] = 1
    st = [i for i, (rx, ry, rw, rh) in enumerate(rooms)
          if STAIRS in [ma[y * W + x] for y in range(ry, ry + rh) for x in range(rx, rx + rw)]]
    rt[st[0] if st else -1] = 2               # the stairs room (hidden rooms may follow it)
    for ix, g in o.get("groups", {}).items():          # "N group x y n": a monster that comes n at a time
        for k, (mx, t, _) in enumerate(mons):
            if mx == ix:
                mons[k] = (mx, t, g)
    l = dict(lv=lv, nr=len(rooms), rooms=rooms, rt=rt, hole=hole, notes=list(zip(notepos, texts)),
             monsters=mons, names={}, ma=ma, seed=0, made="hand-made")
    if "shop" in o:
        l["shop"] = o["shop"]
    # circles: two % = a two-way pair (you land beside the other one); one % and one ~ = one-way, landing on ~
    if circ or land:
        if not (len(circ) == 2 and not land) and not (len(circ) == 1 and len(land) == 1):
            raise SystemExit("level %d map: circles are two %% (a pair) or one %% and one ~ (one-way)" % lv)
        def beside(c):
            for d in (1, -1, W, -W):
                if ma[c + d] == FLOOR and c + d not in circ and c + d not in land and c + d != hole:
                    return c + d
            raise SystemExit("level %d map: the circle at %d,%d has no floor beside it" % (lv, c % W, c // W))
        if land:
            l["circle"] = (circ[0], 0, land[0], 0)
        else:
            l["circle"] = (circ[0], circ[1], beside(circ[1]), beside(circ[0]))
    l["doors"] = []
    for ix in doors:                                    # a hidden door is in a room's wall
        k = next((i for i, (rx, ry, rw, rh) in enumerate(rooms)
                  if rx <= ix % W < rx + rw and ry <= ix // W < ry + rh), -1)
        if k < 0:
            raise SystemExit("level %d map: the hidden door at %d,%d is not in a room's wall" % (lv, ix % W, ix // W))
        l["doors"].append((ix, k + 1))
    if not reachable(l):
        raise SystemExit("level %d map: the stairs can't be reached from room 1's centre" % lv)
    return l


def as_drawn(l):
    """levels.txt lines that draw level l by hand: its rooms, map, CHAR's shop and monster
    groups (V31, for the level editor's Draw by hand). Notes, names and CHAR's lines stay."""
    lv, ch = l["lv"], {BLANK: " ", FLOOR: ".", WALL: "#", CWALL: "+", POTION: "P", CHEST: "C",
                       STAIRS: "S", RUNE: "R", NOTE: "N", LIGHT: "*", HALO: ":"}
    m = [ch.get(t, ".") for t in l["ma"]]
    if l["hole"] >= 0:
        m[l["hole"]] = "O"
    for ix, t, g in l["monsters"]:
        m[ix] = MONSTERS[t - 1]
    c = l.get("circle")
    if c and lv != 100:
        m[c[0]] = "%"
        if c[1]:
            m[c[1]] = "%"
        else:
            m[c[2]] = "~"
    for ix, k in l.get("doors", []):
        m[ix] = "="
    out = ["%d room %d %d %d %d" % ((lv,) + tuple(r)) for r in l["rooms"]]
    if l.get("shop"):
        out.append("%d shop %d %d %d" % ((lv,) + tuple(l["shop"])))
    out += ["%d group %d %d %d" % (lv, ix % W, ix // W, g) for ix, t, g in l["monsters"] if g > 1]
    out.append("%d map" % lv)
    out += ["".join(m[y * W:(y + 1) * W]).rstrip() for y in range(ROW0, ROW1 + 1)]
    out.append("end")
    return out


def screen_codes(text):
    out = bytearray()
    for ch in text.upper():
        c = ord(ch)
        if 64 <= c <= 95:
            c -= 64
        elif not 32 <= c <= 63:
            raise SystemExit("note: can't use %r" % ch)
        out.append(c)
    return bytes(out)


def read_options(path):
    opts = {}
    if not os.path.exists(path):
        return opts
    lines = open(path).read().split("\n")
    i = 0
    while i < len(lines):
        n, line = i + 1, lines[i].rstrip()
        i += 1
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = line.split(None, 2)
        if parts[0].lower() == "ending":
            t = line.split(None, 1)[1].strip() if len(parts) > 1 else ""
            if len(t) > 39:
                raise SystemExit("levels.txt line %d: an ending line is up to 39 characters" % n)
            opts.setdefault("ending", []).append(screen_codes(t))
            continue
        lv, cmd = int(parts[0]), parts[1].lower()
        o = opts.setdefault(lv, {})
        if cmd == "seed":
            o["seed"] = int(parts[2])
        elif cmd == "rune":
            o["rune"] = parts[2].strip().lower() != "off"
        elif cmd in ("note", "lore"):
            two = [t.strip() for t in parts[2].split("|")] + [""]
            if len(two) > 3 or max(len(two[0]), len(two[1])) > 39:
                raise SystemExit("levels.txt line %d: a note is up to 2 lines of 39 characters" % n)
            o.setdefault("notes", []).append((screen_codes(two[0]), screen_codes(two[1]), cmd == "lore"))
        elif cmd == "char":
            two = [t.strip() for t in parts[2].split("|")] + [""]
            if len(two) > 3 or max(len(two[0]), len(two[1])) > 19:
                raise SystemExit("levels.txt line %d: CHAR says up to 2 lines of 19 characters" % n)
            o["char"] = (screen_codes(two[0]), screen_codes(two[1]))
        elif cmd == "name":
            k, t = parts[2].split(None, 1)
            if len(t.strip()) > 30:
                raise SystemExit("levels.txt line %d: a room name is up to 30 characters" % n)
            o.setdefault("names", {})[int(k)] = screen_codes(t.strip())
        elif cmd == "escape":
            try:
                x, y = (int(v) for v in parts[2].split())
            except ValueError:
                raise SystemExit("levels.txt line %d: escape <x> <y>" % n)
            o["escape"] = y * W + x
        elif cmd == "circle":
            w = parts[2].lower().split()
            if not w or w[0] not in ("off", "shortcut", "stairs", "loot") or not set(w[1:]) <= {"oneway", "door"}:
                raise SystemExit("levels.txt line %d: circle off|shortcut|stairs|loot [oneway] [door]" % n)
            o["circle"] = (w[0], "oneway" in w, "door" in w)
        elif cmd == "shop":
            o["shop"] = tuple(int(v) for v in parts[2].split())
        elif cmd == "group":
            x, y, g = (int(v) for v in parts[2].split())
            o.setdefault("groups", {})[y * W + x] = g
        elif cmd == "room":
            o.setdefault("rooms", []).append(tuple(int(v) for v in parts[2].split()))
        elif cmd == "map":
            rows = []
            while lines[i].strip() != "end":
                rows.append(lines[i])
                i += 1
            i += 1
            o["map"] = rows
        else:
            raise SystemExit("levels.txt line %d: unknown command %s" % (n, cmd))
    return opts


def all_levels(opts):
    out = []
    for lv in range(0, 101):
        o = opts.get(lv, {})
        if "map" in o:
            l = hand_level(lv, o)
        else:
            l = make_level(lv, o.get("seed", 1000 + lv), o.get("rune", True), o.get("notes", ()))
            if 10 <= lv < 100:
                c = o.get("circle", ("shortcut", False, False))
                add_circles(l, c[0], c[1], c[2], random.Random(l["seed"] * 31 + 7))
        if lv == 100:                          # the way out: kept as a one-way circle onto itself;
            e = o.get("escape", start_cell(l) + 1)   # the game shows it only after the line is changed
            if l["ma"][e] != FLOOR or room_of(l, e) < 0 or e == start_cell(l):
                raise SystemExit("level 100: the escape circle needs a floor square in a room, not the start")
            l["circle"] = (e, 0, e, 0)
        for k in o.get("names", {}):
            if not 1 <= k <= l["nr"]:
                raise SystemExit("level %d: no room %d to name" % (lv, k))
        l["names"] = o.get("names", {})
        if "char" in o and not l.get("shop"):
            raise SystemExit("level %d: CHAR has no shop on this level" % lv)
        l["char"] = o.get("char", (b"", b""))
        out.append(l)
    return out


def pack(l):
    out = bytearray([l["nr"]])
    for r in l["rooms"]:
        out += bytes(r)
    out += bytes(l["rt"])
    h = l["hole"] if l["hole"] >= 0 else 0xFFFF
    out += bytes([h & 255, h >> 8])
    sh = l.get("shop")
    out += bytes(sh) if sh else b"\0"
    if sh:
        a, b = l.get("char", (b"", b""))
        out += bytes([len(a)]) + a + bytes([len(b)]) + b
    out.append(len(l["notes"]))
    for ix, nt in l["notes"]:
        a, b, lore = nt[0], nt[1], len(nt) > 2 and nt[2]
        out += bytes([ix & 255, ix >> 8, len(a) | 128 * lore]) + a + bytes([len(b)]) + b
    out.append(len(l["monsters"]))
    for ix, t, g in l["monsters"]:
        out += bytes([ix & 255, ix >> 8, t, g])
    c = l.get("circle")
    out.append(0 if not c else 1 + (c[1] == 0))
    if c:
        for v in c:
            out += bytes([v & 255, v >> 8])
    out.append(len(l.get("doors", [])))
    for ix, k in l.get("doors", []):
        out += bytes([ix & 255, ix >> 8, k])
    for k in range(1, l["nr"] + 1):
        nm = l["names"].get(k, b"")
        out += bytes([len(nm)]) + nm
    cells = l["ma"][ROW0 * W:(ROW1 + 1) * W]
    i = 0
    while i < len(cells):
        t, n = cells[i], 1
        while i + n < len(cells) and cells[i + n] == t and n < 16:
            n += 1
        out.append(t * 16 + n - 1)
        i += n
    return bytes(out)


def unpack(b):
    """Inverse of pack (used to check the format)."""
    nr = b[0]
    p = 1
    rooms = [tuple(b[p + 4 * i:p + 4 * i + 4]) for i in range(nr)]
    p += 4 * nr
    rt = list(b[p:p + nr]); p += nr
    h = b[p] | b[p + 1] << 8; p += 2
    shop, char = None, (b"", b"")
    if b[p]:
        shop = tuple(b[p:p + 3]); p += 3
        a = bytes(b[p + 1:p + 1 + b[p]]); p += 1 + b[p]
        c = bytes(b[p + 1:p + 1 + b[p]]); p += 1 + b[p]
        char = (a, c)
    else:
        p += 1
    notes = []
    k = b[p]; p += 1
    for _ in range(k):
        ix = b[p] | b[p + 1] << 8; p += 2
        lore, ln = b[p] >= 128, b[p] & 127
        a = b[p + 1:p + 1 + ln]; p += 1 + ln
        c = b[p + 1:p + 1 + b[p]]; p += 1 + b[p]
        notes.append((ix, (bytes(a), bytes(c), lore)))
    m = b[p]; p += 1
    mons = [(b[p + 4 * j] | b[p + 4 * j + 1] << 8, b[p + 4 * j + 2], b[p + 4 * j + 3]) for j in range(m)]
    p += 4 * m
    circle = None
    if b[p]:
        circle = tuple(b[p + 1 + 2 * j] | b[p + 2 + 2 * j] << 8 for j in range(4))
        p += 8
    p += 1
    doors = [(b[p + 1 + 3 * j] | b[p + 2 + 3 * j] << 8, b[p + 3 + 3 * j]) for j in range(b[p])]
    p += 1 + 3 * b[p]
    names = {}
    for k in range(1, nr + 1):
        if b[p]:
            names[k] = bytes(b[p + 1:p + 1 + b[p]])
        p += 1 + b[p]
    cells = []
    while len(cells) < 880:
        cells += [b[p] >> 4] * ((b[p] & 15) + 1)
        p += 1
    return dict(nr=nr, rooms=rooms, rt=rt, hole=-1 if h == 0xFFFF else h, shop=shop, char=char,
                notes=notes, monsters=mons, names=names, ma=[0] * 120 + cells, circle=circle, doors=doors)


DEFAULT_ENDING = ["YOU HAVE REACHED THE BOTTOM", "OF THE PIT.", "", "(THE ENDING TEXT GOES HERE.)"]


def ending_record(opts):
    lines = opts.get("ending") or [screen_codes(t) for t in DEFAULT_ENDING]
    if len(lines) > 10:
        raise SystemExit("levels.txt: the ending is up to 10 lines")
    out = bytearray([len(lines)])
    for t in lines:
        out += bytes([len(t)]) + t
    return bytes(out)


def levels_prg(levels, opts):
    """levels.prg bytes and each record's first block number and block count
    (100 levels, then the ending as record 101)."""
    data = bytearray(b"PIT LEVELS") + bytes([len(levels)])
    data += bytes(252 - len(data))          # block 0: load address + 252 bytes
    where = []
    for b in [pack(l) for l in levels] + [ending_record(opts)]:
        n = -(-len(b) // 254)
        if n > 4:   # read into the fog map at $C400; 4 blocks end at $C7F7, before the font
            raise SystemExit("a level packs to %d bytes; the game reads up to 4 blocks (1016)" % len(b))
        where.append(((len(data) + 2) // 254, n))
        data += b + bytes(n * 254 - len(b))
    return bytes([0x00, 0xB0]) + bytes(data), where


SPT = [21] * 17 + [19] * 7 + [18] * 6 + [17] * 5


def d64_chain(d, name):
    """Track/sector list of a file on a d64."""
    off = lambda t, s: (sum(SPT[:t - 1]) + s) * 256
    t, s = 18, 1
    want = name.upper().encode().ljust(16, b"\xa0")
    while t:
        p = off(t, s)
        for i in range(8):
            e = d[p + i * 32 + 2:p + i * 32 + 32]
            if e[0] & 7 == 2 and bytes(e[3:19]).upper() == want:
                ft, fs, chain = e[1], e[2], []
                while ft:
                    chain.append((ft, fs))
                    q = off(ft, fs)
                    ft, fs = d[q], d[q + 1]
                return chain
        t, s = d[p], d[p + 1]
    raise SystemExit("no file %s on the disk" % name)


# ---- preview ----
PAL = [(0, 0, 0), (255, 255, 255), (136, 57, 50), (103, 182, 189), (139, 63, 150),
       (85, 160, 73), (64, 49, 141), (191, 206, 114), (139, 84, 41), (87, 66, 0),
       (184, 105, 98), (80, 80, 80), (120, 120, 120), (148, 224, 137), (120, 105, 196),
       (159, 159, 159)]
# after Keen Eyes (50 XP): screen code and colour for each cell type
LOOK = {BLANK: (32, 0), FLOOR: (159, 11), WALL: (102, 12), POTION: (158, 5), CHEST: (132, 8),
        RUNE: (166, 13), NOTE: (167, 14), STAIRS: (190, 7), CWALL: (102, 11),
        LIGHT: (160, 14), HALO: (102, 14)}
# CHAR's shop room (petsciipitendless 7410): chests, draughts (two shown), counter, CHAR
SHOP = "$$BB321BBBMBBBCCCCCCC..............$BBV...$BBV...1BMV...2BBV...3BBV..."
SHOPLOOK = {"$": (132, 8), "1": (158, 5), "2": (158, 5), "C": (85, 9), "V": (213, 9), "M": (89, 4)}
MLOOK = {1: (83, 5), 2: (88, 7), 3: (90, 8), 4: (84, 5), 5: (86, 10), 6: (91, 2), 7: (65, 4)}


def cells(l):
    """What each screen cell shows: a list of 1000 (screen code, colour), as
    the game draws the level (also used by the web level editor)."""
    out = [(32, 0)] * 1000

    def put(ix, code, col):
        out[ix] = (code, col)

    for ix in range(120, 1000):
        put(ix, *LOOK[l["ma"][ix]])
    if l["hole"] >= 0:
        put(l["hole"], 87, 15)                 # shown here so it can be reviewed
    for ix, t, g in l["monsters"]:
        put(ix, *MLOOK[t])
    if l.get("shop"):                          # CHAR's shop, furnished as the game does (7410-7430)
        qb, xs, ys = l["shop"]
        t = SHOP[35:] if qb > 2 else SHOP[:35]
        for r in range(5):
            for x in range(7):
                ch = t[r * 7 + x]
                yy = ys + 1 + (4 - r if qb == 2 else r)
                xx = xs + 1 + (6 - x if qb == 4 else x)
                put(yy * W + xx, *SHOPLOOK.get(ch, (159, 11)))
    c = l.get("circle")
    if c:                                      # circles white, a one-way landing light blue
        put(c[0], 81, 1)
        put(c[1], 81, 1) if c[1] else put(c[2], 81, 14)
    for ix, k in l.get("doors", []):           # hidden doors as Keen Eyes shows them
        put(ix, 102, 15)
    rx, ry, rw, rh = l["rooms"][0]
    put((ry + rh // 2) * W + rx + rw // 2, 128, 3)
    return out


def render(l, charset, scale=2):
    from PIL import Image
    img = Image.new("RGB", (320, 200))
    px = img.load()
    for ix, (code, col) in enumerate(cells(l)):
        if code == 32:
            continue
        y0, x0 = divmod(ix, W)
        for r in range(8):
            bits = charset[code * 8 + r]
            for c in range(8):
                if bits & (128 >> c):
                    px[x0 * 8 + c, y0 * 8 + r] = PAL[col]
    return img.resize((320 * scale, 200 * scale), Image.NEAREST)


def charset(here):
    cs = bytearray(open(os.path.join(here, "petscii-pit-note.pf"), "rb").read())
    pf = os.path.join(here, "..", "src", "petscii-pit.pf")   # CHAR and his counter
    if os.path.exists(pf):
        new = open(pf, "rb").read()
        for c in (85, 89, 213, 217):
            cs[c * 8:c * 8 + 8] = new[c * 8:c * 8 + 8]
    return bytes(cs)


def check(l):
    u = unpack(pack(l))
    assert u["ma"][120:] == l["ma"][120:] and u["hole"] == l["hole"]
    assert u["notes"] == [(ix, (bytes(nt[0]), bytes(nt[1]), len(nt) > 2 and nt[2])) for ix, nt in l["notes"]]
    if l.get("shop"):
        assert u["char"] == tuple(bytes(x) for x in l.get("char", (b"", b"")))
    assert u["monsters"] == l["monsters"]
    assert u["names"] == l["names"]
    assert u["shop"] == l.get("shop")
    assert u["circle"] == l.get("circle") and u["doors"] == l.get("doors", [])
    assert way_out(l), "level %d: a part of the level has no way to the stairs" % l["lv"]
    if l.get("shop"):                                  # the shop door is reachable from the start
        qb, xs, ys = l["shop"]
        d = (ys + 3 + 3 * (qb == 1) - 3 * (qb == 2)) * W + xs + 4 + 4 * (qb == 3) - 4 * (qb == 4)
        ma = list(l["ma"])
        ma[d] = STAIRS
        for c in range(1000):
            if l["ma"][c] == STAIRS:
                ma[c] = FLOOR
        assert reachable(dict(l, ma=ma)), "shop not reachable on level %d" % l["lv"]


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ("sample", "build", "index"):
        print(__doc__)
        return
    here = os.path.dirname(os.path.abspath(__file__))
    src = os.path.join(here, "..", "src", "levels.txt")   # repo layout
    opts = read_options(src if os.path.exists(src) else os.path.join(here, "levels.txt"))
    if sys.argv[1] == "index":
        d = open(sys.argv[2], "rb").read()
        chain = d64_chain(d, "levels")
        _, where = levels_prg(all_levels(opts), opts)
        idx = bytearray([0x00, 0xbc])
        for first, n in where:
            t, s_ = chain[first]
            idx += bytes([t, s_, n])
        open("levelidx.prg", "wb").write(idx)
        print("levelidx.prg: %d levels, levels file is %d blocks" % (len(where), len(chain)))
        return
    out = sys.argv[2]
    os.makedirs(out, exist_ok=True)
    cs = charset(here)
    if sys.argv[1] == "sample":
        lvs = [int(a) for a in sys.argv[3:]] or [0, 1, 10, 25, 50, 100]
        levels = all_levels(opts)
        for lv in lvs:
            l = levels[lv]
            check(l)
            render(l, cs).save(os.path.join(out, "level-%03d.png" % lv))
            print("level %3d: %d rooms, %s, packed %d bytes" % (lv, l["nr"], l["made"], len(pack(l))))
        return
    levels = all_levels(opts)
    prg, where = levels_prg(levels, opts)
    open(os.path.join(out, "levels.prg"), "wb").write(prg)
    with open(os.path.join(out, "stats.csv"), "w") as f:
        f.write("level,rooms,hole,rune,notes,bytes,blocks,seed,made,shop,circle\n")
        for l, (first, n) in zip(levels, where):
            check(l)
            render(l, cs, 1).save(os.path.join(out, "level-%03d.png" % l["lv"]))
            f.write("%d,%d,%d,%d,%d,%d,%d,%d,%s,%d,%s\n" % (l["lv"], l["nr"], l["hole"] >= 0, RUNE in l["ma"],
                                                       len(l["notes"]), len(pack(l)), n, l["seed"], l["made"],
                                                       bool(l.get("shop")), l.get("cut", "")))
    print("levels.prg: %d bytes, %d blocks; levels of 1 block: %d, 2 blocks: %d" % (
        len(prg), -(-(len(prg) - 2) // 254), sum(1 for _, n in where[:101] if n == 1),
        sum(1 for _, n in where[:101] if n == 2)))


if __name__ == "__main__":
    main()
