#!/usr/bin/env python3
"""PETSCII Pit: crunch a .bas listing for the .prg build.

Removes every space outside quotes and the text of REMs (a REM-only line keeps
its line number and a bare REM, so jumps to it still work; a ":REM ..." tail
is dropped). The readable .bas stays the source; only the .prg is crunched.

Safety check: the original and the crunched listing are both tokenized with
petcat, and every line must give the same bytes once the original's spaces
(outside quotes) and REM texts are taken out. If a removed space would have
joined a variable name and a keyword into a different token, the build stops.

Lines 64-66 are kept exactly as written: in STORY they are the line the
player LISTs and edits to escape the pit (V29), so they must read cleanly.

With --join (V30), a line nobody jumps to is joined onto the line before it
(with ":") when that line has no IF, isn't DATA and stays under 240
characters: the program means the same, saves 5 bytes a line and BASIC
walks fewer lines when it looks for a GOTO or GOSUB target.

usage: crunch.py <in.bas> <out.prg> [--join]
"""
import subprocess, sys, tempfile, os

KEEP = {"64", "65", "66"}      # STORY's escape lines, listed by the player


def crunch_line(text):
    out, inq, i = [], False, 0
    while i < len(text):
        ch = text[i]
        if ch == '"':
            inq = not inq
        if not inq:
            if text[i:i + 3] == "REM":
                head = "".join(out).rstrip(":")
                return head if head else "REM"
            if text[i:i + 4] == "DATA":
                # DATA items: keep them as written, but drop spaces outside quotes
                pass
            if ch == " ":
                i += 1
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def crunch(src):
    lines = []
    for l in src.splitlines():
        if not l.strip():
            continue
        n, t = l.split(" ", 1)
        c = t if n in KEEP else crunch_line(t)
        if c == "":
            c = "REM"
        lines.append(n + " " + c)
    return "\n".join(lines) + "\n"


def outside(text):
    """text with everything in quotes blanked out"""
    out, inq = [], False
    for ch in text:
        if ch == '"':
            inq = not inq
            out.append(ch)
        else:
            out.append("~" if inq else ch)
    return "".join(out), inq


def join(cr):
    import re
    lines = [l.split(" ", 1) for l in cr.splitlines()]
    targets = set()
    for n, t in lines:
        o, _ = outside(t)
        for m in re.finditer(r"(GOTO|GOSUB|THEN|RUN|LIST)([0-9][0-9,]*)", o):
            targets |= {int(x) for x in m.group(2).split(",") if x}
    out, groups = [], []
    for n, t in lines:
        if out:
            pn, pt = out[-1]
            po, open_q = outside(pt)
            if (int(n) not in targets and n not in KEEP and pn not in KEEP and "IF" not in po
                    and "DATA" not in po and "REM" not in po and not open_q and pt != "REM"
                    and "DATA" not in outside(t)[0] and not t.startswith("REM")
                    and len(pt) + 1 + len(t) <= 240):
                out[-1] = (pn, pt + ":" + t)
                groups[-1].append(int(n))
                continue
        out.append((n, t))
        groups.append([int(n)])
    return "\n".join(n + " " + t for n, t in out) + "\n", groups


def tokenize(text):
    lower = text.translate(str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz"))
    lower = lower.replace("{cbm-+}", "{CBM-+}")
    with tempfile.NamedTemporaryFile("w", suffix=".bas", delete=False) as f:
        f.write(lower)
        name = f.name
    out = name + ".prg"
    subprocess.run(["petcat", "-w2", "-o", out, "--", name], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    b = open(out, "rb").read()
    os.unlink(name)
    os.unlink(out)
    return b


def lines_of(prg):
    a, i, res = 0x801, 2, {}
    while True:
        n = prg[i] | prg[i + 1] << 8
        if n == 0:
            return res
        ln = prg[i + 2] | prg[i + 3] << 8
        res[ln] = prg[i + 4:i + (n - a) - 1]
        i += n - a
        a = n


def stripped(body):
    out, inq = bytearray(), False
    for x in body:
        if x == 0x22:
            inq = not inq
        if not inq and x == 0x8F:          # REM: keep the token, drop its text
            while out and out[-1] in (0x20, 0x3A):
                out.pop()
            if not out:
                out.append(0x8F)
            return bytes(out)
        if not inq and x == 0x20:
            continue
        out.append(x)
    return bytes(out)


def main():
    src = open(sys.argv[1]).read()
    cr = crunch(src)
    a = lines_of(tokenize(src))
    b_prg = tokenize(cr)
    b = lines_of(b_prg)
    assert a.keys() == b.keys(), "line numbers differ"
    bad = [n for n in a if str(n) not in KEEP and stripped(a[n]) != b[n]]
    bad += [n for n in a if str(n) in KEEP and a[n] != b[n]]
    if bad:
        raise SystemExit("crunch changed the meaning of lines: %s" % bad[:10])
    if "--join" in sys.argv[3:]:
        jt, groups = join(cr)
        b_prg = tokenize(jt)
        j = lines_of(b_prg)
        for g in groups:
            assert j[g[0]] == b":".join(b[n] for n in g), "join changed line %d" % g[0]
        b = j
    longest = max(len(v) for v in b.values()) + 5
    if longest > 255:   # LOAD relinks lines with an 8-bit index: longer lines break the program
        raise SystemExit("%s: a line is %d bytes; keep lines to 255" % (sys.argv[1], longest))
    open(sys.argv[2], "wb").write(b_prg)
    print("%s: %d -> %d bytes (longest line %d)" % (os.path.basename(sys.argv[2]),
          len(tokenize(src)), len(b_prg), longest))


if __name__ == "__main__":
    main()
