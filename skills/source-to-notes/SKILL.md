---
name: source-to-notes
description: Turns audio, video, Bilibili links, course download folders, pasted subtitles, PDFs (text or scanned), screenshots, docx, epub and saved web pages into complete, source-language markdown notes with a title, plain headings and punctuation, and checks that no word was lost or invented. Covers Whisper transcription, hallucination and loop checks, OCR, line-break repair and de-duplication. Use when the user wants the full text of a source kept as notes (a transcript, a book or a lesson), not for summaries, translation, questions about a file, or meeting action items.
---

# Source to notes

One skill for every source. Each source type has its own route; all routes share the same checks and the same vault rules. Scripts live in `bin/` and run as `python3 -I bin/<name>.py`. They take paths as arguments and write scratch to the scratch folder below, outside the vault. Run `tests/run.sh` after changing any script.

## Paths and tools

- Destination: the folder the request names; else `$NOTES_ROOT`; else the machine default from the owner's global instructions (their destination table, matched by source type); else ask. `<course>` is the folder name under the area; a new course gets a new folder. Lessons are numbered in the owner's order; ask when the order is unclear.
- Scratch: `--scratch DIR` or `$NOTES_SCRATCH`, one subfolder per course (raw, srt, wav, chunks, plans, reports, saved pastes); with neither, ask. Never a temporary folder: raw transcripts must survive the session. Retired and duplicate material goes to one holding folder outside the notes area: `--hold DIR` or `$NOTES_HOLD` (see `references/vault.md`). The study sources page: the owner names it; if not named, ask before the batch ends.
- Platform: macOS on Apple Silicon (mlx_whisper, Vision OCR, textutil). Tools: `yt-dlp`, `mlx_whisper` (found by `asr.py` itself), `ffmpeg`, `pdftotext`, `pdftoppm`, `swiftc`. Every script exits 2 and prints the install command when a tool it needs is missing: tell the owner and ask before installing; the first `asr.py` run downloads the model (about 1.5 GB). The "cheap model" is a small fast model (Haiku class) as a subagent at its highest effort.
- Every script: `python3 -I <skill>/bin/NAME.py ...`. Signatures are in each script's docstring header (`sed -n 1,15p`) and below.

## Routes

- **Media or link.**
  1. `fetch.py audio URL DIR` (Bilibili; the owner supplies each link, one link per call; `--cookies FILE` only if the owner gave one). For a folder of downloads: `fetch.py inventory DIR --out inv.json`.
  2. `asr.py MEDIA... --out RAW_DIR --scratch SCRATCH [--prompt TEXT] [--language zh|en]` or `asr.py --inventory inv.json --out RAW_DIR ...`. Writes `RAW_DIR/<stem>.srt` and `.txt`. Re-run a span: `--clip START:END` with one media file. For an inventory, `fetch.py verify inv.json RAW_DIR` closes the inventory gate.
  3. `check.py srt [--media MEDIA_OR_DIR] RAW_DIR/*.srt` (add `--fix-script plan.json` to get the script and re-run plan).
  4. Punctuation: `punct.py split RAW.txt CHUNKS --size 600`; one Haiku subagent per chunk writes `CHUNKS/chunk-NNN.out.txt` (add punctuation only); `punct.py join CHUNKS OUT.txt`; `punct.py verify RAW.txt OUT.txt`; `punct.py density OUT.txt`.
  5. Cleanup by hand (homophones, paragraphs, titles, headings), then `compare.py NOTE RAW.txt --mode structure` (the raw transcript is the source for audio).
  6. Write the note and run `check.py vault`.
