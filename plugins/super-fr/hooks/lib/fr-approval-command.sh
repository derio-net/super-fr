#!/bin/bash
# The approval guard's matcher and its session reads (spec 2026-12-batch-only-operator-approves
# R9), shared by fr-approval-guard.sh and hermes/fr-approval-guard.sh. Sourced after
# fr-isolation-decision.sh: jq and git only through its resolvers.
#
#   fr_approval_match <command>
#     prints what the command runs that R9 refuses (`gh pr merge`, `gh pr edit --add-label
#     approved-fr`, `gh api PUT repos/o/r/pulls/5/merge`, ...) and returns 0; returns 1 when
#     it runs none of it.
#   fr_approval_run_workspace <session-id> <directory>
#     prints what makes the session, sitting in <directory>, work on an fr run and returns 0;
#     returns 1 when nothing does, or its state cannot be read (Claude Code).
#   fr_approval_refusal <matched> <why>
#     prints the refusal both bash hooks write; approval.ts `approvalRefusal` is the same text.
#
# The matcher takes three steps:
#   script  drops the body of each here-document, unless a shell reads it;
#   scan    walks the quotes once and cuts the text into simple commands. White space inside
#           quotes is hidden (\001, \002), so quoted text stays one word. `$(` and a backtick
#           open a command of their own, also inside double quotes;
#   judge   finds the command word past assignments and wrappers. It queues the argument of
#           `sh -c`, `eval`, `fr isolation exec` and `fr hosts run` as a text of its own, and
#           gives a `gh`'s words to a short list of patterns.
# packages/fr-harness-core/src/approval.ts is the same algorithm, function for function, and
# tests/fixtures/approval-commands.json holds the commands both must answer alike.
#
# The program is POSIX awk (macOS's, mawk and gawk alike). It holds no single quote, so it is one
# shell word: "\047" is the quote character.

