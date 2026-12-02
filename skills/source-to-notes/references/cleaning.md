# Cleaning rules

## Verbatim (default)
- Restore punctuation and paragraph breaks.
- Remove stock lines (the phrases in `bin/stock.txt`).
- Fix homophones from context and list each fixed character in the report.
- Change nothing else: no filler removal, no rewording, no reordering, no summaries. Numbers stay as spoken or written in the source; do not turn 二十 into 20.
- Kept-share for video and audio: at least 98% of the source characters.

## Light clean (only when asked; video and audio lessons only)
- As verbatim, plus remove filler words and stutter repeats.
- Keep about 94% of the source characters. Below 90%, redo it.
- Books and documents have no light clean.

## Kept-share by source type
- Video and audio, verbatim: 0.98. Light clean: about 0.94, never below 0.90.
- Books and documents with a text layer, verbatim: 0.98.
- OCR notes: compared against the text layer (`compare.py --mode ocr`), minimum 0.90, with every differing passage that has digits or six or more characters reviewed. With no text layer and no other copy, spot-check three pages by eye.

## Condensed article (only when asked)
- Rewrite the lecture as a readable article in the speaker's voice, in the source language.
- Open with a short key-points section (in the source language), then the body under plain headings.
- Keep every figure, name and example the speaker gave. Add tags only from the vocabulary the vault already uses.
- Run an audit pass against the source before finishing: no claim in the article may be absent from the source.

## Shared rules
- Save a pasted transcript verbatim to scratch before cleaning. Clean from the scratch file.
- Add a coverage line to the report: source characters, note characters, ratio.
- If a link, book or reference is named in the source but not provided, remind the owner at the end.
- Book mode: keep the author's casing for titles and names. When renaming a note, use a casing-safe rename (move through a temporary name) so case-only changes survive on a case-insensitive disk.
- A speaker who really repeats a phrase is not a loop. Listen or read the context before cutting.
