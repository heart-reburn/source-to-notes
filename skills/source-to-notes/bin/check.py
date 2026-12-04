#!/usr/bin/env python3
"""Checks. Run as: python3 -I check.py srt ... | python3 -I check.py vault ...

srt   [--stock FILE] [--media FILE_OR_DIR] [--floor CPM] [--fix-script OUT.json] FILE...
      Flags per file: loop, stock, thin, gap, script. Prints FILE<TAB>flag<TAB>detail.
      Exit 0 when nothing is flagged, 1 otherwise; exit 2 when --media is given without ffmpeg
      and ffprobe, or --fix-script without swift.
vault --root DIR --new FILE... [--pattern REGEX] [--before-count N]
      [--hold DIR --hold-before N] [--frontmatter auto|forbid|require]
      Checks the title line, the provenance line, the file count and process wording. Line 2
      copies a sibling in the note's own course folder; a course with no other notes needs
      --pattern or a '<x> · <y>' line.
"""
import argparse, json, os, re, shutil, statistics, subprocess, sys, unicodedata
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
MEDIA_EXT = {".mp4", ".m4a", ".mp3", ".wav", ".mkv", ".mov", ".flac", ".aac", ".webm", ".ogg"}
TIME = re.compile(r"(\d+):(\d\d):(\d\d)[,.](\d{1,3})\s*-->\s*(\d+):(\d\d):(\d\d)[,.](\d{1,3})")
# Traditional-only characters common in speech. Used for detection only; the repair
# mapping comes from the ICU Hant-Hans transform.
TRAD = set("們這個說會從來時學國對與為還後體點開發過於當實樣經長東問間關現動機種麼讓應頭見話車書買賣聽氣無裡進歲將總錢邊電誰讀識謝認議許設該詳語調談課請諸證難題願類顯驗號鐘隻隨歡處據舊禮願萬與專業幾條華師義餘願讓還達藝線結網舉覺親觀點戲親歷")
OFF = [(0x3040, 0x30FF), (0x31F0, 0x31FF), (0xAC00, 0xD7AF), (0x1100, 0x11FF),
       (0x0400, 0x04FF), (0x0E00, 0x0E7F), (0x0600, 0x06FF)]


def norm(s):
    return "".join(c for c in s if not c.isspace() and not unicodedata.category(c).startswith("P"))


def secs(h, m, s, ms):
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000


def parse(text):
    """Return list of (start, end, text); start/end None for plain text lines."""
    text = text.replace("\r\n", "\n")
    segs = []
    if TIME.search(text):
        for block in re.split(r"\n\s*\n", text.strip()):
            lines = block.split("\n")
            for i, l in enumerate(lines):
                m = TIME.search(l)
                if m:
                    g = m.groups()
                    segs.append((secs(*g[0:4]), secs(*g[4:8]), " ".join(lines[i + 1:]).strip()))
                    break
    else:
        segs = [(None, None, l.strip()) for l in text.split("\n") if l.strip()]
    return segs


def load_stock(path):
    p = Path(path) if path else HERE / "stock.txt"
    return [l.strip() for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def probe_duration(media):
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "csv=p=0", str(media)], capture_output=True, text=True, timeout=60)
        return float(r.stdout.strip())
    except Exception:
        return None


def has_speech(media, a, b):
    """True when the window holds more than a few seconds of non-silence."""
    win = b - a
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-ss", str(a), "-t", str(win),
                            "-i", str(media), "-af", "silencedetect=noise=-35dB:d=0.5",
                            "-f", "null", "-"], capture_output=True, text=True, timeout=300)
    except Exception:
        return True
    total, open_at = 0.0, None
    for line in r.stderr.splitlines():
        m = re.search(r"silence_start: ([\d.]+)", line)
        if m:
            open_at = float(m.group(1))
        m = re.search(r"silence_duration: ([\d.]+)", line)
        if m:
            total += float(m.group(1))
            open_at = None
    if open_at is not None:
        total += max(0.0, win - open_at)
    return (win - total) > 3.0


def find_media(srt, media_arg):
    if not media_arg:
        return None
    p = Path(media_arg)
    if p.is_file():
        return p
    if p.is_dir():
        for q in sorted(p.iterdir()):
            if q.stem == srt.stem and q.suffix.lower() in MEDIA_EXT:
                return q
    return None


def scan_script(text):
    trad = [c for c in text if c in TRAD]
    off = [c for c in text if any(a <= ord(c) <= b for a, b in OFF)]
    return trad, off


