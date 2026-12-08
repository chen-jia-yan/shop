<!-- token-saver:start -->
## Token efficiency
- Find code with grep/glob first, then view only the relevant line ranges. If the range is not enough, view more — never guess about code you have not seen.
- Do not view whole large files, lockfiles, generated/vendor/build output, or list directories recursively unless needed.
- Do not re-read a file you already viewed unless it changed.
- Keep command output small: use quiet/concise flags, `git log -n 20 --oneline`, `git diff --stat` before full diffs, and run the specific failing test before the full suite.
- Edit with minimal changes; do not rewrite whole files or make unrelated refactors.
- Replies: concise. Do not restate the task, repeat unchanged code, or write long summaries of what you did.
- If the task is ambiguous, ask one short question instead of exploring broadly.
<!-- token-saver:end -->
