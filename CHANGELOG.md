# Changelog

## 0.2.0
- Books: `compare.py --source-lines FROM:TO` compares a chapter note with its own slice of the extract, and a heading whose text stands at that point in the source counts as body.
- Frontmatter notes pass `compare.py` and `punct.py density`.
- Scratch is `--scratch` or `$NOTES_SCRATCH`; `asr.py` exits 2 without one. Nothing writes to a temporary folder (the Traditional-to-Simplified step ships as `bin/hant.swift`).
- Every script exits 2 with an install line when a tool is missing; `check.py srt --media` flags an unreadable media length instead of skipping the truncated-tail check.
- `merge_lines.py` and `dedupe.py` touch only the named notes; a whole folder needs `--all`.
- `extract.py` reads saved web pages (`.html`, `.htm`) and `.txt`; the document route passes `--lang`.
- `ocr.swift` prints a marker line for an unreadable image, keeps one block per image, and exits 1.
- A numbered copy such as `a (1).mp4` is skipped only when its content matches; `fetch.py verify` stays open while a download is unfinished unless `--allow-unfinished`.
- `check.py vault` copies line 2 from the note's own course and checks the first note of a new course; Chinese process words are caught.
- English stock lines added. The report ends with a one-line offer to study the notes with learning-coach.
- `tests/run.sh` re-runs itself in zsh from bash and checks its tools first.

## 0.1.0
- First release. One skill for turning video, audio, PDF, scans, books, docx, epub and pasted subtitles into full-text notes.
- Default mode keeps the speaker's words and adds only punctuation, paragraphs and plain headings; `compare.py --mode structure` checks that the body still equals the source word for word.
- Gates: word preservation, loop and hallucination check, density, de-duplication, destination-vault shape check.
