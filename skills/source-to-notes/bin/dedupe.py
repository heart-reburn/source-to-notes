#!/usr/bin/env python3
"""Group near-identical notes, keep the most complete copy, move the rest to holding.

dedupe.py plan  NOTE... --out PLAN.json [--hold HOLDDIR] [--threshold 0.9] [--reason WORD]
dedupe.py plan  DIR --all --out PLAN.json ...   every .md under DIR; only when the owner asks
dedupe.py apply PLAN.json

Only the named notes are compared and moved. A folder without --all exits 2.
plan only reads. apply re-checks every move (moved copy no longer than the kept copy and
similar enough) and the file count before it moves anything. Nothing is deleted: copies go to
HOLDDIR/<area>-<reason> (HOLDDIR is --hold or $NOTES_HOLD)/<name>(<reason>).md. Equal lengths are marked as ties for review.
"""
import argparse, json, os, re, sys, unicodedata, zlib
from pathlib import Path

HOLDING = os.environ.get("NOTES_HOLD", "")

N = 5


def strip(s):
    return "".join(c for c in s if not c.isspace() and not unicodedata.category(c).startswith("P"))


def grams(s):
    return {s[i:i + N] for i in range(max(0, len(s) - N + 1))}


def contain(a, b):
    """Share of the smaller gram set found in the larger."""
    if not a or not b:
        return 0.0
    small, big = (a, b) if len(a) <= len(b) else (b, a)
    return len(small & big) / len(small)


def scope(files, dirs):
    """The notes a plan covers: the named files that exist plus every .md under --all folders."""
    found = {str(Path(f)) for f in files if Path(f).exists()}
    for d in dirs:
        found |= {str(f) for f in Path(d).rglob("*.md")}
    return sorted(found)


def load(paths):
    docs = {}
    for f in paths:
        s = strip(Path(f).read_text(encoding="utf-8"))
        docs[str(f)] = (s, grams(s))
    return docs


def cmd_plan(a):
    files = [str(Path(x).resolve()) for x in a.paths if not Path(x).is_dir()]
    dirs = [str(Path(x).resolve()) for x in a.paths if Path(x).is_dir()]
    docs = load(scope(files, dirs))
    names = list(docs)
    index = {}
    for n in names:
        for g in docs[n][1]:
            if zlib.crc32(g.encode()) % 8 == 0:
                index.setdefault(g, []).append(n)
    cand = {}
    for ns in index.values():
        if len(ns) > 20:
            continue
        for i in range(len(ns)):
            for j in range(i + 1, len(ns)):
                cand[(ns[i], ns[j])] = cand.get((ns[i], ns[j]), 0) + 1
    parent = {n: n for n in names}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    for (x, y), c in cand.items():
        if c >= 3 and contain(docs[x][1], docs[y][1]) >= a.threshold:
            parent[find(x)] = find(y)
    groups = {}
    for n in names:
        groups.setdefault(find(n), []).append(n)
    # holding subfolder name: the --all folder, else the folder the named notes share
    area = Path(dirs[0]).name if dirs else Path(os.path.commonpath([str(Path(f).parent) for f in files])).name
    moves = []
    for g in groups.values():
        if len(g) < 2:
            continue
        g.sort(key=lambda n: (-len(docs[n][0]), n))
        keep = g[0]
        for n in g[1:]:
            moves.append({"keep": keep, "move": n, "tie": len(docs[n][0]) == len(docs[keep][0]),
                          "keep_len": len(docs[keep][0]), "move_len": len(docs[n][0]),
                          "similarity": round(contain(docs[n][1], docs[keep][1]), 3)})
    plan = {"files": files, "dirs": dirs, "hold": str(Path(a.hold).resolve()), "area": area,
            "reason": a.reason, "threshold": a.threshold, "start_count": len(names), "moves": moves}
    Path(a.out).write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    ties = sum(m["tie"] for m in moves)
    print(f"{len(names)} notes, {len(moves)} planned moves, {ties} ties to review; plan in {a.out}")
    return 0


def cmd_apply(a):
    plan = json.loads(Path(a.plan).read_text(encoding="utf-8"))
    now = scope(plan["files"], plan["dirs"])
    if len(now) != plan["start_count"]:
        print(f"REFUSED: {len(now)} notes in scope, plan was made at {plan['start_count']}"); return 1
    for m in plan["moves"]:
        k, v = Path(m["keep"]), Path(m["move"])
        if not k.exists() or not v.exists():
            print(f"REFUSED: missing {k if not k.exists() else v}"); return 1
        ks, vs = strip(k.read_text(encoding="utf-8")), strip(v.read_text(encoding="utf-8"))
        sim = contain(grams(ks), grams(vs))
        if len(vs) > len(ks):
            print(f"REFUSED: {v} is longer than kept copy {k}"); return 1
        if sim < plan["threshold"]:
            print(f"REFUSED: {v} similarity {sim:.2f} below {plan['threshold']}"); return 1
    dest = Path(plan["hold"]) / f"{plan['area']}-{plan['reason']}"
    dest.mkdir(parents=True, exist_ok=True)
    moved = 0
    for m in plan["moves"]:
        v = Path(m["move"])
        t = dest / f"{v.stem}({plan['reason']}){v.suffix}"
        i = 2
        while t.exists():
            t = dest / f"{v.stem}({plan['reason']}) {i}{v.suffix}"; i += 1
        v.rename(t)
        moved += 1
    after = len(scope(plan["files"], plan["dirs"]))
    if after + moved != plan["start_count"]:
        print(f"COUNT MISMATCH: {after} + {moved} != {plan['start_count']}"); return 1
    print(f"moved {moved}; {after} notes remain; total {after + moved} = start {plan['start_count']}")
    return 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan"); p.add_argument("paths", nargs="+"); p.add_argument("--all", action="store_true")
    p.add_argument("--hold", default=HOLDING)
    p.add_argument("--out", required=True); p.add_argument("--threshold", type=float, default=0.9)
    p.add_argument("--reason", default="重复")
    q = sub.add_parser("apply"); q.add_argument("plan")
    a = ap.parse_args()
    if a.cmd == "plan" and not a.hold:
        print("no holding folder: pass --hold DIR or set NOTES_HOLD", file=sys.stderr)
        sys.exit(2)
    if a.cmd == "plan" and not a.all and any(Path(x).is_dir() for x in a.paths):
        print("a folder was given: name the notes, or pass --all for every note under it", file=sys.stderr)
        sys.exit(2)
    sys.exit(cmd_plan(a) if a.cmd == "plan" else cmd_apply(a))


if __name__ == "__main__":
    main()
