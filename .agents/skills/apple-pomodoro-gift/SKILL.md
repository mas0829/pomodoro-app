---
name: apple-pomodoro-gift
description: >-
  Guides the design, customization, verification, and Windows packaging of an
  Apple-minimalist PyQt6 Pomodoro desktop app crafted as a personal gift (with
  custom recipient branding, DeepSeek companion dock, and cross-day time sync).
  Use when the user asks to build, customize, restyle to Apple minimalism, or
  package a personal Pomodoro / focus gift app.
---

# Apple Pomodoro Gift Builder

This skill encodes the end-to-end workflow for creating or upgrading a calm,
Apple-inspired PyQt6 + SQLite Pomodoro desktop application tailored as a
thoughtful gift.

## Workflow

### Step 1: Collect Gift Customization Inputs
Before editing UI or copy, align with the user (ask concise questions one at a
time if unspecified) on:
1. **Recipient name** (`user_name`, editable later in Settings; support empty-string graceful fallback).
2. **Default theme** (e.g., `sakura_mist` 海盐樱花, `cream_sage`, `apple_white`, `dark`).
3. **Welcome card & daily note tone** (natural & grounded vs. poetic; special `"MM-DD"` easter-egg dates; late-night care cutoff `22:30–04:59`).
4. **Delivery format** (source run vs. standalone Windows single-file `.exe`).

### Step 2: Enforce Layered Architecture & Data Isolation
Follow the strict module boundary rules documented in
[Architecture & Packaging Guide](./references/architecture_and_packaging.md):
- Keep `gift_profile.py`, `quotes.py`, `settings.py`, `storage/`, and `core/` free of `PyQt6`.
- Keep UI files free of `sqlite3` and `openai`.
- Isolate API keys in `~/.workbuddy/pomodoro-secrets.json` (never inside settings JSON or code).
- Keep `STATIC_SYSTEM_PROMPT` byte-identical across turns; inject dynamic date and `user_name` at the tail of user messages.

### Step 3: Apply Apple Minimalist UI & Qt Pitfall Guardrails
Design and audit the interface against
[Apple UI & Qt QSS Checklist](./references/apple_ui_checklist.md):
- **Two-line breathing top bar**: clickable greeting title + borderless muted date/stats subline on the left; only a HiDPI multicolor Gemini sparkle companion button + theme-adaptive thin gear menu on the right.
- **iOS drawer task board**: default collapsed on launch; centered rounded grabber bar (`_DrawerGrabberButton`) to collapse; single borderless left dropdown (`此刻 · N ▾`) combining view switching and clear actions; right side clean and empty; hide progress ribbon at 0 completed tasks.
- **Focused mini modes**: circular-only hit-testing on the tomato dial, frameless mini focus/break cards with hover-only controls, and a compact floating capsule (`Ctrl+M`).

### Step 4: Wire Custom Branding & Cross-Day Time Sync
- Put gift text, quotes, and special dates in a single pure-Python module (`gift_profile.py`) so private edits only touch one file before packaging.
- Align greeting periods (`05:00–11:59` / `12:00–17:59` / `18:00–22:29` / `22:30–04:59`) with `is_late_night` (`22:30–04:59`).
- Sync time context via both a 60-second heartbeat and window wake signals (`show_from_tray`, `showEvent`, `changeEvent` activation). Reset daily quotes only on date change or entering/exiting late-night (`should_reset_quote`), preserving manually clicked quotes within the same state.
- Link `user_name` across all 5 surfaces live on Settings save: window title, tray tooltip/notifications, greeting header, welcome dialog, companion panel title, and AI dynamic context.

### Step 5: Verify & Package
1. Compile modified Python files (`python -m py_compile ...`) verifying compatibility with target runtimes.
2. Run the full `unittest` suite (`python -m unittest discover -s tests -v`), including theme QSS selector checks, greeting/late-night boundary checks, prefix-cache invariance, and secret isolation.
3. Run static `rg` scans to confirm zero layering violations and zero hardcoded keys (`sk-...`).
4. If packaging for Windows, follow [Architecture & Packaging Guide](./references/architecture_and_packaging.md) to generate multi-size `.ico`, build a single-file `.exe` in a clean `uv` environment with UPX disabled, and run an isolated empty-`USERPROFILE` launch smoke test.