- **Pasted subtitles.** Save the paste verbatim to a file in the scratch folder first, then clean from that file, never from memory. Then steps 3 to 6 above, using the scratch file as the source.
- **Document (PDF, scan, screenshot, docx, epub, web page).** A web page is the owner's saved `.html` file, or the page saved to scratch from the link the owner gave; keep only the article, not menus or comments.
  1. `extract.py FILE OUT.txt --lang en|zh` (the source language; exit 4 lists garbled pages).
  2. OCR for pages without a real text layer: render with `pdftoppm -r 200 -png -f N -l N FILE PREFIX`, compile once with `swiftc -O <skill>/bin/ocr.swift -o SCRATCH/OCR`, run `SCRATCH/OCR page.png ...` (Simplified Chinese and English; prints each image's lines, a blank line after each image).
  3. Copy the batch's new notes to scratch, then `merge_lines.py NOTE...` (dry run) and `--apply`; `--verify COPY NOTE` against the copy.
  4. `dedupe.py plan NOTE... --out plan.json` over the batch's new notes, read it, `dedupe.py apply plan.json`. A whole existing area (`DIR --all`, for either script) only when the owner asks.
  5. Compare: `compare.py --mode ocr OCR.txt LAYER.txt` where a text layer exists. A scan with no text layer and no other copy has no source: the OCR gate does not apply, so spot-check three pages by eye and say so in the report.
  6. Split a book into lesson notes at chapter headings in the text. If there are none, cut by the table of contents; if there is none, ask the owner. Each note is compared with its own chapter's lines of the extract: `compare.py NOTE OUT.txt --mode structure --source-lines FROM:TO`. A chapter heading kept as the title or a heading passes. Then write notes and run `check.py vault`.
  Detail in `references/documents.md`; header patterns in `references/vault.md`.

## Output modes

Structured verbatim is the default: punctuation restored, stock lines removed, homophones fixed, no words dropped or reworded. On top of that, give every note its own structure: a title that says what the piece is about (replace a bare file name or lesson number when a better one is clear from the content; the folder and file name stay as they are, and the provenance line keeps the lesson number), and plain headings and paragraph breaks where the topic changes. Video, audio, PDF, scan and book sources all end in the same shape: title line, provenance line, then the body under headings. Headings are added lines, or source lines kept unchanged; never reword body text to fit them (the cleanup gate enforces this). Light clean (filler words removed) for video and audio lessons, and condensed article, run only when the owner asks; their checks are in `references/cleaning.md`.

## What the scripts do and what you decide

- `fetch.py inventory` finds unfinished downloads, numbered copies and same-content copies. You decide which folder is which course and the lesson order.
- `asr.py` runs one Whisper process at a time and can resume. You choose the initial prompt for the course. Pass `--language` for the source language (default zh); one folder per run when file names repeat across folders.
- `check.py srt` flags loops, stock phrases, thin transcripts, gaps and truncated tails, and wrong-script text. You decide whether a flagged passage is real speech. `--fix-script OUT.json` writes one file for review before anything is applied: Traditional-to-Simplified replacements and the clip times to re-run. You accept or reject the re-run text. Converting to Simplified is a repair, not rewording, so verbatim mode allows it.
- `punct.py split` cuts raw text into chunks for the cheap model (effort xhigh). `punct.py join` (add `--paragraphs` for blank-line-separated paragraphs) and `verify` prove the words did not change. A chunk that fails twice stays raw and goes in the report.
- Homophones, paragraphs, titles and headings are your call, from context; list each fixed character and each retitled note (old title, new title) in the report.
- `extract.py` and `ocr.swift` read documents. You settle reading order on complex layouts.
- `merge_lines.py` repairs hard line breaks. Spot-check three merged files.
- `dedupe.py plan` then `apply`. You decide which copy is more complete when lengths tie, and review OCR mismatches such as a title that does not fit its body.
- `compare.py` measures a note against its source. For PDF material beside a lesson, file what the PDF adds that the speaker did not say under a plain "Supplementary material" heading (in the source language).

## Gates

A batch is not done while any gate is open. Gates that do not apply to the route (inventory and raw checks for documents; the document gates for media) are skipped and not mentioned.

- **Inventory complete.** Transcribed plus skipped copies plus unfinished downloads equals the media file count (`fetch.py verify`). An unfinished download keeps it open; `--allow-unfinished` only when the owner accepts, and each one goes in the report as open work.
- **Raw checks clean.** `check.py srt` exits 0, or each flag has a written resolution.
- **Punctuation leaves the words alone.** `punct.py verify` shows identical text once punctuation, whitespace and letter case are removed (adding capitals after new sentence breaks is fine; any added or changed word fails).
- **Punctuation present.** `punct.py density` (not `check.py`) passes for the whole body and its last half, not only the opening lines; English bodies are counted per word with the same floor.
- **Cleanup kept enough.** Structured verbatim (the default): `compare.py NOTE SOURCE --mode structure` passes, so the body without title, provenance and heading lines equals the source word for word; pass `--subs` with the homophone and script swaps you list in the report. Light clean: `compare.py --mode light` passes, digits included. Condensed article: the audit pass in `references/cleaning.md`.
- **Text layer is real.** `extract.py` exits 0. Exit 4 sends those pages to OCR.
- **OCR matches the source.** Where a text layer or source copy exists, `compare.py --mode ocr` passes, and you review every differing passage that has digits or six or more characters.
- **Line merge only removes line breaks.** `merge_lines.py --verify COPY NOTE` passes for every changed note; headings and list lines were never joined.
- **De-duplication loses nothing.** `dedupe.py apply` accepts the plan, and the named notes left plus those moved to the holding root equal the starting count.
- **Vault write.** `check.py vault` passes: title line, provenance line copied from siblings in the same course, or the OCR label for the source language (the first note of a new course takes the pattern in `references/vault.md`, passed as `--pattern` or written `<x> · <y>`), frontmatter only where the sibling notes have it (`--frontmatter forbid|require` overrides), no process wording in the title, provenance or heading lines, no file count drop except through holding.

## Vault writing

Details and header patterns in `references/vault.md`.

- Layout follows the destination's sibling notes; also run any extra step the owner's destination table names (index note, mirror). Copy a lesson PDF in beside the note only when it adds something. Never copy videos.
- Only durable content goes in the vault. Raw text, srt, wav, logs and check reports stay in scratch.
- Never delete. Duplicates, mismatches and replaced notes go to the single holding root, with the reason in the filename.
- The course row on the study sources page is rewritten in place after a batch. Nothing is appended.
- Skill files, the report and the sources page are plain English with no codes. Transcript bodies stay in the source language.

## Report

Output paths, counts in and out, and the gates that fired with what was done about each. Once every gate is closed, end with one line offering to study it with learning-coach: the notes folder, the note titles in reading order, the source language, the source link, and any caveat (OCR pages only spot-checked, light-clean or condensed mode, paid or private: mark it private so its lessons never go to a public site). Start nothing until the owner says yes.

Never summarize, extract concepts, or write questions or lessons here; that is learning-coach's job.
