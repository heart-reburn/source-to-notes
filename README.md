# source-to-notes

An agent skill that turns a source into notes that keep the full text: video, audio, PDF, scanned pages, books, docx, epub, or pasted subtitles.

- Default mode is structured verbatim: punctuation, paragraphs and plain headings are added; no word is added, dropped or reworded.
- Mechanical gates in `bin/` check each note against its source (`compare.py --mode structure`, `punct.py verify`, `check.py`).
- It asks where the notes go (or reads `$NOTES_ROOT`), copies the sibling notes' shape, and moves duplicates to a holding folder (`--hold` or `$NOTES_HOLD`) instead of deleting them.
- Platform: macOS on Apple Silicon (`mlx_whisper`, Vision OCR, `textutil`), plus `yt-dlp`, `ffmpeg`, `pdftotext`.

## Install

Link `skills/source-to-notes` into your agent's skills folder, for example `~/.claude/skills/source-to-notes`.

## Test

`zsh skills/source-to-notes/tests/run.sh`
