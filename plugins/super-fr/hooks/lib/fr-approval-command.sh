#!/bin/bash
# The approval guard's matcher and its session reads (spec 2026-12-batch-only-operator-approves
# R9), shared by fr-approval-guard.sh and hermes/fr-approval-guard.sh. Sourced after
# fr-isolation-decision.sh: jq and git only through its resolvers.
#
#   fr_approval_match <command>
#     prints what the command runs that R9 refuses (`gh pr merge`, `gh pr edit --add-label
#     approved-fr`, `gh api PUT repos/o/r/pulls/5/merge`, ...) and returns 0; returns 1 when
#     it runs none of it.
#   fr_approval_run_workspace <session-id>
#     prints where the session works on an fr run and returns 0; returns 1 when it does not, or
#     its state cannot be read (Claude Code).
#   fr_approval_refusal <matched> <where>
#     prints the refusal both bash hooks write; approval.ts `approvalRefusal` is the same text.
#
# It judges a `gh` (also by its full path) that stands where a command starts: at the start of a
# line, after a separator, an opening bracket or `--`, behind environment assignments and words
# such as `env`, `command` or `xargs`, and as the first word of a quoted command given to `sh -c`
# or `fr isolation exec --`. A quoted word is one word, so a search for the text or a commit
# message that holds it passes, and a heredoc's body is judged only when a shell in its pipeline
# reads it. packages/fr-harness-core/src/approval.ts is the same lexer, rule for rule, and
# tests/fixtures/approval-commands.json holds the commands both must answer alike.
#
# The lexer is POSIX awk (macOS's, mawk and gawk alike); the program holds no single quote, so
# it is one shell word: "\047" is the quote character.

