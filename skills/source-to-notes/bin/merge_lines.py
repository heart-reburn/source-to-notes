#!/usr/bin/env python3
"""Repair hard line breaks inside paragraphs. Dry run unless --apply.

merge_lines.py NOTE... [--apply] [--skip N] [--force]
merge_lines.py DIR --all [--apply] ...   every .md under DIR; only when the owner asks for a whole area
merge_lines.py --verify BEFORE AFTER    equal once all whitespace is removed, else exit 1

Only the named notes are read and changed. A folder without --all exits 2.
Only newlines are removed. Headings, list items, numbered lines, quotes and table rows are
never joined. Files are changed only when they look hard-wrapped (unless --force), and an
applied change is refused when the stripped text would differ.
"""
import argparse, re, statistics, sys
from pathlib import Path

P = "。！？；：、，…”’）)》】」』.!?;:,\"'—-"
CLOSERS = "”’）)》】」』\"'"
META = re.compile(r"^\s*\d{4}[-./]\d{1,2}[-./]\d{1,2}\b.*阅读|^\s*阅读\s*\d+")


def ends_open(s):
    """True when the line stops mid-sentence. A closing quote or bracket counts as an ending
    only when the mark before it ends a sentence."""
    s = s.rstrip()
    core = s.rstrip(CLOSERS)
    if core != s:
        return not core or core[-1] not in P
    return s[-1] not in P
STRUCT_NEXT = re.compile(r"^(#|[-*+] |>|\||\d+[.、)）] ?|[（(]?[一二三四五六七八九十]+[）)、]|---)")
STRUCT_CUR = re.compile(r"^\s*(#|[-*+] |>|\||\d+[.、)）]|[a-zA-Z][.、)）]|[（(]?[一二三四五六七八九十]+[）)、]|---)")


def merge(text, skip=2):
    L = text.split("\n")
    out, i = [], 0
    lens = sorted(len(l) for l in L[skip:] if l.strip())
    W = lens[int(len(lens) * 0.9)] if lens else 0
    while i < len(L):
        cur = L[i]
        if i < skip or not cur.strip():
            out.append(cur); i += 1; continue
        while (i + 1 < len(L) and L[i + 1].strip() and len(cur) >= max(15, 0.75 * W)
               and ends_open(cur) and not STRUCT_NEXT.match(L[i + 1])
               and not STRUCT_CUR.match(cur) and not META.match(cur)):
            nxt = L[i + 1].strip()
            a = cur.rstrip()[-1]
            sep = " " if (a.isascii() and a.isalnum() and nxt[0].isascii() and nxt[0].isalnum()) else ""
            cur = cur.rstrip() + sep + nxt
            i += 1
        out.append(cur); i += 1
    return "\n".join(out)


def eligible(text, skip=2):
    ls = [l for l in text.split("\n")[skip:] if l.strip()]
    if len(ls) < 8:
        return False
    med = statistics.median(len(l) for l in ls)
    un = sum(1 for l in ls if ends_open(l)) / len(ls)
    return 18 <= med <= 45 and un >= 0.25


def squash(s):
    return re.sub(r"\s+", "", s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--skip", type=int, default=2)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--verify", nargs=2, metavar=("BEFORE", "AFTER"))
    a = ap.parse_args()
    if a.verify:
        b, c = (Path(x).read_text(encoding="utf-8") for x in a.verify)
        if squash(b) == squash(c):
            print("identical apart from whitespace"); return 0
        print("TEXT DIFFERS"); return 1
    if not a.paths:
        ap.error("NOTE... or DIR --all required")
    files = []
    for x in map(Path, a.paths):
        if x.is_dir() and not a.all:
            print(f"{x} is a folder: name the notes, or pass --all for every note under it", file=sys.stderr)
            return 2
        files += sorted(x.rglob("*.md")) if x.is_dir() else [x]
    changed = refused = 0
    for f in files:
        t = f.read_text(encoding="utf-8")
        if not (a.force or eligible(t, a.skip)):
            continue
        m = merge(t, a.skip)
        if m == t:
            continue
        if squash(m) != squash(t):
            print(f"REFUSED (text would change)\t{f}"); refused += 1; continue
        changed += 1
        print(f"{'merged' if a.apply else 'would merge'}\t{f}\t{len(t.splitlines())} -> {len(m.splitlines())} lines")
        if a.apply:
            f.write_text(m, encoding="utf-8")
    print(f"{changed} file(s) {'changed' if a.apply else 'would change'}; {refused} refused")
    return 1 if refused else 0


if __name__ == "__main__":
    sys.exit(main())