def check_file(path, stock, media_arg, thin_info):
    segs = parse(Path(path).read_text(encoding="utf-8"))
    norms = [norm(s[2]) for s in segs]
    flags = []  # (flag, detail, start, end)
    # loop: same line 4+ times in a row
    i = 0
    while i < len(segs):
        j = i
        while j + 1 < len(segs) and norms[j + 1] == norms[i] and norms[i]:
            j += 1
        if j - i + 1 >= 4:
            flags.append(("loop", f"line repeated {j-i+1} times: {segs[i][2][:30]}", segs[i][0], segs[j][1]))
        i = j + 1
    # loop: repeated n-gram run across the whole text
    joined = "".join(norms)
    offs, pos = [], 0
    for n in norms:
        offs.append(pos)
        pos += len(n)
    for m in re.finditer(r"(.{2,30}?)\1{3,}", joined):
        k = max(x for x in range(len(offs)) if offs[x] <= m.start())
        e = max(x for x in range(len(offs)) if offs[x] < m.end())
        flags.append(("loop", f"phrase '{m.group(1)[:20]}' repeated {len(m.group(0))//len(m.group(1))} times",
                      segs[k][0], segs[e][1]))
    # stock
    for s, e, t in segs:
        for ph in stock:
            if ph in t or ph in norm(t):
                flags.append(("stock", f"'{ph}' in: {t[:30]}", s, e))
                break
    # script
    trad, off = scan_script("\n".join(s[2] for s in segs))
    if len(trad) >= 3:
        flags.append(("script", f"{len(trad)} Traditional characters, e.g. {''.join(sorted(set(trad))[:6])}", None, None))
    if off:
        flags.append(("script", f"{len(off)} off-language characters, e.g. {''.join(sorted(set(off))[:6])}", None, None))
    # time-based checks
    timed = [x for x in segs if x[0] is not None]
    media = find_media(Path(path), media_arg)
    if timed:
        last_end = max(x[1] for x in timed)
        thin_info.append((path, len(joined), last_end))
        gaps = []
        prev = 0.0
        for s, e, t in timed:
            gaps.append((prev, s))
            prev = max(prev, e)
        for a, b in gaps:
            if b - a > 30:
                if media is None or has_speech(media, a, b):
                    flags.append(("gap", f"{a:.0f}s to {b:.0f}s without text" + ("" if media else " (no media to confirm)"), a, b))
        if media is not None:
            dur = probe_duration(media)
            if dur is None:
                flags.append(("gap", f"media length unreadable ({media}); truncated-tail check not run", None, None))
            elif dur - last_end > 30 and has_speech(media, last_end, dur):
                flags.append(("gap", f"text ends at {last_end:.0f}s, media runs to {dur:.0f}s (truncated tail)", last_end, dur))
    return segs, flags, media


