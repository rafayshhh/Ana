# Actions & Safety Model

Ana separates **intent resolution** from **execution** and enforces strict non-destructive safety rules for every desktop action.

---

## 1. Action Architecture (`ana/actions/`)

All actions inherit from `Action` in `ana/actions/base.py` and are registered in `ana/actions/__init__.py`.

| Action | Module | Purpose | Confirmation |
| :--- | :--- | :--- | :--- |
| `open_app` | `ana/actions/open_app.py` | Launches whitelisted/known Windows apps (`notepad`, `chrome`, `vscode`, `spotify`, `calculator`, etc.) | Immediate |
| `play_song` | `ana/actions/play_song.py` | Searches/opens music via Spotify or browser | Immediate |
| `search_web` | `ana/actions/search_web.py` | Opens a web search query in the default browser | Immediate |
| `find_files` | `ana/actions/find_files.py` | Searches user directories for matching files and displays `ResultsPopup` | Immediate (read-only) |
| `organize_files` | `ana/actions/organize_files.py` | Groups cluttered files (e.g., Desktop/Downloads) by category | **Requires `OrganizePreviewDialog` approval** |

---

## 2. Dual-Path Intent Resolution

1. **Deterministic Command Parser (`ana/core/parser.py`)**:
   - Fast regex/keyword matching for explicit commands (`open chrome`, `search ...`, `find file ...`, `organize downloads`, `quit`).
   - Works instantaneously with zero API calls.
2. **LLM Action Routing (`ana/core/brain.py`)**:
   - Natural language requests that do not match rigid command templates are classified by `AnaBrain` into structured `{action, params, reply, emotion, keep_listening}`.
   - Unknown or unsupported requests return `ActionType.UNKNOWN` and are not recorded as completed action turns in memory.

---

## 3. Execution Runner (`ana/core/runner.py`)

`ActionRunner` executes actions on a background worker thread and emits Qt signals back to `AnaWindow`:
- Prevents UI freezes during filesystem scans or app launches.
- Catches and logs unexpected execution errors to `logs/ana.log` without crashing the event loop.

---

## 4. Safety Invariants

- **Non-destructive by default**: Ana never deletes user files or runs arbitrary shell commands from voice/LLM output.
- **Preview before mutation**: `organize_files` builds a dry-run plan first and shows `OrganizePreviewDialog` so the user can inspect and confirm every move.
- **Scoped paths**: File search and organization operate on configured user directories (`Desktop`, `Downloads`, `Documents`) rather than system directories.
