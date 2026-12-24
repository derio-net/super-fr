# Review stamps in their own files

One agentic phase: the check, this repo's pages and the texts only make sense together. The
order inside it is the pure parser, the git reads and the rule, the output, the pages, the
scenario, the texts.

What to watch:

- The check must not become weaker. Each way an old stamp could pass (untouched, renamed, copied)
  has a test of its own.
- `ci.yml`'s queue job runs `fr docs check` without `--base` over several pull requests at once.
  It must not report `mixed-stamps` there.
- Use `uv run fr` in this worktree: the installed fr 11.4 calls a page without `reviewed:` bad.
