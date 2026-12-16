---
name: commit
description: >-
  Inspects working-tree and staged changes, groups them into moderately sized,
  logical conventional commits, proposes the commit plan for confirmation, and
  executes the commits without Co-Authored-By trailers. Use when the user asks
  to commit changes, split diffs into clean commits, or run /commit.
---

# Commit

Split pending repository changes into moderately sized, logical, self-contained commits.

## Procedure

### 1. Inspect the working tree
Run:
- `git status --short --untracked-files=all`
- `git diff --stat`
- `git diff --cached --stat`
- `git log -n 10 --oneline` (match the repository's commit style and scope naming)

Read the relevant diffs (`git diff`, `git diff --cached`, and new untracked files) so groupings reflect real semantic boundaries rather than just filenames.

### 2. Filter out unintended files
Explicitly identify and exclude scratch/temp files, editor swap files (`*.swp`), secrets/credentials/env files, or unrelated WIP changes unless the user explicitly asks to include them.

### 3. Group into moderately sized, logical commits
- **One cohesive concern per commit:** a single feature, bug fix, refactor, or related config/docs update.
- **Target moderate size:** aim for roughly 1–6 related files or ~20–300 changed lines per commit when changes naturally split. Keep tightly coupled changes (e.g., code + its config/docs/wiring) together rather than creating noisy one-file micro-commits.
- **Clean ordering:** order commits so dependencies come first and every commit leaves the repository in a valid state.
- **Mixed files:** if a single file contains two clearly unrelated changes, note that hunk-level staging (`git add -p` or `git apply --cached`) will be used to split it.

### 4. Write commit messages
- Use Conventional Commits (`type(scope): imperative summary`, ≤72 characters) matching the repo's recent history (e.g., `feat(...)`, `fix(...)`, `chore(...)`, `docs(...)`, `refactor(...)`).
- Add a concise body explaining *why* only when the motivation is non-obvious.
- **Never** add `Co-Authored-By` or any other co-author attribution trailers.

### 5. Propose the plan and wait for confirmation
Present:
1. A numbered list of proposed commits, each showing:
   - Proposed commit message
   - Files/hunks included and approximate line delta
2. Any files intentionally left unstaged/excluded (and why).

Stop and wait for the user to confirm or adjust the plan before running `git add` or `git commit`.

### 6. Execute and verify (only after confirmation)
- Stage and commit each group sequentially (`git add ... && git commit -m ...`).
- Respect pre-commit hooks: never pass `--no-verify` unless the user explicitly asks. If a hook modifies or rejects files, fix the issue, re-stage cleanly, and retry the commit.
- Never run `git push` unless explicitly asked.
- Finish by reporting `git log -n <count> --oneline` and `git status --short`.
