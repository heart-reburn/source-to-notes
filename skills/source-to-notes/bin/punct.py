#!/usr/bin/env python3
"""Punctuation helpers. The model adds marks; this script proves it changed no words.

split  RAW OUTDIR [--size N]      write OUTDIR/chunk-001.txt ... for the cheap model
join   DIR OUT [--paragraphs]       (--paragraphs: blank line between chunks) use chunk-NNN.out.txt where it verifies, else the raw chunk
verify RAW OUT                    equal after removing punctuation, whitespace and letter case, else exit 1
density FILE... [--skip N] [--floor F]
                                  sentence marks per Chinese character (per word when the body has no Chinese), whole body and last half;
                                  a .md file's leading frontmatter block is removed before the skip
"""
import argparse, re, sys, unicodedata
from pathlib import Path


def strip(s):
    return "".join(c for c in s.lower() if not c.isspace() and not unicodedata.category(c).startswith("P"))


def first_diff(a, b):
    n = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return n, a[max(0, n - 10):n + 10], b[max(0, n - 10):n + 10]


def same(raw, out):
    return strip(raw) == strip(out)


def cmd_split(a):
    text = Path(a.raw).read_text(encoding="utf-8")
    lines = [l for l in text.split("\n") if l.strip()]
    chunks, cur = [], ""
    for l in lines:
        while len(l) > a.size:
            if cur:
                chunks.append(cur); cur = ""
            chunks.append(l[:a.size]); l = l[a.size:]
        cur = (cur + "\n" + l) if cur else l
        if len(cur) >= a.size:
            chunks.append(cur); cur = ""
    if cur:
        chunks.append(cur)
    out = Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)
    for i, c in enumerate(chunks, 1):
        (out / f"chunk-{i:03d}.txt").write_text(c + "\n", encoding="utf-8")
    print(f"{len(chunks)} chunks in {out}")
    return 0


def cmd_join(a):
    d = Path(a.dir)
    parts, raw_left = [], []
    for raw in sorted(d.glob("chunk-[0-9][0-9][0-9].txt")):
        outp = raw.with_name(raw.stem + ".out.txt")
        r = raw.read_text(encoding="utf-8")
        if outp.exists() and same(r, outp.read_text(encoding="utf-8")):
            parts.append(outp.read_text(encoding="utf-8").strip())
        else:
            parts.append(r.strip())
            raw_left.append(raw.name)
    Path(a.out).write_text(("\n\n" if a.paragraphs else "\n").join(parts) + "\n", encoding="utf-8")
    print(f"{len(parts)} chunks joined; left raw: {', '.join(raw_left) if raw_left else 'none'}")
    return 0


def cmd_verify(a):
    r = strip(Path(a.raw).read_text(encoding="utf-8"))
    o = strip(Path(a.out).read_text(encoding="utf-8"))
    if r == o:
        print("identical")
        return 0
    n, x, y = first_diff(r, o)
    print(f"not identical; first difference at {n}: raw '{x}' out '{y}'; lengths {len(r)} {len(o)}")
    return 1


MARKS = "。！？；…，、：!?;,"


def cjk(s):
    return sum(1 for c in s if "一" <= c <= "鿿")


def units(s):
    n = cjk(s)
    return n if n else len(re.findall(r"[A-Za-z0-9']+", s))


def drop_fm(ls):
    """Lines after a leading frontmatter block (same rule as check.py split_fm)."""
    if ls and ls[0].strip() == "---":
        for i in range(1, len(ls)):
            if ls[i].strip() == "---":
                return ls[i + 1:]
    return ls


def cmd_density(a):
    bad = 0
    for f in a.files:
        md = f.endswith(".md")
        skip = a.skip if a.skip is not None else (2 if md else 0)
        ls = Path(f).read_text(encoding="utf-8").split("\n")
        body = "\n".join((drop_fm(ls) if md else ls)[skip:])
        n = units(body)
        if n == 0:
            print(f"{f}\tNO BODY (nothing to check)"); bad += 1; continue
        half = body[len(body) // 2:]
        d_all = sum(body.count(m) for m in MARKS) / n
        d_half = sum(half.count(m) for m in MARKS) / max(1, units(half))
        ok = d_all >= a.floor and d_half >= a.floor
        print(f"{f}\t{'ok' if ok else 'LOW'}\twhole {d_all:.3f} last half {d_half:.3f} floor {a.floor}")
        bad += not ok
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("split"); s.add_argument("raw"); s.add_argument("outdir"); s.add_argument("--size", type=int, default=600)
    j = sub.add_parser("join"); j.add_argument("dir"); j.add_argument("out"); j.add_argument("--paragraphs", action="store_true")
    v = sub.add_parser("verify"); v.add_argument("raw"); v.add_argument("out")
    d = sub.add_parser("density"); d.add_argument("files", nargs="+"); d.add_argument("--skip", type=int, default=None); d.add_argument("--floor", type=float, default=0.03)
    a = ap.parse_args()
    sys.exit({"split": cmd_split, "join": cmd_join, "verify": cmd_verify, "density": cmd_density}[a.cmd](a))


if __name__ == "__main__":
    main()
