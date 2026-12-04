# Vault writing

Destinations by source type are the owner's own setting (global instructions or `$NOTES_ROOT`). Without one, ask for the folder and follow its sibling notes' header pattern.

## Layout
Follow the destination's sibling notes, for example `<area>/<course>/<lesson>/<lesson>.md` for lessons; also run any extra step the owner's destination table names (index note, mirror). Lesson PDFs sit beside the note only when they add something. No videos, no srt, no wav, no logs.

## Header
- Line 1: `# <title>`.
- Line 2 copies the pattern of the other notes in the same course (`check.py vault` does not borrow another course's pattern). The first note of a new course takes one of these, passed as `--pattern` or written `<x> · <y>`:
  - lessons: `<course> · 第N课`
  - book notes: `读后感 · <year> · <book>`
  - member articles: `会员文章`
  - OCR notes follow the source language: `<kind> · 截图文字识别（OCR，可能有识别错误）` for a Chinese source (for example `会员文章 · 截图文字识别（OCR，可能有识别错误）`), `<kind> · screenshot text recognition (OCR, may contain errors)` for an English source. The vault check accepts either.
- Frontmatter follows the area: if sibling notes have none, add none; if they have it (source link, tags), write the same keys. `check.py vault --frontmatter auto` enforces this. Body text stays in the source language.
- `check.py vault --root AREA --new NOTE... --before-count N [--hold HOLDDIR --hold-before M] [--frontmatter auto|forbid|require]` checks the header, the file count, and process wording in the title, provenance and heading lines (ISO dates, "checked", "re-ran", and similar). Body text is not scanned for process wording.

## Holding
The holding folder (`--hold` or `$NOTES_HOLD`) is the one place for retired and duplicate material, outside the notes area; do not create other holding folders. Inside it, one subfolder per area and reason, for example `<area>-<kind>-duplicate`. Each moved file keeps its name with the reason added, for example `<name>(OCR mismatch).md`. Count the files in the area and in the holding root before and after: the sum must not drop.

## Sources page
The course row on the study sources page is rewritten in place after a batch: lesson count, what exists, what is missing. Nothing is appended and no run notes are kept there.