_FR_APPROVAL_AWK='
function lx_endword(W, NW) {
  if (LX_in) {
    if (LX_hd) { LX_np++; LX_PC[LX_np] = LX_c; LX_PD[LX_np] = LX_w; LX_PS[LX_np] = (LX_hd == 2) }
    else if (!LX_redir) { W[LX_c, NW[LX_c]] = LX_w; NW[LX_c]++ }
    LX_hd = 0; LX_redir = 0
  }
  LX_w = ""; LX_in = 0
}
function lx_endcmd(W, NW, SEP, NB, sep) {
  lx_endword(W, NW)
  SEP[LX_c] = sep
  LX_c++; NW[LX_c] = 0; NB[LX_c] = 0; SEP[LX_c] = ""
}
function ap_lex(s, W, NW, SEP, B, NB,    n, i, c, d, e, p, body, line, q) {
  LX_c = 0; NW[0] = 0; NB[0] = 0; SEP[0] = ""
  LX_w = ""; LX_in = 0; LX_redir = 0; LX_hd = 0; LX_np = 0
  q = "\047"
  n = length(s); i = 1
  while (i <= n) {
    c = substr(s, i, 1); d = substr(s, i + 1, 1)
    if (c == " " || c == "\t") { lx_endword(W, NW); i++ }
    else if (c == "\n") {
      lx_endcmd(W, NW, SEP, NB, "\n"); i++
      for (p = 1; p <= LX_np; p++) {
        body = ""
        while (i <= n) {
          e = i
          while (e <= n && substr(s, e, 1) != "\n") e++
          line = substr(s, i, e - i); i = e + 1
          if (LX_PS[p]) sub(/^\t+/, "", line)
          if (line == LX_PD[p]) break
          body = body line "\n"
        }
        B[LX_PC[p], NB[LX_PC[p]]] = body; NB[LX_PC[p]]++
      }
      LX_np = 0
    }
    else if (c == "\\") {
      if (d == "\n") i += 2
      else { if (i + 1 <= n) LX_w = LX_w d; LX_in = 1; i += 2 }
    }
    else if (c == q) {
      e = i + 1
      while (e <= n && substr(s, e, 1) != q) e++
      LX_w = LX_w substr(s, i + 1, e - i - 1); LX_in = 1; i = e + 1
    }
    else if (c == "\"") {
      i++
      while (i <= n && substr(s, i, 1) != "\"") {
        c = substr(s, i, 1); d = substr(s, i + 1, 1)
        if (c == "\\" && i + 1 <= n && index("$`\"\\\n", d) > 0) { if (d != "\n") LX_w = LX_w d; i += 2 }
        else { LX_w = LX_w c; i++ }
      }
      LX_in = 1; i++
    }
    else if (c == "$" && d == q) {
      i += 2
      while (i <= n && substr(s, i, 1) != q) {
        if (substr(s, i, 1) == "\\" && i + 1 <= n) { LX_w = LX_w substr(s, i + 1, 1); i += 2 }
        else { LX_w = LX_w substr(s, i, 1); i++ }
      }
      LX_in = 1; i++
    }
    else if (c == "$" && d == "(") { lx_endcmd(W, NW, SEP, NB, "$("); i += 2 }
    else if (c == "#" && !LX_in) { while (i <= n && substr(s, i, 1) != "\n") i++ }
    else if (c == ";") { lx_endcmd(W, NW, SEP, NB, ";"); i += (d == ";" || d == "&") ? 2 : 1 }
    else if (c == "&") {
      if (d == "&") { lx_endcmd(W, NW, SEP, NB, "&&"); i += 2 }
      else if (d == ">") { lx_endword(W, NW); LX_redir = 1; i += 2; if (substr(s, i, 1) == ">") i++ }
      else { lx_endcmd(W, NW, SEP, NB, "&"); i++ }
    }
    else if (c == "|") {
      if (d == "|") { lx_endcmd(W, NW, SEP, NB, "||"); i += 2 }
      else { lx_endcmd(W, NW, SEP, NB, "|"); i += (d == "&") ? 2 : 1 }
    }
    else if (c == "(" || c == ")" || c == "`") { lx_endcmd(W, NW, SEP, NB, c); i++ }
    else if (c == "<" || c == ">") {
      if (LX_in && LX_w ~ /^[0-9]+$/) { LX_w = ""; LX_in = 0 } else lx_endword(W, NW)
      if (d == "(") { lx_endcmd(W, NW, SEP, NB, "("); i += 2 }
      else if (substr(s, i, 3) == "<<<") { LX_redir = 1; i += 3 }
      else if (substr(s, i, 3) == "<<-") { LX_hd = 2; i += 3 }
      else if (substr(s, i, 2) == "<<") { LX_hd = 1; i += 2 }
      else { i++; while (i <= n && index("<>&|", substr(s, i, 1)) > 0) i++; LX_redir = 1 }
    }
    else { LX_w = LX_w c; LX_in = 1; i++ }
  }
  lx_endcmd(W, NW, SEP, NB, "")
  return LX_c + 1
}
function ap_base(w) { sub(/.*\//, "", w); return w }
function ap_head(W, c, i, n,    b) {
  while (1) {
    while (i < n && (W[c, i] ~ /^[A-Za-z_][A-Za-z0-9_]*\+?=/ || ((W[c, i]) in AP_RESERVED))) i++
    if (i >= n) return -1
    b = ap_base(W[c, i])
    if (b in AP_WRAP) {
      if (b == "command" && i + 1 < n && W[c, i + 1] ~ /^-[vV]/) return -1
      i++
      while (i < n && substr(W[c, i], 1, 1) == "-" && W[c, i] != "-") {
        if (W[c, i] == "--") { i++; break }
        i += ((b SUBSEP W[c, i]) in AP_WVAL) ? 2 : 1
      }
      if (b == "timeout" && i < n && W[c, i] ~ /^[0-9.]+[smhd]?$/) i++
      continue
    }
    if (b == "uv" && i + 1 < n && W[c, i + 1] == "run") {
      i += 2
      while (i < n && substr(W[c, i], 1, 1) == "-") i += ((W[c, i]) in AP_UVVAL) ? 2 : 1
      continue
    }
    return i
  }
}
function ap_shell_reader(W, c, n,    i, j) {
  i = ap_head(W, c, 0, n)
  if (i < 0 || !(ap_base(W[c, i]) in AP_SHELLS)) return 0
  for (j = i + 1; j < n; j++) if (substr(W[c, j], 1, 1) != "-" || W[c, j] ~ /^-[A-Za-z]*c[A-Za-z]*$/) return 0
  return 1
}
function ap_add(l) { return (l in AP_LABELS) || (l ~ /^gate:/ && l ~ /-passed$/) }
function ap_remove(l) { return l ~ /^gate:/ && l !~ /-passed$/ }
function ap_def(l) { return (l in AP_LABELS) || l ~ /^gate:/ }
function ap_flag(W, c, from, n, name1, name2, kind,    j, k, v, m, parts, l, t) {
  for (j = from; j < n; j++) {
    for (k = 1; k <= 2; k++) {
      t = (k == 1) ? name1 : name2
      if (t == "") continue
      if (W[c, j] == t && j + 1 < n) v = W[c, j + 1]
      else if (index(W[c, j], t "=") == 1) v = substr(W[c, j], length(t) + 2)
      else continue
      m = split(v, parts, ",")
      for (l = 1; l <= m; l++) {
        v = tolower(parts[l]); gsub(/^[ \t\n\r]+|[ \t\n\r]+$/, "", v)
        if (kind == "add" ? ap_add(v) : ap_remove(v)) return v
      }
    }
  }
  return ""
}
function ap_api(W, c, from, n,    j, a, method, route, input, nf, F, text, k, m, M, name, matched) {
  method = ""; route = ""; input = 0; nf = 0
  j = from
  while (j < n) {
    a = W[c, j]
    if (a == "-X" || a == "--method") { method = (j + 1 < n) ? W[c, j + 1] : ""; j += 2 }
    else if (index(a, "--method=") == 1) { method = substr(a, 10); j++ }
    else if (index(a, "-X") == 1) { method = substr(a, 3); j++ }
    else if (a in AP_FIELDS) { F[nf++] = (j + 1 < n) ? W[c, j + 1] : ""; j += 2 }
    else if (index(a, "--field=") == 1 || index(a, "--raw-field=") == 1) { F[nf++] = substr(a, index(a, "=") + 1); j++ }
    else if (a ~ /^-[fF]./) { F[nf++] = substr(a, 3); j++ }
    else if (a == "--input") { input = 1; j += 2 }
    else if (a in AP_APIVAL) j += 2
    else { if (substr(a, 1, 1) != "-" && route == "") route = a; j++ }
  }
  method = toupper(method)
  if (method == "") method = (nf > 0 || input) ? "POST" : "GET"
  sub(/^[A-Za-z]+:\/\/[^\/]*/, "", route); sub(/^\/+/, "", route); sub(/\?.*$/, "", route)
  route = tolower(route); gsub(/%3a/, ":", route)
  if (route == "graphql") {
    text = ""
    for (j = from; j < n; j++) text = text (j > from ? " " : "") W[c, j]
    m = split(AP_ALWAYS, M, " ")
    for (k = 1; k <= m; k++) if (index(text, M[k]) > 0) return "gh api graphql " M[k]
    if (index(text, "labelIds") > 0) {
      m = split(AP_LABELMUT, M, " ")
      for (k = 1; k <= m; k++) if (index(text, M[k]) > 0) return "gh api graphql " M[k]
    }
    return ""
  }
  if (method == "GET" || method == "HEAD") return ""
  matched = "gh api " method " " route
  if (route ~ /(^|\/)pulls\/[^\/]+\/merge$/) return matched
  if (route ~ /(^|\/)issues\/[^\/]+\/labels(\/.*)?$/) {
    name = route; sub(/^(.*\/)?issues\/[^\/]+\/labels\/?/, "", name)
    if (name != "") return (method == "DELETE" && ap_remove(name)) ? matched : ""
    if (method == "PUT" || method == "DELETE") return matched
    for (k = 0; k < nf; k++) {
      a = tolower(F[k])
      if (index(a, "approved-fr") > 0 || index(a, "fr-queue:release") > 0 || a ~ /gate:[a-z0-9@._-]*-passed/) return matched
    }
    return ""
  }
  if (route ~ /(^|\/)repos\/[^\/]+\/[^\/]+\/labels\/.+$/) {
    name = route; sub(/^(.*\/)?repos\/[^\/]+\/[^\/]+\/labels\//, "", name)
    return ((method == "PATCH" || method == "DELETE") && ap_def(name)) ? matched : ""
  }
  if (route ~ /(^|\/)(issues|pulls)\/[^\/]+$/) {
    for (k = 0; k < nf; k++) if (index(F[k], "labels") == 1) return matched
  }
  return ""
}
function ap_gh(W, c, from, n,    j, np, P, sub_, verb, l, at, x) {
  for (j = from; j < n; j++) if (W[c, j] == "--help" || W[c, j] == "-h") return ""
  np = 0; j = from
  while (j < n && np < 2) {
    if (W[c, j] == "-R" || W[c, j] == "--repo") j += 2
    else { if (substr(W[c, j], 1, 1) != "-") P[np++] = W[c, j]; j++ }
  }
  sub_ = (np > 0) ? P[0] : ""; verb = (np > 1) ? P[1] : ""
  if (sub_ == "pr" && verb == "merge") return "gh pr merge"
  if (sub_ == "pr" && verb == "ready") {
    for (j = from; j < n; j++) if (W[c, j] == "--undo" || index(W[c, j], "--undo=") == 1) return ""
    return "gh pr ready"
  }
  if ((sub_ == "pr" || sub_ == "issue") && verb == "edit") {
    l = ap_flag(W, c, from, n, "--add-label", "", "add")
    if (l != "") return "gh " sub_ " edit --add-label " l
    l = ap_flag(W, c, from, n, "--remove-label", "", "remove")
    if (l != "") return "gh " sub_ " edit --remove-label " l
    return ""
  }
  if ((sub_ == "pr" || sub_ == "issue") && verb == "create") {
    l = ap_flag(W, c, from, n, "--label", "-l", "add")
    return (l == "") ? "" : "gh " sub_ " create --label " l
  }
  if (sub_ == "label" && (verb == "delete" || verb == "edit")) {
    for (at = from; at < n && W[c, at] != verb; at++) ;
    for (j = at + 1; j < n; j++) { x = tolower(W[c, j]); if (ap_def(x)) return "gh label " verb " " x }
    return ""
  }
  if (sub_ == "api") {
    for (at = from; at < n && W[c, at] != "api"; at++) ;
    return ap_api(W, c, at + 1, n)
  }
  return ""
}
function ap_words(W, c, from, n, depth,    i, b, j, k) {
  i = ap_head(W, c, from, n)
  if (i < 0) return ""
  b = ap_base(W[c, i])
  if (b == "gh") return ap_gh(W, c, i + 1, n)
  if (b in AP_SHELLS) {
    for (j = i + 1; j < n && substr(W[c, j], 1, 1) == "-" && W[c, j] != "--"; j++)
      if (W[c, j] ~ /^-[A-Za-z]*c[A-Za-z]*$/) return (j + 1 < n) ? ap_judge(W[c, j + 1], depth + 1) : ""
    return ""
  }
  if (b == "fr" && i + 2 < n && W[c, i + 1] == "isolation" && W[c, i + 2] == "exec") {
    for (k = i + 3; k < n && W[c, k] != "--"; k++) ;
    if (k >= n) return ""
    return (n - k - 1 == 1) ? ap_judge(W[c, k + 1], depth + 1) : ap_words(W, c, k + 1, n, depth)
  }
  for (k = i + 1; k < n && W[c, k] != "--"; k++) ;
  return (k >= n) ? "" : ap_words(W, c, k + 1, n, depth)
}
function ap_judge(s, depth,    W, NW, SEP, B, NB, C, P, id, k, m, r, rd, bb) {
  if (depth > 4) return ""
  C = ap_lex(s, W, NW, SEP, B, NB)
  id = 0
  for (k = 0; k < C; k++) { P[k] = id; if (SEP[k] != "|") id++ }
  for (k = 0; k < C; k++) {
    r = ap_words(W, k, 0, NW[k], depth)
    if (r != "") return r
    if (NB[k] == 0) continue
    rd = 0
    for (m = 0; m < C; m++) if (P[m] == P[k] && ap_shell_reader(W, m, NW[m])) { rd = 1; break }
    if (!rd) continue
    for (bb = 0; bb < NB[k]; bb++) { r = ap_judge(B[k, bb], depth + 1); if (r != "") return r }
  }
  return ""
}
function ap_set(A, list,    m, k, X) { m = split(list, X, " "); for (k = 1; k <= m; k++) A[X[k]] = 1 }
function ap_wvals(b, list,    m, k, X) { m = split(list, X, " "); for (k = 1; k <= m; k++) AP_WVAL[b, X[k]] = 1 }
BEGIN {
  ap_set(AP_SHELLS, "sh bash zsh dash ksh")
  ap_set(AP_RESERVED, "if then elif else do while until ! {")
  ap_set(AP_WRAP, "env command builtin exec nohup time xargs sudo doas nice timeout stdbuf caffeinate")
  ap_wvals("env", "-u -C -S -P"); ap_wvals("exec", "-a")
  ap_wvals("xargs", "-I -L -n -P -s -d -E -a -J -R -S")
  ap_wvals("sudo", "-u -g -h -p -C -D -U -r -t"); ap_wvals("doas", "-u -C")
  ap_wvals("nice", "-n"); ap_wvals("timeout", "-s -k --signal --kill-after")
  ap_wvals("stdbuf", "-i -o -e"); ap_wvals("caffeinate", "-t -w")
  ap_set(AP_UVVAL, "--with --project --directory --python --package --extra --group --env-file -p")
  ap_set(AP_APIVAL, "-H --header -q --jq -t --template --hostname --cache -p --preview")
  ap_set(AP_FIELDS, "-f -F --field --raw-field")
  ap_set(AP_LABELS, "approved-fr preapproved-fr fr-queue:release")
  AP_ALWAYS = "mergePullRequest enqueuePullRequest enablePullRequestAutoMerge markPullRequestReadyForReview addLabelsToLabelable removeLabelsFromLabelable clearLabelsFromLabelable"
  AP_LABELMUT = "updatePullRequest updateIssue"
  r = ap_judge(ENVIRON["FR_APPROVAL_CMD"], 0)
  if (r != "") print r
  exit 0
}
'

# Every refused form needs one of these words in the command as written, so a command without
# them costs no awk. approval.ts asks the same.
fr_approval_match() {
  case "$1" in *gh*) ;; *) return 1 ;; esac
  case "$1" in
    *[Mm][Ee][Rr][Gg][Ee]* | *[Rr][Ee][Aa][Dd][Yy]* | *[Ll][Aa][Bb][Ee][Ll]* | *[Ee][Nn][Qq][Uu][Ee][Uu][Ee]* | *[Aa][Pp][Pp][Rr][Oo][Vv][Ee][Dd]* | *[Pp][Aa][Ss][Ss][Ee][Dd]* | *[Ff][Rr]-[Qq][Uu][Ee][Uu][Ee]*) ;;
    *) return 1 ;;
  esac
  _fr_approval_out=$(FR_APPROVAL_CMD="$1" awk "$_FR_APPROVAL_AWK" </dev/null 2>/dev/null) || return 1
  [ -n "$_fr_approval_out" ] || return 1
  printf '%s\n' "$_fr_approval_out"
}

