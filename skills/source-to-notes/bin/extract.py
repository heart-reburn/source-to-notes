#!/usr/bin/env python3
"""Text out of documents.

extract.py FILE OUT.txt [--lang zh|en]   .pdf (pdftotext), .docx/.doc/.rtf (textutil), .epub (zipfile),
                                         .html/.htm (saved web page), .txt (copied as is)
extract.py --garbled TEXTFILE [--lang zh|en]

--lang is the source language (default zh); an English source needs --lang en.
For a PDF each page is judged. Exit 4 and a 'garbled-pages' line when any page has no usable
text layer; those pages need OCR (see references/documents.md). Exit 2 when a tool is missing.
Exit 0 otherwise.
"""
import argparse, re, shutil, subprocess, sys, zipfile, posixpath
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

COMMON = set("的一是不了人我在有他这中大来上国个到说们为子和你地出道也时年得就那要下以生会自着去之过家学对可她里后小么心多天而能好都然没日于起还发成事只作当想看文手所老什用方又如前种同很从被其面样但知现已本与行经意明因些点两话把动看者进己长部想法问真正让比她等所题社开实力无别外间感样见还样种理最情候定相高重各")


def judge(text, lang="zh"):
    """Return (garbled, reason)."""
    t = re.sub(r"\s+", "", text)
    if len(t) < 20:
        return True, "no text layer"
    pua = sum(1 for c in t if "" <= c <= "" or "\U000f0000" <= c <= "\U0010ffff")
    if pua / len(t) > 0.02:
        return True, f"private-use characters {pua}/{len(t)}"
    bad = t.count("�")
    if bad / len(t) > 0.01:
        return True, f"replacement characters {bad}/{len(t)}"
    if lang == "zh":
        cjk = [c for c in t if "一" <= c <= "鿿"]
        if len(cjk) >= 20:
            share = sum(1 for c in cjk if c in COMMON) / len(cjk)
            if share < 0.25:
                return True, f"only {share:.0%} common Chinese characters"
        elif len(cjk) / len(t) < 0.2:
            return True, "almost no Chinese characters"
    else:
        letters = sum(1 for c in t if c.isalpha())
        if letters / len(t) < 0.4:
            return True, "few letters"
    return False, "ok"


INSTALL = {"pdftotext": "brew install poppler", "pdftoppm": "brew install poppler",
           "textutil": "macOS only (ships with the system)", "swiftc": "xcode-select --install"}


def missing(*tools):
    """Print the install lines for missing tools; True when any is missing."""
    gone = [t for t in tools if not shutil.which(t)]
    if gone:
        print("missing tools, install after asking the owner:\n  " +
              "\n  ".join(f"{t}: {INSTALL[t]}" for t in gone), file=sys.stderr)
    return bool(gone)


class Strip(HTMLParser):
    BLOCK = {"p", "div", "br", "h1", "h2", "h3", "h4", "h5", "h6", "li", "tr", "blockquote", "section"}

    def __init__(self):
        super().__init__(); self.out = []; self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "template", "svg"):
            self.skip += 1
        if tag in self.BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "template", "svg"):
            self.skip -= 1
        if tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, d):
        if not self.skip:
            self.out.append(d)


def epub_text(path):
    z = zipfile.ZipFile(path)
    cont = ET.fromstring(z.read("META-INF/container.xml"))
    opf_path = next(e.get("full-path") for e in cont.iter() if e.tag.endswith("rootfile"))
    opf = ET.fromstring(z.read(opf_path))
    base = posixpath.dirname(opf_path)
    manifest = {e.get("id"): e.get("href") for e in opf.iter() if e.tag.endswith("}item") or e.tag == "item"}
    spine = [e.get("idref") for e in opf.iter() if e.tag.endswith("itemref")]
    parts = []
    for idref in spine:
        href = manifest.get(idref)
        if not href:
            continue
        name = posixpath.normpath(posixpath.join(base, href.split("#")[0]))
        try:
            raw = z.read(name).decode("utf-8", "replace")
        except KeyError:
            continue
        p = Strip(); p.feed(raw)
        parts.append(re.sub(r"\n\s*\n+", "\n", "".join(p.out)).strip())
    return "\n\n".join(x for x in parts if x) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--garbled")
    ap.add_argument("--lang", default="zh")
    ap.add_argument("file", nargs="?"); ap.add_argument("out", nargs="?")
    a = ap.parse_args()
    if a.garbled:
        g, why = judge(Path(a.garbled).read_text(encoding="utf-8"), a.lang)
        print(f"{'garbled' if g else 'ok'}: {why}")
        return 4 if g else 0
    if not a.file or not a.out:
        ap.error("FILE and OUT required")
    ext = Path(a.file).suffix.lower()
    if ext == ".pdf":
        if missing("pdftotext"):
            return 2
        r = subprocess.run(["pdftotext", "-enc", "UTF-8", a.file, "-"], capture_output=True, timeout=600)
        if r.returncode != 0:
            print("pdftotext failed:", r.stderr.decode()[:200]); return 2
        pages = r.stdout.decode("utf-8", "replace").split("\f")
        if pages and not pages[-1].strip():
            pages.pop()
        bad = [i + 1 for i, p in enumerate(pages) if judge(p, a.lang)[0]]
        Path(a.out).write_text("\n\n".join(p.strip() for p in pages) + "\n", encoding="utf-8")
        print(f"{len(pages)} pages; garbled-pages: {','.join(map(str, bad)) if bad else 'none'}")
        if bad:
            print("ocr-needed")
            missing("pdftoppm", "swiftc")
            return 4
        return 0
    if ext in (".docx", ".doc", ".rtf"):
        if missing("textutil"):
            return 2
        r = subprocess.run(["textutil", "-convert", "txt", "-stdout", a.file], capture_output=True, timeout=300)
        if r.returncode != 0:
            print("textutil failed"); return 2
        text = r.stdout.decode("utf-8", "replace")
    elif ext == ".epub":
        text = epub_text(a.file)
    elif ext in (".html", ".htm"):
        p = Strip(); p.feed(Path(a.file).read_text(encoding="utf-8", errors="replace"))
        text = re.sub(r"\n\s*\n+", "\n", "".join(p.out)).strip() + "\n"
    elif ext == ".txt":
        text = Path(a.file).read_text(encoding="utf-8")
    else:
        print("unsupported type", ext); return 2
    Path(a.out).write_text(text, encoding="utf-8")
    g, why = judge(text, a.lang)
    print(f"{len(text)} characters; {'garbled' if g else 'ok'}: {why}")
    return 4 if g else 0


if __name__ == "__main__":
    sys.exit(main())