def hant_map(chars):
    """ICU Hant-Hans through swift and bin/hant.swift (opencc is not installed)."""
    r = subprocess.run(["swift", str(HERE / "hant.swift")], input="\n".join(chars) + "\n",
                       capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError("swift Hant-Hans failed: " + r.stderr[:300])
    out = r.stdout.split("\n")
    return {c: out[i] for i, c in enumerate(chars) if i < len(out) and out[i] != c}


INSTALL = {"ffmpeg": "brew install ffmpeg", "ffprobe": "brew install ffmpeg (ffprobe ships with it)",
           "swift": "xcode-select --install"}


def cmd_srt(a):
    need = (["ffmpeg", "ffprobe"] if a.media else []) + (["swift"] if a.fix_script else [])
    gone = [t for t in need if not shutil.which(t)]
    if gone:
        print("missing tools, install after asking the owner:\n  " +
              "\n  ".join(f"{t}: {INSTALL[t]}" for t in gone), file=sys.stderr)
        return 2
    stock = load_stock(a.stock)
    thin_info, results = [], []
    for f in a.files:
        segs, flags, media = check_file(f, stock, a.media, thin_info)
        results.append((f, segs, flags, media))
    cpms = {p: n / (d / 60) for p, n, d in thin_info if d > 0}
    med = statistics.median(cpms.values()) if cpms else 0
    for f, segs, flags, media in results:
        c = cpms.get(f)
        if c is not None and (c < a.floor or c < 0.5 * med):
            flags.append(("thin", f"{c:.0f} characters per minute (batch median {med:.0f}, floor {a.floor:.0f})", None, None))
    any_flag = False
    plan = {"replacements": [], "clips": []}
    for f, segs, flags, media in results:
        for fl, detail, s, e in flags:
            any_flag = True
            print(f"{f}\t{fl}\t{detail}")
        if a.fix_script and flags:
            if any(x[0] == "script" and "Traditional" in x[1] for x in flags):
                chars = sorted({c for s_ in segs for c in s_[2] if "一" <= c <= "鿿"})
                m = hant_map(chars)
                if m:
                    plan["replacements"].append({"file": str(f), "map": m})
            for fl, detail, s, e in flags:
                if s is not None and e is not None:
                    plan["clips"].append({"file": str(f), "media": str(media) if media else None,
                                          "start": round(s, 2), "end": round(e, 2), "reason": fl})
            for s_, e_, t in segs:
                if s_ is None:
                    continue
                tr, off = scan_script(t)
                if off:
                    plan["clips"].append({"file": str(f), "media": str(media) if media else None,
                                          "start": round(s_, 2), "end": round(e_, 2), "reason": "script"})
    if a.fix_script:
        Path(a.fix_script).write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    return 1 if any_flag else 0


DEFAULT_PROCESS = [r"\b\d{4}-\d{2}-\d{2}\b", r"\b\d{4}/\d{1,2}/\d{1,2}\b",
                   r"\bchecked\b", r"\bre-?ran\b", r"\bre-?run\b", r"\bverified\b",
                   r"\bas of\b", r"\bsweep\b", r"\bscratch\b",
                   r"已校对", r"已核对", r"已验证", r"已检查", r"重跑", r"重新跑", r"校对完"]


# OCR provenance line: Chinese source or English source.
OCR_LABEL = re.compile(r"^\S.* · (截图文字识别（OCR，可能有识别错误）|screenshot text recognition \(OCR, may contain errors\))$")


def shape(line):
    parts = [p.strip() for p in line.split(" · ")]
    return (len(parts), parts[0] if parts else "")


def split_fm(ls):
    """Return (has_frontmatter, lines after the frontmatter block)."""
    if ls and ls[0].strip() == "---":
        for i in range(1, len(ls)):
            if ls[i].strip() == "---":
                return True, ls[i + 1:]
        return True, ls
    return False, ls


def course_dir(note):
    """The note's course folder: the parent of a <lesson>/<lesson>.md folder, else the note's folder."""
    d = note.resolve().parent
    return d.parent if d.name == note.stem else d


def cmd_vault(a):
    root = Path(a.root)
    problems = []
    new = [Path(x) for x in a.new]
    newset = {p.resolve() for p in new}
    sib_fm = False   # frontmatter follows the whole area
    for p in root.rglob("*.md"):
        if p.resolve() not in newset:
            sib_fm = sib_fm or split_fm(p.read_text(encoding="utf-8").split("\n"))[0]
    shapes = {}      # line-2 patterns follow the note's own course
    for p in new:
        d = course_dir(p)
        if d not in shapes:
            shapes[d] = set()
            for q in d.rglob("*.md"):
                if q.resolve() in newset:
                    continue
                ls = split_fm(q.read_text(encoding="utf-8").split("\n"))[1]
                if len(ls) > 1:
                    shapes[d].add(shape(ls[1]))
    for p in new:
        sib_shapes = shapes[course_dir(p)]
        has_fm, ls = split_fm(p.read_text(encoding="utf-8").split("\n"))
        if not ls or not re.match(r"^# \S", ls[0]):
            problems.append(f"{p}: line 1 is not '# <title>'")
        l2 = ls[1] if len(ls) > 1 else ""
        if a.pattern:
            if not re.search(a.pattern, l2):
                problems.append(f"{p}: line 2 does not match the pattern")
        elif OCR_LABEL.match(l2.strip()):
            pass
        elif sib_shapes and shape(l2) not in sib_shapes:
            problems.append(f"{p}: line 2 '{l2[:40]}' does not copy a sibling pattern")
        elif not sib_shapes and not re.match(r"^\S.* · \S", l2.strip()):
            problems.append(f"{p}: first note of its course: line 2 needs --pattern or '<x> · <y>'")
        if a.frontmatter == "forbid" or (a.frontmatter == "auto" and not sib_fm and has_fm):
            problems.append(f"{p}: frontmatter present")
        elif a.frontmatter == "require" and not has_fm:
            problems.append(f"{p}: frontmatter missing")
        # process wording is checked in the title, provenance and heading lines only: a body may legitimately hold dates and words like "checked"
        head = [l for i, l in enumerate(ls) if i < 2 or re.match(r"^#{1,6}\s", l)]
        for pat in DEFAULT_PROCESS:
            m = re.search(pat, "\n".join(head), re.I)
            if m:
                problems.append(f"{p}: process wording '{m.group(0)}'")
    if a.before_count is not None:
        after = sum(1 for _ in root.rglob("*.md"))
        moved = 0
        if a.hold:
            moved = sum(1 for _ in Path(a.hold).rglob("*") if _.is_file()) - (a.hold_before or 0)
        if after + moved < a.before_count:
            problems.append(f"file count fell: before {a.before_count}, after {after}, moved to holding {moved}")
    for p in problems:
        print(p)
    return 1 if problems else 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("srt")
    s.add_argument("--stock")
    s.add_argument("--media")
    s.add_argument("--floor", type=float, default=60.0)
    s.add_argument("--fix-script", dest="fix_script")
    s.add_argument("files", nargs="+")
    v = sub.add_parser("vault")
    v.add_argument("--root", required=True)
    v.add_argument("--new", nargs="+", required=True)
    v.add_argument("--pattern")
    v.add_argument("--frontmatter", choices=["auto", "forbid", "require"], default="auto",
                   help="auto: allowed only when sibling notes already carry frontmatter")
    v.add_argument("--before-count", type=int)
    v.add_argument("--hold")
    v.add_argument("--hold-before", type=int)
    a = ap.parse_args()
    sys.exit(cmd_srt(a) if a.cmd == "srt" else cmd_vault(a))


if __name__ == "__main__":
    main()
