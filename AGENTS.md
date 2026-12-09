# Agent notes for Wire Diagram Builder

## Auto mode: check permissions before planning
Before writing a plan or delegating work, check every command the plan needs against the lists below and `.abacusai/config.json` (`permissions.allow`). Refused calls waste a turn each. Any step that needs a refused command goes in the plan as a "needs your approval" item, and all such approvals are asked for together, up front.

Pass these rules into every plan/implement/explore sub-task prompt; sub-tasks may not read this file.

Works in auto mode:
- Edits through the file tools (never shell writes, heredocs or inline python that rewrites files).
- `PYTHONDONTWRITEBYTECODE=1 QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -p "test_*.py"` (global Python has PySide6; no venv needed for tests).
- `git status`, `git diff`, `git branch --show-current` in this repo (not in plan mode).

Refused in auto mode (do not attempt; ask the user or add an allow rule):
- Any git command while in plan mode; `git -C <other repo>` (e.g. ProjectHub).
- `python - <<EOF`, `python -c`, or running ad-hoc scripts; put probe/screenshot code in a test under `tests/`, guarded so it is skipped by default.
- Executables or paths outside the workspace: venvs under `%TEMP%`, the draw.io CLI (`C:/Program Files/draw.io/draw.io.exe`), `cd` into `%TEMP%`.
- Arguments containing shell variables such as `$TEMP`.
- `rm`/`mv` of files, including scratch files in the repo.
- Uncommon utilities such as `uniq`.

Needs the user's go-ahead (ask once, at the start): rebuilding the exe with PyInstaller, draw.io exports, deleting files, checking the ProjectHub repo.
