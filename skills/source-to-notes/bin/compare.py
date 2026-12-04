#!/usr/bin/env python3
"""Compare a note against its source.

compare.py NOTE SOURCE [--mode structure|verbatim|light|ocr] [--min R] [--stock FILE]
                       [--note-skip N] [--source-skip N] [--source-lines FROM:TO] [--no-digits] [--subs FILE]

structure the note body (title, provenance and heading lines and blank lines removed) must equal the
          source exactly once punctuation, whitespace and letter case are ignored. A heading line
          (or the title) whose text stands at that point in the source counts as body, so a book
          split at its own chapter headings passes. The only allowed differences are the character
          swaps in --subs: a JSON object, a list of [from, to] pairs, or a `check.py srt
          --fix-script` plan. Use it on every default (structured verbatim) note.
--source-lines FROM:TO  compare against these source lines only (1-based, inclusive; either end
          may be left out), e.g. one chapter's slice of an extracted book.
A leading YAML frontmatter block in the note is removed before --note-skip.

verbatim  share of the source kept by the note, default minimum 0.98
light     same measure, default minimum 0.90 (target about 0.94)
ocr       symmetric similarity of an OCR text and its text layer, default minimum 0.90;
          prints every differing passage that holds digits or 6+ characters for review
Stock lines are removed from the source first. Digit runs in the note must equal the source's.
Exit 0 on pass, 1 on fail.
"""
import argparse, difflib, json, re, sys, unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent


def strip(s):
    return "".join(c for c in s if not c.isspace() and not unicodedata.category(c).startswith("P"))


def drop_fm(ls):
    """Lines after a leading frontmatter block (same rule as check.py split_fm)."""
    if ls and ls[0].strip() == "---":
        for i in range(1, len(ls)):
            if ls[i].strip() == "---":
                return ls[i + 1:]
    return ls


def note_lines(path):
    return drop_fm(Path(path).read_text(encoding="utf-8").split("\n"))


def source_lines(path, skip, span):
    lines = Path(path).read_text(encoding="utf-8").split("\n")[skip:]
    if span:
        a, _, b = span.partition(":")
        lines = lines[int(a) - 1 if a else 0:int(b) if b else None]
    return lines


def load(lines, stock):
    if stock:
        lines = [l for l in lines if not any(p in l for p in stock)]
    return "\n".join(lines)


def load_subs(path):
    if not path:
        return []
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict) and "replacements" in data:
        data = [r["map"] for r in data["replacements"]]
    maps = data if isinstance(data, list) and data and isinstance(data[0], dict) else [data]
    pairs = []
    for m in maps:
        pairs += list(m.items()) if isinstance(m, dict) else [tuple(x) for x in m]
    return pairs


HEAD = re.compile(r"^#{1,6}\s")


def structure(a, nskip, stock):
    all_lines = note_lines(a.note)
    # the skipped header lines take part only when they are headings (the title)
    lines = [l for l in all_lines[:nskip] if HEAD.match(l)] + all_lines[nskip:]
    src = load(source_lines(a.source, a.source_skip, a.source_lines), stock)
    subs = load_subs(a.subs)
    def norm(s):
        for x, y in subs:
            s = s.replace(x, y)
        return strip(s).casefold()
    ss = norm(src)
    # every source offset the note can reach; a heading is either an added line or source text
    reach = {0}
    for l in lines:
        t = norm(HEAD.sub("", l)) if HEAD.match(l) else norm(l)
        step = {p + len(t) for p in reach if ss.startswith(t, p)}
        reach = (reach | step) if HEAD.match(l) else step
        if not reach:
            break
    if len(ss) in reach:
        print(f"structure: body equals source ({len(ss)} characters) -> pass")
        return 0
    ns = norm("\n".join(l for l in all_lines[nskip:] if not HEAD.match(l)))
    sm = difflib.SequenceMatcher(None, ss, ns, autojunk=False)
    print(f"structure: body differs from source (source {len(ss)} note {len(ns)}) -> FAIL")
    shown = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        shown += 1
        if shown <= 20:
            print(f"differs\t{tag}\tsource '{ss[max(0,i1-6):i1]}[{ss[i1:i2]}]{ss[i2:i2+6]}'\tnote '{ns[j1:j2]}'")
    if shown > 20:
        print(f"... {shown-20} more differing passages")
    return 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("note"); ap.add_argument("source")
    ap.add_argument("--mode", default="verbatim", choices=["structure", "verbatim", "light", "ocr"])
    ap.add_argument("--subs")
    ap.add_argument("--min", type=float)
    ap.add_argument("--stock")
    ap.add_argument("--note-skip", type=int)
    ap.add_argument("--source-skip", type=int, default=0)
    ap.add_argument("--source-lines")
    ap.add_argument("--no-digits", action="store_true")
    a = ap.parse_args()
    stock_path = Path(a.stock) if a.stock else HERE / "stock.txt"
    stock = [l.strip() for l in stock_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    nskip = a.note_skip if a.note_skip is not None else (0 if a.mode == "ocr" else 2)
    if a.mode == "structure":
        sys.exit(structure(a, nskip, stock))
    note = load(note_lines(a.note)[nskip:], None)
    src = load(source_lines(a.source, a.source_skip, a.source_lines), None if a.mode == "ocr" else stock)
    ns, ss = strip(note), strip(src)
    if len(ns) > 200000 or len(ss) > 200000:
        print("too long for passage diff; skipped"); return 1
    sm = difflib.SequenceMatcher(None, ss, ns, autojunk=False)
    blocks = sm.get_matching_blocks()
    matched = sum(b.size for b in blocks)
    if a.mode == "ocr":
        ratio = 2 * matched / max(1, len(ss) + len(ns))
    else:
        ratio = matched / max(1, len(ss))
    floor = a.min if a.min is not None else {"verbatim": 0.98, "light": 0.90, "ocr": 0.90}[a.mode]
    ok = ratio >= floor
    print(f"ratio {ratio:.4f} minimum {floor} source {len(ss)} note {len(ns)} -> {'pass' if ok else 'FAIL'}")
    # differing passages
    shown = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        x, y = ss[i1:i2], ns[j1:j2]
        if a.mode == "ocr" and not (re.search(r"\d", x + y) or max(len(x), len(y)) >= 6):
            continue
        if a.mode != "ocr" and tag == "insert":
            continue
        shown += 1
        if shown <= 40:
            print(f"differs\t{tag}\tsource '{ss[max(0,i1-6):i1]}[{x}]{ss[i2:i2+6]}'\tnote '{y}'")
    if shown > 40:
        print(f"... {shown-40} more differing passages")
    if not a.no_digits and a.mode != "ocr":
        dn = re.findall(r"\d+", note)
        ds = re.findall(r"\d+", src)
        if dn != ds:
            print(f"DIGITS differ: source {ds[:12]} note {dn[:12]}")
            ok = False
    return_code = 0 if ok else 1
    sys.exit(return_code)


if __name__ == "__main__":
    main()
