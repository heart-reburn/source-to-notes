#!/bin/zsh
# Runs every gate test. Exit 0 only when all pass. Usage: tests/run.sh (under bash or sh it re-runs itself in zsh)
[ -n "${ZSH_VERSION:-}" ] || { command -v zsh >/dev/null 2>&1 && exec zsh "$0" "$@"; echo "tests/run.sh needs zsh" >&2; exit 2; }
for t in ffmpeg ffprobe swiftc textutil pdftotext sips; do command -v $t >/dev/null 2>&1 || { echo "tests need $t on PATH" >&2; exit 2; }; done
set -u
setopt sh_word_split
HERE="${0:A:h}"
BIN="$HERE/../bin"
FX="$HERE/fixtures"
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
PY="python3 -I"
PYBIN="$(command -v python3)"
mkdir -p "$T/nobin"   # empty PATH for the missing-tool tests
NOTOOLS="env PATH=$T/nobin $PYBIN -I"
fails=0; passes=0
ok()   { passes=$((passes+1)); echo "ok   $1"; }
bad()  { fails=$((fails+1));   echo "FAIL $1"; }
# expect NAME EXPECTED_EXIT -- command...
expect() { local name="$1" want="$2"; shift 3; "$@" >"$T/out" 2>&1; local got=$?; if [[ $got -eq $want ]]; then ok "$name"; else bad "$name (exit $got, wanted $want)"; sed 's/^/     /' "$T/out" | head -8; fi }
# flags_are NAME EXPECTED_FLAGS(space separated, sorted unique; empty for none) -- check.py args...
flags_are() { local name="$1" want="$2"; shift 3; $PY "$BIN/check.py" srt "$@" >"$T/out" 2>&1; local got; got="$(cut -f2 "$T/out" | sort -u | tr '\n' ' ' | sed 's/ $//')"; if [[ "$got" == "$want" ]]; then ok "$name"; else bad "$name (flags '$got', wanted '$want')"; head -5 "$T/out" | sed 's/^/     /'; fi }
has() { grep -q -- "$2" "$T/out" && ok "$1" || { bad "$1 (missing '$2')"; head -6 "$T/out" | sed 's/^/     /'; } }

# media for the gap tests
ffmpeg -loglevel error -y -f lavfi -i "sine=frequency=440:duration=50" "$T/tone50.wav"
ffmpeg -loglevel error -y -f lavfi -i "anullsrc=r=16000:cl=mono" -t 70 "$T/quiet70.wav"
ffmpeg -loglevel error -y -f lavfi -i "sine=frequency=440:duration=70" "$T/tone70.wav"

