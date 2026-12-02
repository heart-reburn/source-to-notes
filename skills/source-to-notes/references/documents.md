# Documents

## Extract
- PDF: `extract.py FILE.pdf OUT.txt` uses the text layer and judges each page. Exit 4 lists garbled pages (private-use characters, replacement characters, few common Chinese characters, or no text at all).
- docx, doc, rtf: read through `textutil`. epub: read from the zip in spine order.
- Tools on this machine: `pdftotext`, `pdftoppm`, `textutil`. PyMuPDF and Calibre are not installed.

## OCR
1. Render the garbled pages: `pdftoppm -r 200 -png -f N -l N FILE.pdf PREFIX` (screenshots need no render).
2. Compile once: `swiftc -O bin/ocr.swift -o OCR_BINARY`.
3. Run `OCR_BINARY page1.png page2.png ...`. Each image prints its lines top to bottom, then a blank line.
4. Vision reads Simplified Chinese and English. Check reading order on multi-column pages yourself.
5. OCR notes carry a provenance line on line 2 that follows the source language. Chinese source: `<kind> · 截图文字识别（OCR，可能有识别错误）`, for example `会员文章 · 截图文字识别（OCR，可能有识别错误）`. English source: `<kind> · screenshot text recognition (OCR, may contain errors)`. `check.py vault` accepts either.
6. Where a text layer or other source copy exists, run `compare.py NOTE_OR_OCR SOURCE --mode ocr`. Review every differing passage that holds digits or six or more characters. Digits are the usual failure (0 and O, 1 and l).

## Line merge
- `merge_lines.py ROOT` is a dry run. Add `--apply` to write. It only joins lines inside a paragraph that were broken by hard wrapping.
- It never joins headings, list items, numbered lines, quotes or table rows, and refuses any file whose text would change.
- Spot-check three merged files. Verify any file: `merge_lines.py --verify BEFORE AFTER`.

## De-duplication
- `dedupe.py plan ROOT --out PLAN.json` groups near-identical notes and picks the longest copy to keep. Ties are marked for your review. Read the plan before applying.
- `dedupe.py apply PLAN.json` re-checks every move, then moves copies to `<area>-<reason>` under the holding folder (`--hold` or `$NOTES_HOLD`) with the reason in each filename. Nothing is deleted.
- A title that does not match its body is an OCR mismatch. Move it to the holding root with the reason `OCR错配` (use `--reason`) and re-do the note.

## PDF beside a lesson
Compare the PDF text against the lesson transcript with `compare.py`. What the PDF adds that the speaker did not say goes under a plain "Supplementary material" heading (in the source language) in the lesson note.
