#!/usr/bin/env python3
"""Get media and take stock of a download folder.

fetch.py audio URL OUTDIR [--cookies FILE]   one link, audio only (the owner supplies each link)
fetch.py inventory DIR --out INVENTORY.json               classify every media file
fetch.py verify INVENTORY.json OUTDIR [--allow-unfinished]
                                          transcribed + skipped copies + unfinished = media files;
                                          exit 1 while any download is unfinished unless --allow-unfinished

Single links only; no series download. A cookie file is used only when the owner provides one.
"""
import argparse, hashlib, json, re, shutil, subprocess, sys
from pathlib import Path

MEDIA_EXT = {".mp4", ".m4a", ".mp3", ".wav", ".mkv", ".mov", ".flac", ".aac", ".webm", ".ogg"}
UNFINISHED_SUFFIX = {".downloading", ".part", ".crdownload", ".aria2", ".tmp"}


def cmd_audio(a):
    if not shutil.which("yt-dlp"):
        print("missing tools, install after asking the owner:\n  yt-dlp: brew install yt-dlp", file=sys.stderr)
        return 2
    cmd = ["yt-dlp", "-x", "--audio-format", "m4a", "--no-playlist",
           "-o", str(Path(a.outdir) / "%(title)s.%(ext)s")]
    if a.cookies:
        cmd += ["--cookies", a.cookies]
    Path(a.outdir).mkdir(parents=True, exist_ok=True)
    return subprocess.call(cmd + [a.url])


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def cmd_inventory(a):
    root = Path(a.dir)
    files = [p for p in sorted(root.rglob("*")) if p.is_file()]
    names = {p.name for p in files}
    media, unfinished = [], []
    for p in files:
        suf = p.suffix.lower()
        if suf in UNFINISHED_SUFFIX and Path(p.stem).suffix.lower() in MEDIA_EXT:
            unfinished.append({"file": str(p), "reason": f"{suf} file"}); media.append(p); continue
        if suf in MEDIA_EXT:
            side = [n for n in names if n.startswith(p.name + ".") and Path(n).suffix.lower() in UNFINISHED_SUFFIX]
            if side:
                unfinished.append({"file": str(p), "reason": f"sidecar {side[0]}"})
            media.append(p)
    done = {u["file"] for u in unfinished}
    copies, todo, seen = [], [], {}
    by_size = {}
    for p in media:
        if str(p) not in done:
            by_size.setdefault(p.stat().st_size, []).append(p)
    hashes = {}
    for size, ps in by_size.items():
        if len(ps) > 1:
            for p in ps:
                hashes[p] = sha(p)
    for p in sorted(media):
        if str(p) in done:
            continue
        # a numbered name is a copy only when its content matches; courses reuse titles for other lessons
        m = re.match(r"^(.*?)\s*\((\d+)\)$", p.stem)
        orig = p.parent / (m.group(1) + p.suffix) if m else None
        if orig and orig.exists() and orig.stat().st_size == p.stat().st_size and sha(orig) == sha(p):
            copies.append({"file": str(p), "of": str(orig), "reason": "numbered copy"}); continue
        h = hashes.get(p)
        if h and h in seen:
            copies.append({"file": str(p), "of": str(seen[h]), "reason": "same content"}); continue
        if h:
            seen[h] = p
        todo.append(str(p))
    inv = {"root": str(root), "media_count": len(media), "todo": todo, "copies": copies, "unfinished": unfinished}
    Path(a.out).write_text(json.dumps(inv, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(media)} media files: {len(todo)} to transcribe, {len(copies)} copies skipped, {len(unfinished)} unfinished")
    return 0


def cmd_verify(a):
    inv = json.loads(Path(a.inventory).read_text(encoding="utf-8"))
    out = Path(a.outdir)
    done = [t for t in inv["todo"] if (out / (Path(t).stem + ".srt")).stat().st_size > 0
            and (out / (Path(t).stem + ".txt")).exists()] if all((out / (Path(t).stem + ".srt")).exists() for t in inv["todo"]) else None
    if done is None:
        missing = [t for t in inv["todo"] if not (out / (Path(t).stem + ".srt")).exists()]
        print(f"OPEN: {len(missing)} file(s) have no transcript, e.g. {missing[0]}")
        return 1
    total = len(done) + len(inv["copies"]) + len(inv["unfinished"])
    print(f"transcribed {len(done)} + skipped copies {len(inv['copies'])} + unfinished {len(inv['unfinished'])} = {total}; media files {inv['media_count']}")
    if total != inv["media_count"] or len(done) != len(inv["todo"]):
        print("OPEN: counts do not match"); return 1
    for u in inv["unfinished"]:
        print(f"OPEN: unfinished download {u['file']} ({u['reason']})")
    return 1 if inv["unfinished"] and not a.allow_unfinished else 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("audio"); s.add_argument("url"); s.add_argument("outdir")
    s.add_argument("--cookies")
    i = sub.add_parser("inventory"); i.add_argument("dir"); i.add_argument("--out", required=True)
    v = sub.add_parser("verify"); v.add_argument("inventory"); v.add_argument("outdir")
    v.add_argument("--allow-unfinished", action="store_true")
    a = ap.parse_args()
    sys.exit({"audio": cmd_audio, "inventory": cmd_inventory, "verify": cmd_verify}[a.cmd](a))


if __name__ == "__main__":
    main()