echo "== Inventory complete"
$PY "$BIN/fetch.py" inventory "$FX/inventory" --out "$T/inv.json" >"$T/out" 2>&1
grep -q "5 media files: 2 to transcribe, 2 copies skipped, 1 unfinished" "$T/out" && ok "inventory classification" || { bad "inventory classification"; cat "$T/out"; }
mkdir -p "$T/inv-out"
expect "verify fails while transcripts are missing" 1 -- $PY "$BIN/fetch.py" verify "$T/inv.json" "$T/inv-out"
# real tiny media, fake whisper (no real model run)
mkdir -p "$T/media" "$T/asr-out"
ffmpeg -loglevel error -y -f lavfi -i "sine=frequency=300:duration=2" "$T/media/x.wav"
ffmpeg -loglevel error -y -f lavfi -i "sine=frequency=500:duration=2" "$T/media/y.wav"
cp "$T/media/x.wav" "$T/media/x (1).wav"
cat > "$T/fakewhisper" <<'EOS'
#!/bin/sh
# fake mlx_whisper: writes a tiny srt to --output-dir/--output-name.srt, counts calls, logs arguments
all="$*"
while [ $# -gt 0 ]; do case "$1" in --output-dir) d="$2";; --output-name) n="$2";; esac; shift; done
printf '1\n00:00:00,000 --> 00:00:02,000\n你好世界\n\n' > "$d/$n.srt"
echo x >> "$d/calls"
echo "$all" >> "$d/args"
EOS
chmod +x "$T/fakewhisper"
$PY "$BIN/fetch.py" inventory "$T/media" --out "$T/inv2.json" >/dev/null
$PY "$BIN/asr.py" --inventory "$T/inv2.json" --out "$T/asr-out" --scratch "$T/scr" --whisper "$T/fakewhisper" >"$T/out" 2>&1
expect "asr writes srt and txt and manifest" 0 -- test -s "$T/asr-out/x.srt" -a -s "$T/asr-out/y.txt" -a -s "$T/asr-out/manifest.json"
expect "verify passes: transcribed + copies + unfinished = media" 0 -- $PY "$BIN/fetch.py" verify "$T/inv2.json" "$T/asr-out"
$PY "$BIN/asr.py" --inventory "$T/inv2.json" --out "$T/asr-out" --scratch "$T/scr" --whisper "$T/fakewhisper" >"$T/out" 2>&1
has "asr is resumable" "skip (already done): x"
[[ "$(wc -l < "$T/scr/calls")" -eq 2 ]] && ok "resume made no new whisper calls" || bad "resume re-ran whisper"
rm "$T/asr-out/y.srt"
expect "verify fails after a transcript goes missing" 1 -- $PY "$BIN/fetch.py" verify "$T/inv2.json" "$T/asr-out"
$PY "$BIN/asr.py" "$T/media/x.wav" --out "$T/asr-clip" --scratch "$T/scr" --whisper "$T/fakewhisper" --clip 0:1 --language en >/dev/null 2>&1
expect "asr --clip writes a clip transcript" 0 -- test -s "$T/asr-clip/x.clip-0-1.srt"
tail -1 "$T/scr/args" | grep -q -- "--language en" && ok "asr passes --language to whisper" || bad "asr --language"
expect "asr exits 2 when whisper is missing" 2 -- $PY "$BIN/asr.py" "$T/media/x.wav" --out "$T/asr-x" --scratch "$T/scr" --whisper "$T/no-such-whisper"
expect "asr exits 2 without a scratch folder" 2 -- env -u NOTES_SCRATCH $PY "$BIN/asr.py" "$T/media/x.wav" --out "$T/asr-ns" --whisper "$T/fakewhisper"
has "asr names the scratch setting" "NOTES_SCRATCH"
expect "asr takes scratch from NOTES_SCRATCH" 0 -- env NOTES_SCRATCH="$T/scr-env" $PY "$BIN/asr.py" "$T/media/y.wav" --out "$T/asr-env" --whisper "$T/fakewhisper"
! grep -nE "tempfile|mkdtemp|/tmp" "$BIN"/*.py "$HERE/../SKILL.md" "$HERE"/../references/*.md >"$T/tmpuse" && ok "no temporary scratch in the skill" || bad "temporary scratch: $(head -1 "$T/tmpuse")"
grep -q -- "--language" <(sed -n 1,15p "$BIN/asr.py") && ok "asr docstring lists --language" || bad "asr docstring"
# a numbered copy is a copy only when the content matches
mkdir -p "$T/inv3" "$T/inv4"
printf 'aaaa' > "$T/inv3/x.mp4"; printf 'bbbb' > "$T/inv3/x (1).mp4"
printf 'aaaa' > "$T/inv4/x.mp4"; printf 'aaaa' > "$T/inv4/x (1).mp4"
$PY "$BIN/fetch.py" inventory "$T/inv3" --out "$T/inv3.json" >"$T/out" 2>&1
has "numbered name with different content is transcribed" "2 to transcribe, 0 copies"
$PY "$BIN/fetch.py" inventory "$T/inv4" --out "$T/inv4.json" >"$T/out" 2>&1
has "numbered name with the same content is a copy" "1 to transcribe, 1 copies"
# unfinished downloads keep the gate open
mkdir -p "$T/inv-done"
for f in a c d; do printf '1\n00:00:00,000 --> 00:00:01,000\n字\n' > "$T/inv-done/$f.srt"; echo 字 > "$T/inv-done/$f.txt"; done
expect "verify fails while a download is unfinished" 1 -- $PY "$BIN/fetch.py" verify "$T/inv.json" "$T/inv-done"
has "unfinished download is named" "b.mp4"
expect "verify passes unfinished downloads only with --allow-unfinished" 0 -- $PY "$BIN/fetch.py" verify "$T/inv.json" "$T/inv-done" --allow-unfinished
expect "fetch audio exits 2 without yt-dlp" 2 -- $NOTOOLS "$BIN/fetch.py" audio "https://example.invalid/v" "$T/fa"
has "fetch names the install line" "brew install yt-dlp"

echo "== Raw checks clean"
flags_are "clean srt has no flags" "" -- "$FX/check/clean.srt"
flags_are "clean srt with media has no flags" "" -- --media "$T/tone50.wav" "$FX/check/clean.srt"
flags_are "loop" "loop" -- "$FX/check/loop.srt"
flags_are "stock" "stock" -- "$FX/check/stock.srt"
flags_are "English stock line" "stock" -- "$FX/check/stock-en.srt"
flags_are "unreadable media length is flagged, not skipped" "gap" -- --media "$FX/check/clean.srt" "$FX/check/clean.srt"
expect "media check exits 2 without ffprobe" 2 -- $NOTOOLS "$BIN/check.py" srt --media "$T/tone50.wav" "$FX/check/clean.srt"
has "check names the ffprobe install line" "ffprobe"
expect "script plan exits 2 without swift" 2 -- $NOTOOLS "$BIN/check.py" srt --fix-script "$T/fixns.json" "$FX/check/script-hant.srt"
$PY "$BIN/check.py" srt "$FX/check/thin/a.srt" "$FX/check/thin/b.srt" "$FX/check/thin/c.srt" >"$T/out" 2>&1
[[ "$(cut -f1,2 "$T/out" | tr '\t' ' ')" == "$FX/check/thin/c.srt thin" ]] && ok "thin flags only the thin file of the batch" || { bad "thin batch"; cat "$T/out"; }
flags_are "thin below the absolute floor" "thin" -- "$FX/check/thin-floor.srt"
flags_are "gap where the media has speech" "gap" -- --media "$T/tone70.wav" "$FX/check/gap.srt"
flags_are "gap ignored where the media is silent" "" -- --media "$T/quiet70.wav" "$FX/check/gap.srt"
flags_are "truncated tail" "gap" -- --media "$T/tone70.wav" "$FX/check/tail.srt"
flags_are "script: Traditional characters" "script" -- "$FX/check/script-hant.srt"
flags_are "script: kana" "script" -- "$FX/check/script-kana.srt"
$PY "$BIN/check.py" srt --fix-script "$T/fix.json" "$FX/check/script-hant.srt" >/dev/null 2>&1
$PY -c "
import json,sys
p=json.load(open('$T/fix.json'))
m=p['replacements'][0]['map']
sys.exit(0 if m.get('這')=='这' and m.get('個')=='个' else 1)" && ok "fix-script writes Traditional to Simplified replacements" || bad "fix-script replacements"
$PY "$BIN/check.py" srt --fix-script "$T/fix2.json" --media "$T/tone70.wav" "$FX/check/gap.srt" >/dev/null 2>&1
$PY -c "
import json,sys
p=json.load(open('$T/fix2.json'))
sys.exit(0 if any(c['reason']=='gap' and c['start']>0 for c in p['clips']) else 1)" && ok "fix-script writes clips to re-run" || bad "fix-script clips"

echo "== Punctuation leaves the words alone"
expect "punctuated copy of the same words passes" 0 -- $PY "$BIN/punct.py" verify "$FX/punct/raw.txt" "$FX/punct/good.txt"
expect "model changed one character (二十 to 20) fails" 1 -- $PY "$BIN/punct.py" verify "$FX/punct/good.txt" "$FX/punct/bad.txt"
has "the first difference is printed" "first difference"
expect "model changed the words fails" 1 -- $PY "$BIN/punct.py" verify "$FX/punct/good.txt" "$FX/punct/changed.txt"
$PY "$BIN/punct.py" split "$FX/punct/raw.txt" "$T/chunks" --size 100 >/dev/null
for f in "$T"/chunks/chunk-*.txt; do cp "$f" "${f%.txt}.out.txt"; done
echo "多出来的字" >> "$T/chunks/chunk-002.out.txt"
$PY "$BIN/punct.py" join "$T/chunks" "$T/joined.txt" >"$T/out" 2>&1
has "join leaves a failing chunk raw and reports it" "left raw: chunk-002.txt"
expect "joined text still equals the raw words" 0 -- $PY "$BIN/punct.py" verify "$FX/punct/raw.txt" "$T/joined.txt"

$PY "$BIN/punct.py" join "$T/chunks" "$T/joined2.txt" --paragraphs >/dev/null 2>&1
grep -q "^$" "$T/joined2.txt" && ok "join --paragraphs writes blank lines" || bad "join --paragraphs"
grep -q "^$" "$T/joined.txt" && bad "default join must not add blank lines" || ok "default join unchanged"

echo "== Punctuation present"
expect "punctuated body passes" 0 -- $PY "$BIN/punct.py" density "$FX/punct/dense.md"
printf '一二三四五六七八九十' > "$T/oneline.txt"
expect "a plain text file with no marks fails (no lines skipped)" 1 -- $PY "$BIN/punct.py" density "$T/oneline.txt"
expect "frontmatter is not counted as body" 0 -- $PY "$BIN/punct.py" density "$FX/punct/frontmatter.md"
printf '# 题\n副\n' > "$T/nobody.md"
expect "a note with no body fails instead of passing silently" 1 -- $PY "$BIN/punct.py" density "$T/nobody.md"
expect "marks only in the opening lines fail" 1 -- $PY "$BIN/punct.py" density "$FX/punct/front-only.md"

echo "== Cleanup kept enough"
expect "verbatim note passes (stock line removed from source)" 0 -- $PY "$BIN/compare.py" "$FX/compare/note-ok.md" "$FX/compare/source.txt"
expect "note with a paragraph dropped fails" 1 -- $PY "$BIN/compare.py" "$FX/compare/note-dropped.md" "$FX/compare/source.txt"
expect "matching digits pass" 0 -- $PY "$BIN/compare.py" "$FX/compare/note-digits-ok.md" "$FX/compare/source-digits.txt"
expect "changed digits fail" 1 -- $PY "$BIN/compare.py" "$FX/compare/note-digits-bad.md" "$FX/compare/source-digits.txt"
has "digit mismatch is reported" "DIGITS differ"
expect "light mode accepts a ratio of 0.90 or more" 0 -- $PY "$BIN/compare.py" --mode light "$FX/compare/note-ok.md" "$FX/compare/source.txt"

echo "== Text layer is real"
$PY "$HERE/make_docs.py" "$T/docs"
expect "clean PDF page passes" 0 -- $PY "$BIN/extract.py" "$T/docs/clean.pdf" "$T/clean.txt"
expect "garbled page sends the PDF to OCR" 4 -- $PY "$BIN/extract.py" "$T/docs/mixed.pdf" "$T/mixed.txt"
has "garbled page number is named" "garbled-pages: 2"
printf '我们今天来讲什么是主体性，这个问题很重要，大家都想知道答案是什么。\n' > "$T/ok.txt"
expect "clean text passes the detector" 0 -- $PY "$BIN/extract.py" --garbled "$T/ok.txt"
$PY -c "print(''*10)" > "$T/pua.txt"
expect "private-use text is garbled" 4 -- $PY "$BIN/extract.py" --garbled "$T/pua.txt"
$PY -c "print('鬱籲驫龘鑿靈'*10)" > "$T/rare.txt"
expect "rare-character text is garbled" 4 -- $PY "$BIN/extract.py" --garbled "$T/rare.txt"
expect "English PDF passes with --lang en" 0 -- $PY "$BIN/extract.py" "$T/docs/english.pdf" "$T/en.txt" --lang en
expect "extract exits 2 without pdftotext" 2 -- $NOTOOLS "$BIN/extract.py" "$T/docs/clean.pdf" "$T/np.txt"
has "extract names the install line" "brew install poppler"
printf '<html><head><style>p{}</style><script>var x=1;</script></head><body><h1>标题</h1><p>我们今天来讲什么是主体性，这个问题很重要，大家都想知道答案。</p><p>第二段&amp;结尾。</p></body></html>' > "$T/page.html"
expect "web page extracted" 0 -- $PY "$BIN/extract.py" "$T/page.html" "$T/page.txt"
grep -q "^第二段&结尾。$" "$T/page.txt" && ! grep -q "var x" "$T/page.txt" && ok "web page text without scripts, entities decoded" || bad "web page text"
cp "$T/ok.txt" "$T/plain.txt"; $PY "$BIN/extract.py" "$T/plain.txt" "$T/plain-out.txt" >/dev/null
cmp -s "$T/ok.txt" "$T/plain-out.txt" && ok "plain text copied as is" || bad "plain text copy"
$PY "$BIN/extract.py" "$T/docs/book.epub" "$T/book.txt" >/dev/null
[[ "$(head -1 "$T/book.txt")" == "第一章" ]] && ok "epub follows the spine order" || bad "epub spine order"
printf '第一段文字。\n\n第二段文字。\n' > "$T/in.txt"; textutil -convert docx "$T/in.txt" -output "$T/in.docx" 2>/dev/null
$PY "$BIN/extract.py" "$T/in.docx" "$T/docx.txt" >/dev/null; grep -q 第二段文字 "$T/docx.txt" && ok "docx text extracted" || bad "docx extraction"
swiftc -O "$BIN/ocr.swift" -o "$T/OCR" >/dev/null 2>&1 && ok "ocr.swift compiles" || bad "ocr.swift compile"
sips -s format png "$T/docs/clean.pdf" --out "$T/page.png" >/dev/null 2>&1
echo "not an image" > "$T/broken.png"
expect "OCR exits nonzero when an image cannot be read" 1 -- "$T/OCR" "$T/page.png" "$T/broken.png" "$T/page.png"
has "unreadable image leaves a marker" "OCR could not read: broken.png"
"$T/OCR" "$T/page.png" "$T/broken.png" "$T/page.png" 2>/dev/null | grep -c '^$' | grep -qx 3 && ok "one blank separator per image keeps pages aligned" || bad "OCR separators"

echo "== OCR matches the source"
expect "small OCR slips pass the ratio" 0 -- $PY "$BIN/compare.py" --mode ocr "$FX/compare/ocr-ok.txt" "$FX/compare/layer.txt"
grep -q "^differs" "$T/out" && bad "short non-digit slips should not be listed" || ok "short non-digit OCR slips are not listed"
expect "heavy OCR errors fail" 1 -- $PY "$BIN/compare.py" --mode ocr "$FX/compare/ocr-bad.txt" "$FX/compare/layer.txt"
has "digit and long differing passages are listed for review" "^differs"

echo "== Line merge only removes line breaks"
cp -R "$FX/merge" "$T/merge"
expect "merge refuses a folder without --all" 2 -- $PY "$BIN/merge_lines.py" "$T/merge"
$PY "$BIN/merge_lines.py" "$T/merge" --all >"$T/out" 2>&1
has "dry run reports a merge" "would merge"
cmp -s "$FX/merge/lesson/lesson.md" "$T/merge/lesson/lesson.md" && ok "dry run changes nothing" || bad "dry run wrote a file"
cp -R "$FX/merge" "$T/merge1"
$PY "$BIN/merge_lines.py" "$T/merge1/lesson/lesson.md" --apply >/dev/null 2>&1
! cmp -s "$FX/merge/lesson/lesson.md" "$T/merge1/lesson/lesson.md" && cmp -s "$FX/merge/article/article.md" "$T/merge1/article/article.md" && ok "merge changes only the named note" || bad "merge touched an unnamed note"
$PY "$BIN/merge_lines.py" "$T/merge" --all --apply >/dev/null 2>&1
expect "text equal apart from whitespace" 0 -- $PY "$BIN/merge_lines.py" --verify "$FX/merge/lesson/lesson.md" "$T/merge/lesson/lesson.md"
M="$T/merge/lesson/lesson.md"
grep -q "^## 三个步骤$" "$M" && grep -q "^- 先说清楚" "$M" && grep -q "^- 再学会" "$M" && grep -q "^1\. 第一步" "$M" && grep -q "^2\. 第二步" "$M" && ok "heading and list lines kept apart" || bad "heading or list joined"
grep -q "^里面有一个人" "$M" && bad "a wrapped line stayed unjoined" || ok "wrapped lines joined"
grep -q "^谢谢大家。$" "$M" && grep -q "^$" "$M" && ok "short final line kept on its own line" || bad "short final line"
A="$T/merge/article/article.md"
grep -q "^2017-10-12 阅读 46509$" "$A" && ok "metadata line is not joined into the body" || bad "metadata line joined"
grep -q "小官巨贪”的赵德汉" "$A" && ok "a quote that ends mid-sentence is joined" || bad "mid-sentence quote not joined"
printf '# 题\n副\n\n词不同\n' > "$T/other.md"
expect "verify catches changed text" 1 -- $PY "$BIN/merge_lines.py" --verify "$FX/merge/lesson/lesson.md" "$T/other.md"

echo "== De-duplication loses nothing"
cp -R "$FX/dedupe" "$T/dd"; mkdir -p "$T/hold"
expect "dedupe refuses a folder without --all" 2 -- $PY "$BIN/dedupe.py" plan "$T/dd" --hold "$T/hold" --out "$T/plan0.json"
cp -R "$FX/dedupe" "$T/dd1"; mkdir -p "$T/hold1"
$PY "$BIN/dedupe.py" plan "$T/dd1/a.md" "$T/dd1/c.md" --hold "$T/hold1" --out "$T/plan1.json" >"$T/out" 2>&1
has "named notes: one copy to move" "2 notes, 1 planned moves"
$PY "$BIN/dedupe.py" apply "$T/plan1.json" >/dev/null 2>&1
[[ -f "$T/dd1/a.md" && -f "$T/dd1/sub/b.md" && ! -f "$T/dd1/c.md" ]] && ok "dedupe moves only named notes" || bad "dedupe touched an unnamed note"
$PY "$BIN/dedupe.py" plan "$T/dd" --all --hold "$T/hold" --out "$T/plan.json" >"$T/out" 2>&1
has "plan finds two copies to move" "2 planned moves"
cp "$T/plan.json" "$T/plan-bad.json"
$PY - "$T/plan-bad.json" <<'EOP'
import json,sys
p=json.load(open(sys.argv[1]))
for m in p["moves"]:
    m["keep"],m["move"]=m["move"],m["keep"]   # keep the shorter copy: must be refused
json.dump(p,open(sys.argv[1],"w"))
EOP
expect "a plan that keeps a truncated copy is refused" 1 -- $PY "$BIN/dedupe.py" apply "$T/plan-bad.json"
[[ "$(find "$T/dd" -name '*.md' | wc -l | tr -d ' ')" == 4 ]] && ok "refused plan moved nothing" || bad "refused plan moved files"
$PY "$BIN/dedupe.py" apply "$T/plan.json" >"$T/out" 2>&1
has "apply keeps the total" "total 4 = start 4"
[[ -f "$T/dd/a.md" && -f "$T/dd/d.md" ]] && ok "full copy and unrelated note stay" || bad "wrong files kept"
[[ "$(find "$T/hold" -type f | wc -l | tr -d ' ')" == 2 ]] && ok "two copies are in holding, none deleted" || bad "holding count"
ls "$T/hold"/*/ | grep -q "(重复)" && ok "holding filenames carry the reason" || bad "holding names"

echo "== Structure mode"
S="$FX/compare"
expect "structure: headings added, body identical" 0 -- $PY "$BIN/compare.py" --mode structure "$S/st-ok.md" "$S/st-source.txt"
expect "structure: an added clause fails" 1 -- $PY "$BIN/compare.py" --mode structure "$S/st-added.md" "$S/st-source.txt"
expect "structure: an unlisted word swap fails" 1 -- $PY "$BIN/compare.py" --mode structure "$S/st-swap.md" "$S/st-source.txt"
expect "structure: a listed swap passes with --subs" 0 -- $PY "$BIN/compare.py" --mode structure --subs "$S/st-subs.json" "$S/st-swap.md" "$S/st-source.txt"
expect "structure: a heading glued to body text fails" 1 -- $PY "$BIN/compare.py" --mode structure "$S/st-glued.md" "$S/st-source.txt"
expect "structure: frontmatter note passes" 0 -- $PY "$BIN/compare.py" --mode structure "$S/st-frontmatter.md" "$S/st-source.txt"
expect "book: chapter note passes against its own slice" 0 -- $PY "$BIN/compare.py" --mode structure "$S/book-ch1.md" "$S/book.txt" --source-lines 1:3
expect "book: chapter note fails against the whole book" 1 -- $PY "$BIN/compare.py" --mode structure "$S/book-ch1.md" "$S/book.txt"
expect "book: second chapter against its slice" 0 -- $PY "$BIN/compare.py" --mode structure "$S/book-ch2.md" "$S/book.txt" --source-lines 4:
expect "book: whole-book note with source headings passes" 0 -- $PY "$BIN/compare.py" --mode structure "$S/book-all.md" "$S/book.txt"
expect "book: a source heading dropped from the note fails" 1 -- $PY "$BIN/compare.py" --mode structure "$S/book-ch2.md" "$S/book.txt" --source-lines 3:

echo "== Vault write"
cp -R "$FX/vault" "$T/vault"; mkdir -p "$T/vhold"
mkdir -p "$T/vault/course/第3课"; cp "$FX/vault-new/good.md" "$T/vault/course/第3课/第3课.md"
expect "a good new note passes" 0 -- $PY "$BIN/check.py" vault --root "$T/vault" --new "$T/vault/course/第3课/第3课.md" --before-count 2
for n in no-title frontmatter wrong-line2 process; do
  mkdir -p "$T/vault/course/$n"; cp "$FX/vault-new/$n.md" "$T/vault/course/$n/$n.md"
  expect "bad note rejected: $n" 1 -- $PY "$BIN/check.py" vault --root "$T/vault" --new "$T/vault/course/$n/$n.md"
done
mkdir -p "$T/vault/course/ocr-zh" "$T/vault/course/ocr-en"
printf '# 题\n会员文章 · 截图文字识别（OCR，可能有识别错误）\n\n正文。\n' > "$T/vault/course/ocr-zh/ocr-zh.md"
printf '# Title\nArticle · screenshot text recognition (OCR, may contain errors)\n\nBody.\n' > "$T/vault/course/ocr-en/ocr-en.md"
expect "Chinese OCR label accepted" 0 -- $PY "$BIN/check.py" vault --root "$T/vault" --new "$T/vault/course/ocr-zh/ocr-zh.md"
expect "English OCR label accepted" 0 -- $PY "$BIN/check.py" vault --root "$T/vault" --new "$T/vault/course/ocr-en/ocr-en.md"
rm -rf "$T/vault/course/ocr-zh" "$T/vault/course/ocr-en"
mkdir -p "$T/vault/course/body-words"; cp "$FX/vault-new/body-words.md" "$T/vault/course/body-words/body-words.md"
mkdir -p "$T/vault/course/zh-process"; printf '# 题\n课程 · 第9课\n\n## 已校对\n正文。\n' > "$T/vault/course/zh-process/zh-process.md"
expect "Chinese process wording rejected" 1 -- $PY "$BIN/check.py" vault --root "$T/vault" --new "$T/vault/course/zh-process/zh-process.md"
rm -rf "$T/vault/course/zh-process"
expect "process words in the body are not scanned" 0 -- $PY "$BIN/check.py" vault --root "$T/vault" --new "$T/vault/course/body-words/body-words.md"
rm -rf "$T/vault/course/body-words"
rm -rf "$T/vault/course/no-title" "$T/vault/course/frontmatter" "$T/vault/course/wrong-line2" "$T/vault/course/process"
rm "$T/vault/course/第1课/第1课.md"
expect "a deleted note is caught by the file count" 1 -- $PY "$BIN/check.py" vault --root "$T/vault" --new "$T/vault/course/第3课/第3课.md" --before-count 4 --hold "$T/vhold" --hold-before 0
echo x > "$T/vhold/moved.md"
expect "a move to holding is allowed" 0 -- $PY "$BIN/check.py" vault --root "$T/vault" --new "$T/vault/course/第3课/第3课.md" --before-count 3 --hold "$T/vhold" --hold-before 0

mkdir -p "$T/fmv/c/a" "$T/fmv/c/b" "$T/fmv/c/n"
printf -- '---\nsource: x\n---\n# A\nx · 1\n\nbody\n' > "$T/fmv/c/a/a.md"
printf -- '---\nsource: x\n---\n# B\nx · 2\n\nbody\n' > "$T/fmv/c/b/b.md"
printf -- '---\nsource: x\n---\n# N\nx · 3\n\nbody\n' > "$T/fmv/c/n/n.md"
expect "frontmatter allowed when siblings have it" 0 -- $PY "$BIN/check.py" vault --root "$T/fmv" --new "$T/fmv/c/n/n.md"
expect "frontmatter forced off by --frontmatter forbid" 1 -- $PY "$BIN/check.py" vault --root "$T/fmv" --new "$T/fmv/c/n/n.md" --frontmatter forbid
mkdir -p "$T/nc/A/1" "$T/nc/B/1" "$T/nc/B/2" "$T/nc/C/1"
printf '# A1\nA · 第1课\n\n正文。\n' > "$T/nc/A/1/1.md"
printf '# B1\nB · 第1课\n\n正文。\n' > "$T/nc/B/1/1.md"
printf '# B2\nA · 第2课\n\n正文。\n' > "$T/nc/B/2/2.md"
printf '# C1\n\n正文。\n' > "$T/nc/C/1/1.md"
expect "line 2 must copy its own course, not another" 1 -- $PY "$BIN/check.py" vault --root "$T/nc" --new "$T/nc/B/2/2.md"
expect "first note of a new course: empty line 2 fails" 1 -- $PY "$BIN/check.py" vault --root "$T/nc" --new "$T/nc/C/1/1.md"
printf '# C1\nC · 第1课\n\n正文。\n' > "$T/nc/C/1/1.md"
expect "first note of a new course: '<x> · <y>' passes" 0 -- $PY "$BIN/check.py" vault --root "$T/nc" --new "$T/nc/C/1/1.md"
grep -q -- "--frontmatter" <(sed -n 1,15p "$BIN/check.py") && ok "check docstring lists --frontmatter" || bad "check docstring"

echo "== Skill text"
SK="$HERE/../SKILL.md"
grep -q "extract.py FILE OUT.txt --lang" "$SK" && ok "document route passes --lang" || bad "document route has no --lang"
grep -q "learning-coach" "$SK" && grep -q "until the owner says yes" "$SK" && ok "report offers learning-coach and waits" || bad "learning-coach handoff"
grep -qi "web page" "$SK" && ok "web pages have a route" || bad "no web page route"
! grep -nE "[Gg]ate [0-9]" "$SK" >/dev/null && ok "no gate numbers" || bad "gate referred to by number"
! grep -n "98%" "$HERE/../references/cleaning.md" >/dev/null && ok "no verbatim percentage" || bad "stale verbatim percentage"

echo "== Portability"
expect "dedupe plan without a holding folder exits 2" 2 -- $PY "$BIN/dedupe.py" plan "$T/dd" --out "$T/p2.json"
! grep -rn "/Users/" "$HERE/../SKILL.md" "$HERE/../references" "$BIN" --include='*' -I >"$T/paths" 2>&1 && ok "no personal paths shipped" || bad "personal path found: $(head -1 "$T/paths")"

echo
echo "passed $passes, failed $fails"
[[ $fails -eq 0 ]]
