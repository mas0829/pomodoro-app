# Architecture, Security & Windows Packaging Guide

## 1. Layering Boundaries
Keep clean separation across layers so services stay 100% unit-testable without Qt:

| Layer / File | Allowed Dependencies | Forbidden Imports |
| :--- | :--- | :--- |
| `storage/` (`db.py`) | Stdlib (`sqlite3`, `pathlib`, `json`) | `PyQt6`, `openai` |
| `core/` (`*_service.py`, `monitor_rules.py`) | Stdlib, `storage/` | `PyQt6`, `openai` |
| `gift_profile.py`, `quotes.py`, `settings.py` | Stdlib (pure Python) | `PyQt6`, `sqlite3`, `openai` |
| `agent/` (`prompts.py`, `tools.py`, `actions.py`, `engine.py`, `llm_client.py`) | Stdlib, `core/`, `openai` (`llm_client.py` only) | `PyQt6` (except `worker.py`) |
| UI (`app.py`, `ui.py`, `icons.py`, `theme.py`, dialogs, `chat_panel.py`) | `PyQt6`, `core/`, `agent.worker`, `gift_profile`, `quotes`, `settings` | `sqlite3`, `openai` |

- Also maintain Python compatibility (e.g., `from __future__ import annotations`, `typing.Optional`/`Dict`/`List`/`Tuple`, no `:=` or `X | Y` unions) if target test runners include older Python 3.7+ interpreters.

## 2. Secret Isolation & DeepSeek Prefix Cache
- **Secrets**: Store API keys exclusively in `~/.workbuddy/pomodoro-secrets.json` (never in `pomodoro-settings.json`, never hardcoded). Strip `api_key` / `deepseek_api_key` on load and save of regular settings.
- **Prefix Cache Invariance**:
  - Keep `STATIC_SYSTEM_PROMPT` completely static (no `datetime.now()`, no mutable user nickname) so `messages[0]["content"]` stays byte-identical across turns and sessions.
  - Inject dynamic timestamp, recent memory notes, and the current editable `user_name` at the tail of the user message via `build_dynamic_user_message(..., user_name=...)`.

## 3. Windows Single-File `.exe` Packaging (PyInstaller)

### Frozen Asset Resolution & Taskbar Icon
In `app.py`:
```python
def _asset_dir() -> Path:
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass) / "pomodoro" / "assets"
    return Path(__file__).parent / "assets"
```
- On `sys.platform == "win32"`, call `ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(...)` before creating `QApplication` so the Windows taskbar displays your custom multi-resolution `.ico` instead of a generic Python icon.
- Apply `_icon()` (preferring `tomato.ico`, falling back to `tomato.png`) to both `QApplication` and `MainWindow`.

### Clean Build Environment
Never run PyInstaller from a bloated general-purpose environment. Create an isolated `.build-venv` containing only runtime + build packages:
```powershell
uv venv .build-venv --python <python3.11-path>
uv pip install --python .build-venv\Scripts\python.exe "PyQt6>=6.6" "openai>=1.50" "pyinstaller"
```

### Recommended `build_exe.spec` Settings
- `datas=[("pomodoro/assets", "pomodoro/assets")]`
- `hiddenimports=["PyQt6.QtMultimedia"]` (required when audio playback uses `QSoundEffect`)
- `excludes=["tkinter", "unittest", "pytest", "matplotlib", "numpy", "scipy", "pandas", "PIL"]`
- `upx=False` (reduces false-positive Windows Defender alerts on single-file EXEs)
- `console=False`
- `icon="pomodoro/assets/tomato.ico"`

Build command:
```powershell
.\.build-venv\Scripts\pyinstaller.exe --clean --noconfirm build_exe.spec
```

### Isolated Startup Smoke Test
Always verify the packaged `.exe` against a fresh temporary `USERPROFILE` so host data is untouched and first-launch DB creation is proven:
```powershell
$exe = "dist\<app-name>.exe"
$tmpHome = Join-Path $env:TEMP ("pomo_smoke_" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $tmpHome | Out-Null
$origUP = $env:USERPROFILE; $origHome = $env:HOME
$env:USERPROFILE = $tmpHome; $env:HOME = $tmpHome
$p = Start-Process -FilePath $exe -PassThru
Start-Sleep -Seconds 6
$running = -not $p.HasExited
$dbCreated = Test-Path (Join-Path $tmpHome ".workbuddy\focus_agent.db")
if (-not $p.HasExited) { Stop-Process -Id $p.Id -Force }
$env:USERPROFILE = $origUP; $env:HOME = $origHome
Remove-Item -Recurse -Force $tmpHome -ErrorAction SilentlyContinue
if (-not ($running -and $dbCreated)) { exit 1 }
```
