#!/usr/bin/env python3
"""Builds the PDF and epub test inputs: make_docs.py OUTDIR. Standard library only.
The PDFs use a font without glyphs and a ToUnicode map, so pdftotext sees exactly the text
the map gives it: real characters for a clean page, private-use characters for a garbled one."""
import sys, zipfile
from pathlib import Path

CLEAN = ["我们今天来讲一讲什么是主体性，这个问题对每个人都很重要。", "首先我们要知道，一个人在生活中怎么做出自己的选择。", "然后我们再看看，别人对我们的看法会有什么影响。"]


def pdf(pages, path):
    objs = {}
    n_pages = len(pages)
    page_ids = [10 + 2 * i for i in range(n_pages)]
    objs[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objs[2] = ("<< /Type /Pages /Kids [" + " ".join(f"{i} 0 R" for i in page_ids) + f"] /Count {n_pages} >>").encode()
    objs[3] = b"<< /Type /Font /Subtype /Type0 /BaseFont /Fake /Encoding /Identity-H /DescendantFonts [4 0 R] /ToUnicode 5 0 R >>"
    objs[4] = b"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /Fake /CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> /DW 1000 >>"
    codes = {}
    content = []
    for lines, garbled in pages:
        ops = ["BT /F1 14 Tf 72 740 Td 18 TL"]
        for line in lines:
            hexs = ""
            for ch in line:
                k = (ch, garbled)
                if k not in codes:
                    codes[k] = len(codes) + 1
                hexs += f"{codes[k]:04X}"
            ops.append(f"<{hexs}> Tj T*")
        ops.append("ET")
        content.append(("\n".join(ops), garbled))
    pua = 0xE000
    maps = []
    for (ch, g), code in codes.items():
        if g:
            u = pua; pua += 1
        else:
            u = ord(ch)
        maps.append(f"<{code:04X}> <{u:04X}>")
    cm = ["/CIDInit /ProcSet findresource begin 12 dict begin begincmap",
          "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def",
          "/CMapName /Adobe-Identity-UCS def /CMapType 2 def",
          "1 begincodespacerange <0000> <FFFF> endcodespacerange"]
    for i in range(0, len(maps), 100):
        part = maps[i:i + 100]
        cm += [f"{len(part)} beginbfchar"] + part + ["endbfchar"]
    cm += ["endcmap CMapName currentdict /CMap defineresource pop end end"]
    cmb = "\n".join(cm).encode()
    objs[5] = b"<< /Length %d >>\nstream\n" % len(cmb) + cmb + b"\nendstream"
    for i, (c, g) in enumerate(content):
        pid, cid = page_ids[i], page_ids[i] + 1
        objs[pid] = f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {cid} 0 R /Resources << /Font << /F1 3 0 R >> >> >>".encode()
        b = c.encode()
        objs[cid] = b"<< /Length %d >>\nstream\n" % len(b) + b + b"\nendstream"
    out = bytearray(b"%PDF-1.4\n")
    offs = {}
    ids = sorted(objs)
    for i in ids:
        offs[i] = len(out)
        out += f"{i} 0 obj\n".encode() + objs[i] + b"\nendobj\n"
    top = max(ids) + 1
    x = len(out)
    out += f"xref\n0 {top}\n0000000000 65535 f \n".encode()
    for i in range(1, top):
        out += (f"{offs[i]:010d} 00000 n \n" if i in offs else "0000000000 65535 f \n").encode()
    out += f"trailer\n<< /Size {top} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF\n".encode()
    Path(path).write_bytes(bytes(out))


def epub(path):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", '<?xml version="1.0"?><container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" version="1.0"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
        z.writestr("OEBPS/content.opf", '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="2.0"><manifest><item id="b" href="b.xhtml" media-type="application/xhtml+xml"/><item id="a" href="a.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="a"/><itemref idref="b"/></spine></package>')
        z.writestr("OEBPS/a.xhtml", "<html><body><h1>第一章</h1><p>这是第一章的内容，讲的是开始。</p></body></html>")
        z.writestr("OEBPS/b.xhtml", "<html><body><h1>第二章</h1><p>这是第二章的内容，讲的是后来。</p></body></html>")


if __name__ == "__main__":
    d = Path(sys.argv[1]); d.mkdir(parents=True, exist_ok=True)
    clean_a = ["我们今天来讲一讲什么是主体性，这个问题对每个人都很重要。", "首先我们要知道，一个人在生活中怎么做出自己的选择。"]
    garbled = ["然后再看看别人对我们的看法会有什么影响，这一点同样值得想一想。", "最后总结一下，今天的内容就是这些，谢谢大家。"]
    pdf([(clean_a, False)], d / "clean.pdf")
    pdf([(clean_a, False), (garbled, True)], d / "mixed.pdf")
    pdf([(["Today we talk about how people make their own choices, and why it matters.", "First we look at what a choice is. Then we look at what others think of it."], False)], d / "english.pdf")
    epub(d / "book.epub")
