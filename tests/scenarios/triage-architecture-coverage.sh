#!/usr/bin/env bash
# Rows architecture-residual, architecture-definition-changes, architecture-source-dates and
# triage-authored-dates (spec 2026-12-batch-origins-freshness R8-R17): the installed fr renders
# Architecture over a small git repository and fixture state. Other breaks its open issues down
# by theme and the files no subsystem matches down by directory, the summary gives the share of
# lines a subsystem covers and the size table an Other row. The first render records the
# definitions; a glob change records what it moved at one commit; more growth leaves that entry
# as it was; a change no render can measure is not recorded, and the page says so, until one
# can. The source line dates the forge facts, the code measurement, the definitions and the
# render. A fragment shows its authored date; Architecture names a missing one, History does not.
# Fixture, by hand: the code repo's tag `then` holds core/a.py 3, cli/main.py 5, README.md 2 and
# docs/guide.md 4 lines; HEAD adds 3 lines to core/a.py, core/b.py 2, shared/both.py 7 (matched by
# both subsystems) and deep/a/b/c/d/e/f.txt 3: 29 lines, 20 in a subsystem (69%), Other 9 lines in
# docs, deep/a/b/c/d and the repo root. Facts are fixtures/cancelled-terminal-facts.json given
# issues 5-8; the judgements are written here. Nothing reaches a forge.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
state="$tmp/state"
code="$tmp/code"
mkdir "$state" "$code"
scope=(--repo example-org/widgets --dir "$state")

lines() { mkdir -p "$(dirname "$code/$1")"; : > "$code/$1"; for ((n = 0; n < $2; n++)); do echo "row $n" >> "$code/$1"; done; }
commit() { { git -C "$code" add -A && git -C "$code" commit -q -m "$1"; } || fail "commit $1"; }
git -C "$code" init -q --initial-branch=main
git -C "$code" config commit.gpgsign false
lines core/a.py 3; lines cli/main.py 5; lines README.md 2; lines docs/guide.md 4
commit "then"
git -C "$code" tag "then"
lines core/a.py 6; lines core/b.py 2; lines shared/both.py 7; lines deep/a/b/c/d/e/f.txt 3
commit now
head="$(git -C "$code" rev-parse --short HEAD)"

jq '.issues += [range(5; 9) as $n | .issues[0] | .number = $n | .title = "member \($n)"
      | .url = "https://github.com/example-org/widgets/issues/\($n)"]
    | .issues |= map(.state = "open")' \
  "$here/fixtures/cancelled-terminal-facts.json" > "$state/facts.json"
cat > "$state/judgements.yaml" <<'YAML'
schema: 14
ranked_at: 2026-10-11
tiers: [{n: 1, title: Now}]
issues:
  "widgets#1": {tier: 1, theme: engine}
  "widgets#2": {tier: 1, theme: docs}
  "widgets#3": {tier: 1, theme: docs}
  "widgets#4": {tier: 1, theme: ops}
  "widgets#5": {tier: 1}
YAML
define() {
  cat > "$state/subsystems.yaml" <<YAML
subsystems:
  - {name: core, path: ["core/**", "shared/**"$1], then_ref: then, themes: [engine]}
  - {name: cli, path: ["cli/*.py", "shared/*"$2], then_ref: then, themes: [cli]}
YAML
}
mkdir "$state/architecture" "$state/history"
cat > "$state/architecture/manifest.yaml" <<'YAML'
sections:
  - summary
  - subsystems
  - size-table
  - definition-changes
  - {fragment: how.html, authored: 2026-12-11}
  - why.html
  - fold: Notes
    entries:
      - {fragment: note.html, authored: 2026-12-20}
YAML
cat > "$state/history/manifest.yaml" <<'YAML'
sections:
  - {fragment: how.html, authored: 2026-12-11}
  - why.html
YAML
for d in architecture history; do
  for f in how why note; do echo "<p>${f} fragment</p>" > "$state/$d/$f.html"; done
done

render() {
  run_fr out triage architecture render "${scope[@]}" --checkout "$1"; require_exit 0 "$out"
  page="$(cat "$state/architecture.html")"
}
entries() { find "$state/definitions" -name '*.json' 2>/dev/null | wc -l | tr -d ' '; }
section() { grep -o '<section id="definition-changes">.*' "$state/architecture.html" | sed 's|</section>.*||'; }
sources() {
  grep -o '<p class="sources">.*</p>' "$state/architecture.html" | grep -o '<span class="source">[a-z ]*' \
    | sed 's/<span class="source">//; s/ $//' | tr '\n' ',' | sed 's/,$//'
}

# architecture-definition-changes: the first render records the definitions alone.
define "" ""
render "$code"
[ "$(entries)" = 1 ] || fail "the first render wrote $(entries) entries"
first="$(find "$state/definitions" -name '*.json')"
jq -e 'has("effect") | not' "$first" >/dev/null || fail "the first entry holds an effect"
expect_grep 'No change since then: 2 subsystems as first recorded' "$(section)" "a baseline-only record says so"
expect_grep 'earlier changes are not known' "$(section)" "the record says since when"

