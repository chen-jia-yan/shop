---
applyTo: "**"
---
## Token efficiency (no automatic output compression on this machine)
Tool outputs are NOT compressed automatically here, so keep them small yourself.

Long command output:
- For commands that may print a lot (test suites, builds, installs, logs, large searches), redirect to a file and read only what you need:
  - PowerShell: `<command> *> "$env:TEMP\copilot-out.log"; Get-Content "$env:TEMP\copilot-out.log" -Tail 60`
  - Error lines only: `Select-String -Path "$env:TEMP\copilot-out.log" -Pattern 'error|fail|exception|warn' | Select-Object -First 40`
  - cmd: `<command> > "%TEMP%\copilot-out.log" 2>&1` then read the tail or search it the same way.
- If the short view is not enough, read more of that file in ranges instead of re-running the command.
- Use quiet flags: `npm --silent` or `--loglevel=error`, `pip -q`, `mvn -q`, `gradle -q`, `dotnet build -v q`, `git --no-pager log -n 20 --oneline`, `git diff --stat` before a full diff.
- Limit searches: list matching files first (`rg -l`, `Select-String ... | Select-Object -Unique Path`), cap results (`rg -m 20`, `Select-Object -First 40`).
- Run the specific failing test before the full suite.

Reading code:
- Find code with grep/glob first, then view only the relevant line ranges. If the range is not enough, view more — never guess about code you have not seen.
- Do not view whole large files, lockfiles, generated/vendor/build output, minified or binary files, or list directories recursively unless needed.
- Do not re-read a file you already viewed unless it changed.

Editing and replies:
- Edit with minimal changes; do not rewrite whole files or make unrelated refactors.
- Replies: concise. Do not restate the task, repeat unchanged code, or write long summaries of what you did.
- If the task is ambiguous, ask one short question instead of exploring broadly.