# The session works on a run while it is bound to a workspace that still exists, or holds a
# pipeline sentinel with a repo: named by the binding, else by the first workspace the sentinel
# lists that exists, else by its repo. approval.ts `runWorkspace` reads the same.
fr_approval_run_workspace() {
  if _fr_where=$(fr_bound_worktree "$1"); then
    printf 'workspace %s\n' "$_fr_where"
    return 0
  fi
  _fr_where=$(fr_sentinel_of "$1") || return 1
  _fr_root=$(fr_jq -r 'if type == "object" then (.repo_root | strings) else empty end' "$_fr_where" 2>/dev/null) || return 1
  [ -n "$_fr_root" ] || return 1
  _fr_listed=$(fr_jq -r 'if type == "object" and (.workspaces | type) == "array" then .workspaces[] | strings else empty end' "$_fr_where" 2>/dev/null) || _fr_listed=""
  while IFS= read -r _fr_entry; do
    if [ -n "$_fr_entry" ] && [ -d "$HOME/.cache/fr/$_fr_entry" ]; then
      printf 'workspace %s\n' "$HOME/.cache/fr/$_fr_entry"
      return 0
    fi
  done <<EOF
$_fr_listed
EOF
  printf 'its fr pipeline in %s\n' "$_fr_root"
}

fr_approval_refusal() {
  printf '%s\n' "fr-approval-guard: this session works on an fr run ($2), so it may not run \`$1\`. Merging a PR, marking one ready, adding approved-fr, preapproved-fr or a gate's pass label, and removing a gate's label are the operator's, or a session's outside the run: ask the operator."
}
