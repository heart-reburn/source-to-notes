#!/usr/bin/env python3
"""Transcribe media with mlx_whisper. One process, one file at a time, resumable.

asr.py --out DIR [--inventory INV.json | MEDIA...] [--prompt TEXT] [--scratch DIR]
       [--language zh|en] [--model NAME] [--whisper PATH] [--clip START:END]

The scratch folder is --scratch or $NOTES_SCRATCH; with neither, exit 2 (no temporary folder).
Per file: ffmpeg to 16 kHz mono wav in the scratch folder, mlx_whisper, then DIR/<stem>.srt
and DIR/<stem>.txt. A file with both outputs already present is skipped. DIR/manifest.json
lists transcribed and failed files. --clip re-runs one span of one media file and writes
DIR/<stem>.clip-START-END.srt/.txt instead.
"""
import argparse, json, os, re, shutil, subprocess, sys
from pathlib import Path

TIME = re.compile(r"-->")


def srt_to_txt(srt):
    out = []
    for block in re.split(r"\n\s*\n", srt.replace("\r\n", "\n").strip()):
        lines = block.split("\n")
        k = next((i for i, l in enumerate(lines) if TIME.search(l)), None)
        if k is None:
            continue
        t = " ".join(x.strip() for x in lines[k + 1:] if x.strip())
        if t:
            out.append(t)
    return "\n".join(out) + "\n"


def find_whisper(arg):
    if arg:
        return arg
    w = shutil.which("mlx_whisper")
    if w:
        return w
    p = Path.home() / ".local" / "bin" / "mlx_whisper"
    return str(p) if p.exists() else "mlx_whisper"


def run_one(media, stem, out, scratch, a, clip=None):
    wav = Path(scratch) / (stem + ".wav")
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    if clip:
        cmd += ["-ss", str(clip[0]), "-t", str(clip[1] - clip[0])]
    cmd += ["-i", str(media), "-vn", "-ar", "16000", "-ac", "1", str(wav)]
    if subprocess.call(cmd) != 0:
        return "ffmpeg failed"
    wcmd = [find_whisper(a.whisper), str(wav), "--model", a.model, "--language", a.language,
            "--condition-on-previous-text", "False", "--output-format", "srt",
            "--output-dir", str(scratch), "--output-name", stem]
    if a.prompt:
        wcmd += ["--initial-prompt", a.prompt]
    if subprocess.call(wcmd) != 0:
        return "whisper failed"
    srt = Path(scratch) / (stem + ".srt")
    if not srt.exists() or not srt.read_text(encoding="utf-8").strip():
        return "empty transcript"
    text = srt.read_text(encoding="utf-8")
    (out / (stem + ".srt")).write_text(text, encoding="utf-8")
    (out / (stem + ".txt")).write_text(srt_to_txt(text), encoding="utf-8")
    wav.unlink(missing_ok=True)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("media", nargs="*")
    ap.add_argument("--out", required=True)
    ap.add_argument("--inventory")
    ap.add_argument("--prompt")
    ap.add_argument("--scratch", default=os.environ.get("NOTES_SCRATCH"))
    ap.add_argument("--model", default="mlx-community/whisper-large-v3-turbo")
    ap.add_argument("--whisper")
    ap.add_argument("--clip")
    ap.add_argument("--language", default="zh", help="source language code, e.g. zh or en")
    a = ap.parse_args()
    missing = []
    if not shutil.which("ffmpeg"):
        missing.append("ffmpeg: brew install ffmpeg")
    w = find_whisper(a.whisper)
    if not (shutil.which(w) or Path(w).exists()):
        missing.append("mlx_whisper: uv tool install mlx-whisper  (or pipx install mlx-whisper; Apple Silicon only)")
    if missing:
        print("missing tools, install after asking the owner:\n  " + "\n  ".join(missing), file=sys.stderr)
        return 2
    if not a.scratch:
        print("no scratch folder: pass --scratch DIR or set NOTES_SCRATCH", file=sys.stderr)
        return 2
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    scratch = Path(a.scratch)
    scratch.mkdir(parents=True, exist_ok=True)
    files = list(a.media)
    if a.inventory:
        files += json.loads(Path(a.inventory).read_text(encoding="utf-8"))["todo"]
    if a.clip:
        s, e = (float(x) for x in a.clip.split(":"))
        if len(files) != 1:
            print("--clip needs exactly one media file"); return 2
        stem = f"{Path(files[0]).stem}.clip-{int(s)}-{int(e)}"
        err = run_one(files[0], stem, out, scratch, a, (s, e))
        print(err or f"wrote {out / stem}.srt")
        return 1 if err else 0
    stems = [Path(f).stem for f in files]
    dup = {s for s in stems if stems.count(s) > 1}
    if dup:
        print("duplicate file stems, outputs would collide:", ", ".join(sorted(dup))); return 2
    mf = out / "manifest.json"
    man = json.loads(mf.read_text(encoding="utf-8")) if mf.exists() else {"transcribed": [], "failed": {}}
    for f in files:
        stem = Path(f).stem
        if (out / (stem + ".srt")).exists() and (out / (stem + ".txt")).exists():
            print("skip (already done):", stem)
            if f not in man["transcribed"]:
                man["transcribed"].append(f)
            continue
        err = run_one(f, stem, out, scratch, a)
        if err:
            man["failed"][f] = err; print("FAILED:", stem, err)
        else:
            man["failed"].pop(f, None)
            if f not in man["transcribed"]:
                man["transcribed"].append(f)
            print("done:", stem)
        mf.write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    mf.write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    return 1 if man["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