_FR_APPROVAL_AWK='
function hide(c) { return c == " " ? "\001" : c == "\t" ? "\002" : c }
function show(w) { gsub("\001", " ", w); gsub("\002", "\t", w); return w }
function hit(what) { if (FOUND == "") FOUND = what }
function named(t, re,    m) {  # the word that ends the first match of re in t
  if (!match(t, re)) return ""
  m = substr(t, RSTART, RLENGTH - 1); sub(/.*[ =,]/, "", m); sub(/^-l/, "", m)
  return m
}
function script(s,    n, i, j, L, out, doc, line) {  # s without the documents no shell reads
  n = split(s, L, "\n"); out = ""
  for (i = 1; i <= n; i++) {
    out = out L[i] "\n"
    if (!match(L[i], /<<-? *["\047\\]?[A-Za-z_][A-Za-z0-9_-]*/)) continue
    doc = substr(L[i], RSTART, RLENGTH); sub(/^<<-? *["\047\\]?/, "", doc)
    if (L[i] ~ STDIN || substr(L[i], RSTART) ~ PIPED) continue
    for (j = i + 1; j <= n; j++) { line = L[j]; sub(/^\t+/, "", line); if (line == doc) break }
    if (j <= n) i = j
  }
  gsub(/\\\n/, "", out)
  return out
}
function char(i) {  # character i of TEXT, read by the block: one substr of a long text costs its length
  if (!BLOCK || i < BLOCK || i >= BLOCK + 512) { BLOCK = i; CHARS = substr(TEXT, i, 512) }
  return substr(CHARS, i - BLOCK + 1, 1)
}
function scan(s,    n, i, c, p, d, B, Q, K) {  # B: the command open at each depth of $( and `
  TEXT = s; BLOCK = 0; n = length(s); d = 0; B[0] = Q[0] = K[0] = p = ""
  for (i = 1; i <= n; i++) {
    c = char(i)
    if (Q[d] == "\047") { if (c == "\047") Q[d] = ""; else B[d] = B[d] hide(c) }
    else if (c == "\\") { i++; B[d] = B[d] hide(char(i)); c = "" }
    else if (c == "`" ? K[d] != "`" : c == "(" && (Q[d] == "" || p == "$")) { d++; B[d] = Q[d] = ""; K[d] = c }
    else if (Q[d] == "\"") { if (c == "\"") Q[d] = ""; else B[d] = B[d] hide(c) }
    else if (d > 0 && c == (K[d] == "(" ? ")" : "`")) { judge(B[d]); d--; B[d] = B[d] "\001" }
    else if (c == "\"" || c == "\047") Q[d] = c
    else if (c == "#" && B[d] ~ /(^|[ \t])$/) { while (i < n && char(i + 1) != "\n") i++ }
    else if (c ~ /[\n;&|)]/) { judge(B[d]); B[d] = "" }
    else B[d] = B[d] c
    p = c
  }
  while (d >= 0) judge(B[d--])
}
function judge(cmd,    W, n, i, w, wrapped, alone, t) {
  n = split(cmd, W, /[ \t]+/)
  for (i = 1; i <= n; i++) {
    w = W[i]; sub(/^.*\//, "", w)
    if (W[i] == "" || W[i] ~ /^[A-Za-z_][A-Za-z0-9_]*=/ || w ~ /^(if|then|elif|else|do|while|until|!|[{])$/) continue
    if (w ~ /^(env|command|exec|nohup|time|timeout|sudo|xargs)$/) wrapped = 1
    else if (w == "uv" && W[i + 1] == "run") { wrapped = 1; i++ }
    else if (w == "fr" && (W[i + 1] == "isolation" && W[i + 2] == "exec" || W[i + 1] == "hosts" && W[i + 2] == "run")) { wrapped = alone = 1; i += 2 }
    else if (wrapped && W[i] ~ /^(-[Iu]|--project|--repo|--branch|--cpus|--wait)$/) i++
    else if (!wrapped || W[i] !~ /^(-|[0-9.]+[smh]?$)/) break
  }
  if (alone && W[i] ~ /[\001\002]/) QUEUE[++QUEUED] = show(W[i])
  else if (w == "eval") { t = ""; while (++i <= n) t = t " " show(W[i]); QUEUE[++QUEUED] = t }
  else if (w ~ /^(sh|bash|zsh)$/) {
    while (++i < n && W[i] ~ /^([-+]|pipefail$)/) if (W[i] ~ /^-[a-z]*c[a-z]*$/) { QUEUE[++QUEUED] = show(W[i + 1]); break }
  } else if (w == "gh") {
    t = " "; while (++i <= n) t = t W[i] " "
    gsub(/[\001\002]/, "", t); gsub(/ (-R|--repo)[ =][^ ]+/, "", t)
    if (t !~ / (--help|-h) /) gh(tolower(t))
  }
}
function gh(t,    l, m, a) {
  split(t, a, " ")
  if (t ~ /^ pr merge / && t !~ / --disable-auto /) hit("gh pr merge")
  if (t ~ /^ pr ready / && t !~ / --undo /) hit("gh pr ready")
  if (t ~ /^ (pr|issue) edit /) {
    if ((l = named(t, " --add-label[ =]([^ ]*,)?" ADDED "[ ,]")) != "") hit("gh " a[1] " edit --add-label " l)
    gsub(/gate:[^ ,]*-passed/, "", t)
    if ((l = named(t, " --remove-label[ =]([^ ]*,)?gate:[^ ,]+[ ,]")) != "") hit("gh " a[1] " edit --remove-label " l)
  }
  if (t ~ /^ (pr|issue) (create|new) /) {
    if ((l = named(t, " (--label[ =]|-l[ =]?)([^ ]*,)?" ADDED "[ ,]")) != "") hit("gh " a[1] " create --label " l)
  }
  if (t ~ /^ label (delete|edit) / || (t ~ /^ label create / && t ~ / (--force|-f) /)) {
    if ((l = named(t, " (" ADDED "|gate:[^ ]+) ")) != "") hit("gh label " a[2] " " l)
  }
  if (t !~ /^ api /) return
  if (t ~ / \/?graphql /) {
    if (match(ALL, MUTATION) || (ALL ~ /labelIds/ && match(ALL, /update(PullRequest|Issue)/)))
      hit("gh api graphql " substr(ALL, RSTART, RLENGTH))
    return
  }
  m = t ~ / (-f|--field|--raw-field|--input)/ ? "post" : "get"
  if (match(t, / (-x ?|--method[ =])[a-z]+ /)) { m = substr(t, RSTART, RLENGTH - 1); sub(/^ (-x ?|--method[ =])/, "", m) }
  if (m == "get") return
  gsub(/%3a/, ":", t); m = "gh api " toupper(m)
  if (match(t, / [^ =]*\/pulls\/[^ \/]*\/merge /)) hit(m substr(t, RSTART, RLENGTH - 1))
  if (!match(t, / [^ =]*\/issues\/[^ \/]*\/labels(\/[^ ]*)? /)) return
  l = substr(t, RSTART, RLENGTH - 1)
  if (l ~ /\/labels\/./) { if (m ~ /DELETE$/ && l ~ /\/labels\/gate:/ && l !~ /-passed$/) hit(m l) }
  else if (m !~ /POST$/ || tolower(ALL) ~ ADDED) hit(m l)
}
BEGIN {
  STDIN = "(^|[ /;&|(])(sh|bash|zsh)( +-[^ ]+| +pipefail)*( +-s .*)? *<<"
  PIPED = "[|] *([^ ]*/)?(sh|bash|zsh)( +-[^ ]+)* *($|[;&|)])"
  ADDED = "((pre)?approved-fr|fr-queue:release|gate:[^ ,]*-passed)"
  MUTATION = "((merge|enqueue)PullRequest|enablePullRequestAutoMerge|markPullRequestReadyForReview|(add|remove|clear)Labels(To|From)Labelable)"
  ALL = QUEUE[1] = ENVIRON["FR_APPROVAL_CMD"]
  QUEUED = 1
  for (NEXT = 1; NEXT <= QUEUED && FOUND == ""; NEXT++) scan(script(QUEUE[NEXT]))
  if (FOUND != "") print FOUND
}
'

# Every refused form names `gh`, so a command without it costs no awk.
fr_approval_match() {
  case "$1" in *gh*) ;; *) return 1 ;; esac
  _fr_approval_out=$(FR_APPROVAL_CMD="$1" LC_ALL=C awk "$_FR_APPROVAL_AWK" </dev/null 2>/dev/null) || return 1
  [ -n "$_fr_approval_out" ] || return 1
  printf '%s\n' "$_fr_approval_out"
}

# The session works on a run while it is bound to a workspace that still exists, holds a live
# pipeline sentinel, or sits in a valid fr workspace. A sentinel that lists workspaces is live
# while one of them exists; one that lists none is armed. approval.ts `runWorkspace` reads the
# same.
fr_approval_run_workspace() {
  if _fr_where=$(fr_bound_worktree "$1"); then
    # shellcheck disable=SC2016 # the backticks are text
    printf 'bound to workspace %s; once that work is over, `fr isolation detach --session %s` unbinds it\n' "$_fr_where" "$1"
    return 0
  fi
  _fr_live_pipeline "$1" && return 0
  [ -n "$2" ] || return 1
  fr_git_resolve || return 1
  fr_isolation_marker_valid "$2" || return 1
  printf 'it sits in workspace %s\n' "$(_fr_toplevel_of "$2")"
}

# Prints that the session's pipeline is live and what ends it, naming the first workspace its
# sentinel lists that exists, or its repo when it lists none; non-zero when it has none live.
_fr_live_pipeline() {
  _fr_file=$(fr_sentinel_of "$1") || return 1
  _fr_root=$(fr_jq -r 'if type == "object" then (.repo_root | strings) else empty end' "$_fr_file" 2>/dev/null) || return 1
  [ -n "$_fr_root" ] || return 1
  _fr_listed=$(fr_jq -r '.workspaces | arrays | .[] | strings' "$_fr_file" 2>/dev/null) || _fr_listed=""
  if [ -z "$_fr_listed" ]; then
    printf 'its fr pipeline is live in %s and lists no workspace; a new session works on no run\n' "$_fr_root"
    return 0
  fi
  while IFS= read -r _fr_entry; do
    if [ -n "$_fr_entry" ] && [ -d "$HOME/.cache/fr/$_fr_entry" ]; then
      printf "its fr pipeline is live in %s; a new session works on no run, and \`fr isolation down --branch <branch>\` only for a workspace that is this session's own and whose work is over\\n" "$HOME/.cache/fr/$_fr_entry"
      return 0
    fi
  done <<EOF
$_fr_listed
EOF
  return 1
}

fr_approval_refusal() {
  printf '%s\n' "fr-approval-guard: this session works on an fr run ($2), so it may not run \`$1\`. Merging a PR, marking one ready, adding approved-fr, preapproved-fr or a gate's pass label, and removing a gate's label are the operator's, or a session's outside the run: ask the operator."
}