# architecture-source-dates: forge facts, code measured, definitions and rendered, each dated.
[ "$(sources)" = "forge facts,code measured,definitions,rendered" ] || fail "the sources are '$(sources)'"
expect_grep '<span class="source">code measured <time datetime="[0-9T:-]+Z">' "$page" "the measurement is dated"
expect_grep '<span class="source">definitions <time datetime="[0-9T:-]+Z">' "$page" "the definitions are dated"

# architecture-residual: Other's issues by theme, its files by directory, coverage, Other row.
other="$(grep -o '<article class="subsystem other".*</article>' "$state/architecture.html" | sed 's|</article>.*||')"
for t in docs:2 ops:1 not-judged:3 no-theme:1; do
  expect_grep "id=\"other-theme-${t%%:*}\" data-theme=\"[^\"]*\" data-remember><summary>[^<]*<span class=\"count\">${t##*:}</span>" "$other" "the $t group"
done
expect_grep '<li data-dir="docs"><code>docs</code><span class="v">1 file · 4 lines</span></li><li data-dir="deep/a/b/c/d">.*<li data-dir="\(repo root\)">' "$other" "the unmatched files by directory, most lines first"
expect_grep 'data-figure="in a subsystem"><b>69%</b>' "$page" "the coverage figure"
expect_grep '<tr data-subsystem="Other"><td>Other</td><td class="n">2</td><td class="n">3</td><td class="n">6</td><td class="n">9</td><td class="n">\+3</td>' "$page" "the size table's Other row"
expect_grep 'Change compares two commits under one set of definitions' "$page" "the size table says a redefinition is never growth"

# architecture-definition-changes: a glob change records what it moved, at the named commit.
define ', "docs/**"' ""
render "$code"
[ "$(entries)" = 2 ] || fail "the glob change wrote $(( $(entries) - 1 )) entries"
expect_grep "<code>HEAD@$head</code>" "$(section)" "the entry names its commit"
expect_grep '<tr data-name="core"><td>core</td><td class="n">3</td><td class="n">4</td><td class="n">15</td><td class="n">19</td><td class="n">\+4</td></tr>' "$(section)" "core gained docs/guide.md by redefinition"
expect_grep '<tr data-name="Other"><td>Other</td><td class="n">3</td><td class="n">2</td><td class="n">9</td><td class="n">5</td><td class="n">-4</td></tr>' "$(section)" "Other lost it"
before="$(cat "$state"/definitions/*.json | shasum)"

# second-change-keeps-first: more growth leaves every entry and its figures as recorded.
lines docs/more.md 10
commit growth
render "$code"
[ "$(cat "$state"/definitions/*.json | shasum)" = "$before" ] || fail "growth changed an entry"
expect_grep '<td class="n">19</td>' "$(section)" "the entry still shows the lines it recorded"
expect_grep '<tr data-subsystem="core"><td>core</td><td class="n">2</td><td class="n">5</td><td class="n">7</td><td class="n">29</td><td class="n">\+22</td>' "$page" "the size table shows today's growth"

# definition-change-not-measured: no clone, no record, and the page says so.
mkdir "$tmp/no-clone"
define ', "docs/**"' ', "README.md"'
render "$tmp/no-clone"
[ "$(entries)" = 2 ] || fail "an unmeasured change was recorded"
expect_grep 'the effect is not measured yet' "$page" "the page says the change is not measured"
expect_grep '<span class="source">definitions not recorded yet</span>' "$page" "the definitions are not recorded yet"
expect_grep '<span class="source">code measured never</span>' "$page" "nothing was measured"
render "$code"
[ "$(entries)" = 3 ] || fail "the next measurable render did not record the change"
refuse_grep 'the effect is not measured yet' "$page" "the change is recorded now"

# A duplicate name is refused by the file's name, and nothing is recorded.
cp "$state/subsystems.yaml" "$tmp/kept.yaml"
printf 'subsystems:\n  - {name: a, path: [a], then_ref: then}\n  - {name: a, path: [b], then_ref: then}\n' > "$state/subsystems.yaml"
run_fr out triage architecture render "${scope[@]}" --checkout "$code"; require_exit 2 "$out"
expect_grep 'subsystems.yaml: two subsystems are named a' "$out" "the refusal names the file"
cp "$tmp/kept.yaml" "$state/subsystems.yaml"

# triage-authored-dates: dated fragments, a dated fold member, and the undated one named on
# Architecture only.
expect_grep '<section class="fragment" data-fragment="how.html"><p class="meta authored">Authored <time datetime="2026-12-11">2026-12-11</time></p>' "$page" "the dated fragment"
expect_grep '<section class="fragment" data-fragment="why.html"><p class="meta authored" data-undated>Authorship date not recorded</p>' "$page" "Architecture names the missing date"
expect_grep '<details id="fragment-notes" class="fold"><summary><h2>Notes</h2> <span class="count">1</span></summary><section class="fragment" data-fragment="note.html"><p class="meta authored">Authored <time datetime="2026-12-20">' "$page" "the fold member's date"
run_fr out triage history render "${scope[@]}"; require_exit 0 "$out"
history="$(cat "$state/history.html")"
expect_grep 'data-fragment="how.html"><p class="meta authored">Authored <time datetime="2026-12-11">' "$history" "History shows the date too"
expect_grep '<section class="fragment" data-fragment="why.html"><div class="scroll">' "$history" "History says nothing of a missing date"

echo "ok: triage-architecture-coverage"
